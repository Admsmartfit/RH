"""Resolver ASO e uniforme/EPI direto do cartão "Segurança do trabalho pendente" do quadro de tarefas (pedido do
administrador, 02/12/2026): a lista do que falta por colaborador e dois atalhos — registrar o ASO admissional e a
entrega dos itens que faltam. Quem pode é o RH (as permissões dos DocTypes continuam valendo). Depois de gravar, o
alerta é conferido de novo e o cartão é recontado (some quando zera)."""

import frappe
from frappe import _
from frappe.utils import getdate, today

from hrms_secullum_brasil.apuracao import tarefas_auto as auto
from hrms_secullum_brasil.engine.epi import item_obrigatorio
from hrms_secullum_brasil.seguranca_trabalho import alertas

PAPEIS = ("System Manager", "RH Ponto")


def _sem_entrega(emp, itens, cargos) -> list[str]:
	movimentos = alertas._movimentos(emp.name)
	return [
		i.name
		for i in itens
		if item_obrigatorio(cargos.get(i.name, ()), emp.designation)
		and not any(tipo == "Entrega" for _d, tipo, _q in movimentos.get(i.name, []))
	]


@frappe.whitelist()
def pendentes(company: str) -> list[dict]:
	"""Por colaborador da unidade: ASO admissional faltando, itens sem entrega e os outros alertas abertos."""
	frappe.only_for((*PAPEIS, "Gestor Ponto"))
	desde = frappe.utils.add_days(getdate(today()), -auto.DIAS_ASO_ADMISSIONAL)
	abertos = frappe.get_all(
		"Inconsistencia de Ponto",
		filters={"company": company, "tipo": ["in", list(auto.TIPOS_SEGURANCA)], "status": "Aberta"},
		fields=["employee", "tipo"],
	)
	por_emp: dict[str, set] = {}
	for x in abertos:
		por_emp.setdefault(x.employee, set()).add(x.tipo)
	novos = frappe.get_all(
		"Employee",
		filters={"company": company, "status": "Active", "date_of_joining": [">=", desde]},
		pluck="name",
	)
	com_aso = set(frappe.get_all("ASO", filters={"employee": ["in", novos or [""]]}, pluck="employee"))
	sem_aso = {e for e in novos if e not in com_aso}
	itens, cargos = alertas._itens()
	saida = []
	for nome in sorted(set(por_emp) | sem_aso):
		emp = frappe.db.get_value(
			"Employee", nome, ["name", "employee_name", "designation", "date_of_joining"], as_dict=True
		)
		tipos = por_emp.get(nome, set())
		saida.append(
			{
				"employee": nome,
				"nome": emp.employee_name,
				"admissao": str(emp.date_of_joining or ""),
				"aso_pendente": nome in sem_aso or "aso_vencido" in tipos,
				"itens_sem_entrega": _sem_entrega(emp, itens, cargos) if "epi_sem_entrega" in tipos else [],
				"outros": [
					auto.TIPOS_SEGURANCA[t]
					for t in sorted(tipos)
					if t not in ("aso_vencido", "epi_sem_entrega")
				],
			}
		)
	return saida


def _recontar(employee: str) -> None:
	emp = frappe.db.get_value(
		"Employee",
		employee,
		["name", "employee_name", "designation", "date_of_joining", "relieving_date", "status"],
		as_dict=True,
	)
	itens, cargos = alertas._itens()
	hoje = getdate(today())
	if itens:
		prazo = frappe.db.get_single_value("Configuracao Apuracao", "epi_prazo_primeira_entrega") or 0
		alertas.conferir_colaborador(
			emp, itens, cargos, hoje, int(prazo) or alertas.PRAZO_PRIMEIRA_ENTREGA_DIAS
		)
	alertas._conferir_aso(emp, hoje)
	abertas = auto._por_unidade("seguranca_pendente", auto._seguranca())
	auto.fechar_resolvidos("seguranca_pendente", abertas)


@frappe.whitelist()
def registrar_aso(employee: str, data_exame: str, resultado: str = "Apto", tipo: str = "Admissional") -> str:
	frappe.only_for(PAPEIS)
	if not data_exame:
		frappe.throw(_("Informe a data do exame."))
	doc = frappe.get_doc(
		{
			"doctype": "ASO",
			"employee": employee,
			"tipo": tipo,
			"data_exame": getdate(data_exame),
			"resultado": resultado or "Apto",
		}
	).insert()
	_recontar(employee)
	return doc.name


@frappe.whitelist()
def registrar_entrega(employee: str, itens, data: str | None = None) -> str:
	"""Entrega de EPI/uniforme dos itens marcados (motivo Admissão), já confirmada (submit)."""
	frappe.only_for(PAPEIS)
	lista = frappe.parse_json(itens) if isinstance(itens, str) else list(itens or [])
	if not lista:
		frappe.throw(_("Marque pelo menos um item entregue."))
	doc = frappe.get_doc(
		{
			"doctype": "Entrega de EPI",
			"employee": employee,
			"data": getdate(data or today()),
			"tipo": "Entrega",
			"motivo": "Admissão",
			"itens": [{"item": i, "quantidade": 1} for i in lista],
		}
	).insert()
	doc.submit()
	_recontar(employee)
	return doc.name
