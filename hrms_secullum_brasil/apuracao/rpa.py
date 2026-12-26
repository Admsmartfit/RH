"""RPA do autônomo pessoa física (docs/PRD-rpa-autonomos.md). A regra é do `engine/rpa.py`; aqui ficam a tabela
fiscal vigente, o RPA (consolidar → programar → baixar → estornar), o PDF, o dossiê, os e-mails, a página sem login da
confirmação do recebimento e o arquivo do mês para a contabilidade.

- Só a modalidade sem CLT e sem CNPJ (Informal) gera RPA; ME/MEI pagam contra a NFS-e anexada (Plantao Eventual).
- O RH consolida (um RPA por prestador, empresa e mês do serviço). O financeiro (ou o RH) programa o PIX, que mostra o
  líquido, e baixa o pagamento com a data real: o IRRF é refeito pelo mês do pagamento e a diferença fica para o
  próximo RPA (RH, 27/11/2026).
- Sem a tabela fiscal completa o RPA não sai da Prévia (`faltas`). O programa não transmite nada ao governo: a
  contabilidade importa o arquivo do mês.
"""

import csv
import io
import json
from datetime import date
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_url, getdate, now_datetime, today

from hrms_secullum_brasil.apuracao import talentos
from hrms_secullum_brasil.engine import rpa as r
from hrms_secullum_brasil.engine.documentos import somente_digitos

RPA = "Recibo de Pagamento Autonomo"
TABELA = "Tabela Fiscal Autonomo"
ISS_MUNICIPIO = "Aliquota ISS Municipio"
DECLARACAO = "Declaracao Outros Vinculos"
EXPORTACAO = "Exportacao RPA"
PLANTAO = "Plantao Eventual"
PRESTADOR = "Prestador Eventual"
PAPEIS_RH = ("System Manager", "RH Ponto")
PAPEIS_PAGAR = ("System Manager", "RH Ponto", "Financeiro RPA")
PAPEIS_DOSSIE = ("System Manager", "RH Ponto")


def _d(valor) -> Decimal:
	return r.d(valor)


def _f(valor) -> float:
	return float(r.d(valor))


# ------------------------------------------------------------------ tabela fiscal (5.0)


def tabela_vigente(dia):
	nome = frappe.db.get_value(
		TABELA, {"vigencia_inicio": ["<=", getdate(dia)]}, "name", order_by="vigencia_inicio desc"
	)
	return frappe.get_doc(TABELA, nome) if nome else None


def tabela_do_engine(doc) -> r.TabelaFiscal | None:
	if doc is None:
		return None

	def campo(nome):
		"""Vazio ou zero = não cadastrado (o teto, a tabela do IR e a redução vêm da contabilidade)."""
		valor = doc.get(nome)
		return None if valor in (None, "") or not float(valor) else _d(valor)

	return r.TabelaFiscal(
		pct_inss=campo("pct_inss"),
		teto_inss=campo("teto_inss"),
		pct_iss=_d(doc.pct_iss) if doc.get("pct_iss") is not None else None,
		faixas_ir=tuple(
			r.FaixaIR(_d(f.ate) if f.ate else None, _d(f.aliquota), _d(f.deducao))
			for f in doc.get("faixas") or []
		),
		deducao_dependente=campo("deducao_dependente"),
		desconto_simplificado=campo("desconto_simplificado"),
		reducao_isento_ate=campo("reducao_isento_ate"),
		reducao_ate=campo("reducao_ate"),
		reducao_constante=campo("reducao_constante"),
		reducao_fator=campo("reducao_fator"),
	)


def faltas(dia=None) -> list[str]:
	return r.faltas_da_tabela(tabela_do_engine(tabela_vigente(dia or today())))


def aliquota_do_municipio(municipio: str | None, dia) -> Decimal | None:
	"""Exceção à alíquota padrão (5%) cadastrada para o município; None = vale a da tabela."""
	if not municipio:
		return None
	for linha in frappe.get_all(
		ISS_MUNICIPIO,
		filters={"vigencia_inicio": ["<=", getdate(dia)]},
		fields=["municipio", "aliquota"],
		order_by="vigencia_inicio desc",
	):
		if _normalizar(linha.municipio) == _normalizar(municipio):
			return _d(linha.aliquota)
	return None


def _normalizar(texto: str | None) -> str:
	import unicodedata

	sem_acento = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
	return " ".join(sem_acento.upper().split())


def tabela_mudou() -> None:
	"""A tabela foi cadastrada ou alterada: o cartão "tabela faltando" do quadro fecha sozinho."""
	from hrms_secullum_brasil.apuracao import tarefas_auto

	try:
		tarefas_auto.sincronizar_tipo(tarefas_auto.TABELA_FISCAL)
	except Exception:
		frappe.log_error(title="RPA: aviso da tabela fiscal")


# ------------------------------------------------------------------ quem gera RPA


def gera_rpa(modalidade: str | None) -> bool:
	m = talentos.modalidade(modalidade)
	return bool(m) and r.gera_rpa(bool(cint(m.clt)), bool(cint(m.exige_cnpj)))


def exige_nfse(modalidade: str | None) -> bool:
	m = talentos.modalidade(modalidade)
	return bool(m) and r.exige_nfse(bool(cint(m.clt)), bool(cint(m.exige_cnpj)))


