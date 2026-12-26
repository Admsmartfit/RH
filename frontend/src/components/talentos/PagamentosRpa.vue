<template>
	<div class="space-y-6">
		<nav class="flex gap-1" role="tablist" aria-label="Tipo de pagamento">
			<button v-for="t in TIPOS" :key="t.valor" type="button" role="tab" :aria-selected="tipo === t.valor" class="rounded-full border px-3 py-1 text-sm" :class="tipo === t.valor ? 'border-primario bg-primario-forte text-sobre-primario' : 'border-borda'" @click="tipo = t.valor">
				{{ t.rotulo }}
			</button>
		</nav>

		<Bloco v-if="tipo === 'pj'" :titulo="`PJ e MEI — NFS-e de ${nomeDaCompetencia(competencia)}`" :recurso="pj">
			<p class="text-sm text-texto-suave">
				Uma NFS-e por prestador no mês, para todos os plantões realizados. O prestador envia pelo link (botão "Pedir a NFS-e") ou o RH
				anexa aqui. O pagamento só é baixado com a nota anexada.
			</p>
			<p v-if="pj.data && !pj.data.length" class="mt-2 text-sm text-texto-suave">Nenhum plantão de PJ/MEI realizado no mês.</p>
			<ul v-else-if="pj.data" class="mt-2 divide-y divide-borda rounded-md border border-borda text-sm">
				<li v-for="g in pj.data" :key="g.prestador" class="flex flex-wrap items-center justify-between gap-2 px-3 py-2" :data-testid="`pj-${g.prestador}`">
					<span>
						<strong>{{ g.nome }}</strong> · {{ g.plantoes }} plantão(ões) · {{ moeda(g.total) }}
						<span class="block text-xs" :class="g.situacao === 'Aguardando NFS-e' ? 'text-alerta-texto' : 'text-texto-suave'">
							{{ g.situacao }}<template v-if="g.numeros.length"> · NFS-e {{ g.numeros.join(", ") }}</template>
						</span>
					</span>
					<span class="flex flex-wrap gap-1">
						<a v-if="g.anexo" :href="g.anexo" target="_blank" rel="noopener" class="botao-p">Ver nota</a>
						<button v-if="g.situacao !== 'Pago'" type="button" class="botao-p" @click="pedirNfse(g)">Pedir a NFS-e</button>
						<button v-if="g.situacao !== 'Pago'" type="button" class="botao-p" @click="anexando = { ...g, numero: g.numeros[0] || '' }">Anexar NFS-e</button>
						<button v-if="g.situacao === 'NFS-e recebida'" type="button" class="botao-p" @click="baixarPj(g)">Baixar pagamento</button>
					</span>
				</li>
			</ul>
		</Bloco>

		<template v-if="tipo === 'autonomo'">
			<div v-if="painel.data && painel.data.faltas_tabela.length" role="alert" class="rounded-md border border-alerta bg-alerta-suave p-3 text-sm text-alerta-texto">
				<strong>Tabela fiscal do autônomo incompleta:</strong> {{ painel.data.faltas_tabela.join(", ") }}. Os RPAs ficam em
				Prévia até o administrador cadastrar os números da contabilidade.
				<a v-if="sessao?.data?.pode_abrir_desk" href="/app/tabela-fiscal-autonomo" class="underline">Abrir a tabela</a>
			</div>

			<Bloco titulo="Plantões de autônomo para consolidar" :recurso="painel">
				<p class="text-sm text-texto-suave">
					Plantões realizados da modalidade Informal (autônomo pessoa física). Marque e clique em "Consolidar RPA": sai um
					RPA por pessoa e por mês do serviço. ME e MEI não têm RPA: o pagamento é contra a NFS-e.
				</p>
				<p v-if="painel.data && !painel.data.para_consolidar.length" class="mt-2 text-sm text-texto-suave">Nenhum plantão esperando RPA.</p>
				<div v-for="g in painel.data?.para_consolidar || []" :key="g.prestador" class="mt-3 rounded-md border border-borda p-3">
					<p class="text-sm font-medium">{{ g.nome }} · {{ moeda(g.total) }}</p>
					<ul class="mt-1 space-y-1 text-sm">
						<li v-for="p in g.plantoes" :key="p.name">
							<label class="inline-flex items-center gap-2">
								<input v-model="marcados" type="checkbox" :value="p.name" :disabled="!painel.data.pode_consolidar" />
								{{ dataBR(p.data) }} · {{ moeda(p.valor) }}
							</label>
						</li>
					</ul>
				</div>
				<div v-if="painel.data?.pode_consolidar" class="mt-3 flex flex-wrap gap-2">
					<button type="button" class="botao" :disabled="!marcados.length" @click="consolidar">Consolidar RPA ({{ marcados.length }})</button>
					<button type="button" class="botao" :disabled="!painel.data.para_consolidar.length" data-testid="consolidar-mes" @click="consolidarMes">Consolidar todos de {{ nomeDaCompetencia(competencia) }}</button>
				</div>
			</Bloco>

			<Bloco :titulo="`RPAs (em andamento e de ${nomeDaCompetencia(competencia)})`" :recurso="painel">
				<p v-if="painel.data && !painel.data.rpas.length" class="text-sm text-texto-suave">Nenhum RPA.</p>
				<div v-else-if="painel.data" class="overflow-x-auto rounded-md border border-borda">
					<table class="w-full text-sm">
						<caption class="sr-only">Recibos de pagamento a autônomo</caption>
						<thead class="bg-superficie-suave text-left text-xs text-texto-suave">
							<tr>
								<th scope="col" class="px-2 py-2">RPA</th>
								<th scope="col" class="px-2 py-2">Prestador</th>
								<th scope="col" class="px-2 py-2">Situação</th>
								<th scope="col" class="px-2 py-2 text-right">Bruto</th>
								<th scope="col" class="px-2 py-2 text-right">INSS / ISS / IR</th>
								<th scope="col" class="px-2 py-2 text-right">Líquido</th>
								<th scope="col" class="px-2 py-2"><span class="sr-only">Ações</span></th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="x in painel.data.rpas" :key="x.name" class="border-t border-borda align-top">
								<td class="px-2 py-2">
									{{ x.numero ? `nº ${x.numero}` : x.name }}
									<span class="block text-xs text-texto-suave">{{ nomeDaCompetencia(x.competencia) }}</span>
								</td>
								<td class="px-2 py-2">
									{{ x.prestador_nome }}
									<span v-if="x.aviso" class="block text-xs text-alerta-texto">{{ x.aviso }}</span>
									<span v-if="x.falta" class="block text-xs text-alerta-texto">{{ x.falta }}</span>
								</td>
								<td class="px-2 py-2">
									{{ x.situacao }}
									<span v-if="x.data_prevista && x.situacao === 'Aguardando pagamento'" class="block text-xs text-texto-suave">PIX previsto {{ dataBR(x.data_prevista) }}</span>
									<span v-if="x.data_pagamento" class="block text-xs text-texto-suave">pago {{ dataBR(x.data_pagamento) }}{{ x.confirmado ? " · confirmado" : "" }}</span>
								</td>
								<td class="px-2 py-2 text-right">{{ moeda(x.bruto) }}</td>
								<td class="px-2 py-2 text-right text-xs">{{ moeda(x.inss) }} / {{ moeda(x.iss) }} / {{ moeda(x.irrf) }}</td>
								<td class="px-2 py-2 text-right">
									{{ moeda(x.situacao === "Pago" ? x.valor_pago : x.liquido) }}
									<span v-if="x.ajuste_anterior" class="block text-xs text-texto-suave">ajuste {{ moeda(x.ajuste_anterior) }}</span>
									<span v-if="x.diferenca_proximo" class="block text-xs text-alerta-texto">próximo {{ moeda(x.diferenca_proximo) }}</span>
								</td>
								<td class="px-2 py-2">
									<div class="flex flex-wrap gap-1">
										<button v-if="['Prévia', 'Aguardando pagamento'].includes(x.situacao)" type="button" class="botao-p font-medium" data-testid="pagar-hoje" @click="pagarHoje(x)">Pagar hoje</button>
										<button v-if="['Prévia', 'Aguardando pagamento'].includes(x.situacao)" type="button" class="botao-p" @click="programar(x)">Agendar data futura</button>
										<button v-if="x.situacao === 'Aguardando pagamento'" type="button" class="botao-p" @click="baixar(x)">Baixar pagamento</button>
										<button v-if="['Prévia', 'Aguardando pagamento'].includes(x.situacao)" type="button" class="botao-p" @click="cancelar(x)">Cancelar</button>
										<a v-if="x.pdf" :href="x.pdf" target="_blank" rel="noopener" class="botao-p">PDF</a>
										<button v-if="x.situacao === 'Pago' && painel.data.pode_consolidar" type="button" class="botao-p text-perigo-texto" @click="estornar(x)">Estornar</button>
										<a v-if="sessao?.data?.pode_abrir_desk" :href="`/app/recibo-de-pagamento-autonomo/${x.name}`" class="botao-p">Abrir</a>
									</div>
								</td>
							</tr>
						</tbody>
					</table>
				</div>
				<div v-if="painel.data?.diferencas.length" class="mt-3 text-sm">
					<p class="font-medium">Diferenças para o próximo RPA</p>
					<ul class="list-disc pl-5">
						<li v-for="d in painel.data.diferencas" :key="d.name">{{ d.prestador_nome }}: {{ moeda(d.diferenca_proximo) }} (RPA nº {{ d.numero }})</li>
					</ul>
				</div>
			</Bloco>

			<Bloco :titulo="`Arquivo para a contabilidade — ${nomeDaCompetencia(competencia)}`">
				<p class="text-sm text-texto-suave">
					Uma linha por CPF com os RPAs pagos do mês do serviço (planilha com o ISS por município e a lista de RPAs, e o CSV
					para importar). A contabilidade transmite o eSocial.
				</p>
				<button type="button" class="botao mt-2" @click="exportar">Exportar o mês</button>
				<p v-if="arquivos" class="mt-2 flex flex-wrap gap-3 text-sm">
					<a :href="arquivos.arquivo_xlsx" class="underline">Planilha (XLSX)</a>
					<a :href="arquivos.arquivo_csv" class="underline">CSV</a>
					<span class="text-texto-suave">{{ arquivos.cpfs }} CPF(s){{ arquivos.mudancas.length ? ` · ${arquivos.mudancas.length} mudança(s) desde a anterior` : "" }}</span>
				</p>
			</Bloco>
		</template>

		<p role="status" aria-live="polite" class="min-h-5 text-sm text-conforme-texto">{{ aviso }}</p>

		<Teleport to="body">
			<div v-if="pagando" class="fixed inset-0 z-[60] flex items-center justify-center p-4" @keydown.esc="pagando = null">
				<div class="absolute inset-0 bg-black/40" aria-hidden="true" @click="pagando = null"></div>
				<section role="dialog" aria-modal="true" aria-labelledby="titulo-pagar" class="relative w-full max-w-md rounded-lg border border-borda bg-superficie p-5 shadow-xl">
					<h2 id="titulo-pagar" class="text-lg font-semibold">Pagar {{ pagando.nome }} hoje</h2>
					<p class="mt-2 text-sm">Valor líquido do PIX: <strong class="text-lg">{{ moeda(pagando.liquido) }}</strong></p>
					<p v-if="pagando.pix" class="mt-2 flex items-center gap-2 text-sm">
						Chave PIX: <code class="rounded bg-superficie-suave px-1">{{ pagando.pix }}</code>
						<button type="button" class="botao-p" @click="copiarPix">Copiar</button>
					</p>
					<p v-else-if="pagando.banco" class="mt-2 text-sm">Banco {{ pagando.banco }} · ag. {{ pagando.agencia }} · conta {{ pagando.conta }}</p>
					<p class="mt-2 text-xs text-texto-suave">Faça o PIX no banco e confirme aqui: o RPA é numerado, o recibo vai ao prestador e o dossiê ao RH.</p>
					<div class="mt-4 flex justify-end gap-2">
						<button type="button" class="botao" @click="pagando = null">Ainda não</button>
						<button type="button" class="rounded-md bg-primario-forte px-3 py-1.5 text-sm font-medium text-sobre-primario disabled:opacity-50" :disabled="enviando" data-testid="confirmar-pix" @click="confirmarPix">PIX feito: baixar</button>
					</div>
				</section>
			</div>
			<div v-if="anexando" class="fixed inset-0 z-[60] flex items-center justify-center p-4" @keydown.esc="anexando = null">
				<div class="absolute inset-0 bg-black/40" aria-hidden="true" @click="anexando = null"></div>
				<form role="dialog" aria-modal="true" aria-labelledby="titulo-nfse" class="relative w-full max-w-md rounded-lg border border-borda bg-superficie p-5 shadow-xl" @submit.prevent="enviarNfse">
					<h2 id="titulo-nfse" class="text-lg font-semibold">NFS-e de {{ anexando.nome }}</h2>
					<label class="mt-3 flex flex-col text-sm">Número<input v-model="anexando.numero" class="campo mt-1" required /></label>
					<label class="mt-2 flex flex-col text-sm">PDF ou XML<input type="file" accept="application/pdf,application/xml,text/xml,.xml" class="mt-1 text-sm" required @change="arquivoNfse = $event.target.files[0]" /></label>
					<div class="mt-4 flex justify-end gap-2">
						<button type="button" class="botao" @click="anexando = null">Cancelar</button>
						<button type="submit" class="botao" :disabled="enviando || !arquivoNfse">Gravar</button>
					</div>
				</form>
			</div>
		</Teleport>
		<DialogoTexto v-if="dialogo" :aberto="true" v-bind="dialogo" @fechar="dialogo = null" @concluido="concluido" />
	</div>
