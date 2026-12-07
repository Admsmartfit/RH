from hrms_secullum_brasil.engine import escala_gantt as g


def test_janela_cobre_os_turnos_e_o_padrao():
	assert g.janela([]) == (360, 1320)
	assert g.janela([(5 * 60 + 30, 12 * 60), (13 * 60, 23 * 60 + 10)]) == (300, 1440)


def test_barras_em_porcentagem_e_cortadas_na_janela():
	[b] = g.barras([(480, 720)], 360, 1320)
	assert (b["inicio"], b["fim"], b["esquerda"], b["largura"]) == ("08:00", "12:00", 12.5, 25.0)
	assert g.barras([(0, 300)], 360, 1320) == []
	[c] = g.barras([(1300, 1500)], 360, 1320)
	assert c["fim"] == "01:00" and c["largura"] == round(20 * 100 / 960, 2)


def test_ocupacao_por_hora():
	o = g.ocupacao([[(480, 720)], [(600, 780)], []], 480, 840)
	assert [x["pessoas"] for x in o] == [1, 1, 2, 2, 1, 0]
	assert o[0]["hora"] == "08:00"


def test_sem_ninguem_vai_para_a_linha_de_quem_saiu():
	# A 08-12, B 14-18; funcionamento 07-19: 07-08 (abertura → A), 12-14 (A saiu), 18-19 (B saiu)
	r = g.sem_ninguem([[(480, 720)], [(840, 1080)]], 420, 1140, 360, 1320)
	assert [(b["inicio"], b["fim"]) for b in r["por_linha"][0]] == [("07:00", "08:00"), ("12:00", "14:00")]
	assert [(b["inicio"], b["fim"]) for b in r["por_linha"][1]] == [("18:00", "19:00")]
	assert r["avulsas"] == []


def test_pausa_de_quem_volta_nao_e_furo_e_dia_vazio_vai_avulso():
	r = g.sem_ninguem([[(420, 720), (780, 1140)]], 420, 1140, 360, 1320)
	assert r == {"por_linha": {}, "avulsas": []}
	vazio = g.sem_ninguem([[]], 480, 840, 360, 1320)
	assert [(b["inicio"], b["fim"]) for b in vazio["avulsas"]] == [("08:00", "14:00")]
