<template>
	<!-- Conferência da folha com o eSocial (docs/PRD-conferencia-folha-esocial.md): só leitura do eSocial; os achados,
	os motivos prováveis e o texto do e-mail vêm do servidor (conferencia_esocial.py → engine/auditoria_folha.py e
	engine/email_contabilidade.py). Roda sozinha todo dia às 5h30; "Conferir agora" só antecipa. -->
	<div class="space-y-4">
		<header class="flex flex-wrap items-end gap-2">
			<div class="flex-1">
				<h1 class="text-xl font-semibold">Conferência eSocial</h1>
				<p class="text-sm text-texto-suave">
					O ponto comparado com o que a contabilidade declarou no eSocial. Confere sozinho todo dia às 5h30, seguindo as regras do
					eSocial: no máximo 10 acessos por dia, nada do dia 1 ao 7, e a folha do mês só a partir do dia 16 seguinte.
				</p>
			</div>
			<label class="flex flex-col text-xs">
				Empresa
				<select v-model="empresa" class="campo mt-1">
					<option value="">Todas as empresas</option>
					<option v-for="e in empresas" :key="e.company" :value="e.company">{{ e.company }}</option>
				</select>
			</label>
			<label class="flex flex-col text-xs">
				Competência
				<input v-model="competencia" type="month" class="campo mt-1" />
			</label>
			<button type="button" class="acao" :disabled="!competencia || rodando || !empresas.length" @click="rodar">Conferir agora</button>
			<button type="button" class="acao" :disabled="!competencia || !empresas.length" @click="abrirImportacao">Importar arquivo do eSocial</button>
		</header>

		<p v-if="!lista.loading && !empresas.length" class="rounded-md bg-aviso-suave p-3 text-sm">
			Nenhuma empresa configurada. No Desk, abra <b>Configuracao eSocial</b>, escolha a empresa, anexe o certificado A1 e a
			senha e marque "Busca ativa".
		</p>
		<p v-if="aviso" class="text-sm text-sucesso-texto" role="status">{{ aviso }}</p>
		<p v-if="erro" class="rounded-md bg-perigo-suave p-2 text-sm text-perigo-texto" role="alert">{{ erro }}</p>

		<!-- resumo: uma linha por empresa e competência; clicar escolhe a competência -->
		<details class="rounded-md border border-borda">
			<summary class="cursor-pointer p-2 text-sm font-medium">Histórico das conferências ({{ conferencias.length }})</summary>
			<div class="overflow-x-auto">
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
							tabindex="0"
							@click="competencia = c.competencia"
							@keydown.enter="competencia = c.competencia"
						>
							<td class="p-2 font-mono">{{ c.competencia }}</td>
							<td class="p-2">{{ c.company }}</td>
							<td class="p-2"><span class="rounded px-2 py-0.5 text-xs" :class="COR[c.situacao] || ''">{{ c.situacao }}</span></td>
							<td class="p-2 text-right">{{ c.erros }}</td>
							<td class="p-2 text-right">{{ c.avisos }}</td>
							<td class="p-2 text-xs">{{ quando(c.conferido_em) }}</td>
						</tr>
					</tbody>
				</table>
			</div>
		</details>

		<p v-if="!blocos.loading && !(blocos.data || []).length" class="text-sm text-texto-suave">
			Nenhuma conferência de {{ competencia }} {{ empresa ? `para ${empresa}` : "" }} ainda. Clique em "Conferir agora".
		</p>

		<section v-for="b in blocos.data || []" :key="b.name" class="space-y-3 rounded-md border border-borda p-3" aria-live="polite">
			<header class="flex flex-wrap items-center gap-2">
				<h2 class="flex-1 text-base font-semibold">
					{{ b.company }} · {{ b.competencia }}
					<span class="ml-1 rounded px-2 py-0.5 text-xs font-normal" :class="COR[b.situacao] || ''">{{ b.situacao }}</span>
				</h2>
				<button v-if="abertasDe(b).length" type="button" class="acao" @click="abrirEmail(b)">E-mail para a contabilidade</button>
				<a class="acao" :href="`/api/method/hrms_secullum_brasil.payroll_handoff.conferencia_esocial.exportar?nome=${encodeURIComponent(b.name)}`">
					Planilha
				</a>
			</header>
			<p class="text-sm text-texto-suave">
				{{ b.eventos || 0 }} evento(s) baixado(s) do eSocial · {{ b.pessoas || 0 }} pessoa(s) com apontamento · conferido em
				{{ quando(b.conferido_em) }}
			</p>
			<!-- de onde vêm os dados: modo de teste e produção restrita NÃO são o eSocial real da empresa -->
			<p v-if="b.busca?.modo_teste" class="rounded-md bg-perigo-suave p-2 text-sm text-perigo-texto" role="alert">
				<b>Modo de teste ligado:</b> nada foi lido do eSocial de verdade, por isso tudo aparece como faltando. Desligue o
				"Modo de teste" na Configuracao eSocial desta empresa e confira de novo.
			</p>
			<p v-else-if="b.busca?.ambiente === 'Produção restrita'" class="rounded-md bg-aviso-suave p-2 text-sm" role="alert">
				<b>Produção restrita:</b> esse é o ambiente de testes do governo, não tem o que a contabilidade transmitiu. Para a
				conferência real, use "Produção" na Configuracao eSocial.
			</p>
			<details v-if="b.busca?.resumo" class="text-xs text-texto-suave">
				<summary class="cursor-pointer">Última busca no eSocial: {{ quando(b.busca.ultima_busca) }}</summary>
				<p class="mt-1 whitespace-pre-line">{{ b.busca.resumo }}</p>
			</details>
			<p v-if="b.mensagem" class="rounded-md bg-aviso-suave p-2 text-sm" role="alert">{{ b.mensagem }}</p>
			<p v-if="!b.linhas.length && b.eventos" class="text-sm text-texto-suave">Nenhuma divergência: o eSocial bate com o ponto.</p>

			<div v-for="grupo in gruposDe(b)" :key="grupo.tipo" class="space-y-2">
				<h3 class="text-sm font-semibold">{{ grupo.titulo }} ({{ grupo.linhas.length }})</h3>
				<article v-for="l in grupo.linhas" :key="l.name" class="rounded-md border border-borda p-3 text-sm">
					<p class="font-medium">
						{{ l.nome || "CPF " + l.cpf }}
						<span class="ml-1 rounded bg-superficie-suave px-1.5 py-0.5 text-xs font-normal">Empresa: {{ b.company }}</span>
						<span class="font-normal text-texto-suave"> · {{ b.regras[l.regra] || l.regra }} · {{ l.evento }}</span>
					</p>
					<p>{{ l.descricao }}</p>
					<p v-if="Number(l.valor_programa) || Number(l.valor_esocial)" class="text-xs text-texto-suave">
						Programa {{ moeda(l.valor_programa) }} · eSocial {{ moeda(l.valor_esocial) }} · diferença {{ moeda(l.diferenca) }}
					</p>
					<p class="text-xs">
						<span class="rounded bg-superficie-suave px-2 py-0.5">{{ l.situacao }}</span>
						<span v-if="l.justificativa" class="ml-1">“{{ l.justificativa }}”</span>
						<span v-if="l.tratado_por" class="ml-1 text-texto-suave">— {{ l.tratado_por }} {{ quando(l.tratado_em) }}</span>
					</p>
					<div class="mt-2 flex flex-wrap gap-2">
						<button v-if="l.situacao !== 'Cobrada do contador'" type="button" class="acao" :disabled="ocupado" @click="tratar(b, l, 'Cobrada do contador')">
							Cobrei do contador
						</button>
						<button type="button" class="acao" :disabled="ocupado" @click="justificando = { b, l }">Justificar</button>
						<button v-if="l.situacao !== 'Resolvida'" type="button" class="acao" :disabled="ocupado" @click="tratar(b, l, 'Resolvida')">Resolvida</button>
						<button v-if="l.situacao !== 'Aberta'" type="button" class="acao" :disabled="ocupado" @click="tratar(b, l, 'Aberta')">Reabrir</button>
						<router-link v-if="l.employee" class="acao" :to="{ name: 'Colaborador', params: { employee: l.employee } }">Colaborador</router-link>
					</div>
				</article>
			</div>

			<div>
				<button type="button" class="acao" :aria-expanded="String(Boolean(pessoas[b.name]))" @click="alternarPessoas(b)">
					{{ pessoas[b.name] ? "Esconder" : "Ver" }} os lançamentos por colaborador
				</button>
			</div>
			<section v-if="pessoas[b.name]" class="space-y-2" :aria-label="`Lançamentos por colaborador de ${b.company}`">
				<input v-model="buscaPessoa" type="search" class="campo w-full md:w-72" placeholder="Buscar pelo nome" aria-label="Buscar pelo nome" />
				<p v-if="pessoas[b.name] === 'carregando'" class="text-sm text-texto-suave">Carregando…</p>
				<template v-else>
					<details v-for="p in filtrarPessoas(pessoas[b.name])" :key="p.cpf" class="rounded-md border border-borda p-2 text-sm">
						<summary class="cursor-pointer">
							<b>{{ p.nome || "Sem cadastro" }}</b>
							<span class="text-texto-suave"> · {{ b.company }} · CPF {{ p.cpf }} · {{ p.eventos.length }} evento(s) no eSocial · {{ p.rubricas.length }} rubrica(s) no ponto</span>
						</summary>
						<div class="mt-2 grid gap-3 md:grid-cols-2">
							<div>
								<h4 class="text-xs font-semibold">No programa (Fechamento de Ponto)</h4>
								<p v-if="p.salario" class="text-xs">Salário vigente: {{ moeda(p.salario) }}</p>
								<p v-for="r in p.rubricas" :key="r.codigo" class="text-xs">Rubrica {{ r.codigo }}: {{ moeda(r.valor) }}</p>
								<p v-if="p.sem_codigo.length" class="text-xs text-perigo-texto">Sem "Código na folha": {{ p.sem_codigo.join(", ") }}</p>
								<p v-if="!p.rubricas.length && !p.salario" class="text-xs text-texto-suave">Nada lançado.</p>
							</div>
							<div>
								<h4 class="text-xs font-semibold">Baixado do eSocial</h4>
								<p v-if="!p.eventos.length" class="text-xs text-texto-suave">Nenhum evento baixado.</p>
								<div v-for="(e, i) in p.eventos" :key="i" class="text-xs">
									<b>{{ e.tipo }}</b> {{ e.competencia || quando(e.data) }}<span v-if="e.retificacao"> (retificação)</span>
									<span v-if="e.salario"> · salário {{ moeda(e.salario) }}</span>
									<span v-for="r in e.rubricas" :key="r.codigo" class="block pl-3">Rubrica {{ r.codigo }}: {{ moeda(r.valor) }}</span>
								</div>
							</div>
						</div>
					</details>
				</template>
			</section>
		</section>

		<DialogoTexto
			v-if="justificando"
			:aberto="Boolean(justificando)"
			titulo="Justificar a divergência"
			descricao="Explique por que está certo assim (fica registrado com o seu nome e vale nas próximas conferências)."
			rotulo-texto="Justificativa"
			:texto-inicial="justificando.l.justificativa || ''"
			:enviar="({ texto }) => tratar(justificando.b, justificando.l, 'Justificada', texto)"
			@fechar="justificando = null"
			@concluido="justificando = null"
		/>

		<!-- importar o arquivo baixado no portal do eSocial: primeiro o passo a passo (vem do servidor), depois o envio -->
		<Teleport to="body">
			<div v-if="imp" class="fixed inset-0 z-[60] flex items-center justify-center p-3" @keydown.esc="imp = null">
				<div class="absolute inset-0 bg-black/40" aria-hidden="true" @click="imp = null"></div>
				<section role="dialog" aria-modal="true" aria-labelledby="titulo-imp" class="relative max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-lg border border-borda bg-superficie p-5 shadow-xl">
					<h2 id="titulo-imp" class="text-lg font-semibold">Importar o arquivo do eSocial — {{ competencia }}</h2>
					<p v-if="!imp.guia" class="mt-3 text-sm">Carregando…</p>
					<template v-else>
						<p class="mt-1 text-sm text-texto-suave">Baixe o arquivo no portal do eSocial e traga para cá. Não gasta os acessos diários.</p>
						<ol class="mt-3 list-decimal space-y-2 pl-5 text-sm">
							<li v-for="(p, i) in imp.guia.passos" :key="i">{{ p }}</li>
						</ol>
						<a :href="imp.guia.link" target="_blank" rel="noopener" class="acao mt-3">Abrir o portal do eSocial ↗</a>
						<ul class="mt-3 space-y-1 text-xs text-texto-suave">
							<li v-for="(a, i) in imp.guia.avisos" :key="i">• {{ a }}</li>
						</ul>
						<div class="mt-4 grid gap-2 rounded-md border border-borda p-3 md:grid-cols-2">
							<label class="text-xs md:col-span-2">Empresa
								<select v-model="imp.company" class="campo mt-1 w-full">
									<option v-for="e in empresas" :key="e.company" :value="e.company">{{ e.company }}</option>
								</select>
							</label>
							<label class="text-xs">Período do pedido: de<input v-model="imp.inicio" type="date" class="campo mt-1 w-full" /></label>
							<label class="text-xs">até<input v-model="imp.fim" type="date" class="campo mt-1 w-full" /></label>
							<label class="text-xs md:col-span-2">Arquivo baixado (ZIP ou XML)
								<input type="file" accept=".zip,.xml" class="campo mt-1 w-full" @change="imp.arquivo = $event.target.files[0] || null" />
							</label>
						</div>
						<div class="mt-4 flex justify-end gap-2">
							<button type="button" class="acao" @click="imp = null">Fechar</button>
							<button type="button" class="acao" :disabled="imp.ocupado || !imp.arquivo || !imp.company" @click="importar">Importar</button>
						</div>
					</template>
					<p v-if="imp.erro" class="mt-2 whitespace-pre-line rounded-md bg-perigo-suave p-2 text-sm text-perigo-texto" role="alert">{{ imp.erro }}</p>
				</section>
			</div>
		</Teleport>

		<!-- e-mail à contabilidade: 1) escolher o motivo provável de cada divergência; 2) revisar/editar e enviar -->
		<Teleport to="body">
			<div v-if="email" class="fixed inset-0 z-[60] flex items-center justify-center p-3" @keydown.esc="email = null">
				<div class="absolute inset-0 bg-black/40" aria-hidden="true" @click="email = null"></div>
				<section role="dialog" aria-modal="true" aria-labelledby="titulo-email" class="relative max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-lg border border-borda bg-superficie p-5 shadow-xl">
					<h2 id="titulo-email" class="text-lg font-semibold">E-mail para a contabilidade — {{ email.bloco.company }}</h2>
					<p v-if="email.carregando" class="mt-3 text-sm">Carregando…</p>

					<template v-else-if="email.passo === 1">
						<p class="mt-1 text-sm text-texto-suave">Marque o que vai no e-mail e escolha o motivo mais provável de cada caso.</p>
						<fieldset v-for="l in email.linhas" :key="l.name" class="mt-3 rounded-md border border-borda p-3 text-sm">
							<legend class="px-1">
								<label class="flex items-center gap-2 font-medium">
									<input v-model="l.incluir" type="checkbox" />
									{{ l.nome || "Sem cadastro" }} — {{ l.titulo }}
								</label>
							</legend>
							<p class="text-xs text-texto-suave">{{ l.descricao }}</p>
							<div v-if="l.incluir" class="mt-2 space-y-1">
								<label v-for="m in l.motivos" :key="m.valor" class="flex items-start gap-2">
									<input v-model="l.motivo" type="radio" :name="`motivo-${l.name}`" :value="m.valor" />
									<span>{{ m.rotulo }}</span>
								</label>
								<label class="flex items-start gap-2">
									<input v-model="l.motivo" type="radio" :name="`motivo-${l.name}`" :value="email.outro" />
									<span>Outro motivo</span>
								</label>
								<input v-if="l.motivo === email.outro" v-model="l.texto_outro" type="text" class="campo w-full" placeholder="Escreva o motivo" />
							</div>
						</fieldset>
						<div class="mt-4 flex justify-end gap-2">
							<button type="button" class="acao" @click="email = null">Cancelar</button>
							<button type="button" class="acao" :disabled="email.ocupado || !email.linhas.some((l) => l.incluir)" @click="gerarEmail">Gerar e-mail</button>
						</div>
					</template>

					<template v-else>
						<p class="mt-1 text-sm text-texto-suave">Revise e edite à vontade. A planilha das divergências vai anexa.</p>
						<label class="mt-3 block text-xs">Para<input v-model="email.para" type="text" class="campo mt-1 w-full" placeholder="contabilidade@exemplo.com.br" /></label>
						<label class="mt-2 block text-xs">Com cópia (separe por vírgula)<input v-model="email.cc" type="text" class="campo mt-1 w-full" /></label>
						<label class="mt-2 block text-xs">Assunto<input v-model="email.assunto" type="text" class="campo mt-1 w-full" /></label>
						<label class="mt-2 block text-xs">Texto<textarea v-model="email.corpo" rows="16" class="campo mt-1 w-full font-mono text-xs"></textarea></label>
						<div class="mt-4 flex flex-wrap justify-end gap-2">
							<button type="button" class="acao" @click="email.passo = 1">Voltar</button>
							<button type="button" class="acao" :disabled="email.ocupado" @click="enviarEmail">Enviar à contabilidade</button>
						</div>
					</template>
					<p v-if="email.erro" class="mt-2 whitespace-pre-line rounded-md bg-perigo-suave p-2 text-sm text-perigo-texto" role="alert">{{ email.erro }}</p>
				</section>
			</div>
		</Teleport>
	</div>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue";
