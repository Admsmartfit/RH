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
- O que fazer: a conferência roda sozinha todo dia às 5h30. Para ver, escolha a competência e **Todas as empresas**
  (cada pessoa mostra a empresa dela) ou uma empresa só. **Conferir agora** antecipa a busca.
- Onde acessar: [[painel:conferencia-folha|Conferência eSocial]]

### Importar o arquivo do portal do eSocial
- O que fazer: clique em **Importar arquivo do eSocial**: a tela mostra o passo a passo e o link do portal (Download >
  Solicitação, todos os eventos, período já calculado). Baixe o ZIP em Download > Consulta, escolha o arquivo e clique
  em **Importar**. Não gasta os acessos diários; o programa usa no máximo 3 por dia por empresa (campo "Acessos por
  dia que o programa pode usar" na configuração).
- Onde acessar: [[painel:conferencia-folha|Conferência eSocial]]

### Ver os lançamentos de um colaborador
- O que fazer: clique em **Ver os lançamentos por colaborador**: de um lado o que o ponto mandou, do outro o que veio do
  eSocial. "Sem dados do eSocial" quer dizer que nada foi baixado (confira a configuração).
- Onde acessar: [[painel:conferencia-folha|Conferência eSocial]]

### Tratar as divergências
- O que fazer: **Erros** a contabilidade precisa corrigir; **Fora do padrão** você confere e clica em **Justificar**.
  Use **Resolvida** quando já foi corrigido.
- Onde acessar: [[painel:conferencia-folha|Conferência eSocial]]

### Mandar o e-mail à contabilidade
- O que fazer: cadastre o **E-mail da contabilidade** na configuração. Na conferência, clique em **E-mail para a
  contabilidade**, marque os casos, escolha o motivo provável de cada um, clique em **Gerar e-mail**, revise o texto
  e clique em **Enviar à contabilidade**. A planilha vai anexa e os casos ficam como cobrados.
- Onde acessar: [[desk-lista:Configuracao eSocial|Configuração eSocial]]

## Como testar
- Ação: com o **Modo de teste** ligado, clique em **Conferir agora**.
- Resultado esperado: a competência aparece na lista com a situação e o número de erros e avisos.
