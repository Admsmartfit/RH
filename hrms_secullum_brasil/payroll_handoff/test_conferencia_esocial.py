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

	def test_por_colaborador_mostra_o_que_foi_baixado(self):
		doc = self.conferir()
		pessoas = {p["employee"]: p for p in ce.por_colaborador(doc.name) if p["employee"]}
		eu = pessoas[self.employee]
		self.assertIn("S-2200", [e["tipo"] for e in eu["eventos"]])
		self.assertIn("***", eu["cpf"])
		self.assertEqual(ce.detalhe(doc.name)["eventos"], doc.eventos)

	def test_email_para_a_contabilidade(self):
		doc = self.conferir()
		linha = self.minhas(doc)["CONC-ADM"]
		dados = ce.motivos(doc.name)
		opcoes = next(x for x in dados["linhas"] if x["name"] == linha.name)["motivos"]
		self.assertGreater(len(opcoes), 1)
		with self.assertRaises(frappe.ValidationError):
			ce.previa_email(doc.name, [{"linha": linha.name}])
		previa = ce.previa_email(doc.name, [{"linha": linha.name, "motivo": "data_diferente"}])
		self.assertIn("Prezados", previa["corpo"])
		self.assertNotIn(self.digitos, previa["corpo"])
		with self.assertRaises(frappe.ValidationError):
			ce.enviar_email(doc.name, "nao-e-email", previa["assunto"], previa["corpo"], [linha.name])
		with (
			patch.object(frappe, "sendmail") as envio,
			patch.object(ce, "tem_conta_de_saida", return_value=True),
			patch.object(frappe, "enqueue"),
		):
			ce.enviar_email(
				doc.name, "contador@example.com", previa["assunto"], "Texto editado", [linha.name]
			)
		self.assertEqual(envio.call_args.kwargs["recipients"], ["contador@example.com"])
		self.assertIn("Texto editado", envio.call_args.kwargs["message"])
		doc.reload()
		self.assertEqual(self.minhas(doc)["CONC-ADM"].situacao, "Cobrada do contador")

	def test_limite_de_10_acessos_por_dia_nao_chama_e_nao_acusa(self):
		raiz = esocial._cnpj_raiz(EMPRESA)
		frappe.cache.set_value(esocial._chave_uso(raiz), 10)
		self.addCleanup(frappe.cache.delete_value, esocial._chave_uso(raiz))
		frappe.db.set_value("Configuracao eSocial", EMPRESA, "consultas_feitas", "{}")
		doc = self.conferir()
		self.assertNotIn(("trabalhador", self.digitos), [c[:2] for c in self.mock.chamadas])
		self.assertNotIn("CONC-ADM", self.minhas(doc))
		self.assertIn("10 acessos", doc.mensagem)
		self.assertEqual(doc.situacao, "Consulta em andamento")
