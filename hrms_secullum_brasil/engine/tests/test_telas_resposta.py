"""Telas da resposta pelo link, caso a caso (análise do administrador de 02/12/2026)."""

from hrms_secullum_brasil.engine import telas_resposta as tr


def test_tela_pela_ocorrencia_mais_estruturante():
	assert tr.tela_do_dia(["atraso", "marcacao_impar"]) == tr.ESQUECIDA
	assert tr.tela_do_dia(["marcacao_duplicada"]) == tr.DUPLICADA
	assert tr.tela_do_dia(["excesso_jornada_nao_autorizada"]) == tr.HORA_EXTRA
	assert tr.tela_do_dia(["falta"]) == tr.FALTA
	assert tr.tela_do_dia(["interjornada"]) == tr.INTERJORNADA
	assert tr.tela_do_dia(["sete_dias_seguidos"]) == tr.GENERICA
	assert not tr.TELAS[tr.INTERJORNADA].responde and not tr.TELAS[tr.INTERJORNADA].opcoes
	assert all(
		t.opcoes[-1].chave == "outro" and not t.pode_contestar for t in tr.TELAS.values() if t.responde
	)
	d = tr.tela_dict(tr.ESQUECIDA)
	assert d["opcoes"][0]["campos"] == ["hora", "motivo"] and "Outro" in d["motivos"]


def test_rotulos_pelo_pareamento_com_duplicada():
	r = tr.rotular(["07:57", "12:02", "13:00", "13:01", "17:03"])
	assert [x["rotulo"] for x in r] == ["Entrada 1", "Saída 1", "Entrada 2", "Duplicada?", "Saída 2"]
	assert tr.faltando(["08:00", "12:00", "13:00"]) == "Saída 2"
	assert tr.faltando(["08:00", "12:00", "13:00", "13:01", "17:00"]) is None


def test_duplicada_acidental_desconsidera_a_segunda():
	p = tr.montar_pedido(tr.DUPLICADA, "acidental", {}, ["07:57", "12:02", "13:00", "13:01", "17:03"])
	assert p.erros == [] and p.horarios == ["07:57", "12:02", "13:00", "17:03"]
	p = tr.montar_pedido(tr.DUPLICADA, "real", {}, ["13:00", "13:01"])
	assert p.erros == ["Preencha a explicação."] and p.horarios is None


def test_esquecida_exige_hora_e_motivo():
	batidas = ["08:00", "12:00", "13:00"]
	p = tr.montar_pedido(
		tr.ESQUECIDA, "informar", {"hora": "17:00", "motivo": "Esquecimento pessoal"}, batidas
	)
	assert p.erros == [] and p.horarios == ["08:00", "12:00", "13:00", "17:00"]
	assert p.explicacao == "Esquecimento pessoal"
	p = tr.montar_pedido(tr.ESQUECIDA, "informar", {"hora": "17:00", "motivo": "Outro"}, batidas)
	assert "Com o motivo Outro, a observação é obrigatória." in p.erros
	p = tr.montar_pedido(tr.ESQUECIDA, "informar", {"hora": "", "motivo": "x"}, batidas)
	assert {"Informe o horário (HH:MM).", "Escolha o motivo."} <= set(p.erros)
	assert "Escolha uma das opções." in tr.montar_pedido(tr.ESQUECIDA, "", {}, batidas).erros


def test_atraso_com_declaracao_ou_particular():
	d = {"de": "14:00", "ate": "15:30", "tipo": tr.DOCUMENTOS_ABONO_HORAS[0], "foto": "data:..."}
	p = tr.montar_pedido(tr.ATRASO, "documento", {"declaracao": d}, ["08:00", "12:00", "13:00", "15:00"])
	assert p.erros == [] and p.abono == ("14:00", "15:30") and p.horarios is None
	p = tr.montar_pedido(tr.ATRASO, "documento", {"declaracao": {"de": "15:00", "ate": "14:00"}}, [])
	assert len(p.erros) == 3
	assert tr.montar_pedido(tr.ATRASO, "particular", {}, []).erros == []


