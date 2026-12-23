"""Cartões automáticos do quadro de tarefas (docs/PRD-quadro-tarefas.md, seção 3.5).

Cada fonte tem liga/desliga na Configuracao Tarefas (todas começam desligadas). Um cartão aberto por caso (chave da
origem); o caso resolvido conclui o cartão sozinho ("Resolvido no sistema em dd/mm"). O cartão descartado ou concluído
à mão não renasce para a mesma chave. Um erro numa fonte vira Error Log e não para as outras.
"""

import frappe
from frappe import _
from frappe.utils import cint, getdate

from hrms_secullum_brasil.apuracao import tarefas as tf
from hrms_secullum_brasil.engine import tarefas as t

SECULLUM, FECHAMENTO, INCONSISTENCIA = "tarefa_secullum", "fechamento_bloqueado", "inconsistencia_alta"
TABELA_FISCAL = "tabela_fiscal_rpa"
APROVACAO = "aprovacao_pendente"
SITUACOES_SECULLUM_ABERTAS = ("Pendente", "Feita (RH)", "Divergente")


def garantir(tipo: str, chave: str, titulo: str, **campos) -> str | None:
	"""Cria o cartão do caso (ou atualiza o título/descrição do que já está aberto). Devolve o nome, ou None quando o
	caso já teve um cartão encerrado (concluído ou descartado)."""
	existentes = frappe.get_all(
		tf.DOCTYPE,
		filters={"origem_tipo": tipo, "origem_chave": chave},
		fields=["name", "coluna", "titulo", "descricao"],
		order_by="creation desc",
	)
	aberto = next((x for x in existentes if x.coluna in t.ABERTAS), None)
	if aberto:
		novos = {"titulo": titulo[:200], "descricao": campos.get("descricao")}
		if any((aberto.get(k) or "") != (v or "") for k, v in novos.items()):
			frappe.db.set_value(tf.DOCTYPE, aberto.name, novos)
		return aberto.name
	if existentes:
		return None
	doc = frappe.get_doc(
		{
			"doctype": tf.DOCTYPE,
			"titulo": titulo[:200],
			"origem": t.AUTOMATICA,
			"origem_tipo": tipo,
			"origem_chave": chave,
			"coluna": t.A_FAZER,
			"prioridade": campos.pop("prioridade", t.NORMAL),
			**campos,
		}
	)
	doc.insert(ignore_permissions=True)
	tf.ao_atribuir(doc, "Administrator")
	return doc.name


def fechar_resolvidos(tipo: str, chaves_abertas: set[str]) -> int:
	"""Conclui os cartões abertos do tipo cujo caso não está mais aberto."""
	fechados = 0
	for row in frappe.get_all(
		tf.DOCTYPE,
		filters={"origem_tipo": tipo, "coluna": ["in", list(t.ABERTAS)], "origem": t.AUTOMATICA},
		fields=["name", "origem_chave"],
	):
		if row.origem_chave in chaves_abertas:
			continue
		doc = frappe.get_doc(tf.DOCTYPE, row.name)
		tf.concluir(
			doc, None, comentario=_("Resolvido no sistema em {0}.").format(getdate().strftime("%d/%m"))
		)
		fechados += 1
	return fechados


# ------------------------------------------------------------------ fontes


def _tarefas_secullum() -> set[str]:
	abertas = set()
	for x in frappe.get_all(
		"Tarefa Secullum",
		filters={"situacao": ["in", list(SITUACOES_SECULLUM_ABERTAS)]},
		fields=["name", "titulo", "passos", "situacao", "bloqueia_fechamento"],
	):
		garantir(
			SECULLUM,
			x.name,
			_("Fazer no Secullum: {0}").format(x.titulo or x.name),
			descricao=x.passos,
			responsavel_tipo=t.GRUPO_RH,
			prioridade=t.ALTA if cint(x.bloqueia_fechamento) else t.NORMAL,
			origem_doctype="Tarefa Secullum",
			origem_nome=x.name,
			link_origem=f"/app/tarefa-secullum/{x.name}",
		)
		abertas.add(x.name)
	return abertas


