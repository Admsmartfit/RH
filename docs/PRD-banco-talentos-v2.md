# PRD — Banco de Talentos v2: recrutamento, entrevista, dupla aprovação e modalidades

**Situação:** versão 3, aprovada pelo RH em 20/11/2026. **Implementado em 22/11/2026** (etapas BT-E1 a BT-E8; a
triagem automática só com o contrato e o modo de teste, até o serviço existir). Ajustes da implementação:

- o scorecard e a "Avaliação de Entrevista" ficaram dentro da `Agenda de Entrevista`;
- o resultado da triagem ficou no próprio `Prestador Eventual` (itens em JSON);
- a configuração (nota mínima, checklist, agenda Google, triagem) é a `Configuracao Banco de Talentos`.
**Base:** "PRD — Banco de Talentos e Coberturas, versão 2.0" (enviado pelo RH), revisado contra o que já existe
(docs/PRD-substituicoes.md, implementado em 11/11/2026).

**Marcas:**

| Marca | Significa |
|---|---|
| **[RH]** | Veio do PRD do RH |
| **[Sugestão aprovada]** | Ideia do Claude que o RH aprovou em 20/11/2026 |
| **[Decisão do RH]** | O RH escolheu manter ou mudar, ciente do risco apontado |

## 1. Objetivo

[RH] Cobrir o ciclo inteiro do talento sob demanda (Professor, Recepção e Limpeza; foco em Professor):

1. captação pelo QR Code;
2. triagem automática (quando o serviço existir);
3. entrevista por vídeo com agenda;
4. nota por estrelas;
5. dupla aprovação (gerente + RH);
6. modalidade de contratação com o valor pago;
7. convocação SOS e avaliação depois do plantão;
8. passagem para CLT.

## 2. O que já existe (não é refeito)

- **Página `/ponto/talentos` do QR Code da unidade:**
  - token da unidade e código de 6 dígitos no WhatsApp;
  - aceite imutável do Termo de Credenciamento, que também vale como aceite do WhatsApp;
  - CREF (número, validade e foto), CNPJ e conta.
- **Prestador Eventual:**
  - não é Employee, não entra na folha nem no ponto;
  - documentos e conta em permlevel 2;
  - aprovação simples (será trocada pela dupla);
  - CREF vencendo (aviso 15 dias antes).
- **Cobertura de faltas:**
  - cascata unidade → rede → Banco de Talentos;
  - "primeiro que aceitar ganha";
  - travas do PJ: CREF, termo e no máximo 6 plantões por mês.
- **Plantao Eventual:** confirmação do realizado e relatório "Plantões eventuais a pagar" com a NFS-e.
- **Painel Banco de Talentos** (`pages/BancoTalentos.vue`): aprovar, QR Code da unidade e plantões do mês. **O funil
  novo entra neste painel** (decisão do RH).

**Não há nenhum prestador aprovado hoje:** não há migração de aprovações antigas. Todos entram pelo funil novo.

## 3. Funil do talento (no painel Banco de Talentos)

[RH] Colunas fixas: **Triagem → Entrevista → Validação → Banco Ativo**.

| Coluna | Entra quando | Sai quando |
|---|---|---|
| Triagem | Confirma o código do celular no cadastro | A triagem automática termina; enquanto o serviço não existe, o RH libera com um clique |
| Entrevista | Triagem sem alerta grave (ou o RH libera com motivo) | Entrevista feita e nota lançada |
| Validação | Gerente aprovou a entrevista | RH aprovou documentos e modalidade |
| Banco Ativo | **As duas aprovações** (RF-06) | Recusado, documento vencido ou revalidação com alerta |

**Saídas:**

- **Recusado**, com motivo. **[Sugestão aprovada]** Só pode se candidatar de novo depois de **90 dias** (o
  cadastro pelo QR avisa e não aceita o mesmo CPF antes disso).
- **Suspenso**: documento vencido ou revalidação com alerta. Volta sozinho quando regulariza.

**Na tela:** colunas com cartões (nome, cargo, unidade, estrelas, alertas, modalidade), arrastar ou "Mover para…",
gaveta lateral do candidato, filtros. Tudo dentro do painel Banco de Talentos que já existe, numa aba "Funil" ao lado
das abas de hoje.

## 4. Requisitos

### RF-01 — Pré-cadastro pelo QR Code (wizard de 3 passos)

1. **Quem é você** [RH]:
   - nome, CPF, celular (WhatsApp), e-mail, CEP e bairro, cargo pretendido;
   - código de 6 dígitos no celular (já existe).
2. **Cargo** [RH]:
   - Professor: CREF (número, validade, foto) e modalidades que dá aula (seleção múltipla, lista do RH);
   - Recepção e Limpeza: sem CREF;
   - os campos condicionais vêm do cargo (Designation), não ficam fixos na tela.
