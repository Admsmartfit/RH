"""Banco de Talentos: cadastro pelo QR Code, funil (triagem → entrevista → validação → Banco Ativo) e plantões
(docs/PRD-substituicoes.md, Seção 6; docs/PRD-banco-talentos-v2.md).

- O QR Code da unidade abre `/ponto/talentos?u=<assinatura da unidade>` (página sem login, tela única). O
  cadastro (uma tela, docs/PRD-banco-talentos-v3.md) grava o `Prestador Eventual` ("Aguardando código") e manda um
  código de 4 dígitos ao celular. Com o código, nasce o `Aceite de Credenciamento` (imutável); com a triagem ligada
  ela roda em fila (`apuracao/triagem.py`), senão o candidato vai direto para a Entrevista.
- Entrevista e nota do gerente: `apuracao/entrevistas.py`. O RH escolhe a modalidade, o talento completa o cadastro
  (CNPJ e conta só para PJ; CTPS quando o cargo pede) e o RH aprova: só com **as duas aprovações** o talento entra no
  Banco Ativo (situação Aprovado) e recebe ofertas. As travas da oferta são do `engine/cobertura.py`.
- O plantão nasce do aceite da vaga (`apuracao/cobertura.py`). Hora-aula e diária têm o valor fixado no aceite (sem
  ponto); sem modalidade com valor, vale horas realizadas x valor-hora. O gerente avalia de 1 a 5 estrelas.
- Recusado só volta depois de 90 dias. Talento CLT aprovado gera a ficha de admissão para o RH cadastrar no Secullum;
  a importação liga o funcionário ao talento pelo CPF (`ligar_funcionario`).
"""

import base64
import hashlib
import hmac
import json
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime, get_url, getdate, now_datetime, today

from hrms_secullum_brasil.apuracao import talentos, whatsapp
from hrms_secullum_brasil.apuracao.cobertura import (
	PAPEIS,
	PLANTAO,
	PRESTADOR,
	_checar_empresa,
	_nome_da_empresa,
	_regra,
	como_sistema,
	parametros,
	versao_vigente,
)
from hrms_secullum_brasil.engine import cobertura as c
from hrms_secullum_brasil.engine import comunicacao as com
from hrms_secullum_brasil.engine import talentos as tl
from hrms_secullum_brasil.engine.documentos import somente_digitos
from hrms_secullum_brasil.engine.monitoramento_horista import montar_mensagem

TERMO = "Termo de Credenciamento"
ACEITE = "Aceite de Credenciamento"
PAPEIS_RH = ("System Manager", "RH Ponto")
CODIGO_MINUTOS = 15
PASSAGEM_DIRETA = "Passagem direta (triagem automática desligada)"
ANEXO_MAX = 5 * 1024 * 1024
TIPOS_ANEXO = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "application/pdf": "pdf"}


# ------------------------------------------------------------------ links (QR da unidade e do cadastro)


def _limitar(acao: str, limite: int, segundos: int) -> None:
	"""Limite por IP nas páginas sem login (cadastro e código). Fora de uma requisição (testes, console), não conta."""
	try:
		ip = frappe.local.request_ip
	except (AttributeError, RuntimeError):
		return
	if not ip:
		return
	chave = f"talentos:{acao}:{ip}"
	contagem = frappe.cache.incrby(chave, 1)
	if contagem == 1:
		frappe.cache.expire(chave, segundos)
	if contagem > limite:
		frappe.throw(_("Muitas tentativas. Tente de novo mais tarde."), frappe.RateLimitExceededError)


def _ip_e_aparelho() -> tuple[str, str]:
	try:
		return frappe.local.request_ip or "", (frappe.get_request_header("User-Agent") or "")[:500]
	except (AttributeError, RuntimeError):
		return "", ""


def _chave() -> bytes:
	from frappe.utils.password import get_encryption_key

	return f"talentos:{get_encryption_key()}".encode()


def _assinar(texto: str) -> str:
	return base64.urlsafe_b64encode(hmac.new(_chave(), texto.encode(), hashlib.sha256).digest()).decode()[:22]


def _b64(texto: str) -> str:
	return base64.urlsafe_b64encode(texto.encode()).decode().rstrip("=")


def _de_b64(texto: str) -> str:
	return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4)).decode()


def token_da_unidade(company: str) -> str:
	return f"{_b64(company)}.{_assinar('u:' + company)}"


def _unidade(u: str) -> str:
	try:
		corpo, assinatura = str(u or "").split(".")
		company = _de_b64(corpo)
	except (ValueError, UnicodeDecodeError):
		frappe.throw(_("Link inválido."), frappe.AuthenticationError)
	if not hmac.compare_digest(_assinar("u:" + company), assinatura) or not frappe.db.exists(
		"Company", company
	):
		frappe.throw(_("Link inválido."), frappe.AuthenticationError)
	return company


def _token_do_cadastro(prestador: str) -> str:
	return f"{_b64(prestador)}.{_assinar('p:' + prestador)}"


def _prestador_do_token(t: str):
	try:
		corpo, assinatura = str(t or "").split(".")
		nome = _de_b64(corpo)
	except (ValueError, UnicodeDecodeError):
		frappe.throw(_("Link inválido."), frappe.AuthenticationError)
	if not hmac.compare_digest(_assinar("p:" + nome), assinatura) or not frappe.db.exists(PRESTADOR, nome):
		frappe.throw(_("Link inválido."), frappe.AuthenticationError)
	return frappe.get_doc(PRESTADOR, nome)


def link_da_unidade(company: str) -> str:
	return get_url(f"/ponto/talentos?u={token_da_unidade(company)}")


@frappe.whitelist()
def qr_da_unidade(company: str) -> dict:
	"""O link fixo e a imagem do QR Code da unidade (para imprimir ou mandar por WhatsApp)."""
	frappe.only_for(PAPEIS)
	_checar_empresa(company)
	url = link_da_unidade(company)
	imagem = ""
	try:
		import pyqrcode

		imagem = "data:image/png;base64," + pyqrcode.create(url).png_as_base64_str(scale=8)
	except Exception:  # sem pypng: o endereço escrito basta
		imagem = ""
	return {"url": url, "qr": imagem, "empresa": _nome_da_empresa(company)}


# ------------------------------------------------------------------ página sem login


def cargos_do_cadastro(company: str) -> list[dict]:
	"""Os cargos que o QR Code oferece: os que têm valor numa modalidade ou que existem na unidade."""
	from hrms_secullum_brasil.apuracao.cockpit_escala import empresas_da_escala

	nomes = set(
		frappe.get_all(
			"Employee",
			filters={"company": ["in", empresas_da_escala(company)], "status": "Active"},
			pluck="designation",
			distinct=True,
		)
	)
	nomes |= set(frappe.get_all("Valor da Modalidade", pluck="designation", distinct=True))
	return [
		{"name": d, "pede_cref": talentos.pede_cref(d)}
		for d in sorted(x for x in nomes if x and frappe.db.exists("Designation", x))
	]


@frappe.whitelist(allow_guest=True)
def pagina(u: str) -> dict:
	company = _unidade(u)
	termo = frappe.db.get_value(TERMO, {"vigente": 1}, ["name", "versao", "titulo", "texto"], as_dict=True)
	return {
		"empresa": _nome_da_empresa(company),
		"termo": {"versao": termo.versao, "titulo": termo.titulo, "texto": termo.texto} if termo else None,
		"cargos": cargos_do_cadastro(company),
		"turnos": list(tl.TURNOS),
		"modalidades_aula": talentos.modalidades_aula(),
	}


