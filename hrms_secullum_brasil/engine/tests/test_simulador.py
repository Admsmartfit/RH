"""Simulador de funcionário (docs/PRD-simulador-funcionario.md): roteiros, datas, CPF e avanço automático."""

from datetime import date, datetime, timedelta

import pytest

from hrms_secullum_brasil.engine import simulador as sim
from hrms_secullum_brasil.engine.documentos import cpf_valido


@pytest.mark.parametrize("chave", list(sim.ROTEIROS))
def test_roteiros_sem_erro_de_dados(chave):
	r = sim.ROTEIROS[chave]
	assert sim.problemas_do_roteiro(r) == []
	assert r.passos[0].indice == 0 and r.passos[0].tarefas[0].chave == sim.ACEITE
	assert r.periodo in (sim.SEMANA, sim.MES)


def test_problemas_do_roteiro_acusa_dados_errados():
	ruim = sim.Roteiro(
		"x",
		"X",
		"",
		sim.SEMANA,
		"SIM-44H",
		"Cargo",
		"Mensalista",
		1,
		{},
		(
			sim.Passo(0, "a", "", tarefas=(sim.Tarefa("nao_existe"),), acoes=("nem_esta",)),
			sim.Passo(2, "b", "", 9, ("12:00", "08:00")),
			sim.Passo(3, "c", "", 1, ("25:00",)),
		),
	)
	erros = " | ".join(sim.problemas_do_roteiro(ruim))
	for trecho in (
		"índices",
		"tarefa desconhecida",
		"ação desconhecida",
		"batidas inválidas",
		"fora de ordem",
		"além da semana",
	):
		assert trecho in erros
	mes = sim.Roteiro(
		"m", "M", "", sim.MES, "SIM-44H", "C", "Mensalista", 1, {}, (sim.Passo(0, "a", "", 27),)
	)
	assert "além do menor mês" in " ".join(sim.problemas_do_roteiro(mes))


def test_todo_o_catalogo_aparece_em_algum_roteiro():
	"""Pedido do administrador: "não exclua nada" — toda tarefa e toda ação do catálogo é usada."""
	usadas = {t.chave for r in sim.ROTEIROS.values() for p in r.passos for t in p.tarefas}
	acoes = {a for r in sim.ROTEIROS.values() for p in r.passos for a in p.acoes}
	assert set(sim.TAREFAS) - usadas == set()
	assert set(sim.ACOES) - acoes == set()


def test_periodo_da_semana_e_do_mes_ficam_no_passado():
	for hoje in (date(2026, 11, 27), date(2026, 11, 30), date(2027, 1, 4), date(2027, 3, 1)):
		inicio, fim = sim.periodo(sim.SEMANA_MENSALISTA, hoje)
		assert inicio.weekday() == 0 and fim == inicio + timedelta(days=6) and fim < hoje
		inicio, fim = sim.periodo(sim.MES_MENSALISTA, hoje)
		assert inicio.weekday() == 0 and fim < hoje and fim.month != hoje.month
		# todo passo do mês cai dentro do mês simulado
		for p in sim.MES_MENSALISTA.passos:
			d = sim.data_do_dia(inicio, fim, p)
			assert d is None or (d <= fim and (d.month == fim.month or d < fim.replace(day=1)))
		assert sim.data_do_dia(inicio, fim, sim.MES_MENSALISTA.passos[16]) == fim  # o passo do fim do mês
	assert sim.mes_anterior(date(2027, 1, 15)) == (date(2026, 12, 1), date(2026, 12, 31))


def test_dias_normais_pulam_os_dias_com_evento():
	inicio, fim = date(2026, 10, 26), date(2026, 11, 30)
	eventos = sim.datas_com_evento(sim.MES_MENSALISTA, inicio, fim)
	assert date(2026, 10, 27) in eventos and fim not in eventos
	normais = sim.dias_normais(inicio, date(2026, 11, 1), {date(2026, 10, 26)}, eventos)
	assert date(2026, 10, 26) not in normais and date(2026, 10, 27) not in normais
	assert date(2026, 11, 1) in normais
	assert sim.batidas_normais(sim.MES_MENSALISTA, date(2026, 11, 1)) == ()  # domingo
	assert sim.batidas_normais(sim.MES_MENSALISTA, date(2026, 10, 31)) == sim.MEIO_PERIODO


def test_compatibilidade_da_semana():
	inicio = date(2026, 11, 16)
	assert sim.data_do_passo(inicio, 0) == inicio
	assert sim.data_do_passo(inicio, 7) == date(2026, 11, 22)
	assert sim.fim_da_semana(inicio) == date(2026, 11, 22)
	assert sim.segunda_da_semana(date(2026, 11, 27)) == inicio
	assert sim.roteiro(None) is sim.SEMANA_MENSALISTA and sim.roteiro("nao-existe") is sim.SEMANA_MENSALISTA
	assert sim.passo(5).batidas == () and sim.passo(1, "horista").batidas == ("07:00", "11:07")
	assert sim.ULTIMO == 8 and sim.ROTEIRO[3].tarefas[0].chave == sim.D1_RESPONDIDO


