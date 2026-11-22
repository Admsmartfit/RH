<template>
	<div class="fixed inset-0 z-40 flex justify-end bg-black/30" @click.self="emit('fechar')">
		<aside
			ref="painel"
			class="flex h-full w-full flex-col overflow-y-auto bg-superficie p-4 shadow-xl lg:w-[56rem]"
			role="dialog"
			aria-modal="true"
			aria-labelledby="titulo-talento"
			tabindex="-1"
			data-testid="gaveta-talento"
			@keydown.esc="emit('fechar')"
		>
			<div class="mb-3 flex items-start justify-between gap-2">
				<div>
					<h2 id="titulo-talento" class="text-lg font-semibold">{{ d?.nome || "Carregando…" }}</h2>
					<p v-if="d" class="text-sm text-texto-suave">{{ d.designation || "sem cargo" }} · {{ d.company }} · <strong>{{ d.etapa }}</strong></p>
				</div>
				<button type="button" class="rounded border border-borda px-2 py-0.5 text-sm" @click="emit('fechar')">Fechar</button>
			</div>
			<p v-if="erro" role="alert" class="mb-2 rounded-md border border-perigo bg-perigo-suave p-2 text-sm text-perigo-texto">{{ erro }}</p>
			<p v-if="aviso" role="status" class="mb-2 rounded-md border border-borda bg-superficie-suave p-2 text-sm">{{ aviso }}</p>

			<div v-if="d" class="grid gap-4 lg:grid-cols-2">
				<!-- esquerda: dados, triagem, entrevista -->
				<section class="space-y-3 text-sm" aria-label="Dados do candidato">
					<dl class="grid grid-cols-[8rem_1fr] gap-x-2 gap-y-1">
						<dt class="text-texto-suave">Celular</dt><dd>{{ d.celular }}</dd>
						<dt class="text-texto-suave">E-mail</dt><dd>{{ d.email || "—" }}</dd>
						<dt class="text-texto-suave">Bairro</dt><dd>{{ d.bairro || "—" }}</dd>
						<dt class="text-texto-suave">Horários</dt><dd>{{ d.turnos || "—" }}<span v-if="d.plantao_total"> · Plantão Total</span></dd>
						<template v-if="d.pede_cref">
							<dt class="text-texto-suave">CREF</dt><dd>{{ d.cref_numero }} (até {{ dataBR(d.cref_validade) }})</dd>
							<dt class="text-texto-suave">Aulas</dt><dd>{{ d.modalidades_aula.join(", ") || "—" }}</dd>
						</template>
						<dt class="text-texto-suave">Estrelas</dt>
						<dd>
							entrevista {{ d.nota_entrevista ? d.nota_entrevista.toFixed(1) : "—" }} · plantões
							{{ d.nota_plantoes ? `${d.nota_plantoes.toFixed(1)} (${d.plantoes_avaliados})` : "—" }}
						</dd>
						<template v-if="d.motivo"><dt class="text-texto-suave">Motivo</dt><dd>{{ d.motivo }}</dd></template>
					</dl>
					<button type="button" class="botao-p" @click="documentos">Ver documentos</button>

					<div class="rounded-md border border-borda p-2">
						<h3 class="text-xs font-semibold text-texto-suave">Triagem</h3>
						<p>
							{{ d.triagem.resultado || (d.triagem.liberada ? "Liberada pelo RH" : "Manual (o serviço automático está desligado)") }}
							<span v-if="d.triagem.em" class="text-xs text-texto-suave">· {{ d.triagem.em }}</span>
						</p>
						<ul v-if="d.triagem.itens?.itens" class="mt-1 text-xs">
							<li v-for="(v, k) in d.triagem.itens.itens" :key="k" :class="v === 'Grave' ? 'text-perigo-texto' : v === 'Alerta' ? 'text-alerta-texto' : ''">
								{{ k.toUpperCase() }}: {{ v }}<template v-if="d.triagem.itens.detalhes?.[k]"> — {{ d.triagem.itens.detalhes[k] }}</template>
							</li>
						</ul>
						<p v-if="d.triagem.motivo" class="text-xs text-texto-suave">Liberação: {{ d.triagem.motivo }}</p>
						<button v-if="d.etapa === 'Triagem' && rh" type="button" class="botao-p mt-1" data-testid="liberar-triagem" @click="liberar">Liberar para a entrevista</button>
					</div>

					<div v-if="['Entrevista', 'Validação', 'Banco Ativo'].includes(d.etapa) || e" class="rounded-md border border-borda p-2">
						<h3 class="text-xs font-semibold text-texto-suave">Entrevista</h3>
						<template v-if="e">
							<p>
								<strong>{{ e.situacao }}</strong><span v-if="e.inicio"> · {{ e.inicio }}</span>
							</p>
							<a v-if="e.link_meet" :href="e.link_meet" target="_blank" rel="noopener" class="font-medium text-primario-texto underline">Entrar no Google Meet</a>
							<p v-if="e.contraproposta && e.situacao === 'Contraproposta'" class="mt-1 rounded bg-alerta-suave p-1 text-alerta-texto">
								O candidato sugeriu: “{{ e.contraproposta }}”
							</p>
							<form v-if="e.situacao === 'Contraproposta'" class="mt-1 flex flex-wrap items-end gap-1" @submit.prevent="aceitarContraproposta">
								<label class="flex flex-col text-xs">Data combinada<input v-model="combinado" type="datetime-local" class="campo" required /></label>
								<button type="submit" class="botao-p">Marcar</button>
							</form>
							<div v-if="e.situacao === 'Marcada'" class="mt-1 flex flex-wrap gap-1">
								<button type="button" class="botao-p" @click="naoCompareceu('reagendar')">Não compareceu: reagendar</button>
								<button type="button" class="botao-p text-perigo-texto" @click="naoCompareceu('recusar')">Não compareceu: recusar</button>
							</div>
						</template>
						<form v-if="d.etapa === 'Entrevista' && (!e || ['Não compareceu', 'Cancelada', 'Aguardando candidato', 'Contraproposta'].includes(e.situacao))" class="mt-2 space-y-1" @submit.prevent="propor">
							<p class="text-xs text-texto-suave">Proponha de 2 a 6 horários; o candidato escolhe pelo WhatsApp e o Google Meet é criado na hora.</p>
							<div v-for="(_h, i) in horarios" :key="i" class="flex items-center gap-1">
								<label class="sr-only" :for="`h-${i}`">Horário {{ i + 1 }}</label>
								<input :id="`h-${i}`" v-model="horarios[i]" type="datetime-local" class="campo flex-1" />
								<button v-if="horarios.length > 2" type="button" class="text-xs text-texto-suave" :aria-label="`Tirar o horário ${i + 1}`" @click="horarios.splice(i, 1)">✕</button>
							</div>
							<div class="flex flex-wrap items-center gap-2">
								<button v-if="horarios.length < 6" type="button" class="botao-p" @click="horarios.push('')">+ horário</button>
								<label class="flex items-center gap-1 text-xs">E-mail Google do gerente<input v-model="emailGerente" type="email" class="campo py-0.5" placeholder="o do seu usuário" /></label>
							</div>
							<button type="submit" class="botao-p" data-testid="propor-entrevista">Enviar os horários</button>
						</form>
					</div>
				</section>

				<!-- direita: scorecard, modalidade, aprovação -->
				<section class="space-y-3 text-sm" aria-label="Avaliação e contratação">
					<form v-if="e && ['Marcada', 'Realizada'].includes(e.situacao) && d.etapa === 'Entrevista'" class="space-y-2 rounded-md border border-borda p-2" @submit.prevent="avaliar(1)">
						<h3 class="text-xs font-semibold text-texto-suave">Scorecard da entrevista</h3>
						<fieldset>
							<legend class="text-xs font-medium">Checklist de alinhamento</legend>
							<label v-for="item in d.checklist" :key="item" class="flex items-center gap-2"><input v-model="marcados" type="checkbox" :value="item" /> {{ item }}</label>
						</fieldset>
						<div v-for="criterio in d.criterios" :key="criterio">
							<p class="text-xs font-medium">{{ criterio }}</p>
							<div class="flex gap-1" role="radiogroup" :aria-label="criterio">
								<button
									v-for="n in 5"
									:key="n"
									type="button"
									role="radio"
									:aria-checked="notas[criterio] === n"
									:aria-label="`${n} estrela(s)`"
									class="text-xl leading-none"
									:class="(notas[criterio] || 0) >= n ? 'text-alerta' : 'text-borda'"
									@click="notas[criterio] = n"
								>
									★
								</button>
							</div>
						</div>
						<p class="text-xs">Média: <strong>{{ media ?? "—" }}</strong> (mínimo {{ d.nota_minima }})</p>
						<label v-if="media !== null && media < d.nota_minima" class="flex flex-col text-xs">
							Justificativa para aprovar abaixo do mínimo
							<textarea v-model="justificativa" rows="2" class="campo"></textarea>
						</label>
						<div class="flex gap-2">
							<button type="submit" class="rounded-md bg-primario-forte px-3 py-1.5 text-sm font-medium text-sobre-primario" data-testid="aprovar-entrevista">Aprovar (gerente)</button>
							<button type="button" class="botao-p text-perigo-texto" @click="avaliar(0)">Reprovar</button>
						</div>
					</form>

					<div v-if="['Validação', 'Banco Ativo'].includes(d.etapa)" class="space-y-2 rounded-md border border-borda p-2">
						<h3 class="text-xs font-semibold text-texto-suave">Modalidade e valor pago</h3>
						<table class="w-full text-xs">
							<thead class="text-left text-texto-suave"><tr><th class="py-1">Modalidade</th><th>Recebe por</th><th>Valor</th><th></th></tr></thead>
							<tbody>
								<tr v-for="m in d.modalidades" :key="m.nome" class="border-t border-borda" :class="m.bloqueada ? 'opacity-50' : ''">
									<td class="py-1">{{ m.nome }}<span v-if="m.restrita" class="ml-1 text-alerta-texto">(restrita)</span></td>
									<td>{{ m.clt ? "Ponto (CLT)" : m.unidade || "—" }}</td>
									<td>{{ m.valor ? moeda(m.valor) : "—" }}<span v-if="m.unidade === 'Hora-aula'" class="block text-texto-suave">dom {{ m.pct_domingo }}% · fer {{ m.pct_feriado }}% · not {{ m.pct_noturno }}%</span></td>
									<td>
										<button v-if="rh && !m.bloqueada && d.etapa === 'Validação'" type="button" class="botao-p" :class="d.modalidade === m.nome ? 'border-primario' : ''" @click="definirModalidade(m.nome)">
											{{ d.modalidade === m.nome ? "Escolhida" : "Escolher" }}
										</button>
										<span v-else-if="m.bloqueada" class="text-texto-suave">bloqueada p/ o cargo</span>
									</td>
								</tr>
							</tbody>
						</table>
						<p v-if="d.falta.length" class="rounded bg-alerta-suave p-1 text-xs text-alerta-texto">
							Falta o candidato completar (link enviado pelo WhatsApp): {{ d.falta.join(" ") }}
						</p>
						<p class="text-xs">
							Gerente: {{ d.aprovado_gerente.em ? `${d.aprovado_gerente.por} em ${d.aprovado_gerente.em}` : "—" }} · RH:
							{{ d.aprovado_rh.em ? `${d.aprovado_rh.por} em ${d.aprovado_rh.em}` : "—" }}
						</p>
						<button v-if="rh && d.etapa === 'Validação'" type="button" class="rounded-md bg-primario-forte px-3 py-1.5 text-sm font-medium text-sobre-primario disabled:opacity-50" :disabled="!d.modalidade || d.falta.length" data-testid="aprovar-rh" @click="acao('aprovar_rh', {}, 'Aprovado: entrou no Banco Ativo.')">
							Aprovar (RH) — entra no Banco Ativo
						</button>
						<button v-if="rh && d.etapa === 'Banco Ativo' && d.clt" type="button" class="botao-p" @click="ficha">Ficha de admissão (para o Secullum)</button>
						<p v-if="d.employee" class="text-xs text-conforme-texto">Admitido: funcionário {{ d.employee }}.</p>
					</div>

					<div class="flex flex-wrap gap-2 border-t border-borda pt-2">
						<button v-if="!['Recusado', 'Suspenso'].includes(d.etapa)" type="button" class="botao-p text-perigo-texto" @click="recusar(0)">Recusar</button>
						<button v-if="d.etapa === 'Banco Ativo'" type="button" class="botao-p text-perigo-texto" @click="recusar(1)">Suspender</button>
						<button v-if="rh && d.etapa === 'Suspenso'" type="button" class="botao-p" @click="acao('reativar', {}, 'Reativado.')">Reativar</button>
					</div>
				</section>
			</div>
		</aside>
	</div>
