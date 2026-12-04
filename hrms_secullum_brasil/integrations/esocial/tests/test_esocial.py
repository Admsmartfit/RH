from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from lxml import etree

from hrms_secullum_brasil.integrations.esocial import assinatura as a
from hrms_secullum_brasil.integrations.esocial import client as c
from hrms_secullum_brasil.integrations.esocial import eventos as ev
from hrms_secullum_brasil.integrations.esocial import exemplos as ex
from hrms_secullum_brasil.integrations.esocial import xml_seguro as xs
from hrms_secullum_brasil.integrations.esocial.mock import ClienteESocialMock

CPF = "11122233344"


@pytest.fixture(scope="module")
def pfx():
	chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
	nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "EMPRESA FICTICIA:11222333000181")])
	agora = datetime.now(timezone.utc)
	cert = (
		x509.CertificateBuilder()
		.subject_name(nome)
		.issuer_name(nome)
		.public_key(chave.public_key())
		.serial_number(1)
		.not_valid_before(agora - timedelta(days=1))
		.not_valid_after(agora + timedelta(days=365))
		.sign(chave, hashes.SHA256())
	)
	return pkcs12.serialize_key_and_certificates(
		b"teste", chave, cert, None, serialization.BestAvailableEncryption(b"senha")
	)


def test_certificado_abre_com_a_senha_e_recusa_a_errada(pfx):
	cert = a.carregar_pfx(pfx, "senha")
	assert "EMPRESA FICTICIA" in cert.titular and not cert.vencido()
	with pytest.raises(a.CertificadoError):
		a.carregar_pfx(pfx, "errada")


def test_arquivos_pem_temporarios_somem(pfx):
	import os

	cert = a.carregar_pfx(pfx, "senha")
	with a.arquivos_pem(cert) as (pem, chave):
		assert os.path.exists(pem) and os.path.exists(chave)
	assert not os.path.exists(pem) and not os.path.exists(chave)


def test_pedido_assinado_confere_e_adulterado_nao(pfx):
	cert = a.carregar_pfx(pfx, "senha")
	pedido = a.assinar(
		c.pedido_trabalhador("11222333", "111.222.333-44", date(2026, 11, 1), date(2026, 11, 30)), cert
	)
	assert a.conferir(pedido, cert)
	assert xs.texto(pedido, "cpfTrab") == CPF
	xs.primeiro(pedido, "cpfTrab").text = "99999999999"
	assert not a.conferir(pedido, cert)


def test_envelope_soap_leva_o_pedido_dentro_da_operacao(pfx):
	cert = a.carregar_pfx(pfx, "senha")
	corpo = c.envelope("download", a.assinar(c.pedido_download("11222333", ["ID1", "ID2"]), cert))
	raiz = etree.fromstring(corpo)
	assert xs.primeiro(raiz, "SolicitarDownloadEventosPorId") is not None
	assert [n.text for n in xs.todos(raiz, "id")] == ["ID1", "ID2"]


