"""Cliente do sistema de gestão (porta de integração v1). Python puro: só a biblioteca padrão e requests.

Duas trancas em todo pedido: o token de serviço do Cloudflare Access (CF-Access-Client-Id/Secret) e a chave do
sistema de gestão (Authorization: Bearer cc_...). Os segredos vêm da Configuracao Sistema Gestao (Password).
"""

from dataclasses import dataclass
from urllib.parse import quote

import requests


class GestaoError(Exception):
	"""Falha ao falar com o sistema de gestão: rede, tempo esgotado ou resposta de erro."""


@dataclass(frozen=True)
class ConfigGestao:
	url: str
	chave: str
	cf_client_id: str = ""
	cf_client_secret: str = ""
	timeout: int = 30


class GestaoClient:
	def __init__(self, config: ConfigGestao, session=None):
		if not (config.url and config.chave):
			raise GestaoError("Configure o endereço e a chave do sistema de gestão.")
		if not config.url.startswith("https://") and not config.url.startswith("http://localhost"):
			raise GestaoError("O endereço do sistema de gestão precisa começar com https://.")
		self.config = config
		self._session = session or requests.Session()

	def _headers(self) -> dict:
		h = {"Authorization": f"Bearer {self.config.chave}", "Accept": "application/json"}
		if self.config.cf_client_id:
			h["CF-Access-Client-Id"] = self.config.cf_client_id
			h["CF-Access-Client-Secret"] = self.config.cf_client_secret
		return h

	def _resposta(self, metodo: str, rota: str, corpo: dict | None = None):
		url = f"{self.config.url.rstrip('/')}{rota}"
		try:
			resp = self._session.request(
				metodo,
				url,
				json=corpo,
				headers=self._headers(),
				timeout=self.config.timeout,
				allow_redirects=False,
			)
		except requests.RequestException as exc:
			raise GestaoError(f"Sem resposta do sistema de gestão: {exc.__class__.__name__}") from exc
		if resp.status_code in (301, 302, 303, 307, 308):
			raise GestaoError("O Cloudflare pediu login: confira o token de serviço (Client ID e Secret).")
		return resp

	def _pedir(self, metodo: str, rota: str, corpo: dict | None = None) -> dict:
		resp = self._resposta(metodo, rota, corpo)
		try:
			dados = resp.json()
		except ValueError:
			dados = {}
		if resp.status_code >= 400:
			detalhe = dados.get("detail") if isinstance(dados, dict) else None
			if isinstance(detalhe, dict):
				detalhe = "; ".join(detalhe.get("erros") or []) or str(detalhe)
			raise GestaoError(f"Sistema de gestão respondeu {resp.status_code}: {detalhe or resp.text[:200]}")
		return dados if isinstance(dados, dict) else {}

	def status(self) -> dict:
		return self._pedir("GET", "/api/integracao/v1/status")

	def enviar_folha(self, corpo: dict) -> dict:
		return self._pedir("POST", "/api/integracao/v1/folhas", corpo)

	def conferencia(self, folha_id: str) -> dict:
		return self._pedir("GET", f"/api/integracao/v1/folhas/{quote(folha_id, safe='')}/conferencia")

	def listar_documentos(self, competencia: str, tipo: str = "folha") -> list[dict]:
		"""Documentos do Nibo da competência (permissão documentos:ler), só das academias da chave."""
		rota = f"/api/integracao/v1/documentos?competencia={quote(competencia)}&tipo={quote(tipo)}"
		return self._pedir("GET", rota).get("documentos") or []

	def baixar_documento(self, doc_id: str) -> bytes:
		resp = self._resposta("GET", f"/api/integracao/v1/documentos/{quote(doc_id, safe='')}/arquivo")
		if resp.status_code >= 400:
			raise GestaoError(f"Sistema de gestão respondeu {resp.status_code} ao baixar o documento.")
		return resp.content
