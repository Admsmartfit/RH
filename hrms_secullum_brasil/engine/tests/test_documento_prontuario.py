"""Documentos do prontuário: conversão do .docx, formatação, validador e parametrização (15/12/2026)."""

import io
import zipfile
from datetime import date
from decimal import Decimal

import pytest

from hrms_secullum_brasil.engine import documento_prontuario as dp
from hrms_secullum_brasil.engine import docx_html

NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _docx(corpo: str, numeracao: str = "") -> bytes:
	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w") as z:
		z.writestr("word/document.xml", f"<w:document {NS}><w:body>{corpo}</w:body></w:document>")
		if numeracao:
			z.writestr("word/numbering.xml", f"<w:numbering {NS}>{numeracao}</w:numbering>")
	return buf.getvalue()


def _p(texto, num=None, nivel=0, negrito=False, jc=None):
	ppr = ""
	if num or jc:
		ppr = "<w:pPr>"
		if jc:
			ppr += f'<w:jc w:val="{jc}"/>'
		if num:
			ppr += f'<w:numPr><w:ilvl w:val="{nivel}"/><w:numId w:val="{num}"/></w:numPr>'
		ppr += "</w:pPr>"
	rpr = "<w:rPr><w:b/></w:rPr>" if negrito else ""
	return f'<w:p>{ppr}<w:r>{rpr}<w:t xml:space="preserve">{texto}</w:t></w:r></w:p>'


NUMERACAO = (
	'<w:abstractNum w:abstractNumId="0">'
	'<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl>'
	'<w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1.%2."/></w:lvl>'
	"</w:abstractNum>"
	'<w:abstractNum w:abstractNumId="1">'
	'<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="lowerLetter"/><w:lvlText w:val="%1)"/></w:lvl>'
	"</w:abstractNum>"
	'<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
	'<w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>'
)


def test_converte_paragrafos_numeracao_e_formatacao():
	corpo = (
		_p("Contrato de Teste", negrito=True, jc="center")
		+ _p("")
		+ _p("")
		+ _p("Primeira", num="1", nivel=0)
		+ _p("Um ponto um", num="1", nivel=1)
		+ _p("letra a", num="2")
		+ _p("letra b", num="2")
		+ _p("Segunda", num="1", nivel=0)
		+ _p("Dois ponto um", num="1", nivel=1)
		+ _p("x &lt; y &amp; z")
	)
	h = docx_html.converter(_docx(corpo, NUMERACAO))
	assert '<p style="text-align:center"><strong>Contrato de Teste</strong></p>' in h
	assert h.count('<p class="vazio"></p>') == 1  # linhas em branco seguidas viram uma
	marcadores = [m.split("</span>")[0] for m in h.split('<span class="marcador">')[1:]]
	assert marcadores == ["1.", "1.1.", "a)", "b)", "2.", "2.1."]
	assert "x &lt; y &amp; z" in h


def test_recusa_arquivo_que_nao_e_docx_e_xml_com_entidade():
	with pytest.raises(docx_html.DocxInvalidoError):
		docx_html.converter(b"isto nao e um zip")
	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w") as z:
		z.writestr("word/document.xml", '<!DOCTYPE x [<!ENTITY a "b">]><x/>')
	with pytest.raises(docx_html.DocxInvalidoError):
		docx_html.converter(buf.getvalue())


def test_formatacao_brasileira():
	assert dp.formatar_cpf("12345678901") == "123.456.789-01"
	assert dp.formatar_cnpj("12345678000199") == "12.345.678/0001-99"
	assert dp.moeda_br(1650) == "1.650,00"
	assert dp.moeda_br("1234567.891") == "1.234.567,89"
	assert dp.data_br(date(2026, 12, 15)) == "15/12/2026"
	assert dp.data_extenso("2026-12-15") == "15 de dezembro de 2026"
	assert dp.data_extenso(date(2027, 3, 1)) == "1º de março de 2027"


