"""Consignados do Crédito do Trabalhador para a contabilidade (docs/prd_consignados_mensais_para_contabilidade.md).

Regra pura: leitura do retorno da API da Dataprev ("Dados de consignações para empregadores", manual v1.7) e do
arquivo do Portal Emprega Brasil, parcela da competência, situação do colaborador, comparação com o mês anterior,
agrupamento por empresa e linhas da planilha. O programa não calcula margem, INSS ou IRRF: só leva os contratos
ao contador.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# A competência do Crédito do Trabalhador fecha no dia 20; do dia 21 ao 25 a Dataprev libera os contratos aptos
# para desconto (manual v1.7, 5.7.1).
DIA_LIBERACAO = 21

AVISO_ANTES_DO_DIA_21 = (
	"Atenção: o lote oficial do Crédito do Trabalhador é liberado pela Dataprev a partir do dia 21 de cada mês. "
	"Uma consulta feita antes disso pode não trazer os contratos averbados nos últimos dias."
)

# códigos de retorno (manual v1.7, 4.1)
MENSAGENS = {
	"CT": "A competência ainda não foi fechada pela Dataprev (os contratos saem a partir do dia 21).",
	"LF": "Consulta realizada com sucesso: nenhum empréstimo consignado para descontar nesta competência.",
	"PR": "O certificado não é da empresa nem tem procuração eletrônica do empregador (eCAC: 00137, 00142 ou 88888).",
	"SJ": "O CNPJ da empresa está com o dígito verificador inválido.",
	"SP": "O CNPJ da empresa não é válido para a consulta.",
	"SQ": "CPF com dígito verificador inválido.",
	"OZ": "O serviço da Dataprev está suspenso no momento. Tente mais tarde ou importe o arquivo do portal.",
	"TA": "Trabalhador não encontrado com o CPF informado.",
}

DESLIGADO, AFASTADO, FERIAS, SEM_CADASTRO = "Desligado", "Afastado", "Férias", "Sem cadastro no Ponto"
NOVO, VALOR_MUDOU = "Novo", "Valor mudou"

CENTAVO = Decimal("0.01")


def dinheiro(valor) -> Decimal:
	if valor in (None, ""):
		return Decimal("0.00")
	if isinstance(valor, Decimal):
		d = valor
	else:
		texto = str(valor).strip().replace("R$", "").replace(" ", "")
		if "," in texto:  # "1.234,56" (planilha brasileira)
			texto = texto.replace(".", "").replace(",", ".")
		try:
			d = Decimal(texto)
		except InvalidOperation as exc:
			raise ValueError(f"Valor inválido: {valor!r}") from exc
	return d.quantize(CENTAVO, rounding=ROUND_HALF_UP)


def so_digitos(valor) -> str:
	return "".join(c for c in str(valor or "") if c.isdigit())


def formatar_cpf(cpf: str) -> str:
	c = so_digitos(cpf).zfill(11)
	return f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}"


def formatar_cnpj(cnpj: str) -> str:
	c = so_digitos(cnpj)
	if len(c) != 14:
		return c
	return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"


def raiz_cnpj(cnpj: str) -> str:
	return so_digitos(cnpj)[:8]


def brl(valor) -> str:
	texto = f"{dinheiro(valor):,.2f}"
	return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


# ------------------------------------------------------------------ competência


def competencia_iso(valor) -> str:
	"""'2026-12', '202612', '12/2026' ou date → '2026-12'."""
	if isinstance(valor, date):
		return f"{valor.year:04d}-{valor.month:02d}"
	texto = str(valor or "").strip()
	digitos = so_digitos(texto)
	if "/" in texto and len(digitos) == 6:  # mm/aaaa
		mes, ano = int(digitos[:2]), int(digitos[2:])
	elif len(digitos) == 6:  # aaaamm ou aaaa-mm
		ano, mes = int(digitos[:4]), int(digitos[4:])
	else:
		raise ValueError(f"Competência inválida: {valor!r}")
	if not 1 <= mes <= 12 or ano < 2000:
		raise ValueError(f"Competência inválida: {valor!r}")
	return f"{ano:04d}-{mes:02d}"


def competencia_api(competencia: str) -> str:
	return competencia_iso(competencia).replace("-", "")


def competencia_br(competencia: str) -> str:
	ano, mes = competencia_iso(competencia).split("-")
	return f"{mes}/{ano}"


def _meses(competencia: str) -> int:
	ano, mes = competencia_iso(competencia).split("-")
	return int(ano) * 12 + int(mes) - 1


def mes_anterior(competencia: str) -> str:
	n = _meses(competencia) - 1
	return f"{n // 12:04d}-{n % 12 + 1:02d}"


def competencia_sugerida(hoje: date) -> str:
	"""A partir do dia 21 o lote do mês já saiu; antes disso, o do mês anterior é o último fechado."""
	atual = competencia_iso(hoje)
	return atual if hoje.day >= DIA_LIBERACAO else mes_anterior(atual)


def antes_da_liberacao(competencia: str, hoje: date) -> bool:
	return competencia_iso(competencia) == competencia_iso(hoje) and hoje.day < DIA_LIBERACAO


def limites(competencia: str) -> tuple[date, date]:
	ano, mes = (int(x) for x in competencia_iso(competencia).split("-"))
	prox = date(ano + (mes == 12), mes % 12 + 1, 1)
	return date(ano, mes, 1), date.fromordinal(prox.toordinal() - 1)


# ------------------------------------------------------------------ contrato


@dataclass(frozen=True)
class Contrato:
	cpf: str
	contrato: str
	codigo_banco: str
	nome_banco: str
	valor_parcela: Decimal
	nome: str = ""
	matricula: str = ""
	cnpj_empregador: str = ""
	cnpj_estabelecimento: str = ""
	total_parcelas: int = 0
	numero_parcela: int = 0
	inicio_desconto: str = ""  # aaaa-mm
	fim_desconto: str = ""
	valor_emprestimo: Decimal = Decimal("0.00")
	categoria: str = ""

	@property
	def chave(self) -> tuple[str, str]:
		return (self.cpf, self.contrato)

	@property
	def banco(self) -> str:
		return (
			f"{self.codigo_banco} - {self.nome_banco}".strip(" -") if self.nome_banco else self.codigo_banco
		)

	@property
	def parcela(self) -> str:
		if not self.total_parcelas:
			return ""
		return (
			f"{self.numero_parcela:02d}/{self.total_parcelas:02d}"
			if self.numero_parcela
			else f"?/{self.total_parcelas:02d}"
		)


def parcela_da_competencia(competencia: str, inicio_desconto: str, total: int) -> int:
	"""Número da parcela descontada na competência (a API não traz: conta os meses desde o início do desconto)."""
	if not inicio_desconto:
		return 0
	n = _meses(competencia) - _meses(inicio_desconto) + 1
	if n < 1:
		return 0
	return min(n, total) if total else n


def _valor(d: dict, *nomes, padrao=""):
	"""Lê um campo por vários nomes: 'ifConcessora.codigo' no JSON aninhado ou a coluna achatada da planilha."""
	for nome in nomes:
		if nome in d and d[nome] not in (None, ""):
			return d[nome]
		atual = d
		for parte in nome.split("."):
			if not isinstance(atual, dict) or parte not in atual:
				atual = None
				break
			atual = atual[parte]
		if atual not in (None, ""):
			return atual
	return padrao


def _comp_ou_vazio(valor) -> str:
	try:
		return competencia_iso(valor) if valor else ""
	except ValueError:
		return ""


def _inteiro(valor) -> int:
	try:
		return int(str(valor).strip() or 0)
	except ValueError:
		return 0


def ler_contrato(d: dict, competencia: str) -> Contrato:
	"""Uma linha do retorno da API ou do arquivo do portal → Contrato (campos do manual v1.7, 3.1.3)."""
	cpf = so_digitos(_valor(d, "cpf", "cpfTrabalhador", "CPF", "CPF do Trabalhador")).zfill(11)
	contrato = str(_valor(d, "contrato", "numeroContrato", "nrDoc", "Contrato", "Número do Contrato")).strip()
	if not so_digitos(cpf).strip("0") or not contrato:
		raise ValueError("Linha sem CPF ou sem número do contrato.")
	codigo = so_digitos(
		_valor(d, "ifConcessora.codigo", "ifConcessoraCodigo", "instFinanc", "Código IF", "Codigo IF")
	).zfill(3)
	total = _inteiro(_valor(d, "totalParcelas", "Total de Parcelas", padrao=0))
	inicio = _comp_ou_vazio(_valor(d, "competenciaInicioDesconto", "Competência Início Desconto"))
	return Contrato(
		cpf=cpf,
		contrato=contrato,
		codigo_banco=codigo,
		nome_banco=str(
			_valor(d, "ifConcessora.descricao", "ifConcessoraDescricao", "Instituição Financeira")
		).strip(),
		valor_parcela=dinheiro(_valor(d, "valorParcela", "vrParcela", "Valor da Parcela", padrao="0")),
		nome=str(_valor(d, "nomeTrabalhador", "Nome do Trabalhador", "nome")).strip(),
		matricula=str(_valor(d, "matricula", "Matrícula", "Matricula")).strip(),
		cnpj_empregador=so_digitos(_valor(d, "numeroInscricaoEmpregador", "nrInsc", "Inscrição Empregador")),
		cnpj_estabelecimento=so_digitos(
			_valor(d, "numeroInscricaoEstabelecimento", "nrInscEstab", "Inscrição Estabelecimento")
		),
		total_parcelas=total,
		numero_parcela=parcela_da_competencia(competencia, inicio, total),
		inicio_desconto=inicio,
		fim_desconto=_comp_ou_vazio(_valor(d, "competenciaFimDesconto", "Competência Fim Desconto")),
		valor_emprestimo=dinheiro(_valor(d, "valorEmprestimo", "Valor do Empréstimo", padrao="0")),
		categoria=str(_valor(d, "categoriaTrabalhador.codigo", "categoriaTrabalhador", padrao="")),
	)


def ler_lista(dados, competencia: str) -> list[Contrato]:
	"""Lista de dicionários (API) → contratos, sem repetir (cpf, contrato)."""
	if isinstance(dados, dict):
		for chave in ("dados", "contratos", "consignacoes", "items", "content"):
			if isinstance(dados.get(chave), list):
				dados = dados[chave]
				break
		else:
			dados = [dados]
	vistos: dict[tuple[str, str], Contrato] = {}
	for d in dados or []:
		c = ler_contrato(d, competencia)
		vistos[c.chave] = c
	return list(vistos.values())


def ler_arquivo(conteudo: bytes, nome: str, competencia: str) -> list[Contrato]:
	"""Arquivo baixado no Portal Emprega Brasil (.json ou .csv, separado por ';' ou ',')."""
	if len(conteudo) > 20 * 1024 * 1024:
		raise ValueError("Arquivo grande demais (máximo 20 MB).")
	texto = conteudo.decode("utf-8-sig", errors="replace")
	if nome.lower().endswith(".json") or texto.lstrip()[:1] in "[{":
		try:
			return ler_lista(json.loads(texto), competencia)
		except json.JSONDecodeError as exc:
			raise ValueError("O arquivo .json está corrompido.") from exc
	try:
		dialeto = csv.Sniffer().sniff(texto[:4096], delimiters=";,\t")
	except csv.Error:

		class dialeto(csv.excel):
			delimiter = ";"

	linhas = [
		{(k or "").strip(): (v or "").strip() for k, v in linha.items()}
		for linha in csv.DictReader(io.StringIO(texto), dialect=dialeto)
	]
	if not linhas:
		raise ValueError("O arquivo não tem nenhuma linha de contrato.")
	return ler_lista(linhas, competencia)


# ------------------------------------------------------------------ linha da tela/relatório


@dataclass(frozen=True)
class Linha:
	contrato: Contrato
	empresa: str
	employee: str | None = None
	nome: str = ""
	situacoes: tuple[str, ...] = ()
	mudanca: str = ""  # Novo / Valor mudou
	valor_anterior: Decimal | None = None
	observacao: str = ""


def situacoes_do_colaborador(
	competencia: str,
	employee: str | None,
	desligado_em: date | None = None,
	afastamentos: tuple[tuple[str, date, date], ...] = (),
) -> tuple[str, ...]:
	"""Aviso automático para a contabilidade: sem cadastro, desligado até o fim da competência, férias/afastamento
	no mês. `afastamentos` = (tipo 'ferias'|'afastamento', de, até)."""
	if not employee:
		return (SEM_CADASTRO,)
	inicio, fim = limites(competencia)
	saida = []
	if desligado_em and desligado_em <= fim:
		saida.append(f"{DESLIGADO} em {desligado_em:%d/%m/%Y}")
	for tipo, de, ate in afastamentos:
		if de <= fim and ate >= inicio:
			rotulo = FERIAS if tipo == "ferias" else AFASTADO
			saida.append(f"{rotulo} de {max(de, inicio):%d/%m} a {min(ate, fim):%d/%m}")
	return tuple(dict.fromkeys(saida))


def comparar(atuais: list[Linha], anteriores: dict[tuple[str, str], Decimal]) -> list[Linha]:
	"""Marca contrato novo e valor diferente do mês anterior (só quando houve consulta no mês anterior)."""
	if not anteriores:
		return list(atuais)
	saida = []
	for x in atuais:
		antes = anteriores.get(x.contrato.chave)
		if antes is None:
			saida.append(replace(x, mudanca=NOVO))
		elif dinheiro(antes) != x.contrato.valor_parcela:
			saida.append(replace(x, mudanca=VALOR_MUDOU, valor_anterior=dinheiro(antes)))
		else:
			saida.append(x)
	return saida


@dataclass(frozen=True)
class Encerrado:
	cpf: str
	contrato: str
	nome: str
	empresa: str
	valor_anterior: Decimal


def encerrados(
	atuais: list[Linha], anteriores: dict[tuple[str, str], tuple[Decimal, str, str]]
) -> list[Encerrado]:
	"""Contratos do mês anterior que não vieram agora (quitados, portados ou fim do vínculo).
	`anteriores`: chave → (valor, nome, empresa)."""
	agora = {x.contrato.chave for x in atuais}
	return [
		Encerrado(cpf, contrato, nome, empresa, dinheiro(valor))
		for (cpf, contrato), (valor, nome, empresa) in sorted(
			anteriores.items(), key=lambda i: (i[1][2], i[1][1])
		)
		if (cpf, contrato) not in agora
	]


@dataclass
class Grupo:
	empresa: str
	linhas: list[Linha] = field(default_factory=list)

	@property
	def total(self) -> Decimal:
		return sum((x.contrato.valor_parcela for x in self.linhas), Decimal("0.00"))

	@property
	def colaboradores(self) -> int:
		return len({x.contrato.cpf for x in self.linhas})


def contratos_por_cpf(linhas: list[Linha]) -> dict[str, tuple[int, Decimal]]:
	saida: dict[str, tuple[int, Decimal]] = {}
	for x in linhas:
		n, total = saida.get(x.contrato.cpf, (0, Decimal("0.00")))
		saida[x.contrato.cpf] = (n + 1, total + x.contrato.valor_parcela)
	return saida


def agrupar(linhas: list[Linha]) -> list[Grupo]:
	"""Um grupo por empresa; dentro, por nome e contrato (uma linha por contrato, nunca somadas — o eSocial pede
	instFinanc e nrDoc de cada um)."""
	grupos: dict[str, Grupo] = {}
	for x in sorted(linhas, key=lambda x: (x.empresa, x.nome.upper(), x.contrato.cpf, x.contrato.contrato)):
		grupos.setdefault(x.empresa, Grupo(x.empresa)).linhas.append(x)
	return list(grupos.values())


def resumo(linhas: list[Linha]) -> dict:
	return {
		"total": sum((x.contrato.valor_parcela for x in linhas), Decimal("0.00")),
		"colaboradores": len({x.contrato.cpf for x in linhas}),
		"contratos": len(linhas),
		"empresas": len({x.empresa for x in linhas}),
		"com_mais_de_um": sum(1 for n, _ in contratos_por_cpf(linhas).values() if n > 1),
	}


CABECALHO_PLANILHA = (
	"Empresa",
	"CNPJ",
	"Colaborador",
	"CPF",
	"Matrícula",
	"Código do banco",
	"Banco",
	"Nº do contrato",
	"Parcela",
	"Valor a descontar",
	"Situação",
	"Observação do RH",
)


def linhas_planilha(linhas: list[Linha], cnpj_da_empresa: dict[str, str]) -> list[list]:
	saida = [list(CABECALHO_PLANILHA)]
	for g in agrupar(linhas):
		for x in g.linhas:
			c = x.contrato
			saida.append(
				[
					x.empresa,
					formatar_cnpj(cnpj_da_empresa.get(x.empresa, "")),
					x.nome,
					formatar_cpf(c.cpf),
					c.matricula,
					c.codigo_banco,
					c.nome_banco,
					c.contrato,
					c.parcela,
					c.valor_parcela,
					"; ".join(x.situacoes),
					x.observacao,
				]
			)
	return saida


def csv_contabilidade(linhas: list[Linha], cnpj_da_empresa: dict[str, str]) -> bytes:
	"""CSV com ';', vírgula decimal e BOM: abre direto no Excel e nos sistemas contábeis."""
	buf = io.StringIO()
	w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
	for linha in linhas_planilha(linhas, cnpj_da_empresa):
		w.writerow([f"{v:.2f}".replace(".", ",") if isinstance(v, Decimal) else v for v in linha])
	return ("\ufeff" + buf.getvalue()).encode("utf-8")
