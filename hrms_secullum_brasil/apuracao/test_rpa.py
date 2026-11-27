"""RPA do autônomo (docs/PRD-rpa-autonomos.md): consolidar por mês do serviço, tabela fiscal que trava, programar e
baixar o PIX, diferença para o próximo RPA, PDF e avisos, confirmação do recebimento, estorno, exportação, NFS-e de
ME/MEI e o aviso no quadro de tarefas. Números da tabela só de teste."""

import csv
import io
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, today

from hrms_secullum_brasil.apuracao import rpa, tarefas_auto, testes_whatsapp
from hrms_secullum_brasil.apuracao.test_apuracao import EMPRESA, hash_curto
from hrms_secullum_brasil.apuracao.test_talentos_v2 import pdf_valido
from hrms_secullum_brasil.engine import rpa as r
from hrms_secullum_brasil.ingestion.test_sync_colaboradores import gerar_cpf
from hrms_secullum_brasil.integrations.evolution.client import MockEvolutionClient

PDF = pdf_valido()
FAIXAS = [
	(2428.80, 0, 0),
	(2826.65, 7.5, 182.16),
	(3751.05, 15, 394.16),
	(4664.68, 22.5, 675.49),
	(None, 27.5, 908.73),
]


def tabela(completa: bool = True, vigencia: str = "2020-01-01"):
	for nome in frappe.get_all(rpa.TABELA, pluck="name"):
		frappe.delete_doc(rpa.TABELA, nome, ignore_permissions=True, force=True)
	doc = frappe.get_doc({"doctype": rpa.TABELA, "vigencia_inicio": vigencia, "pct_inss": 11, "pct_iss": 5})
	if completa:
		doc.update(
			{
				"teto_inss": 8157.41,
				"deducao_dependente": 189.59,
				"desconto_simplificado": 607.20,
				"reducao_isento_ate": 5000,
				"reducao_ate": 7350,
				"reducao_constante": 978.62,
				"reducao_fator": 0.133145,
			}
		)
		for ate, aliquota, deducao in FAIXAS:
			doc.append("faixas", {"ate": ate, "aliquota": aliquota, "deducao": deducao})
	return doc.insert(ignore_permissions=True)


