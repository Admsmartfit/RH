"""Simulador de funcionário (docs/PRD-simulador-funcionario.md): o roteiro de uma semana com os problemas de ponto
mais comuns, da admissão à demissão, para o administrador testar o sistema como se fosse um colaborador.

Regra pura: o roteiro, as datas, o CPF fictício, quando avançar sozinho e a lista do que falta fazer. A gravação
(empresa simulada, batidas, D+1, demissão) fica em apuracao/simulador.py.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from hashlib import sha256

from hrms_secullum_brasil.engine.documentos import cpf_valido

EMPRESA = "EMPRESA SIMULADA (TESTE)"
SIGLA = "SIMT"
CARGO = "Recepcionista"
NASCIMENTO = date(1990, 1, 15)
AVANCO_PADRAO_MIN = 60
DIAS = 7

# o que o administrador precisa fazer (chave → texto); a conferência de cada uma fica em apuracao/simulador.py
ACEITE = "aceite"
D1_RESPONDIDO = "d1_respondido"
D1_APROVADO = "d1_aprovado"
ATESTADO = "atestado"
TERMO_EMITIDO = "termo_emitido"
TERMO_ASSINADO = "termo_assinado"
TAREFAS = {
	ACEITE: "Pelo celular: abra o link de aceite, informe o CPF e a data de nascimento da simulação e aceite o "
	"WhatsApp do ponto.",
	D1_RESPONDIDO: "Pelo celular: responda a mensagem da batida esquecida (link → CPF + código) informando a saída "
	"de 17:00.",
	D1_APROVADO: "Como gestor/RH: no painel /ponto (Central de inconsistências ou cartão do colaborador), aprove a "
	"resposta do colaborador.",
	ATESTADO: "Como RH: no cartão ponto do colaborador, lance o atestado médico de 1 dia na sexta-feira (Lançar "
	"ausência → Atestado).",
	TERMO_EMITIDO: "Como RH: na tela Termos do painel, emita o termo de ocorrências da semana do colaborador.",
	TERMO_ASSINADO: "Pelo celular: abra o link do termo que chegou no WhatsApp e assine.",
}
# as tarefas que seguram o avanço automático (sem elas o resto do roteiro não faz sentido)
SEGURAM = frozenset({ACEITE, TERMO_ASSINADO})


@dataclass(frozen=True)
class Passo:
	indice: int  # 0 = admissão (antes do 1º dia); 1..7 = dias; 8 = encerramento
	titulo: str
	acontece: str
	batidas: tuple[str, ...] = ()
	tarefas: tuple[str, ...] = field(default_factory=tuple)


ROTEIRO: tuple[Passo, ...] = (
	Passo(
		0,
		"Admissão",
		"O colaborador é admitido (como se viesse do Secullum) com horário de 44h: segunda a sexta 08:00-12:00 e "
		"13:00-17:00, sábado 08:00-12:00, domingo de repouso.",
		tarefas=(ACEITE,),
	),
	Passo(
		1,
		"Primeiro dia, com batida repetida",
		"Dia normal, com pequenas diferenças dentro da tolerância e uma batida repetida (13:00 e 13:01), que o "
		"programa ignora.",
		("07:57", "12:02", "13:00", "13:01", "17:03"),
	),
	Passo(
		2,
		"Atraso e hora extra até a noite",
		"Chega 25 minutos atrasado e fica até 22:40: o atraso é compensado no dia, a hora extra passa do limite "
		"do dia e há adicional noturno.",
		("08:25", "12:00", "13:00", "22:40"),
	),
	Passo(
		3,
		"Interjornada e batida esquecida",
		"Volta às 07:00 (só 8h20 de descanso desde a saída de ontem) e esquece de bater a saída. No dia seguinte "
		"chega o WhatsApp da batida esquecida; depois da correção aprovada, o dia mostra a interjornada.",
		("07:00", "12:00", "13:00"),
		(D1_RESPONDIDO, D1_APROVADO),
	),
	Passo(
		4,
		"Intervalo curto",
		"Faz só 30 minutos de intervalo (o mínimo é 1 hora): intervalo intrajornada.",
		("08:00", "12:00", "12:30", "16:30"),
	),
	Passo(
		5,
		"Falta com atestado",
		"Não bate o ponto: falta. O RH recebe o atestado médico de 1 dia e lança no cartão.",
		(),
		(ATESTADO,),
	),
	Passo(
		6,
		"Saída antecipada no sábado",
		"Sai às 11:00 no sábado (o previsto é 12:00): saída antecipada.",
		("08:00", "11:00"),
	),
	Passo(
		7,
		"Trabalho no domingo",
		"Trabalha das 09:00 às 13:00 no domingo, dia de repouso: hora extra de domingo.",
		("09:00", "13:00"),
	),
	Passo(
		8,
		"Termo, demissão e espelho",
		"O RH emite o termo de ocorrências da semana e o colaborador assina pelo celular. Depois vem a demissão no "
		"último dia (como se viesse do Secullum) e o cartão ponto no formato do Secullum.",
		tarefas=(TERMO_EMITIDO, TERMO_ASSINADO),
	),
)
ULTIMO = ROTEIRO[-1].indice


def passo(indice: int) -> Passo:
	return ROTEIRO[indice]


def segunda_da_semana(hoje: date) -> date:
	"""A segunda-feira da semana inteira mais recente que já terminou: todos os dias simulados ficam no passado
	(o dia de hoje não abre inconsistência)."""
	return hoje - timedelta(days=hoje.weekday() + 7)


def data_do_passo(inicio: date, indice: int) -> date | None:
	"""Data do dia simulado (passo 1 = a segunda-feira). A admissão é no 1º dia; o encerramento, no último."""
	if indice <= 0:
		return inicio
	return inicio + timedelta(days=min(indice, DIAS) - 1)


def fim_da_semana(inicio: date) -> date:
	return inicio + timedelta(days=DIAS - 1)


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


def tarefas_ate(indice: int) -> list[str]:
	"""As tarefas do administrador dos passos já executados, na ordem do roteiro."""
	return [t for p in ROTEIRO if p.indice <= indice for t in p.tarefas]


def pendentes(indice: int, feitas: dict[str, bool]) -> list[str]:
	return [t for t in tarefas_ate(indice) if not feitas.get(t)]


def pode_avancar_sozinho(
	indice: int, feitas: dict[str, bool], agora: datetime, proximo: datetime | None, minutos: int
) -> bool:
	"""O avanço automático: só com intervalo configurado, depois do horário marcado, antes do encerramento e sem
	tarefa que segura o roteiro (o aceite antes do 1º dia; a assinatura do termo antes da demissão)."""
	if minutos <= 0 or indice >= ULTIMO or proximo is None or agora < proximo:
		return False
	return not any(t in SEGURAM for t in pendentes(indice, feitas))


def pode_concluir(feitas: dict[str, bool], forcar: bool = False) -> bool:
	"""A demissão (fim do roteiro) espera o termo assinado; o administrador pode concluir sem ele."""
	return forcar or bool(feitas.get(TERMO_ASSINADO))


def proximo_avanco(agora: datetime, minutos: int) -> datetime | None:
	return agora + timedelta(minutes=minutos) if minutos > 0 else None


def lista_de_tarefas(indice: int, feitas: dict[str, bool]) -> list[dict]:
	"""O quadro "O que você faz" da tela: as tarefas liberadas até o passo atual, com feita/pendente."""
	return [{"chave": t, "texto": TAREFAS[t], "feita": bool(feitas.get(t))} for t in tarefas_ate(indice)]
