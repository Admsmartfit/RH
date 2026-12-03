import frappe


def run():
	for t in frappe.db.sql(
		"""select t.name,t.employee,t.status,t.inicio,t.fim,t.creation from `tabTermo de Ocorrencias` t join tabCompany c on c.name=t.company where c.simulacao=1 order by t.creation desc limit 2""",
		as_dict=1,
	):
		print(t)
		for i in frappe.get_all(
			"Item do Termo de Ocorrencias",
			filters={"parent": t.name},
			fields=["data", "ocorrencias", "proposta", "inconsistencias"],
			order_by="data",
		):
			print("  ", i.data, i.ocorrencias, "|", i.proposta)
		for r in frappe.db.sql(
			"""select d.data,d.tela,d.opcao,d.situacao,d.pedido,d.explicacao,p.confirmado_em from `tabResposta WhatsApp Ponto Dia` d join `tabResposta WhatsApp Ponto` p on p.name=d.parent where p.employee=%s""",
			t.employee,
			as_dict=1,
		):
			print("  R", r)
