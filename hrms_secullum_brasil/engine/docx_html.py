"""Conversão de .docx em HTML editável (pedido do administrador, 15/12/2026: o RH envia a minuta em Word e o programa
converte em HTML, que pode ser editado e vira o modelo do documento do prontuário). Python puro (zipfile + xml).

O que é convertido: parágrafos (alinhamento, recuo da lista), negrito/itálico/sublinhado, quebras de linha,
tabelas e a numeração automática do Word (1., 1.1., a), i.), que é calculada aqui e vira texto fixo. Imagens,
cabeçalho/rodapé e estilos de fonte ficam de fora (o PDF tem o estilo do programa).

Segurança: o arquivo vem do RH, mas é tratado como não confiável — tamanho máximo, sem DOCTYPE/ENTITY no XML e
todo texto escapado no HTML.
"""

import html
import io
import re
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

MAX_ARQUIVO = 10 * 1024 * 1024  # 10 MB
MAX_XML = 30 * 1024 * 1024  # descompactado
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
ALINHAMENTO = {
	"center": "center",
	"both": "justify",
	"distribute": "justify",
	"right": "right",
	"end": "right",
}


class DocxInvalidoError(ValueError):
	"""Arquivo que não é um .docx legível."""


@dataclass
class Nivel:
	formato: str = "decimal"
	texto: str = "%1."
	inicio: int = 1


@dataclass
class Numeracao:
	"""numId → níveis (do abstractNum) e os contadores em uso."""

	niveis: dict[str, dict[int, Nivel]] = field(default_factory=dict)
	contadores: dict[str, dict[int, int]] = field(default_factory=dict)

	def proximo(self, num_id: str, nivel: int) -> str:
		niveis = self.niveis.get(num_id)
		if not niveis:
			return ""
		cont = self.contadores.setdefault(num_id, {})
		atual = cont.get(nivel)
		cont[nivel] = (atual + 1) if atual is not None else niveis.get(nivel, Nivel()).inicio
		for n in [n for n in cont if n > nivel]:
			del cont[n]
		modelo = niveis.get(nivel, Nivel())
		if modelo.formato in ("bullet", "none"):
			return "•" if modelo.formato == "bullet" else ""

		def troca(m):
			n = int(m.group(1)) - 1
			valor = cont.get(n, niveis.get(n, Nivel()).inicio)
			return _formatar(valor, niveis.get(n, Nivel()).formato)

		return re.sub(r"%(\d)", troca, modelo.texto)


def _formatar(valor: int, formato: str) -> str:
	if formato == "lowerLetter":
		return _letra(valor)
	if formato == "upperLetter":
		return _letra(valor).upper()
	if formato == "lowerRoman":
		return _romano(valor).lower()
	if formato == "upperRoman":
		return _romano(valor)
	return str(valor)


def _letra(n: int) -> str:
	s = ""
	while n > 0:
		n, r = divmod(n - 1, 26)
		s = chr(97 + r) + s
	return s or "a"