def test_cpf_ficticio_e_nomes_da_empresa():
	cpf = sim.cpf_ficticio("SIM-00001")
	assert cpf_valido(cpf) and cpf.startswith("000") and len(cpf) == 11
	assert cpf == sim.cpf_ficticio("SIM-00001") != sim.cpf_ficticio("SIM-00002")
	assert sim.cpf_formatado("00012345678") == "000.123.456-78"
	assert sim.nome_da_empresa("SIM-00007") == "SIMULAÇÃO SIM-00007"
	assert sim.sigla_da_empresa("SIM-00007") == "S00007"


def test_avanco_automatico_espera_o_aceite_e_o_horario():
	agora = datetime(2026, 11, 28, 10, 0)
	antes = agora - timedelta(minutes=1)
	aceite = {"0:aceite": True}
	assert not sim.pode_avancar_sozinho(0, {}, agora, antes, 60)
	assert sim.pode_avancar_sozinho(0, aceite, agora, antes, 60)
	assert not sim.pode_avancar_sozinho(0, aceite, agora, agora + timedelta(minutes=5), 60)
	assert not sim.pode_avancar_sozinho(0, aceite, agora, antes, 0)
	assert not sim.pode_avancar_sozinho(0, aceite, agora, None, 60)
	assert sim.pode_avancar_sozinho(5, aceite, agora, antes, 60)  # a resposta e o atestado não seguram
	assert not sim.pode_avancar_sozinho(sim.ULTIMO, aceite, agora, antes, 60)
	# no mês, o termo do passo 16 segura o passo 17 (assinatura)
	mes = {"0:aceite": True}
	assert not sim.pode_avancar_sozinho(17, mes, agora, antes, 60, "mes")
	assert sim.pode_avancar_sozinho(17, {**mes, "17:termo_nao_reconhece": True}, agora, antes, 60, "mes")


def test_conclusao_espera_o_termo_resolvido():
	assert not sim.pode_concluir({})
	assert sim.pode_concluir({"8:termo_assinado": True})
	assert sim.pode_concluir({}, forcar=True)
	assert sim.pode_concluir({"8:termo_recusado": True}, chave="comunicacao")
	assert sim.pode_concluir({}, chave="ausencias")  # sem termo no roteiro


def test_lista_de_tarefas_cresce_com_o_roteiro():
	assert sim.lista_de_tarefas(-1, {}) == []
	assert [t["chave"] for t in sim.lista_de_tarefas(0, {})] == [sim.ACEITE]
	tarefas = sim.lista_de_tarefas(5, {"0:aceite": True})
	assert [t["chave"] for t in tarefas] == [sim.ACEITE, sim.D1_RESPONDIDO, sim.D1_APROVADO, sim.ATESTADO]
	assert tarefas[0]["feita"] and not tarefas[1]["feita"]
	assert "17:00" in tarefas[1]["texto"] and tarefas[2]["texto"] == sim.TAREFAS[sim.D1_APROVADO]
	manual = [t for t in sim.lista_de_tarefas(4, {}, "mes") if t["manual"]]
	assert manual and manual[0]["id"] == "4:manual"
	assert sim.pendentes(sim.ULTIMO, {"0:aceite": True}) == [
		"3:d1_respondido",
		"3:d1_aprovado",
		"5:atestado",
		"8:termo_emitido",
		"8:termo_assinado",
	]
	assert sim.proximo_avanco(datetime(2026, 1, 1, 8), 30) == datetime(2026, 1, 1, 8, 30)
	assert sim.proximo_avanco(datetime(2026, 1, 1, 8), 0) is None


def test_completo_junta_o_mes_a_semana_e_a_comunicacao():
	titulos = {p.titulo for p in sim.COMPLETO.passos}
	assert {p.titulo for p in sim.MES_MENSALISTA.passos} <= titulos
	for r in (sim.SEMANA_MENSALISTA, sim.COMUNICACAO):
		do_dia = {p.titulo for p in r.passos if p.dia is not None and p.batidas and p.titulo != "Dia normal"}
		assert do_dia - {"Sábado"} <= titulos
	assert [p.indice for p in sim.COMPLETO.passos] == list(range(len(sim.COMPLETO.passos)))
	dias = [p.dia for p in sim.COMPLETO.passos if p.dia is not None]
	assert dias == sorted(dias) and len(dias) == len(set(dias))
