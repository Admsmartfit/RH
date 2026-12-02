<template>
	<div class="space-y-4 pb-24">
		<div class="flex flex-wrap items-end gap-3">
			<h1 class="mr-auto text-xl font-semibold">
				Cartão ponto — {{ nomeDaCompetencia(filtros.competencia) }}
			</h1>
			<label class="flex min-w-64 flex-col text-xs font-medium text-texto-suave">
				Colaborador
				<select class="campo mt-1" :value="employee" @change="(e) => irPara(e.target.value)">
					<option value="">Escolha…</option>
					<option v-for="c in lista.data || []" :key="c.name" :value="c.name">
						{{ c.employee_name }}{{ c.designation ? ` — ${c.designation}` : "" }}
					</option>
				</select>
			</label>
			<div class="flex gap-1" role="group" aria-label="Navegar entre colaboradores">
				<button type="button" class="botao" :disabled="!vizinhos.anterior" title="Colaborador anterior ([)" @click="irPara(vizinhos.anterior)">
					◀ Anterior
				</button>
				<button type="button" class="botao" :disabled="!vizinhos.proximo" title="Próximo colaborador (])" @click="irPara(vizinhos.proximo)">
					Próximo ▶
				</button>
			</div>
		</div>

		<p v-if="!employee" class="text-sm text-texto-suave">
			Escolha o colaborador para ver e corrigir o cartão do mês. Dica: na central de inconsistências, "Abrir no
			cartão" já abre no dia do problema.
		</p>

		<Bloco v-else :titulo="cartao.data ? cartao.data.colaborador.employee_name : 'Cartão ponto'" :recurso="cartao">
			<template #acoes>
				<button
					v-if="cartao.data && podeEditar"
					type="button"
					class="botao text-sm"
					data-testid="abrir-termo"
					@click="termoAberto = true"
				>
					Termo de ocorrências
				</button>
				<button
					v-if="cartao.data && podeEditar"
					type="button"
					class="botao text-sm"
					data-testid="abrir-lancamento"
					:disabled="Boolean(quantosAlterados)"
					:title="quantosAlterados ? 'Salve ou desfaça as alterações da grade antes' : 'Falta, atestado, férias, licença ou afastamento'"
					@click="abrirLancamento()"
				>
					Lançar ausência
				</button>
				<router-link
					:to="{ name: 'Colaborador', params: { employee }, query: { competencia: filtros.competencia } }"
					class="text-sm text-primario-texto"
				>
					Linha do tempo
				</router-link>
			</template>
			<template v-if="cartao.data">
				<p class="mb-3 text-xs text-texto-suave">
					{{ cartao.data.colaborador.designation || "Sem cargo" }} · {{ cartao.data.colaborador.company }}
					<template v-if="cartao.data.colaborador.cpf"> · CPF {{ cartao.data.colaborador.cpf }}</template>
				</p>
				<HorarioColaborador
					v-if="cartao.data.horario"
					:key="employee"
					:employee="employee"
					:nome="cartao.data.colaborador.employee_name"
					:horario="cartao.data.horario"
				/>
				<dl class="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4 lg:grid-cols-8" aria-label="Totais do período">
					<div v-for="t in totais" :key="t.campo">
						<dt class="text-texto-suave">{{ t.rotulo }}</dt>
						<dd class="font-semibold">
							<Minutos v-if="t.minutos" :minutos="cartao.data.totais[t.campo]" />
							<span v-else>{{ cartao.data.totais[t.campo] }}</span>
						</dd>
					</div>
				</dl>
				<!-- correções do período (pedido do RH, 04/11/2026): quem corrigiu, o que falta aprovar e o Secullum -->
				<p
					v-if="resumoCorrecoes"
					class="mt-3 rounded-md border border-borda px-3 py-2 text-sm"
					data-testid="resumo-correcoes"
					aria-label="Correções do período"
				>
					<span class="font-semibold">Correções:</span> {{ resumoCorrecoes }}
				</p>
				<section
					v-if="cartao.data.banco"
					class="mt-3 flex flex-wrap items-baseline gap-x-6 gap-y-1 rounded-md border border-borda px-3 py-2 text-sm"
					aria-label="Banco de horas"
					data-testid="banco"
				>
					<span class="font-semibold">Banco de horas</span>
					<span>
						Saldo em {{ dataBR(cartao.data.banco.referencia) }}:
						<strong :class="cartao.data.banco.saldo < 0 ? 'text-perigo-texto' : 'text-conforme-texto'">
							{{ cartao.data.banco.saldo > 0 ? "+" : "" }}<Minutos :minutos="cartao.data.banco.saldo" />
						</strong>
					</span>
					<span>No mês: +<Minutos :minutos="cartao.data.banco.creditos_mes" /> crédito, −<Minutos :minutos="cartao.data.banco.debitos_mes" /> débito</span>
					<span v-if="cartao.data.banco.a_vencer_em_breve" class="text-alerta-texto">
						<Minutos :minutos="cartao.data.banco.a_vencer_em_breve" /> vencem em breve (o primeiro em
						{{ dataBR(cartao.data.banco.proximo_vencimento) }})
					</span>
					<a :href="cartao.data.banco.lista" class="text-xs text-primario-texto underline">Ver movimentos</a>
				</section>
				<p id="ajuda-grade" class="mt-3 text-xs text-texto-suave">
					Digite os horários (HH:MM). Enter ou ↓ desce para o dia seguinte, ↑ sobe, Esc desfaz a célula. As
					alterações ficam marcadas até você clicar em Salvar. [ e ] trocam de colaborador.
				</p>

				<div
					v-if="selecionados.size"
					class="mt-3 flex flex-wrap items-center gap-2 rounded-md border border-primario bg-primario-suave p-2 text-sm"
					role="group"
					aria-label="Correção em lote"
				>
					<span class="font-medium">{{ selecionados.size }} dia(s) selecionado(s)</span>
					<select v-model="justificativaDoLote" class="campo py-1 text-xs" aria-label="Justificativa do Secullum para o abono em lote">
						<option value="">Justificativa (opcional)</option>
						<option v-for="j in cartao.data.justificativas" :key="j.name" :value="j.name">
							{{ j.nome_abreviado }} — {{ j.nome_completo }}
						</option>
					</select>
					<button type="button" class="botao bg-superficie" @click="abonarSelecionados">Abonar os dias</button>
					<button type="button" class="botao bg-superficie" :disabled="Boolean(quantosAlterados)" @click="abrirLancamento()">
						Lançar ausência nos dias
					</button>
					<button type="button" class="botao bg-superficie" @click="selecionados.clear()">Limpar seleção</button>
					<span class="text-xs text-texto-suave">Shift + clique seleciona um intervalo.</span>
				</div>

				<div class="mt-3">
					<!-- celular (02/12/2026): lista dia a dia só para consultar; a edição fica na tabela, no computador -->
					<ul class="space-y-2 md:hidden" aria-label="Dias do cartão ponto">
						<li v-for="d in cartao.data.dias" :key="`m-${d.data}`" class="rounded-md border border-borda p-2 text-sm" :class="classeDaLinha(d)">
							<div class="flex items-center gap-2">
								<span class="font-mono font-medium">{{ d.data.slice(8, 10) }}/{{ d.data.slice(5, 7) }}</span>
								<span class="text-xs text-texto-suave">{{ d.dia_semana }}</span>
								<BadgeStatus v-if="d.totais" class="ml-auto" :valor="d.totais.status" />
							</div>
							<p class="mt-1 font-mono text-xs">
								{{ celulas(d).filter(Boolean).join(" · ") || (d.feriado ? "Feriado" : d.previsto.length ? "sem batida" : d.situacao) }}
							</p>
							<p v-if="d.totais" class="mt-1 flex flex-wrap gap-x-3 text-xs text-texto-suave">
								<span>Normais <Minutos :minutos="d.totais.normais" /></span>
								<span v-if="d.totais.hora_extra">Extra <Minutos :minutos="d.totais.hora_extra" /></span>
								<span v-if="d.totais.falta" class="text-perigo-texto">Falta <Minutos :minutos="d.totais.falta" /></span>
								<span v-if="d.totais.atraso">Atraso <Minutos :minutos="d.totais.atraso" /></span>
							</p>
							<p v-if="abonoDoDia(d)" class="mt-1 text-xs">{{ abonoDoDia(d).texto }}</p>
							<p v-if="d.correcao" class="mt-1 text-xs" :class="TOM_CORRECAO[d.correcao.situacao] || 'text-texto-suave'">{{ textoDaCorrecao(d.correcao) }}</p>
							<button
								v-if="d.inconsistencias.length"
								type="button"
								class="mt-2 min-h-[40px] w-full rounded-md bg-perigo-suave px-2 text-xs font-medium text-perigo-texto"
								data-balao
								@click="abrirDia(d.data, $event)"
							>
								{{ d.inconsistencias.length }} pendência(s): ver como resolver
							</button>
						</li>
					</ul>
					<div class="hidden min-w-0 flex-1 overflow-x-auto rounded-md border border-borda md:block">
						<table class="w-full border-collapse text-sm" aria-describedby="ajuda-grade">
							<caption class="sr-only">Cartão ponto do período, um dia por linha</caption>
							<thead class="sticky top-0 z-10 bg-superficie-suave text-left text-xs text-texto-suave">
								<tr>
									<th scope="col" class="sticky left-0 z-20 bg-superficie-suave px-2 py-2 font-medium">Dia</th>
									<th scope="col" class="px-2 py-2 font-medium">Previsto</th>
									<th v-for="(rotulo, n) in rotulosColunas" :key="n" scope="col" class="px-1 py-2 text-center font-medium">
										{{ rotulo }}
									</th>
									<th scope="col" class="px-2 py-2 font-medium">Abono</th>
									<th scope="col" class="px-2 py-2 text-right font-medium">Normais</th>
									<th scope="col" class="px-2 py-2 text-right font-medium">Extra</th>
									<th scope="col" class="px-2 py-2 text-right font-medium">Falta</th>
									<th scope="col" class="px-2 py-2 text-right font-medium">Atraso</th>
									<th scope="col" class="px-2 py-2 font-medium">Situação</th>
								</tr>
							</thead>
							<tbody>
								<tr
									v-for="(d, linha) in cartao.data.dias"
									:key="d.data"
									:data-dia="d.data"
									class="border-t border-borda"
									:class="classeDaLinha(d)"
								>
									<th scope="row" class="sticky left-0 z-[5] whitespace-nowrap bg-inherit px-2 py-1 text-left font-normal">
										<input
											v-if="podeEditar"
											type="checkbox"
											class="mr-1 align-middle"
											:checked="selecionados.has(d.data)"
											:disabled="!d.editavel"
											:aria-label="`Selecionar ${dataBR(d.data)} para corrigir em lote`"
											@click="selecionarDia(linha, $event)"
										/>
										<button
											type="button"
											class="font-mono text-primario-texto underline-offset-2 hover:underline"
											:aria-label="`Abrir o dia ${dataBR(d.data)}`"
											@click="abrirDia(d.data, $event)"
										>
											{{ d.data.slice(8, 10) }}/{{ d.data.slice(5, 7) }}
										</button>
										<span class="ml-1 text-xs text-texto-suave">{{ d.dia_semana }}</span>
										<span
											v-if="d.whatsapp && MARCA_WHATSAPP[d.whatsapp.situacao]"
											class="block text-[10px] text-texto-suave"
											data-testid="marca-whatsapp"
										>
											✓ {{ MARCA_WHATSAPP[d.whatsapp.situacao] }}
										</span>
										<button
											v-if="d.inconsistencias.length"
											type="button"
											class="ml-1 rounded-full bg-perigo-suave px-1.5 text-xs font-medium text-perigo-texto"
											:aria-label="`${d.inconsistencias.length} inconsistência(s) em ${dataBR(d.data)}: ver como resolver`"
											data-balao
											@click="abrirDia(d.data, $event)"
										>
											! {{ d.inconsistencias.length }}
										</button>
									</th>
									<td class="whitespace-nowrap px-2 py-1 text-xs text-texto-suave">
										<!-- feriado: a apuração não prevê jornada (o trabalhado é hora extra de feriado) -->
										<span v-if="d.feriado" class="font-medium text-alerta-texto" title="Feriado: as horas trabalhadas são pagas como hora extra de feriado">Feriado</span>
										<template v-else-if="d.previsto.length">{{ d.previsto.map((p) => `${p.entrada}-${p.saida}`).join(" ") }}</template>
										<template v-else>{{ d.situacao }}</template>
									</td>
									<td v-for="(_, coluna) in rotulosColunas" :key="coluna" class="px-0.5 py-1">
										<input
											:ref="(el) => guardarCelula(linha, coluna, el)"
											:value="celulas(d)[coluna]"
											type="text"
											inputmode="numeric"
											maxlength="5"
											class="celula"
											:class="classeDaCelula(d, coluna)"
											:disabled="!podeEditar || !d.editavel"
											:aria-label="`${rotulosColunas[coluna]} de ${dataBR(d.data)}`"
											:aria-invalid="!horaValida(celulas(d)[coluna])"
											:title="tituloDaCelula(d, coluna)"
											@change="(e) => mudarCelula(d, coluna, e.target.value)"
											@keydown.enter.prevent="mover(linha + 1, coluna)"
											@keydown.down.prevent="mover(linha + 1, coluna)"
											@keydown.up.prevent="mover(linha - 1, coluna)"
											@keydown.esc.prevent="desfazerCelula(d, coluna, $event)"
										/>
									</td>
									<td class="whitespace-nowrap px-2 py-1 text-xs">
										<template v-if="abonoDoDia(d)">
											<a
												v-if="abonoDoDia(d).doctype && cartao.data.rh"
												:href="documentoDesk(abonoDoDia(d).doctype, abonoDoDia(d).referencia)"
												class="underline"
												:title="`Abrir ${abonoDoDia(d).referencia} no Desk (cancelar ou completar)`"
											>{{ abonoDoDia(d).texto }}</a>
											<span v-else :class="abonoDoDia(d).falta ? 'text-perigo-texto' : abonoDoDia(d).pendente ? 'text-alerta-texto' : ''" :data-falta="abonoDoDia(d).falta ? d.data : undefined">{{ abonoDoDia(d).texto }}</span>
										</template>
										<template v-else-if="d.justificativas_secullum.length">
											<span title="Lançado no Secullum">{{ d.justificativas_secullum.join(", ") }}</span>
										</template>
										<button
											v-if="podeEditar && d.editavel && podeAbonar(d)"
											type="button"
											class="ml-1 text-primario-texto underline"
											@click="alternarAbono(d)"
										>
											{{ textoBotaoAbono(d) }}
										</button>
										<select
											v-if="edicoes[d.data]?.abonar === true && cartao.data.justificativas.length"
											v-model="edicoes[d.data].justificativa"
											class="campo mt-1 block w-40 py-0.5 text-xs"
											:aria-label="`Justificativa do Secullum para o abono de ${dataBR(d.data)}`"
										>
											<option value="">Justificativa (opcional)</option>
											<option v-for="j in cartao.data.justificativas" :key="j.name" :value="j.name">
												{{ j.nome_abreviado }} — {{ j.nome_completo }}
											</option>
										</select>
									</td>
									<!-- dia alterado e não salvo: prévia calculada no servidor (sem gravar), em itálico -->
									<template v-if="edicoes[d.data] && previas[d.data]?.apurado">
										<td v-for="campo in ['normais', 'hora_extra', 'falta', 'atraso']" :key="campo" class="px-2 py-1 text-right italic text-primario-texto" :title="'Prévia: vale depois de salvar'" :data-previa="campo">
											<Minutos v-if="campo === 'normais' || previas[d.data][campo]" :minutos="previas[d.data][campo]" />
										</td>
									</template>
									<template v-else>
										<td class="px-2 py-1 text-right"><Minutos v-if="d.totais" :minutos="d.totais.normais" /></td>
										<td class="px-2 py-1 text-right"><Minutos v-if="d.totais?.hora_extra" :minutos="d.totais.hora_extra" /></td>
										<td class="px-2 py-1 text-right"><Minutos v-if="d.totais?.falta" :minutos="d.totais.falta" /></td>
										<td class="px-2 py-1 text-right"><Minutos v-if="d.totais?.atraso" :minutos="d.totais.atraso" /></td>
									</template>
									<td class="whitespace-nowrap px-2 py-1">
										<span v-if="edicoes[d.data]" class="text-xs font-medium text-primario-texto">
											Alterado<template v-if="previas[d.data]?.apurado"> · prévia{{ previas[d.data].inconsistencias.length ? ` · ${previas[d.data].inconsistencias.length} pendência(s)` : " · sem pendência" }}</template>
										</span>
										<BadgeStatus v-else-if="d.totais" :valor="d.totais.status" />
										<span v-if="d.pendentes" class="ml-1 text-xs text-alerta-texto">{{ d.pendentes }} aguardando RH</span>
										<span v-if="d.correcao" class="block text-xs" :class="TOM_CORRECAO[d.correcao.situacao] || 'text-texto-suave'" :data-correcao="d.data" :title="textoDaCorrecao(d.correcao)">
											{{ textoDaCorrecao(d.correcao) }}
										</span>
										<span v-if="erros[d.data]" class="block text-xs text-perigo-texto" role="alert">{{ erros[d.data] }}</span>
									</td>
								</tr>
							</tbody>
						</table>
					</div>

					<!-- TI-01: balão junto do dia (não empurra a grade); as ações vêm do servidor (engine/sugestoes.py) -->
					<PopoverInconsistencia
						:aberto="Boolean(diaAberto)"
						:ancora="ancora"
						:titulo="diaAberto ? `${dataBR(diaAberto.data)} (${diaAberto.dia_semana}) — ${diaAberto.situacao}` : ''"
						:subtitulo="diaAberto?.previsto.length ? `Previsto: ${diaAberto.previsto.map((p) => `${p.entrada} às ${p.saida}`).join(' e ')}` : ''"
						:itens="itensDoDia"
						vazio="Nenhuma inconsistência aberta neste dia."
						@fechar="fecharDia"
						@acao="aplicarSugestao"
					>
						<template #antes>
							<p v-if="diaAberto?.motivo_nao_apurado" class="mt-2 text-sm text-alerta-texto">{{ diaAberto.motivo_nao_apurado }}</p>
							<p v-if="diaAberto?.periodo_fechado" class="mt-2 rounded-md border border-alerta bg-alerta-suave p-2 text-sm text-alerta-texto">
								Período fechado: este dia não muda.
							</p>
						</template>
						<section v-if="diaAberto?.riscadas.length" class="mt-3 text-sm" aria-label="Batidas desconsideradas">
							<h3 class="text-xs font-semibold text-texto-suave">Desconsideradas</h3>
							<ul class="mt-1 space-y-1">
								<li v-for="r in diaAberto.riscadas" :key="r.referencia">
									<s class="font-mono">{{ r.hora }}</s>
									<span class="text-xs text-texto-suave">
										— {{ r.por === "Secullum" ? "no Secullum" : `por ${r.por}` }}{{ r.motivo ? `: ${r.motivo}` : "" }}
									</span>
								</li>
							</ul>
						</section>
						<p
							v-if="cartao.data?.rh && diaAberto && cartao.data.alteracoes.some((a) => a.data === diaAberto.data)"
							class="mt-3"
						>
							<button type="button" class="botao text-sm" data-testid="enviar-secullum-dia" :disabled="enviandoSecullum" @click="enviarAoSecullum([diaAberto.data])">
								Enviar este dia ao Secullum
							</button>
						</p>
						<section v-if="diaAberto?.envio_secullum" class="mt-3 text-sm" aria-label="Envio ao Secullum">
							<h3 class="text-xs font-semibold text-texto-suave">Envio ao Secullum</h3>
							<p class="mt-1 flex flex-wrap items-center gap-2">
								<BadgeStatus :valor="diaAberto.envio_secullum.situacao" />
								<span class="text-xs text-texto-suave">{{ diaAberto.envio_secullum.resposta }}</span>
							</p>
						</section>
					</PopoverInconsistencia>
					<DialogoTexto
						v-if="dialogo"
						:aberto="true"
						v-bind="dialogo"
						@fechar="dialogo = null"
						@concluido="concluirDialogo"
					/>
				</div>

				<details class="mt-4 rounded-md border border-borda p-3" :open="Boolean(diaFoco)">
					<summary class="cursor-pointer text-sm font-semibold">
						Alterações do período ({{ cartao.data.alteracoes.length }})
					</summary>
					<p v-if="!cartao.data.alteracoes.length" class="mt-2 text-sm text-texto-suave">Nenhuma correção no período.</p>
					<div v-else class="mt-2 overflow-x-auto">
						<table class="w-full text-sm">
							<caption class="sr-only">Correções do período: quem, quando e por quê</caption>
							<thead class="text-left text-xs text-texto-suave">
								<tr>
									<th scope="col" class="py-1 font-medium">Dia</th>
									<th scope="col" class="py-1 font-medium">Correção</th>
									<th scope="col" class="py-1 font-medium">Motivo</th>
									<th scope="col" class="py-1 font-medium">Por</th>
									<th scope="col" class="py-1 font-medium">Situação</th>
									<th scope="col" class="py-1 font-medium">Secullum</th>
								</tr>
							</thead>
							<tbody class="divide-y divide-borda">
								<tr
									v-for="a in alteracoesVisiveis"
									:key="a.name"
									:class="a.data === diaFoco ? 'bg-primario-suave' : ''"
								>
									<td class="py-1 pr-2 font-mono">{{ a.data.slice(8, 10) }}/{{ a.data.slice(5, 7) }}</td>
									<td class="py-1 pr-2">
										{{ a.tipo }}<span v-if="a.hora" class="font-mono"> {{ a.hora }}</span>
										<a :href="documentoDesk('Tratamento de Ponto', a.name)" class="ml-1 text-xs text-primario-texto underline">
											{{ a.name }}
										</a>
									</td>
									<td class="py-1 pr-2">{{ a.motivo }}</td>
									<td class="py-1 pr-2 text-xs">
										{{ a.por }}<span class="block text-texto-suave">{{ a.em.replace("T", " ") }}</span>
									</td>
									<td class="py-1 pr-2">
										<BadgeStatus :valor="a.situacao" />
										<span v-if="a.aprovado_por" class="block text-xs text-texto-suave">por {{ a.aprovado_por }}</span>
									</td>
									<td class="py-1"><BadgeStatus v-if="a.envio_secullum" :valor="a.envio_secullum" /></td>
								</tr>
							</tbody>
						</table>
					</div>
					<p v-if="cartao.data.rh && cartao.data.alteracoes.length" class="mt-3 flex flex-wrap items-center gap-2 text-sm">
						<button
							type="button"
							class="botao"
							data-testid="enviar-secullum-periodo"
							:disabled="enviandoSecullum"
							@click="enviarAoSecullum()"
						>
							{{ enviandoSecullum ? "Enviando…" : "Enviar ao Secullum o que ainda não foi" }}
						</button>
						<span class="text-xs text-texto-suave">
							Correções aprovadas do período que ainda não estão no cartão do Secullum (envio: {{ cartao.data.envio_secullum }}).
						</span>
					</p>
				</details>
			</template>
		</Bloco>

		<p role="status" aria-live="polite" class="min-h-5 text-sm text-conforme-texto">{{ aviso }}</p>

		<div
			v-if="quantosAlterados"
			class="fixed inset-x-0 bottom-0 z-40 border-t border-borda bg-superficie/95 px-4 py-3 shadow-lg backdrop-blur"
			role="region"
			aria-label="Alterações não salvas"
		>
			<div class="mx-auto flex max-w-7xl flex-wrap items-center gap-3">
				<p class="mr-auto text-sm">
					<span class="font-semibold">{{ quantosAlterados }} dia(s) alterado(s)</span>
					<span class="text-texto-suave"> — ainda não salvos.</span>
				</p>
				<button type="button" class="botao" @click="desfazerTudo">Desfazer tudo</button>
				<button type="button" class="rounded-md bg-primario-forte px-4 py-2 text-sm font-medium text-sobre-primario" @click="abrirSalvar">
					Salvar…
				</button>
			</div>
		</div>

		<DialogoSalvarCartao
			:aberto="salvando"
			:previa="previa"
			:motivos="cartao.data?.motivos || {}"
			:envio="cartao.data?.envio_secullum || 'Bloqueado'"
			:rh="Boolean(cartao.data?.rh)"
			:tem-abono="temAbonoNasEdicoes"
			:enviar="salvar"
			@fechar="salvando = false"
			@concluido="concluirSalvar"
		/>
		<DialogoLancamento
			v-if="cartao.data"
			:aberto="lancamentoAberto"
			:employee="employee"
			:nome="cartao.data.colaborador.employee_name"
			:opcoes="cartao.data.lancamentos || {}"
			:datas="[...selecionados]"
			:dia="diaFoco || cartao.data.periodo[0]"
			:rh="Boolean(cartao.data.rh)"
			:envio="cartao.data.envio_secullum || 'Bloqueado'"
			@fechar="lancamentoAberto = false"
			@concluido="concluirLancamento"
		/>
		<DialogoTermo
			v-if="termoAberto && cartao.data"
			:employee="employee"
			:nome="cartao.data.colaborador.employee_name"
			:inicio="cartao.data.periodo[0]"
			:fim="cartao.data.periodo[1]"
			:rh="Boolean(cartao.data.rh)"
			@fechar="termoAberto = false"
			@concluido="termoAberto = false; cartao.reload()"
		/>
	</div>
