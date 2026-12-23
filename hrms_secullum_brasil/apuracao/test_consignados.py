"""Consignados do Crédito do Trabalhador (docs/prd_consignados_mensais_para_contabilidade.md): busca pela raiz do
CNPJ, vínculo pelo CPF, upsert preservando a observação, falha de uma empresa sem parar as outras, comparação com o
mês anterior, desligado no mês, PDF/planilha e a tarefa do dia 21."""

from datetime import date
from unittest.mock import patch

import frappe
from erpnext.setup.doctype.employee.test_employee import make_employee
from frappe.tests.utils import FrappeTestCase

from hrms_secullum_brasil.apuracao import consignados as cs
from hrms_secullum_brasil.apuracao.test_apuracao import EMPRESA, hash_curto
from hrms_secullum_brasil.ingestion.test_sync_colaboradores import gerar_cpf
from hrms_secullum_brasil.integrations.dataprev.mock import ClienteCreditoTrabalhadorMock, contrato_exemplo

CNPJ = "11222333000181"


class TestConsignados(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		commit = patch.object(frappe.db, "commit")
		commit.start()
		self.addCleanup(commit.stop)
		antes = frappe.db.get_value("Company", EMPRESA, "tax_id")
		frappe.db.set_value("Company", EMPRESA, "tax_id", CNPJ)
		frappe.clear_document_cache("Company", EMPRESA)
		self.addCleanup(lambda: frappe.db.set_value("Company", EMPRESA, "tax_id", antes))
		if not frappe.db.exists(cs.CONFIG, EMPRESA):
			cfg = frappe.new_doc(cs.CONFIG)
			cfg.company = EMPRESA
			cfg.name = EMPRESA
			cfg.certificado = "/private/files/teste.pfx"
			cfg.db_insert()
		else:
			frappe.db.set_value(cs.CONFIG, EMPRESA, "certificado", "/private/files/teste.pfx")
		frappe.db.delete(cs.ITEM, {"competencia": ["in", ["2040-11", "2040-12"]]})
		frappe.db.delete(cs.REMESSA, {"competencia": ["in", ["2040-11", "2040-12"]]})
		with patch.object(frappe, "enqueue"):
			self.cpf = gerar_cpf()
			self.emp = make_employee(f"consig-{hash_curto()}@example.com", company=EMPRESA, cpf=self.cpf)
		frappe.db.set_value("Employee", self.emp, "relieving_date", date(2040, 12, 18))
		self.mock = ClienteCreditoTrabalhadorMock()
		frappe.flags.consignado_mock = self.mock
		self.addCleanup(lambda: setattr(frappe.flags, "consignado_mock", None))

	def test_busca_vincula_pelo_cpf_e_preserva_a_observacao(self):
		cpf = "".join(c for c in self.cpf if c.isdigit())
		self.mock.respostas = {
			"204011": [contrato_exemplo(cpf, "A1", "100.00", inicio="10/2040")],
			"204012": [
				contrato_exemplo(cpf, "A1", "120.00", inicio="10/2040"),
				contrato_exemplo(cpf, "B2", "50.00", banco=("260", "NU PAGAMENTOS")),
				contrato_exemplo("12345678909", "Z9", "80.00", nome="PESSOA SEM CADASTRO"),
			],
		}
		cs.sincronizar_consignados_certificado("2040-11", [EMPRESA])
		r = cs.sincronizar_consignados_certificado("2040-12", [EMPRESA])
		self.assertEqual(self.mock.chamadas, ["204011", "204012"])
		self.assertEqual((r["total_contratos"], str(r["valor_total"])), (3, "250.00"))

		lista = cs.listar_consignados("2040-12")
		(grupo,) = lista["grupos"]
		por_contrato = {x["contrato"]: x for x in grupo["linhas"]}
		a1 = por_contrato["A1"]
		self.assertEqual(a1["colaborador"], self.emp)
		self.assertEqual((a1["parcela"], a1["qtd_contratos_cpf"]), ("03/24", 2))
		self.assertEqual((a1["mudanca"], a1["valor_anterior"]), ("Valor mudou", 100.0))
		self.assertIn("Desligado em 18/12/2040", a1["situacoes"])
		self.assertEqual(por_contrato["B2"]["mudanca"], "Novo")
		self.assertIn("Sem cadastro no Ponto", por_contrato["Z9"]["situacoes"])

		cs.salvar_observacao_item(a1["name"], "Rescisão em andamento")
		# reconsulta: B2 quitado; a observação de A1 fica
		self.mock.respostas["204012"] = self.mock.respostas["204012"][::2]
		cs.sincronizar_consignados_certificado("2040-12", [EMPRESA])
		linhas = {x["contrato"]: x for x in cs.listar_consignados("2040-12")["grupos"][0]["linhas"]}
		self.assertEqual(set(linhas), {"A1", "Z9"})
		self.assertEqual(linhas["A1"]["observacao"], "Rescisão em andamento")
		self.assertIn(
			"consulta realizada com sucesso", frappe.db.get_value(cs.REMESSA, "2040-12", "log_execucao")
		)

		cs.exportar_csv_contabilidade("2040-12")
		self.assertIn(b"Rescis\xc3\xa3o em andamento", frappe.local.response.filecontent)
		self.assertTrue(frappe.db.get_value(cs.REMESSA, "2040-12", "entregue_em"))
		html = frappe.render_template(cs.TEMPLATE, cs._contexto("2040-12", None, True))
		self.assertIn("rubrica eSocial 9253", html)
		self.assertIn("Desligado em 18/12/2040", html)

	def test_falha_de_uma_empresa_nao_para_e_lista_vazia_e_sucesso(self):
		self.mock.respostas = {"204012": "PR"}
		r = cs.sincronizar_consignados_certificado("2040-12", [EMPRESA, "Empresa Sem Certificado"])
		motivos = {f["empresa"]: f["motivo"] for f in r["falhas"]}
		self.assertIn("procuração", motivos[EMPRESA])
		self.assertIn("Sem certificado", motivos["Empresa Sem Certificado"])
		self.mock.respostas = {"204012": []}
		r = cs.sincronizar_consignados_certificado("2040-12", [EMPRESA])
		self.assertEqual((r["sucesso"][0]["contratos"], r["total_contratos"]), (0, 0))
		self.assertIn("0 empréstimos", frappe.db.get_value(cs.REMESSA, "2040-12", "log_execucao"))

	def test_arquivo_do_portal(self):
		csv = (
			"CPF;Nome do Trabalhador;Código IF;Instituição Financeira;Contrato;Total de Parcelas;Valor da Parcela\n"
			"123.456.789-09;FULANO;1;BANCO DO BRASIL;X9;12;99,90\n"
		).encode()
		with self.assertRaises(frappe.ValidationError):  # sem CNPJ no arquivo: precisa escolher a empresa
			cs.importar_conteudo("2040-12", csv, "a.csv")
		r = cs.importar_conteudo("2040-12", csv, "a.csv", EMPRESA)
		self.assertEqual(r["importados"], 1)
		self.assertEqual(frappe.db.get_value(cs.REMESSA, "2040-12", "origem_dados"), cs.ARQUIVO)

	def test_so_o_rh(self):
		usuario = f"gestor-{hash_curto()}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": usuario, "first_name": "G", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		frappe.set_user(usuario)
		with self.assertRaises(frappe.PermissionError):
			cs.listar_consignados("2040-12")

	def test_tarefa_do_dia_21(self):
		self.assertEqual(cs.pendente_do_mes(date(2040, 12, 20)), [])
		(p,) = cs.pendente_do_mes(date(2040, 12, 22))
		self.assertEqual((p[0], p[2]), (None, date(2040, 12, 21)))
		frappe.get_doc(
			{"doctype": cs.REMESSA, "competencia": "2040-12", "entregue_em": frappe.utils.now_datetime()}
		).insert(ignore_permissions=True)
		self.assertEqual(cs.pendente_do_mes(date(2040, 12, 22)), [])
