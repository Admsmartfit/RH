"""Casos de teste do envio ao Secullum, um a um, com qualquer funcionário (docs/PRD-sincronizacao-secullum.md,
seção 10). Não há banco de homologação: o RH abre o caso, vê a prévia, envia, confere na tela do Secullum, marca
"Ficou certo/errado" com o print e desfaz quando o caso pede.
"""

import json
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, getdate, now_datetime

from hrms_secullum_brasil.ingestion import envios_secullum as envios
from hrms_secullum_brasil.ingestion import sincronizacao as fila
from hrms_secullum_brasil.integrations.secullum import sincronizacao as s

CASO = "Caso de Teste Secullum"
AFASTAMENTO_TESTE = ("L-GALA", 3)  # casamento: 3 dias
ATESTADO_TESTE = ("ATESTAD", 1)  # atestado de 1 dia (RH, 27/11/2026)


def _onde_conferir(caso: s.CasoDeTeste, doc) -> list[str]:
	if caso.tipo == s.ESTRUTURA:
		return [
			"Secullum → Cadastros → Estruturas: abra a estrutura da empresa e veja responsáveis e funcionários."
		]
	nome = doc.employee_name or doc.employee or "—"
	dia = getdate(doc.data).strftime("%d/%m/%Y") if doc.data else "—"
	return [f"Secullum → Movimentações → Cartão Ponto → {nome} → período com o dia {dia}."]


def preparar(doc) -> None:
	"""Preenche o que o caso testa, a prévia do envio e o passo a passo da conferência."""
	caso = s.POR_CODIGO[doc.caso]
	doc.tipo, doc.descricao = caso.tipo, caso.descricao
	if (
		caso.precisa_colaborador
		and caso.tipo not in (s.HORARIO_FUNCIONARIO, s.CARTAO)
		and not (doc.employee and doc.data)
	):
		frappe.throw(_("Escolha o colaborador e o dia do teste."))
	passos = _onde_conferir(caso, doc)
	passos.append(f"O esperado: {caso.esperado}.")
	if not caso.envia:
		passos.insert(0, _("Este caso não envia nada pelo programa: faça a ação no fluxo normal e confira."))
	passos.append(_('Marque "Ficou certo" ou "Ficou errado" e anexe o print da tela.'))
	doc.o_que_conferir = "\n".join(f"{i}. {p}" for i, p in enumerate(passos, start=1))
	doc.previa = json.dumps([o.como_dict() for o in _operacoes(doc, caso)], ensure_ascii=False, indent=1)


def _afastamento_do_caso(codigo: str) -> tuple[str, int]:
	return ATESTADO_TESTE if codigo == "T-A3" else AFASTAMENTO_TESTE


def _operacoes(doc, caso: s.CasoDeTeste) -> list[s.Operacao]:
	"""Só para a prévia (o envio de verdade usa as funções de envios_secullum, as mesmas da produção)."""
	if not caso.envia:
		return []
	cpf = fila.cpf_de(doc.employee) if doc.employee else ""
	dia = getdate(doc.data) if doc.data else None
	codigo = doc.caso
	if codigo in ("T-F1", "T-F4", "T-F5"):
		return s.op_justificativa_dia(cpf, dia, "FOLGA")
	if codigo == "T-F2":
		return s.op_justificativa_dia(cpf, dia, "FOLGA", 1)
	if codigo == "T-F3":
		return s.op_retirar_justificativa_dia(cpf, dia, "Teste: desfazer a folga")
	if codigo in ("T-A1", "T-A3"):
		nome, dias = _afastamento_do_caso(codigo)
		return [s.op_afastamento(cpf, dia, dia + timedelta(days=dias - 1), nome, "Teste")]
	if codigo == "T-A2":
		return [s.op_retirar_afastamento(cpf, dia, dia + timedelta(days=AFASTAMENTO_TESTE[1] - 1))]
	return []  # T-E1: montada na hora (gestores e ativos da empresa do colaborador)


def _enviar_caso(doc) -> str | None:
	codigo, dia = doc.caso, getdate(doc.data) if doc.data else None
	if codigo in ("T-F1", "T-F4", "T-F5"):
		return envios.folga(doc.employee, dia, caso=doc.name)
	if codigo == "T-F2":
		return envios.folga(doc.employee, dia, caso=doc.name, grupos=1)
	if codigo == "T-F3":
		return envios.folga(doc.employee, dia, desfazer=True, caso=doc.name)
	if codigo in ("T-A1", "T-A2", "T-A3"):
		nome, dias = _afastamento_do_caso(codigo)
		fim = dia + timedelta(days=dias - 1)
		cpf = fila.cpf_de(doc.employee)
		desfazer = codigo == "T-A2"
		op = (
			s.op_retirar_afastamento(cpf, dia, fim)
			if desfazer
			else s.op_afastamento(cpf, dia, fim, nome, "Teste")
		)
		return fila.agendar(
			s.AFASTAMENTO,
			[op],
			descricao=f"{'Retirar' if desfazer else 'Afastamento'} {nome} (teste)",
			chave=f"{s.AFASTAMENTO}|{doc.employee}|{dia}|{fim}",
			employee=doc.employee,
			data=dia,
			data_fim=fim,
			desfazer=desfazer,
			caso=doc.name,
			agora=True,
		)
	if codigo == "T-E1":
		company = frappe.db.get_value("Employee", doc.employee, "company") if doc.employee else None
		if not company:
			frappe.throw(_("Escolha um colaborador da empresa cuja estrutura será enviada."))
		return envios.estrutura(company, caso=doc.name)
	return None


