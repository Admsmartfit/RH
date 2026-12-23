---
id: consignados
titulo: Consignados do mês para a contabilidade (Crédito do Trabalhador)
publico: RH
tema: Folha
palavras_chave: consignado, emprestimo, credito do trabalhador, econsignado, dataprev, emprega brasil, contabilidade, parcela, 9253
manual: prd_consignados_mensais_para_contabilidade.md
telas: consignados
---
## Objetivo
Buscar todo mês, com o certificado A1 de cada empresa, os empréstimos consignados do Crédito do Trabalhador que
devem ser descontados na folha e entregar a relação (PDF ou planilha) à contabilidade. O programa **só lê** os
dados da Dataprev: não calcula a margem nem desconta nada.

## Pré-requisitos
- O certificado A1 (.pfx) e a senha cadastrados na Configuração eSocial da empresa (o mesmo da conferência da folha).
- O CNPJ da empresa no campo **Tax ID**.
- Os contratos do mês saem a partir do **dia 21** (a Dataprev fecha a competência no dia 20).

## Passo a passo
### Buscar os consignados do mês
- O que fazer: escolha a competência e **Todas as empresas** e clique em **Buscar consignados (certificado
  digital)**. Matriz e filiais vêm numa consulta só. Empresa com problema (certificado vencido, sem procuração)
  aparece em vermelho com o motivo, sem parar as outras.
- Onde acessar: [[painel:consignados|Consignados]]

### Importar o arquivo do portal (se a Dataprev estiver fora)
- O que fazer: baixe o arquivo no Portal Emprega Brasil e clique em **Importar arquivo (.json/.csv)**. Se o
  arquivo não trouxer o CNPJ, escolha a empresa antes. Depois apague o arquivo do computador.
- Onde acessar: [[painel:consignados|Consignados]]

### Conferir e anotar
- O que fazer: confira os avisos de cada linha (desligado, férias, afastado, sem cadastro no ponto, novo, valor
  mudou) e a lista dos contratos que saíram desde o mês anterior. Clique em **✎ anotar** para deixar um recado à
  contabilidade na linha.
- Onde acessar: [[painel:consignados|Consignados]]

### Entregar à contabilidade
- O que fazer: clique em **Imprimir PDF p/ contabilidade** (marque **Uma empresa por página** se cada empresa vai a
  um analista) ou **Baixar planilha (Excel/CSV)**. Baixar um dos dois fecha a tarefa do mês no quadro de tarefas.
- Onde acessar: [[painel:consignados|Consignados]]

## Como testar
- Ação: com o **Modo de teste** ligado na Configuração eSocial, clique em **Buscar consignados**.
- Resultado esperado: o registro das consultas mostra "consulta realizada com sucesso — 0 empréstimos".