@pytest.mark.parametrize(
	("n", "texto"),
	[
		(0, "zero"),
		(1, "um"),
		(16, "dezesseis"),
		(44, "quarenta e quatro"),
		(45, "quarenta e cinco"),
		(100, "cem"),
		(101, "cento e um"),
		(250, "duzentos e cinquenta"),
		(1000, "mil"),
		(1100, "mil e cem"),
		(1650, "mil seiscentos e cinquenta"),
		(2001, "dois mil e um"),
		(1_000_000, "um milhão"),
		(2_500_000, "dois milhões e quinhentos mil"),
	],
)
def test_numero_por_extenso(n, texto):
	assert dp.numero_extenso(n) == texto


def test_valor_por_extenso():
	assert dp.valor_extenso(1650) == "mil seiscentos e cinquenta reais"
	assert dp.valor_extenso("250.00") == "duzentos e cinquenta reais"
	assert dp.valor_extenso(1) == "um real"
	assert dp.valor_extenso("0.5") == "cinquenta centavos"
	assert dp.valor_extenso("12.01") == "doze reais e um centavo"
	assert dp.valor_extenso(1_000_000) == "um milhão de reais"
	assert dp.extenso(45) == "quarenta e cinco"
	assert dp.extenso("17.5") == "dezessete reais e cinquenta centavos"


def test_estado_civil_e_nacionalidade_pelo_genero():
	assert dp.estado_civil("Single", "Female") == "solteira"
	assert dp.estado_civil("Married", "Male") == "casado"
	assert dp.estado_civil("Widowed", None) == "viúvo(a)"
	assert dp.estado_civil("", "Male") == ""
	assert dp.nacionalidade(None, "Male") == "brasileiro"
	assert dp.nacionalidade("Brasileira", "Female") == "brasileira"
	assert dp.nacionalidade("Portuguesa", "Male") == "portuguesa"


def test_fim_da_experiencia_e_prazo():
	assert dp.fim_experiencia(date(2026, 12, 15), 45) == date(2027, 1, 28)
	assert dp.fim_experiencia(date(2026, 12, 15), 1) == date(2026, 12, 15)
	assert dp.erros_do_prazo(45) == []
	assert dp.erros_do_prazo(91) and dp.erros_do_prazo(0) and dp.erros_do_prazo("abc")


def test_validador_aponta_marcador_esquecido_e_variavel_desconhecida():
	ruim = (
		"<p>CPF sob o n. XXXXXXXXX, com sede na [endereço], em __/__/____.</p><p>{{ empresa.nao_existe }}</p>"
	)
	v = dp.validar(ruim)
	assert v.status == dp.INVALIDO
	assert {m["marcador"] for m in v.marcadores} == {"XXXX", "[texto entre colchetes]", "__/__/____"}
	assert v.desconhecidas == ["empresa.nao_existe"]
	assert "XXXXXXXXX" in v.relatorio
	ok = dp.validar(
		"<p>{{ colaborador.nome_completo | upper }}, CPF {{ colaborador.cpf }}</p><p>____________</p>"
	)
	assert ok.status == dp.VALIDO
	assert ok.variaveis == ["colaborador.nome_completo", "colaborador.cpf"]
	assert dp.validar("<p>{{ manual.valor }}</p>", ["valor"]).status == dp.VALIDO
	assert dp.validar("").status == dp.PENDENTE
	assert dp.validar("<p>texto fixo</p>").status == dp.COM_AVISOS
	assert dp.validar("<p>{{ colaborador.cpf </p>").status == dp.INVALIDO


