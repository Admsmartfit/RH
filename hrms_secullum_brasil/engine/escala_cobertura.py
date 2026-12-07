"""Horas da academia sem ninguém na escala do dia (tela Escalas, pedido do RH de 11/11/2026). Python puro.

A tela mostra só um sinal por dia na linha "Cobertura" do rodapé da grade; o detalhe (quais horas e de quem é a
pausa) abre num balão. Regras:

- horário de funcionamento (`FUNCIONAMENTO`): de segunda a sexta 05h-23h, sábado 08h-17h, domingo 08h-14h; feriado
  segue o sábado. Cada empresa pode ter o seu (campos `funcionamento_*` da Company, `tabela_da_empresa`);
- conta quem está na grade filtrada (o cargo escolhido na tela); minutos sem ninguém viram faixas "sem ninguém";
- minuto sem ninguém só porque a pessoa está na pausa (entre dois períodos dela) não é furo: vira o aviso leve
  "só pausa".

Horários em minutos do dia.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from itertools import pairwise

from hrms_secullum_brasil.engine.turno_padrao import DOMINGO, FERIADO, SABADO

SEM_NINGUEM, SO_PAUSA, OK = "sem_ninguem", "so_pausa", "ok"
# funcionamento por dia da semana (0 = segunda), em minutos do dia; feriado segue o sábado
FUNCIONAMENTO = {str(i): (300, 1380) for i in range(5)} | {"5": (480, 1020), "6": (480, 840)}


@dataclass(frozen=True)
class Faixa:
	inicio: int
	fim: int
	pausa_de: tuple[str, ...] = ()  # só nas faixas "só pausa": de quem é a pausa

	@property
	def minutos(self) -> int:
		return self.fim - self.inicio


@dataclass(frozen=True)
class CoberturaDia:
	abre: int
	fecha: int
	sem_ninguem: tuple[Faixa, ...] = ()
	so_pausa: tuple[Faixa, ...] = ()
	pessoas: int = 0
	situacao: str = OK

	@property
	def minutos_sem_ninguem(self) -> int:
		return sum(f.minutos for f in self.sem_ninguem)


def funcionamento(tipo_dia: str, weekday: int, tabela: dict | None = None) -> tuple[int, int]:
	"""(abre, fecha) do dia. `tabela` por dia da semana ("0" = segunda) e, opcional, "feriado" (sem ela, o feriado
	segue o sábado). Dia fechado = (0, 0): nenhuma hora conta como "sem ninguém"."""
	tabela = tabela or FUNCIONAMENTO
	if tipo_dia == FERIADO and FERIADO_CHAVE in tabela:
		chave = FERIADO_CHAVE
	elif tipo_dia in (FERIADO, SABADO):
		chave = "5"
	elif tipo_dia == DOMINGO:
		chave = "6"
	else:
		chave = str(weekday)
	valor = tabela[chave] if chave in tabela else tabela.get("0") or (300, 1380)
	ini, fim = valor
	return int(ini), int(fim)


# Horário de funcionamento por empresa (pedido do administrador, 07/12/2026: a escola abre 07h-19h de segunda a
# sexta e fecha no fim de semana e no feriado; as academias seguem o `FUNCIONAMENTO`). Campos da Company em texto:
# "07:00-19:00", "Fechado" ou vazio (= o padrão das academias para aquele dia).
FERIADO_CHAVE = "feriado"
FECHADO = (0, 0)
CAMPOS_EMPRESA = {
	"funcionamento_semana": ("0", "1", "2", "3", "4"),
	"funcionamento_sabado": ("5",),
	"funcionamento_domingo": ("6",),
	"funcionamento_feriado": (FERIADO_CHAVE,),
}
ROTULOS_EMPRESA = {
	"funcionamento_semana": "Segunda a sexta",
	"funcionamento_sabado": "Sábado",
	"funcionamento_domingo": "Domingo",
	"funcionamento_feriado": "Feriado",
}


def ler_faixa(texto: str | None) -> tuple[int, int] | None:
	""" "07:00-19:00" → (420, 1140); "Fechado" → (0, 0); vazio → None (vale o padrão). Formato errado: ValueError."""
	t = (texto or "").strip()
	if not t:
		return None
	if t.lower() == "fechado":
		return FECHADO
	partes = [x.strip() for x in t.replace("às", "-").replace("a", "-").split("-") if x.strip()]
	if len(partes) != 2:
		raise ValueError(t)
	ini, fim = (_minutos(x) for x in partes)
	if fim == 0:
		fim = 1440
	if fim <= ini:
		raise ValueError(t)
	return ini, fim


def _minutos(texto: str) -> int:
	h, _, m = texto.replace("h", ":").partition(":")
	h, m = int(h), int(m or 0)
	if not (0 <= h <= 24 and 0 <= m < 60) or (h == 24 and m):
		raise ValueError(texto)
	return h * 60 + m


def erros_da_empresa(valores: dict) -> list[str]:
	"""Mensagens para os campos de funcionamento com formato errado."""
	erros = []
	for campo, rotulo in ROTULOS_EMPRESA.items():
		try:
			ler_faixa(valores.get(campo))
		except ValueError:
			erros.append(
				f"Horário de funcionamento ({rotulo}): use o formato 07:00-19:00, escreva Fechado ou deixe vazio "
				"para o horário padrão."
			)
	return erros


def tabela_da_empresa(valores: dict) -> dict:
	"""Tabela de `funcionamento` com o que a empresa preencheu; o que ficou vazio segue o padrão."""
	tabela = dict(FUNCIONAMENTO)
	for campo, chaves in CAMPOS_EMPRESA.items():
		faixa = ler_faixa(valores.get(campo))
		if faixa is not None:
			tabela.update(dict.fromkeys(chaves, faixa))
	return tabela


def _faixas(minutos: Iterable[int]) -> list[tuple[int, int]]:
	saida: list[list[int]] = []
	for m in sorted(minutos):
		if saida and saida[-1][1] == m:
			saida[-1][1] = m + 1
		else:
			saida.append([m, m + 1])
	return [(a, b) for a, b in saida]


def cobertura_do_dia(
	pessoas: Iterable[tuple[str, Iterable[tuple[int, int]]]], abre: int, fecha: int
) -> CoberturaDia:
	"""`pessoas`: (nome, períodos de trabalho do dia). Períodos que passam da meia-noite valem até 24h."""
	lista = [
		(nome, sorted((int(a), int(b) if b > a else 1440) for a, b in periodos)) for nome, periodos in pessoas
	]
	lista = [(nome, p) for nome, p in lista if p]
	trabalho: set[int] = set()
	pausas: dict[int, list[str]] = {}
	for nome, periodos in lista:
		for a, b in periodos:
			trabalho.update(range(max(a, abre), min(b, fecha)))
		for (_, fim1), (ini2, _) in pairwise(periodos):
			for m in range(max(fim1, abre), min(ini2, fecha)):
				pausas.setdefault(m, []).append(nome)
	vazios = [m for m in range(abre, fecha) if m not in trabalho]
	sem, pausa = [], []
	for a, b in _faixas(m for m in vazios if m not in pausas):
		sem.append(Faixa(a, b))
	for a, b in _faixas(m for m in vazios if m in pausas):
		nomes = sorted({n for m in range(a, b) for n in pausas[m]})
		pausa.append(Faixa(a, b, tuple(nomes)))
	situacao = SEM_NINGUEM if sem else SO_PAUSA if pausa else OK
	return CoberturaDia(abre, fecha, tuple(sem), tuple(pausa), len(lista), situacao)


def _hhmm(minutos: int) -> str:
	return f"{minutos // 60:02d}:{minutos % 60:02d}"


def _duracao(minutos: int) -> str:
	h, m = divmod(minutos, 60)
	if not h:
		return f"{m} min"
	return f"{h}h{m:02d}" if m else f"{h}h"


def resumo(c: CoberturaDia) -> str:
	"""O texto curto do sinal do dia (rodapé da grade)."""
	if c.situacao == SEM_NINGUEM:
		return f"{_duracao(c.minutos_sem_ninguem)} sem ninguém"
	if c.situacao == SO_PAUSA:
		return "só pausa"
	return "coberto"


def como_dict(c: CoberturaDia) -> dict:
	return {
		"situacao": c.situacao,
		"resumo": resumo(c),
		"funcionamento": f"{_hhmm(c.abre)}-{_hhmm(c.fecha)}",
		"pessoas": c.pessoas,
		"minutos_sem_ninguem": c.minutos_sem_ninguem,
		"sem_ninguem": [
			{"de": _hhmm(f.inicio), "ate": _hhmm(f.fim), "duracao": _duracao(f.minutos)}
			for f in c.sem_ninguem
		],
		"so_pausa": [
			{
				"de": _hhmm(f.inicio),
				"ate": _hhmm(f.fim),
				"duracao": _duracao(f.minutos),
				"pausa_de": list(f.pausa_de),
			}
			for f in c.so_pausa
		],
	}