def _anexo(conteudo: str | None, nome_base: str, prestador: str, campo: str) -> str | None:
	"""Data URL (data:image/png;base64,...) → arquivo **privado** anexado ao prestador."""
	if not conteudo:
		return None
	try:
		cabecalho, dados = str(conteudo).split(",", 1)
		tipo = cabecalho.split(":", 1)[1].split(";", 1)[0]
		binario = base64.b64decode(dados, validate=True)
	except (ValueError, IndexError):
		frappe.throw(_("Arquivo inválido: envie uma foto (JPG ou PNG) ou um PDF."))
	if tipo not in TIPOS_ANEXO:
		frappe.throw(_("Arquivo inválido: envie uma foto (JPG ou PNG) ou um PDF."))
	if len(binario) > ANEXO_MAX:
		frappe.throw(_("Arquivo muito grande (máximo 5 MB)."))
	arquivo = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{nome_base}.{TIPOS_ANEXO[tipo]}",
			"attached_to_doctype": PRESTADOR,
			"attached_to_name": prestador,
			"attached_to_field": campo,
			"is_private": 1,
			"content": binario,
		}
	).insert(ignore_permissions=True)
	return arquivo.file_url


def _lista(valor) -> list[str]:
	if isinstance(valor, str):
		valor = [x for x in valor.replace("\n", ",").split(",")]
	return [str(x).strip() for x in valor or [] if str(x).strip()]


def _erros_da_captacao(d: dict) -> list[str]:
	"""A tela única do QR Code (engine/talentos.py, RF-01), com o que o cargo pede."""
	cargo = d.get("cargo")
	if cargo and not frappe.db.exists("Designation", cargo):
		return [_("Cargo inválido.")]
	return tl.erros_captacao_expressa(d, talentos.pede_cref(cargo) if cargo else False)


def _barrar_recandidatura(cpf: str) -> None:
	"""Recusado só volta depois de 90 dias (sugestão aprovada pelo RH)."""
	recusados = frappe.get_all(
		PRESTADOR,
		filters={"cpf": cpf, "recusado_em": ["is", "set"]},
		pluck="recusado_em",
		order_by="recusado_em desc",
	)
	if not recusados:
		return
	pode, libera = tl.pode_recandidatar(getdate(recusados[0]), getdate(today()))
	if not pode:
		frappe.throw(_("Você poderá se candidatar de novo a partir de {0}.").format(f"{libera:%d/%m/%Y}"))


@frappe.whitelist(allow_guest=True, methods=["POST"])
def cadastrar(u: str, dados: str | dict) -> dict:
	"""Captação expressa (uma tela): grava o cadastro (ou refaz o da mesma pessoa na unidade, que recomeça o funil) e
	manda o código de 4 dígitos ao celular. E-mail, endereço, CREF completo e dados fiscais ficam para a entrevista
	(o gerente) e o "completar cadastro" (o candidato)."""
	limite = cint(talentos.cfg().get("limite_ip")) or 10
	_limitar("cadastrar", limite, 60 * 60)

	company = _unidade(u)
	d = json.loads(dados) if isinstance(dados, str) else dict(dados or {})
	d["turnos"] = _lista(d.get("turnos"))
	if not versao_vigente():
		frappe.throw(_("O cadastro ainda não está aberto nesta unidade: fale com o gestor."))
	erros = _erros_da_captacao(d)
	if erros:
		frappe.throw("<br>".join(erros), title=_("Confira o cadastro"))
	cpf = somente_digitos(d["cpf"])
	_barrar_recandidatura(cpf)
	pede = talentos.pede_cref(d["cargo"])
	turnos = [t for t in d["turnos"] if t in tl.TURNOS]
	outra = _cadastro_em_outra_unidade(cpf, company)
	if outra:
		return outra
	with como_sistema():
		nome = frappe.db.get_value(PRESTADOR, {"cpf": cpf, "company": company})
		pr = frappe.get_doc(PRESTADOR, nome) if nome else frappe.new_doc(PRESTADOR)
		valores = {
			"nome": str(d["nome"]).strip(),
			"company": company,
			"cpf": cpf,
			"celular": somente_digitos(d["celular"]),
			"designation": d["cargo"],
			# refazer o cadastro recomeça o funil (documentos e CREF podem ter mudado)
			"situacao": c.AGUARDANDO_CODIGO,
			"etapa": tl.TRIAGEM,
			"triagem_liberada": 0,
			"triagem_resultado": None,
			"aprovado_gerente_por": None,
			"aprovado_gerente_em": None,
			"aprovado_rh_por": None,
			"aprovado_rh_em": None,
		}
		if pede:
			valores["cref_numero"] = str(d.get("cref_numero") or "").strip()
		if turnos:  # opcional: sem marcar, o gerente define na entrevista
			valores["turnos"] = ", ".join(turnos)
		pr.update(valores)
		pr.flags.ignore_permissions = True
		pr.save()
		enviado = _mandar_codigo(pr)
	frappe.db.commit()
	return {"t": _token_do_cadastro(pr.name), "enviado": enviado, "celular": f"(**) *****-{pr.celular[-4:]}"}


def _chave_inclusao(prestador: str) -> str:
	return f"talentos:incluir-unidade:{prestador}"


def _cadastro_em_outra_unidade(cpf: str, company: str) -> dict | None:
	"""Um cadastro por pessoa (v3): o CPF que já está no Banco de Talentos por outra unidade não ganha outro cadastro.
	O código vai ao celular já salvo e, confirmado, esta unidade entra em "Também atende as unidades" (o funil e as
	aprovações continuam como estão)."""
	nome = frappe.db.get_value(
		PRESTADOR, {"cpf": cpf, "company": ["!=", company]}, "name", order_by="creation asc"
	)
	if not nome or frappe.db.exists(PRESTADOR, {"cpf": cpf, "company": company}):
		return None
	pr = frappe.get_doc(PRESTADOR, nome)
	if company in talentos.unidades_do_prestador(pr):
		frappe.throw(_("Você já tem cadastro no Banco de Talentos e já atende esta unidade."))
	if pr.situacao in (c.AGUARDANDO_CODIGO, c.RECUSADO):
		return None  # cadastro não confirmado ou recusado: segue o fluxo normal (recandidatura já conferida)
	with como_sistema():
		frappe.cache.set_value(_chave_inclusao(pr.name), company, expires_in_sec=CODIGO_MINUTOS * 60)
		enviado = _mandar_codigo(pr)
	frappe.db.commit()
	return {
		"t": _token_do_cadastro(pr.name),
		"enviado": enviado,
		"celular": f"(**) *****-{pr.celular[-4:]}",
		"ja_cadastrado": True,
	}


def _incluir_unidade(pr, codigo: str) -> dict:
	company = frappe.cache.get_value(_chave_inclusao(pr.name))
	if not company:
		frappe.throw(_("Este cadastro já foi confirmado."))
	_conferir_codigo(pr, codigo)
	with como_sistema():
		if company not in talentos.unidades_do_prestador(pr):
			pr.append("unidades", {"company": company})
			pr.flags.ignore_permissions = True
			pr.save()
		pr.db_set({"codigo_hash": None, "codigo_expira": None})
		frappe.cache.delete_value(_chave_inclusao(pr.name))
	frappe.db.commit()
	return {
		"situacao": pr.situacao,
		"mensagem": _("Pronto! A unidade {0} foi incluída no seu cadastro do Banco de Talentos.").format(
			_nome_da_empresa(company)
		),
	}


def _conferir_codigo(pr, codigo: str) -> None:
	valido = pr.codigo_hash and hmac.compare_digest(
		pr.codigo_hash, _hash_codigo(pr.name, str(codigo or "").strip())
	)
	if not valido or not pr.codigo_expira or now_datetime() > get_datetime(pr.codigo_expira):
		frappe.throw(_("Código inválido ou vencido: peça outro."))


