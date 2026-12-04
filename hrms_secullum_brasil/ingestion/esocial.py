"""Busca dos eventos do eSocial com o certificado A1 da empresa (docs/PRD-conferencia-folha-esocial.md).

Só leitura (consulta e download): nada é transmitido ao governo. O cliente puro fica em `integrations/esocial/`.
- Periódicos (S-1200, S-1210, S-3000) pela consulta do empregador, por competência;
- não periódicos (S-2200, S-2206, S-2230, S-2299) pela consulta do trabalhador, por CPF;
- idempotente pelo Id do evento (`Evento eSocial`); o CID e os dados do atestado nunca são gravados.
"""

import json
from datetime import date, datetime, timedelta

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime
from lxml import etree

from hrms_secullum_brasil.integrations.esocial import assinatura, regras
from hrms_secullum_brasil.integrations.esocial import xml_seguro as x
from hrms_secullum_brasil.integrations.esocial.client import (
	PRODUCAO,
	RESTRITA,
	ClienteESocial,
	ConfigESocial,
	ESocialError,
	ESocialRespostaError,
)
from hrms_secullum_brasil.integrations.esocial.eventos import ler_evento
from hrms_secullum_brasil.integrations.esocial.mock import ClienteESocialMock

CONFIG = "Configuracao eSocial"
EVENTO = "Evento eSocial"
# o que nunca é gravado (LGPD): atestado, CID, médico emitente
SENSIVEIS = frozenset({"infoAtestado", "codCID", "emitente", "nmEmit", "ideOC", "nrOC", "ufOC", "infoCessao"})

_MOCKS: dict[str, ClienteESocialMock] = {}


def tornar_privado(url: str, doc=None) -> None:
	"""O certificado é sempre arquivo privado (o Attach do Desk sobe público se a pessoa não marcar)."""
	nome = frappe.db.get_value("File", {"file_url": url}, "name")
	if not nome:
		return
	arquivo = frappe.get_doc("File", nome)
	if not arquivo.is_private:
		arquivo.is_private = 1
		arquivo.save(ignore_permissions=True)
		if doc is not None:
			doc.certificado = arquivo.file_url


def certificado_da(cfg) -> assinatura.Certificado:
	nome = frappe.db.get_value("File", {"file_url": cfg.certificado}, "name")
	if not nome:
		frappe.throw(_("Arquivo do certificado não encontrado."))
	conteudo = frappe.get_doc("File", nome).get_content()
	senha = cfg.senha_certificado
	if not senha or set(str(senha)) == {"*"}:
		senha = cfg.get_password("senha_certificado", raise_exception=False) or ""
	try:
		return assinatura.carregar_pfx(conteudo, senha)
	except assinatura.CertificadoError as exc:
		frappe.throw(str(exc))


def cliente(company: str):
	cfg = frappe.get_doc(CONFIG, company)
	if cfg.modo_teste or getattr(frappe.flags, "esocial_mock", None) is not None:
		mock = getattr(frappe.flags, "esocial_mock", None)
		if mock is not None:
			return mock
		return _MOCKS.setdefault(company, ClienteESocialMock())
	cnpj = frappe.db.get_value("Company", company, "tax_id") or ""
	if len("".join(c for c in cnpj if c.isdigit())) < 8:
		frappe.throw(_("Cadastre o CNPJ da empresa {0} (campo Tax ID).").format(company))
	return ClienteESocial(
		ConfigESocial(cnpj, ambiente=RESTRITA if cfg.ambiente == "Produção restrita" else PRODUCAO),
		certificado_da(cfg),
	)


def sem_dados_sensiveis(conteudo: bytes) -> str:
	"""O XML do evento sem o atestado/CID (LGPD), como texto."""
	raiz = x.ler(conteudo)
	for no in [n for n in raiz.iter() if x.local(n) in SENSIVEIS]:
		pai = no.getparent()
		if pai is not None:
			pai.remove(no)
	return etree.tostring(raiz, encoding="unicode")