def _romano(n: int) -> str:
	tabela = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC")]
	tabela += [(50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
	s = ""
	for v, letra in tabela:
		while n >= v:
			s += letra
			n -= v
	return s


def _xml(z: zipfile.ZipFile, nome: str) -> ET.Element | None:
	try:
		info = z.getinfo(nome)
	except KeyError:
		return None
	if info.file_size > MAX_XML:
		raise DocxInvalidoError("Arquivo grande demais depois de descompactado.")
	dados = z.read(nome)
	if b"<!DOCTYPE" in dados or b"<!ENTITY" in dados:
		raise DocxInvalidoError("Arquivo recusado: XML com DOCTYPE/ENTITY.")
	try:
		return ET.fromstring(dados)
	except ET.ParseError as exc:
		raise DocxInvalidoError("Arquivo .docx danificado: não foi possível ler o texto.") from exc


def _numeracao(raiz: ET.Element | None) -> Numeracao:
	num = Numeracao()
	if raiz is None:
		return num
	abstratos: dict[str, dict[int, Nivel]] = {}
	for a in raiz.findall(f"{W}abstractNum"):
		niveis = {}
		for lvl in a.findall(f"{W}lvl"):
			nivel = int(lvl.get(f"{W}ilvl", "0"))
			fmt = lvl.find(f"{W}numFmt")
			txt = lvl.find(f"{W}lvlText")
			ini = lvl.find(f"{W}start")
			niveis[nivel] = Nivel(
				fmt.get(f"{W}val", "decimal") if fmt is not None else "decimal",
				txt.get(f"{W}val", "") if txt is not None else "",
				int(ini.get(f"{W}val", "1")) if ini is not None else 1,
			)
		abstratos[a.get(f"{W}abstractNumId", "")] = niveis
	for n in raiz.findall(f"{W}num"):
		ref = n.find(f"{W}abstractNumId")
		if ref is not None:
			num.niveis[n.get(f"{W}numId", "")] = abstratos.get(ref.get(f"{W}val", ""), {})
	return num


def _numeracao_dos_estilos(raiz: ET.Element | None) -> dict[str, tuple[str, int]]:
	"""Estilos de parágrafo que já trazem numeração (numPr no estilo)."""
	saida = {}
	if raiz is None:
		return saida
	for s in raiz.findall(f"{W}style"):
		npr = s.find(f"{W}pPr/{W}numPr")
		if npr is None:
			continue
		num_id = npr.find(f"{W}numId")
		ilvl = npr.find(f"{W}ilvl")
		if num_id is not None:
			saida[s.get(f"{W}styleId", "")] = (
				num_id.get(f"{W}val", ""),
				int(ilvl.get(f"{W}val", "0")) if ilvl is not None else 0,
			)
	return saida


def _ligado(rpr: ET.Element | None, tag: str) -> bool:
	if rpr is None:
		return False
	el = rpr.find(f"{W}{tag}")
	if el is None:
		return False
	return el.get(f"{W}val", "true") not in ("0", "false", "none")


def _excluido(p: ET.Element) -> set[int]:
	return {id(r) for d in p.iter(f"{W}del") for r in d.iter(f"{W}r")}


def _html_trechos(trechos) -> str:
	partes: list[str] = []
	atual = None
	buffer = ""
	for texto, *fmt in [*trechos, ("", None, None, None)]:
		fmt = tuple(fmt)
		if fmt != atual and buffer:
			partes.append(_embrulhar(buffer, atual))
			buffer = ""
		atual = fmt
		buffer += texto
	return "".join(partes)


def _embrulhar(texto: str, fmt) -> str:
	h = html.escape(texto, quote=False).replace("\n", "<br>").replace("\t", " ")
	negrito, italico, sublinhado = fmt
	if sublinhado:
		h = f"<u>{h}</u>"
	if italico:
		h = f"<em>{h}</em>"
	if negrito:
		h = f"<strong>{h}</strong>"
	return h


def _paragrafo(p: ET.Element, num: Numeracao, estilos_num: dict) -> str:
	ppr = p.find(f"{W}pPr")
	estilo = ""
	alinhamento = ""
	num_id, nivel = None, 0
	if ppr is not None:
		st = ppr.find(f"{W}pStyle")
		estilo = st.get(f"{W}val", "") if st is not None else ""
		jc = ppr.find(f"{W}jc")
		alinhamento = ALINHAMENTO.get(jc.get(f"{W}val", "")) if jc is not None else ""
		npr = ppr.find(f"{W}numPr")
		if npr is not None:
			i = npr.find(f"{W}numId")
			lv = npr.find(f"{W}ilvl")
			num_id = i.get(f"{W}val") if i is not None else None
			nivel = int(lv.get(f"{W}val", "0")) if lv is not None else 0
	if num_id is None and estilo in estilos_num:
		num_id, nivel = estilos_num[estilo]
	excluidos = _excluido(p)
	trechos = [t for r, t in _runs_com_id(p) if r not in excluidos]
	conteudo = _html_trechos(trechos)
	estilo_css = f' style="text-align:{alinhamento}"' if alinhamento else ""
	if num_id and num_id != "0" and conteudo.strip():
		marcador = num.proximo(num_id, nivel)
		return (
			f'<p class="item nivel-{nivel}"{estilo_css}><span class="marcador">{html.escape(marcador)}</span> '
			f"{conteudo}</p>"
		)
	if not conteudo.strip():
		return '<p class="vazio"></p>'
	return f"<p{estilo_css}>{conteudo}</p>"


def _runs_com_id(p: ET.Element):
	for r in p.iter(f"{W}r"):
		for t in _trechos_do_run(r):
			yield id(r), t


def _trechos_do_run(r: ET.Element):
	rpr = r.find(f"{W}rPr")
	fmt = (_ligado(rpr, "b"), _ligado(rpr, "i"), _ligado(rpr, "u"))
	for el in r:
		if el.tag == f"{W}t":
			yield (el.text or "", *fmt)
		elif el.tag == f"{W}tab":
			yield ("\t", *fmt)
		elif el.tag in (f"{W}br", f"{W}cr"):
			yield ("\n", *fmt)


def _tabela(t: ET.Element, num: Numeracao, estilos_num: dict) -> str:
	linhas = []
	for tr in t.findall(f"{W}tr"):
		celulas = []
		for tc in tr.findall(f"{W}tc"):
			dentro = "".join(_paragrafo(p, num, estilos_num) for p in tc.findall(f"{W}p"))
			celulas.append(f"<td>{dentro}</td>")
		linhas.append(f"<tr>{''.join(celulas)}</tr>")
	return f'<table class="tabela">{"".join(linhas)}</table>'


def converter(conteudo: bytes) -> str:
	"""HTML do corpo do documento. Linhas em branco seguidas viram uma só."""
	if len(conteudo) > MAX_ARQUIVO:
		raise DocxInvalidoError("Arquivo maior que 10 MB.")
	try:
		z = zipfile.ZipFile(io.BytesIO(conteudo))
	except zipfile.BadZipFile as exc:
		raise DocxInvalidoError("Não é um arquivo .docx (Word).") from exc
	with z:
		doc = _xml(z, "word/document.xml")
		if doc is None:
			raise DocxInvalidoError("Não é um arquivo .docx (Word): falta o documento.")
		num = _numeracao(_xml(z, "word/numbering.xml"))
		estilos_num = _numeracao_dos_estilos(_xml(z, "word/styles.xml"))
	corpo = doc.find(f"{W}body")
	if corpo is None:
		return ""
	partes: list[str] = []
	for el in corpo:
		if el.tag == f"{W}p":
			partes.append(_paragrafo(el, num, estilos_num))
		elif el.tag == f"{W}tbl":
			partes.append(_tabela(el, num, estilos_num))
	saida: list[str] = []
	for parte in partes:
		if parte == '<p class="vazio"></p>' and (not saida or saida[-1] == parte):
			continue
		saida.append(parte)
	while saida and saida[-1] == '<p class="vazio"></p>':
		saida.pop()
	return "\n".join(saida)


def texto_simples(html_texto: str) -> list[str]:
	"""Parágrafos em texto puro (sem tags), para a busca de marcadores esquecidos."""
	blocos = re.split(r"</p>|<br\s*/?>|</td>|</li>|</h\d>", html_texto)
	saida = []
	for b in blocos:
		t = html.unescape(re.sub(r"<[^>]+>", "", b)).strip()
		if t:
			saida.append(t)
	return saida
