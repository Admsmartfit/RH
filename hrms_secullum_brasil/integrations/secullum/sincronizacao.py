"""Sincronização programa → Secullum (docs/PRD-sincronizacao-secullum.md). Python puro: travas, catálogo de casos de
teste e as operações (rota, método, corpo) de cada tipo de envio.

O programa **nunca cria nem altera justificativas** no Secullum (RH, 27/11/2026): usa só as que já existem lá.

O Frappe (ingestion/sincronizacao.py) decide **quando** enviar e grava a fila; aqui fica **o que** enviar.
"""

from dataclasses import dataclass
from datetime import date

# ------------------------------------------------------------------ tipos de envio e travas (SS-1)

CARTAO = "cartao"  # correção de batida/abono do cartão (fila própria, docs/PRD-cartao-ponto.md)
FOLGA_ESCALA = "folga_escala"
JUSTIFICATIVA_DIA = "justificativa_dia"
HORISTA = "horista"  # falta/atestado do horista com a quantidade do dia (AT/FT)
AFASTAMENTO = "afastamento"
JUSTIFICATIVA_CADASTRO = "justificativa_cadastro"
ESTRUTURA = "estrutura"
HORARIO_FUNCIONARIO = "horario_funcionario"

TIPOS = (
	CARTAO,
	FOLGA_ESCALA,
	JUSTIFICATIVA_DIA,
	HORISTA,
	AFASTAMENTO,
	JUSTIFICATIVA_CADASTRO,
	ESTRUTURA,
	HORARIO_FUNCIONARIO,
)
NOMES_TIPOS = {
	CARTAO: "Correções do cartão",
	FOLGA_ESCALA: "Folgas da escala",
	JUSTIFICATIVA_DIA: "Licenças do dia",
	HORISTA: "Falta e atestado do horista",
	AFASTAMENTO: "Afastamentos",
	JUSTIFICATIVA_CADASTRO: "Cadastro de justificativas",
	ESTRUTURA: "Estrutura (gestor da unidade)",
	HORARIO_FUNCIONARIO: "Troca de horário do funcionário",
}

# tipos desligados no código (decisão do RH): a trava não sai de Bloqueado e nem o caso de teste envia; para religar,
# tirar daqui. Estrutura (04/11/2026): os gestores não usam o Secullum, trabalham no painel do programa.
DESATIVADOS = {
	ESTRUTURA: "Envio da estrutura (gestor da unidade) desativado no programa: os gestores não usam o Secullum.",
	# RH, 27/11/2026: o programa não cria justificativas no Secullum; licenças e atestados vão como afastamento
	JUSTIFICATIVA_CADASTRO: "O programa não cria nem altera justificativas no Secullum (RH, 27/11/2026).",
	JUSTIFICATIVA_DIA: "Licenças e atestados vão ao Secullum como afastamento (RH, 27/11/2026).",
	HORISTA: "Falta e atestado do horista não vão mais como AT/FT (RH, 27/11/2026): atestado vai como afastamento "
	"e o abono de horas vira tarefa de Ajuste parcial.",
}

BLOQUEADO, TESTE, LIGADO = "Bloqueado", "Teste", "Ligado"
MODOS = (BLOQUEADO, TESTE, LIGADO)


def pode_enviar(
	modo: str, *, caso_aberto: bool, empresa_liberada: bool = True, suspenso: bool = False
) -> tuple[bool, str]:
	"""(pode, motivo). Em Teste, só quem tem caso de teste aberto; em Ligado, só as empresas liberadas (SS-9)."""
	if suspenso:
		return False, "Envio ao Secullum suspenso na configuração."
	if modo == BLOQUEADO or modo not in MODOS:
		return False, "Trava em Bloqueado."
	if modo == TESTE:
		return (
			(True, "") if caso_aberto else (False, "Trava em Teste: só para quem tem caso de teste aberto.")
		)
	if not empresa_liberada and not caso_aberto:
		return False, "Empresa ainda não liberada para este envio."
	return True, ""


# ------------------------------------------------------------------ catálogo de casos de teste (10.2)


