<template>
	<!-- docs/PRD-documentos-prontuario.md: modelos e kits do prontuário (só RH Ponto e System Manager; o servidor recusa
	os outros). O RH envia o .docx, o servidor converte em HTML com variáveis e valida; aqui só se edita e liga. -->
	<div class="space-y-5">
		<header class="flex flex-wrap items-center gap-3">
			<h1 class="flex-1 text-xl font-semibold">Modelos de documentos</h1>
			<template v-if="podeVer">
				<label class="flex items-center gap-2 text-sm">
					Cargo
					<select v-model="cargo" class="campo" aria-label="Cargo dos modelos que serão enviados">
						<option value="">Escolha o cargo…</option>
						<option v-for="c in lista.data?.cargos || []" :key="c" :value="c">{{ c }}</option>
					</select>
				</label>
				<label class="acao bg-primario-forte font-medium text-sobre-primario" :class="cargo ? 'cursor-pointer' : 'cursor-not-allowed opacity-50'" :title="cargo ? '' : 'Escolha o cargo primeiro'">
					Enviar modelo em Word (.docx)
					<input type="file" accept=".docx" multiple class="sr-only" :disabled="ocupado || !cargo" @change="(e) => { enviar(e.target.files); e.target.value = ''; }" />
				</label>
			</template>
		</header>

		<p v-if="!podeVer" class="text-sm text-texto-suave">Só o RH e o administrador usam os modelos de documentos.</p>

		<template v-else>
			<p class="text-sm text-texto-suave">
				Escolha o cargo e envie as minutas em Word daquele cargo (contrato e anexos): o sistema converte em texto editável e troca os espaços de preencher (XXXX, [endereço],
				__/__/____) pelos dados do cadastro. No Word, use os campos entre chaves, como <span v-pre class="font-mono">{{nome_funcionario}}</span> (lista no Editar). O modelo só fica ativo quando não sobra nenhum espaço sem preencher.
			</p>
			<p v-if="aviso" class="whitespace-pre-line rounded-md border border-conforme bg-conforme-suave p-3 text-sm" role="status">{{ aviso }}</p>
			<p v-if="erro" class="whitespace-pre-line rounded-md border border-perigo bg-perigo-suave p-3 text-sm text-perigo-texto" role="alert">{{ erro }}</p>

			<section aria-labelledby="titulo-modelos">
				<h2 id="titulo-modelos" class="mb-2 text-base font-semibold">Modelos</h2>
				<p v-if="lista.loading" class="text-sm text-texto-suave">Carregando…</p>
				<p v-else-if="!(lista.data?.modelos || []).length" class="text-sm text-texto-suave">Nenhum modelo ainda: envie o primeiro .docx.</p>
				<div v-else class="overflow-x-auto rounded-lg border border-borda">
					<table class="w-full text-sm">
						<thead class="bg-superficie-suave text-left text-xs text-texto-suave">
							<tr>
								<th class="p-2">Modelo</th>
								<th class="p-2">Categoria</th>
								<th class="p-2">Validação</th>
								<th class="p-2">Versão</th>
								<th class="p-2">Ativo</th>
								<th class="p-2"><span class="sr-only">Ações</span></th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="m in lista.data.modelos" :key="m.name" class="border-t border-borda">
								<td class="p-2 font-medium">{{ m.titulo }}<span class="block text-xs font-normal text-texto-suave">{{ m.codigo }}{{ m.cargos?.length ? ` · ${m.cargos.join(", ")}` : " · sem cargo" }}</span></td>
								<td class="p-2">{{ m.categoria }}</td>
								<td class="p-2">
									<span class="rounded px-2 py-0.5 text-xs" :class="COR[m.status_validacao] || ''">{{ m.status_validacao }}</span>
									<span v-if="m.status_validacao !== 'Válido' && m.relatorio_lint" class="mt-1 block whitespace-pre-line text-xs" :class="m.status_validacao === 'Inválido' ? 'text-perigo-texto' : 'text-alerta-texto'">{{ m.relatorio_lint }}</span>
								</td>
								<td class="p-2">{{ m.versao }}</td>
								<td class="p-2">{{ m.ativo ? "Sim" : "Não" }}</td>
								<td class="p-2">
									<div class="flex flex-wrap justify-end gap-1">
										<button type="button" class="acao" @click="abrir(m.name)">Editar</button>
										<button type="button" class="acao" :disabled="ocupado || (!m.ativo && !['Válido', 'Com Avisos'].includes(m.status_validacao))" @click="ligar(m, !m.ativo)">
											{{ m.ativo ? "Desativar" : "Ativar" }}
										</button>
										<label class="acao cursor-pointer" :title="`Trocar o texto de ${m.titulo} por outro .docx (nova versão)`">
											Substituir .docx
											<input type="file" accept=".docx" class="sr-only" :disabled="ocupado" @change="(e) => enviar(e.target.files, m.name)" />
										</label>
										<button type="button" class="acao text-perigo-texto" :disabled="ocupado" @click="excluir(m)">Excluir</button>
									</div>
								</td>
							</tr>
						</tbody>
					</table>
				</div>
			</section>

			<section aria-labelledby="titulo-kits">
				<h2 id="titulo-kits" class="mb-2 text-base font-semibold">Kits de contratação</h2>
				<p class="mb-2 text-xs text-texto-suave">
					O kit junta o contrato e os anexos do cargo para emitir de uma vez. Ele nasce sozinho quando o contrato do
					cargo é enviado e ganha cada anexo enviado depois para o mesmo cargo. Para tirar um anexo ou mudar a
					ordem, abra o kit no Desk.
				</p>
				<div class="mb-3 flex flex-wrap gap-2">
					<button type="button" class="acao" :disabled="ocupado" @click="criarKits">Montar kits dos cargos</button>
					<a href="/app/kit-de-documentos/new" class="acao">Novo kit (Desk)</a>
				</div>
				<p v-if="!(lista.data?.kits || []).length" class="text-sm text-texto-suave">Nenhum kit.</p>
				<ul class="grid gap-2 md:grid-cols-2">
					<li v-for="k in lista.data?.kits || []" :key="k.name" class="rounded-lg border border-borda p-3 text-sm">
						<div class="flex items-center gap-2">
							<span class="flex-1 font-medium">{{ k.titulo }}</span>
							<a :href="`/app/kit-de-documentos/${encodeURIComponent(k.name)}`" class="text-xs underline">Abrir no Desk</a>
						</div>
						<p class="text-xs text-texto-suave">Cargo sugerido: {{ k.cargo_padrao || "nenhum" }}{{ k.ativo ? "" : " — inativo" }}</p>
						<ol class="mt-1 list-decimal pl-5 text-xs">
							<li v-for="i in k.itens" :key="i.modelo">{{ tituloDo(i.modelo) }}{{ i.obrigatorio ? "" : " (opcional)" }}</li>
						</ol>
					</li>
				</ul>
			</section>
		</template>

		<!-- editor: texto HTML à esquerda, prévia e catálogo de variáveis à direita -->
		<Teleport to="body">
			<div v-if="editor" class="fixed inset-0 z-[60] flex items-center justify-center p-2" @keydown.esc="editor = null">
				<div class="absolute inset-0 bg-black/40" aria-hidden="true" @click="editor = null"></div>
				<section role="dialog" aria-modal="true" aria-labelledby="titulo-editor" class="relative flex max-h-[96vh] w-full max-w-7xl flex-col rounded-lg border border-borda bg-superficie p-4 shadow-xl">
					<header class="mb-2 flex flex-wrap items-center gap-2">
						<h2 id="titulo-editor" class="flex-1 text-lg font-semibold">{{ editor.titulo }} <span class="text-xs font-normal text-texto-suave">versão {{ editor.versao }}</span></h2>
						<span class="rounded px-2 py-0.5 text-xs" :class="COR[editor.validacao.status] || ''">{{ editor.validacao.status }}</span>
						<label class="flex items-center gap-1 text-xs">
							Teste com
							<select v-model="testeCom" class="campo max-w-56" aria-label="Dados do PDF de teste">
								<option value="">dados de exemplo</option>
								<option v-for="c in colaboradores.data || []" :key="c.name" :value="c.name">{{ c.employee_name }}</option>
							</select>
						</label>
						<button type="button" class="acao" :disabled="gerandoTeste" @click="pdfTeste">{{ gerandoTeste ? "Gerando…" : "PDF de teste" }}</button>
						<button type="button" class="acao" :disabled="ocupado" @click="salvar">Salvar (nova versão)</button>
						<button type="button" class="acao" @click="editor = null">Fechar</button>
					</header>
					<p v-if="editor.em_uso" class="mb-2 text-xs text-texto-suave">Já há documentos emitidos com este modelo: eles não mudam; a edição vale para as próximas emissões.</p>
					<p class="mb-2 whitespace-pre-line rounded-md border border-borda bg-superficie-suave p-2 text-xs" :class="editor.validacao.status === 'Inválido' ? 'text-perigo-texto' : ''" role="status">{{ editor.validacao.relatorio }}</p>
					<div class="grid min-h-0 flex-1 gap-3 lg:grid-cols-[1fr_1fr_16rem]">
						<label class="flex min-h-0 flex-col text-xs font-medium text-texto-suave">
							Texto (HTML com variáveis)
							<textarea v-model="editor.html" spellcheck="false" class="campo mt-1 min-h-[40vh] flex-1 font-mono text-xs" @input="validarDepois"></textarea>
						</label>
						<div class="flex min-h-0 flex-col text-xs font-medium text-texto-suave">
							Como fica (as variáveis aparecem como estão)
							<iframe title="Prévia do modelo" sandbox="" class="mt-1 min-h-[40vh] flex-1 rounded-md border border-borda bg-white" :srcdoc="previa"></iframe>
						</div>
						<aside class="min-h-0 overflow-y-auto text-xs" aria-label="Variáveis disponíveis">
							<p v-if="copiado" class="mb-1 text-conforme-texto" role="status">Copiado: {{ copiado }}</p>
							<p class="mb-1 font-medium">Campos do Word (clique para copiar)</p>
							<ul class="mb-3 space-y-1">
								<li v-for="a in catalogo.data?.atalhos || []" :key="a.campo">
									<button type="button" class="w-full rounded border border-borda px-2 py-1 text-left hover:bg-primario-suave" @click="copiar(`{{${a.campo}}}`)">
										<span class="block font-mono">{{ a.campo }}</span>
										<span class="text-texto-suave">{{ a.rotulo }}</span>
									</button>
								</li>
							</ul>
							<p class="mb-1 font-medium">Todas as variáveis</p>
							<ul class="space-y-1">
								<li v-for="v in catalogo.data?.variaveis || []" :key="v.variavel">
									<button type="button" class="w-full rounded border border-borda px-2 py-1 text-left hover:bg-primario-suave" :title="v.rotulo" @click="copiar(`{{ ${v.variavel} }}`)">
										<span class="block font-mono">{{ v.variavel }}</span>
										<span class="text-texto-suave">{{ v.rotulo }}</span>
									</button>
								</li>
							</ul>
							<p class="mb-1 mt-3 font-medium">Formatação</p>
							<ul class="space-y-1 text-texto-suave">
								<li v-for="f in catalogo.data?.filtros || []" :key="f.filtro" class="font-mono">{{ f.exemplo }}</li>
							</ul>
							<p class="mt-3 text-texto-suave">Campo que só se sabe na hora (ex.: valor do auxílio): use <span class="font-mono" v-text="EXEMPLO_MANUAL"></span>; ele é perguntado na emissão.</p>
						</aside>
					</div>
				</section>
			</div>
		</Teleport>
	</div>