import { call, createResource } from "frappe-ui";
import DialogoTexto from "@/components/DialogoTexto.vue";
import { mensagem } from "@/utils/erros";
import { moeda } from "@/utils/escalas";

const API = "hrms_secullum_brasil.payroll_handoff.conferencia_esocial";
const COR = {
	"Com erros": "bg-perigo-suave text-perigo-texto",
	"Avisos pendentes": "bg-aviso-suave",
	Conferida: "bg-sucesso-suave text-sucesso-texto",
	"Sem dados do eSocial": "bg-aviso-suave",
	"Consulta em andamento": "bg-primario-suave text-primario-texto",
	Erro: "bg-perigo-suave text-perigo-texto",
};
const TRATADAS = ["Justificada", "Resolvida"];

const hoje = new Date();
const anterior = new Date(hoje.getFullYear(), hoje.getMonth() - 1, 1);
const empresa = ref(""); // vazio = todas as empresas
const competencia = ref(`${anterior.getFullYear()}-${String(anterior.getMonth() + 1).padStart(2, "0")}`);
const rodando = ref(false);
const ocupado = ref(false);
const aviso = ref("");
const erro = ref("");
const justificando = ref(null);
const pessoas = reactive({}); // conferência -> lista | "carregando"
const buscaPessoa = ref("");
const email = ref(null);
const imp = ref(null); // janela de importação do arquivo do portal

