"""Recibo de salário (Prosoft) x Fechamento de Ponto (docs/PRD-conferencia-recibo.md). Dados inventados."""

from decimal import Decimal as D

from hrms_secullum_brasil.engine.conferencia_recibo import ColaboradorRecibo, conferir, resumo
from hrms_secullum_brasil.engine.recibo_prosoft import Palavra, ler, mesmo_nome

# Cabeçalho nas mesmas posições do recibo real (x do PDF); y cresce para cima.
X_REF, X_VEN, X_DES = 291.4, 355.0, 441.1


def _via(pagina, topo, codigo, nome, itens, totais, liquido, folha="1/1", pis=""):
	p = [
		Palavra(pagina, 124.9, topo, "RECIBO DE PAGAMENTO DE SAL\ufffdRIO"),
		Palavra(pagina, 384.0, topo - 12.6, "CNPJ: 00.000.000/0001-91"),
		Palavra(pagina, 431.5, topo - 26.1, "Folha:"),
		Palavra(pagina, 455.9, topo - 26.2, folha),
		Palavra(pagina, 376.6, topo - 36.6, "01/11/2030 A 30/11/2030"),
		Palavra(pagina, 27.0, topo - 60.6, f"{codigo} - {nome}"),
		Palavra(pagina, 30.8, topo - 93.6, "Cod"),
		Palavra(pagina, X_REF, topo - 93.6, "Refer\ufffdncia"),
		Palavra(pagina, X_VEN, topo - 93.6, "Vencimentos"),
		Palavra(pagina, X_DES, topo - 93.6, "Descontos"),
	]
	y = topo - 108
	for cod, desc, ref, ven, dsc in itens:
		p.append(Palavra(pagina, 35.5, y, cod))
		p.append(Palavra(pagina, 58.8, y, desc))
		if ref:
			p.append(Palavra(pagina, 312.2, y, ref))
		if ven:
			p.append(Palavra(pagina, 373.6, y, ven))
		if dsc:
			p.append(Palavra(pagina, 457.6, y, dsc))
		y -= 14.3
	if totais:
		p += [Palavra(pagina, 373.3, topo - 285, totais[0]), Palavra(pagina, 457.7, topo - 285, totais[1])]
	p.append(Palavra(pagina, 28.7, topo - 309.6, f"Admiss\ufffdo: 01/01/2030 Nro.PIS/CI: {pis} DEP. SF:"))
	p.append(Palavra(pagina, 345.8, topo - 309.6, "Valor L\ufffdquido:"))
	p.append(Palavra(pagina, 450.4, topo - 309.1, liquido))
	p.append(Palavra(pagina, 41.3, topo - 333.3, "1.000,00 1.200,00 1.200,00 96,00 1.100,00 0,00"))
	p.append(Palavra(pagina, 504.4, topo - 332.2, "DECLARO TER RECEBIDO"))
	return p


ITENS = [
	("1", "SALARIO", "30,00", "1.000,00", None),
	("163", "HORAS EXTRAS 100%", "8,00", "200,00", None),
	("90", "INSS", "9,00", None, "90,00"),
	("9981", "FALTAS INJUST. EM HORAS", "1,00", None, "10,00"),
]


def _pdf():
	# página 0: duas vias do mesmo recibo; páginas 1 e 2: um recibo que continua na página seguinte
	pal = _via(0, 806, "000000001", "JOS\ufffd DA SILVA", ITENS, ("1.200,00", "100,00"), "1.100,00")
	pal += _via(0, 386, "000000001", "JOS\ufffd DA SILVA", ITENS, ("1.200,00", "100,00"), "1.100,00")
	pal += _via(1, 806, "000000002", "MARIA SOUZA", ITENS[:2], None, "CONTINUA", "1/2", "12345678901")
	pal += _via(
		2,
		806,
		"000000002",
		"MARIA SOUZA",
		ITENS[2:],
		("1.200,00", "100,00"),
		"1.100,00",
		"2/2",
		"12345678901",
	)
	return pal


def test_le_vias_e_continuacao():
	rs = ler(_pdf())
	assert [r.codigo for r in rs] == ["1", "2"]
	um, dois = rs
	assert um.competencia == "2030-11" and um.liquido == D("1100.00") and um.problemas() == []
	assert [li.codigo for li in dois.linhas] == ["1", "163", "90", "9981"]
	assert dois.total_vencimentos == D("1200.00") and dois.pis == "12345678901"
	assert dois.bases["fgts_mes"] == D("96.00")
	hora_extra = dois.linhas[1]
	assert (hora_extra.referencia, hora_extra.vencimento, hora_extra.desconto) == (
		D("8.00"),
		D("200.00"),
		None,
	)
	assert dois.linhas[3].desconto == D("10.00")


def test_nome_com_acento_perdido():
	assert mesmo_nome("JOS\ufffd DA SILVA", "José da Silva")
	assert not mesmo_nome("JOS\ufffd DA SILVA", "Josefa da Silva")


def test_confere_com_o_fechamento():
	colabs = [
		ColaboradorRecibo("E1", "José da Silva", rubricas={"163": D("200.00"), "9981": D("12.00")}),
		ColaboradorRecibo("E2", "Outra Pessoa", pis="12345678901", rubricas={"170": D("5.00")}),
		ColaboradorRecibo("E3", "Sem Recibo", rubricas={"163": D("50")}),
	]
	achados = conferir(colabs, ler(_pdf()), codigos_do_ponto={"163", "170", "9981"})
	por = {(a.regra, a.employee, a.codigo) for a in achados}
	assert ("REC-RUB", "E1", "9981") in por  # falta: ponto 12,00 x recibo 10,00
	assert ("REC-RUB", "E1", "163") not in por  # hora extra confere
	assert ("REC-RUB-AUSENTE", "E2", "170") in por  # casou pelo PIS, sem o adicional noturno
	assert ("REC-RUB-EXTRA", "E2", "163") in por  # hora extra no recibo sem vir do ponto
	assert ("REC-SEM-RECIBO", "E3", "") in por
	assert resumo(achados)["erro"] == 3


def test_recibo_sem_funcionario_e_conta_errada():
	pal = _via(0, 806, "000000009", "NINGUEM", ITENS, ("1.300,00", "100,00"), "1.100,00")
	achados = conferir([], ler(pal))
	assert {a.regra for a in achados} == {"REC-SEM-COLAB", "REC-INTERNO"}
