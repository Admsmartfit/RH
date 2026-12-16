# PRD — Folga Casada 5x2 e Cobertura Rápida de Instrutores

**Situação:** especificado e aprovado pelo negócio em 16/12/2026; pronto para implantação em etapas.

- **Programa:** app `hrms_secullum_brasil`, Frappe/ERPNext/HRMS v16, painel `/ponto` (`frontend/`).
- **Regras do projeto:** `AGENTS.md`. A regra de negócio fica em Python puro no `engine/` (com `pytest`, cobertura ≥ 90%), o servidor em `apuracao/cockpit_escala.py` é adaptador fino, e o `frontend/` apenas exibe e chama os endpoints.
- **Relação com outros documentos:** estende a tela Escalas (`docs/PRD-cockpit-escalas.md`) usando o regime legal vigente (`engine/regime_jornada.py`, `docs/PRD-planejador-5x2.md`) e a cobertura do dia (`engine/escala_cobertura.py`). Não recria o planejador pesado com otimizador retirado em 18/11/2026 (`docs/PRD-quadro-tarefas.md`, seção 6).

---

## 1. Problema e Objetivo

Com a transição para o regime **5x2** (2 folgas por semana e redução do teto semanal em `engine/regime_jornada.py`), quando um instrutor titular trabalha no **sábado ou domingo**, ele precisa receber uma **folga compensatória em dia útil (segunda a sexta)** da mesma semana.

Hoje, na tela **Escalas** (`/ponto/escalas`), o gestor precisa fazer três ações manuais separadas e propensas a erro:
1. Lembrar de lançar a folga do titular em um dia útil e destravar o dia útil com justificativa;
2. Abrir outra visão para descobrir quais horários ficaram com **0 instrutores** naquele dia;
3. Editar manualmente o turno de dois colegas (por exemplo, um antecipando 1h para cobrir a abertura e outro esticando de 4h para 5h ou 6h), lembrando de calcular e inserir a pausa de **15 minutos** exigida pela CLT acima de 4h.

### Exemplo real de referência (Unidade Vila Velha)
- **Alvaro** trabalha no **sábado ou domingo** e ganha folga na **terça-feira** (dia em que normalmente trabalhava).
- **Heytor** assume a faixa principal do Alvaro na terça por **5h ou 6h** (com 15 min de pausa automática).
- **Pablo** antecipa a chegada dele em **1h** na terça para cobrir o horário vazio da ponta, trabalhando **5h** no dia (com 15 min de pausa automática).

**Objetivo:** transformar todo esse fluxo em **3 cliques guiados** dentro da própria tela Escalas, sempre em **rascunho** até o **Publicar**.

---

## 2. Decisões Confirmadas (16/12/2026)

| # | Ponto | Decisão |
|---|---|---|
| **DC-1** | **Quando sugerir a Folga Casada** | Sempre que o gestor escalar um colaborador em **sábado ou domingo** e, com essa mudança, a semana ficar com **menos folgas do que o regime legal vigente exige** (ex.: `< 2` folgas na 5x2, via `regime_jornada.folgas_insuficientes`). Se o colaborador já tiver as folgas mínimas na semana (ex.: horista de poucos dias), não pergunta e salva normalmente. |
| **DC-2** | **Cálculo do "buraco" no painel** | Mostrar as faixas com **0 instrutores** dentro do horário de funcionamento da empresa (`sem_ninguem` de `engine/escala_cobertura.py`), junto do horário original do turno que saiu como referência visual. |
| **DC-3** | **Pausa automática de 15 minutos** | Todo turno sugerido ou ajustado que passe de **4h até 6h** inclui **automaticamente 15 minutos de intervalo** no meio do turno (CLT art. 71). Acima de 6h, aplica o intervalo mínimo da CCT (padrão 60 min ou reduzido). O botão *"Outro horário…"* (`DialogoTurno.vue`) continua disponível para ajuste fino. |
| **DC-4** | **Justificativa em dia útil travado** | Usar a justificativa automática `"Cobertura de folga 5x2"` ao gravar a folga do titular e os ajustes de cobertura dos colegas naquela semana, sem pedir texto ao gestor a cada passo. *(Mudança a menos de 48h continua seguindo a regra de antecedência do cockpit.)* |

---

## 3. O que já existe e será reaproveitado

