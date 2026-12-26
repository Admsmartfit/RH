---
id: talentos-cadastro
titulo: "Banco de Talentos: QR Code, triagem, entrevista e dupla aprovação"
publico: RH, Gestor
tema: Banco de Talentos
palavras_chave: banco de talentos, entrevista rapida, perfil, completar cadastro, prestador, professor, recepcao, limpeza, pj, qr code, cref, aprovar, credenciamento, entrevista, google meet, funil, triagem, modalidade, informal, mei, estrelas
manual: PRD-banco-talentos-v3.md
telas: banco-talentos
---
## Objetivo
Levar o candidato do QR Code ao Banco Ativo: triagem, entrevista por vídeo com nota em estrelas, modalidade de
contratação e as duas aprovações (gerente e RH). Só quem está no Banco Ativo recebe ofertas de plantão.

## Pré-requisitos
- O texto do termo de credenciamento aprovado pelo jurídico. {{verificar:termo_credenciamento}}
- No cargo, marque **Pede CREF (professor)** ou **Pede o PDF da CTPS Digital** (seção Banco de Talentos).
- Valor pago por cargo em cada modalidade (hora-aula para professor; diária para recepção e limpeza).

## Passo a passo
### Cadastrar o termo e os valores
- O que fazer: crie o termo com o texto do jurídico e marque **Vigente**. Em cada modalidade (CLT, PJ, MEI,
  Informal), informe o valor por cargo: hora-aula (com % de domingo, feriado e noturno) ou diária.
- Onde acessar: [[desk-lista:Modalidade de Contratacao|Modalidades de contratação]]

### Imprimir o QR Code
- O que fazer: escolha a empresa no filtro e clique em **QR Code da unidade** → **Imprimir**. O candidato preenche
  uma tela só (nome, CPF, celular, cargo e, do professor, o número do CREF) e confirma o celular com o código de 4
  dígitos. Com a triagem automática desligada, ele vai direto para a Entrevista.
- Onde acessar: [[painel:banco-talentos|Banco de Talentos]]

### Triagem e entrevista
- O que fazer: na aba **Funil**, abra o cartão. Na Triagem (só com a triagem automática ligada), o RH clica em
  **Liberar para a entrevista**. Na Entrevista, confira o **Perfil do candidato** (cargo, turnos, CEP, bairro,
  e-mail; do professor, CREF com validade e as aulas; a modalidade sugerida e as observações). Já conversou com ele?
  Dê as estrelas, **Marcar todos** no checklist e **Entrevista feita: aprovar** (Modo A). Por vídeo: um horário
  basta (Modo B); o Google Meet é criado quando o candidato confirma. Ao aprovar, o link para completar o cadastro
  sai na hora. Se ele pode trabalhar em outras unidades, marque-as em **Também atende as unidades** (no Banco Ativo,
  **Salvar as unidades**). O QR de outra unidade não cria outro cadastro: o código inclui a unidade.
- Onde acessar: [[painel:banco-talentos|Banco de Talentos]]

### Agenda Google (Meet)
- O que fazer: conecte uma vez a agenda Google da empresa (Google Settings e Google Calendar) e escolha-a na
  configuração do Banco de Talentos.
- Onde acessar: [[desk:Configuracao Banco de Talentos]]

### Validação do RH
- O que fazer: em Validação, confira o resumo e a **modalidade** (MEI é bloqueado para professor; Informal só
  administrador, RH e financeiro). O link pede por tipo: PJ (CNPJ, razão social e PIX), autônomo (PIX, nascimento,
  endereço e dependentes) e CLT (nascimento, endereço, PIS e CTPS); o professor sem foto do CREF manda também.
  Com tudo completo, **Aprovar (RH)**.
- Onde acessar: [[painel:banco-talentos|Banco de Talentos]]

## Como testar
- Ação: abra o link do QR num celular, faça o cadastro de teste e leve o cartão até o Banco Ativo.
- Resultado esperado: o cartão anda Triagem → Entrevista → Validação → Banco Ativo, e o candidato recebe as
  mensagens pelo WhatsApp em cada etapa.