</template>

<script setup>
import { computed, inject, ref } from "vue";
import { call, createResource } from "frappe-ui";
import { mensagem } from "@/utils/erros";

const API = "hrms_secullum_brasil.apuracao.documentos_prontuario";
const EXEMPLO_MANUAL = "{{ manual.nome }}";
const COR = {
	"Válido": "bg-conforme-suave text-conforme-texto",
	"Com Avisos": "bg-alerta-suave text-alerta-texto",
	"Inválido": "bg-perigo-suave text-perigo-texto",
	Pendente: "bg-neutro-suave text-neutro-texto",
};

const sessao = inject("sessao", null);
const podeVer = computed(() => Boolean(sessao?.data?.pode_abrir_desk));
const lista = createResource({ url: `${API}.modelos`, auto: podeVer.value });
const catalogo = createResource({ url: `${API}.catalogo`, auto: podeVer.value });
const ocupado = ref(false);
const aviso = ref("");
const testeCom = ref("");
const gerandoTeste = ref(false);
const colaboradores = createResource({
	url: "frappe.client.get_list",
	params: { doctype: "Employee", fields: ["name", "employee_name"], filters: { status: "Active" }, order_by: "employee_name asc", limit_page_length: 0 },
	auto: podeVer.value,
});

// PDF do texto do editor (mesmo sem salvar): nada é gravado no prontuário
async function pdfTeste() {
	gerandoTeste.value = true;
	erro.value = "";
	try {
		const corpo = new FormData();
		corpo.append("conteudo_html", editor.value.html || "");
		corpo.append("titulo", editor.value.titulo || "Modelo");
		if (testeCom.value) corpo.append("employee", testeCom.value);
		const r = await fetch(`/api/method/${API}.pdf_teste`, {
			method: "POST",
			body: corpo,
			headers: { "X-Frappe-CSRF-Token": window.csrf_token },
		});
		if (!r.ok) {
			const dados = await r.json().catch(() => ({}));
			throw new Error(mensagem({ messages: dados._server_messages ? JSON.parse(dados._server_messages).map((m) => JSON.parse(m).message) : [], message: dados.exception || "Não foi possível gerar o PDF." }));
		}
		window.open(URL.createObjectURL(await r.blob()), "_blank");
	} catch (e) {
		editor.value.validacao = { ...editor.value.validacao, relatorio: e.message || String(e) };
	} finally {
		gerandoTeste.value = false;
	}
}
const cargo = ref("");

