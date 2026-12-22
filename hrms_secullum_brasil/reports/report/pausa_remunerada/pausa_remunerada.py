"""Pausa remunerada (RH, 22/12/2026): os minutos de pausa paga por liberalidade (instrutor e horista com o intervalo na
escala) por colaborador no período. Vai só na folha (rubrica PAUSA_PAGA do Fechamento de Ponto); o Secullum fica com o
trabalhado, sem Ajuste. Serve para o RH e a contabilidade conferirem a diferença entre o cartão e o valor pago."""

import frappe
from frappe import _

from hrms_secullum_brasil.apuracao.permissoes import employees_visiveis


def colunas() -> list[dict]:
	return [
		{
			"fieldname": "employee",
			"label": _("Colaborador"),
			"fieldtype": "Link",
			"options": "Employee",
			"width": 120,
		},
		{"fieldname": "employee_name", "label": _("Nome"), "fieldtype": "Data", "width": 200},
		{"fieldname": "designation", "label": _("Cargo"), "fieldtype": "Data", "width": 150},
		{"fieldname": "dias", "label": _("Dias com pausa paga"), "fieldtype": "Int", "width": 110},
		{"fieldname": "datas", "label": _("Dias"), "fieldtype": "Small Text", "width": 260},
		{"fieldname": "minutos", "label": _("Minutos"), "fieldtype": "Int", "width": 90},
		{"fieldname": "horas", "label": _("Horas (HH:MM)"), "fieldtype": "Data", "width": 100},
	]


def linhas(filters) -> list[dict]:
	condicoes = {
		"company": filters.company,
		"data": ["between", [filters.de, filters.ate]],
		"pausa_paga": [">", 0],
	}
	if filters.employee:
		condicoes["employee"] = filters.employee
	visiveis = employees_visiveis()
	if visiveis is not None:
		condicoes["employee"] = ["in", visiveis or [""]]
	por_pessoa: dict[str, dict] = {}
	for x in frappe.get_all(
		"Apuracao Diaria",
		filters=condicoes,
		fields=["employee", "employee_name", "data", "pausa_paga"],
		order_by="employee_name asc, data asc",
	):
		p = por_pessoa.setdefault(
			x.employee,
			{"employee": x.employee, "employee_name": x.employee_name, "dias": 0, "datas": [], "minutos": 0},
		)
		p["dias"] += 1
		p["datas"].append(f"{x.data:%d/%m}")
		p["minutos"] += x.pausa_paga
	saida = []
	for p in por_pessoa.values():
		p["designation"] = frappe.get_cached_value("Employee", p["employee"], "designation")
		p["datas"] = ", ".join(p["datas"])
		p["horas"] = f"{p['minutos'] // 60:02d}:{p['minutos'] % 60:02d}"
		saida.append(p)
	return saida


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return colunas(), linhas(filters)
