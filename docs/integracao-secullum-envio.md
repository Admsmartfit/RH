# Integração Programa → Secullum: O que é enviado, quando e por quê

Este guia explica, em linguagem simples e direta, **o que o sistema envia para o Secullum**, **o que vira tarefa manual para o RH**, **o que foi desativado** e **quais travas protegem o cartão ponto oficial**.

> **Resumo em uma frase:** o **programa** é onde a equipe opera o dia a dia (escala, tratamentos, atestados, férias, aprovações e folha), e o **Secullum** continua sendo o espelho oficial (batidas do relógio, cartão e conferência legal). Nada sai do programa sem trava, validação e conferência de volta.

---

## 1. Visão Geral: Como os dois sistemas se dividem

| Responsabilidade | Sistema de Origem | Direção da Integração |
|---|---|---|
| Batidas do relógio / app e cartão oficial | **Secullum** | Secullum → Programa (coleta contínua) |
| Empresas, cargos, horários e justificativas | **Secullum** *(modo padrão)* | Secullum → Programa (importação) |
| Escala mensal e folgas | **Programa** | Programa → Secullum (via fila com trava) |
| Correções de ponto aprovadas | **Programa** | Programa → Secullum (via fila com trava) |
| Atestados, férias e licenças | **Programa** | Programa → Secullum (como Afastamento) |
| Troca de horário fixo assinada | **Programa** | Programa → Secullum (na data de início) |
| Ajuste parcial (abono de horas / pausa 15 min) | **Programa → RH** | Sem rota na API → vira **Tarefa Secullum** |
| Cadastro de horários, feriados e regras da CCT | **Secullum** | Sem rota na API → auditoria abre **Tarefa Secullum** |

---

## 2. Tudo o que o sistema envia para o Secullum (via API)

Toda escrita no Secullum passa por filas controladas (`Envio Cartao Secullum` e `Envio Secullum`) e respeita as travas em **Configuracao Secullum**.

### Resumo rápido dos envios

| # | O que é enviado | Rota na API Secullum | Quando dispara | Por que envia | Trava em Configuração Secullum |
|---|---|---|---|---|---|
| **1** | **Correções do cartão** (incluir, tirar, reorganizar batidas, abono do dia, falta justificada) | `POST CartaoPonto/Manual`<br>`POST CartaoPonto/Troca`<br>`DELETE CartaoPonto`<br>`POST CartaoPonto/Justificativa` | Ao aprovar tratamento no cartão, termo assinado, resposta D+1 aprovada ou intervalo de horista | Manter o cartão oficial do Secullum igual às correções aprovadas no programa, preservando a origem do relógio | `envio_correcoes` (`Bloqueado` / `Teste` / `Perguntar ao salvar` / `Sempre enviar`) |
| **2** | **Folgas da escala** (`FOLGA`) | `POST CartaoPonto/Justificativa`<br>`DELETE CartaoPonto` *(se desfazer)* | Ao publicar a escala, aprovar troca ou fazer ajuste urgente (`Escala Mensal`), para hoje ou futuro | Evitar que o Secullum acuse falta no dia de folga da escala de revezamento/5x2 | `envio_folgas` (`Bloqueado` / `Teste` / `Ligado`) |
| **3** | **Afastamentos, férias, atestados e licenças** | `POST FuncionariosAfastamentos`<br>`DELETE FuncionariosAfastamentos/Cpf` *(se cancelar)* | Ao aprovar `Leave Application` ou submeter `Atestado Medico` (que gera licença vinculada) | Abonar automaticamente o período inteiro no Secullum usando as justificativas que já existem lá | `envio_afastamentos` (`Bloqueado` / `Teste` / `Ligado`) |
| **4** | **Troca de horário fixo assinada** | `POST Funcionarios` *(atualiza apenas `HorarioNumero`)* | Job diário na **data de início** da `Alteracao de Jornada` após todas as assinaturas | Aplicar o novo horário no Secullum exatamente a partir da data combinada, sem alterar dias passados | `envio_horarios` (`Bloqueado` / `Teste` / `Sempre enviar`) |
| **5** | **Cadastro de colaboradores** *(apenas modo `Origem = Programa`)* | `POST Departamentos`<br>`POST Funcoes`<br>`POST Funcionarios` | Ao salvar colaborador com mudança relevante (desligado no modo padrão `Origem = Secullum`) | Sincronizar admissão, demissão, PIS, departamento, função e horário quando a origem é o programa | `origem_cadastros == "Programa"` + `ativo` |
| **6** | **Consulta de totais** *(somente leitura)* | `POST Calcular/SomenteTotais` | Sob demanda no relatório `Divergencia Totais Secullum` | Pedir os totais calculados pelo Secullum para comparar com a apuração do programa (não altera nada) | `ativo` |

