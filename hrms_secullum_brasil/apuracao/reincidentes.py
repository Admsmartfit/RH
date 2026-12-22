"""Reincidentes do mês (RH, 22/12/2026; docs/PRD-termo-ocorrencias.md, seção "Termo presencial").

O caso do dia é resolvido pelo WhatsApp do dia seguinte; o termo é a conversa presencial do gestor com quem repete o
problema. Depois que a competência fecha, o programa sugere quem precisa (regra pura em
`engine/termo_ocorrencias.reincidencias`) e o gerente decide, pessoa a pessoa: emitir o termo (com todas as
ocorrências da competência) ou "Não precisa", com o motivo. O quadro de tarefas lembra a unidade até tudo estar decidido
(`tarefas_auto`, resumo `reincidentes_do_mes`).
"""

from datetime import date

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime, today

from hrms_secullum_brasil.apuracao import competencia as comp
from hrms_secullum_brasil.apuracao import termo_ocorrencias as termo
from hrms_secullum_brasil.engine import competencia as regra_competencia
from hrms_secullum_brasil.engine import termo_ocorrencias as to

DOCTYPE = "Decisao de Reincidencia"
EMITIDO = "Termo emitido"
NAO_PRECISA = "Não precisa"


def calcular(company: str, hoje=None, employees: list | None = None) -> dict:
	"""A lista sugerida da última competência encerrada da empresa, com a decisão de cada um (se já houver).
	`employees`: só esses (os que o usuário vê); None = todos."""
	inicio, fim = comp.ultima_encerrada(company, getdate(hoje or today()))
	filtros = {"company": company, "status": "Active"}
	if employees is not None:
		filtros["name"] = ["in", employees or [""]]
	pessoas = {
		x.name: x
		for x in frappe.get_all("Employee", filters=filtros, fields=["name", "employee_name", "branch"])
	}
	saida = {
		"company": company,
		"inicio": str(inicio),
		"fim": str(fim),
		"periodo": regra_competencia.texto_do_periodo(inicio, fim),
		"pessoas": [],
	}
	if not pessoas:
		return saida
	ocorrencias = [
		(x.employee, getdate(x.data), x.tipo)
		for x in frappe.get_all(
			"Inconsistencia de Ponto",
			filters={
				"employee": ["in", list(pessoas)],
				"data": ["between", [inicio, fim]],
				"tipo": ["in", list(to.NOMES)],
			},
			fields=["employee", "data", "tipo"],
		)
	]
	com_ocorrencia = sorted({e for e, _d, _t in ocorrencias})
	if not com_ocorrencia:
		return saida
	trabalho: dict[str, list] = {}
	for x in frappe.get_all(
		"Apuracao Diaria",
		filters={
			"employee": ["in", com_ocorrencia],
			"data": ["between", [inicio, fim]],
			"previsto": [">", 0],
		},
		fields=["employee", "data"],
	):
		trabalho.setdefault(x.employee, []).append(getdate(x.data))
	ultimo: dict[str, date] = {}
	emitidos_no_periodo: dict[str, str] = {}
	for x in frappe.get_all(
		termo.DOCTYPE,
		filters={"employee": ["in", com_ocorrencia], "status": ["!=", termo.CANCELADO]},
		fields=["name", "employee", "emitido_em"],
		order_by="emitido_em asc",
	):
		if not x.emitido_em:
			continue
		dia = getdate(x.emitido_em)
		if dia < inicio:
			ultimo[x.employee] = dia
		else:
			emitidos_no_periodo[x.employee] = x.name
	decisoes = {
		x.employee: x
		for x in frappe.get_all(
			DOCTYPE,
			filters={"employee": ["in", com_ocorrencia], "fim_competencia": fim},
			fields=["employee", "decisao", "termo", "motivo", "decidido_por"],
			order_by="creation asc",
		)
	}
	for r in to.reincidencias(ocorrencias, trabalho, ultimo, inicio, fim):
		p = pessoas[r.employee]
		d = decisoes.get(r.employee)
		decisao, termo_nome = (d.decisao, d.termo) if d else (None, None)
		if not decisao and emitidos_no_periodo.get(r.employee):
			decisao, termo_nome = EMITIDO, emitidos_no_periodo[r.employee]
		saida["pessoas"].append(
			{
				"employee": r.employee,
				"employee_name": p.employee_name,
				"branch": p.branch,
				"motivos": list(r.motivos),
				"ocorrencias": r.ocorrencias,
				"decisao": decisao,
				"termo": termo_nome,
				"motivo": d.motivo if d else None,
			}
		)
	saida["pessoas"].sort(key=lambda x: (x["employee_name"] or "").casefold())
	return saida


