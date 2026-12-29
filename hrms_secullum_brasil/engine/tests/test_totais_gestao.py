"""Totais do eSocial para o sistema de gestão (docs/PRD-envio-sistema-gestao.md)."""

from datetime import date
from decimal import Decimal

from hrms_secullum_brasil.engine.totais_gestao import competencia_seguinte, payload, totais
from hrms_secullum_brasil.integrations.esocial.eventos import Evento, Pagamento


def _s1200(cpf, comp="2026-11", recibo="", retif=False, retificado=""):
	return Evento(
		"S-1200",
		f"ID{cpf}{recibo}",
		recibo=recibo,
		cpf=cpf,
		competencia=comp,
		retificacao=retif,
		recibo_retificado=retificado,
	)


def _s1210(cpf, liquido, per_ref="2026-11", comp="2026-12", recibo="", dia=5):
	pg = Pagamento(date(2026, 12, dia), Decimal(liquido), per_ref, "1")
	return Evento("S-1210", f"P{cpf}{recibo}", recibo=recibo, cpf=cpf, competencia=comp, pagamentos=(pg,))


def test_soma_liquido_pelo_mes_de_referencia():
	ev = [
		_s1200("1"),
		_s1200("2"),
		_s1210("1", "1000.10"),
		_s1210("2", "2000.205", dia=6),
		_s1210("3", "999", per_ref="2026-10"),
	]  # pagamento de outubro não entra
	t = totais(ev, "2026-11")
	assert t.trabalhadores == 2
	assert t.liquido == Decimal("3000.31")
	assert t.pagamentos == 2
	assert t.ultimo_pagamento == date(2026, 12, 6)


def test_retificacao_e_exclusao_nao_contam_duas_vezes():
	original = _s1210("1", "1000", recibo="R1")
	retificado = Evento(
		"S-1210",
		"P1b",
		recibo="R2",
		cpf="1",
		competencia="2026-12",
		retificacao=True,
		recibo_retificado="R1",
		pagamentos=(Pagamento(date(2026, 12, 5), Decimal("1100"), "2026-11", "1"),),
	)
	excluido = _s1210("2", "500", recibo="R3")
	s3000 = Evento("S-3000", "X1", excluido_tipo="S-1210", excluido_recibo="R3")
	t = totais([original, retificado, excluido, s3000], "2026-11")
	assert t.liquido == Decimal("1100.00")


def test_payload_so_totais_sem_pessoas():
	t = totais([_s1200("12345678901"), _s1210("12345678901", "10")], "2026-11")
	p = payload("23.620.822/0001-70", t, 20261229223000)
	assert p["cnpj"] == "23620822000170" and p["competencia"] == "2026-11"
	assert "funcionarios" not in p and "12345678901" not in str(p)
	assert competencia_seguinte("2026-12") == "2027-01"
