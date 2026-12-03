"""Leitura dos eventos do eSocial baixados (S-1.2/S-1.3: o namespace é ignorado, a busca é por nome local).

Só o que a conferência da folha usa. **Nunca** lê o CID (S-2230 `codCID`, S-2210): a LGPD não permite levá-lo
para fora do RH Saúde, e a conferência não precisa dele.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from hrms_secullum_brasil.integrations.esocial import xml_seguro as x

TIPOS = {
	"evtRemun": "S-1200",
	"evtPgtos": "S-1210",
	"evtAdmissao": "S-2200",
	"evtAltContratual": "S-2206",
	"evtAfastTemp": "S-2230",
	"evtDeslig": "S-2299",
	"evtExclusao": "S-3000",
	"evtTSVInicio": "S-2300",
	"evtTSVTermino": "S-2399",
}
CATEGORIA_CONTRIBUINTE_INDIVIDUAL = "701"


def _data(valor: str) -> date | None:
	try:
		return date.fromisoformat(valor[:10]) if valor else None
	except ValueError:
		return None


def _dinheiro(valor: str) -> Decimal | None:
	try:
		return Decimal(valor) if valor else None
	except InvalidOperation:
		return None


def _so_digitos(valor: str) -> str:
	return "".join(c for c in valor or "" if c.isdigit())


@dataclass(frozen=True)
class Rubrica:
	codigo: str
	tabela: str
	valor: Decimal
	quantidade: Decimal | None = None
	categoria: str = ""
	estabelecimento: str = ""
	ind_apur: str = ""  # 1 = mensal, 2 = anual (13º)


@dataclass(frozen=True)
class Pagamento:
	data: date | None
	liquido: Decimal | None
	competencia: str = ""
	tipo: str = ""


@dataclass(frozen=True)
class Evento:
	tipo: str  # 'S-1200'...
	id: str
	recibo: str = ""
	cpf: str = ""
	competencia: str = ""  # 'AAAA-MM' (perApur) quando houver
	retificacao: bool = False
	recibo_retificado: str = ""
	# S-1200 / S-1210
	rubricas: tuple[Rubrica, ...] = ()
	pagamentos: tuple[Pagamento, ...] = ()
	# S-2200 / S-2206 / S-2300
	data: date | None = None  # admissão, efeito da alteração, início do afastamento, desligamento, início TSV
	data_fim: date | None = None  # fim do afastamento
	matricula: str = ""
	cargo: str = ""
	salario: Decimal | None = None
	unidade_salario: str = ""  # 1 hora, 5 mês...
	carga_semanal: Decimal | None = None
	categoria: str = ""
	motivo: str = ""  # motivo do afastamento/desligamento (código da tabela do eSocial)
	# S-3000
	excluido_tipo: str = ""
	excluido_recibo: str = ""
	extras: dict = field(default_factory=dict)


def _recibo(raiz) -> str:
	"""O recibo do próprio evento (no retorno do processamento), nunca o do evento retificado (ideEvento)."""
	for nome in ("retornoProcessamento", "retornoEvento", "recibo"):
		no = x.primeiro(raiz, nome)
		if no is not None:
			valor = x.texto(no, "nrRecibo") or x.texto(no, "nrRec")
			if valor:
				return valor
	return ""


def ler_evento(conteudo: bytes | str) -> Evento | None:
	raiz = x.ler(conteudo)
	evt = next((n for n in raiz.iter() if x.local(n) in TIPOS), None)
	if evt is None:
		return None
	nome = x.local(evt)
	ide = x.filho(evt, "ideEvento")
	ind_retif = x.texto(ide, "indRetif") if ide is not None else ""
	base = {
		"tipo": TIPOS[nome],
		"id": evt.get("Id", ""),
		"recibo": _recibo(raiz),
		"competencia": x.texto(ide, "perApur") if ide is not None else "",
		"retificacao": ind_retif == "2",
		"recibo_retificado": x.texto(ide, "nrRecibo") if ide is not None and ind_retif == "2" else "",
	}
	leitor = _LEITORES.get(nome)
	return leitor(evt, base) if leitor else Evento(**base)


def _cpf(evt) -> str:
	for nome in ("cpfTrab", "cpfBenef"):
		valor = x.texto(evt, nome)
		if valor:
			return _so_digitos(valor)
	return ""


def _remuneracao(evt, base) -> Evento:
	rubricas = []
	ide = x.filho(evt, "ideEvento")
	ind_apur = x.texto(ide, "indApuracao") if ide is not None else ""
	for dm in x.todos(evt, "dmDev"):
		categoria = x.texto(dm, "codCateg")
		for estab in x.todos(dm, "ideEstabLot") or [dm]:
			nr = _so_digitos(x.texto(estab, "nrInsc"))
			for it in x.todos(estab, "itensRemun") or x.todos(estab, "detVerbas"):
				valor = _dinheiro(x.texto(it, "vrRubr"))
				if valor is None:
					continue
				rubricas.append(
					Rubrica(
						codigo=x.texto(it, "codRubr"),
						tabela=x.texto(it, "ideTabRubr"),
						valor=valor,
						quantidade=_dinheiro(x.texto(it, "qtdRubr")),
						categoria=categoria,
						estabelecimento=nr,
						ind_apur=ind_apur,
					)
				)
	return Evento(**base, cpf=_cpf(evt), rubricas=tuple(rubricas))


def _pagamentos(evt, base) -> Evento:
	pagamentos = []
	for info in x.todos(evt, "infoPgto"):
		pagamentos.append(
			Pagamento(
				data=_data(x.texto(info, "dtPgto")),
				liquido=_dinheiro(x.texto(info, "vrLiq")),
				competencia=x.texto(info, "perRef"),
				tipo=x.texto(info, "tpPgto"),
			)
		)
	return Evento(**base, cpf=_cpf(evt), pagamentos=tuple(pagamentos))


def _contrato(no) -> dict:
	salario = x.primeiro(no, "remuneracao")
	return {
		"cargo": x.texto(no, "nmCargo") or x.texto(no, "codCargo"),
		"salario": _dinheiro(x.texto(salario, "vrSalFx")) if salario is not None else None,
		"unidade_salario": x.texto(salario, "undSalFixo") if salario is not None else "",
		"carga_semanal": _dinheiro(x.texto(no, "qtdHrsSem")),
		"categoria": x.texto(no, "codCateg"),
	}


def _admissao(evt, base) -> Evento:
	vinculo = x.primeiro(evt, "vinculo")
	return Evento(
		**base,
		cpf=_cpf(evt),
		data=_data(x.texto(evt, "dtAdm")),
		matricula=x.texto(vinculo, "matricula") if vinculo is not None else "",
		**_contrato(evt),
	)


def _alteracao(evt, base) -> Evento:
	alt = x.primeiro(evt, "altContratual")
	return Evento(
		**base,
		cpf=_cpf(evt),
		data=_data(x.texto(alt, "dtAlteracao") or x.texto(alt, "dtEf")) if alt is not None else None,
		matricula=x.texto(evt, "matricula"),
		**_contrato(alt if alt is not None else evt),
	)


def _afastamento(evt, base) -> Evento:
	inicio = x.primeiro(evt, "iniAfastamento")
	fim = x.primeiro(evt, "fimAfastamento")
	return Evento(
		**base,
		cpf=_cpf(evt),
		matricula=x.texto(evt, "matricula"),
		data=_data(x.texto(inicio, "dtIniAfast")) if inicio is not None else None,
		data_fim=_data(x.texto(fim, "dtTermAfast")) if fim is not None else None,
		motivo=x.texto(inicio, "codMotAfast") if inicio is not None else "",
		# codCID/nmEmit/ideOC: nunca lidos (LGPD)
	)


def _desligamento(evt, base) -> Evento:
	return Evento(
		**base,
		cpf=_cpf(evt),
		matricula=x.texto(evt, "matricula"),
		data=_data(x.texto(evt, "dtDeslig")),
		motivo=x.texto(evt, "mtvDeslig"),
	)


def _tsv_inicio(evt, base) -> Evento:
	return Evento(
		**base, cpf=_cpf(evt), data=_data(x.texto(evt, "dtInicio")), categoria=x.texto(evt, "codCateg")
	)


def _tsv_termino(evt, base) -> Evento:
	return Evento(**base, cpf=_cpf(evt), data=_data(x.texto(evt, "dtTerm")))


def _exclusao(evt, base) -> Evento:
	info = x.primeiro(evt, "infoExclusao")
	return Evento(
		**{**base, "competencia": x.texto(info, "perApur") if info is not None else ""},
		cpf=_cpf(evt),
		excluido_tipo=x.texto(info, "tpEvento") if info is not None else "",
		excluido_recibo=x.texto(info, "nrRecEvt") if info is not None else "",
	)


_LEITORES = {
	"evtRemun": _remuneracao,
	"evtPgtos": _pagamentos,
	"evtAdmissao": _admissao,
	"evtAltContratual": _alteracao,
	"evtAfastTemp": _afastamento,
	"evtDeslig": _desligamento,
	"evtExclusao": _exclusao,
	"evtTSVInicio": _tsv_inicio,
	"evtTSVTermino": _tsv_termino,
}
