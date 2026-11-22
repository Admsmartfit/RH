"""Cliente do serviço externo de triagem do Banco de Talentos (docs/PRD-banco-talentos-v2.md, RF-02). Python puro
(biblioteca padrão + requests): nenhum import de frappe.

**Contrato** (o serviço ainda vai ser pesquisado ou desenvolvido pelo RH):

- ``POST {url}/consultar`` com ``Authorization: Bearer <token>`` e o corpo::

        {
            "cpf": "52998224725",
            "nascimento": "1990-05-01",
            "cnpj": "11222333000181" | null,
            "cref": "012345-G/ES" | null,
            "antecedentes": false,
        }

- resposta 200::

        {
            "itens": {"cpf": "OK", "cnpj": "Alerta", "cref": "Grave", "antecedentes": "Não consultado"},
            "detalhes": {"cnpj": "Baixada em 01/02/2026"},
        }

Os valores de cada item: OK, Alerta, Grave ou Não consultado. O programa guarda só os itens e um texto curto por item
(nunca a resposta bruta). Item que o serviço não devolveu vira "Não consultado".
"""

from dataclasses import dataclass, field

import requests

ITENS = ("cpf", "cnpj", "cref", "antecedentes")
VALORES = ("OK", "Alerta", "Grave", "Não consultado")
NAO_CONSULTADO = "Não consultado"


class TriagemError(Exception):
	pass


@dataclass(frozen=True)
class Pedido:
	cpf: str
	nascimento: str | None = None
	cnpj: str | None = None
	cref: str | None = None
	antecedentes: bool = False

	def corpo(self) -> dict:
		return {
			"cpf": self.cpf,
			"nascimento": self.nascimento,
			"cnpj": self.cnpj,
			"cref": self.cref,
			"antecedentes": self.antecedentes,
		}


@dataclass(frozen=True)
class Resultado:
	itens: dict[str, str]
	detalhes: dict[str, str] = field(default_factory=dict)


def ler_resposta(dados: dict, pedido: Pedido) -> Resultado:
	"""Normaliza a resposta: só os itens conhecidos, valores conhecidos; o que não veio (ou não foi pedido) fica
	"Não consultado". Antecedentes só aparece se foi pedido."""
	brutos = (dados or {}).get("itens") or {}
	itens = {}
	for item in ITENS:
		if item == "antecedentes" and not pedido.antecedentes:
			continue
		if item == "cnpj" and not pedido.cnpj:
			continue
		if item == "cref" and not pedido.cref:
			continue
		valor = brutos.get(item)
		itens[item] = valor if valor in VALORES else NAO_CONSULTADO
	detalhes = {k: str(v)[:200] for k, v in ((dados or {}).get("detalhes") or {}).items() if k in itens}
	return Resultado(itens, detalhes)


class TriagemClient:
	def __init__(self, url: str, token: str, timeout: int = 30, sessao=None):
		if not url:
			raise TriagemError("Endereço do serviço de triagem não configurado.")
		self.url = url.rstrip("/")
		self.token = token or ""
		self.timeout = timeout
		self.sessao = sessao or requests.Session()

	def consultar(self, pedido: Pedido) -> Resultado:
		try:
			r = self.sessao.post(
				f"{self.url}/consultar",
				json=pedido.corpo(),
				headers={"Authorization": f"Bearer {self.token}"},
				timeout=self.timeout,
			)
		except requests.RequestException as erro:
			raise TriagemError(f"Serviço de triagem fora do ar: {erro.__class__.__name__}") from erro
		if r.status_code != 200:
			raise TriagemError(f"Serviço de triagem respondeu {r.status_code}.")
		try:
			dados = r.json()
		except ValueError as erro:
			raise TriagemError("Resposta inválida do serviço de triagem.") from erro
		return ler_resposta(dados, pedido)


class MockTriagemClient:
	"""Modo de teste: tudo OK, menos os CPFs e CNPJs listados em `alertas` (item → valor)."""

	def __init__(self, respostas: dict[str, dict[str, str]] | None = None):
		self.respostas = respostas or {}
		self.pedidos: list[Pedido] = []

	def consultar(self, pedido: Pedido) -> Resultado:
		self.pedidos.append(pedido)
		itens = {"cpf": "OK", "cnpj": "OK", "cref": "OK", "antecedentes": "OK"}
		itens.update(self.respostas.get(pedido.cpf, {}))
		return ler_resposta({"itens": itens}, pedido)
