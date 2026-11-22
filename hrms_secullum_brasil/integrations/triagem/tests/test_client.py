"""Cliente da triagem do Banco de Talentos (integrations/triagem/client.py)."""

import pytest
import requests

from hrms_secullum_brasil.integrations.triagem import client as tr


class Resposta:
	def __init__(self, status, corpo=None, quebrado=False):
		self.status_code = status
		self._corpo = corpo
		self._quebrado = quebrado

	def json(self):
		if self._quebrado:
			raise ValueError("não é JSON")
		return self._corpo


class Sessao:
	def __init__(self, resposta=None, erro=None):
		self.resposta, self.erro, self.chamadas = resposta, erro, []

	def post(self, url, json, headers, timeout):
		self.chamadas.append((url, json, headers, timeout))
		if self.erro:
			raise self.erro
		return self.resposta


PEDIDO = tr.Pedido(cpf="52998224725", cnpj="11222333000181", cref="1-G/ES")


def test_consulta_e_normaliza_os_itens():
	sessao = Sessao(
		Resposta(
			200,
			{
				"itens": {"cpf": "OK", "cnpj": "Grave", "cref": "talvez"},
				"detalhes": {"cnpj": "Baixada", "x": 1},
			},
		)
	)
	r = tr.TriagemClient("https://triagem/", "segredo", sessao=sessao).consultar(PEDIDO)
	assert r.itens == {"cpf": "OK", "cnpj": "Grave", "cref": tr.NAO_CONSULTADO}
	assert r.detalhes == {"cnpj": "Baixada"}
	url, corpo, headers, _t = sessao.chamadas[0]
	assert url == "https://triagem/consultar"
	assert headers["Authorization"] == "Bearer segredo"
	assert corpo["antecedentes"] is False


def test_so_os_itens_pedidos():
	so_cpf = tr.Pedido(cpf="1")
	assert tr.ler_resposta(
		{"itens": {"cpf": "OK", "cnpj": "Grave", "antecedentes": "Grave"}}, so_cpf
	).itens == {"cpf": "OK"}
	com_antecedentes = tr.Pedido(cpf="1", antecedentes=True)
	assert tr.ler_resposta({}, com_antecedentes).itens == {
		"cpf": tr.NAO_CONSULTADO,
		"antecedentes": tr.NAO_CONSULTADO,
	}


@pytest.mark.parametrize(
	("sessao", "mensagem"),
	[
		(Sessao(erro=requests.ConnectionError()), "fora do ar"),
		(Sessao(Resposta(500)), "500"),
		(Sessao(Resposta(200, quebrado=True)), "inválida"),
	],
)
def test_erros_viram_triagem_error(sessao, mensagem):
	with pytest.raises(tr.TriagemError, match=mensagem):
		tr.TriagemClient("https://triagem", "t", sessao=sessao).consultar(PEDIDO)


def test_sem_endereco_e_mock():
	with pytest.raises(tr.TriagemError):
		tr.TriagemClient("", "t")
	mock = tr.MockTriagemClient({"52998224725": {"cnpj": "Alerta"}})
	assert mock.consultar(PEDIDO).itens == {"cpf": "OK", "cnpj": "Alerta", "cref": "OK"}
	assert mock.pedidos == [PEDIDO]
	assert isinstance(tr.TriagemClient("https://x", "t").sessao, requests.Session)
