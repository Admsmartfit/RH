<template>
	<!-- docs/PRD-documentos-prontuario.md: documentos gerados (PDF privado, imutável). Só RH Ponto e System Manager. -->
	<section class="rounded-lg border border-borda bg-superficie p-4" aria-labelledby="titulo-prontuario">
		<div class="flex flex-wrap items-center gap-3">
			<h2 id="titulo-prontuario" class="flex-1 text-base font-semibold">Prontuário &amp; Contratos</h2>
			<button type="button" class="rounded-md bg-primario-forte px-3 py-1.5 text-sm font-medium text-sobre-primario" @click="emitindo = true">
				Emitir documentos
			</button>
		</div>
		<p v-if="aviso" role="status" class="mt-2 text-sm text-conforme-texto">{{ aviso }}</p>
		<p v-if="erro" role="alert" class="mt-2 text-sm text-perigo-texto">{{ erro }}</p>
		<p v-if="lista.loading" class="mt-3 text-sm">Carregando…</p>
		<p v-else-if="!(lista.data || []).length" class="mt-3 text-sm text-texto-suave">Nenhum documento emitido.</p>

		<div v-for="g in grupos" :key="g.lote" class="mt-3 rounded-md border border-borda p-3">
			<div class="flex flex-wrap items-center gap-2 text-xs text-texto-suave">
				<span class="flex-1">Emitido em {{ dataHora(g.gerado_em) }}{{ g.kit ? ` · ${g.kit}` : "" }} · {{ g.gerado_por }}</span>
				<a v-if="g.docs.some((d) => d.status !== 'Cancelado')" :href="`/api/method/${API}.baixar_lote?lote=${encodeURIComponent(g.lote)}`" class="font-medium text-primario-texto underline">PDF único p/ impressão</a>
			</div>
			<ul class="mt-2 divide-y divide-borda text-sm">
				<li v-for="d in g.docs" :key="d.name" class="flex flex-wrap items-center gap-2 py-1.5">
					<span class="flex-1" :class="d.status === 'Cancelado' ? 'line-through text-texto-suave' : ''">
						{{ d.titulo_documento }}
						<span v-if="d.data_fim_vigencia" class="text-xs text-texto-suave">(até {{ dataBR(d.data_fim_vigencia) }})</span>
						<span v-if="d.motivo_cancelamento" class="block text-xs">Cancelado: {{ d.motivo_cancelamento }}</span>
					</span>
					<BadgeStatus :valor="d.status" />
					<a :href="`/api/method/${API}.baixar?nome=${encodeURIComponent(d.name)}`" class="text-xs underline">PDF</a>
					<button v-if="d.status === 'Gerado'" type="button" class="text-xs underline" @click="assinado(d)">Marcar assinado</button>
					<button v-if="d.status !== 'Cancelado'" type="button" class="text-xs text-perigo-texto underline" @click="cancelando = d">Cancelar</button>
				</li>
			</ul>
		</div>

		<DialogoEmitirDocumento v-if="emitindo" :employee="employee" @fechar="emitindo = false; lista.fetch()" @emitido="concluirEmissao" />
		<DialogoTexto
			v-if="cancelando"
			:aberto="true"
			titulo="Cancelar documento"
			:descricao="`${cancelando.titulo_documento}: o PDF continua guardado, só deixa de valer.`"
			rotulo-confirmar="Cancelar documento"
			:enviar="({ texto }) => call(`${API}.cancelar`, { nome: cancelando.name, motivo: texto })"
			@fechar="cancelando = null"
			@concluido="concluirCancelamento"
		/>
	</section>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { call, createResource } from "frappe-ui";
import BadgeStatus from "@/components/BadgeStatus.vue";
import DialogoTexto from "@/components/DialogoTexto.vue";
import DialogoEmitirDocumento from "@/components/documentos/DialogoEmitirDocumento.vue";
import { mensagem } from "@/utils/erros";
import { dataBR } from "@/utils/tempo";

const API = "hrms_secullum_brasil.apuracao.documentos_prontuario";
const props = defineProps({ employee: { type: String, required: true } });

const emitindo = ref(false);
const cancelando = ref(null);
const aviso = ref("");
const erro = ref("");

const lista = createResource({ url: `${API}.documentos`, makeParams: () => ({ employee: props.employee }) });
watch(() => props.employee, () => lista.fetch(), { immediate: true });

const grupos = computed(() => {
	const mapa = new Map();
	for (const d of lista.data || []) {
		const chave = d.lote_kit_id || d.name;
		if (!mapa.has(chave)) mapa.set(chave, { lote: chave, gerado_em: d.gerado_em, gerado_por: d.gerado_por, kit: d.kit_origem, docs: [] });
		mapa.get(chave).docs.push(d);
	}
	return [...mapa.values()];
});

function dataHora(v) {
	return v ? `${dataBR(String(v).slice(0, 10))} ${String(v).slice(11, 16)}` : "";
}

function concluirEmissao() {
	emitindo.value = false;
	aviso.value = "Documentos emitidos.";
	lista.fetch();
}

function concluirCancelamento() {
	cancelando.value = null;
	aviso.value = "Documento cancelado.";
	lista.fetch();
}

async function assinado(d) {
	erro.value = "";
	try {
		await call(`${API}.marcar_assinado`, { nome: d.name });
		lista.fetch();
	} catch (e) {
		erro.value = mensagem(e);
	}
}
</script>
