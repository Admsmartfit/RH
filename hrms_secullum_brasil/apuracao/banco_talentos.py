"""Banco de Talentos: cadastro pelo QR Code, funil (triagem → entrevista → validação → Banco Ativo) e plantões
(docs/PRD-substituicoes.md, Seção 6; docs/PRD-banco-talentos-v2.md).

- O QR Code da unidade abre `/ponto/talentos?u=<assinatura da unidade>` (página sem login, wizard de 3 passos). O
  cadastro grava o `Prestador Eventual` ("Aguardando código", etapa Triagem), os anexos **privados** e manda um código
  de 6 dígitos ao celular. Com o código, nasce o `Aceite de Credenciamento` (imutável) e começa a triagem: automática
  quando o serviço estiver ligado (`apuracao/triagem.py`); senão, o RH libera.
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
import secrets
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


def _erros_do_wizard(d: dict) -> list[str]:
	"""Os três passos do wizard (engine/talentos.py), com o que o cargo pede."""
	hoje = getdate(today())
	cargo = d.get("cargo")
	if cargo and not frappe.db.exists("Designation", cargo):
		return [_("Cargo inválido.")]
	pede = talentos.pede_cref(cargo) if cargo else False
	erros = []
	for passo in (1, 2, 3):
		erros += tl.erros_do_passo(passo, d, pede, hoje)
	return erros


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
	"""Fim do wizard (3 passos): grava o cadastro (ou refaz o da mesma pessoa na unidade, que volta à triagem) e manda
	o código ao celular. CNPJ e conta ficam para o "completar cadastro", depois da entrevista."""
	limite = cint(talentos.cfg().get("limite_ip")) or 10
	_limitar("cadastrar", limite, 60 * 60)

	company = _unidade(u)
	d = json.loads(dados) if isinstance(dados, str) else dict(dados or {})
	d["turnos"] = _lista(d.get("turnos"))
	d["modalidades_aula"] = _lista(d.get("modalidades_aula"))
	if d.get("cref_validade"):
		d["cref_validade"] = getdate(d["cref_validade"])
	if not versao_vigente():
		frappe.throw(_("O cadastro ainda não está aberto nesta unidade: fale com o gestor."))
	erros = _erros_do_wizard(d)
	if erros:
		frappe.throw("<br>".join(erros), title=_("Confira o cadastro"))
	cpf = somente_digitos(d["cpf"])
	_barrar_recandidatura(cpf)
	pede = talentos.pede_cref(d["cargo"])
	with como_sistema():
		nome = frappe.db.get_value(PRESTADOR, {"cpf": cpf, "company": company})
		pr = frappe.get_doc(PRESTADOR, nome) if nome else frappe.new_doc(PRESTADOR)
		pr.update(
			{
				"nome": str(d["nome"]).strip(),
				"company": company,
				"cpf": cpf,
				"celular": somente_digitos(d["celular"]),
				"email": (d.get("email") or "").strip() or None,
				"cep": somente_digitos(d.get("cep")) or None,
				"bairro": (d.get("bairro") or "").strip() or None,
				"designation": d["cargo"],
				"cref_numero": str(d.get("cref_numero") or "").strip() if pede else None,
				"cref_validade": d.get("cref_validade") if pede else None,
				"modalidades_aula": "\n".join(d["modalidades_aula"]) if pede else None,
				"turnos": ", ".join(t for t in d["turnos"] if t in tl.TURNOS),
				"plantao_total": 1 if d.get("plantao_total") else 0,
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
		)
		pr.flags.ignore_permissions = True
		pr.save()
		anexos = {}
		if pede and d.get("foto_cref"):
			anexos["cref_foto"] = _anexo(d.get("foto_cref"), "cref", pr.name, "cref_foto")
		if d.get("comprovante_endereco"):
			anexos["comprovante_endereco"] = _anexo(
				d.get("comprovante_endereco"), "endereco", pr.name, "comprovante_endereco"
			)
		if anexos:
			pr.db_set(anexos)
		enviado = _mandar_codigo(pr)
	frappe.db.commit()
	return {"t": _token_do_cadastro(pr.name), "enviado": enviado, "celular": f"(**) *****-{pr.celular[-4:]}"}


def _hash_codigo(nome: str, codigo: str) -> str:
	return hmac.new(_chave(), f"{nome}:{codigo}".encode(), hashlib.sha256).hexdigest()


def _mandar_codigo(pr) -> bool:
	codigo = f"{secrets.randbelow(10**6):06d}"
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
	if pr.situacao != c.AGUARDANDO_CODIGO:
		frappe.throw(_("Este cadastro já foi confirmado."))
	with como_sistema():
		enviado = _mandar_codigo(pr)
	frappe.db.commit()
	return {"enviado": enviado}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def confirmar(t: str, codigo: str) -> dict:
	"""Passo 2: o código confirma o celular; o aceite do termo fica registrado e o cadastro vai para aprovação."""
	_limitar("confirmar", 10, 15 * 60)
	pr = _prestador_do_token(t)
	if pr.situacao != c.AGUARDANDO_CODIGO:
		frappe.throw(_("Este cadastro já foi confirmado."))
	valido = pr.codigo_hash and hmac.compare_digest(
		pr.codigo_hash, _hash_codigo(pr.name, str(codigo or "").strip())
	)
	if not valido or not pr.codigo_expira or now_datetime() > get_datetime(pr.codigo_expira):
		frappe.throw(_("Código inválido ou vencido: peça outro."))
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

		triagem.iniciar(pr.name)
	frappe.db.commit()
	return {"situacao": c.AGUARDANDO_APROVACAO}


# ------------------------------------------------------------------ homologação (gestor da unidade e RH)


def _checar_prestador(nome: str):
	frappe.only_for(PAPEIS)
	pr = frappe.get_doc(PRESTADOR, nome)
	_checar_empresa(pr.company)
	return pr


@frappe.whitelist()
def lista(company: str | None = None, situacao: str | None = None) -> list[dict]:
	"""Fila e cadastro do Banco de Talentos (sem documentos nem dados bancários)."""
	frappe.only_for(PAPEIS)
	from hrms_secullum_brasil.apuracao.cockpit_escala import empresas_da_escala

	filtros = {}
	if company:
		_checar_empresa(company)
		filtros["company"] = ["in", empresas_da_escala(company)]
	if situacao:
		filtros["situacao"] = situacao
	p = parametros()
	hoje = getdate(today())
	saida = []
	from hrms_secullum_brasil.apuracao.cobertura import _plantoes_no_mes, travas_prestador

	for pr in frappe.get_all(PRESTADOR, filters=filtros, pluck="name", order_by="modified desc"):
		doc = frappe.get_doc(PRESTADOR, pr)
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
				"plantoes_mes": _plantoes_no_mes(doc.name, hoje),
				"limite": p.max_plantoes_mes,
				"travas": travas_prestador(doc, hoje, p) if doc.situacao == c.APROVADO else [],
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


def link_completar(pr) -> str:
	return get_url(f"/ponto/talentos-completar?t={_token_do_cadastro(pr.name)}")


def falta_completar(pr) -> list[str]:
	return tl.erros_do_complemento(
		{
			"cnpj": pr.cnpj,
			"razao_social": pr.razao_social,
			"pix": pr.pix,
			"banco": pr.banco,
			"agencia": pr.agencia,
			"conta": pr.conta,
			"ctps_pdf": pr.get("ctps_pdf"),
		},
		talentos.exige_cnpj(pr) if pr.modalidade else False,
		talentos.pede_ctps(pr.designation),
	)


@frappe.whitelist()
def definir_modalidade(prestador: str, modalidade: str) -> dict:
	"""RH escolhe a modalidade (Validação). Bloqueio por cargo (MEI x professor) e restrita só para o administrador.
	Se faltar algo (CNPJ, conta, CTPS), o candidato recebe o link "Complete seu cadastro"."""
	frappe.only_for(PAPEIS_RH)
	pr = _checar_prestador(prestador)
	m = talentos.modalidade(modalidade)
	if m is None or not cint(m.ativa):
		frappe.throw(_("Modalidade inválida."))
	if not tl.modalidade_visivel(bool(cint(m.restrita)), talentos.e_administrador()):
		frappe.throw(_("Só o administrador pode escolher esta modalidade."), frappe.PermissionError)
	if talentos.bloqueada(m, pr.designation):
		frappe.throw(_("A modalidade {0} está bloqueada para o cargo {1}.").format(m.name, pr.designation))
	pr.db_set("modalidade", m.name)
	faltando = falta_completar(pr)
	if faltando:
		_mensagem(
			pr,
			tl.texto_completar_cadastro(com.primeiro_nome(pr.nome), link_completar(pr)),
			chave=f"TALC:{pr.name}:{m.name}",
		)
	return {"modalidade": m.name, "falta": faltando}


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


def _cartao(pr, agendas: dict) -> dict:
	agenda = agendas.get(pr.name)
	return {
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
		filtros["company"] = ["in", empresas_da_escala(company)]
	if designation:
		filtros["designation"] = designation
	if modalidade:
		filtros["modalidade"] = modalidade
	linhas = frappe.get_all(
		PRESTADOR, filters=filtros, fields=list(CAMPOS_FUNIL), order_by="modified desc", limit=1000
	)
	if not talentos.e_administrador():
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
	cartoes = [_cartao(x, agendas) for x in linhas]
	return {
		"colunas": [{"nome": col, "itens": [x for x in cartoes if x["etapa"] == col]} for col in tl.COLUNAS],
		"fora": [x for x in cartoes if x["etapa"] in (tl.RECUSADO, tl.SUSPENSO)],
		"modalidades": [m["nome"] for m in talentos.modalidades_para(None)],
		"cargos": sorted({x.designation for x in linhas if x.designation}),
		"rh": bool(set(PAPEIS_RH) & set(frappe.get_roles())) or frappe.session.user == "Administrator",
	}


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
	pr = _prestador_do_token(t)
	return {
		"nome": com.primeiro_nome(pr.nome),
		"empresa": _nome_da_empresa(pr.company),
		"precisa_cnpj": bool(pr.modalidade) and talentos.exige_cnpj(pr),
		"pede_ctps": talentos.pede_ctps(pr.designation),
		"aberto": pr.etapa in (tl.VALIDACAO, tl.BANCO_ATIVO) and pr.situacao != c.RECUSADO,
		"falta": falta_completar(pr) if pr.modalidade else [],
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def completar(t: str, dados: str | dict) -> dict:
	"""CNPJ, razão social e conta (PJ) e o PDF da CTPS (quando o cargo pede). Só depois da aprovação na entrevista."""
	_limitar("completar", 10, 60 * 60)
	pr = _prestador_do_token(t)
	if pr.etapa not in (tl.VALIDACAO, tl.BANCO_ATIVO) or pr.situacao == c.RECUSADO:
		frappe.throw(_("Este cadastro não está aberto para completar."))
	d = json.loads(dados) if isinstance(dados, str) else dict(dados or {})
	precisa_cnpj = bool(pr.modalidade) and talentos.exige_cnpj(pr)
	pede_ctps = talentos.pede_ctps(pr.designation)
	conferir = {**d, "ctps_pdf": d.get("ctps_pdf") or pr.get("ctps_pdf")}
	erros = tl.erros_do_complemento(conferir, precisa_cnpj, pede_ctps)
	if erros:
		frappe.throw("<br>".join(erros), title=_("Confira o cadastro"))
	with como_sistema():
		valores = {"complemento_em": now_datetime()}
		if precisa_cnpj:
			valores |= {
				"cnpj": somente_digitos(d.get("cnpj")),
				"razao_social": str(d.get("razao_social") or "").strip(),
			}
		for campo in ("banco", "agencia", "conta", "pix"):
			if d.get(campo):
				valores[campo] = str(d[campo]).strip()
		if d.get("ctps_pdf"):
			valores["ctps_pdf"] = _anexo(d["ctps_pdf"], "ctps", pr.name, "ctps_pdf")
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
