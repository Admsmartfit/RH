---
id: talentos-rpa
titulo: Pagar o autônomo pelo RPA
publico: RH
tema: Banco de Talentos
palavras_chave: rpa, recibo, autonomo, informal, inss, iss, irrf, imposto, pix, pagamento, contabilidade, tabela fiscal, esocial
manual: PRD-rpa-autonomos.md
telas: banco-talentos
---
## Objetivo
Pagar o plantão do autônomo pessoa física (modalidade Informal) com o recibo (RPA), as retenções certas e o arquivo
do mês para a contabilidade.

## Pré-requisitos
- A tabela fiscal do autônomo completa: INSS 11%, ISS 5%, teto do INSS e tabela do IR (números da contabilidade;
  só o administrador cadastra).
- O plantão confirmado como realizado na aba **Plantões**.

## Passo a passo
### Cadastrar ou conferir a tabela fiscal
- O que fazer: o administrador abre a tabela, preenche o teto do INSS, as faixas do IR, a dedução por dependente, o
  desconto simplificado e a redução do IR. Sem isso o RPA fica em Prévia e o quadro de tarefas avisa.
- Onde acessar: [[desk-lista:Tabela Fiscal Autonomo|Tabela fiscal do autônomo]]

### Consolidar
- O que fazer: na aba **Pagamentos** → **Autônomos (RPA)**, clique em **Consolidar todos** do mês (ou marque os
  plantões e **Consolidar RPA**). Sai um RPA por pessoa e por mês do serviço, em Prévia.
- Onde acessar: [[painel:banco-talentos|Banco de Talentos]]

### Programar e baixar o PIX
- O que fazer: **Pagar hoje** mostra o líquido e a chave PIX (com **Copiar**); feito o PIX, **PIX feito: baixar**.
  Para outro dia, **Agendar data futura** mostra o valor e, depois do PIX, **Baixar pagamento** com
  a data real: o RPA ganha o número, o PDF vai ao prestador (e-mail e WhatsApp, com o link para confirmar o
  recebimento) e o dossiê ao administrador e ao RH. Se o IR mudar pela data, a diferença fica para o próximo RPA.
  O financeiro faz o mesmo pelo Desk.
- Onde acessar: [[desk-lista:Recibo de Pagamento Autonomo|Recibos de pagamento a autônomo]]

### Arquivo da contabilidade
- O que fazer: no fim do mês, **Exportar o mês**: planilha (por CPF, ISS por município e RPAs) e CSV. A contabilidade
  importa e transmite o eSocial.
- Onde acessar: [[painel:banco-talentos|Banco de Talentos]]

## Como testar
- Ação: consolide um plantão de teste, programe e baixe o PIX com a data de hoje.
- Resultado esperado: o RPA fica Pago com número, PDF e dossiê, e o prestador recebe o link do recibo.
