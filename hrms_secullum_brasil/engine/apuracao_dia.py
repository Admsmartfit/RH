"""Apuração de um dia de trabalho (PRD, 5.1 a 5.6 e 5.9). Orquestra os módulos do engine."""

from itertools import pairwise

from hrms_secullum_brasil.engine import defaults_legais as d
from hrms_secullum_brasil.engine.horas_extras import distribuir_em_faixas, tipo_do_dia
from hrms_secullum_brasil.engine.intervalos import interjornada_suprimida, intrajornada, posicao_do_intervalo
from hrms_secullum_brasil.engine.models import ALTA, BAIXA, MEDIA, EntradaDia, Inconsistencia, ResultadoDia
from hrms_secullum_brasil.engine.noturno import minutos_fictos, minutos_noturnos
from hrms_secullum_brasil.engine.pareamento import (
	inconsistencia_duplicadas,
	minutos_relativos,
	parear,
	remover_duplicadas,
	truncar,
)
from hrms_secullum_brasil.engine.tolerancia import apurar_saldo


def apurar_dia(entrada: EntradaDia) -> ResultadoDia:
	regra = entrada.regra
	setimo_dia = entrada.setimo_dia and bool(entrada.marcacoes)
	previsto = 0 if entrada.feriado or setimo_dia else entrada.jornada.minutos
	resultado = ResultadoDia(
		data=entrada.data,
		tipo_dia=tipo_do_dia(
			entrada.data,
			feriado=entrada.feriado,
			folga=entrada.jornada.folga and not entrada.horista,
			repouso=None if entrada.horista else entrada.repouso,
		),
		previsto=previsto,
	)
	if setimo_dia:
		# AJ-10 / OJ 410: 7º dia seguido de trabalho é pago em dobro — todas as horas como HE de repouso
		if not entrada.feriado:
			resultado.tipo_dia = d.TIPO_DIA_FOLGA
		resultado.inconsistencias.append(
			Inconsistencia(
				"sete_dias_seguidos",
				ALTA,
				"7º dia seguido de trabalho sem repouso: horas pagas em dobro (OJ 410 SDI-1 TST).",
			)
		)
	consideradas, ignoradas = remover_duplicadas(
		(truncar(m) for m in entrada.marcacoes), regra.duplicidade_minutos
	)
	resultado.marcacoes_consideradas = consideradas
	resultado.marcacoes_ignoradas = ignoradas
	duplicadas = inconsistencia_duplicadas(ignoradas, regra.duplicidade_minutos, regra.ignorar_duplicadas)
	if duplicadas:
		resultado.inconsistencias.append(Inconsistencia(*duplicadas))
		if not regra.ignorar_duplicadas:
			resultado.apurado = False
			return resultado

	if not consideradas:
		if entrada.horista and not entrada.horista_escalado:
			resultado.previsto = 0
			return resultado
		if entrada.abonado:
			resultado.normais = previsto
		elif entrada.licenca_nao_remunerada:
			resultado.nao_remunerado = previsto
		elif previsto:
			resultado.falta = previsto
			resultado.inconsistencias.append(Inconsistencia("falta", MEDIA, "Dia previsto sem marcação."))
		return resultado

	pares_dt = parear(consideradas)
	if pares_dt is None:
		resultado.apurado = False
		resultado.inconsistencias.append(
			Inconsistencia("marcacao_impar", ALTA, f"{len(consideradas)} marcações: dia não apurado.")
		)
		return resultado

	pares = [(minutos_relativos(e, entrada.data), minutos_relativos(s, entrada.data)) for e, s in pares_dt]
	# a pausa do termo assinado é remunerada: o intervalo foi dado (pares), mas o tempo é pago como trabalhado
	resultado.trabalhado = sum(s - e for e, s in pares) + entrada.minutos_pausa_termo
	teve_pausa = any(b[0] > a[1] for a, b in pairwise(pares))
	sem_intervalo = None
	if entrada.pausa_paga_min:
		# pausa paga por liberalidade: não é trabalho; só a incluída pelo sistema é paga à parte, até o limite do cargo
		incluidas = {truncar(m) for m in entrada.marcacoes_incluidas}
		pausas = [
			(b[0] - a[1], sa[1] in incluidas or eb[0] in incluidas)
			for (a, b), (sa, eb) in zip(pairwise(pares), pairwise(pares_dt), strict=True)
			if b[0] > a[1]
		]
		maior = max((m for m, do_sistema in pausas if do_sistema), default=0)
		resultado.pausa_paga = min(maior, entrada.pausa_paga_min) if maior > 0 else 0
		# horista com o intervalo na escala (RH, 22/12/2026): escalado 5h com 15 min de intervalo recebe as 5h; o
		# intervalo feito (no relógio ou incluído) é pago até o intervalo da escala e o limite do cargo
		previsto_escala = intervalo_da_escala(entrada)
		if previsto_escala:
			feita = max((m for m, _s in pausas), default=0)
			resultado.pausa_paga = max(
				resultado.pausa_paga, min(feita, previsto_escala, entrada.pausa_paga_min)
			)
		sem_intervalo = intervalo_nao_marcado(entrada, resultado.trabalhado, pausas)
		if sem_intervalo:
			resultado.pausa_paga = 0  # passou de 4h15 sem marcar: o intervalo lançado pelo RH não é pago

	sem_jornada_no_dia = (
		False  # feriado/folga: todo o tempo é extra, mas o art. 59 conta só o que passa de 8h
	)
	if ((entrada.horista and entrada.horista_escalado) or entrada.jornada.neutro) and not setimo_dia:
		# AJ-14: horista por escala não ganha HE por trabalhar em folga ou fim de semana; só acima de 8h no dia
		# (44h na semana: DSR Semanal) ou em feriado sem folga compensatória. Paga o trabalhado; com jornada prevista,
		# até a tolerância diária a menos não é descontado: vale a carga do dia (Art. 58, decisão do RH de 02/11/2026,
		# como no Secullum). O perfil do horista é uma carga diária: o horário dele é nominal, só o total do dia conta.
		# O dia neutro do Secullum (rodízio) segue a mesma regra.
		feriado_pago = entrada.feriado and not entrada.feriado_compensado
		resultado.tipo_dia = tipo_do_dia(entrada.data, feriado=feriado_pago, folga=False, repouso=False)
		normais = 0 if feriado_pago else min(resultado.trabalhado, d.JORNADA_DIARIA_MAXIMA_MIN)
		tolerado = bool(
			not feriado_pago
			and not entrada.jornada.neutro
			and 0 < previsto - resultado.trabalhado <= regra.tolerancia_diaria
		)
		if tolerado:
			normais = previsto
		previsto, atraso, hora_extra = normais, 0, 0 if tolerado else resultado.trabalhado - normais
		sem_jornada_no_dia = feriado_pago
	elif (
		entrada.horista
		and not setimo_dia
		and resultado.tipo_dia not in (d.TIPO_DIA_DOMINGO, d.TIPO_DIA_FERIADO)
	):
		# sem jornada prevista: o trabalhado é a jornada do dia, até o limite legal de 8h
		previsto = resultado.previsto = min(resultado.trabalhado, d.JORNADA_DIARIA_MAXIMA_MIN)
		atraso, hora_extra = 0, resultado.trabalhado - previsto
	elif previsto:
		atraso, hora_extra = apurar_saldo(
			pares, entrada.jornada.periodos, resultado.trabalhado, previsto, regra
		)
	elif entrada.feriado and entrada.feriado_compensado:
		# AJ-03: feriado trabalhado com folga compensatória: as horas viram normais, sem HE
		previsto, atraso, hora_extra = resultado.trabalhado, 0, 0
	else:
		atraso, hora_extra = 0, resultado.trabalhado  # folga ou feriado: todo o tempo é extra
		sem_jornada_no_dia = True
	if entrada.abonado:
		atraso = 0
	elif entrada.minutos_abonados:  # TI-06: abono parcial reduz só o atraso/saída antecipada
		atraso = max(0, atraso - entrada.minutos_abonados)
	resultado.atraso = atraso
	resultado.normais = previsto - atraso
	resultado.hora_extra = hora_extra
	resultado.he_faixas = distribuir_em_faixas(hora_extra, resultado.tipo_dia, regra.faixas_he)
	if (
		atraso > regra.atraso_minimo_pendencia
	):  # o atraso menor é descontado/debitado do mesmo jeito, sem pendência
		resultado.inconsistencias.append(
			Inconsistencia("atraso", BAIXA, f"{atraso} min de atraso/saída antecipada.")
		)
	# Art. 59: no máximo 2h além da jornada normal. Em feriado/folga todo o tempo é pago como extra, mas o limite
	# vale só para o que passa de 8h no dia (a jornada normal); o pagamento continua sendo de todo o tempo.
	acima_da_jornada = (
		max(0, resultado.trabalhado - d.JORNADA_DIARIA_MAXIMA_MIN) if sem_jornada_no_dia else hora_extra
	)
	if acima_da_jornada > regra.limite_he_diaria:
		resultado.inconsistencias.append(
			Inconsistencia(
				"he_acima_limite",
				MEDIA,
				f"{acima_da_jornada} min além da jornada do dia, acima de {regra.limite_he_diaria} min de HE (Art. 59)."
				if sem_jornada_no_dia
				else f"{hora_extra} min de HE, acima de {regra.limite_he_diaria} min (Art. 59).",
			)
		)

	resultado.noturno_real = minutos_noturnos(pares, regra)
	resultado.noturno_ficto = minutos_fictos(resultado.noturno_real, regra.minutos_hora_noturna)

	resultado.intrajornada_suprimida, avisos = intrajornada(
		pares, regra, permite_estendido=entrada.jornada.permite_intervalo_estendido
	)
	if (
		entrada.horista
		and entrada.tolerancia_aviso_intervalo
		and resultado.trabalhado <= regra.jornada_sem_intervalo_ate + entrada.tolerancia_aviso_intervalo
	):
		# poucos minutos além das 4h: quem acompanha é o monitoramento do mês (Alerta Horista), sem poluir o dia
		avisos = [a for a in avisos if a.tipo != "intrajornada"]
	if sem_intervalo:  # instrutor horista: uma pendência só, para o RH (nada de WhatsApp ao instrutor)
		avisos = [a for a in avisos if a.tipo != "intrajornada"] + [sem_intervalo]
	resultado.inconsistencias += avisos
	excesso = None if entrada.horista else excesso_nao_autorizado(entrada, resultado.trabalhado, teve_pausa)
	if excesso:
		resultado.inconsistencias.append(excesso)
	fora_de_hora = posicao_do_intervalo(pares, regra)
	if fora_de_hora:
		resultado.inconsistencias.append(fora_de_hora)

	resultado.interjornada_suprimida = interjornada_suprimida(
		consideradas[0], entrada.marcacoes_dia_anterior, regra.interjornada_minima
	)
	if resultado.interjornada_suprimida:
		resultado.inconsistencias.append(
			Inconsistencia(
				"interjornada",
				MEDIA,
				f"Descanso entre jornadas {resultado.interjornada_suprimida} min abaixo do mínimo de {regra.interjornada_minima} min.",
			)
		)
	if entrada.estagio:
		_aplicar_estagio(resultado, entrada)
	return resultado


