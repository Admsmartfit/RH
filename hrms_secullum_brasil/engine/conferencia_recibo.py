"""Fechamento de Ponto x recibo de salário da contabilidade (docs/PRD-conferencia-recibo.md). Python puro.

A rubrica do ponto vai para a folha pelo "Código na folha" do componente (o mesmo de-para da Conferência eSocial);
no recibo, o mesmo código aparece na coluna Cod. O valor do recibo é o Vencimento ou o Desconto da linha.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from hrms_secullum_brasil.engine.recibo_prosoft import Recibo, mesmo_nome

TOLERANCIA = Decimal("0.05")

REGRAS = {
	"REC-SEM-RECIBO": ("erro", "Funcionário com lançamentos do ponto sem recibo de salário"),
	"REC-RUB-AUSENTE": ("erro", "Rubrica do ponto ausente no recibo"),
	"REC-RUB": ("erro", "Valor da rubrica diferente do ponto"),
	"REC-RUB-EXTRA": ("alerta", "Rubrica de ponto no recibo sem vir do Fechamento de Ponto"),
	"REC-SEM-COLAB": ("alerta", "Recibo de alguém que o programa não reconhece"),
	"REC-INTERNO": ("erro", "Conta errada dentro do recibo"),
}


@dataclass(frozen=True)
class ColaboradorRecibo:
	employee: str
	nome: str
	pis: str = ""
	rubricas: dict = field(default_factory=dict)  # código na folha -> Decimal (Fechamento de Ponto)


@dataclass(frozen=True)
class AchadoRecibo:
	regra: str
	employee: str
	nome: str
	descricao: str
	codigo: str = ""
	valor_programa: Decimal | None = None
	valor_recibo: Decimal | None = None

	@property
	def tipo(self) -> str:
		return REGRAS[self.regra][0]


def _br(v) -> str:
	return f"R$ {Decimal(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def casar(colaboradores, recibos) -> tuple[dict, list]:
	"""{employee: Recibo} e os recibos que não casaram. PIS primeiro; depois o nome (sem acento)."""
	livres = list(recibos)
	pares = {}
	for c in colaboradores:
		achado = next((r for r in livres if c.pis and r.pis and c.pis == r.pis), None) or next(
			(r for r in livres if mesmo_nome(r.nome, c.nome)), None
		)
		if achado is not None:
			pares[c.employee] = achado
			livres.remove(achado)
	return pares, livres


def _valores(r: Recibo) -> dict:
	soma: dict = defaultdict(Decimal)
	for li in r.linhas:
		soma[li.codigo] += (li.vencimento or Decimal(0)) + (li.desconto or Decimal(0))
	return soma


def conferir(colaboradores, recibos, codigos_do_ponto=frozenset()) -> list[AchadoRecibo]:
	"""`codigos_do_ponto`: todos os "Código na folha" dos componentes que o Fechamento de Ponto lança."""
	saida = []
	pares, sobra = casar(colaboradores, recibos)
	for r in recibos:
		for problema in r.problemas():
			saida.append(AchadoRecibo("REC-INTERNO", "", r.nome, f"Recibo {r.codigo}: {problema}."))
	for r in sobra:
		saida.append(
			AchadoRecibo(
				"REC-SEM-COLAB", "", r.nome, f"Recibo {r.codigo} ({r.nome}) sem funcionário no programa."
			)
		)
	for c in colaboradores:
		r = pares.get(c.employee)
		if r is None:
			if c.rubricas:
				saida.append(
					AchadoRecibo(
						"REC-SEM-RECIBO",
						c.employee,
						c.nome,
						f"O Fechamento de Ponto mandou {len(c.rubricas)} rubrica(s) e não há recibo de salário.",
					)
				)
			continue
		recibo = _valores(r)
		for codigo, valor in sorted(c.rubricas.items()):
			esperado = abs(Decimal(valor))
			if codigo not in recibo:
				saida.append(
					AchadoRecibo(
						"REC-RUB-AUSENTE",
						c.employee,
						c.nome,
						f"Rubrica {codigo} ({_br(esperado)}) do Fechamento de Ponto não está no recibo.",
						codigo,
						esperado,
						Decimal(0),
					)
				)
			elif abs(recibo[codigo] - esperado) > TOLERANCIA:
				saida.append(
					AchadoRecibo(
						"REC-RUB",
						c.employee,
						c.nome,
						f"Rubrica {codigo}: o ponto mandou {_br(esperado)} e o recibo tem {_br(recibo[codigo])}.",
						codigo,
						esperado,
						recibo[codigo],
					)
				)
		for codigo in sorted(set(recibo) & set(codigos_do_ponto) - set(c.rubricas)):
			descricao = next((li.descricao for li in r.linhas if li.codigo == codigo), "")
			saida.append(
				AchadoRecibo(
					"REC-RUB-EXTRA",
					c.employee,
					c.nome,
					f"Rubrica {codigo} {descricao} ({_br(recibo[codigo])}) está no recibo e o Fechamento de Ponto não "
					"mandou.",
					codigo,
					Decimal(0),
					recibo[codigo],
				)
			)
	return saida


def resumo(achados) -> dict:
	saida = {"erro": 0, "alerta": 0}
	for a in achados:
		saida[a.tipo] += 1
	return saida
