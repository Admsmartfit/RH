from datetime import date
from decimal import Decimal

from hrms_secullum_brasil.engine import auditoria_folha as af
from hrms_secullum_brasil.integrations.esocial import exemplos as ex
from hrms_secullum_brasil.integrations.esocial.eventos import ler_evento

CPF = "11122233344"
INI, FIM = date(2026, 11, 1), date(2026, 11, 30)
DIAS = tuple(date(2026, 11, d) for d in range(3, 28))


def colab(**kw):
	base = {
		"cpf": CPF,
		"employee": "HR-EMP-1",
		"nome": "Ana Teste",
		"salario": Decimal("2000.00"),
		"rubricas": {"163": Decimal("150.00")},
		"dias_com_batida": DIAS,
	}
	base.update(kw)
	return af.ColaboradorPrograma(**base)


def entrada(eventos, colaboradores=None, rpas=(), **kw):
	return af.EntradaConferencia(
		"2026-11",
		INI,
		FIM,
		tuple(colaboradores if colaboradores is not None else [colab()]),
		tuple(rpas),
		tuple(ler_evento(x) for x in eventos),
		**kw,
	)


def regras(achados):
	return sorted(a.regra for a in achados)


REMUN_OK = ex.remuneracao("R1", CPF, "2026-11", [("1", "2000.00", None), ("163", "150.03", "5")])
CONTRATO_OK = ex.admissao("A1", CPF, "2025-01-06", "2000.00")


def test_tudo_certo_nao_tem_achado_e_tolerancia_de_5_centavos():
	achados = af.conferir(entrada([REMUN_OK, CONTRATO_OK]))
	assert achados == []
	assert af.situacao(achados) == "Conferida"


def test_rubrica_diferente_e_ausente():
	remun = ex.remuneracao("R1", CPF, "2026-11", [("163", "100.00", None)])
	[a] = af.conferir(entrada([remun, CONTRATO_OK]))
	assert (a.regra, a.tipo, a.valor_programa, a.valor_esocial, a.diferenca) == (
		"CONC-RUB",
		af.ERRO,
		Decimal("150.00"),
		Decimal("100.00"),
		Decimal("-50.00"),
	)
	assert "R$ 150,00" in a.descricao
	remun = ex.remuneracao("R1", CPF, "2026-11", [("1", "2000.00", None)])
	assert regras(af.conferir(entrada([remun, CONTRATO_OK]))) == ["CONC-RUB-AUSENTE"]


def test_sem_s1200_com_lancamento_do_ponto():
	assert regras(af.conferir(entrada([CONTRATO_OK]))) == ["CONC-SEM-FOLHA"]


def test_cpf_que_nao_esta_no_programa():
	outro = ex.remuneracao("R9", "99988877766", "2026-11", [("1", "1500.00", None)])
	achados = af.conferir(entrada([REMUN_OK, CONTRATO_OK, outro]))
	assert regras(achados) == ["CONC-SEM-CADASTRO"] and achados[0].tipo == af.AVISO


def test_salario_admissao_e_desligamento():
	achados = af.conferir(
		entrada(
			[REMUN_OK, ex.admissao("A1", CPF, "2026-11-04", "1900.00")],
			[colab(admissao=date(2026, 11, 3), desligamento=date(2026, 11, 28))],
		)
	)
	assert regras(achados) == ["CONC-ADM", "CONC-DESL", "CONC-SAL"]
	achados = af.conferir(
		entrada(
			[REMUN_OK, CONTRATO_OK, ex.desligamento("D1", CPF, "2026-11-27")],
			[colab(desligamento=date(2026, 11, 28), dias_com_batida=DIAS[:5])],
		)
	)
	assert regras(achados) == ["CONC-DESL"]
	assert regras(af.conferir(entrada([REMUN_OK], [colab(admissao=date(2026, 11, 3))]))) == ["CONC-ADM"]


def test_reducao_e_dois_aumentos_em_12_meses():
	eventos = [
		REMUN_OK,
		ex.admissao("A1", CPF, "2025-01-06", "1800.00"),
		ex.alteracao("T1", CPF, "2026-03-01", "1900.00", recibo="r1"),
		ex.alteracao("T2", CPF, "2026-09-01", "2100.00", recibo="r2"),
		ex.alteracao("T3", CPF, "2026-11-10", "2000.00", recibo="r3"),
	]
	assert regras(af.conferir(entrada(eventos))) == ["ANOM-SAL-01", "ANOM-SAL-05"]


def test_afastamento_sem_s2230_e_atestado_curto_nao_conta():
	ferias = af.Afastamento(date(2026, 11, 2), date(2026, 11, 21), "ferias")
	curto = af.Afastamento(date(2026, 11, 24), date(2026, 11, 26), "atestado")
	achados = af.conferir(
		entrada([REMUN_OK, CONTRATO_OK], [colab(afastamentos=(ferias, curto), dias_com_batida=())])
	)
	assert regras(achados) == ["CONC-AFAST"] and "Férias" in achados[0].descricao
	com_s2230 = ex.afastamento("F1", CPF, "2026-11-02", "2026-11-21", motivo="15")
	assert (
		af.conferir(
			entrada([REMUN_OK, CONTRATO_OK, com_s2230], [colab(afastamentos=(ferias,), dias_com_batida=())])
		)
		== []
	)


def test_folha_sem_batida_e_batida_no_afastamento():
	assert regras(af.conferir(entrada([REMUN_OK, CONTRATO_OK], [colab(dias_com_batida=())]))) == [
		"ANOM-OP-01"
	]
	afast = ex.afastamento("F1", CPF, "2026-11-10", "2026-11-12")
	[a] = af.conferir(entrada([REMUN_OK, CONTRATO_OK, afast]))
	assert a.regra == "ANOM-OP-02" and "10/11" in a.descricao and a.evento == "S-2230"