| Componente | Onde já está | Como será usado |
|---|---|---|
| Folgas exigidas e teto semanal por data | `hrms_secullum_brasil/engine/regime_jornada.py` (`folgas_insuficientes`, `teto_semanal`) | Detectar quando a escala de sáb/dom pede folga compensatória na semana e validar o teto semanal dos colegas |
| Validação CLT e parâmetros | `hrms_secullum_brasil/engine/escala_validacao.py` (`validar`, `INTERVALO`, `INTERJORNADA`, `EXCESSO`, `SETIMO_DIA`, `DOMINGOS`, `INDISPONIBILIDADE`) | Garantir que só apareçam dias de folga e opções de cobertura **sem quebra bloqueante ou de sequência** |
| Cobertura e horário da unidade | `hrms_secullum_brasil/engine/escala_cobertura.py` (`cobertura_do_dia`, `funcionamento`) | Calcular em tempo real as faixas `sem_ninguem` (0 instrutores) do dia da folga |
| Inserção de pausa no meio | `hrms_secullum_brasil/engine/intervalo_horista.py` (`intervalo_no_meio`) | Base para dividir o período contínuo com 15 min de pausa ao esticar de 4h para 5h/6h |
| Rascunho, publicação e aviso | `hrms_secullum_brasil/apuracao/cockpit_escala.py` (`salvar_rascunho`, `publicar`, `_aplicar`) | Gravar tudo como `Rascunho de Escala`, enviar ao Secullum na publicação (quando ligado) e avisar no WhatsApp |
| Editor manual de horário | `frontend/src/components/DialogoTurno.vue` | Aberto pelo atalho *"Outro horário…"* no cartão do colega |
| Balão reutilizável | `frontend/src/components/Balao.vue` | Base para o seletor rápido da folga e para o painel lateral de cobertura |

---

## 4. Fluxo do Usuário (UX Simples)

### Passo 1 — Gatilho ao escalar sábado ou domingo
1. Na tela **Escalas** (`Escalas.vue`), o gestor arrasta um turno para o **sábado** ou **domingo** de um colaborador (ou edita o dia no `DialogoTurno.vue`).
2. Antes de salvar o rascunho, o servidor verifica:
   - O dia alterado é sábado (`weekday == 5`) ou domingo (`weekday == 6`) com situação `Trabalho`;
   - Naquela semana (segunda a domingo), com os rascunhos atuais aplicados, `folgas_insuficientes > 0` para o regime vigente da data.
3. Se ambas as condições forem verdadeiras, o frontend abre o **Seletor Rápido de Folga Casada** em vez de cair direto em aviso de quebra ou apenas mover o repouso sem perguntar.

### Passo 2 — Seletor rápido: *"Qual dia útil desta semana ele folga?"*
Balão leve ancorado na célula do fim de semana:
- Lista os **5 dias úteis (Seg a Sex)** da mesma semana:
  - Mostra o horário previsto do titular naquele dia (ex.: `Ter 15/12 — turno atual: 05:00–09:00`).
  - Destaca os dias em que a folga **não cria nenhuma quebra** (nem na semana do titular, ex.: interjornada da sexta para o sábado).
  - Dias em período fechado ficam desabilitados com motivo curto (`Período fechado`).
  - Dias que criariam quebra (ex.: sexta deixando menos de 11h para o sábado, ou dia com batida real já passada) ficam sinalizados com aviso curto.
- Botão secundário discreto: **`Só escalar no fim de semana (sem dar folga)`** (segue o fluxo padrão do cockpit com `validar`).

**Ao clicar no dia útil escolhido (ex.: `Ter 15/12`):**
1. Uma única chamada grava **dois rascunhos** para o titular com justificativa `"Cobertura de folga 5x2"`:
   - o turno de `Trabalho` no sábado/domingo;
   - a folga na terça-feira (`Repouso semanal` se o titular perdeu o repouso do domingo, ou `Folga compensada` caso contrário).
2. A grade atualiza e o **Painel Lateral de Cobertura** abre automaticamente focado na `Ter 15/12`.

### Passo 3 — Painel lateral: *"Cobertura da folga — Ter 15/12"*
Painel fixo na lateral direita (ou modal em telas pequenas), exibindo apenas o necessário para decidir rápido:

1. **Cabeçalho:**
   - Titular que folgou e turno que saiu (ex.: `Alvaro folga em Ter 15/12 · turno anterior: 05:00–09:00`).
2. **Faixas com 0 instrutores (DC-2):**
   - Calculado com a escala + rascunhos + plantões do dia:
   - Se houver faixas sem ninguém: destaca em vermelho cada faixa (`05:00–09:00 · 4h sem ninguém`).
   - Quando não houver mais nenhuma faixa com 0 instrutores: exibe badge verde **`Coberto — nenhuma hora sem instrutor`**.
