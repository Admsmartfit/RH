<template>
	<div class="space-y-6">
		<header class="flex flex-wrap items-end justify-between gap-3">
			<div class="relative flex items-center gap-2">
				<h1 class="text-xl font-semibold">Banco de Talentos</h1>
				<!-- RH, 04/12/2026: a explicação vira balão para não ocupar a tela -->
				<button type="button" class="botao-p" :aria-expanded="String(comoFunciona)" aria-controls="como-funciona" @click="comoFunciona = !comoFunciona">
					Como funciona?
				</button>
				<p
					v-if="comoFunciona"
					id="como-funciona"
					class="absolute left-0 top-full z-20 mt-2 w-80 max-w-[90vw] rounded-md border border-borda bg-superficie p-3 text-sm shadow-lg"
				>
					Professores, recepção e limpeza sob demanda. Eles se cadastram pelo QR Code da unidade, passam pela triagem e
					pela entrevista e só recebem ofertas depois das duas aprovações (gerente e RH).
				</p>
			</div>
			<button type="button" class="botao" :disabled="!filtros.company" @click="abrirQr">QR Code da unidade</button>
		</header>
		<p v-if="!filtros.company" class="text-sm text-texto-suave">Escolha a empresa no filtro acima.</p>

		<nav v-if="filtros.company" class="flex gap-1 border-b border-borda" role="tablist" aria-label="Banco de Talentos">
			<button
				v-for="a in ABAS"
				:key="a.valor"
				type="button"
				role="tab"
				:aria-selected="aba === a.valor"
				class="-mb-px border-b-2 px-3 py-2 text-sm"
				:class="aba === a.valor ? 'border-primario font-medium text-primario-texto' : 'border-transparent text-texto-suave'"
				@click="aba = a.valor"
			>
				{{ a.rotulo }}
			</button>
		</nav>

		<FunilTalentos v-if="filtros.company && aba === 'funil'" :company="filtros.company" />
		<PagamentosRpa v-if="filtros.company && aba === 'pagamentos'" :company="filtros.company" :competencia="filtros.competencia" />

		<Bloco v-if="filtros.company && aba === 'plantoes'" :titulo="`Plantões de ${nomeDaCompetencia(filtros.competencia)}`" :recurso="plantoes">
			<p class="text-sm text-texto-suave">
				Confirme cada plantão no dia e dê as estrelas (1 a 5). Hora-aula e diária não batem ponto: o valor é o combinado
				na oferta (hora-aula cheia com domingo, feriado e noturno; diária negociada). Sem valor na modalidade, vale horas
				realizadas × valor-hora da unidade. O autônomo (Informal) é pago pelo RPA, na aba Pagamentos; ME e MEI, pelo relatório "Plantoes Eventuais a Pagar",
				com a NFS-e anexada.
			</p>
			<p v-if="plantoes.data && !plantoes.data.length" class="mt-2 text-sm text-texto-suave">Nenhum plantão no mês.</p>
			<template v-else-if="plantoes.data">
				<div v-if="pendentes.length" class="mt-2 flex flex-wrap items-center gap-2 text-sm">
					<label class="flex items-center gap-1"><input type="checkbox" :checked="selecionados.length === pendentes.length" @change="selecionados = $event.target.checked ? pendentes.map((p) => p.name) : []" /> Selecionar os {{ pendentes.length }} a confirmar</label>
					<button type="button" class="botao" :disabled="!selecionados.length || enviando" data-testid="confirmar-selecionados" @click="confirmarSelecionados">Confirmar selecionados ({{ selecionados.length }})</button>
				</div>
				<ul class="mt-2 divide-y divide-borda rounded-md border border-borda text-sm">
					<li v-for="p in plantoes.data" :key="p.name" class="flex flex-wrap items-center justify-between gap-2 px-3 py-2" :data-testid="`plantao-${p.name}`">
						<span class="flex items-start gap-2">
							<input v-if="aConfirmar(p)" v-model="selecionados" type="checkbox" :value="p.name" class="mt-1" :aria-label="`Selecionar o plantão de ${p.prestador_nome} em ${dataBR(p.data)}`" />
							<span>
								<strong>{{ dataBR(p.data) }}</strong> · {{ p.prestador_nome }} · {{ p.inicio }} às {{ p.fim }}
								<span class="block text-xs text-texto-suave">
									{{ p.situacao }}<template v-if="p.modalidade"> · {{ p.modalidade }}</template>
									<template v-if="p.situacao === 'Realizado'"> · {{ p.inicio_real }} às {{ p.fim_real }} · {{ moeda(p.valor) }}</template>
									<template v-if="p.nfse_numero"> · NFS-e {{ p.nfse_numero }}</template>
								</span>
							</span>
						</span>
						<span v-if="p.data <= hoje && p.situacao !== 'Cancelado'" class="flex flex-wrap items-center gap-1">
							<span class="flex" role="radiogroup" :aria-label="`Estrelas do plantão de ${p.prestador_nome}`">
								<button
									v-for="n in 5"
									:key="n"
									type="button"
									role="radio"
									:aria-checked="edicao(p).estrelas === n"
									:aria-label="`${n} estrela(s)`"
									class="text-lg leading-none"
									:class="(edicao(p).estrelas || 0) >= n ? 'text-alerta' : 'text-borda'"
									@click="edicao(p).estrelas = n"
								>
									★
								</button>
							</span>
							<template v-if="!semPonto(p)">
								<label class="sr-only" :for="`ini-${p.name}`">Início realizado</label>
								<input :id="`ini-${p.name}`" v-model="edicao(p).inicio" type="time" class="campo w-24" />
								<label class="sr-only" :for="`fim-${p.name}`">Fim realizado</label>
								<input :id="`fim-${p.name}`" v-model="edicao(p).fim" type="time" class="campo w-24" />
							</template>
							<button type="button" class="botao-p" @click="confirmarPlantao(p)">{{ p.situacao === "Realizado" ? "Salvar" : "Confirmar realizado" }}</button>
							<button v-if="p.situacao === 'Previsto'" type="button" class="botao-p text-perigo-texto" @click="naoCompareceu(p)">Faltou</button>
							<button v-if="rh && p.situacao === 'Realizado'" type="button" class="botao-p" @click="nfse(p)">NFS-e</button>
						</span>
					</li>
				</ul>
			</template>
		</Bloco>

		<p role="status" aria-live="polite" class="min-h-5 text-sm text-conforme-texto">{{ aviso }}</p>

		<DialogoTexto v-if="dialogo" :aberto="true" v-bind="dialogo" @fechar="dialogo = null" @concluido="concluido" />

		<Teleport to="body">
			<div v-if="qr" class="fixed inset-0 z-[60] flex items-center justify-center p-4" @keydown.esc="qr = null">
				<div class="absolute inset-0 bg-black/40" aria-hidden="true" @click="qr = null"></div>
				<section role="dialog" aria-modal="true" aria-labelledby="titulo-qr" class="relative w-full max-w-sm rounded-lg border border-borda bg-superficie p-6 text-center shadow-xl">
					<h2 id="titulo-qr" class="text-lg font-semibold">Banco de Talentos — {{ qr.empresa }}</h2>
					<img v-if="qr.qr" :src="qr.qr" alt="QR Code do cadastro no Banco de Talentos" class="mx-auto mt-3 w-56 bg-white p-2" />
					<p class="mt-3 text-sm">{{ INSTRUCAO }}</p>
					<p class="mt-2 break-all text-xs text-texto-suave">{{ qr.url }}</p>
					<div class="mt-4 flex flex-wrap justify-center gap-2">
						<button type="button" class="botao" @click="imprimir">Imprimir cartaz</button>
						<button type="button" class="botao" title="Na janela de impressão, escolha &quot;Salvar como PDF&quot;" @click="imprimir">Salvar em PDF</button>
						<button v-if="qr.qr" type="button" class="botao" @click="baixarQr">Baixar só o QR Code</button>
						<button type="button" class="botao" @click="copiar">Copiar link</button>
						<button ref="fecharQr" type="button" class="botao" @click="qr = null">Fechar</button>
					</div>
					<p class="mt-2 text-xs text-texto-suave">Para o PDF, escolha "Salvar como PDF" na janela de impressão.</p>
				</section>
			</div>
		</Teleport>
	</div>
