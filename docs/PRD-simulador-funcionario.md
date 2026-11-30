# PRD — Simulador de funcionário

Pedido do administrador (28/11/2026): testar o sistema "como se fosse funcionário", numa semana com tudo o que pode
acontecer, da primeira mensagem do WhatsApp (aceite) até a demissão, e ver no fim o cartão ponto no formato do
Secullum. Sem receber muitas mensagens e com o tempo acelerado (vários dias em um). Depois, outras pessoas também
podem participar.

## 1. Como funciona

1. O administrador (System Manager) abre **Simulação de Funcionário** no Desk, informa o nome de quem vai participar
   e o celular e clica em **Iniciar**.
2. O simulador cria, se ainda não existirem, a **EMPRESA SIMULADA (TESTE)** (`Company.simulacao`), o cargo, a regra
   da CCT, o perfil de 44h e uma lista de feriados vazia. Depois admite o colaborador como se o cadastro viesse do
   Secullum, com **CPF e data de nascimento fictícios** mostrados na tela.
3. A cada avanço, que pode ser pelo botão ou automático (padrão: a cada 60 minutos), vale **um dia** da semana
   simulada:
   - o simulador grava as batidas do roteiro como marcação original (`Secullum Checkin Raw`, origem `SIM-...`);
   - reapura o dia;
   - dispara na hora o WhatsApp do dia seguinte (`dia_seguinte.avisar_dia`).
4. O resto é o sistema de verdade. O participante:
   - aceita o WhatsApp pelo celular;
   - responde a batida esquecida (CPF + código);
   - aprova a resposta e lança o atestado no painel;
   - emite o termo de ocorrências e o assina pelo celular.
5. **Concluir:** demissão no último dia (como se viesse do Secullum) e o **cartão ponto no formato do Secullum** em
   PDF, anexado à simulação.

A semana simulada é a última semana inteira (segunda a domingo) que já terminou. Todos os dias ficam no passado, porque
o dia de hoje não abre inconsistência.

## 2. Roteiro (engine/simulador.py)

| Passo | Dia | Batidas | O que testa |
|---|---|---|---|
| 0 | — | — | Admissão; **aceite do WhatsApp** (segura o avanço automático) |
| 1 | Seg | 07:57 12:02 13:00 13:01 17:03 | Tolerância e batida repetida |
| 2 | Ter | 08:25 12:00 13:00 22:40 | Atraso compensado, hora extra acima do limite, adicional noturno |
| 3 | Qua | 07:00 12:00 13:00 | Batida esquecida → **WhatsApp do dia seguinte**, resposta e aprovação; depois, a interjornada |
| 4 | Qui | 08:00 12:00 12:30 16:30 | Intervalo de 30 minutos (intrajornada) |
| 5 | Sex | — | Falta → o RH lança o **atestado** no cartão |
| 6 | Sáb | 08:00 11:00 | Saída antecipada |
| 7 | Dom | 09:00 13:00 | Hora extra no domingo (repouso) |
| 8 | — | — | **Termo de ocorrências** (emitir e assinar), demissão e cartão ponto |

Mensagens que o participante recebe: a do dia seguinte, o código da resposta, o termo e o código da assinatura.
O aceite começa pela página `/ponto/whatsapp`, cujo link aparece na tela, como o QR do cartaz da unidade.

## 3. Isolamento (configuracao_ponto/simulacao.py)

- **Secullum:** a empresa de simulação nunca entra na fila de envio (`sincronizacao.liberado`), no envio do cartão
  (`envio_cartao.agendar`) nem nas tarefas de Ajuste parcial (`ajuste_parcial.abrir`). O colaborador simulado não
  tem `id_secullum`: a coleta e a conferência não o leem.
- **WhatsApp:** `whatsapp.enviar` trata a mensagem da empresa de simulação como **Ligado, unidade liberada, envio
  manual e na hora**, sem mexer no interruptor geral. Valem o aceite do colaborador simulado, o celular e o filtro de
  texto proibido. Mensagens das outras empresas seguem o interruptor normalmente.
- O cadastro simulado usa CPF fictício (prefixo 000, conferido para não coincidir com nenhum colaborador).
- **Encerrar** para a simulação e demite o colaborador no último dia simulado. Os registros ficam para consulta e uma
  simulação nova cria outro colaborador na mesma empresa.

## 4. Cartão ponto no formato do Secullum (engine/cartao_secullum.py, reports/cartao_secullum.py)

- **Cabeçalho:** empresa, funcionário, nº da folha, PIS, CPF, função, admissão, demissão e o horário.
- **Uma linha por dia:**
  - pares Entrada/Saída: no mínimo três, e mais se algum dia tiver mais batidas;
  - Normais, Faltas, Atraso;
  - uma coluna de extras por percentual pago (Ex50%, Ex100%...);
  - Noturno;
  - Banco: crédito, débito e saldo.
- **Dia sem batida:** mostra FALTA, ATESTAD, AFASTAD, LIC. N/R, FERIADO, DSR, FOLGA, ADMIS. ou DEMITID, como o
  Secullum. Nunca o CID.
- **Rodapé:** totais, assinaturas e o aviso de que o espelho oficial (Portaria 671) é o do Secullum.
- `reports.cartao_secullum.baixar(employee, inicio, fim)` serve para qualquer colaborador. Só RH e administrador
  usam, e o período vai até dois meses.

## 5. Fora do escopo

- Nada é enviado ao Secullum (nem em teste) e nada vai à folha: a simulação não faz Fechamento de Ponto.
- A simulação não apaga dados. Para limpar a empresa simulada, só manualmente e com backup.

