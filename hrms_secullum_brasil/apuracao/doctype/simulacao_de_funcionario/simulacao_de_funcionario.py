"""Simulador de funcionário (docs/PRD-simulador-funcionario.md): a lógica fica em apuracao/simulador.py."""

import frappe
from frappe import _
from frappe.model.document import Document


class SimulacaodeFuncionario(Document):
	def validate(self):
		from hrms_secullum_brasil.engine.monitoramento_horista import telefone_whatsapp

		if self.celular and not telefone_whatsapp(self.celular):
			frappe.throw(_("Celular inválido: informe com DDD (ex.: 27 99999-0000)."))
		if self.avancar_a_cada and self.avancar_a_cada < 0:
			self.avancar_a_cada = 0
