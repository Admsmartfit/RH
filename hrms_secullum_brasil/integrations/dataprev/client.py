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


def ler_erro(resposta) -> tuple[str, str]:
	"""(código, mensagem) do corpo de erro; o gateway devolve JSON com 'codigo'/'mensagem' (nomes variam)."""
	try:
		corpo = resposta.json()
	except ValueError:
		return "", (resposta.text or "")[:300]
	if isinstance(corpo, list) and corpo:
		corpo = corpo[0]
	if not isinstance(corpo, dict):
		return "", str(corpo)[:300]
	codigo = ""
	for chave in ("codigo", "codigoMensagem", "code", "codigoRetorno"):
		if corpo.get(chave):
			codigo = str(corpo[chave]).strip()
			break
	mensagem = ""
	for chave in ("mensagem", "descricao", "message", "detail", "erro"):
		if corpo.get(chave):
			mensagem = str(corpo[chave]).strip()
			break
	if not codigo and mensagem[:3].rstrip(" -:").isalpha() and len(mensagem.split()[0].strip(" -:")) == 2:
		codigo = mensagem.split()[0].strip(" -:")  # "LF - Consulta não encontrou registros"
	return codigo.upper(), mensagem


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