</template>

<script setup>
// Cartão ponto editável (docs/PRD-cartao-ponto.md, CP-01 a CP-04). Só tela: a leitura vem de painel.cartao e o Salvar
// manda as células para acoes.salvar_cartao, que decide os tratamentos (a batida original nunca muda, DC-1).
import { computed, nextTick, reactive, ref, watch } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router";
import { call, createResource } from "frappe-ui";
import BadgeStatus from "@/components/BadgeStatus.vue";
import Bloco from "@/components/Bloco.vue";
import DialogoLancamento from "@/components/DialogoLancamento.vue";
import DialogoSalvarCartao from "@/components/DialogoSalvarCartao.vue";
import DialogoTermo from "@/components/DialogoTermo.vue";
import HorarioColaborador from "@/components/HorarioColaborador.vue";
import Minutos from "@/components/Minutos.vue";
import DialogoTexto from "@/components/DialogoTexto.vue";
import PopoverInconsistencia from "@/components/PopoverInconsistencia.vue";
import { useAtalhos } from "@/composables/useAtalhos";
import { useFiltros } from "@/composables/useFiltros";
import { celulasOriginais, horaValida, inserirEmOrdem, montarAlteracoes, normalizarHora, ordenarCelulas, quantasColunas, batidasMudaram } from "@/utils/cartao";
import { documentoDesk } from "@/utils/desk";
import { mensagem } from "@/utils/erros";
import { nomeDoTipo } from "@/utils/inconsistencias";
import { dataBR, nomeDaCompetencia } from "@/utils/tempo";

