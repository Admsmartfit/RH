"""Quando enviar ao Secullum (docs/PRD-sincronizacao-secullum.md, SS-3 a SS-8). Cada função monta as operações
(integrations/secullum/sincronizacao.py) e põe na fila (ingestion/sincronizacao.py), que respeita as travas.

- Folgas da Escala do Mês → justificativa "FOLGA" no dia (SS-5).
- Licenças (Leave Application, inclusive a do Atestado Medico) → sempre afastamento, com a justificativa que já existe
  no Secullum (RH, 27/11/2026). O programa não cria justificativas nem lança AT/FT do horista.
- Estrutura da unidade (SS-8, desativada).
"""

import frappe
from frappe import _
from frappe.utils import cint, getdate, today

from hrms_secullum_brasil.apuracao.periodos import periodo_fechado
from hrms_secullum_brasil.ingestion import sincronizacao as fila
from hrms_secullum_brasil.integrations.secullum import sincronizacao as s

CONFIG = "Configuracao Secullum"
FOLGAS = ("Repouso semanal", "Folga compensada")
HORISTAS = ("Horista",)


def _grupos_folga(employee: str, data) -> int:
	"""Grupos do cartão em que a "FOLGA" é lançada: só o 1º (padrão) ou um por período previsto (caso T-F2)."""
	if not cint(frappe.db.get_single_value(CONFIG, "folga_em_todos_os_grupos")):
		return 1
	from hrms_secullum_brasil.ingestion.envio_cartao import horarios_do_programa

	return max(horarios_do_programa(employee, data)[1], 1)


# ------------------------------------------------------------------ folgas da escala (SS-5)


def folga(employee: str, data, *, desfazer: bool = False, caso: str | None = None, grupos: int | None = None):
	data = getdate(data)
	cpf = fila.cpf_de(employee)
	grupos = grupos or _grupos_folga(employee, data)
	if desfazer:
		ops = s.op_retirar_justificativa_dia(
			cpf, data, _("Escala mudou: o dia voltou a ser de trabalho."), grupos
		)
	else:
		ops = s.op_justificativa_dia(cpf, data, "FOLGA", grupos)
	return fila.agendar(
		s.FOLGA_ESCALA,
		ops,
		descricao=_("{0} folga de {1}").format(
			_("Retirar") if desfazer else _("Lançar"), data.strftime("%d/%m/%Y")
		),
		chave=f"{s.FOLGA_ESCALA}|{employee}|{data}",
		employee=employee,
		data=data,
		desfazer=desfazer,
		caso=caso,
		agora=bool(caso),
	)


def on_update_escala(doc, method=None) -> None:
	"""Escala Mensal salva (publicação, troca aprovada, mudança urgente): folgas novas vão; folga desfeita volta."""
	antes = doc.get_doc_before_save()
	anteriores = {getdate(d.data): d.situacao for d in (antes.dias if antes else [])}
	hoje = getdate(today())
	for dia in doc.dias:
		data = getdate(dia.data)
		if data < hoje or periodo_fechado(doc.employee, data):
			continue
		era, agora = anteriores.get(data), dia.situacao
		if agora in FOLGAS and era not in FOLGAS:
			folga(doc.employee, data)
		elif era in FOLGAS and agora not in FOLGAS:
			folga(doc.employee, data, desfazer=True)


# ------------------------------------------------------------------ licenças e afastamentos (SS-3, SS-6)


def _justificativa_da_licenca(doc) -> str | None:
	if doc.get(
		"atestado_medico"
	):  # licença criada pelo Atestado Medico, qualquer que seja o tipo configurado
		return s.LICENCAS["Atestado Médico"]
	return s.LICENCAS.get(doc.leave_type)


def licenca(doc, *, desfazer: bool = False, caso: str | None = None) -> list[str]:
	"""Leave Application aprovada → Cadastro de afastamento no Secullum, de 1 dia ou mais (RH, 27/11/2026): atestado,
	férias e licenças. O afastamento abona o dia inteiro sozinho no Secullum."""
	nome = _justificativa_da_licenca(doc)
	if not nome:  # sem justificativa no Secullum (ex.: licença não remunerada): não vai
		return []
	inicio, fim = getdate(doc.from_date), getdate(doc.to_date)
	cpf = fila.cpf_de(doc.employee)
	op = (
		s.op_retirar_afastamento(cpf, inicio, fim)
		if desfazer
		else s.op_afastamento(cpf, inicio, fim, nome, s.motivo_do_afastamento(doc.leave_type, doc.name))
	)
	nome_envio = fila.agendar(
		s.AFASTAMENTO,
		[op],
		descricao=_("{0} {1}: {2} a {3}").format(
			_("Retirar") if desfazer else _("Afastamento"),
			nome,
			inicio.strftime("%d/%m"),
			fim.strftime("%d/%m/%Y"),
		),
		chave=f"{s.AFASTAMENTO}|{doc.employee}|{inicio}|{fim}",
		employee=doc.employee,
		data=inicio,
		data_fim=fim,
		desfazer=desfazer,
		origem=("Leave Application", doc.name),
		caso=caso,
		agora=bool(caso),
	)
	return [nome_envio] if nome_envio else []


def on_update_licenca(doc, method=None) -> None:
	if doc.docstatus == 1 and doc.status == "Approved":
		licenca(doc)


def on_cancel_licenca(doc, method=None) -> None:
	licenca(doc, desfazer=True)


# ------------------------------------------------------------------ estrutura (SS-8)


def estrutura(company: str, *, caso: str | None = None) -> str | None:
	"""Estrutura da unidade: responsáveis = gestores da unidade com CPF (funcionários); vinculados = ativos.
	Desativada no código (s.DESATIVADOS): nem o caso de teste envia."""
	from hrms_secullum_brasil.configuracao_ponto.gestores import linhas

	if s.ESTRUTURA in s.DESATIVADOS:
		frappe.throw(s.DESATIVADOS[s.ESTRUTURA])
	responsaveis = [
		fila.cpf_de(linha.employee)
		for linha in linhas(company, "ve_ponto", gerais=False)
		if linha.get("employee")
	]
	funcionarios = [
		"".join(c for c in str(cpf or "") if c.isdigit())
		for cpf in frappe.get_all("Employee", filters={"company": company, "status": "Active"}, pluck="cpf")
	]
	descricao = frappe.get_cached_value("Company", company, "abbr") or company
	return fila.agendar(
		s.ESTRUTURA,
		[s.op_estrutura(descricao, [c for c in responsaveis if c], [c for c in funcionarios if c])],
		descricao=_("Estrutura {0}").format(descricao),
		chave=f"{s.ESTRUTURA}|{company}",
		company=company,
		caso=caso,
		agora=bool(caso),
	)


@frappe.whitelist()
def enviar_estruturas() -> str:
	frappe.only_for(fila.PAPEIS)
	nomes = [n for c in frappe.get_all("Company", pluck="name") if (n := estrutura(c))]
	return _("{0} estrutura(s) na fila de envio.").format(len(nomes))
