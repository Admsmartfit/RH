<template>
	<!-- Consignados do Crédito do Trabalhador para a contabilidade (docs/prd_consignados_mensais_para_contabilidade.md).
	Só leitura da Dataprev com o certificado A1 (ou o arquivo do Portal Emprega Brasil); números, avisos e
	comparação com o mês anterior vêm do servidor (apuracao/consignados.py → engine/consignados.py). -->
	<div class="space-y-4">
		<header class="flex flex-wrap items-end gap-2">
			<div class="min-w-[16rem] flex-1">
				<h1 class="text-xl font-semibold">Consignados</h1>
				<p class="text-sm text-texto-suave">
					Empréstimos do Crédito do Trabalhador a descontar na folha. Busque a competência, confira e entregue o PDF ou a planilha à
					contabilidade.
				</p>
			</div>
			<label class="flex flex-col text-xs">
				Competência
				<input v-model="competencia" type="month" class="campo mt-1" data-testid="competencia" />
			</label>
			<label class="flex flex-col text-xs">
				Empresa
				<select v-model="empresa" class="campo mt-1" data-testid="empresa">
					<option value="">Todas as empresas</option>
					<option v-for="e in empresas" :key="e.empresa" :value="e.empresa">{{ e.empresa }}</option>
				</select>
			</label>
			<label class="flex flex-col text-xs">
				Buscar
				<input v-model="busca" type="search" class="campo mt-1" placeholder="Nome, CPF ou banco" />
			</label>
		</header>

		<div class="flex flex-wrap items-center gap-2">
			<button type="button" class="acao acao-primaria" :disabled="buscando" data-testid="buscar" @click="buscar">
				{{ buscando ? "Buscando na Dataprev…" : "Buscar consignados (certificado digital)" }}
			</button>
			<label class="acao cursor-pointer">
				Importar arquivo (.json/.csv)
				<input type="file" accept=".json,.csv,.txt" class="sr-only" @change="importar" />
			</label>
			<span class="flex-1"></span>
			<label class="flex items-center gap-1 text-xs">
				<input v-model="quebrar" type="checkbox" />
				Uma empresa por página
			</label>
			<a :href="linkPdf" target="_blank" rel="noopener" class="acao" :class="{ 'pointer-events-none opacity-50': !temDados }" data-testid="pdf">
				Imprimir PDF p/ contabilidade
			</a>
			<a :href="linkCsv" class="acao" :class="{ 'pointer-events-none opacity-50': !temDados }" data-testid="csv">Baixar planilha (Excel/CSV)</a>
		</div>

		<p v-if="dados?.aviso_calendario" class="rounded-md bg-aviso-suave p-3 text-sm" role="status">{{ dados.aviso_calendario }}</p>
		<p v-if="aviso" class="text-sm text-sucesso-texto" role="status">{{ aviso }}</p>
		<p v-if="erro" class="rounded-md bg-perigo-suave p-2 text-sm text-perigo-texto" role="alert">{{ erro }}</p>
		<ul v-if="falhas.length" class="space-y-1 rounded-md bg-perigo-suave p-3 text-sm text-perigo-texto" role="alert">
			<li v-for="f in falhas" :key="f.empresa"><b>{{ f.empresa }}:</b> {{ f.motivo }}</li>
		</ul>
		<p v-if="semCertificado.length" class="text-xs text-texto-suave">
			Sem consulta automática: {{ semCertificado.map((e) => `${e.empresa} (${e.aviso})`).join("; ") }}.
		</p>

		<div class="grid grid-cols-2 gap-3 lg:grid-cols-4">
			<CardNumero titulo="Total a descontar no mês">{{ moeda(resumo.total || 0) }}</CardNumero>
			<CardNumero titulo="Colaboradores com consignado">{{ resumo.colaboradores || 0 }}</CardNumero>
			<CardNumero titulo="Contratos">
				{{ resumo.contratos || 0 }}
				<template v-if="resumo.com_mais_de_um" #detalhe>{{ resumo.com_mais_de_um }} com mais de um contrato</template>
			</CardNumero>
			<CardNumero titulo="Última atualização">
				<span class="text-base">{{ ultima }}</span>
				<template v-if="dados?.ultima?.entregue_em" #detalhe>PDF/planilha baixado em {{ quando(dados.ultima.entregue_em) }}</template>
			</CardNumero>
		</div>

		<p v-if="!recurso.loading && dados && !dados.grupos.length" class="text-sm text-texto-suave">
			Nenhum contrato nesta competência{{ dados.ultima ? "" : ' (ainda não consultada: clique em "Buscar consignados")' }}.
		</p>

		<section v-for="g in dados?.grupos || []" :key="g.empresa" class="rounded-md border border-borda" aria-live="polite">
			<header class="flex flex-wrap items-baseline gap-2 border-b border-borda bg-superficie-suave p-2">
				<h2 class="flex-1 text-base font-semibold">{{ g.empresa || "Empresa não identificada" }} <span class="text-sm font-normal text-texto-suave">— CNPJ {{ g.cnpj }}</span></h2>
				<span class="text-sm">{{ g.contratos }} contrato(s)</span>
				<span class="text-sm font-semibold">{{ moeda(g.total) }}</span>
			</header>
			<div class="overflow-x-auto">
				<table class="w-full text-sm">
					<thead class="text-left text-xs text-texto-suave">
						<tr>
							<th class="p-2">Colaborador</th>
							<th class="p-2">CPF</th>
							<th class="p-2">Matrícula</th>
							<th class="p-2">Banco</th>
							<th class="p-2">Nº contrato</th>
							<th class="p-2">Parcela</th>
							<th class="p-2 text-right">Valor a descontar</th>
							<th class="p-2">Obs. p/ contabilidade</th>
						</tr>
					</thead>
					<tbody>
						<tr v-for="x in g.linhas" :key="x.name" class="border-t border-borda align-top">
							<td class="p-2">
								<RouterLink v-if="x.colaborador" :to="{ name: 'Colaborador', params: { employee: x.colaborador } }" class="font-medium hover:underline">{{ x.nome }}</RouterLink>
								<span v-else class="font-medium">{{ x.nome }}</span>
								<div class="mt-1 flex flex-wrap gap-1">
									<span v-if="x.qtd_contratos_cpf > 1" class="rounded bg-primario-suave px-1.5 text-xs text-primario-texto">{{ x.qtd_contratos_cpf }} contratos · {{ moeda(x.total_cpf) }}</span>
									<span v-for="s in x.situacoes" :key="s" class="rounded bg-aviso-suave px-1.5 text-xs">{{ s }}</span>
									<span v-if="x.mudanca === 'Novo'" class="rounded bg-sucesso-suave px-1.5 text-xs text-sucesso-texto">Novo</span>
									<span v-if="x.mudanca === 'Valor mudou'" class="rounded bg-aviso-suave px-1.5 text-xs">Era {{ moeda(x.valor_anterior) }}</span>
								</div>
							</td>
							<td class="whitespace-nowrap p-2 font-mono text-xs">{{ x.cpf }}</td>
							<td class="p-2">{{ x.matricula }}</td>
							<td class="p-2">{{ x.banco }}</td>
							<td class="whitespace-nowrap p-2 font-mono text-xs">
								{{ x.contrato }}
								<button type="button" class="ml-1 text-primario-texto hover:underline" :aria-label="`Copiar contrato ${x.contrato}`" @click="copiar(x.contrato)">copiar</button>
							</td>
							<td class="p-2">{{ x.parcela }}</td>
							<td class="whitespace-nowrap p-2 text-right font-semibold">{{ moeda(x.valor) }}</td>
							<td class="p-2 text-xs">
								<button type="button" class="text-left hover:underline" :aria-label="`Observação de ${x.nome}`" @click="editando = x">
									{{ x.observacao || "✎ anotar" }}
								</button>
							</td>
						</tr>
					</tbody>
				</table>
			</div>
		</section>

		<details v-if="dados?.encerrados?.length" class="rounded-md border border-borda" open>
			<summary class="cursor-pointer p-2 text-sm font-medium">Saíram desde o mês anterior ({{ dados.encerrados.length }}): quitados, portados ou fim do vínculo</summary>
			<ul class="p-2 text-sm">
				<li v-for="e in dados.encerrados" :key="e.cpf + e.contrato">{{ e.nome }} · {{ e.cpf }} · contrato {{ e.contrato }} · antes {{ moeda(e.valor) }}</li>
			</ul>
		</details>

		<details v-if="dados?.ultima?.log_execucao" class="text-xs text-texto-suave">
			<summary class="cursor-pointer">Registro das consultas</summary>
			<pre class="whitespace-pre-wrap p-2">{{ dados.ultima.log_execucao }}</pre>
		</details>

		<DialogoTexto
			:aberto="!!editando"
			titulo="Observação para a contabilidade"
			:descricao="editando ? `${editando.nome} — contrato ${editando.contrato}` : ''"
			rotulo-texto="Observação"
			:texto-inicial="editando?.observacao || ''"
			:obrigatorio="false"
			dica="Ex.: Desligado dia 18/12; Férias de 10/12 a 29/12."
			rotulo-confirmar="Salvar"
			:enviar="salvarObservacao"
			@fechar="editando = null"
			@concluido="concluiuObservacao"
		/>
	</div>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { call, createResource } from "frappe-ui";
