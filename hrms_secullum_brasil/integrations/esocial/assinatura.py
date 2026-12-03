"""Certificado A1 (.pfx) e assinatura XMLDSig dos pedidos de consulta/download do eSocial.

Assinatura envelopada no elemento raiz `eSocial`: Reference URI="", transformações enveloped + C14N 1.0, digest
SHA-256 e RSA-SHA256 (o padrão do Manual de Orientação do Desenvolvedor do eSocial).
"""

import base64
import hashlib
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import pkcs12
from lxml import etree

DS = "http://www.w3.org/2000/09/xmldsig#"
C14N = "http://www.w3.org/TR/2001/REC-xml-c14n-20010315"
ENVELOPED = "http://www.w3.org/2000/09/xmldsig#enveloped-signature"
RSA_SHA256 = "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"
SHA256 = "http://www.w3.org/2001/04/xmlenc#sha256"


class CertificadoError(ValueError):
	pass


@dataclass(frozen=True)
class Certificado:
	chave: object  # RSAPrivateKey
	certificado: object  # x509.Certificate
	cadeia: tuple = ()

	@property
	def titular(self) -> str:
		return self.certificado.subject.rfc4514_string()

	@property
	def valido_ate(self) -> datetime:
		return self.certificado.not_valid_after_utc

	def vencido(self, agora: datetime | None = None) -> bool:
		return (agora or datetime.now(timezone.utc)) > self.valido_ate

	def der_base64(self) -> str:
		return base64.b64encode(self.certificado.public_bytes(serialization.Encoding.DER)).decode()


def carregar_pfx(conteudo: bytes, senha: str) -> Certificado:
	try:
		chave, cert, cadeia = pkcs12.load_key_and_certificates(conteudo, (senha or "").encode())
	except ValueError as exc:
		raise CertificadoError("Não foi possível abrir o certificado: confira o arquivo e a senha.") from exc
	if chave is None or cert is None:
		raise CertificadoError("O arquivo não tem a chave privada e o certificado (precisa ser um A1 .pfx).")
	return Certificado(chave, cert, tuple(cadeia or ()))


@contextmanager
def arquivos_pem(cert: Certificado) -> Iterator[tuple[str, str]]:
	"""(certificado.pem, chave.pem) temporários para o TLS mútuo do `requests`; apagados ao sair."""
	pasta = tempfile.mkdtemp(prefix="esocial-")
	caminho_cert = os.path.join(pasta, "cert.pem")
	caminho_chave = os.path.join(pasta, "chave.pem")
	try:
		with open(caminho_cert, "wb") as f:
			f.write(cert.certificado.public_bytes(serialization.Encoding.PEM))
			for extra in cert.cadeia:
				f.write(extra.public_bytes(serialization.Encoding.PEM))
		descritor = os.open(caminho_chave, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
		with os.fdopen(descritor, "wb") as f:
			f.write(
				cert.chave.private_bytes(
					serialization.Encoding.PEM,
					serialization.PrivateFormat.TraditionalOpenSSL,
					serialization.NoEncryption(),
				)
			)
		yield caminho_cert, caminho_chave
	finally:
		for caminho in (caminho_cert, caminho_chave):
			if os.path.exists(caminho):
				os.remove(caminho)
		os.rmdir(pasta)


def _c14n(no) -> bytes:
	return etree.tostring(no, method="c14n", exclusive=False, with_comments=False)


def _sub(pai, nome: str, **atributos):
	return etree.SubElement(pai, f"{{{DS}}}{nome}", **atributos)


def assinar(raiz: etree._Element, cert: Certificado) -> etree._Element:
	"""Acrescenta a <Signature> envelopada ao fim de `raiz` (alterado no lugar e devolvido)."""
	digest = base64.b64encode(hashlib.sha256(_c14n(raiz)).digest()).decode()
	assinatura = etree.SubElement(raiz, f"{{{DS}}}Signature", nsmap={None: DS})
	info = _sub(assinatura, "SignedInfo")
	_sub(info, "CanonicalizationMethod", Algorithm=C14N)
	_sub(info, "SignatureMethod", Algorithm=RSA_SHA256)
	ref = _sub(info, "Reference", URI="")
	transforms = _sub(ref, "Transforms")
	_sub(transforms, "Transform", Algorithm=ENVELOPED)
	_sub(transforms, "Transform", Algorithm=C14N)
	_sub(ref, "DigestMethod", Algorithm=SHA256)
	_sub(ref, "DigestValue").text = digest
	valor = cert.chave.sign(_c14n(info), padding.PKCS1v15(), hashes.SHA256())
	_sub(assinatura, "SignatureValue").text = base64.b64encode(valor).decode()
	x509 = _sub(_sub(assinatura, "KeyInfo"), "X509Data")
	_sub(x509, "X509Certificate").text = cert.der_base64()
	return raiz


def conferir(raiz: etree._Element, cert: Certificado) -> bool:
	"""Confere uma assinatura feita por `assinar` (usado nos testes)."""
	copia = etree.fromstring(etree.tostring(raiz))
	assinatura = copia.find(f"{{{DS}}}Signature")
	if assinatura is None:
		return False
	info = assinatura.find(f"{{{DS}}}SignedInfo")
	valor = base64.b64decode(assinatura.findtext(f"{{{DS}}}SignatureValue"))
	digest = info.findtext(f".//{{{DS}}}DigestValue")
	copia.remove(assinatura)
	if base64.b64encode(hashlib.sha256(_c14n(copia)).digest()).decode() != digest:
		return False
	try:
		cert.certificado.public_key().verify(valor, _c14n(info), padding.PKCS1v15(), hashes.SHA256())
	except Exception:
		return False
	return True
