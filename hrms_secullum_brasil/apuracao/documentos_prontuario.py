"""Modelos, kits e emissão dos documentos do prontuário (docs/PRD-documentos-prontuario.md; pedido do administrador,
15/12/2026). Só RH Ponto e System Manager: todo endpoint começa por `exigir_permissao_documentos_rh()`.

- O RH envia a minuta em .docx; o programa converte em HTML (`engine/docx_html`), troca os marcadores conhecidos pelas
  variáveis (`engine/documento_prontuario.parametrizar`) e valida. O HTML pode ser editado no painel.
- A emissão (um modelo ou o kit inteiro) monta os dados (`catalogo_variaveis_documento.contexto`), recusa se faltar
  algum dado usado pelo modelo, gera um PDF por documento (privado) com SHA-256 e os dados usados, sob o mesmo lote.
- O documento emitido não muda: só é cancelado, com motivo.
"""

import hashlib
import json
import uuid

import frappe
from frappe import _
from frappe.utils import cint, getdate, now_datetime

from hrms_secullum_brasil.apuracao import catalogo_variaveis_documento as cat
from hrms_secullum_brasil.engine import documento_prontuario as dp
from hrms_secullum_brasil.engine import docx_html

PAPEIS = ("System Manager", "RH Ponto")
MODELO = "Modelo de Documento"
KIT = "Kit de Documentos"
DOCUMENTO = "Documento do Prontuario"
MAX_DOCX = docx_html.MAX_ARQUIVO

ESTILO_PDF = """
<style>
	body { font-family: Arial, Helvetica, sans-serif; font-size: 11pt; line-height: 1.45; color: #000; }
	p { margin: 0 0 6pt 0; }
	p.vazio { margin: 0 0 6pt 0; min-height: 6pt; }
	p.item { padding-left: 1.2em; }
	p.item.nivel-1 { padding-left: 1.2em; }
	p.item.nivel-2 { padding-left: 2.4em; }
	.marcador { display: inline-block; min-width: 2.2em; }
	table.tabela { border-collapse: collapse; width: 100%; }
	table.tabela td { border: 1px solid #999; padding: 4pt; vertical-align: top; }
</style>
"""


def exigir_permissao_documentos_rh() -> None:
	"""Barreira de todos os endpoints: gestor e colaborador recebem 403."""
	frappe.only_for(PAPEIS)


# ------------------------------------------------------------------ modelos


@frappe.whitelist()
def catalogo() -> dict:
	exigir_permissao_documentos_rh()
	return {
		"atalhos": [{"campo": k, "rotulo": r} for k, (_v, r) in dp.ATALHOS.items()],
		"variaveis": [{"variavel": k, "rotulo": r, "onde": o} for k, (r, o) in dp.CATALOGO.items()],
		"filtros": [
			{"filtro": "moeda_br", "exemplo": "{{ colaborador.salario_base | moeda_br }} → 1.650,00"},
			{"filtro": "data_br", "exemplo": "{{ contrato.data_inicio | data_br }} → 15/12/2026"},
			{"filtro": "extenso", "exemplo": "{{ manual.valor | extenso }} → duzentos e cinquenta reais"},
			{"filtro": "upper", "exemplo": "{{ colaborador.nome_completo | upper }} → MAIÚSCULAS"},
		],
		"categorias": [x for x in frappe.get_meta(MODELO).get_field("categoria").options.split("\n") if x],
	}


@frappe.whitelist()
def modelos() -> dict:
	exigir_permissao_documentos_rh()
	lista = frappe.get_all(
		MODELO,
		fields=[
			"name",
			"titulo",
			"codigo",
			"categoria",
			"ativo",
			"status_validacao",
			"relatorio_lint",
			"versao",
			"modified",
		],
		order_by="categoria asc, titulo asc",
	)
	for m in lista:
		m["cargos"] = _cargos_do_modelo(m.name)
	kits = []
	for k in frappe.get_all(KIT, fields=["name", "titulo", "cargo_padrao", "ativo"], order_by="titulo asc"):
		itens = frappe.get_all(
			"Item do Kit de Documentos",
			filters={"parent": k.name, "parenttype": KIT},
			fields=["modelo", "obrigatorio", "ordem"],
			order_by="ordem asc",
		)
		kits.append({**k, "itens": itens})
	cargos = frappe.get_all("Designation", pluck="name", order_by="name asc")
	return {"modelos": lista, "kits": kits, "cargos": cargos}