def modalidades_com_rpa() -> list[str]:
	return [m for m in frappe.get_all(talentos.MODALIDADE, pluck="name") if gera_rpa(m)]


def validar_plantao(doc, method=None) -> None:
	"""Plantao Eventual.validate: o "pago" do Informal só pela baixa do RPA; o de ME/MEI só com a NFS-e anexada."""
	antes = doc.get_doc_before_save()
	if not cint(doc.pago) or (antes and cint(antes.pago)):
		return
	if gera_rpa(doc.modalidade) and not doc.flags.baixa_do_rpa:
		frappe.throw(_("O plantão de autônomo é pago pelo RPA (Banco de Talentos → Pagamentos)."))
	if exige_nfse(doc.modalidade) and not (doc.nfse_numero and doc.get("nfse_anexo")):
		frappe.throw(_("Anexe a NFS-e e informe o número antes de marcar o plantão como pago."))


# ------------------------------------------------------------------ consolidar (RH)


def _plantoes_livres(company: str | None = None) -> list:
	modalidades = modalidades_com_rpa()
	if not modalidades:
		return []
	filtros = {
		"situacao": "Realizado",
		"modalidade": ["in", modalidades],
		"rpa": ["is", "not set"],
		"pago": 0,
		"valor": [">", 0],
	}
	if company:
		filtros["company"] = company
	return frappe.get_all(
		PLANTAO,
		filters=filtros,
		fields=[
			"name",
			"prestador",
			"prestador_nome",
			"company",
			"data",
			"valor",
			"quantidade",
			"unidade_pagamento",
		],
		order_by="prestador_nome asc, data asc",
	)


def _habitualidade(prestador: str, company: str) -> str | None:
	cfg = talentos.cfg()
	desde = add_days(today(), -r.JANELA_HABITUALIDADE_DIAS)
	rpas = frappe.db.count(
		RPA,
		{
			"prestador": prestador,
			"company": company,
			"situacao": ["in", [r.AGUARDANDO, r.PAGO]],
			"creation": [">=", desde],
		},
	)
	plantoes = frappe.db.count(
		PLANTAO, {"prestador": prestador, "company": company, "situacao": "Realizado", "data": [">=", desde]}
	)
	return r.aviso_habitualidade(
		rpas + 1,
		plantoes,
		cint(cfg.get("rpa_limite_rpas")) if cfg.get("rpa_limite_rpas") is not None else r.LIMITE_RPAS_PADRAO,
		cint(cfg.get("rpa_limite_plantoes"))
		if cfg.get("rpa_limite_plantoes") is not None
		else r.LIMITE_PLANTOES_PADRAO,
	)


@frappe.whitelist()
def consolidar(plantoes) -> list[str]:
	"""RH junta os plantões realizados num RPA em Prévia: um por prestador, empresa e mês do serviço."""
	frappe.only_for(PAPEIS_RH)
	nomes = json.loads(plantoes) if isinstance(plantoes, str) else list(plantoes or [])
	livres = {p.name: p for p in _plantoes_livres()}
	faltando = [n for n in nomes if n not in livres]
	if faltando:
		frappe.throw(
			_("Plantão sem RPA possível (já consolidado, não realizado ou não é autônomo): {0}").format(
				", ".join(faltando)
			)
		)
	grupos: dict[tuple, list] = {}
	for n in nomes:
		p = livres[n]
		grupos.setdefault((p.prestador, p.company, r.competencia(getdate(p.data))), []).append(p)
	criados = []
	for (prestador, company, comp), lista in grupos.items():
		pr = frappe.get_doc(PRESTADOR, prestador)
		doc = frappe.get_doc(
			{
				"doctype": RPA,
				"situacao": r.PREVIA,
				"prestador": prestador,
				"prestador_nome": pr.nome,
				"cpf": somente_digitos(pr.cpf),
				"company": company,
				"competencia": comp,
				"municipio_iss": frappe.get_cached_value("Company", company, "municipio") or "",
				"bruto": _f(sum((_d(p.valor) for p in lista), Decimal(0))),
				"plantoes": [
					{
						"plantao": p.name,
						"data": p.data,
						"unidade_pagamento": p.unidade_pagamento or "",
						"quantidade": p.quantidade,
						"valor": p.valor,
					}
					for p in lista
				],
				"aviso": _habitualidade(prestador, company),
			}
		)
		doc.insert(ignore_permissions=True)
		for p in lista:
			frappe.db.set_value(PLANTAO, p.name, "rpa", doc.name, update_modified=False)
		_previa(doc)
		criados.append(doc.name)
	return criados


def _previa(doc) -> None:
	"""INSS, ISS e IR estimados (data de hoje). Sem tabela completa, a Prévia fica sem os impostos e com o aviso."""
	try:
		res = calcular(doc, getdate(today()), so_pagos=False)
	except ValueError as exc:
		doc.db_set({"memoria": json.dumps({"falta": str(exc)}, ensure_ascii=False)})
		return
	_aplicar(doc, res)
	doc.save(ignore_permissions=True)


# ------------------------------------------------------------------ cálculo


