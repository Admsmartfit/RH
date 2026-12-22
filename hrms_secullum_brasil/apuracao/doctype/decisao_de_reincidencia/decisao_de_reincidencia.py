import frappe
from frappe.model.document import Document


class DecisaodeReincidencia(Document):
	"""O que o gerente decidiu sobre um colaborador da lista de reincidentes do mês (RH, 22/12/2026): emitir o termo
	ou "Não precisa" com o motivo. Grava só por `apuracao/reincidentes.py`."""

	@staticmethod
	def on_doctype_update():
		frappe.db.add_index("Decisao de Reincidencia", ["employee", "fim_competencia"])
