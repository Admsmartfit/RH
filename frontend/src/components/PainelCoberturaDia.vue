<template>
	<Balao :aberto="Boolean(painel)" :ancora="ancora" :titulo="titulo" @fechar="emit('fechar')">
		<div v-if="painel" class="mt-2 space-y-3 text-sm" data-testid="painel-cobertura-dia">
			<p v-if="painel.titular" class="text-texto-suave">
				{{ painel.titular.nome }} folga em {{ painel.dia_semana }} {{ dataBR(painel.data) }}
				<template v-if="painel.turno_removido.length"> · turno anterior: {{ faixas(painel.turno_removido) }}</template>
			</p>
			<div v-if="painel.barra.length" data-testid="barra-do-dia">
				<div class="flex h-5 w-full overflow-hidden rounded border border-borda">
					<div
						v-for="t in painel.barra"
						:key="t.inicio"
						class="h-full border-r border-white/60 last:border-r-0"
						:class="corTrecho(t)"
						:style="{ width: `${t.largura}%` }"
						:title="`${t.inicio}–${t.fim}: ${t.pessoas ? t.nomes.join(', ') : 'ninguém'}`"
					></div>
				</div>
				<div class="mt-0.5 flex justify-between text-[10px] text-texto-suave">
					<span>{{ painel.barra[0].inicio }}</span>
					<span>vermelho = ninguém · amarelo = 1 · verde = 2+</span>
					<span>{{ painel.barra[painel.barra.length - 1].fim }}</span>
				</div>
			</div>

			<div v-if="painel.coberto" class="rounded bg-conforme-suave px-2 py-1 text-conforme-texto" data-testid="coberto">
				✓ Coberto<template v-if="painel.quem_cobre.length"> — {{ painel.quem_cobre.join(", ") }} já {{ painel.quem_cobre.length > 1 ? "estão" : "está" }} nesse horário</template>
			</div>
			<ul v-else class="space-y-1">
				<li v-for="f in painel.faixas" :key="f.inicio" class="rounded bg-alerta-suave px-2 py-1 text-alerta-texto">
					{{ f.inicio }}–{{ f.fim }} · {{ duracao(f.minutos) }} sem ninguém
				</li>
			</ul>

			<div v-if="!painel.coberto && sugestao" class="rounded border-2 border-primaria p-2" data-testid="sugestao">
				<p class="text-xs text-texto-suave">Sugestão</p>
				<p class="font-medium">{{ sugestao.colega.nome }}: {{ botao(sugestao.opcao) }}</p>
				<button
					type="button"
					class="mt-1 rounded bg-primaria px-3 py-1 text-sm text-white"
					:disabled="ocupado"
					@click="emit('ajustar', { employee: sugestao.colega.employee, periodos: sugestao.opcao.periodos })"
				>
					Aplicar
				</button>
			</div>

			<details v-if="painel.colegas.length" :open="painel.coberto ? false : !sugestao">
				<summary class="cursor-pointer text-xs text-texto-suave">
					{{ painel.coberto ? "Ajustar mesmo assim" : `Ver outras opções (${painel.colegas.length})` }}
				</summary>
				<ul class="mt-1 space-y-2">
					<li v-for="c in painel.colegas" :key="c.employee" class="rounded border border-borda p-2" :data-testid="`colega-${c.employee}`">
						<div class="flex flex-wrap items-baseline justify-between gap-2">
							<span class="font-medium">{{ c.nome }}</span>
							<span class="text-xs text-texto-suave">{{ duracao(c.minutos_semana) }} / {{ duracao(c.teto_semanal) }}</span>
						</div>
						<p class="text-xs text-texto-suave">{{ c.trabalha_no_dia ? faixas(c.periodos) : `De folga ${painel.dia_semana.toLowerCase()}` }}</p>
						<div class="mt-1 flex flex-wrap gap-1">
							<button
								v-for="o in c.opcoes"
								:key="o.rotulo"
								type="button"
								class="rounded border border-borda px-2 py-0.5 text-xs"
								:class="o.cobre_minutos ? 'font-semibold' : ''"
								:disabled="ocupado"
								@click="emit('ajustar', { employee: c.employee, periodos: o.periodos })"
							>
								{{ botao(o) }}
							</button>
							<button type="button" class="px-2 py-0.5 text-xs underline" :disabled="ocupado" @click="emit('outro', c)">Outro horário…</button>
							<button
								v-if="painel.alterados.includes(c.employee)"
								type="button"
								class="px-2 py-0.5 text-xs underline text-alerta-texto"
								:disabled="ocupado"
								@click="emit('desfazer', c.employee)"
							>
								Desfazer
							</button>
						</div>
					</li>
				</ul>
			</details>
			<p v-if="!painel.colegas.length && !painel.coberto" class="text-xs text-texto-suave">Nenhum colega pode cobrir sem quebra.</p>

			<details v-if="painel.bloqueados.length">
				<summary class="cursor-pointer text-xs text-texto-suave">Ver quem não pode ({{ painel.bloqueados.length }})</summary>
				<ul class="mt-1 space-y-1 text-xs">
					<li v-for="b in painel.bloqueados" :key="b.employee">
						<span class="font-medium">{{ b.nome }}</span>: {{ b.motivo }}
						<button
							v-if="painel.alterados.includes(b.employee)"
							type="button"
							class="ml-1 underline text-alerta-texto"
							:disabled="ocupado"
							@click="emit('desfazer', b.employee)"
						>
							Desfazer
						</button>
					</li>
				</ul>
			</details>

			<p class="text-xs text-texto-suave">Tudo fica em rascunho até você clicar em Publicar.</p>
			<button type="button" class="rounded bg-primaria px-3 py-1 text-sm text-white" @click="emit('fechar')">Concluir cobertura</button>
		</div>
	</Balao>
</template>

<script setup>
// Cobertura do dia (docs/PRD-folga-casada-5x2.md, passo 3): faixas, colegas e opções vêm do servidor
// (`painel_cobertura_dia`, engine/folga_casada.py); a tela só mostra e devolve o clique.
import { computed } from "vue";
import Balao from "@/components/Balao.vue";
import { dataBR } from "@/utils/tempo";

const props = defineProps({
	painel: { type: Object, default: null },
	ancora: { type: Object, default: null },
	ocupado: { type: Boolean, default: false },
});
const emit = defineEmits(["ajustar", "desfazer", "outro", "fechar"]);

const titulo = computed(() => (props.painel ? `Cobertura — ${props.painel.dia_semana} ${dataBR(props.painel.data)}` : ""));

// A primeira opção que fecha buraco do primeiro colega (o servidor já manda na ordem de preferência).
const sugestao = computed(() => {
	for (const colega of props.painel?.colegas || []) {
		const opcao = colega.opcoes.find((o) => o.cobre_minutos);
		if (opcao) return { colega, opcao };
	}
	return null;
});

function botao(o) {
	return `${o.rotulo} (${faixas(o.periodos)})`;
}

function corTrecho(t) {
	if (!t.pessoas) return "bg-red-400";
	return t.pessoas === 1 ? "bg-yellow-300" : "bg-green-400";
}

function faixas(periodos) {
	return periodos.map(([a, b]) => `${a}–${b}`).join(" / ");
}

function duracao(min) {
	const h = Math.floor(min / 60);
	const m = min % 60;
	return m ? `${h}h${String(m).padStart(2, "0")}` : `${h}h`;
}
</script>
