<template>
	<!-- docs/PRD-documentos-prontuario.md: emissão do kit ou de um documento avulso. Tudo que aparece (dados, o que
	falta, datas do contrato) vem do servidor (documentos_prontuario.previa); a emissão é recusada se faltar dado. -->
	<Teleport to="body">
		<div class="fixed inset-0 z-[60] flex items-center justify-center p-3" @keydown.esc="emit('fechar')">
			<div class="absolute inset-0 bg-black/40" aria-hidden="true" @click="emit('fechar')"></div>
			<section role="dialog" aria-modal="true" aria-labelledby="titulo-emitir" class="relative max-h-[94vh] w-full max-w-3xl overflow-y-auto rounded-lg border border-borda bg-superficie p-5 shadow-xl">
				<h2 id="titulo-emitir" class="text-lg font-semibold">Emitir documentos — {{ dados?.colaborador?.nome || employee }}</h2>
				<p v-if="!dados && !erro" class="mt-3 text-sm">Carregando…</p>
				<p v-if="erro" class="mt-3 whitespace-pre-line rounded-md border border-perigo bg-perigo-suave p-3 text-sm text-perigo-texto" role="alert">{{ erro }}</p>

				<template v-if="dados && !emitidos">
					<fieldset class="mt-3 flex flex-wrap gap-4 text-sm" aria-label="O que emitir">
						<label class="flex items-center gap-2"><input v-model="modo" type="radio" value="kit" /> Kit de contratação</label>
						<label class="flex items-center gap-2"><input v-model="modo" type="radio" value="avulso" /> Documento avulso</label>
					</fieldset>

					<label v-if="modo === 'kit'" class="mt-3 flex flex-col text-xs font-medium text-texto-suave">
						Kit
						<select v-model="kit" class="campo mt-1" @change="carregar">
							<option value="">Escolha…</option>
							<option v-for="k in dados.kits" :key="k.name" :value="k.name">{{ k.titulo }}{{ k.name === dados.kit_sugerido ? " (sugerido para o cargo)" : "" }}</option>
						</select>
					</label>
					<label v-else class="mt-3 flex flex-col text-xs font-medium text-texto-suave">
						Modelo
						<select v-model="avulso" class="campo mt-1" @change="carregar">
							<option value="">Escolha…</option>
							<option v-for="m in dados.modelos_ativos" :key="m.name" :value="m.name">{{ m.titulo }}</option>
						</select>
					</label>

					<ul v-if="dados.documentos.length" class="mt-3 space-y-1 text-sm" aria-label="Documentos">
						<li v-for="d in dados.documentos" :key="d.modelo" class="flex flex-wrap items-center gap-2">
							<input
								:id="`doc-${d.modelo}`"
								v-model="marcados"
								type="checkbox"
								:value="d.modelo"
								:disabled="modo === 'avulso' || Boolean(d.obrigatorio) || !d.ativo"
							/>
							<label :for="`doc-${d.modelo}`" class="flex-1">
								{{ d.titulo }}
								<span v-if="!d.obrigatorio" class="text-xs text-texto-suave">(opcional)</span>
								<span v-if="!d.ativo" class="text-xs text-perigo-texto">— modelo inativo ({{ d.status_validacao }})</span>
							</label>
							<button type="button" class="text-xs underline" @click="ver(d.modelo)">Ver preenchido</button>
						</li>
					</ul>

					<div class="mt-4 grid gap-3 sm:grid-cols-3">
						<label class="flex flex-col text-xs font-medium text-texto-suave">
							Início do contrato
							<input v-model="p.data_inicio" type="date" class="campo mt-1" @change="carregar" />
						</label>
						<label class="flex flex-col text-xs font-medium text-texto-suave">
							Data da assinatura
							<input v-model="p.data_assinatura" type="date" class="campo mt-1" @change="carregar" />
						</label>
						<label class="flex flex-col text-xs font-medium text-texto-suave">
							Salário (R$)
							<input v-model="p.salario" type="number" min="0" step="0.01" class="campo mt-1" @change="carregar" />
						</label>
						<label class="flex flex-col text-xs font-medium text-texto-suave">
							Horas por semana
							<input v-model="p.carga_horaria_semanal" type="number" min="1" max="44" class="campo mt-1" @change="carregar" />
						</label>
						<label class="flex flex-col text-xs font-medium text-texto-suave">
							Escala
							<input v-model="p.escala_resumo" type="text" class="campo mt-1" @change="carregar" />
						</label>
						<label class="flex flex-col text-xs font-medium text-texto-suave">
							Prêmio de referência (R$)
							<input v-model="p.valor_premio" type="number" min="0" step="0.01" class="campo mt-1" @change="carregar" />
						</label>
					</div>

					<fieldset v-if="dados.tem_experiencia" class="mt-4 rounded-md border border-borda p-3 text-sm">
						<legend class="px-1 text-xs font-medium text-texto-suave">Prazo da experiência</legend>
						<div class="flex flex-wrap items-center gap-2">
							<button v-for="d in [30, 45, 90]" :key="d" type="button" class="acao" :class="Number(p.prazo_experiencia_dias) === d ? 'bg-primario-suave font-medium' : ''" @click="prazo(d)">{{ d }} dias</button>
							<label class="flex items-center gap-1 text-xs">Outro: <input v-model="p.prazo_experiencia_dias" type="number" min="1" max="90" class="campo w-20" @change="carregar" /></label>
						</div>
						<p class="mt-2 font-medium" data-testid="datas-experiencia">
							Início: {{ dataBR(dados.contrato.inicio) }} → término: {{ dados.contrato.fim ? dataBR(dados.contrato.fim) : "—" }} ({{ dados.contrato.prazo || "?" }} dias)
						</p>
					</fieldset>

					<div v-if="dados.manuais.length" class="mt-4 grid gap-3 sm:grid-cols-2">
						<label v-for="m in dados.manuais" :key="m.chave" class="flex flex-col text-xs font-medium text-texto-suave">
							{{ m.rotulo }}
							<input v-model="manual[m.chave]" :type="m.tipo === 'Moeda' || m.tipo === 'Número' ? 'number' : m.tipo === 'Data' ? 'date' : 'text'" step="0.01" class="campo mt-1" @change="carregar" />
						</label>
					</div>

					<section class="mt-4" aria-labelledby="titulo-conferir">
						<h3 id="titulo-conferir" class="text-sm font-semibold">Confira os dados</h3>
						<dl class="mt-1 grid gap-x-3 gap-y-1 text-sm sm:grid-cols-[12rem_1fr]">
							<template v-for="c in dados.conferencia" :key="c.rotulo">
								<dt class="text-texto-suave">{{ c.rotulo }}</dt>
								<dd>{{ c.valor || "—" }}</dd>
							</template>
						</dl>
					</section>

					<div v-if="dados.faltantes.length" class="mt-4 rounded-md border border-perigo bg-perigo-suave p-3 text-sm text-perigo-texto" role="alert">
						<p class="font-medium">Falta completar antes de emitir:</p>
						<ul class="mt-1 list-disc pl-5">
							<li v-for="f in dados.faltantes" :key="f.variavel">
								{{ f.rotulo }} —
								<a v-if="f.onde.startsWith('Colaborador')" :href="dados.links.colaborador" target="_blank" rel="noopener" class="underline">no cadastro do colaborador</a>
								<a v-else-if="f.onde.startsWith('Empresa')" :href="dados.links.empresa" target="_blank" rel="noopener" class="underline">no cadastro da empresa (Dados para contratos)</a>
								<span v-else>preencha acima</span>
							</li>
						</ul>
						<button type="button" class="acao mt-2" @click="carregar">Já completei: conferir de novo</button>
					</div>

					<div class="mt-5 flex justify-end gap-2">
						<button type="button" class="acao" @click="emit('fechar')">Cancelar</button>
						<button type="button" class="acao bg-primario-forte font-medium text-sobre-primario" :disabled="!podeEmitir || ocupado" @click="emitir">
							{{ ocupado ? "Gerando…" : `Emitir ${escolhidos.length} documento(s)` }}
						</button>
					</div>
				</template>

				<template v-if="emitidos">
					<p class="mt-3 rounded-md border border-conforme bg-conforme-suave p-3 text-sm" role="status">{{ emitidos.documentos.length }} documento(s) gerado(s) em PDF.</p>
					<div class="mt-3 flex flex-wrap gap-2">
						<a :href="`/api/method/${API}.baixar_lote?lote=${encodeURIComponent(emitidos.lote)}`" class="acao bg-primario-forte font-medium text-sobre-primario">Baixar PDF único p/ impressão</a>
						<button type="button" class="acao" @click="emit('emitido')">Fechar</button>
					</div>
				</template>
			</section>
		</div>

		<div v-if="visto" class="fixed inset-0 z-[70] flex items-center justify-center p-3" @keydown.esc="visto = null">
			<div class="absolute inset-0 bg-black/40" aria-hidden="true" @click="visto = null"></div>
			<section role="dialog" aria-modal="true" aria-label="Documento preenchido" class="relative flex h-[90vh] w-full max-w-3xl flex-col rounded-lg border border-borda bg-superficie p-3 shadow-xl">
				<header class="mb-2 flex items-center gap-2"><h3 class="flex-1 font-semibold">{{ visto.titulo }}</h3><button type="button" class="acao" @click="visto = null">Fechar</button></header>
				<iframe title="Documento preenchido" sandbox="" class="flex-1 rounded border border-borda bg-white" :srcdoc="visto.pagina"></iframe>
			</section>
		</div>
	</Teleport>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { call } from "frappe-ui";