SEM_EFEITO_NO_ESTAGIO = ("he_acima_limite", "intrajornada", "interjornada")


def _aplicar_estagio(resultado: ResultadoDia, entrada: EntradaDia) -> None:
	"""EST-04: o que passa do previsto (ou da carga diária do TCE) não é hora extra nem banco: fica em
	`excesso_estagio` com inconsistência Alta (risco de vínculo CLT). Sem intervalo indenizado nem
	interjornada paga; o noturno fica só para conferência. Atraso e falta continuam (descontam a bolsa)."""
	excesso = resultado.hora_extra
	limite = entrada.limite_diario_estagio
	if limite and resultado.normais > limite:
		excesso += resultado.normais - limite
		resultado.normais = limite
	resultado.hora_extra = 0
	resultado.he_faixas = []
	resultado.intrajornada_suprimida = resultado.interjornada_suprimida = 0
	resultado.inconsistencias = [i for i in resultado.inconsistencias if i.tipo not in SEM_EFEITO_NO_ESTAGIO]
	if excesso > 0:
		resultado.excesso_estagio = excesso
		resultado.inconsistencias.append(
			Inconsistencia(
				"excesso_jornada_estagio",
				ALTA,
				f"Jornada de estágio passou do limite do TCE em {excesso} min (risco de vínculo CLT).",
			)
		)