---

### Detalhamento de cada envio

#### 2.1 Correções do Cartão Ponto
- **Como funciona:** o sistema compara as batidas válidas do dia no programa com as colunas `Entrada1..Saida5` do Secullum e envia apenas as operações necessárias.
- **Preservação do relógio:** se uma batida do relógio só mudou de posição (por exemplo, entrou uma batida manual antes dela), o sistema usa **`CartaoPonto/Troca`** em vez de apagar e recriar. Isso garante que a batida não perca a origem oficial do REP/relógio.
- **Quando um gestor cria a correção:** nada vai ao Secullum enquanto o **RH Ponto** não aprovar (`submit`) o `Tratamento de Ponto`.
- **Proteção contra apagamento indevido:** o sistema nunca apaga no Secullum uma batida que não tenha sido explicitamente desconsiderada no programa por um tratamento aprovado (e batidas feitas em aparelho exigem **confirmação dupla**).
- **Filtro de texto:** motivos que mencionem *"pausa paga/remunerada/por liberalidade"* são substituídos automaticamente pelo texto neutro `"Intervalo incluído no cartão ponto"` antes do envio.

#### 2.2 Folgas da Escala (`FOLGA`)
- **Como funciona:** quando um dia passa a ser `Repouso semanal` ou `Folga compensada` na `Escala Mensal`, o sistema envia a justificativa **`FOLGA`** para aquele dia (por padrão no 1º período do cartão, ou em todos se `folga_em_todos_os_grupos` estiver ativo). Se a folga voltar a ser dia de trabalho, envia `DELETE CartaoPonto` para retirar a justificativa.
- **Travas de segurança:**
  - Só envia para **hoje ou datas futuras** e fora de **período fechado**.
  - **Nunca cobre batida original:** antes de enviar, relê o dia no Secullum; se o colaborador bateu ponto naquele dia, o envio é **cancelado** automaticamente.
  - Depois de enviar, relê o cartão (`GET Batidas`) para marcar o envio como `Confirmado` ou `Divergente`.

#### 2.3 Afastamentos, Férias, Atestados e Licenças Legais
- **Decisão do RH (27/11/2026):** o programa **nunca cria nem altera justificativas** no Secullum. Toda ausência legal de **1 dia ou mais** vai para o **Cadastro de Afastamentos** (`FuncionariosAfastamentos`), usando os códigos que já existem no Secullum:
  - **Atestado Médico** → `ATESTAD`
  - **Férias** → `FERIAS`
  - **Casamento** → `L-GALA`
  - **Falecimento** → `FALECIM`
  - **Licença-paternidade** → `L-PATER`
  - **Licença-maternidade** → `L-MATER`
  - **Recesso de Estágio** → `RECES`
  - **Licenças legais CLT art. 473** (doação de sangue, alistamento eleitoral, comparecimento em juízo, vestibular, consulta da gestante, filho até 6 anos ao médico, exames preventivos) → `LICENÇA`
- **O que NÃO vai:** licença não remunerada (`is_lwp`) não tem código nessa lista e fica tratada apenas no programa.
- **Proteção LGPD:** o campo `motivo` enviado ao Secullum leva somente o tipo e o código do registro (ex.: `Atestado Médico (HR-LAP-0001)`). **CID, diagnóstico e anexo médico nunca saem do programa.**

