"""Escala para imprimir e afixar no quadro de avisos (RH, 22/12/2026). Python puro.

Referências de quadro de escala (cartazes de turno de varejo e saúde): uma semana por página em paisagem, uma linha
por pessoa e uma coluna por dia, o horário escrito por extenso na célula (nada de código para decifrar), folga escrita
"FOLGA" e com fundo diferente (dá para ler em impressora preto e branco), domingo e feriado destacados no cabeçalho, o
total de horas da semana de cada pessoa, quantas pessoas trabalham em cada dia e o rodapé com a data da publicação.
Só a escala publicada entra (o rascunho não vale até o Publicar).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from hrms_secullum_brasil.engine.escala import DiaEscala, segunda_da_semana

DIAS = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")
FOLGA = "FOLGA"
SEM_ESCALA = "—"

TRABALHA, FOLGA_TIPO, VAZIO, FORA = "trabalha", "folga", "vazio", "fora"


@dataclass(frozen=True)
class Coluna:
	data: date
	dia_semana: str
	rotulo: str  # "22/12"
	no_mes: bool
	feriado: str  # nome do feriado ("" = não é)
	domingo: bool


@dataclass(frozen=True)
class Celula:
	tipo: str  # TRABALHA, FOLGA_TIPO, VAZIO, FORA (dia de outro mês)
	linhas: tuple[str, ...]  # "07:00 às 13:00" (uma linha por trecho)


@dataclass(frozen=True)
class Linha:
	nome: str
	cargo: str
	celulas: tuple[Celula, ...]
	horas_semana: str  # "36h" / "35h45"


@dataclass(frozen=True)
class Semana:
	titulo: str  # "Semana de 22/12 a 28/12"
	colunas: tuple[Coluna, ...]
	linhas: tuple[Linha, ...]
	no_dia: tuple[int, ...]  # quantas pessoas trabalham em cada dia


def hhmm(minutos: int) -> str:
	minutos %= 1440
	return f"{minutos // 60:02d}:{minutos % 60:02d}"


def duracao(minutos: int) -> str:
	h, m = divmod(minutos, 60)
	return f"{h}h{m:02d}" if m else f"{h}h"


def celula(dia: DiaEscala | None, no_mes: bool) -> Celula:
	if not no_mes:
		return Celula(FORA, ())
	if dia is None:
		return Celula(VAZIO, (SEM_ESCALA,))
	if dia.trabalho:
		return Celula(TRABALHA, tuple(f"{hhmm(p.inicio)} às {hhmm(p.fim)}" for p in dia.periodos))
	if dia.situacao == "Neutro":
		return Celula(VAZIO, (SEM_ESCALA,))
	return Celula(FOLGA_TIPO, (FOLGA,))


def semanas_do_mes(ano: int, mes: int) -> list[date]:
	"""As segundas-feiras das semanas que tocam o mês."""
	primeiro = date(ano, mes, 1)
	ultimo = (date(ano + (mes == 12), mes % 12 + 1, 1)) - timedelta(days=1)
	segunda, saida = segunda_da_semana(primeiro), []
	while segunda <= ultimo:
		saida.append(segunda)
		segunda += timedelta(days=7)
	return saida


@dataclass(frozen=True)
class Pessoa:
	nome: str
	cargo: str
	dias: Mapping[date, DiaEscala]


def montar(
	ano: int, mes: int, pessoas: Sequence[Pessoa], feriados: Mapping[date, str] | None = None
) -> list[Semana]:
	"""Uma página por semana (segunda a domingo). Os dias de outro mês ficam em branco na primeira/última semana.
	Pessoas em ordem de cargo e nome; quem não trabalha nenhum dia da semana fica fora da página dela."""
	feriados = feriados or {}
	ordem = sorted(pessoas, key=lambda p: ((p.cargo or "").casefold(), p.nome.casefold()))
	saida = []
	for segunda in semanas_do_mes(ano, mes):
		datas = [segunda + timedelta(days=n) for n in range(7)]
		colunas = tuple(
			Coluna(d, DIAS[d.weekday()], f"{d:%d/%m}", d.month == mes, feriados.get(d, ""), d.weekday() == 6)
			for d in datas
		)
		linhas = []
		for p in ordem:
			celulas = tuple(celula(p.dias.get(c.data), c.no_mes) for c in colunas)
			if not any(x.tipo == TRABALHA for x in celulas):
				continue
			minutos = sum(
				p.dias[c.data].minutos
				for c in colunas
				if c.no_mes and p.dias.get(c.data) and p.dias[c.data].trabalho
			)
			linhas.append(Linha(p.nome, p.cargo or "", celulas, duracao(minutos)))
		no_dia = tuple(sum(1 for x in linhas if x.celulas[i].tipo == TRABALHA) for i in range(7))
		dentro = [c.data for c in colunas if c.no_mes]
		titulo = f"Semana de {dentro[0]:%d/%m} a {dentro[-1]:%d/%m}"
		saida.append(Semana(titulo, colunas, tuple(linhas), no_dia))
	return [s for s in saida if s.linhas]


def pessoas_de(
	registros: Iterable[tuple[str, str, Iterable[DiaEscala]]],
) -> list[Pessoa]:
	return [Pessoa(nome, cargo, {d.data: d for d in dias}) for nome, cargo, dias in registros]