def gravar(company: str, conteudo: bytes) -> str | None:
	"""Grava o evento (uma vez por Id). Devolve o nome do registro novo, ou None se já existia ou não serve."""
	evento = ler_evento(conteudo)
	if evento is None or not evento.id or frappe.db.exists(EVENTO, {"id_evento": evento.id}):
		return None
	doc = frappe.get_doc(
		{
			"doctype": EVENTO,
			"company": company,
			"tipo": evento.tipo,
			"cpf": evento.cpf,
			"competencia": evento.competencia,
			"data_evento": evento.data,
			"id_evento": evento.id,
			"recibo": evento.recibo,
			"retificacao": int(evento.retificacao),
			"recibo_retificado": evento.recibo_retificado,
			"baixado_em": now_datetime(),
			"xml": sem_dados_sensiveis(conteudo),
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _ja_baixados(ids) -> set:
	lista = [i for i in ids if i]
	if not lista:
		return set()
	return set(frappe.get_all(EVENTO, filters={"id_evento": ["in", lista]}, pluck="id_evento"))


def cpfs_da_competencia(company: str, inicio: date, fim: date) -> list[tuple[str, date | None, date | None]]:
	"""(CPF, admissão, desligamento) de quem esteve na empresa no período."""
	saida = []
	for emp in frappe.get_all(
		"Employee",
		filters={"company": company, "date_of_joining": ["<=", fim]},
		or_filters=[["relieving_date", "is", "not set"], ["relieving_date", ">=", inicio]],
		fields=["cpf", "date_of_joining", "relieving_date"],
	):
		cpf = "".join(c for c in str(emp.cpf or "") if c.isdigit())
		if len(cpf) == 11:
			saida.append(
				(
					cpf,
					getdate(emp.date_of_joining) if emp.date_of_joining else None,
					getdate(emp.relieving_date) if emp.relieving_date else None,
				)
			)
	return saida


# ------------------------------------------------------------------ marcas e limite diário


def _marcas(company: str) -> dict[str, datetime]:
	texto = frappe.db.get_value(CONFIG, company, "consultas_feitas") or "{}"
	try:
		dados = json.loads(texto)
	except ValueError:
		dados = {}
	return {k: datetime.fromisoformat(v) for k, v in dados.items() if isinstance(v, str)}


def _gravar_marcas(company: str, marcas: dict[str, datetime]) -> None:
	limite = now_datetime() - timedelta(days=400)  # só o último ano interessa
	dados = {k: f"{v:%Y-%m-%dT%H:%M:%S}" for k, v in marcas.items() if v >= limite}
	frappe.db.set_value(CONFIG, company, "consultas_feitas", json.dumps(dados), update_modified=False)


def _chave_uso(cnpj_raiz: str) -> str:
	return f"esocial-acessos:{cnpj_raiz}:{now_datetime():%Y-%m-%d}"


TETO_PADRAO = 3  # acessos por dia por empresa (RH, 04/12/2026): o resto dos 10 fica para a contabilidade


def teto_da_empresa(company: str) -> int:
	valor = frappe.db.get_value(CONFIG, company, "acessos_por_dia")
	valor = TETO_PADRAO if valor is None else int(valor)
	return max(0, min(valor, regras.LIMITE_DIARIO))


def _chave_empresa(company: str) -> str:
	return f"esocial-acessos-empresa:{company}:{now_datetime():%Y-%m-%d}"


def acessos_da_empresa_hoje(company: str) -> int:
	return int(frappe.cache.get_value(_chave_empresa(company)) or 0)


def orcamento_de_hoje(company: str) -> int:
	"""Quantos acessos o programa ainda pode usar hoje: o teto da empresa e, por segurança, os 10 do eSocial."""
	raiz = _cnpj_raiz(company)
	return max(
		0,
		min(
			teto_da_empresa(company) - acessos_da_empresa_hoje(company),
			regras.LIMITE_DIARIO - acessos_hoje(raiz),
		),
	)


def acessos_hoje(cnpj_raiz: str) -> int:
	return int(frappe.cache.get_value(_chave_uso(cnpj_raiz)) or 0)


def _contar_acesso(cnpj_raiz: str, quantos: int = 1, company: str | None = None) -> None:
	frappe.cache.set_value(_chave_uso(cnpj_raiz), acessos_hoje(cnpj_raiz) + quantos, expires_in_sec=2 * 86400)
	if company:
		frappe.cache.set_value(
			_chave_empresa(company), acessos_da_empresa_hoje(company) + quantos, expires_in_sec=2 * 86400
		)


def _cnpj_raiz(company: str) -> str:
	return (
		"".join(c for c in (frappe.db.get_value("Company", company, "tax_id") or "") if c.isdigit())[:8]
		or company
	)


def janelas(company: str, competencia: str, inicio: date, fim: date) -> list[list[regras.Janela]]:
	"""As janelas de cada CPF, por prioridade: quem entrou ou saiu no mês primeiro."""
	primeiro, depois = [], []
	for cpf, admissao, desligamento in cpfs_da_competencia(company, inicio, fim):
		lista = regras.janelas_do_cpf(cpf, competencia, admissao, desligamento)
		(primeiro if len(lista) > 1 else depois).append(lista)
	return [[j for lst in primeiro for j in lst], [j for lst in depois for j in lst]]


def pendentes(company: str, competencia: str, inicio: date, fim: date) -> dict[str, set[str]]:
	"""CPF -> janelas ('folha', 'admissao', 'desligamento') ainda não lidas até o fim: o que depende delas espera."""
	marcas = _marcas(company)
	saida: dict[str, set[str]] = {}
	for grupo in janelas(company, competencia, inicio, fim):
		for j in grupo:
			if regras.pendente(j, marcas):
				saida.setdefault(j.cpf, set()).add(j.chave)
	return saida


def buscar(company: str, competencia: str, inicio: date, fim: date) -> dict:
	"""Baixa o que falta da competência seguindo as regras do eSocial (integrations/esocial/regras.py): nada do dia 1
	ao 7, no máximo 10 acessos por dia por empregador, janelas de até 31 dias pela data de recepção e até 50 Ids por
	página/download. O que não cabe hoje fica para os próximos dias (não é erro)."""
	resumo = {"baixados": 0, "consultas": 0, "erros": [], "cpfs_com_erro": [], "bloqueio": None}
	agora = now_datetime()
	bloqueio = regras.motivo_bloqueio(agora)
	raiz = _cnpj_raiz(company)
	cfg_teste = frappe.db.get_value(CONFIG, company, "modo_teste") or getattr(
		frappe.flags, "esocial_mock", None
	)
	if bloqueio and not cfg_teste:
		resumo["bloqueio"] = bloqueio
		return _fechar_resumo(company, competencia, inicio, fim, resumo)
	cli = cliente(company)
	orcamento = orcamento_de_hoje(company)
	marcas = _marcas(company)
	plano = regras.planejar(janelas(company, competencia, inicio, fim), marcas, agora, orcamento)
	ids_por_janela: dict[str, list[str]] = {}
	feitas: dict[str, datetime] = {}
	parar = False
	for consulta in plano:
		j, dt_ini = consulta.janela, consulta.inicio
		ids = []
		while True:
			if orcamento_de_hoje(company) <= 1:  # guarda 1 para o download
				parar = True
				break
			try:
				pagina = cli.consultar_trabalhador_pagina(j.cpf, dt_ini, consulta.fim)
			except ESocialRespostaError as exc:
				_contar_acesso(raiz, company=company)
				if exc.codigo in regras.PARAR_O_DIA:
					resumo["bloqueio"] = _texto_parada(exc)
					parar = True
				else:
					resumo["erros"].append(f"CPF final {j.cpf[-4:]}: {exc}")
					resumo["cpfs_com_erro"].append(j.cpf)
				ids = None
				break
			except ESocialError as exc:
				resumo["bloqueio"] = str(exc)
				parar = True
				ids = None
				break
			_contar_acesso(raiz, company=company)
			resumo["consultas"] += 1
			ids += [i.id for i in pagina.ids]
			if pagina.total > len(pagina.ids) and pagina.ultimo and pagina.ultimo > dt_ini:
				dt_ini = pagina.ultimo  # próxima página (o eSocial devolve 50 por vez)
				continue
			break
		if ids is not None and not parar:
			ids_por_janela[j.marca] = ids
			feitas[j.marca] = consulta.fim
		if parar:
			break
	# download: só os Ids novos, 50 por pedido, enquanto houver acesso
	novos = sorted(
		{i for lst in ids_por_janela.values() for i in lst}
		- _ja_baixados([i for lst in ids_por_janela.values() for i in lst])
	)
	baixados_ok: set[str] = set()
	for lote in regras.lotes(novos):
		if orcamento_de_hoje(company) <= 0:
			break
		try:
			conteudos = cli.baixar(lote)
		except ESocialError as exc:
			_contar_acesso(raiz, company=company)
			resumo["bloqueio"] = _texto_parada(exc) if isinstance(exc, ESocialRespostaError) else str(exc)
			break
		_contar_acesso(raiz, company=company)
		for conteudo in conteudos:
			if gravar(company, conteudo):
				resumo["baixados"] += 1
		baixados_ok |= set(lote)
	# a janela só fica marcada como lida quando todos os Ids dela foram baixados
	for marca, ids in ids_por_janela.items():
		if not (set(ids) - baixados_ok - _ja_baixados(ids)):
			marcas[marca] = feitas[marca]
	_gravar_marcas(company, marcas)
	return _fechar_resumo(company, competencia, inicio, fim, resumo)


def _texto_parada(exc) -> str:
	codigo = getattr(exc, "codigo", "")
	textos = {
		regras.BLOQUEIO_DO_MES: "O eSocial não aceita consultas do dia 1 ao dia 7; a busca volta sozinha no dia 8.",
		regras.LIMITE_DO_DIA: "Os 10 acessos do dia ao eSocial acabaram; a busca continua amanhã sozinha.",
		"407": "O certificado não tem procuração para consultar estes eventos (resposta 407 do eSocial).",
		"411": "O certificado não é do CNPJ da empresa nem de procurador habilitado (resposta 411 do eSocial).",
	}
	return textos.get(codigo, str(exc))


def _fechar_resumo(company, competencia, inicio, fim, resumo) -> dict:
	faltam = pendentes(company, competencia, inicio, fim)
	resumo["pendentes"] = {cpf: sorted(chaves) for cpf, chaves in faltam.items()}
	raiz = _cnpj_raiz(company)
	linhas = [
		_(
			"Competência {0}: {1} consulta(s), {2} evento(s) baixado(s); acessos ao eSocial hoje: {3} de {4}."
		).format(
			competencia, resumo["consultas"], resumo["baixados"], acessos_hoje(raiz), regras.LIMITE_DIARIO
		)
	]
	if faltam:
		linhas.append(
			_(
				"{0} pessoa(s) com consulta ainda por fazer (a folha do mês só é lida a partir do dia 16 seguinte)."
			).format(len(faltam))
		)
	if resumo["bloqueio"]:
		linhas.append(resumo["bloqueio"])
	linhas += resumo["erros"][:10]
	frappe.db.set_value(
		CONFIG,
		company,
		{"ultima_busca": now_datetime(), "ultima_busca_resumo": "\n".join(linhas)},
		update_modified=False,
	)
	return resumo


def importar_arquivo(company: str, conteudo: bytes, nome: str, inicio: date, fim: date) -> dict:
	"""Importa o arquivo baixado no portal do eSocial (Download > Solicitação, período `inicio` a `fim` de
	recepção). Não gasta nenhum acesso ao webservice. Marca como lidas as janelas dos CPFs que cabem no período."""
	from hrms_secullum_brasil.integrations.esocial import arquivo

	if fim < inicio or (fim - inicio).days > 35:
		frappe.throw(_("O período do pedido no portal vai de 1 a 35 dias."))
	try:
		leitura = arquivo.ler(conteudo, nome)
	except arquivo.ArquivoInvalidoError as exc:
		frappe.throw(str(exc))
	raiz = "".join(c for c in (frappe.db.get_value("Company", company, "tax_id") or "") if c.isdigit())[:8]
	outros = sorted(c for c in leitura.cnpjs if raiz and c != raiz)
	if outros:
		frappe.throw(
			_("O arquivo é de outro CNPJ ({0}), não da empresa {1}.").format(", ".join(outros), company)
		)
	novos = 0
	for conteudo_evt in leitura.eventos:
		if gravar(company, conteudo_evt):
			novos += 1
	ini_dt = datetime.combine(inicio, datetime.min.time())
	fim_dt = datetime.combine(fim, datetime.max.time()).replace(microsecond=0)
	marcas = _marcas(company)
	competencias = set()
	mes = date(inicio.year, inicio.month, 1)
	mes = date(mes.year - (mes.month == 1), 12 if mes.month == 1 else mes.month - 1, 1)
	while mes <= fim:
		comp = f"{mes:%Y-%m}"
		ini_c, fim_c = date(mes.year, mes.month, 1), _ultimo_dia(mes)
		for grupo in janelas(company, comp, ini_c, fim_c):
			for j in grupo:
				if j.inicio >= ini_dt and j.fim <= fim_dt + timedelta(seconds=1):
					marcas[j.marca] = j.fim
					competencias.add(comp)
		mes = date(mes.year + (mes.month == 12), 1 if mes.month == 12 else mes.month + 1, 1)
	_gravar_marcas(company, marcas)
	frappe.db.set_value(
		CONFIG,
		company,
		{
			"ultima_busca": now_datetime(),
			"ultima_busca_resumo": _(
				"Arquivo {0} importado: {1} evento(s), {2} novo(s); período de {3} a {4}."
			).format(
				nome, len(leitura.eventos), novos, inicio.strftime("%d/%m/%Y"), fim.strftime("%d/%m/%Y")
			),
		},
		update_modified=False,
	)
	return {"eventos": len(leitura.eventos), "novos": novos, "competencias": sorted(competencias)}


def _ultimo_dia(mes: date) -> date:
	seguinte = date(mes.year + (mes.month == 12), 1 if mes.month == 12 else mes.month + 1, 1)
	return seguinte - timedelta(days=1)


def eventos_do_cpf(company: str, cpfs) -> list:
	"""Eventos gravados (lidos de novo do XML) dos CPFs; os periódicos de qualquer competência."""
	lista = list(cpfs)
	if not lista:
		return []
	saida = []
	for linha in frappe.get_all(EVENTO, filters={"company": company, "cpf": ["in", lista]}, fields=["xml"]):
		ev = ler_evento(linha.xml)
		if ev is not None:
			saida.append(ev)
	return saida


def eventos_da_competencia(company: str, competencia: str) -> list:
	saida = []
	for linha in frappe.get_all(
		EVENTO, filters={"company": company, "competencia": competencia}, fields=["xml"]
	):
		ev = ler_evento(linha.xml)
		if ev is not None:
			saida.append(ev)
	return saida
