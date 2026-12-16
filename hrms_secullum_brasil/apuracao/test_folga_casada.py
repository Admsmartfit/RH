"""Folga casada 5x2 e cobertura rápida (docs/PRD-folga-casada-5x2.md, Etapa 2)."""

import json
from datetime import date, datetime
from unittest.mock import patch

import frappe
from erpnext.setup.doctype.employee.test_employee import make_employee
from frappe.tests.utils import FrappeTestCase

from hrms_secullum_brasil.apuracao import cockpit_escala as ce
from hrms_secullum_brasil.apuracao import folga_casada as fcf
from hrms_secullum_brasil.apuracao import testes_relogio
from hrms_secullum_brasil.apuracao.test_apuracao import EMPRESA, hash_curto
from hrms_secullum_brasil.apuracao.test_inconsistencia_mantida import perfil_comercial
from hrms_secullum_brasil.engine import regime_jornada as rj
from hrms_secullum_brasil.ingestion.test_sync_colaboradores import gerar_cpf

SABADO = date(2026, 11, 7)
QUARTA = date(2026, 11, 4)
TURNO_SABADO = [["08:00", "12:00"]]
REGIME_5X2 = rj.RegimeJornada(
	"5x2 (42h)", date(2026, 10, 1), 42 * 60, 210, folgas_semana=2, repousos_remunerados=2
)


