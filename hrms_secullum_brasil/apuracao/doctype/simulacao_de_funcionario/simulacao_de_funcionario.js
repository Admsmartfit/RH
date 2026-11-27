// docs/PRD-simulador-funcionario.md: os botões chamam apuracao/simulador.py; o roteiro vem do servidor.
const SIM_API = "hrms_secullum_brasil.apuracao.simulador";

frappe.ui.form.on("Simulacao de Funcionario", {
	refresh(frm) {
		if (frm.is_new()) {
			frm.set_intro(__("Informe quem vai participar e o celular, salve e clique em Iniciar."), "blue");
			return;
		}
		const chamar = (metodo, args = {}, aviso = null) =>
			frm.call({ method: `${SIM_API}.${metodo}`, args: { nome: frm.doc.name, ...args }, freeze: true, freeze_message: __("Simulando...") }).then(() => {
				if (aviso) frappe.show_alert({ message: aviso, indicator: "green" });
				frm.reload_doc();
			});
		const s = frm.doc.situacao;
		const passo = frm.doc.passo ?? -1;
		if (s === "Rascunho") {
			frm.add_custom_button(__("Iniciar"), () => chamar("iniciar", {}, __("Colaborador admitido."))).addClass("btn-primary");
		}
		if (s === "Em andamento" && passo < 8) {
			frm.add_custom_button(__("Avançar um dia"), () => chamar("avancar")).addClass("btn-primary");
		}
		if (s === "Em andamento" && passo >= 8) {
			frm.add_custom_button(__("Concluir (demissão e espelho)"), () => chamar("concluir", {}, __("Simulação concluída."))).addClass("btn-primary");
			frm.add_custom_button(__("Concluir sem o termo"), () =>
				frappe.confirm(__("Concluir sem o termo assinado?"), () => chamar("concluir", { forcar: 1 }))
			);
		}
		if (frm.doc.employee) {
			frm.add_custom_button(__("Gerar cartão ponto (Secullum)"), () => chamar("gerar_espelho", {}, __("Cartão gerado.")), __("Mais"));
		}
		if (["Rascunho", "Em andamento"].includes(s) && frm.doc.employee) {
			frm.add_custom_button(
				__("Encerrar simulação"),
				() => frappe.confirm(__("Encerrar agora? O colaborador simulado é demitido no último dia simulado."), () => chamar("encerrar")),
				__("Mais")
			);
		}
		frm.call({ method: `${SIM_API}.estado`, args: { nome: frm.doc.name } }).then(({ message: e }) => desenhar(frm, e));
	},
});

function desenhar(frm, e) {
	const esc = frappe.utils.escape_html;
	const tarefas = e.tarefas.length
		? e.tarefas.map((t) => `<li style="margin:4px 0">${t.feita ? "✅" : "⏳"} ${esc(t.texto)}</li>`).join("")
		: `<li>${__("Nada por enquanto: clique em Iniciar.")}</li>`;
	const atalhos = [];
	if (e.cpf) atalhos.push(`<b>${__("CPF")}:</b> ${esc(e.cpf)} · <b>${__("Nascimento")}:</b> ${esc(frappe.datetime.str_to_user(frm.doc.nascimento) || "")}`);
	if (e.link_aceite) atalhos.push(`<b>${__("Aceite do WhatsApp")}:</b> <a href="${esc(e.link_aceite)}" target="_blank">${esc(e.link_aceite)}</a>`);
	if (e.cartao) atalhos.push(`<a href="${esc(e.cartao)}" target="_blank">${__("Abrir o cartão ponto do colaborador no painel")}</a> · <a href="/ponto/termos" target="_blank">${__("Termos")}</a> · <a href="/ponto/inconsistencias" target="_blank">${__("Central de inconsistências")}</a>`);
	const roteiro = e.roteiro
		.map((p) => {
			const marca = p.indice === e.passo ? "▶" : p.feito ? "✔" : "·";
			const data = p.data ? ` (${frappe.datetime.str_to_user(p.data)})` : "";
			const batidas = p.batidas ? `<br><small>${__("Batidas")}: ${esc(p.batidas)}</small>` : "";
			return `<tr style="${p.indice === e.passo ? "background:var(--yellow-highlight-color, #fff7d6)" : ""}"><td style="width:24px">${marca}</td><td><b>${p.indice}. ${esc(p.titulo)}</b>${data}<br><small>${esc(p.acontece)}</small>${batidas}</td></tr>`;
		})
		.join("");
	frm.get_field("painel").$wrapper.html(`
		<div style="display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px">
			<div>
				<h5>${__("O que você faz")}</h5>
				<ul style="padding-left:18px">${tarefas}</ul>
				<p style="margin-top:8px">${atalhos.join("<br>")}</p>
			</div>
			<div>
				<h5>${__("Roteiro da semana")}</h5>
				<table class="table table-sm" style="font-size:12px">${roteiro}</table>
			</div>
		</div>`);
}