@frappe.whitelist()
def modelo(nome: str) -> dict:
	exigir_permissao_documentos_rh()
	doc = frappe.get_doc(MODELO, nome)
	return {
		"name": doc.name,
		"titulo": doc.titulo,
		"codigo": doc.codigo,
		"categoria": doc.categoria,
		"ativo": cint(doc.ativo),
		"versao": doc.versao,
		"status_validacao": doc.status_validacao,
		"relatorio_lint": doc.relatorio_lint,
		"conteudo_html": doc.conteudo_html or "",
		"variaveis": json.loads(doc.variaveis_detectadas or "[]"),
		"manuais": [
			{"chave": v.chave, "rotulo": v.rotulo, "tipo_campo": v.tipo_campo, "valor_padrao": v.valor_padrao}
			for v in doc.variaveis_manuais
		],
		"em_uso": bool(frappe.db.exists(DOCUMENTO, {"modelo": doc.name})),
	}


@frappe.whitelist(methods=["POST"])
def salvar_modelo(nome: str, conteudo_html: str | None = None, titulo: str | None = None, ativo=None) -> dict:
	"""Grava a edição do texto (nova versão) e/ou liga/desliga o modelo. A validação roda no `validate`."""
	exigir_permissao_documentos_rh()
	doc = frappe.get_doc(MODELO, nome)
	if conteudo_html is not None:
		doc.conteudo_html = conteudo_html
		_garantir_manuais(doc)
	if titulo:
		doc.titulo = titulo.strip()
	if ativo is not None:
		doc.ativo = cint(ativo)
	doc.save(ignore_permissions=True)
	return modelo(doc.name)


@frappe.whitelist(methods=["POST"])
def validar_texto(conteudo_html: str, manuais=None) -> dict:
	"""Prévia da validação enquanto o RH edita (não grava)."""
	exigir_permissao_documentos_rh()
	chaves = json.loads(manuais) if isinstance(manuais, str) else (manuais or [])
	conteudo_html = dp.traduzir_atalhos(conteudo_html)
	chaves = sorted(set(chaves) | {k for g, k in dp.VARIAVEL.findall(conteudo_html or "") if g == "manual"})
	r = dp.validar(conteudo_html, chaves)
	return {
		"status": r.status,
		"relatorio": r.relatorio,
		"variaveis": r.variaveis,
		"marcadores": r.marcadores,
	}


@frappe.whitelist(methods=["POST"])
def excluir_modelo(nome: str) -> dict:
	"""Modelo já usado em documento emitido só é desativado (o documento continua apontando para ele)."""
	exigir_permissao_documentos_rh()
	if frappe.db.exists(DOCUMENTO, {"modelo": nome}):
		frappe.db.set_value(MODELO, nome, "ativo", 0)
		return {"excluido": False, "desativado": True}
	frappe.delete_doc(MODELO, nome, ignore_permissions=True)
	return {"excluido": True, "desativado": False}


def _garantir_manuais(doc) -> None:
	"""Toda variável {{ manual.x }} do texto vira linha em Variáveis manuais (o RH só completa o rótulo)."""
	existentes = {v.chave for v in doc.variaveis_manuais}
	for g, chave in dp.VARIAVEL.findall(doc.conteudo_html or ""):
		if g == "manual" and chave not in existentes:
			rotulo, tipo = dp.rotulo_manual(chave)
			doc.append("variaveis_manuais", {"chave": chave, "rotulo": rotulo, "tipo_campo": tipo})
			existentes.add(chave)


