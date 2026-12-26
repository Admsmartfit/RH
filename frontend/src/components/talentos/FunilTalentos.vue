<template>
	<section class="space-y-3" aria-label="Funil do Banco de Talentos">
		<div class="flex flex-wrap items-end gap-2 text-sm" role="group" aria-label="Filtros (busca SOS)">
			<label class="flex flex-col text-xs font-medium text-texto-suave">
				Cargo
				<select v-model="filtro.designation" class="campo"><option value="">Todos</option><option v-for="x in funil.data?.cargos || []" :key="x">{{ x }}</option></select>
			</label>
			<label class="flex flex-col text-xs font-medium text-texto-suave">
				Modalidade
				<select v-model="filtro.modalidade" class="campo"><option value="">Todas</option><option v-for="x in funil.data?.modalidades || []" :key="x">{{ x }}</option></select>
			</label>
			<label class="flex flex-col text-xs font-medium text-texto-suave">
				Disponível
				<select v-model="filtro.turno" class="campo"><option value="">Qualquer</option><option v-for="x in TURNOS" :key="x">{{ x }}</option></select>
			</label>
			<label class="flex flex-col text-xs font-medium text-texto-suave">
				Estrelas mínimas
				<select v-model="filtro.estrelas" class="campo"><option value="">Qualquer</option><option v-for="n in [3, 3.5, 4, 4.5]" :key="n" :value="n">{{ n }}+</option></select>
			</label>
			<label class="flex flex-col text-xs font-medium text-texto-suave">
				Nome
				<input v-model="filtro.busca" type="search" class="campo w-40" />
			</label>
		</div>
		<p v-if="aviso" role="status" class="rounded-md border border-borda bg-superficie-suave p-2 text-sm">{{ aviso }}</p>

		<div class="-mx-4 flex snap-x gap-3 overflow-x-auto px-4 pb-2 md:mx-0 md:grid md:grid-cols-4 md:overflow-visible md:px-0" :aria-busy="funil.loading">
			<section v-for="col in colunas" :key="col.nome" class="flex w-[80vw] max-w-xs shrink-0 snap-start flex-col rounded-lg border border-borda bg-superficie-suave p-2 md:w-auto md:max-w-none" :aria-labelledby="`col-${col.nome}`">
				<header class="mb-2 flex items-center justify-between px-1">
					<h3 :id="`col-${col.nome}`" class="text-sm font-semibold">{{ col.nome }}</h3>
					<span class="rounded-full bg-superficie px-2 text-xs text-texto-suave">{{ col.itens.length }}</span>
				</header>
				<p v-if="!col.itens.length" class="px-1 py-3 text-center text-xs text-texto-suave">Ninguém aqui.</p>
				<ul class="flex flex-col gap-2">
					<li v-for="x in col.itens" :key="x.name">
						<article class="rounded-md border border-borda bg-superficie p-2 text-sm" :data-testid="`talento-${x.name}`">
							<button type="button" class="text-left font-medium underline-offset-2 hover:underline" @click="aberto = x.name">{{ x.nome }}</button>
							<p class="text-xs text-texto-suave">
								{{ x.designation || "sem cargo" }} · {{ x.company }}
								<span v-if="x.outras_unidades?.length" :title="x.outras_unidades.join(', ')">+ {{ x.outras_unidades.length }} unidade(s)</span>
							</p>
							<p class="mt-1 flex flex-wrap gap-1 text-xs">
								<span v-if="x.triagem === 'Grave'" class="rounded bg-perigo-suave px-1 text-perigo-texto">triagem: grave</span>
								<span v-else-if="x.triagem === 'Alerta'" class="rounded bg-alerta-suave px-1 text-alerta-texto">triagem: alerta</span>
								<span v-else-if="col.nome === 'Triagem'" class="rounded bg-superficie-suave px-1">triagem {{ x.triagem.toLowerCase() }}</span>
								<span v-if="x.entrevista" class="rounded bg-superficie-suave px-1">{{ x.entrevista.situacao }}{{ x.entrevista.inicio ? ` ${x.entrevista.inicio.slice(5).replace('-', '/')}` : "" }}</span>
								<span v-if="x.modalidade" class="rounded bg-primario-suave px-1 text-primario-texto">{{ x.modalidade }}</span>
								<span v-if="estrelas(x)" class="text-alerta-texto" :title="`entrevista ${x.nota_entrevista || '—'} · plantões ${x.nota_plantoes || '—'}`">★ {{ estrelas(x) }}</span>
								<span v-if="x.plantao_total" class="rounded bg-superficie-suave px-1">Plantão Total</span>
							</p>
							<p v-if="col.nome === 'Validação'" class="mt-1 text-xs text-texto-suave">gerente ✓ · RH {{ x.aprovado_rh ? "✓" : "pendente" }}</p>
							<template v-if="col.nome === 'Banco Ativo'">
								<p class="mt-1 flex flex-wrap gap-1 text-xs">
									<span v-if="x.limite" class="rounded px-1" :class="x.plantoes_mes >= x.limite && !x.liberado_no_mes ? 'bg-alerta-suave text-alerta-texto' : 'bg-superficie-suave'" :title="'Plantões no mês'">
										{{ x.plantoes_mes }}/{{ x.limite }} no mês<template v-if="x.liberado_no_mes"> (liberado)</template>
									</span>
									<span v-if="x.cref_vencido" class="rounded bg-perigo-suave px-1 text-perigo-texto">CREF vencido</span>
									<span v-else-if="x.cref_vencendo" class="rounded bg-alerta-suave px-1 text-alerta-texto">CREF vencendo</span>
								</p>
								<div class="mt-1 flex flex-wrap gap-1">
									<button v-if="!x.employee" type="button" class="rounded border border-borda px-2 py-0.5 text-xs" @click="convidar(x)">Convidar…</button>
									<button type="button" class="rounded border border-borda px-2 py-0.5 text-xs" @click="documentos(x)">Documentos</button>
									<button v-if="funil.data?.rh && x.limite && x.plantoes_mes >= x.limite && !x.liberado_no_mes" type="button" class="rounded border border-borda px-2 py-0.5 text-xs" @click="liberarLimite(x)">Liberar limite</button>
								</div>
							</template>
						</article>
					</li>
				</ul>
			</section>
		</div>

		<details v-if="funil.data?.fora?.length" class="rounded-md border border-borda p-2 text-sm">
			<summary class="cursor-pointer font-medium">Recusados e suspensos ({{ funil.data.fora.length }})</summary>
			<ul class="mt-2 divide-y divide-borda">
				<li v-for="x in funil.data.fora" :key="x.name" class="flex flex-wrap items-center justify-between gap-2 py-1">
					<button type="button" class="text-left underline-offset-2 hover:underline" @click="aberto = x.name">{{ x.nome }}</button>
					<span class="text-xs text-texto-suave">{{ x.etapa }}{{ x.motivo ? ` · ${x.motivo}` : "" }}</span>
				</li>
			</ul>
		</details>

		<DialogoTexto v-if="dialogo" :aberto="true" v-bind="dialogo" @fechar="dialogo = null" @concluido="liberado" />
		<GavetaTalento v-if="aberto" :nome="aberto" :rh="Boolean(funil.data?.rh)" @fechar="aberto = ''" @mudou="funil.reload()" />

		<Teleport to="body">
			<div v-if="convite" class="fixed inset-0 z-[60] flex items-center justify-center p-4" @keydown.esc="convite = null">
				<div class="absolute inset-0 bg-black/40" aria-hidden="true" @click="convite = null"></div>
				<form role="dialog" aria-modal="true" aria-labelledby="titulo-convite" class="relative w-full max-w-md rounded-lg border border-borda bg-superficie p-5 shadow-xl" @submit.prevent="enviarConvite">
					<h2 id="titulo-convite" class="text-lg font-semibold">Convidar {{ convite.nome }}</h2>
					<div class="mt-3 flex gap-3 text-sm" role="radiogroup" aria-label="Para qual vaga">
						<label class="flex items-center gap-1"><input v-model="novaVaga" type="radio" :value="true" /> Nova convocação rápida (criar vaga agora)</label>
						<label class="flex items-center gap-1" :class="!vagas.length ? 'opacity-50' : ''"><input v-model="novaVaga" type="radio" :value="false" :disabled="!vagas.length" /> Vaga aberta ({{ vagas.length }})</label>
					</div>
					<div v-if="novaVaga" class="mt-2 grid grid-cols-3 gap-2 text-sm" data-testid="convocacao-rapida">
						<label class="flex flex-col">Data<input v-model="nova.data" type="date" class="campo mt-1" required /></label>
						<label class="flex flex-col">Início<input v-model="nova.inicio" type="time" class="campo mt-1" required /></label>
						<label class="flex flex-col">Fim<input v-model="nova.fim" type="time" class="campo mt-1" required /></label>
						<label class="col-span-3 flex flex-col">Aula (opcional)<input v-model="nova.modalidade_aula" class="campo mt-1" placeholder="ex.: Spinning" /></label>
					</div>
					<label v-else class="mt-3 flex flex-col text-sm">
						Vaga aberta
						<select v-model="vaga" class="campo mt-1" required>
							<option v-for="v in vagas" :key="v.name" :value="v.name">{{ dataBR(v.data) }} · {{ v.horario }}{{ v.designation ? ` · ${v.designation}` : "" }}</option>
						</select>
					</label>
					<p class="mt-2 text-xs text-texto-suave">A oferta segue as travas de sempre (CREF, termo, limite do mês e hora-aula em horas cheias). O primeiro que aceitar fica com a vaga.</p>
					<div class="mt-4 flex justify-end gap-2">
						<button type="button" class="rounded-md border border-borda px-3 py-1.5 text-sm" @click="convite = null">Cancelar</button>
						<button type="submit" class="rounded-md bg-primario-forte px-3 py-1.5 text-sm font-medium text-sobre-primario disabled:opacity-50" :disabled="novaVaga ? !(nova.data && nova.inicio && nova.fim) : !vaga">Enviar oferta</button>
					</div>
				</form>
			</div>
		</Teleport>
	</section>