def _fechamentos() -> set[str]:
	abertos = set()
	for x in frappe.get_all("Fechamento de Ponto", filters={"docstatus": 0}, fields=["name"]):
		doc = frappe.get_doc("Fechamento de Ponto", x.name)
		bloqueios = doc.bloqueios()
		if not bloqueios:
			continue
		competencia = f"{getdate(doc.periodo_fim):%m/%Y}"
		garantir(
			FECHAMENTO,
			doc.name,
			_("Destravar o fechamento de {0} ({1}): {2} pendência(s)").format(
				competencia, doc.company, len(bloqueios)
			),
			descricao="\n".join(f"• {strip}" for strip in (frappe.utils.strip_html(b) for b in bloqueios)),
			responsavel_tipo=t.GRUPO_RH,
			prioridade=t.ALTA,
			company=doc.company,
			origem_doctype="Fechamento de Ponto",
			origem_nome=doc.name,
			link_origem=f"/app/fechamento-de-ponto/{doc.name}",
		)
		abertos.add(doc.name)
	return abertos


def _inconsistencias_alta(dias: int) -> set[str]:
	"""Um cartão por colaborador com inconsistência Alta aberta há `dias` dias úteis (contados da criação)."""
	hoje = getdate()
	por_colaborador: dict[str, list] = {}
	for x in frappe.get_all(
		"Inconsistencia de Ponto",
		filters={"status": "Aberta", "severidade": "Alta"},
		fields=["name", "employee", "employee_name", "company", "data", "creation"],
	):
		if x.employee:
			por_colaborador.setdefault(x.employee, []).append(x)
	abertas = set()
	for employee, linhas in por_colaborador.items():
		mais_antiga = min(getdate(x.creation) for x in linhas)
		if t.dias_uteis_entre(mais_antiga, hoje) < dias:
			continue
		primeira = min(linhas, key=lambda x: getdate(x.data))
		company = primeira.company
		chave = f"{employee}:{mais_antiga}"
		datas = sorted({getdate(x.data) for x in linhas})
		garantir(
			INCONSISTENCIA,
			chave,
			_("Tratar o ponto de {0} ({1} dia(s) com pendência Alta)").format(
				primeira.employee_name, len(datas)
			),
			descricao=_("Dias: {0}.").format(", ".join(f"{d:%d/%m}" for d in datas[:15])),
			responsavel_tipo=t.GRUPO_GESTORES if tf.gestores_da_unidade(company) else t.GRUPO_RH,
			company=company,
			employee=employee,
			link_origem=f"/ponto/cartao/{employee}",
		)
		abertas.add(chave)
	return abertas


def _tabela_fiscal() -> set[str]:
	"""docs/PRD-rpa-autonomos.md (5.0): sem a tabela fiscal do autônomo completa o RPA não sai da Prévia; em dezembro,
	lembra a tabela do ano seguinte. Só avisa se alguém trabalha como autônomo (modalidade que gera RPA)."""
	from hrms_secullum_brasil.apuracao import rpa
	from hrms_secullum_brasil.engine import rpa as r

	modalidades = rpa.modalidades_com_rpa()
	if not modalidades or not frappe.db.exists("Prestador Eventual", {"modalidade": ["in", modalidades]}):
		return set()
	abertas = set()
	faltas = rpa.faltas()
	comum = {
		"responsavel_tipo": t.GRUPO_RH,
		"prioridade": t.ALTA,
		"origem_doctype": rpa.TABELA,
		"link_origem": "/app/tabela-fiscal-autonomo",
	}
	if faltas:
		garantir(
			TABELA_FISCAL,
			"vigente",
			_("Cadastrar a tabela fiscal do autônomo (RPA): falta {0}").format(", ".join(faltas[:3])),
			descricao=_(
				"Sem a tabela completa os RPAs não saem da Prévia. A contabilidade passa os números; o administrador "
				"cadastra em Tabela Fiscal Autonomo. Falta: {0}."
			).format(", ".join(faltas)),
			**comum,
		)
		abertas.add("vigente")
	vigencias = [getdate(x) for x in frappe.get_all(rpa.TABELA, pluck="vigencia_inicio")]
	ano = r.ano_sem_tabela(getdate(), vigencias)
	if ano:
		garantir(
			TABELA_FISCAL,
			f"ano-{ano}",
			_("Cadastrar a tabela fiscal do autônomo de {0}").format(ano),
			descricao=_(
				"Peça à contabilidade os números de {0} (teto do INSS e tabela do IR) e cadastre com vigência a partir de 01/01/{0}."
			).format(ano),
			**comum,
		)
		abertas.add(f"ano-{ano}")
	return abertas