import CardNumero from "@/components/CardNumero.vue";
import DialogoTexto from "@/components/DialogoTexto.vue";
import { mensagem } from "@/utils/erros";
import { moeda } from "@/utils/escalas";

const API = "hrms_secullum_brasil.apuracao.consignados";

// a partir do dia 21 o lote do mês já saiu; antes disso, o do mês anterior (o servidor confirma a regra)
const hoje = new Date();
const base = hoje.getDate() >= 21 ? hoje : new Date(hoje.getFullYear(), hoje.getMonth() - 1, 1);
const competencia = ref(`${base.getFullYear()}-${String(base.getMonth() + 1).padStart(2, "0")}`);
const empresa = ref("");
const busca = ref("");
const quebrar = ref(false);
const buscando = ref(false);
const aviso = ref("");
const erro = ref("");
const falhas = ref([]);
const editando = ref(null);

const recurso = createResource({
	url: `${API}.listar_consignados`,
	makeParams: () => ({ competencia: competencia.value, empresa: empresa.value || undefined, busca: busca.value || undefined }),
	auto: true,
	onError: (e) => (erro.value = mensagem(e)),
});
let espera;
watch([competencia, empresa], () => recurso.reload());
watch(busca, () => {
	clearTimeout(espera);
	espera = setTimeout(() => recurso.reload(), 300);
});

