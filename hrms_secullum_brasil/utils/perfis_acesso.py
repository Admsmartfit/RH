"""Tela Acessos (RH, 16/12/2026): um perfil por pessoa — RH, Gerente de unidade, Gerente geral ou Sócio.

A regra (que papéis cada perfil tem) é pura, em `engine/perfis_acesso.py`. Aqui: quem pode mexer (RH e administrador),
os papéis do usuário e as linhas dele na tabela de gestores da Configuracao Apuracao (`configuracao_ponto/gestores.py`
continua sendo quem diz quem é gestor de quê).
"""

import json

import frappe
from frappe import _
from frappe.utils import cint

from hrms_secullum_brasil.configuracao_ponto.gestores import CONFIG, e_geral, usuario_da_linha
from hrms_secullum_brasil.engine import perfis_acesso as pa

QUEM_ALTERA = ("System Manager", "RH Ponto")
MARCAS = ("ve_ponto", "recebe_avisos", "recebe_email", "recebe_whatsapp")


def _exigir():
	frappe.only_for(QUEM_ALTERA)


def _linhas_do_usuario(config, user: str) -> list:
	return [x for x in config.get("termo_destinatarios") or [] if usuario_da_linha(x) == user]


def _unidades_e_geral(config, user: str) -> tuple[list[str], bool]:
	minhas = [x for x in _linhas_do_usuario(config, user) if cint(x.ve_ponto)]
	return sorted({x.company for x in minhas if x.company and not e_geral(x)}), any(
		e_geral(x) for x in minhas
	)


def _pessoa(user, config) -> dict:
	papeis = set(frappe.get_roles(user.name))
	unidades, geral = _unidades_e_geral(config, user.name)
	return {
		"user": user.name,
		"nome": user.full_name or user.name,
		"perfil": pa.perfil_atual(papeis, geral, unidades),
		"unidades": unidades,
		"administrador": "System Manager" in papeis,
		"ativo": bool(user.enabled),
	}


@frappe.whitelist()
def listar() -> dict:
	"""As pessoas com algum perfil (ou administrador) e as opções da tela."""
	_exigir()
	config = frappe.get_cached_doc(CONFIG)
	com_papel = set(
		frappe.get_all(
			"Has Role",
			filters={"parenttype": "User", "role": ["in", [*pa.GERIDOS, "System Manager"]]},
			pluck="parent",
		)
	)
	com_papel |= {u for u in (usuario_da_linha(x) for x in config.get("termo_destinatarios") or []) if u}
	com_papel -= {"Administrator", "Guest"}
	usuarios = frappe.get_all(
		"User",
		filters={"name": ["in", list(com_papel) or [""]]},
		fields=["name", "full_name", "enabled"],
		order_by="full_name asc",
	)
	return {
		"pessoas": [_pessoa(u, config) for u in usuarios],
		"perfis": [{"perfil": p, "descricao": pa.DESCRICOES[p]} for p in pa.PERFIS],
		"empresas": frappe.get_all("Company", pluck="name", order_by="name asc"),
		"eu": frappe.session.user,
	}


@frappe.whitelist()
def buscar(texto: str = "") -> list[dict]:
	"""Usuários para dar um perfil (pelo nome ou e-mail)."""
	_exigir()
	texto = (texto or "").strip()
	if len(texto) < 2:
		return []
	return frappe.get_all(
		"User",
		filters={"enabled": 1, "name": ["not in", ["Administrator", "Guest"]]},
		or_filters={"full_name": ["like", f"%{texto}%"], "name": ["like", f"%{texto}%"]},
		fields=["name as user", "full_name as nome"],
		limit=15,
		order_by="full_name asc",
	)


def _ajustar_gestores(config, user: str, mudanca: pa.Mudanca) -> None:
	"""Gerente: marca o "Gestor da unidade" das unidades dele (e-mail/WhatsApp do termo que o RH marcou ficam). Quem
	deixa de ser gerente (RH, Sócio, sem acesso) sai da tabela de gestores."""
	minhas = _linhas_do_usuario(config, user)
	if not mudanca.geral and not mudanca.unidades:
		for linha in minhas:
			config.remove(linha)
		return
	queridas = set(mudanca.unidades)
	tem_geral = False
	for linha in minhas:
		if mudanca.geral and e_geral(linha):
			linha.ve_ponto, tem_geral = 1, True
		elif not e_geral(linha) and linha.company in queridas:
			linha.ve_ponto = 1
			queridas.discard(linha.company)
		else:
			linha.ve_ponto = linha.recebe_avisos = 0  # avisos do gestor são só de quem é gestor ali
	novas = [{"todas_unidades": 1}] if mudanca.geral and not tem_geral else []
	novas += [{"company": c} for c in sorted(queridas)]
	employee = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "name")
	for nova in novas:
		quem = (
			{"tipo": "Colaborador", "employee": employee} if employee else {"tipo": "Usuário", "user": user}
		)
		config.append("termo_destinatarios", {**nova, **quem, "ve_ponto": 1, "recebe_avisos": 1})
	# linha que ficou sem nenhuma marcação não serve para nada
	for linha in list(config.get("termo_destinatarios")):
		if linha in minhas and not any(cint(linha.get(m)) for m in MARCAS):
			config.remove(linha)


@frappe.whitelist()
def definir(user: str, perfil: str = "", unidades=None) -> dict:
	"""Dá o perfil (ou tira o acesso, com perfil vazio): papéis do usuário e tabela de gestores."""
	_exigir()
	unidades = json.loads(unidades) if isinstance(unidades, str) else list(unidades or [])
	problemas = pa.erros(perfil, unidades)
	if problemas:
		frappe.throw("<br>".join(problemas))
	if user in ("Administrator", "Guest") or not frappe.db.exists("User", user):
		frappe.throw(_("Usuário inválido."))
	if user == frappe.session.user and "System Manager" not in frappe.get_roles():
		frappe.throw(_("Peça a outra pessoa do RH ou ao administrador para mudar o seu próprio perfil."))
	doc = frappe.get_doc("User", user)
	mudanca = pa.mudanca(perfil, {r.role for r in doc.roles}, unidades)
	if mudanca.tirar:
		doc.remove_roles(*mudanca.tirar)
	if mudanca.dar:
		doc.add_roles(*mudanca.dar)
	config = frappe.get_doc(CONFIG)
	_ajustar_gestores(config, user, mudanca)
	config.flags.ignore_permissions = True
	config.save()
	frappe.clear_cache(user=user)
	return _pessoa(frappe.get_doc("User", user), frappe.get_doc(CONFIG))