3. **Disponibilidade e aceite** [RH]:
   - turnos Manhã, Tarde, Noite, FDS ou "Variado";
   - opção "Aceito ser convocado a qualquer dia e horário (Plantão Total)";
   - aceite LGPD e do termo preliminar, imutável (o Aceite de Credenciamento que já existe).

**Outras regras:**

- [RH] **CNPJ, dados fiscais e conta bancária** só depois da aprovação na entrevista, pelo link pessoal "Complete
  seu cadastro" (`/ponto/talentos-completar`), e só para quem vai receber como PJ.
- [RH] **Limite por IP** nas páginas sem login (padrão: 10 cadastros por hora por IP).

### RF-02 — Triagem automática (robô externo) — para quando o serviço existir

- [RH] Depois do código confirmado, um job em fila manda os dados ao serviço de triagem e grava o resultado no cartão
  (Grave em vermelho, Alerta em amarelo). Revalidação mensal de quem está no Banco Ativo.
- **Decisão do RH (20/11/2026):** quem fará as consultas ainda vai ser pesquisado ou desenvolvido.
  - Nesta implementação entram só o **contrato**: cliente puro em `integrations/triagem/`, modo mock, o que manda e o
    que recebe. Também entram o lugar do resultado no cartão e a liberação manual pelo RH.
  - Com o serviço desligado, todo candidato fica "Triagem manual" e o RH libera.
- **O que o serviço vai consultar:**
  - situação do CNPJ;
  - regularidade do CREF;
  - situação do CPF.
- **[Sugestão aprovada] CTPS Digital / eSocial:** não por robô (só o próprio trabalhador acessa pelo gov.br). O
  candidato **envia o PDF da CTPS Digital** no "completar cadastro", quando o cargo pedir.
- **[Sugestão aprovada] Antecedentes criminais: desligado por padrão.** Só liga por cargo, com justificativa escrita
  do RH e consentimento específico no aceite (risco de dano moral sem motivo ligado ao cargo).
- O programa nunca guarda a resposta bruta: só o resultado por item (OK / Alerta / Grave / Não consultado) e a data.
  "Não consultado" nunca reprova sozinho.

### RF-03 — Entrevista online com agenda (Google Meet)

- [RH] O gerente propõe de 2 a 6 horários e o candidato recebe pelo WhatsApp o link `/ponto/entrevista` (token
  pessoal).
- [RH] O candidato escolhe um horário ou sugere outro (contraproposta). O gerente aceita ou manda novas opções; tudo
  fica no histórico da **Agenda de Entrevista**.
- **Sala: Google Meet** (decisão do RH; todos os gerentes têm e-mail Google).
  - O RH conecta **uma conta Google da empresa** uma vez, pela integração Google Calendar que já vem no Frappe
    (Google Settings).
  - Ao confirmar o horário, o programa cria o evento nessa agenda com o **link do Meet**, convidando o e-mail Google
    do gerente e o do candidato. Os dois recebem o convite do Google.
  - O link também vai pelo WhatsApp ao candidato e aparece no sininho do gerente.
  - Remarcar ou cancelar atualiza o evento.
- **[Sugestão aprovada]**
  - Lembrete ao candidato 2 h antes.
  - Botão **"Não compareceu"**: o gerente escolhe reagendar ou recusar.

### RF-04 — Scorecard da entrevista

- [RH] **Checklist de alinhamento:** uniforme, pontualidade, valores e NFS-e (itens editáveis pelo RH).
- [RH] **Estrelas (1 a 5):** Aparência e apresentação; Comportamento e comunicação; Domínio técnico; Aderência às
  regras.
- [RH] **Nota média** calculada pelo engine (pesos iguais).
- **[Sugestão aprovada] Nota mínima 3,5** para o gerente aprovar (editável na configuração). Abaixo disso, só com
  justificativa escrita.

### RF-05 — Modalidades e valores pagos

**Decisões do RH (20/11/2026):**

- O programa guarda **só o valor que é informado ao trabalhador**; não há custo líquido nem escudo fiscal.
- Valores **fixos, sem data de vigência**, e **editáveis à mão para cada cargo**.
- Mantidas todas as modalidades: CLT Horista, CLT Mensalista 5x2, CLT Intermitente, PJ Microempresa (ME), MEI e
  **Informal**.

**Unidade de pagamento por cargo:**

| Quem | Recebe por | Regra |
|---|---|---|
| Professor (não CLT) | **Hora-aula cheia** | O plantão é sempre em horas cheias e **não bate ponto**: paga as horas do plantão × valor da hora-aula (aula de 45 ou 50 min não é proporcional). O gerente só confirma "compareceu" ou "não compareceu" |
| Recepção e Limpeza (não CLT) | **Diária** | Paga o **valor da diária negociada**, qualquer que seja a duração. **Sem acréscimo** |
| Modalidades CLT | **Hora trabalhada** | Pela apuração do ponto, como hoje (CCT, DSR, noturno e hora extra) |

