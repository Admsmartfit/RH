"""A Conferência eSocial deixa de criar cartões no quadro de tarefas (pedido do administrador, 07/12/2026): conclui os
cartões automáticos que ainda estão abertos."""

import frappe

from hrms_secullum_brasil.apuracao import tarefas as tf
from hrms_secullum_brasil.engine import tarefas as t


def execute():
	if not frappe.db.table_exists(tf.DOCTYPE):
		return
	for nome in frappe.get_all(
		tf.DOCTYPE,
		filters={
			"origem_tipo": "conferencia_folha",
			"coluna": ["in", list(t.ABERTAS)],
			"origem": t.AUTOMATICA,
		},
		pluck="name",
	):
		tf.concluir(
			frappe.get_doc(tf.DOCTYPE, nome), None, comentario="A Conferência eSocial não usa mais o quadro."
		)
