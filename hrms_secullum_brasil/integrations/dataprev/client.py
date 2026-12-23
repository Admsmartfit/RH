"""API "Dados de consignações para empregadores" (Crédito do Trabalhador, manual Dataprev v1.7).

- GET com TLS mútuo (certificado A1 ICP-Brasil da empresa ou de procurador com procuração eletrônica no eCAC);
  sem token nem cadastro. Funciona das 00h às 23h59.
- Consulta pela raiz do CNPJ (8 dígitos): volta matriz e filiais juntas; o estabelecimento quase nunca vem.
- HTTP 412 com o código do apêndice 4.1: LF = nenhum contrato (não é erro); CT = competência ainda não fechada.
Só leitura: nada é averbado nem alterado.
"""

from __future__ import annotations

import ssl
import time
from collections.abc import Callable
from dataclasses import dataclass

import requests
from requests.adapters import HTTPAdapter

from hrms_secullum_brasil.integrations.esocial.assinatura import Certificado, arquivos_pem

PRODUCAO = "producao"
HOMOLOGACAO = "homologacao"
AMBIENTES = {
	PRODUCAO: "https://papiecotrab.dataprev.gov.br",
	HOMOLOGACAO: "https://hapidf-mssl.dataprev.gov.br",
}
CAMINHO = "/credito-trabalhador-empregador/v1.0.0/dados-consignacoes-empregador"
SEM_REGISTROS = "LF"
# O gateway da Dataprev só fala TLS 1.2 com troca de chaves RSA (AES256-GCM-SHA384); o Python 3.10+ não oferece
# essas cifras por padrão e o handshake falha (alerta 40) antes mesmo do certificado. Liberadas só aqui.
CIFRAS = "ECDHE+AESGCM:ECDHE+CHACHA20:AES256-GCM-SHA384:AES128-GCM-SHA256"


def contexto_tls() -> ssl.SSLContext:
	ctx = ssl.create_default_context()
	ctx.minimum_version = ssl.TLSVersion.TLSv1_2
	ctx.set_ciphers(CIFRAS)
	return ctx


class AdaptadorDataprev(HTTPAdapter):
	def init_poolmanager(self, *args, **kwargs):
		kwargs["ssl_context"] = contexto_tls()
		return super().init_poolmanager(*args, **kwargs)


class DataprevError(Exception):
	pass


class DataprevIndisponivelError(DataprevError):
	pass


class DataprevRespostaError(DataprevError):
	def __init__(self, codigo: str, mensagem: str, status: int = 0):
		super().__init__(f"{codigo}: {mensagem}" if codigo else mensagem)
		self.codigo = codigo
		self.mensagem = mensagem
		self.status = status


@dataclass(frozen=True)
class ConfigDataprev:
	cnpj: str
	ambiente: str = PRODUCAO
	timeout: int = 60
	max_tentativas: int = 3
	backoff_inicial: float = 2.0

	@property
	def cnpj_raiz(self) -> str:
		return "".join(c for c in self.cnpj if c.isdigit())[:8]


# frases do apêndice 4.1 do manual: quando o corpo não traz o código num campo conhecido
FRASES = (
	("não encontrou registros", "LF"),
	("nao encontrou registros", "LF"),
	("ainda não foram fechados", "CT"),
	("ainda nao foram fechados", "CT"),
	("competência de consulta está inválida", "CT"),
	("não possui procuração", "PR"),
	("nao possui procuracao", "PR"),
	("serviço suspenso", "OZ"),
	("servico suspenso", "OZ"),
)
CHAVES_CODIGO = ("codigo", "codigomensagem", "code", "codigoretorno", "cod", "codmensagem")
CHAVES_MENSAGEM = ("mensagem", "descricao", "message", "detail", "erro", "error", "msg", "texto")


def _percorrer(valor, saida: list) -> None:
	"""(chave, texto) de todos os campos, em qualquer nível (o gateway às vezes aninha em 'erros'/'mensagens')."""
	if isinstance(valor, dict):
		for k, v in valor.items():
			if isinstance(v, dict | list):
				_percorrer(v, saida)
			elif v not in (None, ""):
				saida.append((str(k).lower(), str(v).strip()))
	elif isinstance(valor, list):
		for v in valor:
			_percorrer(v, saida)


