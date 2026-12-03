"""Simulador de funcionário (docs/PRD-simulador-funcionario.md).

O administrador escolhe o roteiro, informa quem vai participar e o celular; o simulador cria a empresa da simulação,
as regras e o colaborador (como se viesse do Secullum) e, a cada avanço, executa um passo do roteiro de
`engine/simulador.py`:
- bate o ponto do dia (e o dos dias normais antes dele), reapura e dispara o WhatsApp do dia seguinte na hora;
- faz o que um job ou o relógio fariam (prazo vencido, cobrança, monitoramento, alertas, feriado, vaga de cobertura).

O resto é o sistema de verdade: o participante aceita o WhatsApp, responde pelo celular e faz, como gestor e RH, o que
cada tarefa pede; o simulador só confere (VERIFICACOES). No fim: demissão (como se viesse do Secullum) e o cartão
ponto no formato do Secullum (`reports/cartao_secullum.py`).

A empresa da simulação (`Company.simulacao`) nunca envia nada ao Secullum e o WhatsApp dela não depende do
interruptor geral (`configuracao_ponto/simulacao.py`).
"""

import json
from datetime import date, datetime, timedelta
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, get_url, getdate, now_datetime, today

from hrms_secullum_brasil.engine import simulador as sim

DOCTYPE = "Simulacao de Funcionario"
NOTIFICACAO = "Notificacao WhatsApp"
PAPEIS = ("System Manager",)
DIAS_UTEIS = ("Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira")


def _exigir() -> None:
	frappe.only_for(PAPEIS)


def _r(doc) -> sim.Roteiro:
	return sim.roteiro(doc.get("roteiro"))


def _evento(doc, descricao: str, tipo: str = "Sistema") -> None:
	doc.append(
		"eventos",
		{"quando": now_datetime(), "passo": cint(doc.passo), "tipo": tipo, "descricao": descricao[:1000]},
	)


def _get_or_insert(doctype: str, filtros: dict, dados: dict):
	nome = frappe.db.get_value(doctype, filtros, "name")
	if nome:
		return frappe.get_doc(doctype, nome)
	doc = frappe.get_doc({"doctype": doctype, **dados})
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc


# ------------------------------------------------------------------ empresa, regras e colaborador


def _empresa(doc, ano: int) -> str:
	"""Uma empresa por simulação (o fechamento de uma não trava a outra)."""
	nome = sim.nome_da_empresa(doc.name)
	if not frappe.db.exists("Company", nome):
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": nome,
				"abbr": sim.sigla_da_empresa(doc.name),
				"default_currency": "BRL",
				"country": "Brazil",
				"create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": "Standard",
			}
		).insert(ignore_permissions=True)
	lista = f"Feriados {nome}"
	if not frappe.db.exists("Holiday List", lista):
		# sem feriados: o roteiro põe os seus (ação "feriado")
		frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": lista,
				"from_date": f"{ano - 1}-01-01",
				"to_date": f"{ano + 1}-12-31",
			}
		).insert(ignore_permissions=True)
	frappe.db.set_value(
		"Company",
		nome,
		{
			"simulacao": 1,
			"uf": "ES",
			"municipio": "Vitória",
			"holiday_list_ponto": lista,
			"default_holiday_list": lista,
			"dia_fechamento_folha": 0,
		},
	)
	frappe.clear_document_cache("Company", nome)
	_lista_da_empresa(nome, lista, ano)
	return nome