def _somas(filtros: dict) -> dict:
	linhas = frappe.get_all(RPA, filters=filtros, fields=["bruto", "inss", "irrf"])
	return {k: sum((_d(x[k]) for x in linhas), Decimal(0)) for k in ("bruto", "inss", "irrf")}


def _mes(dia) -> tuple[date, date]:
	dia = getdate(dia)
	inicio = dia.replace(day=1)
	fim = add_days(inicio.replace(year=inicio.year + (inicio.month == 12), month=inicio.month % 12 + 1), -1)
	return inicio, getdate(fim)


def _diferencas_pendentes(doc) -> list:
	return frappe.get_all(
		RPA,
		filters={
			"prestador": doc.prestador,
			"company": doc.company,
			"situacao": r.PAGO,
			"diferenca_proximo": ["!=", 0],
			"diferenca_usada_em": ["is", "not set"],
			"name": ["!=", doc.name],
		},
		fields=["name", "diferenca_proximo"],
	)


def contexto(doc, data_pagamento, so_pagos: bool) -> r.Contexto:
	"""O que já houve com o prestador na empresa: na competência (INSS) e no mês do pagamento (IRRF). Na estimativa
	(programar) contam também os que aguardam pagamento; na baixa, só os pagos."""
	situacoes = [r.PAGO] if so_pagos else [r.PAGO, r.AGUARDANDO]
	base = {"prestador": doc.prestador, "company": doc.company, "name": ["!=", doc.name]}
	comp = _somas({**base, "competencia": doc.competencia, "situacao": ["in", situacoes]})
	inicio, fim = _mes(data_pagamento)
	caixa = _somas({**base, "situacao": r.PAGO, "data_pagamento": ["between", [inicio, fim]]})
	if not so_pagos:
		aguardando = _somas({**base, "situacao": r.AGUARDANDO, "data_prevista": ["between", [inicio, fim]]})
		caixa = {k: caixa[k] + aguardando[k] for k in caixa}
	outros = frappe.db.get_value(
		DECLARACAO, {"prestador": doc.prestador, "competencia": doc.competencia}, "remuneracao"
	)
	return r.Contexto(
		bruto_competencia=comp["bruto"],
		inss_competencia=comp["inss"],
		outros_remuneracao=_d(outros),
		rendimento_caixa=caixa["bruto"],
		inss_caixa=caixa["inss"],
		irrf_caixa=caixa["irrf"],
		dependentes=cint(frappe.db.get_value(PRESTADOR, doc.prestador, "dependentes_ir")),
		ajuste_anterior=sum((_d(x.diferenca_proximo) for x in _diferencas_pendentes(doc)), Decimal(0)),
	)


def _isento_iss(doc) -> bool:
	pr = (
		frappe.db.get_value(
			PRESTADOR, doc.prestador, ["inscricao_municipal", "municipio_inscricao"], as_dict=True
		)
		or {}
	)
	return bool(pr.get("inscricao_municipal")) and _normalizar(pr.get("municipio_inscricao")) == _normalizar(
		doc.municipio_iss
	)


def calcular(doc, data_pagamento, so_pagos: bool) -> r.Resultado:
	tabela = tabela_do_engine(tabela_vigente(data_pagamento))
	pct_empresa = frappe.get_cached_value("Company", doc.company, "pct_inss_empresa_autonomo")
	return r.calcular(
		_d(doc.bruto),
		contexto(doc, data_pagamento, so_pagos),
		tabela,
		isento_iss=_isento_iss(doc),
		pct_iss=aliquota_do_municipio(doc.municipio_iss, data_pagamento),
		pct_empresa=_d(pct_empresa) if pct_empresa not in (None, "") else Decimal(20),
	)


def _aplicar(doc, res: r.Resultado) -> None:
	doc.update(
		{
			"inss": _f(res.inss),
			"iss": _f(res.iss),
			"irrf": _f(res.irrf),
			"ajuste_anterior": _f(res.ajuste_anterior),
			"liquido": _f(res.liquido),
			"inss_empresa": _f(res.inss_empresa),
			"custo_total": _f(res.custo_total),
			"memoria": json.dumps(res.memoria, ensure_ascii=False, indent=1),
		}
	)


def _rpa(nome: str, *situacoes):
	doc = frappe.get_doc(RPA, nome)
	if situacoes and doc.situacao not in situacoes:
		frappe.throw(_("O RPA está {0}.").format(doc.situacao))
	return doc


def _exigir_tabela(dia) -> None:
	f = faltas(dia)
	if f:
		frappe.throw(
			_(
				"A tabela fiscal do autônomo está incompleta ({0}). O administrador cadastra com os números da contabilidade."
			).format(", ".join(f)),
			title=_("Tabela fiscal"),
		)


@frappe.whitelist()
def consolidar_mes(company: str, competencia: str) -> list[str]:
	"""v3 (RF-07): "Consolidar todos do mês" — um RPA por autônomo com todos os plantões livres do mês do serviço."""
	frappe.only_for(PAPEIS_RH)
	nomes = [
		p.name for p in _plantoes_livres(company) if r.competencia(getdate(p.data)) == (competencia or "")[:7]
	]
	if not nomes:
		frappe.throw(_("Nenhum plantão de autônomo para consolidar neste mês."))
	return consolidar(nomes)


