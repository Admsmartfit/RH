"""Dados que preenchem os modelos do prontuário (docs/PRD-documentos-prontuario.md): empresa, unidade, colaborador,
jornada, contrato, documento e as variáveis manuais. Formatação e regras puras em `engine/documento_prontuario.py`;
o texto é montado com o Jinja em modo protegido (`SandboxedEnvironment`, sem acesso a atributos internos)."""

from datetime import date
from decimal import Decimal

import frappe
from frappe.utils import cint, flt, getdate, today
from jinja2 import ChainableUndefined
from jinja2.sandbox import SandboxedEnvironment

from hrms_secullum_brasil.engine import documento_prontuario as dp

CARGA_PADRAO = 44
ESCALA_PADRAO = "5x2"


def ambiente() -> SandboxedEnvironment:
	env = SandboxedEnvironment(autoescape=True, undefined=ChainableUndefined)
	filtros = {
		"moeda_br": dp.moeda_br,
		"data_br": dp.data_br,
		"extenso": dp.extenso,
		"data_extenso": dp.data_extenso,
	}
	# no PDF de teste o "[FALTA: ...]" passa pelos filtros sem quebrar
	env.filters.update(
		{n: (lambda v, f=f: v if isinstance(v, dp.Falta) else f(v)) for n, f in filtros.items()}
	)
	return env


def renderizar(conteudo_html: str, contexto: dict) -> str:
	# modelo gravado antes da tradução dos campos do Word ({{nome_funcionario}}) é traduzido na hora
	return dp.limpar_vazios(
		ambiente().from_string(dp.traduzir_atalhos(conteudo_html or "")).render(**contexto)
	)


def _endereco_da_empresa(company: str) -> str:
	nome = frappe.db.get_value(
		"Dynamic Link",
		{"link_doctype": "Company", "link_name": company, "parenttype": "Address"},
		"parent",
	)
	if not nome:
		return ""
	a = frappe.db.get_value(
		"Address", nome, ["address_line1", "address_line2", "city", "state", "pincode"], as_dict=True
	)
	if not a:
		return ""
	cidade = "/".join(x for x in (a.city, a.state) if x)
	partes = [a.address_line1, a.address_line2, cidade, f"CEP {a.pincode}" if a.pincode else None]
	return ", ".join(x.strip() for x in partes if x and x.strip())


def _uma_linha(texto: str | None) -> str:
	return ", ".join(p.strip(" ,") for p in (texto or "").splitlines() if p.strip(" ,"))


def empresa_e_unidade(company: str) -> tuple[dict, dict]:
	c = frappe.get_cached_doc("Company", company)
	sede = _uma_linha(c.get("endereco_sede")) or _endereco_da_empresa(company)
	cidade_uf = (c.get("cidade_uf") or "").strip() or "/".join(
		x for x in (c.get("municipio"), c.get("uf")) if x
	)
	empresa = {
		"razao_social": (c.get("razao_social") or "").strip() or c.company_name,
		"cnpj": dp.formatar_cnpj(c.tax_id),
		"endereco_sede": sede,
		"representante_nome": (c.get("representante_nome") or "").strip(),
		"representante_cargo": (c.get("representante_cargo") or "").strip() or "sócio administrador",
		"representante_cpf": dp.formatar_cpf(c.get("representante_cpf")),
	}
	unidade = {
		"nome": c.company_name,
		"endereco_completo": _uma_linha(c.get("endereco_unidade")) or sede,
		"cidade_uf": cidade_uf,
		"regiao_mobilidade": (c.get("regiao_mobilidade") or "").strip()
		or "região metropolitana/Grande Vitória",
	}
	return empresa, unidade


def premio_de_referencia(company: str, cargo: str | None, data) -> Decimal | None:
	"""Maior valor das Regras de Premiação vigentes da empresa que valem para o cargo (sem cargo = todos)."""
	valores = []
	for r in frappe.get_all(
		"Regra de Premiacao",
		filters={"company": company, "vigencia_inicio": ["<=", data]},
		fields=["name", "valor", "vigencia_fim"],
	):
		if r.vigencia_fim and getdate(r.vigencia_fim) < getdate(data):
			continue
		cargos = frappe.get_all(
			"Regra CCT Cargo",
			filters={"parent": r.name, "parenttype": "Regra de Premiacao"},
			pluck="designation",
		)
		if not cargos or cargo in cargos:
			valores.append(Decimal(str(flt(r.valor))))
	return max(valores) if valores else None


