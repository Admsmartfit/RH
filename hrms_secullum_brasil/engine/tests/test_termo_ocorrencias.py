"""docs/PRD-termo-ocorrencias.md (TO-04): regularização proposta, resumo, prazos em dias úteis e reincidência."""

from datetime import date

from hrms_secullum_brasil.engine import termo_ocorrencias as to
from hrms_secullum_brasil.engine.cartao_edicao import ORIGINAL, Batida
from hrms_secullum_brasil.engine.sugestoes import COBRAVEIS, TIPOS, ContextoDia

PREVISTO = ((480, 720), (780, 1020))  # 08:00-12:00 13:00-17:00
FINADOS = {date(2026, 11, 2)}


def ctx(*minutos, previsto=PREVISTO, **kw):
	return ContextoDia(tuple(Batida(m, ORIGINAL, f"raw-{m}") for m in minutos), previsto, **kw)


# textos do termo (RH, 09/11/2026): fato neutro, sem lei, sem efeito na folha; "Horário correto" hachurado nas
# linhas que são só registro (batida faltando, intervalo, falta e aula deixam o campo aberto)


def test_intervalo_deixa_o_horario_aberto_para_escrever_o_intervalo():
	# RH, 09/11/2026: quem não respondeu pelo link escreve no termo o horário do intervalo
	sem = to.propor_dia(["intrajornada"], ctx(480, 1020, previsto=()))
	assert sem == to.Proposta(
		"Jornada de 9 h sem o registro do intervalo mínimo de 1 h.",
		sem_horario=False,
	)
	curto = to.propor_dia(["intrajornada"], ctx(480, 720, 750, 1020))
	assert curto.texto == "Intervalo registrado de 30 min, menor que o mínimo de 1 h."
	assert curto.horarios is None and not curto.sem_horario
	horista = to.propor_dia(["intrajornada"], ctx(558, 814, previsto=(), horista=True))
	assert horista.texto.startswith("Jornada de 4h16 sem o registro do intervalo mínimo de 15 min.")
	assert horista.intervalo is None  # o termo não inclui mais o intervalo


def test_batida_faltando_pede_o_horario_sem_sugerir():
	p = to.propor_dia(["marcacao_impar"], ctx(480, 720, 780))
	assert p == to.Proposta("Não houve registro da saída.", sem_horario=False)
	entrada = to.propor_dia(["marcacao_impar"], ctx(720, 780, 1020))
	assert entrada.texto.startswith("Não houve registro da entrada.")


def test_batida_faltando_e_sem_intervalo_no_mesmo_dia():
	p = to.propor_dia(["intrajornada", "marcacao_impar"], ctx(540, previsto=((540, 810),), horista=True))
	assert p.texto.startswith("Não houve registro da saída.")
	assert not p.sem_horario  # um tipo do dia deixa o horário aberto


def test_batida_repetida_e_desconsiderada():
	p = to.propor_dia(["marcacao_duplicada"], ctx(480, 482, 720, 780, 1020))
	assert p.horarios == (480, 720, 780, 1020)
	assert (
		p.texto
		== "Batida 08:02 registrada em duplicidade (2 min depois de 08:00); a repetida é desconsiderada."
	)
	assert p.sem_horario