def _hash_codigo(nome: str, codigo: str) -> str:
	return hmac.new(_chave(), f"{nome}:{codigo}".encode(), hashlib.sha256).hexdigest()


def _mandar_codigo(pr) -> bool:
	from hrms_secullum_brasil.utils.sem_login import gerar_codigo

	codigo = gerar_codigo()  # 4 dígitos, como todo código do programa (RH, 03/12/2026)
	pr.db_set(
		{
			"codigo_hash": _hash_codigo(pr.name, codigo),
			"codigo_expira": add_to_date(now_datetime(), minutes=CODIGO_MINUTOS),
		}
	)
	nota = whatsapp.criar(
		None,
		"Prestador",
		pr.celular,
		_("Seu código para confirmar o cadastro no Banco de Talentos: {0}. Não compartilhe.").format(codigo),
		prestador=pr.name,
	)
	return whatsapp.enviar(nota, ignorar_horario=True) in ("Enviada", "Enviada (teste)")


@frappe.whitelist(allow_guest=True, methods=["POST"])
def reenviar_codigo(t: str) -> dict:
	_limitar("reenviar", 5, 15 * 60)
	pr = _prestador_do_token(t)
	if pr.situacao != c.AGUARDANDO_CODIGO and not frappe.cache.get_value(_chave_inclusao(pr.name)):
		frappe.throw(_("Este cadastro já foi confirmado."))
	with como_sistema():
		enviado = _mandar_codigo(pr)
	frappe.db.commit()
	return {"enviado": enviado}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def confirmar(t: str, codigo: str) -> dict:
	"""O código confirma o celular; o aceite do termo fica registrado. Com a triagem automática ligada, ela roda;
	desligada, o candidato vai direto para a Entrevista (v3, RF-02)."""
	_limitar("confirmar", 10, 15 * 60)
	pr = _prestador_do_token(t)
	if pr.situacao != c.AGUARDANDO_CODIGO:
		return _incluir_unidade(pr, codigo)
	_conferir_codigo(pr, codigo)
	termo = frappe.db.get_value(TERMO, {"vigente": 1}, ["name", "versao", "texto"], as_dict=True)
	if not termo:
		frappe.throw(_("O cadastro ainda não está aberto nesta unidade: fale com o gestor."))
	ip, aparelho = _ip_e_aparelho()
	with como_sistema():
		aceite = frappe.get_doc(
			{
				"doctype": ACEITE,
				"prestador": pr.name,
				"termo": termo.name,
				"versao": termo.versao,
				"texto": termo.texto,
				"aceito_em": now_datetime(),
				"ip": ip,
				"aparelho": aparelho,
			}
		).insert(ignore_permissions=True)
		pr.db_set(
			{
				"aceite": aceite.name,
				"termo_versao": termo.versao,
				"situacao": c.AGUARDANDO_APROVACAO,
				"etapa": tl.TRIAGEM,
				"codigo_hash": None,
				"codigo_expira": None,
			}
		)
		from hrms_secullum_brasil.apuracao import triagem

		if triagem.ligada():
			triagem.iniciar(pr.name)
		else:
			# v3 (RF-02): sem o serviço automático, não há o que triar: vai direto para a entrevista
			pr.db_set({"triagem_liberada": 1, "triagem_motivo": PASSAGEM_DIRETA})
			sincronizar_etapa(pr)
	frappe.db.commit()
	return {
		"situacao": c.AGUARDANDO_APROVACAO,
		"mensagem": _(
			"Cadastro enviado! O gerente da unidade vai falar com você pelo WhatsApp para a entrevista."
		),
	}


# ------------------------------------------------------------------ homologação (gestor da unidade e RH)


def _checar_prestador(nome: str):
	frappe.only_for(PAPEIS)
	pr = frappe.get_doc(PRESTADOR, nome)
	_checar_alguma_unidade(pr)
	return pr


def _checar_alguma_unidade(pr) -> None:
	"""O gestor abre o talento de qualquer unidade que ele atende (a de origem ou as marcadas)."""
	unidades = talentos.unidades_do_prestador(pr)
	for company in unidades[:-1]:
		try:
			_checar_empresa(company)
			return
		except frappe.PermissionError:
			frappe.clear_messages()
	_checar_empresa(unidades[-1])


@frappe.whitelist()
def lista(company: str | None = None, situacao: str | None = None) -> list[dict]:
	"""Fila e cadastro do Banco de Talentos (sem documentos nem dados bancários)."""
	frappe.only_for(PAPEIS)
	from hrms_secullum_brasil.apuracao.cockpit_escala import empresas_da_escala

	filtros = {}
	if company:
		_checar_empresa(company)
		# v3: a origem ou "Também atende as unidades"
		filtros["name"] = ["in", talentos.prestadores_nas_empresas(empresas_da_escala(company)) or [""]]
	if situacao:
		filtros["situacao"] = situacao
	p = parametros()
	hoje = getdate(today())
	from hrms_secullum_brasil.apuracao.cobertura import plantoes_no_mes_de, travas_prestador, versao_vigente

	docs = frappe.get_all(
		PRESTADOR,
		filters=filtros,
		fields=[
			"name",
			"nome",
			"company",
			"situacao",
			"motivo",
			"cpf",
			"cref_numero",
			"cref_validade",
			"cnpj",
			"razao_social",
			"cref_foto",
			"comprovante_endereco",
			"termo_versao",
			# só para as travas (não vão à tela)
			"pix",
			"banco",
			"agencia",
			"conta",
			"liberado_no_mes",
			"designation",
			"modalidade",
		],
		order_by="modified desc",
	)
	no_mes = plantoes_no_mes_de([d.name for d in docs], hoje)
	versao = versao_vigente()
	saida = []
	for doc in docs:
		saida.append(
			{
				"name": doc.name,
				"nome": doc.nome,
				"company": doc.company,
				"situacao": doc.situacao,
				"motivo": doc.motivo or "",
				"cref_numero": doc.cref_numero,
				"cref_validade": str(doc.cref_validade or ""),
				"cref_vencendo": c.cref_vencendo(getdate(doc.cref_validade), hoje, p)
				if doc.cref_validade
				else False,
				"cnpj": doc.cnpj,
				"razao_social": doc.razao_social,
				"plantoes_mes": no_mes.get(doc.name, 0),
				"limite": p.max_plantoes_mes,
				"travas": travas_prestador(doc, hoje, p, no_mes=no_mes.get(doc.name, 0), versao=versao)
				if doc.situacao == c.APROVADO
				else [],
				"tem_foto_cref": bool(doc.cref_foto),
				"tem_comprovante": bool(doc.comprovante_endereco),
			}
		)
	return saida


@frappe.whitelist()
def documentos(prestador: str) -> dict:
	"""Links dos anexos (privados) para o gestor conferir o CREF."""
	pr = _checar_prestador(prestador)
	pr.check_permission("read")
	return {
		"cref_foto": pr.get("cref_foto") or "",
		"comprovante_endereco": pr.get("comprovante_endereco") or "",
	}


def _avisar(pr, situacao_texto: str) -> None:
	regra = _regra(com.TALENTOS_CADASTRO, pr.company)
	if not regra or not regra.para_colaborador:
		return
	texto = montar_mensagem(
		regra.mensagem_colaborador or com.texto_padrao(com.TALENTOS_CADASTRO, "Colaborador"),
		primeiro_nome=com.primeiro_nome(pr.nome),
		empresa=_nome_da_empresa(pr.company),
		situacao=situacao_texto,
	)
	nota = whatsapp.criar(None, "Prestador", pr.celular, texto, regra=regra.name, prestador=pr.name)
	whatsapp.enviar(nota)


