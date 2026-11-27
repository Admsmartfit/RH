"""Tabela fiscal do autônomo (docs/PRD-rpa-autonomos.md, 5.0): só o administrador altera (permissões)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class TabelaFiscalAutonomo(Document):
	def validate(self):
		anterior = -1.0
		faixas = list(self.get("faixas") or [])
		for i, f in enumerate(faixas):
			ultima = i == len(faixas) - 1
			if not f.ate and not ultima:
				frappe.throw(_("Só a última faixa do IR fica sem limite."))
			if f.ate and flt(f.ate) <= anterior:
				frappe.throw(_("As faixas do IR precisam estar em ordem crescente."))
			anterior = flt(f.ate)

	def on_update(self):
		from hrms_secullum_brasil.apuracao import rpa

		rpa.tabela_mudou()
