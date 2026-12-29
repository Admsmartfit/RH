"""Modelos, kits e emissão dos documentos do prontuário (docs/PRD-documentos-prontuario.md). Minutas fictícias."""

import io
import json
import zipfile
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import frappe
from erpnext.setup.doctype.employee.test_employee import make_employee
from frappe.tests.utils import FrappeTestCase

from hrms_secullum_brasil.apuracao import catalogo_variaveis_documento as cat
from hrms_secullum_brasil.apuracao import documentos_prontuario as dp_
from hrms_secullum_brasil.apuracao.test_apuracao import hash_curto
from hrms_secullum_brasil.engine import documento_prontuario as dp
from hrms_secullum_brasil.engine import docx_html
from hrms_secullum_brasil.ingestion.test_sync_colaboradores import gerar_cpf

EMPRESA = "_Test Company"
NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _docx(*paragrafos: str) -> bytes:
	corpo = "".join(f'<w:p><w:r><w:t xml:space="preserve">{p}</w:t></w:r></w:p>' for p in paragrafos)
	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w") as z:
		z.writestr("word/document.xml", f"<w:document {NS}><w:body>{corpo}</w:body></w:document>")
	return buf.getvalue()


CONTRATO = _docx(
	"Contrato Individual de Trabalho de Experiência",
	"EMPRESA FICTICIA LTDA., inscrita no CNPJ sob o n. XXXXXXXXX, com sede na [endereço], neste ato representada "
	"por seu sócio administrador, XXXXXXX, inscrito(a) no CPF sob o n. XXXXXXXX, doravante denominado EMPREGADOR(A);",
	"XXXXXXXXX, brasileiro, estado civil, profissão, inscrito no CPF sob o n. XXXXXXXXX, com endereço na XXXXXXXXXXX, "
	"doravante denominado EMPREGADO(A), e;",
	"O local de prestação de serviços será a unidade situada em [ENDEREÇO DA UNIDADE].",
	"Pelos serviços prestados, o(a) EMPREGADO(A) perceberá salário mensal de R$ XXXXXX, para a jornada contratada.",
	"O presente contrato é firmado a título de experiência, iniciando-se em __/__/____ e encerrando-se em "
	"__/__/____ , com prazo inicial de XX dias.",
	"Cidade/ES, XX de XXXXXX de XXXX.",
	"EMPRESA FICTICIA LTDA.",
	"EMPREGADOR(A)",
	"XXXXXXXXXXXX",
	"EMPREGADO(A)",
)
ANEXO = _docx(
	"Anexo I - Acordo Individual de Banco de Horas",
	"EMPREGADOR(A) e EMPREGADO(A), já qualificados no Contrato Individual de Trabalho, ajustam as regras abaixo.",
	"Cidade/ES, XX de XXXXXX de XXXX.",
	"XXXXXXXXXXXX",
	"EMPREGADO(A)",
)


def _cargo() -> str:
	if not frappe.db.exists("Designation", "Recepcionista Teste"):
		frappe.get_doc({"doctype": "Designation", "designation_name": "Recepcionista Teste"}).insert()
	return "Recepcionista Teste"


