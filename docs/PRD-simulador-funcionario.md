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
