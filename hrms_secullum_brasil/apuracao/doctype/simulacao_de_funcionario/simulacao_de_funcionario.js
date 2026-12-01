// docs/PRD-simulador-funcionario.md: os botões chamam apuracao/simulador.py; o roteiro vem do servidor.
const SIM_API = "hrms_secullum_brasil.apuracao.simulador";

// lista do Roteiro com o nome e o número de passos; abaixo do campo, o resumo do escolhido (01/12/2026)
function mostrarRoteiros(frm) {
	const aplicar = (lista) => {
		frm.__sim_roteiros = lista;
		frm.set_df_property(
			"roteiro",
			"options",
			lista.map((r) => ({ value: r.chave, label: `${r.titulo} (${r.passos - 1} passos)` }))
		);
		const r = lista.find((x) => x.chave === frm.doc.roteiro);
		frm.set_df_property("roteiro", "description", r ? r.resumo : "");
	};
	if (frm.__sim_roteiros) return aplicar(frm.__sim_roteiros);
	frappe.call({ method: `${SIM_API}.roteiros` }).then(({ message }) => aplicar(message || []));
}

frappe.ui.form.on("Simulacao de Funcionario", {
	roteiro(frm) {
		mostrarRoteiros(frm);
	},
	refresh(frm) {
		mostrarRoteiros(frm);
		frm.toggle_enable("roteiro", frm.is_new() || frm.doc.situacao === "Rascunho");
		if (frm.is_new()) {
			frm.set_intro(
				__("Escolha o roteiro (cada um é um tipo de funcionário; o Completo junta tudo do mensalista num mês), informe quem vai participar e o celular, salve e clique em Iniciar."),
				"blue"
			);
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
		const ultimo = frm.__sim_ultimo ?? 8;
		if (s === "Em andamento" && passo < ultimo) {
			frm.add_custom_button(__("Avançar"), () => chamar("avancar")).addClass("btn-primary");
		}
		if (s === "Em andamento" && passo >= ultimo) {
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
		frm.call({ method: `${SIM_API}.estado`, args: { nome: frm.doc.name } }).then(({ message: e }) => {
			if (frm.__sim_ultimo !== e.ultimo) {
				frm.__sim_ultimo = e.ultimo;
				frm.refresh(); // os botões dependem do tamanho do roteiro
				return;
			}
			desenhar(frm, e);
		});
	},
});

function desenhar(frm, e) {
	const esc = frappe.utils.escape_html;
	const tarefas = e.tarefas.length
		? e.tarefas
				.map((t) => {
					const botao = t.manual && !t.feita ? ` <button class="btn btn-xs btn-default sim-manual" data-id="${esc(t.id)}">${__("Marquei como feita")}</button>` : "";
					return `<li style="margin:4px 0">${t.feita ? "✅" : "⏳"} <small>(${t.passo})</small> ${esc(t.texto)}${botao}</li>`;
				})
				.join("")
		: `<li>${__("Nada por enquanto: clique em Iniciar.")}</li>`;
	const atalhos = [];
	if (e.cpf) atalhos.push(`<b>${__("CPF")}:</b> ${esc(e.cpf)} · <b>${__("Nascimento")}:</b> ${esc(frappe.datetime.str_to_user(frm.doc.nascimento) || "")}`);
	if (e.link_aceite) atalhos.push(`<b>${__("Aceite do WhatsApp")}:</b> <a href="${esc(e.link_aceite)}" target="_blank">${esc(e.link_aceite)}</a>`);
	if (e.cartao) atalhos.push(`<a href="${esc(e.cartao)}" target="_blank">${__("Abrir o cartão ponto do colaborador no painel")}</a> · <a href="/ponto/termos" target="_blank">${__("Termos")}</a> · <a href="/ponto/inconsistencias" target="_blank">${__("Central de inconsistências")}</a>`);
	const roteiro = e.passos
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
				<h5>${__("Roteiro")}: ${esc(e.roteiro.titulo)}</h5>
				<p style="font-size:12px">${esc(e.roteiro.resumo)}</p>
				<table class="table table-sm" style="font-size:12px">${roteiro}</table>
			</div>
		</div>`);
	frm.get_field("painel").$wrapper.find(".sim-manual").on("click", function () {
		frm.call({ method: `${SIM_API}.marcar_manual`, args: { nome: frm.doc.name, tarefa: $(this).data("id") } }).then(() => frm.reload_doc());
	});
}
