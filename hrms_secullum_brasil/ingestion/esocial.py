"""Busca dos eventos do eSocial com o certificado A1 da empresa (docs/PRD-conferencia-folha-esocial.md).

Só leitura (consulta e download): nada é transmitido ao governo. O cliente puro fica em `integrations/esocial/`.
- Periódicos (S-1200, S-1210, S-3000) pela consulta do empregador, por competência;
- não periódicos (S-2200, S-2206, S-2230, S-2299) pela consulta do trabalhador, por CPF;
- idempotente pelo Id do evento (`Evento eSocial`); o CID e os dados do atestado nunca são gravados.
"""

from datetime import date, timedelta

import frappe
from frappe import _
from frappe.utils import add_days, getdate, now_datetime
from lxml import etree

from hrms_secullum_brasil.integrations.esocial import assinatura
from hrms_secullum_brasil.integrations.esocial import xml_seguro as x
from hrms_secullum_brasil.integrations.esocial.client import (
	PRODUCAO,
	RESTRITA,
	ClienteESocial,
	ConfigESocial,
	ESocialError,
)
from hrms_secullum_brasil.integrations.esocial.eventos import ler_evento
from hrms_secullum_brasil.integrations.esocial.mock import ClienteESocialMock

CONFIG = "Configuracao eSocial"
EVENTO = "Evento eSocial"
PERIODICOS = ("S-1200", "S-1210", "S-3000")
# o que nunca é gravado (LGPD): atestado, CID, médico emitente
SENSIVEIS = frozenset({"infoAtestado", "codCID", "emitente", "nmEmit", "ideOC", "nrOC", "ufOC", "infoCessao"})
DIAS_PRIMEIRA_CONSULTA = 365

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


def _baixar_novos(cli, company: str, identificadores) -> int:
	novos = [i.id for i in identificadores if i.id not in _ja_baixados([i.id for i in identificadores])]
	gravados = 0
	for conteudo in cli.baixar(novos) if novos else []:
		if gravar(company, conteudo):
			gravados += 1
	return gravados


def cpfs_da_competencia(company: str, inicio: date, fim: date) -> list[tuple[str, date | None]]:
	"""(CPF, admissão) de quem esteve na empresa no período."""
	saida = []
	for emp in frappe.get_all(
		"Employee",
		filters={"company": company, "date_of_joining": ["<=", fim]},
		or_filters=[["relieving_date", "is", "not set"], ["relieving_date", ">=", inicio]],
		fields=["cpf", "date_of_joining"],
	):
		cpf = "".join(c for c in str(emp.cpf or "") if c.isdigit())
		if len(cpf) == 11:
			saida.append((cpf, getdate(emp.date_of_joining) if emp.date_of_joining else None))
	return saida


def buscar(company: str, competencia: str, inicio: date, fim: date) -> dict:
	"""Baixa o que falta da competência: periódicos e os não periódicos de cada CPF. Devolve o resumo."""
	cli = cliente(company)
	resumo = {"periodicos": 0, "nao_periodicos": 0, "erros": [], "cpfs_com_erro": []}
	for tipo in PERIODICOS:
		try:
			resumo["periodicos"] += _baixar_novos(cli, company, cli.consultar_empregador(tipo, competencia))
		except ESocialError as exc:
			resumo["erros"].append(f"{tipo}: {exc}")
	for cpf, admissao in cpfs_da_competencia(company, inicio, fim):
		ja_tem = frappe.db.exists(EVENTO, {"cpf": cpf, "tipo": ["in", ["S-2200", "S-2206"]]})
		desde = add_days(fim, -DIAS_PRIMEIRA_CONSULTA) if not ja_tem else add_days(inicio, -31)
		if admissao and not ja_tem:
			desde = max(getdate(desde), admissao - timedelta(days=31))
		try:
			ids = cli.consultar_trabalhador(cpf, getdate(desde), fim)
			resumo["nao_periodicos"] += _baixar_novos(cli, company, ids)
		except ESocialError as exc:
			resumo["erros"].append(f"CPF final {cpf[-4:]}: {exc}")
			resumo["cpfs_com_erro"].append(cpf)
	frappe.db.set_value(
		CONFIG,
		company,
		{
			"ultima_busca": now_datetime(),
			"ultima_busca_resumo": _(
				"Competência {0}: {1} evento(s) da folha e {2} do contrato baixados; {3} erro(s)."
			).format(competencia, resumo["periodicos"], resumo["nao_periodicos"], len(resumo["erros"]))
			+ ("\n" + "\n".join(resumo["erros"][:10]) if resumo["erros"] else ""),
		},
		update_modified=False,
	)
	return resumo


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