#### 2.4 Troca de Horário Fixo (Alteração de Jornada)
- **Como funciona:** em mudanças de horário fixo (`Alteracao de Jornada`), o colaborador assina eletronicamente (ou em papel) e o horário correspondente precisa existir no Secullum.
- **Por que só envia na data de início:** a API do Secullum grava o cadastro do funcionário inteiro no `POST Funcionarios`. Por isso, apenas no dia em que o novo horário entra em vigor (`data_inicio <= hoje`), o job diário lê o cadastro atual no Secullum (`GET Funcionarios/Cpf`), troca **somente** `HorarioNumero` e reenvia.

#### 2.5 Cadastro de Colaboradores (apenas se `Origem = Programa`)
- No modo padrão atual (`Origem = Secullum`), os cadastros nascem no Secullum e são importados para o programa — logo, **esse envio fica desligado**.
- Caso a operação mude para `Origem = Programa`, alterações nos campos essenciais (`Nome`, `NumeroFolha`, `Cpf`, `NumeroPis`, `Admissao`, `Demissao`, `EmpresaCnpjCpf`, `HorarioNumero`, `DepartamentoDescricao`, `FuncaoDescricao`) disparam o envio, garantindo antes o departamento (`POST Departamentos`) e a função (`POST Funcoes`). Dados como endereço, RG, telefone e foto nunca são enviados.

---

## 3. O que NÃO vai pela API e vira Tarefa Guiada (`Tarefa Secullum`)

Algumas rotinas do Secullum não possuem rota de escrita na API oficial. Para não deixar nada sem controle, o programa cria uma **`Tarefa Secullum`** com o passo a passo exato para o RH executar na tela do Secullum, **bloqueia o Fechamento de Ponto** enquanto estiver pendente e **confere pelo `GET`** quando o RH marca como feita:

1. **Ajuste Parcial (abono de horas e pausa paga de 15 min):**
   - **Casos:** declaração de comparecimento (`Abono parcial`) e os `+00:15` da pausa paga de instrutor (aberta após o envio do cartão).
   - **Conferência:** ao clicar em *"Marcar como feita"*, o programa relê a coluna `Ajuste` do cartão via `GET Batidas`.
2. **Horários, Tolerâncias, Feriados, Opções de Cálculo e Banco de Horas:**
   - **Casos:** a API só permite ler (`GET Horarios`), não criar ou editar regras de horário. A auditoria noturna compara os horários em uso com a CCT/lei (tolerância art. 58, 5 min por marcação, interjornada de 11h, faixas de hora extra, carga semanal) e abre tarefa para o RH ajustar no Secullum.
   - **Conferência:** ao marcar como feita, o programa relê `GET Horarios` e confirma os campos esperados (itens não visíveis pela API exigem print da tela).

---

## 4. O que foi desativado no sistema (Decisões do RH)

Por simplificação operacional (04/11/2026 e 27/11/2026), os seguintes envios existem na arquitetura da fila, mas estão **travados e desativados no código** (`DESATIVADOS`):

| Tipo desativado | Motivo da decisão | Como ficou hoje |
|---|---|---|
| **Cadastro de justificativas** (`POST Justificativas`) | O RH decidiu não criar nem alterar justificativas no Secullum pelo programa | O programa usa apenas as justificativas originais já cadastradas no Secullum |
| **Licenças como justificativa diária** | Substituído pelo envio como Afastamento | Atestados (1+ dias), férias e licenças vão por `FuncionariosAfastamentos` |
| **Falta e atestado do horista (`AT/FT`)** | As justificativas fracionadas (`AT0030`..`FT0800`) foram removidas | Atestado vai como afastamento (`ATESTAD`) e abono de horas vira tarefa de Ajuste parcial |
| **Estrutura / Gestor da unidade** (`POST Estruturas`) | Os gestores operam exclusivamente no painel `/ponto`, não no Secullum | A hierarquia de aprovação e visualização fica toda no programa |

