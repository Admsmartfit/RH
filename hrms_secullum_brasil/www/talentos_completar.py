"""Página sem login "Complete seu cadastro" do Banco de Talentos (docs/PRD-banco-talentos-v2.md, RF-01): depois da
aprovação na entrevista, o talento informa CNPJ e conta (só PJ) e envia o PDF da CTPS Digital (quando o cargo pede).
Abre só com o link pessoal (token assinado); os dados vêm de `apuracao.banco_talentos`."""

from hrms_secullum_brasil.utils.sem_login import preparar

no_cache = 1


def get_context(context):
	return preparar(context, "Complete seu cadastro")
