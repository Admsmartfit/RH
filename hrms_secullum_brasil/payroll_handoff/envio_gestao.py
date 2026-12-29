"""Envio noturno dos totais da folha declarada no eSocial ao sistema de gestão (docs/PRD-envio-sistema-gestao.md).

- Só repassa eventos JÁ baixados (`ingestion/esocial.py`): nunca consulta o eSocial (limite de 10 acessos por dia
  por CNPJ, divididos com a contabilidade).
- Só totais por empresa x competência (trabalhadores, líquido pago); nenhum dado de pessoa sai do programa.
- Roda às 23h30, depois da conferência do eSocial das 22h. Só System Manager configura e testa.
- Falha no envio não muda nada no programa: fica no "Resultado" da configuração e tenta de novo na noite seguinte.
"""

import frappe
from frappe import _
from frappe.utils import now_datetime

from hrms_secullum_brasil.engine.totais_gestao import competencia_seguinte, payload, totais
from hrms_secullum_brasil.integrations.gestao.client import ConfigGestao, GestaoClient, GestaoError

CONFIG = "Configuracao Sistema Gestao"


def validar_configuracao(doc) -> None:
	url = (doc.url or "").strip().rstrip("/")
	if url and not url.startswith("https://"):
		frappe.throw(_("O endereço do sistema de gestão precisa começar com https://."))
	doc.url = url


def _cliente() -> GestaoClient:
	cfg = frappe.get_single(CONFIG)
	return GestaoClient(
		ConfigGestao(
			url=cfg.url or "",
			chave=cfg.get_password("chave", raise_exception=False) or "",
			cf_client_id=cfg.cf_client_id or "",
			cf_client_secret=cfg.get_password("cf_client_secret", raise_exception=False) or "",
		)
	)


def _versao() -> int:
	"""Cresce a cada envio com dados novos; o sistema de gestão ignora reenvio da mesma versão."""
	return int(now_datetime().strftime("%Y%m%d%H%M%S"))


def montar(company: str, competencia: str) -> dict | None:
	from hrms_secullum_brasil.ingestion import esocial

	eventos = esocial.eventos_da_competencia(company, competencia) + esocial.eventos_da_competencia(
		company, competencia_seguinte(competencia)
	)
	t = totais(eventos, competencia)
	if t.vazio:
		return None
	cnpj = frappe.db.get_value("Company", company, "tax_id") or ""
	return payload(cnpj, t, _versao())


def _ultimo_enviado(company: str, competencia: str) -> str | None:
	return frappe.cache.hget("envio_gestao", f"{company}|{competencia}")


def enviar(forcar: bool = False) -> str:
	"""Envia as competências em conferência (a anterior e a atual) de cada empresa com o eSocial ativo."""
	from hrms_secullum_brasil.payroll_handoff.conferencia_esocial import competencias_a_conferir

	cliente = _cliente()
	partes, erros = [], []
	for company in frappe.get_all("Configuracao eSocial", filters={"ativo": 1}, pluck="company"):
		for competencia in competencias_a_conferir(now_datetime().date()):
			corpo = montar(company, competencia)
			if corpo is None:
				continue
			assinatura = frappe.as_json(corpo["totais"])
			if not forcar and _ultimo_enviado(company, competencia) == assinatura:
				continue  # nada mudou desde o último envio
			try:
				r = cliente.enviar_folha(corpo)
				frappe.cache.hset("envio_gestao", f"{company}|{competencia}", assinatura)
				partes.append(f"{company} {competencia}: {r.get('situacao', 'recebida')}")
			except GestaoError as exc:
				erros.append(f"{company} {competencia}: {exc}")
	return "; ".join(erros + partes) or _("Nada novo para enviar.")


def noturno() -> None:
	"""Job das 23h30."""
	cfg = frappe.get_single(CONFIG)
	if not cfg.ativo:
		return
	try:
		resultado = enviar()
	except GestaoError as exc:
		resultado = str(exc)
	except Exception:
		frappe.log_error(title="Envio ao sistema de gestão")
		resultado = _("Erro inesperado; veja o Error Log.")
	frappe.db.set_single_value(CONFIG, {"ultimo_envio": now_datetime(), "ultimo_resultado": resultado[:1000]})


@frappe.whitelist(methods=["POST"])
def testar_conexao() -> str:
	frappe.only_for("System Manager")
	try:
		r = _cliente().status()
	except GestaoError as exc:
		return _("Falhou: {0}").format(exc)
	return _("Conectado como {0}. Permissões: {1}.").format(
		r.get("programa"), ", ".join(r.get("escopos") or [])
	)


@frappe.whitelist(methods=["POST"])
def enviar_agora() -> str:
	frappe.only_for("System Manager")
	try:
		resultado = enviar(forcar=True)
	except GestaoError as exc:
		resultado = str(exc)
	frappe.db.set_single_value(CONFIG, {"ultimo_envio": now_datetime(), "ultimo_resultado": resultado[:1000]})
	return resultado
