"""Simulador de funcionário (docs/PRD-simulador-funcionario.md).

O administrador cadastra quem vai participar e o celular; o simulador cria a empresa de simulação e o colaborador
(como se viessem do Secullum) e, a cada avanço, "bate o ponto" de um dia da semana simulada conforme o roteiro de
`engine/simulador.py`, reapura e dispara o WhatsApp do dia seguinte na hora. O resto é o sistema de verdade: o
participante aceita o WhatsApp, responde pelo celular e trata as pendências no painel. No fim: demissão (como se
viesse do Secullum) e o cartão ponto no formato do Secullum (`reports/cartao_secullum.py`).

A empresa de simulação (`Company.simulacao`) nunca envia nada ao Secullum e o WhatsApp dela não depende do
interruptor geral (`configuracao_ponto/simulacao.py`).
"""

from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, get_url, getdate, now_datetime, today

from hrms_secullum_brasil.engine import simulador as sim

DOCTYPE = "Simulacao de Funcionario"
NOTIFICACAO = "Notificacao WhatsApp"
PAPEIS = ("System Manager",)


def _exigir() -> None:
	frappe.only_for(PAPEIS)


def _evento(doc, descricao: str, tipo: str = "Sistema") -> None:
	doc.append(
		"eventos",
		{"quando": now_datetime(), "passo": cint(doc.passo), "tipo": tipo, "descricao": descricao[:1000]},
	)


# ------------------------------------------------------------------ estrutura (empresa, regras, colaborador)


def _empresa(ano: int) -> str:
	if not frappe.db.exists("Company", sim.EMPRESA):
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": sim.EMPRESA,
				"abbr": sim.SIGLA,
				"default_currency": "BRL",
				"country": "Brazil",
				"create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": "Standard",
			}
		).insert(ignore_permissions=True)
	nome_lista = f"Simulação {ano}"
	if not frappe.db.exists("Holiday List", nome_lista):
		# sem feriados: o roteiro fica igual em qualquer semana
		frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": nome_lista,
				"from_date": f"{ano - 1}-01-01",
				"to_date": f"{ano + 1}-12-31",
			}
		).insert(ignore_permissions=True)
	frappe.db.set_value(
		"Company",
		sim.EMPRESA,
		{
			"simulacao": 1,
			"uf": "ES",
			"municipio": "Vitória",
			"holiday_list_ponto": nome_lista,
			"default_holiday_list": nome_lista,
			"dia_fechamento_folha": 0,
		},
	)
	frappe.clear_document_cache("Company", sim.EMPRESA)
	_lista_da_empresa(sim.EMPRESA, nome_lista, ano)
	return sim.EMPRESA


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


def _cargo() -> str:
	if not frappe.db.exists("Designation", sim.CARGO):
		frappe.get_doc({"doctype": "Designation", "designation_name": sim.CARGO}).insert(
			ignore_permissions=True
		)
	return sim.CARGO


