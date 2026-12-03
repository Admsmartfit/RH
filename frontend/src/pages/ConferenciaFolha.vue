<template>
	<!-- Conferência da folha com o eSocial (docs/PRD-conferencia-folha-esocial.md): só leitura do eSocial; os achados
	e as regras vêm do servidor (payroll_handoff/conferencia_esocial.py → engine/auditoria_folha.py) -->
	<div class="space-y-4">
		<header class="flex flex-wrap items-end gap-2">
			<div class="flex-1">
				<h1 class="text-xl font-semibold">Conferência da folha</h1>
				<p class="text-sm text-texto-suave">
					O que o ponto mandou para a folha comparado com o que a contabilidade declarou no eSocial. O programa só lê o
					eSocial: nada é enviado ao governo.
				</p>
			</div>
			<label class="flex flex-col text-xs">
				Empresa
				<select v-model="empresa" class="campo mt-1">
					<option v-for="e in empresas" :key="e.company" :value="e.company">{{ e.company }}</option>
				</select>
			</label>
			<label class="flex flex-col text-xs">
				Competência
				<input v-model="competencia" type="month" class="campo mt-1" />
			</label>
			<button type="button" class="acao" :disabled="!empresa || !competencia || rodando" @click="rodar">Conferir agora</button>
		</header>

		<p v-if="!lista.loading && !empresas.length" class="rounded-md bg-aviso-suave p-3 text-sm">
			Nenhuma empresa configurada. No Desk, abra <b>Configuracao eSocial</b>, escolha a empresa, anexe o certificado A1 e a
			senha e marque "Busca ativa".
		</p>
		<p v-if="aviso" class="text-sm text-sucesso-texto" role="status">{{ aviso }}</p>
		<p v-if="erro" class="rounded-md bg-perigo-suave p-2 text-sm text-perigo-texto" role="alert">{{ erro }}</p>

		<section class="overflow-x-auto rounded-md border border-borda">
			<table class="w-full text-sm">
				<thead class="bg-superficie-suave text-left text-xs text-texto-suave">
					<tr>
						<th class="p-2">Competência</th>
						<th class="p-2">Empresa</th>
						<th class="p-2">Situação</th>
						<th class="p-2 text-right">Erros</th>
						<th class="p-2 text-right">Avisos</th>
						<th class="p-2">Conferido em</th>
					</tr>
				</thead>
				<tbody>
					<tr
						v-for="c in conferencias"
						:key="c.name"
						class="cursor-pointer border-t border-borda hover:bg-primario-suave"
						:class="c.name === aberta ? 'bg-primario-suave' : ''"
						tabindex="0"
						@click="abrir(c.name)"
						@keydown.enter="abrir(c.name)"
					>
						<td class="p-2 font-mono">{{ c.competencia }}</td>
						<td class="p-2">{{ c.company }}</td>
						<td class="p-2">
							<span class="rounded px-2 py-0.5 text-xs" :class="COR[c.situacao] || ''">{{ c.situacao }}</span>
							<span v-if="c.mensagem" class="block text-xs text-perigo-texto">{{ c.mensagem }}</span>
						</td>
						<td class="p-2 text-right">{{ c.erros }}</td>
						<td class="p-2 text-right">{{ c.avisos }}</td>
						<td class="p-2 text-xs">{{ quando(c.conferido_em) }}</td>
					</tr>
					<tr v-if="!conferencias.length">
						<td colspan="6" class="p-3 text-texto-suave">Nenhuma conferência ainda.</td>
					</tr>
				</tbody>
			</table>
		</section>

		<section v-if="det" class="space-y-3" aria-live="polite">
			<header class="flex flex-wrap items-center gap-2">
				<h2 class="flex-1 text-base font-semibold">{{ det.company }} · {{ det.competencia }} — {{ det.situacao }}</h2>
				<a class="acao" :href="`/api/method/hrms_secullum_brasil.payroll_handoff.conferencia_esocial.exportar?nome=${encodeURIComponent(det.name)}`">
					Planilha para o contador
				</a>
			</header>
			<p v-if="!det.linhas.length" class="text-sm text-texto-suave">Nenhuma divergência: o eSocial bate com o ponto.</p>
			<div v-for="grupo in grupos" :key="grupo.tipo" class="space-y-2">
				<h3 class="text-sm font-semibold">{{ grupo.titulo }} ({{ grupo.linhas.length }})</h3>
				<article v-for="l in grupo.linhas" :key="l.name" class="rounded-md border border-borda p-3 text-sm">
					<p class="font-medium">
						{{ l.nome || "CPF " + l.cpf }}
						<span class="font-normal text-texto-suave">· {{ det.regras[l.regra] || l.regra }} · {{ l.evento }}</span>
					</p>
					<p>{{ l.descricao }}</p>
					<p v-if="l.diferenca !== null && l.diferenca !== undefined" class="text-xs text-texto-suave">
						Programa {{ moeda(l.valor_programa) }} · eSocial {{ moeda(l.valor_esocial) }} · diferença {{ moeda(l.diferenca) }}
					</p>
					<p class="text-xs">
						<span class="rounded bg-superficie-suave px-2 py-0.5">{{ l.situacao }}</span>
						<span v-if="l.justificativa" class="ml-1">“{{ l.justificativa }}”</span>
						<span v-if="l.tratado_por" class="ml-1 text-texto-suave">— {{ l.tratado_por }} {{ quando(l.tratado_em) }}</span>
					</p>
					<div class="mt-2 flex flex-wrap gap-2">
						<button v-if="l.situacao !== 'Cobrada do contador'" type="button" class="acao" :disabled="ocupado" @click="tratar(l, 'Cobrada do contador')">
							Cobrei do contador
						</button>
						<button type="button" class="acao" :disabled="ocupado" @click="justificando = l">Justificar</button>
						<button v-if="l.situacao !== 'Resolvida'" type="button" class="acao" :disabled="ocupado" @click="tratar(l, 'Resolvida')">Resolvida</button>
						<button v-if="l.situacao !== 'Aberta'" type="button" class="acao" :disabled="ocupado" @click="tratar(l, 'Aberta')">Reabrir</button>
						<router-link v-if="l.employee" class="acao" :to="{ name: 'Colaborador', params: { employee: l.employee } }">Colaborador</router-link>
					</div>
				</article>
			</div>
		</section>

		<DialogoTexto
			v-if="justificando"
			:aberto="Boolean(justificando)"
			titulo="Justificar a divergência"
			descricao="Explique por que está certo assim (fica registrado com o seu nome e vale nas próximas conferências)."
			rotulo-texto="Justificativa"
			:texto-inicial="justificando.justificativa || ''"
			:enviar="({ texto }) => tratar(justificando, 'Justificada', texto)"
			@fechar="justificando = null"
			@concluido="justificando = null"
		/>
	</div>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { call, createResource } from "frappe-ui";
