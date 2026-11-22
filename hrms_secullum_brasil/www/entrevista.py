"""Página sem login da entrevista do Banco de Talentos (docs/PRD-banco-talentos-v2.md, RF-03): o candidato escolhe um
dos horários propostos pelo gerente ou sugere outro; marcada, mostra o link do Google Meet. Abre só com o link
pessoal (token assinado); os dados vêm de `apuracao.entrevistas`."""

from hrms_secullum_brasil.utils.sem_login import preparar

no_cache = 1


def get_context(context):
	return preparar(context, "Entrevista")