def test_rpa_do_autonomo():
	rpa = af.RpaPrograma("55566677788", "Prestador", Decimal("300.00"))
	assert regras(af.conferir(entrada([], [], [rpa]))) == ["CONC-RPA"]
	declarado = ex.remuneracao("R5", "55566677788", "2026-11", [("9000", "280.00", None)], categoria="701")
	[a] = af.conferir(entrada([declarado], [], [rpa]))
	assert (a.regra, a.valor_esocial) == ("CONC-RPA", Decimal("280.00"))
	certo = ex.remuneracao("R5", "55566677788", "2026-11", [("9000", "300.00", None)], categoria="701")
	assert af.conferir(entrada([certo], [], [rpa])) == []


def test_rubrica_inedita_so_com_historico():
	remun = ex.remuneracao(
		"R1", CPF, "2026-11", [("1", "2000.00", None), ("163", "150.00", None), ("777", "50.00", None)]
	)
	assert af.conferir(entrada([remun, CONTRATO_OK])) == []
	achados = af.conferir(entrada([remun, CONTRATO_OK], rubricas_historico=frozenset({"1", "163"})))
	assert regras(achados) == ["ANOM-RUB-01"] and "777" in achados[0].descricao


def test_retificacao_vale_a_nova_e_avisa_se_ja_foi_conferida():
	velho = ex.remuneracao("R1", CPF, "2026-11", [("163", "10.00", None)], recibo="1.1.1")
	novo = ex.remuneracao(
		"R2",
		CPF,
		"2026-11",
		[("1", "2000.00", None), ("163", "150.00", None)],
		recibo="1.1.2",
		retif="2",
		recibo_original="1.1.1",
	)
	assert af.conferir(entrada([velho, novo, CONTRATO_OK])) == []
	achados = af.conferir(entrada([velho, novo, CONTRATO_OK], competencias_conferidas=frozenset({"2026-11"})))
	assert regras(achados) == ["ANOM-CONT-01"]
	exclusao = ex.exclusao("X1", "S-1200", "1.1.2", CPF, "2026-11", "3.3.3")
	achados = af.conferir(
		entrada([velho, novo, exclusao, CONTRATO_OK], competencias_conferidas=frozenset({"2026-11"}))
	)
	assert regras(achados) == ["ANOM-CONT-01", "ANOM-CONT-01", "CONC-SEM-FOLHA"]


def test_resumo_situacao_e_chave():
	remun = ex.remuneracao("R1", CPF, "2026-11", [("163", "100.00", None)])
	outro = ex.remuneracao("R9", "99988877766", "2026-11", [("1", "1500.00", None)])
	achados = af.conferir(entrada([remun, CONTRATO_OK, outro]))
	assert af.resumo(achados) == {"erros": 1, "avisos": 1, "pessoas": 2}
	assert af.situacao(achados) == "Com erros"
	erro = next(a for a in achados if a.tipo == af.ERRO)
	assert af.situacao(achados, [af.chave(erro)]) == "Avisos pendentes"
	assert af.situacao(achados, [af.chave(a) for a in achados]) == "Conferida"
	assert af.competencia_de(date(2026, 1, 31)) == "2026-01"
	assert af.REGRAS.keys() >= {a.regra for a in achados}


def test_sem_evento_baixado_nao_e_conferida():
	assert af.situacao([], eventos=0) == af.SEM_DADOS
	assert af.situacao([], eventos=3) == "Conferida"


def test_admissao_diz_de_onde_vem_cada_data():
	novo = colab(admissao=date(2026, 11, 3))
	falta = next(a for a in af.conferir(entrada([REMUN_OK], [novo])) if a.regra == "CONC-ADM")
	assert falta.descricao.startswith(
		"Falta o evento: no programa (cadastro do colaborador) a admissão é 03/11/2026"
	)
	assert "vieram 1 outro(s) evento(s) deste CPF (S-1200)" in falta.descricao
	outra = ex.admissao("A2", CPF, "2026-11-05", "2000.00")
	dif = next(a for a in af.conferir(entrada([REMUN_OK, outra], [novo])) if a.regra == "CONC-ADM")
	assert dif.descricao.startswith("Data diferente:") and "05/11/2026" in dif.descricao
	nada = next(a for a in af.conferir(entrada([], [novo])) if a.regra == "CONC-ADM")
	assert "Nenhum evento deste CPF foi baixado" in nada.descricao


def test_consulta_que_falhou_nao_acusa_falta_de_evento():
	novo = colab(admissao=date(2026, 11, 3))
	achados = af.conferir(entrada([], [novo], cpfs_sem_consulta=frozenset({CPF})))
	assert regras(achados) == ["CONC-SEM-CONSULTA"]
	assert af.REGRAS["CONC-SEM-CONSULTA"][0] == af.AVISO


def test_pendencia_de_consulta_segura_so_o_que_depende_dela():
	novo = colab(admissao=date(2026, 11, 3))
	so_folha = af.conferir(entrada([], [novo], pendentes={CPF: frozenset({"folha"})}))
	assert regras(so_folha) == ["CONC-ADM"]  # a admissão já foi lida; o resto da folha espera
	tudo = af.conferir(entrada([], [novo], pendentes={CPF: frozenset({"admissao", "folha"})}))
	assert tudo == []
	assert af.situacao([], eventos=0, pendentes=1) == af.EM_ANDAMENTO
