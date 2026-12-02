"""Telas da resposta do colaborador pelo link do WhatsApp, caso a caso (análise do administrador de 02/12/2026,
"PRD - Telas dinâmicas via WhatsApp"). Regra pura: qual tela cada ocorrência abre, as opções, o que é obrigatório e
o que a resposta pede (inclusão, desconsideração, abono, ausência ou só a explicação). A batida original nunca é
apagada: tudo vira Tratamento de Ponto aguardando a aprovação do gestor (e do RH, na declaração)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

DUPLICADA, ESQUECIDA, ATRASO, HORA_EXTRA, FALTA, INTERVALO, INTERJORNADA, GENERICA = (
	"duplicada",
	"esquecida",
	"atraso",
	"hora_extra",
	"falta",
	"intervalo",
	"interjornada",
	"generica",
)

# a ordem decide a tela quando o dia tem mais de uma ocorrência (a mais estruturante primeiro)
TELA_POR_TIPO = {
	"falta": FALTA,
	"marcacao_impar": ESQUECIDA,
	"marcacao_duplicada": DUPLICADA,
	"he_acima_limite": HORA_EXTRA,
	"excesso_jornada_nao_autorizada": HORA_EXTRA,
	"intrajornada": INTERVALO,
	"atraso": ATRASO,
	"interjornada": INTERJORNADA,
}
ORDEM = (FALTA, ESQUECIDA, DUPLICADA, HORA_EXTRA, INTERVALO, ATRASO, INTERJORNADA)

MOTIVOS_ESQUECIMENTO = (
	"Esquecimento pessoal",
	"Problema técnico no relógio ou no aplicativo",
	"Trabalho externo",
	"Outro",
)
DOCUMENTOS_ABONO_HORAS = (
	"Declaração de comparecimento médico ou odontológico",
	"Convocação judicial ou eleitoral",
	"Doação de sangue",
	"Outro",
)
DOCUMENTOS_AUSENCIA = (
	"Atestado médico",
	"Licença nojo / falecimento",
	"Licença gala / casamento",
	"Licença paternidade",
	"Outra",
)
DECLARACAO_PERMANENCIA = (
	"Declaro para os devidos fins que encerrei minhas atividades profissionais no horário informado acima e que o "
	"período posterior foi de permanência pessoal voluntária, sem prestação de serviços ou ordens da empresa."
)
AVISO_BATIDA = "A batida original não será apagada. O horário informado entra como ajuste sujeito à aprovação do seu gestor."

# campos que uma opção abre
HORA, HORAS_INTERVALO, HORAS_DIA, MOTIVO, EXPLICACAO, DECLARACAO, AUSENCIA, PERMANENCIA = (
	"hora",
	"horas_intervalo",
	"horas_dia",
	"motivo",
	"explicacao",
	"declaracao",
	"ausencia",
	"permanencia",
)


@dataclass(frozen=True)
class Opcao:
	chave: str
	texto: str
	campos: tuple[str, ...] = ()
	explicacao_obrigatoria: bool = False
	rotulo_explicacao: str = "Quer explicar? (opcional)"
	rotulo_hora: str = ""


@dataclass(frozen=True)
class Tela:
	chave: str
	titulo: str
	opcoes: tuple[Opcao, ...]
	pode_contestar: bool = False  # o "Não reconheço" saiu (02/12/2026): toda tela tem a opção "Outro"
	responde: bool = True  # a interjornada é só alerta ao gestor e ao RH


TELAS = {
	DUPLICADA: Tela(
		DUPLICADA,
		"Batidas seguidas",
		(
			Opcao("acidental", "Sim, bati duas vezes sem querer. Pode desconsiderar a segunda batida."),
			Opcao(
				"real",
				"Não, houve uma saída e um retorno reais nesse intervalo.",
				(EXPLICACAO,),
				True,
				"O que aconteceu? (obrigatório)",
			),
		),
	),
	ESQUECIDA: Tela(
		ESQUECIDA,
		"Batida faltando",
		(
			Opcao(
				"informar",
				"Informar o horário que faltou",
				(HORA, MOTIVO),
				rotulo_hora="Qual foi o horário real?",
				rotulo_explicacao="Observação (obrigatória se o motivo for Outro)",
			),
		),
	),
	ATRASO: Tela(
		ATRASO,
		"Atraso ou saída antecipada",
		(
			Opcao(
				"documento",
				"Tenho declaração de comparecimento ou documento legal para abonar as horas.",
				(DECLARACAO,),
			),
			Opcao(
				"particular",
				"Atraso ou saída particular, sem documento (desconta ou compensa no banco de horas).",
				(EXPLICACAO,),
				rotulo_explicacao="Motivo, para ciência do gestor (opcional)",
			),
		),
	),
	HORA_EXTRA: Tela(
		HORA_EXTRA,
		"Saída depois do horário",
		(
			Opcao(
				"servico",
				"Trabalhei efetivamente até a saída registrada, por necessidade do serviço.",
				(EXPLICACAO,),
				True,
				"Qual atividade foi realizada e qual gestor solicitou? (obrigatório)",
			),
			Opcao(
				"permanencia",
				"Encerrei o trabalho antes e permaneci na empresa por conta própria antes de bater o ponto.",
				(HORA, PERMANENCIA),
				rotulo_hora="Horário real em que encerrou as atividades de trabalho",
			),
			Opcao(
				"esqueci",
				"Esqueci de bater a saída e voltei mais tarde apenas para registrar.",
				(HORA,),
				rotulo_hora="Horário real da saída",
			),
		),
	),
	FALTA: Tela(
		FALTA,
		"Nenhuma batida registrada",
		(
			Opcao("documento", "Atestado médico ou licença legal (abono integral do dia).", (AUSENCIA,)),
			# motivo pessoal nunca é obrigatório (privacidade; pedido do administrador, 02/12/2026)
			Opcao(
				"pessoal",
				"Faltei por motivo pessoal ou familiar (o dia e o DSR são descontados).",
				(EXPLICACAO,),
				False,
				"Se quiser, deixe um recado para o seu gestor (opcional; não precisa dizer o motivo)",
			),
			Opcao(
				"esqueci_todas",
				"Trabalhei normalmente neste dia, mas esqueci todas as batidas.",
				(HORAS_DIA, EXPLICACAO),
				True,
				"Explique (obrigatório)",
			),
		),
		pode_contestar=False,
	),
	INTERVALO: Tela(
		INTERVALO,
		"Intervalo abaixo do mínimo",
		(
			Opcao(
				"chefia",
				"Retornei antes por demanda de trabalho ou ordem da chefia.",
				(EXPLICACAO,),
				True,
				"Descreva a demanda e quem pediu (obrigatório)",
			),
			Opcao(
				"engano",
				"Bati o intervalo errado, mas cumpri o intervalo completo.",
				(HORAS_INTERVALO,),
				rotulo_hora="Horários reais do intervalo",
			),
		),
	),
	INTERJORNADA: Tela(INTERJORNADA, "Descanso entre jornadas", (), pode_contestar=False, responde=False),
	GENERICA: Tela(
		GENERICA,
		"Ocorrência no ponto",
		(Opcao("explicar", "Quero explicar", (EXPLICACAO,), True, "Explique (obrigatório)"),),
	),
}


# "Outro" em toda tela que pede resposta, no lugar do "Não reconheço" (pedido do administrador, 02/12/2026): a
# pessoa escreve o que quer que seja feito e o pedido vai ao RH.
OUTRO = Opcao(
	"outro",
	"Outro",
	(EXPLICACAO,),
	True,
	"O que aconteceu e o que você pede que seja feito? (obrigatório; vai para o RH aprovar)",
)
TELAS = {
	k: Tela(t.chave, t.titulo, (*t.opcoes, OUTRO), False, t.responde) if t.responde else t
	for k, t in TELAS.items()
}


def tela_do_dia(tipos: Iterable[str]) -> str:
	telas = {TELA_POR_TIPO.get(t, GENERICA) for t in tipos}
	for chave in ORDEM:
		if chave in telas:
			return chave
	return GENERICA


def tela_dict(chave: str) -> dict:
	"""Para a página: a tela com as opções e as listas de escolha."""
	t = TELAS[chave]
	return {
		"chave": t.chave,
		"titulo": t.titulo,
		"pode_contestar": t.pode_contestar,
		"responde": t.responde,
		"aviso_batida": AVISO_BATIDA,
		"opcoes": [
			{
				"chave": o.chave,
				"texto": o.texto,
				"campos": list(o.campos),
				"explicacao_obrigatoria": o.explicacao_obrigatoria,
				"rotulo_explicacao": o.rotulo_explicacao,
				"rotulo_hora": o.rotulo_hora,
			}
			for o in t.opcoes
		],
		"motivos": list(MOTIVOS_ESQUECIMENTO),
		"documentos_horas": list(DOCUMENTOS_ABONO_HORAS),
		"documentos_ausencia": list(DOCUMENTOS_AUSENCIA),
		"declaracao_permanencia": DECLARACAO_PERMANENCIA,
	}


# ------------------------------------------------------------------ rótulos das batidas


def _minutos(hora: str) -> int:
	h, m = str(hora).strip().split(":")
	return int(h) * 60 + int(m)


def hhmm(minutos: int) -> str:
	return f"{minutos // 60:02d}:{minutos % 60:02d}"


def rotular(batidas: Iterable[str], janela_minutos: int = 2) -> list[dict]:
	"""Rótulos pelo pareamento, não pela posição: a batida a menos de `janela_minutos` da anterior é "Duplicada?"
	e não empurra as outras (13:00 e 13:01 → Entrada 2 e Duplicada?; 17:03 continua Saída 2)."""
	saida, contadas, ultima = [], 0, None
	for hora in sorted(batidas, key=_minutos):
		m = _minutos(hora)
		if ultima is not None and m - ultima < janela_minutos:
			saida.append({"hora": hora, "rotulo": "Duplicada?", "duplicada": True})
			continue
		rotulo = f"{'Entrada' if contadas % 2 == 0 else 'Saída'} {contadas // 2 + 1}"
		saida.append({"hora": hora, "rotulo": rotulo, "duplicada": False})
		contadas += 1
		ultima = m
	return saida


def faltando(batidas: Iterable[str], janela_minutos: int = 2) -> str | None:
	"""O rótulo da batida que falta (número ímpar de batidas consideradas): "Saída 2"."""
	contadas = sum(1 for b in rotular(batidas, janela_minutos) if not b["duplicada"])
	if contadas % 2 == 0:
		return None
	return f"Saída {contadas // 2 + 1}"


# ------------------------------------------------------------------ validação e efeito


@dataclass
class Pedido:
	"""O que a resposta pede para o dia (vira tratamentos aguardando aprovação)."""

	horarios: list[str] | None = None  # o dia como deve ficar (None = não mexe nas batidas)
	abono: tuple[str, str] | None = None  # declaração: (de, até)
	ausencia: dict | None = None  # atestado/licença: tipo e dias (o RH lança pelo cartão)
	explicacao: str | None = None
	para_rh: bool = False  # "Outro": o RH decide
	resumo: str = ""
	erros: list[str] = field(default_factory=list)


def _hora_valida(texto) -> str | None:
	try:
		m = _minutos(texto)
	except (ValueError, AttributeError):
		return None
	return hhmm(m) if 0 <= m < 24 * 60 else None


def montar_pedido(tela: str, opcao: str, campos: dict, batidas: list[str], janela_minutos: int = 2) -> Pedido:
	"""Confere os campos da opção e diz o que pedir. `batidas`: as do dia, em ordem."""
	t = TELAS.get(tela) or TELAS[GENERICA]
	escolhida = next((o for o in t.opcoes if o.chave == opcao), None)
	p = Pedido(explicacao=(str(campos.get("explicacao") or "").strip()[:500] or None))
	if not t.responde:
		p.erros.append("Esta ocorrência não precisa de resposta.")
		return p
	if not escolhida:
		p.erros.append("Escolha uma das opções.")
		return p
	if escolhida.explicacao_obrigatoria and not p.explicacao:
		p.erros.append("Preencha a explicação.")
	if escolhida.chave == OUTRO.chave:
		p.para_rh = True
		p.resumo = f"outro: {(p.explicacao or '')[:80]}"
		return p
	rotulos = rotular(batidas, janela_minutos)
	consideradas = [b["hora"] for b in rotulos if not b["duplicada"]]

	def hora(nome="hora"):
		h = _hora_valida(campos.get(nome))
		if not h:
			p.erros.append("Informe o horário (HH:MM).")
		return h

	if tela == DUPLICADA and opcao == "acidental":
		p.horarios = consideradas
		p.resumo = "pediu para desconsiderar a batida duplicada"
	elif tela == ESQUECIDA:
		h = hora()
		motivo = str(campos.get("motivo") or "")
		if motivo not in MOTIVOS_ESQUECIMENTO:
			p.erros.append("Escolha o motivo.")
		elif motivo == "Outro" and not p.explicacao:
			p.erros.append("Com o motivo Outro, a observação é obrigatória.")
		if h:
			if h in batidas:
				p.erros.append("Esse horário já está registrado.")
			p.horarios = sorted([*batidas, h], key=_minutos)
			p.resumo = f"informou {h} ({motivo.lower()})"
			p.explicacao = f"{motivo}. {p.explicacao}" if p.explicacao else motivo
	elif tela == ATRASO and opcao == "documento":
		d = campos.get("declaracao") or {}
		de, ate = _hora_valida(d.get("de")), _hora_valida(d.get("ate"))
		if not de or not ate or _minutos(ate) <= _minutos(de):
			p.erros.append("Informe o início e o fim que constam na declaração.")
		if d.get("tipo") not in DOCUMENTOS_ABONO_HORAS:
			p.erros.append("Escolha o tipo de documento.")
		if not d.get("foto"):
			p.erros.append("Envie a foto ou o PDF do documento.")
		if de and ate:
			p.abono = (de, ate)
			p.resumo = f"mandou {str(d.get('tipo') or 'documento').lower()} ({de} às {ate})"
	elif tela == HORA_EXTRA and opcao in ("permanencia", "esqueci"):
		h = hora()
		if opcao == "permanencia" and not campos.get("permanencia"):
			p.erros.append("Marque a declaração de permanência voluntária.")
		if h and consideradas:
			ultima = consideradas[-1]
			if _minutos(h) >= _minutos(ultima):
				p.erros.append("O horário informado tem que ser antes da saída registrada.")
			p.horarios = sorted([*consideradas[:-1], h], key=_minutos)
			texto = "encerrou o trabalho às" if opcao == "permanencia" else "saiu às"
			p.resumo = f"{texto} {h} (saída registrada {ultima})"
			if opcao == "permanencia":
				p.explicacao = DECLARACAO_PERMANENCIA + (f" {p.explicacao}" if p.explicacao else "")
	elif tela == FALTA and opcao == "documento":
		a = campos.get("ausencia") or {}
		try:
			dias = int(a.get("dias") or 0)
		except (TypeError, ValueError):
			dias = 0
		if a.get("tipo") not in DOCUMENTOS_AUSENCIA:
			p.erros.append("Escolha o tipo do documento.")
		if not 1 <= dias <= 180:
			p.erros.append("Informe quantos dias de afastamento.")
		if not a.get("foto"):
			p.erros.append("Envie a foto ou o PDF do documento.")
		p.ausencia = {"tipo": a.get("tipo"), "dias": dias}
		p.resumo = f"mandou {str(a.get('tipo') or 'documento').lower()} de {dias} dia(s)"
	elif tela == FALTA and opcao == "esqueci_todas":
		horas = [_hora_valida(x) for x in (campos.get("horas") or [])]
		if len(horas) != 4 or not all(horas) or horas != sorted(horas, key=_minutos):
			p.erros.append("Informe os quatro horários em ordem (Entrada 1, Saída 1, Entrada 2, Saída 2).")
		else:
			p.horarios = horas
			p.resumo = "informou " + " ".join(horas)
	elif tela == INTERVALO and opcao == "engano":
		horas = [_hora_valida(x) for x in (campos.get("horas") or [])]
		if len(horas) != 2 or not all(horas) or _minutos(horas[1]) <= _minutos(horas[0]):
			p.erros.append("Informe a saída e a volta reais do intervalo.")
		elif consideradas:
			# fica a entrada e a saída do dia; o intervalo é o informado
			p.horarios = sorted([consideradas[0], *horas, consideradas[-1]], key=_minutos)
			p.resumo = f"informou o intervalo de {horas[0]} às {horas[1]}"
	if not p.resumo:
		p.resumo = escolhida.texto.rstrip(".").lower()[:80]
	return p


# ------------------------------------------------------------------ medida preventiva (só sugestão ao RH)

TIPOS_REINCIDENCIA = ("marcacao_impar", "falta")
DIAS_REINCIDENCIA = 90


def medida_sugerida(ocorrencias: int) -> str | None:
	"""Esquecimento de batida ou falta repetida nos últimos 90 dias: 1ª = orientação educativa; reincidência =
	sugerir advertência escrita ao RH. Nunca aplica nada nem desconta salário: quem decide é o RH."""
	if ocorrencias <= 0:
		return None
	if ocorrencias == 1:
		return "1ª ocorrência nos últimos 90 dias: orientação educativa."
	return f"Reincidência ({ocorrencias} nos últimos 90 dias): avaliar advertência escrita com o RH."
