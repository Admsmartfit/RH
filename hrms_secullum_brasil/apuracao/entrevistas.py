"""Entrevista do Banco de Talentos (docs/PRD-banco-talentos-v2.md, RF-03 e RF-04).

- Entrevista rápida (já realizada, sem agenda) ou o gerente propõe de 1 a 6 horários; o candidato recebe pelo WhatsApp o link `/ponto/entrevista?t=` (token HMAC) e
  escolhe um ou sugere outro (contraproposta). O gerente aceita a contraproposta ou manda novas opções.
- Marcada: o programa cria o evento na agenda Google da empresa (Configuracao Banco de Talentos.google_calendar, pela
  integração Google Calendar do Frappe) com o **Google Meet**, convidando o gerente e o candidato. O link vai também
  pelo WhatsApp. Sem agenda Google configurada, a entrevista fica marcada sem link e o gerente é avisado.
- Lembrete ao candidato 2 h antes (job de 10 em 10 min). "Não compareceu": reagendar ou recusar.
- Scorecard: checklist + 4 critérios de 1 a 5 estrelas; média e nota mínima pelo engine (`engine/talentos.py`). Aprovado
  pelo gerente → etapa Validação (a segunda aprovação é do RH, em `banco_talentos.aprovar_rh`).
"""

import base64
import hashlib
import hmac
import json
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, get_url, now_datetime

from hrms_secullum_brasil.apuracao import talentos
from hrms_secullum_brasil.engine import comunicacao as com
from hrms_secullum_brasil.engine import talentos as tl

AGENDA = "Agenda de Entrevista"
PRESTADOR = "Prestador Eventual"
PAPEIS = ("System Manager", "RH Ponto", "Gestor Ponto")
AGUARDANDO, CONTRAPROPOSTA, MARCADA, REALIZADA, NAO_COMPARECEU, CANCELADA = (
	"Aguardando candidato",
	"Contraproposta",
	"Marcada",
	"Realizada",
	"Não compareceu",
	"Cancelada",
)
ABERTAS = (AGUARDANDO, CONTRAPROPOSTA, MARCADA)
CAMPOS_NOTA = {
	"Aparência e apresentação": "nota_aparencia",
	"Comportamento e comunicação": "nota_comportamento",
	"Domínio técnico": "nota_tecnica",
	"Aderência às regras": "nota_regras",
}


# ------------------------------------------------------------------ token do link do candidato


def _chave() -> bytes:
	from frappe.utils.password import get_encryption_key

	return f"entrevista:{get_encryption_key()}".encode()


def _b64(dados: bytes) -> str:
	return base64.urlsafe_b64encode(dados).decode().rstrip("=")


def gerar_token(agenda: str) -> str:
	corpo = _b64(agenda.encode())
	return f"{corpo}.{_b64(hmac.new(_chave(), corpo.encode(), hashlib.sha256).digest())}"


def _ler_token(t: str):
	try:
		corpo, assinatura = str(t or "").split(".")
		if not hmac.compare_digest(
			_b64(hmac.new(_chave(), corpo.encode(), hashlib.sha256).digest()), assinatura
		):
			raise ValueError
		nome = base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)).decode()
		return frappe.get_doc(AGENDA, nome)
	except (ValueError, UnicodeDecodeError, frappe.DoesNotExistError):
		frappe.throw(_("Link inválido."), frappe.AuthenticationError)


def link(agenda: str) -> str:
	return get_url(f"/ponto/entrevista?t={gerar_token(agenda)}")


# ------------------------------------------------------------------ apoio


def _checar(prestador: str):
	from hrms_secullum_brasil.apuracao.banco_talentos import _checar_prestador

	return _checar_prestador(prestador)


def _mensagem(pr, texto: str, chave: str | None = None) -> None:
	from hrms_secullum_brasil.apuracao.banco_talentos import _mensagem as enviar

	enviar(pr, texto, chave)


def _avisar_gerente(doc, texto: str, chave: str) -> None:
	"""Sininho do painel (Notification Log da agenda) e WhatsApp ao gerente, pelas travas de sempre."""
	from hrms_secullum_brasil.apuracao.tarefas import whatsapp_ao_usuario

	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"for_user": doc.gerente,
			"type": "Alert",
			"subject": texto[:140],
			"document_type": AGENDA,
			"document_name": doc.name,
		}
	).insert(ignore_permissions=True)
	whatsapp_ao_usuario(doc.gerente, texto, chave, doc.company)


