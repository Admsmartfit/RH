"""Triagem automática do Banco de Talentos (docs/PRD-banco-talentos-v2.md, RF-02).

O serviço externo ainda vai ser escolhido pelo RH: aqui fica só o contrato (cliente puro em
`integrations/triagem/client.py`). Com a triagem desligada (padrão), o candidato fica em "triagem manual" e o RH
libera (`banco_talentos.liberar_triagem`). Ligada: depois do código no celular, um job em fila consulta o serviço; só
OK libera sozinho; Alerta e Grave ficam para o RH; Grave de quem já está no Banco Ativo suspende. A revalidação do
Banco Ativo roda todo dia para quem passou de `revalidar_dias` (30).
O programa guarda só o resultado por item; "Não consultado" nunca reprova.
"""

import json
from datetime import timedelta

import frappe
from frappe.utils import cint, get_datetime, now_datetime

from hrms_secullum_brasil.apuracao import talentos
from hrms_secullum_brasil.engine import talentos as tl
from hrms_secullum_brasil.engine.documentos import somente_digitos
from hrms_secullum_brasil.integrations.triagem.client import (
	MockTriagemClient,
	Pedido,
	TriagemClient,
	TriagemError,
)

PRESTADOR = "Prestador Eventual"


def ligada() -> bool:
	return bool(cint(talentos.cfg().get("triagem_ligada")))


def cliente():
	cfg = talentos.cfg()
	if frappe.flags.triagem_mock is not None:
		return frappe.flags.triagem_mock
	if cint(cfg.get("triagem_mock")):
		return MockTriagemClient()
	return TriagemClient(
		cfg.get("triagem_url"), cfg.get_password("triagem_token", raise_exception=False) or ""
	)


def iniciar(prestador: str) -> None:
	"""Chamado depois do código no celular: com a triagem ligada, consulta em fila."""
	if not ligada():
		return
	if frappe.flags.in_test or frappe.in_test:
		executar(prestador)
		return
	frappe.enqueue(
		"hrms_secullum_brasil.apuracao.triagem.executar",
		queue="short",
		prestador=prestador,
		enqueue_after_commit=True,
	)


def pedido(pr) -> Pedido:
	return Pedido(
		cpf=somente_digitos(pr.cpf),
		cnpj=somente_digitos(pr.cnpj) or None,
		cref=pr.cref_numero if talentos.pede_cref(pr.designation) else None,
		antecedentes=talentos.antecedentes(pr.designation),
	)


def executar(prestador: str) -> str | None:
	pr = frappe.get_doc(PRESTADOR, prestador)
	try:
		resultado = cliente().consultar(pedido(pr))
	except TriagemError as erro:
		pr.add_comment("Info", f"Triagem automática não respondeu: {erro}. Fica para a triagem manual.")
		return None
	geral = tl.resultado_da_triagem(resultado.itens)
	valores = {
		"triagem_itens": json.dumps(
			{"itens": resultado.itens, "detalhes": resultado.detalhes}, ensure_ascii=False
		),
		"triagem_resultado": geral,
		"triagem_em": now_datetime(),
	}
	if tl.triagem_libera(resultado.itens):
		valores["triagem_liberada"] = 1
	pr.db_set(valores)
	from hrms_secullum_brasil.apuracao import banco_talentos as bt
	from hrms_secullum_brasil.engine import cobertura as c

	if geral == tl.GRAVE and pr.situacao == c.APROVADO:
		pr.db_set({"situacao": c.SUSPENSO, "etapa": tl.SUSPENSO, "motivo": "triagem com alerta grave"})
	else:
		bt.sincronizar_etapa(pr)
	return geral


def revalidar() -> int:
	"""Job diário: o Banco Ativo é consultado de novo a cada `revalidar_dias` (30)."""
	if not ligada():
		return 0
	from hrms_secullum_brasil.engine import cobertura as c

	dias = cint(talentos.cfg().get("revalidar_dias")) or 30
	limite = now_datetime() - timedelta(days=dias)
	n = 0
	for x in frappe.get_all(PRESTADOR, filters={"situacao": c.APROVADO}, fields=["name", "triagem_em"]):
		if x.triagem_em and get_datetime(x.triagem_em) > limite:
			continue
		try:
			executar(x.name)
			frappe.db.commit()
			n += 1
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"Triagem: revalidar {x.name}")
	return n
