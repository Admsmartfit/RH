"""Regrava os modelos de documento: os campos curtos do Word ({{nome_funcionario}}...) enviados antes da tradução
(v2026.12.15.2) passam a ser as variáveis do catálogo, e a validação (o que falta na emissão) é refeita."""

import frappe


def execute():
	if not frappe.db.table_exists("Modelo de Documento"):
		return
	for nome in frappe.get_all("Modelo de Documento", pluck="name"):
		doc = frappe.get_doc("Modelo de Documento", nome)
		antes = doc.conteudo_html
		doc.flags.ignore_permissions = True
		try:
			doc.save()
		except frappe.ValidationError as erro:
			# modelo com campo que o programa não conhece: fica Inválido e inativo, sem travar a migração
			frappe.clear_messages()
			frappe.db.set_value(
				"Modelo de Documento",
				nome,
				{"ativo": 0, "status_validacao": "Inválido", "relatorio_lint": str(erro)[:2000]},
				update_modified=False,
			)
			print(f"Modelo {nome}: desativado ({erro})")
			continue
		if antes != doc.conteudo_html:
			print(f"Modelo {nome}: campos do Word traduzidos")