def _responsavel(company: str | None) -> str:
	return t.GRUPO_GESTORES if tf.gestores_da_unidade(company) else t.GRUPO_RH


def _aprovacoes() -> set[str]:
	"""Correção de ponto esperando aprovação: a resposta do colaborador pelo WhatsApp (gestor da unidade ou RH) e o
	tratamento lançado pelo gestor que espera o RH. Um cartão por unidade com a lista (01/12/2026: um cartão por
	correção poluía o quadro)."""
	linhas = []
	dias_da_resposta = set()
	for r in frappe.get_all(
		"Resposta WhatsApp Ponto",
		filters={"situacao": "Aguardando aprovação"},
		fields=["name", "employee", "employee_name", "company", "creation"],
	):
		from hrms_secullum_brasil.apuracao.dia_seguinte import RESPOSTA, _falta_validar

		falta = _falta_validar(frappe.get_doc(RESPOSTA, r.name))
		datas = sorted(
			{
				getdate(d)
				for d in frappe.get_all(
					"Resposta WhatsApp Ponto Dia",
					filters={"parent": r.name, "parenttype": "Resposta WhatsApp Ponto"},
					pluck="data",
				)
				if d
			}
		)
		dias_da_resposta |= {(r.employee, d) for d in datas}
		texto = ", ".join(f"{d:%d/%m}" for d in datas) or "-"
		origem = f"declaração de comparecimento, falta o {falta}" if falta else "WhatsApp"
		linhas.append((r.company, f"{r.employee_name or r.employee}: {texto} ({origem})", r.creation))
	por_dia: dict[tuple, list] = {}
	for x in frappe.get_all(
		"Tratamento de Ponto",
		filters={"docstatus": 0},
		fields=["employee", "employee_name", "company", "data", "creation"],
	):
		dia = getdate(x.data)
		if x.employee and (x.employee, dia) not in dias_da_resposta:
			por_dia.setdefault((x.employee, dia), []).append(x)
	for (employee, dia), itens in por_dia.items():
		linhas.append(
			(
				itens[0].company,
				f"{itens[0].employee_name or employee}: {dia:%d/%m}",
				min(i.creation for i in itens),
			)
		)
	return _por_unidade(APROVACAO, linhas, t.APROVACOES)


# ------------------------------------------------------------------ resumos por unidade (01/12/2026)


