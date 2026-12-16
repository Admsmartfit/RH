---
id: documentos-prontuario
titulo: "Documentos do prontuário: modelos em Word, kits de admissão e emissão em PDF"
publico: RH
tema: Pessoas
palavras_chave: contrato, contrato de experiencia, admissao, kit, modelo, docx, word, pdf, prontuario, minuta, regulamento, auxilio, assinatura, prorrogacao
manual: PRD-documentos-prontuario.md
telas: modelos-documento, colaborador
---
## Objetivo
Emitir os documentos da admissão (contrato de experiência, regulamentos, anexos) já preenchidos com os dados da
empresa e do colaborador, em PDF, guardados no prontuário de forma que não podem ser alterados.

## Pré-requisitos
- Na empresa, a seção **Dados para contratos**: razão social, sócio administrador e CPF, endereço da unidade e
  Cidade/UF com acento (ex.: Vitória/ES).
- No colaborador: CPF, estado civil, endereço, cargo e a Atribuição de salário.
- Os modelos em Word (.docx) usados hoje pelo RH.

## Passo a passo
### Enviar os modelos em Word
- O que fazer: escolha o **Cargo** e clique em **Enviar modelo em Word (.docx)** com o contrato e os anexos
  daquele cargo (cada cargo tem os seus). O programa converte para HTML, troca os
  espaços em branco (XXXX, __/__/____, [endereço]) pelas variáveis e mostra o resultado da validação. Modelo
  **Válido** já fica ativo. Para trocar um modelo, use **Substituir .docx**; para apagar, **Excluir** (se já foi
  usado, ele só fica inativo). O kit do cargo (experiência e prazo indeterminado) nasce sozinho quando o contrato
  chega e ganha os anexos enviados para o mesmo cargo; o botão **Montar kits dos cargos** refaz isso.
- Onde acessar: [[painel:modelos-documento|Modelos de documentos]]

### Ajustar o texto (se quiser)
- O que fazer: clique em **Editar**. À direita fica a lista de variáveis (clique para copiar). O validador avisa
  qualquer espaço em branco que sobrou; modelo inválido não pode ser ativado. **PDF de teste** gera o PDF do texto como
  está (mesmo sem salvar), com dados de exemplo ou de um colaborador escolhido em "Teste com"; o que faltar no cadastro
  sai como [FALTA: ...]. Nada é gravado no prontuário.
- Onde acessar: [[painel:modelos-documento|Modelos de documentos]]

### Emitir para o colaborador
- O que fazer: no colaborador, em **Prontuário & Contratos**, clique em **Emitir documentos**. Escolha o kit (o do
  cargo vem sugerido) ou um documento avulso, o prazo da experiência (30, 45 ou 90 dias; o término aparece na hora)
  e confira os dados. O que faltar aparece em vermelho com o link do cadastro: a emissão só sai com tudo completo.
  Depois, **Baixar PDF único p/ impressão**.
- Onde acessar: [[painel:colaborador|Colaborador]]

### Depois de assinado
- O que fazer: clique em **Marcar assinado**. Documento errado é **Cancelado** com motivo (o PDF continua
  guardado). Dez dias antes do fim da experiência, o quadro de tarefas avisa.
- Onde acessar: [[painel:colaborador|Colaborador]]

## Como testar
- Ação: emita o kit de um colaborador de teste e abra o PDF único.
- Resultado esperado: nomes, CPF, datas e o salário por extenso preenchidos, sem nenhum XXXX.