# ------------------------------------------------------------------ programar e baixar (financeiro)


@frappe.whitelist()
def programar(rpa: str, data_prevista: str) -> dict:
	"""O financeiro informa quando vai pagar: o programa calcula o IRRF por essa data e mostra o líquido do PIX."""
	frappe.only_for(PAPEIS_PAGAR)
	doc = _rpa(rpa, r.PREVIA, r.AGUARDANDO)
	dia = getdate(data_prevista)
	_exigir_tabela(dia)
	res = calcular(doc, dia, so_pagos=False)
	_aplicar(doc, res)
	doc.update({"situacao": r.AGUARDANDO, "data_prevista": dia, "valor_pago": _f(res.liquido)})
	doc.save(ignore_permissions=True)
	pr = (
		frappe.db.get_value(PRESTADOR, doc.prestador, ["pix", "banco", "agencia", "conta"], as_dict=True)
		or {}
	)
	return {
		"liquido": _f(res.liquido),
		"pix": pr.get("pix") or "",
		"banco": pr.get("banco") or "",
		"agencia": pr.get("agencia") or "",
		"conta": pr.get("conta") or "",
	}


def _proximo_numero(company: str) -> int:
	frappe.db.sql("select name from `tabCompany` where name = %s for update", company)
	ultimo = frappe.db.sql(f"select max(numero) from `tab{RPA}` where company = %s", company)[0][0]
	return cint(ultimo) + 1


@frappe.whitelist()
def baixar(rpa: str, data_pagamento: str, comprovante: str | None = None) -> dict:
	"""O PIX saiu: refaz o IRRF pelo mês do pagamento; a diferença para o valor pago fica para o próximo RPA."""
	frappe.only_for(PAPEIS_PAGAR)
	doc = _rpa(rpa, r.AGUARDANDO)
	dia = getdate(data_pagamento)
	if dia > getdate(today()):
		frappe.throw(_("A data do PIX não pode ser no futuro."))
	_exigir_tabela(dia)
	usadas = _diferencas_pendentes(doc)
	res = calcular(doc, dia, so_pagos=True)
	_aplicar(doc, res)
	pago = _d(doc.valor_pago)
	doc.update(
		{
			"situacao": r.PAGO,
			"data_pagamento": dia,
			"numero": _proximo_numero(doc.company),
			"pago_por": frappe.session.user,
			"diferenca_proximo": _f(r.diferenca(res.liquido, pago) + res.ajuste_restante),
			"comprovante_pix": comprovante or doc.comprovante_pix,
		}
	)
	doc.save(ignore_permissions=True)
	for x in usadas:
		frappe.db.set_value(RPA, x.name, "diferenca_usada_em", doc.name, update_modified=False)
	for linha in doc.plantoes:
		p = frappe.get_doc(PLANTAO, linha.plantao)
		p.pago = 1
		p.flags.baixa_do_rpa = True
		p.save(ignore_permissions=True)
	try:
		_documentos_e_avisos(doc)
	except Exception:
		frappe.log_error(title=f"RPA {doc.name}: PDF, e-mails ou WhatsApp")
	return {"numero": doc.numero, "liquido": _f(doc.liquido), "diferenca_proximo": _f(doc.diferenca_proximo)}


@frappe.whitelist()
def cancelar(rpa: str) -> str:
	"""Prévia some; aguardando pagamento vira Cancelado. Os plantões voltam para consolidar."""
	frappe.only_for(PAPEIS_PAGAR)
	doc = _rpa(rpa, r.PREVIA, r.AGUARDANDO)
	_soltar_plantoes(doc)
	if doc.situacao == r.PREVIA:
		frappe.delete_doc(RPA, doc.name, ignore_permissions=True, force=True)
		return "Excluído"
	doc.db_set("situacao", r.CANCELADO)
	return r.CANCELADO


@frappe.whitelist()
def estornar(rpa: str, motivo: str) -> str:
	"""RPA pago estornado (RH): fica no histórico e sai destacado na próxima exportação; os plantões voltam."""
	frappe.only_for(PAPEIS_RH)
	if not (motivo or "").strip():
		frappe.throw(_("Informe o motivo do estorno."))
	doc = _rpa(rpa, r.PAGO)
	_soltar_plantoes(doc)
	for nome in frappe.get_all(RPA, filters={"diferenca_usada_em": doc.name}, pluck="name"):
		frappe.db.set_value(RPA, nome, "diferenca_usada_em", None, update_modified=False)
	doc.db_set(
		{
			"situacao": r.ESTORNADO,
			"estorno_motivo": motivo.strip()[:500],
			"estornado_por": frappe.session.user,
		}
	)
	return r.ESTORNADO


def _soltar_plantoes(doc) -> None:
	for linha in doc.plantoes:
		frappe.db.set_value(PLANTAO, linha.plantao, {"rpa": None, "pago": 0}, update_modified=False)


# ------------------------------------------------------------------ PDF, dossiê, e-mails e WhatsApp


def _cpf_formatado(cpf: str) -> str:
	c = somente_digitos(cpf)
	return f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}" if len(c) == 11 else c