</template>

<script setup>
// Banco de Talentos (docs/PRD-substituicoes.md, Seção 6): fila de aprovação, QR Code da unidade e plantões. As travas
// (CREF, termo, limite do mês) e o valor vêm do servidor (apuracao/banco_talentos.py, engine/cobertura.py).
import { computed, inject, nextTick, reactive, ref, watch } from "vue";
import { call, createResource } from "frappe-ui";
import Bloco from "@/components/Bloco.vue";
import DialogoTexto from "@/components/DialogoTexto.vue";
import FunilTalentos from "@/components/talentos/FunilTalentos.vue";
import PagamentosRpa from "@/components/talentos/PagamentosRpa.vue";
import { useFiltros } from "@/composables/useFiltros";
import { mensagem } from "@/utils/erros";
import { moeda } from "@/utils/escalas";
import { dataBR, nomeDaCompetencia } from "@/utils/tempo";

const API = "hrms_secullum_brasil.apuracao.banco_talentos";
// docs/PRD-banco-talentos-v2.md: o funil entra neste painel (decisão do RH)
const ABAS_TODAS = [
	{ valor: "funil", rotulo: "Funil" },
	{ valor: "plantoes", rotulo: "Plantões" },
	// docs/PRD-rpa-autonomos.md: RPA do autônomo (só RH e administrador no painel; o financeiro usa o Desk)
	{ valor: "pagamentos", rotulo: "Pagamentos", rh: true },
];
const aba = ref("funil");
const sessao = inject("sessao", null);
const rh = computed(() => Boolean(sessao?.data?.rh));
const ABAS = computed(() => ABAS_TODAS.filter((a) => !a.rh || rh.value));
const { filtros } = useFiltros();
const selecionados = ref([]);
const enviando = ref(false);
const edicoes = reactive({});
const aviso = ref("");
const dialogo = ref(null);
const qr = ref(null);
const comoFunciona = ref(false);
const INSTRUCAO = "Professor, recepção ou limpeza: cadastre-se para trabalhar sob demanda. Aponte a câmera do celular para o QR Code.";
const fecharQr = ref(null);
const hoje = new Date().toLocaleDateString("sv-SE");

