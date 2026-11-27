// docs/PRD-rpa-autonomos.md: o financeiro programa e baixa o PIX pelo Desk; o RH também pelo painel (Banco de
// Talentos → Pagamentos). As regras ficam no servidor (apuracao/rpa.py).
const RPA_API = "hrms_secullum_brasil.apuracao.rpa";

frappe.ui.form.on("Recibo de Pagamento Autonomo", {
	refresh(frm) {
		const s = frm.doc.situacao;
		const recarregar = () => frm.reload_doc();
		if (frm.doc.aviso) frm.dashboard.set_headline_alert(frappe.utils.escape_html(frm.doc.aviso), "orange");
		if (["Prévia", "Aguardando pagamento"].includes(s)) {
			frm.add_custom_button(__("Programar pagamento"), () =>
				frappe.prompt(
					{ fieldname: "data", fieldtype: "Date", label: __("Data prevista do PIX"), reqd: 1, default: frappe.datetime.get_today() },
					(v) =>
						frm.call({ method: `${RPA_API}.programar`, args: { rpa: frm.doc.name, data_prevista: v.data }, freeze: true }).then(({ message: m }) => {
							frappe.msgprint({
								title: __("Valor do PIX"),
								message: __("Pagar R$ {0}. PIX: {1} {2}", [format_currency(m.liquido), frappe.utils.escape_html(m.pix || ""), frappe.utils.escape_html([m.banco, m.agencia, m.conta].filter(Boolean).join(" / "))]),
							});
							recarregar();
						})
				)
			);
			frm.add_custom_button(__("Cancelar"), () =>
				frappe.confirm(__("Cancelar este RPA? Os plantões voltam para consolidar."), () =>
					frm.call({ method: `${RPA_API}.cancelar`, args: { rpa: frm.doc.name } }).then(({ message }) =>
						message === "Excluído" ? frappe.set_route("List", frm.doctype) : recarregar()
					)
				)
			);
		}
		if (s === "Aguardando pagamento") {
			frm.add_custom_button(__("Baixar pagamento"), () =>
				frappe.prompt(
					[
						{ fieldname: "data", fieldtype: "Date", label: __("Data do PIX"), reqd: 1, default: frappe.datetime.get_today() },
						{ fieldname: "comprovante", fieldtype: "Attach", label: __("Comprovante do PIX (opcional)") },
					],
					(v) =>
						frm.call({ method: `${RPA_API}.baixar`, args: { rpa: frm.doc.name, data_pagamento: v.data, comprovante: v.comprovante }, freeze: true }).then(({ message: m }) => {
							frappe.show_alert({ message: __("RPA nº {0} pago.", [m.numero]), indicator: "green" });
							recarregar();
						}),
					__("Baixar pagamento")
				)
			).addClass("btn-primary");
		}
		if (s === "Pago") {
			frm.add_custom_button(__("Reenviar recibo e dossiê"), () =>
				frm.call({ method: `${RPA_API}.reenviar_documentos`, args: { rpa: frm.doc.name }, freeze: true }).then(({ message }) => frappe.show_alert(message))
			);
			if (frappe.user.has_role(["RH Ponto", "System Manager"])) {
				frm.add_custom_button(__("Estornar"), () =>
					frappe.prompt({ fieldname: "motivo", fieldtype: "Small Text", label: __("Motivo do estorno"), reqd: 1 }, (v) =>
						frm.call({ method: `${RPA_API}.estornar`, args: { rpa: frm.doc.name, motivo: v.motivo } }).then(recarregar)
					)
				);
			}
		}
	},
});
