"""docs/PRD-folga-casada-5x2.md, seção 7.1 (nomes fictícios)."""

from datetime import date, datetime, timedelta

import pytest

from hrms_secullum_brasil.engine import escala_cobertura as cob
from hrms_secullum_brasil.engine import escala_validacao as ev
from hrms_secullum_brasil.engine import folga_casada as fc
from hrms_secullum_brasil.engine import regime_jornada as rj
from hrms_secullum_brasil.engine.escala import NEUTRO, REPOUSO, TRABALHO, DiaEscala
from hrms_secullum_brasil.engine.jornada_prevista import Periodo

SEGUNDA = date(2026, 12, 14)
TERCA = SEGUNDA + timedelta(days=1)
SABADO = SEGUNDA + timedelta(days=5)
REGIME_5X2 = rj.RegimeJornada(
	"5x2 (42h)", date(2026, 12, 1), 42 * 60, 210, folgas_semana=2, repousos_remunerados=2
)
P = ev.Parametros()


def h(texto: str) -> int:
	hh, mm = texto.split(":")
	return int(hh) * 60 + int(mm)


def turno(*pares: str) -> tuple[Periodo, ...]:
	return tuple(Periodo(h(a), h(b)) for a, b in (x.split("-") for x in pares))


def semana(periodos_uteis, sabado=None, domingo=REPOUSO, dias=None, semanas_antes=1):
	"""Semana (e as anteriores) com o mesmo turno de segunda a sexta; sábado neutro; domingo repouso."""
	saida = []
	inicio = SEGUNDA - timedelta(days=7 * semanas_antes)
	for i in range(7 * (semanas_antes + 1) + 7):
		d = inicio + timedelta(days=i)
		if dias and d in dias:
			saida.append(dias[d])
		elif d.weekday() < 5:
			saida.append(DiaEscala(d, TRABALHO, periodos_uteis))
		elif d.weekday() == 5:
			saida.append(DiaEscala(d, NEUTRO) if sabado is None else DiaEscala(d, TRABALHO, sabado))
		else:
			saida.append(DiaEscala(d, domingo))
	return saida


def colega(nome, dias):
	return ev.Colega(nome.lower(), nome, tuple(dias), P)


# ------------------------------------------------------------------ FC-01


def test_fds_dispara_folga_casada_no_5x2_e_nao_na_clt():
	alvaro = semana(turno("05:00-09:00"))
	fds = DiaEscala(SABADO, TRABALHO, turno("08:00-12:00"))
	assert fc.precisa_folga_casada(alvaro, fds, [REGIME_5X2])
	assert not fc.precisa_folga_casada(alvaro, fds, [])  # CLT: 1 folga, o domingo basta
	assert not fc.precisa_folga_casada(alvaro, DiaEscala(TERCA, TRABALHO, turno("08:00-12:00")), [REGIME_5X2])
	assert not fc.precisa_folga_casada(alvaro, DiaEscala(SABADO, NEUTRO), [REGIME_5X2])


def test_horista_com_folgas_sobrando_nao_pergunta():
	poucos = {SEGUNDA + timedelta(days=i): DiaEscala(SEGUNDA + timedelta(days=i), NEUTRO) for i in (1, 3)}
	dias = semana(turno("05:00-09:00"), dias=poucos)
	assert not fc.precisa_folga_casada(dias, DiaEscala(SABADO, TRABALHO, turno("08:00-12:00")), [REGIME_5X2])


# ------------------------------------------------------------------ FC-02


def test_candidatos_de_folga_na_semana():
	alvaro = semana(turno("05:00-09:00"))
	fds = DiaEscala(SABADO, TRABALHO, turno("08:00-12:00"))
	dias = fc.dias_folga_candidatos(alvaro, fds, P, hoje=TERCA, fechados=[SEGUNDA + timedelta(days=4)])
	assert [x.data.weekday() for x in dias] == [0, 1, 2, 3, 4]
	seg, ter, _qua, _qui, sex = dias
	assert (seg.permitido, seg.motivo) == (False, "Dia já passou")
	assert (sex.permitido, sex.motivo) == (False, "Período fechado")
	assert ter.permitido and ter.sem_quebra and ter.deixa_turno
	assert ter.periodos == turno("05:00-09:00")
	assert fc.situacao_da_folga(alvaro, fds) == fc.FOLGA_COMPENSADA
	domingo = DiaEscala(SABADO + timedelta(days=1), TRABALHO, turno("08:00-12:00"))
	assert fc.situacao_da_folga(alvaro, domingo) == REPOUSO


