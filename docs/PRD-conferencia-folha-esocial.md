# PRD — Conferência da folha com o eSocial (certificado A1)

Aprovado em 03/12/2026. Versão enxuta e **só de leitura** do "Auditor de Conformidade Contábil e eSocial".

## Por quê
O programa não emite nem transmite documento de folha (isso é do Secullum e da contabilidade). Mas ele sabe o que
deveria ir para a folha: rubricas do Fechamento de Ponto, salário vigente, RPAs, afastamentos, admissões e
desligamentos. Comparar isso com o que a contabilidade de fato declarou no eSocial pega erro antes de pagar.

## Como funciona
1. **Configuracao eSocial** (uma por empresa, só System Manager): certificado A1 (.pfx, arquivo privado), senha
   (Password), ambiente (Produção / Produção restrita), modo de teste, busca ativa. CNPJ vem do `Company.tax_id`.
2. **Busca** (`ingestion/esocial.py`, cliente puro em `integrations/esocial/`): só os webservices de consulta de
   identificadores (empregador por competência: S-1200, S-1210, S-3000; trabalhador por CPF: S-2200, S-2206, S-2230,
   S-2299) e de download por Id. SOAP com mTLS e pedido assinado (XMLDSig). Idempotente pelo Id (`Evento eSocial`).
   **O CID e o atestado nunca são gravados** (`sem_dados_sensiveis`).
3. **Conferência** (`payroll_handoff/conferencia_esocial.py`, regra pura em `engine/auditoria_folha.py`), por
   empresa × competência (mês do calendário): rubricas do fechamento × S-1200 pelo `codigo_folha` do componente
   (tolerância R$ 0,05), salário, admissão, desligamento, afastamentos ≥ 16 dias e férias, RPAs, e anomalias
   (aumento 2× em 12 meses, redução, rubrica inédita, folha sem batida e sem afastamento, batida em afastamento ou
   após desligamento, exclusão/retificação).
4. **Tratamento**: cada divergência fica Aberta / Cobrada do contador / Justificada (texto obrigatório) / Resolvida,
   com quem e quando; a situação e a justificativa continuam nas conferências seguintes (pela `chave`).
5. **Tela** `/ponto/conferencia-folha` (RH Ponto e System Manager) e planilha para o contador (XLSX). Competência
   com erros fica só na tela Conferência eSocial (sem cartão no quadro de tarefas desde 07/12/2026). Rodada diária às 22h (RH, 29/12/2026: usa os acessos do dia com a contabilidade fechada).

## Fora do escopo
Guias S-5011/S-5013, tabelas S-1000 a S-1070, scorecard do contador, transmissão de qualquer evento.

## Primeiro uso real
Os endereços dos webservices são constantes em `integrations/esocial/client.py`: confira-os na primeira busca em
Produção restrita antes de ligar em Produção.