## 6. Roteiros completos (pedido do administrador, 30/11/2026: "não exclua nada")

A simulação ganha o campo **Roteiro**. Cada roteiro é uma lista de passos (`engine/simulador.py`). Cada passo pode
ter quatro elementos:
- **batidas** do dia; os dias sem evento entre dois passos recebem o horário normal;
- **ações do sistema**: o que um job ou o relógio faria (D+1, prazo vencido, cobrança, monitoramento, alertas,
  feriado, vaga de cobertura);
- **tarefas** do participante: o que o colaborador, o gestor ou o RH fazem na tela, cada uma conferida no banco;
- **escolha de data**: passado para batidas, futuro para planejar escala, convite e cobertura.

Cada simulação ganha uma empresa própria ("SIMULAÇÃO SIM-xxxxx"). Assim o fechamento de uma não trava o período da
outra. O gestor da unidade simulada é o próprio administrador, e o celular dele recebe as mensagens de gestor (opção
"Receber também as mensagens do gestor", ligada por padrão).

| Roteiro | Período | Cobre |
|---|---|---|
| Semana do mensalista | semana passada | tolerância, batida repetida, atraso, HE acima do limite, noturno, batida esquecida (D+1), interjornada, intrajornada, falta com atestado, saída antecipada, domingo, termo, demissão |
| Mês do mensalista | mês passado inteiro | banco de horas (crédito, débito, fechamento), D+1 recusado pelo gestor, falta sem justificativa e perda do DSR, feriado trabalhado, declaração de comparecimento (abono parcial), falta justificada, 7º dia seguido, D+1 sem resposta (prazo → termo), licença não remunerada, licença (falecimento), atestado, aviso de atraso, termo com "não reconheço", cobrança do gestor, VA e prêmio de assiduidade, ASO e entrega de uniforme, Fechamento de Ponto até a folha e relatório de auditoria, demissão |
| Instrutor horista | semana passada | horista 4h, monitoramento (tolerância, limite do mês, aviso ao gestor, "Ciente"), intervalo não marcado (lista ao RH, lançar intervalo), pausa paga pela resposta do WhatsApp, excesso de jornada (fila manual), CREF vencendo |
| Escala e cobertura | semana passada + próximos dias | perfil de escala, jornada fragmentada, pedido de disponibilidade, rascunho e publicação com aviso, convite para turno, cobertura de falta (oferta ao interno, "primeiro ganha"), troca de escala, feriado em dia de escala, dia sem escala publicada, horas sem ninguém |
| Estagiário | semana passada | jornada do TCE, excesso do estágio, falta que desconta a bolsa |
| Professor | semana passada | grade de aulas, aula não dada, recesso escolar |
| Mudança de horário e comunicação | semana passada + futuro | alteração de horário fixo com assinatura (colaborador e gestor), cobrança manual, termo recusado com testemunhas, revogação do aceite, troca de celular e novo aceite |
| Ausências longas | mês passado | férias (concessão e gozo), licenças (gala, paternidade, maternidade), atestado com CID (RH Saúde) acima de 15 dias e alerta previdenciário |

Tudo o que não é do colaborador simulado continua igual: mensagens das empresas reais seguem o interruptor geral e
nada da simulação vai ao Secullum.

### 6.1 Como ficou (30/11/2026)

- **Roteiro:** o campo da simulação aceita `semana`, `mes`, `horista`, `escala`, `estagiario`, `professor`,
  `comunicacao` ou `ausencias`. A tela mostra o resumo e os passos com as datas.
- **Empresa e gestor:** cada simulação nova cria a sua empresa, "SIMULAÇÃO SIM-xxxxx", com lista de feriados própria
  e Holiday List Assignment. O administrador entra como gestor da unidade (linha em Gestores e responsáveis); com
  "Receber também as mensagens do gestor", o celular da simulação recebe os avisos de gestor.
- **Dias normais:** ao avançar para um passo com data, os dias anteriores sem evento recebem o horário normal do
  roteiro e são apurados. O passo do fim do mês completa o mês.
- **WhatsApp do dia seguinte:** na empresa simulada, todo tipo do D+1 é avisado. Sem regra ativa, vale o texto
  padrão, só para o colaborador (`dia_seguinte.avisar_dia`). O gestor recebe só pelas regras de verdade. Ausência
  planejada (férias, licenças, licença não remunerada) não gera aviso de falta (`Passo.aviso`).
- **Prazos:** `escalonar` e `cobrar_pendentes` aceitam `employee`. O simulador adianta o prazo só do colaborador
  simulado, sem mexer nos outros.
- **Monitoramento do horista:** a simulação usa a configuração com o monitoramento ligado e limite 2, só para o
  colaborador simulado. A lista diária dos horistas sem intervalo vai ao celular da simulação, que faz o papel do RH.
- **Cobertura:** um colega fictício, sem celular, avisa a falta para daqui a 3 dias, por causa da regra das 48h da
  escala. A oferta vai ao colaborador simulado.
- **Mudança de horário:** o roteiro `comunicacao` cria o perfil SIM-40H com número de horário fictício (9040), que faz
  o papel do perfil do Secullum. A auditoria de horários do Secullum ignora as empresas de simulação.
- **Tarefas de conferência visual:** cada uma tem o botão "Marquei como feita".
- **Conclusão:** espera o termo resolvido, que pode ser assinado, com "não reconheço" ou recusado. O roteiro de
  ausências não tem termo nem demissão: o colaborador termina o mês afastado.
