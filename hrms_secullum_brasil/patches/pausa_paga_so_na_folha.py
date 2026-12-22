"""Pausa paga só na folha (RH, 22/12/2026): as tarefas de Ajuste parcial da pausa ainda não feitas são dispensadas
(o +00:15 não é mais lançado no Secullum; vai na rubrica PAUSA_PAGA do Fechamento de Ponto)."""

import frappe


def execute():
	if not frappe.db.table_exists("Tarefa Secullum"):
		return
	for nome in frappe.get_all(
		"Tarefa Secullum", filters={"codigo": ["like", "AJP-PAUSA|%"], "situacao": "Pendente"}, pluck="name"
	):
		frappe.db.set_value(
			"Tarefa Secullum",
			nome,
			{
				"situacao": "Dispensada",
				"observacao": "A pausa paga vai só na folha (rubrica PAUSA_PAGA); não precisa lançar no Secullum.",
			},
			update_modified=False,
		)
