<template>
	<Bloco titulo="Reincidentes do mês" :recurso="lista">
		<p class="mb-2 text-sm text-texto-suave">
			Quem repetiu o problema na competência que fechou: o mesmo problema 3 vezes ou mais, ocorrências em 3 dias de trabalho
			seguidos ou quem já teve termo nos últimos 90 dias e voltou a repetir. Para cada pessoa, emita o termo para a conversa
			presencial ou marque "Não precisa" com o motivo.
		</p>
		<p v-if="erro" role="alert" class="mb-2 rounded-md border border-perigo bg-perigo-suave p-2 text-sm text-perigo-texto">{{ erro }}</p>
		<div v-for="u in unidades" :key="u.company" class="mb-4" :data-testid="`reincidentes-${u.company}`">
			<h3 class="text-sm font-semibold">
				{{ u.company }} <span class="font-normal text-texto-suave">· competência {{ u.periodo }}</span>
			</h3>
			<p v-if="!u.pessoas.length" class="text-sm text-texto-suave">Ninguém repetiu ocorrências nesta competência.</p>
			<ul v-else class="mt-1 divide-y divide-borda rounded-md border border-borda">
				<li v-for="p in u.pessoas" :key="p.employee" class="flex flex-wrap items-start justify-between gap-2 p-2 text-sm">
					<div class="min-w-0">
						<p class="font-medium">
							{{ p.employee_name }}
							<span class="font-normal text-texto-suave">· {{ p.ocorrencias }} ocorrência(s)</span>
						</p>
						<ul class="text-xs text-texto-suave">
							<li v-for="m in p.motivos" :key="m">{{ m }}</li>
						</ul>
					</div>
					<div class="flex shrink-0 items-center gap-2">
						<template v-if="p.decisao">
							<span
								class="rounded px-2 py-0.5 text-xs"
								:class="p.decisao === 'Termo emitido' ? 'bg-conforme-suave text-conforme-texto' : 'bg-neutro-suave text-neutro-texto'"
								:title="p.motivo || ''"
							>
								{{ p.decisao }}{{ p.termo ? ` (${p.termo})` : "" }}
							</span>
						</template>
						<template v-else>
							<button type="button" class="botao py-1" :disabled="ocupado === p.employee" @click="emitir(p)">
								{{ ocupado === p.employee ? "Emitindo…" : "Emitir termo" }}
							</button>
							<button type="button" class="botao py-1" :disabled="ocupado === p.employee" @click="dispensando = p">Não precisa</button>
						</template>
					</div>
				</li>
			</ul>
		</div>
		<DialogoTexto
			:aberto="Boolean(dispensando)"
			titulo="Não precisa de termo"
			:descricao="dispensando ? `${dispensando.employee_name}: o motivo fica registrado para o RH acompanhar.` : ''"
			rotulo-texto="Por que não precisa?"
			:enviar="dispensar"
			@fechar="dispensando = null"
			@concluido="concluido"
		/>
	</Bloco>
</template>

<script setup>
// Reincidentes do mês (RH, 22/12/2026): a lista e o critério vêm do servidor (apuracao/reincidentes.py, regra pura em
// engine/termo_ocorrencias.reincidencias); a tela só mostra e devolve a decisão.
import { computed, ref } from "vue";
import { call, createResource } from "frappe-ui";
import Bloco from "@/components/Bloco.vue";
import DialogoTexto from "@/components/DialogoTexto.vue";
import { mensagem } from "@/utils/erros";

const API = "hrms_secullum_brasil.apuracao.reincidentes";
const emit = defineEmits(["emitido"]);

const lista = createResource({ url: `${API}.lista`, auto: true });
const unidades = computed(() => lista.data || []);
const ocupado = ref(null);
const dispensando = ref(null);
const erro = ref("");

async function emitir(p) {
	if (!window.confirm(`Emitir o termo de ${p.employee_name} para a conversa presencial? O colaborador recebe um aviso para procurar o gestor.`)) return;
	ocupado.value = p.employee;
	erro.value = "";
	try {
		const r = await call(`${API}.emitir`, { employee: p.employee });
		emit("emitido", r);
		await lista.reload();
	} catch (e) {
		erro.value = mensagem(e);
	} finally {
		ocupado.value = null;
	}
}

async function dispensar({ texto }) {
	return call(`${API}.dispensar`, { employee: dispensando.value.employee, motivo: texto });
}

async function concluido() {
	dispensando.value = null;
	await lista.reload();
}
</script>
