"""Página sem login "Enviar a NFS-e" do talento PJ (docs/PRD-banco-talentos-v3.md, RF-07): uma nota por mês para os
plantões realizados. Abre só com o link pessoal (token assinado); os dados vêm de `apuracao.nfse_pj`."""

from hrms_secullum_brasil.utils.sem_login import preparar

no_cache = 1


def get_context(context):
	return preparar(context, "Enviar a NFS-e")
