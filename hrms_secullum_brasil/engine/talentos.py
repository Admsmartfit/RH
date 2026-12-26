"""Banco de Talentos v2 (docs/PRD-banco-talentos-v2.md). Python puro: funil, campos por cargo, disponibilidade,
estrelas e nota mínima, recandidatura (90 dias), modalidades (bloqueio por cargo, restrita) e o valor do plantão do
talento (hora-aula cheia com acréscimos de domingo, feriado e noturno, ou diária negociada). O Frappe só lê e grava.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from hrms_secullum_brasil.engine import defaults_legais as d
from hrms_secullum_brasil.engine.cobertura import cnpj_valido
from hrms_secullum_brasil.engine.documentos import cpf_valido, somente_digitos

# ------------------------------------------------------------------ funil

TRIAGEM, ENTREVISTA, VALIDACAO, BANCO_ATIVO = "Triagem", "Entrevista", "Validação", "Banco Ativo"
RECUSADO, SUSPENSO = "Recusado", "Suspenso"
COLUNAS = (TRIAGEM, ENTREVISTA, VALIDACAO, BANCO_ATIVO)
ETAPAS = (*COLUNAS, RECUSADO, SUSPENSO)
DIAS_PARA_RECANDIDATAR = 90

OK, ALERTA, GRAVE, NAO_CONSULTADO = "OK", "Alerta", "Grave", "Não consultado"


@dataclass(frozen=True)
class Candidato:
	etapa: str = TRIAGEM
	triagem_liberada: bool = False  # robô sem alerta grave, ou o RH liberou com motivo
	nota_entrevista: Decimal | None = None
	aprovado_gerente: bool = False
	aprovado_rh: bool = False
	documentos_ok: bool = True  # CREF válido, cadastro completo para a modalidade
	recusado: bool = False


def etapa_devida(c: Candidato) -> str:
	"""Em que coluna o candidato deve estar pelos fatos (as duas aprovações levam ao Banco Ativo)."""
	if c.recusado:
		return RECUSADO
	if c.aprovado_gerente and c.aprovado_rh:
		return BANCO_ATIVO if c.documentos_ok else SUSPENSO
	if c.aprovado_gerente:
		return VALIDACAO
	if c.triagem_liberada:
		return ENTREVISTA
	return TRIAGEM


def pode_receber_ofertas(c: Candidato) -> bool:
	return etapa_devida(c) == BANCO_ATIVO


def resultado_da_triagem(itens: dict[str, str]) -> str:
	"""Pior resultado dos itens consultados. "Não consultado" nunca reprova sozinho."""
	valores = set(itens.values())
	if GRAVE in valores:
		return GRAVE
	if ALERTA in valores:
		return ALERTA
	if valores - {NAO_CONSULTADO}:
		return OK
	return NAO_CONSULTADO


def triagem_libera(itens: dict[str, str]) -> bool:
	"""O robô libera sozinho só quando consultou algo e nada deu alerta; o resto o RH decide."""
	return resultado_da_triagem(itens) == OK


def pode_recandidatar(recusado_em: date | None, hoje: date) -> tuple[bool, date | None]:
	"""Recusado só volta depois de 90 dias (sugestão aprovada pelo RH). Devolve (pode, a partir de quando)."""
	if not recusado_em:
		return True, None
	libera = recusado_em + timedelta(days=DIAS_PARA_RECANDIDATAR)
	return hoje >= libera, libera


# ------------------------------------------------------------------ cadastro (captação expressa, entrevista, complemento)

MANHA, TARDE, NOITE, FDS, VARIADO = "Manhã", "Tarde", "Noite", "FDS", "Variado"
TURNOS = (MANHA, TARDE, NOITE, FDS, VARIADO)


def _email_invalido(dados: dict) -> bool:
	email = str(dados.get("email") or "").strip()
	return bool(email) and ("@" not in email or "." not in email.split("@")[-1])


def erros_captacao_expressa(dados: dict, pede_cref: bool) -> list[str]:
	"""A tela única do QR Code (docs/PRD-banco-talentos-v3.md, RF-01): nome, CPF, celular, cargo, CREF (só o número,
	quando o cargo pede) e o aceite. Turnos são opcionais aqui: o gerente define na entrevista."""
	erros: list[str] = []
	if not str(dados.get("nome") or "").strip():
		erros.append("Informe o nome completo.")
	if not cpf_valido(dados.get("cpf") or ""):
		erros.append("CPF inválido.")
	if len(somente_digitos(dados.get("celular"))) not in (10, 11, 12, 13):
		erros.append("Celular inválido (com DDD).")
	if not dados.get("cargo"):
		erros.append("Escolha o cargo.")
	if pede_cref and not str(dados.get("cref_numero") or "").strip():
		erros.append("Informe o número do CREF.")
	if _email_invalido(dados):
		erros.append("E-mail inválido.")
	if not dados.get("aceite"):
		erros.append("Leia e aceite o termo.")
	return erros


def erros_dados_entrevista_gerente(dados: dict, pede_cref: bool, hoje: date) -> list[str]:
	"""O que o gerente confere na entrevista antes de aprovar (RF-03): turnos (ou Plantão Total) e, para professor,
	CREF com validade em dia e as modalidades de aula."""
	erros: list[str] = []
	if not dados.get("cargo"):
		erros.append("Confirme o cargo.")
	turnos = [t for t in dados.get("turnos") or [] if t in TURNOS]
	if not turnos and not dados.get("plantao_total"):
		erros.append("Marque ao menos um turno ou Plantão Total.")
	if _email_invalido(dados):
		erros.append("E-mail inválido.")
	if pede_cref:
		if not str(dados.get("cref_numero") or "").strip():
			erros.append("Informe o número do CREF.")
		validade = dados.get("cref_validade")
		if not validade:
			erros.append("Informe a validade do CREF.")
		elif isinstance(validade, date) and validade < hoje:
			erros.append("O CREF está vencido.")
		if not dados.get("modalidades_aula"):
			erros.append("Escolha ao menos uma modalidade de aula.")
	return erros


PJ, AUTONOMO, CLT = "PJ", "Autônomo", "CLT"


def _tem_conta(dados: dict) -> bool:
	return bool(
		str(dados.get("pix") or "").strip()
		or (dados.get("banco") and dados.get("agencia") and dados.get("conta"))
	)


def erros_do_complemento(
	dados: dict, tipo: str | None, pede_ctps: bool, pede_foto_cref: bool = False
) -> list[str]:
	"""O "completar cadastro" depois da entrevista (RF-04), pelo tipo da modalidade:
	- PJ (ME/MEI): CNPJ, razão social e PIX ou conta do CNPJ;
	- Autônomo (RPA): PIX ou conta, nascimento e endereço com cidade/UF (o RPA e a exportação ao eSocial pedem);
	- CLT: nascimento e endereço (ficha de admissão) e a CTPS quando o cargo pede.
	Professor sem a foto do CREF envia aqui. Sem modalidade (tipo None), só o que o cargo pede."""
	erros = []
	if tipo == PJ:
		if not cnpj_valido(dados.get("cnpj")):
			erros.append("CNPJ inválido.")
		if not str(dados.get("razao_social") or "").strip():
			erros.append("Informe a razão social.")
		if not _tem_conta(dados):
			erros.append("Informe a chave PIX ou banco, agência e conta do CNPJ.")
	if tipo == AUTONOMO and not _tem_conta(dados):
		erros.append("Informe a chave PIX ou banco, agência e conta.")
	if tipo in (AUTONOMO, CLT):
		if not dados.get("data_nascimento"):
			erros.append("Informe a data de nascimento.")
		if not str(dados.get("endereco_logradouro") or "").strip():
			erros.append("Informe o endereço.")
		if (
			not str(dados.get("endereco_cidade") or "").strip()
			or len(str(dados.get("endereco_uf") or "").strip()) != 2
		):
			erros.append("Informe a cidade e a UF.")
		nis = somente_digitos(dados.get("nis"))
		if nis and len(nis) != 11:
			erros.append("NIS/PIS deve ter 11 dígitos.")
		if int(dados.get("dependentes_ir") or 0) < 0:
			erros.append("Dependentes de IR não pode ser negativo.")
	if tipo == CLT and pede_ctps and not dados.get("ctps_pdf"):
		erros.append("Envie o PDF da CTPS Digital.")
	if tipo is None and pede_ctps and not dados.get("ctps_pdf"):
		erros.append("Envie o PDF da CTPS Digital.")
	if pede_foto_cref and not dados.get("foto_cref"):
		erros.append("Envie a foto ou o PDF do CREF.")
	return erros


@dataclass(frozen=True)
class Elegivel:
	"""Talento do Banco Ativo candidato a uma vaga (já passou nas travas do engine/cobertura)."""

	nome: str
	turnos: tuple[str, ...] = ()
	plantao_total: bool = False
	modalidades_aula: tuple[str, ...] = ()
	nota_plantoes: Decimal | None = None
	nota_entrevista: Decimal | None = None
	plantoes_mes: int = 0
	nome_exibicao: str = ""


def ordenar_prestadores_elegiveis(
	talentos_: Iterable[Elegivel], inicio: datetime, modalidade_aula: str | None = None
) -> list[str]:
	"""Cascata da vaga (RF-05): só quem atende o turno (`disponivel_no_turno`) e, se a vaga pede, a aula; os melhores
	primeiro (nota dos plantões, senão a da entrevista), depois quem fez menos plantões no mês e o nome."""
	aula = (modalidade_aula or "").strip().lower()
	elegiveis = [
		t
		for t in talentos_
		if disponivel_no_turno(t.turnos, t.plantao_total, inicio)
		and (not aula or aula in {m.strip().lower() for m in t.modalidades_aula})
	]

	def chave(t: Elegivel):
		nota = t.nota_plantoes if t.nota_plantoes is not None else t.nota_entrevista
		return (
			-(Decimal(str(nota)) if nota is not None else Decimal(0)),
			t.plantoes_mes,
			t.nome_exibicao or t.nome,
		)

	return [t.nome for t in sorted(elegiveis, key=chave)]


def disponivel_no_turno(turnos: Iterable[str], plantao_total: bool, inicio: datetime) -> bool:
	"""Disponibilidade informada x horário da vaga: FDS = sábado e domingo; manhã até 12h, tarde até 18h, noite
	depois. "Variado" e Plantão Total aceitam qualquer horário."""
	turnos = set(turnos or ())
	if plantao_total or VARIADO in turnos:
		return True
	if inicio.weekday() >= 5:
		return FDS in turnos
	hora = inicio.hour
	turno = MANHA if hora < 12 else TARDE if hora < 18 else NOITE
	return turno in turnos


# ------------------------------------------------------------------ entrevista (estrelas)

CRITERIOS = (
	"Aparência e apresentação",
	"Comportamento e comunicação",
	"Domínio técnico",
	"Aderência às regras",
)
NOTA_MINIMA_PADRAO = Decimal("3.5")


def media_das_estrelas(notas: Iterable[int]) -> Decimal | None:
	"""Média de 1 a 5, com duas casas (pesos iguais). Nota fora de 1..5 é erro."""
	lista = [int(n) for n in notas]
	if not lista:
		return None
	if any(n < 1 or n > 5 for n in lista):
		raise ValueError("Cada nota vai de 1 a 5 estrelas.")
	return (Decimal(sum(lista)) / Decimal(len(lista))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def erros_da_aprovacao_do_gerente(
	notas: dict[str, int], checklist_ok: bool, justificativa: str | None, minimo: Decimal = NOTA_MINIMA_PADRAO
) -> list[str]:
	"""O gerente aprova com todas as estrelas, o checklist conferido e a média mínima (abaixo dela, só com
	justificativa escrita)."""
	erros = []
	faltando = [c for c in CRITERIOS if not notas.get(c)]
	if faltando:
		erros.append("Dê as estrelas de: " + ", ".join(faltando) + ".")
		return erros
	media = media_das_estrelas(notas[c] for c in CRITERIOS)
	if not checklist_ok:
		erros.append("Confira o checklist de alinhamento.")
	if media is not None and media < Decimal(minimo) and not (justificativa or "").strip():
		erros.append(f"Média {media} abaixo de {Decimal(minimo)}: escreva a justificativa para aprovar.")
	return erros


# ------------------------------------------------------------------ modalidades e valor


HORA_AULA, DIARIA = "Hora-aula", "Diária"


@dataclass(frozen=True)
class ValorDoCargo:
	unidade: str  # Hora-aula ou Diária
	valor: Decimal
	pct_domingo: Decimal = Decimal(100)
	pct_feriado: Decimal = Decimal(100)
	pct_noturno: Decimal = Decimal(d.PERCENTUAL_ADICIONAL_NOTURNO)


def modalidade_bloqueada(cargo: str | None, bloqueados: Iterable[str]) -> bool:
	return bool(cargo) and cargo in set(bloqueados or ())


def modalidade_visivel(restrita: bool, ve_restrita: bool) -> bool:
	"""Modalidade restrita (Informal): administrador, RH e financeiro (RH, 20/11/2026; 27/11/2026)."""
	return not restrita or ve_restrita


def _minutos(hhmmss: str) -> int:
	h, m = hhmmss.split(":")[:2]
	return int(h) * 60 + int(m)


NOTURNO_INICIO_MIN = _minutos(d.NOTURNO_INICIO)  # 22h
NOTURNO_FIM_MIN = _minutos(d.NOTURNO_FIM)  # 5h


def e_noturno(minuto_do_dia: int) -> bool:
	return minuto_do_dia >= NOTURNO_INICIO_MIN or minuto_do_dia < NOTURNO_FIM_MIN


def horas_cheias(inicio: datetime, fim: datetime) -> bool:
	"""A vaga de hora-aula é sempre em horas cheias (decisão do RH: sem ponto, paga a hora cheia)."""
	minutos = int((fim - inicio).total_seconds() // 60)
	return minutos > 0 and minutos % 60 == 0


def valor_do_plantao(
	cfg: ValorDoCargo, inicio: datetime, fim: datetime, feriados: Iterable[date] = ()
) -> Decimal:
	"""Valor do plantão do talento não-CLT.

	- Diária: o valor negociado, sem proporcional e sem acréscimo.
	- Hora-aula: horas do plantão (sempre cheias) x valor, e cada minuto soma os acréscimos que valem nele: domingo
	  ou feriado (o do dia do minuto; feriado e domingo não somam entre si: vale o maior) e noturno (22h-5h). Hora
	  cheia, sem a hora noturna reduzida.
	"""
	if cfg.unidade == DIARIA:
		return Decimal(cfg.valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
	if not horas_cheias(inicio, fim):
		raise ValueError("O plantão de hora-aula precisa ser em horas cheias.")
	feriados = set(feriados or ())
	valor_minuto = Decimal(cfg.valor) / Decimal(60)
	total = Decimal(0)
	momento = inicio
	while momento < fim:
		dia = momento.date()
		pct = Decimal(0)
		if dia in feriados:
			pct = max(pct, Decimal(cfg.pct_feriado))
		if dia.weekday() == 6:
			pct = max(pct, Decimal(cfg.pct_domingo))
		if e_noturno(momento.hour * 60 + momento.minute):
			pct += Decimal(cfg.pct_noturno)
		total += valor_minuto * (Decimal(1) + pct / Decimal(100))
		momento += timedelta(minutes=1)
	return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def quantidade(cfg: ValorDoCargo, inicio: datetime, fim: datetime) -> Decimal:
	"""Para o relatório: horas-aula do plantão ou 1 diária."""
	if cfg.unidade == DIARIA:
		return Decimal(1)
	return Decimal(int((fim - inicio).total_seconds() // 60)) / Decimal(60)


# ------------------------------------------------------------------ textos (WhatsApp ao candidato; neutros)


def _data(d_: date) -> str:
	return f"{d_:%d/%m}"


def texto_convite_entrevista(primeiro_nome: str, empresa: str, link: str) -> str:
	return (
		f"Olá, {primeiro_nome}! A {empresa} quer conversar com você numa entrevista por vídeo. "
		f"Escolha o melhor horário (ou sugira outro) neste link: {link}"
	)


def texto_entrevista_marcada(primeiro_nome: str, quando: datetime, link_meet: str) -> str:
	return (
		f"{primeiro_nome}, sua entrevista ficou para {_data(quando.date())} às {quando:%H:%M}. "
		f"Entre pelo Google Meet neste link: {link_meet}"
	)


def texto_lembrete(primeiro_nome: str, quando: datetime, link_meet: str) -> str:
	return f"Lembrete, {primeiro_nome}: sua entrevista é hoje às {quando:%H:%M}. Link: {link_meet}"


def texto_completar_cadastro(primeiro_nome: str, link: str) -> str:
	return f"Parabéns, {primeiro_nome}! Você foi aprovado(a) na entrevista. Complete seu cadastro neste link: {link}"


def texto_aprovado(primeiro_nome: str, empresa: str) -> str:
	return f"{primeiro_nome}, seu cadastro na {empresa} foi aprovado. Você vai receber as ofertas de plantão por aqui."


def texto_recusado(primeiro_nome: str) -> str:
	return f"{primeiro_nome}, obrigado pelo interesse. Neste momento não vamos seguir com o seu cadastro."
