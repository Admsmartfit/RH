"""Folga casada 5x2 e cobertura rápida na tela Escalas (docs/PRD-folga-casada-5x2.md, Etapa 2).

Adaptador fino: lê a escala (com os rascunhos), as batidas, os parâmetros e o regime vigente pelo cockpit
(`cockpit_escala._contexto`, `configuracao_ponto/regime_jornada.regimes_ativos`), chama `engine/folga_casada.py` e
grava tudo como `Rascunho de Escala` pelo `cockpit_escala.salvar_rascunho`, com a justificativa padrão (DC-4). A
publicação continua a do cockpit (`publicar`: Escala Mensal, Secullum pela fila e aviso no WhatsApp).
"""

import json
from datetime import date, timedelta

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime

from hrms_secullum_brasil.apuracao import cockpit_escala as ce
from hrms_secullum_brasil.apuracao.adaptador import eh_feriado, lista_de_feriados
from hrms_secullum_brasil.apuracao.lote import modo_lote
from hrms_secullum_brasil.apuracao.periodos import periodo_fechado
from hrms_secullum_brasil.configuracao_ponto import funcionamento
from hrms_secullum_brasil.configuracao_ponto.regime_jornada import regimes_ativos
from hrms_secullum_brasil.engine import escala_cobertura as cob
from hrms_secullum_brasil.engine import escala_validacao as ev
from hrms_secullum_brasil.engine import folga_casada as fc
from hrms_secullum_brasil.engine.escala import DIAS_SEMANA, TRABALHO
from hrms_secullum_brasil.engine.turno_padrao import tipo_do_dia

JUSTIFICATIVA = fc.JUSTIFICATIVA


def _pares(periodos) -> list:
	return json.loads(periodos) if isinstance(periodos, str) else list(periodos or [])


def _texto(periodos) -> list[list[str]]:
	return [[ce.hhmm(p.inicio), ce.hhmm(p.fim)] for p in periodos]


def _semana(data: date) -> tuple[date, date]:
	segunda = data - timedelta(days=data.weekday())
	return segunda, segunda + timedelta(days=6)


@frappe.whitelist()
def verificar_folga_casada(employee: str, data: str, situacao: str = TRABALHO, periodos=None) -> dict:
	"""Passo 1: o turno no sábado/domingo deixa a semana sem as folgas do regime? Se sim, os dias úteis em que ele
	pode folgar (FC-01, FC-02)."""
	ce._checar_leitura()
	ce._checar_colaborador(employee)
	fds = ce._dia_da_alteracao({"data": data, "situacao": situacao, "periodos": _pares(periodos)})
	segunda, domingo = _semana(fds.data)
	hoje = getdate()
	with modo_lote():
		dias, reais, p = ce._contexto(employee, segunda, domingo, hoje)
		regimes = regimes_ativos()
		if not fc.precisa_folga_casada(dias, fds, regimes, reais):
			return {"precisa": False, "dias": []}
		fechados = [
			segunda + timedelta(days=i)
			for i in range(5)
			if periodo_fechado(employee, segunda + timedelta(days=i))
		]
		candidatos = fc.dias_folga_candidatos(dias, fds, p, hoje, fechados, reais)
	return {
		"precisa": True,
		"situacao_folga": fc.situacao_da_folga(dias, fds),
		"dias": [
			{
				"data": str(x.data),
				"dia_semana": DIAS_SEMANA[x.data.weekday()],
				"situacao": x.situacao,
				"periodos": _texto(x.periodos),
				"permitido": x.permitido,
				"sem_quebra": x.sem_quebra,
				"motivo": x.motivo,
			}
			for x in candidatos
		],
	}


@frappe.whitelist()
def aplicar_folga_casada(
	employee: str, data_fds: str, periodos_fds, data_folga: str, turno_padrao: str | None = None
) -> dict:
	"""Passo 2: grava em rascunho o turno do fim de semana e a folga no dia útil, com a justificativa padrão, e
	devolve o painel de cobertura do dia da folga (FC-06)."""
	frappe.only_for(ce.PAPEIS_ESCRITA)
	ce._checar_colaborador(employee)
	fds, folga = getdate(data_fds), getdate(data_folga)
	if _semana(fds) != _semana(folga) or folga.weekday() >= 5:
		frappe.throw(_("A folga casada é num dia útil (segunda a sexta) da mesma semana."))
	if folga < getdate():
		frappe.throw(_("{0}: o dia já passou.").format(folga.strftime("%d/%m")))
	if periodo_fechado(employee, folga):
		frappe.throw(_("{0}: período fechado.").format(folga.strftime("%d/%m")))
	verificacao = verificar_folga_casada(employee, data_fds, TRABALHO, periodos_fds)
	situacao = verificacao.get("situacao_folga") or fc.FOLGA_COMPENSADA
	antes = next((x for x in verificacao.get("dias", []) if x["data"] == str(folga)), None)
	resultado = ce.salvar_rascunho(
		employee,
		[
			{
				"data": str(fds),
				"situacao": TRABALHO,
				"periodos": _pares(periodos_fds),
				"turno_padrao": turno_padrao,
			},
			{"data": str(folga), "situacao": situacao},
		],
		JUSTIFICATIVA,
	)
	emp = frappe.get_cached_doc("Employee", employee)
	painel = painel_cobertura_dia(
		emp.company,
		str(folga),
		emp.designation,
		json.dumps(antes["periodos"] if antes else []),
		employee,
	)
	return {"resultado": resultado, "painel": painel}


