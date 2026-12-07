<template>
	<!-- Gantt da semana (02/12/2026; semana inteira e faixas sem ninguém em vermelho, 07/12/2026): uma linha por pessoa com os turnos e a ocupação por hora; posições do servidor
	(cockpit_escala.semana → engine/escala_gantt.py) -->
	<div v-if="aberto" class="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/50 p-2 sm:p-6" @click.self="emit('fechar')">
		<section class="w-full max-w-7xl rounded-lg border border-borda bg-superficie p-3 shadow-xl" role="dialog" aria-modal="true" aria-labelledby="titulo-gantt">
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

			<p class="mb-2 flex items-center gap-2 text-[11px] text-texto-suave">
				<span class="inline-block h-1.5 w-6 rounded bg-perigo"></span>
				Sem ninguém trabalhando (no horário de funcionamento), desde a saída de quem está na linha até a chegada do próximo.
			</p>
			<p v-if="recurso.loading" class="text-sm text-texto-suave">Carregando…</p>
			<p v-else-if="recurso.error" class="text-sm text-perigo-texto">{{ mensagem(recurso.error) }}</p>
			<div v-else-if="dados" class="max-h-[75vh] overflow-auto">
				<div class="min-w-[640px] text-[11px] leading-tight">
					<section v-for="(d, i) in dados.dias" :key="d.data" class="mb-3" :aria-label="`${NOMES[i]} ${dataBR(d.data)}`">
						<!-- régua de horas e ocupação do dia -->
						<div class="sticky top-0 z-10 flex bg-superficie">
							<div class="w-36 shrink-0 font-semibold" :class="d.data === hojeISO() ? 'text-primario-texto' : ''">
								{{ NOMES[i] }} {{ dataBR(d.data).slice(0, 5) }}
							</div>
							<div class="flex flex-1">
								<div v-for="o in d.ocupacao" :key="o.hora" class="flex-1 border-l border-borda text-center">
									<div class="text-texto-suave">{{ o.hora.slice(0, 2) }}</div>
									<div class="font-semibold" :class="o.pessoas ? '' : 'text-perigo-texto'" :title="`${o.pessoas} pessoa(s) às ${o.hora}`">{{ o.pessoas }}</div>
								</div>
							</div>
						</div>
						<p v-if="!d.pessoas.length" class="py-1 text-texto-suave">Ninguém neste filtro.</p>
						<div v-if="d.sem_ninguem.length" class="flex items-center border-t border-borda py-0.5">
							<div class="w-36 shrink-0 pr-2 text-perigo-texto">Ninguém escalado</div>
							<div class="relative h-4 flex-1">
								<div v-for="(f, n) in d.sem_ninguem" :key="n" class="furo" :style="posicao(f)" :title="`Sem ninguém: ${f.inicio}-${f.fim}`"></div>
							</div>
						</div>
						<div v-for="p in d.pessoas" :key="p.employee" class="flex items-center border-t border-borda py-0.5">
							<div class="w-36 shrink-0 truncate pr-2" :title="`${p.nome} — ${p.barras.length ? p.cargo : p.situacao}`">
								{{ p.nome }}<span v-if="!p.barras.length" class="text-texto-suave"> · {{ p.situacao }}</span>
							</div>
							<div class="relative h-4 flex-1 rounded bg-superficie-suave">
								<div
									v-for="(b, n) in p.barras"
									:key="n"
									class="absolute top-0 h-4 overflow-hidden whitespace-nowrap rounded bg-primario px-1 leading-4 text-sobre-primario"
									:style="posicao(b)"
									:title="`${p.nome}: ${b.inicio}-${b.fim}`"
								>
									{{ b.inicio }}-{{ b.fim }}
								</div>
								<div v-for="(f, n) in p.sem_ninguem" :key="`f${n}`" class="furo" :style="posicao(f)" :title="`Sem ninguém: ${f.inicio}-${f.fim}`"></div>
							</div>
						</div>
					</section>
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

const recurso = createResource({
	url: "hrms_secullum_brasil.apuracao.cockpit_escala.semana",
	makeParams: () => ({ inicio: referencia.value, company: props.company, designation: props.cargo || null }),
});
const dados = computed(() => recurso.data);
const posicao = (b) => ({ left: `${b.esquerda}%`, width: `${b.largura}%` });

function carregar() {
	if (props.aberto && props.company) recurso.reload();
}
watch(
	() => [props.aberto, props.company, props.cargo],
	() => {
		if (props.aberto) {
			referencia.value = props.inicio || hojeISO();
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
.furo {
	@apply absolute top-1/2 h-1.5 -translate-y-1/2 rounded bg-perigo;
}
.acao {
	@apply rounded-md border border-borda px-3 py-1.5 text-sm hover:bg-primario-suave;
}
</style>
