<template>
	<div class="min-h-screen bg-fundo text-texto">
		<a
			href="#conteudo"
			class="sr-only-focusable absolute left-2 top-2 z-50 rounded bg-superficie px-3 py-2 text-sm"
			@click.prevent="irParaConteudo"
		>
			Pular para o conteúdo
		</a>
		<header class="sticky top-0 z-30 border-b border-borda bg-superficie/95 backdrop-blur">
			<!-- RH, 13/11/2026: menu, Ajuda e usuário numa linha; filtros na linha de baixo (o conteúdo sobe) -->
			<div class="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2 md:px-4 lg:flex-nowrap">
				<p class="shrink-0 text-base font-semibold">Painel de ponto</p>
				<!-- celular (02/12/2026): o menu vira uma faixa que rola para o lado, em vez de ocupar várias linhas -->
				<nav aria-label="Telas do painel" class="order-last -mx-3 min-w-0 basis-[calc(100%+1.5rem)] overflow-x-auto md:flex-1 px-3 md:order-none md:mx-0 md:w-auto md:overflow-visible md:px-0">
					<ul class="flex flex-nowrap gap-0.5 text-sm md:flex-wrap">
						<li v-for="item in menu" :key="item.nome">
							<router-link
								:to="{ name: item.nome, query: route.query }"
								class="whitespace-nowrap rounded-md px-2.5 py-1.5 font-medium text-texto-suave hover:bg-superficie-suave"
								active-class="!bg-primario-suave !text-primario-texto"
								:exact-active-class="item.exato ? '!bg-primario-suave !text-primario-texto' : ''"
								:aria-label="item.contador && tarefas.data?.abertas ? `${item.rotulo}, ${tarefas.data.abertas} aberta(s)` : item.rotulo"
							>
								{{ item.rotulo }}
								<!-- docs/PRD-quadro-tarefas.md: minhas abertas; vermelho quando alguma atrasou -->
								<span
									v-if="item.contador && tarefas.data?.abertas"
									class="ml-0.5 rounded-full px-1.5 text-[10px] font-semibold"
									:class="tarefas.data.atrasadas ? 'bg-perigo text-white' : 'bg-superficie-suave text-texto-suave'"
									aria-hidden="true"
								>
									{{ tarefas.data.abertas }}
								</span>
							</router-link>
						</li>
						<li v-if="sessao.data?.pode_abrir_desk">
							<a href="/app/ponto" class="whitespace-nowrap rounded-md px-2.5 py-1.5 font-medium text-texto-suave hover:bg-superficie-suave">
								Abrir no Desk
							</a>
						</li>
					</ul>
				</nav>
				<div class="ml-auto flex shrink-0 items-center gap-3">
					<SinoTarefas />
					<!-- docs/PRD-ajuda-nahel.md: ajuda passo a passo (Ctrl+K) -->
					<NahelAssistente v-if="sessao.data?.nahel" />
					<button v-if="!route.meta.semFiltros" type="button" class="rounded-md border border-borda px-2 py-1 text-xs md:hidden" :aria-expanded="String(verFiltros)" aria-controls="filtros-painel" @click="verFiltros = !verFiltros">
						Filtros
					</button>
					<p class="hidden max-w-[10rem] truncate text-sm text-texto-suave sm:block" :title="sessao.data?.nome">{{ sessao.data?.nome }}</p>
				</div>
			</div>
			<!-- telas com filtros próprios (Tarefas, Conferência da folha) não mostram os de cima -->
			<div v-if="!route.meta.semFiltros" id="filtros-painel" class="mx-auto max-w-7xl px-3 pb-2 md:block md:px-4" :class="verFiltros ? 'block' : 'hidden'">
				<FiltrosPeriodo />
			</div>
		</header>
		<main id="conteudo" tabindex="-1" class="mx-auto max-w-7xl px-3 py-4 focus:outline-none md:px-4 md:py-6">
			<router-view />
		</main>
	</div>
</template>

<script setup>
import { computed, provide, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { createResource } from "frappe-ui";
import FiltrosPeriodo from "@/components/FiltrosPeriodo.vue";
import NahelAssistente from "@/components/NahelAssistente.vue";
import SinoTarefas from "@/components/tarefas/SinoTarefas.vue";

const route = useRoute();
const verFiltros = ref(false); // no celular os filtros ficam recolhidos

// docs/PRD-quadro-tarefas.md: o número no menu "Tarefas" (minhas abertas e atrasadas); recontado a cada troca de tela
const tarefas = createResource({ url: "hrms_secullum_brasil.apuracao.tarefas.contagem", auto: true });
watch(
	() => route.fullPath,
	() => tarefas.reload()
);
provide("tarefas", tarefas);

// `soAdmin: true` = item só do administrador (o servidor também recusa)
const MENU = [
	{ nome: "Cockpit", rotulo: "Cockpit", exato: true },
	{ nome: "Inconsistencias", rotulo: "Inconsistências" },
	{ nome: "Cartao", rotulo: "Cartão ponto" },
	{ nome: "Escalas", rotulo: "Escalas" },
	{ nome: "Tarefas", rotulo: "Tarefas", contador: true },
	{ nome: "Termos", rotulo: "Termos" },
	{ nome: "BancoTalentos", rotulo: "Banco de Talentos" },
	{ nome: "ConferenciaFolha", rotulo: "Conferência da folha", soRH: true },
	{ nome: "Colaborador", rotulo: "Colaborador" },
];
const menu = computed(() => MENU.filter(
		(item) => (!item.soAdmin || sessao.data?.admin) && (!item.soRH || sessao.data?.pode_abrir_desk),
	));

function irParaConteudo() {
	const conteudo = document.getElementById("conteudo");
	conteudo?.focus();
	conteudo?.scrollIntoView({ block: "start" });
}

const sessao = createResource({
	url: "hrms_secullum_brasil.apuracao.painel.sessao",
	auto: true,
	cache: "ponto-sessao",
});
provide("sessao", sessao);
</script>
