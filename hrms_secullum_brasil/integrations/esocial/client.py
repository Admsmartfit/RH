"""Cliente dos webservices de **consulta e download** de eventos do eSocial (só leitura). Python puro.

- TLS mútuo com o certificado A1 da empresa; o pedido vai assinado (XMLDSig, `assinatura.assinar`).
- `consultar_trabalhador(cpf, inicio, fim)` e `consultar_empregador(tipo, competencia)` devolvem os identificadores
  (Id do evento e número do recibo); `baixar(ids)` devolve o XML de cada evento (até 10 por pedido).
- Retry com backoff em falha de rede e 5xx; erro de negócio do eSocial (cdResposta diferente de 200/201) vira
  `ESocialRespostaError` com o código e a mensagem.
- Endereços e ações SOAP em `SERVICOS`/`AMBIENTES` (Manual de Orientação do Desenvolvedor, "Download de eventos").
  Conferir a versão do serviço no primeiro uso em produção restrita.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

import requests
from lxml import etree

from hrms_secullum_brasil.integrations.esocial import xml_seguro as x
from hrms_secullum_brasil.integrations.esocial.assinatura import Certificado, arquivos_pem, assinar

PRODUCAO = "producao"
RESTRITA = "restrita"
AMBIENTES = {
	PRODUCAO: "https://webservices.download.esocial.gov.br/servicos/empregador/dwlcirurgico",
	RESTRITA: "https://webservices.producaorestrita.esocial.gov.br/servicos/empregador/dwlcirurgico",
}
_ACAO_CONSULTA = (
	"http://www.esocial.gov.br/servicos/empregador/consulta/identificadores-eventos/v1_0_0/"
	"ServicoConsultarIdentificadoresEventos/"
)
_ACAO_DOWNLOAD = "http://www.esocial.gov.br/servicos/empregador/download/solicitacao/v1_0_0/ServicoSolicitarDownloadEventos/"
SERVICOS = {
	"trabalhador": (
		"WsConsultarIdentificadoresEventos.svc",
		_ACAO_CONSULTA + "ConsultarIdentificadoresEventosTrabalhador",
		"http://www.esocial.gov.br/schema/consulta/identificadores-eventos/trabalhador/v1_0_0",
		"ConsultarIdentificadoresEventosTrabalhador",
	),
	"empregador": (
		"WsConsultarIdentificadoresEventos.svc",
		_ACAO_CONSULTA + "ConsultarIdentificadoresEventosEmpregador",
		"http://www.esocial.gov.br/schema/consulta/identificadores-eventos/empregador/v1_0_0",
		"ConsultarIdentificadoresEventosEmpregador",
	),
	"download": (
		"WsSolicitarDownloadEventos.svc",
		_ACAO_DOWNLOAD + "SolicitarDownloadEventosPorId",
		"http://www.esocial.gov.br/schema/download/solicitacao/id/v1_0_0",
		"SolicitarDownloadEventosPorId",
	),
}
_SERVICO_NS = {
	"trabalhador": "http://www.esocial.gov.br/servicos/empregador/consulta/identificadores-eventos/v1_0_0",
	"empregador": "http://www.esocial.gov.br/servicos/empregador/consulta/identificadores-eventos/v1_0_0",
	"download": "http://www.esocial.gov.br/servicos/empregador/download/solicitacao/v1_0_0",
}
SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
MAX_IDS_POR_DOWNLOAD = 50  # manual do desenvolvedor v1.16, 7.8.12: id 1..50
RESPOSTAS_OK = {"200", "201", "202", "203"}
SEM_REGISTROS = "406"  # "Não foram encontrados registros": consulta vazia, não é erro


class ESocialError(Exception):
	pass


class ESocialIndisponivelError(ESocialError):
	pass


class ESocialRespostaError(ESocialError):
	def __init__(self, codigo: str, mensagem: str):
		super().__init__(f"eSocial respondeu {codigo}: {mensagem}")
		self.codigo = codigo
		self.mensagem = mensagem


@dataclass(frozen=True)
class ConfigESocial:
	cnpj: str  # CNPJ da empresa (o raiz, 8 dígitos, é o que vai no pedido)
	ambiente: str = PRODUCAO
	timeout: float = 60
	max_tentativas: int = 3
	backoff_inicial: float = 2.0

	@property
	def cnpj_raiz(self) -> str:
		return "".join(c for c in self.cnpj if c.isdigit())[:8]


@dataclass(frozen=True)
class Pagina:
	ids: list
	total: int = 0  # qtdeTotEvtsConsulta
	ultimo: datetime | None = None  # dhUltimoEvtRetornado: dtIni da próxima página quando total > 50


@dataclass(frozen=True)
class Identificador:
	id: str
	recibo: str = ""


@dataclass
class ChamadaESocial:
	servico: str
	tentativas: int
	duracao_ms: int
	erro: str | None = None
	extras: dict = field(default_factory=dict)


def _el(pai, ns: str, nome: str, texto: str | None = None):
	no = etree.SubElement(pai, f"{{{ns}}}{nome}")
	if texto is not None:
		no.text = texto
	return no


def _quando(valor, fim: bool) -> str:
	if isinstance(valor, datetime):
		return f"{valor:%Y-%m-%dT%H:%M:%S}"
	return f"{valor:%Y-%m-%d}T{'23:59:59' if fim else '00:00:00'}"


def pedido_trabalhador(cnpj_raiz: str, cpf: str, inicio, fim) -> etree._Element:
	"""`inicio`/`fim` = data/hora de RECEPÇÃO do evento (até 31 dias; fim até 1h antes de agora)."""
	ns = SERVICOS["trabalhador"][2]
	raiz = etree.Element(f"{{{ns}}}eSocial", nsmap={None: ns})
	consulta = _el(raiz, ns, "consultaIdentificadoresEvts")
	ide = _el(consulta, ns, "ideEmpregador")
	_el(ide, ns, "tpInsc", "1")
	_el(ide, ns, "nrInsc", cnpj_raiz)
	trab = _el(consulta, ns, "consultaEvtsTrabalhador")
	_el(trab, ns, "cpfTrab", "".join(c for c in cpf if c.isdigit()))
	_el(trab, ns, "dtIni", _quando(inicio, False))
	_el(trab, ns, "dtFim", _quando(fim, True))
	return raiz


def pedido_empregador(cnpj_raiz: str, tipo_evento: str, competencia: str) -> etree._Element:
	"""`tipo_evento` como 'S-1200'; `competencia` 'AAAA-MM'."""
	ns = SERVICOS["empregador"][2]
	raiz = etree.Element(f"{{{ns}}}eSocial", nsmap={None: ns})
	consulta = _el(raiz, ns, "consultaIdentificadoresEvts")
	ide = _el(consulta, ns, "ideEmpregador")
	_el(ide, ns, "tpInsc", "1")
	_el(ide, ns, "nrInsc", cnpj_raiz)
	evts = _el(consulta, ns, "consultaEvtsEmpregador")
	_el(evts, ns, "tpEvt", tipo_evento)
	_el(evts, ns, "perApur", competencia)
	return raiz


def pedido_download(cnpj_raiz: str, ids: list[str]) -> etree._Element:
	ns = SERVICOS["download"][2]
	raiz = etree.Element(f"{{{ns}}}eSocial", nsmap={None: ns})
	download = _el(raiz, ns, "download")
	ide = _el(download, ns, "ideEmpregador")
	_el(ide, ns, "tpInsc", "1")
	_el(ide, ns, "nrInsc", cnpj_raiz)
	solic = _el(download, ns, "solicDownloadEvtsPorId")
	for i in ids:
		_el(solic, ns, "id", i)
	return raiz


def envelope(servico: str, pedido_assinado: etree._Element) -> bytes:
	"""SOAP 1.1: Body > <Operacao> > <consulta|solicitacao> > eSocial assinado."""
	ns_servico = _SERVICO_NS[servico]
	operacao = SERVICOS[servico][3]
	env = etree.Element(f"{{{SOAP}}}Envelope", nsmap={"soapenv": SOAP, "v1": ns_servico})
	etree.SubElement(env, f"{{{SOAP}}}Header")
	corpo = etree.SubElement(env, f"{{{SOAP}}}Body")
	op = etree.SubElement(corpo, f"{{{ns_servico}}}{operacao}")
	embrulho = etree.SubElement(
		op, f"{{{ns_servico}}}{'solicitacao' if servico == 'download' else 'consulta'}"
	)
	embrulho.append(pedido_assinado)
	return etree.tostring(env, xml_declaration=True, encoding="utf-8")


def ler_status(raiz) -> tuple[str, str]:
	status = x.primeiro(raiz, "status")
	if status is None:
		return "", ""
	return x.texto(status, "cdResposta"), x.texto(status, "descResposta")


def _data_hora(texto: str) -> datetime | None:
	if not texto:
		return None
	try:
		return datetime.fromisoformat(texto.strip()[:19])
	except ValueError:
		return None


def ler_pagina(resposta: bytes) -> Pagina:
	"""Identificadores + total + data do último (para a próxima página)."""
	raiz = x.ler(resposta)
	codigo, _mensagem = ler_status(raiz)
	if codigo == SEM_REGISTROS:
		return Pagina([], 0, None)
	ids = ler_identificadores(resposta)
	ret = x.primeiro(raiz, "retornoIdentificadoresEvts")
	total = int(x.texto(ret, "qtdeTotEvtsConsulta") or len(ids)) if ret is not None else len(ids)
	ultimo = _data_hora(x.texto(ret, "dhUltimoEvtRetornado")) if ret is not None else None
	return Pagina(ids, total, ultimo)


def ler_identificadores(resposta: bytes) -> list[Identificador]:
	raiz = x.ler(resposta)
	codigo, mensagem = ler_status(raiz)
	if codigo == SEM_REGISTROS:
		return []
	if codigo and codigo not in RESPOSTAS_OK:
		raise ESocialRespostaError(codigo, mensagem)
	saida = []
	for no in x.todos(raiz, "identificadoresEvts") or [raiz]:
		for ident in [
			n for n in no.iter() if x.local(n).lower() in ("identificadorevt", "identificadorevento")
		]:
			ide = x.texto(ident, "id")
			if ide:
				saida.append(Identificador(ide, x.texto(ident, "nrRec")))
	vistos, unicos = set(), []
	for i in saida:
		if i.id not in vistos:
			vistos.add(i.id)
			unicos.append(i)
	return unicos


def ler_download(resposta: bytes) -> list[bytes]:
	"""O XML de cada evento (o elemento `eSocial` que contém um `evt...`), como bytes."""
	raiz = x.ler(resposta)
	codigo, mensagem = ler_status(raiz)
	if codigo and codigo not in RESPOSTAS_OK:
		raise ESocialRespostaError(codigo, mensagem)
	eventos = []
	for no in raiz.iter():
		if x.local(no) == "eSocial" and any(x.local(f).startswith("evt") for f in no):
			eventos.append(etree.tostring(no, encoding="utf-8"))
	# alguns retornos trazem o evento como texto (CDATA) dentro de <evt>
	for evt in x.todos(raiz, "evt"):
		if evt.text and "<" in evt.text and not len(evt):
			try:
				interno = x.ler(evt.text.strip())
			except x.XmlInvalidoError:
				continue
			alvo = interno if x.local(interno) == "eSocial" else x.primeiro(interno, "eSocial")
			if alvo is not None:
				eventos.append(etree.tostring(alvo, encoding="utf-8"))
	return eventos


def _soap_fault(conteudo: bytes) -> str | None:
	try:
		raiz = x.ler(conteudo)
	except x.XmlInvalidoError:
		return None
	falha = x.primeiro(raiz, "Fault")
	return (x.texto(falha, "faultstring") or "falha SOAP") if falha is not None else None


class ClienteESocial:
	def __init__(
		self,
		config: ConfigESocial,
		certificado: Certificado,
		sessao: requests.Session | None = None,
		registrar: Callable[[ChamadaESocial], None] | None = None,
		dormir: Callable[[float], None] = time.sleep,
	):
		if config.ambiente not in AMBIENTES:
			raise ValueError(f"Ambiente desconhecido: {config.ambiente}")
		self.config = config
		self.certificado = certificado
		self.sessao = sessao or requests.Session()
		self.registrar = registrar
		self.dormir = dormir

	# ------------------------------------------------------------------ operações

	def consultar_trabalhador(self, cpf: str, inicio, fim) -> list[Identificador]:
		return self.consultar_trabalhador_pagina(cpf, inicio, fim).ids

	def consultar_trabalhador_pagina(self, cpf: str, inicio, fim) -> Pagina:
		"""Uma página (até 50) da consulta por CPF. Cada chamada conta 1 dos 10 acessos do dia."""
		pedido = pedido_trabalhador(self.config.cnpj_raiz, cpf, inicio, fim)
		return ler_pagina(self._chamar("trabalhador", pedido))

	def consultar_empregador(self, tipo_evento: str, competencia: str) -> list[Identificador]:
		pedido = pedido_empregador(self.config.cnpj_raiz, tipo_evento, competencia)
		return ler_identificadores(self._chamar("empregador", pedido))

	def baixar(self, ids: list[str]) -> list[bytes]:
		eventos = []
		for i in range(0, len(ids), MAX_IDS_POR_DOWNLOAD):
			pedido = pedido_download(self.config.cnpj_raiz, ids[i : i + MAX_IDS_POR_DOWNLOAD])
			eventos += ler_download(self._chamar("download", pedido))
		return eventos

	# ------------------------------------------------------------------ transporte

	def _chamar(self, servico: str, pedido: etree._Element) -> bytes:
		arquivo, acao, _ns, _op = SERVICOS[servico]
		url = f"{AMBIENTES[self.config.ambiente]}/{arquivo}"
		corpo = envelope(servico, assinar(pedido, self.certificado))
		cabecalhos = {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"{acao}"'}
		inicio = time.monotonic()
		erro = None
		tentativa = 0
		try:
			with arquivos_pem(self.certificado) as cert:
				while True:
					tentativa += 1
					try:
						r = self.sessao.post(
							url, data=corpo, headers=cabecalhos, cert=cert, timeout=self.config.timeout
						)
					except (requests.ConnectionError, requests.Timeout) as exc:
						if tentativa >= self.config.max_tentativas:
							raise ESocialIndisponivelError(f"eSocial fora do ar: {exc}") from exc
					else:
						falha = _soap_fault(r.content) if r.status_code >= 500 else None
						if falha:  # erro de negócio/assinatura vem como SOAP Fault (HTTP 500): sem retry
							raise ESocialRespostaError("SOAP", falha)
						if r.status_code < 500:
							if r.status_code >= 400 and not r.content:
								raise ESocialError(f"HTTP {r.status_code} do eSocial")
							return r.content
						if tentativa >= self.config.max_tentativas:
							raise ESocialIndisponivelError(f"eSocial respondeu HTTP {r.status_code}")
					self.dormir(self.config.backoff_inicial * 2 ** (tentativa - 1))
		except ESocialError as exc:
			erro = str(exc)
			raise
		finally:
			if self.registrar:
				self.registrar(
					ChamadaESocial(servico, tentativa, int((time.monotonic() - inicio) * 1000), erro)
				)
