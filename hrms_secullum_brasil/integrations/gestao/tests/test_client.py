"""Cliente do sistema de gestão (docs/PRD-envio-sistema-gestao.md)."""

import pytest
import requests

from hrms_secullum_brasil.integrations.gestao.client import ConfigGestao, GestaoClient, GestaoError

CONFIG = ConfigGestao("https://gestao.exemplo/", "cc_abc_segredo", "id.access", "segredo-cf")


class Resposta:
	def __init__(self, status, corpo=None, texto=""):
		self.status_code, self._corpo, self.text = status, corpo, texto

	def json(self):
		if self._corpo is None:
			raise ValueError
		return self._corpo


class Sessao:
	def __init__(self, resposta=None, erro=None):
		self.resposta, self.erro, self.chamadas = resposta, erro, []

	def request(self, metodo, url, **kwargs):
		self.chamadas.append((metodo, url, kwargs))
		if self.erro:
			raise self.erro
		return self.resposta


def test_envia_as_duas_trancas():
	s = Sessao(Resposta(200, {"ok": True, "programa": "RH"}))
	assert GestaoClient(CONFIG, s).status()["programa"] == "RH"
	metodo, url, kw = s.chamadas[0]
	assert url == "https://gestao.exemplo/api/integracao/v1/status"
	assert kw["headers"]["Authorization"] == "Bearer cc_abc_segredo"
	assert kw["headers"]["CF-Access-Client-Id"] == "id.access"
	assert kw["allow_redirects"] is False


def test_erros_viram_mensagem():
	with pytest.raises(GestaoError, match="erros da folha"):
		GestaoClient(CONFIG, Sessao(Resposta(400, {"detail": {"erros": ["erros da folha"]}}))).enviar_folha(
			{}
		)
	with pytest.raises(GestaoError, match="token de serviço"):
		GestaoClient(CONFIG, Sessao(Resposta(302))).status()
	with pytest.raises(GestaoError, match="Sem resposta"):
		GestaoClient(CONFIG, Sessao(erro=requests.ConnectionError())).status()
	with pytest.raises(GestaoError, match="https"):
		GestaoClient(ConfigGestao("http://gestao.exemplo", "cc_x"))


def test_id_da_folha_vai_codificado():
	s = Sessao(Resposta(200, {}))
	GestaoClient(CONFIG, s).conferencia("esocial-1-2026-11|3")
	assert s.chamadas[0][1].endswith("/folhas/esocial-1-2026-11%7C3/conferencia")


def test_lista_e_baixa_documentos():
	s = Sessao(Resposta(200, {"documentos": [{"id": "d/1", "tipo": "folha"}]}))
	c = GestaoClient(CONFIG, s)
	assert c.listar_documentos("2030-11") == [{"id": "d/1", "tipo": "folha"}]
	assert s.chamadas[0][1].endswith("/v1/documentos?competencia=2030-11&tipo=folha")
	r = Resposta(200)
	r.content = b"%PDF-1.4"
	s.resposta = r
	assert c.baixar_documento("d/1") == b"%PDF-1.4"
	assert s.chamadas[1][1].endswith("/v1/documentos/d%2F1/arquivo")
	s.resposta = Resposta(403)
	with pytest.raises(GestaoError, match="403"):
		c.baixar_documento("d/1")
