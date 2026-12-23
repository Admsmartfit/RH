"""Consignados do Crédito do Trabalhador para a contabilidade (docs/prd_consignados_mensais_para_contabilidade.md).

- Busca na API da Dataprev com o certificado A1 que já está na Configuracao eSocial de cada empresa (uma consulta
  por raiz de CNPJ: matriz e filiais vêm juntas); contingência pelo arquivo do Portal Emprega Brasil.
- Uma `Remessa Consignado` por competência e um `Item Consignado Colaborador` por contrato (upsert por
  cpf + contrato; a observação do RH é preservada; contrato que deixou de vir é removido).
- Regra pura em `engine/consignados.py`; cliente puro em `integrations/dataprev/`.
- Só RH Ponto e System Manager (o sócio e os gestores não veem: dado de empréstimo pessoal, LGPD).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import cint, getdate, now_datetime

from hrms_secullum_brasil.engine import consignados as cg
from hrms_secullum_brasil.engine.comunicacao import nome_proprio
from hrms_secullum_brasil.integrations.dataprev.client import (
	HOMOLOGACAO,
	PRODUCAO,
	ClienteCreditoTrabalhador,
	ConfigDataprev,
	DataprevError,
	DataprevRespostaError,
)
from hrms_secullum_brasil.integrations.dataprev.mock import ClienteCreditoTrabalhadorMock

PAPEIS = ("System Manager", "RH Ponto")
REMESSA = "Remessa Consignado"
ITEM = "Item Consignado Colaborador"
CONFIG = "Configuracao eSocial"
API, ARQUIVO = "API Certificado Digital", "Arquivo Portal Emprega Brasil"


def _exigir() -> None:
	from hrms_secullum_brasil.utils.acesso import somente_leitura

	frappe.only_for(PAPEIS)
	if somente_leitura():
		frappe.throw(_("Os consignados são só do RH."), frappe.PermissionError)


# ------------------------------------------------------------------ empresas e certificado


def _cnpj(company: str) -> str:
	return cg.so_digitos(frappe.get_cached_value("Company", company, "tax_id"))


def _empresas_com_certificado() -> list[str]:
	return frappe.get_all(CONFIG, filters={"certificado": ["is", "set"]}, pluck="name", order_by="name")


def _por_raiz(empresas: list[str]) -> dict[str, list[str]]:
	grupos: dict[str, list[str]] = defaultdict(list)
	for e in empresas:
		grupos[cg.raiz_cnpj(_cnpj(e))].append(e)
	return dict(grupos)


def _cliente(company: str):
	mock = getattr(frappe.flags, "consignado_mock", None)
	if mock is not None:
		return mock
	cfg = frappe.get_doc(CONFIG, company)
	if cint(cfg.modo_teste):
		return ClienteCreditoTrabalhadorMock()
	from hrms_secullum_brasil.ingestion.esocial import certificado_da

	cert = certificado_da(cfg)
	if cert.vencido():
		frappe.throw(_("O certificado venceu em {0:%d/%m/%Y}.").format(cert.valido_ate))
	ambiente = HOMOLOGACAO if cfg.ambiente == "Produção restrita" else PRODUCAO
	return ClienteCreditoTrabalhador(ConfigDataprev(_cnpj(company), ambiente=ambiente), cert)


# ------------------------------------------------------------------ colaborador do CPF


def _colaboradores(cpfs: set[str]) -> dict[str, frappe._dict]:
	"""CPF → Employee (o ativo primeiro; senão o desligado mais recente)."""
	if not cpfs:
		return {}
	formatos = list(cpfs) + [cg.formatar_cpf(c) for c in cpfs]
	saida: dict[str, frappe._dict] = {}
	for e in frappe.get_all(
		"Employee",
		filters={"cpf": ["in", formatos]},
		fields=["name", "employee_name", "company", "cpf", "status", "relieving_date"],
		order_by="relieving_date asc",
	):
		cpf = cg.so_digitos(e.cpf).zfill(11)
		atual = saida.get(cpf)
		if atual is None or atual.status != "Active":
			saida[cpf] = e
	return saida


def _afastamentos(employees: list[str], inicio: date, fim: date) -> dict[str, tuple]:
	from hrms_secullum_brasil.payroll_handoff.conferencia_esocial import _afastamentos as ler

	return {
		emp: tuple(("ferias" if a.tipo == "ferias" else "afastamento", a.inicio, a.fim) for a in lista)
		for emp, lista in ler(employees, inicio, fim).items()
	}


def _empresa_da_linha(c: cg.Contrato, emp, grupo: list[str]) -> str:
	if c.cnpj_estabelecimento:
		for e in grupo:
			if _cnpj(e) == c.cnpj_estabelecimento:
				return e
	if emp and emp.company in grupo:
		return emp.company
	matriz = [e for e in grupo if _cnpj(e)[8:12] == "0001"]
	return (matriz or grupo)[0]


# ------------------------------------------------------------------ gravação


def _remessa(competencia: str):
	if frappe.db.exists(REMESSA, competencia):
		return frappe.get_doc(REMESSA, competencia)
	return frappe.get_doc({"doctype": REMESSA, "competencia": competencia})


def _anteriores(competencia: str) -> dict:
	"""(cpf, contrato) → (valor, nome, empresa) do mês anterior; vazio se o mês anterior não foi consultado."""
	anterior = cg.mes_anterior(competencia)
	return {
		(x.cpf, x.numero_contrato): (Decimal(str(x.valor_parcela)), x.nome_colaborador, x.empresa)
		for x in frappe.get_all(
			ITEM,
			filters={"competencia": anterior},
			fields=["cpf", "numero_contrato", "valor_parcela", "nome_colaborador", "empresa"],
		)
	}


def gravar(competencia: str, contratos: dict[str, list[cg.Contrato]], origem: str, log: list[str]) -> dict:
	"""`contratos`: raiz do CNPJ consultada → contratos. Só as raízes consultadas são substituídas."""
	competencia = cg.competencia_iso(competencia)
	inicio, fim = cg.limites(competencia)
	remessa = _remessa(competencia)
	remessa.data_hora_consulta = now_datetime()
	remessa.consultado_por = frappe.session.user
	remessa.origem_dados = origem
	agora = f"{now_datetime():%d/%m/%Y %H:%M}"
	remessa.log_execucao = "\n".join([*(f"[{agora}] {x}" for x in log), remessa.log_execucao or ""]).strip()
	remessa.save(ignore_permissions=True)

	todos = [c for lista in contratos.values() for c in lista]
	emps = _colaboradores({c.cpf for c in todos})
	afast = _afastamentos([e.name for e in emps.values()], inicio, fim)
	anteriores = {k: v[0] for k, v in _anteriores(competencia).items()}
	grupos = {
		raiz: [e for e in frappe.get_all("Company", pluck="name") if cg.raiz_cnpj(_cnpj(e)) == raiz]
		for raiz in contratos
	}

	existentes = {
		(x.cpf, x.numero_contrato): x
		for x in frappe.get_all(
			ITEM,
			filters={"competencia": competencia, "cnpj_raiz": ["in", list(contratos) or [""]]},
			fields=["name", "cpf", "numero_contrato", "observacao_rh"],
		)
	}
	novos = set()
	for raiz, lista in contratos.items():
		for c in lista:
			emp = emps.get(c.cpf)
			situacoes = cg.situacoes_do_colaborador(
				competencia,
				emp.name if emp else None,
				getdate(emp.relieving_date) if emp and emp.relieving_date else None,
				afast.get(emp.name, ()) if emp else (),
			)
			(linha,) = cg.comparar([cg.Linha(c, "", emp.name if emp else None, "", situacoes)], anteriores)
			valores = {
				"remessa": remessa.name,
				"competencia": competencia,
				"empresa": _empresa_da_linha(c, emp, grupos.get(raiz) or [""]) or None,
				"cnpj_estabelecimento": c.cnpj_estabelecimento,
				"cnpj_raiz": raiz,
				"colaborador": emp.name if emp else None,
				"nome_colaborador": nome_proprio(emp.employee_name if emp else c.nome) or c.cpf,
				"cpf": c.cpf,
				"matricula_esocial": c.matricula,
				"codigo_banco": c.codigo_banco,
				"nome_banco": c.nome_banco,
				"numero_contrato": c.contrato,
				"numero_parcela": c.numero_parcela,
				"total_parcelas": c.total_parcelas,
				"inicio_desconto": c.inicio_desconto,
				"fim_desconto": c.fim_desconto,
				"valor_parcela": c.valor_parcela,
				"situacao_colaborador": "\n".join(situacoes),
				"mudanca": linha.mudanca,
				"valor_anterior": linha.valor_anterior,
			}
			atual = existentes.get(c.chave)
			if atual:
				doc = frappe.get_doc(ITEM, atual.name)
				doc.update(valores)
				doc.save(ignore_permissions=True)
			else:
				frappe.get_doc({"doctype": ITEM, **valores}).insert(ignore_permissions=True)
			novos.add(c.chave)
	for chave, x in existentes.items():
		if chave not in novos:  # quitado, portado ou fim do vínculo antes do lote oficial
			frappe.delete_doc(ITEM, x.name, ignore_permissions=True, force=True)

	_totais(remessa)
	return {"total_contratos": remessa.qtd_contratos, "valor_total": remessa.valor_total_competencia}


def _totais(remessa) -> None:
	itens = frappe.get_all(
		ITEM, filters={"competencia": remessa.competencia}, fields=["valor_parcela", "cnpj_raiz"]
	)
	remessa.qtd_contratos = len(itens)
	remessa.valor_total_competencia = sum((Decimal(str(x.valor_parcela)) for x in itens), Decimal("0.00"))
	remessa.qtd_empresas_consultadas = len({x.cnpj_raiz for x in itens})
	remessa.save(ignore_permissions=True)


# ------------------------------------------------------------------ endpoints


def _lista_empresas(empresas) -> list[str]:
	if isinstance(empresas, str):
		empresas = frappe.parse_json(empresas) if empresas.startswith("[") else [empresas]
	return [e for e in (empresas or []) if e]


@frappe.whitelist(methods=["POST"])
def sincronizar_consignados_certificado(competencia: str, empresas=None) -> dict:
	"""Consulta a Dataprev por raiz de CNPJ. Empresa com problema (certificado, procuração, fora do ar) não para as
	outras: vai para `falhas` com o motivo."""
	_exigir()
	competencia = cg.competencia_iso(competencia)
	escolhidas = _lista_empresas(empresas)
	com_cert = _empresas_com_certificado()
	alvo = [e for e in escolhidas if e in com_cert] if escolhidas else com_cert
	sucesso, falhas, log = [], [], []
	for e in escolhidas:
		if e not in com_cert:
			falhas.append({"empresa": e, "motivo": _("Sem certificado na Configuração eSocial.")})
	contratos: dict[str, list[cg.Contrato]] = {}
	for raiz, grupo in _por_raiz(alvo).items():
		nome = ", ".join(grupo)
		if len(raiz) != 8:
			falhas.append({"empresa": nome, "motivo": _("Cadastre o CNPJ da empresa (campo Tax ID).")})
			continue
		try:
			dados = _cliente(grupo[0]).dados_consignacoes(cg.competencia_api(competencia))
			lista = cg.ler_lista(dados, competencia)
		except DataprevRespostaError as exc:
			motivo = cg.MENSAGENS.get(exc.codigo) or exc.mensagem
			falhas.append({"empresa": nome, "motivo": motivo, "codigo": exc.codigo})
			log.append(f"{nome}: {motivo}")
			continue
		except (DataprevError, ValueError, frappe.ValidationError) as exc:
			motivo = str(exc)
			frappe.clear_messages()
			falhas.append({"empresa": nome, "motivo": motivo})
			log.append(f"{nome}: {motivo}")
			continue
		contratos[raiz] = lista
		texto = (
			f"{nome}: consulta realizada com sucesso — {len(lista)} contrato(s)."
			if lista
			else f"{nome}: consulta realizada com sucesso — 0 empréstimos consignados para desconto neste mês."
		)
		sucesso.append({"empresa": nome, "contratos": len(lista)})
		log.append(texto)
	totais = gravar(competencia, contratos, API, log) if contratos or log else {}
	return {"sucesso": sucesso, "falhas": falhas, **totais}


@frappe.whitelist(methods=["POST"])
def importar_arquivo_emprega_brasil(competencia: str, empresa: str | None = None) -> dict:
	"""Contingência: o arquivo baixado no Portal Emprega Brasil (.json/.csv). O arquivo não é guardado."""
	_exigir()
	competencia = cg.competencia_iso(competencia)
	arquivo = (frappe.request.files or {}).get("arquivo") if frappe.request else None
	if arquivo is None:
		frappe.throw(_("Escolha o arquivo baixado do Portal Emprega Brasil."))
	return importar_conteudo(competencia, arquivo.stream.read(), arquivo.filename or "", empresa)


def importar_conteudo(competencia: str, conteudo: bytes, nome: str, empresa: str | None = None) -> dict:
	try:
		lista = cg.ler_arquivo(conteudo, nome, competencia)
	except ValueError as exc:
		frappe.throw(str(exc))
	padrao = cg.raiz_cnpj(_cnpj(empresa)) if empresa else ""
	conhecidas = {cg.raiz_cnpj(_cnpj(e)) for e in frappe.get_all("Company", pluck="name")}
	contratos: dict[str, list[cg.Contrato]] = defaultdict(list)
	for c in lista:
		raiz = cg.raiz_cnpj(c.cnpj_empregador) or padrao
		if not raiz:
			frappe.throw(_("O arquivo não traz o CNPJ do empregador: escolha a empresa antes de importar."))
		if raiz not in conhecidas:
			frappe.throw(_("O arquivo é de um CNPJ ({0}) que não está cadastrado no sistema.").format(raiz))
		contratos[raiz].append(c)
	log = [f"Arquivo {nome}: {len(lista)} contrato(s)."]
	return {"importados": len(lista), **gravar(competencia, dict(contratos), ARQUIVO, log)}


def _itens(competencia: str, empresa: str | None = None) -> list:
	filtros = {"competencia": cg.competencia_iso(competencia)}
	if empresa:
		filtros["empresa"] = empresa
	return frappe.get_all(
		ITEM, filters=filtros, fields=["*"], order_by="empresa, nome_colaborador, numero_contrato"
	)


def _linha(x) -> cg.Linha:
	c = cg.Contrato(
		cpf=x.cpf,
		contrato=x.numero_contrato,
		codigo_banco=x.codigo_banco or "",
		nome_banco=x.nome_banco or "",
		valor_parcela=cg.dinheiro(x.valor_parcela),
		matricula=x.matricula_esocial or "",
		total_parcelas=cint(x.total_parcelas),
		numero_parcela=cint(x.numero_parcela),
	)
	return cg.Linha(
		c,
		x.empresa or "",
		x.colaborador,
		x.nome_colaborador,
		tuple(s for s in (x.situacao_colaborador or "").split("\n") if s),
		x.mudanca or "",
		cg.dinheiro(x.valor_anterior) if x.valor_anterior else None,
		x.observacao_rh or "",
	)


@frappe.whitelist()
def listar_consignados(
	competencia: str | None = None, empresa: str | None = None, busca: str | None = None
) -> dict:
	_exigir()
	hoje = getdate()
	competencia = cg.competencia_iso(competencia) if competencia else cg.competencia_sugerida(hoje)
	itens = _itens(competencia, empresa)
	if busca:
		b = busca.strip().lower()
		digitos = cg.so_digitos(b)
		itens = [
			x
			for x in itens
			if b in (x.nome_colaborador or "").lower()
			or b in (x.nome_banco or "").lower()
			or (digitos and (digitos in x.cpf or digitos == x.codigo_banco))
		]
	linhas = [_linha(x) for x in itens]
	por_cpf = cg.contratos_por_cpf(linhas)
	r = cg.resumo(linhas)
	empresa_de = {}
	anteriores = _anteriores(competencia)
	encerrados = [
		e
		for e in cg.encerrados([_linha(x) for x in _itens(competencia)], anteriores)
		if not empresa or e.empresa == empresa
	]
	remessa = frappe.db.get_value(
		REMESSA,
		competencia,
		["data_hora_consulta", "origem_dados", "log_execucao", "entregue_em"],
		as_dict=True,
	)
	grupos = []
	for g in cg.agrupar(linhas):
		cnpj = empresa_de.setdefault(g.empresa, _cnpj(g.empresa) if g.empresa else "")
		grupos.append(
			{
				"empresa": g.empresa,
				"cnpj": cg.formatar_cnpj(cnpj),
				"contratos": len(g.linhas),
				"colaboradores": g.colaboradores,
				"total": float(g.total),
				"linhas": [
					{
						"name": x.name,
						"colaborador": x.colaborador,
						"nome": x.nome_colaborador,
						"cpf": cg.formatar_cpf(x.cpf),
						"matricula": x.matricula_esocial,
						"banco": f"{x.codigo_banco} - {x.nome_banco}" if x.nome_banco else x.codigo_banco,
						"contrato": x.numero_contrato,
						"parcela": lin.contrato.parcela,
						"valor": float(x.valor_parcela),
						"qtd_contratos_cpf": por_cpf[x.cpf][0],
						"total_cpf": float(por_cpf[x.cpf][1]),
						"situacoes": list(lin.situacoes),
						"mudanca": x.mudanca,
						"valor_anterior": float(x.valor_anterior) if x.mudanca == cg.VALOR_MUDOU else None,
						"observacao": x.observacao_rh or "",
					}
					for x, lin in ((x, _linha(x)) for x in itens if (x.empresa or "") == g.empresa)
				],
			}
		)
	return {
		"competencia": competencia,
		"aviso_calendario": cg.AVISO_ANTES_DO_DIA_21 if cg.antes_da_liberacao(competencia, hoje) else "",
		"resumo": {**r, "total": float(r["total"])},
		"grupos": grupos,
		"encerrados": [
			{
				"nome": e.nome,
				"cpf": cg.formatar_cpf(e.cpf),
				"contrato": e.contrato,
				"empresa": e.empresa,
				"valor": float(e.valor_anterior),
			}
			for e in encerrados
		],
		"ultima": remessa,
		"empresas": _situacao_certificados(),
	}


def _situacao_certificados() -> list[dict]:
	saida = []
	for nome in frappe.get_all("Company", pluck="name", order_by="name"):
		info = {"empresa": nome, "certificado": False, "aviso": ""}
		if frappe.db.exists(CONFIG, nome) and frappe.db.get_value(CONFIG, nome, "certificado"):
			info["certificado"] = True
			validade = frappe.db.get_value(CONFIG, nome, "certificado_validade")
			if validade and getdate(validade) < getdate():
				info["aviso"] = _("Certificado vencido em {0}").format(getdate(validade).strftime("%d/%m/%Y"))
		else:
			info["aviso"] = _("Sem certificado (Configuração eSocial)")
		saida.append(info)
	return saida


@frappe.whitelist(methods=["POST"])
def salvar_observacao_item(item_name: str, observacao: str | None = None) -> dict:
	_exigir()
	frappe.db.set_value(ITEM, item_name, "observacao_rh", (observacao or "").strip()[:500])
	return {"ok": True}


def _marcar_entregue(competencia: str) -> None:
	if frappe.db.exists(REMESSA, competencia):
		frappe.db.set_value(
			REMESSA, competencia, {"entregue_em": now_datetime(), "entregue_por": frappe.session.user}
		)


TEMPLATE = """
<style>
 body { font-family: Arial, Helvetica, sans-serif; font-size: 10px; color: #111; }
 h1 { font-size: 14px; margin: 0 0 2px; } .sub { color: #444; margin-bottom: 10px; }
 h2 { font-size: 12px; margin: 14px 0 4px; border-bottom: 1.5px solid #111; padding-bottom: 2px; }
 table { width: 100%; border-collapse: collapse; } th, td { padding: 3px 4px; border-bottom: 1px solid #ccc; text-align: left; vertical-align: top; }
 td { font-size: 10px; } th { background: #eee; font-size: 9px; text-transform: uppercase; } .r { text-align: right; white-space: nowrap; }
 .nota { font-size: 9px; color: #333; padding-left: 14px; } .sub-total td { font-weight: bold; border-top: 1.5px solid #111; }
 .quebra { page-break-before: always; } .geral { margin-top: 16px; border: 1.5px solid #111; padding: 6px; font-size: 11px; }
 .assin td { border: none; padding-top: 36px; text-align: center; width: 50%; }
</style>
<h1>Relação mensal de empréstimos consignados (Crédito do Trabalhador — rubrica eSocial 9253)</h1>
<div class="sub">Competência de desconto: <b>{{ competencia }}</b> · Extraído em {{ extraido }} · Fonte: {{ fonte }}</div>
{% for g in grupos %}
<div class="{{ 'quebra' if quebrar and not loop.first else '' }}">
<h2>{{ g.empresa }} — CNPJ {{ g.cnpj }}</h2>
<table>
 <thead><tr><th>Colaborador</th><th>CPF</th><th>Matrícula</th><th>Banco (IF)</th><th>Nº contrato</th><th>Parc.</th><th class="r">Valor (R$)</th></tr></thead>
 <tbody>
 {% for x in g.linhas %}
 <tr><td>{{ x.nome }}</td><td>{{ x.cpf }}</td><td>{{ x.matricula or "" }}</td><td>{{ x.banco }}</td><td>{{ x.contrato }}</td><td>{{ x.parcela }}</td><td class="r">{{ x.valor_txt }}</td></tr>
 {% if x.ultimo_do_cpf and x.qtd_contratos_cpf > 1 %}<tr><td colspan="7" class="nota">↳ Possui {{ x.qtd_contratos_cpf }} contratos nesta competência (total {{ x.total_cpf_txt }}). Lançar cada contrato separado.</td></tr>{% endif %}
 {% for s in x.situacoes %}<tr><td colspan="7" class="nota">↳ Atenção: {{ s }}</td></tr>{% endfor %}
 {% if x.observacao %}<tr><td colspan="7" class="nota">↳ Obs. RH: {{ x.observacao }}</td></tr>{% endif %}
 {% endfor %}
 <tr class="sub-total"><td colspan="6">Subtotal da empresa ({{ g.colaboradores }} colaborador(es) / {{ g.contratos }} contrato(s))</td><td class="r">{{ g.total_txt }}</td></tr>
 </tbody>
</table>
</div>
{% endfor %}
{% if not grupos %}<p>Nenhum contrato de consignado para descontar nesta competência.</p>{% endif %}
{% if encerrados %}
<h2>Contratos do mês anterior que não vieram nesta competência (não descontar)</h2>
<table><tbody>{% for e in encerrados %}<tr><td>{{ e.nome }}</td><td>{{ e.cpf }}</td><td>{{ e.contrato }}</td><td>{{ e.empresa }}</td><td class="r">antes {{ e.valor_txt }}</td></tr>{% endfor %}</tbody></table>
{% endif %}
<div class="geral">Resumo geral da competência {{ competencia }} — Empresas com desconto: <b>{{ resumo.empresas }}</b> · Contratos: <b>{{ resumo.contratos }}</b> · <b>TOTAL GERAL: {{ total_txt }}</b></div>
<p style="font-size:9px;margin-top:8px">Valores nominais das parcelas informados pela plataforma Crédito do Trabalhador (Portaria MTE nº 435/2025).
Cabe ao processamento da folha aplicar o limite legal de 35% da remuneração disponível e escriturar no eSocial com a natureza
de rubrica 9253, informando a instituição financeira (instFinanc) e o número do contrato (nrDoc) de cada linha.</p>
<table class="assin"><tr><td>_______________________________<br>Responsável RH (envio)</td><td>_______________________________<br>Recebido pela contabilidade</td></tr></table>
"""


def _contexto(competencia: str, empresa: str | None, quebrar: bool) -> dict:
	dados = listar_consignados(competencia, empresa)
	for g in dados["grupos"]:
		g["total_txt"] = cg.brl(g["total"])
		vistos = defaultdict(int)
		for x in g["linhas"]:
			vistos[x["cpf"]] += 1
			x["valor_txt"] = cg.brl(x["valor"])
			x["total_cpf_txt"] = cg.brl(x["total_cpf"])
			x["ultimo_do_cpf"] = vistos[x["cpf"]] == x["qtd_contratos_cpf"]
	for e in dados["encerrados"]:
		e["valor_txt"] = cg.brl(e["valor"])
	ultima = dados["ultima"] or {}
	return {
		**dados,
		"competencia": cg.competencia_br(dados["competencia"]),
		"extraido": f"{getdate(ultima.get('data_hora_consulta')):%d/%m/%Y}"
		if ultima.get("data_hora_consulta")
		else "-",
		"fonte": "Base oficial MTE/Dataprev (e-CNPJ)"
		if ultima.get("origem_dados") == API
		else "Arquivo do Portal Emprega Brasil",
		"total_txt": cg.brl(dados["resumo"]["total"]),
		"quebrar": quebrar,
	}


@frappe.whitelist()
def gerar_pdf_contabilidade(competencia: str, empresa: str | None = None, quebrar: int | str = 0):
	from frappe.utils.pdf import get_pdf

	_exigir()
	competencia = cg.competencia_iso(competencia)
	html = frappe.render_template(TEMPLATE, _contexto(competencia, empresa or None, bool(cint(quebrar))))
	_marcar_entregue(competencia)
	frappe.local.response.filename = f"consignados-{competencia}.pdf"
	frappe.local.response.filecontent = get_pdf(html)
	frappe.local.response.type = "pdf"


@frappe.whitelist()
def exportar_csv_contabilidade(competencia: str, empresa: str | None = None):
	_exigir()
	competencia = cg.competencia_iso(competencia)
	linhas = [_linha(x) for x in _itens(competencia, empresa or None)]
	cnpjs = {x.empresa: _cnpj(x.empresa) for x in linhas if x.empresa}
	_marcar_entregue(competencia)
	frappe.local.response.filename = f"consignados-{competencia}.csv"
	frappe.local.response.filecontent = cg.csv_contabilidade(linhas, cnpjs)
	frappe.local.response.type = "download"


# ------------------------------------------------------------------ tarefa do dia 21


def pendente_do_mes(hoje: date | None = None) -> list:
	"""A partir do dia 21: a competência do mês ainda não foi consultada ou o PDF/planilha não foi baixado."""
	hoje = getdate(hoje or getdate())
	if hoje.day < cg.DIA_LIBERACAO or not _empresas_com_certificado():
		return []
	competencia = cg.competencia_iso(hoje)
	entregue = frappe.db.get_value(REMESSA, competencia, "entregue_em")
	if entregue:
		return []
	return [
		(
			None,
			f"Consignados de {cg.competencia_br(competencia)} para a contabilidade",
			hoje.replace(day=cg.DIA_LIBERACAO),
		)
	]