const ACOES = "hrms_secullum_brasil.apuracao.acoes";
const MOTIVO_TERMO = "Intervalo não registrado — termo assinado";
const MOTIVO_SECULLUM = "Será tratada no Secullum";
// ações do balão (docs/PRD-tratamento-inconsistencias.md, TI-04): quem pode usar cada uma
const EDITAM_A_GRADE = new Set(["incluir", "desconsiderar", "abonar", "editar", "incluir_intervalo", "incluir_intervalos", "jornada_completa"]);
const SO_RH = new Set(["jornada_fragmentada", "reenviar", "ciente", "reenviar_whatsapp", "lancar_intervalo"]);
// imprimir o termo vale para RH e gestor (o gestor colhe a assinatura); manter, abono parcial, atestado e folga também
const TODOS = new Set(["termo", "manter", "abono_parcial", "atestado", "folga_compensatoria", "cobrar_whatsapp", "reenviar_termo"]);
const DIA_SEGUINTE = "hrms_secullum_brasil.apuracao.dia_seguinte";
// TI-08: situação da cobrança mostrada sob a data
const MARCA_WHATSAPP = {
	Enviada: "WhatsApp enviado",
	Entregue: "WhatsApp entregue",
	Lida: "WhatsApp lido",
	"Na fila": "WhatsApp na fila",
	"Aguardando envio manual": "WhatsApp aguardando o RH",
};
const LINKS = new Set(["desk", "secullum", "folga_compensatoria"]);
const TOTAIS = [
	{ campo: "previsto", rotulo: "Previsto", minutos: true },
	{ campo: "trabalhado", rotulo: "Trabalhado", minutos: true },
	{ campo: "normais", rotulo: "Normais", minutos: true },
	{ campo: "hora_extra", rotulo: "Hora extra", minutos: true },
	{ campo: "falta", rotulo: "Faltas", minutos: true },
	{ campo: "atraso", rotulo: "Atrasos", minutos: true },
	{ campo: "inconsistencias", rotulo: "Inconsistências" },
	{ campo: "pendentes", rotulo: "Aguardando RH" },
];

