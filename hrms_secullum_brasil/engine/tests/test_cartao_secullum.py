"""Cartão ponto no formato do Secullum (docs/PRD-simulador-funcionario.md)."""

from datetime import date

from hrms_secullum_brasil.engine import cartao_secullum as cs


def _oc(**kw):
	base = dict(
		tem_batida=False,
		previsto=480,
		falta=0,
		feriado=False,
		repouso=False,
		atestado=False,
		afastado=False,
		nao_remunerado=False,
		antes_admissao=False,
		depois_demissao=False,
	)
	base.update(kw)
	return cs.ocorrencia_do_dia(**base)


def test_hhmm_no_formato_do_secullum():
	assert cs.hhmm(0) == "00:00"
	assert cs.hhmm(480) == "08:00"
	assert cs.hhmm(2640) == "44:00"
	assert cs.hhmm(-90) == "-01:30"
	assert cs.rotulo_percentual(50) == "Ex50%"
	assert cs.rotulo_percentual(100.0) == "Ex100%"
	assert cs.rotulo_percentual(62.5) == "Ex62.5%"


def test_ocorrencia_no_lugar_das_batidas():
	assert _oc(tem_batida=True, falta=480) is None
	assert _oc(falta=480) == cs.FALTA
	assert _oc(falta=480, atestado=True) == cs.ATESTADO
	assert _oc(afastado=True) == cs.AFASTADO
	assert _oc(nao_remunerado=True) == cs.NAO_REMUNERADO
	assert _oc(feriado=True, previsto=0) == cs.FERIADO
	assert _oc(previsto=0, repouso=True) == cs.DSR
	assert _oc(previsto=0) == cs.FOLGA
	assert _oc(antes_admissao=True, falta=480) == cs.ANTES_ADMISSAO
	assert _oc(depois_demissao=True) == cs.DEMITIDO
	assert _oc() is None  # dia previsto sem falta (ex.: apuração pendente)


def test_montar_linhas_totais_e_banco():
	dias = [
		cs.DiaCartao(date(2026, 11, 16), ("08:00", "12:00", "13:00", "17:00"), 480, 480),
		cs.DiaCartao(
			date(2026, 11, 17),
			("08:25", "12:00", "13:00", "22:40"),
			480,
			455,
			atraso=25,
			noturno=40,
			he_pagas={50.0: 120, 100.0: 0},
			banco_credito=200,
		),
		cs.DiaCartao(date(2026, 11, 20), (), 480, 0, falta=480, ocorrencia=cs.FALTA, banco_debito=60),
		cs.DiaCartao(date(2026, 11, 22), ("09:00", "13:00"), 0, 0, he_pagas={100.0: 240}, tratado=True),
	]
	c = cs.montar(dias, saldo_anterior=30)
	assert c["cabecalho_marcacoes"][:2] == ["Entrada 1", "Saída 1"]
	assert len(c["cabecalho_marcacoes"]) == 6  # no mínimo três pares
	assert c["cabecalho_extras"] == ["Ex50%", "Ex100%"]
	l1, l2, l3, l4 = c["linhas"]
	assert l1["dia"] == "16/11 Seg" and l1["marcacoes"][:4] == ["08:00", "12:00", "13:00", "17:00"]
	assert l1["marcacoes"][4:] == ["", ""] and l1["b_saldo"] == ""
	assert l2["atraso"] == "00:25" and l2["noturno"] == "00:40" and l2["extras"] == ["02:00", ""]
	assert l2["b_credito"] == "03:20" and l2["b_saldo"] == "03:50"
	assert l3["marcacoes"][0] == cs.FALTA and l3["faltas"] == "08:00" and l3["b_saldo"] == "02:50"
	assert l4["dia"] == "22/11 Dom" and l4["tratado"] and l4["extras"] == ["", "04:00"]
	assert c["totais"]["extras"] == ["02:00", "04:00"]
	assert c["totais"]["faltas"] == "08:00" and c["totais"]["previsto"] == "24:00"
	assert c["banco"] == {"anterior": "00:30", "atual": "02:50"}
	assert c["dias_falta"] == 1


def test_mais_de_tres_pares_abre_colunas():
	dia = cs.DiaCartao(date(2026, 11, 16), tuple(f"{h:02d}:00" for h in range(8, 16)), 480, 480)
	c = cs.montar([dia])
	assert len(c["cabecalho_marcacoes"]) == 8
	assert c["linhas"][0]["marcacoes"][-1] == "15:00"
	assert cs.montar([])["linhas"] == []
