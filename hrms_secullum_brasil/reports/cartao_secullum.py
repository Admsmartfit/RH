"""Cartão ponto no formato do Secullum (docs/PRD-simulador-funcionario.md): coleta os dias da apuração e gera o
PDF. As colunas e os totais vêm de `engine/cartao_secullum.py`.

É a conferência do programa no layout que o RH conhece; o espelho oficial (Portaria 671) é o do Secullum.
"""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, now_datetime

from hrms_secullum_brasil.engine import cartao_secullum as cs

PAPEIS = ("System Manager", "RH Ponto")


def _licencas(employee: str, inicio, fim) -> dict:
	"""Dia → ATESTADO, AFASTADO ou NAO_REMUNERADO (pelas licenças aprovadas ou em aberto). Nunca o CID."""
	saida = {}
	for la in frappe.get_all(
		"Leave Application",
		filters={
			"employee": employee,
			"from_date": ["<=", fim],
			"to_date": [">=", inicio],
			"docstatus": ["<", 2],
			"status": ["not in", ["Rejected", "Cancelled"]],
		},
		fields=["from_date", "to_date", "leave_type"],
	):
		tipo = frappe.get_cached_value("Leave Type", la.leave_type, ["is_lwp"], as_dict=True) or {}
		if cint(tipo.get("is_lwp")):
			texto = cs.NAO_REMUNERADO
		elif "atestado" in (la.leave_type or "").lower():
			texto = cs.ATESTADO
		else:
			texto = cs.AFASTADO
		dia = max(getdate(la.from_date), inicio)
		while dia <= min(getdate(la.to_date), fim):
			saida[dia] = texto
			dia += timedelta(days=1)
	return saida


def dias(employee: str, inicio, fim) -> list[cs.DiaCartao]:
	from hrms_secullum_brasil.apuracao.cartao_ponto import batidas_atuais

	emp = frappe.db.get_value("Employee", employee, ["date_of_joining", "relieving_date"], as_dict=True)
	admissao = getdate(emp.date_of_joining) if emp.date_of_joining else None
	demissao = getdate(emp.relieving_date) if emp.relieving_date else None
	apuracoes = {
		getdate(nome_data[1]): nome_data[0]
		for nome_data in frappe.get_all(
			"Apuracao Diaria",
			filters={"employee": employee, "data": ["between", [inicio, fim]]},
			fields=["name", "data"],
			as_list=True,
		)
	}
	licencas = _licencas(employee, inicio, fim)
	saida = []
	dia = inicio
	while dia <= fim:
		ap = frappe.get_doc("Apuracao Diaria", apuracoes[dia]) if dia in apuracoes else None
		fora = (admissao and dia < admissao) or (demissao and dia > demissao)
		batidas = tuple(batidas_atuais(employee, dia)) if ap and not fora else ()
		he_pagas: dict[float, int] = {}
		for faixa in ap.he_faixas if ap else []:
			if not cint(faixa.banco):
				he_pagas[flt(faixa.percentual)] = he_pagas.get(flt(faixa.percentual), 0) + cint(faixa.minutos)
		previsto = cint(ap.previsto) if ap else 0
		falta = cint(ap.falta) if ap else 0
		saida.append(
			cs.DiaCartao(
				data=dia,
				batidas=batidas,
				previsto=previsto,
				normais=cint(ap.normais) if ap else 0,
				falta=falta,
				atraso=cint(ap.atraso) if ap else 0,
				noturno=cint(ap.noturno_real) if ap else 0,
				he_pagas=he_pagas,
				banco_credito=cint(ap.he_banco) if ap else 0,
				banco_debito=cint(ap.atraso_banco) if ap else 0,
				ocorrencia=cs.ocorrencia_do_dia(
					tem_batida=bool(batidas),
					previsto=previsto,
					falta=falta,
					feriado=bool(ap and cint(ap.feriado)),
					repouso=bool(ap and ap.tipo_dia in ("Domingo", "Folga")) or dia.weekday() == 6,
					atestado=licencas.get(dia) == cs.ATESTADO,
					afastado=licencas.get(dia) == cs.AFASTADO,
					nao_remunerado=licencas.get(dia) == cs.NAO_REMUNERADO,
					antes_admissao=bool(admissao and dia < admissao),
					depois_demissao=bool(demissao and dia > demissao),
				),
				tratado=bool(ap and (ap.tratamentos or cint(ap.abonado))),
			)
		)
		dia += timedelta(days=1)
	return saida


def _hm(valor) -> str:
	"""Campo Time (timedelta "8:00:00" ou texto) → "08:00"."""
	hora, minuto = str(valor).split(":")[:2]
	return f"{int(hora):02d}:{minuto}"


def _cpf(cpf: str | None) -> str:
	d = "".join(c for c in (cpf or "") if c.isdigit())
	return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d) == 11 else (cpf or "")


def _horario(employee: str, data) -> list[str]:
	from hrms_secullum_brasil.configuracao_ponto.regras import get_perfil_vigente

	perfil = get_perfil_vigente(employee, data)
	if not perfil:
		return []
	linhas = []
	for d in perfil.get("dias") or []:
		horas = [
			_hm(d.get(c))
			for c in ("entrada1", "saida1", "entrada2", "saida2", "entrada3", "saida3")
			if d.get(c)
		]
		linhas.append(f"{d.dia_semana}: {' '.join(horas) or 'folga'}")
	return linhas


def contexto(employee: str, inicio, fim) -> dict:
	inicio, fim = getdate(inicio), getdate(fim)
	emp = frappe.db.get_value(
		"Employee",
		employee,
		[
			"name",
			"employee_name",
			"company",
			"cpf",
			"pis",
			"ctps",
			"matricula_secullum",
			"designation",
			"department",
			"date_of_joining",
			"relieving_date",
		],
		as_dict=True,
	)
	empresa = frappe.db.get_value(
		"Company", emp.company, ["company_name", "tax_id", "municipio", "uf"], as_dict=True
	)
	emp.cpf = _cpf(emp.cpf)
	cartao = cs.montar(dias(employee, inicio, fim))
	return {
		"emp": emp,
		"empresa": empresa,
		"inicio": inicio,
		"fim": fim,
		"horario": _horario(employee, fim),
		"c": cartao,
		"gerado_em": now_datetime(),
	}


def html(employee: str, inicio, fim) -> str:
	return frappe.render_template(
		"hrms_secullum_brasil/templates/cartao_secullum.html", contexto(employee, inicio, fim)
	)


def pdf(employee: str, inicio, fim) -> bytes:
	from frappe.utils.pdf import get_pdf

	return get_pdf(html(employee, inicio, fim), {"orientation": "Landscape"})


@frappe.whitelist()
def baixar(employee: str, inicio: str, fim: str) -> None:
	"""RH: o PDF do cartão ponto no formato do Secullum de qualquer colaborador e período."""
	frappe.only_for(PAPEIS)
	if getdate(fim) < getdate(inicio) or (getdate(fim) - getdate(inicio)).days > 62:
		frappe.throw(_("Informe um período de até dois meses."))
	frappe.local.response.filename = f"cartao-ponto-{employee}-{inicio}.pdf"
	frappe.local.response.filecontent = pdf(employee, inicio, fim)
	frappe.local.response.type = "download"