@dataclass(frozen=True)
class CasoDeTeste:
	codigo: str
	tipo: str
	descricao: str
	esperado: str
	obrigatorio: bool = True
	envia: bool = True  # False = só conferência manual (o envio é de outro fluxo)
	precisa_colaborador: bool = True


CATALOGO = (
	CasoDeTeste(
		"T-F1",
		FOLGA_ESCALA,
		"Folga num dia futuro de trabalho",
		"Cartão do dia: FOLGA nas colunas do período; sem falta",
	),
	CasoDeTeste(
		"T-F2",
		FOLGA_ESCALA,
		"Folga só no grupo 1 vale para o dia inteiro?",
		"Cartão do dia inteiro como folga (senão: anotar que precisa de todos os grupos)",
	),
	CasoDeTeste("T-F3", FOLGA_ESCALA, "Desfazer a folga", "Cartão do dia volta ao normal"),
	CasoDeTeste(
		"T-F4",
		FOLGA_ESCALA,
		"Folga num dia em que a pessoa bateu ponto",
		"Secullum recusa; o programa mostra o aviso e nada muda no cartão",
	),
	CasoDeTeste("T-F5", FOLGA_ESCALA, "Folga num domingo (revezamento)", "Cartão do domingo: FOLGA"),
	CasoDeTeste("T-A1", AFASTAMENTO, "Afastamento de 3 dias", "Os 3 dias com a justificativa do afastamento"),
	CasoDeTeste("T-A2", AFASTAMENTO, "Desfazer o afastamento", "Os 3 dias voltam ao normal"),
	CasoDeTeste(
		"T-A3",
		AFASTAMENTO,
		"Atestado de 1 dia como afastamento (ATESTAD)",
		"Cadastro de afastamento com o dia e ATESTAD; o dia inteiro abonado no cartão",
	),
	CasoDeTeste(
		"T-H1",
		HORARIO_FUNCIONARIO,
		"Troca de horário na data de início (Alteração de Jornada)",
		"Funcionário com o horário novo a partir da data",
		envia=False,
	),
	CasoDeTeste(
		"T-H2",
		HORARIO_FUNCIONARIO,
		"Dias anteriores à troca não mudam",
		"Totais dos dias anteriores iguais aos de antes da troca",
		envia=False,
	),
	CasoDeTeste(
		"T-C1",
		CARTAO,
		"Inclusão de batida pelo cartão do programa",
		"Batida manual na coluna certa; as batidas do relógio só mudam de coluna (mesma origem, nada desconsiderado)",
		envia=False,
	),
	CasoDeTeste(
		"T-C2", CARTAO, "Desconsiderar batida pelo cartão do programa", "Batida desconsiderada", envia=False
	),
	CasoDeTeste(
		"T-E1",
		ESTRUTURA,
		"Estrutura da unidade com o gestor",
		"Estruturas → a unidade com o responsável e os funcionários",
		precisa_colaborador=False,
	),
)
POR_CODIGO = {c.codigo: c for c in CATALOGO}


def casos_do_tipo(tipo: str) -> list[CasoDeTeste]:
	return [c for c in CATALOGO if c.tipo == tipo]


def faltando_para_ligar(tipo: str, aprovados: set[str]) -> list[str]:
	"""Casos obrigatórios do tipo ainda não aprovados (a trava só vai a Ligado com a lista vazia)."""
	return [c.codigo for c in casos_do_tipo(tipo) if c.obrigatorio and c.codigo not in aprovados]


# ------------------------------------------------------------------ afastamentos e Ajuste parcial (RH, 27/11/2026)


def hhmm(minutos: int) -> str:
	return f"{minutos // 60:02d}:{minutos % 60:02d}"


