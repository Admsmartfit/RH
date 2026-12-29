"""Fechamento de Ponto x recibo de salário (docs/PRD-conferencia-recibo.md).

O sistema de gestão baixa do Nibo o "RECIBO DE SALÁRIO" da contabilidade (Prosoft). Aqui o RH pede o PDF pela porta
de integração (permissão documentos:ler), lê as palavras com a posição (pypdf), monta os recibos
(`engine/recibo_prosoft.py`) e confere com o Fechamento de Ponto pelo "Código na folha" (`engine/conferencia_recibo.py`).
O PDF não é guardado: só o resultado, na `Conferencia Recibo Salario`. Não faz nenhuma consulta ao eSocial.
"""

import io
import json
import re

import frappe
from frappe.utils import now_datetime

from hrms_secullum_brasil.engine import conferencia_recibo as cr
from hrms_secullum_brasil.engine.recibo_prosoft import Palavra, ler
from hrms_secullum_brasil.payroll_handoff.conferencia_esocial import _rubricas_do_fechamento, periodo
from hrms_secullum_brasil.payroll_handoff.envio_gestao import _cliente

DOCTYPE = "Conferencia Recibo Salario"
PAPEIS = ("System Manager", "RH Ponto")


def palavras_do_pdf(conteudo: bytes) -> list[Palavra]:
	from pypdf import PdfReader

	saida = []
	for i, pagina in enumerate(PdfReader(io.BytesIO(conteudo)).pages):

		def visitar(texto, cm, tm, _fonte, _tamanho, i=i):
			if texto.strip():
				x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
				y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
				saida.append(Palavra(i, x, y, texto.strip()))

		pagina.extract_text(visitor_text=visitar)
	return saida


def _digitos(v) -> str:
	return re.sub(r"\D", "", v or "")


def _colaboradores(company: str, competencia: str) -> list[cr.ColaboradorRecibo]:
	inicio, fim = periodo(competencia)
	rubricas, _ = _rubricas_do_fechamento(company, inicio, fim)
	saida = []
	for e in frappe.get_all(
		"Employee",
		filters={"company": company, "status": ["in", ["Active", "Left"]]},
		fields=["name", "employee_name", "relieving_date"],
	):
		if e.relieving_date and e.relieving_date < inicio:
			continue
		saida.append(cr.ColaboradorRecibo(e.name, e.employee_name or "", "", dict(rubricas.get(e.name, {}))))
	return saida


def _codigos_do_ponto() -> frozenset:
	return frozenset(
		c.strip()
		for c in frappe.get_all(
			"Salary Component", filters={"codigo_folha": ["is", "set"]}, pluck="codigo_folha"
		)
	)


def conferir(company: str, competencia: str) -> str:
	cnpj = _digitos(frappe.db.get_value("Company", company, "tax_id"))
	cliente = _cliente()
	docs = [d for d in cliente.listar_documentos(competencia, "folha") if not cnpj or d.get("cnpj") == cnpj]
	recibos, usados = [], []
	for d in docs:
		lidos = ler(palavras_do_pdf(cliente.baixar_documento(d["id"])))
		lidos = [r for r in lidos if not cnpj or not r.cnpj or _digitos(r.cnpj) == cnpj]
		if lidos:
			recibos += lidos
			usados.append(d.get("titulo") or d["id"])
	achados = (
		cr.conferir(_colaboradores(company, competencia), recibos, _codigos_do_ponto()) if recibos else []
	)
	resumo = cr.resumo(achados)
	nome = frappe.db.get_value(DOCTYPE, {"company": company, "competencia": competencia})
	doc = frappe.get_doc(DOCTYPE, nome) if nome else frappe.new_doc(DOCTYPE)
	doc.update(
		{
			"company": company,
			"competencia": competencia,
			"situacao": "Sem recibo"
			if not recibos
			else ("Com divergência" if achados else "Sem divergência"),
			"erros": resumo["erro"],
			"alertas": resumo["alerta"],
			"recibos": len(recibos),
			"conferido_em": now_datetime(),
			"documentos": "\n".join(usados),
			"achados": json.dumps(
				[
					{
						"regra": a.regra,
						"tipo": a.tipo,
						"employee": a.employee,
						"nome": a.nome,
						"codigo": a.codigo,
						"descricao": a.descricao,
						"valor_programa": str(a.valor_programa) if a.valor_programa is not None else None,
						"valor_recibo": str(a.valor_recibo) if a.valor_recibo is not None else None,
					}
					for a in achados
				],
				ensure_ascii=False,
			),
		}
	)
	doc.flags.ignore_permissions = True
	doc.save()
	return doc.name


def _competencias() -> list[str]:
	hoje = now_datetime().date()
	ano, mes = (hoje.year, hoje.month - 1) if hoje.month > 1 else (hoje.year - 1, 12)
	return [f"{ano:04d}-{mes:02d}"]


def noturno() -> None:
	"""23h45, depois do envio ao sistema de gestão. Só com a Configuracao Sistema Gestao ligada."""
	if not frappe.db.get_single_value("Configuracao Sistema Gestao", "ativo"):
		return
	for company in frappe.get_all("Configuracao eSocial", filters={"ativo": 1}, pluck="company"):
		for competencia in _competencias():
			try:
				conferir(company, competencia)
			except Exception:
				frappe.log_error(title=f"Conferência do recibo {company} {competencia}")


@frappe.whitelist()
def conferir_agora(company: str, competencia: str) -> str:
	frappe.only_for(PAPEIS)
	if not re.fullmatch(r"\d{4}-\d{2}", competencia or ""):
		frappe.throw("Competência no formato AAAA-MM.")
	return conferir(company, competencia)
