"""API "Dados de consignações para empregadores" (Crédito do Trabalhador, manual Dataprev v1.7).

- GET com TLS mútuo (certificado A1 ICP-Brasil da empresa ou de procurador com procuração eletrônica no eCAC);
  sem token nem cadastro. Funciona das 00h às 23h59.
- Consulta pela raiz do CNPJ (8 dígitos): volta matriz e filiais juntas; o estabelecimento quase nunca vem.
- HTTP 412 com o código do apêndice 4.1: LF = nenhum contrato (não é erro); CT = competência ainda não fechada.
Só leitura: nada é averbado nem alterado.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

import requests

from hrms_secullum_brasil.integrations.esocial.assinatura import Certificado, arquivos_pem

PRODUCAO = "producao"
HOMOLOGACAO = "homologacao"
AMBIENTES = {
	PRODUCAO: "https://papiecotrab.dataprev.gov.br",
	HOMOLOGACAO: "https://hapidf-mssl.dataprev.gov.br",
}
CAMINHO = "/credito-trabalhador-empregador/v1.0.0/dados-consignacoes-empregador"
SEM_REGISTROS = "LF"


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
		self.sessao = sessao or requests.Session()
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
						"A Dataprev recusou o certificado (confira se é o A1 da empresa e se está na validade)."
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
