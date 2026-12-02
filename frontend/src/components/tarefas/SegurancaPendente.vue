<template>
	<!-- ASO e uniforme/EPI resolvidos aqui mesmo (02/12/2026): seguranca_trabalho/rapido.py grava e reconta o cartão -->
	<div class="space-y-3 text-sm">
		<p v-if="lista.loading && !pessoas.length" class="text-texto-suave">Carregando…</p>
		<p v-else-if="!pessoas.length" class="text-texto-suave">Nada pendente nesta unidade.</p>
		<article v-for="p in pessoas" :key="p.employee" class="space-y-2 rounded-md border border-borda p-3">
			<p class="font-medium">
				{{ p.nome }} <span v-if="p.admissao" class="font-normal text-texto-suave">· admitido em {{ dataBR(p.admissao) }}</span>
			</p>

			<div v-if="p.aso_pendente" class="space-y-1" role="group" :aria-label="`ASO de ${p.nome}`">
				<p class="text-xs font-semibold">ASO admissional</p>
				<div class="flex flex-wrap items-end gap-2">
					<label class="flex flex-col text-xs">
						Data do exame
						<input v-model="form(p).data_exame" type="date" class="campo mt-1" />
					</label>
					<label class="flex flex-col text-xs">
						Resultado
						<select v-model="form(p).resultado" class="campo mt-1">
							<option>Apto</option>
							<option>Inapto</option>
						</select>
					</label>
					<button type="button" class="acao" :disabled="ocupado" @click="aso(p)">Registrar ASO</button>
				</div>
			</div>

			<div v-if="p.itens_sem_entrega.length" class="space-y-1" role="group" :aria-label="`Uniforme e EPI de ${p.nome}`">
				<p class="text-xs font-semibold">Uniforme / EPI entregue</p>
				<label v-for="i in p.itens_sem_entrega" :key="i" class="flex items-center gap-2 text-xs">
					<input v-model="form(p).itens" type="checkbox" :value="i" /> {{ i }}
				</label>
				<button type="button" class="acao" :disabled="ocupado || !form(p).itens.length" @click="entrega(p)">
					Registrar a entrega de hoje
				</button>
			</div>

			<p v-if="p.outros.length" class="text-xs text-texto-suave">
				Também: {{ p.outros.join(", ") }} —
				<a v-if="sessao?.data?.pode_abrir_desk" :href="`/app/employee/${p.employee}`" class="underline">abrir no Desk</a>
			</p>
		</article>
		<p v-if="aviso" class="text-xs" role="status">{{ aviso }}</p>
		<p v-if="erro" class="rounded-md bg-perigo-suave p-2 text-xs text-perigo-texto" role="alert">{{ erro }}</p>
	</div>
</template>

<script setup>
import { computed, inject, reactive, ref, watch } from "vue";
import { call, createResource } from "frappe-ui";
import { mensagem } from "@/utils/erros";
import { dataBR } from "@/utils/tempo";

const API = "hrms_secullum_brasil.seguranca_trabalho.rapido";
const sessao = inject("sessao", null);
const props = defineProps({ company: { type: String, required: true } });
const emit = defineEmits(["alterado"]);

const lista = createResource({ url: `${API}.pendentes`, makeParams: () => ({ company: props.company }), auto: true });
watch(() => props.company, () => lista.reload());
const pessoas = computed(() => lista.data || []);

const formularios = reactive({});
const hoje = new Date().toISOString().slice(0, 10);
function form(p) {
	if (!formularios[p.employee]) formularios[p.employee] = { data_exame: hoje, resultado: "Apto", itens: [...p.itens_sem_entrega] };
	return formularios[p.employee];
}

const ocupado = ref(false);
const aviso = ref("");
const erro = ref("");

async function executar(acao, texto) {
	ocupado.value = true;
	erro.value = "";
	aviso.value = "";
	try {
		await acao();
		aviso.value = texto;
		await lista.reload();
		emit("alterado");
	} catch (e) {
		erro.value = mensagem(e) || "Não foi possível registrar.";
	} finally {
		ocupado.value = false;
	}
}

const aso = (p) =>
	executar(
		() => call(`${API}.registrar_aso`, { employee: p.employee, data_exame: form(p).data_exame, resultado: form(p).resultado }),
		`ASO de ${p.nome} registrado.`
	);
const entrega = (p) =>
	executar(
		() => call(`${API}.registrar_entrega`, { employee: p.employee, itens: JSON.stringify(form(p).itens) }),
		`Entrega de ${p.nome} registrada.`
	);
</script>

<style scoped>
.acao {
	@apply rounded-md border border-borda px-3 py-1.5 text-sm hover:bg-primario-suave disabled:opacity-50 min-h-[44px] md:min-h-0;
}
.campo {
	@apply rounded-md border border-borda bg-superficie px-2 py-1.5 text-sm text-texto;
}
</style>