class TestRPA(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		from hrms_secullum_brasil.patches import talentos_v2

		talentos_v2.execute()
		frappe.db.set_value("Company", EMPRESA, {"municipio": "Vila Velha", "pct_inss_empresa_autonomo": 20})

	def setUp(self):
		frappe.set_user("Administrator")
		commit = patch.object(frappe.db, "commit")
		commit.start()
		self.addCleanup(commit.stop)
		self.mock = MockEvolutionClient()
		frappe.flags.whatsapp_mock = self.mock
		self.addCleanup(setattr, frappe.flags, "whatsapp_mock", None)
		testes_whatsapp.ligar()
		tabela()
		self.pr = self.prestador("Informal")

	def prestador(self, modalidade: str, **campos):
		return frappe.get_doc(
			{
				"doctype": "Prestador Eventual",
				"nome": f"Autônomo {hash_curto()}",
				"company": EMPRESA,
				"cpf": gerar_cpf(),
				"celular": "27999990000",
				"email": f"aut-{hash_curto()}@example.com",
				"situacao": "Aprovado",
				"modalidade": modalidade,
				"pix": "chave-pix",
				**campos,
			}
		).insert(ignore_permissions=True)

	def plantao(self, dia, valor, pr=None, modalidade="Informal"):
		return frappe.get_doc(
			{
				"doctype": "Plantao Eventual",
				"prestador": (pr or self.pr).name,
				"company": EMPRESA,
				"data": dia,
				"inicio": "08:00",
				"fim": "12:00",
				"situacao": "Realizado",
				"modalidade": modalidade,
				"unidade_pagamento": "Hora-aula",
				"quantidade": 4,
				"valor": valor,
			}
		).insert(ignore_permissions=True)

	def pagar(self, nome, dia=None):
		dia = str(dia or today())
		rpa.programar(nome, dia)
		return rpa.baixar(nome, dia)

	# ------------------------------------------------------------------ consolidar

	def test_consolida_um_rpa_por_mes_do_servico_com_a_previa(self):
		a = self.plantao("2026-10-30", 100)
		b = self.plantao("2026-11-02", 62.40)
		nomes = rpa.consolidar([a.name, b.name])
		self.assertEqual(len(nomes), 2)
		novembro = frappe.get_doc(rpa.RPA, {"prestador": self.pr.name, "competencia": "2026-11"})
		self.assertEqual(
			(novembro.situacao, novembro.bruto, novembro.inss, novembro.iss), (r.PREVIA, 62.40, 6.86, 3.12)
		)
		self.assertEqual(frappe.db.get_value("Plantao Eventual", b.name, "rpa"), novembro.name)
		with self.assertRaises(frappe.ValidationError):  # já consolidado
			rpa.consolidar([b.name])
		self.assertEqual(rpa.cancelar(novembro.name), "Excluído")
		self.assertFalse(frappe.db.get_value("Plantao Eventual", b.name, "rpa"))

	def test_tabela_incompleta_deixa_na_previa(self):
		tabela(completa=False)
		nome = rpa.consolidar([self.plantao(today(), 100).name])[0]
		self.assertIn("teto do INSS", frappe.db.get_value(rpa.RPA, nome, "memoria"))
		with self.assertRaises(frappe.ValidationError):
			rpa.programar(nome, today())
		self.assertIn("teto do INSS", rpa.faltas())

	# ------------------------------------------------------------------ programar, baixar e diferença

	def test_programar_baixar_e_os_documentos(self):
		nome = rpa.consolidar([self.plantao(today(), 100).name])[0]
		m = rpa.programar(nome, today())
		self.assertEqual((m["liquido"], m["pix"]), (84.0, "chave-pix"))  # 100 - 11 INSS - 5 ISS
		with patch("frappe.utils.pdf.get_pdf", return_value=PDF):
			b = rpa.baixar(nome, today())
		doc = frappe.get_doc(rpa.RPA, nome)
		self.assertEqual((doc.situacao, doc.valor_pago, doc.diferenca_proximo), (r.PAGO, 84.0, 0))
		self.assertEqual(b["numero"], doc.numero)
		self.assertTrue(doc.numero >= 1 and doc.pdf and doc.dossie_pdf)
		self.assertEqual((doc.inss_empresa, doc.custo_total), (20.0, 120.0))
		self.assertTrue(frappe.db.get_value("Plantao Eventual", doc.plantoes[0].plantao, "pago"))
		self.assertTrue(frappe.db.exists("Email Queue", {"reference_name": nome}))
		self.assertIn("/ponto/recibo?t=", self.mock.enviadas[-1]["text"])
		self.assertNotIn("liberalidade", self.mock.enviadas[-1]["text"])
		with self.assertRaises(frappe.ValidationError):  # data no futuro
			rpa.baixar(nome, str(add_days(today(), 3)))

	def test_diferenca_do_ir_fica_para_o_proximo_rpa(self):
		dia = today()
		a = rpa.consolidar([self.plantao(add_days(dia, -2), 1000).name])[0]
		b = rpa.consolidar([self.plantao(add_days(dia, -1), 5000).name])[0]
		rpa.programar(a, dia)
		est = rpa.programar(b, dia)  # o mês do PIX já conta os 1.000 de A: 6.000 → IR
		self.assertLess(est["liquido"], 5000 - 550 - 250)
		with patch("frappe.utils.pdf.get_pdf", return_value=PDF):
			pago_b = rpa.baixar(b, dia)  # A ainda não foi pago: na baixa, o IR do mês é só o de B (zero)
		self.assertGreater(pago_b["diferenca_proximo"], 0)
		rpa.cancelar(a)  # A não sai: o mês fica só com B
		c = rpa.consolidar([self.plantao(dia, 100).name])[0]
		prev = rpa.programar(c, dia)
		self.assertGreater(prev["liquido"], 84.0)  # 100 - 11 - 5 + a diferença
		with patch("frappe.utils.pdf.get_pdf", return_value=PDF):
			rpa.baixar(c, dia)
		self.assertEqual(frappe.db.get_value(rpa.RPA, b, "diferenca_usada_em"), c)
		painel = rpa.painel(EMPRESA, r.competencia(getdate(dia)))
		self.assertFalse([x for x in painel["diferencas"] if x["name"] == b])

	# ------------------------------------------------------------------ prestador, estorno e exportação

	def test_confirmacao_do_recebimento_e_lembrete(self):
		nome = rpa.consolidar([self.plantao(add_days(today(), -5), 100).name])[0]
		with patch("frappe.utils.pdf.get_pdf", return_value=PDF):
			self.pagar(nome, add_days(today(), -4))
		doc = frappe.get_doc(rpa.RPA, nome)
		t = rpa.link_do_recibo(doc).split("t=")[1]
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.AuthenticationError):
				rpa.recibo(t, "00000000000")
			with self.assertRaises(frappe.AuthenticationError):
				rpa.recibo(t + "x", self.pr.cpf)
			dados = rpa.recibo(t, self.pr.cpf)
			self.assertEqual((dados["aberto"], dados["valor_pago"]), (True, "84,00"))
			rpa.confirmar_recebimento(t, self.pr.cpf)
		finally:
			frappe.set_user("Administrator")
		self.assertTrue(frappe.db.get_value(rpa.RPA, nome, "confirmado_em"))
		self.assertEqual(rpa.lembretes(), 0)  # confirmado não recebe lembrete
		outro = rpa.consolidar([self.plantao(add_days(today(), -5), 50).name])[0]
		with patch("frappe.utils.pdf.get_pdf", return_value=PDF):
			self.pagar(outro, add_days(today(), -4))
		self.assertEqual(rpa.lembretes(), 1)
		self.assertEqual(rpa.lembretes(), 0)  # um lembrete só

	def test_estorno_e_exportacao_do_mes(self):
		dia = today()
		frappe.db.set_value("Prestador Eventual", self.pr.name, "data_nascimento", "1990-01-02")
		a = rpa.consolidar([self.plantao(dia, 100).name])[0]
		b = rpa.consolidar([self.plantao(dia, 200).name])[0]
		with patch("frappe.utils.pdf.get_pdf", return_value=PDF):
			self.pagar(a, dia)
			self.pagar(b, dia)
		comp = r.competencia(getdate(dia))
		e = rpa.exportar(EMPRESA, comp)
		self.assertGreaterEqual(e["cpfs"], 1)
		conteudo = frappe.get_doc("File", {"file_url": e["arquivo_csv"]}).get_content()
		texto = conteudo.decode("utf-8-sig") if isinstance(conteudo, bytes) else conteudo.lstrip("﻿")
		linhas = list(csv.reader(io.StringIO(texto), delimiter=";"))
		cabecalho = linhas[0]
		self.assertEqual(cabecalho[0], "CPF")
		minha = next(x for x in linhas[1:] if x[0] == self.pr.cpf)  # uma linha por CPF, com os dois RPAs
		self.assertEqual(minha[cabecalho.index("Bruto")], "300,00")
		self.assertEqual(minha[cabecalho.index("Data de nascimento")], "02/01/1990")
		self.assertIn("CBO", minha[cabecalho.index("Falta")])
		with self.assertRaises(frappe.ValidationError):  # estorno pede motivo
			rpa.estornar(b, " ")
		rpa.estornar(b, "PIX devolvido")
		self.assertEqual(frappe.db.get_value(rpa.RPA, b, "situacao"), r.ESTORNADO)
		self.assertFalse(frappe.db.get_value("Plantao Eventual", {"rpa": b}))
		e2 = rpa.exportar(EMPRESA, comp)
		self.assertTrue(any("Estornado" in m for m in e2["mudancas"]))

	# ------------------------------------------------------------------ NFS-e, "pago" e quem vê

	def test_pago_so_pelo_rpa_ou_com_a_nfse(self):
		p = self.plantao(today(), 100)
		p.pago = 1
		with self.assertRaises(frappe.ValidationError):
			p.save()
		me = self.prestador("PJ Microempresa (ME)", cnpj="", razao_social="X")
		q = self.plantao(today(), 100, pr=me, modalidade="PJ Microempresa (ME)")
		q.pago = 1
		with self.assertRaises(frappe.ValidationError):
			q.save()
		q.reload()
		q.update({"pago": 1, "nfse_numero": "123", "nfse_anexo": "/private/files/nf.pdf"})
		q.save()
		self.assertFalse(rpa.gera_rpa("PJ Microempresa (ME)"))
		self.assertTrue(rpa.gera_rpa("Informal") and rpa.exige_nfse("MEI"))

	def test_aviso_da_tabela_no_quadro_de_tarefas(self):
		frappe.db.set_single_value("Configuracao Tarefas", "auto_tabela_fiscal", 1)
		frappe.clear_document_cache("Configuracao Tarefas")
		tabela(completa=False)
		tarefas_auto.sincronizar_tipo(tarefas_auto.TABELA_FISCAL)
		filtros = {"origem_tipo": tarefas_auto.TABELA_FISCAL, "origem_chave": "vigente"}
		self.assertEqual(frappe.db.get_value("Cartao de Tarefa", filtros, "coluna"), "A fazer")
		tabela(completa=True)  # o on_update fecha o cartão
		self.assertNotEqual(frappe.db.get_value("Cartao de Tarefa", filtros, "coluna"), "A fazer")

	def test_iss_isento_com_inscricao_no_municipio_e_habitualidade(self):
		self.pr.db_set({"inscricao_municipal": "123", "municipio_inscricao": "VILA VELHA"})
		frappe.db.set_single_value("Configuracao Banco de Talentos", "rpa_limite_rpas", 1)
		frappe.clear_document_cache("Configuracao Banco de Talentos")
		self.addCleanup(frappe.clear_document_cache, "Configuracao Banco de Talentos")
		self.addCleanup(frappe.db.set_single_value, "Configuracao Banco de Talentos", "rpa_limite_rpas", 8)
		nome = rpa.consolidar([self.plantao(today(), 100).name])[0]
		doc = frappe.get_doc(rpa.RPA, nome)
		self.assertEqual(doc.iss, 0)
		self.assertIn("vínculo de emprego", doc.aviso)