@frappe.whitelist()
def enviar(caso: str) -> dict:
	frappe.only_for(fila.PAPEIS)
	doc = frappe.get_doc(CASO, caso)
	definicao = s.POR_CODIGO[doc.caso]
	if not definicao.envia:
		frappe.throw(_("Este caso não envia nada pelo programa: confira e marque o resultado."))
	if doc.situacao not in ("Aberto", "Enviado"):
		frappe.throw(_("O caso já foi avaliado."))
	if not cint(frappe.db.get_single_value("Configuracao Secullum", "ativo")):
		frappe.throw(_("Ative a integração com o Secullum."))
	envio = _enviar_caso(doc)
	if not envio:
		frappe.throw(_("Nada foi enviado (já estava igual no Secullum ou faltam dados do caso)."))
	e = frappe.db.get_value(fila.ENVIO, envio, ["situacao", "resposta", "antes"], as_dict=True)
	leitura = {"situacao": e.situacao, "resposta": e.resposta}
	resposta = e.resposta
	doc.db_set(
		{
			"envio": envio,
			"situacao": "Enviado",
			"leitura": json.dumps(leitura, ensure_ascii=False, indent=1),
		}
	)
	return {"envio": envio, "situacao": e.situacao, "resposta": resposta}


@frappe.whitelist()
def desfazer(caso: str) -> dict:
	"""Volta o Secullum ao que estava antes do envio do caso (justificativa do dia, afastamento)."""
	frappe.only_for(fila.PAPEIS)
	doc = frappe.get_doc(CASO, caso)
	if not doc.envio:
		frappe.throw(_("Nada foi enviado neste caso."))
	envio = frappe.get_doc(fila.ENVIO, doc.envio)
	dia = getdate(envio.data) if envio.data else None
	if envio.tipo == s.FOLGA_ESCALA:
		nome = envios.folga(doc.employee, dia, desfazer=not envio.desfazer, caso=doc.name)
	elif envio.tipo == s.AFASTAMENTO:
		fim = getdate(envio.data_fim or envio.data)
		nome = fila.agendar(
			s.AFASTAMENTO,
			[s.op_retirar_afastamento(fila.cpf_de(doc.employee), dia, fim)],
			descricao=f"Desfazer {envio.descricao}"[:140],
			chave=f"{s.AFASTAMENTO}|{doc.employee}|{dia}|{fim}",
			employee=doc.employee,
			data=dia,
			data_fim=fim,
			desfazer=True,
			caso=doc.name,
			agora=True,
		)
	else:
		frappe.throw(_("Este tipo não tem desfazer automático: ajuste na tela do Secullum."))
	e = frappe.db.get_value(fila.ENVIO, nome, ["situacao", "resposta"], as_dict=True)
	doc.db_set("envio_desfazer", nome)
	return {"envio": nome, "situacao": e.situacao, "resposta": e.resposta}


@frappe.whitelist()
def avaliar(caso: str, resultado: str, observacao: str | None = None) -> str:
	"""RH conferiu na tela: "Ficou certo" (Aprovado) ou "Ficou errado" (Reprovado). Exige o print."""
	frappe.only_for(fila.PAPEIS)
	if resultado not in ("Ficou certo", "Ficou errado"):
		frappe.throw(_("Resultado inválido."))
	doc = frappe.get_doc(CASO, caso)
	if not doc.evidencia:
		frappe.throw(_("Anexe o print da tela do Secullum antes de marcar o resultado."))
	definicao = s.POR_CODIGO[doc.caso]
	if resultado == "Ficou certo" and definicao.envia and doc.envio:
		situacao = frappe.db.get_value(fila.ENVIO, doc.envio, "situacao")
		esperado_cancelado = doc.caso == "T-F4"
		if situacao in ("Erro", "Divergente") or (situacao == "Cancelado") != esperado_cancelado:
			frappe.throw(
				_(
					"O programa leu o Secullum e o envio ficou {0}: confira de novo ou marque Ficou errado."
				).format(situacao)
			)
	doc.db_set(
		{
			"resultado": resultado,
			"observacao": observacao or doc.observacao,
			"situacao": "Aprovado" if resultado == "Ficou certo" else "Reprovado",
			"avaliado_por": frappe.session.user,
			"avaliado_em": now_datetime(),
		}
	)
	return doc.situacao


@frappe.whitelist()
def matriz() -> list[dict]:
	"""Matriz de cobertura: cada caso do catálogo com o último resultado."""
	frappe.only_for(fila.PAPEIS)
	ultimos = {}
	for c in frappe.get_all(
		CASO, fields=["name", "caso", "situacao", "employee_name", "data"], order_by="creation asc"
	):
		ultimos[c.caso] = c
	return [
		{
			"caso": c.codigo,
			"tipo": s.NOMES_TIPOS[c.tipo],
			"descricao": c.descricao,
			"obrigatorio": c.obrigatorio,
			"situacao": (ultimos.get(c.codigo) or {}).get("situacao") or "Sem teste",
			"ultimo": (ultimos.get(c.codigo) or {}).get("name"),
		}
		for c in s.CATALOGO
	]
