"""Aprovações pendentes num lugar só (pedido do administrador, 02/12/2026): a aba "Aguardando aprovação" e o balão do
cartão "Aprovações pendentes" do quadro de tarefas mostram o que foi pedido e deixam aprovar, recusar (com motivo)
ou pedir mais detalhes.

- Pedido que veio da resposta do WhatsApp é decidido pela resposta inteira (`dia_seguinte.aprovar_resposta`), para a
  resposta não ficar pendurada.
- Tirar batida do relógio continua pedindo a confirmação dupla: sem ela, a aprovação devolve `precisa_confirmar`.
"""

import frappe
from frappe import _
from frappe.utils import cint, getdate, now_datetime

from hrms_secullum_brasil.apuracao import dia_seguinte as ds
from hrms_secullum_brasil.apuracao.permissoes import employees_visiveis

TRATAMENTO = "Tratamento de Ponto"


def _respostas_abertas(company: str | None) -> list:
	filtros = {"situacao": "Aguardando aprovação"}
	if company:
		filtros["company"] = company
	visiveis = employees_visiveis()
	if visiveis is not None:
		filtros["employee"] = ["in", visiveis or [""]]
	return frappe.get_all(ds.RESPOSTA, filters=filtros, pluck="name", order_by="creation asc")


def _resposta_do_tratamento(nome: str) -> str | None:
	linhas = frappe.get_all(
		"Resposta WhatsApp Ponto Dia",
		filters={"parenttype": ds.RESPOSTA, "tratamentos": ["like", f"%{nome}%"]},
		pluck="parent",
	)
	for pai in linhas:
		if frappe.db.get_value(ds.RESPOSTA, pai, "situacao") == "Aguardando aprovação":
			return pai
	return None


def _apaga_relogio(tratamento) -> list[str]:
	from hrms_secullum_brasil.apuracao.batida_relogio import do_relogio, rotulos

	if tratamento.tipo != "Desconsiderar marcacao" or not tratamento.marcacao:
		return []
	return rotulos(do_relogio([tratamento.marcacao]))


@frappe.whitelist()
def pendentes(company: str | None = None) -> dict:
	"""As respostas do WhatsApp e os tratamentos avulsos (lançados pelo gestor) aguardando decisão."""
	frappe.only_for(ds.PAPEIS)
	respostas = [ds._resposta_dict(frappe.get_doc(ds.RESPOSTA, n)) for n in _respostas_abertas(company)]
	da_resposta = {t for r in respostas for d in r["dias"] for t in d["tratamentos"]}
	filtros = {"docstatus": 0}
	if company:
		filtros["company"] = company
	visiveis = employees_visiveis()
	if visiveis is not None:
		filtros["employee"] = ["in", visiveis or [""]]
	tratamentos = []
	for row in frappe.get_all(
		TRATAMENTO,
		filters=filtros,
		fields=["name", "employee", "employee_name", "data", "tipo", "data_hora", "motivo", "anexo", "owner"],
		order_by="creation asc",
	):
		if row.name in da_resposta or _resposta_do_tratamento(row.name):
			continue
		doc = frappe.get_doc(TRATAMENTO, row.name)
		tratamentos.append(
			{
				"name": row.name,
				"employee_name": row.employee_name,
				"data": str(row.data),
				"tipo": row.tipo,
				"hora": row.data_hora.strftime("%H:%M") if row.data_hora else None,
				"motivo": row.motivo,
				"anexo": row.anexo,
				"pedido_por": frappe.utils.get_fullname(row.owner),
				"apaga_relogio": _apaga_relogio(doc),
				"pode_aprovar": bool(frappe.has_permission(TRATAMENTO, "submit", doc)),
			}
		)
	return {"respostas": respostas, "tratamentos": tratamentos}


@frappe.whitelist()
def aprovar_tratamento(nome: str, confirmar_relogio=0) -> dict:
	"""Aprova um tratamento avulso; o que é de uma resposta do WhatsApp aprova a resposta inteira."""
	frappe.only_for(ds.PAPEIS)
	resposta = _resposta_do_tratamento(nome)
	doc = frappe.get_doc(TRATAMENTO, nome)
	apaga = (
		_apaga_relogio(doc)
		if resposta is None
		else ds._resposta_dict(frappe.get_doc(ds.RESPOSTA, resposta))["apaga_relogio"]
	)
	if apaga and not cint(confirmar_relogio):
		return {"precisa_confirmar": apaga}
	if resposta:
		r = ds.aprovar_resposta(resposta, 1, confirmar_relogio=confirmar_relogio)
		return {"situacao": r["situacao"], "falta_validar": r.get("falta_validar")}
	if doc.docstatus != 0:
		frappe.throw(_("Este tratamento já foi decidido."))
	if not frappe.has_permission(TRATAMENTO, "submit", doc):
		frappe.throw(_("Só o RH Ponto aprova este tratamento."), frappe.PermissionError)
	if cint(confirmar_relogio):
		doc.confirmou_apagar_relogio = 1
	doc.submit()
	return {"situacao": "Aprovado"}


