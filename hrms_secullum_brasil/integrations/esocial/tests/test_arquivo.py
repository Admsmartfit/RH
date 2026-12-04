import io
import zipfile

import pytest

from hrms_secullum_brasil.integrations.esocial import arquivo as a
from hrms_secullum_brasil.integrations.esocial import exemplos as ex
from hrms_secullum_brasil.integrations.esocial.eventos import ler_evento

CPF = "11122233344"


def _zip(arquivos: dict) -> bytes:
	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w") as z:
		for nome, dados in arquivos.items():
			z.writestr(nome, dados)
	return buf.getvalue()


def test_zip_com_zip_dentro_e_lixo_ignorado():
	adm = ex.admissao("A1", CPF, "2026-11-03", "2000.00", recibo="r1")
	rem = ex.remuneracao("R1", CPF, "2026-11", [("1", "100.00", None)], recibo="r2")
	dentro = _zip({"rem.xml": rem})
	leitura = a.ler(_zip({"adm.xml": adm, "outro.zip": dentro, "leia-me.txt": b"oi"}), "pacote.zip")
	ids = sorted(ler_evento(e).id for e in leitura.eventos)
	assert ids == ["A1", "R1"]
	assert leitura.ignorados == 1
	assert leitura.cnpjs == {"11222333"}


def test_lote_com_varios_eventos_num_xml_so():
	adm = ex.admissao("A1", CPF, "2026-11-03", "2000.00").decode()
	rem = ex.remuneracao("R1", CPF, "2026-11", [("1", "100.00", None)]).decode()
	limpar = lambda t: t.split("?>", 1)[-1]  # noqa: E731
	lote = f"<lote>{limpar(adm)}{limpar(rem)}</lote>".encode()
	leitura = a.ler(lote, "lote.xml")
	assert sorted(ler_evento(e).id for e in leitura.eventos) == ["A1", "R1"]


def test_sem_evento_e_arquivo_grande_sao_recusados(monkeypatch):
	with pytest.raises(a.ArquivoInvalidoError):
		a.ler(_zip({"x.txt": b"nada"}))
	monkeypatch.setattr(a, "MAX_DESCOMPACTADO", 10)
	with pytest.raises(a.ArquivoInvalidoError):
		a.ler(_zip({"adm.xml": ex.admissao("A1", CPF, "2026-11-03", "2000.00")}))


def test_entidade_externa_nao_passa():
	ruim = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><x>&e;</x>'
	with pytest.raises(a.ArquivoInvalidoError):
		a.ler(ruim)