</template>

<script setup>
// docs/PRD-rpa-autonomos.md: consolidar, programar e baixar o PIX, estornar e exportar o mês. Cálculos e travas no
// servidor (apuracao/rpa.py, engine/rpa.py); a tela só mostra e chama.
import { inject, ref, watch } from "vue";
import { call, createResource } from "frappe-ui";
import Bloco from "@/components/Bloco.vue";
import DialogoTexto from "@/components/DialogoTexto.vue";
import { mensagem } from "@/utils/erros";
import { moeda } from "@/utils/escalas";
import { dataBR, nomeDaCompetencia } from "@/utils/tempo";

const props = defineProps({
	company: { type: String, required: true },
	competencia: { type: String, required: true },
});
const API = "hrms_secullum_brasil.apuracao.rpa";
const sessao = inject("sessao", null);
const marcados = ref([]);
const aviso = ref("");
const dialogo = ref(null);
const arquivos = ref(null);
const hoje = new Date().toLocaleDateString("sv-SE");
const NF = "hrms_secullum_brasil.apuracao.nfse_pj";
const TIPOS = [
	{ valor: "autonomo", rotulo: "Autônomos (RPA)" },
	{ valor: "pj", rotulo: "PJ e MEI (NFS-e)" },
];
const tipo = ref("autonomo");
const pagando = ref(null);
const anexando = ref(null);
const arquivoNfse = ref(null);
const enviando = ref(false);
const pj = createResource({
	url: `${NF}.painel`,
	makeParams: () => ({ company: props.company, competencia: props.competencia }),
});