INTERVALO_NAO_MARCADO = "intervalo_nao_marcado_horista"


def intervalo_da_escala(entrada: EntradaDia) -> int:
	"""O maior intervalo previsto no dia do horista (0 = sem intervalo na escala ou não é horista)."""
	if not entrada.horista or entrada.jornada.neutro:
		return 0
	periodos = sorted(entrada.jornada.periodos, key=lambda p: p.inicio)
	return max((b.inicio - a.fim for a, b in pairwise(periodos) if b.inicio > a.fim), default=0)


def intervalo_nao_marcado(
	entrada: EntradaDia, trabalhado: int, pausas: list[tuple[int, bool]]
) -> Inconsistencia | None:
	"""Instrutor horista (horista com pausa paga no cargo; RH, 09/11/2026): passou de 4h + a pausa (4h15, exato) sem
	marcar o intervalo no relógio. Conta o tempo do dia com o intervalo que o RH lançou (ele não muda a decisão). O
	intervalo lançado nesse dia não é pago; o instrutor não recebe WhatsApp: o RH é avisado e o termo do mês registra."""
	if not (entrada.horista and entrada.pausa_paga_min) or entrada.feriado or entrada.jornada.neutro:
		return None
	if any(not do_sistema for _m, do_sistema in pausas):  # marcou o intervalo no relógio
		return None
	lancado = sum(m for m, _do_sistema in pausas)
	limite = entrada.regra.jornada_sem_intervalo_ate + entrada.pausa_paga_min
	if trabalhado + lancado <= limite:
		return None
	total = trabalhado + lancado
	return Inconsistencia(
		INTERVALO_NAO_MARCADO,
		MEDIA,
		f"Trabalhou {total // 60}h{total % 60:02d} sem marcar o intervalo (passou de {limite // 60}h{limite % 60:02d}). "
		+ (
			f"Intervalo de {lancado} min lançado pelo RH, sem remuneração."
			if lancado
			else "O RH lança o intervalo; ele não é remunerado."
		),
	)


