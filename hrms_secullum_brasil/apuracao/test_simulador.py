"""Simulador de funcionário (docs/PRD-simulador-funcionario.md): os roteiros de ponta a ponta, sem nada ir ao
Secullum e com o WhatsApp da empresa simulada saindo mesmo com o interruptor geral desligado."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import getdate

from hrms_secullum_brasil.apuracao import simulador
from hrms_secullum_brasil.apuracao.test_talentos_v2 import pdf_valido
from hrms_secullum_brasil.configuracao_ponto.simulacao import e_simulacao
from hrms_secullum_brasil.engine import simulador as sim
from hrms_secullum_brasil.integrations.evolution.client import MockEvolutionClient

CELULAR = "27999990000"


class TestSimulador(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		# o avanço automático, a cobrança do termo e o código da resposta gravam por conta própria (commit)
		commit = patch.object(frappe.db, "commit")
		commit.start()
		self.addCleanup(commit.stop)
		frappe.db.set_single_value("Configuracao Apuracao", "whatsapp_envio", "Desligado")
		frappe.db.set_single_value("Configuracao Apuracao", "whatsapp_exigir_aceite", 1)
		self.mock = MockEvolutionClient()
		frappe.flags.whatsapp_mock = self.mock
		self.addCleanup(setattr, frappe.flags, "whatsapp_mock", None)
		pdf = patch("hrms_secullum_brasil.reports.cartao_secullum.pdf", return_value=pdf_valido())
		pdf.start()
		self.addCleanup(pdf.stop)

	def nova(self, roteiro: str = "semana"):
		return frappe.get_doc(
			{
				"doctype": "Simulacao de Funcionario",
				"roteiro": roteiro,
				"participante": f"Fulano {roteiro}",
				"celular": CELULAR,
			}
		).insert()

	def ate_o_fim(self, doc):
		doc.reload()
		if doc.passo < 0:
			simulador.iniciar(doc.name)
			doc.reload()
		frappe.db.set_value("Employee", doc.employee, "whatsapp_situacao", "Aceito")
		ultimo = sim.roteiro(doc.roteiro).ultimo
		while doc.passo < ultimo:
			simulador.avancar(doc.name)
			doc.reload()
		return doc

	def erros(self, doc) -> list[str]:
		return [e.descricao for e in doc.eventos if e.tipo == "Erro"]

	def notificacoes(self, doc, **filtros):
		return frappe.get_all(
			"Notificacao WhatsApp",
			filters={"employee": doc.employee, **filtros},
			fields=["situacao", "destinatario", "chave", "dia"],
		)

	# ------------------------------------------------------------------ semana

	def test_semana_inteira(self):
		doc = self.nova()
		estado = simulador.iniciar(doc.name)
		doc.reload()
		self.assertEqual(doc.passo, 0)
		self.assertTrue(e_simulacao(employee=doc.employee))
		self.assertEqual(doc.company, sim.nome_da_empresa(doc.name))
		self.assertEqual([t["chave"] for t in estado["tarefas"]], [sim.ACEITE])
		emp = frappe.get_doc("Employee", doc.employee)
		self.assertEqual((emp.cpf, emp.cell_number), (doc.cpf, CELULAR))
		# o administrador é o gestor da unidade simulada
		self.assertTrue(
			frappe.db.exists("Destinatario do Termo", {"company": doc.company, "celular": CELULAR})
		)
		# sem aceite o avanço automático espera
		frappe.db.set_value("Simulacao de Funcionario", doc.name, "proximo_avanco", "2026-01-01 09:00:00")
		self.assertEqual(simulador.avancar_pendentes(), 0)
		doc = self.ate_o_fim(doc)
		self.assertEqual(self.erros(doc), [])
		tipos = set(
			frappe.get_all("Inconsistencia de Ponto", filters={"employee": doc.employee}, pluck="tipo")
		)
		self.assertTrue({"marcacao_impar", "falta", "intrajornada", "atraso"} <= tipos)
		# o D+1 sai para todos os tipos (texto padrão sem regra ativa), com o interruptor geral desligado
		d1 = self.notificacoes(doc, destinatario="Colaborador", chave=["like", "D1|%"])
		self.assertGreaterEqual(len(d1), 4)
		self.assertTrue(all(x.situacao == "Enviada" for x in d1))
		self.assertTrue(all(m["number"].endswith(CELULAR) for m in self.mock.enviadas))
		# nada da empresa simulada foi para a fila do Secullum
		self.assertFalse(frappe.db.exists("Envio Secullum", {"employee": doc.employee}))
		self.assertFalse(frappe.db.exists("Envio Cartao Secullum", {"employee": doc.employee}))
		with self.assertRaises(frappe.ValidationError):
			simulador.concluir(doc.name)  # o termo ainda não foi resolvido
		simulador.concluir(doc.name, forcar=1)
		doc.reload()
		self.assertEqual(doc.situacao, "Concluída")
		self.assertTrue(doc.espelho)
		emp.reload()
		self.assertEqual((emp.status, getdate(emp.relieving_date)), ("Left", getdate(doc.fim)))

	def test_whatsapp_de_outra_empresa_continua_desligado(self):
		from hrms_secullum_brasil.apuracao import whatsapp

		nome = whatsapp.criar(None, "Gestor", CELULAR, "teste", company="_Test Company")
		self.assertEqual(whatsapp.enviar(nome), "Não enviada (desligado)")
		self.assertEqual(self.mock.enviadas, [])

	def test_sem_aceite_a_mensagem_da_simulacao_fica_barrada(self):
		from hrms_secullum_brasil.apuracao import whatsapp

		doc = self.nova()
		simulador.iniciar(doc.name)
		doc.reload()
		nome = whatsapp.criar(doc.employee, "Colaborador", CELULAR, "teste")
		self.assertEqual(whatsapp.enviar(nome), "Barrada")
		self.assertEqual(self.mock.enviadas, [])

	def test_tarefas_conferidas_e_manual(self):
		doc = self.nova("mes")
		simulador.iniciar(doc.name)
		doc.reload()
		self.assertFalse(simulador.feitas(doc)["0:aceite"])
		frappe.db.set_value("Employee", doc.employee, "whatsapp_situacao", "Aceito")
		self.assertTrue(simulador.feitas(doc)["0:aceite"])
		for _ in range(4):
			simulador.avancar(doc.name)
		estado = simulador.marcar_manual(doc.name, "4:manual")
		manual = next(t for t in estado["tarefas"] if t["id"] == "4:manual")
		self.assertTrue(manual["feita"])

	# ------------------------------------------------------------------ os outros roteiros

	def test_mes_com_banco_feriado_e_prazos(self):
		doc = self.ate_o_fim(self.nova("mes"))
		self.assertEqual(self.erros(doc), [])
		self.assertEqual(getdate(doc.inicio).weekday(), 0)
		self.assertTrue(frappe.db.get_value("Employee", doc.employee, "participa_banco_horas"))
		lista = frappe.db.get_value("Company", doc.company, "holiday_list_ponto")
		self.assertTrue(frappe.db.exists("Holiday", {"parent": lista, "description": "Feriado da simulação"}))
		self.assertTrue(frappe.db.exists("Regra de Beneficio", {"company": doc.company, "tipo": "VA"}))
		self.assertTrue(any("Prazo de resposta vencido" in e.descricao for e in doc.eventos))
		# o mês inteiro foi apurado (os dias normais entre os passos)
		dias = frappe.db.count("Apuracao Diaria", {"employee": doc.employee})
		self.assertGreaterEqual(dias, (getdate(doc.fim) - getdate(doc.inicio)).days)

	def test_completo_sem_erro(self):
		doc = self.ate_o_fim(self.nova("completo"))
		self.assertEqual(self.erros(doc), [])
		self.assertEqual(doc.passo, sim.COMPLETO.ultimo)

	def test_horista_monitoramento_e_intervalo(self):
		doc = self.ate_o_fim(self.nova("horista"))
		self.assertEqual(self.erros(doc), [])
		self.assertTrue(frappe.db.exists("Alerta Horista", {"employee": doc.employee}))
		# 07/12/2026: sem WhatsApp ao RH; o intervalo do horista vira resumo no quadro de tarefas
		self.assertFalse(any(e.descricao.startswith("WhatsApp ao RH") for e in doc.eventos))
		self.assertTrue(
			frappe.db.exists(
				"Inconsistencia de Ponto", {"employee": doc.employee, "tipo": "intervalo_nao_marcado_horista"}
			)
		)

	def test_escala_com_vaga_de_cobertura(self):
		doc = self.ate_o_fim(self.nova("escala"))
		self.assertEqual(self.erros(doc), [])
		vagas = frappe.get_all("Vaga de Cobertura", filters={"company": doc.company}, pluck="name")
		self.assertEqual(len(vagas), 1)
		# as ofertas só saem no horário da configuração (5h-22h); fora dele, a vaga espera o tick
		ofertas = frappe.get_all("Oferta de Cobertura", filters={"parent": vagas[0]}, pluck="employee")
		if ofertas:
			self.assertIn(doc.employee, ofertas)
		else:
			self.assertTrue(any("Fora do horário das ofertas" in e.descricao for e in doc.eventos))
		self.assertTrue(frappe.db.exists("Escala Mensal", {"employee": doc.employee}))

	def test_estagiario_professor_comunicacao_e_ausencias(self):
		def tce(d):
			return frappe.db.exists("Termo de Compromisso de Estagio", {"employee": d.employee})

		def grade(d):
			return frappe.db.exists("Grade de Aulas", {"employee": d.employee})

		def perfil_40h(d):
			return frappe.db.exists(
				"Perfil de Jornada", {"company": d.company, "numero_horario_secullum": 9040}
			)

		def ferias(d):
			return frappe.db.exists("Leave Allocation", {"employee": d.employee, "docstatus": 1})

		for roteiro, conferir in (
			("estagiario", tce),
			("professor", grade),
			("comunicacao", perfil_40h),
			("ausencias", ferias),
		):
			with self.subTest(roteiro=roteiro):
				doc = self.ate_o_fim(self.nova(roteiro))
				self.assertEqual(self.erros(doc), [])
				self.assertTrue(conferir(doc))
		# ausências planejadas não mandam aviso de falta
		self.assertLessEqual(len(self.notificacoes(doc, destinatario="Colaborador")), 2)
		simulador.concluir(doc.name)  # sem termo no roteiro: conclui e não demite
		self.assertEqual(frappe.db.get_value("Employee", doc.employee, "status"), "Active")

	def test_cartao_secullum_do_periodo(self):
		from hrms_secullum_brasil.reports import cartao_secullum

		doc = self.ate_o_fim(self.nova())
		ctx = cartao_secullum.contexto(doc.employee, doc.inicio, doc.fim)
		linhas = ctx["c"]["linhas"]
		self.assertEqual(len(linhas), 7)
		self.assertEqual(linhas[0]["marcacoes"][0], "07:57")
		self.assertEqual(linhas[4]["marcacoes"][0], "FALTA")
		self.assertIn("Entrada 1", cartao_secullum.html(doc.employee, doc.inicio, doc.fim))
