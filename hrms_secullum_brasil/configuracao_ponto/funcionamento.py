"""Horário de funcionamento de cada empresa (pedido do administrador, 07/12/2026). Campos da Company
`funcionamento_semana`, `_sabado`, `_domingo`, `_feriado` ("07:00-19:00", "Fechado" ou vazio = padrão das
academias). Regra pura em `engine/escala_cobertura.py` (`tabela_da_empresa`, `erros_da_empresa`)."""

import frappe
from frappe import _

from hrms_secullum_brasil.engine import escala_cobertura as cob


def tabela(company: str | None) -> dict:
	"""Tabela de funcionamento da empresa (vazio/sem empresa = padrão)."""
	if not company:
		return dict(cob.FUNCIONAMENTO)
	valores = frappe.get_cached_value("Company", company, list(cob.CAMPOS_EMPRESA), as_dict=True) or {}
	try:
		return cob.tabela_da_empresa(valores)
	except ValueError:
		return dict(cob.FUNCIONAMENTO)


def validar_empresa(doc, method=None) -> None:
	"""Company.validate: formato dos horários de funcionamento."""
	for erro in cob.erros_da_empresa({c: doc.get(c) for c in cob.CAMPOS_EMPRESA}):
		frappe.throw(_(erro))