def test_fatos_do_dia_sem_lei_e_sem_efeito():
	falta = to.propor_dia(["falta"], ctx())
	assert falta == to.Proposta(
		"Não houve registro de ponto neste dia de trabalho previsto.", sem_horario=False
	)
	atraso = to.propor_dia(["atraso"], ctx(510, 720, 780, 980))
	assert atraso.texto == (
		"Entrada às 08:30, 30 min depois do horário previsto (08:00); saída às 16:20, 40 min antes do horário "
		"previsto (17:00)."
	)
	assert to.propor_dia(["he_acima_limite"], ctx(480, 720, 780, 1260)).texto == (
		"Jornada de 12 h, com 4 h além do previsto, acima do limite de 2 h extras por dia."
	)
	assert to.propor_dia(["intervalo_superior_2h"], ctx(480, 720, 900, 1080)).texto == (
		"Intervalo de 3 h, maior que o máximo de 2 h."
	)
	assert to.propor_dia(["intervalo_fora_de_hora"], ctx(480, 1000, 1020, 1080)).texto == (
		"Intervalo registrado no fim do expediente (16:40 às 17:00); o descanso deve ser feito no meio da jornada."
	)
	aula = to.propor_dia(["aula_nao_registrada"], ctx())
	assert (aula.texto, aula.sem_horario) == ("Aula prevista na grade sem registro de ponto.", False)
	assert to.propor_dia(["excesso_jornada_estagio"], ctx(480, 900)).texto == (
		"Jornada de 7 h, acima do limite diário do termo de estágio."
	)
	assert to.propor_dia(["intervalo_nao_marcado_horista"], ctx(1015, 1143, 1158, 1287)).texto == (
		"Jornada de 4h32, acima de 4 h, sem o registro do intervalo."
	)
	textos = " ".join(
		to.propor_dia([t], ctx(480, 720, 780, 1260)).texto for t in to.NOMES if t != "marcacao_duplicada"
	)
	for proibido in ("CLT", "art.", "Lei ", "desconta", "pago", "Ciente"):
		assert proibido not in textos
	assert "interjornada" not in to.NOMES  # o descanso de 11 h não vai ao termo
	assert to.propor_dia([], ctx()).texto == to.CIENTE


def test_montar_itens_um_por_dia_e_so_os_tipos_do_termo():
	dias = [
		to.DiaTermo(
			date(2026, 10, 5), (("INC-2", "atraso"), ("INC-3", "configuracao_ausente")), ctx(500, 1020)
		),
		to.DiaTermo(date(2026, 10, 2), (("INC-1", "marcacao_impar"),), ctx(480, 720, 780)),
		to.DiaTermo(date(2026, 10, 6), (("INC-4", "sete_dias_seguidos"),), ctx()),
	]
	itens = to.montar_itens(dias)
	assert [(i.data.day, i.tipos, i.inconsistencias) for i in itens] == [
		(2, ("marcacao_impar",), ("INC-1",)),
		(5, ("atraso",), ("INC-2",)),
	]
	assert itens[0].marcacoes == (480, 720, 780)
	assert itens[0].proposta.horarios is None


def correcao(situacao, **kw):
	return to.CorrecaoColaborador(
		date(2026, 11, 7),
		situacao,
		("16:55",),
		("16:55", "23:00"),
		decidida_em=kw.pop("decidida", None),
		**kw,
	)


def test_correcao_do_colaborador_pelo_link_aparece_no_termo():
	assert to.texto_da_correcao(correcao(to.APROVADA, decidida=date(2026, 11, 8))) == (
		"Horário 23:00 informado pelo(a) empregado(a) pelo link em 07/11; aprovado pelo RH em 08/11."
	)
	assert to.texto_da_correcao(correcao(to.AGUARDANDO_RH)).endswith("; aguardando aprovação do RH.")
	assert "não reconhece os registros do dia" in to.texto_da_correcao(
		to.CorrecaoColaborador(date(2026, 11, 7), to.AGUARDANDO_RH, nao_reconhece=True)
	)
	assert to.texto_da_correcao(
		to.CorrecaoColaborador(date(2026, 11, 7), to.AGUARDANDO_RH, ("08:00", "08:01"), ("08:00",))
	).startswith("08:01 retirado pelo(a) empregado(a)")
	assert "“trânsito parado”" in to.texto_da_correcao(
		to.CorrecaoColaborador(date(2026, 11, 7), to.AGUARDANDO_RH, explicacao="trânsito parado")
	)
	# aprovada: o dia entra mesmo resolvido, só como registro (a assinatura não mexe em nada)
	aprovada = to.DiaTermo(
		date(2026, 11, 6), (), ctx(480, 720, 780, 1020), correcao(to.APROVADA), ("marcacao_impar",)
	)
	# aguardando: as pendências do dia ficam com o RH (fora da assinatura)
	aguardando = to.DiaTermo(
		date(2026, 11, 5),
		(("INC-9", "marcacao_impar"),),
		ctx(480, 720, 780),
		correcao(to.AGUARDANDO_RH),
		("marcacao_impar",),
	)
	# recusada: o registro vem antes do fato do dia, que continua no termo
	recusada = to.DiaTermo(
		date(2026, 11, 4), (("INC-8", "marcacao_impar"),), ctx(480, 720, 780), correcao(to.RECUSADA), ()
	)
	itens = to.montar_itens([aprovada, aguardando, recusada])
	assert [(i.data.day, i.tipos, i.inconsistencias, i.proposta.sem_horario) for i in itens] == [
		(4, ("marcacao_impar",), ("INC-8",), False),
		(5, ("marcacao_impar",), (), True),
		(6, ("marcacao_impar",), (), True),
	]
	assert itens[0].informado.endswith("não aprovado pelo RH.")
	assert itens[0].proposta.texto == "Não houve registro da saída."
	assert itens[2].informado and itens[2].proposta.texto.startswith("Sem pendência")