const lista = createResource({ url: `${API}.lista`, auto: true });
const empresas = computed(() => lista.data?.empresas || []);
const conferencias = computed(() => (lista.data?.conferencias || []).filter((c) => !empresa.value || c.company === empresa.value));

const blocos = createResource({
	url: `${API}.da_competencia`,
	makeParams: () => ({ competencia: competencia.value, company: empresa.value || undefined }),
	auto: true,
});
watch([empresa, competencia], () => {
	for (const k of Object.keys(pessoas)) delete pessoas[k];
	blocos.reload();
});

function gruposDe(b) {
	return [
		{ tipo: "Erro", titulo: "Erros (a contabilidade precisa corrigir)", linhas: b.linhas.filter((l) => l.tipo === "Erro") },
		{ tipo: "Aviso", titulo: "Fora do padrão (confira e justifique)", linhas: b.linhas.filter((l) => l.tipo === "Aviso") },
	].filter((g) => g.linhas.length);
}
function abertasDe(b) {
	return b.linhas.filter((l) => !TRATADAS.includes(l.situacao));
}
function quando(iso) {
	if (!iso) return "";
	const [d, h] = String(iso).split(" ");
	const [a, m, dia] = d.split("-");
	return `${dia}/${m}/${a}${h ? ` ${h.slice(0, 5)}` : ""}`;
}
function filtrarPessoas(lst) {
	const termo = buscaPessoa.value.trim().toLowerCase();
	return (lst || []).filter((p) => !termo || (p.nome || "").toLowerCase().includes(termo));
}
async function alternarPessoas(b) {
	if (pessoas[b.name]) {
		delete pessoas[b.name];
		return;
	}
	pessoas[b.name] = "carregando";
	try {
		pessoas[b.name] = await call(`${API}.por_colaborador`, { nome: b.name });
	} catch (e) {
		delete pessoas[b.name];
		erro.value = mensagem(e);
	}
}