def _no_minuto(valor):
	return get_datetime(valor).replace(second=0, microsecond=0)


def _horarios(valores) -> list:
	lista = json.loads(valores) if isinstance(valores, str) else list(valores or [])
	return sorted({_no_minuto(x) for x in lista if x})


def resumo(agenda: str) -> dict:
	doc = frappe.get_doc(AGENDA, agenda)
	return {
		"name": doc.name,
		"situacao": doc.situacao,
		"inicio": str(doc.inicio or "")[:16],
		"link_meet": doc.link_meet,
		"contraproposta": doc.contraproposta,
		"gerente": doc.gerente,
		"horarios": [
			{"inicio": str(h.inicio)[:16], "proposto_por": h.proposto_por, "situacao": h.situacao}
			for h in doc.horarios
		],
		"notas": {criterio: doc.get(campo) for criterio, campo in CAMPOS_NOTA.items()},
		"checklist": [x for x in (doc.checklist or "").splitlines() if x],
		"media": doc.media,
		"justificativa": doc.justificativa,
		"resultado": doc.resultado,
	}


# ------------------------------------------------------------------ gerente propõe; candidato escolhe ou contrapropõe


@frappe.whitelist()
def propor(prestador: str, horarios, email_gerente: str | None = None, duracao_min: int | str = 30) -> dict:
	"""1 a 6 horários futuros (v3: um basta). Cancela a agenda aberta anterior e manda o link pelo WhatsApp."""
	frappe.only_for(PAPEIS)
	pr = _checar(prestador)
	if pr.etapa != tl.ENTREVISTA:
		frappe.throw(_("O candidato precisa estar na etapa Entrevista."))
	opcoes = [h for h in _horarios(horarios) if h > now_datetime()]
	if not 1 <= len(opcoes) <= 6:
		frappe.throw(_("Proponha de 1 a 6 horários futuros."))
	for anterior in frappe.get_all(
		AGENDA, filters={"prestador": pr.name, "situacao": ["in", list(ABERTAS)]}, pluck="name"
	):
		cancelar(anterior, avisar=False)
	user = frappe.session.user
	doc = frappe.get_doc(
		{
			"doctype": AGENDA,
			"prestador": pr.name,
			"company": pr.company,
			"gerente": user,
			"email_gerente": (email_gerente or "").strip() or frappe.db.get_value("User", user, "email"),
			"email_candidato": pr.email,
			"duracao_min": cint(duracao_min) or 30,
			"situacao": AGUARDANDO,
			"horarios": [{"inicio": h, "proposto_por": "Gerente", "situacao": "Proposto"} for h in opcoes],
		}
	).insert(ignore_permissions=True)
	_mensagem(
		pr,
		tl.texto_convite_entrevista(com.primeiro_nome(pr.nome), _empresa(pr.company), link(doc.name)),
		chave=f"ENTC:{doc.name}",
	)
	return resumo(doc.name)


def _empresa(company: str) -> str:
	return frappe.get_cached_value("Company", company, "company_name") or company


