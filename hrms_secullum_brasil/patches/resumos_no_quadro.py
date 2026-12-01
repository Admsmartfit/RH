"""Quadro de tarefas (administrador, 01/12/2026): um cartão por assunto e unidade para tudo o que está parado (o
que depende de quem vê o quadro em "A fazer"; o que está com outra pessoa em "Aguardando"). Já nasce ligado."""

import frappe


def execute():
	meta = frappe.get_meta("Configuracao Tarefas")
	if not meta.has_field("auto_lembretes"):
		return
	frappe.db.set_single_value("Configuracao Tarefas", {"auto_acoes_pendentes": 1, "auto_lembretes": 1})
	frappe.clear_document_cache("Configuracao Tarefas", "Configuracao Tarefas")
	from hrms_secullum_brasil.apuracao.tarefas_auto import sincronizar

	sincronizar()
