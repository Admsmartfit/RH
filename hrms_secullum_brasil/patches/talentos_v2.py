"""Banco de Talentos v2 (docs/PRD-banco-talentos-v2.md): as modalidades de contratação do PRD do RH e os cargos de
professor (pedem CREF). Os valores pagos ficam em branco: o RH informa por cargo. Não sobrescreve o que já existe."""

import frappe

MODALIDADES = (
	# nome, CLT, pede CNPJ, restrita, bloqueada para quem pede CREF
	("CLT Horista", 1, 0, 0, 0),
	("CLT Mensalista 5x2", 1, 0, 0, 0),
	("CLT Intermitente", 1, 0, 0, 0),
	("PJ Microempresa (ME)", 0, 1, 0, 0),
	("MEI", 0, 1, 0, 1),
	("Informal", 0, 0, 1, 0),
)
PALAVRAS_PROFESSOR = (
	"INSTRUTOR",
	"EDUCAÇÃO FISICA",
	"EDUCACAO FISICA",
	"EDUCAÇÃO FÍSICA",
	"GINASTICA",
	"PERSONAL",
)


def _criar_campos_do_cargo() -> None:
	"""O migrate sincroniza as fixtures depois dos patches: cria agora só os campos `talentos_*` do cargo (os mesmos
	da fixture, que depois os mantém)."""
	import json
	from pathlib import Path

	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	arquivo = Path(frappe.get_app_path("hrms_secullum_brasil", "fixtures", "custom_field.json"))
	campos = [
		{k: v for k, v in x.items() if k not in ("doctype", "dt", "name", "modified", "module")}
		for x in json.loads(arquivo.read_text(encoding="utf-8"))
		if x.get("dt") == "Designation" and str(x.get("fieldname", "")).startswith("talentos_")
	]
	if campos:
		create_custom_fields({"Designation": campos}, update=True)
		frappe.clear_cache(doctype="Designation")


def execute():
	frappe.reload_doc("apuracao", "doctype", "modalidade_de_contratacao")
	frappe.reload_doc("apuracao", "doctype", "valor_da_modalidade")
	for nome, clt, cnpj, restrita, bloqueada in MODALIDADES:
		if frappe.db.exists("Modalidade de Contratacao", nome):
			continue
		frappe.get_doc(
			{
				"doctype": "Modalidade de Contratacao",
				"nome": nome,
				"clt": clt,
				"exige_cnpj": cnpj,
				"restrita": restrita,
				"bloqueada_cref": bloqueada,
				"ativa": 1,
			}
		).insert(ignore_permissions=True)
	if not frappe.get_meta("Designation").has_field("talentos_pede_cref"):
		_criar_campos_do_cargo()
	if not frappe.get_meta("Designation").has_field("talentos_pede_cref"):
		return
	for cargo in frappe.get_all("Designation", pluck="name"):
		if any(p in cargo.upper() for p in PALAVRAS_PROFESSOR):
			frappe.db.set_value("Designation", cargo, "talentos_pede_cref", 1, update_modified=False)