**Acréscimos da hora-aula** (decisão do RH: os da CLT para o funcionário padrão; padrões em
`engine/defaults_legais.py`, editáveis por cargo):

| Acréscimo | Padrão | Base |
|---|---|---|
| Noturno | **+20%** nas horas entre **22h e 5h** | CLT art. 73 (sem a hora reduzida, porque a hora é cheia) |
| Domingo | **+100%** (em dobro) | Lei 605/49 e Súmula 146 do TST (domingo trabalhado) |
| Feriado | **+100%** (em dobro) | Mesma base do domingo; editável (0 = sem acréscimo) |

- Os acréscimos **somam** por hora: por exemplo, uma hora de domingo às 23h = valor × (1 + 100% + 20%).
- A diária nunca tem acréscimo.
- Uma CCT específica da unidade pode trocar os percentuais no cadastro do cargo.

**Cadastro (DocType `Modalidade de Contratacao`):**

- nome;
- cargos bloqueados (MEI bloqueado para Professor, por padrão);
- **restrita** (Informal);
- tabela **por cargo**: unidade de pagamento (hora-aula ou diária), valor, % domingo, % feriado, % noturno (os %
  valem só para a hora-aula).

**Regras:**

- [RH] **MEI bloqueado para Professor** por padrão (o RH pode mudar no cadastro).
- [RH] **Informal restrita:** visível e escolhível só pelo **administrador** (System Manager), já que o papel
  "Diretoria" não foi aprovado.
- [RH] A convocação de cobertura **filtra por modalidade**, além do cargo.
- **[Decisão do RH] CLT Intermitente** pode ser convocado no SOS como as outras modalidades. A CLT (art. 452-A) pede
  3 dias corridos de antecedência na convocação do intermitente. Fica registrado que o RH optou por não ter trava no
  programa.
- **[Decisão do RH] Informal** mantida, ciente do risco apontado (trabalho sem contrato nem recolhimento).

### RF-06 — Dupla aprovação

- [RH] O **gerente da unidade** (gestor da unidade em `gestores.py`) aprova a entrevista; o **RH** (RH Ponto)
  aprova documentos e modalidade.
- [RH] Só com **as duas** o candidato entra no Banco Ativo e recebe ofertas.
- **[Decisão do RH]** A mesma pessoa pode dar as duas aprovações, se tiver os dois papéis.

### RF-07 — Convocação SOS e avaliação depois do plantão

- [RH] **Cascata automática:** a que já existe, agora filtrando também pela **modalidade**. A ordem dentro do Banco
  continua a de hoje (sugestão de nova ordem não aprovada).
- [RH] **Busca direta:**
  - filtros rápidos: cargo, modalidade, disponibilidade, estrelas, unidade;
  - botão "Convidar" de um em um, pelas mesmas travas (CREF, termo, frequência).
- [RH] **Depois do plantão:**
  - o gerente informa o horário real (já existe) e **avalia de 1 a 5 estrelas**;
  - o valor é calculado pela modalidade e pelo cargo: horas do plantão × hora-aula com os acréscimos de domingo,
    feriado e noturno, ou a diária negociada. Professor não informa horário real; só "compareceu";
  - o relatório "Plantões eventuais a pagar" passa a mostrar a modalidade.
- A média de estrelas dos plantões aparece no cartão do talento, ao lado da nota da entrevista.

### RF-08 — Talento vira funcionário CLT

- **[Sugestão aprovada] Ficha de admissão.** Os funcionários vêm do Secullum (origem dos cadastros), então a
  conversão:
  - gera a **ficha de admissão**: PDF e checklist com os dados já coletados;
  - o RH cadastra a pessoa no Secullum com a ficha;
  - na importação seguinte, o programa liga o Employee novo ao talento **pelo CPF** e guarda o histórico de
    entrevista, notas e plantões.

## 5. Telas

- **`/ponto/talentos`** (sem login, celular): wizard de 3 passos.
- **`/ponto/entrevista`** (sem login, token): horários propostos, escolher ou sugerir outro, link do Meet.
- **`/ponto/talentos-completar`** (sem login, token): CNPJ, conta e PDF da CTPS depois da aprovação.
- **Painel Banco de Talentos**, aba nova **Funil**:
  - Kanban das 4 colunas;
  - gaveta do candidato, com a entrevista em tela dividida: à esquerda os dados e o link do Meet; à direita o
    checklist, as estrelas e a modalidade com o valor pago;
  - busca SOS com filtros.

## 6. Dados (DocTypes)

**Extensões:**