const route = useRoute();
const router = useRouter();
const { filtros, parametros } = useFiltros();

const employee = computed(() => route.params.employee || "");
const diaFoco = computed(() => route.query.dia || "");
const edicoes = reactive({});
const erros = reactive({});

// selo da correção do dia (os dados vêm do servidor: cartao_ponto.correcao_do_dia)
const TOM_CORRECAO = { Aprovado: "text-conforme-texto", "Aguardando aprovação": "text-alerta-texto", Recusado: "text-perigo-texto" };
const SECULLUM = { Enviado: "no Secullum: enviado", "Na fila": "no Secullum: na fila", Erro: "no Secullum: ERRO", Bloqueado: "no Secullum: bloqueado" };
function textoDaCorrecao(c) {
	const quem = c.origem === "colaborador" ? "pelo colaborador (WhatsApp)" : "pelo RH/gestor";
	const partes = [];
	if (c.situacao === "Aprovado") partes.push(`Corrigido ${quem} · aprovado${c.por ? ` por ${c.por}` : ""}${c.em ? ` em ${dataBR(c.em.slice(0, 10)).slice(0, 5)}` : ""}`);
	else if (c.situacao === "Aguardando aprovação") partes.push(`Corrigido ${quem} · aguardando aprovação`);
	else partes.push(`Correção recusada${c.motivo_recusa ? `: ${c.motivo_recusa}` : ""}`);
	if (c.secullum) partes.push(SECULLUM[c.secullum] || `no Secullum: ${c.secullum.toLowerCase()}`);
	return partes.join(" · ");
}

