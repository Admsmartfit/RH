# PRD — Envio dos totais da folha ao sistema de gestão

Aprovado pelo RH em 29/12/2026.

## Por quê
O sistema de gestão (`gestao.ricardo.home.nom.br`, outro servidor) baixa da Caixa de entrada do Nibo as guias que a
contabilidade publica (FGTS, INSS, IRRF, relação bancária) e confere os pagamentos no extrato do banco. Para fechar a
conta, ele precisa saber **quanto a contabilidade declarou de folha**. Este programa já sabe: baixa do eSocial o
S-1200 (remuneração) e o S-1210 (pagamentos) para a Conferência eSocial.

## Regras (decididas pelo RH)
1. **Nenhuma consulta nova ao eSocial.** O limite é de 10 acessos por dia por CNPJ, dividido com a contabilidade. O
   envio só repassa o que já foi baixado. A conferência eSocial passa a rodar às **22h** (a contabilidade está
   fechada; usa os acessos do dia).
2. **Só totais por empresa × competência**: trabalhadores com S-1200, líquido pago (soma do `vrLiq` dos S-1210 pelo
   `perRef`), quantidade de pagamentos e o último dia de pagamento. Nenhum nome, CPF ou valor por pessoa.
3. Competência = mês do calendário (como na Conferência eSocial). O pagamento da folha de novembro vem no S-1210 de
   dezembro: o envio lê os eventos da competência e da seguinte.
4. **Uma vez por noite, às 23h30**, só o que mudou desde o último envio. "Enviar agora" reenvia tudo.
5. Só **System Manager** configura (tela **Configuracao Sistema Gestao**): endereço, token de serviço do Cloudflare
   (Client ID e Secret) e a chave `cc_...` do sistema de gestão (Password). Botão **Testar conexão**.
6. Falha no envio não muda nada no programa: fica no "Resultado" da configuração e vai de novo na noite seguinte.
7. Rubricas do Fechamento de Ponto (horas extras, faltas) **ficam para depois**.

## Onde está
- Regra pura: `engine/totais_gestao.py` (`totais`, `payload`), testes em `engine/tests/test_totais_gestao.py`.
- Cliente HTTP puro: `integrations/gestao/client.py` (testes em `integrations/gestao/tests/`).
- Frappe: `payroll_handoff/envio_gestao.py` (`noturno`, `testar_conexao`, `enviar_agora`) e o DocType Single
  `Configuracao Sistema Gestao`.
- Do lado do sistema de gestão: porta `/api/integracao/v1` (repositório do sistema de gestão,
  `docs/INTEGRACAO_RH_PASSO_A_PASSO.md`).

## Formato enviado
```json
{"id_externo": "esocial-23620822000170-2026-11", "cnpj": "23620822000170", "competencia": "2026-11",
 "tipo": "mensal", "fonte": "esocial", "versao": 20261229233000,
 "totais": {"liquido": 77000.00, "trabalhadores": 41, "pagamentos": 41, "ultimo_pagamento": "2026-12-05"}}
```
