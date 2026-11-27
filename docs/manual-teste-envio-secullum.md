# Manual: testar o envio do programa para o Secullum (passo a passo)

Escrito para o RH, em 03/11/2026; revisado em 27/11/2026. Não precisa saber programação: siga os passos na ordem.

> **O que mudou em 27/11/2026:** o programa **não cria nem altera justificativas** no Secullum (as que ele tinha
> criado foram apagadas). Atestado (mesmo de 1 dia), férias e licenças vão como **afastamento**. Abono de horas
> (declaração de comparecimento) e a pausa paga viram **Tarefa Secullum de Ajuste parcial**. Os casos de
> justificativas, de horista (AT/FT), de licença do dia e da PAUSA15 saíram da matriz.

> **Os links** abaixo abrem o programa **neste computador** (`http://localhost:8000`). Se estiver em outro computador,
> troque `localhost:8000` pelo endereço que você usa para entrar no programa.

---

## 1. Entenda antes de começar (5 minutos de leitura)

### O que é este teste

O programa consegue **mandar informações para o Secullum** (folgas da escala, afastamentos — atestado, férias e
licenças —, correções de batida, troca de horário). Como não existe um "Secullum de teste", cada tipo de
envio é testado **com uma pessoa e um dia de verdade**, um caso de cada vez:

1. você escolhe o caso no programa;
2. o programa mostra **antes** o que vai mandar;
3. você manda;
4. abre o Secullum e **confere com os seus olhos**;
5. tira um print e marca **"Ficou certo"** ou **"Ficou errado"**;
6. quando o caso pede, clica em **"Desfazer no Secullum"** para voltar como estava.

Só depois que todos os casos de um tipo ficam "Ficou certo" o programa deixa ligar aquele envio para todo mundo.

### O que pode e o que não pode dar errado

- **Grava no Secullum de verdade.** Por isso use **um dia futuro** (ex.: daqui a uma semana) e, se possível, uma
  pessoa que você conhece bem.
- **Uma batida real nunca é apagada.** Se a pessoa bateu ponto no dia, o programa não cobre a batida (o caso T-F4
  testa exatamente isso).