// prévia dos totais do dia alterado (pedido do RH, 04/11/2026): o servidor calcula com as batidas da grade sem gravar
// (painel.previa_do_dia); some quando o dia é salvo ou desfeito
const previas = reactive({});
const pedidosPrevia = {};
let relogioPrevia = null;
watch(
	edicoes,
	() => {
		clearTimeout(relogioPrevia);
		relogioPrevia = setTimeout(atualizarPrevias, 400);
	},
	{ deep: true }
);
async function atualizarPrevias() {
	for (const data of Object.keys(previas)) {
		if (!edicoes[data]) {
			delete previas[data];
			delete pedidosPrevia[data];
		}
	}
	for (const [data, e] of Object.entries(edicoes)) {
		if (!e.celulas.every((h) => horaValida(h))) continue;
		const chave = JSON.stringify([e.celulas, e.abonar]);
		if (pedidosPrevia[data] === chave) continue;
		pedidosPrevia[data] = chave;
		try {
			const r = await call("hrms_secullum_brasil.apuracao.painel.previa_do_dia", {
				employee: employee.value,
				data,
				celulas: JSON.stringify(e.celulas.filter(Boolean)),
				abonar: e.abonar === undefined ? undefined : e.abonar ? 1 : 0,
			});
			if (pedidosPrevia[data] === chave && edicoes[data]) previas[data] = r;
		} catch {
			delete pedidosPrevia[data];
		}
	}
}
const aviso = ref("");
const salvando = ref(false);
const previa = ref(null);
const celulasDom = new Map();
const selecionados = reactive(new Set());
const ancora = ref(null);
const dialogo = ref(null);
const termoAberto = ref(false); // docs/PRD-termo-ocorrencias.md (TO-05)
const lancamentoAberto = ref(false); // falta, atestado, férias/licença/afastamento (pedido do RH, 08/11/2026)
const justificativaDoLote = ref("");
let ultimaSelecionada = -1;

const lista = createResource({
	url: "hrms_secullum_brasil.apuracao.painel.colaboradores",
	makeParams: () => {
		const { company, branch, department } = parametros.value;
		return { company, branch, department };
	},
	auto: true,
});
const cartao = createResource({
	url: "hrms_secullum_brasil.apuracao.painel.cartao",
	makeParams: () => ({ employee: employee.value, competencia: filtros.value.competencia }),
	auto: Boolean(employee.value),
	onSuccess: () => focarDiaDaRota(),
});

watch([employee, () => filtros.value.competencia], () => {
	limparEdicoes();
	if (employee.value) cartao.reload();
});
watch(parametros, () => lista.reload());

const colunas = computed(() => (cartao.data ? quantasColunas(cartao.data.dias) : 6));
const rotulosColunas = computed(() =>
	Array.from({ length: colunas.value }, (_, n) => `${n % 2 ? "Saída" : "Entrada"} ${Math.floor(n / 2) + 1}`)
);
const totais = TOTAIS;
const resumoCorrecoes = computed(() => {
	const c = cartao.data?.totais?.correcoes;
	if (!c) return "";
	const partes = [];
	const feitos = c.colaborador + c.rh;
	if (feitos) partes.push(`${feitos} dia(s) corrigido(s) (${c.colaborador} pelo colaborador, ${c.rh} pelo RH/gestor)`);
	if (c.aguardando) partes.push(`${c.aguardando} aguardando aprovação`);
	if (c.recusados) partes.push(`${c.recusados} recusado(s)`);
	partes.push(c.erro_secullum ? `${c.erro_secullum} com erro no Secullum` : "nenhum erro no Secullum");
	return feitos || c.aguardando || c.recusados || c.erro_secullum ? partes.join(" · ") : "";
});
const podeEditar = computed(() => Boolean(cartao.data?.pode_editar));
const quantosAlterados = computed(() => Object.keys(edicoes).length);
const temAbonoNasEdicoes = computed(() => Object.values(edicoes).some((e) => e.abonar !== undefined));
const diaAberto = computed(() => cartao.data?.dias.find((d) => d.data === diaFoco.value) || null);
// com um dia aberto, as alterações dele primeiro
const alteracoesVisiveis = computed(() => {
	const todas = cartao.data?.alteracoes || [];
	if (!diaFoco.value) return todas;
	return [...todas.filter((a) => a.data === diaFoco.value), ...todas.filter((a) => a.data !== diaFoco.value)];
});

const vizinhos = computed(() => {
	const nomes = (lista.data || []).map((c) => c.name);
	const i = nomes.indexOf(employee.value);
	return { anterior: i > 0 ? nomes[i - 1] : null, proximo: i >= 0 && i < nomes.length - 1 ? nomes[i + 1] : null };
});

// ------------------------------------------------------------------ navegação

function irPara(nome) {
	if (!nome || nome === employee.value) return;
	if (quantosAlterados.value && !window.confirm("Há alterações não salvas. Sair sem salvar?")) return;
	limparEdicoes();
	const query = { ...route.query };
	delete query.dia;
	router.replace({ name: "Cartao", params: { employee: nome }, query });
}

function abrirDia(data, evento) {
	ancora.value = evento?.currentTarget || null;
	router.replace({ query: { ...route.query, dia: data } });
}

function fecharDia() {
	const query = { ...route.query };
	delete query.dia;
	router.replace({ query });
}

async function focarDiaDaRota() {
	if (!diaFoco.value) return;
	await nextTick();
	const linha = document.querySelector(`[data-dia="${diaFoco.value}"]`);
	linha?.scrollIntoView?.({ block: "center" });
	if (!ancora.value || !document.contains(ancora.value)) ancora.value = linha?.querySelector("[data-balao]") || linha?.querySelector("button");
}

onBeforeRouteLeave(() => {
	if (quantosAlterados.value) return window.confirm("Há alterações não salvas. Sair sem salvar?");
	return true;
});

// ------------------------------------------------------------------ células

function celulas(d) {
	return edicoes[d.data]?.celulas || celulasOriginais(d, colunas.value);
}

function edicaoDe(d) {
	if (!edicoes[d.data]) edicoes[d.data] = { celulas: celulasOriginais(d, colunas.value), abonar: undefined };
	return edicoes[d.data];
}

function limparSeIgual(d) {
	const e = edicoes[d.data];
	if (e && !batidasMudaram(d, e.celulas) && e.abonar === undefined) delete edicoes[d.data];
}

function mudarCelula(d, coluna, valor) {
	const e = edicaoDe(d);
	e.celulas[coluna] = normalizarHora(valor);
	// o horário digitado vai para o lugar certo: as outras batidas se movem para manter a ordem crescente
	e.celulas.splice(0, e.celulas.length, ...ordenarCelulas(e.celulas, d.hora_virada));
	delete erros[d.data];
	limparSeIgual(d);
}

// inclui horários na grade do dia sempre em ordem; devolve a coluna do primeiro incluído (ou -1 se não couber)
function incluirNaGrade(d, horas) {
	const e = edicaoDe(d);
	const novas = inserirEmOrdem(e.celulas, horas, d.hora_virada);
	if (!novas) return -1;
	e.celulas.splice(0, e.celulas.length, ...novas);
	return Math.max(0, novas.indexOf(horas[0]));
}

function desfazerCelula(d, coluna, evento) {
	if (!edicoes[d.data]) return;
	edicoes[d.data].celulas[coluna] = celulasOriginais(d, colunas.value)[coluna];
	evento.target.value = edicoes[d.data].celulas[coluna];
	limparSeIgual(d);
}

function guardarCelula(linha, coluna, el) {
	const chave = `${linha}:${coluna}`;
	if (el) celulasDom.set(chave, el);
	else celulasDom.delete(chave);
}

function mover(linha, coluna) {
	const alvo = celulasDom.get(`${linha}:${coluna}`);
	if (alvo) {
		alvo.focus();
		alvo.select?.();
	}
}

