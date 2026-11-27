"""Simulador de funcionário (docs/PRD-simulador-funcionario.md): roteiro, datas, CPF e avanço automático."""

from datetime import date, datetime, timedelta

from hrms_secullum_brasil.engine import simulador as sim
from hrms_secullum_brasil.engine.documentos import cpf_valido


def test_roteiro_cobre_a_semana_da_admissao_a_demissao():
	assert [p.indice for p in sim.ROTEIRO] == list(range(sim.ULTIMO + 1))
	assert sim.ROTEIRO[0].tarefas == (sim.ACEITE,)
	assert sim.ROTEIRO[-1].tarefas == (sim.TERMO_EMITIDO, sim.TERMO_ASSINADO)
	# todo dia tem batidas em pares de hora válidas, menos a falta (dia 5)
	for p in sim.ROTEIRO[1 : sim.DIAS + 1]:
		for b in p.batidas:
			hora, minuto = (int(x) for x in b.split(":"))
			assert 0 <= hora < 24 and 0 <= minuto < 60
	assert sim.passo(5).batidas == ()
	assert len(sim.passo(3).batidas) % 2 == 1  # a batida esquecida
	assert all(t in sim.TAREFAS for p in sim.ROTEIRO for t in p.tarefas)


def test_semana_simulada_fica_toda_no_passado():
	for hoje in (date(2026, 11, 27), date(2026, 11, 30), date(2026, 12, 6)):
		inicio = sim.segunda_da_semana(hoje)
		assert inicio.weekday() == 0
		assert sim.fim_da_semana(inicio) < hoje
		assert (hoje - inicio).days < 14
	inicio = date(2026, 11, 16)
	assert sim.data_do_passo(inicio, 0) == inicio
	assert sim.data_do_passo(inicio, 1) == inicio
	assert sim.data_do_passo(inicio, 7) == date(2026, 11, 22)
	assert sim.data_do_passo(inicio, 8) == date(2026, 11, 22)


def test_cpf_ficticio_e_valido_e_repetivel():
	cpf = sim.cpf_ficticio("SIM-00001")
	assert cpf_valido(cpf) and cpf.startswith("000") and len(cpf) == 11
	assert cpf == sim.cpf_ficticio("SIM-00001")
	assert cpf != sim.cpf_ficticio("SIM-00002")
	assert sim.cpf_formatado("00012345678") == "000.123.456-78"


def test_avanco_automatico_espera_o_aceite_e_o_horario():
	agora = datetime(2026, 11, 28, 10, 0)
	antes = agora - timedelta(minutes=1)
	# sem aceite, a admissão segura o roteiro
	assert not sim.pode_avancar_sozinho(0, {}, agora, antes, 60)
	assert sim.pode_avancar_sozinho(0, {sim.ACEITE: True}, agora, antes, 60)
	# só depois do horário marcado e com intervalo configurado
	assert not sim.pode_avancar_sozinho(0, {sim.ACEITE: True}, agora, agora + timedelta(minutes=5), 60)
	assert not sim.pode_avancar_sozinho(0, {sim.ACEITE: True}, agora, antes, 0)
	assert not sim.pode_avancar_sozinho(0, {sim.ACEITE: True}, agora, None, 60)
	# a resposta do D+1 e o atestado não seguram (o participante pode fazer depois)
	assert sim.pode_avancar_sozinho(5, {sim.ACEITE: True}, agora, antes, 60)
	# o encerramento nunca avança sozinho: a conclusão espera o termo assinado
	assert not sim.pode_avancar_sozinho(sim.ULTIMO, {sim.ACEITE: True}, agora, antes, 60)
	assert not sim.pode_concluir({})
	assert sim.pode_concluir({sim.TERMO_ASSINADO: True})
	assert sim.pode_concluir({}, forcar=True)


def test_lista_de_tarefas_cresce_com_o_roteiro():
	assert sim.lista_de_tarefas(-1, {}) == []
	assert [t["chave"] for t in sim.lista_de_tarefas(0, {})] == [sim.ACEITE]
	tarefas = sim.lista_de_tarefas(5, {sim.ACEITE: True})
	assert [t["chave"] for t in tarefas] == [sim.ACEITE, sim.D1_RESPONDIDO, sim.D1_APROVADO, sim.ATESTADO]
	assert tarefas[0]["feita"] and not tarefas[1]["feita"]
	assert sim.pendentes(sim.ULTIMO, {sim.ACEITE: True}) == [
		sim.D1_RESPONDIDO,
		sim.D1_APROVADO,
		sim.ATESTADO,
		sim.TERMO_EMITIDO,
		sim.TERMO_ASSINADO,
	]
	assert sim.proximo_avanco(datetime(2026, 1, 1, 8), 30) == datetime(2026, 1, 1, 8, 30)
	assert sim.proximo_avanco(datetime(2026, 1, 1, 8), 0) is None
