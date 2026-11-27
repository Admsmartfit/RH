"""Plantão de um prestador eventual (docs/PRD-substituicoes.md, 6.4): nasce do aceite da vaga, o gestor confirma o
realizado (`banco_talentos.confirmar_plantao`). O autônomo (Informal) é pago pelo RPA; ME/MEI, contra a NFS-e anexada
(docs/PRD-rpa-autonomos.md)."""

from frappe.model.document import Document


class PlantaoEventual(Document):
	def validate(self):
		from hrms_secullum_brasil.apuracao.rpa import validar_plantao

		validar_plantao(self)