def test_hora_extra_servico_permanencia_e_esquecimento():
	batidas = ["08:25", "12:00", "13:00", "22:40"]
	assert tr.montar_pedido(tr.HORA_EXTRA, "servico", {}, batidas).erros == ["Preencha a explicação."]
	p = tr.montar_pedido(tr.HORA_EXTRA, "permanencia", {"hora": "17:00", "permanencia": True}, batidas)
	assert p.erros == [] and p.horarios == ["08:25", "12:00", "13:00", "17:00"]
	assert p.explicacao.startswith("Declaro para os devidos fins")
	p = tr.montar_pedido(tr.HORA_EXTRA, "permanencia", {"hora": "23:00"}, batidas)
	assert "Marque a declaração de permanência voluntária." in p.erros
	assert "O horário informado tem que ser antes da saída registrada." in p.erros
	assert tr.montar_pedido(tr.HORA_EXTRA, "esqueci", {"hora": "18:00"}, batidas).resumo.startswith(
		"saiu às 18:00"
	)


def test_falta_documento_pessoal_e_esqueci_todas():
	a = {"tipo": "Atestado médico", "dias": 2, "foto": "data:..."}
	p = tr.montar_pedido(tr.FALTA, "documento", {"ausencia": a}, [])
	assert p.erros == [] and p.ausencia == {"tipo": "Atestado médico", "dias": 2}
	assert len(tr.montar_pedido(tr.FALTA, "documento", {"ausencia": {"dias": "x"}}, []).erros) == 3
	assert tr.montar_pedido(tr.FALTA, "pessoal", {"explicacao": "filho doente"}, []).erros == []
	assert tr.montar_pedido(tr.FALTA, "pessoal", {}, []).erros == []  # privacidade: o motivo é opcional
	horas = ["08:00", "12:00", "13:00", "17:00"]
	p = tr.montar_pedido(tr.FALTA, "esqueci_todas", {"horas": horas, "explicacao": "esqueci"}, [])
	assert p.erros == [] and p.horarios == horas
	assert tr.montar_pedido(tr.FALTA, "esqueci_todas", {"horas": horas[:3], "explicacao": "x"}, []).erros


def test_intervalo_chefia_e_engano():
	batidas = ["08:00", "12:00", "12:30", "16:30"]
	assert tr.montar_pedido(tr.INTERVALO, "chefia", {"explicacao": "fila"}, batidas).horarios is None
	p = tr.montar_pedido(tr.INTERVALO, "engano", {"horas": ["12:00", "13:00"]}, batidas)
	assert p.erros == [] and p.horarios == ["08:00", "12:00", "13:00", "16:30"]
	assert tr.montar_pedido(tr.INTERVALO, "engano", {"horas": ["13:00", "12:00"]}, batidas).erros


def test_interjornada_nao_responde_e_generica_pede_explicacao():
	assert tr.montar_pedido(tr.INTERJORNADA, "", {}, []).erros == ["Esta ocorrência não precisa de resposta."]
	assert tr.montar_pedido(tr.GENERICA, "explicar", {"explicacao": "ok"}, []).erros == []
	assert tr.montar_pedido("nao_existe", "explicar", {}, []).erros == ["Preencha a explicação."]
	assert tr.montar_pedido(tr.ESQUECIDA, "informar", {"hora": "25:00", "motivo": "Outro"}, []).erros


def test_medida_preventiva_so_sugere():
	assert tr.medida_sugerida(0) is None
	assert tr.medida_sugerida(1).startswith("1ª ocorrência")
	assert "Reincidência (3" in tr.medida_sugerida(3)


def test_outro_vai_ao_rh_com_o_pedido_escrito():
	assert tr.montar_pedido(tr.DUPLICADA, "outro", {}, []).erros == ["Preencha a explicação."]
	p = tr.montar_pedido(tr.FALTA, "outro", {"explicacao": "trabalhei em outra unidade"}, [])
	assert p.erros == [] and p.para_rh and p.horarios is None and p.resumo.startswith("outro: trabalhei")