def _cct(company: str, ano: int) -> str:
	nome = frappe.db.get_value("Regra Sindical CCT", {"company": company}, "name")
	if nome:
		return nome
	doc = frappe.get_doc(
		{
			"doctype": "Regra Sindical CCT",
			"company": company,
			"sindicato": "Sindicato da simulação",
			"uf": "ES",
			"vigencia_inicio": f"{ano - 1}-01-01",
			"cargos": [{"designation": sim.CARGO}],
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc.name


def _perfil(company: str, ano: int) -> str:
	nome = frappe.db.get_value("Perfil de Jornada", {"codigo": "SIM-44H"}, "name")
	if nome:
		return nome
	uteis = ("Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira")
	doc = frappe.get_doc(
		{
			"doctype": "Perfil de Jornada",
			"company": company,
			"codigo": "SIM-44H",
			"descricao": "Simulação: 44h (seg-sex 08-12/13-17, sáb 08-12)",
			"tipo": "Fixa",
			"vigencia_inicio": f"{ano - 1}-01-01",
			"divisor": 220,
			"dias": [
				{
					"dia_semana": d,
					"entrada1": "08:00",
					"saida1": "12:00",
					"entrada2": "13:00",
					"saida2": "17:00",
				}
				for d in uteis
			]
			+ [{"dia_semana": "Sábado", "entrada1": "08:00", "saida1": "12:00"}],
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


def _colaborador(doc, company: str, ano: int) -> str:
	primeiro, _espaco, resto = (doc.participante or "Participante").strip().partition(" ")
	emp = frappe.get_doc(
		{
			"doctype": "Employee",
			"first_name": primeiro,
			"last_name": f"{resto} (simulação)".strip(),
			"gender": frappe.db.get_value("Gender", {}, "name"),
			"date_of_birth": sim.NASCIMENTO,
			"date_of_joining": doc.inicio,
			"company": company,
			"designation": _cargo(),
			"status": "Active",
			"cpf": doc.cpf,
			"cell_number": doc.celular,
			"perfil_jornada": _perfil(company, ano),
			"regra_cct": _cct(company, ano),
			"tipo_remuneracao": "Mensalista",
			"holiday_list": frappe.db.get_value("Company", company, "default_holiday_list"),
			"create_user_permission": 0,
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


# ------------------------------------------------------------------ o que o participante já fez


def feitas(doc) -> dict[str, bool]:
	if not doc.employee:
		return {}
	emp = doc.employee
	dia5 = sim.data_do_passo(getdate(doc.inicio), 5)
	termos = frappe.get_all("Termo de Ocorrencias", filters={"employee": emp}, pluck="status")
	from hrms_secullum_brasil.apuracao import termo_ocorrencias as to

	return {
		sim.ACEITE: frappe.db.get_value("Employee", emp, "whatsapp_situacao") == "Aceito",
		sim.D1_RESPONDIDO: bool(frappe.db.exists("Resposta WhatsApp Ponto", {"employee": emp})),
		sim.D1_APROVADO: bool(
			frappe.db.exists(
				"Resposta WhatsApp Ponto", {"employee": emp, "situacao": ["in", ["Aprovada", "Parcial"]]}
			)
		),
		sim.ATESTADO: bool(
			frappe.db.exists(
				"Leave Application",
				{
					"employee": emp,
					"from_date": ["<=", dia5],
					"to_date": [">=", dia5],
					"docstatus": ["<", 2],
					"status": ["not in", ["Rejected", "Cancelled"]],
				},
			)
		),
		sim.TERMO_EMITIDO: any(s != to.CANCELADO for s in termos),
		sim.TERMO_ASSINADO: any(s in (to.CONFORME, to.COM_ALTERACAO) for s in termos),
	}


# ------------------------------------------------------------------ passos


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
		fields=["situacao", "filtro", "texto"],
		order_by="creation asc",
	):
		detalhe = f" ({n.filtro})" if n.filtro else ""
		_evento(doc, f"WhatsApp {n.situacao}{detalhe}: {(n.texto or '')[:300]}", "WhatsApp")


def _admissao(doc) -> None:
	inicio = sim.segunda_da_semana(getdate(today()))
	ano = inicio.year
	doc.inicio, doc.fim = inicio, sim.fim_da_semana(inicio)
	company = _empresa(ano)
	doc.cpf = _cpf_livre(doc.name)
	doc.nascimento = sim.NASCIMENTO
	doc.company = company
	doc.employee = _colaborador(doc, company, ano)
	from hrms_secullum_brasil.apuracao.aceite_whatsapp import PAGINA

	doc.link_aceite = get_url(PAGINA)
	_evento(
		doc,
		_("Admitido {0} em {1}. CPF {2}, nascimento {3}.").format(
			doc.employee,
			frappe.utils.formatdate(doc.inicio),
			sim.cpf_formatado(doc.cpf),
			frappe.utils.formatdate(doc.nascimento),
		),
	)


def _dia(doc, indice: int) -> None:
	from hrms_secullum_brasil.apuracao import dia_seguinte
	from hrms_secullum_brasil.apuracao.servico import reapurar_dia

	passo = sim.passo(indice)
	dia = sim.data_do_passo(getdate(doc.inicio), indice)
	antes = _notificacoes(doc.employee)
	if passo.batidas:
		_bater(doc.employee, dia, passo.batidas)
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
			passo.titulo,
			" ".join(passo.batidas) or _("nenhuma"),
			", ".join(sorted(set(inconsistencias))) or _("nenhuma"),
		),
	)
	# o WhatsApp do dia seguinte sai na hora (na vida real, na manhã seguinte)
	dia_seguinte.avisar_dia(doc.employee, dia, agora=now_datetime() + timedelta(days=1))
	_whatsapp_novos(doc, antes)


def _executar(doc, indice: int) -> None:
	doc.passo = indice
	doc.passo_titulo = f"{indice}. {sim.passo(indice).titulo}"
	if indice == 0:
		_admissao(doc)
	elif indice <= sim.DIAS:
		_dia(doc, indice)
	else:
		_evento(doc, _("Semana encerrada: emita o termo de ocorrências e assine pelo celular."))


def _agendar_proximo(doc) -> None:
	doc.proximo_avanco = sim.proximo_avanco(now_datetime(), cint(doc.avancar_a_cada))


def _avancar(doc) -> None:
	if doc.situacao not in ("Rascunho", "Em andamento"):
		frappe.throw(_("A simulação {0} está {1}.").format(doc.name, doc.situacao))
	proximo = cint(doc.passo) + 1
	if proximo > sim.ULTIMO:
		frappe.throw(_("A semana já terminou: use Concluir (demissão e espelho)."))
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
	if cint(doc.passo) < sim.ULTIMO:
		frappe.throw(_("Termine a semana antes de concluir."))
	if not sim.pode_concluir(feitas(doc), forcar):
		frappe.throw(
			_("O termo de ocorrências ainda não foi assinado. Use Concluir sem o termo para seguir.")
		)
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
		doc.fim = sim.data_do_passo(getdate(doc.inicio), max(cint(doc.passo), 1))
		_demitir(doc)
	doc.situacao = "Encerrada"
	doc.proximo_avanco = None
	_evento(doc, _("Simulação encerrada pelo administrador."))
	doc.save(ignore_permissions=True)
	return estado(nome)


@frappe.whitelist()
def estado(nome: str) -> dict:
	"""O quadro da tela: roteiro com datas, o que o participante precisa fazer e os atalhos."""
	doc = _doc(nome)
	indice = cint(doc.passo)
	ok = feitas(doc)
	inicio = getdate(doc.inicio) if doc.inicio else sim.segunda_da_semana(getdate(today()))
	return {
		"passo": indice,
		"situacao": doc.situacao,
		"roteiro": [
			{
				"indice": p.indice,
				"titulo": p.titulo,
				"acontece": p.acontece,
				"data": str(sim.data_do_passo(inicio, p.indice)) if 1 <= p.indice <= sim.DIAS else None,
				"batidas": " ".join(p.batidas),
				"feito": p.indice <= indice,
			}
			for p in sim.ROTEIRO
		],
		"tarefas": sim.lista_de_tarefas(indice, ok),
		"pode_avancar": doc.situacao in ("Rascunho", "Em andamento") and indice < sim.ULTIMO,
		"pode_concluir": doc.situacao == "Em andamento" and indice >= sim.ULTIMO,
		"termo_assinado": bool(ok.get(sim.TERMO_ASSINADO)),
		"cpf": sim.cpf_formatado(doc.cpf) if doc.cpf else None,
		"cartao": f"/ponto/cartao/{doc.employee}" if doc.employee else None,
		"link_aceite": doc.link_aceite,
	}


def avancar_pendentes() -> int:
	"""Cron de 5 em 5 minutos: avança as simulações cujo horário chegou (e conclui a que já tem o termo assinado)."""
	agora = now_datetime()
	feitos = 0
	for nome in frappe.get_all(DOCTYPE, filters={"situacao": "Em andamento"}, pluck="name"):
		doc = frappe.get_doc(DOCTYPE, nome)
		ok = feitas(doc)
		proximo = get_datetime(doc.proximo_avanco) if doc.proximo_avanco else None
		try:
			if cint(doc.passo) >= sim.ULTIMO:
				if cint(doc.avancar_a_cada) > 0 and sim.pode_concluir(ok):
					_concluir(doc)
					feitos += 1
			elif sim.pode_avancar_sozinho(cint(doc.passo), ok, agora, proximo, cint(doc.avancar_a_cada)):
				_avancar(doc)
				feitos += 1
		except Exception:
			frappe.log_error(title=f"Simulador de funcionário: {nome}")
		frappe.db.commit()
	return feitos