@frappe.whitelist(methods=["POST"])
def importar_docx(substituir: str | None = None, cargo: str | None = None) -> dict:
	"""Recebe um ou mais .docx (campo `arquivo`). Cada um vira um modelo: o reconhecido pelo título (minutas da
	minuta conhecida) entra com o código "<cargo>_<tipo>"; `cargo` é obrigatório (cada cargo tem os seus contratos);
	`substituir` = nome do modelo cujo texto é trocado por este arquivo. Modelo existente com o mesmo código ganha
	nova versão. O kit do cargo nasce (ou ganha o anexo novo) quando o contrato do cargo existe."""
	exigir_permissao_documentos_rh()
	arquivos = frappe.request.files.getlist("arquivo") if frappe.request and frappe.request.files else []
	if not arquivos:
		frappe.throw(_("Escolha o arquivo .docx."))
	if not substituir and not (cargo and frappe.db.exists("Designation", cargo)):
		frappe.throw(_("Escolha o cargo a que o modelo se aplica."))
	if substituir and len(arquivos) != 1:
		frappe.throw(_("Para substituir um modelo, envie um arquivo só."))
	resultado = []
	for arquivo in arquivos:
		nome_arquivo = arquivo.filename or "modelo.docx"
		if not nome_arquivo.lower().endswith(".docx"):
			frappe.throw(_("{0}: envie o arquivo do Word em .docx.").format(nome_arquivo))
		conteudo = arquivo.stream.read(MAX_DOCX + 1)
		try:
			html_convertido = docx_html.converter(conteudo)
		except docx_html.DocxInvalidoError as exc:
			frappe.throw(f"{nome_arquivo}: {exc}")
		resultado.append(_gravar_importado(nome_arquivo, conteudo, html_convertido, substituir, cargo))
	cargos = {cargo} if cargo else set(_cargos_do_modelo(substituir))
	kits = [k for c in sorted(cargos) for k in garantir_kits_do_cargo(c)]
	return {"modelos": resultado, "kits_criados": kits}


def _gravar_importado(
	nome_arquivo: str, conteudo: bytes, html_convertido: str, substituir: str | None, cargo: str | None = None
) -> dict:
	html_final, manuais = dp.parametrizar(html_convertido)
	titulo = dp.titulo_do_html(html_convertido) or nome_arquivo.rsplit(".", 1)[0]
	reconhecido = dp.reconhecer(titulo)
	if substituir:
		doc = frappe.get_doc(MODELO, substituir)
	else:
		codigo = dp.codigo_do_modelo(cargo, reconhecido[1] if reconhecido else titulo[:50])
		doc = frappe.get_doc(MODELO, codigo) if frappe.db.exists(MODELO, codigo) else frappe.new_doc(MODELO)
		if doc.is_new():
			doc.codigo = codigo
			doc.titulo = titulo
			doc.categoria = reconhecido[0] if reconhecido else "Outros"
			doc.exige_qualificacao_completa = cint(
				doc.categoria in dp.CONTRATOS or "imagem" in titulo.lower()
			)
	doc.conteudo_html = html_final
	if cargo and cargo not in {c.designation for c in doc.cargos_aplicaveis}:
		doc.append("cargos_aplicaveis", {"designation": cargo})
	_garantir_manuais(doc)
	resultado_validacao = dp.validar(html_final, [v.chave for v in doc.variaveis_manuais])
	doc.ativo = 1 if resultado_validacao.status == dp.VALIDO else 0
	doc.save(ignore_permissions=True)
	_anexar_docx(doc, nome_arquivo, conteudo)
	return {
		"name": doc.name,
		"titulo": doc.titulo,
		"status_validacao": doc.status_validacao,
		"ativo": cint(doc.ativo),
		"versao": doc.versao,
		"relatorio": doc.relatorio_lint,
		"manuais": manuais,
	}


def _anexar_docx(doc, nome_arquivo: str, conteudo: bytes) -> None:
	arquivo = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": nome_arquivo,
			"attached_to_doctype": MODELO,
			"attached_to_name": doc.name,
			"attached_to_field": "arquivo_docx",
			"is_private": 1,
			"content": conteudo,
		}
	).insert(ignore_permissions=True)
	doc.db_set("arquivo_docx", arquivo.file_url, update_modified=False)


def _cargos_do_modelo(nome: str | None) -> list[str]:
	if not nome:
		return []
	return frappe.get_all(
		"Modelo de Documento Cargo", filters={"parent": nome, "parenttype": MODELO}, pluck="designation"
	)


