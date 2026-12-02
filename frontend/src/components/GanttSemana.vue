<template>
	<!-- Gantt da semana (02/12/2026): uma linha por pessoa com os turnos e a ocupação por hora; posições do servidor
	(cockpit_escala.semana → engine/escala_gantt.py) -->
	<div v-if="aberto" class="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/50 p-2 sm:p-6" @click.self="emit('fechar')">
		<section class="w-full max-w-5xl rounded-lg border border-borda bg-superficie p-3 shadow-xl" role="dialog" aria-modal="true" aria-labelledby="titulo-gantt">
			<header class="mb-2 flex flex-wrap items-center gap-2">
				<h2 id="titulo-gantt" class="flex-1 text-base font-semibold">
					Ocupação da semana{{ cargo ? ` — ${cargo}` : "" }}
					<span v-if="dados" class="block text-xs font-normal text-texto-suave">{{ dataBR(dados.inicio) }} a {{ dataBR(dados.fim) }}</span>
				</h2>
				<button type="button" class="acao" aria-label="Semana anterior" @click="mover(-7)">‹ Anterior</button>
				<button type="button" class="acao" @click="mover(0, true)">Esta semana</button>
				<button type="button" class="acao" aria-label="Próxima semana" @click="mover(7)">Próxima ›</button>
				<button type="button" class="acao" @click="emit('fechar')">Fechar</button>
			</header>

			<div v-if="dados" class="mb-2 flex flex-wrap gap-1" role="tablist" aria-label="Dia da semana">
				<button
					v-for="(d, i) in dados.dias"
					:key="d.data"
					type="button"
					role="tab"
					:aria-selected="i === dia ? 'true' : 'false'"
					class="rounded-md border px-2 py-1 text-xs"
					:class="i === dia ? 'border-primario bg-primario-suave font-semibold' : 'border-borda'"
					@click="dia = i"
				>
					{{ NOMES[i] }} {{ dataBR(d.data).slice(0, 5) }}
				</button>
			</div>

			<p v-if="recurso.loading" class="text-sm text-texto-suave">Carregando…</p>
			<p v-else-if="recurso.error" class="text-sm text-perigo-texto">{{ mensagem(recurso.error) }}</p>
			<div v-else-if="atual" class="overflow-x-auto">
				<div class="min-w-[640px] text-xs">
					<!-- régua de horas e ocupação -->
					<div class="flex">
						<div class="w-40 shrink-0"></div>
						<div class="flex flex-1">
							<div v-for="o in atual.ocupacao" :key="o.hora" class="flex-1 border-l border-borda px-0.5 text-center">
								<div class="text-texto-suave">{{ o.hora.slice(0, 2) }}h</div>
								<div class="font-semibold" :class="o.pessoas ? '' : 'text-perigo-texto'" :title="`${o.pessoas} pessoa(s) às ${o.hora}`">{{ o.pessoas }}</div>
							</div>
						</div>
					</div>
					<p v-if="!atual.pessoas.length" class="py-3 text-texto-suave">Ninguém neste filtro.</p>
					<div v-for="p in atual.pessoas" :key="p.employee" class="flex items-center border-t border-borda py-1">
						<div class="w-40 shrink-0 truncate pr-2" :title="p.nome">
							{{ p.nome }}<span class="block truncate text-texto-suave">{{ p.barras.length ? p.cargo : p.situacao }}</span>
						</div>
						<div class="relative h-6 flex-1 rounded bg-superficie-suave">
							<div
								v-for="(b, n) in p.barras"
								:key="n"
								class="absolute top-0 h-6 overflow-hidden rounded bg-primario px-1 leading-6 text-sobre-primario"
								:style="{ left: `${b.esquerda}%`, width: `${b.largura}%` }"
								:title="`${p.nome}: ${b.inicio}-${b.fim}`"
							>
								{{ b.inicio }}-{{ b.fim }}
							</div>
						</div>
					</div>
				</div>
			</div>
		</section>
	</div>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { createResource } from "frappe-ui";
import { mensagem } from "@/utils/erros";
import { dataBR } from "@/utils/tempo";

const NOMES = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
const props = defineProps({
	aberto: { type: Boolean, default: false },
	company: { type: String, default: "" },
	cargo: { type: String, default: "" },
	inicio: { type: String, default: "" }, // uma data da semana (ISO)
});
const emit = defineEmits(["fechar"]);

const hojeISO = () => new Date().toISOString().slice(0, 10);
const referencia = ref(props.inicio || hojeISO());
const dia = ref(0);

const recurso = createResource({
	url: "hrms_secullum_brasil.apuracao.cockpit_escala.semana",
	makeParams: () => ({ inicio: referencia.value, company: props.company, designation: props.cargo || null }),
});
const dados = computed(() => recurso.data);
const atual = computed(() => dados.value?.dias?.[dia.value]);

function carregar() {
	if (props.aberto && props.company) recurso.reload();
}
watch(
	() => [props.aberto, props.company, props.cargo],
	() => {
		if (props.aberto) {
			referencia.value = props.inicio || hojeISO();
			const hoje = new Date().getDay();
			dia.value = hoje === 0 ? 6 : hoje - 1;
		}
		carregar();
	}
);

function mover(dias, hoje = false) {
	const d = hoje ? new Date() : new Date(`${(dados.value?.inicio || referencia.value)}T12:00:00`);
	d.setDate(d.getDate() + dias);
	referencia.value = d.toISOString().slice(0, 10);
	carregar();
}
</script>

<style scoped>
.acao {
	@apply rounded-md border border-borda px-3 py-1.5 text-sm hover:bg-primario-suave;
}
</style>