- **Tudo tem registro.** O que foi enviado, a resposta do Secullum e quem fez ficam guardados.
- **Botão de emergência:** em [Configuração Secullum](http://localhost:8000/app/configuracao-secullum), marque
  **"Suspender todos os envios"** e salve. Nada mais sai até você desmarcar.

### As "travas" (o interruptor de cada tipo de envio)

Cada tipo de envio tem um interruptor com 3 posições:

| Posição | O que acontece |
|---|---|
| **Bloqueado** | Nada daquele tipo vai ao Secullum. |
| **Teste** | Só vai para a **pessoa e o dia que têm um Caso de Teste aberto**. Ninguém mais é afetado. |
| **Ligado** | Vai para todos (ou só para as empresas da lista "Empresas liberadas"). Só aceita depois dos testes aprovados. |

**Hoje todas estão em "Teste"**: é o certo para fazer este manual.

---

## 2. Prepare o computador (uma vez)

1. **O programa precisa estar ligado.** Abra [o painel](http://localhost:8000/ponto). Se não abrir, peça para ligar o
   sistema (`bench start`; ver `docker/README.md`).
2. **Abra o Secullum Ponto Web em outra aba** do navegador, com o seu usuário de sempre. Você vai alternar entre as
   duas abas.
3. **Escolha a pessoa do teste.** Anote o nome e o código dela no programa (ex.: `HR-EMP-00008`). Ela precisa ter
   **CPF** no cadastro.
4. **Escolha o dia do teste:** um dia **futuro**, em que a pessoa **trabalharia** pela escala (para os testes de folga
   e atestado). Para o caso T-F4, escolha um dia **passado em que ela bateu ponto**. Para o T-F5, um **domingo** futuro.

---

## 3. Confira a configuração (2 minutos)

Abra a [Configuração Secullum](http://localhost:8000/app/configuracao-secullum) e confira:

| Campo | Precisa estar |
|---|---|
| Integração ativa | ✔ marcado |
| Modo mock (usa fixtures JSON, sem chamar a API) | **desmarcado** (marcado = é só simulação, nada chega ao Secullum) |
| Suspender todos os envios | desmarcado |
| Folgas da escala, Afastamentos | **Teste** (Estrutura, Licenças do dia, AT/FT do horista e Cadastro de justificativas não existem mais) |
| Envio de correções de ponto ao Secullum | **Teste** |
| Envio de horários ao Secullum | **Teste** |
| FOLGA em todos os períodos do dia | desmarcado (o caso T-F2 diz se precisa ligar) |

Clique no botão **"Testar conexão"** (no topo). Tem que aparecer **"Conexão OK"** com o nome do banco do Secullum.
Se der erro, pare aqui: a senha ou o banco estão errados.

No topo da tela há também o menu **"Sincronização"**. Você vai usar:

- **Matriz de testes**: mostra a lista dos 13 casos e quais já foram aprovados (use para acompanhar o progresso);
- **Fila de envio**: tudo o que o programa mandou ao Secullum e como ficou;

---

## 4. A receita de TODO caso (leia com atenção: vale para todos)

1. Abra **[Novo Caso de Teste Secullum](http://localhost:8000/app/caso-de-teste-secullum/new)**.
2. Em **Caso**, escolha o código (ex.: `T-F1`). Os códigos e o que cada um testa estão na seção 5.
3. Se o caso pede pessoa, preencha **Colaborador (qualquer um)** e **Dia do teste**.
4. Clique em **Salvar** (ou Ctrl+S). O programa preenche sozinho:
   - **O que testa**;
   - **O que será enviado** (a prévia, em linguagem técnica: não precisa entender, é o registro);
   - **O que conferir no Secullum (passo a passo)**: **leia este campo**, ele diz em que tela do Secullum olhar e o
     que tem que aparecer.
5. Clique no botão **"Enviar ao Secullum"** e confirme. Aparece uma mensagem com a situação:
   - **Confirmado**: o programa mandou e, ao ler o Secullum de volta, viu que ficou igual. Ótimo.
   - **Divergente**: mandou, mas o Secullum ficou diferente do esperado. Confira na tela.
   - **Erro**: o Secullum recusou. A mensagem diz o motivo (anote).
   - **Bloqueado**: a trava daquele tipo não está em Teste (volte ao passo 3).
   - **Cancelado**: o programa não mandou de propósito (ex.: o dia tem batida, no caso T-F4 é o certo).
6. Vá para a aba do **Secullum** e faça o que o campo "O que conferir" manda (normalmente: **Movimentações → Cartão
   Ponto → a pessoa → o período com o dia**). Aperte F5 no Secullum se a tela já estava aberta.
7. **Tire um print** da tela do Secullum (tecla **Windows + Shift + S**, selecione a área; o print vai para a área de
   transferência. Cole no Paint e salve, ou use a Ferramenta de Captura).
8. Volte ao caso no programa e, em **Print da tela**, clique em **Anexar** e escolha o print. **Salve.**
9. Clique em **Resultado → "Ficou certo"** (se a tela do Secullum mostra o esperado) ou **"Ficou errado"**. Escreva
   uma observação curta (ex.: "apareceu FOLGA só no 1º período").
   - O programa **não aceita** o resultado sem o print.
   - O programa **não aceita "Ficou certo"** se ele mesmo leu o Secullum e viu Erro ou Divergente.
10. **Desfazer:** se o teste deixou algo no Secullum que não deve ficar (folga, licença, afastamento ou atestado de
    teste), clique em **"Desfazer no Secullum"** e confira de novo no Secullum que voltou ao normal.

> Errou alguma coisa antes de enviar? Apague o caso (menu ⋯ → Excluir) e comece outro. Depois de enviado, use o
> "Desfazer no Secullum".

---

## 5. Os testes, na ordem certa

| Etapa | Casos | Obrigatórios para ligar |
|---|---|---|
| B. Folgas da escala | T-F1 a T-F5 | todos (trava "Folgas da escala") |
| C. Afastamentos | T-A1, T-A2, T-A3 | todos (trava "Afastamentos") |
| D. Ajuste parcial (tarefa do RH) | sem caso: teste pelo fluxo normal | — (não tem trava) |
| E. Correção de batida pelo cartão | T-C1, T-C2 | (trava "Envio de correções") |
| F. Troca de horário fixo | T-H1, T-H2 | (trava "Envio de horários") |

A etapa A (justificativas) não existe mais: o programa só usa as justificativas que já estão no Secullum.

### Etapa B: folgas da escala (com pessoa)

| Caso | Dia a escolher | O que tem que aparecer no Cartão Ponto do Secullum | Desfazer? |
|---|---|---|---|
| **T-F1** | futuro, de trabalho | **FOLGA** no dia; sem falta | Sim |
| **T-F2** | futuro, de trabalho (outro dia) | O dia **inteiro** como folga. Se aparecer FOLGA só no 1º período e o resto como falta, marque "Ficou errado" e escreva isso; depois ligue "FOLGA em todos os períodos do dia" na configuração | Sim |
| **T-F3** | o mesmo dia do T-F1 **antes de desfazer o T-F1** | O dia volta ao normal (sem FOLGA) | — (ele mesmo é o desfazer) |
| **T-F5** | um **domingo** futuro | **FOLGA** no domingo | Sim |
| **T-F4** | um dia **passado em que a pessoa bateu ponto** | **Nada muda** no cartão. No programa a situação fica **Cancelado** (o certo: nunca cobrir batida real) | Não |

### Etapa C: afastamentos (com pessoa)

Toda licença aprovada no programa (atestado de 1 dia ou mais, férias, casamento, luto, paternidade, maternidade,
doação de sangue...) vai ao **Cadastro de afastamento** do Secullum (início, fim, justificativa e motivo), que abona o
dia inteiro sozinho. Onde conferir: Secullum → **Cadastro de afastamento** (filtre pela pessoa) e o Cartão Ponto.

| Caso | Dia | O que tem que aparecer | Desfazer? |
|---|---|---|---|
| **T-A1** | futuro (o afastamento ocupa 3 dias a partir dele) | Afastamento de **3 dias** com a justificativa de casamento (L-GALA); os 3 dias abonados no cartão | Use o **T-A2** |
| **T-A2** | o **mesmo dia** do T-A1 | O afastamento sai; os 3 dias voltam ao normal | — |
| **T-A3** | futuro, de trabalho | Afastamento de **1 dia** com **ATESTAD**; o dia inteiro abonado no cartão | Sim |

Depois de ligar a trava "Afastamentos", confira também um caso real: lance um atestado de 1 dia pelo cartão do
programa (ou aprove uma licença) e veja o afastamento aparecer no Secullum. O motivo vai como "Atestado Médico
(número da licença)": **nunca o CID**.

### Etapa D: Ajuste parcial (tarefa do RH, sem trava)

A API do Secullum não grava o **Ajuste parcial**. Quando o programa precisa abonar só algumas horas, ele abre uma
**[Tarefa Secullum](http://localhost:8000/app/tarefa-secullum?tipo=ajuste_parcial)** com o passo a passo:

- **Abono parcial** aprovado no cartão do programa (declaração de comparecimento ao médico);
- **pausa paga** do instrutor (+00:15), uma vez por dia, quando o cartão do dia vai ao Secullum.

Para testar:

1. No cartão ponto do programa, num dia **passado** em que a pessoa de teste tem **atraso ou saída antecipada**,
   clique na pendência e escolha **Abono parcial** (ex.: 60 minutos, com o motivo). Como RH, ele já sai aprovado.
2. Abra a lista de [Tarefas no Secullum](http://localhost:8000/app/tarefa-secullum?tipo=ajuste_parcial): aparece
   "Ajuste parcial de (minutos) para (nome) em (dia)", situação **Pendente**. O motivo indicado é neutro ("Abono parcial
   (número)"), nunca o texto que você escreveu.
3. Clique em **Marquei como feita** **antes** de lançar no Secullum: tem que ficar **Divergente** (o programa leu o
   Ajuste do dia e não achou).
4. No Secullum, Cartão Ponto → pessoa → dia → **Ajuste parcial**: lance os minutos do abono. Volte e clique de novo em **Marquei
   como feita**: tem que ficar **Verificada**.
5. Cancele o abono parcial no programa: abre a tarefa "Retirar Ajuste parcial...". Apague o ajuste no Secullum e
   marque como feita (fica **Verificada**).

Enquanto houver tarefa Pendente ou Divergente, o **fechamento de ponto da unidade** daquela pessoa fica travado.

### Etapa E: correção de batida pelo cartão do programa

Aqui o envio não sai do caso: sai do **Cartão ponto** do programa.

1. Crie o caso **T-C1** com a pessoa e o dia (um dia **passado** que tenha batidas) e **salve**. Não clique em
   "Enviar" (este caso não envia pelo botão).
2. Abra o [Cartão ponto](http://localhost:8000/ponto/cartao) da pessoa, vá até o dia, **inclua uma batida** numa
   coluna livre, clique em **Salvar** e informe o motivo.
3. Abra a [Fila do cartão](http://localhost:8000/app/envio-cartao-secullum): o envio do dia aparece; em alguns
   segundos fica **Enviado** (se ficar **Erro**, abra e leia a resposta).
4. No Secullum: Cartão Ponto → pessoa → dia: a batida **manual** (ícone de lápis) na coluna certa. Print, anexe no
   caso, "Ficou certo".
   - **Batida incluída no meio do dia** (ex.: a volta do intervalo esquecida): as batidas do relógio que estavam
     depois andam uma coluna para a direita **com o mesmo ícone do relógio/tablet**. Só a incluída tem o lápis.
   - Se uma batida do relógio aparecer com lápis ou como desconsiderada, marque "Ficou diferente": isso não pode
     acontecer.
5. **T-C2:** mesmo caminho, mas **desconsidere** uma batida no cartão do programa. No Secullum a batida fica
   **desconsiderada** (não apagada).
6. Para voltar como estava: no cartão do programa, desfaça a correção (inclua de volta / tire a inclusão) e salve.

### Etapa F: troca de horário fixo

Este teste demora: o horário só vai ao Secullum **na data de início**.

1. Crie o caso **T-H1** com a pessoa e, em **Dia do teste**, a **data de início** do novo horário. Salve.
2. Faça a troca pelo caminho normal: Cartão ponto da pessoa → **Alterar horário fixo** (ou
   [Alterações de Jornada](http://localhost:8000/app/alteracao-de-jornada)), colha a assinatura e libere (ver o
   manual do RH, "Alterar o horário fixo com assinatura"). O horário novo **precisa existir no Secullum**.
3. No dia de início, abra no Secullum o cadastro do funcionário: o horário novo a partir da data. "Ficou certo".
4. **T-H2:** confira no Secullum que os dias **antes** da troca continuam com os mesmos totais.

### Etapa G: estrutura da unidade (gestor) — desativada

Não se aplica: os gestores não usam o Secullum (trabalham no painel do programa). O envio da estrutura está
desligado no próprio programa (a trava não sai de Bloqueado e o caso T-E1 não envia). Pule esta etapa.

---

## 6. Depois dos testes: ligar para valer

1. Abra **Sincronização → Matriz de testes**: confira que os casos do tipo estão **Aprovado**.
2. Na [Configuração Secullum](http://localhost:8000/app/configuracao-secullum), mude a trava daquele tipo de
   **Teste** para **Ligado** e salve. Se faltar algum caso, o programa avisa quais.
3. **Recomendado:** ligue **uma empresa por vez**. Na tabela **"Empresas liberadas (Ligado)"**, adicione só uma
   empresa (ex.: ES FITNESS LTDA ME - MATRIZ). Vazia = vale para todas.
4. Nos primeiros dias, olhe a [Fila de envio](http://localhost:8000/app/envio-secullum) todo dia de manhã:
   - **Confirmado**: tudo certo;
   - **Erro** ou **Divergente**: abra, leia a resposta e use **Reenviar** depois de corrigir; o fechamento de ponto
     fica bloqueado enquanto houver Erro/Divergente no período.

---

## 7. Onde ver cada coisa (links rápidos)

| O quê | Link |
|---|---|
| Configuração (travas, botões de teste, emergência) | [Configuração Secullum](http://localhost:8000/app/configuracao-secullum) |
| Criar um caso | [Novo Caso de Teste](http://localhost:8000/app/caso-de-teste-secullum/new) |
| Todos os casos | [Casos de Teste](http://localhost:8000/app/caso-de-teste-secullum) |
| Tudo o que foi enviado (folgas e afastamentos) | [Fila de envio](http://localhost:8000/app/envio-secullum) |
| Só os envios com problema | [Fila: Erro e Divergente](http://localhost:8000/app/envio-secullum?situacao=%5B%22in%22%2C%5B%22Erro%22%2C%22Divergente%22%5D%5D) |
| Correções de batida enviadas | [Fila do cartão](http://localhost:8000/app/envio-cartao-secullum) |
| O que só se faz na tela do Secullum (horários, feriados, Ajuste parcial) | [Tarefas no Secullum](http://localhost:8000/app/tarefa-secullum) (hoje há 60 pendentes) |
| Cartão ponto do programa | [Cartão ponto](http://localhost:8000/ponto/cartao) |
| Escalas (folgas que viram envio ao publicar) | [Escalas](http://localhost:8000/ponto/escalas) |
| Registro das conversas com o Secullum (técnico) | [Secullum Sync Log](http://localhost:8000/app/secullum-sync-log) |

---

## 8. Problemas comuns

| O que aparece | O que fazer |
|---|---|
| "Escolha o colaborador e o dia do teste." | O caso pede pessoa e dia: preencha e salve. |
| Situação **Bloqueado** | A trava do tipo está em Bloqueado ou o caso não está aberto para aquela pessoa e dia. Confira o passo 3 e se o caso é da mesma pessoa e do mesmo dia. |
| "Nada foi enviado (já estava igual no Secullum ou faltam dados do caso)." | O Secullum já estava assim. Confira na tela e marque o resultado. |
| **Erro** dizendo que a justificativa não existe | A licença usa uma justificativa que não existe no Secullum: avise o suporte (o programa nunca cria justificativa). |
| "Anexe o print da tela do Secullum antes de marcar o resultado." | Anexe o print em "Print da tela" e **salve** antes de clicar em Resultado. |
| "O programa leu o Secullum e o envio ficou Erro/Divergente" | O Secullum não ficou como o esperado: confira de novo ou marque "Ficou errado" com a observação. |
| Mudou no Secullum, mas o programa não mostra | O programa relê o Secullum de hora em hora (e o período inteiro de madrugada). Espere ou use "Coletar batidas agora" na configuração. |
| Quero parar tudo agora | Configuração Secullum → marque **Suspender todos os envios** → Salvar. |

Dúvida em um caso? Anote o código do caso (ex.: CTSEC-00003) e a mensagem que apareceu: com isso dá para ver
exatamente o que foi enviado e o que o Secullum respondeu.
