"""Quadro de tarefas (pedido do administrador, 30/11/2026): a correção de ponto que espera aprovação (resposta do
colaborador pelo WhatsApp ou tratamento do gestor) vira cartão. A fonte já nasce ligada e roda uma vez."""

import frappe


def execute():
	if not frappe.get_meta("Configuracao Tarefas").has_field("auto_aprovacao"):
		return
	frappe.db.set_single_value("Configuracao Tarefas", "auto_aprovacao", 1)
	from hrms_secullum_brasil.apuracao.tarefas_auto import APROVACAO, sincronizar_tipo

	frappe.clear_document_cache("Configuracao Tarefas", "Configuracao Tarefas")
	sincronizar_tipo(APROVACAO)
