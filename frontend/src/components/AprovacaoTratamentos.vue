<template>
	<Bloco titulo="Tratamentos aguardando aprovação" :recurso="pendentes">
		<template #acoes>
			<span class="text-xs text-texto-suave">{{ pendentes.data?.length ?? 0 }}</span>
		</template>
		<p v-if="!pendentes.data?.length" class="text-sm text-texto-suave">Nenhum tratamento aguardando aprovação.</p>
		<ul v-else class="divide-y divide-borda">
			<li v-for="t in pendentes.data" :key="t.name" class="flex flex-wrap items-center gap-3 py-3 text-sm" :data-tratamento="t.name">
				<div class="min-w-0 flex-1">
					<p class="font-medium">
						{{ t.employee_name }} — <span class="font-mono">{{ dataBR(t.data) }}</span>
						<template v-if="t.data_fim && t.data_fim !== t.data"> a <span class="font-mono">{{ dataBR(t.data_fim) }}</span></template>
					</p>
					<p class="text-texto-suave">
						{{ t.tipo }}<template v-if="t.hora"> · <span class="font-mono">{{ t.hora }}</span></template>
						<template v-if="t.data_folga"> · folga em {{ dataBR(t.data_folga) }}</template>
						· {{ t.motivo }}
					</p>
					<p class="text-xs text-texto-suave">
						Pedido por {{ t.owner }} ·
						<a :href="documentoDesk(t.doctype || TRATAMENTO, t.name)" class="text-primario-texto underline">{{ t.name }}</a>
					</p>
				</div>
				<button type="button" class="acao" :disabled="ocupado === t.name" @click="aprovar(t)">
					Aprovar<span class="sr-only"> o tratamento de {{ t.employee_name }} em {{ dataBR(t.data) }}</span>
				</button>
				<button type="button" class="acao" :disabled="ocupado === t.name" @click="recusando = t">
					Recusar<span class="sr-only"> o tratamento de {{ t.employee_name }} em {{ dataBR(t.data) }}</span>
				</button>
			</li>
		</ul>
		<p v-if="erro" role="alert" class="mt-3 rounded-md border border-perigo bg-perigo-suave p-2 text-sm text-perigo-texto">{{ erro }}</p>

		<DialogoAcao
			:aberto="Boolean(recusando)"
			titulo="Recusar o tratamento?"
			:descricao="recusando ? `O rascunho ${recusando.name} (${recusando.employee_name}, ${dataBR(recusando.data)}) será excluído e quem pediu é avisado com o motivo.` : ''"
			rotulo-confirmar="Recusar"
			:enviar="(dados) => recusar(recusando, dados.motivo)"
			@fechar="recusando = null"
			@concluido="recusado"
		/>
	</Bloco>
</template>

<script setup>
// Aba "Aguardando aprovação" (FE-05, só RH Ponto): aprovar e recusar (com motivo) por apuracao/aprovacoes.py. Atestado e licença lançados pelo gestor
// no cartão (`doctype`) passam por acoes.aprovar_lancamento / recusar_lancamento.
import { ref, watch } from "vue";
import { call, createResource } from "frappe-ui";
import Bloco from "@/components/Bloco.vue";
import DialogoAcao from "@/components/DialogoAcao.vue";
import { documentoDesk } from "@/utils/desk";
import { mensagem } from "@/utils/erros";
import { dataBR } from "@/utils/tempo";

const TRATAMENTO = "Tratamento de Ponto";
const ACOES = "hrms_secullum_brasil.apuracao.acoes";
const APROVACOES = "hrms_secullum_brasil.apuracao.aprovacoes";

const props = defineProps({
	filtros: { type: Object, required: true },
});
const emit = defineEmits(["alterado", "aviso"]);

const ocupado = ref(null);
const recusando = ref(null);
const erro = ref("");

const pendentes = createResource({
	url: "hrms_secullum_brasil.apuracao.painel.tratamentos_pendentes",
	makeParams: () => ({ filtros: props.filtros }),
	auto: true,
});
watch(
	() => props.filtros,
	() => pendentes.reload(),
	{ deep: true }
);

async function aprovar(t) {
	ocupado.value = t.name;
	erro.value = "";
	try {
		if ((t.doctype || TRATAMENTO) === TRATAMENTO) {
			// o servidor decide (o pedido da resposta do WhatsApp aprova a resposta inteira) e diz quais batidas do
			// relógio saem: a tela pergunta duas vezes (trava do relógio, RH 04/11/2026)
			let r = await call(`${APROVACOES}.aprovar_tratamento`, { nome: t.name });
			if (r && r.precisa_confirmar) {
				const lista = r.precisa_confirmar.join(", ");
				if (!window.confirm(`Este pedido tira do dia a batida do relógio ${lista}. Aprovar mesmo assim?`)) return;
				if (!window.confirm(`Segunda confirmação: desconsiderar a batida do relógio ${lista}?`)) return;
				r = await call(`${APROVACOES}.aprovar_tratamento`, { nome: t.name, confirmar_relogio: 1 });
			}
		} else {
			// atestado ou licença lançado pelo gestor no cartão (apuracao/lancamentos.py)
			await call(`${ACOES}.aprovar_lancamento`, { doctype: t.doctype, name: t.name });
		}
		emit("aviso", `${t.tipo} ${t.name} aprovado; dia(s) reapurado(s).`);
		emit("alterado");
		pendentes.reload();
	} catch (e) {
		erro.value = mensagem(e) || "Não foi possível aprovar.";
	} finally {
		ocupado.value = null;
	}
}

function recusar(t, motivo) {
	if ((t.doctype || TRATAMENTO) === TRATAMENTO) return call(`${APROVACOES}.recusar`, { tipo: "tratamento", nome: t.name, motivo });
	return call(`${ACOES}.recusar_lancamento`, { doctype: t.doctype, name: t.name });
}

function recusado() {
	emit("aviso", `Tratamento ${recusando.value?.name} recusado (rascunho excluído).`);
	recusando.value = null;
	emit("alterado");
	pendentes.reload();
}

defineExpose({ recarregar: () => pendentes.reload() });
</script>

<style scoped>
.acao {
	@apply rounded-md border border-borda bg-superficie px-3 py-1.5 text-sm font-medium hover:bg-superficie-suave disabled:opacity-60 min-h-[44px] md:min-h-0;
}
</style>
