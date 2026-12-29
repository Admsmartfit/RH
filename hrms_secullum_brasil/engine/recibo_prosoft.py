"""Leitura do "Recibo de Pagamento de Salário" do Prosoft (o que a contabilidade publica no Nibo).
Python puro: recebe as palavras do PDF com a posição (a extração fica em payroll_handoff/conferencia_recibo.py).

O layout (docs/PRD-conferencia-recibo.md):
- cada página traz duas vias iguais do recibo (uma em cima da outra): a segunda é descartada;
- um recibo pode continuar na página seguinte ("Folha: 1/2" ... "2/2"): as linhas são juntadas pelo código;
- linha = Cod, Descrição, Referência, Vencimentos, Descontos. Só a posição diz em que coluna está o número,
  pelo X do cabeçalho de cada coluna;
- não há CPF: o funcionário vem com o código da contabilidade, o nome e às vezes o PIS.
- o texto pode perder acentos na extração (vira "\\ufffd"): a comparação de nomes trata isso (`mesmo_nome`).
"""

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal

TOLERANCIA = Decimal("0.05")
_NUM = re.compile(r"^-?\d{1,3}(\.\d{3})*,\d{2}$")
_FUNC = re.compile(r"^(\d{6,})\s*-\s*(.+)$")
_PER = re.compile(r"(\d{2})/(\d{2})/(\d{4})\s*A\s*(\d{2})/(\d{2})/(\d{4})")
_FOLHA = re.compile(r"^(\d+)/(\d+)$")


@dataclass(frozen=True)
class Palavra:
	pagina: int
	x: float
	y: float  # cresce para cima (coordenada do PDF)
	texto: str


@dataclass(frozen=True)
class Linha:
	codigo: str
	descricao: str
	referencia: Decimal | None
	vencimento: Decimal | None
	desconto: Decimal | None


@dataclass
class Recibo:
	codigo: str  # código do funcionário na contabilidade
	nome: str
	competencia: str = ""  # AAAA-MM (fim do período)
	pis: str = ""
	cnpj: str = ""
	linhas: list = field(default_factory=list)
	total_vencimentos: Decimal | None = None
	total_descontos: Decimal | None = None
	liquido: Decimal | None = None
	bases: dict = field(
		default_factory=dict
	)  # salario_base, base_inss, base_fgts, fgts_mes, base_irrf, faixa_irrf
	observacao: str = ""  # ex.: "Em férias de ..."

	def problemas(self) -> list[str]:
		"""Conferência interna do próprio recibo (soma das linhas e líquido)."""
		saida = []
		v = sum((li.vencimento or Decimal(0) for li in self.linhas), Decimal(0))
		d = sum((li.desconto or Decimal(0) for li in self.linhas), Decimal(0))
		if self.total_vencimentos is not None and abs(v - self.total_vencimentos) > TOLERANCIA:
			saida.append(f"soma dos vencimentos {v} difere do total {self.total_vencimentos}")
		if self.total_descontos is not None and abs(d - self.total_descontos) > TOLERANCIA:
			saida.append(f"soma dos descontos {d} difere do total {self.total_descontos}")
		if (
			None not in (self.total_vencimentos, self.total_descontos, self.liquido)
			and abs(self.total_vencimentos - self.total_descontos - self.liquido) > TOLERANCIA
		):
			saida.append("líquido diferente de vencimentos menos descontos")
		return saida


def numero(texto: str) -> Decimal | None:
	t = (texto or "").strip()
	return Decimal(t.replace(".", "").replace(",", ".")) if _NUM.match(t) else None


def _sem_acento(texto: str) -> str:
	return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def _normal(nome: str) -> str:
	return re.sub(r"\s+", " ", _sem_acento(nome or "").upper()).strip()


def mesmo_nome(nome_recibo: str, nome_programa: str) -> bool:
	"""Igual sem acento e sem diferença de maiúsculas; letra perdida na extração (\\ufffd) vale qualquer uma."""
	padrao = "".join("." if c == "\ufffd" else re.escape(c) for c in _normal(nome_recibo))
	return bool(padrao) and re.fullmatch(padrao, _normal(nome_programa)) is not None


def _blocos(palavras: list[Palavra]) -> list[list[Palavra]]:
	"""Um bloco por via de recibo: do título "RECIBO DE PAGAMENTO" até o próximo título da página."""
	saida = []
	for pagina in sorted({p.pagina for p in palavras}):
		da_pagina = [p for p in palavras if p.pagina == pagina]
		titulos = sorted({p.y for p in da_pagina if "RECIBO DE PAGAMENTO" in _normal(p.texto)}, reverse=True)
		for i, topo in enumerate(titulos):
			fundo = titulos[i + 1] if i + 1 < len(titulos) else float("-inf")
			saida.append([p for p in da_pagina if fundo < p.y <= topo + 30])
	return saida