def garantir_resumo(tipo: str, company: str | None, titulo: str, descricao: str, r=None) -> str:
	"""O cartão do assunto na unidade: atualiza o que está aberto (mesmo que a lista mude) ou abre um novo. Devolve
	a chave do caso. Os lembretes (coluna Aguardando) não tocam o sininho."""
	r = r or t.RESUMOS[tipo]
	aberto = frappe.get_all(
		tf.DOCTYPE,
		filters={
			"origem_tipo": tipo,
			"company": company or ["is", "not set"],
			"coluna": ["in", list(t.ABERTAS)],
			"origem": t.AUTOMATICA,
		},
		fields=["name", "origem_chave", "titulo", "descricao", "link_origem"],
		limit=1,
	)
	if aberto:
		x = aberto[0]
		mudou = {"titulo": titulo[:200], "descricao": descricao, "link_origem": r.link}
		if any((x.get(k) or "") != v for k, v in mudou.items()):
			frappe.db.set_value(tf.DOCTYPE, x.name, mudou)
		return x.origem_chave
	chave = f"{company or '-'}:{frappe.utils.now_datetime():%Y%m%d%H%M%S}"
	responsavel = t.GRUPO_RH if r.para == t.RH else _responsavel(company)
	doc = frappe.get_doc(
		{
			"doctype": tf.DOCTYPE,
			"titulo": titulo[:200],
			"descricao": descricao,
			"origem": t.AUTOMATICA,
			"origem_tipo": tipo,
			"origem_chave": chave,
			"coluna": r.coluna,
			"prioridade": r.prioridade,
			"responsavel_tipo": responsavel,
			"company": company,
			"link_origem": r.link,
		}
	)
	doc.insert(ignore_permissions=True)
	if r.coluna == t.A_FAZER:
		tf.ao_atribuir(doc, "Administrator")
	return chave


def _por_unidade(tipo: str, linhas: list, r=None) -> set[str]:
	"""`linhas`: (company, nome, desde). Um cartão por unidade com a contagem."""
	r = r or t.RESUMOS[tipo]
	hoje = getdate()
	grupos: dict = {}
	for company, nome, desde in linhas:
		grupos.setdefault(company, []).append(t.Pendencia(nome or "-", getdate(desde) if desde else None))
	abertas = set()
	for company, itens in grupos.items():
		titulo, descricao = t.texto_do_resumo(r, itens, hoje, company)
		abertas.add(garantir_resumo(tipo, company, titulo, descricao, r))
	return abertas


def _empresa_do(employee: str | None) -> str | None:
	return frappe.get_cached_value("Employee", employee, "company") if employee else None


def _licencas_rh() -> list:
	return [
		(x.company, f"{x.employee_name}: {x.leave_type} {x.from_date:%d/%m} a {x.to_date:%d/%m}", x.creation)
		for x in frappe.get_all(
			"Leave Application",
			filters={"status": "Open", "docstatus": 0},
			fields=["company", "employee_name", "leave_type", "from_date", "to_date", "creation"],
		)
	]


def _envio_manual() -> list:
	return [
		(x.company, f"{x.employee_name or x.destinatario}: {(x.texto or '')[:60]}", x.creation)
		for x in frappe.get_all(
			"Notificacao WhatsApp",
			filters={"situacao": "Aguardando envio manual"},
			fields=["company", "employee_name", "destinatario", "texto", "creation"],
		)
	]


def _disponibilidades() -> list:
	return [
		(x.company or _empresa_do(x.employee), x.employee_name or x.employee, x.creation)
		for x in frappe.get_all(
			"Indisponibilidade",
			filters={"situacao": "Pendente"},
			fields=["company", "employee", "employee_name", "creation"],
		)
	]


def _candidatos() -> list:
	return [
		(x.company, x.nome, x.modified)
		for x in frappe.get_all(
			"Prestador Eventual",
			filters={"situacao": "Aguardando aprovação"},
			fields=["company", "nome", "modified"],
		)
	]


def _rpas() -> list:
	return [
		(x.company, f"{x.prestador_nome}: R$ {x.liquido or 0:.2f}", x.modified)
		for x in frappe.get_all(
			"Recibo de Pagamento Autonomo",
			filters={"situacao": "Aguardando pagamento"},
			fields=["company", "prestador_nome", "liquido", "modified"],
		)
	]


def _termos() -> list:
	return [
		(x.company or _empresa_do(x.employee), x.employee_name or x.employee, x.emitido_em or x.creation)
		for x in frappe.get_all(
			"Termo de Ocorrencias",
			filters={"status": "Aguardando assinatura"},
			fields=["company", "employee", "employee_name", "emitido_em", "creation"],
		)
	]