</template>

<script setup>
// Funil do Banco de Talentos (docs/PRD-banco-talentos-v2.md, seção 3): Triagem → Entrevista → Validação → Banco Ativo,
// com os filtros da busca SOS e o "Convidar" para uma vaga aberta ou uma convocação rápida (v3: cria a vaga na hora). As colunas vêm do servidor (banco_talentos.funil).
import { computed, reactive, ref, watch } from "vue";
import { call, createResource } from "frappe-ui";
import DialogoTexto from "@/components/DialogoTexto.vue";
import GavetaTalento from "@/components/talentos/GavetaTalento.vue";
import { mensagem } from "@/utils/erros";
import { dataBR } from "@/utils/tempo";

const props = defineProps({ company: { type: String, required: true } });
const TURNOS = ["Manhã", "Tarde", "Noite", "FDS"];
const filtro = reactive({ designation: "", modalidade: "", turno: "", estrelas: "", busca: "" });
const aberto = ref("");
const aviso = ref("");
const convite = ref(null);
const vagas = ref([]);
const vaga = ref("");
const novaVaga = ref(true);
const dialogo = ref(null);
const BT = "hrms_secullum_brasil.apuracao.banco_talentos";

async function documentos(x) {
	try {
		const d = await call(`${BT}.documentos`, { prestador: x.name });
		const urls = [d.cref_foto, d.comprovante_endereco].filter(Boolean);
		urls.forEach((u) => window.open(u, "_blank", "noopener"));
		if (!urls.length) aviso.value = "Sem documentos anexados.";
	} catch (e) {
		aviso.value = mensagem(e);
	}
}
function liberarLimite(x) {
	dialogo.value = {
		titulo: `Liberar ${x.nome} acima do limite neste mês`,
		descricao: "O limite de plantões evita a habitualidade do prestador (risco de vínculo). A liberação fica registrada com o motivo.",
		rotuloConfirmar: "Liberar",
		enviar: ({ texto }) => call(`${BT}.liberar_mes`, { prestador: x.name, motivo: texto }),
	};
}
function liberado() {
	dialogo.value = null;
	aviso.value = "Limite liberado neste mês.";
	funil.reload();
}
const nova = reactive({ data: "", inicio: "", fim: "", modalidade_aula: "" });