const painel = createResource({
	url: `${API}.painel`,
	makeParams: () => ({ company: props.company, competencia: props.competencia }),
});
watch(
	() => [props.company, props.competencia],
	() => {
		marcados.value = [];
		arquivos.value = null;
		painel.reload();
		pj.reload();
	},
	{ immediate: true }
);

function data(texto) {
	const t = String(texto || "").trim();
	const br = t.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
	return br ? `${br[3]}-${br[2]}-${br[1]}` : t;
}

async function consolidar() {
	try {
		const criados = await call(`${API}.consolidar`, { plantoes: JSON.stringify(marcados.value) });
		aviso.value = `${criados.length} RPA(s) em Prévia.`;
		marcados.value = [];
		painel.reload();
	} catch (e) {
		aviso.value = mensagem(e);
	}
}
async function consolidarMes() {
	try {
		const criados = await call(`${API}.consolidar_mes`, { company: props.company, competencia: props.competencia });
		aviso.value = `${criados.length} RPA(s) em Prévia.`;
		marcados.value = [];
		painel.reload();
	} catch (e) {
		aviso.value = mensagem(e);
	}
}
// "Pagar hoje" em 1 passo: calcula pelo dia de hoje (programar) e, com o PIX feito, baixa
async function pagarHoje(x) {
	aviso.value = "";
	try {
		const m = await call(`${API}.programar`, { rpa: x.name, data_prevista: hoje });
		pagando.value = { ...m, rpa: x.name, nome: x.prestador_nome };
	} catch (e) {
		aviso.value = mensagem(e);
	}
}
async function copiarPix() {
	try {
		await navigator.clipboard.writeText(pagando.value.pix);
		aviso.value = "Chave PIX copiada.";
	} catch {
		aviso.value = pagando.value.pix;
	}
}
async function confirmarPix() {
	enviando.value = true;
	try {
		const m = await call(`${API}.baixar`, { rpa: pagando.value.rpa, data_pagamento: hoje });
		aviso.value = `RPA nº ${m.numero} pago.`;
		pagando.value = null;
	} catch (e) {
		aviso.value = mensagem(e);
	} finally {
		enviando.value = false;
		painel.reload();
	}
}
const lerArquivo = (f) =>
	new Promise((ok, falha) => {
		const leitor = new FileReader();
		leitor.onload = () => ok(String(leitor.result).replace(/^data:;/, "data:application/xml;"));
		leitor.onerror = () => falha(new Error("Não foi possível ler o arquivo."));
		leitor.readAsDataURL(f);
	});
