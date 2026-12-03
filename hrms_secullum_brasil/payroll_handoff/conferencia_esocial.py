"""Conferência da folha com o eSocial (docs/PRD-conferencia-folha-esocial.md).

Monta o que o programa mandou para a folha (Fechamento de Ponto pelo "Código na folha", salário vigente, admissão,
desligamento, afastamentos, batidas e RPAs pagos), lê os eventos baixados (`ingestion/esocial.py`) e grava o
resultado da regra pura (`engine/auditoria_folha.py`) na `Conferencia Folha eSocial`. Só RH Ponto e System Manager.
A justificativa dada a um achado continua valendo na conferência seguinte (mesma chave).
"""

import calendar
from collections import defaultdict
from datetime import date
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime

from hrms_secullum_brasil.engine import auditoria_folha as af
from hrms_secullum_brasil.ingestion import esocial

DOCTYPE = "Conferencia Folha eSocial"
PAPEIS = ("System Manager", "RH Ponto")
SITUACOES_TRATADAS = ("Justificada", "Resolvida")


def _exigir() -> None:
	frappe.only_for(PAPEIS)


def periodo(competencia: str) -> tuple[date, date]:
	"""O mês do calendário da competência do eSocial (perApur)."""
	try:
		ano, mes = (int(p) for p in competencia.split("-"))
		inicio = date(ano, mes, 1)
	except ValueError:
		frappe.throw(_("Competência inválida: use AAAA-MM."))
	return inicio, date(ano, mes, calendar.monthrange(ano, mes)[1])


def _cpf(valor) -> str:
	return "".join(c for c in str(valor or "") if c.isdigit())


# ------------------------------------------------------------------ o que o programa mandou


def _rubricas_do_fechamento(company: str, inicio: date, fim: date) -> tuple[dict, dict]:
	"""{employee: {código: valor}} e {employee: [componentes sem código]} dos fechamentos submetidos que terminam
	no mês da competência."""
	fechamentos = frappe.get_all(
		"Fechamento de Ponto",
		filters={"company": company, "docstatus": 1, "periodo_fim": ["between", [inicio, fim]]},
		pluck="name",
	)
	rubricas: dict = defaultdict(lambda: defaultdict(Decimal))
	sem_codigo: dict = defaultdict(set)
	if not fechamentos:
		return rubricas, sem_codigo
	codigos = dict(frappe.get_all("Salary Component", fields=["name", "codigo_folha"], as_list=True))
	for linha in frappe.get_all(
		"Fechamento Ponto Lancamento",
		filters={"parent": ["in", fechamentos], "parenttype": "Fechamento de Ponto"},
		fields=["employee", "salary_component", "codigo_folha", "valor"],
	):
		# o código gravado no fechamento (o da época) vale; sem ele, o atual do componente
		codigo = (linha.codigo_folha or codigos.get(linha.salary_component) or "").strip()
		if codigo:
			rubricas[linha.employee][codigo] += Decimal(str(linha.valor or 0))
		else:
			sem_codigo[linha.employee].add(linha.salary_component)
	return rubricas, sem_codigo


def _afastamentos(employees: list[str], inicio: date, fim: date) -> dict:
	saida: dict = defaultdict(list)
	if not employees:
		return saida
	for lv in frappe.get_all(
		"Leave Application",
		filters={
			"employee": ["in", employees],
			"status": "Approved",
			"docstatus": 1,
			"from_date": ["<=", fim],
			"to_date": [">=", inicio],
		},
		fields=["employee", "leave_type", "from_date", "to_date"],
	):
		nome = (lv.leave_type or "").lower()
		tipo = (
			"ferias"
			if "féria" in nome or "feria" in nome
			else "atestado"
			if "atestado" in nome
			else "licenca"
		)
		saida[lv.employee].append(af.Afastamento(getdate(lv.from_date), getdate(lv.to_date), tipo))
	return saida


def _dias_com_batida(employees: list[str], inicio: date, fim: date) -> dict:
	saida: dict = defaultdict(set)
	if not employees:
		return saida
	for linha in frappe.get_all(
		"Secullum Checkin Raw",
		filters={"employee": ["in", employees], "status": "Ativa", "data": ["between", [inicio, fim]]},
		fields=["employee", "data"],
		distinct=True,
	):
		saida[linha.employee].add(getdate(linha.data))
	return saida


def _salarios_12m(employees: list[str], fim: date) -> dict:
	saida: dict = defaultdict(list)
	if not employees:
		return saida
	desde = date(fim.year - 1, fim.month, 1)
	for ssa in frappe.get_all(
		"Salary Structure Assignment",
		filters={"employee": ["in", employees], "docstatus": 1, "from_date": [">=", desde]},
		fields=["employee", "from_date", "base"],
		order_by="from_date asc",
	):
		saida[ssa.employee].append((getdate(ssa.from_date), Decimal(str(ssa.base or 0))))
	return saida


