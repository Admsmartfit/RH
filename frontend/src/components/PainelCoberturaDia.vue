<template>
	<Balao :aberto="Boolean(painel)" :ancora="ancora" :titulo="titulo" @fechar="emit('fechar')">
		<div v-if="painel" class="mt-2 space-y-3 text-sm" data-testid="painel-cobertura-dia">
			<p v-if="painel.titular" class="text-texto-suave">
				{{ painel.titular.nome }} folga em {{ painel.dia_semana }} {{ dataBR(painel.data) }}
				<template v-if="painel.turno_removido.length"> · turno anterior: {{ faixas(painel.turno_removido) }}</template>
			</p>
			<p class="text-xs text-texto-suave">Aberto {{ painel.funcionamento }}</p>
			<div v-if="painel.coberto" class="rounded bg-conforme-suave px-2 py-1 text-conforme-texto" data-testid="coberto">
				Coberto — nenhuma hora sem instrutor
			</div>
			<ul v-else class="space-y-1">
				<li v-for="f in painel.faixas" :key="f.inicio" class="rounded bg-alerta-suave px-2 py-1 text-alerta-texto">
					{{ f.inicio }}–{{ f.fim }} · {{ duracao(f.minutos) }} sem ninguém
				</li>
			</ul>

			<ul class="space-y-2">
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
							:title="faixas(o.periodos)"
							:disabled="ocupado"
							@click="emit('ajustar', { employee: c.employee, periodos: o.periodos })"
						>
							{{ o.rotulo }}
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
			<p v-if="!painel.colegas.length" class="text-xs text-texto-suave">Nenhum colega pode cobrir sem quebra.</p>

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

function faixas(periodos) {
	return periodos.map(([a, b]) => `${a}–${b}`).join(" / ");
}

function duracao(min) {
	const h = Math.floor(min / 60);
	const m = min % 60;
	return m ? `${h}h${String(m).padStart(2, "0")}` : `${h}h`;
}
</script>