def test_parametrizar_minuta_ficticia():
	minuta = (
		"<p><strong>EMPRESA TESTE LTDA.,</strong> inscrita no CNPJ sob o n. XXXXXXXXX, com sede na [endereço], "
		"neste ato representada por seu sócio administrador, <strong>XXXXXXX</strong>, inscrito(a) no CPF sob o n. "
		"XXXXXXXX, doravante denominado EMPREGADOR(A);</p>"
		"<p><strong>XXXXXXXXX</strong>, brasileiro, estado civil, profissão, inscrito no CPF sob o n. XXXXXXXXX, "
		"com endereço na XXXXXXXXXXX, doravante denominado EMPREGADO(A), e;</p>"
		"<p>exercer a função de RECEPCIONISTA, subordinando-se</p>"
		"<p>unidade situada em [ENDEREÇO DA UNIDADE].</p>"
		"<p>salário mensal de R$ XXXXXX, para a jornada.</p>"
		"<p>iniciando-se em __/__/____ e encerrando-se em __/__/____ , com prazo inicial de XX dias.</p>"
		"<p>na modalidade [cartão/ticket], no valor de R$ XXXXX dia de efetivo trabalho</p>"
		"<p>Cidade/ES, XX de XXXXXX de XXXX.</p>"
		"<p>EMPRESA TESTE LTDA.</p><p>EMPREGADOR(A)</p><p>XXXXXXXXXXXX</p><p>EMPREGADO(A)</p>"
	)
	h, manuais = dp.parametrizar(minuta)
	v = dp.validar(h, manuais)
	assert v.status == dp.VALIDO, v.relatorio
	assert manuais == ["modalidade_auxilio", "valor_auxilio_dia"]
	for var in (
		"empresa.razao_social",
		"empresa.cnpj",
		"empresa.representante_cpf",
		"colaborador.cpf",
		"colaborador.endereco_completo",
		"unidade.endereco_completo",
		"contrato.data_fim_experiencia",
		"documento.data_assinatura_extenso",
	):
		assert var in v.variaveis
	assert "EMPRESA TESTE" not in h


def test_faltantes_aponta_onde_corrigir():
	ctx = {"colaborador": {"cpf": "", "nome_completo": "Ana"}, "empresa": {}}
	f = dp.faltantes(ctx, ["colaborador.cpf", "colaborador.nome_completo", "empresa.representante_cpf"])
	assert [(x["variavel"], x["onde"]) for x in f] == [
		("colaborador.cpf", "Colaborador"),
		("empresa.representante_cpf", "Empresa"),
	]


def test_reconhece_as_minutas_pelo_titulo():
	assert dp.reconhecer("Contrato Individual de Trabalho de Experiência")[1] == "contrato_experiencia"
	assert dp.reconhecer("Contrato Individual de Trabalho")[1] == "contrato_indeterminado"
	assert dp.reconhecer("Anexo I - Acordo Individual de Banco de Horas")[1] == "anexo_i_banco_horas"
	assert dp.reconhecer("Anexo III - Regulamento Interno do Prêmio por Desempenho")[1].endswith(
		"premio_desempenho"
	)
	assert dp.reconhecer("Termo de Autorização de Uso de Imagem e Voz")[1] == "termo_imagem_voz"
	assert dp.reconhecer("Outro documento") is None


def test_codigo_do_modelo_e_por_cargo():
	assert dp.codigo_do_modelo("Recepcionista", "contrato_experiencia") == "recepcao_contrato_experiencia"
	assert dp.codigo_do_modelo("Professor de Musculação", "contrato_experiencia") == (
		"professor_de_musculacao_contrato_experiencia"
	)
	assert dp.slug("") == "geral"


def test_kits_do_cargo():
	modelos = [
		("prof_termo_imagem_voz", "Termo de Ciência / Autorização"),
		("prof_contrato_experiencia", "Contrato de Experiência"),
		("prof_anexo_ii_auxilio_alimentacao", "Anexo Contratual"),
		("prof_anexo_i_banco_horas", "Anexo Contratual"),
	]
	kits = dp.kits_do_cargo("Prof", modelos)
	assert [k["codigo"] for k in kits] == ["kit_admissao_prof_experiencia"]
	itens = kits[0]["itens"]
	assert [i["modelo"] for i in itens] == [
		"prof_contrato_experiencia",
		"prof_anexo_i_banco_horas",
		"prof_anexo_ii_auxilio_alimentacao",
		"prof_termo_imagem_voz",
	]
	assert [i["obrigatorio"] for i in itens] == [1, 1, 0, 1]
	assert dp.kits_do_cargo("Prof", [("x", "Anexo Contratual")]) == []


