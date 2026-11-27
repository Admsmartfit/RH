"""Simulador de funcionário (docs/PRD-simulador-funcionario.md): a semana inteira, do aceite à demissão, sem nada
ir ao Secullum e com o WhatsApp da empresa simulada saindo mesmo com o interruptor geral desligado."""

from datetime import datetime
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import getdate

from hrms_secullum_brasil.apuracao import simulador
from hrms_secullum_brasil.apuracao.test_talentos_v2 import pdf_valido
from hrms_secullum_brasil.apuracao.testes_relogio import congelar
from hrms_secullum_brasil.configuracao_ponto.simulacao import e_simulacao
from hrms_secullum_brasil.engine import comunicacao as com
from hrms_secullum_brasil.engine import simulador as sim
from hrms_secullum_brasil.integrations.evolution.client import MockEvolutionClient

HOJE = datetime(2026, 11, 28, 10, 0)
CELULAR = "27999990000"


class TestSimulador(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		congelar(self, HOJE, modulos=("hrms_secullum_brasil.apuracao.simulador",))
		frappe.db.set_single_value("Configuracao Apuracao", "whatsapp_envio", "Desligado")
		frappe.db.set_single_value("Configuracao Apuracao", "whatsapp_exigir_aceite", 1)
		self.mock = MockEvolutionClient()
		frappe.flags.whatsapp_mock = self.mock
		self.addCleanup(setattr, frappe.flags, "whatsapp_mock", None)
		for nome in frappe.get_all(
			"Regra Envio WhatsApp",
			filters={"evento": com.D1, "tipo_inconsistencia": "marcacao_impar"},
			pluck="name",
		):
			frappe.db.set_value("Regra Envio WhatsApp", nome, "ativa", 0)
		frappe.get_doc(
			{
				"doctype": "Regra Envio WhatsApp",
				"nome_regra": f"Simulador D+1 {frappe.generate_hash(length=6)}",
				"evento": com.D1,
				"tipo_inconsistencia": "marcacao_impar",
				"situacao": "Em teste",
				"para_colaborador": 1,
				"hora_envio": 9,
			}
		).insert()
		self.doc = frappe.get_doc(
			{"doctype": "Simulacao de Funcionario", "participante": "Fulano de Teste", "celular": CELULAR}
		).insert()

	def _aceitar(self):
		frappe.db.set_value("Employee", self.doc.employee, "whatsapp_situacao", "Aceito")

	def test_semana_inteira(self):
		estado = simulador.iniciar(self.doc.name)
		self.doc.reload()
		self.assertEqual(self.doc.passo, 0)
		self.assertTrue(e_simulacao(employee=self.doc.employee))
		self.assertEqual(getdate(self.doc.inicio), getdate("2026-11-16"))
		self.assertEqual([t["chave"] for t in estado["tarefas"]], [sim.ACEITE])
		emp = frappe.get_doc("Employee", self.doc.employee)
		self.assertEqual(emp.cpf, self.doc.cpf)
		self.assertEqual(emp.cell_number, CELULAR)
		# sem aceite o avanço automático espera
		frappe.db.set_value(
			"Simulacao de Funcionario", self.doc.name, "proximo_avanco", "2026-11-28 09:00:00"
		)
		self.assertEqual(simulador.avancar_pendentes(), 0)
		self._aceitar()
		for _dia in range(1, sim.DIAS + 1):
			simulador.avancar(self.doc.name)
		self.doc.reload()
		self.assertEqual(self.doc.passo, sim.DIAS)

		tipos = set(
			frappe.get_all("Inconsistencia de Ponto", filters={"employee": self.doc.employee}, pluck="tipo")
		)
		self.assertIn("marcacao_impar", tipos)
		self.assertIn("falta", tipos)
		# o WhatsApp da batida esquecida saiu com o interruptor geral desligado e a regra em teste
		d1 = frappe.get_all(
			"Notificacao WhatsApp",
			filters={"employee": self.doc.employee, "destinatario": "Colaborador", "chave": ["like", "D1|%"]},
			fields=["situacao", "numero", "dia"],
		)
		self.assertEqual([x.situacao for x in d1], ["Enviada"])
		self.assertEqual(getdate(d1[0].dia), getdate("2026-11-18"))
		self.assertEqual(len(self.mock.enviadas), 1)
		self.assertTrue(self.mock.enviadas[0]["number"].endswith(CELULAR))
		# nada da empresa simulada foi para a fila do Secullum
		self.assertFalse(frappe.db.exists("Envio Secullum", {"employee": self.doc.employee}))
		self.assertFalse(frappe.db.exists("Envio Cartao Secullum", {"employee": self.doc.employee}))
		self.assertTrue(any(e.tipo == "WhatsApp" for e in self.doc.eventos))

		simulador.avancar(self.doc.name)  # passo 8: termo
		with self.assertRaises(frappe.ValidationError):
			simulador.concluir(self.doc.name)
		with patch("hrms_secullum_brasil.reports.cartao_secullum.pdf", return_value=pdf_valido()):
			simulador.concluir(self.doc.name, forcar=1)
		self.doc.reload()
		self.assertEqual(self.doc.situacao, "Concluída")
		self.assertTrue(self.doc.espelho)
		emp.reload()
		self.assertEqual(emp.status, "Left")
		self.assertEqual(getdate(emp.relieving_date), getdate("2026-11-22"))

	def test_whatsapp_de_outra_empresa_continua_desligado(self):
		from hrms_secullum_brasil.apuracao import whatsapp

		nome = whatsapp.criar(None, "Gestor", CELULAR, "teste", company="_Test Company")
		self.assertEqual(whatsapp.enviar(nome), "Não enviada (desligado)")
		self.assertEqual(self.mock.enviadas, [])

	def test_sem_aceite_a_mensagem_da_simulacao_fica_barrada(self):
		from hrms_secullum_brasil.apuracao import whatsapp

		simulador.iniciar(self.doc.name)
		self.doc.reload()
		nome = whatsapp.criar(self.doc.employee, "Colaborador", CELULAR, "teste")
		self.assertEqual(whatsapp.enviar(nome), "Barrada")
		self.assertEqual(self.mock.enviadas, [])

	def test_cartao_secullum_do_periodo(self):
		from hrms_secullum_brasil.reports import cartao_secullum

		simulador.iniciar(self.doc.name)
		self._aceitar()
		for _dia in range(1, sim.DIAS + 1):
			simulador.avancar(self.doc.name)
		self.doc.reload()
		ctx = cartao_secullum.contexto(self.doc.employee, self.doc.inicio, self.doc.fim)
		linhas = ctx["c"]["linhas"]
		self.assertEqual(len(linhas), 7)
		self.assertEqual(linhas[0]["marcacoes"][0], "07:57")
		self.assertEqual(linhas[4]["marcacoes"][0], "FALTA")
		self.assertIn("Entrada 1", cartao_secullum.html(self.doc.employee, self.doc.inicio, self.doc.fim))
