from hrms_secullum_brasil.engine import perfis_acesso as pa


def test_rh_ganha_rh_ponto_e_saude():
	m = pa.mudanca(pa.RH, {"Employee"})
	assert m.dar == {"RH Ponto", "RH Saúde", "HR User"}
	assert not m.tirar and not m.geral and m.unidades == ()


def test_trocar_de_rh_para_gerente_geral_tira_o_rh():
	m = pa.mudanca(pa.GERENTE_GERAL, {"RH Ponto", "RH Saúde", "HR User", "System Manager"})
	assert m.dar == {"Gestor Ponto"}
	assert m.tirar == {"RH Ponto", "RH Saúde", "HR User"}
	assert m.geral


def test_socio_so_leitura_sem_cid():
	m = pa.mudanca(pa.SOCIO, set())
	assert pa.PAPEL_SOCIO in m.dar and "RH Saúde" not in m.dar


def test_sem_acesso_tira_so_os_papeis_da_tela():
	m = pa.mudanca(pa.SEM_ACESSO, {"Gestor Ponto", "System Manager", "Colaborador"})
	assert m.tirar == {"Gestor Ponto"} and not m.dar


def test_gerente_de_unidade_exige_unidade():
	assert pa.erros(pa.GERENTE_UNIDADE, [])
	assert not pa.erros(pa.GERENTE_UNIDADE, ["Unidade A"])
	assert pa.erros("Dono", [])
	assert pa.mudanca(pa.GERENTE_UNIDADE, set(), ["B", "A", "A"]).unidades == ("A", "B")


def test_perfil_atual():
	assert pa.perfil_atual({"Sócio", "RH Ponto"}, False, []) == pa.SOCIO
	assert pa.perfil_atual({"RH Ponto"}, False, []) == pa.RH
	assert pa.perfil_atual({"Gestor Ponto"}, True, []) == pa.GERENTE_GERAL
	assert pa.perfil_atual({"Gestor Ponto"}, False, ["A"]) == pa.GERENTE_UNIDADE
	assert pa.perfil_atual({"Gestor Ponto"}, False, []) == "Personalizado"
	assert pa.perfil_atual({"System Manager"}, False, []) == pa.SEM_ACESSO