</template>

<script setup>
// Gaveta do candidato (docs/PRD-banco-talentos-v2.md, seção 5): à esquerda os dados, a triagem e a entrevista (com o
// Google Meet); à direita o scorecard, a modalidade com o valor pago e a dupla aprovação. Regras no servidor
// (apuracao/banco_talentos.py, apuracao/entrevistas.py, engine/talentos.py).
import { computed, nextTick, onMounted, reactive, ref } from "vue";
import { call, createResource } from "frappe-ui";
import { mensagem } from "@/utils/erros";
import { moeda } from "@/utils/escalas";
import { dataBR } from "@/utils/tempo";

const props = defineProps({ nome: { type: String, required: true }, rh: { type: Boolean, default: false } });
const emit = defineEmits(["fechar", "mudou"]);
const BT = "hrms_secullum_brasil.apuracao.banco_talentos";
const ENT = "hrms_secullum_brasil.apuracao.entrevistas";

const painel = ref(null);
const erro = ref("");
const aviso = ref("");
const horarios = ref(["", ""]);
const emailGerente = ref("");
const combinado = ref("");
const marcados = ref([]);
const notas = reactive({});
const justificativa = ref("");

const dados = createResource({
	url: `${BT}.talento`,
	makeParams: () => ({ prestador: props.nome }),
	auto: true,
	onSuccess: (x) => {
		if (x.entrevista) {
			Object.assign(notas, Object.fromEntries(Object.entries(x.entrevista.notas || {}).filter(([, v]) => v)));
			marcados.value = x.entrevista.checklist || [];
		}
	},
	onError: (e) => (erro.value = mensagem(e)),
});
const d = computed(() => dados.data);
const e = computed(() => dados.data?.entrevista);
const media = computed(() => {
	const valores = (d.value?.criterios || []).map((c) => notas[c]).filter(Boolean);
	if (!valores.length) return null;
	return Math.round((valores.reduce((a, b) => a + b, 0) / valores.length) * 100) / 100;
});
onMounted(() => nextTick(() => painel.value?.focus()));

