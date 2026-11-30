---
id: simulador-funcionario
titulo: Testar o sistema como funcionário (simulador)
publico: TI
tema: Técnico
palavras_chave: simulador, simulacao, teste, testar, funcionario ficticio, semana de teste, roteiro, cartao secullum, espelho, treinamento
manual: PRD-simulador-funcionario.md
telas: cartao
---
## Objetivo
Testar o sistema como funcionário, num dos 8 roteiros: semana do mensalista, mês com banco de horas e fechamento,
instrutor horista, escala e cobertura, estagiário, professor, mudança de horário e comunicação, ausências longas.
No fim sai o cartão ponto no formato do Secullum.

## Pré-requisitos
- Ser administrador (System Manager).
- O WhatsApp conectado (Evolution). O interruptor geral pode continuar desligado: a empresa simulada envia sozinha.

## Passo a passo
### Começar
- O que fazer: crie uma simulação, escolha o **Roteiro**, informe o seu nome e o seu celular, salve e clique em
  **Iniciar**. A tela mostra o CPF e a data de nascimento fictícios, o link do aceite e o roteiro com as datas.
- Onde acessar: [[desk-lista:Simulacao de Funcionario|Simulações de funcionário]]

### Aceitar o WhatsApp pelo celular
- O que fazer: abra o link do aceite no celular, informe o CPF e a data de nascimento da simulação e aceite. Sem o
  aceite a semana não anda sozinha.

### Seguir o roteiro
- O que fazer: cada avanço é um passo do roteiro, pelo botão **Avançar** ou sozinho no intervalo escolhido. O quadro
  "O que você faz" diz o que fazer em cada passo, como colaborador (pelo celular), gestor ou RH (no painel). Cada
  tarefa ganha ✅ quando o sistema confirma; as de conferir na tela têm o botão **Marquei como feita**.
- Onde acessar: [[painel:cartao|Cartão ponto]]

### Termo e conclusão
- O que fazer: no último passo, faça o que o quadro pede (termo, fechamento...) e clique em **Concluir**. O
  colaborador é demitido no último dia (menos no roteiro de ausências) e o cartão ponto no formato do Secullum fica
  anexado à simulação.
- Onde acessar: [[painel:termos|Termos de ocorrências]]

## Como testar
- Ação: inicie uma simulação, aceite o WhatsApp pelo celular e avance até a quarta-feira.
- Resultado esperado: chega no seu celular a mensagem da batida esquecida, e o quadro "O que você faz" marca o
  aceite com ✅. Nada da empresa simulada vai ao Secullum.