def garantir_kits_do_cargo(cargo: str) -> list[str]:
	"""Cria o kit de cada contrato do cargo (experiência, indeterminado) com os anexos do cargo; kit que já existe só
	ganha o modelo do cargo que ainda não tem (o RH tira ou reordena no Desk). Devolve os kits criados/alterados."""
	ligados = frappe.get_all(
		"Modelo de Documento Cargo", filters={"designation": cargo, "parenttype": MODELO}, pluck="parent"
	)
	modelos = frappe.get_all(MODELO, filters={"name": ["in", ligados or [""]]}, fields=["name", "categoria"])
	mexidos = []
	for kit in dp.kits_do_cargo(cargo, [(m.name, m.categoria) for m in modelos]):
		if frappe.db.exists(KIT, kit["codigo"]):
			doc = frappe.get_doc(KIT, kit["codigo"])
			ja = {i.modelo for i in doc.itens}
			novos = [i for i in kit["itens"] if i["modelo"] not in ja]
			if not novos:
				continue
			for i in novos:
				doc.append("itens", {**i, "ordem": len(doc.itens) + 1})
			doc.save(ignore_permissions=True)
		else:
			frappe.get_doc(
				{
					"doctype": KIT,
					"codigo": kit["codigo"],
					"titulo": kit["titulo"],
					"cargo_padrao": cargo,
					"ativo": 1,
					"itens": [{**i, "ordem": n} for n, i in enumerate(kit["itens"], start=1)],
				}
			).insert(ignore_permissions=True)
		mexidos.append(kit["codigo"])
	return mexidos


@frappe.whitelist(methods=["POST"])
def criar_kits() -> dict:
	"""Botão da tela: monta os kits de todos os cargos que têm modelos."""
	exigir_permissao_documentos_rh()
	cargos = sorted(
		set(frappe.get_all("Modelo de Documento Cargo", filters={"parenttype": MODELO}, pluck="designation"))
	)
	return {"kits_criados": [k for c in cargos for k in garantir_kits_do_cargo(c)]}


# ------------------------------------------------------------------ emissão


def _usadas(m) -> list[str]:
	"""Variáveis do modelo, lidas do texto (traduzindo os campos do Word que ainda não foram regravados)."""
	return dp.variaveis_usadas(dp.traduzir_atalhos(m.conteudo_html or ""))


def _parametros(parametros) -> dict:
	if isinstance(parametros, str):
		return json.loads(parametros or "{}")
	return dict(parametros or {})


def _modelos_escolhidos(kit: str | None, modelos) -> list:
	nomes = json.loads(modelos) if isinstance(modelos, str) else list(modelos or [])
	if not nomes and kit:
		nomes = frappe.get_all(
			"Item do Kit de Documentos",
			filters={"parent": kit, "parenttype": KIT},
			pluck="modelo",
			order_by="ordem asc",
		)
	if not nomes:
		frappe.throw(_("Escolha o kit ou ao menos um modelo."))
	return [frappe.get_doc(MODELO, n) for n in nomes]


def _kit_sugerido(emp) -> str | None:
	kits = (
		frappe.get_all(KIT, filters={"ativo": 1, "cargo_padrao": emp.designation}, pluck="name")
		if emp.designation
		else []
	)
	experiencia = [k for k in kits if "experiencia" in k]
	return (experiencia or kits or [None])[0]