class TestDocumentosProntuario(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.set_value(
			"Company",
			EMPRESA,
			{
				"representante_nome": "Socio Ficticio",
				"representante_cpf": "11122233396",
				"endereco_sede": "Rua Ficticia, 1, Centro",
				"cidade_uf": "Vitória/ES",
				"tax_id": "12345678000195",
			},
		)
		frappe.clear_cache(doctype="Company")
		with patch.object(frappe, "enqueue"):
			self.employee = make_employee(
				f"prontuario-{hash_curto()}@example.com",
				company=EMPRESA,
				cpf=gerar_cpf(),
				date_of_joining="2026-12-15",
				gender="Female",
			)
		frappe.db.set_value(
			"Employee",
			self.employee,
			{"marital_status": "Single", "current_address": "Rua Teste, 10\nBairro", "designation": _cargo()},
		)
		self.contrato = self.importar("contrato.docx", CONTRATO)
		self.anexo = self.importar("anexo.docx", ANEXO)

	def importar(self, nome, conteudo):
		return dp_._gravar_importado(nome, conteudo, docx_html.converter(conteudo), None, _cargo())["name"]

	def test_importacao_converte_os_marcadores_e_ativa(self):
		m = frappe.get_doc(dp_.MODELO, self.contrato)
		self.assertEqual(m.codigo, "recepcao_contrato_experiencia")
		self.assertEqual((m.status_validacao, m.ativo), (dp.VALIDO, 1))
		self.assertIn("{{ empresa.representante_cpf }}", m.conteudo_html)
		self.assertTrue(frappe.db.get_value("File", {"file_url": m.arquivo_docx}, "is_private"))

	def test_kit_do_cargo_nasce_com_o_contrato_e_os_anexos(self):
		self.assertEqual(dp_._cargos_do_modelo(self.contrato), [_cargo()])
		dp_.garantir_kits_do_cargo(_cargo())
		kit = frappe.get_doc(dp_.KIT, "kit_admissao_recepcao_experiencia")
		self.assertEqual(kit.cargo_padrao, _cargo())
		self.assertEqual([i.modelo for i in kit.itens], [self.contrato, self.anexo])
		self.assertEqual(dp_.garantir_kits_do_cargo(_cargo()), [])  # nada novo: não mexe

	def test_auxilio_vem_da_regra_de_beneficio_do_cargo(self):
		frappe.get_doc(
			{
				"doctype": "Regra de Beneficio",
				"company": EMPRESA,
				"tipo": "VR",
				"descricao": "VR teste prontuario",
				"vigencia_inicio": "2026-01-01",
				"modo": "Proporcional",
				"valor_dia": 22,
				"forma_entrega": "Ticket",
				"cargos": [{"designation": _cargo()}],
			}
		).insert()
		ctx = cat.contexto(self.employee, {}, frappe.get_doc(dp_.MODELO, self.anexo))
		self.assertEqual(ctx["manual"]["valor_auxilio_dia"], Decimal("22"))
		self.assertEqual(ctx["manual"]["modalidade_auxilio"], "ticket")
		ctx = cat.contexto(self.employee, {"manual": {"valor_auxilio_dia": 30}})
		self.assertEqual(ctx["manual"]["valor_auxilio_dia"], 30)  # o que o RH digita na emissão vence

	def test_salario_sem_atribuicao_vem_do_cargo_mensalista(self):
		frappe.db.set_value(
			"Designation", _cargo(), {"tipo_remuneracao": "Mensalista", "valor_cargo": 1776.5}
		)
		ctx = cat.contexto(self.employee, {})
		self.assertEqual(ctx["colaborador"]["salario_base"], Decimal("1776.5"))
		frappe.db.set_value("Designation", _cargo(), "tipo_remuneracao", "Horista")
		self.assertFalse(cat.contexto(self.employee, {})["colaborador"]["salario_base"])

	def test_modelo_antigo_com_campo_do_word_e_preenchido(self):
		# gravado antes da tradução: o texto ainda tem {{nome_funcionario}}
		frappe.db.set_value(
			dp_.MODELO, self.anexo, "conteudo_html", "<p>{{nome_funcionario}} - {{cpf_funcionario}}</p>"
		)
		m = frappe.get_doc(dp_.MODELO, self.anexo)
		html = dp_.ver_documento(self.employee, self.anexo)["html"]
		nome = frappe.db.get_value("Employee", self.employee, "employee_name")
		self.assertIn(nome, html)
		self.assertIn("colaborador.cpf", dp_._usadas(m))

	def test_pdf_de_teste_nao_grava_e_aponta_o_que_falta(self):
		antes = frappe.db.count(dp_.DOCUMENTO)
		texto = "<p>{{nome_funcionario}}, {{estado_civil}}, R$ {{salario}}, {{ manual.valor_auxilio_dia | moeda_br }}</p>"
		with patch.object(dp_, "_pdf", side_effect=lambda titulo, corpo: corpo.encode()) as pdf:
			dp_.pdf_teste(texto, "Contrato")
			self.assertIn("Maria Exemplo da Silva", pdf.call_args.args[1])
			self.assertIn("PDF DE TESTE", pdf.call_args.args[1])
			frappe.db.set_value("Employee", self.employee, "marital_status", "")
			dp_.pdf_teste(texto, "Contrato", employee=self.employee)
			corpo = pdf.call_args.args[1]
		# RH, 29/12/2026: o estado civil é opcional (sai vazio, sem a vírgula sobrando)
		self.assertNotIn("[FALTA: Estado civil]", corpo)
		self.assertNotIn(", ,", corpo)
		self.assertIn(frappe.db.get_value("Employee", self.employee, "employee_name"), corpo)
		self.assertEqual(frappe.db.count(dp_.DOCUMENTO), antes)
		with self.assertRaises(frappe.ValidationError):
			dp_.pdf_teste("<p>{{ colaborador.cpf </p>{% if %}", "Ruim")

	def test_validador_recusa_ativar_com_marcador_esquecido(self):
		m = frappe.get_doc(dp_.MODELO, self.anexo)
		m.conteudo_html += "<p>CPF sob o n. XXXXXXXXX e [endereço]</p>"
		with self.assertRaises(frappe.ValidationError):
			m.save()
		texto = m.conteudo_html
		m = frappe.get_doc(dp_.MODELO, self.anexo)  # a gravação recusada deixou a cópia em memória adiantada
		m.conteudo_html = texto
		m.ativo = 0
		m.save()
		self.assertEqual(m.status_validacao, dp.INVALIDO)
		self.assertIn("XXXXXXXXX", m.relatorio_lint)

	def test_emissao_do_kit_com_experiencia_de_45_dias(self):
		kit = frappe.get_doc(
			{
				"doctype": dp_.KIT,
				"codigo": f"kit_{hash_curto()}",
				"titulo": "Kit teste",
				"itens": [{"modelo": self.contrato}, {"modelo": self.anexo}],
			}
		).insert()
		parametros = {"prazo_experiencia_dias": 45, "salario": 1650, "data_assinatura": "2026-12-15"}
		previa = dp_.previa(self.employee, kit=kit.name, parametros=parametros)
		self.assertEqual(previa["faltantes"], [])
		self.assertEqual(previa["contrato"]["fim"], "2027-01-28")
		r = dp_.emitir(self.employee, kit=kit.name, parametros=json.dumps(parametros))
		docs = [frappe.get_doc(dp_.DOCUMENTO, n) for n in r["documentos"]]
		self.assertEqual(len(docs), 2)
		self.assertEqual({d.lote_kit_id for d in docs}, {r["lote"]})
		contrato = docs[0]
		self.assertEqual(contrato.data_fim_vigencia, date(2027, 1, 28))
		self.assertEqual(len(contrato.hash_sha256), 64)
		dados = json.loads(contrato.payload_snapshot)
		self.assertEqual(dados["colaborador"]["salario_extenso"], "mil seiscentos e cinquenta reais")
		self.assertEqual(dados["colaborador"]["estado_civil"], "solteira")
		arquivo = frappe.get_doc("File", {"file_url": contrato.arquivo_pdf})
		self.assertTrue(arquivo.is_private)
		self.assertTrue(arquivo.get_content().startswith(b"%PDF"))
		html = dp_.ver_documento(self.employee, self.contrato, parametros)["html"]
		self.assertEqual(dp.marcadores_esquecidos(html), [])
		self.assertIn("28/01/2027", html)
		# imutável: só cancela, com motivo
		contrato.titulo_documento = "outro"
		with self.assertRaises(frappe.ValidationError):
			contrato.save()
		with self.assertRaises(frappe.ValidationError):
			dp_.cancelar(contrato.name, "")
		self.assertEqual(dp_.cancelar(contrato.name, "Erro de digitação")["status"], "Cancelado")

	def test_bloqueia_emissao_com_dado_faltando(self):
		frappe.db.set_value("Company", EMPRESA, "representante_cpf", "")
		frappe.clear_cache(doctype="Company")
		antes = frappe.db.count(dp_.DOCUMENTO)
		with self.assertRaises(frappe.ValidationError) as erro:
			dp_.emitir(
				self.employee,
				modelos=json.dumps([self.contrato]),
				parametros={"prazo_experiencia_dias": 45, "salario": 1650},
			)
		self.assertIn("CPF do sócio administrador", str(erro.exception))
		self.assertEqual(frappe.db.count(dp_.DOCUMENTO), antes)
		with self.assertRaises(frappe.ValidationError):
			dp_.emitir(
				self.employee,
				modelos=[self.contrato],
				parametros={"prazo_experiencia_dias": 91, "salario": 1},
			)

	def test_so_rh_e_administrador(self):
		usuario = f"gestor-doc-{hash_curto()}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": usuario, "first_name": "Gestor", "roles": [{"role": "Gestor Ponto"}]}
		).insert(ignore_permissions=True)
		frappe.set_user(usuario)
		chamadas = (
			dp_.catalogo,
			dp_.modelos,
			lambda: dp_.modelo(self.contrato),
			lambda: dp_.previa(self.employee),
			lambda: dp_.emitir(self.employee, modelos=[self.contrato]),
			lambda: dp_.documentos(self.employee),
			lambda: dp_.cancelar("x", "y"),
			lambda: dp_.excluir_modelo(self.contrato),
		)
		for chamada in chamadas:
			with self.assertRaises(frappe.PermissionError):
				chamada()
		self.assertFalse(frappe.has_permission(dp_.MODELO, "read"))
		self.assertFalse(frappe.has_permission(dp_.DOCUMENTO, "read"))
		frappe.set_user("Administrator")
		self.assertTrue(dp_.modelos()["modelos"])
