---
id: talentos-plantoes
titulo: Plantões do Banco de Talentos, estrelas e pagamento
publico: RH, Gestor
tema: Banco de Talentos
palavras_chave: plantao, plantoes, pagamento, nfse, nota fiscal, valor hora, hora aula, diaria, limite, estrelas, convidar, sos
manual: PRD-banco-talentos-v2.md
telas: banco-talentos
---
## Objetivo
Convidar quem está no Banco Ativo, confirmar cada plantão com as estrelas e passar ao financeiro o valor.

## Pré-requisitos
- Valor por cargo nas modalidades e o limite de plantões no mês (padrão 6; 0 = sem limite).

## Passo a passo
### Convidar (busca SOS)
- O que fazer: na aba **Funil**, filtre por cargo, modalidade, disponibilidade e estrelas. No cartão do Banco
  Ativo, clique em **Convidar para vaga…** e escolha a vaga aberta. A hora-aula só vale em horas cheias.
- Onde acessar: [[painel:banco-talentos|Banco de Talentos]]

### Confirmar e dar as estrelas
- O que fazer: na aba **Plantões**, clique em **Confirmar realizado** e dê de 1 a 5 estrelas. Hora-aula e diária
  não batem ponto: vale o valor combinado (hora-aula cheia com domingo e feriado em dobro e noturno de 20%; diária
  negociada, sem acréscimo).
- Onde acessar: [[painel:banco-talentos|Banco de Talentos]]

### Registrar a nota e pagar
- O que fazer: ME e MEI: o RH registra o número e anexa a **NFS-e**; só então o plantão pode ser marcado como pago.
  O autônomo (Informal) é pago pelo **RPA**, na aba **Pagamentos** (guia "Pagar o autônomo pelo RPA").
- Onde acessar: [[painel:banco-talentos|Banco de Talentos]]

## Como testar
- Ação: abra o relatório **Plantoes Eventuais a Pagar** do mês no Desk.
- Resultado esperado: uma linha por plantão com a modalidade, o valor e a NFS-e (ou "pendente").