const dados = computed(() => recurso.data);
const resumo = computed(() => dados.value?.resumo || {});
const empresas = computed(() => dados.value?.empresas || []);
const semCertificado = computed(() => empresas.value.filter((e) => e.aviso));
const temDados = computed(() => (resumo.value.contratos || 0) > 0 || (dados.value?.encerrados || []).length > 0);
const ultima = computed(() => {
	const u = dados.value?.ultima;
	if (!u?.data_hora_consulta) return "Não consultada";
	return `${quando(u.data_hora_consulta)} (${u.origem_dados === "API Certificado Digital" ? "certificado digital" : "arquivo do portal"})`;
});

function parametros() {
	const p = new URLSearchParams({ competencia: competencia.value });
	if (empresa.value) p.set("empresa", empresa.value);
	return p;
}
const linkPdf = computed(() => {
	const p = parametros();
	if (quebrar.value) p.set("quebrar", "1");
	return `/api/method/${API}.gerar_pdf_contabilidade?${p}`;
});
const linkCsv = computed(() => `/api/method/${API}.exportar_csv_contabilidade?${parametros()}`);

function quando(iso) {
	if (!iso) return "";
	const [d, h] = String(iso).split(" ");
	const [a, m, dia] = d.split("-");
	return `${dia}/${m}/${a}${h ? ` às ${h.slice(0, 5)}` : ""}`;
}

async function buscar() {
	buscando.value = true;
	erro.value = aviso.value = "";
	falhas.value = [];
	try {
		const r = await call(`${API}.sincronizar_consignados_certificado`, {
			competencia: competencia.value,
			empresas: empresa.value ? [empresa.value] : undefined,
		});
		falhas.value = r.falhas || [];
		const ok = (r.sucesso || []).map((s) => `${s.empresa}: ${s.contratos}`).join("; ");
		aviso.value = ok ? `Consulta concluída — ${ok} contrato(s).` : "";
		await recurso.reload();
	} catch (e) {
		erro.value = mensagem(e);
	} finally {
		buscando.value = false;
	}
}

async function importar(evento) {
	const arquivo = evento.target.files?.[0];
	evento.target.value = "";
	if (!arquivo) return;
	erro.value = aviso.value = "";
	const corpo = new FormData();
	corpo.append("competencia", competencia.value);
	if (empresa.value) corpo.append("empresa", empresa.value);
	corpo.append("arquivo", arquivo);
	try {
		const r = await fetch(`/api/method/${API}.importar_arquivo_emprega_brasil`, {
			method: "POST",
			body: corpo,
			headers: { "X-Frappe-CSRF-Token": window.csrf_token },
		});
		const d = await r.json();
		if (!r.ok) {
			const servidor = d._server_messages ? JSON.parse(JSON.parse(d._server_messages)[0]).message : "";
			throw new Error(servidor || d.exception || "Não foi possível importar.");
		}
		aviso.value = `Arquivo importado: ${d.message.importados} contrato(s). Depois de importar, apague o arquivo do computador.`;
		await recurso.reload();
	} catch (e) {
		erro.value = mensagem(e);
	}
}

async function copiar(texto) {
	try {
		await navigator.clipboard.writeText(texto);
		aviso.value = `Contrato ${texto} copiado.`;
	} catch {
		aviso.value = "";
	}
}

function salvarObservacao({ texto }) {
	return call(`${API}.salvar_observacao_item`, { item_name: editando.value.name, observacao: texto });
}
function concluiuObservacao() {
	editando.value = null;
	recurso.reload();
}
</script>

<style scoped>
.acao {
	@apply inline-flex items-center rounded-md border border-borda px-3 py-1.5 text-sm hover:bg-primario-suave disabled:opacity-50 min-h-[44px] md:min-h-0;
}
.acao-primaria {
	@apply border-primario bg-primario font-medium text-sobre-primario hover:bg-primario;
}
.campo {
	@apply rounded-md border border-borda bg-superficie px-2 py-1.5 text-sm text-texto;
}
</style>
