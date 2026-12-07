"""Horário de funcionamento da escola (pedido do administrador, 07/12/2026): de segunda a sexta 07:00-19:00, fechada
no sábado, domingo e feriado. Só preenche empresa com "ESCOLA" no nome e com os campos ainda vazios; as academias
seguem o padrão (vazio). O RH altera depois na própria empresa (seção "Horário de funcionamento").

Cria só os campos novos (não chama `sync_fixtures`: a migração sincroniza as fixtures depois, e rodar duas vezes
deixa o Role Profile travado na fila — DocumentLockedError)."""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

ESCOLA = {
	"funcionamento_semana": "07:00-19:00",
	"funcionamento_sabado": "Fechado",
	"funcionamento_domingo": "Fechado",
	"funcionamento_feriado": "Fechado",
}
CHAVES = ("fieldname", "fieldtype", "insert_after", "label", "description", "collapsible")


def execute():
	caminho = frappe.get_app_path("hrms_secullum_brasil", "fixtures", "custom_field.json")
	with open(caminho, encoding="utf-8") as f:
		campos = [
			{k: c[k] for k in CHAVES if k in c}
			for c in json.load(f)
			if c.get("dt") == "Company" and c.get("fieldname", "").startswith("funcionamento_")
		]
	create_custom_fields({"Company": campos}, update=True)
	for nome in frappe.get_all("Company", filters={"company_name": ["like", "%ESCOLA%"]}, pluck="name"):
		atuais = frappe.db.get_value("Company", nome, list(ESCOLA), as_dict=True) or {}
		if any(atuais.values()):
			continue
		frappe.db.set_value("Company", nome, ESCOLA, update_modified=False)