function original(d, coluna) {
	return celulasOriginais(d, colunas.value)[coluna];
}

function classeDaCelula(d, coluna) {
	const valor = celulas(d)[coluna];
	const batida = d.batidas[coluna];
	return {
		"celula-alterada": edicoes[d.data] && valor !== original(d, coluna),
		"celula-pendente": !edicoes[d.data] && batida?.pendente,
		"celula-incluida": !edicoes[d.data] && batida?.origem === "incluida" && !batida.pendente,
		"celula-invalida": !horaValida(valor),
	};
}

function tituloDaCelula(d, coluna) {
	const batida = d.batidas[coluna];
	if (!batida || edicoes[d.data]) return "";
	const partes = [batida.tipo_origem];
	if (batida.pendente) partes.push(batida.origem === "incluida" ? "inclusão aguardando o RH" : "desconsideração aguardando o RH");
	if (batida.motivo) partes.push(`motivo: ${batida.motivo}`);
	return partes.join(" · ");
}

function classeDaLinha(d) {
	if (diaFoco.value === d.data) return "bg-primario-suave";
	if (d.situacao === "Trabalho") return "bg-superficie";
	if (d.situacao === "Fora do contrato") return "bg-superficie-suave text-texto-suave";
	return "bg-superficie-suave";
}

// ------------------------------------------------------------------ abono

function abonoDoDia(d) {
	const e = edicoes[d.data];
	if (e?.abonar === true) return { texto: "Abonar (não salvo)", pendente: true };
	if (e?.abonar === false) return { texto: "Tirar o abono (não salvo)", pendente: true };
	if (d.falta_justificada) {
		const f = d.falta_justificada;
		return { texto: `Falta${f.justificativa ? ` (${f.justificativa})` : ""}${f.pendente ? " aguardando RH" : ""}`, pendente: f.pendente, falta: true };
	}
	if (!d.abono) return null;
	if (d.abono.doctype !== "Tratamento de Ponto") return { texto: d.abono.texto || "Afastamento", doctype: d.abono.doctype, referencia: d.abono.referencia };
	return { texto: d.abono.pendente ? "Abono aguardando RH" : "Abonado", pendente: d.abono.pendente };
}

function podeAbonar(d) {
	return !d.falta_justificada && (!d.abono || d.abono.doctype === "Tratamento de Ponto");
}

function textoBotaoAbono(d) {
	const e = edicoes[d.data];
	if (e?.abonar !== undefined) return "desfazer";
	return d.abono ? "tirar" : "abonar";
}

function alternarAbono(d, justificativa) {
	const e = edicaoDe(d);
	if (e.abonar !== undefined) e.abonar = undefined;
	else e.abonar = !d.abono;
	if (justificativa) e.justificativa = justificativa;
	limparSeIgual(d);
}

// ------------------------------------------------------------------ lançar ausência (apuracao/lancamentos.py)

function abrirLancamento() {
	if (quantosAlterados.value) return;
	lancamentoAberto.value = true;
}

function concluirLancamento(r) {
	lancamentoAberto.value = false;
	selecionados.clear();
	const feito = r.criados.length
		? `${r.tipo}: ${r.criados.length} lançamento(s) ${r.aprovado ? "gravado(s)" : "aguardando o RH"}.`
		: `${r.tipo}: nada lançado.`;
	aviso.value = [feito, ...(r.avisos || [])].join(" ");
	cartao.reload();
}

// ------------------------------------------------------------------ lote (CP-05)

function selecionarDia(linha, evento) {
	const dias = cartao.data.dias;
	const marcar = evento.target.checked;
	const faixa =
		evento.shiftKey && ultimaSelecionada >= 0
			? dias.slice(Math.min(ultimaSelecionada, linha), Math.max(ultimaSelecionada, linha) + 1)
			: [dias[linha]];
	for (const d of faixa) {
		if (!d.editavel) continue;
		if (marcar) selecionados.add(d.data);
		else selecionados.delete(d.data);
	}
	ultimaSelecionada = linha;
}

function abonarSelecionados() {
	let abonados = 0;
	for (const d of cartao.data.dias) {
		if (!selecionados.has(d.data) || d.abono || !d.editavel) continue;
		const e = edicaoDe(d);
		e.abonar = true;
		e.justificativa = justificativaDoLote.value || undefined;
		abonados += 1;
	}
	selecionados.clear();
	aviso.value = abonados ? `${abonados} dia(s) marcados para abonar: salve para confirmar.` : "Os dias escolhidos já têm abono.";
}

// ------------------------------------------------------------------ balão do dia (CP-04, TI-01 a TI-04)

// pedido do RH (04/11/2026): o que mexe nas batidas (incluir, desconsiderar, intervalo, jornada, abonos e atestado)
// aparece só para o RH e o Administrador; o gestor fica com termo, manter, folga e o WhatsApp
const SO_RH_NO_BALAO = new Set([...EDITAM_A_GRADE, "abono_parcial", "atestado"]);
const usavel = (s) =>
	SO_RH_NO_BALAO.has(s.acao)
		? Boolean(cartao.data?.rh)
		: LINKS.has(s.acao) || TODOS.has(s.acao) || (SO_RH.has(s.acao) && cartao.data?.rh);

function hrefDaAcao(s, i, d) {
	if (s.acao === "desk") return documentoDesk("Inconsistencia de Ponto", i.name);
	if (s.acao === "folga_compensatoria") {
		const [ano, mes] = d.data.split("-");
		return documentoDesk("Escala Mensal", `ESC-${employee.value}-${ano}-${mes}`);
	}
	return undefined;
}

const itensDoDia = computed(() => {
	const d = diaAberto.value;
	if (!d) return [];
	return d.inconsistencias.map((i) => ({
		chave: i.name,
		titulo: nomeDoTipo(i.tipo),
		severidade: i.severidade,
		status: i.status === "Aguardando termo" ? i.status : null,
		explicacao: i.explicacao,
		descricao: i.termo && i.status === "Aguardando termo" ? `No termo ${i.termo}, aguardando a assinatura. ${i.descricao || ""}` : i.descricao,
		acoes: i.sugestoes.filter(usavel).map((s) => ({
			...s,
			href: hrefDaAcao(s, i, d),
			desabilitada: s.acao === "secullum" || Boolean(s.bloqueada) || (!d.editavel && (EDITAM_A_GRADE.has(s.acao) || s.acao === "abono_parcial")),
			dica: s.acao === "secullum" ? "Corrija no Secullum: vem na próxima coleta." : s.bloqueada ? s.motivo || "" : "",
		})),
	}));
});

function abrirDialogo(config) {
	dialogo.value = config;
}

function concluirDialogo(mensagemFinal) {
	dialogo.value = null;
	if (typeof mensagemFinal === "string") aviso.value = mensagemFinal;
	cartao.reload();
}

// correções já salvas que ainda não foram ao Secullum (salvas com a trava em Bloqueado ou sem marcar "enviar")
const enviandoSecullum = ref(false);

async function enviarAoSecullum(datas = null) {
	enviandoSecullum.value = true;
	try {
		const r = await call(`${ACOES}.enviar_cartao_secullum`, {
			employee: employee.value,
			competencia: filtros.value.competencia,
			datas: datas ? JSON.stringify(datas) : null,
		});
		const partes = [];
		if (r.enviados.length) partes.push(`${r.enviados.length} dia(s) na fila de envio ao Secullum`);
		if (r.ja_enviados.length) partes.push(`${r.ja_enviados.length} já estava(m) no Secullum`);
		if (r.sem_justificativa.length)
			partes.push(`${r.sem_justificativa.length} abono(s) sem justificativa do Secullum (escolha a justificativa e salve de novo): ${r.sem_justificativa.map(dataBR).join(", ")}`);
		if (r.fora_do_teste.length) partes.push(`${r.fora_do_teste.length} dia(s) fora do teste (trava em Teste: abra um Caso de Teste para o dia)`);
		if (r.fechados.length) partes.push(`${r.fechados.length} dia(s) de período fechado não enviado(s)`);
		aviso.value = partes.length ? `${partes.join(". ")}.` : "Nada a enviar.";
		cartao.reload();
	} catch (e) {
		aviso.value = mensagem(e);
	} finally {
		enviandoSecullum.value = false;
	}
}

