"""Leitura segura de XML (sem entidades externas, sem rede, com limite de tamanho) e busca por nome local, que
ignora a versão do namespace do eSocial (v_S_01_02_00, v_S_01_03_00...)."""

from lxml import etree

TAMANHO_MAXIMO = 5 * 1024 * 1024  # 5 MB por documento


class XmlInvalidoError(ValueError):
	pass


_PARSER = etree.XMLParser(
	resolve_entities=False, no_network=True, huge_tree=False, remove_blank_text=True, load_dtd=False
)


def ler(conteudo: bytes | str) -> etree._Element:
	dados = conteudo.encode("utf-8") if isinstance(conteudo, str) else conteudo
	if len(dados) > TAMANHO_MAXIMO:
		raise XmlInvalidoError("XML maior que o limite")
	if b"<!DOCTYPE" in dados[:2048].upper() or b"<!ENTITY" in dados.upper():
		raise XmlInvalidoError("XML com DOCTYPE/ENTITY não é aceito")
	try:
		return etree.fromstring(dados, parser=_PARSER)
	except etree.XMLSyntaxError as exc:
		raise XmlInvalidoError(f"XML inválido: {exc}") from exc


def local(no) -> str:
	return etree.QName(no).localname if isinstance(no.tag, str) else ""


def filhos(no, nome: str) -> list:
	return [x for x in no if local(x) == nome]


def filho(no, nome: str):
	for x in no:
		if local(x) == nome:
			return x
	return None


def todos(no, nome: str) -> list:
	return [x for x in no.iter() if local(x) == nome]


def primeiro(no, nome: str):
	for x in no.iter():
		if local(x) == nome:
			return x
	return None


def texto(no, *caminho: str, padrao: str = "") -> str:
	"""Texto do primeiro descendente pelo caminho de nomes locais (cada passo busca em qualquer profundidade)."""
	atual = no
	for nome in caminho:
		if atual is None:
			return padrao
		atual = primeiro(atual, nome)
	if atual is None or atual.text is None:
		return padrao
	return atual.text.strip()