def _empresas_visiveis(visiveis) -> list[str]:
	filtros = {"status": "Active"}
	if visiveis is not None:
		filtros["name"] = ["in", visiveis or [""]]
	return sorted({x for x in frappe.get_all("Employee", filters=filtros, pluck="company") if x})


@frappe.whitelist()
def lista(company: str | None = None) -> list[dict]:
	"""Tela Termos, aba "Reincidentes do mês": uma lista por unidade que o usuário vê."""
	from hrms_secullum_brasil.apuracao.permissoes import employees_visiveis

	frappe.only_for(termo.PAPEIS)
	visiveis = employees_visiveis()
	empresas = [company] if company else _empresas_visiveis(visiveis)
	return [calcular(c, employees=visiveis) for c in empresas]


def _sugestao(employee: str) -> tuple[dict, dict]:
	company = frappe.db.get_value("Employee", employee, "company")
	dados = calcular(company, employees=[employee])
	for p in dados["pessoas"]:
		if p["employee"] == employee:
			if p["decisao"]:
				frappe.throw(
					_("{0} já foi decidido nesta competência ({1}).").format(p["employee_name"], p["decisao"])
				)
			return dados, p
	frappe.throw(_("Este colaborador não está na lista de reincidentes da última competência."))


def _registrar(dados: dict, p: dict, decisao: str, termo_nome: str | None = None, motivo: str | None = None):
	frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"employee": p["employee"],
			"company": dados["company"],
			"competencia": dados["periodo"],
			"inicio_competencia": dados["inicio"],
			"fim_competencia": dados["fim"],
			"decisao": decisao,
			"termo": termo_nome,
			"motivo": motivo,
			"motivos_sugestao": "\n".join(p["motivos"]),
			"decidido_por": frappe.session.user,
			"decidido_em": now_datetime(),
		}
	).insert(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def emitir(employee: str) -> dict:
	"""Emite o termo de reincidência: todas as ocorrências da competência (também as já resolvidas), para a conversa
	presencial com o gestor."""
	termo._exigir(employee)
	dados, p = _sugestao(employee)
	nome = termo._emitir(
		employee,
		getdate(dados["inicio"]),
		getdate(dados["fim"]),
		reincidencia="\n".join(p["motivos"]),
	)
	_registrar(dados, p, EMITIDO, termo_nome=nome)
	return termo.resumo_envio(nome)


@frappe.whitelist(methods=["POST"])
def dispensar(employee: str, motivo: str) -> dict:
	""" "Não precisa": o motivo fica registrado para o RH acompanhar."""
	termo._exigir(employee)
	motivo = (motivo or "").strip()
	if not motivo:
		frappe.throw(_("Escreva por que não precisa do termo."))
	dados, p = _sugestao(employee)
	_registrar(dados, p, NAO_PRECISA, motivo=motivo[:1000])
	return {"ok": True}


def pendentes_por_unidade() -> list[tuple]:
	"""Quadro de tarefas: (company, nome, desde) de quem ainda não foi decidido na última competência encerrada."""
	linhas = []
	for company in _empresas_visiveis(None):
		dados = calcular(company)
		desde = frappe.utils.add_days(getdate(dados["fim"]), 1)
		for p in dados["pessoas"]:
			if not p["decisao"]:
				linhas.append((company, f"{p['employee_name']}: {'; '.join(p['motivos'])}", desde))
	return linhas