@frappe.whitelist(allow_guest=True)
def dados(t: str) -> dict:
	doc = _ler_token(t)
	pr = frappe.get_doc(PRESTADOR, doc.prestador)
	agora = now_datetime()
	return {
		"nome": com.primeiro_nome(pr.nome),
		"empresa": _empresa(doc.company),
		"situacao": doc.situacao,
		"inicio": str(doc.inicio or "")[:16],
		"link_meet": doc.link_meet if doc.situacao == MARCADA else None,
		"opcoes": [
			str(h.inicio)[:16]
			for h in doc.horarios
			if h.proposto_por == "Gerente" and h.situacao == "Proposto" and get_datetime(h.inicio) > agora
		]
		if doc.situacao == AGUARDANDO
		else [],
		"contraproposta": doc.contraproposta,
		"aberta": doc.situacao in (AGUARDANDO, CONTRAPROPOSTA),
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def escolher(t: str, inicio: str) -> dict:
	doc = _ler_token(t)
	if doc.situacao != AGUARDANDO:
		frappe.throw(_("Esta entrevista não está esperando a sua escolha."))
	quando = _no_minuto(inicio)
	linha = next(
		(h for h in doc.horarios if _no_minuto(h.inicio) == quando and h.proposto_por == "Gerente"), None
	)
	if not linha or quando <= now_datetime():
		frappe.throw(_("Escolha um dos horários propostos."))
	_marcar(doc, quando)
	frappe.db.commit()
	return {"situacao": doc.situacao, "inicio": str(doc.inicio)[:16], "link_meet": doc.link_meet}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def contrapropor(t: str, texto: str) -> dict:
	"""O candidato sugere outro horário (texto livre, ex.: "terça depois das 14h"); o gerente responde no painel."""
	doc = _ler_token(t)
	if doc.situacao not in (AGUARDANDO, CONTRAPROPOSTA):
		frappe.throw(_("Esta entrevista não está aberta."))
	texto = (texto or "").strip()[:300]
	if not texto:
		frappe.throw(_("Escreva quando você pode."))
	doc.situacao, doc.contraproposta = CONTRAPROPOSTA, texto
	doc.save(ignore_permissions=True)
	_avisar_gerente(
		doc,
		_("{0} sugeriu outro horário para a entrevista: {1}").format(doc.prestador_nome, texto),
		f"ENTP:{doc.name}:{frappe.generate_hash(length=6)}",
	)
	frappe.db.commit()
	return {"situacao": doc.situacao}


@frappe.whitelist()
def aceitar_contraproposta(agenda: str, inicio: str) -> dict:
	"""O gerente fecha a data combinada com o candidato."""
	frappe.only_for(PAPEIS)
	doc = frappe.get_doc(AGENDA, agenda)
	_checar(doc.prestador)
	if doc.situacao not in (AGUARDANDO, CONTRAPROPOSTA):
		frappe.throw(_("Esta entrevista não está aberta."))
	quando = _no_minuto(inicio)
	if quando <= now_datetime():
		frappe.throw(_("Escolha uma data futura."))
	doc.append("horarios", {"inicio": quando, "proposto_por": "Candidato", "situacao": "Proposto"})
	_marcar(doc, quando)
	return resumo(doc.name)


def _marcar(doc, quando) -> None:
	for h in doc.horarios:
		h.situacao = "Escolhido" if _no_minuto(h.inicio) == quando else "Recusado"
	doc.situacao, doc.inicio, doc.lembrete_enviado = MARCADA, quando, 0
	doc.save(ignore_permissions=True)
	try:
		evento = criar_evento_google(doc)
	except Exception:
		frappe.log_error(title=f"Entrevista {doc.name}: evento no Google")
		evento = None
	if evento:
		doc.db_set({"google_evento": evento.get("id"), "link_meet": evento.get("link")})
	pr = frappe.get_doc(PRESTADOR, doc.prestador)
	link_meet = doc.link_meet or _("o link será enviado pelo gerente")
	_mensagem(
		pr,
		tl.texto_entrevista_marcada(com.primeiro_nome(pr.nome), get_datetime(doc.inicio), link_meet),
		chave=f"ENTM:{doc.name}:{get_datetime(doc.inicio):%Y%m%d%H%M}",
	)
	aviso = _("Entrevista com {0} marcada para {1}.").format(
		doc.prestador_nome, f"{get_datetime(doc.inicio):%d/%m %H:%M}"
	)
	if not doc.link_meet:
		aviso += " " + _("Sem link do Meet: configure a agenda Google na Configuração Banco de Talentos.")
	_avisar_gerente(doc, aviso, f"ENTG:{doc.name}:{get_datetime(doc.inicio):%Y%m%d%H%M}")


@frappe.whitelist()
def cancelar(agenda: str, avisar: bool = True) -> dict:
	frappe.only_for(PAPEIS)
	doc = frappe.get_doc(AGENDA, agenda)
	if doc.situacao in (REALIZADA, CANCELADA):
		return {"situacao": doc.situacao}
	if doc.google_evento:
		try:
			cancelar_evento_google(doc)
		except Exception:
			frappe.log_error(title=f"Entrevista {doc.name}: cancelar no Google")
	doc.db_set("situacao", CANCELADA)
	return {"situacao": CANCELADA}


@frappe.whitelist()
def nao_compareceu(agenda: str, acao: str, motivo: str | None = None) -> dict:
	"""Reagendar (o gerente propõe de novo) ou recusar o candidato."""
	frappe.only_for(PAPEIS)
	doc = frappe.get_doc(AGENDA, agenda)
	_checar(doc.prestador)
	if doc.situacao != MARCADA:
		frappe.throw(_("Só a entrevista marcada."))
	doc.db_set("situacao", NAO_COMPARECEU)
	if acao == "recusar":
		from hrms_secullum_brasil.apuracao.banco_talentos import recusar

		recusar(doc.prestador, (motivo or "").strip() or _("não compareceu à entrevista"))
	return {"situacao": NAO_COMPARECEU, "acao": acao}


# ------------------------------------------------------------------ scorecard e aprovação do gerente


@frappe.whitelist()
def entrevista_rapida(
	prestador: str,
	notas,
	checklist=None,
	justificativa: str | None = None,
	aprovar: int | str = 1,
	perfil=None,
) -> dict:
	"""Modo A (v3, RF-03): o gerente já conversou (presencial, telefone, chamada de WhatsApp). Registra a entrevista como
	Realizada, sem agenda prévia, e avalia na mesma hora."""
	frappe.only_for(PAPEIS)
	pr = _checar(prestador)
	if pr.etapa != tl.ENTREVISTA:
		frappe.throw(_("O candidato precisa estar na etapa Entrevista."))
	for anterior in frappe.get_all(
		AGENDA, filters={"prestador": pr.name, "situacao": ["in", list(ABERTAS)]}, pluck="name"
	):
		cancelar(anterior, avisar=False)
	user = frappe.session.user
	doc = frappe.get_doc(
		{
			"doctype": AGENDA,
			"prestador": pr.name,
			"company": pr.company,
			"gerente": user,
			"email_gerente": frappe.db.get_value("User", user, "email"),
			"email_candidato": pr.email,
			"situacao": REALIZADA,
			"inicio": _no_minuto(now_datetime()),
			"duracao_min": 0,
		}
	).insert(ignore_permissions=True)
	return avaliar(doc.name, notas, checklist, justificativa, aprovar, perfil)


@frappe.whitelist()
def avaliar(
	agenda: str,
	notas,
	checklist=None,
	justificativa: str | None = None,
	aprovar: int | str = 1,
	perfil=None,
) -> dict:
	"""Lança as estrelas, o checklist e o perfil do candidato (v3). Aprovar exige todas as estrelas, o checklist, a
	média mínima (ou justificativa) e o perfil completo. Aprovado → etapa Validação e, com a modalidade escolhida e
	faltando algo, o link "Complete seu cadastro" sai na hora; reprovado → recusado."""
	frappe.only_for(PAPEIS)
	doc = frappe.get_doc(AGENDA, agenda)
	pr = _checar(doc.prestador)
	if doc.situacao not in (MARCADA, REALIZADA):
		frappe.throw(_("Avalie a entrevista marcada."))
	from hrms_secullum_brasil.apuracao import banco_talentos as bt

	if perfil:
		bt.gravar_perfil(pr, perfil, validar=bool(cint(aprovar)))
	elif cint(aprovar):
		bt.gravar_perfil(pr, {}, validar=True)
	notas = json.loads(notas) if isinstance(notas, str) else dict(notas or {})
	notas = {k: cint(v) for k, v in notas.items() if k in CAMPOS_NOTA and v}
	itens = json.loads(checklist) if isinstance(checklist, str) else list(checklist or [])
	esperados = talentos.checklist()
	checklist_ok = all(x in itens for x in esperados)
	try:
		media = tl.media_das_estrelas(notas.values()) if notas else None
	except ValueError as erro:
		frappe.throw(_(str(erro)))
	aprova = bool(cint(aprovar))
	if aprova:
		erros = tl.erros_da_aprovacao_do_gerente(notas, checklist_ok, justificativa, talentos.nota_minima())
		if erros:
			frappe.throw("<br>".join(erros), title=_("Confira a avaliação"))
	for criterio, campo in CAMPOS_NOTA.items():
		doc.set(campo, notas.get(criterio))
	doc.update(
		{
			"checklist": "\n".join(x for x in itens if x in esperados),
			"media": float(media) if media is not None else None,
			"justificativa": (justificativa or "").strip() or None,
			"resultado": "Aprovado" if aprova else "Reprovado",
			"avaliado_por": frappe.session.user,
			"avaliado_em": now_datetime(),
			"situacao": REALIZADA,
		}
	)
	doc.save(ignore_permissions=True)
	pr.db_set("nota_entrevista", float(media) if media is not None else None)

	if aprova:
		pr.db_set({"aprovado_gerente_por": frappe.session.user, "aprovado_gerente_em": now_datetime()})
		etapa = bt.sincronizar_etapa(pr)
		bt.mandar_link_completar(pr)
	else:
		bt.recusar(pr.name, _("não aprovado na entrevista"))
		etapa = tl.RECUSADO
	return {"etapa": etapa, "media": float(media) if media is not None else None}


# ------------------------------------------------------------------ lembrete (job de 10 em 10 min)


def lembretes() -> int:
	agora = now_datetime()
	n = 0
	for a in frappe.get_all(
		AGENDA,
		filters={
			"situacao": MARCADA,
			"lembrete_enviado": 0,
			"inicio": ["between", [agora, agora + timedelta(hours=2)]],
		},
		pluck="name",
	):
		doc = frappe.get_doc(AGENDA, a)
		pr = frappe.get_doc(PRESTADOR, doc.prestador)
		_mensagem(
			pr,
			tl.texto_lembrete(com.primeiro_nome(pr.nome), get_datetime(doc.inicio), doc.link_meet or ""),
			chave=f"ENTL:{doc.name}:{get_datetime(doc.inicio):%Y%m%d%H%M}",
		)
		doc.db_set("lembrete_enviado", 1)
		n += 1
	return n


# ------------------------------------------------------------------ Google Calendar (Meet)


def _agenda_google():
	nome = talentos.cfg().get("google_calendar")
	return nome if nome and frappe.db.exists("Google Calendar", nome) else None


def criar_evento_google(doc) -> dict | None:
	"""Cria o evento na agenda Google da empresa com o Google Meet e convida o gerente e o candidato (o Google manda
	o convite por e-mail). Devolve {id, link} ou None sem agenda configurada."""
	nome = _agenda_google()
	if not nome:
		return None
	from frappe.integrations.doctype.google_calendar.google_calendar import get_google_calendar_object

	servico, conta = get_google_calendar_object(nome)
	inicio = get_datetime(doc.inicio)
	fim = inicio + timedelta(minutes=cint(doc.duracao_min) or 30)
	fuso = frappe.utils.get_system_timezone()
	corpo = {
		"summary": _("Entrevista — {0}").format(doc.prestador_nome),
		"description": _("Entrevista do Banco de Talentos ({0}).").format(_empresa(doc.company)),
		"start": {"dateTime": inicio.isoformat(), "timeZone": fuso},
		"end": {"dateTime": fim.isoformat(), "timeZone": fuso},
		"attendees": [{"email": e} for e in (doc.email_gerente, doc.email_candidato) if e],
		"conferenceData": {
			"createRequest": {
				"requestId": f"{doc.name}-{inicio:%Y%m%d%H%M}",
				"conferenceSolutionKey": {"type": "hangoutsMeet"},
			}
		},
	}
	evento = (
		servico.events()
		.insert(calendarId=conta.google_calendar_id, body=corpo, conferenceDataVersion=1, sendUpdates="all")
		.execute()
	)
	return {"id": evento.get("id"), "link": evento.get("hangoutLink")}


def cancelar_evento_google(doc) -> None:
	nome = _agenda_google()
	if not nome or not doc.google_evento:
		return
	from frappe.integrations.doctype.google_calendar.google_calendar import get_google_calendar_object

	servico, conta = get_google_calendar_object(nome)
	servico.events().delete(
		calendarId=conta.google_calendar_id, eventId=doc.google_evento, sendUpdates="all"
	).execute()
