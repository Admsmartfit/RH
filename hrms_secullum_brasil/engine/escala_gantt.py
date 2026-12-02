"""Gráfico de Gantt da semana na tela Escalas (pedido do administrador, 02/12/2026): para cada dia, uma linha por
pessoa com as barras dos turnos e, em cima, quantas pessoas trabalham em cada hora. Regra pura: janela de horas,
posições das barras (em %) e ocupação por hora. Minutos desde 00:00 (o turno que passa da meia-noite vai além de
1440)."""

from collections.abc import Iterable

JANELA_PADRAO = (6 * 60, 22 * 60)


def janela(periodos: Iterable[tuple[int, int]]) -> tuple[int, int]:
	"""Das horas cheias que cobrem todos os turnos (no mínimo a janela padrão 06h-22h)."""
	lista = list(periodos)
	ini = min([JANELA_PADRAO[0], *(p[0] for p in lista)])
	fim = max([JANELA_PADRAO[1], *(p[1] for p in lista)])
	return ini // 60 * 60, -(-fim // 60) * 60


def barras(periodos: Iterable[tuple[int, int]], ini: int, fim: int) -> list[dict]:
	"""Posição de cada turno na janela, em % (esquerda e largura), com o rótulo HH:MM-HH:MM."""
	total = max(fim - ini, 1)
	saida = []
	for a, b in periodos:
		a2, b2 = max(a, ini), min(b, fim)
		if b2 <= a2:
			continue
		saida.append(
			{
				"inicio": hhmm(a),
				"fim": hhmm(b),
				"esquerda": round((a2 - ini) * 100 / total, 2),
				"largura": round((b2 - a2) * 100 / total, 2),
			}
		)
	return saida


def ocupacao(pessoas: Iterable[Iterable[tuple[int, int]]], ini: int, fim: int) -> list[dict]:
	"""Quantas pessoas trabalham em cada hora da janela (conta quem trabalha qualquer parte da hora)."""
	listas = [list(p) for p in pessoas]
	saida = []
	for h in range(ini, fim, 60):
		n = sum(1 for p in listas if any(a < h + 60 and b > h for a, b in p))
		saida.append({"hora": hhmm(h), "pessoas": n})
	return saida


def hhmm(minutos: int) -> str:
	m = minutos % 1440
	return f"{m // 60:02d}:{m % 60:02d}"
