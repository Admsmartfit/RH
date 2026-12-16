<template>
	<!-- Acessos (RH, 16/12/2026): um perfil por pessoa. Os papéis e a tabela de gestores são feitos pelo servidor
	(utils/perfis_acesso.py, regra em engine/perfis_acesso.py); aqui só se escolhe. Só RH e administrador. -->
	<div class="space-y-5">
		<header class="flex flex-wrap items-center gap-3">
			<h1 class="flex-1 text-xl font-semibold">Acessos</h1>
		</header>

		<p v-if="!podeVer" class="text-sm text-texto-suave">Só o RH e o administrador dão acesso às pessoas.</p>

		<template v-else>
			<ul class="grid gap-2 text-sm sm:grid-cols-2">
				<li v-for="p in lista.data?.perfis || []" :key="p.perfil" class="rounded-md border border-borda p-2">
					<span class="font-medium">{{ p.perfil }}</span>
					<span class="block text-texto-suave">{{ p.descricao }}</span>
				</li>
			</ul>
			<p v-if="aviso" class="rounded-md border border-conforme bg-conforme-suave p-3 text-sm" role="status">{{ aviso }}</p>
			<p v-if="erro" class="whitespace-pre-line rounded-md border border-perigo bg-perigo-suave p-3 text-sm text-perigo-texto" role="alert">{{ erro }}</p>

			<section aria-labelledby="titulo-dar" class="space-y-2">
				<h2 id="titulo-dar" class="text-base font-semibold">Dar acesso a uma pessoa</h2>
				<div class="flex flex-wrap items-center gap-2">
					<input v-model="busca" type="search" class="campo w-72" placeholder="Nome ou e-mail do usuário" aria-label="Buscar usuário" @input="buscar" />
					<ul v-if="achados.length" class="w-full space-y-1">
						<li v-for="a in achados" :key="a.user">
							<button type="button" class="acao" @click="editar({ user: a.user, nome: a.nome || a.user, perfil: '', unidades: [] })">
								{{ a.nome || a.user }} <span class="text-texto-suave">· {{ a.user }}</span>
							</button>
						</li>
					</ul>
				</div>
				<p class="text-xs text-texto-suave">A pessoa precisa ter um usuário no sistema. O colaborador ganha usuário no cadastro dele (campo ID do Usuário).</p>
			</section>

			<section v-if="editando" aria-labelledby="titulo-editar" class="space-y-3 rounded-lg border border-borda p-3" data-testid="editar-acesso">
				<h2 id="titulo-editar" class="text-base font-semibold">{{ editando.nome }}</h2>
				<fieldset class="space-y-1">
					<legend class="text-sm font-medium">Perfil</legend>
					<label v-for="p in opcoes" :key="p.valor" class="flex items-center gap-2 text-sm">
						<input v-model="editando.perfil" type="radio" name="perfil" :value="p.valor" />
						{{ p.rotulo }}
					</label>
				</fieldset>
				<fieldset v-if="editando.perfil === 'Gerente de unidade'" class="space-y-1">
					<legend class="text-sm font-medium">Unidades que ele gerencia</legend>
					<label v-for="e in lista.data?.empresas || []" :key="e" class="flex items-center gap-2 text-sm">
						<input v-model="editando.unidades" type="checkbox" :value="e" />
						{{ e }}
					</label>
				</fieldset>
				<div class="flex gap-2">
					<button type="button" class="acao bg-primario-forte font-medium text-sobre-primario" :disabled="ocupado" @click="salvar">Salvar</button>
					<button type="button" class="acao" :disabled="ocupado" @click="editando = null">Cancelar</button>
				</div>
				<p class="text-xs text-texto-suave">A pessoa precisa sair e entrar de novo no sistema para o acesso novo valer.</p>
			</section>

			<section aria-labelledby="titulo-pessoas">
				<h2 id="titulo-pessoas" class="mb-2 text-base font-semibold">Quem tem acesso</h2>
				<p v-if="lista.loading" class="text-sm text-texto-suave">Carregando…</p>
				<div v-else class="overflow-x-auto rounded-lg border border-borda">
					<table class="w-full text-sm">
						<thead class="bg-superficie-suave text-left text-xs text-texto-suave">
							<tr>
								<th class="p-2">Pessoa</th>
								<th class="p-2">Perfil</th>
								<th class="p-2">Unidades</th>
								<th class="p-2"><span class="sr-only">Ações</span></th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="p in lista.data?.pessoas || []" :key="p.user" class="border-t border-borda">
								<td class="p-2 font-medium">
									{{ p.nome }}
									<span class="block text-xs font-normal text-texto-suave">
										{{ p.user }}{{ p.administrador ? " · administrador" : "" }}{{ p.ativo ? "" : " · desativado" }}
									</span>
								</td>
								<td class="p-2">{{ p.perfil || "Sem acesso" }}</td>
								<td class="p-2">{{ p.perfil === "Gerente geral" ? "Todas" : p.unidades.join(", ") }}</td>
								<td class="p-2 text-right">
									<button v-if="p.user !== lista.data.eu" type="button" class="acao" @click="editar(p)">Mudar</button>
								</td>
							</tr>
						</tbody>
					</table>
				</div>
			</section>
		</template>
	</div>
</template>

<script setup>
import { computed, inject, ref } from "vue";
import { call, createResource } from "frappe-ui";
import { mensagem } from "@/utils/erros";

const API = "hrms_secullum_brasil.utils.perfis_acesso";
const sessao = inject("sessao", null);
const podeVer = computed(() => Boolean(sessao?.data?.pode_abrir_desk));
const lista = createResource({ url: `${API}.listar`, auto: podeVer.value });

const opcoes = computed(() => [
	...(lista.data?.perfis || []).map((p) => ({ valor: p.perfil, rotulo: p.perfil })),
	{ valor: "", rotulo: "Sem acesso (tira o perfil)" },
]);
const editando = ref(null);
const ocupado = ref(false);
const aviso = ref("");
const erro = ref("");
const busca = ref("");
const achados = ref([]);
let espera = null;

function buscar() {
	clearTimeout(espera);
	espera = setTimeout(async () => {
		achados.value = busca.value.trim().length < 2 ? [] : await call(`${API}.buscar`, { texto: busca.value });
	}, 300);
}

function editar(p) {
	editando.value = { user: p.user, nome: p.nome, perfil: p.perfil === "Personalizado" ? "" : p.perfil, unidades: [...(p.unidades || [])] };
	achados.value = [];
	busca.value = "";
	aviso.value = erro.value = "";
}

async function salvar() {
	const e = editando.value;
	ocupado.value = true;
	erro.value = "";
	try {
		const r = await call(`${API}.definir`, { user: e.user, perfil: e.perfil, unidades: JSON.stringify(e.unidades) });
		aviso.value = `${e.nome}: ${r.perfil || "sem acesso"}. Peça para sair e entrar de novo no sistema.`;
		editando.value = null;
		await lista.reload();
	} catch (err) {
		erro.value = mensagem(err);
	} finally {
		ocupado.value = false;
	}
}
</script>
