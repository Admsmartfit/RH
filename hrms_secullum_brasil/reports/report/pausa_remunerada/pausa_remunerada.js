// Pausa remunerada (RH, 22/12/2026): minutos de pausa paga por colaborador no período (vai só na folha).
frappe.query_reports["Pausa Remunerada"] = {
	filters: [
		{ fieldname: "company", label: __("Empresa"), fieldtype: "Link", options: "Company", reqd: 1, default: frappe.defaults.get_user_default("Company") },
		{ fieldname: "de", label: __("De"), fieldtype: "Date", reqd: 1, default: frappe.datetime.month_start() },
		{ fieldname: "ate", label: __("Até"), fieldtype: "Date", reqd: 1, default: frappe.datetime.month_end() },
		{ fieldname: "employee", label: __("Colaborador"), fieldtype: "Link", options: "Employee" },
	],
};