import DialogoTexto from "@/components/DialogoTexto.vue";
import { mensagem } from "@/utils/erros";
import { moeda } from "@/utils/escalas";

const API = "hrms_secullum_brasil.payroll_handoff.conferencia_esocial";
const COR = {
	"Com erros": "bg-perigo-suave text-perigo-texto",
	"Avisos pendentes": "bg-aviso-suave",
	Conferida: "bg-sucesso-suave text-sucesso-texto",
	Erro: "bg-perigo-suave text-perigo-texto",
};

const hoje = new Date();
const anterior = new Date(hoje.getFullYear(), hoje.getMonth() - 1, 1);
const empresa = ref("");
const competencia = ref(`${anterior.getFullYear()}-${String(anterior.getMonth() + 1).padStart(2, "0")}`);
const aberta = ref(null);
const rodando = ref(false);
const ocupado = ref(false);
const aviso = ref("");
const erro = ref("");
const justificando = ref(null);

const lista = createResource({ url: `${API}.lista`, auto: true });
const empresas = computed(() => lista.data?.empresas || []);
const conferencias = computed(() => (lista.data?.conferencias || []).filter((c) => !empresa.value || c.company === empresa.value));
watch(empresas, (lst) => {
	if (!empresa.value && lst.length) empresa.value = lst[0].company;
});

const detalhe = createResource({ url: `${API}.detalhe`, makeParams: () => ({ nome: aberta.value }) });
const det = computed(() => (aberta.value ? detalhe.data : null));
const grupos = computed(() => {
	const linhas = det.value?.linhas || [];
	return [
		{ tipo: "Erro", titulo: "Erros (a contabilidade precisa corrigir)", linhas: linhas.filter((l) => l.tipo === "Erro") },
		{ tipo: "Aviso", titulo: "Fora do padrão (confira e justifique)", linhas: linhas.filter((l) => l.tipo === "Aviso") },
	].filter((g) => g.linhas.length);
});

function quando(iso) {
	if (!iso) return "";
	const [d, h] = String(iso).split(" ");
	const [a, m, dia] = d.split("-");
	return `${dia}/${m}/${a}${h ? ` ${h.slice(0, 5)}` : ""}`;
}

function abrir(nome) {
	aberta.value = nome;
	detalhe.reload();
}

async function rodar() {
	rodando.value = true;
	erro.value = "";
	aviso.value = "";
	try {
		const r = await call(`${API}.rodar`, { company: empresa.value, competencia: competencia.value });
		aviso.value = "Na fila: o eSocial é consultado em segundo plano. Atualize em alguns minutos.";
		await lista.reload();
		abrir(r.name);
	} catch (e) {
		erro.value = mensagem(e);
	} finally {
		rodando.value = false;
	}
}

async function tratar(linha, situacao, justificativa = null) {
	ocupado.value = true;
	erro.value = "";
	try {
		const r = await call(`${API}.tratar`, { nome: det.value.name, linha: linha.name, situacao, justificativa });
		aviso.value = `Registrado. Situação da competência: ${r.situacao}.`;
		await Promise.all([detalhe.reload(), lista.reload()]);
		return r;
	} catch (e) {
		if (justificativa !== null) throw e;
		erro.value = mensagem(e);
	} finally {
		ocupado.value = false;
	}
}
</script>

<style scoped>
.acao {
	@apply inline-flex items-center rounded-md border border-borda px-3 py-1.5 text-sm hover:bg-primario-suave disabled:opacity-50 min-h-[44px] md:min-h-0;
}
.campo {
	@apply rounded-md border border-borda bg-superficie px-2 py-1.5 text-sm text-texto;
}
</style>
