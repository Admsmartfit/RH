from datetime import date
from decimal import Decimal

import pytest

from hrms_secullum_brasil.engine import consignados as cg
from hrms_secullum_brasil.integrations.dataprev.mock import contrato_exemplo

COMP = "2026-12"


def _linha(cpf, contrato, valor, empresa="A", nome="ANA", **kw):
	c = cg.ler_contrato(contrato_exemplo(cpf, contrato, valor, nome=nome), COMP)
	return cg.Linha(c, empresa, kw.pop("employee", "EMP-1"), nome, **kw)


def test_le_o_retorno_da_api_do_manual():
	c = cg.ler_contrato(
		contrato_exemplo(
			"123456789", "88492019283", "350.5", banco=("1", "BANCO DO BRASIL"), matricula="000142"
		),
		COMP,
	)
	assert c.cpf == "00123456789"  # zeros à esquerda
	assert (c.codigo_banco, c.banco) == ("001", "001 - BANCO DO BRASIL")
	assert c.valor_parcela == Decimal("350.50")
	assert c.matricula == "000142"
	assert c.inicio_desconto == "2026-10"
	assert (c.numero_parcela, c.total_parcelas, c.parcela) == (3, 24, "03/24")  # out, nov, dez


def test_parcela_da_competencia():
	assert cg.parcela_da_competencia("2026-12", "2026-12", 12) == 1
	assert cg.parcela_da_competencia("2026-12", "2027-01", 12) == 0  # ainda não começou
	assert cg.parcela_da_competencia("2028-12", "2026-12", 12) == 12  # nunca passa do total
	assert cg.parcela_da_competencia("2026-12", "", 12) == 0


def test_competencias():
	assert (
		cg.competencia_iso("202612")
		== cg.competencia_iso("12/2026")
		== cg.competencia_iso(date(2026, 12, 5))
		== COMP
	)
	assert cg.competencia_api(COMP) == "202612" and cg.competencia_br(COMP) == "12/2026"
	assert cg.mes_anterior("2027-01") == "2026-12"
	assert cg.competencia_sugerida(date(2026, 12, 23)) == COMP
	assert cg.competencia_sugerida(date(2026, 12, 10)) == "2026-11"
	assert cg.antes_da_liberacao(COMP, date(2026, 12, 20)) and not cg.antes_da_liberacao(
		COMP, date(2026, 12, 21)
	)
	assert cg.limites("2026-02") == (date(2026, 2, 1), date(2026, 2, 28))
	with pytest.raises(ValueError):
		cg.competencia_iso("2026-13")


def test_lista_sem_repetir_contrato_e_linha_invalida():
	d = contrato_exemplo("11122233344", "C1", "10")
	assert len(cg.ler_lista([d, d, contrato_exemplo("11122233344", "C2", "5")], COMP)) == 2
	assert len(cg.ler_lista({"dados": [d]}, COMP)) == 1
	with pytest.raises(ValueError):
		cg.ler_contrato({"cpf": "", "contrato": "x"}, COMP)


def test_arquivo_csv_do_portal_com_virgula_decimal():
	csv = (
		"CPF;Nome do Trabalhador;Matrícula;Código IF;Instituição Financeira;Contrato;Total de Parcelas;"
		"Competência Início Desconto;Valor da Parcela\n"
		"111.222.333-44;FULANO;77;237;BRADESCO;X9;36;07/2026;1.480,00\n"
	).encode("utf-8-sig")
	(c,) = cg.ler_arquivo(csv, "consignados.csv", COMP)
	assert (c.cpf, c.codigo_banco, c.valor_parcela, c.parcela) == (
		"11122233344",
		"237",
		Decimal("1480.00"),
		"06/36",
	)


def test_arquivo_json_e_invalidos():
	assert len(cg.ler_arquivo(b'[{"cpf":"1","contrato":"c","valorParcela":1}]', "a.json", COMP)) == 1
	with pytest.raises(ValueError):
		cg.ler_arquivo(b"[{", "a.json", COMP)
	with pytest.raises(ValueError):
		cg.ler_arquivo(b"CPF;Contrato\n", "a.csv", COMP)


def test_situacoes_do_colaborador():
	assert cg.situacoes_do_colaborador(COMP, None) == (cg.SEM_CADASTRO,)
	s = cg.situacoes_do_colaborador(
		COMP,
		"E1",
		desligado_em=date(2026, 12, 18),
		afastamentos=(
			("ferias", date(2026, 11, 25), date(2026, 12, 14)),
			("afastamento", date(2027, 1, 2), date(2027, 1, 5)),
		),
	)
	assert s == ("Desligado em 18/12/2026", "Férias de 01/12 a 14/12")
	assert cg.situacoes_do_colaborador(COMP, "E1", desligado_em=date(2027, 1, 3)) == ()


def test_comparar_com_mes_anterior():
	atuais = [_linha("1", "A", "100"), _linha("1", "B", "50"), _linha("2", "C", "70")]
	marcadas = cg.comparar(
		atuais,
		{
			("00000000001", "A"): Decimal("100"),
			("00000000001", "B"): Decimal("40"),
			("00000000009", "Z"): Decimal("1"),
		},
	)
	assert [x.mudanca for x in marcadas] == ["", cg.VALOR_MUDOU, cg.NOVO]
	assert marcadas[1].valor_anterior == Decimal("40.00")
	assert cg.comparar(atuais, {}) == atuais  # sem mês anterior consultado, nada é "novo"
	(e,) = cg.encerrados(
		atuais, {("00000000009", "Z"): (Decimal("1"), "ZE", "A"), ("00000000001", "A"): (1, "", "")}
	)
	assert (e.contrato, e.nome, e.valor_anterior) == ("Z", "ZE", Decimal("1.00"))


def test_agrupa_por_empresa_sem_somar_contratos():
	linhas = [
		_linha("1", "A", "100", "B", "CARLOS"),
		_linha("1", "B", "50.5", "B", "CARLOS"),
		_linha("2", "C", "70", "A"),
	]
	grupos = cg.agrupar(linhas)
	assert [g.empresa for g in grupos] == ["A", "B"]
	assert (
		len(grupos[1].linhas) == 2 and grupos[1].total == Decimal("150.50") and grupos[1].colaboradores == 1
	)
	assert cg.contratos_por_cpf(linhas)["00000000001"] == (2, Decimal("150.50"))
	r = cg.resumo(linhas)
	assert (r["total"], r["colaboradores"], r["contratos"], r["empresas"], r["com_mais_de_um"]) == (
		Decimal("220.50"),
		2,
		3,
		2,
		1,
	)


def test_csv_para_o_excel():
	saida = cg.csv_contabilidade(
		[_linha("1", "A", "1234.5", observacao="Desligado dia 18/12")], {"A": "12345678000190"}
	)
	texto = saida.decode("utf-8")
	assert texto.startswith("\ufeffEmpresa;CNPJ;Colaborador;CPF")
	assert (
		"12.345.678/0001-90;ANA;000.000.000-01" in texto
		and ";1234,50;" in texto
		and "Desligado dia 18/12" in texto
	)


def test_formatos():
	assert cg.brl(Decimal("14850.4")) == "R$ 14.850,40"
	assert cg.formatar_cnpj("1") == "1" and cg.raiz_cnpj("12.345.678/0001-90") == "12345678"
	assert cg.dinheiro(None) == Decimal("0.00")
	with pytest.raises(ValueError):
		cg.dinheiro("abc")
	assert all(len(k) == 2 for k in cg.MENSAGENS)
