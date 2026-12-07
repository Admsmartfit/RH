from hrms_secullum_brasil.engine import intervalo_horista as ih


def test_intervalo_no_meio_da_jornada():
	assert ih.intervalo_no_meio(16 * 60 + 55, 21 * 60 + 27, 15) == (1143, 1158)  # 19:03 às 19:18
	assert ih.intervalo_no_meio(600, 610, 15) is None
	assert ih.intervalo_no_meio(600, 900, 0) is None
	assert [ih.hhmm(m) for m in ih.intervalo_no_meio(*ih.minutos_em_ordem(["22:00", "02:30"]), 15)] == [
		"00:07",
		"00:22",
	]


def test_minutos_em_ordem_passa_da_meia_noite():
	assert ih.minutos_em_ordem(["16:55", "21:27"]) == [1015, 1287]
	assert ih.minutos_em_ordem(["21:30", "01:10"]) == [1290, 1510]
	assert ih.hhmm(1510) == "01:10"
