import json
from datetime import datetime, timedelta, timezone

import pytest
import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

from hrms_secullum_brasil.integrations.dataprev import client as c
from hrms_secullum_brasil.integrations.dataprev.mock import ClienteCreditoTrabalhadorMock, contrato_exemplo
from hrms_secullum_brasil.integrations.esocial import assinatura as a


@pytest.fixture(scope="module")
def cert():
	chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
	nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "EMPRESA FICTICIA:11222333000181")])
	agora = datetime.now(timezone.utc)
	crt = (
		x509.CertificateBuilder()
		.subject_name(nome)
		.issuer_name(nome)
		.public_key(chave.public_key())
		.serial_number(1)
		.not_valid_before(agora - timedelta(days=1))
		.not_valid_after(agora + timedelta(days=365))
		.sign(chave, hashes.SHA256())
	)
	pfx = pkcs12.serialize_key_and_certificates(
		b"t", chave, crt, None, serialization.BestAvailableEncryption(b"s")
	)
	return a.carregar_pfx(pfx, "s")


class Resposta:
	def __init__(self, status, corpo):
		self.status_code = status
		self.text = corpo if isinstance(corpo, str) else json.dumps(corpo)

	def json(self):
		return json.loads(self.text)


class Sessao:
	def __init__(self, respostas):
		self.respostas = list(respostas)
		self.pedidos = []

	def get(self, url, params, cert, timeout, headers):
		self.pedidos.append((url, dict(params), cert))
		r = self.respostas.pop(0)
		if isinstance(r, Exception):
			raise r
		return r


def _cli(cert, respostas, **cfg):
	s = Sessao(respostas)
	return c.ClienteCreditoTrabalhador(
		c.ConfigDataprev("11.222.333/0001-81", **cfg), cert, s, dormir=lambda _: None
	), s


def test_consulta_pela_raiz_do_cnpj_com_certificado(cert):
	cli, s = _cli(cert, [Resposta(200, [contrato_exemplo("12345678909", "C1", "350.00")])])
	dados = cli.dados_consignacoes("202612")
	url, params, pem = s.pedidos[0]
	assert (
		url
		== "https://papiecotrab.dataprev.gov.br/credito-trabalhador-empregador/v1.0.0/dados-consignacoes-empregador"
	)
	assert params == {"codigoInscricao": 1, "numeroInscricao": "11222333", "competencia": "202612"}
	assert pem and len(pem) == 2  # cert + chave no TLS mútuo
	assert dados[0]["contrato"] == "C1"


def test_homologacao_tem_outro_endereco(cert):
	cli, s = _cli(cert, [Resposta(200, [])], ambiente=c.HOMOLOGACAO)
	assert cli.dados_consignacoes("202612") == []
	assert s.pedidos[0][0].startswith("https://hapidf-mssl.dataprev.gov.br/")


def test_lf_e_lista_vazia_e_nao_erro(cert):
	cli, _ = _cli(cert, [Resposta(412, {"codigo": "LF", "mensagem": "Consulta não encontrou registros"})])
	assert cli.dados_consignacoes("202612") == []


def test_codigo_dentro_da_mensagem(cert):
	cli, _ = _cli(cert, [Resposta(412, {"mensagem": "LF - Consulta não encontrou registros"})])
	assert cli.dados_consignacoes("202612") == []


def test_competencia_nao_fechada_e_procuracao_viram_erro_com_codigo(cert):
	cli, _ = _cli(cert, [Resposta(412, {"codigo": "CT", "mensagem": "não fechada"}), Resposta(403, "")])
	with pytest.raises(c.DataprevRespostaError) as e:
		cli.dados_consignacoes("202612")
	assert e.value.codigo == "CT"
	with pytest.raises(c.DataprevRespostaError) as e:
		cli.dados_consignacoes("202612")
	assert e.value.codigo == "PR"


def test_fora_do_ar_tenta_de_novo_e_desiste(cert):
	cli, s = _cli(cert, [requests.ConnectionError("x"), Resposta(503, ""), Resposta(200, [])])
	assert cli.dados_consignacoes("202612") == []
	assert len(s.pedidos) == 3
	cli, _ = _cli(cert, [Resposta(502, "")] * 3)
	with pytest.raises(c.DataprevIndisponivelError):
		cli.dados_consignacoes("202612")


def test_certificado_recusado(cert):
	cli, _ = _cli(cert, [requests.exceptions.SSLError("handshake")])
	with pytest.raises(c.DataprevError, match="certificado"):
		cli.dados_consignacoes("202612")


def test_cnpj_incompleto_e_ambiente_desconhecido(cert):
	with pytest.raises(ValueError):
		c.ClienteCreditoTrabalhador(c.ConfigDataprev("123"), cert)
	with pytest.raises(ValueError):
		c.ClienteCreditoTrabalhador(c.ConfigDataprev("11222333000181", ambiente="x"), cert)


def test_mock():
	m = ClienteCreditoTrabalhadorMock({"202612": [contrato_exemplo("1", "C", "1")], "202611": "OZ"})
	assert len(m.dados_consignacoes("202612")) == 1
	with pytest.raises(c.DataprevRespostaError):
		m.dados_consignacoes("202611")
	assert m.dados_consignacoes("202610") == []


def test_contexto_oferece_a_cifra_rsa_da_dataprev(cert):
	nomes = {x["name"] for x in c.contexto_tls().get_ciphers()}
	assert "AES256-GCM-SHA384" in nomes
	cli = c.ClienteCreditoTrabalhador(c.ConfigDataprev("11222333000181"), cert)
	assert isinstance(cli.sessao.get_adapter("https://papiecotrab.dataprev.gov.br"), c.AdaptadorDataprev)


@pytest.mark.parametrize(
	"corpo",
	[
		{"erros": [{"codigo": "LF", "mensagem": "Consulta não encontrou registros"}]},
		{"message": "Consulta não encontrou registros"},
		"Consulta nao encontrou registros",
	],
)
def test_lf_em_outros_formatos(cert, corpo):
	cli, _ = _cli(cert, [Resposta(412, corpo)])
	assert cli.dados_consignacoes("202612") == []


def test_412_desconhecido_mostra_o_texto(cert):
	cli, _ = _cli(cert, [Resposta(412, {"fault": {"description": "algo novo"}})])
	with pytest.raises(c.DataprevRespostaError, match="algo novo"):
		cli.dados_consignacoes("202612")
