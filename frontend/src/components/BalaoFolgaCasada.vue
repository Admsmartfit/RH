<template>
	<Balao :aberto="Boolean(pedido)" :ancora="pedido?.ancora" :titulo="titulo" @fechar="emit('fechar')">
		<div v-if="pedido" class="mt-2 space-y-2 text-sm" data-testid="balao-folga-casada">
			<p class="text-texto-suave">
				No regime vigente, {{ pedido.nome || "o colaborador" }} precisa de mais uma folga nesta semana. Qual dia útil ele folga?
			</p>
			<ul class="space-y-1">
				<li v-for="d in pedido.dias" :key="d.data">
					<button
						type="button"
						class="w-full rounded border px-2 py-1.5 text-left"
						:class="d.permitido ? (d.sem_quebra ? 'border-conforme' : 'border-alerta') : 'cursor-not-allowed opacity-50'"
						:disabled="!d.permitido || ocupado"
						:data-testid="`folga-${d.data}`"
						@click="emit('escolher', d)"
					>
						<span class="font-medium">{{ d.dia_semana }} {{ dataBR(d.data) }}</span>
						<span class="text-texto-suave"> — {{ turno(d) }}</span>
						<span v-if="!d.permitido || !d.sem_quebra" class="block text-xs" :class="d.permitido ? 'text-alerta-texto' : 'text-texto-suave'">
							{{ d.motivo }}
						</span>
					</button>
				</li>
			</ul>
			<button type="button" class="text-xs underline text-texto-suave" :disabled="ocupado" @click="emit('sem-folga')">
				Só escalar no fim de semana (sem dar folga)
			</button>
			<p class="text-xs text-texto-suave">Fechar sem escolher não grava nada.</p>
		</div>
	</Balao>
</template>

<script setup>
// Folga casada 5x2 (docs/PRD-folga-casada-5x2.md, passo 2): os dias vêm do servidor (`verificar_folga_casada`).
import { computed } from "vue";
import Balao from "@/components/Balao.vue";
import { dataBR } from "@/utils/tempo";

const props = defineProps({
	pedido: { type: Object, default: null }, // { ancora, nome, data, dias }
	ocupado: { type: Boolean, default: false },
});
const emit = defineEmits(["escolher", "sem-folga", "fechar"]);

const titulo = computed(() => (props.pedido ? `Folga da semana — ${dataBR(props.pedido.data)}` : ""));

function turno(d) {
	if (!d.periodos.length) return d.situacao || "sem turno";
	return `turno atual: ${d.periodos.map(([a, b]) => `${a}–${b}`).join(" / ")}`;
}
</script>