def colaboradores(company: str, inicio: date, fim: date) -> list[af.ColaboradorPrograma]:
	from hrms_secullum_brasil.payroll_handoff.fechamento import salario_vigente

	emps = frappe.get_all(
		"Employee",
		filters={"company": company, "date_of_joining": ["<=", fim]},
		or_filters=[["relieving_date", "is", "not set"], ["relieving_date", ">=", inicio]],
		fields=["name", "employee_name", "cpf", "date_of_joining", "relieving_date"],
	)
	nomes = [e.name for e in emps]
	rubricas, sem_codigo = _rubricas_do_fechamento(company, inicio, fim)
	afast = _afastamentos(nomes, inicio, fim)
	batidas = _dias_com_batida(nomes, inicio, fim)
	salarios = _salarios_12m(nomes, fim)
	saida = []
	for e in emps:
		cpf = _cpf(e.cpf)
		if len(cpf) != 11:
			continue
		saida.append(
			af.ColaboradorPrograma(
				cpf=cpf,
				employee=e.name,
				nome=e.employee_name or e.name,
				admissao=getdate(e.date_of_joining) if e.date_of_joining else None,
				desligamento=getdate(e.relieving_date) if e.relieving_date else None,
				salario=salario_vigente(e.name, fim),
				rubricas=dict(rubricas.get(e.name, {})),
				sem_codigo=tuple(sorted(sem_codigo.get(e.name, ()))),
				afastamentos=tuple(afast.get(e.name, ())),
				dias_com_batida=tuple(sorted(batidas.get(e.name, ()))),
				salarios_12m=tuple(salarios.get(e.name, ())),
			)
		)
	return saida


def rpas(company: str, competencia: str) -> list[af.RpaPrograma]:
	por_cpf: dict = {}
	for r in frappe.get_all(
		"Recibo de Pagamento Autonomo",
		filters={"company": company, "competencia": competencia, "situacao": "Pago"},
		fields=["name", "cpf", "prestador_nome", "bruto"],
	):
		cpf = _cpf(r.cpf)
		if len(cpf) != 11:
			continue
		atual = por_cpf.get(cpf)
		bruto = Decimal(str(r.bruto or 0)) + (atual.bruto if atual else Decimal(0))
		recibos = (*(atual.recibos if atual else ()), r.name)
		por_cpf[cpf] = af.RpaPrograma(cpf, r.prestador_nome or "", bruto, recibos)
	return list(por_cpf.values())


def _rubricas_historico(company: str, competencia: str) -> frozenset:
	inicio, _fim = periodo(competencia)
	anteriores = []
	ano, mes = inicio.year, inicio.month
	for _i in range(af.MESES_RUBRICA_INEDITA):
		mes -= 1
		if mes == 0:
			ano, mes = ano - 1, 12
		anteriores.append(f"{ano:04d}-{mes:02d}")
	codigos = set()
	for c in anteriores:
		for ev in esocial.eventos_da_competencia(company, c):
			if ev.tipo == "S-1200":
				codigos |= {r.codigo for r in ev.rubricas}
	return frozenset(codigos)


def montar(company: str, competencia: str) -> af.EntradaConferencia:
	inicio, fim = periodo(competencia)
	colabs = colaboradores(company, inicio, fim)
	lista_rpas = rpas(company, competencia)
	cpfs = {c.cpf for c in colabs} | {r.cpf for r in lista_rpas}
	eventos = {ev.id: ev for ev in esocial.eventos_da_competencia(company, competencia)}
	for ev in esocial.eventos_do_cpf(company, cpfs):
		if ev.tipo not in ("S-1200", "S-1210", "S-3000"):
			eventos.setdefault(ev.id, ev)
	conferidas = frozenset(
		frappe.get_all(
			DOCTYPE,
			filters={"company": company, "situacao": "Conferida", "competencia": ["!=", competencia]},
			pluck="competencia",
		)
	)
	return af.EntradaConferencia(
		competencia,
		inicio,
		fim,
		tuple(colabs),
		tuple(lista_rpas),
		tuple(eventos.values()),
		_rubricas_historico(company, competencia),
		conferidas,
	)


# ------------------------------------------------------------------ gravação


def _documento(company: str, competencia: str):
	nome = frappe.db.get_value(DOCTYPE, {"company": company, "competencia": competencia}, "name")
	if nome:
		return frappe.get_doc(DOCTYPE, nome)
	return frappe.get_doc({"doctype": DOCTYPE, "company": company, "competencia": competencia})


