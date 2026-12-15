import frappe
from frappe import _
from frappe.model.document import Document


class KitdeDocumentos(Document):
	def validate(self):
		self.codigo = (self.codigo or "").strip().lower().replace(" ", "_")
		vistos = set()
		for n, item in enumerate(sorted(self.itens, key=lambda i: (i.ordem or 0, i.idx)), start=1):
			if item.modelo in vistos:
				frappe.throw(_("O modelo {0} aparece duas vezes no kit.").format(item.modelo))
			vistos.add(item.modelo)
			item.ordem = n