def test_resumo_agrupa_os_dias_por_tipo_e_poe_os_informativos_no_fim():
	dias = [
		to.DiaTermo(date(2026, 10, 8), (("A", "intrajornada"),), ctx(558, 814, previsto=(), horista=True)),
		to.DiaTermo(date(2026, 10, 2), (("B", "intrajornada"), ("C", "atraso")), ctx(558, 814, previsto=())),
	]
	texto = to.resumo_ocorrencias(
		to.montar_itens(dias),
		[("descanso_semanal", None), ("descanso_semanal", None), ("falta", date(2026, 10, 1))],
	)
	assert texto == (
		"• Intervalo não registrado ou menor que o mínimo: 02/10, 08/10\n"
		"• Atraso ou saída antecipada: 02/10\n"
		"• Descanso semanal menor que 35 h"
	)
	assert to.texto_marcacoes((558, 814)) == "09:18 13:34"
	assert to.texto_marcacoes(()) == "sem batida"


def test_todo_tipo_do_termo_existe_nas_sugestoes_e_e_cobravel():
	assert set(to.NOMES) <= TIPOS
	assert set(to.NOMES) - to.SO_NO_TERMO <= COBRAVEIS
	assert not to.SO_NO_TERMO & COBRAVEIS  # o instrutor horista não é cobrado pelo WhatsApp
	assert set(to.INFORMATIVOS) <= TIPOS


def test_prazo_em_dias_uteis_pula_fim_de_semana_e_feriado():
	emissao = date(2026, 10, 29)  # quinta
	assert to.somar_dias_uteis(emissao, 3, FINADOS) == date(2026, 11, 4)  # sex, (sáb, dom, Finados) ter, qua
	assert to.dias_uteis_entre(emissao, date(2026, 11, 2), FINADOS) == 1
	assert to.dias_uteis_entre(emissao, emissao, FINADOS) == 0


def test_cobranca_do_gerente_depois_do_prazo_e_rh_no_10o_dia_util():
	emissao = date(2026, 10, 29)
	assert to.avisos_do_dia(emissao, date(2026, 11, 4), FINADOS) == ()
	assert to.avisos_do_dia(emissao, date(2026, 11, 5), FINADOS) == (to.GERENTE,)
	assert to.avisos_do_dia(emissao, date(2026, 11, 7), FINADOS) == ()  # sábado
	assert to.avisos_do_dia(emissao, date(2026, 11, 2), FINADOS) == ()  # feriado
	# 10º dia útil: sex 30, ter 3 ... sex 13/11
	assert to.avisos_do_dia(emissao, date(2026, 11, 13), FINADOS) == (to.GERENTE, to.RH)
	assert to.avisos_do_dia(emissao, date(2026, 11, 16), FINADOS, rh_avisado=True) == (to.GERENTE,)
	assert to.avisos_do_dia(emissao, date(2026, 11, 16), FINADOS) == (to.GERENTE, to.RH)  # o job não rodou