@frappe.whitelist()
def previa(employee: str, kit: str | None = None, modelos=None, parametros=None) -> dict:
	"""Conferência antes de emitir: os dados que vão no documento, o que falta no cadastro, as datas do contrato."""
	exigir_permissao_documentos_rh()
	emp = frappe.get_doc("Employee", employee)
	sugerido = _kit_sugerido(emp)
	kit = kit or (None if modelos else sugerido)
	p = _parametros(parametros)
	escolhidos = _modelos_escolhidos(kit, modelos) if (kit or modelos) else []
	obrigatorios = {}
	if kit:
		obrigatorios = {
			i.modelo: cint(i.obrigatorio)
			for i in frappe.get_all(
				"Item do Kit de Documentos",
				filters={"parent": kit, "parenttype": KIT},
				fields=["modelo", "obrigatorio"],
			)
		}
	tem_experiencia = any(m.categoria == "Contrato de Experiência" for m in escolhidos)
	if tem_experiencia and not p.get("prazo_experiencia_dias"):
		p["prazo_experiencia_dias"] = 45
	ctx = cat.contexto(employee, p)
	documentos, faltam, manuais = [], {}, {}
	for m in escolhidos:
		usadas = _usadas(m)
		ctx_m = cat.contexto(employee, p, m)
		f = dp.faltantes(ctx_m, usadas)
		for x in f:
			faltam.setdefault(x["variavel"], x)
		for v in m.variaveis_manuais:
			manuais.setdefault(
				v.chave,
				{
					"chave": v.chave,
					"rotulo": v.rotulo or v.chave,
					"tipo": v.tipo_campo,
					"valor": ctx_m["manual"].get(v.chave) or "",
				},
			)
		documentos.append(
			{
				"modelo": m.name,
				"titulo": m.titulo,
				"categoria": m.categoria,
				"ativo": cint(m.ativo),
				"status_validacao": m.status_validacao,
				"obrigatorio": obrigatorios.get(m.name, 1),
				"faltam": [x["rotulo"] for x in f],
			}
		)
	contrato = ctx["contrato"]
	return {
		"colaborador": {
			"name": emp.name,
			"nome": emp.employee_name,
			"cargo": emp.designation,
			"empresa": emp.company,
		},
		"kit": kit,
		"kit_sugerido": sugerido,
		"kits": frappe.get_all(
			KIT, filters={"ativo": 1}, fields=["name", "titulo", "cargo_padrao"], order_by="titulo asc"
		),
		"modelos_ativos": frappe.get_all(
			MODELO, filters={"ativo": 1}, fields=["name", "titulo", "categoria"], order_by="titulo asc"
		),
		"documentos": documentos,
		"tem_experiencia": tem_experiencia,
		"contrato": {
			"inicio": str(contrato["data_inicio"]),
			"prazo": contrato["prazo_experiencia_dias"],
			"fim": str(contrato["data_fim_experiencia"]) if contrato["data_fim_experiencia"] else None,
		},
		"conferencia": _conferencia(ctx),
		"faltantes": list(faltam.values()),
		"manuais": list(manuais.values()),
		"parametros": cat.para_json(
			{
				"data_inicio": contrato["data_inicio"],
				"prazo_experiencia_dias": contrato["prazo_experiencia_dias"],
				"data_assinatura": getdate(p.get("data_assinatura") or frappe.utils.today()),
				"salario": ctx["colaborador"]["salario_base"],
				"carga_horaria_semanal": ctx["jornada"]["carga_horaria_semanal"],
				"escala_resumo": ctx["jornada"]["escala_resumo"],
				"valor_premio": ctx["documento"]["valor_referencia_premio"],
			}
		),
		"links": {"colaborador": f"/app/employee/{emp.name}", "empresa": f"/app/company/{emp.company}"},
	}


def _conferencia(ctx: dict) -> list[dict]:
	e, u, c = ctx["empresa"], ctx["unidade"], ctx["colaborador"]
	linhas = [
		("Empresa", f"{e['razao_social']} — CNPJ {e['cnpj']}"),
		("Sede", e["endereco_sede"]),
		(
			"Representante",
			f"{e['representante_nome']} ({e['representante_cargo']}) — CPF {e['representante_cpf']}",
		),
		("Unidade (local de trabalho)", u["endereco_completo"]),
		("Local da assinatura", u["cidade_uf"]),
		("Colaborador", f"{c['nome_completo']} — CPF {c['cpf']}"),
		("Qualificação", ", ".join(x for x in (c["nacionalidade"], c["estado_civil"], c["profissao"]) if x)),
		("Endereço do colaborador", c["endereco_completo"]),
		(
			"Cargo e salário",
			f"{c['cargo']} — R$ {dp.moeda_br(c['salario_base'])}" if c["salario_base"] else c["cargo"],
		),
	]
	return [{"rotulo": r, "valor": v} for r, v in linhas]


@frappe.whitelist()
def ver_documento(employee: str, modelo: str, parametros=None) -> dict:
	"""HTML do documento preenchido, para conferir antes de emitir (não grava nada)."""
	exigir_permissao_documentos_rh()
	m = frappe.get_doc(MODELO, modelo)
	return {
		"titulo": m.titulo,
		"html": cat.renderizar(m.conteudo_html, cat.contexto(employee, _parametros(parametros), m)),
	}


