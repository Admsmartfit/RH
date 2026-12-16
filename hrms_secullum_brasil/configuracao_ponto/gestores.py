"""Gestores da unidade (pedido do RH, 30/10/2026).

Um único cadastro por empresa (Configuração Apuração → tabela "Gestores e responsáveis da unidade", DocType
Destinatario do Termo): cada linha é um colaborador ou um usuário que não é funcionário (gerente terceirizado,
contabilidade). As marcações dizem o que a pessoa faz:

- `ve_ponto`: é gestor da unidade — vê e trata o ponto de todos da empresa (inclusive quem entrar depois) e é o
  responsável das pendências e dos alertas do banco de horas;
- `recebe_avisos`: recebe os avisos de WhatsApp dirigidos ao gestor (regras de WhatsApp, monitoramento de horistas);
- `recebe_email` / `recebe_whatsapp`: termo de ocorrências (apuracao/termo_ocorrencias.py).

Empresa sem ninguém marcado: vale o Reporta a do colaborador, como antes.

Linha com **Todas as unidades** marcado = **gerente geral** (RH, 16/12/2026): vale para todas as unidades, inclusive as criadas
depois, e se soma ao gestor local (ou ao Reporta a); não conta como "a unidade tem gestor".
"""

import frappe
from frappe.utils import cint

CONFIG = "Configuracao Apuracao"
PAPEL = "Gestor Ponto"
PRIVILEGIADOS = {"System Manager", "RH Ponto", PAPEL}


def e_geral(linha) -> bool:
	"""Gerente geral: Todas as unidades marcado."""
	return bool(cint(linha.get("todas_unidades")))


def linhas(company: str | None = None, marcacao: str | None = None, gerais: bool = True) -> list:
	"""Linhas da empresa (com `gerais`, também as do gerente geral)."""
	saida = []
	for linha in frappe.get_cached_doc(CONFIG).get("termo_destinatarios") or []:
		if company and (not gerais if e_geral(linha) else linha.company != company):
			continue
		if marcacao and not cint(linha.get(marcacao)):
			continue
		saida.append(linha)
	return saida


def usuario_da_linha(linha) -> str | None:
	"""Colaborador: o usuário do cadastro dele (lido na hora, pode ter sido ligado depois)."""
	if linha.get("tipo") == "Usuário":
		return linha.get("user")
	return frappe.db.get_value("Employee", linha.employee, "user_id") if linha.get("employee") else None


def empresas_do_gestor(user: str) -> list[str]:
	"""Empresas em que o usuário é gestor da unidade (pelo usuário ou pelo cadastro de colaborador dele)."""
	proprios = set(frappe.get_all("Employee", filters={"user_id": user}, pluck="name"))
	minhas = [
		linha
		for linha in linhas(marcacao="ve_ponto")
		if (linha.get("tipo") == "Usuário" and linha.get("user") == user)
		or (linha.get("tipo") != "Usuário" and linha.get("employee") in proprios)
	]
	if any(e_geral(x) for x in minhas):
		return frappe.get_all("Company", pluck="name", order_by="name")
	return sorted({x.company for x in minhas if x.company})


def gerais(marcacao: str) -> list:
	"""Linhas do gerente geral (Empresa em branco) com a marcação."""
	return [x for x in linhas(marcacao=marcacao) if e_geral(x)]


def _reporta_a(employee: str) -> str | None:
	return frappe.db.get_value("Employee", employee, "reports_to")


def usuarios_gestores(employee: str) -> list[str]:
	"""Usuários gestores do colaborador: os da unidade; sem nenhum, o usuário do Reporta a."""
	company = frappe.db.get_value("Employee", employee, "company")
	usuarios = [u for u in (usuario_da_linha(x) for x in linhas(company, "ve_ponto", gerais=False)) if u]
	if not usuarios:
		gestor = _reporta_a(employee)
		usuario = frappe.db.get_value("Employee", gestor, "user_id") if gestor else None
		usuarios = [usuario] if usuario else []
	usuarios += [u for u in (usuario_da_linha(x) for x in gerais("ve_ponto")) if u]
	return list(dict.fromkeys(usuarios))


def contatos_de_aviso(emp) -> list[dict]:
	"""Quem recebe os avisos de WhatsApp do gestor: os marcados na unidade; sem nenhum, o Reporta a.
	Cada contato: nome, primeiro_nome, celular e `chave` (distingue os gestores na mesma mensagem)."""
	from hrms_secullum_brasil.apuracao.termo_ocorrencias import contato_do_destinatario, gestor_de

	def contato(linha):
		return {
			**contato_do_destinatario(linha),
			"chave": f"Gestor {linha.get('user') or linha.get('employee')}",
		}

	saida = [contato(x) for x in linhas(emp.company, "recebe_avisos", gerais=False)]
	if not saida:
		gestor = gestor_de(frappe._dict(reports_to=emp.get("reports_to") or _reporta_a(emp.name)))
		saida = [{**gestor, "chave": "Gestor"}] if gestor else []
	return saida + [contato(x) for x in gerais("recebe_avisos")]


def tem_gestor_na_unidade(company: str) -> bool:
	return bool(linhas(company, "ve_ponto", gerais=False) or linhas(company, "recebe_avisos", gerais=False))


def garantir_papel(linhas_da_config) -> list[str]:
	"""Dá o papel Gestor Ponto a quem foi marcado como gestor da unidade e ainda não tem acesso ao ponto.
	Devolve os usuários que ganharam o papel."""
	ganharam = []
	for linha in linhas_da_config:
		if not cint(linha.get("ve_ponto")):
			continue
		usuario = usuario_da_linha(linha)
		if not usuario or usuario in ("Administrator", "Guest") or not frappe.db.exists("User", usuario):
			continue
		if PRIVILEGIADOS & set(frappe.get_roles(usuario)):
			continue
		frappe.get_doc("User", usuario).add_roles(PAPEL)
		ganharam.append(usuario)
	return ganharam
