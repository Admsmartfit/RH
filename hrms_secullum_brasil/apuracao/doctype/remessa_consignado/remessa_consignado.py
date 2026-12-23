from frappe.model.document import Document


class RemessaConsignado(Document):
	"""Consignados de uma competência (docs/prd_consignados_mensais_para_contabilidade.md). Grava só por
	`apuracao/consignados.py`."""
