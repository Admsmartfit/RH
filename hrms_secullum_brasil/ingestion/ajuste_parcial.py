"""Ajuste parcial no Secullum (RH, 27/11/2026): abono de horas do dia (declaração de comparecimento ao médico) e o
+00:15 da pausa paga. A API do Secullum não tem a rota do Ajuste parcial: o programa abre uma Tarefa Secullum com o
passo a passo, que bloqueia o fechamento até o RH lançar, e confere relendo a coluna Ajuste do cartão (GET Batidas).

O texto que o RH copia para o Secullum é sempre neutro (engine/texto_externo.py). Passo a passo puro em
integrations/secullum/sincronizacao.py (`ajuste_parcial`, `ajuste_conferido`).
"""

import frappe
from frappe import _
from frappe.utils import cint, getdate

from hrms_secullum_brasil.engine.texto_externo import MOTIVO_NEUTRO, motivo_para_o_secullum
from hrms_secullum_brasil.ingestion.secullum import get_client, id_banco_da_empresa, integracao_ativa
from hrms_secullum_brasil.integrations.secullum import sincronizacao as s

TAREFA = "Tarefa Secullum"
TIPO = "ajuste_parcial"
ABERTAS = ("Pendente", "Feita (RH)", "Divergente")
MOTIVO_INTERVALO = MOTIVO_NEUTRO
MOTIVO_COMPARECIMENTO = "Declaração de comparecimento"


def _codigo(chave: str, retirar: bool) -> str:
	return f"AJP-{'R-' if retirar else ''}{chave}"[:140]


def abrir(employee: str, data, minutos: int, motivo: str, *, chave: str, retirar: bool = False) -> str | None:
	"""Tarefa do Ajuste parcial (uma por chave). Sem integração ou sem minutos, nada."""
	minutos = cint(minutos)
	from hrms_secullum_brasil.configuracao_ponto.simulacao import e_simulacao

	if minutos <= 0 or not integracao_ativa() or e_simulacao(employee=employee):
		return None
	codigo = _codigo(chave, retirar)
	if frappe.db.exists(TAREFA, {"codigo": codigo}):
		return frappe.db.get_value(TAREFA, {"codigo": codigo})
	data = getdate(data)
	emp = frappe.db.get_value("Employee", employee, ["employee_name", "company"], as_dict=True) or {}
	passo = s.ajuste_parcial(
		emp.get("employee_name") or employee,
		data,
		minutos,
		motivo_para_o_secullum(motivo) or MOTIVO_COMPARECIMENTO,
		retirar=retirar,
	)
	doc = frappe.get_doc(
		{
			"doctype": TAREFA,
			"titulo": passo.titulo[:140],
			"tipo": TIPO,
			"situacao": "Pendente",
			"codigo": codigo,
			"id_banco": id_banco_da_empresa(emp.get("company")),
			"colaborador": employee,
			"company": emp.get("company"),
			"data": data,
			"minutos": minutos,
			"retirar": int(retirar),
			"verificavel": 1,
			"bloqueia_fechamento": 1,
			"esperado": _("Ajuste de {0} no dia").format(s.hhmm(minutos))
			if not retirar
			else _("Sem o ajuste de {0}").format(s.hhmm(minutos)),
			"passos": "\n".join(f"{i}. {p}" for i, p in enumerate(passo.passos, start=1)),
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc.name


def desfazer(chave: str, employee: str, data, minutos: int) -> None:
	"""O abono saiu do programa: tarefa ainda não feita é dispensada; já feita vira a tarefa de retirar."""
	nome = frappe.db.get_value(TAREFA, {"codigo": _codigo(chave, False)}, ["name", "situacao"], as_dict=True)
	if not nome:
		return
	if nome.situacao == "Pendente":
		frappe.db.set_value(
			TAREFA,
			nome.name,
			{
				"situacao": "Dispensada",
				"observacao": _("O abono foi cancelado no programa antes do lançamento."),
			},
		)
		return
	if nome.situacao != "Dispensada":
		abrir(employee, data, minutos, "", chave=chave, retirar=True)


def conferir(doc) -> tuple[str, str | None]:
	"""(situação, divergência) relendo a coluna Ajuste do dia no cartão do Secullum."""
	cpf = "".join(
		c for c in str(frappe.db.get_value("Employee", doc.colaborador, "cpf") or "") if c.isdigit()
	)
	if not cpf:
		return "Divergente", _("O colaborador não tem CPF: o programa não consegue ler o cartão do Secullum.")
	dia = getdate(doc.data)
	registro = next(
		(
			r
			for r in get_client(doc.id_banco or None).listar_cartao(dia, dia, cpf)
			if "".join(c for c in str(r.get("FuncionarioCpf") or cpf) if c.isdigit()) == cpf
		),
		None,
	)
	if s.ajuste_conferido(registro, cint(doc.minutos), retirar=bool(cint(doc.retirar))):
		return "Verificada", None
	return "Divergente", _("O Ajuste do dia no Secullum está {0} (esperado: {1}).").format(
		(registro or {}).get("Ajuste") or "00:00", doc.esperado
	)


# ------------------------------------------------------------------ Tratamento de Ponto "Abono parcial"


def _chave_do_tratamento(doc) -> str:
	return f"TP|{doc.name}"


def abono_parcial_aprovado(doc) -> None:
	abrir(
		doc.employee,
		doc.data,
		cint(doc.minutos_abonados),
		f"Abono parcial ({doc.name})",  # nunca o texto livre do RH (pode ter dado de saúde)
		chave=_chave_do_tratamento(doc),
	)


def abono_parcial_cancelado(doc) -> None:
	desfazer(_chave_do_tratamento(doc), doc.employee, doc.data, cint(doc.minutos_abonados))
