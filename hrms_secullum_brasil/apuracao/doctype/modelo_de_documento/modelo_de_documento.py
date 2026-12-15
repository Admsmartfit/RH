"""Modelo de Documento do prontuário (contrato, anexo, termo). Texto em HTML com variáveis Jinja; validação pura em
`engine/documento_prontuario.validar` (marcadores de rascunho esquecidos e variáveis fora do catálogo)."""

import json

import frappe
from frappe import _
from frappe.model.document import Document

from hrms_secullum_brasil.engine import documento_prontuario as dp


class ModelodeDocumento(Document):
	def validate(self):
		self.codigo = (self.codigo or "").strip().lower().replace(" ", "_")
		manuais = [v.chave for v in self.variaveis_manuais if v.chave]
		if len(set(manuais)) != len(manuais):
			frappe.throw(_("Variável manual repetida."))
		resultado = dp.validar(self.conteudo_html or "", manuais)
		self.status_validacao = resultado.status
		self.variaveis_detectadas = json.dumps(resultado.variaveis, ensure_ascii=False)
		self.marcadores_legados_detectados = json.dumps(resultado.marcadores, ensure_ascii=False)
		self.relatorio_lint = resultado.relatorio
		if not self.is_new() and self.has_value_changed("conteudo_html"):
			self.versao = (self.versao or 1) + 1
		if self.ativo and resultado.status != dp.VALIDO:
			frappe.throw(
				_("O modelo só pode ser ativado com a validação Válido. Corrija: {0}").format(
					resultado.relatorio
				)
			)

	def on_trash(self):
		if frappe.db.exists("Documento do Prontuario", {"modelo": self.name}):
			frappe.throw(_("Há documentos emitidos com este modelo: desative-o em vez de excluir."))
		for item in frappe.get_all("Item do Kit de Documentos", filters={"modelo": self.name}, pluck="name"):
			frappe.delete_doc("Item do Kit de Documentos", item, ignore_permissions=True, force=True)
