"""XMLs fictícios de eventos do eSocial (CPF/CNPJ inventados) para testes, para o modo de teste e para a
simulação. Nunca dados reais (AGENTS.md)."""

NS = "http://www.esocial.gov.br/schema/evt/{evt}/v_S_01_03_00"


def _envolver(evt: str, corpo: str, recibo: str) -> bytes:
	return (
		f'<eSocial xmlns="{NS.format(evt=evt)}">{corpo}'
		f"<retornoProcessamento><recibo><nrRecibo>{recibo}</nrRecibo></recibo></retornoProcessamento></eSocial>"
	).encode()


def _ide(per_apur: str = "", retif: str = "1", recibo_original: str = "", apuracao: str = "") -> str:
	partes = [f"<indRetif>{retif}</indRetif>"]
	if recibo_original:
		partes.append(f"<nrRecibo>{recibo_original}</nrRecibo>")
	if apuracao:
		partes.append(f"<indApuracao>{apuracao}</indApuracao>")
	if per_apur:
		partes.append(f"<perApur>{per_apur}</perApur>")
	return f"<ideEvento>{''.join(partes)}<tpAmb>1</tpAmb></ideEvento>"


EMPREGADOR = "<ideEmpregador><tpInsc>1</tpInsc><nrInsc>11222333</nrInsc></ideEmpregador>"


def remuneracao(
	ide: str,
	cpf: str,
	competencia: str,
	rubricas: list[tuple[str, str, str | None]],
	categoria: str = "101",
	recibo: str = "1.1.0000000000000000001",
	retif: str = "1",
	recibo_original: str = "",
) -> bytes:
	"""`rubricas`: (código, valor, quantidade)."""
	itens = "".join(
		f"<itensRemun><codRubr>{c}</codRubr><ideTabRubr>T1</ideTabRubr>"
		+ (f"<qtdRubr>{q}</qtdRubr>" if q else "")
		+ f"<vrRubr>{v}</vrRubr></itensRemun>"
		for c, v, q in rubricas
	)
	corpo = (
		f'<evtRemun Id="{ide}">{_ide(competencia, retif, recibo_original, "1")}{EMPREGADOR}'
		f"<ideTrabalhador><cpfTrab>{cpf}</cpfTrab></ideTrabalhador>"
		f"<dmDev><ideDmDev>1</ideDmDev><codCateg>{categoria}</codCateg><infoPerApur><ideEstabLot>"
		f"<tpInsc>1</tpInsc><nrInsc>11222333000181</nrInsc><codLotacao>L1</codLotacao>"
		f"<remunPerApur>{itens}</remunPerApur></ideEstabLot></infoPerApur></dmDev></evtRemun>"
	)
	return _envolver("evtRemun", corpo, recibo)


def pagamento(ide: str, cpf: str, competencia: str, data: str, liquido: str, recibo: str) -> bytes:
	corpo = (
		f'<evtPgtos Id="{ide}">{_ide(competencia)}{EMPREGADOR}<ideBenef><cpfBenef>{cpf}</cpfBenef>'
		f"<infoPgto><dtPgto>{data}</dtPgto><tpPgto>1</tpPgto><perRef>{competencia}</perRef>"
		f"<vrLiq>{liquido}</vrLiq></infoPgto></ideBenef></evtPgtos>"
	)
	return _envolver("evtPgtos", corpo, recibo)


def admissao(
	ide: str, cpf: str, data: str, salario: str, cargo: str = "Recepcionista", recibo: str = "1.2.1"
) -> bytes:
	corpo = (
		f'<evtAdmissao Id="{ide}">{_ide()}{EMPREGADOR}<trabalhador><cpfTrab>{cpf}</cpfTrab></trabalhador>'
		f"<vinculo><matricula>M{cpf[-4:]}</matricula><infoRegimeTrab><infoCeletista><dtAdm>{data}</dtAdm>"
		f"</infoCeletista></infoRegimeTrab><infoContrato><nmCargo>{cargo}</nmCargo><codCateg>101</codCateg>"
		f"<remuneracao><vrSalFx>{salario}</vrSalFx><undSalFixo>5</undSalFixo></remuneracao>"
		f"<horContratual><qtdHrsSem>44</qtdHrsSem></horContratual></infoContrato></vinculo></evtAdmissao>"
	)
	return _envolver("evtAdmissao", corpo, recibo)


def alteracao(ide: str, cpf: str, data: str, salario: str, cargo: str = "", recibo: str = "1.2.2") -> bytes:
	corpo = (
		f'<evtAltContratual Id="{ide}">{_ide()}{EMPREGADOR}<ideVinculo><cpfTrab>{cpf}</cpfTrab>'
		f"<matricula>M{cpf[-4:]}</matricula></ideVinculo><altContratual><dtAlteracao>{data}</dtAlteracao>"
		f"<infoContrato>{f'<nmCargo>{cargo}</nmCargo>' if cargo else ''}<codCateg>101</codCateg>"
		f"<remuneracao><vrSalFx>{salario}</vrSalFx><undSalFixo>5</undSalFixo></remuneracao>"
		f"</infoContrato></altContratual></evtAltContratual>"
	)
	return _envolver("evtAltContratual", corpo, recibo)


def afastamento(
	ide: str, cpf: str, inicio: str, fim: str = "", motivo: str = "01", recibo: str = "1.2.3"
) -> bytes:
	corpo = (
		f'<evtAfastTemp Id="{ide}">{_ide()}{EMPREGADOR}<ideVinculo><cpfTrab>{cpf}</cpfTrab>'
		f"<matricula>M{cpf[-4:]}</matricula></ideVinculo><infoAfastamento><iniAfastamento>"
		f"<dtIniAfast>{inicio}</dtIniAfast><codMotAfast>{motivo}</codMotAfast>"
		f"<infoAtestado><codCID>Z000</codCID></infoAtestado></iniAfastamento>"
		+ (f"<fimAfastamento><dtTermAfast>{fim}</dtTermAfast></fimAfastamento>" if fim else "")
		+ "</infoAfastamento></evtAfastTemp>"
	)
	return _envolver("evtAfastTemp", corpo, recibo)


def desligamento(ide: str, cpf: str, data: str, motivo: str = "02", recibo: str = "1.2.4") -> bytes:
	corpo = (
		f'<evtDeslig Id="{ide}">{_ide()}{EMPREGADOR}<ideVinculo><cpfTrab>{cpf}</cpfTrab>'
		f"<matricula>M{cpf[-4:]}</matricula></ideVinculo><infoDeslig><mtvDeslig>{motivo}</mtvDeslig>"
		f"<dtDeslig>{data}</dtDeslig></infoDeslig></evtDeslig>"
	)
	return _envolver("evtDeslig", corpo, recibo)


def exclusao(ide: str, tipo: str, recibo_excluido: str, cpf: str, competencia: str, recibo: str) -> bytes:
	corpo = (
		f'<evtExclusao Id="{ide}">{_ide()}{EMPREGADOR}<infoExclusao><tpEvento>{tipo}</tpEvento>'
		f"<nrRecEvt>{recibo_excluido}</nrRecEvt><ideTrabalhador><cpfTrab>{cpf}</cpfTrab></ideTrabalhador>"
		f"<ideFolhaPagto><perApur>{competencia}</perApur></ideFolhaPagto></infoExclusao></evtExclusao>"
	)
	return _envolver("evtExclusao", corpo, recibo)
