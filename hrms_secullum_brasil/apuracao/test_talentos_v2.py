"""Banco de Talentos v2 (docs/PRD-banco-talentos-v2.md): wizard, triagem, entrevista com Google Meet, dupla
aprovação, modalidades (bloqueio e restrita), valor do plantão por hora-aula ou diária, estrelas, recandidatura e
ficha de admissão."""

import json
import re
from datetime import timedelta
from unittest.mock import patch

import frappe
from erpnext.setup.doctype.employee.test_employee import make_employee
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, now_datetime, today

from hrms_secullum_brasil.apuracao import banco_talentos as bt
from hrms_secullum_brasil.apuracao import cobertura as cob
from hrms_secullum_brasil.apuracao import entrevistas as ent
from hrms_secullum_brasil.apuracao import talentos, testes_whatsapp, triagem
from hrms_secullum_brasil.apuracao.test_apuracao import EMPRESA, hash_curto
from hrms_secullum_brasil.apuracao.test_cobertura import CNPJ, termo_vigente
from hrms_secullum_brasil.engine import cobertura as c
from hrms_secullum_brasil.engine import talentos as tl
from hrms_secullum_brasil.ingestion.test_sync_colaboradores import gerar_cpf
from hrms_secullum_brasil.integrations.evolution.client import MockEvolutionClient
from hrms_secullum_brasil.integrations.triagem.client import MockTriagemClient

FOTO = "data:image/png;base64,iVBORw0KGgo="


def pdf_valido() -> bytes:
	"""Um PDF de verdade, de uma página em branco (o Frappe confere o conteúdo do anexo)."""
	from io import BytesIO

	from pypdf import PdfWriter

	escritor, saida = PdfWriter(), BytesIO()
	escritor.add_blank_page(100, 100)
	escritor.write(saida)
	return saida.getvalue()


def pdf_data_url() -> str:
	import base64

	return "data:application/pdf;base64," + base64.b64encode(pdf_valido()).decode()


def usuario(papel: str) -> str:
	email = f"tal-{hash_curto()}@example.com"
	doc = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": "Tal",
			"send_welcome_email": 0,
			"user_type": "System User",
		}
	).insert(ignore_permissions=True)
	doc.add_roles(papel)
	return email


def modalidade(nome: str, **valores) -> str:
	doc = frappe.get_doc("Modalidade de Contratacao", nome)
	doc.valores = []
	for cargo, (unidade, valor) in valores.items():
		doc.append("valores", {"designation": cargo, "unidade": unidade, "valor": valor})
	doc.save(ignore_permissions=True)
	frappe.clear_document_cache("Modalidade de Contratacao", nome)
	return nome


