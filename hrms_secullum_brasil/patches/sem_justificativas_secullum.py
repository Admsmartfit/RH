"""RH, 27/11/2026: o programa não cria justificativas no Secullum e as licenças vão como afastamento. As travas dos
envios retirados (cadastro de justificativas, licenças do dia e AT/FT do horista) ficam em Bloqueado, e os envios
desses tipos que ainda estavam na fila são cancelados."""

import frappe

TRAVAS = ("envio_justificativas", "envio_licencas", "envio_horista")
TIPOS = ("justificativa_cadastro", "justificativa_dia", "horista")


def execute():
	config = "Configuracao Secullum"
	for campo in TRAVAS:
		if frappe.db.get_single_value(config, campo) not in (None, "", "Bloqueado"):
			frappe.db.set_single_value(config, campo, "Bloqueado")
	if frappe.db.table_exists("Envio Secullum"):
		frappe.db.sql(
			"""update `tabEnvio Secullum` set situacao = 'Cancelado',
			resposta = 'Envio retirado do programa (RH, 27/11/2026).'
			where tipo in %(tipos)s and situacao in ('Na fila', 'Erro', 'Bloqueado')""",
			{"tipos": TIPOS},
		)