- `Prestador Eventual`:
  - etapa do funil, cargo pretendido, modalidades de aula, disponibilidade e Plantão Total;
  - CEP e bairro, modalidade de contratação;
  - as duas aprovações (quem, quando);
  - médias de estrelas (entrevista e plantões);
  - resultado da triagem por item;
  - recusado em (para os 90 dias);
  - PDF da CTPS (permlevel 2);
  - Employee ligado (depois da conversão).
- `Plantao Eventual`: modalidade, unidade de pagamento, quantidade (aulas ou diárias), acréscimos aplicados,
  estrelas e comentário do gerente.
- `Configuracao Apuracao`: nota mínima (3,5), limite por IP, triagem ligada/desligada e endereço do serviço,
  antecedentes por cargo, lista de modalidades de aula, itens do checklist da entrevista.

**Novos:**

- `Modalidade de Contratacao` (+ tabela de valores por cargo);
- `Agenda de Entrevista` (+ horários propostos e contrapropostas, evento do Google);
- `Avaliacao de Entrevista` (checklist e estrelas);
- `Resultado de Triagem` (por item).

## 7. Arquitetura (regras do AGENTS.md)

- **Engine puro (`engine/talentos.py`):**
  - etapas do funil e quem pode mover;
  - campos obrigatórios por cargo;
  - média de estrelas e nota mínima;
  - valor do plantão (hora-aula inteira ou diária, acréscimos de domingo e noturno; Decimal com ROUND_HALF_UP);
  - bloqueios de modalidade por cargo;
  - os 90 dias do recusado;
  - textos das mensagens.
  - pytest ≥ 90%.
- **Integração pura:** `integrations/triagem/` (cliente HTTP + mock); Google pelo módulo do próprio Frappe.
- **Frappe:**
  - `apuracao/banco_talentos.py` (funil, aprovações, completar cadastro, ficha de admissão);
  - `apuracao/entrevistas.py` (agenda, evento do Meet, lembretes);
  - `apuracao/triagem.py` (fila, revalidação mensal);
  - `apuracao/cobertura.py` (filtro de modalidade, valor e estrelas).
- **Páginas sem login:** token HMAC, CSRF, faixa de teste, `recusar_post_de_teste`, limite por IP.
- **WhatsApp:** só por `whatsapp.enviar`; regras novas começam "Em teste"; textos neutros.

## 8. Etapas de implementação

| Etapa | Entrega |
|---|---|
| BT-E1 | Engine: funil, campos por cargo, estrelas e nota mínima, valor do plantão com acréscimos, bloqueios de modalidade, 90 dias; pytest |
| BT-E2 | Wizard de 3 passos no `/ponto/talentos`, campos por cargo, disponibilidade e Plantão Total, limite por IP, "completar cadastro" (CNPJ, conta, CTPS) |
| BT-E3 | Aba Funil no painel Banco de Talentos (Kanban, gaveta), dupla aprovação, triagem manual pelo RH |
| BT-E4 | Agenda de entrevista, `/ponto/entrevista` com contraproposta, evento do Google com Meet, lembrete e "não compareceu", scorecard na gaveta |
| BT-E5 | Modalidades e valores por cargo (Informal só administrador), cobertura filtrando modalidade |
| BT-E6 | Busca direta SOS, estrelas depois do plantão, valor pela modalidade e relatório a pagar com a modalidade |
| BT-E7 | Ficha de admissão e vínculo pelo CPF na importação do Secullum |
| BT-E8 | Triagem: contrato e mock agora; o serviço real quando existir (revalidação mensal) |

Cada etapa termina com testes, guia do Nahel, AGENTS.md e PROGRESS.md.

## 9. Fora deste PRD

- Emissão ou conferência de NFS-e e pagamento bancário (continua com o financeiro).
- Leitura de respostas do WhatsApp.
- O serviço de triagem em si (outro projeto).
- Custo líquido e escudo fiscal (o RH decidiu guardar só o valor pago).

## 10. Riscos registrados

- **Informal e CLT Intermitente sem trava de 72 h:** mantidos por decisão do RH (seção 4, RF-05).
- **LGPD:** quando a triagem existir, CPF e documentos irão a um serviço externo. É preciso consentimento específico
  e contrato com quem hospeda.
- **Vínculo empregatício:** PJ recorrente em posto de CLT. Mantida a trava de 6 plantões por mês.

## 11. Regras de valor (respostas do RH, 20/11/2026)

1. **Hora-aula:** sempre hora cheia, sem ponto; paga as horas do plantão. Por isso a vaga de professor não-CLT só
   aceita horário em horas cheias.
2. **Diária:** o valor negociado, sem proporcional e sem acréscimo.
3. **Acréscimos:** os da CLT para o funcionário padrão no Espírito Santo: noturno 20% (22h-5h), domingo e feriado
   em dobro. Editáveis por cargo.
4. **CLT:** paga a hora trabalhada, pela apuração do ponto.
