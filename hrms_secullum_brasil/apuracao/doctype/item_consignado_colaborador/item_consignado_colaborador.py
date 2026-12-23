import frappe
from frappe.model.document import Document


class ItemConsignadoColaborador(Document):
	"""Um contrato da competência; chave lógica (competencia, cpf, numero_contrato). Grava só por
	`apuracao/consignados.py` (o RH muda só a observação)."""

	@staticmethod
	def on_doctype_update():
		frappe.db.add_index("Item Consignado Colaborador", ["competencia", "cpf", "numero_contrato"])
