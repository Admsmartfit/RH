"""Banco de Talentos v2 — leituras comuns (docs/PRD-banco-talentos-v2.md): configuração, o que o cargo pede,
modalidades visíveis e o valor do plantão pela modalidade e pelo cargo. A regra é do `engine/talentos.py`.

Usado pela cobertura (`apuracao/cobertura.py`), pelo funil (`apuracao/banco_talentos.py`) e pela entrevista
(`apuracao/entrevistas.py`); não importa nenhum deles no topo (sem import circular).
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import frappe
from frappe.utils import cint, flt, getdate

from hrms_secullum_brasil.engine import talentos as tl

CONFIG = "Configuracao Banco de Talentos"
MODALIDADE = "Modalidade de Contratacao"
PRESTADOR = "Prestador Eventual"


def cfg():
	return frappe.get_cached_doc(CONFIG)


def nota_minima() -> Decimal:
	valor = cfg().get("nota_minima")
	return Decimal(str(valor)) if valor not in (None, "", 0, 0.0) else tl.NOTA_MINIMA_PADRAO


def linhas(campo: str) -> list[str]:
	return [x.strip() for x in str(cfg().get(campo) or "").splitlines() if x.strip()]


def checklist() -> list[str]:
	return linhas("checklist") or ["Uniforme", "Pontualidade", "Valores combinados", "Emissão de NFS-e"]


def modalidades_aula() -> list[str]:
	return linhas("modalidades_aula")


def _campo_do_cargo(designation: str | None, campo: str) -> bool:
	if not designation or not frappe.get_meta("Designation").has_field(campo):
		return False
	return bool(cint(frappe.get_cached_value("Designation", designation, campo)))


def pede_cref(designation: str | None) -> bool:
	"""Sem cargo (cadastro antigo) vale o de antes: pede CREF."""
	if not designation:
		return True
	return _campo_do_cargo(designation, "talentos_pede_cref")


def pede_ctps(designation: str | None) -> bool:
	return _campo_do_cargo(designation, "talentos_pede_ctps")


def antecedentes(designation: str | None) -> bool:
	return _campo_do_cargo(designation, "talentos_antecedentes")


PAPEIS_RESTRITA = ("System Manager", "RH Ponto", "Financeiro RPA")


def e_administrador(user: str | None = None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or "System Manager" in frappe.get_roles(user)


def ve_restrita(user: str | None = None) -> bool:
	"""A modalidade restrita (Informal) aparece para o administrador, o RH e o financeiro (RH, 27/11/2026)."""
	user = user or frappe.session.user
	return user == "Administrator" or bool(set(PAPEIS_RESTRITA) & set(frappe.get_roles(user)))


def modalidade(nome: str | None):
	return frappe.get_cached_doc(MODALIDADE, nome) if nome and frappe.db.exists(MODALIDADE, nome) else None


def exige_cnpj(pr) -> bool:
	"""Cadastro antigo (sem modalidade) continua pedindo CNPJ, como antes."""
	m = modalidade(pr.get("modalidade"))
	return True if m is None else bool(cint(m.exige_cnpj))


def bloqueada(m, designation: str | None) -> bool:
	bloqueados = [designation] if cint(m.bloqueada_cref) and pede_cref(designation) and designation else []
	return tl.modalidade_bloqueada(designation, bloqueados)


def valor_do_cargo(m, designation: str | None) -> tl.ValorDoCargo | None:
	if m is None or not designation:
		return None
	linha = next((x for x in m.get("valores") or [] if x.designation == designation), None)
	if not linha or not flt(linha.valor):
		return None
	return tl.ValorDoCargo(
		unidade=linha.unidade or tl.HORA_AULA,
		valor=Decimal(str(linha.valor)),
		pct_domingo=Decimal(str(linha.pct_domingo if linha.pct_domingo is not None else 100)),
		pct_feriado=Decimal(str(linha.pct_feriado if linha.pct_feriado is not None else 100)),
		pct_noturno=Decimal(str(linha.pct_noturno if linha.pct_noturno is not None else 20)),
	)


def modalidades_para(designation: str | None, user: str | None = None) -> list[dict]:
	"""As modalidades que o usuário pode escolher para o cargo, com o valor pago (restrita: administrador, RH e
	financeiro)."""
	admin = ve_restrita(user)
	saida = []
	for nome in frappe.get_all(MODALIDADE, filters={"ativa": 1}, pluck="name", order_by="name"):
		m = modalidade(nome)
		if not tl.modalidade_visivel(bool(cint(m.restrita)), admin):
			continue
		v = valor_do_cargo(m, designation)
		saida.append(
			{
				"nome": m.name,
				"clt": cint(m.clt),
				"exige_cnpj": cint(m.exige_cnpj),
				"restrita": cint(m.restrita),
				"bloqueada": bloqueada(m, designation),
				"unidade": v.unidade if v else None,
				"valor": float(v.valor) if v else None,
				"pct_domingo": float(v.pct_domingo) if v else None,
				"pct_feriado": float(v.pct_feriado) if v else None,
				"pct_noturno": float(v.pct_noturno) if v else None,
			}
		)
	return saida


def feriados_da_empresa(company: str, inicio: date, fim: date) -> set[date]:
	lista = frappe.get_cached_value("Company", company, "holiday_list_ponto") or frappe.get_cached_value(
		"Company", company, "default_holiday_list"
	)
	if not lista:
		return set()
	return {
		getdate(x)
		for x in frappe.get_all(
			"Holiday",
			filters={"parent": lista, "weekly_off": 0, "holiday_date": ["between", [inicio, fim]]},
			pluck="holiday_date",
		)
	}


def intervalos(dia: date, periodos: list[tuple[int, int]]) -> list[tuple[datetime, datetime]]:
	"""Períodos da vaga (minutos do dia) → datas e horas (o que passa da meia-noite vai para o dia seguinte)."""
	base = datetime.combine(getdate(dia), datetime.min.time())
	saida = []
	for ini, fim in periodos:
		a = base + timedelta(minutes=ini)
		b = base + timedelta(minutes=fim if fim > ini else fim + 1440)
		saida.append((a, b))
	return saida


def valor_previsto(pr, company: str, dia: date, periodos: list[tuple[int, int]]) -> dict | None:
	"""Valor do plantão pela modalidade e pelo cargo do talento. None = sem valor cadastrado (vale o valor-hora da
	unidade, como antes). Hora-aula fora de horas cheias levanta ValueError (a vaga não serve para ele)."""
	m = modalidade(pr.get("modalidade"))
	cargo = valor_do_cargo(m, pr.get("designation"))
	if cargo is None:
		return None
	partes = intervalos(dia, periodos)
	if cargo.unidade == tl.DIARIA:
		total = tl.valor_do_plantao(cargo, partes[0][0], partes[-1][1])
		quantidade = Decimal(1)
	else:
		feriados = feriados_da_empresa(company, getdate(dia), getdate(dia) + timedelta(days=1))
		total = sum((tl.valor_do_plantao(cargo, a, b, feriados) for a, b in partes), Decimal(0))
		quantidade = sum((tl.quantidade(cargo, a, b) for a, b in partes), Decimal(0))
	return {
		"modalidade": m.name,
		"unidade": cargo.unidade,
		"valor_base": cargo.valor,
		"quantidade": quantidade,
		"valor": total,
	}


# ------------------------------------------------------------------ várias unidades (v3, seção 5)

UNIDADE = "Unidade do Talento"


def unidades_do_prestador(pr) -> list[str]:
	"""A unidade de origem e as outras que o gerente marcou (sem repetir)."""
	extras = [x.company for x in (pr.get("unidades") or []) if x.company]
	return list(dict.fromkeys([pr.company, *extras]))


def prestadores_nas_empresas(empresas: list[str]) -> list[str]:
	"""Talentos que atendem alguma das empresas: pela origem ou pela tabela "Também atende as unidades"."""
	empresas = list(empresas or [])
	if not empresas:
		return []
	origem = frappe.get_all("Prestador Eventual", filters={"company": ["in", empresas]}, pluck="name")
	extras = frappe.get_all(
		UNIDADE,
		filters={"parenttype": "Prestador Eventual", "company": ["in", empresas]},
		pluck="parent",
		distinct=True,
	)
	return list(dict.fromkeys([*origem, *extras]))
