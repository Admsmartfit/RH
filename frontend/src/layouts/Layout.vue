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
			<!-- 04/12/2026: menu agrupado (poucos itens no topo, telas parecidas juntas, conta e tema no menu do usuário);
			no celular, um botão "Menu" abre a lista inteira em vez da faixa que rolava para o lado -->
			<div class="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2 md:flex-nowrap md:px-4">
				<router-link :to="{ name: 'Cockpit', query: route.query }" class="shrink-0 text-base font-semibold">Painel de ponto</router-link>
				<nav
					id="menu-painel"
					ref="navRef"
					aria-label="Telas do painel"
					class="order-last basis-full md:order-none md:block md:basis-auto"
					:class="menuAberto ? 'block' : 'hidden'"
				>
					<ul class="flex flex-col gap-1 py-1 text-sm md:flex-row md:items-center md:gap-0.5 md:py-0">
						<li v-for="g in grupos" :key="g.id" class="relative">
							<router-link
								v-if="g.itens.length === 1 && !g.rotulo"
								:to="{ name: g.itens[0].nome, query: route.query }"
								class="item"
								active-class="ativo"
								:exact-active-class="g.itens[0].exato ? 'ativo' : ''"
								:aria-label="rotuloAcessivel(g.itens[0])"
							>
								{{ g.itens[0].rotulo }}
								<span v-if="g.itens[0].contador && tarefas.data?.abertas" class="contador" :class="tarefas.data.atrasadas ? 'bg-perigo text-white' : 'bg-superficie-suave text-texto-suave'" aria-hidden="true">
									{{ tarefas.data.abertas }}
								</span>
							</router-link>
							<template v-else>
								<button
									type="button"
									class="item hidden md:inline-flex"
									:class="grupoAtivo(g) ? 'ativo' : ''"
									:aria-expanded="String(aberto === g.id)"
									:aria-controls="`grupo-${g.id}`"
									@click="aberto = aberto === g.id ? null : g.id"
								>
									{{ g.rotulo }} <span aria-hidden="true" class="ml-1 text-[10px]">▾</span>
								</button>
								<p class="px-2.5 pt-2 text-xs font-semibold uppercase text-texto-suave md:hidden">{{ g.rotulo }}</p>
								<ul
									:id="`grupo-${g.id}`"
									class="md:absolute md:left-0 md:top-full md:z-40 md:mt-1 md:min-w-[13rem] md:rounded-md md:border md:border-borda md:bg-superficie md:p-1 md:shadow-lg"
									:class="aberto === g.id ? 'md:block' : 'md:hidden'"
								>
									<li v-for="item in g.itens" :key="item.nome">
										<router-link :to="{ name: item.nome, query: route.query }" class="item w-full" active-class="ativo">
											{{ item.rotulo }}
										</router-link>
									</li>
								</ul>
							</template>
						</li>
					</ul>
				</nav>
				<div class="ml-auto flex shrink-0 items-center gap-2 md:gap-3">
					<SinoTarefas />
					<!-- docs/PRD-ajuda-nahel.md: ajuda passo a passo (Ctrl+K) -->
					<NahelAssistente v-if="sessao.data?.nahel" />
					<button v-if="!route.meta.semFiltros" type="button" class="botao-topo md:hidden" :aria-expanded="String(verFiltros)" aria-controls="filtros-painel" @click="verFiltros = !verFiltros">
						Filtros
					</button>
					<button type="button" class="botao-topo md:hidden" :aria-expanded="String(menuAberto)" aria-controls="menu-painel" @click="menuAberto = !menuAberto">
						{{ menuAberto ? "Fechar" : "Menu" }}
					</button>
					<!-- menu do usuário: tema da tela e Desk -->
					<div ref="contaRef" class="relative">
						<button type="button" class="botao-topo max-w-[9rem] truncate" :aria-expanded="String(aberto === 'conta')" aria-controls="menu-conta" :title="sessao.data?.nome" @click="aberto = aberto === 'conta' ? null : 'conta'">
							<span class="hidden sm:inline">{{ sessao.data?.nome || "Conta" }}</span><span class="sm:hidden">Conta</span> <span aria-hidden="true" class="text-[10px]">▾</span>
						</button>
						<div v-if="aberto === 'conta'" id="menu-conta" class="absolute right-0 top-full z-40 mt-1 w-56 rounded-md border border-borda bg-superficie p-2 text-sm shadow-lg">
							<p class="truncate px-1 pb-2 font-medium">{{ sessao.data?.nome }}</p>
							<label class="block px-1 text-xs text-texto-suave" for="tema-painel">Tema da tela</label>
							<select id="tema-painel" :value="tema" class="mt-1 w-full rounded-md border border-borda bg-superficie px-2 py-1 text-sm text-texto" @change="aplicarTema($event.target.value)">
								<option v-for="t in TEMAS" :key="t.valor" :value="t.valor">{{ t.rotulo }}</option>
							</select>
							<a v-if="sessao.data?.pode_abrir_desk" href="/app/ponto" class="item mt-2 w-full">Abrir no Desk</a>
							<button type="button" class="item w-full text-left" @click="sair">Sair</button>
						</div>
					</div>
				</div>
			</div>
			<!-- telas com filtros próprios (Tarefas, Conferência da folha) não mostram os de cima -->
			<div v-if="!route.meta.semFiltros" id="filtros-painel" class="mx-auto max-w-7xl px-3 pb-2 md:block md:px-4" :class="verFiltros ? 'block' : 'hidden'">
				<FiltrosPeriodo />
			</div>
		</header>
		<main id="conteudo" tabindex="-1" class="mx-auto max-w-7xl px-3 py-4 focus:outline-none md:px-4 md:py-6">
			<p v-if="sessao.data?.somente_leitura" class="mb-3 rounded-md border border-alerta bg-alerta-suave px-3 py-2 text-sm text-alerta-texto" role="status">
				Acesso de sócio: você vê tudo, mas nada pode ser alterado.
			</p>
			<router-view />
		</main>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, provide, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { createResource } from "frappe-ui";