def _cpf_mascarado(cpf: str) -> str:
	c = somente_digitos(cpf)
	return f"***.{c[3:6]}.{c[6:9]}-**" if len(c) == 11 else "***"


def _empresa(company: str) -> dict:
	return frappe.db.get_value(
		"Company", company, ["company_name", "tax_id", "municipio", "uf"], as_dict=True
	) or frappe._dict(company_name=company)


def _anexar(doc, nome: str, conteudo: bytes, campo: str) -> str:
	arquivo = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": nome,
			"attached_to_doctype": RPA,
			"attached_to_name": doc.name,
			"attached_to_field": campo,
			"is_private": 1,
			"content": conteudo,
		}
	).insert(ignore_permissions=True)
	doc.db_set(campo, arquivo.file_url)
	return arquivo.file_url


def pdf_do_rpa(doc) -> bytes:
	from frappe.utils.pdf import get_pdf

	pr = frappe.get_doc(PRESTADOR, doc.prestador)
	html = frappe.render_template(
		"hrms_secullum_brasil/templates/rpa.html",
		{
			"doc": doc,
			"pr": pr,
			"empresa": _empresa(doc.company),
			"cpf": _cpf_formatado(pr.cpf),
			"gerado_em": now_datetime(),
		},
	)
	return get_pdf(html)


def dossie(doc) -> list[dict]:
	"""Por plantão: a vaga, as ofertas enviadas a este prestador (WhatsApp) e o aceite (hora, IP, aparelho)."""
	saida = []
	for linha in doc.plantoes:
		p = frappe.get_doc(PLANTAO, linha.plantao)
		item = {"plantao": p, "vaga": None, "ofertas": [], "mensagens": []}
		if p.vaga and frappe.db.exists("Vaga de Cobertura", p.vaga):
			vaga = frappe.get_doc("Vaga de Cobertura", p.vaga)
			item["vaga"] = vaga
			for o in vaga.ofertas:
				if o.prestador != doc.prestador:
					continue
				item["ofertas"].append(o)
				if o.notificacao and frappe.db.exists("Notificacao WhatsApp", o.notificacao):
					item["mensagens"].append(
						frappe.db.get_value(
							"Notificacao WhatsApp",
							o.notificacao,
							["texto", "situacao", "enviada_em", "entregue_em", "lida_em"],
							as_dict=True,
						)
					)
		saida.append(item)
	return saida


def pdf_do_dossie(doc) -> bytes:
	from frappe.utils.pdf import get_pdf

	html = frappe.render_template(
		"hrms_secullum_brasil/templates/rpa_dossie.html",
		{
			"doc": doc,
			"itens": dossie(doc),
			"empresa": _empresa(doc.company),
			"cpf": _cpf_mascarado(doc.cpf),
			"gerado_em": now_datetime(),
		},
	)
	return get_pdf(html)


def destinatarios_do_dossie() -> list[str]:
	"""Administrador e RH (RH, 27/11/2026) + os e-mails a mais da configuração."""
	usuarios = frappe.get_all(
		"Has Role",
		filters={"role": ["in", list(PAPEIS_DOSSIE)], "parenttype": "User"},
		pluck="parent",
		distinct=True,
	)
	emails = {
		u.email
		for u in frappe.get_all(
			"User",
			filters={"name": ["in", usuarios or [""]], "enabled": 1, "user_type": "System User"},
			fields=["name", "email"],
		)
		if u.email and u.name not in ("Administrator", "Guest")
	}
	emails |= {x.strip() for x in talentos.linhas("rpa_emails_extra") if "@" in x}
	return sorted(emails)


def link_do_recibo(doc) -> str:
	from hrms_secullum_brasil.apuracao.banco_talentos import _assinar, _b64

	return get_url(f"/ponto/recibo?t={_b64(doc.name)}.{_assinar('r:' + doc.name)}")


def _rpa_do_token(t: str):
	from hrms_secullum_brasil.apuracao.banco_talentos import _assinar, _de_b64

	try:
		corpo, assinatura = str(t or "").split(".")
		nome = _de_b64(corpo)
	except (ValueError, UnicodeDecodeError):
		frappe.throw(_("Link inválido."), frappe.AuthenticationError)
	import hmac

	if not hmac.compare_digest(_assinar("r:" + nome), assinatura) or not frappe.db.exists(RPA, nome):
		frappe.throw(_("Link inválido."), frappe.AuthenticationError)
	return frappe.get_doc(RPA, nome)


def texto_ao_prestador(doc, nome: str, empresa: str, link: str) -> str:
	return (
		f"Olá, {nome}! O pagamento de R$ {r.numero_br(doc.valor_pago)} dos seus plantões em {empresa} foi feito em "
		f"{r.data_br(doc.data_pagamento)}. Veja o recibo (RPA nº {doc.numero}) e confirme o recebimento: {link}"
	)


