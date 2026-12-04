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
from hrms_secullum_brasil.engine import email_contabilidade as ec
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


def montar(company: str, competencia: str, cpfs_sem_consulta=(), pendentes=None) -> af.EntradaConferencia:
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
		frozenset(cpfs_sem_consulta),
		{cpf: frozenset(ch) for cpf, ch in (pendentes or {}).items()},
	)


# ------------------------------------------------------------------ gravação


def _documento(company: str, competencia: str):
	nome = frappe.db.get_value(DOCTYPE, {"company": company, "competencia": competencia}, "name")
	if nome:
		return frappe.get_doc(DOCTYPE, nome)
	return frappe.get_doc({"doctype": DOCTYPE, "company": company, "competencia": competencia})


def gravar(
	company: str,
	competencia: str,
	achados: list[af.Achado],
	eventos: int,
	mensagem: str | None = None,
	pendentes: int = 0,
) -> str:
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
			"situacao": af.situacao(achados, tratadas, eventos, pendentes),
			"erros": contagem["erros"],
			"avisos": contagem["avisos"],
			"pessoas": contagem["pessoas"],
			"eventos": eventos,
			"conferido_em": now_datetime(),
			"mensagem": mensagem,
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
	"""Baixa (se pedido) e confere a competência da empresa. Erro do eSocial vira mensagem, nunca exceção no job.
	Quem ainda não foi consultado (limite de 10 acessos por dia do eSocial) não é julgado: fica para os próximos dias."""
	_CACHE_CPF.clear()
	doc = _documento(company, competencia)
	doc.situacao = "Baixando"
	doc.save(ignore_permissions=True)
	inicio, fim = periodo(competencia)
	resumo = {"erros": [], "cpfs_com_erro": [], "bloqueio": None}
	if baixar:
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
	pend = resumo.get("pendentes")
	if pend is None:
		pend = {cpf: sorted(ch) for cpf, ch in esocial.pendentes(company, competencia, inicio, fim).items()}
	entrada = montar(company, competencia, resumo.get("cpfs_com_erro", []), pend)
	achados = af.conferir(entrada)
	nome = gravar(
		company, competencia, achados, len(entrada.eventos), _mensagem(resumo, pend, entrada), len(pend)
	)
	_atualizar_quadro()
	return nome


def _mensagem(resumo: dict, pend: dict, entrada) -> str | None:
	"""O que o RH precisa saber sobre a busca (o job roda em fila: nada de msgprint)."""
	partes = []
	if resumo.get("bloqueio"):
		partes.append(resumo["bloqueio"])
	if pend:
		so_folha = sum(1 for ch in pend.values() if set(ch) == {"folha"})
		partes.append(
			_(
				"{0} pessoa(s) ainda sem consulta ao eSocial nesta competência e por isso sem conferência ({1} só "
				"esperam a folha, que o eSocial recebe até o dia 15 do mês seguinte). O eSocial permite 10 acessos por "
				"dia e nenhum do dia 1 ao 7: o sistema continua sozinho nos próximos dias."
			).format(len(pend), so_folha)
		)
	if resumo.get("erros"):
		partes.append(_("Erros na busca: ") + "; ".join(resumo["erros"][:5]))
	if not partes and not entrada.eventos:
		partes.append(_("Nenhum evento do eSocial para esta competência."))
	return " ".join(partes) or None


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
	"""Job diário (5h30): as empresas com a busca ativa, uma de cada vez (o eSocial não aceita chamadas em paralelo
	do mesmo empregador), a competência anterior primeiro (a folha dela fecha no dia 15)."""
	pares = [
		(company, competencia)
		for competencia in competencias_a_conferir(getdate())
		for company in frappe.get_all("Configuracao eSocial", filters={"ativo": 1}, pluck="company")
	]
	if pares:
		_enfileirar(pares, "conferencia-esocial-diaria")


def _enfileirar(pares: list[tuple[str, str]], job_id: str) -> None:
	frappe.enqueue(
		"hrms_secullum_brasil.payroll_handoff.conferencia_esocial.conferir_em_sequencia",
		queue="long",
		timeout=4 * 3600,
		pares=pares,
		job_id=job_id,
		deduplicate=True,
		enqueue_after_commit=True,
	)


def conferir_em_sequencia(pares: list) -> None:
	"""Uma conferência depois da outra; erro de uma não impede as outras."""
	for company, competencia in pares:
		try:
			conferir(company, competencia)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"Conferência eSocial {company} {competencia}")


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
		"eventos": doc.eventos,
		"pessoas": doc.pessoas,
		"busca": _situacao_da_busca(doc.company),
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