const funil = createResource({
	url: "hrms_secullum_brasil.apuracao.banco_talentos.funil",
	makeParams: () => ({ company: props.company, ...Object.fromEntries(Object.entries(filtro).filter(([, v]) => v)) }),
	auto: true,
});
let atraso;
watch(
	() => [props.company, { ...filtro }],
	() => {
		clearTimeout(atraso);
		atraso = setTimeout(() => funil.reload(), 300);
	},
	{ deep: true }
);
const colunas = computed(() => funil.data?.colunas || ["Triagem", "Entrevista", "Validação", "Banco Ativo"].map((nome) => ({ nome, itens: [] })));

function estrelas(x) {
	const n = Math.max(x.nota_plantoes || 0, x.nota_entrevista || 0);
	return n ? n.toFixed(1) : "";
}

async function convidar(x) {
	aviso.value = "";
	try {
		vagas.value = await call("hrms_secullum_brasil.apuracao.cobertura.vagas_abertas", { company: props.company });
		vaga.value = vagas.value[0]?.name || "";
		novaVaga.value = !vagas.value.length;
		Object.assign(nova, { data: new Date().toLocaleDateString("sv-SE"), inicio: "", fim: "", modalidade_aula: "" });
		convite.value = x;
	} catch (e) {
		aviso.value = mensagem(e);
	}
}
async function enviarConvite() {
	try {
		if (novaVaga.value) await call("hrms_secullum_brasil.apuracao.cobertura.convocacao_rapida", { prestador: convite.value.name, company: props.company, ...nova });
		else await call("hrms_secullum_brasil.apuracao.cobertura.convidar", { vaga: vaga.value, prestador: convite.value.name });
		aviso.value = `Oferta enviada a ${convite.value.nome}.`;
		convite.value = null;
	} catch (e) {
		aviso.value = mensagem(e);
		convite.value = null;
	}
}
</script>

<style scoped>
.campo {
	@apply rounded-md border border-borda bg-superficie px-2 py-1.5 text-sm text-texto;
}
</style>