def excesso_nao_autorizado(entrada: EntradaDia, trabalhado: int, teve_pausa: bool) -> Inconsistencia | None:
	"""Cargo com pausa paga (ex.: instrutor de 4h): passou da jornada + a pausa (ainda não feita) + a tolerância do dia
	= horas não autorizadas (pedido do RH, 04/11/2026). Ex.: 4h18 sem pausa → incluir a pausa resolve (4h03); 4h52
	sem pausa → 4h37 mesmo com a pausa: 37 min não autorizados, pagos, e a notificação oficial (não automática).
	Com uma pausa já feita (batida ou incluída), a conta é sobre o trabalhado: jornada + a tolerância."""
	regra, previsto = entrada.regra, entrada.jornada.minutos
	if not entrada.pausa_paga_min or not previsto or entrada.feriado or entrada.jornada.neutro:
		return None
	excesso = trabalhado - previsto - (0 if teve_pausa else entrada.pausa_paga_min)
	if excesso <= regra.tolerancia_diaria:
		return None
	pausa = "já com a pausa feita" if teve_pausa else f"já contando a pausa de {entrada.pausa_paga_min} min"
	return Inconsistencia(
		"excesso_jornada_nao_autorizada",
		MEDIA,
		f"{excesso} min além da jornada contratada ({previsto // 60}h{previsto % 60:02d}), {pausa} e a tolerância de "
		f"{regra.tolerancia_diaria} min: horas não autorizadas. As horas são pagas; notifique o colaborador oficialmente.",
	)
