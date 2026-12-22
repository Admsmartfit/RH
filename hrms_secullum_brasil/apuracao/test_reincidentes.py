"""Reincidentes do mês (RH, 22/12/2026): a lista sugerida, "Não precisa" com motivo e o termo de reincidência (todas
as ocorrências da competência, para a conversa presencial; o colaborador não assina pelo celular)."""

from datetime import date
from unittest.mock import patch

import frappe
from erpnext.setup.doctype.employee.test_employee import make_employee
from frappe.tests.utils import FrappeTestCase

from hrms_secullum_brasil.apuracao import reincidentes as rc
from hrms_secullum_brasil.apuracao import tarefas_auto
from hrms_secullum_brasil.apuracao import termo_ocorrencias as top
from hrms_secullum_brasil.apuracao.servico import reapurar_dia
from hrms_secullum_brasil.apuracao.test_apuracao import EMPRESA, criar_raw, hash_curto
from hrms_secullum_brasil.apuracao.test_inconsistencia_mantida import perfil_comercial
from hrms_secullum_brasil.apuracao.test_termo_ocorrencias import _pdf_falso
from hrms_secullum_brasil.ingestion.test_sync_colaboradores import gerar_cpf

INC = "Inconsistencia de Ponto"
DIAS = (date(2026, 9, 1), date(2026, 9, 2), date(2026, 9, 3))  # terça a quinta
HOJE = date(2026, 10, 10)


@patch.object(top, "_pdf", _pdf_falso)
class TestReincidentes(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.db.set_value("Company", EMPRESA, "ponto_fechado_ate", None)
		cls.perfil = perfil_comercial()

	def setUp(self):
		frappe.set_user("Administrator")
		commit = patch.object(frappe.db, "commit")
		commit.start()
		self.addCleanup(commit.stop)
		hoje = patch.object(rc, "today", return_value=str(HOJE))
		hoje.start()
		self.addCleanup(hoje.stop)
		with patch.object(frappe, "enqueue"):
			self.employee = make_employee(
				f"reinc-{hash_curto()}@example.com",
				company=EMPRESA,
				cpf=gerar_cpf(),
				perfil_jornada=self.perfil.name,
				cell_number="27988886666",
			)
		for dia in DIAS:  # esqueceu a saída três dias seguidos
			for hora in (8, 12, 13):
				criar_raw(self.employee, dia, hora)
			reapurar_dia(self.employee, dia)

	def pessoa(self):
		for u in rc.lista(EMPRESA):
			for p in u["pessoas"]:
				if p["employee"] == self.employee:
					return p
		return None

	def test_sugere_e_dispensa_com_motivo(self):
		# a resolvida também conta: o problema aconteceu
		frappe.db.set_value(INC, {"employee": self.employee, "data": DIAS[0]}, "status", "Resolvida")
		p = self.pessoa()
		self.assertEqual(
			p["motivos"],
			["Batida faltando (entrada ou saída): 3 vezes", "Ocorrências em 3 dias de trabalho seguidos"],
		)
		self.assertIsNone(p["decisao"])
		self.assertTrue(any(self.employee_name() in nome for _c, nome, _d in rc.pendentes_por_unidade()))
		with self.assertRaises(frappe.ValidationError):
			rc.dispensar(self.employee, "  ")
		rc.dispensar(self.employee, "Relógio da unidade com defeito na semana")
		p = self.pessoa()
		self.assertEqual(
			(p["decisao"], p["motivo"]), (rc.NAO_PRECISA, "Relógio da unidade com defeito na semana")
		)
		self.assertFalse(any(self.employee_name() in nome for _c, nome, _d in rc.pendentes_por_unidade()))
		with self.assertRaises(frappe.ValidationError):  # já decidido
			rc.dispensar(self.employee, "de novo")

	def test_emite_termo_de_reincidencia_para_a_conversa_presencial(self):
		frappe.db.set_value(INC, {"employee": self.employee, "data": DIAS[0]}, "status", "Resolvida")
		with patch.object(top, "conta_de_email", return_value="Conta"), patch.object(frappe, "sendmail"):
			resumo = rc.emitir(self.employee)
		doc = frappe.get_doc(top.DOCTYPE, resumo["name"])
		self.assertEqual(len(doc.itens), 3)  # inclusive o dia já resolvido
		self.assertIn("3 vezes", doc.motivo_reincidencia)
		# o resolvido não volta a esperar o termo; os abertos esperam
		self.assertEqual(
			frappe.db.get_value(INC, {"employee": self.employee, "data": DIAS[0]}, "status"), "Resolvida"
		)
		self.assertEqual(
			frappe.db.get_value(INC, {"employee": self.employee, "data": DIAS[1]}, "status"),
			"Aguardando termo",
		)
		# aviso neutro, sem link de assinatura: procurar o gestor
		self.assertIn("Procure o seu gestor", doc.texto_whatsapp)
		self.assertNotIn("http", doc.texto_whatsapp)
		self.assertEqual(self.pessoa()["decisao"], rc.EMITIDO)
		# o link antigo do colaborador não assina mais
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.ValidationError):
				top.pedir_codigo(top.gerar_token(doc.name, top.COLABORADOR))
			self.assertTrue(top.dados(top.gerar_token(doc.name, top.COLABORADOR))["aviso"])
			# o gestor registra pelo QR, com a orientação combinada
			top.confirmar(
				top.gerar_token(doc.name, top.GESTOR),
				"conforme",
				"Gerente Teste",
				orientacao="Bater a saída todo dia",
			)
		finally:
			frappe.set_user("Administrator")
		doc.reload()
		self.assertEqual(doc.orientacao_gestor, "Bater a saída todo dia")

	def test_escala_do_mes_seguinte_nao_publicada(self):
		self.assertEqual(tarefas_auto._escalas_nao_publicadas(date(2026, 10, 10)), [])
		frappe.get_doc(
			{
				"doctype": "Publicacao de Escala",
				"company": EMPRESA,
				"publicado_em": "2026-10-05 10:00:00",
				"inicio": "2026-10-01",
				"fim": "2026-10-31",
			}
		).insert(ignore_permissions=True)
		linhas = tarefas_auto._escalas_nao_publicadas(date(2026, 10, 21))
		self.assertIn((EMPRESA, "Escala de 11/2026", date(2026, 10, 20)), linhas)
		frappe.get_doc(
			{
				"doctype": "Publicacao de Escala",
				"company": EMPRESA,
				"publicado_em": "2026-10-21 10:00:00",
				"inicio": "2026-11-01",
				"fim": "2026-11-30",
			}
		).insert(ignore_permissions=True)
		self.assertNotIn(
			EMPRESA, [c for c, _n, _d in tarefas_auto._escalas_nao_publicadas(date(2026, 10, 22))]
		)

	def employee_name(self):
		return frappe.db.get_value("Employee", self.employee, "employee_name")
