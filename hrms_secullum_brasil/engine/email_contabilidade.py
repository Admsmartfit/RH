"""E-mail formal à contabilidade com as divergências da Conferência da folha (docs/PRD-conferencia-folha-esocial.md).

Python puro: os motivos prováveis de cada regra (o RH escolhe um quando há mais de um) e o texto do e-mail, que a
tela deixa editar antes de enviar. Nunca CID nem CPF completo; texto sem acusação ("pedimos verificar").
"""

from dataclasses import dataclass

OUTRO = "outro"
AVISO_SISTEMA = "Mensagem enviada pelo Sistema Automático RH"

# regra -> ((chave, motivo provável, o que pedir à contabilidade), ...)
MOTIVOS: dict[str, tuple[tuple[str, str, str], ...]] = {
	"CONC-RUB": (
		(
			"valor_digitado",
			"Valor lançado na folha diferente do enviado pelo ponto",
			"corrigir o valor da rubrica",
		),
		(
			"outra_competencia",
			"Lançamento feito em outra competência",
			"confirmar em qual competência foi lançado",
		),
		("codigo_rubrica", "Lançado com outro código de rubrica", "informar o código usado na folha"),
	),
	"CONC-RUB-AUSENTE": (
		(
			"nao_importado",
			"Lançamento do ponto não incluído na folha",
			"incluir a rubrica e retificar o S-1200",
		),
		("codigo_rubrica", "Lançado com outro código de rubrica", "informar o código usado na folha"),
		("outra_competencia", "Lançado na competência seguinte", "confirmar em qual competência foi lançado"),
	),
	"CONC-SEM-FOLHA": (
		(
			"nao_transmitido",
			"Remuneração do colaborador não transmitida",
			"transmitir o S-1200 do colaborador",
		),
		("outro_estabelecimento", "Transmitida em outro CNPJ ou estabelecimento", "confirmar o CNPJ usado"),
	),
	"CONC-SEM-CADASTRO": (
		("cpf_digitado", "CPF digitado diferente do cadastro", "conferir o CPF no cadastro da folha"),
		("outra_empresa", "Pessoa pertence a outra empresa do grupo", "confirmar a empresa correta"),
		("sem_ponto", "Pessoa sem cadastro no ponto (ex.: pró-labore)", "apenas confirmar o vínculo"),
	),
	"CONC-SAL": (
		("alteracao_sem_s2206", "Alteração salarial sem o S-2206", "transmitir o S-2206 com a data correta"),
		("valor_errado", "Salário cadastrado com valor diferente", "corrigir o salário contratual"),
		("vigencia", "Data de vigência do reajuste diferente", "confirmar a data de vigência"),
	),
	"CONC-ADM": (
		("nao_transmitido", "S-2200 ainda não transmitido", "transmitir o S-2200"),
		("data_diferente", "Data de admissão diferente da do registro", "corrigir a data de admissão"),
		("outro_cnpj", "Admissão transmitida em outro CNPJ", "confirmar o CNPJ do vínculo"),
	),
	"CONC-DESL": (
		("nao_transmitido", "S-2299 ainda não transmitido", "transmitir o S-2299"),
		(
			"data_diferente",
			"Data de desligamento diferente da do registro",
			"corrigir a data do desligamento",
		),
	),
	"CONC-AFAST": (
		("nao_transmitido", "S-2230 não transmitido", "transmitir o S-2230 do afastamento/férias"),
		("datas", "Datas diferentes das registradas", "conferir as datas de início e fim"),
	),
	"CONC-RPA": (
		("valor_diferente", "Valor do RPA diferente do recibo pago", "corrigir o valor declarado"),
		("nao_incluido", "RPA não incluído na declaração do autônomo", "incluir o RPA na declaração"),
		("outra_competencia", "RPA lançado em outra competência", "confirmar a competência do serviço"),
	),
	"ANOM-SAL-05": (
		("erro_digitacao", "Possível erro de digitação no salário", "conferir o salário declarado"),
		("acordo", "Redução prevista em acordo ou convenção", "enviar o documento que a autoriza"),
	),
	"ANOM-OP-01": (
		(
			"afastamento_faltando",
			"Afastamento ou férias não registrados",
			"confirmar a situação do colaborador",
		),
		("sem_trabalho", "Remuneração sem trabalho no período", "confirmar o motivo do pagamento"),
	),
	"ANOM-OP-02": (
		("datas", "Datas do afastamento/desligamento diferentes", "conferir as datas declaradas"),
	),
	"ANOM-CONT-01": (
		("retificacao", "Retificação feita depois da conferência", "informar o motivo da retificação"),
	),
}
GENERICO = (("verificar", "Divergência entre o ponto e o eSocial", "verificar e nos informar"),)