def _documentos_e_avisos(doc) -> None:
	doc.reload()
	empresa = _empresa(doc.company)
	nome_empresa = empresa.company_name or doc.company
	pdf = pdf_do_rpa(doc)
	_anexar(doc, f"rpa-{doc.numero}-{doc.name}.pdf", pdf, "pdf")
	pdf_dossie = pdf_do_dossie(doc)
	_anexar(doc, f"dossie-rpa-{doc.numero}.pdf", pdf_dossie, "dossie_pdf")
	pr = frappe.get_doc(PRESTADOR, doc.prestador)
	link = link_do_recibo(doc)
	mes = r.data_br(doc.data_pagamento)
	if pr.email:
		frappe.sendmail(
			recipients=[pr.email],
			subject=_("Seu recibo de pagamento (RPA) - {0} - {1}").format(nome_empresa, mes),
			message=frappe.render_template(
				"hrms_secullum_brasil/templates/rpa_email_prestador.html",
				{"doc": doc, "pr": pr, "empresa": nome_empresa, "link": link},
			),
			attachments=[{"fname": f"rpa-{doc.numero}.pdf", "fcontent": pdf}],
			reference_doctype=RPA,
			reference_name=doc.name,
		)
	destinos = destinatarios_do_dossie()
	if destinos:
		frappe.sendmail(
			recipients=destinos,
			subject=_("[RPA {0}] Pagamento - {1} - {2}").format(doc.numero, doc.prestador_nome, mes),
			message=frappe.render_template(
				"hrms_secullum_brasil/templates/rpa_email_dossie.html",
				{"doc": doc, "empresa": nome_empresa, "cpf": _cpf_mascarado(doc.cpf)},
			),
			attachments=[
				{"fname": f"rpa-{doc.numero}.pdf", "fcontent": pdf},
				{"fname": f"dossie-rpa-{doc.numero}.pdf", "fcontent": pdf_dossie},
			],
			reference_doctype=RPA,
			reference_name=doc.name,
		)
	_whatsapp(doc, pr, nome_empresa, link, chave=f"RPA:{doc.name}")


def _whatsapp(doc, pr, empresa: str, link: str, chave: str) -> None:
	from hrms_secullum_brasil.apuracao.banco_talentos import _mensagem
	from hrms_secullum_brasil.engine import comunicacao as com

	_mensagem(pr, texto_ao_prestador(doc, com.primeiro_nome(pr.nome), empresa, link), chave=chave)


@frappe.whitelist()
def reenviar_documentos(rpa: str) -> str:
	frappe.only_for(PAPEIS_PAGAR)
	doc = _rpa(rpa, r.PAGO)
	_documentos_e_avisos(doc)
	return _("Recibo e dossiê enviados de novo.")


def lembretes() -> int:
	"""Job diário: um lembrete da confirmação do recebimento, 3 dias depois do PIX (RH, 27/11/2026, D-4)."""
	hoje = getdate(today())
	feitos = 0
	for x in frappe.get_all(
		RPA,
		filters={"situacao": r.PAGO, "confirmado_em": ["is", "not set"], "lembrete_em": ["is", "not set"]},
		fields=["name", "data_pagamento"],
	):
		if not r.precisa_lembrete(getdate(x.data_pagamento), False, False, hoje):
			continue
		doc = frappe.get_doc(RPA, x.name)
		pr = frappe.get_doc(PRESTADOR, doc.prestador)
		try:
			_whatsapp(
				doc,
				pr,
				_empresa(doc.company).company_name or doc.company,
				link_do_recibo(doc),
				chave=f"RPA-L:{doc.name}",
			)
		except Exception:
			frappe.log_error(title=f"RPA {doc.name}: lembrete")
		doc.db_set("lembrete_em", now_datetime())
		feitos += 1
	return feitos


# ------------------------------------------------------------------ página sem login: confirmar o recebimento


def _ip_e_aparelho() -> tuple[str, str]:
	from hrms_secullum_brasil.apuracao.banco_talentos import _ip_e_aparelho as ler

	return ler()


