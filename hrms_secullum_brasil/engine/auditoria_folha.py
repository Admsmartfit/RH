"""Conferência da folha com o eSocial (docs/PRD-conferencia-folha-esocial.md). Regra pura.

O programa sabe o que **deveria** ir para a folha (rubricas do Fechamento de Ponto pelo "Código na folha", salário
vigente, admissão, desligamento, afastamentos e RPAs pagos); o eSocial mostra o que a contabilidade **declarou**.
`conferir` compara um com o outro (erros: "Conciliação") e aponta o que está fora do padrão (avisos: "Anomalia").
Nada aqui decide pagamento: é só a lista para o RH cobrar ou justificar.
"""

import hashlib
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise

TOLERANCIA = Decimal("0.05")  # por rubrica: dízima de valor-hora não é erro
ERRO = "Erro"
AVISO = "Aviso"
CATEGORIA_CI = "701"  # contribuinte individual (autônomo do RPA)
DIAS_AFASTAMENTO_S2230 = 16  # atestado do 16º dia em diante vai ao INSS (S-2230); férias sempre
MESES_RUBRICA_INEDITA = 6
MESES_AUMENTOS = 12

REGRAS = {
	"CONC-RUB": (ERRO, "Rubrica com valor diferente do Fechamento de Ponto"),
	"CONC-RUB-AUSENTE": (ERRO, "Rubrica do Fechamento de Ponto não declarada"),
	"CONC-SEM-FOLHA": (ERRO, "Colaborador com lançamentos no ponto sem remuneração declarada (S-1200)"),
	"CONC-SEM-CADASTRO": (AVISO, "Remuneração declarada para CPF que não está no programa"),
	"CONC-SAL": (ERRO, "Salário declarado diferente do salário vigente no programa"),
	"CONC-ADM": (ERRO, "Admissão sem S-2200 ou com data diferente"),
	"CONC-DESL": (ERRO, "Desligamento sem S-2299 ou com data diferente"),
	"CONC-AFAST": (AVISO, "Afastamento ou férias do programa sem S-2230"),
	"CONC-SEM-CONSULTA": (AVISO, "Não foi possível consultar o eSocial para este CPF"),
	"CONC-RPA": (ERRO, "RPA pago com valor diferente do declarado (S-1200 categoria 701)"),
	"ANOM-SAL-01": (AVISO, "Dois ou mais aumentos salariais em 12 meses"),
	"ANOM-SAL-05": (ERRO, "Redução do salário declarado"),
	"ANOM-RUB-01": (AVISO, "Rubrica nunca usada nos últimos 6 meses"),
	"ANOM-OP-01": (ERRO, "Remuneração declarada sem nenhuma batida no período e sem afastamento"),
	"ANOM-OP-02": (ERRO, "Batida durante afastamento declarado ou depois do desligamento"),
	"ANOM-CONT-01": (ERRO, "Retificação ou exclusão em competência já conferida"),
}