def test_candidato_com_quebra_fica_sinalizado():
	# sexta até 23h: folgar na quinta não resolve a interjornada da sexta para o sábado das 06h
	dias = {
		SEGUNDA + timedelta(days=4): DiaEscala(SEGUNDA + timedelta(days=4), TRABALHO, turno("19:00-23:00"))
	}
	alvaro = semana(turno("05:00-09:00"), dias=dias)
	fds = DiaEscala(SABADO, TRABALHO, turno("06:00-10:00"))
	quinta = fc.dias_folga_candidatos(alvaro, fds, P, hoje=SEGUNDA)[3]
	assert quinta.permitido and not quinta.sem_quebra
	assert "art. 66" in quinta.motivo


# ------------------------------------------------------------------ FC-03


@pytest.mark.parametrize(
	("duracao", "esperado"),
	[
		(240, ("08:00-12:00",)),
		(255, ("08:00-10:00", "10:15-12:30")),
		(300, ("08:00-10:30", "10:45-13:15")),
		(360, ("08:00-11:00", "11:15-14:15")),
		(420, ("08:00-11:30", "12:30-16:00")),
	],
)
def test_pausa_automatica(duracao, esperado):
	periodos = fc.turno_com_pausa_automatica(h("08:00"), duracao)
	assert periodos == turno(*esperado)
	assert sum(p.duracao for p in periodos) == duracao


def test_esticar_na_direcao_do_inicio_mantem_a_saida():
	assert fc.esticar_turno(turno("08:00-12:00"), 300, "inicio") == turno("06:45-09:15", "09:30-12:00")
	assert fc.esticar_turno(turno("08:00-12:00"), 240, "inicio") == turno("08:00-12:00")


# ------------------------------------------------------------------ caso dourado (Vila Velha)


def test_caso_vila_velha():
	alvaro = semana(turno("05:00-09:00"))
	assert fc.precisa_folga_casada(alvaro, DiaEscala(SABADO, TRABALHO, turno("08:00-12:00")), [REGIME_5X2])
	pablo, heytor = turno("07:00-11:00"), turno("08:00-12:00")
	# terça sem o Alvaro (a abertura das 05h às 06h é de outra equipe neste exemplo)
	abre, fecha = h("06:00"), h("12:00")
	vazio = cob.cobertura_do_dia(
		[("pablo", [(p.inicio, p.fim) for p in pablo]), ("heytor", [(p.inicio, p.fim) for p in heytor])],
		abre,
		fecha,
	)
	faixas = fc.faixas_de(vazio.sem_ninguem)
	assert faixas == (fc.Faixa(h("06:00"), h("07:00")),)

	novo_pablo = fc.antecipar_turno(pablo, 60, duracao_alvo=300)
	assert novo_pablo == turno("06:00-08:30", "08:45-11:15")
	novo_heytor = fc.esticar_turno(heytor, 360)
	assert sum(p.duracao for p in novo_heytor) == 360 and len(novo_heytor) == 2
	depois = cob.cobertura_do_dia(
		[
			("pablo", [(p.inicio, p.fim) for p in novo_pablo]),
			("heytor", [(p.inicio, p.fim) for p in novo_heytor]),
		],
		abre,
		fecha,
	)
	assert depois.sem_ninguem == ()

	colegas = [colega("Pablo", semana(pablo)), colega("Heytor", semana(heytor))]
	sugeridos, bloqueados = fc.sugerir_coberturas(
		TERCA, turno("05:00-09:00"), faixas, colegas, [REGIME_5X2], agora=datetime(2026, 12, 10, 8)
	)
	assert bloqueados == []
	assert {c.nome for c in sugeridos} == {"Pablo", "Heytor"}
	p = next(c for c in sugeridos if c.nome == "Pablo")
	assert p.trabalha_no_dia and p.teto_semanal == 42 * 60 and p.minutos_semana == 20 * 60
	antecipar = next(o for o in p.opcoes if o.tipo == fc.ANTECIPAR_1H)
	assert antecipar.periodos == novo_pablo and antecipar.cobre_minutos == 60
	assert p.opcoes[0].cobre_minutos == 60  # o que fecha o buraco vem primeiro


# ------------------------------------------------------------------ bloqueios (7.1, item 3)


def test_interjornada_bloqueia_antecipar():
	# saiu às 22h na segunda: entrar às 09h na terça dá 11h; antecipar para as 08h quebraria
	dias = {
		SEGUNDA: DiaEscala(SEGUNDA, TRABALHO, turno("18:00-22:00")),
		TERCA: DiaEscala(TERCA, TRABALHO, turno("09:00-13:00")),
	}
	bruno = colega("Bruno", semana(turno("13:00-17:00"), dias=dias))
	sugeridos, _ = fc.sugerir_coberturas(
		TERCA, turno("05:00-09:00"), [fc.Faixa(h("06:00"), h("09:00"))], [bruno], [REGIME_5X2]
	)
	opcoes = {o.tipo for o in sugeridos[0].opcoes}
	assert fc.ANTECIPAR_1H not in opcoes
	assert fc.ESTICAR_5H in opcoes  # sai mais tarde: sem quebra