class TestFolgaCasada(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.db.set_value("Company", EMPRESA, "ponto_fechado_ate", None)
		cls.perfil = perfil_comercial()
		cls.cargo = frappe.get_doc(
			{"doctype": "Designation", "designation_name": f"Recepcao FC {hash_curto()}"}
		).insert()

	@classmethod
	def pessoa(cls):
		with patch.object(frappe, "enqueue"):
			return make_employee(
				f"folga-casada-{hash_curto()}@example.com",
				company=EMPRESA,
				cpf=gerar_cpf(),
				perfil_jornada=cls.perfil.name,
				designation=cls.cargo.name,
			)

	def setUp(self):
		testes_relogio.congelar(self, datetime(2026, 10, 20, 9, 0))
		self.ana, self.bia = self.pessoa(), self.pessoa()
		regime = patch.object(fcf, "regimes_ativos", return_value=[REGIME_5X2])
		regime.start()
		self.addCleanup(regime.stop)

	def rascunho(self, employee, data):
		return frappe.db.get_value(
			ce.RASCUNHO,
			{"employee": employee, "data": data},
			["situacao", "periodos", "justificativa"],
			as_dict=True,
		)

	def test_clt_nao_pede_folga_e_5x2_lista_os_dias_uteis(self):
		with patch.object(fcf, "regimes_ativos", return_value=[]):
			self.assertFalse(
				fcf.verificar_folga_casada(self.ana, str(SABADO), "Trabalho", TURNO_SABADO)["precisa"]
			)
		r = fcf.verificar_folga_casada(self.ana, str(SABADO), "Trabalho", json.dumps(TURNO_SABADO))
		self.assertTrue(r["precisa"])
		self.assertEqual([d["data"][-2:] for d in r["dias"]], ["02", "03", "04", "05", "06"])
		self.assertTrue(all(d["permitido"] for d in r["dias"]))
		self.assertEqual(r["dias"][2]["periodos"], [["08:00", "12:00"], ["13:00", "17:00"]])

	def test_aplicar_grava_os_dois_rascunhos_e_devolve_o_painel_sem_o_titular(self):
		r = fcf.aplicar_folga_casada(self.ana, str(SABADO), json.dumps(TURNO_SABADO), str(QUARTA))
		sabado, quarta = self.rascunho(self.ana, SABADO), self.rascunho(self.ana, QUARTA)
		self.assertEqual(sabado.situacao, "Trabalho")
		self.assertEqual(json.loads(sabado.periodos), TURNO_SABADO)
		self.assertNotEqual(quarta.situacao, "Trabalho")
		self.assertEqual({sabado.justificativa, quarta.justificativa}, {fcf.JUSTIFICATIVA})
		painel = r["painel"]
		self.assertEqual(painel["data"], str(QUARTA))
		self.assertEqual(painel["turno_removido"], [["08:00", "12:00"], ["13:00", "17:00"]])
		vistos = {c["employee"] for c in painel["colegas"]} | {b["employee"] for b in painel["bloqueados"]}
		self.assertIn(self.bia, vistos)
		self.assertNotIn(self.ana, vistos)
		self.assertIn(self.ana, painel["alterados"])

	def test_folga_fora_da_semana_passada_ou_fechada_e_recusada(self):
		with self.assertRaises(frappe.ValidationError):
			fcf.aplicar_folga_casada(self.ana, str(SABADO), json.dumps(TURNO_SABADO), "2026-11-10")
		with self.assertRaises(frappe.ValidationError):
			fcf.aplicar_folga_casada(self.ana, str(SABADO), json.dumps(TURNO_SABADO), str(SABADO))
		with patch.object(fcf, "periodo_fechado", return_value=True):
			with self.assertRaises(frappe.ValidationError):
				fcf.aplicar_folga_casada(self.ana, str(SABADO), json.dumps(TURNO_SABADO), str(QUARTA))
		self.assertIsNone(self.rascunho(self.ana, SABADO))

	def test_ajuste_do_colega_vira_rascunho_e_desfazer_volta(self):
		fcf.aplicar_folga_casada(self.ana, str(SABADO), json.dumps(TURNO_SABADO), str(QUARTA))
		removido = json.dumps([["08:00", "12:00"], ["13:00", "17:00"]])
		novo = [["07:00", "12:00"], ["13:00", "17:00"]]
		r = fcf.aplicar_ajuste_cobertura(
			self.bia, str(QUARTA), json.dumps(novo), EMPRESA, self.cargo.name, removido, self.ana
		)
		self.assertEqual(json.loads(self.rascunho(self.bia, QUARTA).periodos), novo)
		self.assertEqual(self.rascunho(self.bia, QUARTA).justificativa, fcf.JUSTIFICATIVA)
		self.assertIn(self.bia, r["painel"]["alterados"])
		painel = fcf.desfazer_ajuste(self.bia, str(QUARTA), EMPRESA, self.cargo.name, removido, self.ana)
		self.assertIsNone(self.rascunho(self.bia, QUARTA))
		self.assertNotIn(self.bia, painel["alterados"])

	def test_colaborador_fora_da_equipe_e_barrado(self):
		with patch.object(ce, "employees_visiveis", return_value=[self.bia]):
			with self.assertRaises(frappe.PermissionError):
				fcf.verificar_folga_casada(self.ana, str(SABADO), "Trabalho", TURNO_SABADO)

	def test_folga_fica_pendente_ate_alguem_assumir_o_horario(self):
		# cargo só dos dois (os colegas dos outros testes cobririam a quarta)
		cargo = (
			frappe.get_doc({"doctype": "Designation", "designation_name": f"FC2 {hash_curto()}"})
			.insert()
			.name
		)
		for emp in (self.ana, self.bia):
			frappe.db.set_value("Employee", emp, "designation", cargo)
		# a Bia não trabalha na quarta: o horário da Ana fica sem ninguém
		ce.salvar_rascunho(self.bia, [{"data": str(QUARTA), "situacao": "Folga compensada"}], "teste")
		fcf.aplicar_folga_casada(self.ana, str(SABADO), json.dumps(TURNO_SABADO), str(QUARTA))
		pendentes = ce.mes("2026-11", EMPRESA, designation=cargo)["folgas_sem_cobertura"]
		(folga,) = [f for f in pendentes.get(str(QUARTA), []) if f["employee"] == self.ana]
		self.assertEqual(folga["faixas"], ["08:00-12:00", "13:00-17:00"])
		fcf.aplicar_ajuste_cobertura(
			self.bia,
			str(QUARTA),
			json.dumps([["08:00", "12:00"], ["13:00", "17:00"]]),
			EMPRESA,
			self.cargo.name,
		)
		pendentes = ce.mes("2026-11", EMPRESA, designation=self.cargo.name)["folgas_sem_cobertura"]
		self.assertFalse([f for f in pendentes.get(str(QUARTA), []) if f["employee"] == self.ana])
