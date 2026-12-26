"""NFS-e e pagamento do talento PJ (ME/MEI) — docs/PRD-banco-talentos-v3.md, RF-07.

O PJ não tem RPA: emite UMA NFS-e por mês para todos os plantões realizados naquele mês e empresa, e o pagamento só é
baixado com a nota (número + PDF/XML) anexada (`rpa.validar_plantao`). A nota chega por:
- página sem login `/ponto/nfse?t=` (token HMAC por prestador, empresa e mês; o prestador envia número e arquivo);
- o RH anexa pelo painel (aba Pagamentos → PJ/MEI).
O mês é o do calendário (como o INSS do RPA), não a competência da folha.
"""

import base64
import json
from datetime import date, timedelta

import frappe
from frappe import _
from frappe.utils import get_url, getdate, now_datetime, today

from hrms_secullum_brasil.apuracao import banco_talentos as bt
from hrms_secullum_brasil.apuracao import rpa
from hrms_secullum_brasil.engine import comunicacao as com

PLANTAO = "Plantao Eventual"
PRESTADOR = "Prestador Eventual"
TIPOS = {**bt.TIPOS_ANEXO, "application/xml": "xml", "text/xml": "xml"}


def mes(competencia: str) -> tuple[date, date]:
	"""'AAAA-MM' → primeiro e último dia do mês do calendário."""
	try:
		inicio = date(int(competencia[:4]), int(competencia[5:7]), 1)
	except (TypeError, ValueError):
		frappe.throw(_("Mês inválido: use AAAA-MM."))
	return inicio, (inicio + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def modalidades_pj() -> list[str]:
	return [m for m in frappe.get_all("Modalidade de Contratacao", pluck="name") if rpa.exige_nfse(m)]


def plantoes(prestador: str | None, company: str, competencia: str) -> list:
	modalidades = modalidades_pj()
	if not modalidades:
		return []
	inicio, fim = mes(competencia)
	filtros = {
		"company": company,
		"situacao": "Realizado",
		"modalidade": ["in", modalidades],
		"data": ["between", [inicio, fim]],
	}
	if prestador:
		filtros["prestador"] = prestador
	return frappe.get_all(
		PLANTAO,
		filters=filtros,
		fields=["name", "prestador", "prestador_nome", "data", "valor", "nfse_numero", "nfse_anexo", "pago"],
		order_by="prestador_nome asc, data asc",
	)


# ------------------------------------------------------------------ link sem login


def _token(prestador: str, company: str, competencia: str) -> str:
	corpo = json.dumps([prestador, company, competencia], separators=(",", ":"))
	return f"{bt._b64(corpo)}.{bt._assinar('nfse:' + corpo)}"


def _ler_token(t: str) -> tuple[str, str, str]:
	import hmac

	try:
		corpo_b64, assinatura = str(t or "").split(".")
		corpo = bt._de_b64(corpo_b64)
		prestador, company, competencia = json.loads(corpo)
	except (ValueError, UnicodeDecodeError, TypeError):
		frappe.throw(_("Link inválido."), frappe.AuthenticationError)
	if not hmac.compare_digest(bt._assinar("nfse:" + corpo), assinatura) or not frappe.db.exists(
		PRESTADOR, prestador
	):
		frappe.throw(_("Link inválido."), frappe.AuthenticationError)
	return prestador, company, competencia


def link(prestador: str, company: str, competencia: str) -> str:
	return get_url(f"/ponto/nfse?t={_token(prestador, company, competencia)}")


def _arquivo(conteudo: str, prestador: str, competencia: str) -> str:
	try:
		cabecalho, dados = str(conteudo).split(",", 1)
		tipo = cabecalho.split(":", 1)[1].split(";", 1)[0]
		binario = base64.b64decode(dados, validate=True)
	except (ValueError, IndexError):
		frappe.throw(_("Arquivo inválido: envie o PDF ou o XML da nota."))
	if tipo not in TIPOS:
		frappe.throw(_("Arquivo inválido: envie o PDF ou o XML da nota."))
	if len(binario) > bt.ANEXO_MAX:
		frappe.throw(_("Arquivo muito grande (máximo 5 MB)."))
	return (
		frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"nfse-{competencia}.{TIPOS[tipo]}",
				"attached_to_doctype": PRESTADOR,
				"attached_to_name": prestador,
				"is_private": 1,
				"content": binario,
			}
		)
		.insert(ignore_permissions=True)
		.file_url
	)


def gravar(prestador: str, company: str, competencia: str, numero: str, conteudo: str | None) -> int:
	"""Uma NFS-e para todos os plantões realizados do mês (os já pagos ficam como estão)."""
	numero = (numero or "").strip()[:60]
	if not numero:
		frappe.throw(_("Informe o número da NFS-e."))
	if not conteudo:
		frappe.throw(_("Anexe o PDF ou o XML da NFS-e."))
	lista = [p for p in plantoes(prestador, company, competencia) if not p.pago]
	if not lista:
		frappe.throw(_("Nenhum plantão realizado a pagar neste mês."))
	url = _arquivo(conteudo, prestador, competencia)
	for p in lista:
		frappe.db.set_value(
			PLANTAO,
			p.name,
			{"nfse_numero": numero, "nfse_anexo": url, "nfse_recebida": 1},
			update_modified=True,
		)
	return len(lista)


