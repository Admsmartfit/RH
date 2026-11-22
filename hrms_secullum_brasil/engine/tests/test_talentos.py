"""Banco de Talentos v2 (engine/talentos.py; docs/PRD-banco-talentos-v2.md)."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from hrms_secullum_brasil.engine import talentos as tl

HOJE = date(2026, 11, 20)  # sexta-feira
CPF = "52998224725"
CNPJ = "11222333000181"


# ------------------------------------------------------------------ funil


def test_etapa_devida_pelos_fatos():
	assert tl.etapa_devida(tl.Candidato()) == tl.TRIAGEM
	assert tl.etapa_devida(tl.Candidato(triagem_liberada=True)) == tl.ENTREVISTA
	assert tl.etapa_devida(tl.Candidato(triagem_liberada=True, aprovado_gerente=True)) == tl.VALIDACAO
	so_rh = tl.Candidato(triagem_liberada=True, aprovado_rh=True)
	assert tl.etapa_devida(so_rh) == tl.ENTREVISTA  # sem o gerente não entra no Banco
	duas = tl.Candidato(triagem_liberada=True, aprovado_gerente=True, aprovado_rh=True)
	assert tl.etapa_devida(duas) == tl.BANCO_ATIVO and tl.pode_receber_ofertas(duas)
	vencido = tl.Candidato(aprovado_gerente=True, aprovado_rh=True, documentos_ok=False)
	assert tl.etapa_devida(vencido) == tl.SUSPENSO and not tl.pode_receber_ofertas(vencido)
	assert (
		tl.etapa_devida(tl.Candidato(recusado=True, aprovado_gerente=True, aprovado_rh=True)) == tl.RECUSADO
	)


def test_triagem_nao_consultado_nunca_reprova():
	assert tl.resultado_da_triagem({}) == tl.NAO_CONSULTADO
	assert tl.resultado_da_triagem({"cnpj": tl.NAO_CONSULTADO}) == tl.NAO_CONSULTADO
	assert tl.resultado_da_triagem({"cnpj": tl.OK, "cref": tl.NAO_CONSULTADO}) == tl.OK
	assert tl.resultado_da_triagem({"cnpj": tl.OK, "cref": tl.ALERTA}) == tl.ALERTA
	assert tl.resultado_da_triagem({"cnpj": tl.GRAVE, "cref": tl.ALERTA}) == tl.GRAVE
	assert tl.triagem_libera({"cnpj": tl.OK})
	assert not tl.triagem_libera({"cnpj": tl.NAO_CONSULTADO})  # o RH decide


def test_recusado_volta_depois_de_90_dias():
	assert tl.pode_recandidatar(None, HOJE) == (True, None)
	pode, quando = tl.pode_recandidatar(date(2026, 9, 1), HOJE)
	assert (pode, quando) == (False, date(2026, 11, 30))
	assert tl.pode_recandidatar(date(2026, 8, 22), HOJE)[0]


# ------------------------------------------------------------------ wizard


def test_passo_1_dados_pessoais():
	ok = {"nome": "Ana", "cpf": CPF, "celular": "27999990000", "email": "ana@x.com", "cep": "29000-000"}
	assert tl.erros_do_passo(1, ok, False, HOJE) == []
	erros = tl.erros_do_passo(1, {"cpf": "123", "celular": "1", "email": "sem-arroba"}, False, HOJE)
	assert len(erros) == 5
	assert tl.erros_do_passo(1, {**ok, "cep": "", "bairro": "Praia do Canto"}, False, HOJE) == []


def test_passo_2_cref_so_para_quem_pede():
	assert tl.erros_do_passo(2, {"cargo": "RECEPCIONISTA"}, False, HOJE) == []
	erros = tl.erros_do_passo(2, {"cargo": "INSTRUTOR"}, True, HOJE)
	assert len(erros) == 4
	vencido = {
		"cargo": "INSTRUTOR",
		"cref_numero": "1",
		"cref_validade": date(2026, 1, 1),
		"foto_cref": "x",
		"modalidades_aula": ["Spinning"],
	}
	assert tl.erros_do_passo(2, vencido, True, HOJE) == ["O CREF está vencido."]
	assert tl.erros_do_passo(2, {}, False, HOJE) == ["Escolha o cargo."]


def test_passo_3_disponibilidade_e_aceite():
	assert tl.erros_do_passo(3, {"turnos": [tl.MANHA], "aceite": 1}, False, HOJE) == []
	assert tl.erros_do_passo(3, {"plantao_total": 1, "aceite": 1}, False, HOJE) == []
	assert len(tl.erros_do_passo(3, {"turnos": ["Madrugada"]}, False, HOJE)) == 2
	assert tl.erros_do_passo(9, {}, False, HOJE) == ["Passo inválido."]


def test_completar_cadastro():
	pj = {"cnpj": CNPJ, "razao_social": "Ana ME", "pix": "chave"}
	assert tl.erros_do_complemento(pj, True, False) == []
	assert len(tl.erros_do_complemento({}, True, True)) == 4
	assert tl.erros_do_complemento({}, False, False) == []  # não é PJ: nada a pedir
	assert (
		tl.erros_do_complemento({**pj, "pix": "", "banco": "1", "agencia": "2", "conta": "3"}, True, False)
		== []
	)


def test_disponibilidade_x_horario_da_vaga():
	segunda_7h = datetime(2026, 11, 23, 7, 0)
	assert tl.disponivel_no_turno([tl.MANHA], False, segunda_7h)
	assert not tl.disponivel_no_turno([tl.TARDE], False, segunda_7h)
	assert tl.disponivel_no_turno([tl.TARDE], False, datetime(2026, 11, 23, 14, 0))
	assert tl.disponivel_no_turno([tl.NOITE], False, datetime(2026, 11, 23, 19, 0))
	sabado = datetime(2026, 11, 21, 9, 0)
	assert tl.disponivel_no_turno([tl.FDS], False, sabado)
	assert not tl.disponivel_no_turno([tl.MANHA], False, sabado)
	assert tl.disponivel_no_turno([], True, sabado)
	assert tl.disponivel_no_turno([tl.VARIADO], False, sabado)


# ------------------------------------------------------------------ estrelas


def test_media_e_aprovacao_do_gerente():
	assert tl.media_das_estrelas([]) is None
	assert tl.media_das_estrelas([5, 4, 4, 3]) == Decimal("4.00")
	assert tl.media_das_estrelas([5, 4, 4]) == Decimal("4.33")
	with pytest.raises(ValueError):
		tl.media_das_estrelas([0, 5])
	notas = dict.fromkeys(tl.CRITERIOS, 3)
	assert "justificativa" in tl.erros_da_aprovacao_do_gerente(notas, True, None)[0]
	assert tl.erros_da_aprovacao_do_gerente(notas, True, "boa indicação") == []
	assert tl.erros_da_aprovacao_do_gerente(dict.fromkeys(tl.CRITERIOS, 4), False, None) == [
		"Confira o checklist de alinhamento."
	]
	assert tl.erros_da_aprovacao_do_gerente({}, True, None)[0].startswith("Dê as estrelas")


# ------------------------------------------------------------------ modalidades e valor


def test_modalidade_bloqueada_e_restrita():
	assert tl.modalidade_bloqueada("INSTRUTOR", ["INSTRUTOR"])
	assert not tl.modalidade_bloqueada("RECEPCIONISTA", ["INSTRUTOR"])
	assert not tl.modalidade_bloqueada(None, ["INSTRUTOR"])
	assert tl.modalidade_visivel(False, False)
	assert not tl.modalidade_visivel(True, False)
	assert tl.modalidade_visivel(True, True)


HORA_AULA = tl.ValorDoCargo(tl.HORA_AULA, Decimal("31.43"))


def test_hora_aula_dia_util_sem_acrescimo():
	inicio = datetime(2026, 11, 23, 8, 0)  # segunda
	assert tl.valor_do_plantao(HORA_AULA, inicio, datetime(2026, 11, 23, 11, 0)) == Decimal("94.29")
	assert tl.quantidade(HORA_AULA, inicio, datetime(2026, 11, 23, 11, 0)) == Decimal(3)


def test_hora_aula_noturno_domingo_e_feriado():
	# segunda 20h-23h: 1 hora noturna (22h-23h) com +20%
	assert tl.valor_do_plantao(HORA_AULA, datetime(2026, 11, 23, 20), datetime(2026, 11, 23, 23)) == Decimal(
		"100.58"
	)
	# domingo 8h-10h: em dobro
	assert tl.valor_do_plantao(HORA_AULA, datetime(2026, 11, 22, 8), datetime(2026, 11, 22, 10)) == Decimal(
		"125.72"
	)
	# domingo 22h-23h: dobro + noturno = 2,2 x valor
	assert tl.valor_do_plantao(HORA_AULA, datetime(2026, 11, 22, 22), datetime(2026, 11, 22, 23)) == Decimal(
		"69.15"
	)
	# feriado numa sexta: em dobro; feriado no domingo não soma duas vezes
	feriado = date(2026, 12, 25)
	assert tl.valor_do_plantao(
		HORA_AULA, datetime(2026, 12, 25, 8), datetime(2026, 12, 25, 9), [feriado]
	) == Decimal("62.86")
	assert tl.valor_do_plantao(
		HORA_AULA, datetime(2026, 11, 22, 8), datetime(2026, 11, 22, 9), [date(2026, 11, 22)]
	) == Decimal("62.86")
	# percentuais editáveis por cargo (ex.: CCT com noturno de 25%)
	cct = tl.ValorDoCargo(tl.HORA_AULA, Decimal("30"), pct_noturno=Decimal(25))
	assert tl.valor_do_plantao(cct, datetime(2026, 11, 23, 4), datetime(2026, 11, 23, 6)) == Decimal("67.50")


def test_hora_aula_so_em_horas_cheias():
	assert tl.horas_cheias(datetime(2026, 11, 23, 8), datetime(2026, 11, 23, 10))
	assert not tl.horas_cheias(datetime(2026, 11, 23, 8), datetime(2026, 11, 23, 10, 30))
	assert not tl.horas_cheias(datetime(2026, 11, 23, 8), datetime(2026, 11, 23, 8))
	with pytest.raises(ValueError):
		tl.valor_do_plantao(HORA_AULA, datetime(2026, 11, 23, 8), datetime(2026, 11, 23, 10, 30))


def test_diaria_e_o_valor_negociado_sem_acrescimo():
	diaria = tl.ValorDoCargo(tl.DIARIA, Decimal("150"))
	domingo_a_noite = (datetime(2026, 11, 22, 18), datetime(2026, 11, 22, 23, 30))
	assert tl.valor_do_plantao(diaria, *domingo_a_noite) == Decimal("150.00")
	assert tl.quantidade(diaria, *domingo_a_noite) == Decimal(1)


def test_padroes_dos_acrescimos_sao_os_da_clt():
	assert (HORA_AULA.pct_domingo, HORA_AULA.pct_feriado, HORA_AULA.pct_noturno) == (100, 100, 20)
	assert tl.e_noturno(22 * 60) and tl.e_noturno(4 * 60 + 59)
	assert not tl.e_noturno(5 * 60) and not tl.e_noturno(21 * 60 + 59)


# ------------------------------------------------------------------ textos


def test_textos_neutros_e_sem_pausa_paga():
	from hrms_secullum_brasil.engine import texto_externo

	quando = datetime(2026, 11, 24, 15, 0)
	textos = [
		tl.texto_convite_entrevista("Ana", "Smart", "L"),
		tl.texto_entrevista_marcada("Ana", quando, "M"),
		tl.texto_lembrete("Ana", quando, "M"),
		tl.texto_completar_cadastro("Ana", "L"),
		tl.texto_aprovado("Ana", "Smart"),
		tl.texto_recusado("Ana"),
	]
	assert "24/11 às 15:00" in textos[1]
	assert all(not texto_externo.tem_texto_proibido(x) for x in textos)