def gravar(company: str, competencia: str, achados: list[af.Achado], eventos: int) -> str:
	doc = _documento(company, competencia)
	anteriores = {d.chave: d for d in doc.get("divergencias") or []}
	linhas = []
	for a in achados:
		chave = af.chave(a)
		antes = anteriores.get(chave)
		linhas.append(
			{
				"tipo": a.tipo,
				"regra": a.regra,
				"cpf": a.cpf,
				"employee": _employee_do_cpf(company, a.cpf),
				"nome": a.nome or (antes.nome if antes else ""),
				"evento": a.evento,
				"descricao": a.descricao,
				"valor_programa": a.valor_programa,
				"valor_esocial": a.valor_esocial,
				"diferenca": a.diferenca,
				"chave": chave,
				"situacao": antes.situacao if antes else "Aberta",
				"justificativa": antes.justificativa if antes else None,
				"tratado_por": antes.tratado_por if antes else None,
				"tratado_em": antes.tratado_em if antes else None,
			}
		)
	doc.set("divergencias", linhas)
	tratadas = [lin["chave"] for lin in linhas if lin["situacao"] in SITUACOES_TRATADAS]
	contagem = af.resumo(achados)
	doc.update(
		{
			"situacao": af.situacao(achados, tratadas),
			"erros": contagem["erros"],
			"avisos": contagem["avisos"],
			"pessoas": contagem["pessoas"],
			"eventos": eventos,
			"conferido_em": now_datetime(),
			"mensagem": None,
		}
	)
	doc.save(ignore_permissions=True)
	return doc.name


_CACHE_CPF: dict = {}


def _employee_do_cpf(company: str, cpf: str) -> str | None:
	if not cpf:
		return None
	chave = (company, cpf)
	if chave not in _CACHE_CPF:
		formatado = f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"
		_CACHE_CPF[chave] = frappe.db.get_value(
			"Employee", {"company": company, "cpf": ["in", [cpf, formatado]]}, "name"
		)
	return _CACHE_CPF[chave]


def conferir(company: str, competencia: str, baixar: bool = True) -> str:
	"""Baixa (se pedido) e confere a competência da empresa. Erro do eSocial vira mensagem, nunca exceção no job."""
	_CACHE_CPF.clear()
	doc = _documento(company, competencia)
	doc.situacao = "Baixando"
	doc.save(ignore_permissions=True)
	if baixar:
		inicio, fim = periodo(competencia)
		try:
			resumo = esocial.buscar(company, competencia, inicio, fim)
		except Exception as exc:
			frappe.db.rollback()
			doc = _documento(company, competencia)
			doc.situacao = "Erro"
			doc.mensagem = frappe.utils.strip_html(str(exc))[:500]
			doc.save(ignore_permissions=True)
			frappe.log_error(title=f"Conferência eSocial {company} {competencia}")
			return doc.name
		if resumo["erros"]:
			frappe.msgprint("\n".join(resumo["erros"][:5]), indicator="orange")
	entrada = montar(company, competencia)
	achados = af.conferir(entrada)
	nome = gravar(company, competencia, achados, len(entrada.eventos))
	_atualizar_quadro()
	return nome


