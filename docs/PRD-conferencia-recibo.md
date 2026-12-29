# PRD — Conferência do recibo de salário (Fechamento de Ponto x contabilidade)

## Objetivo
Saber se a contabilidade lançou na folha os valores que o ponto mandou (horas extras, adicional noturno, faltas etc.).

## Fonte
- A contabilidade (Prosoft) põe no Nibo o PDF "RECIBO DE PAGAMENTO DE SALÁRIO" (título "RECIBO DE SALÁRIO").
- O sistema de gestão baixa do Nibo e entrega ao RH pela porta de integração (`GET /api/integracao/v1/documentos`,
  permissão `documentos:ler`, só das academias da chave). PIS/COFINS e sindicato nunca vêm.
- O RH não guarda o PDF: lê, confere e grava só o resultado. Nenhuma consulta ao eSocial.

## Leitura (engine/recibo_prosoft.py, Python puro)
- Duas vias por página (a segunda é ignorada); funcionário que continua na página seguinte ("Folha 1/2") é juntado.
- Colunas pela posição do cabeçalho (Referência, Vencimentos, Descontos). Funcionário: "000041148 - NOME".
- Confere dentro do recibo: soma das linhas = totais; líquido = vencimentos − descontos (tolerância R$ 0,05).

## Conferência (engine/conferencia_recibo.py, Python puro)
- Recibo ↔ funcionário pelo PIS ou pelo nome (sem acento; o PDF perde os acentos).
- Rubrica do Fechamento de Ponto ("Código na folha") ↔ coluna Cod do recibo; valor = Vencimento ou Desconto.
- Achados: REC-RUB (valor diferente), REC-RUB-AUSENTE, REC-SEM-RECIBO (erros); REC-RUB-EXTRA (código de ponto no
  recibo sem vir do fechamento), REC-SEM-COLAB (alertas); REC-INTERNO (conta errada no recibo, erro).

## Quando
- Todo dia às 23h45 (depois do envio das 23h30), para a competência anterior, se a Configuracao Sistema Gestao
  estiver ligada. Botão: `payroll_handoff.conferencia_recibo.conferir_agora` (RH Ponto / System Manager).
- Resultado na `Conferencia Recibo Salario` (uma por empresa e competência), visível a RH Ponto e System Manager.

## Pré-requisito
A chave `cc_` do RH precisa da permissão `documentos:ler` no sistema de gestão.
