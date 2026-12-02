<template>
	<!-- Aprovações pendentes (02/12/2026): o que foi pedido, a batida original, o documento; aprovar, recusar com
	motivo ou pedir mais detalhes. As regras ficam no servidor (apuracao/aprovacoes.py). -->
	<div class="space-y-3 text-sm">
		<p v-if="recurso.loading && !itens.length" class="text-texto-suave">Carregando…</p>
		<p v-else-if="!itens.length" class="text-texto-suave">Nada aguardando aprovação.</p>
		<article v-for="i in itens" :key="i.chave" class="space-y-1 rounded-md border border-borda p-3" :data-aprovacao="i.nome">
			<p class="font-medium">
				{{ i.colaborador }} <span class="font-normal text-texto-suave">· {{ i.origem }}</span>
			</p>
			<ul class="ml-4 list-disc space-y-0.5">
				<li v-for="(l, n) in i.linhas" :key="n">
					<span class="font-mono">{{ l.dia }}</span>: {{ l.pedido }}
					<span v-if="l.original" class="block text-xs">
						Original: <span class="font-mono">{{ l.original }}</span>
						<template v-if="l.novo"> → pedido: <strong class="font-mono">{{ l.novo }}</strong></template>
					</span>
					<span v-if="l.explicacao" class="block text-xs">“{{ l.explicacao }}”</span>
					<a v-if="l.documento" :href="l.documento" target="_blank" rel="noopener" class="block text-xs underline">Ver o documento</a>
				</li>
			</ul>
			<p v-if="i.falta" class="text-xs text-texto-suave">{{ i.falta }}</p>
			<p v-if="i.medida" class="text-xs text-texto-suave">Sugestão (não é aplicada): {{ i.medida }}</p>

			<div v-if="aberto === i.chave" class="space-y-2 pt-1" role="group" :aria-label="`${modo === 'recusar' ? 'Recusar' : 'Pedir detalhes'}: ${i.colaborador}`">
				<label class="flex flex-col text-xs">
					{{ modo === "recusar" ? "Motivo da recusa (obrigatório; o colaborador é avisado)" : "O que você precisa saber? (vai ao colaborador pelo WhatsApp ou a quem pediu)" }}
					<textarea v-model="texto" rows="2" class="campo mt-1"></textarea>
				</label>
				<div class="flex flex-wrap gap-2">
					<button type="button" class="acao" :disabled="ocupado || !texto.trim()" @click="confirmar(i)">
						{{ modo === "recusar" ? "Confirmar a recusa" : "Enviar a pergunta" }}
					</button>
					<button type="button" class="acao" @click="aberto = null">Cancelar</button>
				</div>
			</div>
			<div v-else class="flex flex-wrap gap-2 pt-1">
				<button v-if="i.pode_aprovar" type="button" class="acao" :disabled="ocupado" @click="aprovar(i)">Aprovar</button>
				<button type="button" class="acao" :disabled="ocupado" @click="abrir(i, 'recusar')">Recusar</button>
				<button type="button" class="acao" :disabled="ocupado" @click="abrir(i, 'detalhes')">Pedir mais detalhes</button>
			</div>
		</article>
		<p v-if="aviso" class="text-xs text-sucesso-texto" role="status">{{ aviso }}</p>
		<p v-if="erro" class="rounded-md bg-perigo-suave p-2 text-xs text-perigo-texto" role="alert">{{ erro }}</p>
	</div>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { call, createResource } from "frappe-ui";
import { mensagem } from "@/utils/erros";
import { dataBR } from "@/utils/tempo";

const API = "hrms_secullum_brasil.apuracao.aprovacoes";
const props = defineProps({ company: { type: String, default: null } });
const emit = defineEmits(["alterado"]);

const recurso = createResource({ url: `${API}.pendentes`, makeParams: () => ({ company: props.company }), auto: true });
watch(() => props.company, () => recurso.reload());

const ocupado = ref(false);
const aberto = ref(null);
const modo = ref("recusar");
const texto = ref("");
const aviso = ref("");
const erro = ref("");

