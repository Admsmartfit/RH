from datetime import date

from hrms_secullum_brasil.engine import escala_impressao as ei
from hrms_secullum_brasil.engine.escala import NEUTRO, REPOUSO, TRABALHO, DiaEscala
from hrms_secullum_brasil.engine.jornada_prevista import Periodo


def t(d, *pares):
	return DiaEscala(d, TRABALHO, tuple(Periodo(a * 60, b * 60) for a, b in pares))


def test_semanas_de_dezembro_de_2026():
	assert ei.semanas_do_mes(2026, 12) == [
		date(2026, 11, 30),
		date(2026, 12, 7),
		date(2026, 12, 14),
		date(2026, 12, 21),
		date(2026, 12, 28),
	]


def test_celulas_escritas_por_extenso():
	assert ei.celula(t(date(2026, 12, 1), (7, 11), (12, 16)), True).linhas == (
		"07:00 às 11:00",
		"12:00 às 16:00",
	)
	assert ei.celula(DiaEscala(date(2026, 12, 6), REPOUSO), True) == ei.Celula(ei.FOLGA_TIPO, ("FOLGA",))
	assert ei.celula(DiaEscala(date(2026, 12, 6), NEUTRO), True).tipo == ei.VAZIO
	assert ei.celula(None, False).tipo == ei.FORA


def test_montar_pagina_por_semana_com_totais_e_feriado():
	ana = ei.Pessoa(
		"Ana", "Recepção", {date(2026, 12, d): t(date(2026, 12, d), (7, 13)) for d in (21, 22, 23, 24, 26)}
	)
	bia = ei.Pessoa("Bia", "Instrutor", {date(2026, 12, 22): t(date(2026, 12, 22), (8, 12), (13, 17))})
	ninguem = ei.Pessoa("Caio", "Recepção", {})
	semanas = ei.montar(2026, 12, [ana, bia, ninguem], {date(2026, 12, 25): "Natal"})
	semana = next(s for s in semanas if s.titulo == "Semana de 21/12 a 27/12")
	assert [x.nome for x in semana.linhas] == ["Bia", "Ana"]  # por cargo e nome; Caio não trabalha: fica fora
	assert semana.linhas[1].horas_semana == "30h"
	assert semana.colunas[4].feriado == "Natal" and semana.colunas[6].domingo
	assert semana.no_dia == (1, 2, 1, 1, 0, 1, 0)
	assert semanas[-1] is semana  # na semana de 28/12 ninguém trabalha: não sai página


def test_semana_que_vira_o_mes_deixa_os_outros_dias_em_branco():
	ana = ei.Pessoa("Ana", "", {date(2026, 12, 29): t(date(2026, 12, 29), (7, 13))})
	(semana,) = ei.montar(2026, 12, [ana])
	assert semana.titulo == "Semana de 28/12 a 31/12"
	assert not semana.colunas[4].no_mes and semana.linhas[0].celulas[4].tipo == ei.FORA
