"""RPA do autônomo (docs/PRD-rpa-autonomos.md, seção 12). Os números da tabela abaixo são só para o teste: os reais
vêm da contabilidade (o administrador cadastra)."""

from datetime import date
from decimal import Decimal as D

import pytest

from hrms_secullum_brasil.engine import rpa as r

FAIXAS = (
	r.FaixaIR(D("2428.80"), D(0), D(0)),
	r.FaixaIR(D("2826.65"), D("7.5"), D("182.16")),
	r.FaixaIR(D("3751.05"), D(15), D("394.16")),
	r.FaixaIR(D("4664.68"), D("22.5"), D("675.49")),
	r.FaixaIR(None, D("27.5"), D("908.73")),
)
T = r.TabelaFiscal(
	pct_inss=D(11),
	teto_inss=D("8157.41"),
	pct_iss=D(5),
	faixas_ir=FAIXAS,
	deducao_dependente=D("189.59"),
	desconto_simplificado=D("607.20"),
	reducao_isento_ate=D(5000),
	reducao_ate=D(7350),
	reducao_constante=D("978.62"),
	reducao_fator=D("0.133145"),
)


def test_quem_gera_rpa_e_quem_precisa_de_nfse():
	assert r.gera_rpa(clt=False, exige_cnpj=False)  # Informal
	assert not r.gera_rpa(clt=False, exige_cnpj=True)  # ME/MEI
	assert not r.gera_rpa(clt=True, exige_cnpj=False)
	assert r.exige_nfse(clt=False, exige_cnpj=True) and not r.exige_nfse(clt=False, exige_cnpj=False)


def test_um_rpa_por_competencia_do_servico():
	assert r.competencia(date(2026, 11, 28)) == "2026-11"
	grupos = r.por_competencia(
		[("P2", date(2026, 12, 2)), ("P1", date(2026, 11, 28)), ("P3", date(2026, 11, 3))]
	)
	assert grupos == {"2026-11": ["P3", "P1"], "2026-12": ["P2"]}


def test_tabela_incompleta_diz_o_que_falta_e_trava_o_calculo():
	assert r.faltas_da_tabela(None) == ["tabela fiscal do autônomo vigente"]
	vazia = r.TabelaFiscal(pct_inss=D(11), pct_iss=D(5))
	faltas = r.faltas_da_tabela(vazia)
	assert "teto do INSS" in faltas and "faixas da tabela do IR" in faltas
	assert r.faltas_da_tabela(T) == []
	sem_ultima = r.TabelaFiscal(**{**T.__dict__, "faixas_ir": FAIXAS[:-1]})
	assert r.faltas_da_tabela(sem_ultima) == ["última faixa do IR (sem limite)"]
	with pytest.raises(ValueError, match="teto do INSS"):
		r.calcular(D(100), r.Contexto(), vazia, isento_iss=False)


def test_bruto_inss_iss_e_liquido_de_um_plantao():
	res = r.calcular(D("62.40"), r.Contexto(), T, isento_iss=False)
	assert (res.inss, res.iss, res.irrf) == (D("6.86"), D("3.12"), D(0))
	assert res.liquido == D("52.42")
	assert res.inss_empresa == D("12.48") and res.custo_total == D("74.88")
	assert res.memoria["inss"]["retido"] == "6.86"


def test_inss_com_outros_vinculos_e_teto():
	assert r.inss_do_rpa(D(400), D(0), D(0), D("8157.41"), T) == D(0)  # teto cheio em outro emprego
	assert r.inss_do_rpa(D(400), D(0), D(0), D(8000), T) == D("17.32")  # só o que falta até o teto
	assert r.inss_do_rpa(D(400), D(0), D(0), D(9000), T) == D(0)


def test_dois_rpas_na_mesma_competencia_nunca_passam_do_teto():
	primeiro = r.inss_do_rpa(D(300), D(0), D(0), D(7900), T)
	assert primeiro == D("28.32")
	assert r.inss_do_rpa(D(300), D(300), primeiro, D(7900), T) == D(0)
	# sem outros vínculos, o segundo desconta só a parte dele
	assert r.inss_do_rpa(D(200), D(100), D(11), D(0), T) == D(22)


def test_iss_sem_inscricao_retem_com_inscricao_nao_e_excecao_do_municipio():
	assert r.iss_do_rpa(D(400), D(5), isento=False) == D(20)
	assert r.iss_do_rpa(D(400), D(5), isento=True) == D(0)
	res = r.calcular(D(400), r.Contexto(), T, isento_iss=False, pct_iss=D(2))
	assert res.iss == D(8) and res.memoria["iss"]["aliquota"] == "2"


@pytest.mark.parametrize(
	"rendimento, inss, dependentes, esperado",
	[
		(D(4800), D(528), 0, D(0)),  # até R$ 5.000: a redução zera
		(D(6000), D(660), 0, D("380.02")),  # faixa da redução parcial
		(D(8000), D(880), 0, D("1049.27")),  # acima de 7.350: sem redução
		(D(8000), D(880), 2, D("945.00")),  # INSS + dependentes vencem o simplificado
		(D(8000), D(0), 0, D("1124.29")),  # sem INSS: vale o desconto simplificado
		(D(1000), D(110), 0, D(0)),
	],
)
def test_ir_do_mes(rendimento, inss, dependentes, esperado):
	assert r.ir_do_mes(rendimento, inss, dependentes, T) == esperado