@frappe.whitelist()
def aprovar_resposta(nome: str, confirmar_relogio=0) -> dict:
	frappe.only_for(ds.PAPEIS)
	apaga = ds._resposta_dict(frappe.get_doc(ds.RESPOSTA, nome))["apaga_relogio"]
	if apaga and not cint(confirmar_relogio):
		return {"precisa_confirmar": apaga}
	r = ds.aprovar_resposta(nome, 1, confirmar_relogio=confirmar_relogio)
	return {"situacao": r["situacao"], "falta_validar": r.get("falta_validar")}


@frappe.whitelist()
def recusar(tipo: str, nome: str, motivo: str) -> dict:
	"""Recusa com motivo obrigatório. A resposta avisa o colaborador; o tratamento avulso avisa quem pediu."""
	frappe.only_for(ds.PAPEIS)
	motivo = (motivo or "").strip()
	if not motivo:
		frappe.throw(_("Informe o motivo da recusa."))
	if tipo == "tratamento":
		resposta = _resposta_do_tratamento(nome)
		if resposta:
			tipo, nome = "resposta", resposta
	if tipo == "resposta":
		return {"situacao": ds.aprovar_resposta(nome, 0, motivo)["situacao"]}
	doc = frappe.get_doc(TRATAMENTO, nome)
	doc.check_permission("delete")
	dono, rotulo = doc.owner, f"{doc.tipo} de {doc.employee_name} em {frappe.utils.formatdate(doc.data)}"
	frappe.delete_doc(TRATAMENTO, nome)
	_avisar_usuario(dono, _("Recusado: {0}. Motivo: {1}").format(rotulo, motivo), None, None)
	return {"situacao": "Recusado"}


@frappe.whitelist()
def pedir_detalhes(tipo: str, nome: str, pergunta: str) -> dict:
	"""Pede mais detalhes sem decidir: à resposta, o colaborador recebe a pergunta pelo WhatsApp; ao tratamento
	avulso, quem pediu recebe no sininho. Fica registrado como comentário no documento."""
	frappe.only_for(ds.PAPEIS)
	pergunta = (pergunta or "").strip()
	if not pergunta:
		frappe.throw(_("Escreva o que precisa saber."))
	quem = frappe.utils.get_fullname(frappe.session.user)
	if tipo == "tratamento" and _resposta_do_tratamento(nome):
		tipo, nome = "resposta", _resposta_do_tratamento(nome)
	if tipo == "resposta":
		doc = frappe.get_doc(ds.RESPOSTA, nome)
		doc.add_comment("Comment", _("{0} pediu mais detalhes: {1}").format(quem, pergunta))
		celular = frappe.db.get_value("Employee", doc.employee, "cell_number")
		if not celular:
			return {"enviado": False, "motivo": _("Sem celular no cadastro: fale pessoalmente.")}
		dias = ", ".join(frappe.utils.formatdate(getdate(x.data), "dd/MM") for x in doc.dias)
		texto = _("Olá, {0}! Sobre a sua resposta do ponto de {1}: {2}").format(
			ds.com.primeiro_nome(ds._emp(doc.employee).employee_name), dias, pergunta
		)
		situacao = ds.whatsapp.enviar(
			ds.whatsapp.criar(doc.employee, "Colaborador", celular, texto), ignorar_horario=True
		)
		return {"enviado": situacao in ("Enviada", "Enviada (teste)"), "situacao": situacao}
	doc = frappe.get_doc(TRATAMENTO, nome)
	doc.check_permission("read")
	doc.add_comment("Comment", _("{0} pediu mais detalhes: {1}").format(quem, pergunta))
	_avisar_usuario(
		doc.owner,
		_("{0} pediu mais detalhes sobre {1}: {2}").format(quem, doc.name, pergunta),
		TRATAMENTO,
		doc.name,
	)
	return {"enviado": True, "situacao": "Avisado no sininho"}


def _avisar_usuario(usuario: str | None, texto: str, doctype: str | None, nome: str | None) -> None:
	if not usuario or usuario in ("Administrator", "Guest") or usuario == frappe.session.user:
		return
	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"for_user": usuario,
			"type": "Alert",
			"subject": texto[:140],
			"document_type": doctype,
			"document_name": nome,
			"creation": now_datetime(),
		}
	).insert(ignore_permissions=True)
