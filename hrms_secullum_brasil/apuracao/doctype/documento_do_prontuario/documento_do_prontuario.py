"""Documento emitido do prontuário: nasce só pela emissão (`apuracao/documentos_prontuario.py`) e não muda depois,
a não ser a situação (cancelamento, com motivo)."""

import frappe
from frappe import _
from frappe.model.document import Document

MUTAVEIS = {"status", "motivo_cancelamento", "cancelado_por", "cancelado_em", "arquivo_pdf", "hash_sha256"}


class DocumentodoProntuario(Document):
	def validate(self):
		if self.is_new():
			if not frappe.flags.emissao_prontuario:
				frappe.throw(_("Documento do prontuário só nasce pela emissão no painel."))
			return
		antes = self.get_doc_before_save()
		if not antes:
			return
		for campo in self.meta.get_valid_columns():
			if campo in MUTAVEIS or campo in ("modified", "modified_by"):
				continue
			if antes.get(campo) != self.get(campo):
				frappe.throw(
					_("Documento emitido não pode ser alterado ({0}). Cancele e emita outro.").format(campo)
				)

	def on_trash(self):
		frappe.throw(_("Documento emitido não é excluído: use Cancelar, com o motivo."))