const itens = computed(() => {
	const d = recurso.data || { respostas: [], tratamentos: [] };
	const respostas = d.respostas.map((r) => ({
		chave: `r:${r.name}`,
		tipo: "resposta",
		nome: r.name,
		colaborador: r.employee_name,
		origem: `respondeu pelo WhatsApp em ${r.confirmado_em}`,
		pode_aprovar: true,
		falta: r.falta_validar ? `Declaração: o gestor aprova e o RH confirma. Falta o ${r.falta_validar}.` : "",
		medida: r.medida_sugerida,
		linhas: r.dias.map((x) => ({
			dia: dataBR(x.data),
			pedido: x.nao_reconhece ? "não reconhece as batidas (RH)" : x.pedido || "confirmou os horários",
			original: x.horarios_antes || "sem batida",
			novo: x.horarios_informados !== x.horarios_antes ? x.horarios_informados : "",
			explicacao: x.explicacao,
			documento: x.foto_declaracao,
		})),
	}));
	const tratamentos = d.tratamentos.map((t) => ({
		chave: `t:${t.name}`,
		tipo: "tratamento",
		nome: t.name,
		colaborador: t.employee_name,
		origem: `pedido por ${t.pedido_por}`,
		pode_aprovar: t.pode_aprovar,
		falta: t.pode_aprovar ? "" : "Só o RH aprova este pedido.",
		linhas: [{ dia: dataBR(t.data), pedido: `${t.tipo}${t.hora ? ` · ${t.hora}` : ""}`, explicacao: t.motivo, documento: t.anexo }],
		apaga: t.apaga_relogio,
	}));
	return [...respostas, ...tratamentos];
});

function abrir(i, qual) {
	aberto.value = i.chave;
	modo.value = qual;
	texto.value = "";
	erro.value = "";
}

// trava da batida do relógio (RH, 04/11/2026): o servidor diz quais batidas saem; a tela pergunta duas vezes
function confirmaRelogio(i, batidas) {
	const lista = batidas.join(", ");
	if (!window.confirm(`O pedido de ${i.colaborador} tira do dia a batida do relógio ${lista}. Aprovar mesmo assim?`)) return false;
	return window.confirm(`Segunda confirmação: desconsiderar a batida do relógio ${lista}?`);
}

async function executar(acao, sucesso) {
	ocupado.value = true;
	erro.value = "";
	aviso.value = "";
	try {
		const r = await acao();
		if (r && r.precisa_confirmar) return r;
		aviso.value = sucesso(r || {});
		aberto.value = null;
		await recurso.reload();
		emit("alterado");
		return r;
	} catch (e) {
		erro.value = mensagem(e) || "Não foi possível concluir.";
	} finally {
		ocupado.value = false;
	}
}

async function aprovar(i) {
	const metodo = i.tipo === "resposta" ? "aprovar_resposta" : "aprovar_tratamento";
	const texto = (r) => (r.falta_validar ? `Registrado; falta o ${r.falta_validar}.` : `${i.colaborador}: aprovado.`);
	const r = await executar(() => call(`${API}.${metodo}`, { nome: i.nome }), texto);
	if (r && r.precisa_confirmar && confirmaRelogio(i, r.precisa_confirmar)) {
		await executar(() => call(`${API}.${metodo}`, { nome: i.nome, confirmar_relogio: 1 }), texto);
	}
}

function confirmar(i) {
	if (modo.value === "recusar") {
		return executar(() => call(`${API}.recusar`, { tipo: i.tipo, nome: i.nome, motivo: texto.value }), () => `${i.colaborador}: recusado.`);
	}
	return executar(
		() => call(`${API}.pedir_detalhes`, { tipo: i.tipo, nome: i.nome, pergunta: texto.value }),
		(r) => (r.enviado ? "Pergunta enviada." : r.motivo || `Não saiu: ${r.situacao}.`)
	);
}
</script>

<style scoped>
.acao {
	@apply rounded-md border border-borda px-3 py-1.5 text-sm hover:bg-primario-suave disabled:opacity-50 min-h-[44px] md:min-h-0;
}
.campo {
	@apply rounded-md border border-borda bg-superficie px-2 py-1.5 text-sm text-texto;
}
</style>