async function chamar(metodo, params, texto) {
	erro.value = "";
	aviso.value = "";
	try {
		const r = await call(metodo, params);
		aviso.value = typeof texto === "function" ? texto(r) : texto;
		emit("mudou");
		await dados.reload();
		return r;
	} catch (x) {
		erro.value = mensagem(x) || "Não foi possível concluir.";
		return null;
	}
}
const acao = (metodo, extra, texto) => chamar(`${BT}.${metodo}`, { prestador: props.nome, ...extra }, texto);

function liberar() {
	const motivo = window.prompt("Liberar para a entrevista. Motivo (ex.: documentos conferidos):");
	if (motivo?.trim()) acao("liberar_triagem", { motivo }, "Liberado para a entrevista.");
}
function recusar(suspender) {
	const motivo = window.prompt(suspender ? "Motivo da suspensão:" : "Motivo da recusa (o candidato só volta depois de 90 dias):");
	if (motivo?.trim()) acao("recusar", { motivo, suspender }, suspender ? "Suspenso." : "Recusado.");
}
async function documentos() {
	try {
		const r = await call(`${BT}.documentos`, { prestador: props.nome });
		const urls = [r.cref_foto, r.comprovante_endereco].filter(Boolean);
		urls.forEach((u) => window.open(u, "_blank", "noopener"));
		if (!urls.length) aviso.value = "Sem documentos anexados.";
	} catch (x) {
		erro.value = mensagem(x);
	}
}
const definirModalidade = (m) =>
	acao("definir_modalidade", { modalidade: m }, (r) => (r.falta?.length ? "Modalidade escolhida. O candidato recebeu o link para completar o cadastro." : "Modalidade escolhida."));