3. **Cartões de colegas disponíveis no dia (ordenados por relevância):**
   Cada cartão mostra: **Nome**, **turno atual na terça** (ou `"De folga na terça"`), **carga na semana / teto semanal** (ex.: `16h / 42h`) e **botões de 1 clique**:
   - **Se o colega já trabalha na terça:**
     - **`Antecipar 1h`** (e/ou **`Antecipar 2h`** se houver buraco antes da entrada dele): desloca a entrada para mais cedo, preservando ou somando duração, com **15 min de pausa automática** se passar de 4h (DC-3).
     - **`Esticar +1h (5h)`** / **`Esticar +2h (6h)`**: aumenta o turno estendendo a saída (ou antecipando a entrada na direção do buraco) com **15 min de pausa automática** (DC-3).
     - **`Cobrir faixa vazia (HH:MM–HH:MM)`**: quando há um buraco específico próximo ou contíguo ao turno do colega que cabe dentro de até 6h (ou do limite diário sem quebra).
   - **Se o colega está livre/neutro na terça:**
     - **`Assumir turno (HH:MM–HH:MM)`**: assume o turno deixado pelo titular (ou a faixa vazia com pausa automática).
   - **Em todo cartão:** botão **`Outro horário…`** (abre o `DialogoTurno.vue` com a terça-feira do colega pré-preenchida e validação automática ao confirmar).
   - **Colegas bloqueados:** recolhidos em `"Ver quem não pode (N)"` com o motivo real do servidor (ex.: *interjornada < 11h com segunda-feira*, *indisponível*, *estouro do teto semanal*, *ficaria com menos de 2 folgas na semana*).
4. **Atualização instantânea a cada clique:**
   - Clicar em um botão rápido (ex.: **`Antecipar 1h`** no Pablo ou **`Fazer 6h`** no Heytor) grava o rascunho daquele colega com justificativa `"Cobertura de folga 5x2"` e recalcula imediatamente as faixas `sem_ninguem` e os cartões restantes no painel.
   - Se o gestor quiser desfazer um ajuste feito ali, há um botão **`Desfazer`** ao lado da pessoa alterada nesta sessão (volta ao rascunho/publicado anterior).
5. **Rodapé:**
   - Botão **`Concluir cobertura`** (fecha o painel; tudo permanece em `Rascunho de Escala` até clicar em **Publicar**).

---

## 5. Requisitos Funcionais e Regras Puras (`FC-01` a `FC-06`)

| Código | Requisito | Regra |
|---|---|---|
| **FC-01** | **Detecção de Folga Casada** | `engine/folga_casada.py`: dada a semana do colaborador, o dia de fim de semana sendo escalado e o regime vigente (`regime_jornada.folgas_exigidas`), retorna `precisa_folga=True` quando `folgas_insuficientes > 0`. Dias passados (`data < hoje`) ou em período fechado não entram como candidatos de folga. |
| **FC-02** | **Candidatos de folga na semana** | Lista `seg..sex` da semana do fim de semana escalado, indicando para cada dia: situação atual, períodos atuais, se tem `Trabalho` (que deixará uma faixa para cobrir), se é permitido (sem `periodo_fechado`, sem ser dia passado, sem quebrar `interjornada` nem `setimo_dia` na semana). |
| **FC-03** | **Cálculo de turno com pausa automática** | Função pura `montar_turno_com_pausa(inicio, fim_ou_duracao, pausa_padrao=15, pausa_longa=60)`: se duração trabalhada efetiva `<= 240` min (4h), sem pausa obrigatória (1 período); se `240 < duracao <= 360` min (até 6h), insere **15 min no meio** devolvendo 2 períodos (`(inicio, meio), (meio + 15, inicio + duracao + 15)`), garantindo que o total trabalhado seja exatamente 5h ou 6h (DC-3); se `> 360` min, insere o intervalo mínimo da CCT. |
| **FC-04** | **Geração de sugestões de cobertura no dia** | Função pura `sugerir_coberturas(dia, turno_que_saiu, faixas_vazias, colegas, regime, agora)`: para cada colega da mesma empresa/grupo de escala e cargo, gera opções candidatas (`antecipar_1h`, `esticar_5h`, `esticar_6h`, `cobrir_faixa`, `assumir_turno`), aplica `escala_validacao.validar` (incluindo `realizados` e semana completa) + checagem de `teto_semanal` e `folgas_insuficientes` do regime vigente. Só oferece opções sem quebra bloqueante e sem reduzir as folgas exigidas da semana. |
| **FC-05** | **Priorização inteligente das opções** | Ordena os colegas sugeridos por: (1) opção que fecha ou toca uma faixa com **0 instrutores**, (2) quem já trabalha no dia (ajuste elástico como Pablo/Heytor) antes de quem está de folga, (3) menor carga semanal acumulada. |
| **FC-06** | **Rascunho atômico e justificativa padrão** | Backend grava titular (fds + folga) e coberturas como `Rascunho de Escala` com `justificativa = "Cobertura de folga 5x2"` (DC-4). Reaproveita o fluxo normal de `Publicar` (que envia `FOLGA` ao Secullum pela fila `Envio Secullum` e avisa os colaboradores no WhatsApp). |