def beneficio_do_cargo(company: str, cargo: str | None, data) -> dict:
	"""Valor por dia e forma de entrega da Regra de Benefício vigente da empresa para o cargo (sem cargo = todos)."""
	for r in frappe.get_all(
		"Regra de Beneficio",
		filters={"company": company, "vigencia_inicio": ["<=", data]},
		fields=["name", "valor_dia", "forma_entrega", "vigencia_fim"],
		order_by="vigencia_inicio desc",
	):
		if r.vigencia_fim and getdate(r.vigencia_fim) < getdate(data):
			continue
		cargos = frappe.get_all(
			"Regra CCT Cargo",
			filters={"parent": r.name, "parenttype": "Regra de Beneficio"},
			pluck="designation",
		)
		if (not cargos or cargo in cargos) and flt(r.valor_dia):
			return {
				"valor_auxilio_dia": Decimal(str(flt(r.valor_dia))),
				"modalidade_auxilio": (r.forma_entrega or "Cartão").lower(),
			}
	return {}


def contexto(employee: str, parametros: dict | None = None, modelo=None) -> dict:
	"""Todas as variáveis do catálogo para o colaborador. `parametros` (da tela de emissão) vencem o cadastro:
	data_inicio, prazo_experiencia_dias, data_assinatura, data_vigencia_regulamento, salario, carga_horaria_semanal,
	escala_resumo, valor_premio, profissao e `manual` (dict)."""
	from hrms_secullum_brasil.payroll_handoff.fechamento import salario_vigente

	p = parametros or {}
	emp = frappe.get_doc("Employee", employee)
	empresa, unidade = empresa_e_unidade(emp.company)
	inicio = getdate(p.get("data_inicio") or emp.date_of_joining or today())
	assinatura = getdate(p.get("data_assinatura") or today())
	salario = p.get("salario")
	salario = Decimal(str(salario)) if salario not in (None, "") else salario_vigente(employee, inicio)
	if not salario and emp.designation:
		# sem Atribuição de salário: o valor fixo do cargo (tela do cargo), só para mensalista
		tipo, valor = frappe.db.get_value(
			"Designation", emp.designation, ["tipo_remuneracao", "valor_cargo"]
		) or (None, None)
		if tipo == "Mensalista" and flt(valor):
			salario = Decimal(str(flt(valor)))
	carga = cint(p.get("carga_horaria_semanal") or CARGA_PADRAO)
	prazo = cint(p.get("prazo_experiencia_dias") or 0)
	fim = dp.fim_experiencia(inicio, prazo) if prazo else None
	premio = p.get("valor_premio")
	premio = (
		Decimal(str(premio))
		if premio not in (None, "")
		else premio_de_referencia(emp.company, emp.designation, assinatura)
	)
	cargo = emp.designation or ""
	manual = {}
	if modelo is not None:
		manual = {v.chave: v.valor_padrao for v in modelo.variaveis_manuais if v.valor_padrao}
	manual.update(beneficio_do_cargo(emp.company, emp.designation, assinatura))
	manual.update({k: v for k, v in (p.get("manual") or {}).items() if v not in (None, "")})
	return {
		"empresa": empresa,
		"unidade": unidade,
		"colaborador": {
			"nome_completo": (emp.employee_name or "").strip(),
			"nacionalidade": dp.nacionalidade(emp.get("nacionalidade"), emp.gender),
			"estado_civil": dp.estado_civil(emp.marital_status, emp.gender),
			"profissao": (p.get("profissao") or cargo).strip().lower(),
			"cpf": dp.formatar_cpf(emp.get("cpf")),
			"rg": " ".join(x for x in (emp.get("rg"), emp.get("rg_orgao")) if x),
			"pis": emp.get("pis") or "",
			"endereco_completo": _uma_linha(emp.current_address),
			"cargo": cargo,
			"salario_base": salario,
			"salario_extenso": dp.valor_extenso(salario) if salario else "",
			"data_admissao": emp.date_of_joining,
		},
		"jornada": {
			"carga_horaria_semanal": carga,
			"carga_horaria_semanal_extenso": dp.numero_extenso(carga) if carga else "",
			"escala_resumo": (p.get("escala_resumo") or ESCALA_PADRAO).strip(),
		},
		"contrato": {
			"data_inicio": inicio,
			"prazo_experiencia_dias": prazo or None,
			"prazo_experiencia_extenso": dp.numero_extenso(prazo) if prazo else "",
			"data_fim_experiencia": fim,
		},
		"documento": {
			"local_assinatura": unidade["cidade_uf"],
			"data_assinatura_curta": dp.data_br(assinatura),
			"data_assinatura_extenso": dp.data_extenso(assinatura),
			**dp.partes_da_data(assinatura),
			"data_vigencia_regulamento": getdate(p.get("data_vigencia_regulamento") or assinatura),
			"valor_referencia_premio": premio,
			"valor_referencia_premio_extenso": dp.valor_extenso(premio) if premio else "",
		},
		"manual": manual,
	}


def para_json(valor):
	"""Snapshot gravado no documento: datas e Decimal viram texto."""
	if isinstance(valor, dict):
		return {k: para_json(v) for k, v in valor.items()}
	if isinstance(valor, date):
		return valor.isoformat()
	if isinstance(valor, Decimal):
		return str(valor)
	return valor