DIAS_AVISO_EXPERIENCIA = 10


def _experiencias_vencendo() -> list:
	"""Contratos de experiência emitidos (não cancelados) que terminam entre hoje e daqui a 10 dias, de quem continua
	ativo."""
	hoje = getdate()
	ate = frappe.utils.add_days(hoje, DIAS_AVISO_EXPERIENCIA)
	linhas = []
	for x in frappe.get_all(
		"Documento do Prontuario",
		filters={
			"categoria": "Contrato de Experiência",
			"status": ["!=", "Cancelado"],
			"data_fim_vigencia": ["between", [hoje, ate]],
		},
		fields=["empresa", "colaborador", "nome_colaborador", "data_fim_vigencia", "creation"],
	):
		if frappe.db.get_value("Employee", x.colaborador, "status") != "Active":
			continue
		linhas.append(
			(
				x.empresa,
				f"{x.nome_colaborador}: termina em {x.data_fim_vigencia.strftime('%d/%m')}",
				x.creation,
			)
		)
	return linhas


def _intervalos_horista() -> list:
	"""Dias de instrutor horista acima de 4h15 sem intervalo que o RH ainda não lançou (o lançado continua aberto
	até o termo do mês, com "lançado pelo RH" na descrição)."""
	from hrms_secullum_brasil.apuracao.intervalo_horista import JA_LANCADO
	from hrms_secullum_brasil.engine.intervalo_horista import TIPO

	return [
		(x.company, f"{x.employee_name}: {x.data.strftime('%d/%m')}", x.creation)
		for x in frappe.get_all(
			"Inconsistencia de Ponto",
			filters={"tipo": TIPO, "status": "Aberta"},
			fields=["company", "employee_name", "data", "creation", "descricao"],
		)
		if JA_LANCADO not in (x.descricao or "")
	]


def _termos_nao_reconhecidos() -> list:
	"""Dias do termo marcados "não reconheço" cuja inconsistência voltou ao RH e continua aberta."""
	linhas = frappe.get_all(
		"Item do Termo de Ocorrencias",
		filters={"resposta": "Não reconhece", "inconsistencias": ["is", "set"]},
		fields=["parent", "data", "inconsistencias", "modified"],
	)
	saida = []
	for x in linhas:
		incs = [n for n in (x.inconsistencias or "").split(",") if n]
		if not frappe.db.exists("Inconsistencia de Ponto", {"name": ["in", incs], "status": "Aberta"}):
			continue
		termo = frappe.db.get_value(
			"Termo de Ocorrencias", x.parent, ["company", "employee", "employee_name"], as_dict=True
		)
		if not termo:
			continue
		nome = f"{termo.employee_name or termo.employee}: {getdate(x.data):%d/%m} ({x.parent})"
		saida.append((termo.company or _empresa_do(termo.employee), nome, x.modified))
	return saida


def _horarios() -> list:
	saida = []
	for x in frappe.get_all(
		"Alteracao de Jornada", filters={"situacao": "Em assinatura"}, fields=["name", "company", "modified"]
	):
		for linha in frappe.get_all(
			"Alteracao de Jornada Linha",
			filters={"parent": x.name, "assinatura": ["in", ["Pendente", "Enviado"]]},
			pluck="employee_name",
		):
			saida.append((x.company, linha, x.modified))
	return saida


def _convites() -> list:
	return [
		(x.company, f"{x.data:%d/%m} {x.horario or ''}".strip(), x.creation)
		for x in frappe.get_all(
			"Convite de Turno",
			filters={"situacao": "Aberto", "data": [">=", getdate()]},
			fields=["company", "data", "horario", "creation"],
		)
	]


def _vagas() -> list:
	return [
		(x.company, f"{x.data:%d/%m} {x.horario or ''}".strip(), x.creation)
		for x in frappe.get_all(
			"Vaga de Cobertura",
			filters={"situacao": "Aberta"},
			fields=["company", "data", "horario", "creation"],
		)
	]