---

## 6. Arquitetura Técnica (Arquivos e Contratos)

### 6.1 Camada Pura — `hrms_secullum_brasil/engine/folga_casada.py`
Sem nenhum import de `frappe`, `erpnext` ou `hrms`:
- Dataclasses: `DiaFolgaCandidato`, `OpcaoCobertura`, `ColegaDiaCobertura`, `BloqueadoCobertura`, `PainelCobertura`.
- Funções puras:
  - `precisa_folga_casada(dias_semana, alteracao_fds, regime) -> bool`
  - `dias_folga_candidatos(dias_semana, alteracao_fds, parametros, regime, hoje, fechados) -> list[DiaFolgaCandidato]`
  - `turno_com_pausa_automatica(inicio, duracao_trabalho, pausa_curta=15, pausa_longa=60) -> tuple[Periodo, ...]`
  - `antecipar_turno(periodos_atuais, minutos_antes, duracao_alvo=None, pausa_curta=15, pausa_longa=60) -> tuple[Periodo, ...]`
  - `esticar_turno(periodos_atuais, duracao_alvo, direcao="fim", pausa_curta=15, pausa_longa=60) -> tuple[Periodo, ...]`
  - `sugerir_coberturas(data, turno_removido, faixas_vazias, colegas, regime, agora=None) -> tuple[list[ColegaDiaCobertura], list[BloqueadoCobertura]]`

### 6.2 Camada Frappe — `hrms_secullum_brasil/apuracao/cockpit_escala.py`
Novos endpoints whitelist (respeitando `PAPEIS_ESCRITA` e `employees_visiveis`):
1. `verificar_folga_casada(employee, data, situacao, periodos)`
   - Avalia se o movimento de sábado/domingo precisa de folga casada e devolve `{ "precisa": bool, "situacao_folga": "Folga compensada" | "Repouso semanal", "dias": [...] }`.
2. `aplicar_folga_casada(employee, data_fds, periodos_fds, data_folga, turno_padrao=None)`
   - Valida e grava em rascunho o par `(data_fds = Trabalho, data_folga = Folga)` com justificativa `"Cobertura de folga 5x2"` (respeitando a trava de `< 48h` caso aplicável).
   - Devolve o resultado da gravação + o estado inicial do painel de cobertura de `data_folga`.
3. `painel_cobertura_dia(company, data, designation=None, turno_removido=None)`
   - Reúne a escala + rascunhos + plantões do dia, calcula `sem_ninguem` via `escala_cobertura.cobertura_do_dia` e chama `engine.folga_casada.sugerir_coberturas`.
4. `aplicar_ajuste_cobertura(employee, data, periodos)`
   - Valida no servidor e grava o rascunho do colega para `data` com justificativa `"Cobertura de folga 5x2"`, devolvendo o `painel_cobertura_dia` atualizado para atualização instantânea da UI.

*(Nota: o botão "Desfazer" do painel usa o endpoint já existente `descartar_rascunho(employee, [data])` e recarrega `painel_cobertura_dia`.)*

### 6.3 Frontend — `frontend/src/`
- `frontend/src/components/BalaoFolgaCasada.vue`:
  - Balão leve (usando `Balao.vue`) com a pergunta *"Qual dia útil desta semana ele folga?"*, botões de 1 clique por dia útil e opção de seguir sem dar folga.
- `frontend/src/components/PainelCoberturaDia.vue`:
  - Drawer/painel lateral direito com as faixas de **0 instrutores**, cartões dos colegas com botões rápidos (`Antecipar 1h`, `Fazer 5h`, `Fazer 6h`, `Assumir turno`, `Outro horário…`, `Desfazer`) e lista recolhível de quem não pode.
- `frontend/src/pages/Escalas.vue`:
  - Intercepta movimentos em sábado/domingo (arraste, `DialogoTurno.vue`, teclado) consultando `verificar_folga_casada` antes de abrir o fluxo normal;
  - Permite também abrir o `PainelCoberturaDia.vue` diretamente ao clicar em uma faixa `sem ninguém` no balão de cobertura do rodapé da grade (para o gestor poder usar a cobertura elástica mesmo fora de uma folga casada recém-criada!).