async function recarregar() {
	await Promise.all([blocos.reload(), lista.reload()]);
}

async function rodar() {
	rodando.value = true;
	erro.value = "";
	aviso.value = "";
	try {
		if (empresa.value) await call(`${API}.rodar`, { company: empresa.value, competencia: competencia.value });
		else await call(`${API}.rodar_todas`, { competencia: competencia.value });
		aviso.value = "Na fila: o eSocial é consultado em segundo plano. Atualize em alguns minutos.";
		await recarregar();
	} catch (e) {
		erro.value = mensagem(e);
	} finally {
		rodando.value = false;
	}
}

async function tratar(b, linha, situacao, justificativa = null) {
	ocupado.value = true;
	erro.value = "";
	try {
		const r = await call(`${API}.tratar`, { nome: b.name, linha: linha.name, situacao, justificativa });
		aviso.value = `Registrado. Situação de ${b.company}: ${r.situacao}.`;
		await recarregar();
		return r;
	} catch (e) {
		if (justificativa !== null) throw e;
		erro.value = mensagem(e);
	} finally {
		ocupado.value = false;
	}
}

async function abrirImportacao() {
	imp.value = { guia: null, company: empresa.value || empresas.value[0]?.company || "", arquivo: null, erro: "" };
	try {
		const g = await call(`${API}.guia_importacao`, { competencia: competencia.value });
		Object.assign(imp.value, { guia: g, inicio: g.inicio, fim: g.fim });
	} catch (e) {
		imp.value.erro = mensagem(e);
	}
}
async function importar() {
	const i = imp.value;
	i.ocupado = true;
	i.erro = "";
	try {
		const corpo = new FormData();
		corpo.append("company", i.company);
		corpo.append("inicio", i.inicio);
		corpo.append("fim", i.fim);
		corpo.append("arquivo", i.arquivo);
		const r = await fetch(`/api/method/${API}.importar_arquivo`, {
			method: "POST",
			body: corpo,
			headers: { "X-Frappe-CSRF-Token": window.csrf_token },
		});
		const dados = await r.json();
		if (!r.ok) {
			const servidor = dados._server_messages ? JSON.parse(JSON.parse(dados._server_messages)[0]).message : "";
			throw new Error(servidor || dados.exception || "Não foi possível importar.");
		}
		const m = dados.message;
		aviso.value = `Arquivo importado: ${m.eventos} evento(s), ${m.novos} novo(s). Conferência refeita: ${m.competencias.join(", ") || "nenhum mês completo no período"}.`;
		imp.value = null;
		await recarregar();
	} catch (e) {
		i.erro = (e.message || String(e)).replace(/<br\s*\/?>/g, "\n");
	} finally {
		if (imp.value) i.ocupado = false;
	}
}