async function ficha() {
	const r = await acao("ficha_de_admissao", {}, "Ficha gerada.");
	if (r?.file_url) window.open(r.file_url, "_blank", "noopener");
}

function propor() {
	const lista = horarios.value.filter(Boolean).map((h) => h.replace("T", " "));
	chamar(`${ENT}.propor`, { prestador: props.nome, horarios: lista, email_gerente: emailGerente.value || undefined }, "Horários enviados ao candidato pelo WhatsApp.");
}
const aceitarContraproposta = () => chamar(`${ENT}.aceitar_contraproposta`, { agenda: e.value.name, inicio: combinado.value.replace("T", " ") }, "Entrevista marcada.");
function naoCompareceu(acaoNC) {
	const motivo = acaoNC === "recusar" ? window.prompt("Motivo da recusa:", "não compareceu à entrevista") : "";
	if (acaoNC === "recusar" && motivo === null) return;
	chamar(`${ENT}.nao_compareceu`, { agenda: e.value.name, acao: acaoNC, motivo }, acaoNC === "recusar" ? "Recusado." : "Proponha novos horários.");
}
const avaliar = (aprovar) =>
	chamar(
		`${ENT}.avaliar`,
		{ agenda: e.value.name, notas: { ...notas }, checklist: marcados.value, justificativa: justificativa.value, aprovar },
		aprovar ? "Entrevista aprovada: falta a validação do RH." : "Reprovado."
	);
</script>

<style scoped>
.campo {
	@apply rounded-md border border-borda bg-superficie px-2 py-1 text-sm text-texto;
}
.botao-p {
	@apply inline-flex items-center rounded border border-borda px-2 py-0.5 text-xs text-texto;
}
</style>