def _avisos_sem_resposta() -> list:
	ontem = frappe.utils.add_days(frappe.utils.now_datetime(), -1)
	return [
		(x.company, f"{x.employee_name} ({x.dia:%d/%m})" if x.dia else x.employee_name, x.enviada_em)
		for x in frappe.get_all(
			"Notificacao WhatsApp",
			filters={
				"destinatario": "Colaborador",
				"chave": ["like", "D1|%"],
				"situacao": ["in", ["Enviada", "Entregue", "Lida"]],
				"resposta_colaborador": ["is", "not set"],
				"enviada_em": ["<", ontem],
			},
			fields=["company", "employee_name", "dia", "enviada_em"],
		)
	]


def _plantoes() -> list:
	return [
		(x.company, f"{x.prestador_nome} ({x.data:%d/%m})", x.data)
		for x in frappe.get_all(
			"Plantao Eventual",
			filters={"situacao": "Previsto", "data": ["<", getdate()]},
			fields=["company", "prestador_nome", "data"],
		)
	]


TIPOS_SEGURANCA = {
	"aso_vencido": "ASO vencido",
	"epi_sem_entrega": "uniforme/EPI sem entrega",
	"epi_troca_vencida": "troca de uniforme/EPI vencida",
	"epi_ca_vencido": "CA do EPI vencido",
	"epi_devolucao_pendente": "devolução de uniforme/EPI pendente",
	"treinamento_vencido": "treinamento vencido",
}
DIAS_ASO_ADMISSIONAL = (
	90  # só os admitidos nos últimos 90 dias (o cadastro antigo nem sempre tem o ASO no sistema)
)


def _seguranca() -> list:
	"""ASO admissional não registrado (admitidos há até 90 dias) e os alertas abertos de EPI, ASO e treinamento."""
	linhas = [
		(x.company, f"{x.employee_name}: {TIPOS_SEGURANCA.get(x.tipo, x.tipo)}", x.creation)
		for x in frappe.get_all(
			"Inconsistencia de Ponto",
			filters={"tipo": ["in", list(TIPOS_SEGURANCA)], "status": "Aberta"},
			fields=["company", "employee_name", "tipo", "creation"],
		)
	]
	desde = frappe.utils.add_days(getdate(), -DIAS_ASO_ADMISSIONAL)
	novos = frappe.get_all(
		"Employee",
		filters={"status": "Active", "date_of_joining": [">=", desde]},
		fields=["name", "employee_name", "company", "date_of_joining"],
	)
	if novos:
		com_aso = set(
			frappe.get_all(
				"ASO", filters={"employee": ["in", [e.name for e in novos]]}, pluck="employee", distinct=True
			)
		)
		linhas += [
			(e.company, f"{e.employee_name}: ASO admissional não registrado", e.date_of_joining)
			for e in novos
			if e.name not in com_aso
		]
	return linhas


def _reincidentes() -> list:
	from hrms_secullum_brasil.apuracao.reincidentes import pendentes_por_unidade

	return pendentes_por_unidade()


DIA_LEMBRAR_ESCALA = 20


def _escalas_nao_publicadas(hoje=None) -> list:
	"""A partir do dia 20, a unidade que usa a tela Escalas (publicou algo nos últimos 60 dias) e ainda não publicou
	nada do mês seguinte."""
	hoje = getdate(hoje or getdate())
	if hoje.day < DIA_LEMBRAR_ESCALA:
		return []
	primeiro = frappe.utils.get_first_day(frappe.utils.add_months(hoje, 1))
	ultimo = frappe.utils.get_last_day(primeiro)
	usam = set(
		frappe.get_all(
			"Publicacao de Escala",
			filters={"publicado_em": [">=", frappe.utils.add_days(hoje, -60)]},
			pluck="company",
		)
	)
	publicadas = set(
		frappe.get_all(
			"Publicacao de Escala",
			filters={"urgente": 0, "inicio": ["<=", ultimo], "fim": [">=", primeiro]},
			pluck="company",
		)
	)
	desde = hoje.replace(day=DIA_LEMBRAR_ESCALA)
	return [(c, f"Escala de {primeiro:%m/%Y}", desde) for c in sorted(usam - publicadas) if c]