def _mensagem(pr, texto: str, chave: str | None = None) -> str | None:
	"""Mensagem do funil ao candidato (convite, link do cadastro, aprovado): sai na hora, como o código; passa pelas
	travas de `whatsapp.enviar` e pelo filtro de texto externo."""
	if not pr.celular:
		return None
	if chave and frappe.db.exists("Notificacao WhatsApp", {"chave": chave}):
		return None
	nota = whatsapp.criar(
		None, "Prestador", pr.celular, texto, chave=chave, prestador=pr.name, company=pr.company
	)
	return whatsapp.enviar(nota, ignorar_horario=True, manual=True)


def candidato_do_engine(pr) -> tl.Candidato:
	documentos_ok = not (
		talentos.pede_cref(pr.designation)
		and (not pr.cref_validade or getdate(pr.cref_validade) < getdate(today()))
	)
	return tl.Candidato(
		etapa=pr.etapa or tl.TRIAGEM,
		triagem_liberada=bool(cint(pr.triagem_liberada)),
		nota_entrevista=Decimal(str(pr.nota_entrevista)) if pr.nota_entrevista else None,
		aprovado_gerente=bool(pr.aprovado_gerente_em),
		aprovado_rh=bool(pr.aprovado_rh_em),
		documentos_ok=documentos_ok,
		recusado=pr.situacao == c.RECUSADO,
	)


def sincronizar_etapa(pr) -> str:
	"""A coluna do funil vem dos fatos (engine). Banco Ativo = situação Aprovado (a cobertura oferta só a ele)."""
	if pr.situacao == c.AGUARDANDO_CODIGO:
		return pr.etapa or tl.TRIAGEM
	etapa = tl.etapa_devida(candidato_do_engine(pr))
	if pr.situacao == c.SUSPENSO and etapa == tl.BANCO_ATIVO:
		etapa = tl.SUSPENSO
	situacao = {
		tl.BANCO_ATIVO: c.APROVADO,
		tl.SUSPENSO: c.SUSPENSO,
		tl.RECUSADO: c.RECUSADO,
	}.get(etapa, c.AGUARDANDO_APROVACAO)
	if (pr.etapa, pr.situacao) != (etapa, situacao):
		pr.db_set({"etapa": etapa, "situacao": situacao})
	return etapa


@frappe.whitelist()
def liberar_triagem(prestador: str, motivo: str) -> dict:
	"""Triagem manual (o serviço ainda não existe, ou deu alerta): o RH libera para a entrevista, com motivo."""
	frappe.only_for(PAPEIS_RH)
	pr = _checar_prestador(prestador)
	if pr.situacao == c.AGUARDANDO_CODIGO:
		frappe.throw(_("O candidato ainda não confirmou o celular."))
	if not (motivo or "").strip():
		frappe.throw(_("Informe o motivo."))
	pr.db_set({"triagem_liberada": 1, "triagem_motivo": motivo.strip()})
	pr.add_comment("Info", _("Triagem liberada pelo RH: {0}").format(motivo.strip()))
	return {"etapa": sincronizar_etapa(pr)}


# ------------------------------------------------------------------ perfil preenchido pelo gerente (v3, RF-03)


def _ler_perfil(perfil) -> dict:
	d = json.loads(perfil) if isinstance(perfil, str) else dict(perfil or {})
	d["turnos"] = [t for t in _lista(d.get("turnos")) if t in tl.TURNOS]
	d["modalidades_aula"] = _lista(d.get("modalidades_aula"))
	d["unidades"] = _lista(d.get("unidades"))
	if d.get("cref_validade"):
		d["cref_validade"] = getdate(d["cref_validade"])
	return d


def _perfil_atual(pr) -> dict:
	return {
		"cargo": pr.designation,
		"turnos": [t.strip() for t in (pr.turnos or "").split(",") if t.strip()],
		"plantao_total": cint(pr.plantao_total),
		"email": pr.email,
		"cref_numero": pr.cref_numero,
		"cref_validade": getdate(pr.cref_validade) if pr.cref_validade else None,
		"modalidades_aula": [x for x in (pr.modalidades_aula or "").splitlines() if x],
		"cep": pr.get("cep"),
		"bairro": pr.bairro,
		"observacoes": pr.get("observacoes_entrevista"),
		"modalidade": pr.get("modalidade_sugerida") or pr.modalidade,
		"unidades": [x for x in talentos.unidades_do_prestador(pr) if x != pr.company],
	}


def gravar_perfil(pr, perfil, validar: bool) -> list[str]:
	"""Grava o que o gerente confere na entrevista (cargo, turnos, contato, CREF, aulas, observações e a modalidade
	sugerida). Com `validar` (na aprovação), recusa se faltar o que o engine exige."""
	enviado = json.loads(perfil) if isinstance(perfil, str) else dict(perfil or {})
	lido = _ler_perfil(enviado)
	# só o que veio no formulário substitui o cadastro (campo ausente mantém o valor salvo)
	d = {**_perfil_atual(pr), **{k: lido[k] for k in enviado if k in lido}}
	cargo = d.get("cargo")
	if cargo and not frappe.db.exists("Designation", cargo):
		frappe.throw(_("Cargo inválido."))
	pede = talentos.pede_cref(cargo) if cargo else False
	if validar:
		erros = tl.erros_dados_entrevista_gerente(d, pede, getdate(today()))
		if erros:
			frappe.throw("<br>".join(erros), title=_("Complete o perfil do candidato"))
	valores = {
		"designation": cargo,
		"turnos": ", ".join(d.get("turnos") or []),
		"plantao_total": 1 if d.get("plantao_total") else 0,
		"email": (d.get("email") or "").strip() or None,
		"cep": somente_digitos(d.get("cep")) or pr.cep,
		"bairro": (d.get("bairro") or "").strip() or pr.bairro,
		"observacoes_entrevista": (d.get("observacoes") or "").strip()[:1000]
		or pr.get("observacoes_entrevista"),
	}
	if pede:
		valores |= {
			"cref_numero": str(d.get("cref_numero") or "").strip() or None,
			"cref_validade": d.get("cref_validade") or None,
			"modalidades_aula": "\n".join(d.get("modalidades_aula") or []) or None,
		}
	sugerida = (d.get("modalidade") or "").strip()
	if sugerida:
		m = talentos.modalidade(sugerida)
		if m is None or not cint(m.ativa):
			frappe.throw(_("Modalidade inválida."))
		if talentos.bloqueada(m, cargo):
			frappe.throw(_("A modalidade {0} está bloqueada para o cargo {1}.").format(m.name, cargo))
		valores["modalidade_sugerida"] = m.name
		# a escolha do gerente já vale (o RH confere e pode trocar na Validação); a restrita só quem pode vê-la
		if tl.modalidade_visivel(bool(cint(m.restrita)), talentos.ve_restrita()):
			valores["modalidade"] = m.name
	pr.db_set(valores)
	if "unidades" in enviado:
		_gravar_unidades(pr, d.get("unidades") or [])
	return []


def _gravar_unidades(pr, empresas: list[str]) -> None:
	"""Qualquer unidade, uma ou várias (pedido do RH, 26/12/2026); a de origem não se repete."""
	validas = set(frappe.get_all("Company", filters={"name": ["in", list(empresas) or [""]]}, pluck="name"))
	desejadas = [x for x in dict.fromkeys(empresas) if x in validas and x != pr.company]
	pr.reload()
	if [x.company for x in pr.unidades] == desejadas:
		return
	pr.set("unidades", [{"company": x} for x in desejadas])
	pr.flags.ignore_permissions = True
	pr.save()