import { mensagem } from "@/utils/erros";
import { dataBR } from "@/utils/tempo";

const API = "hrms_secullum_brasil.apuracao.documentos_prontuario";
const props = defineProps({ employee: { type: String, required: true } });
const emit = defineEmits(["fechar", "emitido"]);

const dados = ref(null);
const erro = ref("");
const ocupado = ref(false);
const modo = ref("kit");
const kit = ref("");
const avulso = ref("");
const marcados = ref([]);
const emitidos = ref(null);
const visto = ref(null);
const p = reactive({});
const manual = reactive({});

const escolhidos = computed(() => (modo.value === "avulso" ? (avulso.value ? [avulso.value] : []) : marcados.value));
const podeEmitir = computed(() => dados.value && escolhidos.value.length && !dados.value.faltantes.length);

function parametros() {
	return JSON.stringify({ ...p, manual: { ...manual } });
}

async function carregar() {
	erro.value = "";
	try {
		const args = { employee: props.employee, parametros: parametros() };
		if (modo.value === "kit" && kit.value) args.kit = kit.value;
		if (modo.value === "avulso" && avulso.value) args.modelos = JSON.stringify([avulso.value]);
		if (modo.value === "avulso" && !avulso.value) args.modelos = JSON.stringify([]);
		const r = await call(`${API}.previa`, args);
		if (!dados.value && r.kit) kit.value = r.kit;
		dados.value = r;
		Object.assign(p, Object.fromEntries(Object.entries(r.parametros).map(([k, v]) => [k, p[k] ?? v ?? ""])));
		for (const m of r.manuais) if (manual[m.chave] === undefined) manual[m.chave] = m.valor;
		const ativos = r.documentos.filter((d) => d.ativo).map((d) => d.modelo);
		marcados.value = marcados.value.filter((m) => ativos.includes(m));
		for (const d of r.documentos) if (d.ativo && (d.obrigatorio || !marcados.value.length) && !marcados.value.includes(d.modelo)) marcados.value.push(d.modelo);
	} catch (e) {
		erro.value = mensagem(e);
	}
}

