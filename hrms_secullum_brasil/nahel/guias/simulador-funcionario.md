---
id: simulador-funcionario
titulo: Testar o sistema como funcionário (simulador)
publico: TI
tema: Técnico
palavras_chave: simulador, simulacao, teste, testar, funcionario ficticio, semana de teste, cartao secullum, espelho, treinamento
manual: PRD-simulador-funcionario.md
telas: cartao
---
## Objetivo
Viver uma semana de funcionário de teste: aceite do WhatsApp, batida esquecida, atraso, hora extra, falta com
atestado, termo de ocorrências e demissão. No fim sai o cartão ponto no formato do Secullum.

## Pré-requisitos
- Ser administrador (System Manager).
- O WhatsApp conectado (Evolution). O interruptor geral pode continuar desligado: a empresa simulada envia sozinha.

## Passo a passo
### Começar
- O que fazer: crie uma simulação com o seu nome e o seu celular, salve e clique em **Iniciar**. A tela mostra o
  CPF e a data de nascimento fictícios e o link do aceite.
- Onde acessar: [[desk-lista:Simulacao de Funcionario|Simulações de funcionário]]

### Aceitar o WhatsApp pelo celular
- O que fazer: abra o link do aceite no celular, informe o CPF e a data de nascimento da simulação e aceite. Sem o
  aceite a semana não anda sozinha.

### Viver a semana
- O que fazer: cada avanço é um dia, pelo botão **Avançar um dia** ou sozinho no intervalo escolhido. Na quarta
  chega o WhatsApp da batida esquecida: responda pelo link informando a saída de 17:00. Depois aprove a resposta e
  lance o atestado de sexta no cartão do colaborador.
- Onde acessar: [[painel:cartao|Cartão ponto]]

### Termo e conclusão
- O que fazer: emita o termo de ocorrências da semana, assine pelo celular e clique em **Concluir**. O colaborador é
  demitido no último dia e o cartão ponto no formato do Secullum fica anexado à simulação.
- Onde acessar: [[painel:termos|Termos de ocorrências]]

## Como testar
- Ação: inicie uma simulação, aceite o WhatsApp pelo celular e avance até a quarta-feira.
- Resultado esperado: chega no seu celular a mensagem da batida esquecida, e o quadro "O que você faz" marca o
  aceite com ✅. Nada da empresa simulada vai ao Secullum.