@frappe.whitelist(methods=["POST"])
def emitir(employee: str, kit: str | None = None, modelos=None, parametros=None) -> dict:
	"""Gera os documentos escolhidos (ou o kit) num lote. Tudo ou nada: se faltar dado em qualquer um, nenhum sai."""
	exigir_permissao_documentos_rh()
	emp = frappe.get_doc("Employee", employee)
	p = _parametros(parametros)
	escolhidos = _modelos_escolhidos(kit, modelos)
	inativos = [m.titulo for m in escolhidos if not cint(m.ativo)]
	if inativos:
		frappe.throw(_("Modelo inativo ou com erro de validação: {0}.").format(", ".join(inativos)))
	if any(m.categoria == "Contrato de Experiência" for m in escolhidos):
		erros = dp.erros_do_prazo(p.get("prazo_experiencia_dias"))
		if erros:
			frappe.throw(erros[0])
	preparados, faltam = [], []
	for m in escolhidos:
		ctx = cat.contexto(employee, p, m)
		f = dp.faltantes(ctx, _usadas(m))
		faltam += [f"{m.titulo}: {x['rotulo']} ({x['onde']})" for x in f]
		preparados.append((m, ctx))
	if faltam:
		frappe.throw(
			_("Falta dado no cadastro; nenhum documento foi gerado:<br>{0}").format("<br>".join(faltam)),
			title=_("Complete o cadastro"),
		)
	lote = str(uuid.uuid4())
	agora = now_datetime()
	nomes = []
	for m, ctx in preparados:
		html = cat.renderizar(m.conteudo_html, ctx)
		pdf = _pdf(m.titulo, html)
		frappe.flags.emissao_prontuario = True
		try:
			doc = frappe.get_doc(
				{
					"doctype": DOCUMENTO,
					"titulo_documento": m.titulo,
					"colaborador": emp.name,
					"empresa": emp.company,
					"status": "Gerado",
					"categoria": m.categoria,
					"modelo": m.name,
					"versao_modelo": m.versao,
					"kit_origem": kit,
					"lote_kit_id": lote,
					"gerado_por": frappe.session.user,
					"gerado_em": agora,
					"hash_sha256": hashlib.sha256(pdf).hexdigest(),
					"data_inicio_vigencia": ctx["contrato"]["data_inicio"],
					"data_fim_vigencia": ctx["contrato"]["data_fim_experiencia"]
					if m.categoria == "Contrato de Experiência"
					else None,
					"payload_snapshot": json.dumps(cat.para_json(ctx), ensure_ascii=False, indent=1),
				}
			).insert(ignore_permissions=True)
		finally:
			frappe.flags.emissao_prontuario = False
		arquivo = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{m.titulo} - {emp.employee_name}.pdf",
				"attached_to_doctype": DOCUMENTO,
				"attached_to_name": doc.name,
				"attached_to_field": "arquivo_pdf",
				"is_private": 1,
				"content": pdf,
			}
		).insert(ignore_permissions=True)
		doc.db_set("arquivo_pdf", arquivo.file_url, update_modified=False)
		nomes.append(doc.name)
	return {"lote": lote, "documentos": nomes}


def _pdf(titulo: str, corpo_html: str) -> bytes:
	from frappe.utils.pdf import get_pdf

	pagina = f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{frappe.utils.escape_html(titulo)}</title>{ESTILO_PDF}</head><body>{corpo_html}</body></html>'
	return get_pdf(
		pagina,
		{
			"page-size": "A4",
			"margin-top": "20mm",
			"margin-bottom": "20mm",
			"margin-left": "22mm",
			"margin-right": "22mm",
		},
	)


@frappe.whitelist()
def documentos(employee: str) -> list[dict]:
	exigir_permissao_documentos_rh()
	return frappe.get_all(
		DOCUMENTO,
		filters={"colaborador": employee},
		fields=[
			"name",
			"titulo_documento",
			"categoria",
			"status",
			"lote_kit_id",
			"kit_origem",
			"versao_modelo",
			"gerado_em",
			"gerado_por",
			"data_inicio_vigencia",
			"data_fim_vigencia",
			"motivo_cancelamento",
		],
		order_by="gerado_em desc, creation asc",
	)


def _conteudo_pdf(nome: str) -> bytes:
	url = frappe.db.get_value(DOCUMENTO, nome, "arquivo_pdf")
	if not url:
		frappe.throw(_("Documento sem PDF."))
	return frappe.get_doc("File", {"file_url": url}).get_content()


