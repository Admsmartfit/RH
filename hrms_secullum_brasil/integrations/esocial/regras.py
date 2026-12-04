"""Regras oficiais do download do eSocial (Manual de Orientação do Desenvolvedor v1.16, seções 7.7 e 7.8).

Python puro. O que o eSocial exige de quem consulta e baixa eventos:
- nenhuma consulta nem download do dia 1 ao dia 7 de cada mês (resposta 403);
- no máximo 10 acessos por dia por empregador, somando consultas e downloads (405);
- uma chamada por vez por empregador, sem paralelismo (404);
- consulta por trabalhador com período de até 31 dias (410), pela data de RECEPÇÃO do evento, e com fim até uma hora
  antes de agora (409);
- até 50 identificadores por resposta (o resto vem pela próxima página, a partir de `dhUltimoEvtRetornado`) e até 50
  por pedido de download;
- a consulta do empregador NÃO traz os eventos do trabalhador (S-1200, S-2200...): tudo do trabalhador é por CPF.

Como o limite é pequeno, a busca é planejada: cada CPF tem janelas de recepção que interessam à competência, as já
feitas ficam marcadas e o que não coube no dia fica para os dias seguintes (nunca vira erro).
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

LIMITE_DIARIO = 10
DIAS_BLOQUEADOS = range(1, 8)  # 1 a 7
MAX_DIAS_JANELA = 31
MAX_IDS = 50
MARGEM_FIM = timedelta(hours=1, minutes=5)  # "até uma hora a menos que a data atual", com folga
DIA_FECHAMENTO_FOLHA = 15  # a folha da competência M é transmitida até o dia 15 de M+1

# respostas do eSocial (tabela de cdResposta da seção 7.7.17 / 7.8)
SEM_REGISTROS = "406"
BLOQUEIO_DO_MES = "403"
JA_EXISTE_PEDIDO = "404"
LIMITE_DO_DIA = "405"
PARAR_O_DIA = frozenset({BLOQUEIO_DO_MES, LIMITE_DO_DIA, "407", "411"})  # não adianta seguir hoje


@dataclass(frozen=True)
class Janela:
	cpf: str
	chave: str  # 'folha' | 'admissao' | 'desligamento'
	inicio: datetime
	fim: datetime  # fim desejado (pode estar no futuro)

	@property
	def marca(self) -> str:
		return f"{self.cpf}|{self.chave}|{self.inicio:%Y-%m-%d}"


@dataclass(frozen=True)
class Consulta:
	janela: Janela
	inicio: datetime
	fim: datetime  # fim efetivo (até uma hora antes de agora)
	completa: bool  # alcança o fim desejado: depois de baixar, a janela não precisa voltar


def motivo_bloqueio(agora: datetime) -> str | None:
	"""Por que hoje não pode consultar (None = pode)."""
	if agora.day in DIAS_BLOQUEADOS:
		return "O eSocial não aceita consultas do dia 1 ao dia 7 de cada mês; a busca volta sozinha no dia 8."
	return None


def fim_maximo(agora: datetime) -> datetime:
	return agora - MARGEM_FIM


def _mes_seguinte(ano: int, mes: int) -> tuple[int, int]:
	return (ano + 1, 1) if mes == 12 else (ano, mes + 1)


def _inicio_dia(d: date) -> datetime:
	return datetime.combine(d, time(0, 0, 0))


def _fim_dia(d: date) -> datetime:
	return datetime.combine(d, time(23, 59, 59))


def janela_da_folha(competencia: str) -> tuple[datetime, datetime]:
	"""Recepção de 16/M a 15/M+1: pega o S-1200/S-1210 da competência e o que se transmite junto (no máximo 31
	dias, como exige o eSocial)."""
	ano, mes = (int(p) for p in competencia.split("-"))
	ano2, mes2 = _mes_seguinte(ano, mes)
	return _inicio_dia(date(ano, mes, 16)), _fim_dia(date(ano2, mes2, DIA_FECHAMENTO_FOLHA))


def janelas_do_cpf(
	cpf: str, competencia: str, admissao: date | None = None, desligamento: date | None = None
) -> list[Janela]:
	"""As janelas de recepção que interessam à competência para este CPF."""
	ano, mes = (int(p) for p in competencia.split("-"))
	ini_folha, fim_folha = janela_da_folha(competencia)
	saida = []
	if admissao and (admissao.year, admissao.month) == (ano, mes):
		# o S-2200 é transmitido antes do primeiro dia de trabalho
		saida.append(Janela(cpf, "admissao", _inicio_dia(admissao - timedelta(days=30)), _fim_dia(admissao)))
	if desligamento and (desligamento.year, desligamento.month) == (ano, mes) and desligamento.day < 16:
		# S-2299 até 10 dias depois; a partir do dia 16 a janela da folha já cobre
		saida.append(
			Janela(
				cpf, "desligamento", _inicio_dia(desligamento), _fim_dia(desligamento + timedelta(days=15))
			)
		)
	saida.append(Janela(cpf, "folha", ini_folha, fim_folha))
	return saida


def consulta_da_janela(janela: Janela, feito_ate: datetime | None, agora: datetime) -> Consulta | None:
	"""O pedaço da janela que ainda falta e já pode ser consultado (None = nada a fazer agora)."""
	inicio = max(janela.inicio, feito_ate) if feito_ate else janela.inicio
	if feito_ate and feito_ate >= janela.fim:
		return None
	fim = min(janela.fim, fim_maximo(agora), inicio + timedelta(days=MAX_DIAS_JANELA) - timedelta(seconds=1))
	if fim <= inicio:
		return None
	return Consulta(janela, inicio, fim, fim >= janela.fim)


def planejar(
	janelas_por_prioridade: list[list[Janela]],
	feitas: dict[str, datetime],
	agora: datetime,
	orcamento: int,
	reserva_download: int = 1,
) -> list[Consulta]:
	"""As consultas de hoje, na ordem da prioridade, cabendo no orçamento e guardando acesso para o download."""
	vagas = max(0, orcamento - reserva_download)
	plano = []
	for grupo in janelas_por_prioridade:
		for janela in grupo:
			if len(plano) >= vagas:
				return plano
			consulta = consulta_da_janela(janela, feitas.get(janela.marca), agora)
			# só gasta acesso com janela que já pode ser lida até o fim (a folha de M, a partir de 16/M+1)
			if consulta and consulta.completa:
				plano.append(consulta)
	return plano


def pendente(janela: Janela, feitas: dict[str, datetime]) -> bool:
	"""A janela ainda não foi lida até o fim (CPF não pode ser julgado nesta competência)."""
	feito = feitas.get(janela.marca)
	return not feito or feito < janela.fim


def lotes(ids: list[str], tamanho: int = MAX_IDS) -> list[list[str]]:
	return [ids[i : i + tamanho] for i in range(0, len(ids), tamanho)]