@frappe.whitelist()
def salvar_perfil_entrevista(prestador: str, perfil) -> dict:
	"""Salva o perfil durante a conversa, sem aprovar (rascunho do gerente)."""
	pr = _checar_prestador(prestador)
	if pr.etapa == tl.BANCO_ATIVO:
		# depois de aprovado, o gerente só muda as unidades que o talento atende
		enviado = json.loads(perfil) if isinstance(perfil, str) else dict(perfil or {})
		_gravar_unidades(pr, _lista(enviado.get("unidades")))
		return {"ok": True}
	if pr.etapa not in (tl.ENTREVISTA, tl.VALIDACAO):
		frappe.throw(_("O perfil é preenchido na entrevista."))
	gravar_perfil(pr, perfil, validar=False)
	return {"ok": True}


def mandar_link_completar(pr) -> list[str]:
	"""Com a modalidade definida e faltando algo (PIX, CNPJ, dados do eSocial, CTPS, foto do CREF), o candidato recebe o
	link "Complete seu cadastro" uma vez por modalidade."""
	pr.reload()
	if not pr.modalidade:
		return []
	faltando = falta_completar(pr)
	if faltando:
		_mensagem(
			pr,
			tl.texto_completar_cadastro(com.primeiro_nome(pr.nome), link_completar(pr)),
			chave=f"TALC:{pr.name}:{pr.modalidade}",
		)
	return faltando


def link_completar(pr) -> str:
	return get_url(f"/ponto/talentos-completar?t={_token_do_cadastro(pr.name)}")


def tipo_da_modalidade(pr) -> str | None:
	"""PJ (CNPJ), CLT ou Autônomo (o resto: recebe por RPA). Sem modalidade, None."""
	if not pr.modalidade:
		return None
	m = talentos.modalidade(pr.modalidade)
	if m is not None and cint(m.clt):
		return tl.CLT
	return tl.PJ if talentos.exige_cnpj(pr) else tl.AUTONOMO


def dados_do_complemento(pr) -> dict:
	return {
		"cnpj": pr.cnpj,
		"razao_social": pr.razao_social,
		"pix": pr.pix,
		"banco": pr.banco,
		"agencia": pr.agencia,
		"conta": pr.conta,
		"ctps_pdf": pr.get("ctps_pdf"),
		"foto_cref": pr.get("cref_foto"),
		"data_nascimento": pr.get("data_nascimento"),
		"nis": pr.get("nis"),
		"dependentes_ir": pr.get("dependentes_ir"),
		"endereco_logradouro": pr.get("endereco_logradouro"),
		"endereco_cidade": pr.get("endereco_cidade"),
		"endereco_uf": pr.get("endereco_uf"),
	}


def falta_completar(pr) -> list[str]:
	return tl.erros_do_complemento(
		dados_do_complemento(pr),
		tipo_da_modalidade(pr),
		talentos.pede_ctps(pr.designation),
		pede_foto_cref=talentos.pede_cref(pr.designation),
	)


@frappe.whitelist()
def definir_modalidade(prestador: str, modalidade: str) -> dict:
	"""RH escolhe a modalidade (Validação). Bloqueio por cargo (MEI x professor); a restrita só para administrador, RH
	e financeiro.
	Se faltar algo (CNPJ, conta, CTPS), o candidato recebe o link "Complete seu cadastro"."""
	frappe.only_for(PAPEIS_RH)
	pr = _checar_prestador(prestador)
	m = talentos.modalidade(modalidade)
	if m is None or not cint(m.ativa):
		frappe.throw(_("Modalidade inválida."))
	if not tl.modalidade_visivel(bool(cint(m.restrita)), talentos.ve_restrita()):
		frappe.throw(_("Você não pode escolher esta modalidade."), frappe.PermissionError)
	if talentos.bloqueada(m, pr.designation):
		frappe.throw(_("A modalidade {0} está bloqueada para o cargo {1}.").format(m.name, pr.designation))
	pr.db_set("modalidade", m.name)
	return {"modalidade": m.name, "falta": mandar_link_completar(pr)}


@frappe.whitelist()
def aprovar_rh(prestador: str) -> dict:
	"""Segunda aprovação (RH: documentos e modalidade). Com a do gerente, o talento entra no Banco Ativo."""
	frappe.only_for(PAPEIS_RH)
	pr = _checar_prestador(prestador)
	if not pr.aprovado_gerente_em:
		frappe.throw(_("Falta a aprovação do gerente (entrevista)."))
	if not pr.aceite:
		frappe.throw(_("O candidato ainda não aceitou o termo."))
	if not pr.modalidade:
		frappe.throw(_("Escolha a modalidade de contratação."))
	faltando = falta_completar(pr)
	if faltando:
		frappe.throw(
			_("O cadastro ainda não está completo: {0}").format(" ".join(faltando)),
			title=_("Falta o candidato completar o cadastro"),
		)
	pr.db_set(
		{
			"aprovado_rh_por": frappe.session.user,
			"aprovado_rh_em": now_datetime(),
			"aprovado_por": frappe.session.user,
			"aprovado_em": now_datetime(),
			"motivo": None,
		}
	)
	etapa = sincronizar_etapa(pr)
	if etapa == tl.BANCO_ATIVO:
		_mensagem(pr, tl.texto_aprovado(com.primeiro_nome(pr.nome), _nome_da_empresa(pr.company)))
	return {"etapa": etapa, "situacao": pr.situacao}


@frappe.whitelist()
def recusar(prestador: str, motivo: str, suspender: int = 0) -> dict:
	pr = _checar_prestador(prestador)
	motivo = (motivo or "").strip()
	if not motivo:
		frappe.throw(_("Informe o motivo."))
	situacao = c.SUSPENSO if int(suspender or 0) else c.RECUSADO
	pr.db_set(
		{
			"situacao": situacao,
			"motivo": motivo,
			"etapa": tl.SUSPENSO if situacao == c.SUSPENSO else tl.RECUSADO,
			"recusado_em": getdate(today()) if situacao == c.RECUSADO else pr.recusado_em,
		}
	)
	_avisar(
		pr,
		_("seu cadastro não foi aprovado: {0}").format(motivo)
		if situacao == c.RECUSADO
		else _("seu cadastro foi suspenso: {0}").format(motivo),
	)
	return {"situacao": situacao}


@frappe.whitelist()
def liberar_mes(prestador: str, motivo: str) -> dict:
	"""Só o RH: passa do limite de plantões neste mês, com motivo registrado (trava de habitualidade do PJ)."""
	frappe.only_for(PAPEIS_RH)
	motivo = (motivo or "").strip()
	if not motivo:
		frappe.throw(_("Informe o motivo da liberação."))
	pr = frappe.get_doc(PRESTADOR, prestador)
	pr.db_set({"liberado_no_mes": f"{getdate(today()):%Y-%m}", "motivo_liberacao": motivo})
	pr.add_comment(
		"Info", _("Limite de plantões liberado em {0}: {1}").format(f"{getdate(today()):%m/%Y}", motivo)
	)
	return {"liberado_no_mes": pr.liberado_no_mes}


def avisar_cref() -> int:
	"""Job diário: CREF vencendo em até 15 dias → um aviso ao prestador (o vencido sai das ofertas pelas travas)."""
	p = parametros()
	hoje = getdate(today())
	n = 0
	for pr in frappe.get_all(
		PRESTADOR, filters={"situacao": c.APROVADO}, fields=["name", "cref_validade", "cref_avisado_em"]
	):
		if (
			not c.cref_vencendo(getdate(pr.cref_validade) if pr.cref_validade else None, hoje, p)
			or pr.cref_avisado_em
		):
			continue
		doc = frappe.get_doc(PRESTADOR, pr.name)
		_avisar(
			doc,
			_(
				"seu CREF vence em {0}. Atualize o cadastro pelo mesmo link do QR Code para continuar recebendo as ofertas."
			).format(f"{getdate(pr.cref_validade):%d/%m/%Y}"),
		)
		doc.db_set("cref_avisado_em", hoje)
		n += 1
	frappe.db.commit()
	return n


