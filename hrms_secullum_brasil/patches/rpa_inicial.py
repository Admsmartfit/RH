"""docs/PRD-rpa-autonomos.md (5.0): a tabela fiscal do autônomo de 2026 já nasce com o INSS de 11% (plano
simplificado) e o ISS de 5% (todas as cidades), decisões do RH em 27/11/2026. O teto do INSS e a tabela do IR ficam
em branco: o administrador cadastra com os números da contabilidade. O aviso no quadro de tarefas fica ligado (o RH
pediu: "tem que avisar"). Não sobrescreve o que já existe."""

import frappe


def execute():
	if frappe.db.table_exists("Tabela Fiscal Autonomo") and not frappe.db.exists(
		"Tabela Fiscal Autonomo", {"vigencia_inicio": "2026-01-01"}
	):
		frappe.get_doc(
			{
				"doctype": "Tabela Fiscal Autonomo",
				"vigencia_inicio": "2026-01-01",
				"pct_inss": 11,
				"pct_iss": 5,
				"observacao": "INSS 11% e ISS 5% (RH, 27/11/2026). Teto do INSS e tabela do IR: números da contabilidade.",
			}
		).insert(ignore_permissions=True)
	if frappe.get_meta("Configuracao Tarefas").has_field("auto_tabela_fiscal"):
		frappe.db.set_single_value("Configuracao Tarefas", "auto_tabela_fiscal", 1)