function mesDoCalendario(competencia) {
	const [ano, mes] = competencia.split("-").map(Number);
	return [`${competencia}-01`, `${competencia}-${String(new Date(ano, mes, 0).getDate()).padStart(2, "0")}`];
}

const plantoes = createResource({
	url: `${API}.plantoes`,
	makeParams: () => {
		const [inicio, fim] = mesDoCalendario(filtros.value.competencia);
		return { company: filtros.value.company, inicio, fim };
	},
});
watch(
	() => [filtros.value.company, filtros.value.competencia],
	() => {
		if (!filtros.value.company) return;
		selecionados.value = [];
		plantoes.reload();
	},
	{ immediate: true }
);

async function acao(metodo, params, texto) {
	try {
		await call(`${API}.${metodo}`, params);
		aviso.value = texto;
		plantoes.reload();
	} catch (e) {
		aviso.value = mensagem(e);
	}
}

const semPonto = (p) => ["Hora-aula", "Diária"].includes(p.unidade_pagamento);
const aConfirmar = (p) => p.data <= hoje && p.situacao === "Previsto";
const pendentes = computed(() => (plantoes.data || []).filter(aConfirmar));
// o que o gestor mexe na linha (estrelas e horário realizado), sem prompt
function edicao(p) {
	if (!edicoes[p.name]) edicoes[p.name] = { estrelas: p.estrelas || null, inicio: (p.inicio_real || p.inicio || "").slice(0, 5), fim: (p.fim_real || p.fim || "").slice(0, 5) };
	return edicoes[p.name];
}
function paramsDoPlantao(p) {
	const e = edicao(p);
	const params = { plantao: p.name, compareceu: 1, estrelas: e.estrelas || undefined };
	if (!semPonto(p)) Object.assign(params, { inicio_real: e.inicio, fim_real: e.fim });
	return params;
}
const confirmarPlantao = (p) => acao("confirmar_plantao", paramsDoPlantao(p), "Plantão confirmado.");
async function confirmarSelecionados() {
	enviando.value = true;
	const erros = [];
	for (const nome of selecionados.value) {
		const p = plantoes.data.find((x) => x.name === nome);
		try {
			await call(`${API}.confirmar_plantao`, paramsDoPlantao(p));
		} catch (e) {
			erros.push(`${p.prestador_nome} (${dataBR(p.data)}): ${mensagem(e)}`);
		}
	}
	enviando.value = false;
	aviso.value = erros.length ? `Não confirmados: ${erros.join("; ")}` : `${selecionados.value.length} plantão(ões) confirmado(s).`;
	selecionados.value = [];
	plantoes.reload();
}
const naoCompareceu = (p) => acao("confirmar_plantao", { plantao: p.name, compareceu: 0 }, "Plantão marcado como não compareceu.");
function nfse(p) {
	dialogo.value = {
		titulo: `NFS-e do plantão de ${p.prestador_nome}`,
		rotuloTexto: "Número da NFS-e",
		textoInicial: p.nfse_numero || "",
		linhas: 1,
		obrigatorio: false,
		rotuloConfirmar: "Gravar",
		enviar: ({ texto }) => call(`${API}.registrar_nfse`, { plantao: p.name, numero: texto }),
	};
}
function concluido() {
	dialogo.value = null;
	aviso.value = "Pronto.";
	plantoes.reload();
}