def _linhas_por_y(bloco: list[Palavra], tolerancia: float = 2.5) -> list[list[Palavra]]:
	linhas: list[list[Palavra]] = []
	for p in sorted(bloco, key=lambda p: (-p.y, p.x)):
		if linhas and abs(linhas[-1][0].y - p.y) <= tolerancia:
			linhas[-1].append(p)
		else:
			linhas.append([p])
	return [sorted(li, key=lambda p: p.x) for li in linhas]


_BASES = ("salario_base", "base_inss", "base_fgts", "fgts_mes", "base_irrf", "faixa_irrf")


def _bases(linha: list[Palavra]) -> dict:
	"""A linha de baixo (Salário Base, Sal.Contr.INSS, Base FGTS, FGTS do Mês, Base IRRF, Faixa IRRF): seis números
	juntos, à esquerda (o texto "DECLARO..." da lateral pode cair na mesma altura)."""
	numeros = [t for p in linha for t in p.texto.split() if p.x < 300]
	if len(numeros) == 6 and all(numero(t) is not None for t in numeros):
		return dict(zip(_BASES, (numero(t) for t in numeros), strict=True))
	return {}


def _ler_bloco(bloco: list[Palavra]) -> tuple[Recibo, str] | None:
	linhas = _linhas_por_y(bloco)
	texto = [" ".join(p.texto for p in li) for li in linhas]
	cab = next((li for li in linhas if any(_normal(p.texto).startswith("REFER") for p in li)), None)
	func = next((m for t in texto if (m := _FUNC.match(t.strip()))), None)
	if cab is None or func is None:
		return None
	x_ref = min(p.x for p in cab if _normal(p.texto).startswith("REFER"))
	x_ven = min(p.x for p in cab if _normal(p.texto).startswith("VENCIMENTO"))
	x_des = min(p.x for p in cab if _normal(p.texto).startswith("DESCONTO"))
	nome = re.split(r"\s{2,}| \d+ \d+\.\d", func.group(2))[0].strip()
	r = Recibo(codigo=func.group(1).lstrip("0") or "0", nome=nome)
	folha = ""
	for t in texto:
		if m := _PER.search(t):
			r.competencia = f"{m.group(6)}-{m.group(5)}"
		if m := re.search(r"CNPJ:\s*([\d./-]+)", t):
			r.cnpj = re.sub(r"\D", "", m.group(1))
		if m := re.search(r"PIS/CI:\s*([\d.-]+)", t):
			r.pis = re.sub(r"\D", "", m.group(1))
		if m := re.search(r"Folha:\s*(\d+/\d+)", t):
			folha = m.group(1)
		if t.strip().startswith("Em f"):
			r.observacao = t.strip()
	y_cab = cab[0].y
	for li in linhas:
		if li[0].y >= y_cab - 1:
			continue
		primeiro = li[0].texto.strip()
		if primeiro.isdigit() and len(li) >= 2 and li[0].x < x_ref and not _NUM.match(li[1].texto):
			desc = " ".join(p.texto for p in li[1:] if p.x < x_ref - 5).strip()
			ref = ven = dsc = None
			for p in li[1:]:
				n = numero(p.texto)
				if n is None or p.x < x_ref - 25:
					continue
				if p.x < x_ven:
					ref = n
				elif p.x < x_des:
					ven = n
				elif p.x < x_des + 70:
					dsc = n
			if ven is not None or dsc is not None:
				r.linhas.append(Linha(primeiro, desc, ref, ven, dsc))
		elif any(_normal(p.texto).startswith("VALOR L") for p in li):
			nums = [numero(p.texto) for p in li if numero(p.texto) is not None]
			r.liquido = nums[-1] if nums else None
		elif bases := _bases(li):
			r.bases = bases
		else:
			nums = [n for p in li if p.x >= x_ven - 5 and (n := numero(p.texto)) is not None]
			if len(nums) == 2 and r.total_vencimentos is None:
				r.total_vencimentos, r.total_descontos = nums
	return r, folha


def ler(palavras: list[Palavra]) -> list[Recibo]:
	"""Recibos do PDF, um por funcionário (vias repetidas descartadas, continuação juntada)."""
	por_codigo: dict[str, Recibo] = {}
	vistas: set = set()
	for bloco in _blocos(palavras):
		lido = _ler_bloco(bloco)
		if lido is None:
			continue
		r, folha = lido
		chave = (r.codigo, folha, tuple(r.linhas))
		if chave in vistas:  # segunda via
			continue
		vistas.add(chave)
		atual = por_codigo.get(r.codigo)
		if atual is None:
			por_codigo[r.codigo] = r
			continue
		atual.linhas.extend(r.linhas)  # continuação ("Folha: 2/2")
		for campo in ("total_vencimentos", "total_descontos", "liquido"):
			if getattr(r, campo) is not None:
				setattr(atual, campo, getattr(r, campo))
		atual.bases = r.bases or atual.bases
	return list(por_codigo.values())
