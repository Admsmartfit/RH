import frappe
from frappe import _
from frappe.model.document import Document


class ConfiguracaoeSocial(Document):
	def validate(self):
		from hrms_secullum_brasil.ingestion import esocial

		if (self.acessos_por_dia or 0) > 10:
			frappe.throw(_("O eSocial permite no máximo 10 acessos por dia para a empresa toda."))

		if not self.certificado:
			self.certificado_titular = None
			self.certificado_validade = None
			if self.ativo and not self.modo_teste:
				frappe.throw(_("Anexe o certificado A1 (.pfx) da empresa para ligar a busca."))
			return
		esocial.tornar_privado(self.certificado, self)
		if self.is_new() or self.has_value_changed("certificado") or self._senha_mudou():
			cert = esocial.certificado_da(self)
			self.certificado_titular = cert.titular[:140]
			self.certificado_validade = cert.valido_ate.date()
			if cert.vencido():
				frappe.msgprint(_("O certificado está vencido."), indicator="orange")

	def _senha_mudou(self) -> bool:
		return bool(self.senha_certificado) and set(str(self.senha_certificado)) != {"*"}