def _lista_da_empresa(company: str, lista: str, ano: int) -> None:
	"""HRMS v16: sem a Holiday List Assignment da empresa, atestado e férias não são aceitos."""
	if frappe.db.exists(
		"Holiday List Assignment", {"assigned_to": company, "holiday_list": lista, "docstatus": 1}
	):
		return
	doc = frappe.get_doc(
		{
			"doctype": "Holiday List Assignment",
			"applicable_for": "Company",
			"assigned_to": company,
			"holiday_list": lista,
			"from_date": f"{ano - 1}-01-01",
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()


def _gestor(doc, company: str) -> None:
	"""O administrador é o gestor da unidade simulada; o celular dele recebe as mensagens de gestor (opção)."""
	if frappe.db.exists("Destinatario do Termo", {"company": company, "parenttype": "Configuracao Apuracao"}):
		return
	recebe = cint(doc.get("gestor_recebe"))
	linha = frappe.get_doc(
		{
			"doctype": "Destinatario do Termo",
			"parent": "Configuracao Apuracao",
			"parenttype": "Configuracao Apuracao",
			"parentfield": "termo_destinatarios",
			"idx": 1000 + cint(frappe.db.count("Destinatario do Termo")),
			"company": company,
			"tipo": "Usuário",
			"user": doc.owner or frappe.session.user,
			"nome": f"{doc.participante} (gestor da simulação)",
			"email": frappe.db.get_value("User", doc.owner or frappe.session.user, "email"),
			"celular": doc.celular if recebe else "",
			"ve_ponto": 1,
			"recebe_avisos": recebe,
			"recebe_whatsapp": recebe,
			"recebe_email": 0,
		}
	)
	linha.db_insert()
	frappe.clear_document_cache("Configuracao Apuracao", "Configuracao Apuracao")


def _cargo(r: sim.Roteiro) -> str:
	_get_or_insert("Designation", {"designation_name": r.cargo}, {"designation_name": r.cargo})
	return r.cargo


def _cct(company: str, r: sim.Roteiro, ano: int) -> str:
	nome = frappe.db.get_value("Regra Sindical CCT", {"company": company}, "name")
	if nome:
		return nome
	cargo = _cargo(r)
	doc = frappe.get_doc(
		{
			"doctype": "Regra Sindical CCT",
			"company": company,
			"sindicato": "Sindicato da simulação",
			"uf": "ES",
			"vigencia_inicio": f"{ano - 1}-01-01",
			"cargos": [{"designation": cargo}],
			"parametros_cargo": [
				{
					"designation": cargo,
					"banco_padrao": int(r.banco_horas),
					"jornada_fragmentada": int(r.jornada_fragmentada),
					"pausa_paga_min": 15 if r.pausa_paga else 0,
				}
			],
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc.name


def _dias(*periodos, dias=DIAS_UTEIS) -> list[dict]:
	linha = {}
	for n, (entrada, saida) in enumerate(periodos, start=1):
		linha[f"entrada{n}"], linha[f"saida{n}"] = entrada, saida
	return [{"dia_semana": d, **linha} for d in dias]


JORNADAS = {
	"SIM-44H": {
		"tipo": "Fixa",
		"descricao": "Simulação: 44h (seg-sex 08-12/13-17, sáb 08-12)",
		"dias": [
			*_dias(("08:00", "12:00"), ("13:00", "17:00")),
			{"dia_semana": "Sábado", "entrada1": "08:00", "saida1": "12:00"},
		],
		"divisor": 220,
		"carga_semanal_minutos": 2640,
	},
	"SIM-40H": {
		"tipo": "Fixa",
		"descricao": "Simulação: 40h (seg-sex 08-12/13-16)",
		"dias": [
			*_dias(("08:00", "12:00"), ("13:00", "16:00")),
			{"dia_semana": "Sábado", "entrada1": "08:00", "saida1": "13:00"},
		],
		"divisor": 200,
		"carga_semanal_minutos": 2400,
		"numero_horario_secullum": 9040,  # a mudança de horário exige o "perfil do Secullum" igual
	},
	"SIM-HORISTA": {
		"tipo": "Horista",
		"descricao": "Simulação: instrutor horista 07-11",
		"dias": _dias(("07:00", "11:00")),
		"divisor": 1,
	},
	"SIM-ESCALA": {"tipo": "Escala", "descricao": "Simulação: escala", "dias": [], "divisor": 220},
	"SIM-ESTAGIO": {
		"tipo": "Fixa",
		"descricao": "Simulação: estágio 6h (seg-sex 08-14)",
		"dias": _dias(("08:00", "14:00")),
		"divisor": 150,
		"carga_semanal_minutos": 1800,
	},
	"SIM-PROFESSOR": {"tipo": "Professor", "descricao": "Simulação: professor", "dias": [], "divisor": 1},
}


def _perfil(company: str, chave: str, ano: int) -> str:
	codigo = f"{chave}-{frappe.db.get_value('Company', company, 'abbr')}"
	nome = frappe.db.get_value("Perfil de Jornada", {"codigo": codigo}, "name")
	if nome:
		return nome
	dados = dict(JORNADAS[chave])
	doc = frappe.get_doc(
		{
			"doctype": "Perfil de Jornada",
			"company": company,
			"codigo": codigo,
			"vigencia_inicio": f"{ano - 1}-01-01",
			**dados,
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc.name


def _cpf_livre(semente: str) -> str:
	for i in range(50):
		cpf = sim.cpf_ficticio(f"{semente}-{i}")
		if not frappe.db.exists("Employee", {"cpf": ["in", [cpf, sim.cpf_formatado(cpf)]]}):
			return cpf
	frappe.throw(_("Não foi possível gerar um CPF fictício livre."))


def _novo_colaborador(
	doc, company: str, r: sim.Roteiro, ano: int, nome: str, cpf: str, celular: str, **extras
):
	primeiro, _espaco, resto = nome.strip().partition(" ")
	emp = frappe.get_doc(
		{
			"doctype": "Employee",
			"first_name": primeiro,
			"last_name": f"{resto} (simulação)".strip(),
			"gender": frappe.db.get_value("Gender", {}, "name"),
			"date_of_birth": sim.NASCIMENTO,
			"date_of_joining": doc.inicio,
			"company": company,
			"designation": _cargo(r),
			"status": "Active",
			"cpf": cpf,
			"cell_number": celular,
			"perfil_jornada": _perfil(company, r.jornada, ano),
			"regra_cct": _cct(company, r, ano),
			"tipo_remuneracao": r.tipo_remuneracao,
			"holiday_list": frappe.db.get_value("Company", company, "default_holiday_list"),
			"create_user_permission": 0,
			**extras,
		}
	)
	emp.flags.ignore_permissions = True
	emp.flags.ignore_mandatory = True
	frappe.flags.importacao_secullum = True  # o cadastro "vem do Secullum"
	try:
		emp.insert()
	finally:
		frappe.flags.importacao_secullum = False
	return emp.name


def _colega(doc, company: str, nome: str) -> str:
	"""Colega fictício (sem celular): supervisor do estágio, quem falta na cobertura."""
	r = _r(doc)
	existente = frappe.db.get_value(
		"Employee", {"company": company, "first_name": nome.split()[0], "cell_number": ["in", ["", None]]}
	)
	if existente:
		return existente
	return _novo_colaborador(
		doc, company, r, getdate(doc.inicio).year, nome, _cpf_livre(f"{doc.name}-{nome}"), ""
	)


def _extras(r: sim.Roteiro, doc) -> dict:
	extras = {}
	if r.banco_horas:
		extras.update({"participa_banco_horas": 1, "banco_horas_desde": doc.inicio})
	if r.chave == "horista":
		extras.update({"cref_numero": "000000-G/ES", "cref_validade": add_days(today(), 20)})
	if r.chave == "professor":
		extras["valor_hora_aula"] = r.salario
	return extras


def _passo_seguro(doc, titulo: str, funcao, *args) -> None:
	"""Parte opcional da estrutura (salário, VA, TCE...): se falhar, fica no histórico e o resto segue."""
	frappe.db.savepoint("simulador_parte")
	try:
		funcao(*args)
	except Exception as exc:
		frappe.db.rollback(save_point="simulador_parte")
		frappe.clear_last_message()
		_evento(
			doc,
			_("{0}: não foi possível ({1}).").format(titulo, frappe.utils.strip_html(str(exc))[:300]),
			"Erro",
		)


def _salario(doc, r: sim.Roteiro) -> None:
	from hrms_secullum_brasil.configuracao_ponto.cargo_padrao import _gravar_salario

	_gravar_salario(doc.employee, Decimal(str(r.salario)), getdate(doc.inicio), [])


def _beneficios(doc, r: sim.Roteiro) -> None:
	"""VA fixo e prêmio de assiduidade (o roteiro do mês mostra os dois no fechamento)."""
	_get_or_insert(
		"Regra de Beneficio",
		{"company": doc.company, "tipo": "VA"},
		{
			"company": doc.company,
			"tipo": "VA",
			"descricao": "VA da simulação",
			"vigencia_inicio": getdate(doc.inicio).replace(day=1),
			"modo": "Fixo",
			"valor_mensal": 300,
			"valor_desconto_dia": 15,
			"desconta_falta": 1,
			"desconta_atestado": 0,
			"cargos": [{"designation": r.cargo}],
		},
	)
	premio = frappe.db.get_value("Salary Component", {"salary_component_abbr": "PREMIO"}, "name")
	if premio:
		_get_or_insert(
			"Regra de Premiacao",
			{"company": doc.company, "nome_premio": "Prêmio assiduidade (simulação)"},
			{
				"company": doc.company,
				"nome_premio": "Prêmio assiduidade (simulação)",
				"componente": premio,
				"valor": 200,
				"vigencia_inicio": getdate(doc.inicio).replace(day=1),
				"cargos": [{"designation": r.cargo}],
				"regras": [
					{
						"ordem": 1,
						"descricao": "Sem falta: 100%",
						"combinacao": "Todas",
						"acao": "Pagar percentual",
						"valor": 100,
						"ativa": 1,
					}
				],
				"condicoes": [
					{"regra": 1, "metrica": "faltas_injustificadas", "operador": "==", "limite": 0}
				],
				"senao_acao": "Não pagar",
			},
		)


def _tce(doc) -> None:
	supervisor = _colega(doc, doc.company, "Supervisora Exemplo")
	instituicao = _get_or_insert(
		"Instituicao de Ensino", {"nome": "Instituição (simulação)"}, {"nome": "Instituição (simulação)"}
	)
	agente = frappe.db.get_value("Agente de Integracao", {}, "name")
	tce = frappe.get_doc(
		{
			"doctype": "Termo de Compromisso de Estagio",
			"employee": doc.employee,
			"instituicao": instituicao.name,
			"agente": agente,
			"nivel_ensino": "Superior",
			"vigencia_inicio": doc.inicio,
			"vigencia_fim": add_days(doc.inicio, 364),
			"carga_diaria": 360,
			"carga_semanal": 1800,
			"bolsa": 1200,
			"auxilio_transporte": 150,
			"supervisor": supervisor,
			"seguro_fim": add_days(doc.inicio, 364),
		}
	)
	tce.insert(ignore_permissions=True)
	tce.submit()


def _grade_de_aulas(doc) -> None:
	aulas = []
	for dia in ("Segunda-feira", "Quarta-feira", "Sexta-feira"):
		aulas += [
			{"dia_semana": dia, "inicio": "08:00:00", "fim": "08:50:00", "turma": "6º A"},
			{"dia_semana": dia, "inicio": "08:50:00", "fim": "09:40:00", "turma": "7º B"},
		]
	for dia in ("Terça-feira", "Quinta-feira"):
		aulas.append({"dia_semana": dia, "inicio": "14:00:00", "fim": "14:50:00", "turma": "8º C"})
	inicio = getdate(doc.inicio)
	frappe.get_doc(
		{
			"doctype": "Grade de Aulas",
			"employee": doc.employee,
			"vigencia_inicio": inicio,
			"vigencia_fim": add_days(inicio, 180),
			"aulas_semanais": len(aulas),
			"aulas": aulas,
			"recessos": [
				{
					"inicio": add_days(inicio, 3),
					"fim": add_days(inicio, 4),
					"descricao": "Recesso (simulação)",
				}
			],
		}
	).insert(ignore_permissions=True)


def _admissao(doc) -> None:
	r = _r(doc)
	inicio, fim = sim.periodo(r, getdate(today()))
	doc.inicio, doc.fim = inicio, fim
	ano = inicio.year
	doc.company = _empresa(doc, ano)
	_gestor(doc, doc.company)
	doc.cpf = sim.CPF_SIMULACAO
	doc.nascimento = sim.NASCIMENTO
	doc.employee = _novo_colaborador(
		doc, doc.company, r, ano, doc.participante or "Participante", doc.cpf, doc.celular, **_extras(r, doc)
	)
	from hrms_secullum_brasil.apuracao.aceite_whatsapp import PAGINA

	doc.link_aceite = get_url(PAGINA)
	_passo_seguro(doc, _("Salário"), _salario, doc, r)
	if r.chave == "mes":
		_passo_seguro(doc, _("VA e prêmio"), _beneficios, doc, r)
	if r.chave == "estagiario":
		_passo_seguro(doc, _("TCE do estágio"), _tce, doc)
	if r.chave == "professor":
		_passo_seguro(doc, _("Grade de aulas"), _grade_de_aulas, doc)
	if r.chave == "comunicacao":
		_perfil(doc.company, "SIM-40H", ano)
	_evento(
		doc,
		_('Roteiro "{0}". Admitido {1} em {2} na {3}. CPF {4}, nascimento {5}.').format(
			r.titulo,
			doc.employee,
			frappe.utils.formatdate(doc.inicio),
			doc.company,
			sim.cpf_formatado(doc.cpf),
			frappe.utils.formatdate(doc.nascimento),
		),
	)


# ------------------------------------------------------------------ o dia


def _bater(employee: str, dia, horarios: tuple[str, ...]) -> None:
	"""As batidas do dia como se viessem do relógio pelo Secullum (marcação original)."""
	for texto in horarios:
		hora, minuto = (int(x) for x in texto.split(":"))
		momento = datetime(dia.year, dia.month, dia.day, hora, minuto)
		origem = f"SIM-{frappe.generate_hash(length=10)}"
		frappe.get_doc(
			{
				"doctype": "Secullum Checkin Raw",
				"employee": employee,
				"data": dia,
				"data_hora": momento,
				"status": "Ativa",
				"tipo_fonte": "Original",
				"tipo_origem": "RelogioPonto",
				"origem_id": origem,
				"hash": frappe.generate_hash(length=16),
				"chave_unica": f"{employee}|{momento.isoformat()}|{origem}",
			}
		).insert(ignore_permissions=True)


def _notificacoes(employee: str) -> set[str]:
	return set(frappe.get_all(NOTIFICACAO, filters={"employee": employee}, pluck="name"))


def _whatsapp_novos(doc, antes: set[str]) -> None:
	novas = _notificacoes(doc.employee) - antes
	for n in frappe.get_all(
		NOTIFICACAO,
		filters={"name": ["in", list(novas) or [""]]},
		fields=["situacao", "filtro", "texto", "destinatario"],
		order_by="creation asc",
	):
		detalhe = f" ({n.filtro})" if n.filtro else ""
		_evento(
			doc, f"WhatsApp ao {n.destinatario} — {n.situacao}{detalhe}: {(n.texto or '')[:300]}", "WhatsApp"
		)


def _apurar(doc, dia: date, horarios: tuple[str, ...], titulo: str, aviso: bool = True) -> None:
	from hrms_secullum_brasil.apuracao import dia_seguinte
	from hrms_secullum_brasil.apuracao.servico import reapurar_dia

	if horarios:
		_bater(doc.employee, dia, horarios)
	reapurar_dia(doc.employee, dia)
	inconsistencias = frappe.get_all(
		"Inconsistencia de Ponto",
		filters={"employee": doc.employee, "data": dia, "status": "Aberta"},
		pluck="tipo",
	)
	_evento(
		doc,
		_("{0} ({1}): batidas {2}. Pendências: {3}.").format(
			frappe.utils.formatdate(dia),
			titulo,
			" ".join(horarios) or _("nenhuma"),
			", ".join(sorted(set(inconsistencias))) or _("nenhuma"),
		),
	)
	# o WhatsApp do dia seguinte sai na hora (na vida real, na manhã seguinte); ausência planejada não avisa
	if aviso:
		dia_seguinte.avisar_dia(doc.employee, dia, agora=now_datetime() + timedelta(days=1))
	doc.ultimo_dia = dia


def _dias_normais(doc, ate: date) -> None:
	r = _r(doc)
	inicio, fim = getdate(doc.inicio), getdate(doc.fim)
	desde = add_days(getdate(doc.ultimo_dia), 1) if doc.get("ultimo_dia") else inicio
	for dia in sim.dias_normais(desde, ate, set(), sim.datas_com_evento(r, inicio, fim)):
		_apurar(doc, dia, sim.batidas_normais(r, dia), _("dia normal"))


# ------------------------------------------------------------------ ações do sistema


def _feriado(doc, dia: date) -> None:
	lista = frappe.db.get_value("Company", doc.company, "holiday_list_ponto")
	hl = frappe.get_doc("Holiday List", lista)
	if not any(getdate(h.holiday_date) == dia for h in hl.holidays):
		hl.append("holidays", {"holiday_date": dia, "description": "Feriado da simulação"})
		hl.flags.ignore_permissions = True
		hl.save()
	frappe.clear_cache()
	_evento(doc, _("{0} virou feriado na lista da empresa simulada.").format(frappe.utils.formatdate(dia)))


def _prazo_d1(doc, dia: date) -> None:
	from hrms_secullum_brasil.apuracao.dia_seguinte import escalonar

	marcados = escalonar(hoje=add_days(today(), 7), employee=doc.employee)
	_evento(
		doc, _("Prazo de resposta vencido: {0} aviso(s) sem resposta (vão para o termo).").format(marcados)
	)


def _cobrar_termo(doc, dia) -> None:
	from hrms_secullum_brasil.apuracao.termo_ocorrencias import cobrar_pendentes

	contagem = cobrar_pendentes(hoje=add_days(today(), 10), employee=doc.employee)
	_evento(
		doc,
		_("Prazo do termo vencido: gestor cobrado {0} vez(es); RH avisado {1} vez(es).").format(
			contagem.get("gestor", 0), contagem.get("rh", 0)
		),
	)


def _monitoramento(doc, dia: date) -> None:
	from hrms_secullum_brasil.apuracao.monitoramento_horistas import configuracao, verificar_colaborador

	cfg = configuracao()
	# a simulação liga o monitoramento só para o colaborador simulado, com limite 2 (sem mexer na configuração)
	cfg.update({"monitorar": True, "limite": 2, "avisar_gestor": True})
	alerta = verificar_colaborador(doc.employee, dia, cfg)
	_evento(doc, _("Monitoramento dos horistas: {0}.").format(alerta or _("sem alerta")))


def _lista_rh_horista(doc, dia: date) -> None:
	"""A lista diária ao RH (na vida real, às 8h30 para os números do RH): aqui, ao celular do participante."""
	from hrms_secullum_brasil.apuracao import whatsapp
	from hrms_secullum_brasil.apuracao.intervalo_horista import _trabalhado, link_do_dia
	from hrms_secullum_brasil.engine import intervalo_horista as ih

	if not frappe.db.exists(
		"Inconsistencia de Ponto",
		{"employee": doc.employee, "data": dia, "tipo": ih.TIPO, "status": "Aberta"},
	):
		_evento(
			doc, _("Lista do RH: nenhum horista sem intervalo em {0}.").format(frappe.utils.formatdate(dia))
		)
		return
	texto = ih.mensagem_rh(
		add_days(dia, 1),
		[
			ih.ItemRH(
				frappe.db.get_value("Employee", doc.employee, "employee_name"),
				dia,
				_trabalhado(doc.employee, dia),
				link_do_dia(doc.employee, dia, doc.company),
			)
		],
		0,
		get_url(f"/ponto/inconsistencias?tipo={ih.TIPO}"),
	)
	nome = whatsapp.criar(
		None, "RH", doc.celular, texto, chave=f"SIM-RH|{doc.name}|{dia}", company=doc.company
	)
	situacao = whatsapp.enviar(nome)
	_evento(doc, f"WhatsApp ao RH — {situacao}: {texto[:300]}", "WhatsApp")


def _alertas(doc, dia) -> None:
	from hrms_secullum_brasil.apuracao.instrutores import verificar_cref
	from hrms_secullum_brasil.seguranca_trabalho.alertas import verificar_aso_treinamentos, verificar_epi

	for funcao in (verificar_aso_treinamentos, verificar_epi, verificar_cref):
		_passo_seguro(doc, funcao.__name__, funcao)
	tipos = frappe.get_all(
		"Inconsistencia de Ponto", filters={"employee": doc.employee, "status": "Aberta"}, pluck="tipo"
	)
	_evento(doc, _("Alertas de saúde e segurança: {0}.").format(", ".join(sorted(set(tipos))) or _("nenhum")))


def _d1_de_novo(doc, dia: date) -> None:
	from hrms_secullum_brasil.apuracao.dia_seguinte import avisar_dia

	ontem = add_days(dia, -1)
	avisar_dia(doc.employee, ontem, agora=now_datetime() + timedelta(days=1))


ESCALA_DA_SEMANA = {  # dia da semana → (situação, horários)
	0: ("Trabalho", ("07:00", "10:00", "17:00", "20:00")),
	1: ("Trabalho", ("08:00", "12:00")),
	2: ("Neutro", ()),  # dia sem escala
	3: ("Trabalho", ("08:00", "12:00")),
	4: ("Trabalho", ("08:00", "12:00")),
	5: ("Trabalho", ("08:00", "12:00")),
	6: ("Repouso semanal", ()),
}


def _escala_passada(doc, dia) -> None:
	from hrms_secullum_brasil.configuracao_ponto.escala import obter_ou_criar_escala

	inicio = getdate(doc.inicio)
	for i in range(sim.DIAS):
		data = add_days(inicio, i)
		escala = obter_ou_criar_escala(doc.employee, data.year, data.month)
		situacao, horas = ESCALA_DA_SEMANA[data.weekday()]
		for linha in escala.dias:
			if getdate(linha.data) != data:
				continue
			linha.situacao = situacao
			for n in range(3):
				linha.set(f"entrada{n + 1}", f"{horas[2 * n]}:00" if len(horas) > 2 * n else None)
				linha.set(f"saida{n + 1}", f"{horas[2 * n + 1]}:00" if len(horas) > 2 * n + 1 else None)
			linha.observacao = "Escala da simulação"
		escala.flags.ignore_permissions = True
		escala.save()
	_evento(
		doc,
		_(
			"Escala da semana gravada como publicada (segunda fragmentada, quarta sem escala, domingo repouso)."
		),
	)


def _vaga_cobertura(doc, dia) -> None:
	from hrms_secullum_brasil.apuracao import cobertura

	colega = _colega(doc, doc.company, "Colega Exemplo")
	data = add_days(today(), 3)  # a regra das 48h da escala vale para a cobertura também
	resultado = cobertura.abrir(
		doc.company,
		str(data),
		[["14:00", "18:00"]],
		origem="Falta avisada",
		employee_ausente=colega,
		observacao="Falta avisada (simulação)",
	)
	ofertas = frappe.get_all(
		"Oferta de Cobertura",
		filters={"parent": resultado.get("name")},
		fields=["nome", "situacao", "motivo"],
	)
	if not ofertas:
		p = cobertura.parametros()
		_evento(
			doc,
			_("Fora do horário das ofertas: elas saem sozinhas a partir das {0}h (até as {1}h).").format(
				p.hora_inicio, p.hora_fim
			),
		)
	_evento(
		doc,
		_("Vaga de cobertura {0} aberta para {1} 14:00-18:00. Ofertas: {2}.").format(
			resultado.get("name"),
			frappe.utils.formatdate(data),
			"; ".join(f"{o.nome}: {o.situacao}{f' ({o.motivo})' if o.motivo else ''}" for o in ofertas)
			or _("nenhuma"),
		),
	)


def _rascunho_esquecido(doc, dia) -> None:
	from hrms_secullum_brasil.apuracao.cockpit_escala import avisar_rascunhos_esquecidos

	avisar_rascunhos_esquecidos()


def _previdenciario(doc, dia) -> None:
	from hrms_secullum_brasil.apuracao.previdenciario import atualizar_alertas

	alertas = atualizar_alertas(doc.employee)
	_evento(
		doc,
		_("Alerta previdenciário: {0}.").format(", ".join(alertas) or _("nenhum (lance o atestado com CID)")),
	)


def _ferias_concessao(doc, dia) -> None:
	tipo = frappe.db.get_single_value("Configuracao Apuracao", "leave_type_ferias") or "Férias"
	if not frappe.db.exists("Leave Type", tipo):
		_get_or_insert(
			"Leave Type",
			{"name": tipo},
			{"__newname": tipo, "leave_type_name": tipo, "max_leaves_allowed": 30},
		)
	alocacao = frappe.get_doc(
		{
			"doctype": "Leave Allocation",
			"employee": doc.employee,
			"leave_type": tipo,
			"from_date": doc.inicio,
			"to_date": add_days(doc.inicio, 364),
			"new_leaves_allocated": 30,
		}
	)
	alocacao.insert(ignore_permissions=True)
	alocacao.submit()
	_evento(doc, _("30 dias de férias concedidos ({0}).").format(tipo))


ACOES = {
	sim.FERIADO: _feriado,
	sim.PRAZO_D1: _prazo_d1,
	sim.COBRAR_TERMO: _cobrar_termo,
	sim.MONITORAMENTO: _monitoramento,
	sim.LISTA_RH_HORISTA: _lista_rh_horista,
	sim.ALERTAS: _alertas,
	sim.D1_DE_NOVO: _d1_de_novo,
	sim.ESCALA_PASSADA: _escala_passada,
	sim.VAGA_COBERTURA: _vaga_cobertura,
	sim.RASCUNHO_ESQUECIDO: _rascunho_esquecido,
	sim.PREVIDENCIARIO: _previdenciario,
	sim.FERIAS_CONCESSAO: _ferias_concessao,
}
ANTES_DAS_BATIDAS = (sim.FERIADO,)


def _executar(doc, indice: int) -> None:
	r = _r(doc)
	p = r.passos[indice]
	doc.passo = indice
	doc.passo_titulo = f"{indice}. {p.titulo}"
	if indice == 0:
		_admissao(doc)
	antes = _notificacoes(doc.employee)
	dia = sim.data_do_dia(getdate(doc.inicio), getdate(doc.fim), p)
	for acao in p.acoes:
		if acao in ANTES_DAS_BATIDAS:
			ACOES[acao](doc, dia)
	if dia:
		_dias_normais(doc, add_days(dia, -1))
		horarios = p.batidas or (sim.batidas_normais(r, dia) if p.fim else ())
		_apurar(doc, dia, horarios, p.titulo, p.aviso)
	for acao in p.acoes:
		if acao not in ANTES_DAS_BATIDAS:
			ACOES[acao](doc, dia or getdate(doc.get("ultimo_dia") or doc.inicio))
	_whatsapp_novos(doc, antes)
	if indice == r.ultimo:
		_evento(doc, _("Último passo: faça as tarefas e clique em Concluir."))


# ------------------------------------------------------------------ o que o participante já fez


def _manuais(doc) -> set[str]:
	try:
		return set(json.loads(doc.get("feitas_manuais") or "[]"))
	except ValueError:
		return set()


def _licenca_no_dia(emp: str, dia, lwp: bool | None = None) -> bool:
	for la in frappe.get_all(
		"Leave Application",
		filters={
			"employee": emp,
			"from_date": ["<=", dia],
			"to_date": [">=", dia],
			"docstatus": ["<", 2],
			"status": ["not in", ["Rejected", "Cancelled"]],
		},
		pluck="leave_type",
	):
		if lwp is None or bool(cint(frappe.db.get_value("Leave Type", la, "is_lwp"))) == lwp:
			return True
	return False


def _resposta_do_dia(emp: str, dia, situacao: str | None = None) -> bool:
	filtros = {"parenttype": "Resposta WhatsApp Ponto", "data": dia}
	pais = frappe.get_all("Resposta WhatsApp Ponto", filters={"employee": emp}, pluck="name")
	if not pais:
		return False
	filtros["parent"] = ["in", pais]
	if situacao:
		filtros["situacao"] = situacao
	return bool(frappe.db.exists("Resposta WhatsApp Ponto Dia", filtros))


def _tratamento(emp: str, dia, tipo: str) -> bool:
	return bool(
		frappe.db.exists("Tratamento de Ponto", {"employee": emp, "data": dia, "tipo": tipo, "docstatus": 1})
	)


def _termos(emp: str) -> list[str]:
	return frappe.get_all("Termo de Ocorrencias", filters={"employee": emp}, pluck="status")


def _aceites(emp: str) -> list:
	return frappe.get_all(
		"Aceite WhatsApp",
		filters={"employee": emp},
		fields=["acao", "registrado_em"],
		order_by="registrado_em asc",
	)


def _aceitou_de_novo_depois(emp: str, acao: str | None = None) -> bool:
	"""Houve a revogação (ou a volta a Pendente pela troca de celular) e depois um aceite novo."""
	linhas = _aceites(emp)
	if acao:
		marcos = [i for i, x in enumerate(linhas) if x.acao == acao]
		return bool(marcos) and any(x.acao == "Aceite" for x in linhas[marcos[0] + 1 :])
	return sum(1 for x in linhas if x.acao == "Aceite") >= 2


def _notificacao(emp: str, chave_like: str, **filtros) -> bool:
	return bool(frappe.db.exists(NOTIFICACAO, {"employee": emp, "chave": ["like", chave_like], **filtros}))


def verificar(doc, chave: str, dia, id_tarefa: str) -> bool:
	"""A conferência de uma tarefa do participante (dia = data do passo da tarefa)."""
	emp = doc.employee
	from hrms_secullum_brasil.apuracao import termo_ocorrencias as to

	if chave == sim.MANUAL:
		return id_tarefa in _manuais(doc)
	if chave == sim.ACEITE:
		return frappe.db.get_value("Employee", emp, "whatsapp_situacao") == "Aceito" or bool(
			frappe.db.exists("Aceite WhatsApp", {"employee": emp, "acao": "Aceite"})
		)
	if chave == sim.D1_RESPONDIDO:
		return _resposta_do_dia(emp, dia)
	if chave == sim.D1_APROVADO:
		return _resposta_do_dia(emp, dia, "Aprovado")
	if chave == sim.D1_RECUSADO:
		return _resposta_do_dia(emp, dia, "Recusado")
	if chave == sim.ATESTADO:
		return _licenca_no_dia(emp, dia) or bool(
			frappe.db.exists(
				"Atestado Medico",
				{"employee": emp, "data_inicio": ["<=", dia], "data_fim": [">=", dia], "docstatus": 1},
			)
		)
	if chave == sim.ATESTADO_CID:
		return bool(
			frappe.db.exists(
				"Atestado Medico",
				{
					"employee": emp,
					"data_inicio": ["<=", dia],
					"data_fim": [">=", dia],
					"docstatus": 1,
					"cid": ["is", "set"],
				},
			)
		)
	if chave in (sim.LICENCA, sim.FERIAS):
		return _licenca_no_dia(emp, dia, lwp=False)
	if chave == sim.LICENCA_NR:
		return _licenca_no_dia(emp, dia, lwp=True)
	if chave == sim.FALTA_JUSTIFICADA:
		return _tratamento(emp, dia, "Falta justificada")
	if chave == sim.ABONO_PARCIAL:
		return _tratamento(emp, dia, "Abono parcial")
	if chave == sim.TERMO_EMITIDO:
		return any(s != to.CANCELADO for s in _termos(emp))
	if chave == sim.TERMO_ASSINADO:
		return any(s in (to.CONFORME, to.COM_ALTERACAO) for s in _termos(emp))
	if chave == sim.TERMO_NAO_RECONHECE:
		# o termo pelo celular é só ciência (RH, 03/12/2026): a tarefa é assinar deixando uma observação
		return bool(
			frappe.db.exists(
				"Termo de Ocorrencias",
				{
					"employee": emp,
					"status": ["in", [to.CONFORME, to.COM_ALTERACAO]],
					"observacoes": ["is", "set"],
				},
			)
		)
	if chave == sim.TERMO_RECUSADO:
		return to.RECUSADO in _termos(emp)
	if chave == sim.ASO:
		return bool(frappe.db.exists("ASO", {"employee": emp}))
	if chave == sim.EPI:
		return bool(frappe.db.exists("Entrega de EPI", {"employee": emp, "docstatus": 1}))
	if chave == sim.AVISO_ATRASO:
		return _notificacao(emp, "ATRS:%")
	if chave == sim.COBRANCA:
		return _notificacao(emp, "D1-cartao%")
	if chave == sim.FECHAMENTO_BANCO:
		return bool(frappe.db.exists("Fechamento Banco de Horas", {"company": doc.company, "docstatus": 1}))
	if chave == sim.FECHAMENTO_PONTO:
		return bool(frappe.db.exists("Fechamento de Ponto", {"company": doc.company, "docstatus": 1}))
	if chave == sim.INTERVALO_HORISTA:
		return not frappe.db.exists(
			"Inconsistencia de Ponto",
			{"employee": emp, "data": dia, "tipo": "intervalo_nao_marcado_horista", "status": "Aberta"},
		) and bool(frappe.db.exists("Tratamento de Ponto", {"employee": emp, "data": dia, "docstatus": 1}))
	if chave == sim.FILA_CONFERIDA:
		return _notificacao(emp, "D1-oficial%", situacao=["!=", "Aguardando envio manual"])
	if chave == sim.CIENTE_HORISTA:
		return bool(frappe.db.exists("Alerta Horista", {"employee": emp, "ciente_em": ["is", "set"]}))
	if chave == sim.DISPONIBILIDADE:
		return bool(
			frappe.db.exists(
				"Indisponibilidade", {"employee": emp, "situacao": ["in", ["Aprovada", "Recusada"]]}
			)
		)
	if chave == sim.ESCALA_PUBLICADA:
		return bool(
			frappe.db.exists(
				"Publicacao de Escala Linha", {"employee": emp, "parenttype": "Publicacao de Escala"}
			)
		)
	if chave == sim.CONVITE:
		return bool(
			frappe.db.exists(
				"Convite de Turno Resposta",
				{"employee": emp, "resposta": "Posso", "parenttype": "Convite de Turno"},
			)
		)
	if chave == sim.COBERTURA:
		return bool(frappe.db.exists("Vaga de Cobertura", {"vencedor_employee": emp}))
	if chave == sim.TROCA_ESCALA:
		return bool(frappe.db.exists("Troca de Escala", {"employee": emp, "docstatus": 1}))
	if chave == sim.ALTERACAO_HORARIO:
		return bool(
			frappe.db.exists(
				"Alteracao de Jornada Linha",
				{"employee": emp, "assinatura": ["!=", "Pendente"], "parenttype": "Alteracao de Jornada"},
			)
		)
	if chave == sim.HORARIO_ASSINADO:
		return bool(
			frappe.db.exists(
				"Alteracao de Jornada Linha",
				{
					"employee": emp,
					"assinatura": ["in", ["Assinado", "Assinado em papel"]],
					"parenttype": "Alteracao de Jornada",
				},
			)
		)
	if chave == sim.CELULAR_TROCADO:
		return _aceitou_de_novo_depois(emp)
	if chave == sim.ACEITE_REVOGADO:
		return _aceitou_de_novo_depois(emp, "Revogação")
	return False


def feitas(doc) -> dict[str, bool]:
	if not doc.employee:
		return {}
	r = _r(doc)
	inicio, fim = getdate(doc.inicio), getdate(doc.fim)
	saida = {}
	for id_, t, indice in sim.tarefas_ate(cint(doc.passo), r.chave):
		dia = sim.data_do_dia(inicio, fim, r.passos[indice]) or fim
		try:
			saida[id_] = verificar(doc, t.chave, dia, id_)
		except Exception:
			frappe.log_error(title=f"Simulador: conferência {id_}")
			saida[id_] = False
	return saida


# ------------------------------------------------------------------ avanço e conclusão


def _agendar_proximo(doc) -> None:
	doc.proximo_avanco = sim.proximo_avanco(now_datetime(), cint(doc.avancar_a_cada))


def _avancar(doc) -> None:
	if doc.situacao not in ("Rascunho", "Em andamento"):
		frappe.throw(_("A simulação {0} está {1}.").format(doc.name, doc.situacao))
	proximo = cint(doc.passo) + 1
	if proximo > _r(doc).ultimo:
		frappe.throw(_("O roteiro já chegou ao último passo: use Concluir."))
	frappe.db.savepoint("simulador")
	try:
		_executar(doc, proximo)
	except Exception as exc:
		frappe.db.rollback(save_point="simulador")
		frappe.log_error(title=f"Simulador de funcionário: {doc.name} passo {proximo}")
		doc.reload()
		_evento(doc, _("Erro no passo {0}: {1}").format(proximo, str(exc)[:500]), "Erro")
		doc.save(ignore_permissions=True)
		frappe.db.commit()  # o erro fica no histórico mesmo com o throw abaixo
		frappe.throw(_("O passo {0} não foi concluído: {1}").format(proximo, str(exc)[:300]))
	doc.situacao = "Em andamento"
	_agendar_proximo(doc)
	doc.save(ignore_permissions=True)


def _concluir(doc, forcar: bool = False) -> None:
	r = _r(doc)
	if cint(doc.passo) < r.ultimo:
		frappe.throw(_("Termine o roteiro antes de concluir."))
	if not sim.pode_concluir(feitas(doc), forcar, r.chave):
		frappe.throw(
			_("O termo de ocorrências ainda não foi resolvido. Use Concluir sem o termo para seguir.")
		)
	if r.demitir:
		_demitir(doc)
	_gerar_espelho(doc)
	doc.situacao = "Concluída"
	doc.proximo_avanco = None
	doc.passo_titulo = _("Concluída")
	doc.save(ignore_permissions=True)


def _demitir(doc) -> None:
	emp = frappe.get_doc("Employee", doc.employee)
	if emp.status == "Left":
		return
	emp.relieving_date = doc.fim
	emp.status = "Left"
	emp.reason_for_leaving = _("Fim da simulação")
	emp.flags.ignore_permissions = True
	emp.flags.ignore_mandatory = True
	frappe.flags.importacao_secullum = True
	try:
		emp.save()
	finally:
		frappe.flags.importacao_secullum = False
	_evento(doc, _("Demitido em {0} (como se viesse do Secullum).").format(frappe.utils.formatdate(doc.fim)))


def _gerar_espelho(doc) -> None:
	from hrms_secullum_brasil.reports import cartao_secullum

	conteudo = cartao_secullum.pdf(doc.employee, getdate(doc.inicio), getdate(doc.fim))
	arquivo = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"cartao-ponto-{doc.name}.pdf",
			"attached_to_doctype": DOCTYPE,
			"attached_to_name": doc.name,
			"attached_to_field": "espelho",
			"is_private": 1,
			"content": conteudo,
		}
	).insert(ignore_permissions=True)
	doc.espelho = arquivo.file_url
	_evento(doc, _("Cartão ponto no formato do Secullum gerado."))


# ------------------------------------------------------------------ botões e tela


def _doc(nome: str):
	_exigir()
	return frappe.get_doc(DOCTYPE, nome)


@frappe.whitelist()
def iniciar(nome: str) -> dict:
	doc = _doc(nome)
	if cint(doc.passo) >= 0:
		frappe.throw(_("A simulação já começou."))
	_avancar(doc)
	return estado(nome)


@frappe.whitelist()
def avancar(nome: str) -> dict:
	doc = _doc(nome)
	_avancar(doc)
	return estado(nome)


@frappe.whitelist()
def concluir(nome: str, forcar: int = 0) -> dict:
	doc = _doc(nome)
	_concluir(doc, bool(cint(forcar)))
	return estado(nome)


@frappe.whitelist()
def marcar_manual(nome: str, tarefa: str) -> dict:
	"""Tarefa de conferir na tela: o participante marca como feita."""
	doc = _doc(nome)
	manuais = _manuais(doc) | {tarefa}
	doc.db_set("feitas_manuais", json.dumps(sorted(manuais)))
	return estado(nome)


@frappe.whitelist()
def gerar_espelho(nome: str) -> dict:
	doc = _doc(nome)
	if not doc.employee:
		frappe.throw(_("A simulação ainda não começou."))
	_gerar_espelho(doc)
	doc.save(ignore_permissions=True)
	return estado(nome)


@frappe.whitelist()
def encerrar(nome: str) -> dict:
	"""Para a simulação (o colaborador é demitido no último dia já simulado). Os registros ficam para consulta."""
	doc = _doc(nome)
	if doc.employee and frappe.db.get_value("Employee", doc.employee, "status") != "Left":
		doc.fim = getdate(doc.get("ultimo_dia") or doc.inicio)
		_demitir(doc)
	doc.situacao = "Encerrada"
	doc.proximo_avanco = None
	_evento(doc, _("Simulação encerrada pelo administrador."))
	doc.save(ignore_permissions=True)
	return estado(nome)


@frappe.whitelist()
def roteiros() -> list[dict]:
	_exigir()
	return [
		{"chave": r.chave, "titulo": r.titulo, "resumo": r.resumo, "passos": len(r.passos)}
		for r in sim.ROTEIROS.values()
	]


@frappe.whitelist()
def estado(nome: str) -> dict:
	"""O quadro da tela: roteiro com datas, o que o participante precisa fazer e os atalhos."""
	doc = _doc(nome)
	r = _r(doc)
	indice = cint(doc.passo)
	ok = feitas(doc)
	if doc.inicio:
		inicio, fim = getdate(doc.inicio), getdate(doc.fim)
	else:
		inicio, fim = sim.periodo(r, getdate(today()))
	return {
		"roteiro": {"chave": r.chave, "titulo": r.titulo, "resumo": r.resumo},
		"passo": indice,
		"ultimo": r.ultimo,
		"situacao": doc.situacao,
		"passos": [
			{
				"indice": p.indice,
				"titulo": p.titulo,
				"acontece": p.acontece,
				"data": str(d) if (d := sim.data_do_dia(inicio, fim, p)) else None,
				"batidas": " ".join(p.batidas),
				"feito": p.indice <= indice,
			}
			for p in r.passos
		],
		"tarefas": sim.lista_de_tarefas(indice, ok, r.chave),
		"pode_avancar": doc.situacao in ("Rascunho", "Em andamento") and indice < r.ultimo,
		"pode_concluir": doc.situacao == "Em andamento" and indice >= r.ultimo,
		"cpf": sim.cpf_formatado(doc.cpf) if doc.cpf else None,
		"cartao": f"/ponto/cartao/{doc.employee}" if doc.employee else None,
		"link_aceite": doc.link_aceite,
	}


def avancar_pendentes() -> int:
	"""Cron de 5 em 5 minutos: avança as simulações cujo horário chegou (e conclui a que já tem o termo resolvido)."""
	agora = now_datetime()
	feitos = 0
	for nome in frappe.get_all(DOCTYPE, filters={"situacao": "Em andamento"}, pluck="name"):
		doc = frappe.get_doc(DOCTYPE, nome)
		r = _r(doc)
		ok = feitas(doc)
		proximo = get_datetime(doc.proximo_avanco) if doc.proximo_avanco else None
		try:
			if cint(doc.passo) >= r.ultimo:
				if cint(doc.avancar_a_cada) > 0 and sim.pode_concluir(ok, chave=r.chave) and _tem_termo(r):
					_concluir(doc)
					feitos += 1
			elif sim.pode_avancar_sozinho(
				cint(doc.passo), ok, agora, proximo, cint(doc.avancar_a_cada), r.chave
			):
				_avancar(doc)
				feitos += 1
		except Exception:
			frappe.log_error(title=f"Simulador de funcionário: {nome}")
		frappe.db.commit()
	return feitos


def _tem_termo(r: sim.Roteiro) -> bool:
	"""Sem termo no roteiro, a conclusão é manual (o participante fecha quando terminar as tarefas)."""
	return any(t.chave in sim.CONCLUEM for p in r.passos for t in p.tarefas)