def test_reincidencia_conta_os_termos_da_janela():
	hoje = date(2026, 10, 29)
	tres = [date(2026, 8, 10), date(2026, 9, 15), hoje]
	assert to.reincidente(tres, hoje)
	assert not to.reincidente([date(2026, 7, 1), date(2026, 9, 15), hoje], hoje)
	assert not to.reincidente(tres, hoje, limite=0)
	assert to.reincidente(tres[1:], hoje, limite=2, janela_dias=60)


def test_estatisticas_por_colaborador():
	d = date(2026, 10, 1)
	termos = [
		to.TermoResumo("A", to.CONFORME, d, date(2026, 10, 3), ("intrajornada",)),
		to.TermoResumo("A", to.COM_ALTERACAO, d, date(2026, 10, 7), ("intrajornada", "atraso")),
		to.TermoResumo("A", to.RECUSADO, d, date(2026, 10, 2), ("falta",)),
		to.TermoResumo("A", to.CANCELADO, d),
		to.TermoResumo("B", to.AGUARDANDO, d, None, ("marcacao_impar",)),
	]
	e = to.estatisticas(termos)
	assert e["A"] == {
		"emitidos": 4,
		"conforme": 1,
		"com_alteracao": 1,
		"recusados": 1,
		"cancelados": 1,
		"aguardando": 0,
		"dias_medio": 4.0,
		"taxa_recusa": 33.3,
		"tipos": "Intervalo não registrado ou menor que o mínimo (2), Atraso ou saída antecipada (1), Falta (dia sem batida) (1)",
	}
	assert (e["B"]["aguardando"], e["B"]["dias_medio"], e["B"]["taxa_recusa"]) == (1, None, None)


# RH, 14/11/2026: atraso/saída antecipada sem pendência entra no termo como registro; grupos, gravidade e aviso


def test_atraso_sem_pendencia_entra_como_registro():
	dias = [
		to.DiaTermo(date(2026, 11, 5), (), ctx(490, 720, 780, 1020), registros=("atraso",)),
		# o dia que já tem a pendência de atraso não repete o registro
		to.DiaTermo(date(2026, 11, 6), (("INC-1", "atraso"),), ctx(530, 1020), registros=("atraso",)),
		to.DiaTermo(
			date(2026, 11, 9), (("INC-2", "marcacao_impar"),), ctx(495, 720, 780), registros=("atraso",)
		),
		to.DiaTermo(date(2026, 11, 10), (), ctx(480, 720, 780, 1020), registros=("tipo_estranho",)),
	]
	itens = to.montar_itens(dias)
	assert [(i.data.day, i.tipos, i.inconsistencias) for i in itens] == [
		(5, ("atraso",), ()),
		(6, ("atraso",), ("INC-1",)),
		(9, ("marcacao_impar", "atraso"), ("INC-2",)),
	]
	assert itens[0].proposta.texto == "Entrada às 08:10, 10 min depois do horário previsto (08:00)."
	assert itens[0].proposta.sem_horario and itens[0].proposta.horarios is None
	assert not itens[2].proposta.sem_horario  # a batida faltando deixa o horário aberto


def test_registro_de_atraso_no_dia_corrigido_pelo_link():
	c = to.CorrecaoColaborador(date(2026, 11, 7), to.AGUARDANDO_RH, ("08:10",), ("08:10", "17:00"))
	[item] = to.montar_itens(
		[to.DiaTermo(date(2026, 11, 5), (), ctx(490, 720, 780, 1020), c, ("marcacao_impar",), ("atraso",))]
	)
	assert item.tipos == ("marcacao_impar", "atraso")
	assert item.inconsistencias == ()
	assert item.proposta.texto.endswith("Entrada às 08:10, 10 min depois do horário previsto (08:00).")
	assert "pelo link" in item.informado


def test_todo_tipo_do_termo_tem_grupo():
	agrupados = [t for _nome, tipos in to.GRUPOS for t in tipos]
	assert sorted(agrupados) == sorted(to.NOMES)
	assert to.grupo_do_tipo("falta") == "Ausência"
	assert to.grupo_do_tipo("outro") == "Outros"


