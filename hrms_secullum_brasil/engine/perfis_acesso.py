"""Perfis de acesso (RH, 16/12/2026): o administrador ou o RH escolhe um perfil por pessoa e o programa dá os papéis
e marca a tabela de gestores da Configuracao Apuracao.

- RH: tudo do RH, inclusive atestados com CID (o CID é opcional no Brasil; quando vier, o RH vê).
- Gerente de unidade: vê e trata o ponto das unidades escolhidas.
- Gerente geral: vê e trata o ponto de todas as unidades (inclusive as novas); folha e cadastros ficam com o RH.
- Sócio: vê tudo, sem alterar nada (o banco fica em modo somente leitura para ele, `utils/acesso.py`); não vê CID.
"""

from dataclasses import dataclass

RH = "RH"
GERENTE_UNIDADE = "Gerente de unidade"
GERENTE_GERAL = "Gerente geral"
SOCIO = "Sócio"
SEM_ACESSO = ""

PAPEL_SOCIO = "Sócio"
PAPEIS = {
	RH: frozenset({"RH Ponto", "RH Saúde", "HR User"}),
	GERENTE_UNIDADE: frozenset({"Gestor Ponto"}),
	GERENTE_GERAL: frozenset({"Gestor Ponto"}),
	SOCIO: frozenset({PAPEL_SOCIO, "RH Ponto", "HR User"}),
}
PERFIS = (RH, GERENTE_UNIDADE, GERENTE_GERAL, SOCIO)
# papéis que esta tela controla (os outros, como System Manager e Colaborador, nunca são tirados)
GERIDOS = frozenset().union(*PAPEIS.values())
DESCRICOES = {
	RH: "Tudo do RH: cadastros, folha, documentos, Desk e atestados com CID.",
	GERENTE_UNIDADE: "Vê e trata o ponto, as escalas e os termos das unidades escolhidas.",
	GERENTE_GERAL: "Vê e trata o ponto, as escalas e os termos de todas as unidades.",
	SOCIO: "Vê tudo, sem alterar nada. Não vê CID.",
}


@dataclass(frozen=True)
class Mudanca:
	dar: frozenset[str]
	tirar: frozenset[str]
	geral: bool  # linha "Todas as unidades" na tabela de gestores
	unidades: tuple[str, ...]  # linhas por unidade com "Gestor da unidade"


def erros(perfil: str, unidades) -> list[str]:
	if perfil not in (*PERFIS, SEM_ACESSO):
		return [f"Perfil desconhecido: {perfil}."]
	if perfil == GERENTE_UNIDADE and not list(unidades or ()):
		return ["Escolha pelo menos uma unidade para o gerente de unidade."]
	return []


def mudanca(perfil: str, papeis_atuais, unidades=()) -> Mudanca:
	"""O que fazer para a pessoa ficar com o perfil (SEM_ACESSO = tira tudo que esta tela controla)."""
	atuais = frozenset(papeis_atuais)
	novos = PAPEIS.get(perfil, frozenset())
	return Mudanca(
		dar=novos - atuais,
		tirar=(atuais & GERIDOS) - novos,
		geral=perfil == GERENTE_GERAL,
		unidades=tuple(sorted(set(unidades or ()))) if perfil == GERENTE_UNIDADE else (),
	)


def perfil_atual(papeis, geral: bool, unidades) -> str:
	"""O perfil que a pessoa tem hoje (para a tela). Combinação que não bate com nenhum = "Personalizado"."""
	papeis = frozenset(papeis) & GERIDOS
	if PAPEL_SOCIO in papeis:
		return SOCIO
	if "RH Ponto" in papeis:
		return RH
	if "Gestor Ponto" in papeis:
		if geral:
			return GERENTE_GERAL
		return GERENTE_UNIDADE if unidades else "Personalizado"
	return SEM_ACESSO