function prazo(dias) {
	p.prazo_experiencia_dias = dias;
	carregar();
}

async function ver(modelo) {
	try {
		const r = await call(`${API}.ver_documento`, { employee: props.employee, modelo, parametros: parametros() });
		visto.value = {
			titulo: r.titulo,
			pagina: `<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{font-family:Arial,sans-serif;font-size:13px;line-height:1.45;padding:16px;color:#000}p{margin:0 0 6px}.marcador{display:inline-block;min-width:2.2em}</style></head><body>${r.html}</body></html>`,
		};
	} catch (e) {
		erro.value = mensagem(e);
	}
}

async function emitir() {
	ocupado.value = true;
	erro.value = "";
	try {
		const args = { employee: props.employee, modelos: JSON.stringify(escolhidos.value), parametros: parametros() };
		if (modo.value === "kit" && kit.value) args.kit = kit.value;
		emitidos.value = await call(`${API}.emitir`, args);
	} catch (e) {
		erro.value = mensagem(e).replace(/<br\s*\/?>/g, "\n");
	} finally {
		ocupado.value = false;
	}
}

onMounted(carregar);
</script>

<style scoped>
.acao {
	@apply inline-flex items-center rounded-md border border-borda px-3 py-1.5 text-sm hover:bg-primario-suave disabled:opacity-50 min-h-[44px] md:min-h-0;
}
.campo {
	@apply rounded-md border border-borda bg-superficie px-2 py-1.5 text-sm text-texto;
}
</style>