def test_rotulo_das_variaveis_manuais():
	assert dp.rotulo_manual("valor_auxilio_dia") == ("Valor do auxílio-alimentação por dia", "Moeda")
	assert dp.rotulo_manual("data_entrega") == ("Data entrega", "Data")
	assert dp.rotulo_manual("observacao") == ("Observacao", "Texto")


def test_campos_curtos_do_word_seguem_o_texto_do_rh():
	html = (
		"<p>{{nome_funcionario}}, {{estado_civil}}, CPF {{ <strong>cpf_funcionario</strong> }}, função de"
		" RECEPCIONISTA, 44 horas.</p><p>Salário R$ {{salario}} ({{salario_extenso}}), na modalidade [cartão/ticket],"
		" R$ {{auxilio_alimentacao}} por dia. Vitória/ES, {{data_admissao}}.</p>"
	)
	saida, manuais = dp.parametrizar(html)
	assert "{{ colaborador.nome_completo }}" in saida
	assert "{{ colaborador.cpf }}" in saida
	assert "{{ colaborador.salario_base | moeda_br }}" in saida
	assert "{{ contrato.data_inicio | data_br }}" in saida
	assert "RECEPCIONISTA, 44 horas" in saida  # o texto fixo do RH não é trocado
	assert manuais == ["modalidade_auxilio", "valor_auxilio_dia"]
	assert dp.validar(saida, manuais).status == dp.VALIDO


def test_campo_curto_desconhecido_invalida():
	v = dp.validar("<p>{{nome_funcionario}} e {{campo_inventado}}</p>")
	assert v.status == dp.INVALIDO
	assert "campo_inventado (campo curto)" in v.relatorio
	assert dp.traduzir_atalhos("{{campo_inventado}}") == "{{campo_inventado}}"
	assert set(dp.ATALHOS) and all(
		v.split(" |")[0] in dp.CATALOGO or v.startswith("manual.") for v, _r in dp.ATALHOS.values()
	)


def test_contexto_de_exemplo_preenche_todo_o_catalogo():
	ctx = dp.contexto_exemplo(["valor_auxilio_dia", "modalidade_auxilio"], date(2026, 12, 16))
	assert dp.faltantes(ctx, list(dp.CATALOGO)) == []
	assert ctx["contrato"]["data_fim_experiencia"] == date(2027, 1, 29)
	assert ctx["manual"]["valor_auxilio_dia"] == Decimal("22.00")
	assert ctx["manual"]["modalidade_auxilio"].startswith("[")


def test_marcar_faltas_aponta_o_vazio_sem_mexer_no_original():
	ctx = dp.contexto_exemplo()
	ctx["colaborador"]["rg"] = ""
	marcado = dp.marcar_faltas(ctx, ["colaborador.rg", "colaborador.cpf"])
	assert marcado["colaborador"]["rg"] == "[FALTA: RG]"
	assert isinstance(marcado["colaborador"]["rg"], dp.Falta)
	assert ctx["colaborador"]["rg"] == ""
	assert marcado["colaborador"]["cpf"] == ctx["colaborador"]["cpf"]


def test_dia_mes_e_ano_da_emissao_do_word():
	html = dp.traduzir_atalhos("<p>Vitória, {{dia_hoje}} de {{mes_hoje}} de {{ano_hoje}}.</p>")
	assert "documento.dia_assinatura" in html and "documento.mes_assinatura" in html
	assert not dp.atalhos_desconhecidos("{{dia_hoje}} {{mes_hoje}} {{ano_hoje}}")
	assert dp.partes_da_data(date(2026, 12, 1)) == {
		"dia_assinatura": "1",
		"mes_assinatura": "dezembro",
		"ano_assinatura": "2026",
	}


def test_estado_civil_vazio_nao_barra_e_nao_deixa_virgula():
	ctx = dp.contexto_exemplo()
	ctx["colaborador"]["estado_civil"] = ""
	assert dp.faltantes(ctx, ["colaborador.estado_civil"]) == []
	assert dp.limpar_vazios("brasileiro, , recepcionista") == "brasileiro, recepcionista"
	assert dp.limpar_vazios("brasileiro, recepcionista, .") == "brasileiro, recepcionista."