async function criarKits() {
	ocupado.value = true;
	try {
		const r = await call(`${API}.criar_kits`);
		aviso.value = r.kits_criados.length
			? `Kits criados: ${r.kits_criados.length}.`
			: "Nenhum kit novo: os kits já estão completos, ou falta enviar o contrato do cargo.";
		lista.fetch();
	} catch (e) {
		aviso.value = mensagem(e);
	} finally {
		ocupado.value = false;
	}
}
const erro = ref("");
const editor = ref(null);
const copiado = ref("");

const tituloDo = (nome) => (lista.data?.modelos || []).find((m) => m.name === nome)?.titulo || nome;
const previa = computed(
	() =>
		`<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{font-family:Arial,sans-serif;font-size:13px;line-height:1.45;padding:12px;color:#000}p{margin:0 0 6px}.marcador{display:inline-block;min-width:2.2em}</style></head><body>${editor.value?.html || ""}</body></html>`,
);

async function enviar(arquivos, substituir = null) {
	if (!arquivos?.length) return;
	ocupado.value = true;
	aviso.value = "";
	erro.value = "";
	try {
		const corpo = new FormData();
		for (const a of arquivos) corpo.append("arquivo", a);
		if (substituir) corpo.append("substituir", substituir);
		else corpo.append("cargo", cargo.value);
		const r = await fetch(`/api/method/${API}.importar_docx`, {
			method: "POST",
			body: corpo,
			headers: { "X-Frappe-CSRF-Token": window.csrf_token },
		});
		const dados = await r.json();
		if (!r.ok) {
			const servidor = dados._server_messages ? JSON.parse(JSON.parse(dados._server_messages)[0]).message : "";
			throw new Error(servidor || dados.exception || "Não foi possível importar.");
		}
		const m = dados.message;
		const linhas = m.modelos.map(
			(x) => `• ${x.titulo}: ${x.status_validacao}${x.ativo ? " (ativo)" : ""} — versão ${x.versao}${x.status_validacao !== "Válido" && x.relatorio ? `\n   ${x.relatorio.replace(/\n/g, "\n   ")}` : ""}`,
		);
		if (m.kits_criados.length) linhas.push(`Kits criados: ${m.kits_criados.length}.`);
		aviso.value = `Modelo(s) importado(s):\n${linhas.join("\n")}`;
		await lista.reload();
	} catch (e) {
		erro.value = (e.message || String(e)).replace(/<br\s*\/?>/g, "\n");
	} finally {
		ocupado.value = false;
	}
}