---

## 7. Casos de Teste Obrigatórios

### 7.1 Testes unitários puros (`pytest` em `engine/tests/test_folga_casada.py`)
1. **Cenário completo de Vila Velha (caso dourado):**
   - Alvaro (`05:00–09:00` seg–sex) escalado no sábado → `precisa_folga_casada == True` no regime 5x2 (2 folgas).
   - Escolhe terça-feira → terça fica com faixa vazia `05:00–09:00`.
   - Pablo (`07:00–11:00` — 4h) recebe `antecipar_turno(..., 60, duracao_alvo=300)` → gera `06:00–08:30` e `08:45–11:15` (5h efetivas + 15 min de pausa).
   - Heytor (`08:00–12:00` — 4h) recebe `esticar_turno(..., 360)` → gera 6h efetivas + 15 min de pausa.
   - `cobertura_do_dia` após os dois ajustes → `sem_ninguem == ()`.
2. **Regime 6x1 (CLT 1 folga) vs 5x2 (2 folgas):**
   - No regime de 1 folga, se o colaborador já folga domingo, trabalhar sábado não dispara Folga Casada; no regime 5x2 (2 folgas), dispara.
3. **Bloqueios CLT nos candidatos:**
   - Colega que saiu às `22:00` na segunda não recebe opção de antecipar para `06:00` na terça (`INTERJORNADA < 11h`).
   - Colega no teto semanal (42h/40h) não recebe sugestão de esticar horas.
   - Colega que ficaria sem 2 folgas na semana não recebe sugestão de assumir turno no dia de folga.
4. **Limites da pausa automática:**
   - Turno de 4h (`240` min) → 1 período (sem pausa).
   - Turno de 4h15 (`255` min), 5h (`300` min), 6h (`360` min) → 2 períodos com 15 min de pausa exata no meio.
   - Turno de 7h (`420` min) → 2 períodos com 60 min de pausa.

### 7.2 Testes de integração Frappe (`FrappeTestCase` em `apuracao/test_cockpit_escala.py` ou `test_folga_casada.py`)
1. `verificar_folga_casada` respeita o `Regime de Jornada Legal` ativo na data da semana.
2. `aplicar_folga_casada` cria os dois `Rascunho de Escala` (sáb/dom Trabalho + dia útil Folga) com justificativa `"Cobertura de folga 5x2"`, mesmo em dia útil travado (`_travado`), e bloqueia dia em `periodo_fechado`.
3. `aplicar_ajuste_cobertura` grava rascunho válido para Pablo e Heytor, atualiza `sem_ninguem` para zero e impede ajuste fora da equipe visível (`employees_visiveis`).
4. Fluxo completo até `publicar`: publica rascunhos de Alvaro, Pablo e Heytor, grava na `Escala Mensal` e agenda notificação/Secullum normalmente.

---

## 8. Plano de Implantação em Etapas

| Etapa | Escopo | Critério de Pronto |
|---|---|---|
| **Etapa 1 — Engine puro (`engine/folga_casada.py`)** | Regras puras de detecção 5x2, candidatos de folga, pausa automática 15 min e geração/ordenação de opções de cobertura. | `pytest` 100% verde no cenário Vila Velha e casos de borda; cobertura do engine ≥ 90%; `test_isolamento.py` verde. |
| **Etapa 2 — Endpoints no Cockpit (`apuracao/cockpit_escala.py`)** | Endpoints `verificar_folga_casada`, `aplicar_folga_casada`, `painel_cobertura_dia` e `aplicar_ajuste_cobertura`, com controle de permissões e período fechado. | `bench --site testes.localhost run-tests` verde (inclusive fluxo até `publicar`). |
| **Etapa 3 — Interface na tela Escalas (`frontend/`)** | `BalaoFolgaCasada.vue`, `PainelCoberturaDia.vue` e integração em `Escalas.vue` (disparo no sáb/dom + abertura pelo buraco de cobertura no rodapé). | `yarn lint` e `yarn build` verdes; conferência visual desktop e celular. |
| **Etapa 4 — Guias, revisão e entrega** | Atualizar guias do Nahel (`hrms_secullum_brasil/nahel/guias/escala-publicar.md` e `horas-sem-ninguem.md`), rodar `test_nahel.py`, `ruff`, `pytest --cov`, `run-tests` e registrar em `docs/PROGRESS.md`. | Todos os testes (engine, Nahel, Frappe, frontend lint/build) verdes sem pendências. |