class TestTalentosV2(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		from hrms_secullum_brasil.patches import talentos_v2

		talentos_v2.execute()
		cls.rh = usuario("RH Ponto")

	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		commit = patch.object(frappe.db, "commit")
		commit.start()
		self.addCleanup(commit.stop)
		self.mock = MockEvolutionClient()
		frappe.flags.whatsapp_mock = self.mock
		self.addCleanup(setattr, frappe.flags, "whatsapp_mock", None)
		testes_whatsapp.ligar()
		for nome in frappe.get_all("Termo de Credenciamento", filters={"vigente": 1}, pluck="name"):
			frappe.db.set_value("Termo de Credenciamento", nome, "vigente", 0)
		termo_vigente()
		self.professor = frappe.get_doc(
			{
				"doctype": "Designation",
				"designation_name": f"Instrutor Tal {hash_curto()}",
				"talentos_pede_cref": 1,
			}
		).insert()
		self.recepcao = frappe.get_doc(
			{
				"doctype": "Designation",
				"designation_name": f"Recepção Tal {hash_curto()}",
				"talentos_pede_ctps": 1,
			}
		).insert()
		frappe.clear_cache(doctype="Designation")

	def dados(self, cargo=None, **kw):
		return {
			"nome": "Carla Talento",
			"cpf": gerar_cpf(),
			"celular": "(27) 98877-6655",
			"email": "carla@example.com",
			"cep": "29100-000",
			"cargo": cargo or self.professor.name,
			"cref_numero": "012345-G/ES",
			"cref_validade": "2027-06-30",
			"foto_cref": FOTO,
			"modalidades_aula": ["Spinning"],
			"turnos": ["Manhã", "Noite"],
			"aceite": True,
			**kw,
		}

	def cadastrar(self, **kw) -> str:
		r = bt.cadastrar(bt.token_da_unidade(EMPRESA), json.dumps(self.dados(**kw)))
		codigo = re.search(r"\b(\d{4})\b", self.mock.enviadas[-1]["text"]).group(1)
		bt.confirmar(r["t"], codigo)
		return bt._prestador_do_token(r["t"]).name

	def perfil(self, cargo=None) -> dict:
		"""O que o gerente confere na entrevista (v3): turnos e, do professor, CREF com validade e as aulas."""
		cargo = cargo or self.professor.name
		base = {"cargo": cargo, "turnos": ["Manhã", "Noite", "FDS"]}
		if cargo == self.professor.name:
			base |= {
				"cref_numero": "012345-G/ES",
				"cref_validade": "2027-06-30",
				"modalidades_aula": ["Spinning"],
			}
		return base

	def ate_validacao(self, **kw) -> str:
		nome = self.cadastrar(**kw)
		frappe.set_user(self.rh)
		bt.liberar_triagem(nome, "Triagem manual: documentos conferidos")
		frappe.set_user("Administrator")
		agenda = ent.propor(nome, [str(now_datetime() + timedelta(days=d)) for d in (1, 2)])
		with patch.object(
			ent, "criar_evento_google", return_value={"id": "ev1", "link": "https://meet.google.com/abc"}
		):
			ent.escolher(ent.gerar_token(agenda["name"]), agenda["horarios"][0]["inicio"])
		ent.avaliar(
			agenda["name"],
			dict.fromkeys(tl.CRITERIOS, 4),
			talentos.checklist(),
			aprovar=1,
			perfil=self.perfil(kw.get("cargo")),
		)
		return nome

	# ------------------------------------------------------------------ funil completo

	def test_funil_completo_com_dupla_aprovacao(self):
		nome = self.cadastrar()
		pr = frappe.get_doc("Prestador Eventual", nome)
		self.assertEqual(
			(pr.etapa, pr.situacao, pr.designation),
			(tl.ENTREVISTA, c.AGUARDANDO_APROVACAO, self.professor.name),
		)
		self.assertEqual(pr.turnos, "Manhã, Noite")
		self.assertFalse(pr.cnpj)  # CNPJ só depois da entrevista
		# só o RH libera a triagem manual
		with self.assertRaises(frappe.PermissionError):
			frappe.set_user(usuario("Gestor Ponto"))
			bt.liberar_triagem(nome, "x")
		frappe.set_user(self.rh)
		self.assertEqual(bt.liberar_triagem(nome, "Documentos ok")["etapa"], tl.ENTREVISTA)
		frappe.set_user("Administrator")
		# entrevista: horários, escolha do candidato, Meet
		with self.assertRaises(frappe.ValidationError):
			ent.propor(nome, [str(now_datetime() + timedelta(days=d)) for d in range(1, 8)])  # de 1 a 6
		agenda = ent.propor(nome, [str(now_datetime() + timedelta(days=d, hours=1)) for d in (1, 2, 3)])
		self.assertIn("/ponto/entrevista?t=", self.mock.enviadas[-1]["text"])
		t = ent.gerar_token(agenda["name"])
		pagina = ent.dados(t)
		self.assertEqual(len(pagina["opcoes"]), 3)
		with patch.object(
			ent, "criar_evento_google", return_value={"id": "ev1", "link": "https://meet.google.com/abc"}
		):
			r = ent.escolher(t, pagina["opcoes"][1])
		self.assertEqual((r["situacao"], r["link_meet"]), (ent.MARCADA, "https://meet.google.com/abc"))
		self.assertIn("https://meet.google.com/abc", self.mock.enviadas[-1]["text"])
		# scorecard: abaixo da mínima só com justificativa
		notas = dict.fromkeys(tl.CRITERIOS, 3)
		with self.assertRaises(frappe.ValidationError):
			ent.avaliar(agenda["name"], notas, talentos.checklist(), aprovar=1, perfil=self.perfil())
		# v3: o professor só é aprovado com o CREF em dia e as aulas conferidos pelo gerente
		with self.assertRaises(frappe.ValidationError):
			ent.avaliar(
				agenda["name"],
				notas,
				talentos.checklist(),
				"Indicação da equipe",
				1,
				perfil={**self.perfil(), "cref_validade": "2020-01-01"},
			)
		self.assertEqual(
			ent.avaliar(
				agenda["name"], notas, talentos.checklist(), "Indicação da equipe", 1, perfil=self.perfil()
			)["etapa"],
			tl.VALIDACAO,
		)
		# RH: modalidade PJ pede CNPJ e conta → link "Complete seu cadastro"
		frappe.set_user(self.rh)
		with self.assertRaises(frappe.ValidationError):
			bt.aprovar_rh(nome)  # sem modalidade
		falta = bt.definir_modalidade(nome, "PJ Microempresa (ME)")["falta"]
		self.assertTrue(falta)
		self.assertIn("/ponto/talentos-completar?t=", self.mock.enviadas[-1]["text"])
		with self.assertRaises(frappe.ValidationError):
			bt.aprovar_rh(nome)  # falta completar
		frappe.set_user("Guest")
		t_cad = bt._token_do_cadastro(nome)
		pagina = bt.dados_completar(t_cad)
		self.assertEqual(
			(pagina["tipo"], pagina["precisa_cnpj"], pagina["pede_foto_cref"]), (tl.PJ, True, True)
		)
		with self.assertRaises(frappe.ValidationError):
			bt.completar(
				t_cad, json.dumps({"cnpj": CNPJ, "razao_social": "Carla ME", "pix": CNPJ})
			)  # foto do CREF
		bt.completar(
			t_cad, json.dumps({"cnpj": CNPJ, "razao_social": "Carla ME", "pix": CNPJ, "foto_cref": FOTO})
		)
		frappe.set_user(self.rh)
		self.assertEqual(bt.aprovar_rh(nome)["etapa"], tl.BANCO_ATIVO)
		pr.reload()
		self.assertEqual((pr.situacao, pr.nota_entrevista), (c.APROVADO, 3.0))
		self.assertIn("aprovado", self.mock.enviadas[-1]["text"])
		funil = bt.funil(EMPRESA)
		ativos = next(col for col in funil["colunas"] if col["nome"] == tl.BANCO_ATIVO)["itens"]
		self.assertIn(nome, [x["name"] for x in ativos])

	def test_contraproposta_e_nao_compareceu(self):
		nome = self.cadastrar()
		frappe.set_user(self.rh)
		bt.liberar_triagem(nome, "ok")
		frappe.set_user("Administrator")
		agenda = ent.propor(nome, [str(now_datetime() + timedelta(days=d)) for d in (1, 2)])
		t = ent.gerar_token(agenda["name"])
		frappe.set_user("Guest")
		self.assertEqual(ent.contrapropor(t, "sábado de manhã")["situacao"], ent.CONTRAPROPOSTA)
		frappe.set_user("Administrator")
		with patch.object(ent, "criar_evento_google", return_value=None):
			r = ent.aceitar_contraproposta(agenda["name"], str(now_datetime() + timedelta(days=4)))
		self.assertEqual(r["situacao"], ent.MARCADA)
		self.assertTrue(
			frappe.db.exists(
				"Notification Log",
				{"document_name": agenda["name"], "subject": ["like", "%Sem link do Meet%"]},
			)
		)
		ent.nao_compareceu(agenda["name"], "recusar")
		self.assertEqual(frappe.db.get_value("Prestador Eventual", nome, "etapa"), tl.RECUSADO)
		# recusado só volta depois de 90 dias
		cpf = frappe.db.get_value("Prestador Eventual", nome, "cpf")
		with self.assertRaises(frappe.ValidationError) as erro:
			bt.cadastrar(bt.token_da_unidade(EMPRESA), json.dumps(self.dados(cpf=cpf)))
		self.assertIn(f"{add_days(getdate(today()), 90):%d/%m/%Y}", str(erro.exception))

	def test_lembrete_duas_horas_antes(self):
		nome = self.cadastrar()
		frappe.db.set_value("Prestador Eventual", nome, {"triagem_liberada": 1, "etapa": tl.ENTREVISTA})
		agenda = ent.propor(nome, [str(now_datetime() + timedelta(hours=h)) for h in (1, 30)])
		with patch.object(
			ent, "criar_evento_google", return_value={"id": "e", "link": "https://meet.google.com/x"}
		):
			ent.escolher(ent.gerar_token(agenda["name"]), agenda["horarios"][0]["inicio"])
		self.assertGreaterEqual(ent.lembretes(), 1)
		self.assertIn("Lembrete", self.mock.enviadas[-1]["text"])
		self.assertEqual(ent.lembretes(), 0)

	# ------------------------------------------------------------------ modalidades

	def test_mei_bloqueado_para_professor_e_informal_do_administrador_rh_e_financeiro(self):
		nome = self.ate_validacao()
		frappe.set_user(usuario("Gestor Ponto"))
		self.assertNotIn("Informal", [m["nome"] for m in talentos.modalidades_para(self.professor.name)])
		frappe.set_user(self.rh)
		with self.assertRaises(frappe.ValidationError):
			bt.definir_modalidade(nome, "MEI")
		# RH, 27/11/2026: o RH e o financeiro também veem a Informal
		self.assertIn("Informal", [m["nome"] for m in talentos.modalidades_para(self.professor.name)])
		self.assertEqual(bt.definir_modalidade(nome, "Informal")["modalidade"], "Informal")
		frappe.set_user(usuario("Financeiro RPA"))
		self.assertIn("Informal", [m["nome"] for m in talentos.modalidades_para(self.professor.name)])
		frappe.set_user("Administrator")
		# Informal (autônomo, RPA) não pede CNPJ: pede conta ou PIX, nascimento e endereço (v3)
		falta = bt.falta_completar(frappe.get_doc("Prestador Eventual", nome))
		self.assertNotIn("CNPJ inválido.", falta)
		self.assertIn("Informe a data de nascimento.", falta)
		frappe.set_user("Guest")
		bt.completar(
			bt._token_do_cadastro(nome),
			json.dumps(
				{
					"pix": "carla@example.com",
					"data_nascimento": "1995-03-10",
					"endereco_logradouro": "Rua A",
					"endereco_cidade": "Vitória",
					"endereco_uf": "es",
					"dependentes_ir": "1",
					"foto_cref": FOTO,
				}
			),
		)
		pr = frappe.get_doc("Prestador Eventual", nome)
		self.assertEqual((pr.endereco_uf, pr.dependentes_ir), ("ES", 1))
		self.assertEqual(bt.falta_completar(pr), [])

	def test_recepcao_sem_cref_pede_ctps(self):
		nome = self.ate_validacao(cargo=self.recepcao.name, cref_numero="", foto_cref="", modalidades_aula=[])
		pr = frappe.get_doc("Prestador Eventual", nome)
		self.assertFalse(pr.cref_numero)
		frappe.set_user(self.rh)
		# v3: o PJ não manda CTPS; a CLT manda (com nascimento e endereço para a ficha de admissão)
		self.assertNotIn(
			"Envie o PDF da CTPS Digital.", bt.definir_modalidade(nome, "PJ Microempresa (ME)")["falta"]
		)
		falta = bt.definir_modalidade(nome, "CLT Horista")["falta"]
		self.assertIn("Envie o PDF da CTPS Digital.", falta)
		self.assertIn("Informe o endereço.", falta)
		frappe.set_user("Guest")
		bt.completar(
			bt._token_do_cadastro(nome),
			json.dumps(
				{
					"data_nascimento": "1990-01-01",
					"endereco_logradouro": "Rua B",
					"endereco_cidade": "Vila Velha",
					"endereco_uf": "ES",
					"nis": "12345678901",
					"ctps_pdf": pdf_data_url(),
				}
			),
		)
		frappe.set_user(self.rh)
		self.assertEqual(bt.aprovar_rh(nome)["etapa"], tl.BANCO_ATIVO)

	# ------------------------------------------------------------------ valor do plantão e estrelas

	def _ativo(self, cargo, nome_modalidade, **kw):
		nome = self.ate_validacao(cargo=cargo, **kw)
		frappe.db.set_value(
			"Prestador Eventual",
			nome,
			{
				"modalidade": nome_modalidade,
				"cnpj": CNPJ,
				"razao_social": "X ME",
				"pix": CNPJ,
				"ctps_pdf": "/private/files/x.pdf",
				"cref_foto": "/private/files/c.png",
				"data_nascimento": "1990-01-01",
				"endereco_logradouro": "Rua C",
				"endereco_cidade": "Vitória",
				"endereco_uf": "ES",
			},
		)
		frappe.set_user(self.rh)
		bt.aprovar_rh(nome)
		frappe.set_user("Administrator")
		return frappe.get_doc("Prestador Eventual", nome)

	def test_hora_aula_cheia_com_domingo_e_diaria(self):
		modalidade(
			"PJ Microempresa (ME)",
			**{self.professor.name: ("Hora-aula", 30), self.recepcao.name: ("Diária", 150)},
		)
		professor = self._ativo(self.professor.name, "PJ Microempresa (ME)")
		domingo = "2026-11-22"
		vaga = frappe._dict(
			company=EMPRESA,
			designation=self.professor.name,
			data=domingo,
			periodos=json.dumps([["08:00", "10:00"]]),
			modalidades="",
		)
		valor, _duracao = cob.valor_da_oferta(vaga, professor)
		self.assertEqual(float(valor), 120.0)  # 2 h x 30 em dobro
		self.assertIn(professor.name, cob.prestadores_da_vaga(vaga))
		meia = frappe._dict(vaga, periodos=json.dumps([["08:00", "09:30"]]))
		self.assertIn("hora-aula só em horas cheias", cob._travas_da_vaga(meia, professor, cob.parametros()))
		# filtro por modalidade e cargo
		self.assertNotIn(professor.name, cob.prestadores_da_vaga(frappe._dict(vaga, modalidades="Informal")))
		self.assertNotIn(
			professor.name, cob.prestadores_da_vaga(frappe._dict(vaga, designation=self.recepcao.name))
		)
		recepcao = self._ativo(
			self.recepcao.name, "PJ Microempresa (ME)", cref_numero="", foto_cref="", modalidades_aula=[]
		)
		diaria = frappe._dict(vaga, designation=self.recepcao.name, periodos=json.dumps([["13:00", "22:30"]]))
		self.assertEqual(float(cob.valor_da_oferta(diaria, recepcao)[0]), 150.0)
		# plantão sem ponto: o gerente só confirma e dá as estrelas
		plantao = frappe.get_doc(
			{
				"doctype": "Plantao Eventual",
				"prestador": professor.name,
				"company": EMPRESA,
				"data": today(),
				"inicio": "08:00",
				"fim": "10:00",
				"situacao": c.PREVISTO,
				"modalidade": "PJ Microempresa (ME)",
				"unidade_pagamento": "Hora-aula",
			}
		).insert(ignore_permissions=True)
		r = bt.confirmar_plantao(plantao.name, 1, estrelas=5, comentario="Ótima aula")
		self.assertEqual(r["situacao"], c.REALIZADO)
		self.assertGreater(r["valor"], 0)
		self.assertEqual(frappe.db.get_value("Prestador Eventual", professor.name, "nota_plantoes"), 5.0)
		with self.assertRaises(frappe.ValidationError):
			bt.confirmar_plantao(plantao.name, 1, estrelas=7)

	# ------------------------------------------------------------------ triagem automática

	def test_triagem_automatica_libera_so_o_ok(self):
		frappe.db.set_single_value(talentos.CONFIG, "triagem_ligada", 1)
		self.addCleanup(frappe.db.set_single_value, talentos.CONFIG, "triagem_ligada", 0)
		frappe.clear_document_cache(talentos.CONFIG, talentos.CONFIG)
		cpf_alerta = gerar_cpf()
		frappe.flags.triagem_mock = MockTriagemClient({cpf_alerta: {"cpf": "Grave"}})
		self.addCleanup(setattr, frappe.flags, "triagem_mock", None)
		ok = self.cadastrar()
		self.assertEqual(frappe.db.get_value("Prestador Eventual", ok, "etapa"), tl.ENTREVISTA)
		grave = self.cadastrar(cpf=cpf_alerta)
		pr = frappe.get_doc("Prestador Eventual", grave)
		self.assertEqual((pr.etapa, pr.triagem_resultado), (tl.TRIAGEM, tl.GRAVE))
		self.assertEqual(json.loads(pr.triagem_itens)["itens"]["cpf"], "Grave")
		self.assertIsInstance(
			triagem.revalidar(), int
		)  # o Banco Ativo sem triagem recente é consultado de novo

	# ------------------------------------------------------------------ CLT: ficha e vínculo pelo CPF

	def test_ficha_de_admissao_e_vinculo_pelo_cpf(self):
		pr = self._ativo(self.professor.name, "CLT Horista")
		frappe.set_user(self.rh)
		with patch("frappe.utils.pdf.get_pdf", return_value=pdf_valido()):
			url = bt.ficha_de_admissao(pr.name)["file_url"]
		self.assertTrue(frappe.db.get_value("File", {"file_url": url}, "is_private"))
		frappe.set_user("Administrator")
		with patch.object(frappe, "enqueue"):
			emp = make_employee(f"adm-{hash_curto()}@example.com", company=EMPRESA, cpf=pr.cpf)
		self.assertEqual(frappe.db.get_value("Prestador Eventual", pr.name, "funcionario"), emp)
		# CLT não entra na cascata de plantões
		vaga = frappe._dict(
			company=EMPRESA, designation=self.professor.name, data=today(), periodos="[]", modalidades=""
		)
		self.assertNotIn(pr.name, cob.prestadores_da_vaga(vaga))

	# ------------------------------------------------------------------ v3 (docs/PRD-banco-talentos-v3.md)

	def test_v3_sem_triagem_vai_direto_para_a_entrevista(self):
		frappe.db.set_single_value(talentos.CONFIG, "triagem_ligada", 0)
		frappe.clear_document_cache(talentos.CONFIG, talentos.CONFIG)
		nome = self.cadastrar()
		pr = frappe.get_doc("Prestador Eventual", nome)
		self.assertEqual((pr.etapa, pr.triagem_motivo), (tl.ENTREVISTA, bt.PASSAGEM_DIRETA))

	def test_v3_entrevista_rapida_com_perfil_e_link_na_hora(self):
		nome = self.cadastrar()
		frappe.db.set_value("Prestador Eventual", nome, {"triagem_liberada": 1, "etapa": tl.ENTREVISTA})
		perfil = {
			**self.perfil(),
			"modalidade": "PJ Microempresa (ME)",
			"observacoes": "Boa conversa",
			"bairro": "Centro",
		}
		r = ent.entrevista_rapida(
			nome, dict.fromkeys(tl.CRITERIOS, 5), talentos.checklist(), aprovar=1, perfil=perfil
		)
		self.assertEqual(r["etapa"], tl.VALIDACAO)
		pr = frappe.get_doc("Prestador Eventual", nome)
		self.assertEqual(
			(pr.modalidade_sugerida, pr.modalidade, pr.observacoes_entrevista, pr.bairro),
			("PJ Microempresa (ME)", "PJ Microempresa (ME)", "Boa conversa", "Centro"),
		)
		self.assertEqual(
			frappe.db.get_value("Agenda de Entrevista", {"prestador": nome}, "situacao"), ent.REALIZADA
		)
		self.assertIn("/ponto/talentos-completar?t=", self.mock.enviadas[-1]["text"])
		gaveta = bt.talento(nome)
		self.assertEqual(gaveta["tipo"], tl.PJ)
		self.assertIn("Spinning", gaveta["opcoes_aula"])
		self.assertNotIn(CNPJ, json.dumps(gaveta["resumo_rh"]))  # conta e PIX nunca aparecem

	def test_v3_cascata_por_turno_aula_e_estrelas(self):
		bom = self._ativo(self.professor.name, "PJ Microempresa (ME)")
		medio = self._ativo(self.professor.name, "PJ Microempresa (ME)")
		frappe.db.set_value("Prestador Eventual", bom.name, "nota_plantoes", 4.8)
		frappe.db.set_value("Prestador Eventual", medio.name, "nota_plantoes", 3.9)
		so_manha = self._ativo(self.professor.name, "PJ Microempresa (ME)")
		frappe.db.set_value("Prestador Eventual", so_manha.name, {"turnos": "Manhã", "nota_plantoes": 5})
		terca = add_days(getdate(today()), 7 - getdate(today()).weekday() + 1)  # uma terça-feira à frente
		vaga = frappe._dict(
			company=EMPRESA,
			designation=self.professor.name,
			data=terca,
			periodos=json.dumps([["19:00", "20:00"]]),
			modalidades="",
			modalidade_aula="spinning",
		)
		ordem = [n for n in cob.prestadores_da_vaga(vaga) if n in (bom.name, medio.name, so_manha.name)]
		self.assertEqual(ordem, [bom.name, medio.name])  # a noite não serve a quem só faz manhã
		self.assertEqual(
			[
				n
				for n in cob.prestadores_da_vaga(frappe._dict(vaga, modalidade_aula="Pilates"))
				if n == bom.name
			],
			[],
		)

	def test_v3_convocacao_rapida_so_banco_de_talentos(self):
		pr = self._ativo(self.professor.name, "PJ Microempresa (ME)")
		amanha = add_days(getdate(today()), 1)
		with patch.object(cob.c, "no_horario_de_envio", return_value=True):
			r = cob.convocacao_rapida(pr.name, EMPRESA, str(amanha), "09:00", "10:00")
			vaga = frappe.get_doc("Vaga de Cobertura", r["name"])
			self.assertEqual((vaga.nivel, vaga.so_banco_talentos), (c.BANCO, 1))
			self.assertEqual([o.prestador for o in vaga.ofertas], [pr.name])
			cob.rodada(vaga.name, now_datetime() + timedelta(hours=3))
		vaga.reload()
		self.assertFalse([o for o in vaga.ofertas if o.nivel != c.BANCO])  # nada aos internos

	def test_v3_nfse_do_pj_pelo_link_e_baixa(self):
		from hrms_secullum_brasil.apuracao import nfse_pj

		pr = self._ativo(self.professor.name, "PJ Microempresa (ME)")
		dia = getdate(today()).replace(day=1)
		plantao = frappe.get_doc(
			{
				"doctype": "Plantao Eventual",
				"prestador": pr.name,
				"company": EMPRESA,
				"data": dia,
				"inicio": "08:00",
				"fim": "10:00",
				"situacao": c.REALIZADO,
				"modalidade": "PJ Microempresa (ME)",
				"valor": 100,
			}
		).insert(ignore_permissions=True)
		mes = f"{dia:%Y-%m}"
		frappe.set_user(self.rh)
		with self.assertRaises(frappe.ValidationError):
			nfse_pj.baixar(pr.name, EMPRESA, mes)  # sem nota
		self.assertIn("/ponto/nfse?t=", nfse_pj.link(pr.name, EMPRESA, mes))
		frappe.set_user("Guest")
		t = nfse_pj._token(pr.name, EMPRESA, mes)
		self.assertEqual(nfse_pj.dados(t)["total"], 100.0)
		with self.assertRaises(frappe.AuthenticationError):
			nfse_pj.dados(t[:-2] + "xx")
		self.assertEqual(nfse_pj.enviar(t, "123", pdf_data_url())["plantoes"], 1)
		frappe.set_user(self.rh)
		self.assertEqual(nfse_pj.painel(EMPRESA, mes)[0]["situacao"], "NFS-e recebida")
		nfse_pj.baixar(pr.name, EMPRESA, mes)
		self.assertEqual(
			frappe.db.get_value("Plantao Eventual", plantao.name, ["pago", "nfse_numero"]), (1, "123")
		)

	def test_v3_talento_em_varias_unidades(self):
		"""Pedido do RH (26/12/2026): um cadastro por pessoa, que pode atender várias unidades."""
		outra = "_Test Company 1"
		pr = self._ativo(self.professor.name, "PJ Microempresa (ME)")
		vaga = frappe._dict(
			company=outra,
			designation=self.professor.name,
			data=add_days(getdate(today()), 1),
			periodos=json.dumps([["08:00", "10:00"]]),
			modalidades="",
		)
		self.assertNotIn(pr.name, cob.prestadores_da_vaga(vaga))
		# o gerente marca a outra unidade no talento já aprovado (só as unidades mudam)
		bt.salvar_perfil_entrevista(pr.name, {"unidades": [outra, EMPRESA], "cargo": self.recepcao.name})
		pr.reload()
		self.assertEqual(([u.company for u in pr.unidades], pr.designation), ([outra], self.professor.name))
		self.assertIn(pr.name, cob.prestadores_da_vaga(frappe._dict(vaga, turnos=None)))
		self.assertIn(pr.name, [x["name"] for col in bt.funil(outra)["colunas"] for x in col["itens"]])
		# o QR da outra unidade não cria outro cadastro: o código confirma e inclui a unidade
		pr.unidades = []
		pr.save(ignore_permissions=True)
		frappe.set_user("Guest")
		r = bt.cadastrar(bt.token_da_unidade(outra), json.dumps(self.dados(cpf=pr.cpf)))
		self.assertTrue(r["ja_cadastrado"])
		codigo = re.search(r"\b(\d{4})\b", self.mock.enviadas[-1]["text"]).group(1)
		self.assertIn("incluída", bt.confirmar(r["t"], codigo)["mensagem"])
		frappe.set_user("Administrator")
		pr.reload()
		self.assertEqual(
			([u.company for u in pr.unidades], pr.situacao), ([outra], c.APROVADO)
		)  # o funil não recomeça
		self.assertEqual(frappe.db.count("Prestador Eventual", {"cpf": pr.cpf}), 1)
