"""Cartão ponto no formato do Secullum (docs/PRD-simulador-funcionario.md): uma linha por dia com as batidas em
pares Entrada/Saída e as colunas de totais (Normais, Faltas, Atraso, Extras por percentual, Noturno e Banco).

É a conferência do programa no layout que o RH já conhece; o espelho oficial (Portaria 671) continua sendo o do
Secullum. Regra pura: a coleta dos dias fica em reports/cartao_secullum.py.
"""

from dataclasses import dataclass, field
from datetime import date

DIAS_SEMANA = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
PARES_MINIMOS = 3  # o Secullum mostra no mínimo Entrada1..Saída3

# o que aparece no lugar das batidas, como no cartão do Secullum
FALTA = "FALTA"
FERIADO = "FERIADO"
DSR = "DSR"
FOLGA = "FOLGA"
ATESTADO = "ATESTAD"
AFASTADO = "AFASTAD"
NAO_REMUNERADO = "LIC. N/R"
ANTES_ADMISSAO = "ADMIS."
DEMITIDO = "DEMITID"


@dataclass(frozen=True)
class DiaCartao:
	data: date
	batidas: tuple[str, ...] = ()
	previsto: int = 0
	normais: int = 0
	falta: int = 0
	atraso: int = 0
	noturno: int = 0
	he_pagas: dict[float, int] = field(default_factory=dict)  # percentual → minutos pagos
	banco_credito: int = 0
	banco_debito: int = 0
	ocorrencia: str | None = None  # FALTA, FERIADO, DSR, ATESTADO... quando não há batida
	tratado: bool = False  # dia com correção (o Secullum marca com *)


def hhmm(minutos: int) -> str:
	"""08:00, 44:00, -01:30 (como o Secullum: sempre dois dígitos na hora)."""
	sinal = "-" if minutos < 0 else ""
	minutos = abs(int(minutos))
	return f"{sinal}{minutos // 60:02d}:{minutos % 60:02d}"


def _ou_vazio(minutos: int) -> str:
	return hhmm(minutos) if minutos else ""


def rotulo_percentual(percentual: float) -> str:
	return f"Ex{int(percentual) if float(percentual).is_integer() else percentual}%"


def percentuais(dias: list[DiaCartao]) -> list[float]:
	return sorted({p for d in dias for p, m in d.he_pagas.items() if m})


def pares(dias: list[DiaCartao]) -> int:
	"""Quantos pares Entrada/Saída o cartão precisa (no mínimo 3, como o Secullum)."""
	maior = max((len(d.batidas) for d in dias), default=0)
	return max(PARES_MINIMOS, (maior + 1) // 2)


def ocorrencia_do_dia(
	*,
	tem_batida: bool,
	previsto: int,
	falta: int,
	feriado: bool,
	repouso: bool,
	atestado: bool,
	afastado: bool,
	nao_remunerado: bool,
	antes_admissao: bool,
	depois_demissao: bool,
) -> str | None:
	"""O texto no lugar das batidas, quando o dia não tem batida (o primeiro que valer)."""
	if tem_batida:
		return None
	for condicao, texto in (
		(antes_admissao, ANTES_ADMISSAO),
		(depois_demissao, DEMITIDO),
		(atestado, ATESTADO),
		(afastado, AFASTADO),
		(nao_remunerado, NAO_REMUNERADO),
		(feriado, FERIADO),
		(falta > 0, FALTA),
	):
		if condicao:
			return texto
	if not previsto:
		return DSR if repouso else FOLGA
	return None


def linha(dia: DiaCartao, colunas_he: list[float], n_pares: int, saldo: int) -> dict:
	celulas = list(dia.batidas[: n_pares * 2])
	celulas += [""] * (n_pares * 2 - len(celulas))
	if dia.ocorrencia and not dia.batidas:
		celulas[0] = dia.ocorrencia
	return {
		"dia": f"{dia.data:%d/%m} {DIAS_SEMANA[dia.data.weekday()]}",
		"marcacoes": celulas,
		"tratado": dia.tratado,
		"normais": _ou_vazio(dia.normais),
		"faltas": _ou_vazio(dia.falta),
		"atraso": _ou_vazio(dia.atraso),
		"extras": [_ou_vazio(dia.he_pagas.get(p, 0)) for p in colunas_he],
		"noturno": _ou_vazio(dia.noturno),
		"b_credito": _ou_vazio(dia.banco_credito),
		"b_debito": _ou_vazio(dia.banco_debito),
		"b_saldo": hhmm(saldo) if (dia.banco_credito or dia.banco_debito) else "",
	}


def montar(dias: list[DiaCartao], saldo_anterior: int = 0) -> dict:
	"""As linhas, os cabeçalhos e os totais do cartão do período."""
	colunas_he = percentuais(dias)
	n_pares = pares(dias)
	saldo = saldo_anterior
	linhas = []
	for d in sorted(dias, key=lambda x: x.data):
		saldo += d.banco_credito - d.banco_debito
		linhas.append(linha(d, colunas_he, n_pares, saldo))
	soma = lambda campo: sum(getattr(d, campo) for d in dias)  # noqa: E731
	return {
		"cabecalho_marcacoes": [
			f"{tipo}{i}" for i in range(1, n_pares + 1) for tipo in ("Entrada ", "Saída ")
		],
		"cabecalho_extras": [rotulo_percentual(p) for p in colunas_he],
		"linhas": linhas,
		"totais": {
			"previsto": hhmm(soma("previsto")),
			"normais": hhmm(soma("normais")),
			"faltas": hhmm(soma("falta")),
			"atraso": hhmm(soma("atraso")),
			"extras": [hhmm(sum(d.he_pagas.get(p, 0) for d in dias)) for p in colunas_he],
			"noturno": hhmm(soma("noturno")),
			"b_credito": hhmm(soma("banco_credito")),
			"b_debito": hhmm(soma("banco_debito")),
		},
		"banco": {"anterior": hhmm(saldo_anterior), "atual": hhmm(saldo)},
		"dias_falta": sum(1 for d in dias if d.ocorrencia == FALTA),
	}
