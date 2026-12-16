"""Tela Acessos (RH, 16/12/2026): perfis RH, Gerente de unidade, Gerente geral e Sócio."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from hrms_secullum_brasil.apuracao.test_apuracao import EMPRESA
from hrms_secullum_brasil.configuracao_ponto import gestores
from hrms_secullum_brasil.utils import acesso
from hrms_secullum_brasil.utils import perfis_acesso as pfa
from hrms_secullum_brasil.utils.test_acesso import usuario


class TestPerfisAcesso(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def papeis(self, user):
		return set(frappe.get_roles(user))

	def test_gerente_geral_rh_e_sem_acesso(self):
		pessoa = usuario(None)
		r = pfa.definir(pessoa, "Gerente geral")
		self.assertEqual(r["perfil"], "Gerente geral")
		self.assertIn("Gestor Ponto", self.papeis(pessoa))
		frappe.clear_document_cache(gestores.CONFIG, gestores.CONFIG)
		self.assertEqual(
			set(gestores.empresas_do_gestor(pessoa)), set(frappe.get_all("Company", pluck="name"))
		)

		r = pfa.definir(pessoa, "RH")
		self.assertEqual(r["perfil"], "RH")
		self.assertTrue({"RH Ponto", "RH Saúde"} <= self.papeis(pessoa))
		self.assertNotIn("Gestor Ponto", self.papeis(pessoa))
		self.assertFalse(pfa._linhas_do_usuario(frappe.get_doc(gestores.CONFIG), pessoa))

		r = pfa.definir(pessoa, "")
		self.assertEqual(r["perfil"], "")
		self.assertFalse({"RH Ponto", "RH Saúde", "Gestor Ponto"} & self.papeis(pessoa))

	def test_gerente_de_unidade_pede_unidade_e_guarda_o_termo(self):
		pessoa = usuario(None)
		with self.assertRaises(frappe.ValidationError):
			pfa.definir(pessoa, "Gerente de unidade", "[]")
		r = pfa.definir(pessoa, "Gerente de unidade", f'["{EMPRESA}"]')
		self.assertEqual((r["perfil"], r["unidades"]), ("Gerente de unidade", [EMPRESA]))
		# o RH marcou o e-mail do termo nessa linha: trocar o perfil não apaga
		config = frappe.get_doc(gestores.CONFIG)
		pfa._linhas_do_usuario(config, pessoa)[0].recebe_email = 1
		config.save()
		pfa.definir(pessoa, "Gerente geral")
		linhas = pfa._linhas_do_usuario(frappe.get_doc(gestores.CONFIG), pessoa)
		self.assertEqual(len(linhas), 2)
		unidade = next(x for x in linhas if x.company == EMPRESA)
		self.assertEqual((unidade.ve_ponto, unidade.recebe_email), (0, 1))

	def test_socio_so_le(self):
		pessoa = usuario(None)
		self.assertEqual(pfa.definir(pessoa, "Sócio")["perfil"], "Sócio")
		self.assertTrue(acesso.somente_leitura(pessoa))
		self.assertTrue(acesso.negar_escrita_do_socio(ptype="read", user=pessoa))
		self.assertFalse(acesso.negar_escrita_do_socio(ptype="write", user=pessoa))
		self.assertTrue(acesso.negar_escrita_do_socio(ptype="write", user=usuario("RH Ponto")))
		frappe.set_user(pessoa)
		with patch.object(acesso, "_ligar_somente_leitura") as ligar:
			with patch.object(frappe, "request", SimpleNamespace(path="/api/method/x"), create=True):
				acesso.travar_socio()
			with patch.object(frappe, "request", SimpleNamespace(path="/api/method/logout"), create=True):
				acesso.travar_socio()
		self.assertEqual(ligar.call_count, 1)

	def test_so_rh_e_administrador_mudam_e_ninguem_muda_o_proprio(self):
		gestor, rh = usuario("Gestor Ponto"), usuario("RH Ponto")
		frappe.set_user(gestor)
		with self.assertRaises(frappe.PermissionError):
			pfa.listar()
		frappe.set_user(rh)
		self.assertIn(rh, {p["user"] for p in pfa.listar()["pessoas"]})
		with self.assertRaises(frappe.ValidationError):
			pfa.definir(rh, "")