def ler_erro(resposta) -> tuple[str, str]:
	"""(código, mensagem) do corpo de erro (JSON com nomes que variam, aninhado ou texto puro)."""
	texto = (getattr(resposta, "text", "") or "").strip()
	campos: list = []
	try:
		_percorrer(resposta.json(), campos)
	except ValueError:
		pass
	codigo = next((v for k, v in campos if k in CHAVES_CODIGO and len(v) <= 3 and v.isalpha()), "")
	mensagem = next((v for k, v in campos if k in CHAVES_MENSAGEM), "")
	if not codigo and mensagem:
		primeira = mensagem.split()[0].strip(" -:")
		if len(primeira) == 2 and primeira.isalpha() and primeira.isupper():
			codigo = primeira  # "LF - Consulta não encontrou registros"
	if not codigo:
		minusculo = (texto + " " + mensagem).lower()
		codigo = next((c for frase, c in FRASES if frase in minusculo), "")
	return codigo.upper(), mensagem or texto[:300]


def motivo_ssl(exc: Exception) -> str:
	"""O trecho útil do erro de TLS (ex.: '[SSL: SSLV3_ALERT_HANDSHAKE_FAILURE] ...'), sem a URL."""
	texto = str(exc)
	inicio = texto.find("[SSL")
	if inicio >= 0:
		return texto[inicio : texto.find(")", inicio) if ")" in texto[inicio:] else None][:200]
	return texto[-200:]


class ClienteCreditoTrabalhador:
	def __init__(
		self,
		config: ConfigDataprev,
		certificado: Certificado,
		sessao: requests.Session | None = None,
		dormir: Callable[[float], None] = time.sleep,
	):
		if config.ambiente not in AMBIENTES:
			raise ValueError(f"Ambiente desconhecido: {config.ambiente}")
		if len(config.cnpj_raiz) != 8:
			raise ValueError("CNPJ da empresa incompleto.")
		self.config = config
		self.certificado = certificado
		if sessao is None:
			sessao = requests.Session()
			sessao.mount("https://", AdaptadorDataprev())
		self.sessao = sessao
		self.dormir = dormir

	def url(self) -> str:
		return AMBIENTES[self.config.ambiente] + CAMINHO

	def dados_consignacoes(self, competencia_aaaamm: str) -> list[dict]:
		"""Contratos aptos para desconto na competência (AAAAMM). Lista vazia quando não há nenhum (código LF)."""
		parametros = {
			"codigoInscricao": 1,
			"numeroInscricao": self.config.cnpj_raiz,
			"competencia": competencia_aaaamm,
		}
		tentativa = 0
		with arquivos_pem(self.certificado) as cert:
			while True:
				tentativa += 1
				try:
					r = self.sessao.get(
						self.url(),
						params=parametros,
						cert=cert,
						timeout=self.config.timeout,
						headers={"Accept": "application/json"},
					)
				except requests.exceptions.SSLError as exc:
					raise DataprevError(
						"Falha na conexão segura com a Dataprev (certificado da empresa). Detalhe técnico: "
						+ motivo_ssl(exc)
					) from exc
				except (requests.ConnectionError, requests.Timeout) as exc:
					if tentativa >= self.config.max_tentativas:
						raise DataprevIndisponivelError(f"Dataprev fora do ar: {exc}") from exc
				else:
					if r.status_code == 200:
						try:
							corpo = r.json()
						except ValueError as exc:
							raise DataprevError("Resposta da Dataprev não é JSON.") from exc
						return corpo if isinstance(corpo, list) else [corpo] if corpo else []
					if r.status_code == 204:
						return []
					if r.status_code < 500:
						codigo, mensagem = ler_erro(r)
						if codigo == SEM_REGISTROS:
							return []
						if r.status_code in (401, 403) and not codigo:
							codigo = "PR"
						raise DataprevRespostaError(
							codigo, mensagem or f"HTTP {r.status_code}", r.status_code
						)
					if tentativa >= self.config.max_tentativas:
						raise DataprevIndisponivelError(f"Dataprev respondeu HTTP {r.status_code}")
				self.dormir(self.config.backoff_inicial * 2 ** (tentativa - 1))
