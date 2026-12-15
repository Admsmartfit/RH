"""Os modelos da recepção enviados antes do cargo obrigatório (15/12/2026) passam a ser do cargo Recepcionista, e o
kit do cargo é montado."""

import frappe


def execute():
	if not frappe.db.table_exists("Modelo de Documento"):
		return
	cargo = next(
		(c for c in frappe.get_all("Designation", pluck="name") if c.strip().lower() == "recepcionista"), None
	)
	if not cargo:
		return
	from hrms_secullum_brasil.apuracao import documentos_prontuario as dpr

	for nome in frappe.get_all(
		"Modelo de Documento", filters={"name": ["like", "recepcao\\_%"]}, pluck="name"
	):
		doc = frappe.get_doc("Modelo de Documento", nome)
		if not doc.cargos_aplicaveis:
			doc.append("cargos_aplicaveis", {"designation": cargo})
			doc.flags.ignore_permissions = True
			doc.save()
	dpr.garantir_kits_do_cargo(cargo)
