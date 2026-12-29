"""Documentos do prontuário (contratos e anexos do kit admissional; pedido do administrador, 15/12/2026). Python puro.

- catálogo das variáveis dos modelos (`CATALOGO`: `{{ empresa.cnpj }}`, `{{ colaborador.nome_completo }}`...);
- formatação brasileira: CPF/CNPJ, moeda, datas e números/valores por extenso (sem depender do locale do servidor);
- contrato de experiência: fim = início + prazo - 1 (dias corridos), prazo de 1 a 90 dias;
- validador do modelo (`validar`): marcadores de rascunho esquecidos (XXXX, __/__/____, [endereço]) e variáveis que não
  existem no catálogo;
- `parametrizar`: troca os marcadores das minutas da recepção pelas variáveis, na importação do .docx;
- `faltantes`: o que o modelo usa e está vazio no cadastro (a emissão é recusada, nunca sai contrato com lacuna).
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from hrms_secullum_brasil.engine.documentos import somente_digitos
from hrms_secullum_brasil.engine.docx_html import texto_simples

VALIDO, COM_AVISOS, INVALIDO, PENDENTE = "Válido", "Com Avisos", "Inválido", "Pendente"
PRAZO_MAXIMO_EXPERIENCIA = 90
PRAZOS_SUGERIDOS = (30, 45, 90)

# variável → (rótulo, onde corrigir quando faltar)
CATALOGO: dict[str, tuple[str, str]] = {
	"empresa.razao_social": ("Razão social da empresa", "Empresa"),
	"empresa.cnpj": ("CNPJ da empresa", "Empresa"),
	"empresa.endereco_sede": ("Endereço da sede", "Empresa"),
	"empresa.representante_nome": ("Nome do sócio administrador", "Empresa"),
	"empresa.representante_cargo": ("Cargo do representante", "Empresa"),
	"empresa.representante_cpf": ("CPF do sócio administrador", "Empresa"),
	"unidade.nome": ("Nome da unidade", "Empresa"),
	"unidade.endereco_completo": ("Endereço da unidade", "Empresa"),
	"unidade.cidade_uf": ("Cidade/UF da unidade", "Empresa"),
	"unidade.regiao_mobilidade": ("Região de mobilidade", "Empresa"),
	"colaborador.nome_completo": ("Nome do colaborador", "Colaborador"),
	"colaborador.nacionalidade": ("Nacionalidade", "Colaborador"),
	"colaborador.estado_civil": ("Estado civil", "Colaborador"),
	"colaborador.profissao": ("Profissão", "Colaborador"),
	"colaborador.cpf": ("CPF do colaborador", "Colaborador"),
	"colaborador.rg": ("RG", "Colaborador"),
	"colaborador.pis": ("PIS", "Colaborador"),
	"colaborador.endereco_completo": ("Endereço do colaborador", "Colaborador"),
	"colaborador.cargo": ("Cargo", "Colaborador"),
	"colaborador.salario_base": ("Salário", "Colaborador (Atribuição de salário)"),
	"colaborador.salario_extenso": ("Salário por extenso", "Colaborador (Atribuição de salário)"),
	"colaborador.data_admissao": ("Data de admissão", "Colaborador"),
	"jornada.carga_horaria_semanal": ("Carga horária semanal", "Emissão"),
	"jornada.carga_horaria_semanal_extenso": ("Carga horária semanal por extenso", "Emissão"),
	"jornada.escala_resumo": ("Escala (ex.: 5x2)", "Emissão"),
	"contrato.data_inicio": ("Início do contrato", "Emissão"),
	"contrato.prazo_experiencia_dias": ("Prazo da experiência", "Emissão"),
	"contrato.prazo_experiencia_extenso": ("Prazo da experiência por extenso", "Emissão"),
	"contrato.data_fim_experiencia": ("Fim da experiência", "Emissão"),
	"documento.local_assinatura": ("Local da assinatura", "Empresa (Cidade/UF da unidade)"),
	"documento.data_assinatura_curta": ("Data da assinatura", "Emissão"),
	"documento.data_assinatura_extenso": ("Data da assinatura por extenso", "Emissão"),
	"documento.dia_assinatura": ("Dia da assinatura (16)", "Emissão"),
	"documento.mes_assinatura": ("Mês da assinatura por extenso (dezembro)", "Emissão"),
	"documento.ano_assinatura": ("Ano da assinatura (2026)", "Emissão"),
	"documento.data_vigencia_regulamento": ("Início de vigência do regulamento", "Emissão"),
	"documento.valor_referencia_premio": ("Valor de referência do prêmio", "Emissão"),
	"documento.valor_referencia_premio_extenso": ("Valor do prêmio por extenso", "Emissão"),
}
GRUPOS = ("empresa", "unidade", "colaborador", "jornada", "contrato", "documento", "manual")
FILTROS = ("moeda_br", "data_br", "extenso", "upper", "lower", "title", "default")

# ------------------------------------------------------------------ formatação


def formatar_cpf(valor) -> str:
	d = somente_digitos(valor)
	return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d) == 11 else (str(valor or "").strip())


def formatar_cnpj(valor) -> str:
	d = somente_digitos(valor)
	return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else (str(valor or "").strip())


def moeda_br(valor) -> str:
	"""1650 → "1.650,00" (sem o R$, que fica no texto do modelo)."""
	if valor in (None, ""):
		return ""
	v = Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
	inteiro, _, cent = f"{v:.2f}".partition(".")
	sinal = "-" if inteiro.startswith("-") else ""
	inteiro = inteiro.lstrip("-")
	grupos = []
	while inteiro:
		grupos.insert(0, inteiro[-3:])
		inteiro = inteiro[:-3]
	return f"{sinal}{'.'.join(grupos)},{cent}"


MESES = (
	"janeiro",
	"fevereiro",
	"março",
	"abril",
	"maio",
	"junho",
	"julho",
	"agosto",
	"setembro",
	"outubro",
	"novembro",
	"dezembro",
)


def data_br(valor) -> str:
	d = _data(valor)
	return d.strftime("%d/%m/%Y") if d else ""


def data_extenso(valor) -> str:
	d = _data(valor)
	if not d:
		return ""
	dia = "1º" if d.day == 1 else str(d.day)
	return f"{dia} de {MESES[d.month - 1]} de {d.year}"


def partes_da_data(valor) -> dict:
	"""Dia, mês por extenso e ano (campos do Word dia_hoje, mes_hoje, ano_hoje)."""
	d = _data(valor)
	if not d:
		return {"dia_assinatura": "", "mes_assinatura": "", "ano_assinatura": ""}
	return {"dia_assinatura": str(d.day), "mes_assinatura": MESES[d.month - 1], "ano_assinatura": str(d.year)}


def _data(valor) -> date | None:
	if not valor:
		return None
	if isinstance(valor, date):
		return valor
	try:
		return date.fromisoformat(str(valor)[:10])
	except ValueError:
		return None


UNIDADES = (
	"zero",
	"um",
	"dois",
	"três",
	"quatro",
	"cinco",
	"seis",
	"sete",
	"oito",
	"nove",
	"dez",
	"onze",
	"doze",
	"treze",
	"quatorze",
	"quinze",
	"dezesseis",
	"dezessete",
	"dezoito",
	"dezenove",
)
DEZENAS = ("", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa")
CENTENAS = (
	"",
	"cento",
	"duzentos",
	"trezentos",
	"quatrocentos",
	"quinhentos",
	"seiscentos",
	"setecentos",
	"oitocentos",
	"novecentos",
)


def _ate_mil(n: int) -> str:
	if n == 100:
		return "cem"
	c, resto = divmod(n, 100)
	partes = [CENTENAS[c]] if c else []
	if resto:
		if resto < 20:
			partes.append(UNIDADES[resto])
		else:
			d, u = divmod(resto, 10)
			partes.append(DEZENAS[d] + (f" e {UNIDADES[u]}" if u else ""))
	return " e ".join(partes)


def numero_extenso(n: int) -> str:
	"""45 → "quarenta e cinco"; 1650 → "mil seiscentos e cinquenta"; 2_000_000 → "dois milhões"."""
	n = int(n)
	if n == 0:
		return "zero"
	if n < 0:
		return "menos " + numero_extenso(-n)
	escalas = (("", ""), ("mil", "mil"), ("milhão", "milhões"), ("bilhão", "bilhões"))
	grupos = []
	i = 0
	while n:
		n, g = divmod(n, 1000)
		grupos.append((i, g))
		i += 1
	partes: list[tuple[str, int]] = []
	for i, g in reversed(grupos):
		if not g:
			continue
		if i == 1:
			texto = "mil" if g == 1 else f"{_ate_mil(g)} mil"
		elif i >= 2:
			sing, plur = escalas[i]
			texto = f"{_ate_mil(g)} {sing if g == 1 else plur}"
		else:
			texto = _ate_mil(g)
		partes.append((texto, g))
	saida = partes[0][0]
	for texto, g in partes[1:]:
		# "mil e cem", "mil e cinquenta"; "mil seiscentos e cinquenta"
		ligacao = " e " if (g < 100 or g % 100 == 0) else " "
		saida += ligacao + texto
	return saida


def valor_extenso(valor) -> str:
	"""1650 → "mil seiscentos e cinquenta reais"; 250.5 → "duzentos e cinquenta reais e cinquenta centavos"."""
	if valor in (None, ""):
		return ""
	v = Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
	reais = int(v)
	centavos = int((v - reais) * 100)
	partes = []
	if reais:
		texto = numero_extenso(reais)
		de = " de" if reais >= 1_000_000 and reais % 1_000_000 == 0 else ""
		partes.append(f"{texto}{de} {'real' if reais == 1 else 'reais'}")
	if centavos:
		partes.append(f"{numero_extenso(centavos)} {'centavo' if centavos == 1 else 'centavos'}")
	return " e ".join(partes) or "zero real"


def extenso(valor) -> str:
	"""Filtro dos modelos: número inteiro → por extenso; com casas decimais → valor em reais."""
	if valor in (None, ""):
		return ""
	d = Decimal(str(valor))
	return numero_extenso(int(d)) if d == d.to_integral_value() else valor_extenso(d)


ESTADO_CIVIL = {
	"Single": ("solteiro", "solteira"),
	"Married": ("casado", "casada"),
	"Divorced": ("divorciado", "divorciada"),
	"Widowed": ("viúvo", "viúva"),
}


def _flexao(par: tuple[str, str], genero: str | None) -> str:
	masc, fem = par
	if genero == "Male":
		return masc
	if genero == "Female":
		return fem
	return f"{masc}(a)"


def estado_civil(valor: str | None, genero: str | None) -> str:
	"""Valor do HRMS (Single/Married...) ou texto livre → "solteira", "casado"... vazio fica vazio."""
	if not valor:
		return ""
	if valor in ESTADO_CIVIL:
		return _flexao(ESTADO_CIVIL[valor], genero)
	return valor.strip().lower()


def nacionalidade(valor: str | None, genero: str | None) -> str:
	"""Vazio/"Brasileira"/"Brasileiro" → flexionado pelo gênero; outro texto fica como está (minúsculo)."""
	texto = (valor or "brasileira").strip().lower()
	if texto in ("brasileira", "brasileiro", "brasileiro(a)"):
		return _flexao(("brasileiro", "brasileira"), genero)
	return texto


# ------------------------------------------------------------------ contrato de experiência


def fim_experiencia(inicio: date, prazo_dias: int) -> date:
	"""Dias corridos contando o primeiro: 15/12 + 45 dias → 28/01."""
	return inicio + timedelta(days=int(prazo_dias) - 1)


def erros_do_prazo(prazo_dias) -> list[str]:
	try:
		prazo = int(prazo_dias)
	except (TypeError, ValueError):
		return ["Informe o prazo da experiência em dias."]
	if not 1 <= prazo <= PRAZO_MAXIMO_EXPERIENCIA:
		return [f"O prazo da experiência vai de 1 a {PRAZO_MAXIMO_EXPERIENCIA} dias (limite da CLT)."]
	return []


# ------------------------------------------------------------------ validador do modelo

MARCADORES = (
	(re.compile(r"X{3,}"), "XXXX"),
	(re.compile(r"\bXX\b"), "XX"),
	(re.compile(r"_{1,}\s*/\s*_{1,}\s*/\s*_{2,}"), "__/__/____"),
	(re.compile(r"\[[^\]\[{}]{2,80}\]"), "[texto entre colchetes]"),
	(re.compile(r"R\$\s*X+"), "R$ XXXX"),
)
VARIAVEL = re.compile(r"\{\{\s*([a-z_]+)\.([a-z0-9_]+)")
VARIAVEL_BLOCO = re.compile(r"\{%[^%]*?\b([a-z_]+)\.([a-z0-9_]+)")


@dataclass
class Validacao:
	status: str
	variaveis: list[str] = field(default_factory=list)
	marcadores: list[dict] = field(default_factory=list)
	desconhecidas: list[str] = field(default_factory=list)
	avisos: list[str] = field(default_factory=list)

	@property
	def relatorio(self) -> str:
		linhas = []
		for m in self.marcadores:
			linhas.append(f'Marcador de rascunho "{m["marcador"]}" no trecho: "{m["trecho"]}"')
		for v in self.desconhecidas:
			linhas.append(f"Variável que não existe no catálogo: {{{{ {v} }}}}")
		linhas += self.avisos
		return "\n".join(linhas) or "Nenhum problema encontrado."


def marcadores_esquecidos(html_texto: str) -> list[dict]:
	"""Marcadores de rascunho que sobraram no texto (fora das variáveis {{ }}), com o trecho onde estão."""
	achados = []
	for paragrafo in texto_simples(html_texto):
		limpo = re.sub(r"\{\{.*?\}\}|\{%.*?%\}", " ", paragrafo)
		for regex, nome in MARCADORES:
			for m in regex.finditer(limpo):
				ini = max(m.start() - 40, 0)
				achados.append({"marcador": nome, "trecho": limpo[ini : m.end() + 40].strip()})
	return achados


def variaveis_usadas(html_texto: str) -> list[str]:
	vistos = []
	for regex in (VARIAVEL, VARIAVEL_BLOCO):
		for g, k in regex.findall(html_texto or ""):
			nome = f"{g}.{k}"
			if g in GRUPOS and nome not in vistos:
				vistos.append(nome)
	return vistos


# Campos curtos que o RH escreve no Word (modelo de 15/12/2026: docs/modelos_recepcao): {{nome_funcionario}} etc.
# Na importação e ao gravar viram a variável do catálogo com o formato certo; o resto do texto fica como o RH escreveu.
ATALHOS: dict[str, tuple[str, str]] = {
	"empresa_nome": ("empresa.razao_social", "Razão social da empresa"),
	"empresa_cnpj": ("empresa.cnpj", "CNPJ da empresa"),
	"empresa_endereco": ("empresa.endereco_sede", "Endereço da sede"),
	"empresa_socio": ("empresa.representante_nome", "Nome do sócio administrador"),
	"socio_cpf": ("empresa.representante_cpf", "CPF do sócio administrador"),
	"unidade_endereco": ("unidade.endereco_completo", "Endereço da unidade"),
	"cidade_uf": ("unidade.cidade_uf", "Cidade/UF da unidade"),
	"nome_funcionario": ("colaborador.nome_completo", "Nome do funcionário"),
	"cpf_funcionario": ("colaborador.cpf", "CPF do funcionário"),
	"rg_funcionario": ("colaborador.rg", "RG do funcionário"),
	"pis_funcionario": ("colaborador.pis", "PIS do funcionário"),
	"endereco_func": ("colaborador.endereco_completo", "Endereço do funcionário"),
	"estado_civil": ("colaborador.estado_civil", "Estado civil"),
	"nacionalidade": ("colaborador.nacionalidade", "Nacionalidade"),
	"cargo": ("colaborador.cargo", "Cargo"),
	"salario": ("colaborador.salario_base | moeda_br", "Salário (1.650,00)"),
	"salario_extenso": ("colaborador.salario_extenso", "Salário por extenso"),
	"data_admissao": ("contrato.data_inicio | data_br", "Data de admissão (início do contrato)"),
	"inicio_experiencia": ("contrato.data_inicio | data_br", "Início da experiência"),
	"fim_experiencia": ("contrato.data_fim_experiencia | data_br", "Fim da experiência"),
	"experiencia_dias": ("contrato.prazo_experiencia_dias", "Prazo da experiência em dias"),
	"data_hoje": ("documento.data_assinatura_curta", "Data da emissão/assinatura"),
	"data_hoje_extenso": ("documento.data_assinatura_extenso", "Data da emissão por extenso"),
	"dia_hoje": ("documento.dia_assinatura", "Dia da emissão (16)"),
	"mes_hoje": ("documento.mes_assinatura", "Mês da emissão por extenso (dezembro)"),
	"ano_hoje": ("documento.ano_assinatura", "Ano da emissão (2026)"),
	"carga_horaria": ("jornada.carga_horaria_semanal", "Horas por semana"),
	"escala": ("jornada.escala_resumo", "Escala (ex.: 5x2)"),
	"valor_premio": ("documento.valor_referencia_premio | moeda_br", "Valor de referência do prêmio"),
	"auxilio_alimentacao": ("manual.valor_auxilio_dia | moeda_br", "Valor do auxílio-alimentação por dia"),
}
ATALHO = re.compile(r"\{\{\s*(?:</?(?:strong|em|u)>)*\s*([a-z][a-z0-9_]*)\s*(?:</?(?:strong|em|u)>)*\s*\}\}")


def tem_atalhos(html_texto: str) -> bool:
	return bool(ATALHO.search(html_texto or ""))


def traduzir_atalhos(html_texto: str) -> str:
	"""{{nome_funcionario}} → {{ colaborador.nome_completo }}; campo curto desconhecido fica (o validador aponta)."""

	def troca(m):
		atalho = ATALHOS.get(m.group(1))
		return f"{{{{ {atalho[0]} }}}}" if atalho else m.group(0)

	return ATALHO.sub(troca, html_texto or "")


def atalhos_desconhecidos(html_texto: str) -> list[str]:
	return [n for n in dict.fromkeys(ATALHO.findall(html_texto or "")) if n not in ATALHOS]


def validar(html_texto: str, manuais: list[str] | tuple = ()) -> Validacao:
	"""Inválido = sobrou marcador de rascunho ou há variável desconhecida (o modelo não pode ser ativado)."""
	if not (html_texto or "").strip():
		return Validacao(PENDENTE, avisos=["O modelo está vazio: envie o .docx ou escreva o texto."])
	usadas = variaveis_usadas(html_texto)
	permitidas = set(CATALOGO) | {f"manual.{m}" for m in manuais}
	desconhecidas = [v for v in usadas if v not in permitidas]
	desconhecidas += [f"{n} (campo curto)" for n in atalhos_desconhecidos(html_texto)]
	marcadores = marcadores_esquecidos(html_texto)
	avisos = []
	if not usadas:
		avisos.append("O modelo não usa nenhuma variável: o mesmo texto sairá para todos.")
	if re.search(r"\{\{[^}]*$|\{%[^%]*$", html_texto):
		desconhecidas.append("(chaves {{ ou {% sem fechar)")
	status = INVALIDO if (marcadores or desconhecidas) else (COM_AVISOS if avisos else VALIDO)
	return Validacao(status, usadas, marcadores, desconhecidas, avisos)


# ------------------------------------------------------------------ importação: marcadores → variáveis

# (padrão, troca) aplicados ao HTML convertido das minutas da recepção. O que não casar continua lá e o validador
# aponta (o RH corrige no editor).
_E = r"(?:</?(?:strong|em|u)>)*"  # formatação que o Word pode ter partido no meio do marcador
SUBSTITUICOES: tuple[tuple[str, str], ...] = (
	# preâmbulo do empregador: "<razão>, inscrita no CNPJ sob o n. X, com sede na [endereço], ... sócio administrador,
	# X, inscrito(a) no CPF sob o n. X"
	(
		r"(<span class=\"marcador\">[^<]*</span>\s*|<p[^>]*>)"
		+ _E
		+ r"[^<,]{3,80}?,"
		+ _E
		+ r"(\s*inscrita no CNPJ)",
		r"\1<strong>{{ empresa.razao_social }},</strong>\2",
	),
	(r"inscrita no CNPJ sob o n\.\s*" + _E + r"X+" + _E, "inscrita no CNPJ sob o n. {{ empresa.cnpj }}"),
	(r"com sede na\s*\[endere[çc]o\]", "com sede na {{ empresa.endereco_sede }}"),
	(
		r"representada por seu sócio administrador,\s*" + _E + r"X+" + _E,
		"representada por seu {{ empresa.representante_cargo }}, <strong>{{ empresa.representante_nome }}</strong>",
	),
	(
		r"inscrito\(a\) no CPF sob o n\.\s*" + _E + r"X+" + _E,
		"inscrito(a) no CPF sob o n. {{ empresa.representante_cpf }}",
	),
	# preâmbulo do empregado: "X, brasileiro, estado civil, profissão, inscrito no CPF sob o n. X, com endereço na X"
	(
		_E + r"X{3,}" + _E + r",\s*brasileir[oa](?:\(a\))?,\s*estado civil,\s*profissão,",
		"<strong>{{ colaborador.nome_completo | upper }}</strong>, {{ colaborador.nacionalidade }}, "
		"{{ colaborador.estado_civil }}, {{ colaborador.profissao }},",
	),
	(r"inscrito no CPF sob o n\.\s*" + _E + r"X+" + _E, "inscrito(a) no CPF sob o n. {{ colaborador.cpf }}"),
	(r"com endereço na\s*" + _E + r"X+" + _E, "com endereço na {{ colaborador.endereco_completo }}"),
	(r"\[ENDEREÇO DA UNIDADE\]", "{{ unidade.endereco_completo }}"),
	(r"região metropolitana/Grande Vitória", "{{ unidade.regiao_mobilidade }}"),
	(r"exercer a função de [A-ZÀ-Ü ]{3,60}(?=,)", "exercer a função de {{ colaborador.cargo | upper }}"),
	(
		r"\b44 \(quarenta e quatro\) horas semanais, em escala 5x2",
		"{{ jornada.carga_horaria_semanal }} ({{ jornada.carga_horaria_semanal_extenso }}) horas semanais, "
		"em escala {{ jornada.escala_resumo }}",
	),
	(
		r"salário mensal de R\$\s*X+",
		"salário mensal de R$ {{ colaborador.salario_base | moeda_br }} ({{ colaborador.salario_extenso }})",
	),
	(
		r"iniciando-se em\s*_+/_+/_+\s*e encerrando-se em\s*_+/_+/_+\s*,\s*com prazo inicial de\s*X+\s*dias",
		"iniciando-se em {{ contrato.data_inicio | data_br }} e encerrando-se em "
		"{{ contrato.data_fim_experiencia | data_br }}, com prazo inicial de {{ contrato.prazo_experiencia_dias }} "
		"({{ contrato.prazo_experiencia_extenso }}) dias",
	),
	(r"iniciando-se em\s*_+/_+/_+\s*\.", "iniciando-se em {{ contrato.data_inicio | data_br }}."),
	(
		r"entra em vigor em\s*_+/_+/_+",
		"entra em vigor em {{ documento.data_vigencia_regulamento | data_br }}",
	),
	(
		r"até R\$ 250,00 \(duzentos e cinquenta reais\)",
		"até R$ {{ documento.valor_referencia_premio | moeda_br }} ({{ documento.valor_referencia_premio_extenso }})",
	),
	(r"na modalidade \[cartão/ticket\]", "na modalidade {{ manual.modalidade_auxilio }}"),
	(
		r"no valor de R\$\s*X+\s*dia",
		"no valor de R$ {{ manual.valor_auxilio_dia | moeda_br }} ({{ manual.valor_auxilio_dia | extenso }}) por dia",
	),
	# local e data: "Vitória/ES, XX de XXXXXX de XXXX." (ou "de 2026.")
	(
		r"[A-ZÀ-Ü][\wÀ-ü ]{1,40}/[A-Z]{2}, XX de X+ de (?:X{4}|\d{4})\.",
		"{{ documento.local_assinatura }}, {{ documento.data_assinatura_extenso }}.",
	),
)
# assinatura: a linha com só a razão social (antes de EMPREGADOR(A)) e a com só XXXX (antes de EMPREGADO(A))
ASSINATURA_EMPRESA = re.compile(
	r"(<p[^>]*>)"
	+ _E
	+ r"[^<{]{3,80}?(?:LTDA|S\.?A\.?|EIRELI|ME|EPP)\.?"
	+ _E
	+ r"(</p>\s*<p[^>]*>"
	+ _E
	+ r"EMPREGADOR)"
)
ASSINATURA_EMPREGADO = re.compile(
	r"(<p[^>]*>)" + _E + r"X{4,}" + _E + r"(</p>\s*<p[^>]*>" + _E + r"EMPREGADO)"
)


# rótulo e tipo das variáveis manuais que a parametrização cria (o RH vê na emissão)
MANUAIS_CONHECIDAS = {
	"modalidade_auxilio": ("Modalidade do auxílio-alimentação (ex.: cartão)", "Texto"),
	"valor_auxilio_dia": ("Valor do auxílio-alimentação por dia", "Moeda"),
}


def rotulo_manual(chave: str) -> tuple[str, str]:
	"""(rótulo, tipo) de uma variável manual: a conhecida ou pelo nome (valor_* = Moeda, data_* = Data)."""
	if chave in MANUAIS_CONHECIDAS:
		return MANUAIS_CONHECIDAS[chave]
	tipo = "Moeda" if chave.startswith("valor") else "Data" if chave.startswith("data") else "Texto"
	return chave.replace("_", " ").capitalize(), tipo


_EM_BRANCO = re.compile(r"X{3,}|_{3,}|\[[^\]<]{2,40}\]")


def parametrizar(html_texto: str) -> tuple[str, list[str]]:
	"""Troca os marcadores conhecidos pelas variáveis. Devolve o HTML e as variáveis manuais que passou a usar."""
	if tem_atalhos(html_texto):
		# modelo já com os campos {{ }} do RH: segue o texto dele; só o espaço em branco que sobrou é trocado
		saida = traduzir_atalhos(html_texto)
		for padrao, troca in SUBSTITUICOES:
			saida = re.sub(
				padrao, lambda m, t=troca: m.expand(t) if _EM_BRANCO.search(m.group(0)) else m.group(0), saida
			)
		manuais = sorted({k for g, k in VARIAVEL.findall(saida) if g == "manual"})
		return saida, manuais
	saida = html_texto
	for padrao, troca in SUBSTITUICOES:
		saida = re.sub(padrao, troca, saida)
	saida = ASSINATURA_EMPRESA.sub(r"\1<strong>{{ empresa.razao_social | upper }}</strong>\2", saida)
	saida = ASSINATURA_EMPREGADO.sub(r"\1<strong>{{ colaborador.nome_completo | upper }}</strong>\2", saida)
	manuais = sorted({k for g, k in VARIAVEL.findall(saida) if g == "manual"})
	return saida, manuais


# ------------------------------------------------------------------ emissão


# Variáveis que podem ficar vazias sem barrar a emissão (RH, 29/12/2026: o estado civil nem sempre está no
# cadastro); o texto sai sem elas e sem a vírgula que sobraria (`limpar_vazios`).
OPCIONAIS = frozenset({"colaborador.estado_civil"})


def limpar_vazios(html: str) -> str:
	"""Tira a pontuação que sobra quando uma variável opcional sai vazia ("brasileiro, , recepcionista")."""
	html = re.sub(r",(\s|&nbsp;)*,", ",", html)
	return re.sub(r",(\s|&nbsp;)*([.;:])", r"\2", html)


def faltantes(contexto: dict, usadas: list[str]) -> list[dict]:
	"""Variáveis usadas pelo modelo que ficaram vazias: [{variavel, rotulo, onde}]. As OPCIONAIS não contam."""
	saida = []
	for nome in usadas:
		if nome in OPCIONAIS:
			continue
		grupo, _, chave = nome.partition(".")
		valor = (contexto.get(grupo) or {}).get(chave)
		if valor in (None, "") or (isinstance(valor, str) and not valor.strip()):
			rotulo, onde = CATALOGO.get(nome, (chave.replace("_", " ").capitalize(), "Emissão"))
			saida.append({"variavel": nome, "rotulo": rotulo, "onde": onde})
	return saida


# (palavras do título do modelo, categoria, sufixo do código) para reconhecer as minutas na importação. O código
# do modelo é "<cargo>_<sufixo>": cada cargo tem os seus contratos e anexos (RH, 15/12/2026).
RECONHECER = (
	(("experiência", "contrato"), "Contrato de Experiência", "contrato_experiencia"),
	(("contrato individual de trabalho",), "Contrato Indeterminado", "contrato_indeterminado"),
	(("anexo i ", "banco de horas"), "Anexo Contratual", "anexo_i_banco_horas"),
	(("anexo ii", "alimenta"), "Anexo Contratual", "anexo_ii_auxilio_alimentacao"),
	(("anexo iii", "prêmio"), "Anexo Contratual", "anexo_iii_premio_desempenho"),
	(("imagem", "voz"), "Termo de Ciência / Autorização", "termo_imagem_voz"),
)
CONTRATOS = ("Contrato de Experiência", "Contrato Indeterminado")
# sufixos que entram no kit como opcionais (o RH desmarca na emissão)
OPCIONAIS_DO_KIT = ("anexo_ii_auxilio_alimentacao",)
_SEM_ACENTO = str.maketrans("áàâãäéêèíîóôõöúüç", "aaaaaeeeiioooouuc")


def reconhecer(titulo: str) -> tuple[str, str] | None:
	"""Categoria e sufixo do código pela primeira linha do .docx."""
	t = f" {titulo.lower().replace('\u2013', ' ').replace('-', ' ')} "
	for palavras, categoria, sufixo in RECONHECER:
		if all(p in t for p in palavras):
			return categoria, sufixo
	return None


def slug(texto: str) -> str:
	limpo = re.sub(r"[^a-z0-9]+", "_", (texto or "").lower().translate(_SEM_ACENTO)).strip("_")
	return limpo or "geral"


def prefixo_do_cargo(cargo: str) -> str:
	"""Prefixo do código dos modelos do cargo (a recepção mantém "recepcao", das primeiras minutas)."""
	p = slug(cargo)
	return "recepcao" if p.startswith("recepcion") else p[:30]


def codigo_do_modelo(cargo: str, sufixo: str) -> str:
	return f"{prefixo_do_cargo(cargo)}_{slug(sufixo)}"[:80]


def titulo_do_html(html_texto: str) -> str:
	paragrafos = texto_simples(html_texto)
	return paragrafos[0][:140] if paragrafos else ""


def kits_do_cargo(cargo: str, modelos: list[tuple[str, str]]) -> list[dict]:
	"""Um kit por contrato do cargo (experiência, indeterminado): o contrato e, depois, os anexos e termos do cargo
	em ordem de código. `modelos` = [(código, categoria)] dos modelos ligados ao cargo."""
	anexos = sorted(c for c, cat in modelos if cat not in CONTRATOS)
	kits = []
	for categoria, sufixo, nome in (
		("Contrato de Experiência", "experiencia", "Contrato de Experiência"),
		("Contrato Indeterminado", "indeterminado", "Prazo Indeterminado"),
	):
		for contrato in sorted(c for c, cat in modelos if cat == categoria)[:1]:
			kits.append(
				{
					"codigo": f"kit_admissao_{prefixo_do_cargo(cargo)}_{sufixo}",
					"titulo": f"Kit Admissional {cargo} \u2013 {nome}",
					"itens": [
						{"modelo": m, "obrigatorio": 0 if m.endswith(OPCIONAIS_DO_KIT) else 1}
						for m in [contrato, *anexos]
					],
				}
			)
	return kits


# ------------------------------------------------------------------ PDF de teste do modelo


class Falta(str):
	"""Valor que faltou no PDF de teste: aparece como "[FALTA: rótulo]" e passa intacto pelos filtros."""


def marcar_faltas(contexto: dict, usadas: list[str]) -> dict:
	"""Cópia do contexto com cada variável vazia trocada por "[FALTA: rótulo]" (só para o PDF de teste)."""
	saida = {g: dict(v) if isinstance(v, dict) else v for g, v in contexto.items()}
	for f in faltantes(contexto, usadas):
		grupo, _, chave = f["variavel"].partition(".")
		saida.setdefault(grupo, {})[chave] = Falta(f"[FALTA: {f['rotulo']}]")
	return saida


def contexto_exemplo(manuais: list[str] | tuple = (), hoje: date | None = None) -> dict:
	"""Dados fictícios com todas as variáveis do catálogo preenchidas, para ver o modelo pronto."""
	hoje = hoje or date.today()
	salario, premio, prazo = Decimal("1650.00"), Decimal("250.00"), 45
	return {
		"empresa": {
			"razao_social": "EMPRESA EXEMPLO LTDA",
			"cnpj": formatar_cnpj("12345678000195"),
			"endereco_sede": "Rua Exemplo, 100, Centro, Vitória/ES, CEP 29000-000",
			"representante_nome": "Fulano de Tal Exemplo",
			"representante_cargo": "sócio administrador",
			"representante_cpf": formatar_cpf("11144477735"),
		},
		"unidade": {
			"nome": "UNIDADE EXEMPLO",
			"endereco_completo": "Avenida Exemplo, 200, Praia, Vitória/ES, CEP 29000-001",
			"cidade_uf": "Vitória/ES",
			"regiao_mobilidade": "região metropolitana/Grande Vitória",
		},
		"colaborador": {
			"nome_completo": "Maria Exemplo da Silva",
			"nacionalidade": "brasileira",
			"estado_civil": "solteira",
			"profissao": "recepcionista",
			"cpf": formatar_cpf("52998224725"),
			"rg": "1.234.567 SSP/ES",
			"pis": "120.12345.67-8",
			"endereco_completo": "Rua da Colaboradora, 10, Bairro Exemplo, Vila Velha/ES, CEP 29100-000",
			"cargo": "RECEPCIONISTA",
			"salario_base": salario,
			"salario_extenso": valor_extenso(salario),
			"data_admissao": hoje,
		},
		"jornada": {
			"carga_horaria_semanal": 44,
			"carga_horaria_semanal_extenso": numero_extenso(44),
			"escala_resumo": "5x2",
		},
		"contrato": {
			"data_inicio": hoje,
			"prazo_experiencia_dias": prazo,
			"prazo_experiencia_extenso": numero_extenso(prazo),
			"data_fim_experiencia": fim_experiencia(hoje, prazo),
		},
		"documento": {
			"local_assinatura": "Vitória/ES",
			"data_assinatura_curta": data_br(hoje),
			"data_assinatura_extenso": data_extenso(hoje),
			**partes_da_data(hoje),
			"data_vigencia_regulamento": hoje,
			"valor_referencia_premio": premio,
			"valor_referencia_premio_extenso": valor_extenso(premio),
		},
		"manual": {
			m: (Decimal("22.00") if m.startswith("valor") else f"[{rotulo_manual(m)[0]}]") for m in manuais
		},
	}