# ------------------------------------------------------------------ plantões (CS-E5)


@frappe.whitelist()
def plantoes(company: str, inicio: str, fim: str) -> list[dict]:
	frappe.only_for(PAPEIS)
	_checar_empresa(company)
	from hrms_secullum_brasil.apuracao.cockpit_escala import empresas_da_escala

	return [
		{**p, "data": str(p.data), "valor": float(p.valor or 0)}
		for p in frappe.get_all(
			PLANTAO,
			filters={
				"company": ["in", empresas_da_escala(company)],
				"data": ["between", [getdate(inicio), getdate(fim)]],
			},
			fields=[
				"name",
				"prestador",
				"prestador_nome",
				"company",
				"data",
				"inicio",
				"fim",
				"situacao",
				"inicio_real",
				"fim_real",
				"minutos",
				"valor",
				"nfse_recebida",
				"nfse_numero",
				"modalidade",
				"unidade_pagamento",
				"quantidade",
				"estrelas",
				"comentario_gerente",
			],
			order_by="data asc, inicio asc",
		)
	]


def _media_dos_plantoes(prestador: str) -> None:
	notas = frappe.get_all(PLANTAO, filters={"prestador": prestador, "estrelas": [">", 0]}, pluck="estrelas")
	media = tl.media_das_estrelas(notas) if notas else None
	frappe.db.set_value(
		PRESTADOR,
		prestador,
		{"nota_plantoes": float(media) if media is not None else None, "plantoes_avaliados": len(notas)},
		update_modified=False,
	)


@frappe.whitelist()
def confirmar_plantao(
	plantao: str,
	compareceu: int = 1,
	inicio_real: str | None = None,
	fim_real: str | None = None,
	estrelas: int | str | None = None,
	comentario: str | None = None,
) -> dict:
	"""O gestor confirma o realizado e avalia de 1 a 5 estrelas. Hora-aula e diária (sem ponto): vale o valor fixado
	no aceite; sem modalidade com valor: horas realizadas x valor-hora (engine)."""
	from hrms_secullum_brasil.apuracao.cockpit_escala import _minutos

	frappe.only_for(PAPEIS)
	doc = frappe.get_doc(PLANTAO, plantao)
	_checar_empresa(doc.company)
	if doc.situacao not in ("Previsto", "Realizado", "Não compareceu"):
		frappe.throw(_("Plantão cancelado."))
	if getdate(doc.data) > getdate(today()):
		frappe.throw(_("Só dá para confirmar o plantão a partir do dia dele."))
	nota = cint(estrelas) if estrelas not in (None, "") else None
	if nota is not None and not 1 <= nota <= 5:
		frappe.throw(_("As estrelas vão de 1 a 5."))
	sem_ponto = doc.get("unidade_pagamento") in (tl.HORA_AULA, tl.DIARIA)
	if not int(compareceu or 0):
		doc.update(
			{"situacao": c.NAO_COMPARECEU, "minutos": 0, "valor": 0, "inicio_real": None, "fim_real": None}
		)
	elif sem_ponto:
		previsto = talentos.valor_previsto(
			frappe.get_doc(PRESTADOR, doc.prestador),
			doc.company,
			getdate(doc.data),
			[(_minutos(doc.inicio), _minutos(doc.fim))],
		)
		doc.update(
			{
				"situacao": c.REALIZADO,
				"inicio_real": doc.inicio,
				"fim_real": doc.fim,
				"valor": float(previsto["valor"]) if previsto else doc.valor,
			}
		)
	else:
		ini, fim = (inicio_real or doc.inicio), (fim_real or doc.fim)
		try:
			a, b = _minutos(ini), _minutos(fim)
		except (ValueError, TypeError):
			frappe.throw(_("Horário inválido: use HH:MM."))
		if b <= a:
			b += 1440
		minutos = b - a
		doc.update(
			{
				"situacao": c.REALIZADO,
				"inicio_real": ini,
				"fim_real": fim,
				"minutos": minutos,
				"valor": float(c.valor_do_plantao(minutos, Decimal(str(doc.valor_hora or 0)))),
			}
		)
	doc.confirmado_por = frappe.session.user
	if nota is not None:
		doc.estrelas = nota
	if comentario is not None:
		doc.comentario_gerente = (comentario or "").strip()[:500] or None
	doc.save(ignore_permissions=True)
	if nota is not None:
		_media_dos_plantoes(doc.prestador)
	return {"situacao": doc.situacao, "minutos": doc.minutos, "valor": float(doc.valor or 0)}


@frappe.whitelist()
def registrar_nfse(plantao: str, numero: str) -> dict:
	frappe.only_for(PAPEIS_RH)
	doc = frappe.get_doc(PLANTAO, plantao)
	doc.update(
		{"nfse_recebida": 1 if (numero or "").strip() else 0, "nfse_numero": (numero or "").strip() or None}
	)
	doc.save(ignore_permissions=True)
	return {"nfse_numero": doc.nfse_numero}


# ------------------------------------------------------------------ funil no painel (docs/PRD-banco-talentos-v2.md)


def _cartao(pr, agendas: dict, no_mes: dict | None = None, p=None, hoje=None, outras=None) -> dict:
	agenda = agendas.get(pr.name)
	ativo = pr.etapa == tl.BANCO_ATIVO and p is not None
	return {
		"outras_unidades": (outras or {}).get(pr.name, []),
		"plantoes_mes": (no_mes or {}).get(pr.name, 0) if ativo else None,
		"limite": p.max_plantoes_mes if ativo else None,
		"liberado_no_mes": pr.liberado_no_mes == hoje.strftime("%Y-%m")
		if ativo and pr.liberado_no_mes
		else False,
		"cref_vencendo": bool(
			ativo and pr.cref_validade and c.cref_vencendo(getdate(pr.cref_validade), hoje, p)
		),
		"cref_vencido": bool(ativo and pr.cref_validade and getdate(pr.cref_validade) < hoje),
		"name": pr.name,
		"nome": pr.nome,
		"company": pr.company,
		"designation": pr.designation,
		"etapa": pr.etapa or tl.TRIAGEM,
		"situacao": pr.situacao,
		"modalidade": pr.modalidade,
		"turnos": pr.turnos,
		"plantao_total": cint(pr.plantao_total),
		"triagem": pr.triagem_resultado or ("Liberada" if cint(pr.triagem_liberada) else "Manual"),
		"nota_entrevista": pr.nota_entrevista,
		"nota_plantoes": pr.nota_plantoes,
		"aprovado_gerente": bool(pr.aprovado_gerente_em),
		"aprovado_rh": bool(pr.aprovado_rh_em),
		"entrevista": {"situacao": agenda.situacao, "inicio": str(agenda.inicio or "")[:16]}
		if agenda
		else None,
		"motivo": pr.motivo or "",
		"employee": pr.funcionario,
	}


CAMPOS_FUNIL = (
	"name",
	"nome",
	"company",
	"designation",
	"etapa",
	"situacao",
	"modalidade",
	"turnos",
	"plantao_total",
	"triagem_resultado",
	"triagem_liberada",
	"nota_entrevista",
	"nota_plantoes",
	"aprovado_gerente_em",
	"aprovado_rh_em",
	"motivo",
	"funcionario",
	"recusado_em",
	"cref_validade",
	"liberado_no_mes",
)


