"""Totais da folha declarada no eSocial, por empresa e competência, para o sistema de gestão
(docs/PRD-envio-sistema-gestao.md). Python puro: só a biblioteca padrão.

Só repassa o que o programa JÁ baixou do eSocial: nunca motivo para consultar o governo (limite de 10 acessos
por dia por CNPJ, divididos com a contabilidade).

- trabalhadores: CPFs com S-1200 vigente na competência;
- liquido: soma do vrLiq dos S-1210 vigentes cujo perRef é a competência (o pagamento da folha de novembro é
  declarado no S-1210 de dezembro, por isso o chamador manda os eventos da competência e da seguinte).
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from hrms_secullum_brasil.engine.auditoria_folha import vigentes

CENTAVO = Decimal("0.01")


@dataclass(frozen=True)
class Totais:
	competencia: str
	trabalhadores: int
	liquido: Decimal
	pagamentos: int
	ultimo_pagamento: date | None

	@property
	def vazio(self) -> bool:
		return not self.trabalhadores and not self.pagamentos


def totais(eventos, competencia: str) -> Totais:
	lista = vigentes(eventos)
	cpfs = {e.cpf for e in lista if e.tipo == "S-1200" and e.competencia == competencia and e.cpf}
	liquido = Decimal(0)
	qtd = 0
	ultimo = None
	for e in lista:
		if e.tipo != "S-1210":
			continue
		for p in e.pagamentos:
			if (p.competencia or e.competencia) != competencia or p.liquido is None:
				continue
			liquido += p.liquido
			qtd += 1
			if p.data and (ultimo is None or p.data > ultimo):
				ultimo = p.data
	return Totais(competencia, len(cpfs), liquido.quantize(CENTAVO, ROUND_HALF_UP), qtd, ultimo)


def competencia_seguinte(competencia: str) -> str:
	ano, mes = map(int, competencia.split("-"))
	return f"{ano + (mes == 12)}-{1 if mes == 12 else mes + 1:02d}"


def payload(cnpj: str, t: Totais, versao: int) -> dict:
	"""Corpo do POST /api/integracao/v1/folhas do sistema de gestão (só totais; sem dados de pessoas)."""
	return {
		"id_externo": f"esocial-{''.join(c for c in cnpj if c.isdigit())}-{t.competencia}",
		"cnpj": "".join(c for c in cnpj if c.isdigit()),
		"competencia": t.competencia,
		"tipo": "mensal",
		"fonte": "esocial",
		"versao": versao,
		"totais": {
			"liquido": float(t.liquido),
			"trabalhadores": t.trabalhadores,
			"pagamentos": t.pagamentos,
			"ultimo_pagamento": t.ultimo_pagamento.isoformat() if t.ultimo_pagamento else None,
		},
	}