def test_gravidade_para_ordenar():
	assert to.criticidade(["Alta", "Baixa", "Média"]) == 13
	assert to.criticidade(["", "Baixa"]) == 2
	assert to.criticidade([]) == 0
	assert to.severidade_maxima(["Baixa", "Alta", "Média"]) == "Alta"
	assert to.severidade_maxima([]) == "Baixa"


def test_aviso_de_atraso_neutro():
	texto = to.texto_atraso([510, 720, 780, 980], ctx(510, 720, 780, 980))
	linhas = to.linhas_atrasos([(date(2026, 11, 6), "B."), (date(2026, 11, 5), texto)])
	assert linhas.splitlines() == [
		"• 05/11: Entrada às 08:30, 30 min depois do horário previsto (08:00); saída às 16:20, 40 min antes do "
		"horário previsto (17:00).",
		"• 06/11: B.",
	]
	for proibido in ("CLT", "art.", "Lei ", "desconta", "pago", "remunerad", "folha"):
		assert proibido not in to.MODELO_AVISO_ATRASO
	assert "{atrasos}" in to.MODELO_AVISO_ATRASO and "{primeiro_nome}" in to.MODELO_AVISO_ATRASO


def test_texto_da_correcao_mostra_o_pedido_e_a_explicacao():
	"""03/12/2026: no termo aparece o que o colaborador informou em cada caso (o pedido da tela e o recado)."""
	from datetime import date as _d

	c = to.CorrecaoColaborador(
		enviada_em=_d(2026, 9, 2),
		situacao=to.AGUARDANDO_RH,
		pedido="abono 08:00-10:00",
		explicacao="consulta",
	)
	texto = to.texto_da_correcao(c)
	assert "abono 08:00-10:00" in texto and "consulta" in texto and "02/09" in texto


# ------------------------------------------------------------------ reincidentes do mês (RH, 22/12/2026)
INI, FIM = date(2026, 11, 26), date(2026, 12, 25)


def test_reincidencia_mesmo_problema_tres_vezes():
	oc = [("E1", date(2026, 12, d), "marcacao_impar") for d in (1, 8, 15)] + [
		("E2", date(2026, 12, 1), "atraso")
	]
	r = to.reincidencias(oc, {}, {}, INI, FIM)
	assert [(x.employee, x.motivos) for x in r] == [("E1", ("Batida faltando (entrada ou saída): 3 vezes",))]


def test_reincidencia_dias_de_trabalho_seguidos_pula_a_folga():
	# sexta 04/12, (sábado e domingo de folga), segunda 07/12 e terça 08/12: três dias de trabalho seguidos
	trabalho = {"E1": [date(2026, 12, d) for d in (3, 4, 7, 8, 9)]}
	oc = [
		("E1", date(2026, 12, 4), "atraso"),
		("E1", date(2026, 12, 7), "falta"),
		("E1", date(2026, 12, 8), "intrajornada"),
	]
	r = to.reincidencias(oc, trabalho, {}, INI, FIM)
	assert r[0].motivos == ("Ocorrências em 3 dias de trabalho seguidos",)
	assert r[0].ocorrencias == 3


def test_reincidencia_quem_ja_teve_termo_e_repetiu():
	oc = [("E1", date(2026, 12, 10), "atraso"), ("E2", date(2026, 12, 10), "atraso")]
	ultimo = {"E1": date(2026, 10, 20), "E2": date(2026, 5, 1)}
	r = to.reincidencias(oc, {}, ultimo, INI, FIM)
	assert [(x.employee, x.motivos) for x in r] == [
		("E1", ("Já teve termo em 20/10/2026 e voltou a repetir",))
	]


def test_reincidencia_ignora_tipo_fora_do_termo_e_fora_do_periodo():
	oc = [("E1", date(2026, 12, d), "interjornada") for d in (1, 2, 3)] + [
		("E1", date(2026, 11, d), "atraso") for d in (1, 2, 3)
	]
	assert to.reincidencias(oc, {}, {}, INI, FIM) == []