@frappe.whitelist(allow_guest=True)
def dados(t: str) -> dict:
	prestador, company, competencia = _ler_token(t)
	nome = frappe.db.get_value(PRESTADOR, prestador, "nome")
	lista = plantoes(prestador, company, competencia)
	return {
		"nome": com.primeiro_nome(nome),
		"empresa": bt._nome_da_empresa(company),
		"competencia": competencia,
		"plantoes": [{"data": str(p.data), "valor": float(p.valor or 0)} for p in lista],
		"total": float(sum(p.valor or 0 for p in lista)),
		"enviada": bool(lista) and all(p.nfse_anexo for p in lista),
		"aberto": any(not p.pago for p in lista),
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def enviar(t: str, numero: str, arquivo: str) -> dict:
	bt._limitar("nfse", 10, 60 * 60)
	prestador, company, competencia = _ler_token(t)
	with bt.como_sistema():
		n = gravar(prestador, company, competencia, numero, arquivo)
	frappe.db.commit()
	return {"ok": True, "plantoes": n}


# ------------------------------------------------------------------ painel do RH (aba Pagamentos → PJ/MEI)


@frappe.whitelist()
def painel(company: str, competencia: str) -> list[dict]:
	frappe.only_for(rpa.PAPEIS_PAGAR)
	grupos: dict[str, dict] = {}
	for p in plantoes(None, company, competencia):
		g = grupos.setdefault(
			p.prestador,
			{
				"prestador": p.prestador,
				"nome": p.prestador_nome,
				"plantoes": 0,
				"total": 0.0,
				"numeros": set(),
			},
		)
		g["plantoes"] += 1
		g["total"] += float(p.valor or 0)
		g.setdefault("pendentes", 0)
		g.setdefault("sem_nota", 0)
		if not p.pago:
			g["pendentes"] += 1
			if not (p.nfse_numero and p.nfse_anexo):
				g["sem_nota"] += 1
		if p.nfse_numero:
			g["numeros"].add(p.nfse_numero)
		if p.nfse_anexo:
			g["anexo"] = p.nfse_anexo
	saida = []
	for g in grupos.values():
		situacao = "Pago" if not g["pendentes"] else "Aguardando NFS-e" if g["sem_nota"] else "NFS-e recebida"
		saida.append(
			{**g, "numeros": sorted(g["numeros"]), "situacao": situacao, "anexo": g.get("anexo") or ""}
		)
	return saida


@frappe.whitelist()
def anexar(prestador: str, company: str, competencia: str, numero: str, arquivo: str) -> dict:
	frappe.only_for(rpa.PAPEIS_PAGAR)
	bt._checar_empresa(company)
	return {"plantoes": gravar(prestador, company, competencia, numero, arquivo)}


@frappe.whitelist()
def solicitar(prestador: str, company: str, competencia: str) -> dict:
	"""Manda ao PJ o link para enviar a NFS-e do mês (uma mensagem por mês)."""
	frappe.only_for(rpa.PAPEIS_PAGAR)
	bt._checar_empresa(company)
	pr = frappe.get_doc(PRESTADOR, prestador)
	lista = [p for p in plantoes(prestador, company, competencia) if not p.pago]
	if not lista:
		frappe.throw(_("Nenhum plantão realizado a pagar neste mês."))
	inicio, _fim = mes(competencia)
	texto = _(
		"Olá, {0}! Seus {1} plantão(ões) de {2:%m/%Y} na {3} foram confirmados. Envie a NFS-e do mês (uma nota "
		"para todos) por este link: {4}"
	).format(
		com.primeiro_nome(pr.nome),
		len(lista),
		inicio,
		bt._nome_da_empresa(company),
		link(prestador, company, competencia),
	)
	situacao = bt._mensagem(pr, texto, chave=f"NFSE:{prestador}:{company}:{competencia}")
	return {"situacao": situacao or "já enviada"}


@frappe.whitelist()
def baixar(prestador: str, company: str, competencia: str, data_pagamento: str | None = None) -> dict:
	"""Marca como pagos os plantões do mês com a NFS-e anexada (`rpa.validar_plantao` confere)."""
	frappe.only_for(rpa.PAPEIS_PAGAR)
	bt._checar_empresa(company)
	dia = getdate(data_pagamento or today())
	if dia > getdate(today()):
		frappe.throw(_("A data do pagamento não pode ser no futuro."))
	lista = [p for p in plantoes(prestador, company, competencia) if not p.pago]
	if not lista:
		frappe.throw(_("Nada a pagar neste mês."))
	if any(not (p.nfse_numero and p.nfse_anexo) for p in lista):
		frappe.throw(_("Anexe a NFS-e (número e arquivo) antes de baixar o pagamento."))
	for p in lista:
		doc = frappe.get_doc(PLANTAO, p.name)
		doc.pago = 1
		if doc.meta.has_field("data_pagamento"):
			doc.data_pagamento = dia
		doc.save(ignore_permissions=True)
	return {
		"plantoes": len(lista),
		"total": float(sum(p.valor or 0 for p in lista)),
		"em": str(now_datetime()),
	}