# Leave Type do programa -> justificativa que JÁ EXISTE no Secullum. Toda licença (atestado de 1 dia ou mais, férias,
# licenças) vai como afastamento (Cadastro de afastamento), que abona o dia inteiro sozinho. Licença sem linha aqui
# (ex.: não remunerada) não vai ao Secullum.
LICENCAS = {
	"Atestado Médico": "ATESTAD",
	"Férias": "FERIAS",
	"Casamento": "L-GALA",
	"Falecimento": "FALECIM",
	"Licença-paternidade": "L-PATER",
	"Licença-maternidade": "L-MATER",
	"Recesso de Estagio": "RECES",
	"Doação de sangue": "LICENÇA",
	"Alistamento eleitoral": "LICENÇA",
	"Comparecimento em juízo": "LICENÇA",
	"Vestibular": "LICENÇA",
	"Acompanhar consulta da gestante": "LICENÇA",
	"Filho até 6 anos ao médico": "LICENÇA",
	"Exames preventivos de câncer": "LICENÇA",
}


def motivo_do_afastamento(leave_type: str, referencia: str) -> str:
	"""Motivo do Cadastro de afastamento (nunca o CID: só o tipo e o número do registro do programa)."""
	return f"{leave_type} ({referencia})"[:100]


@dataclass(frozen=True)
class AjusteParcial:
	"""Tarefa do RH no Secullum: a API não tem a rota do Ajuste parcial (abono de horas do dia)."""

	titulo: str
	passos: list[str]


def ajuste_parcial(
	nome: str, dia: date, minutos: int, motivo: str, *, retirar: bool = False
) -> AjusteParcial:
	"""Passo a passo do Ajuste parcial de `minutos` no dia (comparecimento ao médico, intervalo incluído...).
	`motivo` vai ao Secullum: precisa ser neutro (engine/texto_externo.py)."""
	quanto, quando = hhmm(minutos), dia.strftime("%d/%m/%Y")
	if retirar:
		return AjusteParcial(
			f"Retirar Ajuste parcial de {quanto} de {nome} em {quando}",
			[
				f"Secullum → Movimentações → Cartão Ponto → {nome} → período com o dia {quando}.",
				f"No dia {quando}, abra o Ajuste parcial e apague o lançamento de {quanto}.",
				'Volte aqui e clique em "Marcar como feita": o programa relê o Ajuste do dia.',
			],
		)
	return AjusteParcial(
		f"Ajuste parcial de {quanto} para {nome} em {quando}",
		[
			f"Secullum → Movimentações → Cartão Ponto → {nome} → período com o dia {quando}.",
			f"No dia {quando}, abra o Ajuste parcial e lance {quanto} com o motivo: {motivo}.",
			"Confira nos totais do dia que a coluna Ajuste aumentou.",
			'Volte aqui e clique em "Marcar como feita": o programa relê o Ajuste do dia.',
		],
	)


def minutos_hhmm(valor) -> int:
	""" "01:30" → 90; vazio/None → 0."""
	texto = str(valor or "").strip()
	if ":" not in texto:
		return 0
	h, m = texto.split(":")[:2]
	try:
		return int(h) * 60 + int(m)
	except ValueError:
		return 0


def ajuste_conferido(registro: dict | None, minutos: int, *, retirar: bool = False) -> bool:
	"""O Ajuste do dia no cartão do Secullum mostra o lançamento? (retirar: não sobrou nenhum)."""
	ajuste = minutos_hhmm((registro or {}).get("Ajuste"))
	return ajuste == 0 if retirar else ajuste >= minutos


# ------------------------------------------------------------------ operações


@dataclass(frozen=True)
class Operacao:
	metodo: str
	rota: str
	corpo: dict | None = None
	params: dict | None = None

	def descricao(self) -> str:
		corpo = self.corpo or {}
		alvo = (
			corpo.get("Justificativa")
			or corpo.get("justificativaNome")
			or corpo.get("Hora")
			or (f"{corpo['ColunaOrigem']} → {corpo['ColunaDestino']}" if "ColunaOrigem" in corpo else "")
			or corpo.get("Coluna")
			or ""
		)
		return f"{self.metodo} {self.rota} {alvo}".strip()

	def como_dict(self) -> dict:
		return {"metodo": self.metodo, "rota": self.rota, "corpo": self.corpo, "params": self.params}


