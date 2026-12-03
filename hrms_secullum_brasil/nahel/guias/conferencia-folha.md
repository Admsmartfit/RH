---
id: conferencia-folha
titulo: Conferir a folha com o eSocial (certificado A1)
publico: RH, TI
tema: Folha
palavras_chave: esocial, certificado, a1, contador, contabilidade, folha, conferencia, divergencia, s-1200, rubrica
manual: PRD-conferencia-folha-esocial.md
telas: conferencia-folha
---
## Objetivo
Baixar do eSocial, com o certificado A1 da empresa, o que a contabilidade declarou (folha, admissões, afastamentos,
desligamentos) e comparar com o que o ponto mandou para a folha. O programa **só lê** o eSocial: nada é enviado ao
governo.

## Pré-requisitos
- O certificado A1 (.pfx) da empresa e a senha dele.
- O CNPJ da empresa no campo **Tax ID** da empresa.
- O **Código na folha** de cada componente de salário igual ao código da rubrica da contabilidade.

## Passo a passo
### Cadastrar o certificado
- O que fazer: clique em **Adicionar**, escolha a empresa, anexe o .pfx (o arquivo fica privado), informe a senha e
  marque **Busca ativa**. Comece em **Produção restrita** ou com **Modo de teste** para conferir.
- Onde acessar: [[desk-lista:Configuracao eSocial|Configuração eSocial]]

### Conferir uma competência
- O que fazer: escolha a empresa e o mês e clique em **Conferir agora**. A busca roda em segundo plano; de madrugada
  ela também roda sozinha.
- Onde acessar: [[painel:conferencia-folha|Conferência da folha]]

### Tratar as divergências
- O que fazer: abra a competência. **Erros** a contabilidade precisa corrigir (clique em **Cobrei do contador**);
  **Fora do padrão** você confere e clica em **Justificar** (o texto é obrigatório e vale nas próximas conferências).
  Use **Planilha para o contador** para mandar a lista.
- Onde acessar: [[painel:conferencia-folha|Conferência da folha]]

## Como testar
- Ação: com o **Modo de teste** ligado, clique em **Conferir agora**.
- Resultado esperado: a competência aparece na lista com a situação e o número de erros e avisos.