def _situacao_da_busca(company: str) -> dict:
	"""Como o eSocial está sendo lido (para a tela avisar quando os dados não são do eSocial real)."""
	cfg = (
		frappe.db.get_value(
			"Configuracao eSocial",
			company,
			[
				"modo_teste",
				"ambiente",
				"ativo",
				"ultima_busca",
				"ultima_busca_resumo",
				"certificado_validade",
			],
			as_dict=True,
		)
		or {}
	)
	return {
		"modo_teste": bool(cfg.get("modo_teste")),
		"ambiente": cfg.get("ambiente") or "",
		"ativo": bool(cfg.get("ativo")),
		"ultima_busca": str(cfg.get("ultima_busca") or ""),
		"resumo": cfg.get("ultima_busca_resumo") or "",
		"certificado_validade": str(cfg.get("certificado_validade") or ""),
	}


def _mascarar(cpf: str) -> str:
	return f"***.{cpf[3:6]}.***-{cpf[9:]}" if cpf and len(cpf) == 11 else cpf


@frappe.whitelist()
def por_colaborador(nome: str) -> list[dict]:
	"""O que o programa tem e o que foi baixado do eSocial, por pessoa (para ver os lançamentos de cada um)."""
	_exigir()
	doc = frappe.get_doc(DOCTYPE, nome)
	entrada = montar(doc.company, doc.competencia)
	por_cpf: dict[str, list] = {}
	for ev in entrada.eventos:
		por_cpf.setdefault(ev.cpf, []).append(ev)
	pessoas = [
		(c.cpf, c.employee, c.nome, c.rubricas, c.sem_codigo, c.salario) for c in entrada.colaboradores
	]
	pessoas += [(r.cpf, None, r.nome, {}, (), None) for r in entrada.rpas]
	vistos = {p[0] for p in pessoas}
	pessoas += [
		(cpf, _employee_do_cpf(doc.company, cpf), "", {}, (), None) for cpf in por_cpf if cpf not in vistos
	]
	saida = []
	for cpf, employee, nome_pessoa, rubricas, sem_codigo, salario in pessoas:
		eventos = []
		for ev in sorted(por_cpf.get(cpf, []), key=lambda e: (e.tipo, str(e.data or ""))):
			eventos.append(
				{
					"tipo": ev.tipo,
					"competencia": ev.competencia,
					"data": str(ev.data or ""),
					"recibo": ev.recibo,
					"retificacao": ev.retificacao,
					"salario": float(ev.salario) if ev.salario is not None else None,
					"rubricas": [{"codigo": r.codigo, "valor": float(r.valor)} for r in ev.rubricas],
				}
			)
		saida.append(
			{
				"cpf": _mascarar(cpf),
				"employee": employee,
				"nome": nome_pessoa
				or (frappe.db.get_value("Employee", employee, "employee_name") if employee else ""),
				"salario": float(salario) if salario is not None else None,
				"rubricas": [{"codigo": k, "valor": float(v)} for k, v in sorted(rubricas.items())],
				"sem_codigo": list(sem_codigo),
				"eventos": eventos,
			}
		)
	return sorted(saida, key=lambda x: (not x["eventos"], x["nome"] or ""))


@frappe.whitelist()
def da_competencia(competencia: str, company: str | None = None) -> list[dict]:
	"""Todas as conferências da competência (de uma empresa ou de todas), cada uma com as suas divergências e a
	empresa: a tela mostra tudo junto e diz de qual empresa é cada pessoa."""
	_exigir()
	filtros = {"competencia": competencia}
	if company:
		filtros["company"] = company
	nomes = frappe.get_all(DOCTYPE, filters=filtros, pluck="name", order_by="company asc")
	return [detalhe(n) for n in nomes]


@frappe.whitelist(methods=["POST"])
def rodar_todas(competencia: str) -> dict:
	""" "Conferir agora" com todas as empresas: uma depois da outra, num job só."""
	_exigir()
	periodo(competencia)
	empresas = frappe.get_all("Configuracao eSocial", pluck="company")
	if not empresas:
		frappe.throw(_("Nenhuma empresa tem a Configuracao eSocial."))
	for company in empresas:
		doc = _documento(company, competencia)
		doc.situacao = "Na fila"
		doc.save(ignore_permissions=True)
	_enfileirar([(c, competencia) for c in empresas], f"conferencia-esocial-todas-{competencia}")
	return {"empresas": len(empresas)}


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
		doc.situacao = af.SEM_DADOS if not doc.eventos else "Conferida"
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
	if frappe.flags.so_planilha:
		return arquivo.getvalue()
	frappe.response["filename"] = f"conferencia-folha-{dados['company']}-{dados['competencia']}.xlsx"
	frappe.response["filecontent"] = arquivo.getvalue()
	frappe.response["type"] = "binary"


# ------------------------------------------------------------------ e-mail à contabilidade


