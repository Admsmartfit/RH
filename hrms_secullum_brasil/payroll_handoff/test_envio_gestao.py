"""Envio dos totais ao sistema de gestão (docs/PRD-envio-sistema-gestao.md)."""

from datetime import date
from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from hrms_secullum_brasil.integrations.esocial.eventos import Evento, Pagamento
from hrms_secullum_brasil.payroll_handoff import envio_gestao


def _eventos(company, competencia):
	if competencia == "2026-11":
		return [Evento("S-1200", "A", cpf="1", competencia="2026-11")]
	if competencia == "2026-12":
		pg = Pagamento(date(2026, 12, 5), Decimal("1234.56"), "2026-11", "1")
		return [Evento("S-1210", "B", cpf="1", competencia="2026-12", pagamentos=(pg,))]
	return []


class TestEnvioGestao(IntegrationTestCase):
	def test_endereco_precisa_ser_https(self):
		doc = frappe.get_single("Configuracao Sistema Gestao")
		doc.url = "http://gestao.exemplo"
		with self.assertRaises(frappe.ValidationError):
			doc.validate()

	def test_monta_so_totais_sem_consultar_o_esocial(self):
		company = frappe.get_all("Company", pluck="name", limit=1)[0]
		with (
			patch("hrms_secullum_brasil.ingestion.esocial.eventos_da_competencia", side_effect=_eventos),
			patch("hrms_secullum_brasil.integrations.esocial.client.ClienteESocial") as cliente_esocial,
		):
			corpo = envio_gestao.montar(company, "2026-11")
		cliente_esocial.assert_not_called()
		self.assertEqual(corpo["totais"]["liquido"], 1234.56)
		self.assertEqual(corpo["totais"]["trabalhadores"], 1)
		self.assertNotIn("cpf", frappe.as_json(corpo).lower())

	def test_desligado_nao_envia(self):
		frappe.db.set_single_value("Configuracao Sistema Gestao", "ativo", 0)
		with patch.object(envio_gestao, "enviar") as enviar:
			envio_gestao.noturno()
		enviar.assert_not_called()
