"""Declaração de outros vínculos (docs/PRD-rpa-autonomos.md, 5.2)."""

import re

import frappe
from frappe import _
from frappe.model.document import Document


class DeclaracaoOutrosVinculos(Document):
	def validate(self):
		self.competencia = (self.competencia or "").strip()
		if not re.fullmatch(r"\d{4}-\d{2}", self.competencia):
			frappe.throw(_("Competência no formato AAAA-MM (ex.: 2026-11)."))
		if frappe.db.exists(
			self.doctype,
			{"prestador": self.prestador, "competencia": self.competencia, "name": ["!=", self.name]},
		):
			frappe.throw(_("Já existe a declaração deste prestador para {0}.").format(self.competencia))