@dataclass(frozen=True)
class ItemEmail:
	nome: str
	cpf: str  # já mascarado
	regra: str
	titulo: str  # nome da regra
	descricao: str
	motivo: str = ""  # chave escolhida; vazio = o único (ou o primeiro)
	texto_outro: str = ""


def motivos_da_regra(regra: str) -> tuple[tuple[str, str, str], ...]:
	return MOTIVOS.get(regra, GENERICO)


def precisa_escolher(regra: str) -> bool:
	return len(motivos_da_regra(regra)) > 1


def _motivo(item: ItemEmail) -> tuple[str, str]:
	"""(motivo provável, pedido) do item; "outro" usa o texto do RH."""
	if item.motivo == OUTRO:
		return (item.texto_outro.strip() or "Divergência a verificar", "verificar e nos informar")
	opcoes = motivos_da_regra(item.regra)
	escolhido = next((o for o in opcoes if o[0] == item.motivo), opcoes[0])
	return escolhido[1], escolhido[2]


def erros_da_escolha(itens: list[ItemEmail]) -> list[str]:
	"""Quem tem mais de um motivo precisa ter um escolhido; "outro" precisa de texto."""
	erros = []
	for i in itens:
		chaves = {o[0] for o in motivos_da_regra(i.regra)}
		if i.motivo == OUTRO:
			if not i.texto_outro.strip():
				erros.append(f"{i.nome or i.cpf}: escreva o motivo.")
		elif precisa_escolher(i.regra) and i.motivo not in chaves:
			erros.append(f"{i.nome or i.cpf}: escolha o motivo provável.")
	return erros


def montar(empresa: str, competencia: str, itens: list[ItemEmail], remetente: str = "") -> tuple[str, str]:
	"""(assunto, corpo) em texto simples e formal."""
	ano, mes = [*competencia.split("-"), ""][:2]
	periodo = f"{mes}/{ano}" if mes else competencia
	assunto = f"[Sistema Automático RH] Conferência eSocial {periodo} — {empresa}: {len(itens)} ponto(s) a verificar"
	linhas = [
		f"*** {AVISO_SISTEMA} ***",
		"",
		"Prezados,",
		"",
		f"Realizamos a conferência da folha da competência {periodo} da empresa {empresa}, comparando as informações "
		"encaminhadas pelo nosso controle de ponto com os eventos transmitidos ao eSocial. Foram identificados os "
		f"{len(itens)} ponto(s) abaixo, para os quais solicitamos, por gentileza, a verificação e um retorno.",
		"",
	]
	for n, item in enumerate(itens, 1):
		motivo, pedido = _motivo(item)
		quem = item.nome or "Colaborador"
		linhas += [
			f"{n}. {quem} (CPF {item.cpf})",
			f"   Ocorrência: {item.titulo}.",
			f"   Detalhe: {item.descricao}",
			f"   Motivo provável: {motivo}.",
			f"   Solicitação: {pedido[:1].upper() + pedido[1:]}.",
			"",
		]
	linhas += [
		"Segue anexa a planilha com o detalhamento das divergências.",
		"",
		"Caso alguma informação do nosso lado não esteja correta, pedimos que nos avisem para que o registro seja "
		"ajustado. Ao responder, mantenha em cópia o responsável abaixo.",
		"",
		"Agradecemos a atenção e permanecemos à disposição.",
		"",
		"Atenciosamente,",
		remetente or "Departamento Pessoal",
		"Departamento Pessoal",
	]
	return assunto, "\n".join(linhas)