async function abrir(nome) {
	erro.value = "";
	try {
		const m = await call(`${API}.modelo`, { nome });
		editor.value = {
			...m,
			html: m.conteudo_html,
			validacao: { status: m.status_validacao, relatorio: m.relatorio_lint || "" },
		};
	} catch (e) {
		erro.value = mensagem(e);
	}
}

let espera = null;
function validarDepois() {
	clearTimeout(espera);
	espera = setTimeout(async () => {
		const e = editor.value;
		if (!e) return;
		const r = await call(`${API}.validar_texto`, { conteudo_html: e.html, manuais: JSON.stringify(e.manuais.map((m) => m.chave)) });
		if (editor.value === e) e.validacao = r;
	}, 600);
}

async function salvar() {
	const e = editor.value;
	ocupado.value = true;
	try {
		const m = await call(`${API}.salvar_modelo`, { nome: e.name, conteudo_html: e.html });
		editor.value = { ...m, html: m.conteudo_html, validacao: { status: m.status_validacao, relatorio: m.relatorio_lint || "" } };
		aviso.value = `${m.titulo}: salvo na versão ${m.versao} (${m.status_validacao}${m.ativo ? ", ativo" : ""}).`;
		await lista.reload();
	} catch (err) {
		e.validacao = { ...e.validacao, relatorio: mensagem(err) };
	} finally {
		ocupado.value = false;
	}
}