def _consignados() -> list:
	from hrms_secullum_brasil.apuracao.consignados import pendente_do_mes

	return pendente_do_mes()


CONSULTAS = {
	"seguranca_pendente": _seguranca,
	"licenca_aguardando_rh": _licencas_rh,
	"whatsapp_envio_manual": _envio_manual,
	"disponibilidade_a_decidir": _disponibilidades,
	"candidato_a_aprovar": _candidatos,
	"rpa_a_pagar": _rpas,
	"termo_sem_assinatura": _termos,
	"termo_nao_reconhecido": _termos_nao_reconhecidos,
	"intervalo_horista": _intervalos_horista,
	"experiencia_vencendo": _experiencias_vencendo,
	"horario_sem_assinatura": _horarios,
	"convite_sem_resposta": _convites,
	"vaga_aberta": _vagas,
	"aviso_sem_resposta": _avisos_sem_resposta,
	"plantao_a_confirmar": _plantoes,
	"reincidentes_do_mes": _reincidentes,
	"escala_nao_publicada": _escalas_nao_publicadas,
	"consignados_do_mes": _consignados,
}


def _resumo(tipo: str):
	return lambda: _por_unidade(tipo, CONSULTAS[tipo]())


def _fontes_ligadas() -> list:
	cfg = frappe.get_cached_doc(tf.CONFIG)
	fontes = []
	if cint(cfg.auto_tarefa_secullum):
		fontes.append((SECULLUM, _tarefas_secullum))
	if cint(cfg.auto_fechamento):
		fontes.append((FECHAMENTO, _fechamentos))
	if cint(cfg.auto_inconsistencia_alta):
		dias = cint(cfg.dias_inconsistencia) if cfg.dias_inconsistencia is not None else 2
		fontes.append((INCONSISTENCIA, lambda: _inconsistencias_alta(dias)))
	if cint(cfg.get("auto_tabela_fiscal")):
		fontes.append((TABELA_FISCAL, _tabela_fiscal))
	if cint(cfg.get("auto_aprovacao")):
		fontes.append((APROVACAO, _aprovacoes))
	for tipo, r in t.RESUMOS.items():
		campo = "auto_acoes_pendentes" if r.coluna == t.A_FAZER else "auto_lembretes"
		if cint(cfg.get(campo)):
			fontes.append((tipo, _resumo(tipo)))
	return fontes


def _rodar(fontes) -> dict:
	resultado = {}
	for tipo, ler in fontes:
		frappe.db.savepoint(f"tarefas_{tipo}")
		try:
			abertas = ler()
			resultado[tipo] = {"abertas": len(abertas), "fechadas": fechar_resolvidos(tipo, abertas)}
		except Exception:
			frappe.db.rollback(save_point=f"tarefas_{tipo}")
			frappe.log_error(title=f"Quadro de tarefas: {tipo}")
	return resultado


def sincronizar() -> dict:
	"""Job de hora em hora: cria e fecha os cartões das fontes ligadas."""
	return _rodar(_fontes_ligadas())


def atualizar_aprovacoes() -> None:
	"""Depois de uma resposta, aprovação ou correção: os cartões de aprovação na hora, em fila (sem pesar no clique)."""
	frappe.enqueue(
		"hrms_secullum_brasil.apuracao.tarefas_auto.sincronizar_tipo",
		queue="short",
		tipo=APROVACAO,
		job_id="tarefas-aprovacoes",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def sincronizar_tipo(tipo: str) -> dict:
	"""Uma fonte só (ex.: a tabela fiscal acabou de ser cadastrada), se estiver ligada."""
	return _rodar([f for f in _fontes_ligadas() if f[0] == tipo])