def test_xml_com_entidade_externa_e_recusado():
	with pytest.raises(xs.XmlInvalidoError):
		xs.ler(b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><a>&x;</a>')
	with pytest.raises(xs.XmlInvalidoError):
		xs.ler(b"<a>" + b"x" * (xs.TAMANHO_MAXIMO + 1) + b"</a>")
	with pytest.raises(xs.XmlInvalidoError):
		xs.ler(b"<a>")


# ------------------------------------------------------------------ leitura dos eventos


def test_s1200_rubricas_valores_e_competencia():
	e = ev.ler_evento(
		ex.remuneracao("ID1", CPF, "2026-11", [("1000", "2500.00", None), ("1050", "312.50", "10")])
	)
	assert (e.tipo, e.cpf, e.competencia, e.recibo, e.retificacao) == (
		"S-1200",
		CPF,
		"2026-11",
		"1.1.0000000000000000001",
		False,
	)
	assert [(r.codigo, r.valor, r.quantidade, r.categoria) for r in e.rubricas] == [
		("1000", Decimal("2500.00"), None, "101"),
		("1050", Decimal("312.50"), Decimal("10"), "101"),
	]
	assert e.rubricas[0].estabelecimento == "11222333000181" and e.rubricas[0].ind_apur == "1"


def test_retificacao_guarda_o_recibo_original_e_o_proprio():
	e = ev.ler_evento(
		ex.remuneracao(
			"ID2",
			CPF,
			"2026-10",
			[("1000", "1.00", None)],
			recibo="9.9.9",
			retif="2",
			recibo_original="1.1.1",
		)
	)
	assert e.retificacao and (e.recibo, e.recibo_retificado) == ("9.9.9", "1.1.1")


def test_s1210_s2200_s2206_s2299_s3000():
	p = ev.ler_evento(ex.pagamento("P1", CPF, "2026-11", "2026-12-05", "2100.33", "2.2.2"))
	assert p.tipo == "S-1210" and p.pagamentos[0].liquido == Decimal("2100.33")
	assert p.pagamentos[0].data == date(2026, 12, 5)
	adm = ev.ler_evento(ex.admissao("A1", CPF, "2026-03-02", "1800.00"))
	assert (adm.tipo, adm.data, adm.salario, adm.cargo, adm.carga_semanal) == (
		"S-2200",
		date(2026, 3, 2),
		Decimal("1800.00"),
		"Recepcionista",
		Decimal("44"),
	)
	alt = ev.ler_evento(ex.alteracao("T1", CPF, "2026-09-01", "2000.00", "Coordenador"))
	assert (alt.tipo, alt.data, alt.salario, alt.cargo) == (
		"S-2206",
		date(2026, 9, 1),
		Decimal("2000.00"),
		"Coordenador",
	)
	des = ev.ler_evento(ex.desligamento("D1", CPF, "2026-11-20"))
	assert (des.tipo, des.data, des.motivo) == ("S-2299", date(2026, 11, 20), "02")
	exc = ev.ler_evento(ex.exclusao("X1", "S-1200", "1.1.1", CPF, "2026-10", "3.3.3"))
	assert (exc.tipo, exc.excluido_tipo, exc.excluido_recibo, exc.competencia) == (
		"S-3000",
		"S-1200",
		"1.1.1",
		"2026-10",
	)


def test_afastamento_nunca_le_o_cid():
	conteudo = ex.afastamento("F1", CPF, "2026-11-03", "2026-11-20")
	e = ev.ler_evento(conteudo)
	assert (e.tipo, e.data, e.data_fim, e.motivo) == ("S-2230", date(2026, 11, 3), date(2026, 11, 20), "01")
	assert "Z000" not in repr(e)


def test_evento_desconhecido_vira_none():
	assert ev.ler_evento(b"<eSocial><outro/></eSocial>") is None


# ------------------------------------------------------------------ cliente com transporte de mentira


class Resposta:
	def __init__(self, status: int, conteudo: bytes):
		self.status_code = status
		self.content = conteudo


class Sessao:
	def __init__(self, respostas):
		self.respostas = list(respostas)
		self.pedidos = []

	def post(self, url, data, headers, cert, timeout):
		self.pedidos.append((url, headers["SOAPAction"], data))
		r = self.respostas.pop(0)
		if isinstance(r, Exception):
			raise r
		return r


RESP_IDS = b"""<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><r><eSocial>
<retornoConsultaIdentificadoresEvts><status><cdResposta>200</cdResposta><descResposta>ok</descResposta></status>
<retornoIdentificadoresEvts><identificadoresEvts><identificadorEvt><id>ID1</id><nrRec>1.1.1</nrRec></identificadorEvt>
<identificadorEvt><id>ID2</id><nrRec>1.1.2</nrRec></identificadorEvt></identificadoresEvts></retornoIdentificadoresEvts>
</retornoConsultaIdentificadoresEvts></eSocial></r></s:Body></s:Envelope>"""


def _cliente(pfx, respostas, **cfg):
	sessao = Sessao(respostas)
	chamadas = []
	cli = c.ClienteESocial(
		c.ConfigESocial("11.222.333/0001-81", **cfg),
		a.carregar_pfx(pfx, "senha"),
		sessao=sessao,
		registrar=chamadas.append,
		dormir=lambda _s: None,
	)
	return cli, sessao, chamadas


def test_consulta_trabalhador_le_os_identificadores(pfx):
	cli, sessao, chamadas = _cliente(pfx, [Resposta(200, RESP_IDS)])
	ids = cli.consultar_trabalhador(CPF, date(2026, 11, 1), date(2026, 11, 30))
	assert ids == [c.Identificador("ID1", "1.1.1"), c.Identificador("ID2", "1.1.2")]
	url, acao, corpo = sessao.pedidos[0]
	assert url.startswith(c.AMBIENTES[c.PRODUCAO]) and "Trabalhador" in acao
	assert b"11222333" in corpo and b"Signature" in corpo
	assert chamadas[0].servico == "trabalhador" and chamadas[0].erro is None


def test_resposta_de_erro_do_esocial_e_soap_fault(pfx):
	erro = RESP_IDS.replace(b"<cdResposta>200", b"<cdResposta>402").replace(b">ok<", b">sem permissao<")
	cli, _s, chamadas = _cliente(pfx, [Resposta(200, erro)])
	with pytest.raises(c.ESocialRespostaError) as e:
		cli.consultar_empregador("S-1200", "2026-11")
	assert e.value.codigo == "402"
	falha = b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><s:Fault><faultstring>assinatura invalida</faultstring></s:Fault></s:Body></s:Envelope>'
	cli, sessao, chamadas = _cliente(pfx, [Resposta(500, falha)])
	with pytest.raises(c.ESocialRespostaError, match="assinatura invalida"):
		cli.consultar_empregador("S-1200", "2026-11")
	assert len(sessao.pedidos) == 1 and chamadas[0].erro


def test_retry_em_rede_e_5xx(pfx):
	cli, sessao, chamadas = _cliente(
		pfx, [requests.ConnectionError("x"), Resposta(503, b""), Resposta(200, RESP_IDS)], ambiente=c.RESTRITA
	)
	assert len(cli.consultar_empregador("S-1200", "2026-11")) == 2
	assert len(sessao.pedidos) == 3 and chamadas[0].tentativas == 3
	assert sessao.pedidos[0][0].startswith(c.AMBIENTES[c.RESTRITA])
	cli, _s, _c = _cliente(pfx, [Resposta(503, b"")] * 3)
	with pytest.raises(c.ESocialIndisponivelError):
		cli.consultar_empregador("S-1200", "2026-11")
	cli, _s, _c = _cliente(pfx, [requests.Timeout("t")] * 3)
	with pytest.raises(c.ESocialIndisponivelError):
		cli.consultar_empregador("S-1200", "2026-11")
	cli, _s, _c = _cliente(pfx, [Resposta(403, b"")])
	with pytest.raises(c.ESocialError):
		cli.consultar_empregador("S-1200", "2026-11")
	with pytest.raises(ValueError):
		_cliente(pfx, [], ambiente="outro")


def test_download_em_lotes_de_50_e_evento_dentro_do_retorno(pfx):
	evento = ex.remuneracao("ID1", CPF, "2026-11", [("1000", "10.00", None)])
	resposta = (
		b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><r>'
		b"<status><cdResposta>200</cdResposta></status><arquivos><arquivo><evt>"
		+ evento
		+ b"</evt></arquivo>"
		b"</arquivos></r></s:Body></s:Envelope>"
	)
	texto = (
		b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><r><arquivo><evt><![CDATA['
		+ evento
		+ b"]]></evt></arquivo></r></s:Body></s:Envelope>"
	)
	cli, sessao, _ch = _cliente(pfx, [Resposta(200, resposta), Resposta(200, texto)])
	baixados = cli.baixar([f"ID{i}" for i in range(52)])
	assert len(sessao.pedidos) == 2 and len(baixados) == 2
	assert all(ev.ler_evento(b).id == "ID1" for b in baixados)


def test_mock_filtra_por_cpf_tipo_e_competencia():
	m = ClienteESocialMock(
		[
			ex.remuneracao("R1", CPF, "2026-11", [("1000", "1.00", None)]),
			ex.remuneracao("R2", "99988877766", "2026-10", [("1000", "1.00", None)]),
			ex.admissao("A1", CPF, "2026-03-02", "1800.00"),
		]
	)
	assert [i.id for i in m.consultar_trabalhador(CPF, date(2026, 1, 1), date(2026, 12, 31))] == ["R1", "A1"]
	assert [i.id for i in m.consultar_empregador("S-1200", "2026-11")] == ["R1"]
	assert len(m.baixar(["R1", "NAO"])) == 1


def test_consulta_vazia_406_nao_e_erro_e_pagina_traz_total_e_ultimo(pfx):
	vazio = (
		b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><r>'
		b"<status><cdResposta>406</cdResposta><descResposta>Nao foram encontrados registros</descResposta></status>"
		b"</r></s:Body></s:Envelope>"
	)
	pagina = (
		b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><r>'
		b"<status><cdResposta>201</cdResposta></status><retornoIdentificadoresEvts>"
		b"<qtdeTotEvtsConsulta>51</qtdeTotEvtsConsulta><dhUltimoEvtRetornado>2026-11-20T10:00:00</dhUltimoEvtRetornado>"
		b"</retornoIdentificadoresEvts><identificadoresEvts><identificadorEvt><id>ID9</id><nrRec>9</nrRec>"
		b"</identificadorEvt></identificadoresEvts></r></s:Body></s:Envelope>"
	)
	cli, _s, _ch = _cliente(pfx, [Resposta(200, vazio), Resposta(200, pagina)])
	assert cli.consultar_trabalhador(CPF, date(2026, 11, 1), date(2026, 11, 30)) == []
	p = cli.consultar_trabalhador_pagina(CPF, date(2026, 11, 1), date(2026, 11, 30))
	assert [i.id for i in p.ids] == ["ID9"] and p.total == 51
	assert p.ultimo.isoformat() == "2026-11-20T10:00:00"


def test_limite_do_dia_vira_erro_com_codigo(pfx):
	limite = (
		b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><r>'
		b"<status><cdResposta>405</cdResposta><descResposta>limite esgotado</descResposta></status>"
		b"</r></s:Body></s:Envelope>"
	)
	cli, _s, _ch = _cliente(pfx, [Resposta(200, limite)])
	try:
		cli.consultar_trabalhador_pagina(CPF, date(2026, 11, 1), date(2026, 11, 30))
	except c.ESocialRespostaError as exc:
		assert exc.codigo == "405"
	else:
		raise AssertionError("devia recusar")
