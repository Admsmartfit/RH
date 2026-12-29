frappe.ui.form.on("Configuracao Sistema Gestao", {
	refresh(frm) {
		frm.add_custom_button(__("Testar conexão"), () =>
			frappe.call("hrms_secullum_brasil.payroll_handoff.envio_gestao.testar_conexao").then((r) =>
				frappe.msgprint(r.message),
			),
		);
		frm.add_custom_button(__("Enviar agora"), () =>
			frappe.call("hrms_secullum_brasil.payroll_handoff.envio_gestao.enviar_agora").then((r) => {
				frappe.msgprint(r.message);
				frm.reload_doc();
			}),
		);
	},
});