def test_interjornada_curta_vai_para_bloqueados_com_motivo():
	dias = {
		SEGUNDA: DiaEscala(SEGUNDA, TRABALHO, turno("18:00-22:00")),
		TERCA: DiaEscala(TERCA, TRABALHO, turno("08:00-12:00")),
	}
	tarde = colega("Bruno", semana(turno("13:00-17:00"), dias=dias))
	sugeridos, bloqueados = fc.sugerir_coberturas(
		TERCA, turno("05:00-09:00"), [fc.Faixa(h("05:00"), h("09:00"))], [tarde], [REGIME_5X2]
	)
	assert sugeridos == []
	assert bloqueados[0].nome == "Bruno" and "art. 66" in bloqueados[0].motivo


def test_teto_semanal_bloqueia_esticar():
	cheio = turno("08:00-12:00", "13:00-17:24")  # 8h24 x 5 = 42h
	sugeridos, bloqueados = fc.sugerir_coberturas(
		TERCA,
		turno("05:00-09:00"),
		[fc.Faixa(h("06:00"), h("07:00"))],
		[colega("Carla", semana(cheio))],
		[REGIME_5X2],
	)
	assert sugeridos == []
	assert "teto semanal" in bloqueados[0].motivo


def test_quem_ficaria_sem_duas_folgas_nao_assume():
	dias = {TERCA: DiaEscala(TERCA, NEUTRO)}
	livre = colega("Dora", semana(turno("05:00-09:00"), sabado=turno("08:00-12:00"), dias=dias))
	sugeridos, bloqueados = fc.sugerir_coberturas(
		TERCA, turno("05:00-09:00"), [fc.Faixa(h("05:00"), h("09:00"))], [livre], [REGIME_5X2]
	)
	assert sugeridos == []
	assert "2 folgas" in bloqueados[0].motivo


def test_colega_de_folga_assume_o_turno():
	dias = {TERCA: DiaEscala(TERCA, NEUTRO)}
	livre = colega("Eva", semana(turno("13:00-17:00"), dias=dias))
	sugeridos, _ = fc.sugerir_coberturas(
		TERCA, turno("05:00-09:00"), [fc.Faixa(h("05:00"), h("09:00"))], [livre], [REGIME_5X2]
	)
	(eva,) = sugeridos
	assert not eva.trabalha_no_dia
	assert eva.opcoes[0].tipo == fc.ASSUMIR_TURNO and eva.opcoes[0].periodos == turno("05:00-09:00")


def test_ordem_cobre_buraco_depois_quem_trabalha_depois_carga():
	livre = colega("Ana", semana(turno("13:00-17:00"), dias={TERCA: DiaEscala(TERCA, NEUTRO)}))
	longe = colega("Beto", semana(turno("15:00-19:00")))
	perto = colega("Caio", semana(turno("07:00-11:00")))
	sugeridos, _ = fc.sugerir_coberturas(
		TERCA, turno("05:00-07:00"), [fc.Faixa(h("06:00"), h("07:00"))], [livre, longe, perto], [REGIME_5X2]
	)
	nomes = [c.nome for c in sugeridos]
	assert nomes[0] == "Caio"
	assert nomes[-1] == "Beto"  # só a que não toca no buraco fica no fim


def test_folga_sem_ninguem_no_horario_do_titular():
	removido = turno("05:00-09:00")
	assert fc.descoberto(removido, []) == (fc.Faixa(h("05:00"), h("09:00")),)
	assert fc.descoberto(removido, [[(h("06:00"), h("12:00"))]]) == (fc.Faixa(h("05:00"), h("06:00")),)
	assert fc.descoberto(removido, [[(h("04:00"), h("07:00"))], [(h("07:00"), h("10:00"))]]) == ()
	assert fc.descoberto(removido, [[(h("06:00"), h("07:00"))]]) == (
		fc.Faixa(h("05:00"), h("06:00")),
		fc.Faixa(h("07:00"), h("09:00")),
	)


def test_barra_do_dia_corta_onde_muda_quem_trabalha():
	barra = fc.barra_do_dia(
		[("Ana", [(h("06:00"), h("12:00"))]), ("Bia", [(h("10:00"), h("16:00"))])], h("06:00"), h("18:00")
	)
	assert [(t.inicio, t.fim, t.pessoas) for t in barra] == [
		(h("06:00"), h("10:00"), 1),
		(h("10:00"), h("12:00"), 2),
		(h("12:00"), h("16:00"), 1),
		(h("16:00"), h("18:00"), 0),
	]
	assert fc.barra_do_dia([], 600, 600) == ()


def test_quem_cobre_o_turno_que_saiu():
	pessoas = [("Ana", [(h("06:00"), h("12:00"))]), ("Bia", [(h("14:00"), h("16:00"))])]
	assert fc.quem_cobre(turno("07:00-09:00"), pessoas) == ("Ana",)