def _conferir_cpf(doc, cpf: str) -> None:
	from hrms_secullum_brasil.apuracao.banco_talentos import _limitar

	_limitar("rpa-cpf", 10, 600)
	if somente_digitos(cpf) != somente_digitos(doc.cpf) or not doc.cpf:
		frappe.throw(_("O CPF não confere com o deste recibo."), frappe.AuthenticationError)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def recibo(t: str, cpf: str) -> dict:
	"""O recibo do prestador (só com o CPF dele)."""
	doc = _rpa_do_token(t)
	_conferir_cpf(doc, cpf)
	if doc.situacao != r.PAGO:
		return {"aberto": False}
	return {
		"aberto": True,
		"numero": doc.numero,
		"empresa": _empresa(doc.company).company_name or doc.company,
		"nome": doc.prestador_nome,
		"data_pagamento": r.data_br(doc.data_pagamento),
		"plantoes": [
			{
				"data": r.data_br(p.data),
				"quantidade": p.quantidade,
				"unidade": p.unidade_pagamento,
				"valor": r.numero_br(p.valor),
			}
			for p in doc.plantoes
		],
		"bruto": r.numero_br(doc.bruto),
		"inss": r.numero_br(doc.inss),
		"iss": r.numero_br(doc.iss),
		"irrf": r.numero_br(doc.irrf),
		"ajuste": r.numero_br(doc.ajuste_anterior) if _d(doc.ajuste_anterior) else "",
		"valor_pago": r.numero_br(doc.valor_pago),
		"confirmado_em": str(doc.confirmado_em or ""),
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def confirmar_recebimento(t: str, cpf: str) -> dict:
	doc = _rpa_do_token(t)
	_conferir_cpf(doc, cpf)
	if doc.situacao != r.PAGO:
		frappe.throw(_("Este recibo não está disponível."))
	if not doc.confirmado_em:
		ip, aparelho = _ip_e_aparelho()
		doc.db_set({"confirmado_em": now_datetime(), "confirmacao_ip": ip, "confirmacao_aparelho": aparelho})
		doc.add_comment("Info", _("O prestador confirmou o recebimento pelo link."))
	frappe.db.commit()
	return {"confirmado_em": str(doc.confirmado_em)}


# ------------------------------------------------------------------ exportação do mês (contabilidade)


def _linha_do_rpa(doc) -> dict:
	pr = (
		frappe.db.get_value(
			PRESTADOR,
			doc.prestador,
			["data_nascimento", "nis", "designation", "dependentes_ir"],
			as_dict=True,
		)
		or frappe._dict()
	)
	outros = (
		frappe.db.get_value(
			DECLARACAO,
			{"prestador": doc.prestador, "competencia": doc.competencia},
			["remuneracao", "inss_retido"],
			as_dict=True,
		)
		or frappe._dict()
	)
	return {
		"cpf": doc.cpf,
		"nome": doc.prestador_nome,
		"data_nascimento": str(pr.data_nascimento or ""),
		"nis": pr.nis or "",
		"cbo": (frappe.get_cached_value("Designation", pr.designation, "cbo") if pr.designation else "")
		or "",
		"competencia": doc.competencia,
		"data_pagamento": str(doc.data_pagamento or ""),
		"numero": doc.numero,
		"bruto": _d(doc.bruto),
		"inss": _d(doc.inss),
		"irrf": _d(doc.irrf),
		"iss": _d(doc.iss),
		"municipio_iss": doc.municipio_iss,
		"ajuste_anterior": _d(doc.ajuste_anterior),
		"valor_pago": _d(doc.valor_pago),
		"inss_empresa": _d(doc.inss_empresa),
		"outros_remuneracao": _d(outros.remuneracao),
		"outros_inss": _d(outros.inss_retido),
		"dependentes": cint(pr.dependentes_ir),
	}


def _xlsx(linhas: list[dict], iss: list[dict], rpas: list[dict], mudancas: list[str]) -> bytes:
	from openpyxl import Workbook

	wb = Workbook()
	aba = wb.active
	aba.title = "Por CPF"
	aba.append([nome for _c, nome in r.COLUNAS_CPF])
	for linha in linhas:
		aba.append(
			[
				float(v)
				if isinstance(v, Decimal)
				else (
					" ".join(r.data_br(x) for x in v)
					if c == "datas_pagamento"
					else (r.data_br(v) if c == "data_nascimento" else v)
				)
				for c, v in ((c, linha[c]) for c, _n in r.COLUNAS_CPF)
			]
		)
	aba2 = wb.create_sheet("ISS por município")
	aba2.append(["Município", "Base", "ISS retido", "RPAs"])
	for g in iss:
		aba2.append([g["municipio"], float(g["base"]), float(g["iss"]), g["rpas"]])
	aba3 = wb.create_sheet("RPAs")
	aba3.append(
		[
			"Número",
			"CPF",
			"Nome",
			"Pagamento",
			"Bruto",
			"INSS",
			"ISS",
			"IRRF",
			"Ajuste",
			"Pago",
			"INSS empresa",
		]
	)
	for x in rpas:
		aba3.append(
			[
				x["numero"],
				x["cpf"],
				x["nome"],
				r.data_br(x["data_pagamento"]),
				float(x["bruto"]),
				float(x["inss"]),
				float(x["iss"]),
				float(x["irrf"]),
				float(x["ajuste_anterior"]),
				float(x["valor_pago"]),
				float(x["inss_empresa"]),
			]
		)
	if mudancas:
		aba4 = wb.create_sheet("Mudanças")
		aba4.append(["Mudou desde a exportação anterior"])
		for m in mudancas:
			aba4.append([m])
	saida = io.BytesIO()
	wb.save(saida)
	return saida.getvalue()


def _csv(linhas: list[dict]) -> bytes:
	saida = io.StringIO()
	w = csv.writer(saida, delimiter=";", lineterminator="\r\n")
	w.writerow([nome for _c, nome in r.COLUNAS_CPF])
	for linha in linhas:
		w.writerow([r.celula_csv(c, linha[c]) for c, _n in r.COLUNAS_CPF])
	return ("﻿" + saida.getvalue()).encode("utf-8")


@frappe.whitelist()
def exportar(company: str, competencia: str) -> dict:
	"""Arquivo do mês (mês do serviço) para a contabilidade: XLSX (por CPF, ISS por município, RPAs) e CSV por CPF."""
	frappe.only_for(PAPEIS_PAGAR)
	pagos = [
		frappe.get_doc(RPA, n)
		for n in frappe.get_all(
			RPA,
			filters={"company": company, "competencia": competencia, "situacao": r.PAGO},
			pluck="name",
			order_by="numero asc",
		)
	]
	if not pagos:
		frappe.throw(_("Nenhum RPA pago em {0} na empresa.").format(competencia))
	rpas = [_linha_do_rpa(x) for x in pagos]
	linhas = r.linhas_por_cpf(rpas)
	anterior = frappe.get_all(
		EXPORTACAO,
		filters={"company": company, "competencia": competencia},
		fields=["rpas"],
		order_by="creation desc",
		limit=1,
	)
	antes = set((anterior[0].rpas or "").split(", ")) - {""} if anterior else set()
	agora = {x.name for x in pagos}
	mudancas = [f"Novo: {n}" for n in sorted(agora - antes)] if anterior else []
	for n in sorted(antes - agora):
		situacao = frappe.db.get_value(RPA, n, "situacao") or "excluído"
		mudancas.append(f"{situacao}: {n}")
	exp = frappe.get_doc(
		{
			"doctype": EXPORTACAO,
			"company": company,
			"competencia": competencia,
			"cpfs": len(linhas),
			"total_bruto": _f(sum((x["bruto"] for x in rpas), Decimal(0))),
			"total_custo": _f(sum((x["bruto"] + x["inss_empresa"] for x in rpas), Decimal(0))),
			"rpas": ", ".join(sorted(agora)),
			"mudancas": "\n".join(mudancas) or None,
		}
	).insert(ignore_permissions=True)
	urls = {}
	for campo, nome, conteudo in (
		(
			"arquivo_xlsx",
			f"rpa-{competencia}-{exp.name}.xlsx",
			_xlsx(linhas, r.iss_por_municipio(rpas), rpas, mudancas),
		),
		("arquivo_csv", f"rpa-{competencia}-{exp.name}.csv", _csv(linhas)),
	):
		arquivo = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": nome,
				"attached_to_doctype": EXPORTACAO,
				"attached_to_name": exp.name,
				"attached_to_field": campo,
				"is_private": 1,
				"content": conteudo,
			}
		).insert(ignore_permissions=True)
		exp.db_set(campo, arquivo.file_url)
		urls[campo] = arquivo.file_url
	for x in pagos:
		x.db_set("exportado_em", now_datetime(), update_modified=False)
	return {"exportacao": exp.name, **urls, "cpfs": len(linhas), "mudancas": mudancas}