const doMes = (g) => ({ prestador: g.prestador, company: props.company, competencia: props.competencia });
async function enviarNfse() {
	enviando.value = true;
	try {
		const arquivo = await lerArquivo(arquivoNfse.value);
		const r = await call(`${NF}.anexar`, { ...doMes(anexando.value), numero: anexando.value.numero, arquivo });
		aviso.value = `NFS-e gravada em ${r.plantoes} plantão(ões).`;
		anexando.value = null;
		arquivoNfse.value = null;
		pj.reload();
	} catch (e) {
		aviso.value = mensagem(e);
	} finally {
		enviando.value = false;
	}
}
async function pedirNfse(g) {
	try {
		const r = await call(`${NF}.solicitar`, doMes(g));
		aviso.value = r.situacao === "já enviada" ? "O pedido deste mês já tinha sido enviado." : `Pedido da NFS-e enviado a ${g.nome} (${r.situacao}).`;
	} catch (e) {
		aviso.value = mensagem(e);
	}
}
function baixarPj(g) {
	dialogo.value = {
		titulo: `Baixar o pagamento de ${g.nome}`,
		descricao: `${g.plantoes} plantão(ões), ${moeda(g.total)}, NFS-e ${g.numeros.join(", ")}.`,
		rotuloTexto: "Data do pagamento (DD/MM/AAAA)",
		textoInicial: dataBR(hoje),
		linhas: 1,
		rotuloConfirmar: "Baixar",
		enviar: ({ texto }) => call(`${NF}.baixar`, { ...doMes(g), data_pagamento: data(texto) }).then(() => "Pagamento baixado."),
	};
}
function programar(x) {
	dialogo.value = {
		titulo: `Programar o PIX de ${x.prestador_nome}`,
		descricao: "Informe quando o PIX vai sair: o programa calcula o IR por essa data e mostra o valor a pagar.",
		rotuloTexto: "Data prevista (DD/MM/AAAA)",
		textoInicial: dataBR(hoje),
		linhas: 1,
		rotuloConfirmar: "Calcular",
		enviar: async ({ texto }) => {
			const m = await call(`${API}.programar`, { rpa: x.name, data_prevista: data(texto) });
			return `Pagar ${moeda(m.liquido)}${m.pix ? ` · PIX ${m.pix}` : ""}`;
		},
	};
}
function baixar(x) {
	dialogo.value = {
		titulo: `Baixar o pagamento de ${x.prestador_nome}`,
		descricao: `Valor programado: ${moeda(x.valor_pago)}. Se o IR mudar pela data real, a diferença fica para o próximo RPA. O recibo vai ao prestador e o dossiê ao RH.`,
		rotuloTexto: "Data do PIX (DD/MM/AAAA)",
		textoInicial: dataBR(hoje),
		linhas: 1,
		rotuloConfirmar: "Baixar",
		enviar: async ({ texto }) => {
			const m = await call(`${API}.baixar`, { rpa: x.name, data_pagamento: data(texto) });
			return `RPA nº ${m.numero} pago.`;
		},
	};
}
function cancelar(x) {
	dialogo.value = {
		titulo: `Cancelar o RPA de ${x.prestador_nome}`,
		descricao: "Os plantões voltam para consolidar.",
		rotuloTexto: "Observação",
		linhas: 1,
		obrigatorio: false,
		rotuloConfirmar: "Cancelar o RPA",
		enviar: () => call(`${API}.cancelar`, { rpa: x.name }).then(() => "RPA cancelado."),
	};
}
function estornar(x) {
	dialogo.value = {
		titulo: `Estornar o RPA nº ${x.numero}`,
		descricao: "O RPA fica no histórico e sai destacado na próxima exportação; os plantões voltam para consolidar.",
		rotuloTexto: "Motivo",
		rotuloConfirmar: "Estornar",
		enviar: ({ texto }) => call(`${API}.estornar`, { rpa: x.name, motivo: texto }).then(() => "RPA estornado."),
	};
}
async function exportar() {
	try {
		arquivos.value = await call(`${API}.exportar`, { company: props.company, competencia: props.competencia });
		aviso.value = "Arquivo gerado.";
	} catch (e) {
		aviso.value = mensagem(e);
	}
}
function concluido(texto) {
	dialogo.value = null;
	aviso.value = typeof texto === "string" ? texto : "Pronto.";
	painel.reload();
	pj.reload();
}
</script>

<style scoped>
.campo {
	@apply rounded-md border border-borda bg-superficie px-2 py-1.5 text-sm text-texto;
}
.botao {
	@apply inline-flex items-center rounded-md border border-borda px-3 py-1.5 text-sm text-texto disabled:opacity-50;
}
.botao-p {
	@apply inline-flex items-center rounded border border-borda px-2 py-0.5 text-xs text-texto;
}
</style>