async function ligar(m, ativo) {
	ocupado.value = true;
	erro.value = "";
	try {
		await call(`${API}.salvar_modelo`, { nome: m.name, ativo: ativo ? 1 : 0 });
		await lista.reload();
	} catch (e) {
		erro.value = mensagem(e);
	} finally {
		ocupado.value = false;
	}
}

async function excluir(m) {
	if (!window.confirm(`Excluir o modelo "${m.titulo}"? Se ele já foi usado num documento, só é desativado.`)) return;
	ocupado.value = true;
	erro.value = "";
	try {
		const r = await call(`${API}.excluir_modelo`, { nome: m.name });
		aviso.value = r.excluido ? `${m.titulo}: excluído.` : `${m.titulo}: já usado em documento emitido, foi só desativado.`;
		await lista.reload();
	} catch (e) {
		erro.value = mensagem(e);
	} finally {
		ocupado.value = false;
	}
}

async function copiar(texto) {
	try {
		await navigator.clipboard.writeText(texto);
		copiado.value = texto;
	} catch {
		copiado.value = `copie à mão: ${texto}`;
	}
}
</script>

<style scoped>
.acao {
	@apply inline-flex items-center rounded-md border border-borda px-3 py-1.5 text-sm hover:bg-primario-suave disabled:opacity-50 min-h-[44px] md:min-h-0;
}
.campo {
	@apply rounded-md border border-borda bg-superficie px-2 py-1.5 text-sm text-texto;
}
</style>
