"""RPA do autônomo pessoa física (docs/PRD-rpa-autonomos.md). Python puro: quem gera RPA, tabela fiscal, INSS com
teto e outros vínculos, ISS, IRRF com a redução da Lei 15.270/2025, líquido com o ajuste do RPA anterior, competência,
aviso de habitualidade e as linhas da exportação para a contabilidade.

- Nenhum valor legal fica fixo aqui: os números vêm da `TabelaFiscal` (o administrador cadastra o que a contabilidade
  passa). Sem tabela completa, `faltas_da_tabela` diz o que falta e o RPA não sai da Prévia.
- INSS: competência = mês da prestação do serviço (RH, 27/11/2026). IRRF: regime de caixa (mês do pagamento).
- Dinheiro em Decimal, arredondado ao centavo com ROUND_HALF_UP no fim de cada imposto.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal(0)
CENTAVO = Decimal("0.01")
CEM = Decimal(100)

PREVIA, AGUARDANDO, PAGO, CANCELADO, ESTORNADO = (
	"Prévia",
	"Aguardando pagamento",
	"Pago",
	"Cancelado",
	"Estornado",
)
SITUACOES = (PREVIA, AGUARDANDO, PAGO, CANCELADO, ESTORNADO)
VALEM = (AGUARDANDO, PAGO)  # entram na soma do mês (estimativa); na baixa, só os Pagos
LIMITE_RPAS_PADRAO = 8  # RH, 27/11/2026 (D-9)
LIMITE_PLANTOES_PADRAO = 20
JANELA_HABITUALIDADE_DIAS = 90
LEMBRETE_DIAS = 3  # RH, 27/11/2026 (D-4): um lembrete da confirmação do recebimento


def d(valor) -> Decimal:
	if valor is None or valor == "":
		return ZERO
	return valor if isinstance(valor, Decimal) else Decimal(str(valor))


def arred(valor: Decimal) -> Decimal:
	return d(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)


# ------------------------------------------------------------------ quem gera RPA


def gera_rpa(clt: bool, exige_cnpj: bool) -> bool:
	"""Só o autônomo pessoa física (modalidade sem CLT e sem CNPJ: a Informal) recebe RPA. ME/MEI emitem NFS-e."""
	return not clt and not exige_cnpj


def exige_nfse(clt: bool, exige_cnpj: bool) -> bool:
	return not clt and exige_cnpj


def competencia(dia: date) -> str:
	"""Mês da prestação do serviço: '2026-11'."""
	return f"{dia.year:04d}-{dia.month:02d}"


def por_competencia(plantoes: list[tuple[str, date]]) -> dict[str, list[str]]:
	"""Plantões (nome, dia) → {competência: [nomes]}: um RPA só junta plantões do mesmo mês."""
	saida: dict[str, list[str]] = defaultdict(list)
	for nome, dia in sorted(plantoes, key=lambda x: (x[1], x[0])):
		saida[competencia(dia)].append(nome)
	return dict(saida)


# ------------------------------------------------------------------ tabela fiscal


@dataclass(frozen=True)
class FaixaIR:
	ate: Decimal | None  # None = acima da última faixa
	aliquota: Decimal  # %
	deducao: Decimal  # parcela a deduzir


@dataclass(frozen=True)
class TabelaFiscal:
	pct_inss: Decimal | None = None
	teto_inss: Decimal | None = None
	pct_iss: Decimal | None = None
	faixas_ir: tuple[FaixaIR, ...] = ()
	deducao_dependente: Decimal | None = None
	desconto_simplificado: Decimal | None = None
	# Lei 15.270/2025 (redução mensal): até `reducao_isento_ate` o imposto zera; até `reducao_ate`, a redução é
	# `reducao_constante - reducao_fator x rendimento` (nunca maior que o imposto)
	reducao_isento_ate: Decimal | None = None
	reducao_ate: Decimal | None = None
	reducao_constante: Decimal | None = None
	reducao_fator: Decimal | None = None


def faltas_da_tabela(t: TabelaFiscal | None) -> list[str]:
	"""O que falta para calcular. Vazio = a tabela serve."""
	if t is None:
		return ["tabela fiscal do autônomo vigente"]
	faltas = []
	obrigatorios = (
		("pct_inss", "% do INSS"),
		("teto_inss", "teto do INSS"),
		("pct_iss", "% do ISS"),
		("deducao_dependente", "dedução por dependente do IR"),
		("desconto_simplificado", "desconto simplificado do IR"),
		("reducao_isento_ate", "redução do IR (isento até)"),
		("reducao_ate", "redução do IR (redução até)"),
		("reducao_constante", "redução do IR (constante)"),
		("reducao_fator", "redução do IR (fator)"),
	)
	for campo, nome in obrigatorios:
		if getattr(t, campo) is None:
			faltas.append(nome)
	if not t.faixas_ir:
		faltas.append("faixas da tabela do IR")
	elif t.faixas_ir[-1].ate is not None:
		faltas.append("última faixa do IR (sem limite)")
	return faltas


# ------------------------------------------------------------------ impostos


def inss_do_rpa(
	bruto_rpa: Decimal,
	bruto_antes: Decimal,
	inss_antes: Decimal,
	outros_remuneracao: Decimal,
	t: TabelaFiscal,
) -> Decimal:
	"""11% (plano simplificado) até o teto na competência. Outros vínculos declarados ocupam o teto primeiro; o RPA
	desconta só o que falta do mês (os RPAs anteriores da mesma competência já descontaram `inss_antes`)."""
	disponivel = max(ZERO, d(t.teto_inss) - d(outros_remuneracao))
	devido = arred(min(d(bruto_antes) + d(bruto_rpa), disponivel) * d(t.pct_inss) / CEM)
	return max(ZERO, devido - d(inss_antes))


def iss_do_rpa(bruto_rpa: Decimal, aliquota: Decimal, isento: bool) -> Decimal:
	"""Retido quando o prestador não tem inscrição municipal no município da unidade."""
	return ZERO if isento else arred(d(bruto_rpa) * d(aliquota) / CEM)


def imposto_da_tabela(base: Decimal, faixas: tuple[FaixaIR, ...]) -> Decimal:
	if base <= 0:
		return ZERO
	for f in faixas:
		if f.ate is None or base <= f.ate:
			return max(ZERO, base * f.aliquota / CEM - f.deducao)
	return ZERO


def reducao(rendimento: Decimal, imposto: Decimal, t: TabelaFiscal) -> Decimal:
	if imposto <= 0:
		return ZERO
	if rendimento <= d(t.reducao_isento_ate):
		return imposto
	if rendimento <= d(t.reducao_ate):
		return min(imposto, max(ZERO, d(t.reducao_constante) - d(t.reducao_fator) * rendimento))
	return ZERO


def ir_do_mes(rendimento: Decimal, inss_mes: Decimal, dependentes: int, t: TabelaFiscal) -> Decimal:
	"""IR do mês sobre tudo o que a empresa pagou ao CPF (regime de caixa). Vale o maior entre as deduções legais
	(INSS + dependentes) e o desconto simplificado. Depois, a redução da Lei 15.270/2025."""
	rendimento = d(rendimento)
	deducoes = d(inss_mes) + d(t.deducao_dependente) * max(int(dependentes or 0), 0)
	base = rendimento - max(deducoes, d(t.desconto_simplificado))
	imposto = imposto_da_tabela(base, t.faixas_ir)
	return arred(max(ZERO, imposto - reducao(rendimento, imposto, t)))


def irrf_do_rpa(
	bruto_rpa: Decimal,
	inss_rpa: Decimal,
	rendimento_antes: Decimal,
	inss_antes: Decimal,
	irrf_antes: Decimal,
	dependentes: int,
	t: TabelaFiscal,
) -> Decimal:
	total = ir_do_mes(d(rendimento_antes) + d(bruto_rpa), d(inss_antes) + d(inss_rpa), dependentes, t)
	return max(ZERO, total - d(irrf_antes))


# ------------------------------------------------------------------ RPA


@dataclass(frozen=True)
class Contexto:
	"""O que já houve com o CPF na empresa (sem o RPA calculado)."""

	bruto_competencia: Decimal = ZERO  # RPAs da mesma competência (INSS)
	inss_competencia: Decimal = ZERO
	outros_remuneracao: Decimal = ZERO  # declaração de outros vínculos da competência
	rendimento_caixa: Decimal = ZERO  # RPAs pagos no mês do pagamento (IRRF)
	inss_caixa: Decimal = ZERO
	irrf_caixa: Decimal = ZERO
	dependentes: int = 0
	ajuste_anterior: Decimal = (
		ZERO  # diferença de RPA anterior (+ a empresa deve; - o prestador recebeu a mais)
	)


@dataclass(frozen=True)
class Resultado:
	bruto: Decimal
	inss: Decimal
	iss: Decimal
	irrf: Decimal
	ajuste_anterior: Decimal  # o que foi usado neste RPA
	ajuste_restante: Decimal  # o que continua pendente (só quando o desconto passaria do líquido)
	liquido: Decimal
	inss_empresa: Decimal
	memoria: dict = field(default_factory=dict)

	@property
	def custo_total(self) -> Decimal:
		return self.bruto + self.inss_empresa


def calcular(
	bruto: Decimal,
	ctx: Contexto,
	t: TabelaFiscal,
	*,
	isento_iss: bool,
	pct_iss: Decimal | None = None,
	pct_empresa: Decimal = Decimal(20),
) -> Resultado:
	"""Cálculo completo de um RPA. `pct_iss` = exceção do município (senão o da tabela)."""
	faltas = faltas_da_tabela(t)
	if faltas:
		raise ValueError("Tabela fiscal incompleta: " + ", ".join(faltas))
	bruto = arred(bruto)
	inss = inss_do_rpa(bruto, ctx.bruto_competencia, ctx.inss_competencia, ctx.outros_remuneracao, t)
	aliquota_iss = d(pct_iss) if pct_iss is not None else d(t.pct_iss)
	iss = iss_do_rpa(bruto, aliquota_iss, isento_iss)
	irrf = irrf_do_rpa(bruto, inss, ctx.rendimento_caixa, ctx.inss_caixa, ctx.irrf_caixa, ctx.dependentes, t)
	antes_do_ajuste = bruto - inss - iss - irrf
	ajuste = arred(ctx.ajuste_anterior)
	usado = ajuste if antes_do_ajuste + ajuste >= 0 else -antes_do_ajuste
	liquido = arred(antes_do_ajuste + usado)
	inss_empresa = arred(bruto * d(pct_empresa) / CEM)
	memoria = {
		"bruto": str(bruto),
		"inss": {
			"pct": str(t.pct_inss),
			"teto": str(t.teto_inss),
			"bruto_competencia_antes": str(arred(ctx.bruto_competencia)),
			"inss_competencia_antes": str(arred(ctx.inss_competencia)),
			"outros_vinculos": str(arred(ctx.outros_remuneracao)),
			"retido": str(inss),
		},
		"iss": {"aliquota": str(aliquota_iss), "isento": isento_iss, "retido": str(iss)},
		"irrf": {
			"rendimento_mes_antes": str(arred(ctx.rendimento_caixa)),
			"inss_mes_antes": str(arred(ctx.inss_caixa)),
			"irrf_mes_antes": str(arred(ctx.irrf_caixa)),
			"dependentes": int(ctx.dependentes or 0),
			"retido": str(irrf),
		},
		"ajuste_anterior": str(usado),
		"liquido": str(liquido),
		"inss_empresa": {"pct": str(pct_empresa), "valor": str(inss_empresa)},
	}
	return Resultado(
		bruto=bruto,
		inss=inss,
		iss=iss,
		irrf=irrf,
		ajuste_anterior=usado,
		ajuste_restante=arred(ajuste - usado),
		liquido=liquido,
		inss_empresa=inss_empresa,
		memoria=memoria,
	)


def diferenca(liquido_devido: Decimal, valor_pago: Decimal) -> Decimal:
	"""Na baixa (RH, 27/11/2026, D-3): o PIX saiu com o valor programado; a diferença fica para o próximo RPA.
	Positiva = a empresa ainda deve ao prestador; negativa = ele recebeu a mais."""
	return arred(d(liquido_devido) - d(valor_pago))


# ------------------------------------------------------------------ avisos


def aviso_habitualidade(
	rpas: int,
	plantoes: int,
	limite_rpas: int = LIMITE_RPAS_PADRAO,
	limite_plantoes: int = LIMITE_PLANTOES_PADRAO,
) -> str | None:
	"""RPA frequente para o mesmo CPF é prova de vínculo de emprego: avisa, não bloqueia."""
	partes = []
	if limite_rpas and rpas >= limite_rpas:
		partes.append(f"{rpas} RPAs")
	if limite_plantoes and plantoes >= limite_plantoes:
		partes.append(f"{plantoes} plantões")
	if not partes:
		return None
	return (
		f"Atenção: {' e '.join(partes)} nos últimos {JANELA_HABITUALIDADE_DIAS} dias para a mesma pessoa. "
		"Pagamento frequente por RPA pode caracterizar vínculo de emprego."
	)


def precisa_lembrete(pago_em: date | None, confirmado: bool, lembrado: bool, hoje: date) -> bool:
	return (
		bool(pago_em) and not confirmado and not lembrado and hoje >= pago_em + timedelta(days=LEMBRETE_DIAS)
	)


def ano_sem_tabela(hoje: date, vigencias: list[date]) -> int | None:
	"""Em dezembro, se nenhuma tabela começa no ano seguinte (até 1º de janeiro), devolve o ano que falta."""
	if hoje.month != 12:
		return None
	proximo = hoje.year + 1
	if any(v.year == proximo and v <= date(proximo, 1, 1) for v in vigencias):
		return None
	return proximo


# ------------------------------------------------------------------ exportação para a contabilidade

COLUNAS_CPF = (
	("cpf", "CPF"),
	("nome", "Nome"),
	("data_nascimento", "Data de nascimento"),
	("nis", "NIS/PIS"),
	("cbo", "CBO"),
	("categoria", "Categoria eSocial"),
	("competencia", "Competência (serviço)"),
	("datas_pagamento", "Data(s) de pagamento"),
	("bruto", "Bruto"),
	("base_inss", "Base do INSS"),
	("inss", "INSS retido"),
	("outros_remuneracao", "Outros vínculos (remuneração)"),
	("outros_inss", "Outros vínculos (INSS)"),
	("irrf", "IRRF"),
	("dependentes", "Dependentes"),
	("iss", "ISS retido"),
	("municipio_iss", "Município do ISS"),
	("ajustes", "Ajustes de RPA anterior"),
	("liquido", "Líquido pago"),
	("inss_empresa", "INSS da empresa"),
	("rpas", "RPAs"),
	("falta", "Falta"),
)
CATEGORIA_AUTONOMO = "701"


def linhas_por_cpf(rpas: list[dict]) -> list[dict]:
	"""Uma linha por CPF (somas dos RPAs Pagos da competência). Cada RPA: cpf, nome, data_nascimento, nis, cbo,
	competencia, data_pagamento, bruto, inss, irrf, iss, municipio_iss, ajuste_anterior, valor_pago, inss_empresa,
	numero, outros_remuneracao, outros_inss, dependentes."""
	grupos: dict[str, list[dict]] = defaultdict(list)
	for r in rpas:
		grupos[r["cpf"]].append(r)
	saida = []
	for cpf, lista in sorted(grupos.items(), key=lambda x: x[1][0]["nome"]):
		p = lista[0]
		falta = [
			nome
			for chave, nome in (("data_nascimento", "data de nascimento"), ("cbo", "CBO"))
			if not p.get(chave)
		]
		soma = {
			k: sum((d(r.get(k)) for r in lista), ZERO)
			for k in ("bruto", "inss", "irrf", "iss", "inss_empresa")
		}
		saida.append(
			{
				"cpf": cpf,
				"nome": p["nome"],
				"data_nascimento": p.get("data_nascimento"),
				"nis": p.get("nis") or "",
				"cbo": p.get("cbo") or "",
				"categoria": CATEGORIA_AUTONOMO,
				"competencia": p["competencia"],
				"datas_pagamento": sorted({r["data_pagamento"] for r in lista if r.get("data_pagamento")}),
				**soma,
				"base_inss": soma["bruto"],
				"outros_remuneracao": d(p.get("outros_remuneracao")),
				"outros_inss": d(p.get("outros_inss")),
				"dependentes": int(p.get("dependentes") or 0),
				"municipio_iss": ", ".join(sorted({r.get("municipio_iss") or "" for r in lista} - {""})),
				"ajustes": sum((d(r.get("ajuste_anterior")) for r in lista), ZERO),
				"liquido": sum((d(r.get("valor_pago")) for r in lista), ZERO),
				"rpas": ", ".join(str(r["numero"]) for r in lista if r.get("numero")),
				"falta": ", ".join(falta),
			}
		)
	return saida


def iss_por_municipio(rpas: list[dict]) -> list[dict]:
	grupos: dict[str, dict] = {}
	for r in rpas:
		m = r.get("municipio_iss") or "—"
		g = grupos.setdefault(m, {"municipio": m, "base": ZERO, "iss": ZERO, "rpas": 0})
		if d(r.get("iss")) > 0:
			g["base"] += d(r.get("bruto"))
			g["iss"] += d(r.get("iss"))
			g["rpas"] += 1
	return [g for _m, g in sorted(grupos.items()) if g["rpas"]]


def numero_br(valor) -> str:
	"""1234.5 → '1234,50' (CSV para o Excel brasileiro e os sistemas contábeis)."""
	return f"{arred(d(valor)):.2f}".replace(".", ",")


def data_br(valor) -> str:
	if not valor:
		return ""
	if isinstance(valor, str):
		ano, mes, dia = valor[:10].split("-")
		return f"{dia}/{mes}/{ano}"
	return valor.strftime("%d/%m/%Y")


def celula_csv(chave: str, valor) -> str:
	if chave in (
		"bruto",
		"base_inss",
		"inss",
		"outros_remuneracao",
		"outros_inss",
		"irrf",
		"iss",
		"ajustes",
		"liquido",
		"inss_empresa",
	):
		return numero_br(valor)
	if chave == "data_nascimento":
		return data_br(valor)
	if chave == "datas_pagamento":
		return " ".join(data_br(x) for x in valor)
	if chave == "cpf":
		return "".join(c for c in str(valor or "") if c.isdigit())
	return str(valor if valor is not None else "")