async function aplicarSugestao(s, item) {
	const d = diaAberto.value;
	if (!d) return;
	const inconsistencia = d.inconsistencias.find((i) => i.name === item.chave) || item;
	const linha = cartao.data.dias.indexOf(d);
	if (s.acao === "manter" && s.referencia === "secullum") {
		// pedido do RH (03/11/2026): será tratada no Secullum (sistema oficial): mantém direto, com esse motivo
		try {
			await call(`${ACOES}.manter`, { inconsistencias: [inconsistencia.name], motivo: MOTIVO_SECULLUM });
			fecharDia();
			concluirDialogo("Mantida: será tratada no Secullum.");
		} catch (e) {
			aviso.value = mensagem(e);
		}
		return;
	}
	if (s.acao === "manter") {
		// TI-03: nada a corrigir no ponto; não cria verba (o que a apuração calcula fica valendo)
		const alta = inconsistencia.severidade === "Alta";
		return abrirDialogo({
			titulo: "Manter com ressalva",
			descricao: `${s.rotulo}. A inconsistência sai da fila e o dia fica "OK (ressalva)".`,
			rotuloTexto: "Motivo",
			obrigatorio: alta,
			dica: alta ? "Severidade Alta: o motivo é obrigatório." : "",
			rotuloConfirmar: "Manter",
			enviar: async ({ texto }) => {
				await call(`${ACOES}.manter`, { inconsistencias: [inconsistencia.name], motivo: texto });
				return "Mantida com ressalva.";
			},
		});
	}
	if (s.acao === "abono_parcial") {
		// TI-06: abona só os minutos (a batida não muda)
		const atraso = d.totais?.atraso || null;
		return abrirDialogo({
			titulo: "Abonar só os minutos do atraso",
			descricao: atraso ? `O dia tem ${atraso} min de atraso/saída antecipada.` : "",
			comMinutos: true,
			rotuloMinutos: "Minutos abonados",
			minutosIniciais: atraso,
			maxMinutos: atraso,
			rotuloConfirmar: "Abonar",
			enviar: async ({ texto, minutos }) => {
				const r = await call(`${ACOES}.abono_parcial`, { inconsistencia: inconsistencia.name, minutos, motivo: texto });
				return r?.aprovado ? `${minutos} min abonados.` : `${minutos} min abonados: aguardando o RH.`;
			},
		});
	}
	if (s.acao === "cobrar_whatsapp") {
		// a mesma mensagem do dia seguinte, com o link de resposta (docs/PRD-whatsapp-dia-seguinte.md); o servidor diz
		// se pode (dia ainda não avisado, ou avisado e sem resposta além do prazo) e monta o texto
		let pronto;
		try {
			pronto = await call(`${DIA_SEGUINTE}.previa_cobranca`, { inconsistencia: inconsistencia.name });
		} catch (e) {
			return (aviso.value = mensagem(e));
		}
		if (!pronto.pode) return (aviso.value = pronto.motivo);
		return abrirDialogo({
			titulo: "WhatsApp do dia seguinte",
			descricao: !pronto.tem_celular
				? "Sem celular no cadastro: corrija o cadastro para enviar."
				: `Confira o texto antes de enviar${pronto.pendencias > 1 ? ` (${pronto.pendencias} pendências do dia numa mensagem só)` : ""}. {link} vira o link pessoal de resposta: o colaborador corrige ou explica, confirma com CPF e código, e você aprova.`,
			rotuloTexto: "Mensagem",
			textoInicial: pronto.texto,
			linhas: 7,
			rotuloConfirmar: "Enviar mensagem",
			enviar: async ({ texto }) => {
				const r = await call(`${DIA_SEGUINTE}.cobrar`, { inconsistencia: inconsistencia.name, texto });
				cartao.reload();
				return `WhatsApp: ${String(r.situacao).toLowerCase()}.`;
			},
		});
	}
	if (s.acao === "atestado") {
		return abrirDialogo({
			titulo: "Lançar atestado",
			descricao: "Abono por atestado. Atestado com CID e controle do INSS: use o Atestado Médico no Desk (RH Saúde).",
			rotuloConfirmar: "Lançar",
			enviar: async ({ texto }) => {
				const r = await call(`${ACOES}.lancar_atestado`, { inconsistencias: [inconsistencia.name], motivo: texto });
				return [].concat(r || []).some((x) => x.aprovado === false) ? "Atestado lançado: aguardando o RH." : "Atestado lançado.";
			},
		});
	}
	if (s.acao === "incluir") {
		const e = edicaoDe(d);
		const livre = e.celulas.findIndex((c) => !c);
		if (livre < 0) return (aviso.value = "Não há coluna livre no dia.");
		// a batida entra na ordem do dia: as outras se movem (ex.: 05:00 vira a Entrada 1)
		const coluna = s.hora ? incluirNaGrade(d, [s.hora]) : livre;
		await nextTick();
		mover(linha, coluna);
		aviso.value = s.hora ? `${s.hora} incluída na ordem do dia: confira e salve.` : "Digite o horário na coluna livre.";
	} else if (s.acao === "desconsiderar") {
		const e = edicaoDe(d);
		const n = e.celulas.findIndex((c) => c === s.hora);
		if (n >= 0) e.celulas[n] = "";
		limparSeIgual(d);
		aviso.value = `${s.hora} retirada da grade: confira e salve.`;
	} else if (s.acao === "abonar") {
		if (!d.abono) alternarAbono(d);
		aviso.value = "Dia marcado para abonar: salve para confirmar.";
	} else if (s.acao === "editar") {
		await nextTick();
		mover(linha, 0);
	} else if (s.acao === "jornada_fragmentada") {
		if (!window.confirm("Permitir intervalo maior que 2 h para todo o cargo (jornada fragmentada)? Só use se a CCT ou acordo escrito permitir.")) return;
		const r = await executar(`${ACOES}.permitir_jornada_fragmentada`, { inconsistencia: inconsistencia.name });
		if (r) aviso.value = `Cargo ${r.cargo}: jornada fragmentada ligada; ${r.dias} dia(s) reapurado(s).`;
	} else if (s.acao === "lancar_intervalo") {
		// instrutor horista que passou de 4h15 sem marcar (RH, 09/11/2026): 15 min no meio da jornada, não pagos
		if (!window.confirm("Lançar o intervalo de 15 min no meio da jornada? Ele desconta das horas do dia e não é pago; o termo do mês registra o dia.")) return;
		const r = await executar(`${ACOES}.lancar_intervalo`, { inconsistencia: inconsistencia.name });
		if (r) aviso.value = `Intervalo ${r.intervalo.join(" às ")} lançado (não remunerado).`;
	} else if (s.acao === "reenviar") {
		const r = await executar("hrms_secullum_brasil.ingestion.envio_cartao.reenviar", { inconsistencia: inconsistencia.name });
		if (r) aviso.value = r === "Enviado" ? "Correção enviada ao Secullum." : `Envio: ${r}.`;
	} else if (s.acao === "jornada_completa") {
		// docs/PRD-tratamento-inconsistencias.md (DT-9): horários previstos calculados no servidor; confirmar e salvar
		const coluna = incluirNaGrade(d, s.horas);
		if (coluna < 0) return (aviso.value = "Não há colunas livres para a jornada prevista.");
		await nextTick();
		mover(linha, coluna);
		aviso.value = `Jornada prevista (${s.horas.join(", ")}) incluída na grade: confira, informe o motivo e salve.`;
	} else if (s.acao === "incluir_intervalo") {
		// MH-06: o intervalo vem do termo assinado; o servidor sugere o meio do expediente (DT-10). Entra na ordem:
		// a saída original passa para a Saída 2 e a pausa fica no meio (Saída 1 / Entrada 2)
		const coluna = incluirNaGrade(d, s.horas || []);
		if (coluna < 0) return (aviso.value = "Não há duas colunas livres no dia.");
		await nextTick();
		mover(linha, coluna);
		aviso.value = s.horas?.length
			? `Intervalo ${s.horas.join(" às ")} incluído no meio do expediente: confira com o termo e salve com o motivo "${MOTIVO_TERMO}" e o termo anexado. A pausa do termo é paga: as horas do dia não mudam.`
			: `Digite o início e o fim do intervalo do termo e salve com o motivo "${MOTIVO_TERMO}" e o termo anexado.`;
	} else if (s.acao === "incluir_intervalos") {
		// alerta do horista: o servidor propõe o intervalo de cada dia (meio do expediente, dia sem pausa); a saída
		// original vai para a Saída 2 e a pausa entra no meio. Só os dias deste cartão; nada é salvo sem o RH
		let r;
		try {
			r = await call("hrms_secullum_brasil.apuracao.monitoramento_horistas.intervalos_do_alerta", { inconsistencia: inconsistencia.name });
		} catch (e) {
			return (aviso.value = mensagem(e));
		}
		const incluidos = [];
		for (const item of r) {
			const dia = cartao.data.dias.find((x) => x.data === item.data);
			if (!dia) continue;
			const e = edicaoDe(dia);
			if (e.celulas.includes(item.horas[0])) continue; // já incluído
			const novas = inserirEmOrdem(e.celulas, item.horas, dia.hora_virada);
			if (!novas) continue;
			e.celulas.splice(0, e.celulas.length, ...novas);
			incluidos.push(`${dataBR(item.data).slice(0, 5)} ${item.horas.join("–")}`);
		}
		aviso.value = incluidos.length
			? `Intervalos incluídos (${incluidos.join("; ")}): confira com o termo assinado e salve com o motivo "${MOTIVO_TERMO}" e o termo anexado. A pausa do termo é paga: as horas de cada dia não mudam.`
			: "Nenhum dia deste período tem intervalo a incluir (dias com pausa registrada ficam de fora).";
	} else if (s.acao === "termo") {
		const alerta = inconsistencia.referencia_doctype === "Alerta Horista" ? inconsistencia.referencia_name : null;
		if (!alerta) return (aviso.value = "O termo sai do alerta do mês (inconsistência Horista além de 4 h sem intervalo).");
		window.open(
			`/printview?doctype=${encodeURIComponent("Alerta Horista")}&name=${encodeURIComponent(alerta)}&format=${encodeURIComponent("Termo de Ajuste de Intervalo")}&trigger_print=1`
		);
	} else if (s.acao === "ciente") {
		if (!window.confirm("Sem termo assinado: o intervalo que faltou é pago como indenização. Confirmar?")) return;
		const r = await executar("hrms_secullum_brasil.apuracao.monitoramento_horistas.ciente", { inconsistencia: inconsistencia.name });
		if (r) aviso.value = "Ciente registrado: a indenização do intervalo será paga.";
	} else if (s.acao === "reenviar_termo") {
		// o dia já está num termo aberto: reenvia o link dele no lugar de uma cobrança nova (W-7)
		const r = await executar("hrms_secullum_brasil.apuracao.termo_ocorrencias.reenviar_link", { termo: s.referencia });
		if (r) aviso.value = `Link do termo ${s.referencia}: ${String(r).toLowerCase()}.`;
	} else if (s.acao === "reenviar_whatsapp") {
		const r = await executar("hrms_secullum_brasil.apuracao.whatsapp.reenviar", { inconsistencia: inconsistencia.name });
		if (r) aviso.value = `WhatsApp: ${r}.`;
	}
}