def dinheiro(valor) -> Decimal:
	return Decimal(str(valor or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# ------------------------------------------------------------------ entradas


@dataclass(frozen=True)
class Afastamento:
	inicio: date
	fim: date
	tipo: str  # "ferias", "atestado", "licenca"


@dataclass(frozen=True)
class ColaboradorPrograma:
	cpf: str
	employee: str
	nome: str
	admissao: date | None = None
	desligamento: date | None = None
	salario: Decimal | None = None  # vigente no fim da competência
	rubricas: dict = field(
		default_factory=dict
	)  # código na folha -> Decimal (Additional Salary do fechamento)
	sem_codigo: tuple = ()  # rubricas do fechamento sem "Código na folha" (não dá para conferir)
	afastamentos: tuple[Afastamento, ...] = ()
	dias_com_batida: tuple[date, ...] = ()
	salarios_12m: tuple[
		tuple[date, Decimal], ...
	] = ()  # (vigência, valor) do programa, mais antigos primeiro


@dataclass(frozen=True)
class RpaPrograma:
	cpf: str
	nome: str
	bruto: Decimal
	recibos: tuple[str, ...] = ()


@dataclass(frozen=True)
class EntradaConferencia:
	competencia: str  # AAAA-MM
	inicio: date
	fim: date
	colaboradores: tuple[ColaboradorPrograma, ...]
	rpas: tuple[RpaPrograma, ...]
	eventos: tuple  # integrations.esocial.eventos.Evento (só os atributos são usados)
	rubricas_historico: frozenset = frozenset()  # códigos usados nos S-1200 dos 6 meses anteriores
	competencias_conferidas: frozenset = frozenset()  # AAAA-MM já conferidas e liberadas
	# CPFs cuja consulta ao eSocial falhou: não dá para afirmar que falta evento (RH, 04/12/2026)
	cpfs_sem_consulta: frozenset = frozenset()
	# CPF -> janelas do eSocial ainda não lidas ('folha', 'admissao', 'desligamento'): as regras delas esperam
	pendentes: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Achado:
	regra: str
	cpf: str
	nome: str
	descricao: str
	evento: str = ""
	valor_programa: Decimal | None = None
	valor_esocial: Decimal | None = None

	@property
	def tipo(self) -> str:
		return REGRAS[self.regra][0]

	@property
	def diferenca(self) -> Decimal | None:
		if self.valor_programa is None and self.valor_esocial is None:
			return None
		return dinheiro(self.valor_esocial) - dinheiro(self.valor_programa)


# ------------------------------------------------------------------ eventos vigentes


def vigentes(eventos: Iterable) -> list:
	"""Tira os eventos substituídos por retificação ou excluídos por S-3000 (e o próprio S-3000)."""
	lista = list(eventos)
	fora = {e.recibo_retificado for e in lista if e.retificacao and e.recibo_retificado}
	fora |= {e.excluido_recibo for e in lista if e.tipo == "S-3000" and e.excluido_recibo}
	return [e for e in lista if e.tipo != "S-3000" and (not e.recibo or e.recibo not in fora)]


def _br(valor) -> str:
	return f"R$ {dinheiro(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _d(dia: date | None) -> str:
	return f"{dia:%d/%m/%Y}" if dia else "-"


def _no_periodo(dia: date | None, inicio: date, fim: date) -> bool:
	return bool(dia) and inicio <= dia <= fim


def _mes(dia: date) -> str:
	return f"{dia:%Y-%m}"


def _meses_antes(dia: date, meses: int) -> date:
	ano, mes = dia.year, dia.month - meses
	while mes <= 0:
		mes += 12
		ano -= 1
	return date(ano, mes, 1)


# ------------------------------------------------------------------ conferência


def conferir(e: EntradaConferencia) -> list[Achado]:
	todos = list(e.eventos)
	achados = _retificacoes(e, todos)
	eventos = vigentes(todos)
	por_cpf: dict[str, list] = defaultdict(list)
	for ev in eventos:
		por_cpf[ev.cpf].append(ev)
	cpfs_programa = {c.cpf for c in e.colaboradores} | {r.cpf for r in e.rpas}
	for c in e.colaboradores:
		if c.cpf in e.cpfs_sem_consulta:
			achados.append(
				Achado(
					"CONC-SEM-CONSULTA",
					c.cpf,
					c.nome,
					"A consulta ao eSocial deste CPF falhou nesta conferência; nada foi apontado. Confira de novo.",
					"",
				)
			)
			continue
		achados += _sem_pendentes(_colaborador(e, c, por_cpf.get(c.cpf, [])), e.pendentes.get(c.cpf, ()))
	for r in e.rpas:
		achados += _rpa(e, r, por_cpf.get(r.cpf, []))
	for cpf, lista in por_cpf.items():
		if cpf in cpfs_programa:
			continue
		remun = [x for x in lista if x.tipo == "S-1200" and x.competencia == e.competencia]
		if remun:
			total = sum((r.valor for x in remun for r in x.rubricas), Decimal(0))
			achados.append(
				Achado(
					"CONC-SEM-CADASTRO",
					cpf,
					"",
					f"O eSocial tem remuneração de {_br(total)} para um CPF que não está no programa.",
					"S-1200",
					None,
					total,
				)
			)
	achados += _rubricas_ineditas(e, eventos)
	return sorted(achados, key=lambda a: (a.tipo != ERRO, a.nome, a.cpf, a.regra))


def _retificacoes(e: EntradaConferencia, eventos: list) -> list[Achado]:
	saida = []
	for ev in eventos:
		competencia = ev.competencia
		if competencia not in e.competencias_conferidas:
			continue
		if ev.tipo == "S-3000":
			saida.append(
				Achado(
					"ANOM-CONT-01",
					ev.cpf,
					"",
					f"Exclusão de um {ev.excluido_tipo} da competência {competencia}, que já tinha sido conferida.",
					"S-3000",
				)
			)
		elif ev.retificacao:
			saida.append(
				Achado(
					"ANOM-CONT-01",
					ev.cpf,
					"",
					f"Retificação do {ev.tipo} da competência {competencia}, que já tinha sido conferida.",
					ev.tipo,
				)
			)
	return saida


def _soma_rubricas(remun: list) -> dict[str, Decimal]:
	soma: dict[str, Decimal] = defaultdict(Decimal)
	for ev in remun:
		for r in ev.rubricas:
			if r.ind_apur in ("", "1") and r.categoria != CATEGORIA_CI:
				soma[r.codigo] += r.valor
	return soma


def _colaborador(e: EntradaConferencia, c: ColaboradorPrograma, eventos: list) -> list[Achado]:
	saida = []
	remun = [x for x in eventos if x.tipo == "S-1200" and x.competencia == e.competencia]
	declarado = _soma_rubricas(remun)
	if c.rubricas and not remun:
		saida.append(
			Achado(
				"CONC-SEM-FOLHA",
				c.cpf,
				c.nome,
				f"O Fechamento de Ponto mandou {len(c.rubricas)} rubrica(s) e o eSocial não tem S-1200 da "
				f"competência {e.competencia}.",
				"S-1200",
			)
		)
	elif remun:
		for codigo, valor in sorted(c.rubricas.items()):
			esperado = dinheiro(valor)
			if codigo not in declarado:
				saida.append(
					Achado(
						"CONC-RUB-AUSENTE",
						c.cpf,
						c.nome,
						f"Rubrica {codigo} ({_br(esperado)}) do Fechamento de Ponto não aparece no S-1200.",
						"S-1200",
						esperado,
						Decimal(0),
					)
				)
			elif abs(dinheiro(declarado[codigo]) - esperado) > TOLERANCIA:
				saida.append(
					Achado(
						"CONC-RUB",
						c.cpf,
						c.nome,
						f"Rubrica {codigo}: o programa mandou {_br(esperado)} e o eSocial tem "
						f"{_br(declarado[codigo])}.",
						"S-1200",
						esperado,
						dinheiro(declarado[codigo]),
					)
				)
	saida += _contrato(e, c, eventos)
	saida += _afastamentos(e, c, eventos)
	saida += _operacao(e, c, eventos, remun)
	return saida


def _sem_pendentes(achados: list, pendentes) -> list:
	"""Não acusa o que depende de uma consulta ao eSocial ainda não feita (limite de acessos do eSocial):
	admissão espera a janela 'admissao'; desligamento, a sua ou a da folha; o resto, a da folha."""
	pend = set(pendentes)
	if not pend:
		return achados
	saida = []
	for a in achados:
		if a.regra == "CONC-ADM":
			espera = "admissao" in pend
		elif a.regra == "CONC-DESL":
			espera = bool(pend & {"desligamento", "folha"})
		else:
			espera = "folha" in pend
		if not espera:
			saida.append(a)
	return saida


def _o_que_veio(eventos: list) -> str:
	"""Diz o que foi baixado deste CPF (ajuda a separar "não transmitido" de "não baixado")."""
	if not eventos:
		return "Nenhum evento deste CPF foi baixado do eSocial."
	tipos = ", ".join(sorted({x.tipo for x in eventos}))
	return f"Do eSocial vieram {len(eventos)} outro(s) evento(s) deste CPF ({tipos})."


def _contrato(e: EntradaConferencia, c: ColaboradorPrograma, eventos: list) -> list[Achado]:
	saida = []
	admissoes = [x for x in eventos if x.tipo == "S-2200"]
	if _no_periodo(c.admissao, e.inicio, e.fim):
		if not admissoes:
			saida.append(
				Achado(
					"CONC-ADM",
					c.cpf,
					c.nome,
					f"Falta o evento: no programa (cadastro do colaborador) a admissão é {_d(c.admissao)}; no eSocial "
					f"não há S-2200 deste CPF. {_o_que_veio(eventos)}",
					"S-2200",
				)
			)
		elif all(x.data != c.admissao for x in admissoes):
			saida.append(
				Achado(
					"CONC-ADM",
					c.cpf,
					c.nome,
					f"Data diferente: no programa (cadastro do colaborador) a admissão é {_d(c.admissao)}; no "
					f"eSocial (S-2200, recibo {admissoes[-1].recibo or 'sem número'}) é {_d(admissoes[-1].data)}.",
					"S-2200",
				)
			)
	desligamentos = [x for x in eventos if x.tipo == "S-2299"]
	if _no_periodo(c.desligamento, e.inicio, e.fim):
		if not desligamentos:
			saida.append(
				Achado(
					"CONC-DESL",
					c.cpf,
					c.nome,
					f"Falta o evento: no programa (cadastro do colaborador) o desligamento é "
					f"{_d(c.desligamento)}; no eSocial não há S-2299 deste CPF. {_o_que_veio(eventos)}",
					"S-2299",
				)
			)
		elif all(x.data != c.desligamento for x in desligamentos):
			saida.append(
				Achado(
					"CONC-DESL",
					c.cpf,
					c.nome,
					f"Data diferente: no programa (cadastro do colaborador) o desligamento é "
					f"{_d(c.desligamento)}; no eSocial (S-2299) é {_d(desligamentos[-1].data)}.",
					"S-2299",
				)
			)
	# salário: o último S-2200/S-2206 com data até o fim da competência
	contratos = sorted(
		(
			x
			for x in eventos
			if x.tipo in ("S-2200", "S-2206") and x.salario is not None and x.data and x.data <= e.fim
		),
		key=lambda x: x.data,
	)
	if contratos and c.salario is not None:
		ultimo = contratos[-1]
		if abs(dinheiro(ultimo.salario) - dinheiro(c.salario)) > TOLERANCIA:
			saida.append(
				Achado(
					"CONC-SAL",
					c.cpf,
					c.nome,
					f"Salário vigente no programa {_br(c.salario)}; o eSocial tem {_br(ultimo.salario)} "
					f"({ultimo.tipo} de {_d(ultimo.data)}).",
					ultimo.tipo,
					dinheiro(c.salario),
					dinheiro(ultimo.salario),
				)
			)
		if len(contratos) >= 2 and dinheiro(contratos[-1].salario) < dinheiro(contratos[-2].salario):
			if _no_periodo(contratos[-1].data, e.inicio, e.fim):
				saida.append(
					Achado(
						"ANOM-SAL-05",
						c.cpf,
						c.nome,
						f"O salário declarado caiu de {_br(contratos[-2].salario)} para {_br(contratos[-1].salario)} "
						f"em {_d(contratos[-1].data)}.",
						contratos[-1].tipo,
						dinheiro(contratos[-2].salario),
						dinheiro(contratos[-1].salario),
					)
				)
	aumentos = _aumentos(c, contratos, e.fim)
	if aumentos >= 2:
		saida.append(
			Achado(
				"ANOM-SAL-01",
				c.cpf,
				c.nome,
				f"{aumentos} aumentos de salário nos últimos 12 meses (fora o reajuste da CCT, confira).",
				"S-2206",
			)
		)
	return saida


def _aumentos(c: ColaboradorPrograma, contratos: list, fim: date) -> int:
	"""Quantos aumentos com vigência nos últimos 12 meses (um valor por data; o do eSocial vence o do programa)."""
	desde = _meses_antes(fim, MESES_AUMENTOS - 1)
	por_data = {d: dinheiro(v) for d, v in c.salarios_12m}
	por_data.update({x.data: dinheiro(x.salario) for x in contratos})
	serie = sorted(por_data.items())
	return sum(1 for (_d0, v0), (d1, v1) in pairwise(serie) if v1 > v0 and d1 >= desde)


def _afastamentos(e: EntradaConferencia, c: ColaboradorPrograma, eventos: list) -> list[Achado]:
	saida = []
	declarados = [x for x in eventos if x.tipo == "S-2230"]
	for af in c.afastamentos:
		if not (af.inicio <= e.fim and af.fim >= e.inicio):
			continue
		dias = (af.fim - af.inicio).days + 1
		if (
			af.tipo != "ferias" and dias < DIAS_AFASTAMENTO_S2230
		):  # licença curta e atestado até 15 dias: sem S-2230
			continue
		if any(x.data and abs((x.data - af.inicio).days) <= 1 for x in declarados):
			continue
		nomes = {"ferias": "Férias", "atestado": "Atestado", "licenca": "Licença"}
		saida.append(
			Achado(
				"CONC-AFAST",
				c.cpf,
				c.nome,
				f"{nomes.get(af.tipo, af.tipo)} de {_d(af.inicio)} a {_d(af.fim)} ({dias} dias) sem S-2230 no eSocial.",
				"S-2230",
			)
		)
	return saida


def _cobre(afastamentos: Iterable, dia: date) -> bool:
	return any(a.inicio <= dia <= a.fim for a in afastamentos)


def _operacao(e: EntradaConferencia, c: ColaboradorPrograma, eventos: list, remun: list) -> list[Achado]:
	saida = []
	declarados = [
		Afastamento(x.data, x.data_fim or e.fim, "declarado")
		for x in eventos
		if x.tipo == "S-2230" and x.data
	]
	total = sum((r.valor for x in remun for r in x.rubricas if r.valor > 0), Decimal(0))
	sem_batida = not c.dias_com_batida
	# "fantasma": nenhuma batida e nenhum afastamento (programa ou eSocial) que explique a ausência
	if remun and total > 0 and sem_batida and not c.afastamentos and not declarados:
		saida.append(
			Achado(
				"ANOM-OP-01",
				c.cpf,
				c.nome,
				f"O eSocial tem {_br(total)} de remuneração e o colaborador não tem nenhuma batida na competência.",
				"S-1200",
				None,
				total,
			)
		)
	deslig = [x.data for x in eventos if x.tipo == "S-2299" and x.data]
	estranhos = sorted(d for d in c.dias_com_batida if _cobre(declarados, d) or any(d > dd for dd in deslig))
	if estranhos:
		saida.append(
			Achado(
				"ANOM-OP-02",
				c.cpf,
				c.nome,
				"Batida em dia de afastamento declarado ou depois do desligamento: "
				+ ", ".join(f"{d:%d/%m}" for d in estranhos[:10])
				+ ("…" if len(estranhos) > 10 else "")
				+ ".",
				"S-2230" if any(_cobre(declarados, d) for d in estranhos) else "S-2299",
			)
		)
	return saida


def _rpa(e: EntradaConferencia, r: RpaPrograma, eventos: list) -> list[Achado]:
	remun = [x for x in eventos if x.tipo == "S-1200" and x.competencia == e.competencia]
	declarado = sum(
		(it.valor for x in remun for it in x.rubricas if it.categoria == CATEGORIA_CI and it.valor > 0),
		Decimal(0),
	)
	esperado = dinheiro(r.bruto)
	if not remun or declarado == 0:
		return [
			Achado(
				"CONC-RPA",
				r.cpf,
				r.nome,
				f"RPA pago de {_br(esperado)} na competência e nada declarado como autônomo no eSocial.",
				"S-1200",
				esperado,
				Decimal(0),
			)
		]
	if abs(dinheiro(declarado) - esperado) > TOLERANCIA:
		return [
			Achado(
				"CONC-RPA",
				r.cpf,
				r.nome,
				f"RPA bruto de {_br(esperado)} no programa e {_br(declarado)} declarado no eSocial.",
				"S-1200",
				esperado,
				dinheiro(declarado),
			)
		]
	return []


def _rubricas_ineditas(e: EntradaConferencia, eventos: list) -> list[Achado]:
	if not e.rubricas_historico:  # sem histórico (primeiros meses) não dá para dizer o que é inédito
		return []
	saida = []
	vistos: set = set()
	for ev in eventos:
		if ev.tipo != "S-1200" or ev.competencia != e.competencia:
			continue
		for r in ev.rubricas:
			if r.codigo in e.rubricas_historico or r.codigo in vistos:
				continue
			vistos.add(r.codigo)
			saida.append(
				Achado(
					"ANOM-RUB-01",
					ev.cpf,
					"",
					f"Rubrica {r.codigo} ({_br(r.valor)}) não foi usada nos últimos {MESES_RUBRICA_INEDITA} meses.",
					"S-1200",
					None,
					dinheiro(r.valor),
				)
			)
	return saida


def resumo(achados: Iterable[Achado]) -> dict:
	lista = list(achados)
	return {
		"erros": sum(1 for a in lista if a.tipo == ERRO),
		"avisos": sum(1 for a in lista if a.tipo == AVISO),
		"pessoas": len({a.cpf for a in lista}),
	}


SEM_DADOS = "Sem dados do eSocial"


EM_ANDAMENTO = "Consulta em andamento"


def situacao(
	achados: Iterable[Achado],
	justificados: Iterable[str] = (),
	eventos: int | None = None,
	pendentes: int = 0,
) -> str:
	"""Situação da conferência: 'Com erros', 'Avisos pendentes' ou 'Conferida' (justificados = chaves já tratadas).
	Nenhum evento baixado e nada apontado = 'Sem dados do eSocial' (nunca 'Conferida' sem ter com o que comparar)."""
	tratados = set(justificados)
	abertos = [a for a in achados if chave(a) not in tratados]
	if any(a.tipo == ERRO for a in abertos):
		return "Com erros"
	if abertos:
		return "Avisos pendentes"
	if pendentes:
		return EM_ANDAMENTO
	if eventos == 0:
		return SEM_DADOS
	return "Conferida"


def chave(a: Achado) -> str:
	"""Identifica o achado entre uma conferência e a seguinte (para não perder a justificativa)."""
	resumo = hashlib.sha1(a.descricao.encode("utf-8")).hexdigest()[:16]
	return f"{a.regra}|{a.cpf}|{resumo}"


def competencia_de(dia: date) -> str:
	return _mes(dia)
