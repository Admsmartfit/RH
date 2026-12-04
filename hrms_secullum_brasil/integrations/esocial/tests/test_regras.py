from datetime import date, datetime, timedelta

from hrms_secullum_brasil.integrations.esocial import regras as r

CPF = "11122233344"


def test_dias_1_a_7_bloqueados():
	assert r.motivo_bloqueio(datetime(2026, 12, 4, 10)) is not None
	assert r.motivo_bloqueio(datetime(2026, 12, 7, 23)) is not None
	assert r.motivo_bloqueio(datetime(2026, 12, 8, 0, 1)) is None


def test_janela_da_folha_de_16_a_15_com_no_maximo_31_dias():
	for comp in ("2026-01", "2026-02", "2026-10", "2026-11", "2026-12"):
		ini, fim = r.janela_da_folha(comp)
		assert ini.day == 16 and fim.day == 15
		assert fim - ini < timedelta(days=r.MAX_DIAS_JANELA)
	assert r.janela_da_folha("2026-12")[1].year == 2027


def test_janelas_de_admissao_e_desligamento_so_no_mes():
	js = r.janelas_do_cpf(CPF, "2026-11", date(2026, 11, 3), date(2026, 11, 10))
	assert [j.chave for j in js] == ["admissao", "desligamento", "folha"]
	adm = js[0]
	assert adm.inicio == datetime(2026, 10, 4) and adm.fim.date() == date(2026, 11, 3)
	assert [j.chave for j in r.janelas_do_cpf(CPF, "2026-11", date(2025, 1, 1), date(2026, 11, 20))] == [
		"folha"
	]


def test_planejar_so_janela_completa_respeita_orcamento_e_o_feito():
	agora = datetime(2026, 12, 10, 9)
	adm = r.janelas_do_cpf(CPF, "2026-11", date(2026, 11, 3))
	outros = [r.janelas_do_cpf(f"0000000000{i}", "2026-11")[0] for i in range(9)]
	plano = r.planejar([adm, outros], {}, agora, orcamento=10)
	# a folha de novembro só pode ser lida inteira depois de 15/12: só a admissão entra
	assert [c.janela.chave for c in plano] == ["admissao"]
	assert plano[0].fim <= r.fim_maximo(agora)
	depois = datetime(2026, 12, 17, 9)
	plano = r.planejar([adm, outros], {}, depois, orcamento=5)
	assert len(plano) == 4  # 5 acessos - 1 guardado para o download
	feitas = {adm[0].marca: adm[0].fim}
	assert adm[0].marca not in {c.janela.marca for c in r.planejar([adm], feitas, depois, 10)}
	assert not r.pendente(adm[0], feitas) and r.pendente(adm[1], feitas)


def test_lotes_de_50():
	assert [len(x) for x in r.lotes([str(i) for i in range(120)])] == [50, 50, 20]