# ------------------------------------------------------------------ painel (aba Pagamentos)


@frappe.whitelist()
def painel(company: str, competencia: str | None = None) -> dict:
	frappe.only_for(PAPEIS_PAGAR)
	por_prestador: dict[str, dict] = {}
	for p in _plantoes_livres(company):
		g = por_prestador.setdefault(
			p.prestador, {"prestador": p.prestador, "nome": p.prestador_nome, "plantoes": [], "total": 0.0}
		)
		g["plantoes"].append(
			{
				"name": p.name,
				"data": str(p.data),
				"valor": _f(p.valor),
				"competencia": r.competencia(getdate(p.data)),
			}
		)
		g["total"] += _f(p.valor)
	# os que estão em andamento (qualquer mês) e todos os da competência escolhida
	rpas = frappe.get_all(
		RPA,
		filters={"company": company},
		or_filters={"situacao": ["in", [r.PREVIA, r.AGUARDANDO]], "competencia": competencia or "-"},
		fields=[
			"name",
			"numero",
			"situacao",
			"prestador_nome",
			"competencia",
			"bruto",
			"inss",
			"iss",
			"irrf",
			"ajuste_anterior",
			"liquido",
			"valor_pago",
			"diferenca_proximo",
			"data_prevista",
			"data_pagamento",
			"pdf",
			"confirmado_em",
			"aviso",
			"memoria",
		],
		order_by="modified desc",
		limit=500,
	)
	saida_rpas = []
	for x in rpas:
		falta = ""
		if x.situacao == r.PREVIA and x.memoria and '"falta"' in x.memoria:
			falta = json.loads(x.memoria).get("falta") or ""
		saida_rpas.append(
			{
				**{
					k: x[k]
					for k in ("name", "numero", "situacao", "prestador_nome", "competencia", "pdf", "aviso")
				},
				**{
					k: _f(x[k])
					for k in (
						"bruto",
						"inss",
						"iss",
						"irrf",
						"ajuste_anterior",
						"liquido",
						"valor_pago",
						"diferenca_proximo",
					)
				},
				"data_prevista": str(x.data_prevista or ""),
				"data_pagamento": str(x.data_pagamento or ""),
				"confirmado": bool(x.confirmado_em),
				"falta": falta,
			}
		)
	pendentes = frappe.get_all(
		RPA,
		filters={
			"company": company,
			"situacao": r.PAGO,
			"diferenca_proximo": ["!=", 0],
			"diferenca_usada_em": ["is", "not set"],
		},
		fields=["name", "numero", "prestador_nome", "diferenca_proximo"],
	)
	return {
		"faltas_tabela": faltas(),
		"para_consolidar": list(por_prestador.values()),
		"rpas": saida_rpas,
		"diferencas": [{**x, "diferenca_proximo": _f(x.diferenca_proximo)} for x in pendentes],
		"pode_consolidar": bool({"System Manager", "RH Ponto"} & set(frappe.get_roles()))
		or frappe.session.user == "Administrator",
	}
