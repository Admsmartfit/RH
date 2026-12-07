"""Horas sem ninguém na escala do dia (engine/escala_cobertura.py)."""

from hrms_secullum_brasil.engine import escala_cobertura as c
from hrms_secullum_brasil.engine.turno_padrao import DIA_UTIL, DOMINGO, FERIADO, SABADO


def h(x):
	return x * 60


def test_funcionamento_padrao_por_tipo_de_dia():
	assert c.funcionamento(DIA_UTIL, 0) == (300, 1380)
	assert c.funcionamento(SABADO, 5) == (480, 1020)
	assert c.funcionamento(FERIADO, 0) == (480, 1020)  # feriado segue o sábado
	assert c.funcionamento(DOMINGO, 6) == (480, 840)
	assert c.funcionamento(DIA_UTIL, 2, {"0": [360, 600]}) == (360, 600)


def test_dia_coberto():
	r = c.cobertura_do_dia([("Ana", [(h(5), h(14))]), ("Bia", [(h(14), h(23))])], h(5), h(23))
	assert r.situacao == c.OK and r.pessoas == 2
	assert c.como_dict(r)["resumo"] == "coberto"


def test_horas_sem_ninguem_em_faixas():
	r = c.cobertura_do_dia([("Ana", [(h(7), h(11))]), ("Bia", [(h(13), h(17))])], h(5), h(23))
	assert r.situacao == c.SEM_NINGUEM
	d = c.como_dict(r)
	assert [(f["de"], f["ate"]) for f in d["sem_ninguem"]] == [
		("05:00", "07:00"),
		("11:00", "13:00"),
		("17:00", "23:00"),
	]
	assert d["minutos_sem_ninguem"] == 600
	assert d["resumo"] == "10h sem ninguém"


def test_pausa_nao_e_furo():
	r = c.cobertura_do_dia([("Ana", [(h(8), 660), (675, h(14))])], h(8), h(14))
	assert r.situacao == c.SO_PAUSA
	d = c.como_dict(r)
	assert d["so_pausa"] == [{"de": "11:00", "ate": "11:15", "duracao": "15 min", "pausa_de": ["Ana"]}]
	assert d["resumo"] == "só pausa"


def test_pausa_coberta_por_outro_nao_aparece():
	r = c.cobertura_do_dia([("Ana", [(h(8), 660), (675, h(14))]), ("Bia", [(h(8), h(14))])], h(8), h(14))
	assert r.situacao == c.OK


def test_ninguem_escalado_e_fora_do_funcionamento():
	r = c.cobertura_do_dia([("Ana", []), ("Bia", [(h(3), h(4))])], h(8), h(10))
	assert r.pessoas == 1
	assert c.como_dict(r)["sem_ninguem"] == [{"de": "08:00", "ate": "10:00", "duracao": "2h"}]


def test_periodo_que_passa_da_meia_noite_e_duracao_quebrada():
	r = c.cobertura_do_dia([("Ana", [(h(22), h(2))])], h(21), 1440)
	assert c.como_dict(r)["sem_ninguem"] == [{"de": "21:00", "ate": "22:00", "duracao": "1h"}]
	r = c.cobertura_do_dia([("Ana", [(h(8), 570)])], h(8), h(10))
	assert c.resumo(r) == "30 min sem ninguém"
	r = c.cobertura_do_dia([], h(8), 570)
	assert c.resumo(r) == "1h30 sem ninguém"


def test_horario_da_empresa_escola():
	"""07/12/2026: escola 07h-19h de segunda a sexta, fechada no fim de semana e no feriado."""
	t = c.tabela_da_empresa(
		{
			"funcionamento_semana": "07:00-19:00",
			"funcionamento_sabado": "Fechado",
			"funcionamento_domingo": "fechado",
			"funcionamento_feriado": "Fechado",
		}
	)
	assert c.funcionamento("", 0, t) == (420, 1140)
	assert c.funcionamento(SABADO, 5, t) == (0, 0)
	assert c.funcionamento(FERIADO, 2, t) == (0, 0)
	assert c.cobertura_do_dia([], *c.funcionamento(DOMINGO, 6, t)).sem_ninguem == ()


def test_horario_vazio_segue_o_padrao_e_feriado_segue_o_sabado():
	t = c.tabela_da_empresa({"funcionamento_sabado": "09:00-13:00"})
	assert c.funcionamento("", 0, t) == (300, 1380)
	assert c.funcionamento(FERIADO, 2, t) == (540, 780)


def test_formato_do_horario():
	assert c.ler_faixa("7h - 19h") == (420, 1140)
	assert c.ler_faixa("07:00 às 19:00") == (420, 1140)
	assert c.ler_faixa("18:00-24:00") == (1080, 1440)
	assert c.ler_faixa("") is None
	for ruim in ("19:00-07:00", "abc", "07:00", "25:00-26:00"):
		assert c.erros_da_empresa({"funcionamento_semana": ruim})
	assert c.erros_da_empresa({"funcionamento_semana": "07:00-19:00"}) == []