@frappe.whitelist()
def funil(
	company: str | None = None,
	designation: str | None = None,
	modalidade: str | None = None,
	turno: str | None = None,
	estrelas: float | str | None = None,
	busca: str | None = None,
) -> dict:
	"""As colunas do funil (Triagem, Entrevista, Validação, Banco Ativo) e os filtros da busca SOS. Recusados e
	suspensos vêm à parte. Sem documentos nem dados bancários."""
	frappe.only_for(PAPEIS)
	from hrms_secullum_brasil.apuracao.cockpit_escala import empresas_da_escala

	filtros = {"situacao": ["!=", c.AGUARDANDO_CODIGO]}
	if company:
		_checar_empresa(company)
		# v3: a origem ou "Também atende as unidades"
		filtros["name"] = ["in", talentos.prestadores_nas_empresas(empresas_da_escala(company)) or [""]]
	if designation:
		filtros["designation"] = designation
	if modalidade:
		filtros["modalidade"] = modalidade
	linhas = frappe.get_all(
		PRESTADOR, filters=filtros, fields=list(CAMPOS_FUNIL), order_by="modified desc", limit=1000
	)
	if not talentos.ve_restrita():
		restritas = set(frappe.get_all(talentos.MODALIDADE, filters={"restrita": 1}, pluck="name"))
		linhas = [x for x in linhas if x.modalidade not in restritas]
	if turno:
		linhas = [
			x
			for x in linhas
			if cint(x.plantao_total) or turno in (x.turnos or "") or "Variado" in (x.turnos or "")
		]
	if estrelas not in (None, "", 0, "0"):
		minimo = float(estrelas)
		linhas = [x for x in linhas if max(x.nota_plantoes or 0, x.nota_entrevista or 0) >= minimo]
	if busca:
		termo = busca.strip().lower()
		linhas = [x for x in linhas if termo in (x.nome or "").lower()]
	agendas = {}
	for a in frappe.get_all(
		"Agenda de Entrevista",
		filters={"prestador": ["in", [x.name for x in linhas] or [""]], "situacao": ["!=", "Cancelada"]},
		fields=["prestador", "situacao", "inicio"],
		order_by="creation asc",
	):
		agendas[a.prestador] = a
	from hrms_secullum_brasil.apuracao.cobertura import plantoes_no_mes_de

	hoje = getdate(today())
	p = parametros()
	no_mes = plantoes_no_mes_de([x.name for x in linhas if x.etapa == tl.BANCO_ATIVO], hoje)
	outras: dict[str, list[str]] = {}
	for u in frappe.get_all(
		talentos.UNIDADE,
		filters={"parenttype": PRESTADOR, "parent": ["in", [x.name for x in linhas] or [""]]},
		fields=["parent", "company"],
	):
		outras.setdefault(u.parent, []).append(u.company)
	cartoes = [_cartao(x, agendas, no_mes, p, hoje, outras) for x in linhas]
	return {
		"colunas": [{"nome": col, "itens": [x for x in cartoes if x["etapa"] == col]} for col in tl.COLUNAS],
		"fora": [x for x in cartoes if x["etapa"] in (tl.RECUSADO, tl.SUSPENSO)],
		"modalidades": [m["nome"] for m in talentos.modalidades_para(None)],
		"cargos": sorted({x.designation for x in linhas if x.designation}),
		"rh": bool(set(PAPEIS_RH) & set(frappe.get_roles())) or frappe.session.user == "Administrator",
	}


def opcoes_de_aula() -> list[str]:
	"""Modalidades de aula já usadas nos cadastros (para o gerente escolher sem digitar)."""
	vistas = set()
	for texto in frappe.get_all(
		PRESTADOR, filters={"modalidades_aula": ["is", "set"]}, pluck="modalidades_aula"
	):
		vistas |= {x.strip() for x in (texto or "").splitlines() if x.strip()}
	return sorted(vistas)


def _resumo_para_o_rh(pr) -> list[dict]:
	"""O que o RH confere para aprovar com 1 clique (sem mostrar conta nem PIX: só se foi informado)."""
	tem_conta = bool((pr.pix or "").strip() or (pr.banco and pr.agencia and pr.conta))
	linhas = [
		("Cargo", pr.designation or "—"),
		(
			"Modalidade",
			pr.modalidade
			or (f"sugerida: {pr.modalidade_sugerida}" if pr.get("modalidade_sugerida") else "—"),
		),
		("Nota da entrevista", str(pr.nota_entrevista or "—")),
		(
			"CREF",
			f"{pr.cref_numero or '—'} (validade {pr.cref_validade or '—'})"
			if talentos.pede_cref(pr.designation)
			else "não pede",
		),
		("Pagamento", "informado" if tem_conta else "falta"),
		("Complemento", str(pr.get("complemento_em") or "")[:16] or "não enviado"),
	]
	if tipo_da_modalidade(pr) == tl.PJ:
		linhas.append(("CNPJ", pr.cnpj or "falta"))
	return [{"rotulo": a, "valor": b} for a, b in linhas]


@frappe.whitelist()
def talento(prestador: str) -> dict:
	"""A gaveta do candidato: dados, triagem, entrevista, modalidades (com o valor do cargo) e o que falta."""
	pr = _checar_prestador(prestador)
	pr.check_permission("read")
	agenda = frappe.get_all(
		"Agenda de Entrevista",
		filters={"prestador": pr.name, "situacao": ["!=", "Cancelada"]},
		pluck="name",
		order_by="creation desc",
		limit=1,
	)
	from hrms_secullum_brasil.apuracao import entrevistas

	try:
		itens = json.loads(pr.triagem_itens or "{}")
	except ValueError:
		itens = {}
	return {
		"name": pr.name,
		"nome": pr.nome,
		"company": pr.company,
		"designation": pr.designation,
		"etapa": pr.etapa,
		"situacao": pr.situacao,
		"celular": f"(**) *****-{(pr.celular or '')[-4:]}",
		"email": pr.email,
		"bairro": pr.bairro,
		"turnos": pr.turnos,
		"perfil": _perfil_atual(pr),
		"opcoes_turnos": list(tl.TURNOS),
		"opcoes_aula": opcoes_de_aula(),
		"cargos": frappe.get_all("Designation", pluck="name", order_by="name asc", limit=500),
		"opcoes_unidades": [
			{"name": x.name, "nome": x.company_name or x.name}
			for x in frappe.get_all(
				"Company",
				filters={"simulacao": ["!=", 1]} if frappe.get_meta("Company").has_field("simulacao") else {},
				fields=["name", "company_name"],
				order_by="company_name asc",
			)
			if x.name != pr.company
		],
		"modalidade_sugerida": pr.get("modalidade_sugerida"),
		"tipo": tipo_da_modalidade(pr),
		"complemento_em": str(pr.get("complemento_em") or "")[:16],
		"resumo_rh": _resumo_para_o_rh(pr),
		"plantao_total": cint(pr.plantao_total),
		"modalidades_aula": [x for x in (pr.modalidades_aula or "").splitlines() if x],
		"cref_numero": pr.cref_numero,
		"cref_validade": str(pr.cref_validade or ""),
		"pede_cref": talentos.pede_cref(pr.designation),
		"triagem": {
			"resultado": pr.triagem_resultado,
			"itens": itens,
			"em": str(pr.triagem_em or "")[:16],
			"liberada": cint(pr.triagem_liberada),
			"motivo": pr.triagem_motivo,
		},
		"entrevista": entrevistas.resumo(agenda[0]) if agenda else None,
		"checklist": talentos.checklist(),
		"criterios": list(tl.CRITERIOS),
		"nota_minima": float(talentos.nota_minima()),
		"modalidade": pr.modalidade,
		"modalidades": talentos.modalidades_para(pr.designation),
		"falta": falta_completar(pr) if pr.modalidade else [],
		"aprovado_gerente": {"por": pr.aprovado_gerente_por, "em": str(pr.aprovado_gerente_em or "")[:16]},
		"aprovado_rh": {"por": pr.aprovado_rh_por, "em": str(pr.aprovado_rh_em or "")[:16]},
		"nota_entrevista": pr.nota_entrevista,
		"nota_plantoes": pr.nota_plantoes,
		"plantoes_avaliados": cint(pr.plantoes_avaliados),
		"motivo": pr.motivo,
		"employee": pr.funcionario,
		"clt": bool(cint(talentos.modalidade(pr.modalidade).clt)) if pr.modalidade else False,
	}