def op_justificativa_dia(cpf: str, dia: date, nome: str, grupos: int = 1) -> list[Operacao]:
	return [
		Operacao(
			"POST",
			"CartaoPonto/Justificativa",
			{"Cpf": cpf, "Data": dia.isoformat(), "Grupo": grupo, "Justificativa": nome},
		)
		for grupo in range(1, max(grupos, 1) + 1)
	]


def cabe_no_dia(registro: dict | None) -> tuple[bool, str]:
	"""Pode lançar a justificativa do dia (folga)? Nunca em dia com batida. (pode, motivo)."""
	if tem_batida(registro):
		return False, "o colaborador bateu ponto no dia"
	return True, ""


def sem_apagar_batida(registro: dict | None, operacoes: list[dict]) -> tuple[list[dict], list[str]]:
	"""Trava da batida do relógio (RH, 04/11/2026): o DELETE CartaoPonto destas filas serve só para tirar uma
	justificativa; numa coluna com horário ele desconsideraria a batida. (operações que podem ir, colunas puladas)."""
	registro = registro or {}
	vao, puladas = [], []
	for op in operacoes:
		coluna = (op.get("corpo") or {}).get("Coluna")
		valor = str(registro.get(coluna) or "")
		if op.get("metodo") == "DELETE" and op.get("rota") == "CartaoPonto" and ":" in valor:
			puladas.append(f"{coluna}={registro.get(coluna)}")
			continue
		vao.append(op)
	return vao, puladas


def op_retirar_justificativa_dia(cpf: str, dia: date, motivo: str, grupos: int = 1) -> list[Operacao]:
	"""DELETE CartaoPonto na Entrada do grupo: com justificativa na coluna, o Secullum apaga o grupo."""
	return [
		Operacao(
			"DELETE",
			"CartaoPonto",
			{"Cpf": cpf, "Data": dia.isoformat(), "Coluna": f"Entrada{g}", "Motivo": motivo},
		)
		for g in range(1, max(grupos, 1) + 1)
	]


def op_afastamento(cpf: str, inicio: date, fim: date, justificativa: str, motivo: str) -> Operacao:
	return Operacao(
		"POST",
		"FuncionariosAfastamentos",
		{
			"cpf": cpf,
			"inicio": inicio.isoformat(),
			"fim": fim.isoformat(),
			"motivo": motivo[:100],
			"justificativaNome": justificativa,
		},
	)


def op_retirar_afastamento(cpf: str, inicio: date, fim: date) -> Operacao:
	return Operacao(
		"DELETE",
		"FuncionariosAfastamentos/Cpf",
		params={"dataInicio": inicio.isoformat(), "dataFim": fim.isoformat(), "funcionarioCpf": cpf},
	)


def op_estrutura(descricao: str, responsaveis: list[str], funcionarios: list[str]) -> Operacao:
	return Operacao(
		"POST",
		"Estruturas",
		{
			"descricao": descricao[:100],
			"responsaveis": [{"cpf": c} for c in responsaveis],
			"funcionariosVinculados": [{"cpf": c} for c in funcionarios],
		},
	)


# ------------------------------------------------------------------ conferência depois do envio


def justificativa_no_cartao(registro: dict | None, nome: str, grupo: int = 1) -> bool:
	return bool(registro) and str(registro.get(f"Entrada{grupo}") or "").strip().upper() == nome.upper()


def tem_batida(registro: dict | None) -> bool:
	"""O dia tem alguma hora (batida) nas colunas do cartão do Secullum."""
	if not registro:
		return False
	return any(":" in str(registro.get(f"{t}{n}") or "") for n in range(1, 6) for t in ("Entrada", "Saida"))


def afastamento_presente(afastamentos: list[dict], cpf: str, inicio: date, fim: date) -> bool:
	def dig(v):
		return "".join(c for c in str(v or "") if c.isdigit())

	for a in afastamentos:
		mesmo = dig(a.get("Cpf") or a.get("FuncionarioCpf")) == dig(cpf)
		if (
			mesmo
			and str(a.get("Inicio"))[:10] == inicio.isoformat()
			and str(a.get("Fim"))[:10] == fim.isoformat()
		):
			return True
	return False
