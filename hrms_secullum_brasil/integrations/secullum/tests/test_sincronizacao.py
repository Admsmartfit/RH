"""Sincronização programa → Secullum (docs/PRD-sincronizacao-secullum.md): travas, catálogo, afastamentos e operações."""

import json
from datetime import date
from pathlib import Path

import pytest

from hrms_secullum_brasil.integrations.secullum import auditoria_horarios as au
from hrms_secullum_brasil.integrations.secullum import sincronizacao as s

HORARIOS = json.loads(
	(Path(__file__).parent.parent / "fixtures" / "reais" / "horarios.json").read_text(encoding="utf-8")
)
POR_NUMERO = {h["Numero"]: h for h in HORARIOS}


# ------------------------------------------------------------------ travas e catálogo


@pytest.mark.parametrize(
	"modo, caso, empresa, suspenso, pode",
	[
		(s.BLOQUEADO, True, True, False, False),
		(s.TESTE, False, True, False, False),
		(s.TESTE, True, True, False, True),
		(s.LIGADO, False, True, False, True),
		(s.LIGADO, False, False, False, False),  # empresa ainda não liberada (SS-9)
		(s.LIGADO, True, False, False, True),  # caso de teste aberto passa mesmo assim
		(s.LIGADO, True, True, True, False),  # suspenso vence tudo
		("qualquer", True, True, False, False),
	],
)
def test_pode_enviar(modo, caso, empresa, suspenso, pode):
	assert s.pode_enviar(modo, caso_aberto=caso, empresa_liberada=empresa, suspenso=suspenso)[0] is pode


def test_catalogo_cobre_todos_os_tipos_e_codigos_unicos():
	assert {c.tipo for c in s.CATALOGO} | set(s.DESATIVADOS) == set(s.TIPOS)
	assert len(s.POR_CODIGO) == len(s.CATALOGO)
	assert set(s.NOMES_TIPOS) == set(s.TIPOS)


def test_ligar_so_com_os_obrigatorios_aprovados():
	assert s.faltando_para_ligar(s.FOLGA_ESCALA, set()) == ["T-F1", "T-F2", "T-F3", "T-F4", "T-F5"]
	assert s.faltando_para_ligar(s.FOLGA_ESCALA, {"T-F1", "T-F2", "T-F3", "T-F4"}) == ["T-F5"]
	assert s.faltando_para_ligar(s.AFASTAMENTO, {"T-A1", "T-A2"}) == ["T-A3"]


# ------------------------------------------------------------------ sem justificativas novas (RH, 27/11/2026)

# as 23 que existiam no Secullum antes do programa (fixtures/reais/justificativas.json)
ORIGINAIS = {
	j["NomeAbreviado"]
	for j in json.loads(
		(Path(__file__).parent.parent / "fixtures" / "reais" / "justificativas.json").read_text(
			encoding="utf-8"
		)
	)
}


def test_licencas_so_usam_justificativas_que_ja_existem_no_secullum():
	assert set(s.LICENCAS.values()) <= ORIGINAIS | {"LICENÇA", "RECES"}
	assert s.LICENCAS["Atestado Médico"] == "ATESTAD"
	assert not hasattr(s, "PAUSA_PAGA") and not hasattr(s, "todas_as_justificativas")


def test_envios_de_justificativa_e_horista_desativados():
	for tipo in (s.JUSTIFICATIVA_CADASTRO, s.JUSTIFICATIVA_DIA, s.HORISTA):
		assert tipo in s.DESATIVADOS and not s.casos_do_tipo(tipo)
	assert s.motivo_do_afastamento("Atestado Médico", "HR-LAP-0001") == "Atestado Médico (HR-LAP-0001)"
	assert len(s.motivo_do_afastamento("x" * 200, "y")) == 100


def test_ajuste_parcial_passo_a_passo_e_conferencia():
	passo = s.ajuste_parcial("Ana", date(2026, 11, 3), 90, "Declaração de comparecimento")
	assert passo.titulo == "Ajuste parcial de 01:30 para Ana em 03/11/2026"
	assert any("lance 01:30 com o motivo: Declaração de comparecimento" in p for p in passo.passos)
	retirar = s.ajuste_parcial("Ana", date(2026, 11, 3), 15, "", retirar=True)
	assert retirar.titulo.startswith("Retirar Ajuste parcial de 00:15")
	assert s.minutos_hhmm("01:30") == 90 and s.minutos_hhmm(None) == 0 and s.minutos_hhmm("x:y") == 0
	assert s.ajuste_conferido({"Ajuste": "01:30"}, 90)
	assert s.ajuste_conferido({"Ajuste": "02:00"}, 90)
	assert not s.ajuste_conferido({"Ajuste": "00:15"}, 90)
	assert not s.ajuste_conferido(None, 15)
	assert s.ajuste_conferido({"Ajuste": None}, 15, retirar=True)
	assert not s.ajuste_conferido({"Ajuste": "00:15"}, 15, retirar=True)


# ------------------------------------------------------------------ operações e conferência


