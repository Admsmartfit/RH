"""Escala para imprimir e afixar no quadro de avisos (RH, 22/12/2026): PDF em paisagem, uma semana por página. As
regras da página ficam em `engine/escala_impressao.py`; aqui só a leitura (escala publicada, sem rascunho) e o HTML."""

import calendar
from datetime import date

import frappe
from frappe import _
from frappe.utils import format_datetime, now_datetime

from hrms_secullum_brasil.apuracao import cockpit_escala as ce
from hrms_secullum_brasil.apuracao.adaptador import eh_feriado, lista_de_feriados
from hrms_secullum_brasil.apuracao.lote import modo_lote
from hrms_secullum_brasil.engine import escala_impressao as ei
from hrms_secullum_brasil.engine.comunicacao import nome_proprio

MESES = (
	"janeiro",
	"fevereiro",
	"março",
	"abril",
	"maio",
	"junho",
	"julho",
	"agosto",
	"setembro",
	"outubro",
	"novembro",
	"dezembro",
)

TEMPLATE = """
<style>
	@page { size: A4 landscape; margin: 10mm; }
	body { font-family: Arial, Helvetica, sans-serif; color: #000; }
	.pagina { page-break-after: always; }
	.pagina:last-child { page-break-after: auto; }
	h1 { font-size: 22pt; margin: 0; }
	.sub { font-size: 13pt; margin: 2px 0 8px; }
	table { width: 100%; border-collapse: collapse; table-layout: fixed; }
	th, td { border: 1.5px solid #000; padding: 5px 4px; text-align: center; vertical-align: middle; }
	th { background: #e6e6e6; font-size: 12pt; }
	th .data { display: block; font-size: 15pt; }
	th.domingo, th.feriado { background: #bdbdbd; }
	th .marca { display: block; font-size: 9pt; font-weight: bold; }
	td.nome { text-align: left; font-size: 12pt; font-weight: bold; width: 17%; }
	td.nome .cargo { display: block; font-size: 9pt; font-weight: normal; }
	td.trabalha { font-size: 12.5pt; font-weight: bold; }
	td.folga { background: #d0d0d0; font-size: 11pt; font-weight: bold; letter-spacing: 1px; }
	td.vazio { color: #555; }
	td.fora { background: #f2f2f2; }
	td.total { font-size: 12pt; font-weight: bold; width: 7%; }
	tr.conta td { font-size: 10pt; background: #f2f2f2; }
	.rodape { margin-top: 8px; font-size: 9.5pt; width: 100%; }
	.rodape td { border: 0; padding: 0; text-align: left; }
	.legenda { margin-top: 4px; font-size: 9.5pt; }
</style>
{% for s in semanas %}
<div class="pagina">
	<h1>ESCALA DE TRABALHO — {{ unidade }}</h1>
	<p class="sub"><b>{{ s.titulo }}</b> · {{ mes_nome }}{% if cargo %} · {{ cargo }}{% endif %}</p>
	<table>
		<thead><tr>
			<th style="width:17%">Colaborador</th>
			{% for c in s.colunas %}
			<th class="{{ 'domingo' if c.domingo else '' }} {{ 'feriado' if c.feriado else '' }}">
				{{ c.dia_semana }}<span class="data">{{ c.rotulo if c.no_mes else '' }}</span>
				{% if c.feriado and c.no_mes %}<span class="marca">FERIADO</span>{% endif %}
			</th>
			{% endfor %}
			<th style="width:7%">Horas na semana</th>
		</tr></thead>
		<tbody>
		{% for l in s.linhas %}
			<tr>
				<td class="nome">{{ l.nome }}{% if l.cargo %}<span class="cargo">{{ l.cargo }}</span>{% endif %}</td>
				{% for x in l.celulas %}<td class="{{ x.tipo }}">{{ x.linhas | join('<br>') }}</td>{% endfor %}
				<td class="total">{{ l.horas_semana }}</td>
			</tr>
		{% endfor %}
			<tr class="conta">
				<td class="nome">Pessoas trabalhando</td>
				{% for n in s.no_dia %}<td>{{ n if s.colunas[loop.index0].no_mes else '' }}</td>{% endfor %}
				<td></td>
			</tr>
		</tbody>
	</table>
	<p class="legenda"><b>Como ler:</b> o horário é a entrada e a saída de cada trecho (duas linhas = há intervalo entre
	elas). <b>FOLGA</b> = dia de folga. "—" = sem escala neste dia. Dias em cinza no cabeçalho: domingo e feriado.</p>
	<table class="rodape"><tr>
		<td>Escala publicada no sistema de ponto. Impressa em {{ impresso_em }}. Mudanças são avisadas com antecedência
		pelo gestor e pelo WhatsApp.</td>
		<td style="text-align:right">Gestor(a): ______________________________</td>
	</tr></table>
</div>
{% endfor %}
"""


def dados(company: str, competencia: str, designation: str | None = None) -> dict:
	ano, mes = (int(x) for x in competencia.split("-")[:2])
	inicio, fim = date(ano, mes, 1), date(ano, mes, calendar.monthrange(ano, mes)[1])
	pessoas, feriados = [], {}
	with modo_lote():
		for p in ce._colaboradores(company, designation):
			dias = ce.dias_do_colaborador(p.name, inicio, fim)
			pessoas.append(
				ei.Pessoa(
					nome_proprio(p.employee_name), nome_proprio(p.designation), {d.data: d for d in dias}
				)
			)
			if not feriados:
				lista = lista_de_feriados(frappe.get_cached_doc("Employee", p.name))
				feriados = {d.data: "Feriado" for d in dias if eh_feriado(lista, d.data)}
	return {
		"semanas": ei.montar(ano, mes, pessoas, feriados),
		"unidade": frappe.get_cached_value("Company", company, "company_name") or company,
		"mes_nome": f"{MESES[mes - 1]} de {ano}",
		"cargo": designation,
		"impresso_em": format_datetime(now_datetime(), "dd/MM/yyyy HH:mm"),
	}


@frappe.whitelist()
def baixar(company: str, competencia: str, designation: str | None = None):
	"""PDF da escala publicada do mês (sem os rascunhos)."""
	from frappe.utils.pdf import get_pdf

	ce._checar_leitura()
	contexto = dados(company, competencia, designation or None)
	if not contexto["semanas"]:
		frappe.throw(_("Não há escala publicada com alguém trabalhando neste mês."))
	html = frappe.render_template(TEMPLATE, contexto)
	frappe.local.response.filename = f"Escala {company} {competencia}.pdf"
	frappe.local.response.filecontent = get_pdf(html, {"orientation": "Landscape"})
	frappe.local.response.type = "pdf"