@frappe.whitelist()
def reativar(prestador: str) -> dict:
	"""Suspenso que regularizou (CREF novo, triagem limpa): volta ao Banco Ativo se as duas aprovações valem."""
	frappe.only_for(PAPEIS_RH)
	pr = _checar_prestador(prestador)
	if pr.situacao != c.SUSPENSO:
		frappe.throw(_("Só o suspenso pode ser reativado."))
	pr.db_set({"situacao": c.AGUARDANDO_APROVACAO, "motivo": None})
	return {"etapa": sincronizar_etapa(pr)}


# ------------------------------------------------------------------ completar cadastro (sem login, depois da entrevista)


@frappe.whitelist(allow_guest=True)
def dados_completar(t: str) -> dict:
	"""O que a página pede, pelo tipo da modalidade (PJ, Autônomo, CLT). Nunca devolve conta ou PIX salvos."""
	pr = _prestador_do_token(t)
	tipo = tipo_da_modalidade(pr)
	return {
		"nome": com.primeiro_nome(pr.nome),
		"empresa": _nome_da_empresa(pr.company),
		"tipo": tipo,
		"precisa_cnpj": tipo == tl.PJ,
		"pede_ctps": talentos.pede_ctps(pr.designation) and tipo in (tl.CLT, None),
		"pede_foto_cref": talentos.pede_cref(pr.designation) and not pr.get("cref_foto"),
		"aberto": pr.etapa in (tl.VALIDACAO, tl.BANCO_ATIVO) and pr.situacao != c.RECUSADO,
		"falta": falta_completar(pr) if pr.modalidade else [],
	}


CAMPOS_TEXTO_COMPLEMENTO = (
	"banco",
	"agencia",
	"conta",
	"pix",
	"endereco_logradouro",
	"endereco_numero",
	"endereco_cidade",
	"inscricao_municipal",
)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def completar(t: str, dados: str | dict) -> dict:
	"""Complemento depois da aprovação na entrevista, pelo tipo: PJ (CNPJ, razão, PIX), Autônomo (PIX, nascimento,
	endereço, dependentes, NIS), CLT (nascimento, endereço, PIS, CTPS). Professor sem foto do CREF envia aqui."""
	_limitar("completar", 10, 60 * 60)
	pr = _prestador_do_token(t)
	if pr.etapa not in (tl.VALIDACAO, tl.BANCO_ATIVO) or pr.situacao == c.RECUSADO:
		frappe.throw(_("Este cadastro não está aberto para completar."))
	d = json.loads(dados) if isinstance(dados, str) else dict(dados or {})
	tipo = tipo_da_modalidade(pr)
	pede_ctps = talentos.pede_ctps(pr.designation)
	pede_foto = talentos.pede_cref(pr.designation)
	conferir = {**dados_do_complemento(pr), **{k: v for k, v in d.items() if v not in (None, "")}}
	erros = tl.erros_do_complemento(conferir, tipo, pede_ctps, pede_foto_cref=pede_foto)
	if erros:
		frappe.throw("<br>".join(erros), title=_("Confira o cadastro"))
	with como_sistema():
		valores = {"complemento_em": now_datetime()}
		if tipo == tl.PJ:
			valores |= {
				"cnpj": somente_digitos(d.get("cnpj")) or pr.cnpj,
				"razao_social": str(d.get("razao_social") or pr.razao_social or "").strip(),
			}
		for campo in CAMPOS_TEXTO_COMPLEMENTO:
			if d.get(campo):
				valores[campo] = str(d[campo]).strip()[:140]
		if d.get("endereco_uf"):
			valores["endereco_uf"] = str(d["endereco_uf"]).strip().upper()[:2]
		if d.get("data_nascimento"):
			valores["data_nascimento"] = getdate(d["data_nascimento"])
		if d.get("nis"):
			valores["nis"] = somente_digitos(d["nis"])
		if d.get("dependentes_ir") not in (None, ""):
			valores["dependentes_ir"] = cint(d["dependentes_ir"])
		if d.get("ctps_pdf"):
			valores["ctps_pdf"] = _anexo(d["ctps_pdf"], "ctps", pr.name, "ctps_pdf")
		if d.get("foto_cref"):
			valores["cref_foto"] = _anexo(d["foto_cref"], "cref", pr.name, "cref_foto")
		pr.db_set(valores)
	frappe.db.commit()
	return {"ok": True}


# ------------------------------------------------------------------ CLT: ficha de admissão e vínculo pelo CPF


@frappe.whitelist()
def ficha_de_admissao(prestador: str) -> dict:
	"""Talento aprovado em modalidade CLT: PDF com os dados coletados para o RH cadastrar no Secullum (a origem dos
	cadastros). A importação seguinte liga o funcionário ao talento pelo CPF (`ligar_funcionario`)."""
	frappe.only_for(PAPEIS_RH)
	pr = _checar_prestador(prestador)
	if pr.situacao != c.APROVADO:
		frappe.throw(_("A ficha é do talento aprovado (Banco Ativo)."))
	from frappe.utils.pdf import get_pdf

	html = frappe.render_template(
		"hrms_secullum_brasil/templates/ficha_admissao.html",
		{
			"pr": pr,
			"empresa": _nome_da_empresa(pr.company),
			"cpf": f"{pr.cpf[:3]}.{pr.cpf[3:6]}.{pr.cpf[6:9]}-{pr.cpf[9:]}"
			if len(pr.cpf or "") == 11
			else pr.cpf,
			"modalidades_aula": [x for x in (pr.modalidades_aula or "").splitlines() if x],
			"gerado_em": now_datetime(),
			"gerado_por": frappe.utils.get_fullname(frappe.session.user),
		},
	)
	arquivo = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"ficha-admissao-{pr.name}.pdf",
			"attached_to_doctype": PRESTADOR,
			"attached_to_name": pr.name,
			"is_private": 1,
			"content": get_pdf(html),
		}
	).insert(ignore_permissions=True)
	pr.add_comment("Info", _("Ficha de admissão gerada para o cadastro no Secullum."))
	return {"file_url": arquivo.file_url}


def ligar_funcionario(doc, method=None) -> None:
	"""Hook do Employee (after_insert): o funcionário que veio do Secullum com o CPF de um talento fica ligado a ele
	(histórico de entrevista, notas e plantões)."""
	cpf = somente_digitos(doc.get("cpf"))
	if len(cpf) != 11:
		return
	for nome in frappe.get_all(
		PRESTADOR, filters={"cpf": cpf, "funcionario": ["is", "not set"]}, pluck="name"
	):
		frappe.db.set_value(PRESTADOR, nome, "funcionario", doc.name, update_modified=False)
		frappe.get_doc(PRESTADOR, nome).add_comment(
			"Info", _("Admitido: ligado ao funcionário {0}.").format(doc.name)
		)
