"""Cliente de mentira para testes e para o modo de teste da Configuracao eSocial: responde com os eventos
recebidos (XMLs fictícios), sem rede e sem certificado."""

from datetime import date

from hrms_secullum_brasil.integrations.esocial.client import Identificador, Pagina
from hrms_secullum_brasil.integrations.esocial.eventos import ler_evento


class ClienteESocialMock:
	def __init__(self, eventos: list[bytes] | None = None):
		self.eventos: dict[str, bytes] = {}
		self.chamadas: list[tuple] = []
		for conteudo in eventos or []:
			self.adicionar(conteudo)

	def adicionar(self, conteudo: bytes) -> str:
		evento = ler_evento(conteudo)
		self.eventos[evento.id] = conteudo
		return evento.id

	def _lidos(self):
		return [(i, ler_evento(c)) for i, c in self.eventos.items()]

	def consultar_trabalhador(self, cpf: str, inicio: date, fim: date) -> list[Identificador]:
		self.chamadas.append(("trabalhador", cpf, inicio, fim))
		cpf = "".join(c for c in cpf if c.isdigit())
		return [Identificador(i, e.recibo) for i, e in self._lidos() if e.cpf == cpf]

	def consultar_trabalhador_pagina(self, cpf: str, inicio, fim) -> Pagina:
		ids = self.consultar_trabalhador(cpf, inicio, fim)
		return Pagina(ids, len(ids), None)

	def consultar_empregador(self, tipo_evento: str, competencia: str) -> list[Identificador]:
		self.chamadas.append(("empregador", tipo_evento, competencia))
		return [
			Identificador(i, e.recibo)
			for i, e in self._lidos()
			if e.tipo == tipo_evento and (not e.competencia or e.competencia == competencia)
		]

	def baixar(self, ids: list[str]) -> list[bytes]:
		self.chamadas.append(("download", tuple(ids)))
		return [self.eventos[i] for i in ids if i in self.eventos]