def _linhas_para_email(doc, nomes=None) -> list:
	"""As divergências que ainda pedem ação (não justificadas nem resolvidas), ou só as escolhidas."""
	linhas = [d for d in doc.divergencias if d.situacao not in SITUACOES_TRATADAS]
	if nomes:
		linhas = [d for d in linhas if d.name in set(nomes)]
	return linhas


def _contatos(company: str) -> tuple[str, str]:
	para, cc = frappe.db.get_value(
		"Configuracao eSocial", company, ["email_contabilidade", "email_contabilidade_cc"]
	) or ("", "")
	return para or "", cc or ""


@frappe.whitelist()
def motivos(nome: str) -> dict:
	"""Para a tela do e-mail: cada divergência aberta com os motivos prováveis (escolher quando houver mais de um)."""
	_exigir()
	doc = frappe.get_doc(DOCTYPE, nome)
	para, cc = _contatos(doc.company)
	return {
		"para": para,
		"cc": cc,
		"outro": ec.OUTRO,
		"linhas": [
			{
				"name": d.name,
				"tipo": d.tipo,
				"nome": d.nome,
				"regra": d.regra,
				"titulo": af.REGRAS.get(d.regra, ("", d.regra))[1],
				"descricao": d.descricao,
				"situacao": d.situacao,
				"motivos": [{"valor": m[0], "rotulo": m[1]} for m in ec.motivos_da_regra(d.regra)],
			}
			for d in _linhas_para_email(doc)
		],
	}


def _itens(doc, escolhas: list[dict]) -> list:
	por_linha = {e.get("linha"): e for e in escolhas}
	itens = []
	for d in _linhas_para_email(doc, list(por_linha)):
		e = por_linha[d.name]
		itens.append(
			ec.ItemEmail(
				d.nome or "",
				_mascarar(d.cpf),
				d.regra,
				af.REGRAS.get(d.regra, ("", d.regra))[1],
				d.descricao or "",
				e.get("motivo") or "",
				e.get("texto_outro") or "",
			)
		)
	return itens


@frappe.whitelist(methods=["POST"])
def previa_email(nome: str, escolhas) -> dict:
	"""Monta o e-mail formal (editável na tela) com os motivos escolhidos."""
	_exigir()
	doc = frappe.get_doc(DOCTYPE, nome)
	escolhas = frappe.parse_json(escolhas) or []
	itens = _itens(doc, escolhas)
	if not itens:
		frappe.throw(_("Escolha ao menos uma divergência."))
	erros = ec.erros_da_escolha(itens)
	if erros:
		frappe.throw("<br>".join(erros))
	remetente = frappe.db.get_value("User", frappe.session.user, "full_name") or ""
	assunto, corpo = ec.montar(_nome_empresa(doc.company), doc.competencia, itens, remetente)
	para, cc = _contatos(doc.company)
	return {"assunto": assunto, "corpo": corpo, "para": para, "cc": cc}


def _html_do_email(corpo: str) -> str:
	"""O texto editado pelo RH, com a faixa fixa "Sistema Automático RH" em destaque no topo."""
	faixa = (
		'<div style="background:#fef3c7;border:2px solid #b45309;border-radius:6px;padding:12px 16px;'
		'margin-bottom:16px;font-family:Arial,sans-serif;color:#78350f">'
		f'<b style="font-size:15px">{frappe.utils.escape_html(ec.AVISO_SISTEMA)}</b><br>'
		"Este e-mail foi gerado pelo sistema de controle de ponto a partir da conferência com o eSocial."
		"</div>"
	)
	linhas = [x for x in corpo.split(chr(10)) if ec.AVISO_SISTEMA not in x]
	texto = frappe.utils.escape_html(chr(10).join(linhas).strip()).replace(chr(10), "<br>")
	return f'{faixa}<div style="font-family:Arial,sans-serif;font-size:14px;line-height:1.5">{texto}</div>'


def tem_conta_de_saida() -> bool:
	return bool(frappe.db.exists("Email Account", {"default_outgoing": 1, "enable_outgoing": 1}))


def _nome_empresa(company: str) -> str:
	return frappe.db.get_value("Company", company, "company_name") or company


def _emails(texto: str) -> list[str]:
	lista = [
		e.strip() for e in str(texto or "").replace(";", ",").replace(chr(10), ",").split(",") if e.strip()
	]
	invalidos = [e for e in lista if not frappe.utils.validate_email_address(e)]
	if invalidos:
		frappe.throw(_("E-mail inválido: {0}").format(", ".join(invalidos)))
	return lista


