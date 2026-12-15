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
		doc.ativo = doc.ativo if doc.status_validacao != "Inválido" else 0
		doc.save()
		if antes != doc.conteudo_html:
			print(f"Modelo {nome}: campos do Word traduzidos")
