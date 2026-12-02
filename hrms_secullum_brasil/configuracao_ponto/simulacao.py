"""Empresa de simulação (docs/PRD-simulador-funcionario.md): a do Simulador de funcionário (`Company.simulacao`).

Tudo o que é dela fica dentro do programa: nada vai ao Secullum (fila de envio, cartão, Ajuste parcial) e o WhatsApp
dela sai como se o envio estivesse Ligado e a unidade liberada, sem depender do interruptor geral (o colaborador
simulado ainda precisa aceitar). Consulte sempre por aqui.
"""

import frappe
from frappe.utils import cint


def e_simulacao(company: str | None = None, employee: str | None = None) -> bool:
	if not company and employee:
		company = frappe.db.get_value("Employee", employee, "company")
	if not company:
		return False
	return bool(cint(frappe.get_cached_value("Company", company, "simulacao")))


def encerradas() -> set[str]:
	"""Empresas de simulação sem simulação em andamento (concluída, encerrada ou apagada): somem das listas de
	unidades do painel e do quadro (pedido do administrador, 02/12/2026). Os dados continuam no banco."""
	todas = set(frappe.get_all("Company", filters={"simulacao": 1}, pluck="name"))
	if not todas:
		return set()
	ativas = set(
		frappe.get_all(
			"Simulacao de Funcionario",
			filters={"company": ["in", list(todas)], "situacao": ["in", ["Rascunho", "Em andamento"]]},
			pluck="company",
		)
	)
	return todas - ativas
