"""Folga casada 5x2 e cobertura rápida (docs/PRD-folga-casada-5x2.md, FC-01 a FC-06). Python puro.

- Quem trabalha no sábado ou domingo e, com isso, fica com menos folgas na semana do que o regime vigente exige
  (`regime_jornada.folgas_insuficientes`) ganha uma folga num dia útil da mesma semana (FC-01, FC-02).
- Turno de mais de 4h até 6h ganha 15 min de pausa no meio; acima de 6h, o intervalo da CCT (FC-03, DC-3).
- Para o dia da folga, sugere ajustes de colegas que fecham as horas sem ninguém: antecipar, esticar, cobrir a
  faixa, assumir o turno (FC-04), sempre sem quebra da CLT, sem passar do teto semanal e sem tirar as folgas
  exigidas; ordena pelo que cobre buraco, por quem já trabalha no dia e pela menor carga (FC-05).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import pairwise

from hrms_secullum_brasil.engine import escala_validacao as ev
from hrms_secullum_brasil.engine import regime_jornada as rj
from hrms_secullum_brasil.engine.escala import REPOUSO, TRABALHO, DiaEscala, segunda_da_semana
from hrms_secullum_brasil.engine.jornada_prevista import Periodo

JUSTIFICATIVA = "Cobertura de folga 5x2"
PAUSA_CURTA = 15
PAUSA_LONGA = 60
SEM_PAUSA_ATE = 240  # até 4h, sem intervalo (art. 71, § 1º)
PAUSA_CURTA_ATE = 360  # acima de 4h até 6h, 15 min
FOLGA_COMPENSADA = "Folga compensada"
# quebras que não impedem a sugestão: a antecedência segue a regra de 48h do cockpit (DC-4)
TOLERADAS = frozenset({ev.ANTECEDENCIA})

ANTECIPAR_1H = "antecipar_1h"
ANTECIPAR_2H = "antecipar_2h"
ESTICAR_5H = "esticar_5h"
ESTICAR_6H = "esticar_6h"
COBRIR_FAIXA = "cobrir_faixa"
ASSUMIR_TURNO = "assumir_turno"


@dataclass(frozen=True)
class Faixa:
	inicio: int
	fim: int

	@property
	def minutos(self) -> int:
		return self.fim - self.inicio


@dataclass(frozen=True)
class DiaFolgaCandidato:
	data: date
	situacao: str  # situação atual do dia
	periodos: tuple[Periodo, ...]
	permitido: bool
	sem_quebra: bool
	motivo: str = ""  # por que não pode, ou o aviso da quebra

	@property
	def deixa_turno(self) -> bool:
		return bool(self.periodos)


@dataclass(frozen=True)
class OpcaoCobertura:
	tipo: str
	rotulo: str
	periodos: tuple[Periodo, ...]
	minutos_trabalho: int
	cobre_minutos: int  # minutos de horas sem ninguém que a opção fecha


@dataclass(frozen=True)
class ColegaDiaCobertura:
	employee: str
	nome: str
	periodos_atuais: tuple[Periodo, ...]
	minutos_semana: int
	teto_semanal: int
	opcoes: tuple[OpcaoCobertura, ...]

	@property
	def trabalha_no_dia(self) -> bool:
		return bool(self.periodos_atuais)


@dataclass(frozen=True)
class BloqueadoCobertura:
	employee: str
	nome: str
	motivo: str


@dataclass(frozen=True)
class PainelCobertura:
	data: date
	faixas_vazias: tuple[Faixa, ...]
	colegas: tuple[ColegaDiaCobertura, ...] = ()
	bloqueados: tuple[BloqueadoCobertura, ...] = ()


def hhmm(minutos: int) -> str:
	minutos %= 1440
	return f"{minutos // 60:02d}:{minutos % 60:02d}"


def _duracao(minutos: int) -> str:
	h, m = divmod(minutos, 60)
	return f"{h}h{m:02d}" if m else f"{h}h"


def _texto(periodos: Iterable[Periodo]) -> str:
	return " e ".join(f"{hhmm(p.inicio)}-{hhmm(p.fim)}" for p in periodos)


# ------------------------------------------------------------------ FC-01 / FC-02


def _trabalhados(dias: Iterable[DiaEscala]) -> list[date]:
	return [x.data for x in dias if x.trabalho]


def _vigentes(dias, alteracoes, realizados=None) -> dict[date, DiaEscala]:
	return {x.data: x for x in ev.combinar(dias, alteracoes, realizados)}


def precisa_folga_casada(
	dias: Iterable[DiaEscala],
	alteracao_fds: DiaEscala,
	regimes: Iterable[rj.RegimeJornada],
	realizados: Mapping[date, DiaEscala] | None = None,
) -> bool:
	"""FC-01: turno no sábado ou domingo que deixa a semana com menos folgas do que o regime exige."""
	if alteracao_fds.data.weekday() < 5 or not alteracao_fds.trabalho:
		return False
	segunda = segunda_da_semana(alteracao_fds.data)
	vigentes = _vigentes(dias, [alteracao_fds], realizados)
	return rj.folgas_insuficientes(segunda, _trabalhados(vigentes.values()), list(regimes)) > 0


def situacao_da_folga(dias: Iterable[DiaEscala], alteracao_fds: DiaEscala) -> str:
	"""Repouso semanal se o fim de semana escalado era o repouso; senão folga compensada."""
	antes = {x.data: x for x in dias}.get(alteracao_fds.data)
	return REPOUSO if antes is not None and antes.situacao == REPOUSO else FOLGA_COMPENSADA


def _quebras_reais(quebras: Iterable[ev.Quebra]) -> list[ev.Quebra]:
	return [q for q in quebras if q.tipo not in TOLERADAS]


def dias_folga_candidatos(
	dias: Sequence[DiaEscala],
	alteracao_fds: DiaEscala,
	parametros: ev.Parametros,
	hoje: date,
	fechados: Iterable[date] = (),
	realizados: Mapping[date, DiaEscala] | None = None,
) -> list[DiaFolgaCandidato]:
	"""FC-02: segunda a sexta da semana do fim de semana escalado. Não pode: dia passado ou fechado. Os outros
	dizem se a folga ali (com o turno do fim de semana) cria alguma quebra na escala do titular."""
	segunda = segunda_da_semana(alteracao_fds.data)
	fechados = set(fechados)
	vigentes = _vigentes(dias, (), realizados)
	situacao = situacao_da_folga(dias, alteracao_fds)
	saida = []
	for i in range(5):
		data = segunda + timedelta(days=i)
		atual = vigentes.get(data, DiaEscala(data, ev.NEUTRO))
		periodos = atual.periodos if atual.trabalho else ()
		if data < hoje:
			saida.append(DiaFolgaCandidato(data, atual.situacao, periodos, False, False, "Dia já passou"))
			continue
		if data in fechados:
			saida.append(DiaFolgaCandidato(data, atual.situacao, periodos, False, False, "Período fechado"))
			continue
		folga = DiaEscala(data, situacao)
		quebras = _quebras_reais(ev.validar(dias, [alteracao_fds, folga], parametros, realizados=realizados))
		motivo = quebras[0].mensagem if quebras else ""
		saida.append(DiaFolgaCandidato(data, atual.situacao, periodos, True, not quebras, motivo))
	return saida


# ------------------------------------------------------------------ FC-03: pausa automática


def turno_com_pausa_automatica(
	inicio: int, duracao_trabalho: int, pausa_curta: int = PAUSA_CURTA, pausa_longa: int = PAUSA_LONGA
) -> tuple[Periodo, ...]:
	"""Até 4h: um período. Acima de 4h até 6h: 15 min no meio. Acima de 6h: o intervalo da CCT no meio. O tempo
	trabalhado é sempre `duracao_trabalho` (a pausa empurra a saída)."""
	if duracao_trabalho <= SEM_PAUSA_ATE:
		return (Periodo(inicio, inicio + duracao_trabalho),)
	pausa = pausa_curta if duracao_trabalho <= PAUSA_CURTA_ATE else pausa_longa
	meio = inicio + (duracao_trabalho // 2) // 15 * 15
	return (Periodo(inicio, meio), Periodo(meio + pausa, inicio + duracao_trabalho + pausa))


def _trabalho(periodos: Sequence[Periodo]) -> int:
	return sum(p.duracao for p in periodos)


def antecipar_turno(
	periodos_atuais: Sequence[Periodo],
	minutos_antes: int,
	duracao_alvo: int | None = None,
	pausa_curta: int = PAUSA_CURTA,
	pausa_longa: int = PAUSA_LONGA,
) -> tuple[Periodo, ...]:
	"""Entra `minutos_antes` mais cedo; sem `duracao_alvo`, soma esse tempo ao turno."""
	inicio = min(p.inicio for p in periodos_atuais) - minutos_antes
	alvo = duracao_alvo if duracao_alvo is not None else _trabalho(periodos_atuais) + minutos_antes
	return turno_com_pausa_automatica(inicio, alvo, pausa_curta, pausa_longa)


def esticar_turno(
	periodos_atuais: Sequence[Periodo],
	duracao_alvo: int,
	direcao: str = "fim",
	pausa_curta: int = PAUSA_CURTA,
	pausa_longa: int = PAUSA_LONGA,
) -> tuple[Periodo, ...]:
	"""Aumenta o turno para `duracao_alvo` de trabalho: saindo mais tarde ("fim") ou entrando mais cedo
	("inicio", mantém a saída)."""
	if direcao == "inicio":
		fim = max(p.fim for p in periodos_atuais)
		pausa = (
			0
			if duracao_alvo <= SEM_PAUSA_ATE
			else pausa_curta
			if duracao_alvo <= PAUSA_CURTA_ATE
			else pausa_longa
		)
		return turno_com_pausa_automatica(fim - duracao_alvo - pausa, duracao_alvo, pausa_curta, pausa_longa)
	inicio = min(p.inicio for p in periodos_atuais)
	return turno_com_pausa_automatica(inicio, duracao_alvo, pausa_curta, pausa_longa)


# ------------------------------------------------------------------ FC-04 / FC-05: sugestões


def _cobertos(periodos: Iterable[Periodo], faixas: Iterable[Faixa]) -> int:
	return sum(max(0, min(p.fim, f.fim) - max(p.inicio, f.inicio)) for p in periodos for f in faixas)


def _candidatas(
	atual: DiaEscala | None, turno_removido: Sequence[Periodo], faixas: Sequence[Faixa], pausa_longa: int
) -> list[tuple[str, str, tuple[Periodo, ...]]]:
	saida: list[tuple[str, str, tuple[Periodo, ...]]] = []
	if atual is not None and atual.trabalho:
		periodos = atual.periodos
		inicio, fim = min(p.inicio for p in periodos), max(p.fim for p in periodos)
		trabalho = _trabalho(periodos)
		saida.append((ANTECIPAR_1H, "Antecipar 1h", antecipar_turno(periodos, 60, pausa_longa=pausa_longa)))
		if any(f.fim <= inicio and inicio - f.inicio >= 120 for f in faixas):
			saida.append(
				(ANTECIPAR_2H, "Antecipar 2h", antecipar_turno(periodos, 120, pausa_longa=pausa_longa))
			)
		direcao = (
			"inicio"
			if any(f.fim <= inicio for f in faixas) and not any(f.inicio >= fim for f in faixas)
			else "fim"
		)
		for tipo, alvo in ((ESTICAR_5H, 300), (ESTICAR_6H, 360)):
			if trabalho >= alvo:
				continue
			direcoes = [direcao] if direcao == "fim" else [direcao, "fim"]
			for sentido in direcoes:
				rotulo = f"Fazer {alvo // 60}h" + (" (saindo mais tarde)" if sentido != direcao else "")
				saida.append((tipo, rotulo, esticar_turno(periodos, alvo, sentido, pausa_longa=pausa_longa)))
		for f in faixas:
			if f.fim == inicio or f.inicio == fim:
				novo_inicio = min(inicio, f.inicio)
				total = trabalho + f.minutos
				if total <= PAUSA_CURTA_ATE:
					saida.append(
						(
							COBRIR_FAIXA,
							f"Cobrir {hhmm(f.inicio)}-{hhmm(f.fim)}",
							turno_com_pausa_automatica(novo_inicio, total, pausa_longa=pausa_longa),
						)
					)
		return saida
	if turno_removido:
		inicio = min(p.inicio for p in turno_removido)
		turno = turno_com_pausa_automatica(inicio, _trabalho(turno_removido), pausa_longa=pausa_longa)
		saida.append((ASSUMIR_TURNO, f"Assumir turno ({_texto(turno)})", turno))
	for f in faixas:
		if 0 < f.minutos <= PAUSA_CURTA_ATE:
			turno = turno_com_pausa_automatica(f.inicio, f.minutos, pausa_longa=pausa_longa)
			if not any(turno == x[2] for x in saida):
				saida.append((COBRIR_FAIXA, f"Cobrir {hhmm(f.inicio)}-{hhmm(f.fim)}", turno))
	return saida


def _minutos_semana(vigentes: Mapping[date, DiaEscala], segunda: date) -> int:
	return sum(
		x.minutos for d, x in vigentes.items() if x.trabalho and segunda <= d <= segunda + timedelta(days=6)
	)


def sugerir_coberturas(
	data: date,
	turno_removido: Sequence[Periodo],
	faixas_vazias: Sequence[Faixa],
	colegas: Iterable[ev.Colega],
	regimes: Iterable[rj.RegimeJornada],
	agora: datetime | None = None,
) -> tuple[list[ColegaDiaCobertura], list[BloqueadoCobertura]]:
	"""FC-04/FC-05: opções sem quebra para cada colega; quem não tem nenhuma vai para os bloqueados com o motivo."""
	regimes = list(regimes)
	segunda = segunda_da_semana(data)
	teto = rj.teto_semanal(segunda, regimes)
	sugeridos: list[ColegaDiaCobertura] = []
	bloqueados: list[BloqueadoCobertura] = []
	for colega in colegas:
		vigentes = _vigentes(colega.dias, (), colega.realizados)
		atual = vigentes.get(data)
		carga = _minutos_semana(vigentes, segunda)
		opcoes: list[OpcaoCobertura] = []
		motivo = ""
		for tipo, rotulo, periodos in _candidatas(
			atual, turno_removido, faixas_vazias, colega.parametros.intervalo_minimo
		):
			proposto = DiaEscala(data, TRABALHO, periodos)
			depois = _vigentes(colega.dias, [proposto], colega.realizados)
			carga_nova = _minutos_semana(depois, segunda)
			if carga_nova > teto and carga_nova > carga:
				motivo = motivo or f"Passaria do teto semanal ({_duracao(carga_nova)} de {_duracao(teto)})."
				continue
			if rj.folgas_insuficientes(
				segunda, _trabalhados(depois.values()), regimes
			) > rj.folgas_insuficientes(segunda, _trabalhados(vigentes.values()), regimes):
				motivo = motivo or (
					f"Ficaria com menos de {rj.folgas_exigidas(segunda, regimes)} folgas na semana."
				)
				continue
			quebras = _quebras_reais(
				ev.validar(
					colega.dias, [proposto], colega.parametros, agora=agora, realizados=colega.realizados
				)
			)
			if quebras:
				motivo = motivo or quebras[0].mensagem
				continue
			cobre = _cobertos(periodos, faixas_vazias) - _cobertos(
				atual.periodos if atual is not None and atual.trabalho else (), faixas_vazias
			)
			opcoes.append(OpcaoCobertura(tipo, rotulo, periodos, _trabalho(periodos), max(cobre, 0)))
		if not opcoes:
			bloqueados.append(
				BloqueadoCobertura(colega.employee, colega.nome, motivo or "Sem opção sem quebra.")
			)
			continue
		opcoes.sort(key=lambda o: (-o.cobre_minutos, o.minutos_trabalho))
		sugeridos.append(
			ColegaDiaCobertura(
				colega.employee,
				colega.nome,
				atual.periodos if atual is not None and atual.trabalho else (),
				carga,
				teto,
				tuple(opcoes),
			)
		)
	sugeridos.sort(
		key=lambda c: (
			max(o.cobre_minutos for o in c.opcoes) == 0,
			not c.trabalha_no_dia,
			c.minutos_semana,
			c.nome,
		)
	)
	return sugeridos, sorted(bloqueados, key=lambda b: b.nome)


def faixas_de(cobertura_sem_ninguem: Iterable) -> tuple[Faixa, ...]:
	"""Converte as faixas de `escala_cobertura` (inicio, fim) para o engine."""
	return tuple(Faixa(f.inicio, f.fim) for f in cobertura_sem_ninguem)


def descoberto(
	turno_removido: Iterable[Periodo], outros: Iterable[Iterable[tuple[int, int]]]
) -> tuple[Faixa, ...]:
	"""Folga casada pendente: as faixas do turno que saiu (o titular folgou) que ninguém mais cobre no dia. Vazio =
	alguém assumiu o horário dele."""
	minutos = {m for p in turno_removido for m in range(p.inicio, p.fim)}
	for periodos in outros:
		for inicio, fim in periodos:
			minutos.difference_update(range(inicio, fim))
	faixas, inicio, anterior = [], None, None
	for m in sorted(minutos):
		if inicio is None:
			inicio = m
		elif m != anterior + 1:
			faixas.append(Faixa(inicio, anterior + 1))
			inicio = m
		anterior = m
	if inicio is not None:
		faixas.append(Faixa(inicio, anterior + 1))
	return tuple(faixas)


@dataclass(frozen=True)
class TrechoBarra:
	"""Trecho da barra do dia no painel de cobertura: quantas pessoas trabalham de `inicio` a `fim`."""

	inicio: int
	fim: int
	pessoas: int
	nomes: tuple[str, ...] = ()


def barra_do_dia(
	pessoas: Iterable[tuple[str, Iterable[tuple[int, int]]]], abre: int, fecha: int
) -> tuple[TrechoBarra, ...]:
	"""A barra do painel: o horário de funcionamento cortado onde muda quem está trabalhando."""
	if fecha <= abre:
		return ()
	lista = [(nome, [(int(a), int(b) if b > a else 1440) for a, b in periodos]) for nome, periodos in pessoas]
	cortes = {abre, fecha}
	for _, periodos in lista:
		for a, b in periodos:
			cortes.update(x for x in (a, b) if abre < x < fecha)
	pontos = sorted(cortes)
	trechos: list[TrechoBarra] = []
	for a, b in pairwise(pontos):
		nomes = tuple(sorted({n for n, ps in lista if any(x <= a and b <= y for x, y in ps)}))
		if trechos and trechos[-1].nomes == nomes:
			trechos[-1] = TrechoBarra(trechos[-1].inicio, b, len(nomes), nomes)
		else:
			trechos.append(TrechoBarra(a, b, len(nomes), nomes))
	return tuple(trechos)


def quem_cobre(
	turno_removido: Iterable[Periodo], pessoas: Iterable[tuple[str, Iterable[tuple[int, int]]]]
) -> tuple[str, ...]:
	"""Quem trabalha em algum minuto do turno que saiu (para o "Coberto: fulano já está nesse horário")."""
	turno = [(p.inicio, p.fim) for p in turno_removido]
	return tuple(
		sorted(
			{
				n
				for n, ps in pessoas
				for a, b in ps
				for x, y in turno
				if max(a, x) < min(b if b > a else 1440, y)
			}
		)
	)