import FiltrosPeriodo from "@/components/FiltrosPeriodo.vue";
import { TEMAS, aplicarTema, tema } from "@/composables/tema";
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

// Menu agrupado: no topo só o que se usa todo dia; telas parecidas num grupo. `soRH` = RH Ponto e administrador
// (o servidor também recusa); `soAdmin` = só o administrador. Grupo sem `rotulo` = link direto.
const GRUPOS = [
	{ id: "cockpit", itens: [{ nome: "Cockpit", rotulo: "Cockpit", exato: true }] },
	{
		id: "ponto",
		rotulo: "Ponto",
		itens: [
			{ nome: "Inconsistencias", rotulo: "Inconsistências" },
			{ nome: "Cartao", rotulo: "Cartão ponto" },
			{ nome: "Termos", rotulo: "Termos" },
			{ nome: "ConferenciaFolha", rotulo: "Conferência eSocial", soRH: true },
			{ nome: "Consignados", rotulo: "Consignados", soRH: true, semSocio: true },
		],
	},
	{ id: "escalas", itens: [{ nome: "Escalas", rotulo: "Escalas" }] },
	{ id: "tarefas", itens: [{ nome: "Tarefas", rotulo: "Tarefas", contador: true }] },
	{
		id: "pessoas",
		rotulo: "Pessoas",
		itens: [
			{ nome: "Colaborador", rotulo: "Colaborador" },
			{ nome: "BancoTalentos", rotulo: "Banco de Talentos" },
			{ nome: "ModelosDocumento", rotulo: "Modelos de documentos", soRH: true },
			{ nome: "Acessos", rotulo: "Acessos", soRH: true },
		],
	},
];
const pode = (item) =>
	(!item.soAdmin || sessao.data?.admin) &&
	(!item.soRH || sessao.data?.pode_abrir_desk) &&
	(!item.semSocio || !sessao.data?.somente_leitura); // consignados: o sócio não vê (LGPD)
const grupos = computed(() =>
	GRUPOS.map((g) => ({ ...g, itens: g.itens.filter(pode) })).filter((g) => g.itens.length)
);
const aberto = ref(null); // grupo ou "conta" aberto
const menuAberto = ref(false); // celular
const navRef = ref(null);
const contaRef = ref(null);

function grupoAtivo(g) {
	return g.itens.some((i) => i.nome === route.name);
}
function rotuloAcessivel(item) {
	return item.contador && tarefas.data?.abertas ? `${item.rotulo}, ${tarefas.data.abertas} aberta(s)` : item.rotulo;
}
function fecharFora(evento) {
	if (navRef.value?.contains(evento.target) || contaRef.value?.contains(evento.target)) return;
	aberto.value = null;
}
function fecharEsc(evento) {
	if (evento.key === "Escape") aberto.value = null;
}
onMounted(() => {
	document.addEventListener("click", fecharFora);
	document.addEventListener("keydown", fecharEsc);
});
onBeforeUnmount(() => {
	document.removeEventListener("click", fecharFora);
	document.removeEventListener("keydown", fecharEsc);
});
watch(
	() => route.name,
	() => {
		aberto.value = null;
		menuAberto.value = false;
	}
);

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

// Frappe v16: o logout só aceita POST (o link GET /?cmd=web_logout dava 403)
async function sair() {
	try {
		await fetch("/api/method/logout", { method: "POST", headers: { "X-Frappe-CSRF-Token": window.csrf_token || "" } });
	} finally {
		window.location.href = "/login";
	}
}
</script>

<style scoped>
.item {
	@apply flex items-center whitespace-nowrap rounded-md px-2.5 py-2 font-medium text-texto-suave hover:bg-superficie-suave md:py-1.5;
}
.ativo {
	@apply !bg-primario-suave !text-primario-texto;
}
.contador {
	@apply ml-1 rounded-full px-1.5 text-[10px] font-semibold;
}
.botao-topo {
	@apply inline-flex items-center gap-1 rounded-md border border-borda px-2 py-1 text-xs md:text-sm;
}
</style>