---

## 5. Travas de Segurança e Regras de Proteção

1. **Progressão obrigatória por tipo (`Bloqueado` → `Teste` → `Ligado`):**
   - Em **`Bloqueado`**, nada sai.
   - Em **`Teste`**, o envio só ocorre para o colaborador e dia que possuírem um **`Caso de Teste Secullum`** aberto.
   - Para mudar para **`Ligado`**, o sistema **bloqueia a gravação** se os casos de teste obrigatórios daquele tipo ainda não estiverem aprovados com evidência (print) e conferência pelo `GET`.
2. **Filtro por empresa e freio de emergência:**
   - Em `Ligado`, é possível liberar **uma empresa por vez** (`empresas_liberadas`).
   - A chave **`Suspender todos os envios`** (`envio_suspenso`) interrompe imediatamente qualquer envio para o Secullum sem apagar a fila.
   - Empresas marcadas como **Simulação** (`Company.simulacao`) nunca enviam nada ao Secullum.
3. **Falha nunca desfaz o programa:**
   - Se o Secullum recusar ou ficar indisponível, o tratamento/escala/licença **continua valendo no programa**; o envio fica com status `Erro`, abre pendência para o RH (`envio_cartao_secullum` ou `envio_horario_secullum`) e oferece o botão **Reenviar**.
4. **Conferência contínua (ida e volta):**
   - Todo envio bem-sucedido é conferido pelo `GET` para confirmar o resultado (`Confirmado` ou `Divergente`), e a coleta/conferência periódica continua lendo o Secullum de volta para detectar qualquer mudança retroativa feita direto lá.

---

## 6. Como funciona na prática para cada perfil de colaborador

| Perfil | Configuração base no Secullum | O que o programa envia no dia a dia |
|---|---|---|
| **Instrutor horista** (carga variável, ex.: 4h/5h/6h) | Horário de **carga** ("Compensado") com as cargas por dia da semana | Envia **`FOLGA`** nos dias de folga da escala; nos dias trabalhados, as batidas vêm do relógio/app. Correções aprovadas vão pelo cartão e pausa paga (+00:15) vira tarefa de Ajuste parcial. |
| **Recepção / ASG em rodízio** (ex.: 5x2 ou 6x1) | Horário cadastrado prevendo os dias da semana | Envia **`FOLGA`** na folga semanal da escala (inclusive domingos do rodízio e folgas casadas). |
| **Colaborador com horário fixo alterado** | Novo horário (`SEC-n`) criado no Secullum | Após assinatura eletrônica/papel de todos do cenário, o programa troca apenas o `HorarioNumero` do colaborador na data de início. |
| **Qualquer colaborador em afastamento/férias/atestado** | Justificativas padrão (`ATESTAD`, `FERIAS`, `LICENÇA`…) | Envia `FuncionariosAfastamentos` com o período e o código padrão, sem CID nem anexo médico. |

---

## 7. Passo a passo para liberar um envio em produção

1. Em **Configuracao Secullum**, mantenha **`Integração ativa`** ligada e deixe o tipo desejado em **`Teste`**.
2. Abra os **Casos de Teste Secullum** obrigatórios do tipo (ex.: `T-F1` a `T-F5` para folgas; `T-A1` a `T-A3` para afastamentos) escolhendo um colaborador e uma data de teste.
3. Clique em **Enviar** no caso de teste, confira na tela do Secullum, anexe o print e avalie como **"Ficou certo"** (e desfaça o teste quando aplicável).
4. Com todos os casos obrigatórios **Aprovados**, mude a trava do tipo para **`Ligado`** e selecione a(s) empresa(s) em **`Empresas liberadas`**.
5. Acompanhe os registros nas listas **Envio Secullum**, **Envio Cartao Secullum** e **Tarefa Secullum** antes de concluir cada **Fechamento de Ponto**.
