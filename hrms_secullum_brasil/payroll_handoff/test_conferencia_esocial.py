from unittest.mock import patch

import frappe
from erpnext.setup.doctype.employee.test_employee import make_employee
from frappe.tests.utils import FrappeTestCase

from hrms_secullum_brasil.apuracao import tarefas_auto
from hrms_secullum_brasil.apuracao.test_apuracao import hash_curto
from hrms_secullum_brasil.ingestion import esocial
from hrms_secullum_brasil.ingestion.test_sync_colaboradores import gerar_cpf
from hrms_secullum_brasil.integrations.esocial import exemplos as ex
from hrms_secullum_brasil.integrations.esocial.mock import ClienteESocialMock
from hrms_secullum_brasil.payroll_handoff import conferencia_esocial as ce

EMPRESA = "_Test Company"
COMPETENCIA = "2026-11"


class TestConferenciaESocial(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("Configuracao eSocial", EMPRESA):
			frappe.get_doc({"doctype": "Configuracao eSocial", "company": EMPRESA, "modo_teste": 1}).insert()
		self.cpf = gerar_cpf()
		with patch.object(frappe, "enqueue"):
			self.employee = make_employee(
				f"esocial-{hash_curto()}@example.com",
				company=EMPRESA,
				cpf=self.cpf,
				date_of_joining="2026-11-03",
			)
		self.digitos = "".join(c for c in self.cpf if c.isdigit())
		self.estranho = "".join(c for c in gerar_cpf() if c.isdigit())
		sufixo = hash_curto()
		self.mock = ClienteESocialMock(
			[
				ex.admissao(f"A{sufixo}", self.digitos, "2026-11-05", "2000.00", recibo=f"a{sufixo}"),
				ex.afastamento(f"F{sufixo}", self.digitos, "2026-11-10", "2026-11-12", recibo=f"f{sufixo}"),
				ex.remuneracao(
					f"R{sufixo}", self.estranho, COMPETENCIA, [("1", "1500.00", None)], recibo=f"r{sufixo}"
				),
			]
		)
		frappe.flags.esocial_mock = self.mock
		self.addCleanup(setattr, frappe.flags, "esocial_mock", None)

	def conferir(self):
		with patch.object(frappe, "enqueue"):
			return frappe.get_doc(ce.DOCTYPE, ce.conferir(EMPRESA, COMPETENCIA))

	def minhas(self, doc):
		return {d.regra: d for d in doc.divergencias if d.cpf in (self.digitos, self.estranho)}

	def test_baixa_grava_sem_cid_e_confere(self):
		doc = self.conferir()
		self.assertIn(("trabalhador", self.digitos), [c[:2] for c in self.mock.chamadas])
		xml = frappe.db.get_value("Evento eSocial", {"cpf": self.digitos, "tipo": "S-2230"}, "xml")
		self.assertTrue(xml)
		self.assertNotIn("codCID", xml)
		self.assertNotIn("Z000", xml)
		achados = self.minhas(doc)
		self.assertIn("CONC-ADM", achados)  # programa 03/11, eSocial 05/11
		self.assertIn("CONC-SEM-CADASTRO", achados)
		self.assertEqual(achados["CONC-ADM"].employee, self.employee)
		self.assertEqual(doc.situacao, "Com erros")
		# idempotente: a segunda busca não grava de novo
		antes = frappe.db.count("Evento eSocial", {"cpf": self.digitos})
		self.conferir()
		self.assertEqual(frappe.db.count("Evento eSocial", {"cpf": self.digitos}), antes)

	def test_justificativa_continua_na_proxima_conferencia_e_quadro(self):
		doc = self.conferir()
		linha = self.minhas(doc)["CONC-ADM"]
		with self.assertRaises(frappe.ValidationError):
			ce.tratar(doc.name, linha.name, "Justificada", "")
		with patch.object(frappe, "enqueue"):
			ce.tratar(doc.name, linha.name, "Justificada", "Contrato assinado no dia 05")
		doc = self.conferir()
		linha = self.minhas(doc)["CONC-ADM"]
		self.assertEqual(
			(linha.situacao, linha.justificativa), ("Justificada", "Contrato assinado no dia 05")
		)
		nomes = [n for c, n, _d in tarefas_auto._conferencias_folha() if c == EMPRESA]
		if doc.situacao == "Com erros":
			self.assertTrue(any(COMPETENCIA in n for n in nomes))
		dados = ce.detalhe(doc.name)
		self.assertTrue(all("***" in d["cpf"] for d in dados["linhas"] if d["cpf"]))

	def test_so_rh_e_administrador(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			ce.lista()
		frappe.set_user("Administrator")
		self.assertIn("conferencias", ce.lista(EMPRESA))

	def test_sem_dados_sensiveis_remove_o_atestado(self):
		texto = esocial.sem_dados_sensiveis(ex.afastamento("X", "11122233344", "2026-11-01"))
		self.assertNotIn("infoAtestado", texto)
		self.assertIn("dtIniAfast", texto)