async function abrirQr() {
	try {
		qr.value = await call(`${API}.qr_da_unidade`, { company: filtros.value.company });
		await nextTick();
		fecharQr.value?.focus();
	} catch (e) {
		aviso.value = mensagem(e);
	}
}
async function copiar() {
	try {
		await navigator.clipboard.writeText(qr.value.url);
		aviso.value = "Link copiado.";
	} catch {
		aviso.value = qr.value.url;
	}
}
function baixarQr() {
	const a = document.createElement("a");
	a.href = qr.value.qr;
	a.download = `qrcode-banco-de-talentos-${qr.value.empresa}.png`;
	a.click();
}
function imprimir() {
	const janela = window.open("", "_blank");
	if (!janela) return;
	const doc = janela.document;
	doc.title = "Banco de Talentos";
	const corpo = doc.body;
	corpo.style.cssText = "font-family:system-ui,sans-serif;text-align:center;padding:2rem";
	const h1 = doc.createElement("h1");
	h1.textContent = `Banco de Talentos — ${qr.value.empresa}`;
	const p = doc.createElement("p");
	p.textContent = INSTRUCAO;
	corpo.append(h1, p);
	if (qr.value.qr) {
		const img = doc.createElement("img");
		img.src = qr.value.qr;
		img.style.width = "320px";
		corpo.append(img);
	}
	const link = doc.createElement("p");
	link.textContent = qr.value.url;
	link.style.fontSize = "12px";
	corpo.append(link);
	setTimeout(() => janela.print(), 300);
}
</script>

<style scoped>
.botao {
	@apply inline-flex items-center rounded-md border border-borda px-3 py-1.5 text-sm text-texto disabled:opacity-50;
}
.campo {
	@apply rounded border border-borda bg-superficie px-1 py-0.5 text-xs text-texto;
}
.botao-p {
	@apply inline-flex items-center rounded border border-borda px-2 py-0.5 text-xs text-texto;
}
</style>