async function executar(metodo, argumentos) {
	try {
		const r = await call(metodo, argumentos);
		cartao.reload();
		return r;
	} catch (e) {
		aviso.value = mensagem(e);
		return null;
	}
}

// ------------------------------------------------------------------ salvar

function limparEdicoes() {
	selecionados.clear();
	for (const chave of Object.keys(edicoes)) delete edicoes[chave];
	for (const chave of Object.keys(erros)) delete erros[chave];
}

function desfazerTudo() {
	limparEdicoes();
	aviso.value = "Alterações desfeitas.";
}

function pedido() {
	return {
		employee: employee.value,
		alteracoes: JSON.stringify(montarAlteracoes(cartao.data.dias, edicoes)),
		competencia: filtros.value.competencia,
	};
}

async function abrirSalvar() {
	previa.value = null;
	salvando.value = true;
	try {
		previa.value = await call(`${ACOES}.salvar_cartao`, { ...pedido(), simular: 1 });
	} catch (e) {
		salvando.value = false;
		aviso.value = mensagem(e);
	}
}

function salvar({ motivo, enviarSecullum, anexo, confirmarRelogio }) {
	return call(`${ACOES}.salvar_cartao`, {
		...pedido(),
		motivo,
		enviar_secullum: enviarSecullum ? 1 : 0,
		anexo,
		confirmar_relogio: confirmarRelogio ? 1 : 0,
	});
}

function concluirSalvar(resposta) {
	salvando.value = false;
	const comErro = Object.entries(resposta.dias).filter(([, d]) => d.erros?.length);
	for (const [data, dia] of Object.entries(resposta.dias)) {
		if (dia.erros?.length) erros[data] = dia.erros.join(" ");
		else delete edicoes[data];
	}
	cartao.setData(resposta.cartao);
	const semEnvio = resposta.sem_envio?.length
		? ` Não foi ao Secullum (${resposta.sem_envio.join(", ")}): a trava do envio do cartão está em Teste e não há caso de teste aberto para este colaborador e dia.`
		: "";
	const comEnvio = resposta.enviar_secullum && !resposta.sem_envio?.length ? ", com envio ao Secullum" : "";
	aviso.value = comErro.length
		? `${resposta.resumo}. ${comErro.length} dia(s) com erro continuam marcados.${semEnvio}`
		: `${resposta.resumo}: salvo${resposta.cartao.rh ? " e aprovado" : "; aguardando o RH"}${comEnvio}.${semEnvio}`;
}

useAtalhos({
	"[": () => irPara(vizinhos.value.anterior),
	"]": () => irPara(vizinhos.value.proximo),
	Escape: () => diaAberto.value && fecharDia(),
});
</script>

<style scoped>
.campo {
	@apply rounded-md border border-borda bg-superficie px-2 py-1.5 text-sm text-texto;
}
.botao {
	@apply rounded-md border border-borda px-3 py-1.5 text-sm disabled:opacity-50;
}
.celula {
	@apply w-[4.25rem] rounded border border-transparent bg-transparent px-1 py-1 text-center font-mono text-sm tabular-nums text-texto;
}
.celula:hover:not(:disabled) {
	@apply border-borda;
}
.celula:focus {
	@apply border-primario bg-superficie outline-none ring-2 ring-primario;
}
.celula:disabled {
	@apply text-texto-suave;
}
.celula-alterada {
	@apply border-primario bg-primario-suave font-semibold;
}
.celula-pendente {
	@apply border-dashed border-alerta italic text-alerta-texto;
}
.celula-incluida {
	@apply text-primario-texto underline decoration-dotted;
}
.celula-invalida {
	@apply border-perigo bg-perigo-suave;
}
</style>