@frappe.whitelist(methods=["POST"])
def enviar_email(nome: str, para: str, assunto: str, corpo: str, linhas, cc: str | None = None) -> dict:
	"""Envia o e-mail (texto editado pelo RH) com a planilha anexa e marca as divergências como cobradas."""
	_exigir()
	doc = frappe.get_doc(DOCTYPE, nome)
	destinos, copias = _emails(para), _emails(cc)
	if not destinos:
		frappe.throw(_("Informe o e-mail da contabilidade."))
	if not (assunto or "").strip() or not (corpo or "").strip():
		frappe.throw(_("O assunto e o texto do e-mail não podem ficar vazios."))
	if not tem_conta_de_saida():
		frappe.throw(
			_('Configure a conta de e-mail de saída (Email Account, "Default Outgoing") antes de enviar.')
		)
	escolhidas = _linhas_para_email(doc, frappe.parse_json(linhas) or [])
	frappe.flags.so_planilha = True
	try:
		planilha = exportar(nome)
	finally:
		frappe.flags.so_planilha = False
	frappe.sendmail(
		recipients=destinos,
		cc=copias,
		subject=assunto.strip(),
		message=_html_do_email(corpo),
		attachments=[{"fname": f"conferencia-folha-{doc.competencia}.xlsx", "fcontent": planilha}],
		reference_doctype=DOCTYPE,
		reference_name=doc.name,
		now=False,
	)
	agora = now_datetime()
	for d in escolhidas:
		d.situacao = "Cobrada do contador"
		d.tratado_por = frappe.session.user
		d.tratado_em = agora
	doc.save(ignore_permissions=True)
	doc.add_comment(
		"Comment", _("E-mail à contabilidade ({0}): {1}").format(", ".join(destinos), assunto.strip())
	)
	if not _contatos(doc.company)[0]:
		frappe.db.set_value("Configuracao eSocial", doc.company, "email_contabilidade", destinos[0])
	_atualizar_quadro()
	return {"situacao": doc.situacao, "cobradas": len(escolhidas)}


# ------------------------------------------------------------------ importação do arquivo do portal

PORTAL_ESOCIAL = "https://login.esocial.gov.br/login.aspx"


@frappe.whitelist()
def guia_importacao(competencia: str) -> dict:
	"""Passo a passo para baixar o arquivo no portal do eSocial, com o período certo da competência."""
	_exigir()
	from hrms_secullum_brasil.integrations.esocial import regras

	periodo(competencia)
	ini, fim = regras.janela_da_folha(competencia)
	de, ate = ini.strftime("%d/%m/%Y"), fim.strftime("%d/%m/%Y")
	return {
		"link": PORTAL_ESOCIAL,
		"inicio": f"{ini:%Y-%m-%d}",
		"fim": f"{fim:%Y-%m-%d}",
		"passos": [
			"Abra o portal do eSocial pelo link abaixo e entre com o certificado digital da empresa (ou gov.br do "
			"responsável).",
			"Escolha o perfil e o CNPJ da empresa que você vai conferir.",
			'No menu de cima, clique em "Download" e depois em "Solicitação".',
			f'Escolha "Todos os eventos" e preencha o período de {de} a {ate} (a folha de {competencia[5:]}/'
			f"{competencia[:4]} é transmitida até o dia 15 do mês seguinte; até 35 dias por pedido).",
			'Clique em "Solicitar". O eSocial prepara o arquivo em algumas horas.',
			'Volte em "Download" > "Consulta". Quando a situação for "Disponível", clique para baixar o ZIP '
			"(ele fica disponível por cerca de 7 dias).",
			'Aqui, clique em "Escolher o arquivo", selecione o ZIP baixado, confira o período e clique em "Importar".',
		],
		"avisos": [
			"O download pelo portal não usa os acessos diários do webservice da contabilidade.",
			"O portal aceita até 12 pedidos por dia; um por mês basta.",
			"O arquivo tem dados pessoais: depois de importar, apague-o do computador.",
		],
	}


@frappe.whitelist(methods=["POST"])
def importar_arquivo(company: str, inicio: str, fim: str) -> dict:
	"""Recebe o ZIP/XML baixado do portal, grava os eventos e refaz a conferência dos meses que ele cobre."""
	_exigir()
	if not frappe.db.exists("Configuracao eSocial", company):
		frappe.throw(_("Cadastre a Configuração eSocial da empresa {0}.").format(company))
	arquivo = (frappe.request.files or {}).get("arquivo") if frappe.request else None
	if arquivo is None:
		frappe.throw(_("Escolha o arquivo baixado do eSocial."))
	conteudo = arquivo.stream.read()
	resumo = esocial.importar_arquivo(
		company, conteudo, arquivo.filename or "", getdate(inicio), getdate(fim)
	)
	comps = set(resumo["competencias"])
	for comp in comps:
		conferir(company, comp, baixar=False)
	_atualizar_quadro()
	return resumo