def _aberto(company: str, data: date) -> tuple[int, int]:
	feriados = lista_de_feriados(frappe._dict(company=company, holiday_list=None))
	tipo = tipo_do_dia(data, {data} if eh_feriado(feriados, data) else ())
	return cob.funcionamento(tipo, data.weekday(), funcionamento.tabela(company))


def _alterados_aqui(employees: list[str], data: date) -> list[str]:
	"""Quem tem rascunho da cobertura nesse dia (botão Desfazer)."""
	return frappe.get_all(
		ce.RASCUNHO,
		filters={"employee": ["in", employees or [""]], "data": data, "justificativa": JUSTIFICATIVA},
		pluck="employee",
	)


@frappe.whitelist()
def painel_cobertura_dia(
	company: str, data: str, designation=None, turno_removido=None, titular: str | None = None
) -> dict:
	"""Passo 3: horas sem ninguém do dia (escala + rascunhos + plantões) e os colegas com as opções de 1 clique."""
	ce._checar_leitura()
	data = getdate(data)
	hoje = getdate()
	removido = ce.periodos_do_texto(_pares(turno_removido))
	pessoas = ce._colaboradores(company, designation)
	trabalhando, colegas = [], []
	with modo_lote():
		for pessoa in pessoas:
			dias, reais, p = ce._contexto(pessoa.name, data, data, hoje)
			vigente = {x.data: x for x in ev.combinar(dias, (), reais)}.get(data)
			if vigente is not None and vigente.trabalho:
				trabalhando.append((pessoa.employee_name, [(x.inicio, x.fim) for x in vigente.periodos]))
			if pessoa.name != titular:
				colegas.append(ev.Colega(pessoa.name, pessoa.employee_name, tuple(dias), p, reais))
		from hrms_secullum_brasil.apuracao import cobertura as vagas_cobertura

		for linha in vagas_cobertura.plantoes_do_periodo(ce.empresas_da_escala(company), data, data).get(
			data, []
		):
			trabalhando.append(linha)
		abre, fecha = _aberto(company, data)
		dia_cob = cob.cobertura_do_dia(trabalhando, abre, fecha)
		faixas = fc.faixas_de(dia_cob.sem_ninguem)
		sugeridos, bloqueados = fc.sugerir_coberturas(
			data, removido, faixas, colegas, regimes_ativos(), agora=now_datetime()
		)
		barra = fc.barra_do_dia(trabalhando, abre, fecha)
		cobrem = fc.quem_cobre(removido, trabalhando) if not faixas else ()
	nome_titular = frappe.db.get_value("Employee", titular, "employee_name") if titular else None
	return {
		"barra": [
			{
				"inicio": ce.hhmm(t.inicio),
				"fim": ce.hhmm(t.fim),
				"pessoas": t.pessoas,
				"nomes": list(t.nomes),
				"largura": round(100 * (t.fim - t.inicio) / (fecha - abre), 2),
			}
			for t in barra
		],
		"quem_cobre": list(cobrem),
		"data": str(data),
		"dia_semana": DIAS_SEMANA[data.weekday()],
		"company": company,
		"designation": designation,
		"titular": {"employee": titular, "nome": nome_titular} if titular else None,
		"turno_removido": _texto(removido),
		"funcionamento": f"{ce.hhmm(abre)}-{ce.hhmm(fecha)}" if fecha > abre else "Fechado",
		"faixas": [
			{"inicio": ce.hhmm(f.inicio), "fim": ce.hhmm(f.fim), "minutos": f.minutos} for f in faixas
		],
		"coberto": not faixas,
		"colegas": [
			{
				"employee": c.employee,
				"nome": c.nome,
				"periodos": _texto(c.periodos_atuais),
				"trabalha_no_dia": c.trabalha_no_dia,
				"minutos_semana": c.minutos_semana,
				"teto_semanal": c.teto_semanal,
				"opcoes": [
					{
						"tipo": o.tipo,
						"rotulo": o.rotulo,
						"periodos": _texto(o.periodos),
						"minutos_trabalho": o.minutos_trabalho,
						"cobre_minutos": o.cobre_minutos,
					}
					for o in c.opcoes
				],
			}
			for c in sugeridos
		],
		"bloqueados": [{"employee": b.employee, "nome": b.nome, "motivo": b.motivo} for b in bloqueados],
		"alterados": _alterados_aqui([p.name for p in pessoas], data),
	}


@frappe.whitelist()
def aplicar_ajuste_cobertura(
	employee: str,
	data: str,
	periodos,
	company: str | None = None,
	designation=None,
	turno_removido=None,
	titular: str | None = None,
) -> dict:
	"""Grava o ajuste do colega em rascunho (justificativa padrão) e devolve o painel recalculado."""
	frappe.only_for(ce.PAPEIS_ESCRITA)
	ce._checar_colaborador(employee)
	resultado = ce.salvar_rascunho(
		employee, [{"data": data, "situacao": TRABALHO, "periodos": _pares(periodos)}], JUSTIFICATIVA
	)
	company = company or frappe.db.get_value("Employee", employee, "company")
	return {
		"resultado": resultado,
		"painel": painel_cobertura_dia(company, data, designation, turno_removido, titular),
	}


@frappe.whitelist()
def desfazer_ajuste(
	employee: str,
	data: str,
	company: str | None = None,
	designation=None,
	turno_removido=None,
	titular: str | None = None,
) -> dict:
	"""Volta o colega ao rascunho/publicado anterior no dia (apaga o rascunho) e recalcula o painel."""
	ce.descartar_rascunho(employee, json.dumps([str(getdate(data))]))
	company = company or frappe.db.get_value("Employee", employee, "company")
	return painel_cobertura_dia(company, data, designation, turno_removido, titular)
