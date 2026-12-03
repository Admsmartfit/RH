"""Simulador de funcionário (docs/PRD-simulador-funcionario.md): roteiros com os problemas de ponto e os fluxos do
sistema, da admissão à demissão, para o administrador testar como se fosse um colaborador.

Regra pura: os roteiros (passos, batidas, ações do sistema e tarefas do participante), as datas, o CPF fictício,
quando avançar sozinho e a lista do que falta fazer. A gravação fica em apuracao/simulador.py.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from hashlib import sha256

from hrms_secullum_brasil.engine.documentos import cpf_valido

EMPRESA = "EMPRESA SIMULADA (TESTE)"  # das simulações antigas (antes de uma empresa por simulação)
SIGLA = "SIMT"
PREFIXO_EMPRESA = "SIMULAÇÃO"
NASCIMENTO = date(2001, 1, 1)
# CPF simples para o participante digitar (pedido do administrador, 02/12/2026); não tem dígito válido, então só a
# empresa de simulação o aceita (configuracao_ponto/employee._normalizar_documentos)
CPF_SIMULACAO = "11122233344"
AVANCO_PADRAO_MIN = 60
DIAS = 7  # roteiro de uma semana

SEMANA, MES = "semana", "mes"
SEG, TER, QUA, QUI, SEX, SAB, DOM = range(7)

# ------------------------------------------------------------------ tarefas do participante (chave → texto padrão)
# A conferência de cada chave fica em apuracao/simulador.py (VERIFICACOES); "manual" = o participante marca.

ACEITE = "aceite"
D1_RESPONDIDO = "d1_respondido"
D1_APROVADO = "d1_aprovado"
D1_RECUSADO = "d1_recusado"
ATESTADO = "atestado"
TERMO_EMITIDO = "termo_emitido"
TERMO_ASSINADO = "termo_assinado"
TERMO_NAO_RECONHECE = "termo_nao_reconhece"
TERMO_RECUSADO = "termo_recusado"
ASO = "aso"
EPI = "epi"
ABONO_PARCIAL = "abono_parcial"
FALTA_JUSTIFICADA = "falta_justificada"
LICENCA_NR = "licenca_nr"
LICENCA = "licenca"
FERIAS = "ferias"
ATESTADO_CID = "atestado_cid"
AVISO_ATRASO = "aviso_atraso"
COBRANCA = "cobranca"
FECHAMENTO_BANCO = "fechamento_banco"
FECHAMENTO_PONTO = "fechamento_ponto"
INTERVALO_HORISTA = "intervalo_horista"
FILA_CONFERIDA = "fila_conferida"
CIENTE_HORISTA = "ciente_horista"
DISPONIBILIDADE = "disponibilidade"
ESCALA_PUBLICADA = "escala_publicada"
CONVITE = "convite"
COBERTURA = "cobertura"
TROCA_ESCALA = "troca_escala"
ALTERACAO_HORARIO = "alteracao_horario"
HORARIO_ASSINADO = "horario_assinado"
CELULAR_TROCADO = "celular_trocado"
ACEITE_REVOGADO = "aceite_revogado"
MANUAL = "manual"  # o participante confere na tela e marca como feita

TAREFAS = {
	ACEITE: "Pelo celular: abra o link de aceite, informe o CPF e a data de nascimento da simulação e aceite o "
	"WhatsApp do ponto.",
	D1_RESPONDIDO: "Pelo celular: responda a mensagem do dia seguinte (link → CPF + código).",
	D1_APROVADO: "Como gestor/RH: no cartão ponto do colaborador (ou no quadro de tarefas), aprove a resposta.",
	D1_RECUSADO: "Como gestor/RH: no cartão ponto do colaborador, RECUSE a resposta, com o motivo.",
	ATESTADO: "Como RH: no cartão ponto do colaborador, lance o atestado (Lançar ausência → Atestado).",
	TERMO_EMITIDO: "Como RH: na tela Termos do painel, emita o termo de ocorrências do colaborador.",
	TERMO_ASSINADO: "Pelo celular: abra o link do termo que chegou no WhatsApp e assine.",
	TERMO_NAO_RECONHECE: "Pelo celular: leia o termo (data, ocorrência e o que você informou), deixe uma observação para o RH e assine.",
	TERMO_RECUSADO: "Como RH: no termo, registre que o colaborador se recusou a assinar, com duas testemunhas.",
	ASO: "Como RH: registre o ASO admissional do colaborador (Desk → ASO).",
	EPI: "Como RH: registre a entrega do uniforme ao colaborador (Desk → Entrega de EPI).",
	ABONO_PARCIAL: 'Como RH: no cartão ponto, abone as horas do dia com o motivo "Declaração de comparecimento".',
	FALTA_JUSTIFICADA: "Como RH: no cartão ponto, lance a falta justificada (Lançar ausência → Falta justificada).",
	LICENCA_NR: "Como RH: no cartão ponto, lance a licença não remunerada do dia.",
	LICENCA: "Como RH: no cartão ponto, lance a licença (Lançar ausência → Férias/licença/afastamento).",
	FERIAS: "Como RH: no cartão ponto, lance as férias (Lançar ausência → Férias/licença/afastamento → Férias).",
	ATESTADO_CID: "Como RH Saúde: lance o Atestado Médico com o CID (Desk → Atestado Médico).",
	AVISO_ATRASO: 'Como RH: na tela Termos, use "Avisar por WhatsApp" para o atraso do colaborador.',
	COBRANCA: "Como RH: na Central de inconsistências, cobre a pendência pelo WhatsApp (Cobrar).",
	FECHAMENTO_BANCO: "Como RH: feche o banco de horas do colaborador (Desk → Fechamento Banco de Horas).",
	FECHAMENTO_PONTO: "Como RH: faça o Fechamento de Ponto da empresa simulada, calcule a prévia e envie.",
	INTERVALO_HORISTA: "Como RH: lance o intervalo do dia pelo link da lista que chegou no WhatsApp (ou na "
	"Central de inconsistências).",
	FILA_CONFERIDA: "Como RH: na fila de conferência do WhatsApp (Central → Mensagens), envie ou descarte a "
	"mensagem oficial de horas não autorizadas.",
	CIENTE_HORISTA: 'Como gestor: no alerta do horista que chegou no WhatsApp/painel, marque "Ciente".',
	DISPONIBILIDADE: "Como RH: na tela Escalas, peça a disponibilidade; pelo celular, responda; depois aprove.",
	ESCALA_PUBLICADA: "Como RH: na tela Escalas, monte os turnos do colaborador nos próximos dias e publique.",
	CONVITE: "Como RH: na tela Escalas, convide o colaborador para um turno extra; pelo celular, aceite.",
	COBERTURA: "Pelo celular: aceite a oferta de cobertura da falta do colega (primeiro que aceitar ganha).",
	TROCA_ESCALA: "Como RH: crie e aprove uma Troca de Escala do colaborador (Desk → Troca de Escala).",
	ALTERACAO_HORARIO: "Como RH: no painel (Colaborador → Horário), mude o horário fixo do colaborador para o perfil "
	"SIM-40H e envie para assinatura.",
	HORARIO_ASSINADO: "Pelo celular: abra o documento do novo horário e assine (CPF + código).",
	CELULAR_TROCADO: "Como RH: troque o celular do colaborador no cadastro e depois volte para o seu (o aceite "
	"volta a Pendente); depois aceite de novo pelo link.",
	ACEITE_REVOGADO: "Como RH: revogue o aceite do WhatsApp do colaborador (painel → Colaborador) e depois aceite de "
	"novo pelo link.",
	MANUAL: "Confira na tela e marque como feita.",
}
# as tarefas que seguram o avanço automático (sem elas o resto do roteiro não faz sentido)
SEGURAM = frozenset({ACEITE, TERMO_ASSINADO, TERMO_NAO_RECONHECE, TERMO_RECUSADO})
CONCLUEM = (TERMO_ASSINADO, TERMO_NAO_RECONHECE, TERMO_RECUSADO)  # termo resolvido → pode concluir

# ------------------------------------------------------------------ ações do sistema (o que um job ou o RH faria)
FERIADO = "feriado"  # o dia vira feriado na lista da empresa simulada antes das batidas
PRAZO_D1 = "prazo_d1"  # o prazo do D+1 venceu sem resposta (escalonar)
COBRAR_TERMO = "cobrar_termo"  # o prazo do termo venceu: cobrança do gestor
MONITORAMENTO = "monitoramento"  # monitoramento dos horistas
LISTA_RH_HORISTA = "lista_rh_horista"  # a lista diária dos horistas sem intervalo, ao RH (o participante)
ALERTAS = "alertas"  # ASO, treinamento, EPI e CREF
D1_DE_NOVO = "d1_de_novo"  # D+1 do dia anterior de novo (pendência nova depois da aprovação)
ESCALA_PASSADA = "escala_passada"  # a escala da semana simulada, como se já estivesse publicada
VAGA_COBERTURA = "vaga_cobertura"  # um colega avisa a falta: vaga aberta para daqui a 3 dias
RASCUNHO_ESQUECIDO = "rascunho_esquecido"
PREVIDENCIARIO = "previdenciario"  # alerta do INSS (atestados acima de 15 dias)
FERIAS_CONCESSAO = "ferias_concessao"  # concessão de 30 dias de férias (Leave Allocation)
ACOES = (
	FERIADO,
	PRAZO_D1,
	COBRAR_TERMO,
	MONITORAMENTO,
	LISTA_RH_HORISTA,
	ALERTAS,
	D1_DE_NOVO,
	ESCALA_PASSADA,
	VAGA_COBERTURA,
	RASCUNHO_ESQUECIDO,
	PREVIDENCIARIO,
	FERIAS_CONCESSAO,
)


@dataclass(frozen=True)
class Tarefa:
	chave: str
	texto: str = ""  # vazio = o texto padrão de TAREFAS

	@property
	def descricao(self) -> str:
		return self.texto or TAREFAS[self.chave]


@dataclass(frozen=True)
class Passo:
	indice: int  # 0 = admissão
	titulo: str
	acontece: str
	dia: int | None = None  # dias desde o início (batidas e apuração); None = sem dia (planejamento ou fim)
	batidas: tuple[str, ...] = ()
	acoes: tuple[str, ...] = ()
	tarefas: tuple[Tarefa, ...] = ()
	fim: bool = False  # o último dia do período (o mês tem tamanho variável)
	aviso: bool = True  # False = ausência já lançada antes (férias, licença): o D+1 do dia não sai


@dataclass(frozen=True)
class Roteiro:
	chave: str
	titulo: str
	resumo: str
	periodo: str  # SEMANA (semana passada) ou MES (mês passado)
	jornada: str  # SIM-44H, SIM-HORISTA, SIM-ESCALA, SIM-ESTAGIO, SIM-PROFESSOR
	cargo: str
	tipo_remuneracao: str
	salario: float  # mensal (ou hora/hora-aula)
	normal: dict[int, tuple[str, ...]]  # batidas de um dia sem evento, por dia da semana
	passos: tuple[Passo, ...]
	banco_horas: bool = False
	pausa_paga: bool = False
	jornada_fragmentada: bool = False
	demitir: bool = True

	@property
	def ultimo(self) -> int:
		return self.passos[-1].indice


def _t(*chaves: str | tuple[str, str]) -> tuple[Tarefa, ...]:
	return tuple(Tarefa(*c) if isinstance(c, tuple) else Tarefa(c) for c in chaves)


UTIL = ("08:00", "12:00", "13:00", "17:00")
MEIO_PERIODO = ("08:00", "12:00")
NORMAL_44H = {SEG: UTIL, TER: UTIL, QUA: UTIL, QUI: UTIL, SEX: UTIL, SAB: MEIO_PERIODO}
TERMO_E_FIM = Passo(
	8,
	"Termo, demissão e espelho",
	"O RH emite o termo de ocorrências e o colaborador assina pelo celular. Depois vem a demissão no último dia (como "
	"se viesse do Secullum) e o cartão ponto no formato do Secullum.",
	tarefas=_t(TERMO_EMITIDO, TERMO_ASSINADO),
)

SEMANA_MENSALISTA = Roteiro(
	"semana",
	"Semana do mensalista",
	"Uma semana com os problemas mais comuns: atraso, hora extra, noturno, batida esquecida (WhatsApp), interjornada, "
	"intervalo curto, falta com atestado, saída antecipada, domingo, termo e demissão.",
	SEMANA,
	"SIM-44H",
	"Recepcionista",
	"Mensalista",
	2000,
	NORMAL_44H,
	(
		Passo(
			0,
			"Admissão",
			"O colaborador é admitido (como se viesse do Secullum) com horário de 44h: segunda a sexta 08:00-12:00 e "
			"13:00-17:00, sábado 08:00-12:00, domingo de repouso.",
			tarefas=_t(ACEITE),
		),
		Passo(
			1,
			"Primeiro dia, com batida repetida",
			"Dia normal, com pequenas diferenças dentro da tolerância e uma batida repetida (13:00 e 13:01).",
			0,
			("07:57", "12:02", "13:00", "13:01", "17:03"),
		),
		Passo(
			2,
			"Atraso e hora extra até a noite",
			"Chega 25 minutos atrasado e fica até 22:40: o atraso é compensado no dia, a hora extra passa do limite "
			"do dia e há adicional noturno.",
			1,
			("08:25", "12:00", "13:00", "22:40"),
		),
		Passo(
			3,
			"Interjornada e batida esquecida",
			"Volta às 07:00 (só 8h20 de descanso desde a saída de ontem) e esquece de bater a saída. No dia seguinte "
			"chega o WhatsApp da batida esquecida; depois da correção aprovada, o dia mostra a interjornada.",
			2,
			("07:00", "12:00", "13:00"),
			tarefas=_t(
				(
					D1_RESPONDIDO,
					"Pelo celular: responda a batida esquecida informando a saída de 17:00 (motivo: esquecimento).",
				),
				D1_APROVADO,
			),
		),
		Passo(
			4,
			"Intervalo curto",
			"Faz só 30 minutos de intervalo (o mínimo é 1 hora): intervalo intrajornada.",
			3,
			("08:00", "12:00", "12:30", "16:30"),
		),
		Passo(
			5,
			"Falta com atestado",
			"Não bate o ponto: falta. O RH recebe o atestado médico de 1 dia e lança no cartão.",
			4,
			(),
			tarefas=_t(ATESTADO),
		),
		Passo(
			6,
			"Saída antecipada no sábado",
			"Sai às 11:00 no sábado (o previsto é 12:00).",
			5,
			("08:00", "11:00"),
		),
		Passo(
			7,
			"Trabalho no domingo",
			"Trabalha das 09:00 às 13:00 no domingo, dia de repouso: hora extra de domingo.",
			6,
			("09:00", "13:00"),
		),
		TERMO_E_FIM,
	),
)

MES_MENSALISTA = Roteiro(
	"mes",
	"Mês do mensalista (banco de horas e fechamento)",
	"O mês passado inteiro: banco de horas, resposta recusada, falta e DSR, feriado, declaração de comparecimento, "
	"falta justificada, 7º dia, aviso sem resposta, licenças, atestado, aviso de atraso, termo assinado com observação, "
	"cobrança do gestor, VA e prêmio, ASO e uniforme, fechamento do banco e do ponto até a folha.",
	MES,
	"SIM-44H",
	"Recepcionista",
	"Mensalista",
	2000,
	NORMAL_44H,
	(
		Passo(
			0,
			"Admissão, ASO e uniforme",
			"Admissão na segunda-feira da semana do dia 1º, com banco de horas, VA e prêmio de assiduidade. O RH registra o "
			"ASO e a entrega do uniforme (o alerta de EPI aparece enquanto não registrar).",
			acoes=(ALERTAS,),
			tarefas=_t(ACEITE, ASO, EPI),
		),
		Passo(
			1,
			"Hora extra para o banco",
			"Fica até 18:30: 1h30 de crédito no banco de horas.",
			1,
			UTIL[:3] + ("18:30",),
		),
		Passo(2, "Atraso para o banco", "Chega 08:20: débito no banco de horas.", 2, ("08:20",) + UTIL[1:]),
		Passo(
			3,
			"Batida esquecida, resposta recusada",
			"Esquece a saída; responde pelo WhatsApp e o gestor recusa a resposta.",
			3,
			UTIL[:3],
			tarefas=_t(
				(
					D1_RESPONDIDO,
					"Pelo celular: responda a batida esquecida informando a saída de 17:00 (motivo: esquecimento).",
				),
				D1_RECUSADO,
			),
		),
		Passo(
			4,
			"Falta sem justificativa",
			"Não vem na sexta: falta. No domingo o DSR da semana é perdido.",
			4,
			(),
			tarefas=_t((MANUAL, "Confira no cartão: a falta de sexta e o DSR perdido no domingo.")),
		),
		Passo(
			5,
			"Feriado trabalhado",
			"Quarta-feira vira feriado e o colaborador trabalha de manhã: hora extra de feriado.",
			9,
			MEIO_PERIODO,
			acoes=(FERIADO,),
		),
		Passo(
			6,
			"Declaração de comparecimento",
			"Sai às 15:00 para uma consulta e traz a declaração de comparecimento.",
			10,
			UTIL[:3] + ("15:00",),
			tarefas=_t(ABONO_PARCIAL),
		),
		Passo(
			7,
			"Falta justificada",
			"Falta com justificativa (não abona o dia).",
			11,
			(),
			tarefas=_t(FALTA_JUSTIFICADA),
		),
		Passo(
			8,
			"Intervalo curto",
			"Faz só 30 minutos de intervalo: intrajornada.",
			16,
			("08:00", "12:00", "12:30", "16:30"),
		),
		Passo(
			9,
			"Batida esquecida sem resposta",
			"Esquece a saída e NÃO responde a mensagem: o prazo vence e o dia vai para o termo.",
			17,
			UTIL[:3],
			tarefas=_t((MANUAL, "Não responda a mensagem desta quinta-feira (o prazo vai vencer).")),
		),
		Passo(
			10,
			"Sétimo dia seguido",
			"Trabalha no domingo depois de seis dias seguidos: 7º dia e hora extra de domingo. O prazo da resposta de "
			"quinta vence.",
			20,
			("09:00", "13:00"),
			acoes=(PRAZO_D1,),
		),
		Passo(
			11,
			"Licença não remunerada",
			"Um dia de licença não remunerada, combinado antes.",
			21,
			(),
			tarefas=_t(LICENCA_NR),
			aviso=False,
		),
		Passo(
			12,
			"Licença por falecimento (1º dia)",
			"Dois dias de licença por falecimento (terça e quarta).",
			22,
			(),
			tarefas=_t(
				(LICENCA, "Como RH: lance a licença por falecimento de terça e quarta no cartão ponto.")
			),
		),
		Passo(13, "Licença por falecimento (2º dia)", "Segundo dia da licença.", 23, (), aviso=False),
		Passo(14, "Atestado (1º dia)", "Atestado médico de quinta e sexta.", 24, (), tarefas=_t(ATESTADO)),
		Passo(15, "Atestado (2º dia)", "Segundo dia do atestado.", 25, (), aviso=False),
		Passo(
			16,
			"Fim do mês: aviso de atraso e termo",
			"Os dias que faltam do mês correm normais. O RH avisa o atraso pelo WhatsApp e emite o termo do mês.",
			fim=True,
			tarefas=_t(AVISO_ATRASO, TERMO_EMITIDO),
		),
		Passo(
			17,
			"Prazo do termo",
			"O prazo do termo vence: o gestor é cobrado. O colaborador assina pelo celular (só ciência) e deixa uma "
			"observação para o RH.",
			acoes=(COBRAR_TERMO,),
			tarefas=_t(TERMO_NAO_RECONHECE),
		),
		Passo(
			18,
			"Fechamento do banco e do ponto",
			"O RH fecha o banco de horas e o ponto do mês: os valores vão à folha (Additional Salary) e o relatório "
			"de auditoria é gerado.",
			tarefas=_t(FECHAMENTO_BANCO, FECHAMENTO_PONTO),
		),
	),
	banco_horas=True,
)

HORISTA = Roteiro(
	"horista",
	"Instrutor horista",
	"Instrutor horista de 4h: monitoramento (tolerância, limite do mês, aviso ao gestor, Ciente), intervalo não "
	"marcado com lista ao RH, pausa paga pela resposta do WhatsApp, excesso de jornada na fila manual e CREF vencendo.",
	SEMANA,
	"SIM-HORISTA",
	"Instrutor",
	"Horista",
	17.5,
	{d: ("07:00", "11:00") for d in (SEG, TER, QUA, QUI, SEX)},
	(
		Passo(
			0,
			"Admissão",
			"Instrutor horista (07:00-11:00, segunda a sexta), com pausa paga no cargo e o CREF vencendo em 20 dias "
			"(alerta).",
			acoes=(ALERTAS,),
			tarefas=_t(ACEITE),
		),
		Passo(
			1,
			"4h07 sem intervalo",
			"Passa 7 minutos das 4h (dentro da tolerância): ocorrência do monitoramento.",
			0,
			("07:00", "11:07"),
			acoes=(MONITORAMENTO,),
		),
		Passo(
			2,
			"4h20 sem intervalo",
			"Passa da tolerância sem intervalo: o RH recebe a lista do dia e lança o intervalo.",
			1,
			("07:00", "11:20"),
			acoes=(LISTA_RH_HORISTA,),
			tarefas=_t(INTERVALO_HORISTA),
		),
		Passo(
			3,
			"Pausa pela resposta do WhatsApp",
			"Bate só a entrada; pelo WhatsApp informa a pausa 09:00-09:15 e a saída 11:00 (pausa paga).",
			2,
			("07:00",),
			tarefas=_t(
				(
					D1_RESPONDIDO,
					"Pelo celular: responda informando a saída às 11:00 (a pausa entra pelo RH no cartão).",
				),
				D1_APROVADO,
			),
		),
		Passo(
			4,
			"Duas pausas: excesso",
			"Bate só a entrada; pelo WhatsApp explica duas pausas e a saída. As batidas não se alteram pelo link: o "
			"gestor lança pelo cartão, e duas pausas passam do permitido (horas não autorizadas, mensagem oficial na "
			"fila do RH).",
			3,
			("07:00",),
			tarefas=_t(
				(
					D1_RESPONDIDO,
					"Pelo celular: responda informando a saída às 11:00; o gestor inclui as duas pausas no cartão.",
				),
				D1_APROVADO,
			),
		),
		Passo(
			5,
			"Limite do mês",
			"Mais um dia acima de 4h: o limite do mês é atingido e o gestor recebe o aviso. A mensagem oficial de "
			"quinta vai para a fila.",
			4,
			("07:00", "11:10"),
			acoes=(D1_DE_NOVO, MONITORAMENTO),
			tarefas=_t(FILA_CONFERIDA, CIENTE_HORISTA),
		),
		Passo(6, "Sábado", "Sem aula no sábado.", 5, ()),
		Passo(7, "Domingo", "Repouso.", 6, ()),
		TERMO_E_FIM,
	),
	pausa_paga=True,
)

ESCALA = Roteiro(
	"escala",
	"Escala e cobertura",
	"Perfil de escala com jornada fragmentada: escala publicada, feriado em dia de escala, dia sem escala, pedido de "
	"disponibilidade, publicação com aviso, convite para turno, cobertura de falta, troca de escala e horas sem "
	"ninguém.",
	SEMANA,
	"SIM-ESCALA",
	"Recepcionista de escala",
	"Mensalista",
	2000,
	{},
	(
		Passo(
			0,
			"Admissão e escala da semana",
			"Perfil de escala. A escala da semana passada já estava publicada (turnos, folga, repouso e um dia sem "
			"escala).",
			acoes=(ESCALA_PASSADA,),
			tarefas=_t(ACEITE),
		),
		Passo(
			1,
			"Jornada fragmentada",
			"Dois turnos no dia (07:00-10:00 e 17:00-20:00).",
			0,
			("07:00", "10:00", "17:00", "20:00"),
		),
		Passo(2, "Turno da manhã", "Turno 08:00-12:00.", 1, ("08:00", "12:00")),
		Passo(
			3,
			"Dia sem escala",
			"Quarta sem escala publicada e sem batida: a mensagem de falta não sai (dia sem escala).",
			2,
			(),
		),
		Passo(
			4,
			"Batida esquecida",
			"Esquece a saída do turno.",
			3,
			("08:00",),
			tarefas=_t(D1_RESPONDIDO, D1_APROVADO),
		),
		Passo(
			5,
			"Feriado escalado",
			"Sexta vira feriado; o colaborador estava escalado e trabalha.",
			4,
			("08:00", "12:00"),
			acoes=(FERIADO,),
		),
		Passo(6, "Sábado", "Turno 08:00-12:00.", 5, ("08:00", "12:00")),
		Passo(7, "Domingo", "Repouso.", 6, ()),
		Passo(
			8,
			"Pedido de disponibilidade",
			"O RH pede a disponibilidade do mês seguinte; o colaborador responde pelo celular e o RH aprova.",
			tarefas=_t(DISPONIBILIDADE),
		),
		Passo(
			9,
			"Publicação da escala",
			"O RH monta os turnos dos próximos dias (rascunho) e publica: o colaborador recebe o aviso.",
			acoes=(RASCUNHO_ESQUECIDO,),
			tarefas=_t(ESCALA_PUBLICADA),
		),
		Passo(
			10,
			"Convite para turno",
			"O RH convida para um turno extra; o colaborador aceita.",
			tarefas=_t(CONVITE),
		),
		Passo(
			11,
			"Cobertura de falta",
			"Um colega avisa que vai faltar daqui a 3 dias: a vaga é oferecida ao colaborador, que aceita.",
			acoes=(VAGA_COBERTURA,),
			tarefas=_t(
				COBERTURA,
				(
					MANUAL,
					'Na tela Escalas, confira a linha "Horas sem ninguém" do dia da falta antes e depois.',
				),
			),
		),
		Passo(12, "Troca de escala", "O RH registra e aprova uma troca de escala.", tarefas=_t(TROCA_ESCALA)),
		Passo(
			13,
			"Termo, demissão e espelho",
			TERMO_E_FIM.acontece,
			tarefas=_t(TERMO_EMITIDO, TERMO_ASSINADO),
		),
	),
	jornada_fragmentada=True,
)

ESTAGIARIO = Roteiro(
	"estagiario",
	"Estagiário",
	"Estagiário com TCE de 6h/30h: jornada do TCE, excesso do estágio, falta que desconta a bolsa e batida esquecida.",
	SEMANA,
	"SIM-ESTAGIO",
	"Estagiário",
	"Estagiario",
	1200,
	{d: ("08:00", "14:00") for d in (SEG, TER, QUA, QUI, SEX)},
	(
		Passo(
			0, "Admissão com TCE", "Estagiário com TCE de 6h por dia e 30h por semana.", tarefas=_t(ACEITE)
		),
		Passo(1, "Dia normal", "08:00-14:00.", 0, ("08:00", "14:00")),
		Passo(2, "Excesso do estágio", "Fica até 15:00: passa da jornada do TCE.", 1, ("08:00", "15:00")),
		Passo(3, "Falta", "Falta: desconta da bolsa.", 2, ()),
		Passo(
			4, "Batida esquecida", "Esquece a saída.", 3, ("08:00",), tarefas=_t(D1_RESPONDIDO, D1_APROVADO)
		),
		Passo(5, "Dia normal", "08:00-14:00.", 4, ("08:00", "14:00")),
		Passo(6, "Sábado", "Sem estágio.", 5, ()),
		Passo(7, "Domingo", "Sem estágio.", 6, ()),
		TERMO_E_FIM,
	),
)

PROFESSOR = Roteiro(
	"professor",
	"Professor",
	"Professor por hora-aula: grade de aulas, aula não dada e recesso escolar.",
	SEMANA,
	"SIM-PROFESSOR",
	"Professor Regente",
	"Professor",
	32,
	{},
	(
		Passo(
			0,
			"Admissão e grade de aulas",
			"Grade: segunda, quarta e sexta 08:00-09:40 (duas aulas); terça e quinta 14:00-14:50. Recesso na quinta e "
			"na sexta.",
			tarefas=_t(ACEITE),
		),
		Passo(1, "Aulas da manhã", "Bate a chegada e a saída das aulas.", 0, ("07:55", "09:45")),
		Passo(2, "Aula da tarde", "Uma aula.", 1, ("13:55", "14:55")),
		Passo(3, "Aula não dada", "Não bate: as duas aulas ficam como não dadas.", 2, ()),
		Passo(4, "Recesso", "Recesso escolar: sem aula prevista.", 3, ()),
		Passo(5, "Recesso", "Recesso escolar.", 4, ()),
		Passo(6, "Sábado", "Sem aula.", 5, ()),
		Passo(7, "Domingo", "Sem aula.", 6, ()),
		TERMO_E_FIM,
	),
)

COMUNICACAO = Roteiro(
	"comunicacao",
	"Mudança de horário e comunicação",
	"Alteração de horário fixo com assinatura, cobrança manual pelo WhatsApp, troca de celular e novo aceite, "
	"revogação do aceite (a mensagem fica barrada) e termo recusado com testemunhas.",
	SEMANA,
	"SIM-44H",
	"Recepcionista",
	"Mensalista",
	2000,
	NORMAL_44H,
	(
		Passo(0, "Admissão", "Mensalista 44h.", tarefas=_t(ACEITE)),
		Passo(1, "Dia normal", "Sem ocorrência.", 0, UTIL),
		Passo(
			2,
			"Atraso cobrado pelo RH",
			"Chega 08:40 e sai no horário: o RH cobra pelo WhatsApp, pela central.",
			1,
			("08:40",) + UTIL[1:],
			tarefas=_t(COBRANCA),
		),
		Passo(
			3,
			"Novo horário com assinatura",
			"O RH muda o horário fixo para 40h a partir da semana que vem; o colaborador assina pelo celular.",
			2,
			UTIL,
			tarefas=_t(ALTERACAO_HORARIO, HORARIO_ASSINADO),
		),
		Passo(
			4,
			"Troca de celular",
			"O celular muda no cadastro: o aceite volta a Pendente.",
			3,
			UTIL,
			tarefas=_t(CELULAR_TROCADO),
		),
		Passo(
			5,
			"Aceite revogado",
			"O RH revoga o aceite; a batida esquecida do dia gera a mensagem, que fica barrada (sem aceite).",
			4,
			UTIL[:3],
			tarefas=_t(ACEITE_REVOGADO),
		),
		Passo(6, "Sábado", "Meio período.", 5, MEIO_PERIODO),
		Passo(7, "Domingo", "Repouso.", 6, ()),
		Passo(
			8,
			"Termo recusado, demissão e espelho",
			"O RH emite o termo e registra a recusa do colaborador com duas testemunhas; depois a demissão e o cartão.",
			tarefas=_t(TERMO_EMITIDO, TERMO_RECUSADO),
		),
	),
)

AUSENCIAS = Roteiro(
	"ausencias",
	"Ausências longas",
	"Férias, licenças (gala e paternidade), licença-maternidade e atestado com CID acima de 15 dias com o alerta "
	"previdenciário. O colaborador termina o mês ainda afastado (sem demissão).",
	MES,
	"SIM-44H",
	"Recepcionista",
	"Mensalista",
	2000,
	NORMAL_44H,
	(
		Passo(
			0,
			"Admissão e concessão de férias",
			"Admissão com 30 dias de férias concedidos (simulação).",
			acoes=(FERIAS_CONCESSAO,),
			tarefas=_t(ACEITE),
		),
		Passo(
			1,
			"Férias (segunda a sexta)",
			"Cinco dias de férias na primeira semana.",
			0,
			(),
			tarefas=_t(
				(FERIAS, "Como RH: lance as férias de segunda a sexta da primeira semana no cartão ponto.")
			),
			aviso=False,
		),
		Passo(2, "Férias", "Férias.", 1, (), aviso=False),
		Passo(3, "Férias", "Férias.", 2, (), aviso=False),
		Passo(4, "Férias", "Férias.", 3, (), aviso=False),
		Passo(5, "Férias (último dia)", "Férias.", 4, (), aviso=False),
		Passo(
			6,
			"Licença gala",
			"Casamento: licença gala de segunda a quarta da segunda semana.",
			7,
			(),
			tarefas=_t((LICENCA, "Como RH: lance a licença gala de segunda a quarta no cartão ponto.")),
			aviso=False,
		),
		Passo(7, "Licença gala", "Licença gala.", 8, (), aviso=False),
		Passo(8, "Licença gala (último dia)", "Licença gala.", 9, (), aviso=False),
		Passo(
			9,
			"Licença paternidade",
			"Nascimento do filho: licença paternidade de 5 dias a partir de quinta.",
			10,
			(),
			tarefas=_t(
				(
					LICENCA,
					"Como RH: lance a licença paternidade de 5 dias a partir de quinta no cartão ponto.",
				)
			),
			aviso=False,
		),
		Passo(10, "Licença paternidade", "Licença paternidade.", 11, (), aviso=False),
		Passo(11, "Licença paternidade", "Licença paternidade (segunda).", 14, (), aviso=False),
		Passo(
			12,
			"Atestado com CID de 16 dias",
			"Atestado médico de 16 dias com CID: passa de 15 dias e abre o alerta previdenciário (INSS).",
			15,
			(),
			acoes=(PREVIDENCIARIO,),
			tarefas=_t(ATESTADO_CID),
		),
		Passo(
			13,
			"Licença-maternidade",
			"No último dia do mês começa a licença-maternidade de 120 dias.",
			fim=True,
			tarefas=_t(
				(LICENCA, "Como RH: lance a licença-maternidade de 120 dias a partir do último dia do mês.")
			),
		),
	),
	demitir=False,
)


def _juntar(base: Roteiro, extras: tuple[tuple[Roteiro, int, int], ...]) -> tuple[Passo, ...]:
	"""Os passos de `base` com os de outros roteiros, cada um num dia livre (roteiro, índice do passo, dia novo).
	Renumera em ordem: admissão, dias, e por fim os passos sem dia (termo, fechamento)."""
	from dataclasses import replace

	passos = list(base.passos)
	for r, indice, dia in extras:
		passos.append(replace(r.passos[indice], dia=dia))
	inicio = [p for p in passos if p.dia is None and not p.fim and p is base.passos[0]]
	dias = sorted((p for p in passos if p.dia is not None), key=lambda p: p.dia)
	fim = [p for p in base.passos[1:] if p.dia is None]
	return tuple(replace(p, indice=n) for n, p in enumerate(inicio + dias + fim))


# Pedido do administrador (01/12/2026): um mês com tudo o que cabe numa pessoa só (mensalista 44h). Horista,
# estagiário, professor, escala e ausências longas são outros contratos: ficam nos roteiros próprios.
COMPLETO = Roteiro(
	"completo",
	"Completo (mês do mensalista com tudo)",
	"O mês do mensalista inteiro somado à semana e à comunicação: batida repetida, atraso e hora extra noturna, "
	"interjornada com resposta aprovada, sábado e domingo, cobrança, novo horário com assinatura, troca de celular, "
	"aceite revogado, banco de horas, feriado, declaração, licenças, atestado, termo e fechamento.",
	MES,
	"SIM-44H",
	"Recepcionista",
	"Mensalista",
	2000,
	NORMAL_44H,
	_juntar(
		MES_MENSALISTA,
		(
			(SEMANA_MENSALISTA, 1, 0),
			(SEMANA_MENSALISTA, 6, 5),
			(SEMANA_MENSALISTA, 7, 6),
			(SEMANA_MENSALISTA, 2, 7),
			(SEMANA_MENSALISTA, 3, 8),
			(COMUNICACAO, 2, 12),
			(COMUNICACAO, 3, 15),
			(COMUNICACAO, 5, 18),
			(COMUNICACAO, 4, 19),
		),
	),
	banco_horas=MES_MENSALISTA.banco_horas,
)

ROTEIROS = {
	r.chave: r
	for r in (
		SEMANA_MENSALISTA,
		MES_MENSALISTA,
		COMPLETO,
		HORISTA,
		ESCALA,
		ESTAGIARIO,
		PROFESSOR,
		COMUNICACAO,
		AUSENCIAS,
	)
}
PADRAO = SEMANA_MENSALISTA.chave

# compatibilidade com quem lia o roteiro único da semana
ROTEIRO = SEMANA_MENSALISTA.passos
ULTIMO = SEMANA_MENSALISTA.ultimo


def roteiro(chave: str | None) -> Roteiro:
	return ROTEIROS.get(chave or PADRAO, SEMANA_MENSALISTA)


def passo(indice: int, chave: str | None = None) -> Passo:
	return roteiro(chave).passos[indice]


# ------------------------------------------------------------------ datas


def segunda_da_semana(hoje: date) -> date:
	"""A segunda-feira da semana inteira mais recente que já terminou: todos os dias simulados ficam no passado
	(o dia de hoje não abre inconsistência)."""
	return hoje - timedelta(days=hoje.weekday() + 7)


def mes_anterior(hoje: date) -> tuple[date, date]:
	fim = hoje.replace(day=1) - timedelta(days=1)
	return fim.replace(day=1), fim


def periodo(r: Roteiro, hoje: date) -> tuple[date, date]:
	"""Início (admissão, sempre numa segunda-feira) e fim do período simulado, todo no passado."""
	if r.periodo == MES:
		# a segunda-feira da semana do dia 1º: os dias do roteiro (até 26 dias depois) caem sempre dentro do mês
		primeiro, ultimo = mes_anterior(hoje)
		return primeiro - timedelta(days=primeiro.weekday()), ultimo
	inicio = segunda_da_semana(hoje)
	return inicio, inicio + timedelta(days=DIAS - 1)


def data_do_dia(inicio: date, fim: date, p: Passo) -> date | None:
	if p.fim:
		return fim
	if p.dia is None:
		return None
	return inicio + timedelta(days=p.dia)


def dias_normais(inicio: date, ate: date, ja_feitos: set[date], com_evento: set[date]) -> list[date]:
	"""Os dias de `inicio` até `ate` (inclusive) ainda não batidos e sem passo próprio: recebem o dia normal."""
	saida, dia = [], inicio
	while dia <= ate:
		if dia not in ja_feitos and dia not in com_evento:
			saida.append(dia)
		dia += timedelta(days=1)
	return saida


def datas_com_evento(r: Roteiro, inicio: date, fim: date) -> set[date]:
	return {d for p in r.passos if p.dia is not None and (d := data_do_dia(inicio, fim, p))}


def batidas_normais(r: Roteiro, dia: date) -> tuple[str, ...]:
	return r.normal.get(dia.weekday(), ())


# compatibilidade: o roteiro da semana (passo 1 = segunda)
def data_do_passo(inicio: date, indice: int) -> date:
	if indice <= 0:
		return inicio
	return inicio + timedelta(days=min(indice, DIAS) - 1)


def fim_da_semana(inicio: date) -> date:
	return inicio + timedelta(days=DIAS - 1)


# ------------------------------------------------------------------ CPF fictício


def cpf_ficticio(semente: str) -> str:
	"""CPF fictício com dígitos válidos (começa com 000), sempre o mesmo para a mesma semente. Quem chama confere
	que nenhum colaborador ativo usa o número."""
	numero = int(sha256(semente.encode()).hexdigest(), 16)
	for tentativa in range(100):
		base = f"000{(numero + tentativa) % 10**6:06d}"
		for _ in range(2):
			soma = sum(int(d) * p for d, p in zip(base, range(len(base) + 1, 1, -1), strict=True))
			base += str(soma * 10 % 11 % 10)
		if cpf_valido(base):
			return base
	raise ValueError("não foi possível gerar o CPF fictício")


def cpf_formatado(cpf: str) -> str:
	return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"


def nome_da_empresa(simulacao: str) -> str:
	return f"{PREFIXO_EMPRESA} {simulacao}"


def sigla_da_empresa(simulacao: str) -> str:
	return "S" + "".join(c for c in simulacao if c.isdigit())[-6:]


# ------------------------------------------------------------------ tarefas e avanço


def id_tarefa(indice: int, t: Tarefa) -> str:
	return f"{indice}:{t.chave}"


def tarefas_ate(indice: int, chave: str | None = None) -> list[tuple[str, Tarefa, int]]:
	"""As tarefas dos passos já executados: (id, tarefa, passo), na ordem do roteiro."""
	return [
		(id_tarefa(p.indice, t), t, p.indice)
		for p in roteiro(chave).passos
		if p.indice <= indice
		for t in p.tarefas
	]


def pendentes(indice: int, feitas: dict[str, bool], chave: str | None = None) -> list[str]:
	return [i for i, _t, _p in tarefas_ate(indice, chave) if not feitas.get(i)]


def _seguram(indice: int, feitas: dict[str, bool], chave: str | None) -> bool:
	return any(t.chave in SEGURAM and not feitas.get(i) for i, t, _p in tarefas_ate(indice, chave))


def pode_avancar_sozinho(
	indice: int,
	feitas: dict[str, bool],
	agora: datetime,
	proximo: datetime | None,
	minutos: int,
	chave: str | None = None,
) -> bool:
	"""O avanço automático: só com intervalo configurado, depois do horário marcado, antes do último passo e sem
	tarefa que segura o roteiro (o aceite; o termo)."""
	if minutos <= 0 or indice >= roteiro(chave).ultimo or proximo is None or agora < proximo:
		return False
	return not _seguram(indice, feitas, chave)


def pode_concluir(feitas: dict[str, bool], forcar: bool = False, chave: str | None = None) -> bool:
	"""A conclusão espera o termo resolvido (assinado, com "não reconheço" ou recusado), quando o roteiro tem termo."""
	if forcar:
		return True
	r = roteiro(chave)
	termo = [id_tarefa(p.indice, t) for p in r.passos for t in p.tarefas if t.chave in CONCLUEM]
	return all(feitas.get(i) for i in termo)


def proximo_avanco(agora: datetime, minutos: int) -> datetime | None:
	return agora + timedelta(minutes=minutos) if minutos > 0 else None


def lista_de_tarefas(indice: int, feitas: dict[str, bool], chave: str | None = None) -> list[dict]:
	"""O quadro "O que você faz" da tela: as tarefas liberadas até o passo atual, com feita/pendente."""
	return [
		{
			"id": i,
			"chave": t.chave,
			"texto": t.descricao,
			"passo": p,
			"feita": bool(feitas.get(i)),
			"manual": t.chave == MANUAL,
		}
		for i, t, p in tarefas_ate(indice, chave)
	]


def problemas_do_roteiro(r: Roteiro) -> list[str]:
	"""Conferência dos dados (há teste): índices em ordem, tarefas e ações conhecidas, batidas válidas e em ordem."""
	erros = []
	if [p.indice for p in r.passos] != list(range(len(r.passos))):
		erros.append(f"{r.chave}: índices fora de ordem")
	for p in r.passos:
		for t in p.tarefas:
			if t.chave not in TAREFAS:
				erros.append(f"{r.chave} passo {p.indice}: tarefa desconhecida {t.chave}")
		for a in p.acoes:
			if a not in ACOES:
				erros.append(f"{r.chave} passo {p.indice}: ação desconhecida {a}")
		horas = [tuple(int(x) for x in b.split(":")) for b in p.batidas]
		if any(not (0 <= h < 24 and 0 <= m < 60) for h, m in horas) or horas != sorted(horas):
			erros.append(f"{r.chave} passo {p.indice}: batidas inválidas")
	dias = [p.dia for p in r.passos if p.dia is not None]
	if dias != sorted(dias) or len(dias) != len(set(dias)):
		erros.append(f"{r.chave}: dias dos passos fora de ordem ou repetidos")
	if r.periodo == MES and dias and max(dias) > 26:
		erros.append(f"{r.chave}: dia além do menor mês possível")
	if r.periodo == SEMANA and dias and max(dias) >= DIAS:
		erros.append(f"{r.chave}: dia além da semana")
	return erros
