---
id: talentos-plantoes
titulo: Plantões do Banco de Talentos, estrelas e pagamento
publico: RH, Gestor
tema: Banco de Talentos
palavras_chave: convocacao rapida, liberar limite, confirmar selecionados, plantao, plantoes, pagamento, nfse, nota fiscal, valor hora, hora aula, diaria, limite, estrelas, convidar, sos
manual: PRD-banco-talentos-v3.md
telas: banco-talentos
---
## Objetivo
Convidar quem está no Banco Ativo, confirmar cada plantão com as estrelas e passar ao financeiro o valor.

## Pré-requisitos
- Valor por cargo nas modalidades e o limite de plantões no mês (padrão 6; 0 = sem limite).

## Passo a passo
### Convidar (busca SOS)
- O que fazer: na aba **Funil**, filtre por cargo, modalidade, disponibilidade e estrelas. No cartão do Banco
  Ativo, clique em **Convidar…**: escolha uma vaga aberta ou **Nova convocação rápida** (data, início e fim; a vaga
  é criada na hora só para esse talento). A hora-aula só vale em horas cheias. O cartão mostra os plantões do mês
  (ex.: 4/6), o alerta do CREF e o botão **Liberar limite**. Na cascata automática, só recebe quem atende o turno e
  a aula da vaga, os de mais estrelas primeiro.
- Onde acessar: [[painel:banco-talentos|Banco de Talentos]]

### Confirmar e dar as estrelas
- O que fazer: na aba **Plantões**, dê as estrelas na própria linha, ajuste o horário (quando bate ponto) e clique
  em **Confirmar realizado** ou **Faltou**; para vários, marque e **Confirmar selecionados**. Hora-aula e diária
  não batem ponto: vale o valor combinado (hora-aula cheia com domingo e feriado em dobro e noturno de 20%; diária
  negociada, sem acréscimo).
- Onde acessar: [[painel:banco-talentos|Banco de Talentos]]

### Registrar a nota e pagar
- O que fazer: ME e MEI: na aba **Pagamentos** → **PJ e MEI**, clique em **Pedir a NFS-e** (o prestador envia uma
  nota do mês pelo link) ou **Anexar NFS-e**; com a nota, **Baixar pagamento**. O autônomo (Informal) é pago pelo
  **RPA** (guia "Pagar o autônomo pelo RPA").
- Onde acessar: [[painel:banco-talentos|Banco de Talentos]]

## Como testar
- Ação: abra o relatório **Plantoes Eventuais a Pagar** do mês no Desk.
- Resultado esperado: uma linha por plantão com a modalidade, o valor e a NFS-e (ou "pendente").