def test_irrf_regime_de_caixa_desconta_o_retido_no_mes():
	# já pagou 5.000 no mês (IR 0); o RPA de 1.000 leva o mês a 6.000
	irrf = r.irrf_do_rpa(D(1000), D(110), D(5000), D(550), D(0), 0, T)
	assert irrf == r.ir_do_mes(D(6000), D(660), 0, T) == D("380.02")
	assert r.irrf_do_rpa(D(100), D(11), D(6000), D(660), D("380.02"), 0, T) >= 0


def test_ajuste_do_rpa_anterior_e_o_que_sobra():
	res = r.calcular(D(100), r.Contexto(ajuste_anterior=D("-10")), T, isento_iss=True)
	assert res.liquido == D(100) - D(11) - D(10) and res.ajuste_restante == D(0)
	grande = r.calcular(D(100), r.Contexto(ajuste_anterior=D("-500")), T, isento_iss=True)
	assert (
		grande.liquido == D(0)
		and grande.ajuste_anterior == D("-89.00")
		and grande.ajuste_restante == D("-411.00")
	)
	assert r.calcular(D(100), r.Contexto(ajuste_anterior=D(5)), T, isento_iss=True).liquido == D(94)


def test_diferenca_para_o_proximo_rpa():
	assert r.diferenca(D("90.00"), D("100.00")) == D("-10.00")
	assert r.diferenca(D("100"), D("100")) == D(0)


def test_aviso_de_habitualidade():
	assert r.aviso_habitualidade(7, 19) is None
	assert "8 RPAs" in r.aviso_habitualidade(8, 3)
	assert "20 plantões" in r.aviso_habitualidade(1, 20)
	assert "vínculo de emprego" in r.aviso_habitualidade(9, 25)
	assert r.aviso_habitualidade(100, 100, 0, 0) is None


def test_lembrete_da_confirmacao_e_tabela_do_ano_seguinte():
	pago = date(2026, 11, 10)
	assert not r.precisa_lembrete(pago, False, False, date(2026, 11, 12))
	assert r.precisa_lembrete(pago, False, False, date(2026, 11, 13))
	assert not r.precisa_lembrete(pago, True, False, date(2026, 11, 20))
	assert not r.precisa_lembrete(pago, False, True, date(2026, 11, 20))
	assert not r.precisa_lembrete(None, False, False, date(2026, 11, 20))
	assert r.ano_sem_tabela(date(2026, 11, 30), [date(2026, 1, 1)]) is None
	assert r.ano_sem_tabela(date(2026, 12, 1), [date(2026, 1, 1)]) == 2027
	assert r.ano_sem_tabela(date(2026, 12, 1), [date(2026, 1, 1), date(2027, 1, 1)]) is None


def test_exportacao_uma_linha_por_cpf_e_iss_por_municipio():
	base = {
		"cpf": "12345678901",
		"nome": "Ana",
		"data_nascimento": "1990-05-02",
		"cbo": "224120",
		"competencia": "2026-11",
		"municipio_iss": "Vila Velha",
		"outros_remuneracao": D(0),
		"dependentes": 1,
	}
	rpas = [
		{
			**base,
			"numero": 1,
			"data_pagamento": "2026-11-10",
			"bruto": D(100),
			"inss": D(11),
			"iss": D(5),
			"irrf": D(0),
			"valor_pago": D(84),
			"inss_empresa": D(20),
		},
		{
			**base,
			"numero": 3,
			"data_pagamento": "2026-11-20",
			"bruto": D(200),
			"inss": D(22),
			"iss": D(10),
			"irrf": D(0),
			"valor_pago": D(168),
			"inss_empresa": D(40),
			"ajuste_anterior": D(-2),
		},
		{
			**base,
			"cpf": "98765432100",
			"nome": "Bruno",
			"cbo": "",
			"numero": 2,
			"data_pagamento": "2026-11-12",
			"bruto": D(50),
			"inss": D("5.50"),
			"iss": D(0),
			"irrf": D(0),
			"valor_pago": D("44.50"),
			"inss_empresa": D(10),
		},
	]
	linhas = r.linhas_por_cpf(rpas)
	assert [x["nome"] for x in linhas] == ["Ana", "Bruno"]
	ana = linhas[0]
	assert (ana["bruto"], ana["inss"], ana["iss"], ana["liquido"], ana["rpas"]) == (
		D(300),
		D(33),
		D(15),
		D(252),
		"1, 3",
	)
	assert ana["datas_pagamento"] == ["2026-11-10", "2026-11-20"] and ana["categoria"] == "701"
	assert ana["ajustes"] == D(-2) and ana["falta"] == ""
	assert linhas[1]["falta"] == "CBO"
	iss = r.iss_por_municipio(rpas)
	assert iss == [{"municipio": "Vila Velha", "base": D(300), "iss": D(15), "rpas": 2}]
	assert r.celula_csv("bruto", D("1234.5")) == "1234,50"
	assert r.celula_csv("data_nascimento", "1990-05-02") == "02/05/1990"
	assert r.celula_csv("datas_pagamento", ["2026-11-10", date(2026, 11, 20)]) == "10/11/2026 20/11/2026"
	assert r.celula_csv("cpf", "123.456.789-01") == "12345678901"
	assert r.celula_csv("nome", None) == "" and r.data_br(None) == ""
	assert len(r.COLUNAS_CPF) == len({c for c, _n in r.COLUNAS_CPF})


def test_tabela_sem_faixa_para_a_base():
	assert r.imposto_da_tabela(D(10000), FAIXAS[:-1]) == 0
	assert r.imposto_da_tabela(D(-1), FAIXAS) == 0
