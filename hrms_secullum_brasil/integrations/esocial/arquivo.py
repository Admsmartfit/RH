"""Leitura do arquivo baixado no portal do eSocial (Download > Solicitação): ZIP (às vezes com ZIP dentro) ou XML
solto, com um ou vários eventos e o recibo junto. Python puro (docs/PRD-conferencia-folha-esocial.md).

Proteções: tamanho total descompactado, número de arquivos, profundidade de ZIP dentro de ZIP e o parser seguro
(`xml_seguro`: sem DTD/entidades). Devolve cada evento como bytes de XML para `ingestion/esocial.gravar`.
"""

import io
import zipfile
from dataclasses import dataclass, field

from lxml import etree

from hrms_secullum_brasil.integrations.esocial import xml_seguro as x
from hrms_secullum_brasil.integrations.esocial.eventos import TIPOS

MAX_ARQUIVO = 60 * 1024 * 1024  # o que se aceita no upload
MAX_DESCOMPACTADO = 400 * 1024 * 1024
MAX_ARQUIVOS = 20000
MAX_PROFUNDIDADE = 3


class ArquivoInvalidoError(Exception):
	pass


@dataclass
class Leitura:
	eventos: list = field(default_factory=list)  # bytes de cada evento
	ignorados: int = 0  # arquivos que não são evento do eSocial
	cnpjs: set = field(default_factory=set)  # raiz (8 dígitos) dos empregadores encontrados


def _so_digitos(valor: str) -> str:
	return "".join(c for c in str(valor or "") if c.isdigit())


def cnpj_raiz_do_evento(evt) -> str:
	ide = x.filho(evt, "ideEmpregador")
	return _so_digitos(x.texto(ide, "nrInsc"))[:8] if ide is not None else ""


def _maior_envoltorio(evt):
	"""Sobe a partir do evt enquanto o ancestral só contém este evento: leva junto o recibo (retornoEvento,
	retornoProcessamento) quando o portal os põe lado a lado."""
	atual = evt
	while True:
		pai = atual.getparent()
		if pai is None:
			return atual
		evts = [n for n in pai.iter() if x.local(n) in TIPOS]
		if len(evts) > 1:
			return atual
		atual = pai


def eventos_do_xml(conteudo: bytes, leitura: Leitura) -> None:
	try:
		raiz = x.ler(conteudo)
	except x.XmlInvalidoError:
		leitura.ignorados += 1
		return
	achou = False
	for evt in [n for n in raiz.iter() if x.local(n) in TIPOS]:
		achou = True
		raiz_cnpj = cnpj_raiz_do_evento(evt)
		if raiz_cnpj:
			leitura.cnpjs.add(raiz_cnpj)
		leitura.eventos.append(etree.tostring(_maior_envoltorio(evt), encoding="utf-8"))
	if not achou:
		leitura.ignorados += 1


def ler(conteudo: bytes, nome: str = "") -> Leitura:
	"""Todos os eventos do arquivo (ZIP ou XML)."""
	if len(conteudo) > MAX_ARQUIVO:
		raise ArquivoInvalidoError("Arquivo grande demais (máximo de 60 MB).")
	leitura = Leitura()
	total = [0, 0]  # bytes descompactados, arquivos

	def abrir(dados: bytes, profundidade: int) -> None:
		if zipfile.is_zipfile(io.BytesIO(dados)):
			if profundidade > MAX_PROFUNDIDADE:
				raise ArquivoInvalidoError("ZIP dentro de ZIP demais.")
			with zipfile.ZipFile(io.BytesIO(dados)) as z:
				for info in z.infolist():
					if info.is_dir():
						continue
					total[0] += info.file_size
					total[1] += 1
					if total[0] > MAX_DESCOMPACTADO or total[1] > MAX_ARQUIVOS:
						raise ArquivoInvalidoError("O arquivo descompactado é grande demais.")
					abrir(z.read(info), profundidade + 1)
			return
		eventos_do_xml(dados, leitura)

	try:
		abrir(conteudo, 0)
	except zipfile.BadZipFile as exc:
		raise ArquivoInvalidoError("O ZIP está corrompido.") from exc
	if not leitura.eventos:
		raise ArquivoInvalidoError(
			f"Nenhum evento do eSocial encontrado em {nome or 'arquivo'}. Use o arquivo baixado em Download > Consulta."
		)
	return leitura
