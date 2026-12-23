"""Cliente falso do Crédito do Trabalhador para testes e para a empresa em modo de teste (dados fictícios)."""

from __future__ import annotations

from hrms_secullum_brasil.integrations.dataprev.client import DataprevRespostaError


def contrato_exemplo(
	cpf: str, contrato: str, valor: str, banco=("104", "CAIXA ECONOMICA FEDERAL"), **extra
) -> dict:
	d = {
		"ifConcessora": {"codigo": int(banco[0]), "descricao": banco[1]},
		"contrato": contrato,
		"cpf": cpf,
		"matricula": extra.pop("matricula", ""),
		"inscricaoEmpregador": {"codigo": 1, "descricao": "CNPJ"},
		"numeroInscricaoEmpregador": extra.pop("cnpj", "12345678"),
		"nomeTrabalhador": extra.pop("nome", "TRABALHADOR FICTICIO"),
		"nomeEmpregador": "EMPRESA FICTICIA LTDA",
		"dataInicioContrato": "10/09/2026",
		"dataFimContrato": "10/08/2028",
		"competenciaInicioDesconto": extra.pop("inicio", "10/2026"),
		"competenciaFimDesconto": "09/2028",
		"totalParcelas": extra.pop("total", 24),
		"valorParcela": float(valor),
		"valorEmprestimo": 5000.0,
		"valorLiberado": 4800.0,
		"categoriaTrabalhador": {"codigo": 101, "descricao": "Empregado - Geral"},
		"competencia": "12/2026",
	}
	d.update(extra)
	return d


class ClienteCreditoTrabalhadorMock:
	"""`respostas`: competência AAAAMM → lista de contratos, ou um código de erro (str) para simular a recusa."""

	def __init__(self, respostas: dict | None = None):
		self.respostas = respostas or {}
		self.chamadas: list[str] = []

	def dados_consignacoes(self, competencia_aaaamm: str) -> list[dict]:
		self.chamadas.append(competencia_aaaamm)
		r = self.respostas.get(competencia_aaaamm, [])
		if isinstance(r, str):
			raise DataprevRespostaError(r, f"erro simulado {r}", 412)
		return list(r)