@frappe.whitelist(methods=["POST"])
def pdf_teste(conteudo_html: str, titulo: str | None = None, employee: str | None = None, parametros=None):
	"""PDF do texto do editor (mesmo sem salvar), para o RH conferir o modelo. Sem colaborador: dados fictícios;
	com colaborador: os dados dele, e o que falta sai como "[FALTA: ...]". Não grava nada."""
	exigir_permissao_documentos_rh()
	html = dp.traduzir_atalhos(conteudo_html or "")
	manuais = sorted({k for g, k in dp.VARIAVEL.findall(html) if g == "manual"})
	if employee:
		ctx = cat.contexto(employee, _parametros(parametros))
		for m in manuais:
			ctx["manual"].setdefault(m, "")
		ctx = dp.marcar_faltas(ctx, dp.variaveis_usadas(html))
	else:
		ctx = dp.contexto_exemplo(manuais, getdate(frappe.utils.today()))
	try:
		corpo = cat.renderizar(html, ctx)
	except Exception as exc:  # erro de sintaxe no {{ }} digitado no editor
		frappe.throw(_("O texto tem um campo mal escrito: {0}").format(exc))
	titulo = titulo or "Modelo"
	marca = '<p style="text-align:center;color:#b00;font-weight:bold">PDF DE TESTE - SEM VALOR</p>'
	frappe.local.response.filename = f"TESTE - {titulo}.pdf"
	frappe.local.response.filecontent = _pdf(titulo, marca + corpo)
	frappe.local.response.type = "download"


@frappe.whitelist()
def baixar(nome: str) -> None:
	exigir_permissao_documentos_rh()
	doc = frappe.db.get_value(DOCUMENTO, nome, ["titulo_documento", "nome_colaborador"], as_dict=True)
	frappe.local.response.filename = f"{doc.titulo_documento} - {doc.nome_colaborador}.pdf"
	frappe.local.response.filecontent = _conteudo_pdf(nome)
	frappe.local.response.type = "download"


@frappe.whitelist()
def baixar_lote(lote: str) -> None:
	"""PDF único com os documentos do lote, na ordem da emissão (para imprimir as 2 vias)."""
	from io import BytesIO

	from pypdf import PdfWriter

	exigir_permissao_documentos_rh()
	nomes = frappe.get_all(
		DOCUMENTO,
		filters={"lote_kit_id": lote, "status": ["!=", "Cancelado"]},
		pluck="name",
		order_by="creation asc",
	)
	if not nomes:
		frappe.throw(_("Nenhum documento ativo neste lote."))
	escritor = PdfWriter()
	for nome in nomes:
		escritor.append(BytesIO(_conteudo_pdf(nome)))
	saida = BytesIO()
	escritor.write(saida)
	colaborador = frappe.db.get_value(DOCUMENTO, nomes[0], "nome_colaborador")
	frappe.local.response.filename = f"Documentos para impressao - {colaborador}.pdf"
	frappe.local.response.filecontent = saida.getvalue()
	frappe.local.response.type = "download"


@frappe.whitelist(methods=["POST"])
def cancelar(nome: str, motivo: str) -> dict:
	exigir_permissao_documentos_rh()
	if not (motivo or "").strip():
		frappe.throw(_("Informe o motivo do cancelamento."))
	doc = frappe.get_doc(DOCUMENTO, nome)
	if doc.status == "Cancelado":
		frappe.throw(_("O documento já está cancelado."))
	doc.status = "Cancelado"
	doc.motivo_cancelamento = motivo.strip()
	doc.cancelado_por = frappe.session.user
	doc.cancelado_em = now_datetime()
	doc.save(ignore_permissions=True)
	return {"status": doc.status}


@frappe.whitelist(methods=["POST"])
def marcar_assinado(nome: str) -> dict:
	"""O RH registra que recebeu a via assinada."""
	exigir_permissao_documentos_rh()
	doc = frappe.get_doc(DOCUMENTO, nome)
	if doc.status != "Gerado":
		frappe.throw(_("Só documento Gerado pode ser marcado como assinado."))
	doc.status = "Assinado / Aceito"
	doc.save(ignore_permissions=True)
	return {"status": doc.status}
