from hrms_secullum_brasil.engine import auditoria_folha as af
from hrms_secullum_brasil.engine import email_contabilidade as ec


def item(regra="CONC-ADM", motivo="", outro=""):
	return ec.ItemEmail(
		"Fulano", "***.456.***-01", regra, af.REGRAS[regra][1], "Admitido em 17/11.", motivo, outro
	)


def test_toda_regra_tem_motivo_ou_generico():
	for regra in af.REGRAS:
		assert ec.motivos_da_regra(regra)
	assert set(ec.MOTIVOS) <= set(af.REGRAS)


def test_escolha_obrigatoria_quando_ha_mais_de_um():
	assert ec.precisa_escolher("CONC-ADM")
	assert ec.erros_da_escolha([item()])
	assert not ec.erros_da_escolha([item(motivo="data_diferente")])
	assert ec.erros_da_escolha([item(motivo=ec.OUTRO)])
	assert not ec.erros_da_escolha([item(motivo=ec.OUTRO, outro="Contrato de experiência")])
	assert not ec.erros_da_escolha([item("ANOM-CONT-01")])


def test_email_formal_sem_cpf_completo():
	assunto, corpo = ec.montar("Empresa X", "2026-11", [item(motivo="data_diferente")], "Maria — DP")
	assert "11/2026" in assunto and "1 ponto" in assunto
	assert corpo.startswith("*** Mensagem enviada pelo Sistema Automático RH ***")
	assert "Prezados," in corpo
	assert assunto.startswith("[Sistema Automático RH]")
	assert "Motivo provável: Data de admissão diferente" in corpo
	assert "Solicitação: Corrigir a data de admissão." in corpo
	assert "Maria — DP" in corpo
	assert "***.456.***-01" in corpo


def test_outro_usa_o_texto_do_rh():
	_a, corpo = ec.montar("X", "2026-11", [item(motivo=ec.OUTRO, outro="Admissão adiada")])
	assert "Motivo provável: Admissão adiada." in corpo
	assert "Departamento Pessoal" in corpo