def test_operacoes_do_dia_e_desfazer():
	dia = date(2026, 11, 10)
	ops = s.op_justificativa_dia("123", dia, "FOLGA", grupos=2)
	assert [o.corpo["Grupo"] for o in ops] == [1, 2]
	assert ops[0].descricao() == "POST CartaoPonto/Justificativa FOLGA"
	retira = s.op_retirar_justificativa_dia("123", dia, "escala mudou")
	assert retira[0].corpo["Coluna"] == "Entrada1" and retira[0].metodo == "DELETE"
	af = s.op_afastamento("123", dia, date(2026, 11, 12), "L-MATER", "Licença")
	assert af.corpo["justificativaNome"] == "L-MATER" and af.descricao().endswith("L-MATER")
	assert s.op_retirar_afastamento("123", dia, dia).params["funcionarioCpf"] == "123"
	est = s.op_estrutura("MATRIZ", ["1"], ["2", "3"])
	assert est.corpo["responsaveis"] == [{"cpf": "1"}] and len(est.corpo["funcionariosVinculados"]) == 2
	assert s.op_afastamento("1", dia, dia, "ATESTAD", "x").como_dict()["rota"] == "FuncionariosAfastamentos"


def test_conferencia_no_cartao_e_afastamentos():
	assert s.justificativa_no_cartao({"Entrada1": "folga"}, "FOLGA")
	assert not s.justificativa_no_cartao(None, "FOLGA")
	assert (
		s.tem_batida({"Entrada1": "08:00"})
		and not s.tem_batida({"Entrada1": "FOLGA"})
		and not s.tem_batida(None)
	)
	afs = [{"Cpf": "123.4", "Inicio": "2026-11-10T00:00:00", "Fim": "2026-11-12T00:00:00"}]
	assert s.afastamento_presente(afs, "1234", date(2026, 11, 10), date(2026, 11, 12))
	assert not s.afastamento_presente(afs, "1234", date(2026, 11, 10), date(2026, 11, 13))


# ------------------------------------------------------------------ auditoria dos horários (SS-2)


def test_auditoria_de_um_horario_de_asg_real():
	achados = {a.codigo: a for a in au.auditar(POR_NUMERO[10], au.Esperado())}
	assert "H10-A58" in achados and "H10-TOL" in achados
	tol = achados["H10-TOL"]
	assert tol.passos[0].startswith("Secullum → Cadastros → Horários → clique no nº 10")
	assert {"campo": "Dias[DiaSemana=0].ToleranciaFalta", "valor": 5} in tol.esperados
	assert tol.passos[-1] == au.FECHAR


def test_auditoria_do_horista_nao_cobra_coluna_simples():
	codigos = {a.codigo for a in au.auditar(POR_NUMERO[2], au.Esperado(horista=True))}
	assert "H2-FX0" not in codigos and "H2-FX-8H" in codigos
	adiant = next(a for a in au.auditar(POR_NUMERO[2], au.Esperado(horista=True)) if a.codigo == "H2-ADIANT")
	assert adiant.bloqueia_fechamento is False


def test_auditoria_44h_folga_interjornada_dsr_e_noturno():
	h = json.loads(json.dumps(POR_NUMERO[10]))
	for d in h["Dias"][:5]:
		d.update({"Compensado": True, "Carga": 540})
	h["Extras"]["UsarInterjornada"] = False
	h["Opcoes"].update({"NaoCalcularNenhumaHoraNoturna": True, "QualquerMinutoAtrasadoComoFalta": True})
	h["Opcoes"]["LimiteMinimoDeFaltasNoDiaMinutos"] = 15
	h["Descanso"]["DescontarAtrasosEFaltasDSR"] = True
	next(g for g in h["FaixasExtras"] if g["DiaSemana"] == 4)["Faixas"][0]["Coluna"] = 0.0
	codigos = {a.codigo for a in au.auditar(h, au.Esperado())}
	assert {"H10-44H", "H10-INTER", "H10-NOT", "H10-ATRAS", "H10-LIMFA", "H10-DSR", "H10-FX4"} <= codigos
	assert au.semana_prevista(h) == 5 * 540


def test_verificacao_depois_do_ajuste():
	h = json.loads(json.dumps(POR_NUMERO[10]))
	tol = next(a for a in au.auditar(h, au.Esperado()) if a.codigo == "H10-TOL")
	assert au.divergencias(h, tol.esperados)
	for d in h["Dias"]:
		d["ToleranciaExtra"] = d["ToleranciaFalta"] = 5
	assert au.divergencias(h, tol.esperados) == []
	assert au.divergencias(None, tol.esperados) == ["horário não encontrado no Secullum"]
	assert au.ler(h, "FaixasExtras[DiaSemana=4].Faixas[0].Coluna") == 100.0
	assert au.ler(h, "Opcoes.Inexistente.X") is None
	assert au.ler(h, "Dias[9]") is None and au.ler(h, "Opcoes[0]") is None
	assert au.divergencias(h, [{"campo": "Extras.Interjornada", "valor": "11:00"}]) == []
	assert au.divergencias(h, [{"campo": "Opcoes.Carga", "valor": 5}])


def test_justificativa_do_dia_nunca_em_dia_com_batida():
	assert s.cabe_no_dia({"Entrada1": "08:00", "Saida1": "12:52"}) == (
		False,
		"o colaborador bateu ponto no dia",
	)
	assert s.cabe_no_dia({}) == (True, "")
	assert s.cabe_no_dia(None) == (True, "")


def test_fila_nunca_apaga_coluna_com_batida():
	registro = {"Entrada1": "08:02", "Saida1": "12:00", "Entrada2": "FOLGA", "Saida2": "FOLGA"}
	ops = [o.como_dict() for o in s.op_retirar_justificativa_dia("1", date(2026, 11, 1), "x", grupos=2)]
	vao, puladas = s.sem_apagar_batida(registro, ops)
	assert [o["corpo"]["Coluna"] for o in vao] == ["Entrada2"]
	assert puladas == ["Entrada1=08:02"]
	assert s.sem_apagar_batida(None, ops) == (ops, [])
