"""Envio dos totais da folha ao sistema de gestão (payroll_handoff/envio_gestao.py)."""

from frappe.model.document import Document


class ConfiguracaoSistemaGestao(Document):
	def validate(self):
		from hrms_secullum_brasil.payroll_handoff.envio_gestao import validar_configuracao

		validar_configuracao(self)