def _atualizar_quadro() -> None:
	frappe.enqueue(
		"hrms_secullum_brasil.apuracao.tarefas_auto.sincronizar_tipo",
		queue="short",
		tipo="conferencia_folha",
		job_id="tarefas-conferencia-folha",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def competencias_a_conferir(hoje: date) -> list[str]:
	"""A competência anterior (folha transmitida até o dia 15) e a atual."""
	anterior = date(hoje.year - (hoje.month == 1), 12 if hoje.month == 1 else hoje.month - 1, 1)
	return [f"{anterior:%Y-%m}", f"{hoje:%Y-%m}"]


def diario() -> None:
	"""Job diário: cada empresa com a busca ativa confere a competência anterior e a atual (em fila)."""
	for company in frappe.get_all("Configuracao eSocial", filters={"ativo": 1}, pluck="company"):
		for competencia in competencias_a_conferir(getdate()):
			frappe.enqueue(
				"hrms_secullum_brasil.payroll_handoff.conferencia_esocial.conferir",
				queue="long",
				timeout=3600,
				company=company,
				competencia=competencia,
				job_id=f"conferencia-esocial-{company}-{competencia}",
				deduplicate=True,
			)


# ------------------------------------------------------------------ painel


@frappe.whitelist()
def lista(company: str | None = None) -> dict:
	_exigir()
	filtros = {"company": company} if company else {}
	return {
		"conferencias": frappe.get_all(
			DOCTYPE,
			filters=filtros,
			fields=[
				"name",
				"company",
				"competencia",
				"situacao",
				"erros",
				"avisos",
				"pessoas",
				"conferido_em",
				"mensagem",
			],
			order_by="competencia desc, company asc",
			limit=60,
		),
		"empresas": frappe.get_all(
			"Configuracao eSocial",
			fields=["company", "ativo", "modo_teste", "ultima_busca", "certificado_validade"],
		),
	}


@frappe.whitelist()
def detalhe(nome: str) -> dict:
	_exigir()
	doc = frappe.get_doc(DOCTYPE, nome)
	return {
		"name": doc.name,
		"company": doc.company,
		"competencia": doc.competencia,
		"situacao": doc.situacao,
		"erros": doc.erros,
		"avisos": doc.avisos,
		"conferido_em": str(doc.conferido_em or ""),
		"mensagem": doc.mensagem,
		"regras": {k: v[1] for k, v in af.REGRAS.items()},
		"linhas": [
			{
				"name": d.name,
				"tipo": d.tipo,
				"regra": d.regra,
				"cpf": f"***.{d.cpf[3:6]}.***-{d.cpf[9:]}" if d.cpf and len(d.cpf) == 11 else d.cpf,
				"employee": d.employee,
				"nome": d.nome,
				"evento": d.evento,
				"descricao": d.descricao,
				"valor_programa": d.valor_programa,
				"valor_esocial": d.valor_esocial,
				"diferenca": d.diferenca,
				"situacao": d.situacao,
				"justificativa": d.justificativa,
				"tratado_por": d.tratado_por,
				"tratado_em": str(d.tratado_em or ""),
			}
			for d in doc.divergencias
		],
	}


@frappe.whitelist(methods=["POST"])
def rodar(company: str, competencia: str) -> dict:
	"""Botão "Conferir agora": baixa e confere em fila."""
	_exigir()
	if not frappe.db.exists("Configuracao eSocial", company):
		frappe.throw(_("Cadastre a Configuração eSocial da empresa {0}.").format(company))
	periodo(competencia)
	doc = _documento(company, competencia)
	doc.situacao = "Na fila"
	doc.save(ignore_permissions=True)
	frappe.enqueue(
		"hrms_secullum_brasil.payroll_handoff.conferencia_esocial.conferir",
		queue="long",
		timeout=3600,
		company=company,
		competencia=competencia,
		job_id=f"conferencia-esocial-{company}-{competencia}",
		deduplicate=True,
		enqueue_after_commit=True,
	)
	return {"name": doc.name}


@frappe.whitelist(methods=["POST"])
def tratar(nome: str, linha: str, situacao: str, justificativa: str | None = None) -> dict:
	"""Marca o achado como cobrado do contador, justificado (exige o motivo) ou resolvido; reabre com 'Aberta'."""
	_exigir()
	if situacao not in ("Aberta", "Cobrada do contador", "Justificada", "Resolvida"):
		frappe.throw(_("Situação inválida."))
	texto = (justificativa or "").strip()
	if situacao == "Justificada" and not texto:
		frappe.throw(_("Escreva a justificativa."))
	doc = frappe.get_doc(DOCTYPE, nome)
	alvo = next((d for d in doc.divergencias if d.name == linha), None)
	if alvo is None:
		frappe.throw(_("Linha não encontrada."))
	alvo.situacao = situacao
	alvo.justificativa = texto or alvo.justificativa
	alvo.tratado_por = frappe.session.user
	alvo.tratado_em = now_datetime()
	achados_abertos = [d for d in doc.divergencias if d.situacao not in SITUACOES_TRATADAS]
	if any(d.tipo == af.ERRO for d in achados_abertos):
		doc.situacao = "Com erros"
	elif achados_abertos:
		doc.situacao = "Avisos pendentes"
	else:
		doc.situacao = "Conferida"
	doc.save(ignore_permissions=True)
	_atualizar_quadro()
	return {"situacao": doc.situacao}


@frappe.whitelist()
def exportar(nome: str):
	"""Planilha das divergências para mandar ao contador (sem CPF completo)."""
	_exigir()
	from frappe.utils.xlsxutils import make_xlsx

	dados = detalhe(nome)
	linhas = [
		[
			"Tipo",
			"Regra",
			"Colaborador",
			"CPF",
			"Evento",
			"Descrição",
			"Programa",
			"eSocial",
			"Diferença",
			"Situação",
		]
	]
	for d in dados["linhas"]:
		linhas.append(
			[
				d["tipo"],
				d["regra"],
				d["nome"],
				d["cpf"],
				d["evento"],
				d["descricao"],
				d["valor_programa"],
				d["valor_esocial"],
				d["diferenca"],
				d["situacao"],
			]
		)
	arquivo = make_xlsx(linhas, "Divergencias")
	frappe.response["filename"] = f"conferencia-folha-{dados['company']}-{dados['competencia']}.xlsx"
	frappe.response["filecontent"] = arquivo.getvalue()
	frappe.response["type"] = "binary"
