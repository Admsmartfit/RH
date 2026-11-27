"""Página sem login do recibo do autônomo (docs/PRD-rpa-autonomos.md, D-4): o prestador informa o CPF, vê o RPA e
confirma o recebimento (opcional). Abre só com o link pessoal (token assinado); os dados vêm de `apuracao.rpa`."""

from hrms_secullum_brasil.utils.sem_login import preparar

no_cache = 1


def get_context(context):
	return preparar(context, "Seu recibo de pagamento")