async function abrirEmail(b) {
	email.value = { bloco: b, carregando: true, passo: 1, linhas: [], erro: "" };
	try {
		const r = await call(`${API}.motivos`, { nome: b.name });
		Object.assign(email.value, {
			carregando: false,
			outro: r.outro,
			para: r.para,
			cc: r.cc,
			// com um motivo só, ele já vem escolhido; com mais de um, o RH escolhe
			linhas: r.linhas.map((l) => ({ ...l, incluir: l.tipo === "Erro", motivo: l.motivos.length === 1 ? l.motivos[0].valor : "", texto_outro: "" })),
		});
	} catch (e) {
		email.value = null;
		erro.value = mensagem(e);
	}
}
function escolhidas() {
	return email.value.linhas.filter((l) => l.incluir);
}
async function gerarEmail() {
	const e = email.value;
	e.ocupado = true;
	e.erro = "";
	try {
		const r = await call(`${API}.previa_email`, {
			nome: e.bloco.name,
			escolhas: JSON.stringify(escolhidas().map((l) => ({ linha: l.name, motivo: l.motivo, texto_outro: l.texto_outro }))),
		});
		Object.assign(e, { assunto: r.assunto, corpo: r.corpo, para: e.para || r.para, cc: e.cc || r.cc, passo: 2 });
	} catch (x) {
		e.erro = mensagem(x).replace(/<br\s*\/?>/g, "\n");
	} finally {
		e.ocupado = false;
	}
}
async function enviarEmail() {
	const e = email.value;
	e.ocupado = true;
	e.erro = "";
	try {
		const r = await call(`${API}.enviar_email`, {
			nome: e.bloco.name,
			para: e.para,
			cc: e.cc,
			assunto: e.assunto,
			corpo: e.corpo,
			linhas: JSON.stringify(escolhidas().map((l) => l.name)),
		});
		aviso.value = `E-mail enviado à contabilidade de ${e.bloco.company}; ${r.cobradas} divergência(s) marcada(s) como cobrada(s).`;
		email.value = null;
		await recarregar();
	} catch (x) {
		e.erro = mensagem(x);
	} finally {
		if (email.value) e.ocupado = false;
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
