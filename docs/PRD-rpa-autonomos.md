# PRD — RPA do autônomo: cálculo, recibo, pagamento e arquivo para a contabilidade

**Situação:** versão 3, aprovada pelo RH e **implementada em 27/11/2026** (RPA-E1 a RPA-E8). Ajustes da implementação:
o financeiro usa o Desk (papel "Financeiro RPA", fora do painel); o relatório de custo é a coluna de custo da
exportação e do RPA. Versão aprovada (D-1, D-3 a D-7, D-9 e D-10 respondidas). D-2 (números do
teto e do IR) e D-8 ficam com a contabilidade e não travam a implementação.
**Base:** "PRD — Emissão de RPA (Federal) e Dossiê de Contratação" e as correções do RH de 22/11/2026, revisados contra
o que já existe (docs/PRD-substituicoes.md e docs/PRD-banco-talentos-v2.md).

**Marcas:**

| Marca | Significa |
|---|---|
| **[RH]** | Veio do PRD ou das correções do RH |
| **[Sugestão]** | Ideia do Claude: **precisa da aprovação do RH** antes de implementar |
| **[Pendente D-n]** | Depende de uma resposta da seção 11 (RH ou contabilidade) |
| **[Decisão do RH]** | Respondido pelo RH em 27/11/2026 |

## 1. Objetivo

[RH] Depois do plantão de um autônomo pessoa física, o programa:

1. calcula as retenções do mês (INSS, ISS, IRRF);
2. gera o RPA em PDF e o envia ao prestador;
3. junta o dossiê do plantão (oferta pelo WhatsApp e aceite) para a auditoria;
4. no fechamento do mês, entrega à contabilidade um **arquivo por CPF**.

**O programa não transmite nada ao governo** [RH]. A contabilidade importa o arquivo no sistema dela e envia o
S-1200, o S-1210 e, se precisar, o S-3000, junto com a folha dos CLT. A guia de ISS (DAM) também fica com a
contabilidade ou com o financeiro.

## 2. O que já existe (não é refeito)

- **Plantao Eventual:**
  - situação Previsto → Realizado / Não compareceu / Cancelado;
  - `valor` calculado pelo `engine/talentos.valor_do_plantao` (hora-aula cheia com domingo/feriado e noturno, ou
    diária sem acréscimo);
  - `nfse_recebida`, `nfse_numero` e `pago`.
- **Confirmação do gerente** (`banco_talentos.confirmar_plantao`): atesta presença, quantidade e estrelas. **É a
  etapa 1 do PRD do RH** e não muda.
- **Modalidade de Contratacao:**
  - ME, MEI e Informal (restrita: só o System Manager vê);
  - CLT não pega plantão; a pessoa vira funcionário pela ficha de admissão.
- **Oferta de Cobertura e Notificacao WhatsApp:** guardam a oferta, quando foi entregue/lida e quando a pessoa
  respondeu.

## 3. Quem recebe RPA

| Modalidade | O que acontece |
|---|---|
| **Informal (autônomo pessoa física)** | **RPA** (este PRD) [RH] |
| ME / MEI | Sem RPA. O pagamento só é baixado com a **NFS-e anexada** (PDF ou XML) e o número [RH] |
| CLT (qualquer) | Não pega plantão de cobertura hoje (Banco de Talentos v2). Quem já é funcionário cobre como interno, e as horas vão pela apuração e pelo Fechamento de Ponto. **Nada de "fila da folha" nova** [Sugestão] |

**[Decisão do RH, D-10]:** a modalidade Informal, hoje restrita ao System Manager, passa a aparecer também para o **RH**
e o **financeiro** (cadastro, funil, plantões, RPA e relatório). Para os outros papéis continua escondida.

## 4. Fluxo

```
Gerente            RH                     Financeiro                       Contabilidade
Confirmar    →     Consolidar RPA    →    Programar pagamento        →     Exportar o mês
realização         (prévia INSS/ISS)      (data prevista: líquido)         (arquivo por CPF)
(já existe)                               Baixar pagamento (data real):
                                          IRRF final, PDF, e-mails
```

### 4.1 Consolidar RPA (RH) [RH]

- Lista por prestador os plantões **Realizados**, ainda sem RPA, na modalidade Informal.
- O RH marca um ou mais plantões e clica em **Consolidar RPA**. Nasce um `Recibo de Pagamento Autonomo` (RPA) em
  **Prévia**, com INSS, ISS e custo da empresa calculados.
- **Um plantão entra em um RPA só.** O mesmo prestador pode ter vários RPAs no mês (por ciclo); os cálculos sempre
  somam o que já houve no mês (seção 5).
- RPA em Prévia pode ser desfeito: os plantões voltam para a lista.

### 4.2 Programar pagamento (financeiro) [Sugestão]

**Problema no fluxo do RH:** se o IRRF só for calculado **depois** do PIX, o financeiro não sabe quanto transferir.

**Proposta:** o financeiro informa a **data prevista** do PIX e o programa calcula o IRRF por ela. O RPA fica em
**Aguardando pagamento** e mostra o **líquido a pagar** e a conta/PIX do prestador (só para quem pode ver o permlevel 2).

### 4.3 Baixar pagamento (financeiro) [RH]

- O financeiro informa a **data real** do PIX (e pode anexar o comprovante).
- Com essa data, o programa recalcula o IRRF (regime de caixa: vale o mês em que o dinheiro saiu).
  - **Mesmo mês da data prevista e nenhum outro RPA do CPF pago no meio:** o valor fica igual e o RPA vai para **Pago**.
  - **Valor mudou** [Decisão do RH, D-3]: o RPA vai para **Pago** com o valor do PIX que saiu, e a **diferença fica
    para o próximo RPA** do mesmo CPF na mesma empresa (desconto ou acréscimo, numa linha "Ajuste do RPA anterior nº X").
    Enquanto não houver próximo RPA, a diferença aparece numa lista de pendências do financeiro e na exportação do mês.
- No **Pago**, o RPA ganha o número definitivo (sequência por empresa), gera o PDF definitivo, marca os plantões como
  `pago` e dispara os dois e-mails (seção 6).

### 4.4 Cancelar

- **Prévia / Aguardando pagamento:** cancela livre; os plantões voltam.
- **Pago:** só **Estornar**, com motivo, pelo RH. O RPA fica no histórico.
  - Se o mês já foi exportado, o estorno sai **destacado** na próxima exportação para a contabilidade fazer o S-3000 ou
    a retificação [Sugestão].
  - O programa nunca apaga um RPA pago.

### 4.5 ME / MEI [RH]

O plantão Realizado de ME/MEI só pode ser marcado como pago com a NFS-e anexada e o número preenchido. Retenções de
pessoa jurídica (IR, CSRF, ISS da nota) ficam com a contabilidade, fora deste PRD.

## 5. Regras de cálculo (todas no `engine/rpa.py`)

Valores em centavos (Decimal), cada imposto arredondado com ROUND_HALF_UP no final. **O programa calcula com as
tabelas da contabilidade** [Decisão do RH]: nenhum valor legal fica fixo no código.

### 5.0 Tabelas fiscais (quem cadastra, trava e aviso) [Decisão do RH]

- **Quem cadastra:** a contabilidade informa os valores. O **administrador** (System Manager) cadastra e pode alterar
  a qualquer momento. As tabelas são:
  - `Tabela Fiscal Autonomo` (com vigência): % do INSS (**11%, plano simplificado**), teto do INSS, **alíquota de ISS
    padrão (5%, vale para todas as cidades)**, faixas do IR, dedução por dependente, desconto simplificado e a redução
    da Lei 15.270/2025 [Decisão do RH];
  - `Aliquota ISS Municipio` (opcional, com vigência): só para a cidade que um dia tiver alíquota diferente da padrão.
- **Alteração tem registro:** toda mudança grava quem alterou e quando (histórico do documento). Mudar uma tabela não
  muda um RPA já Pago: ele guarda a memória do cálculo.
- **Trava:** sem a tabela vigente na data (ou com teto do INSS ou faixas do IR em branco), o RPA **não sai da
  Prévia** (Programar e Baixar ficam bloqueados) e a tela diz o que falta.
- **Já nasce preenchido** (patch): a tabela de 2026 com INSS 11% e ISS 5%. O teto do INSS e a tabela do IR ficam em
  branco até o administrador cadastrar com os números da contabilidade.
- **Aviso:**
  - abre um cartão no **quadro de tarefas** para o administrador e o RH ("Tabela fiscal do autônomo faltando" ou
    "Tabela fiscal do autônomo incompleta: teto do INSS / tabela do IR"), com o atalho para cadastrar. O cartão fecha sozinho quando a tabela é
    cadastrada;
  - em **1º de dezembro**, se não houver tabela para 1º de janeiro, abre o cartão "Cadastrar a tabela fiscal de (ano)".

### 5.1 Bruto

Soma do `valor` dos plantões do RPA. O RH não edita o valor no RPA: correção de valor é no plantão, antes de
consolidar.

### 5.2 INSS do prestador (11%, com teto) [RH]

- **Mês de referência** [Decisão do RH, D-1]: **competência = mês da prestação do serviço** (regra geral). Por isso
  **um RPA só junta plantões do mesmo mês**: ao consolidar plantões de dois meses, o programa faz um RPA por mês.
- `base_do_mês` = bruto de todos os RPAs do CPF na empresa naquele mês (não estornados) + **outros vínculos**
  declarados para o mês.
- O desconto total do mês é 11% da base, **limitado a 11% × teto do RGPS**, menos o INSS que os outros vínculos já
  retiveram.
- O RPA desconta só o que falta do mês (nunca negativo).
- **Outros vínculos** [RH, com ajuste da Sugestão]: em vez de um campo fixo no cadastro, há uma **declaração por mês**
  (`Declaracao Outros Vinculos`: mês, remuneração, INSS já retido, anexo), porque o valor muda todo mês. Sem
  declaração do mês, vale zero.

### 5.3 INSS da empresa (20%) [RH]

20% do bruto, gravado no RPA como **custo da empresa** para os relatórios. **Não aparece no PDF do prestador.**

O percentual é da empresa (campo na Company), porque depende do regime tributário [Sugestão].

### 5.4 ISS [RH, com ajuste da Sugestão]

- **Alíquota** [Decisão do RH, D-7]: **5% em todas as cidades** (a padrão da tabela fiscal). Se um dia uma cidade
  mudar, o administrador cadastra a exceção em `Aliquota ISS Municipio`; o município da unidade vem do
  `Company.municipio`, que já existe.
- **Quando reter:** se o prestador **não tem inscrição municipal** no município da unidade, retém a alíquota sobre o
  bruto do RPA.
- Com inscrição municipal no município, não retém.
- A guia do ISS (DAM) continua com a contabilidade, pelo resumo por município da exportação.

### 5.5 IRRF (regime de caixa) [RH]

- **Rendimento do mês** = tudo o que a empresa pagou ao CPF no mês da data de pagamento (RPAs Pagos + o atual).
- **Base:**
  1. rendimento do mês, menos o INSS retido no mês, menos a dedução por dependente × dependentes declarados;
  2. **ou** o desconto simplificado, o que for melhor para o prestador.
- **Imposto do mês:** tabela progressiva, depois a **redução da Lei 15.270/2025** (isento até R$ 5.000; redução parcial
  na faixa seguinte), com os valores da tabela [Pendente D-2].
- O RPA retém o imposto do mês menos o que os RPAs anteriores do mês já retiveram (nunca negativo).
- Com os valores de plantão de hoje (no máximo 6 por mês), o IRRF deve dar zero quase sempre. A regra existe para não
  errar quando der.

### 5.6 Líquido

Bruto − INSS − ISS − IRRF.

### 5.7 Aviso de habitualidade [Sugestão]

- **Quando avisa** [Decisão do RH, D-9]: se o mesmo CPF passa de **8 RPAs** ou **20 plantões** em 90 dias na mesma
  empresa (números na configuração), o RPA mostra um aviso laranja.
- **Por quê:** RPA frequente para a mesma pessoa é prova de vínculo de emprego.
- Não bloqueia: o limite de plantões no mês, que já existe, continua sendo a trava.

## 6. Comunicações (no Pago)

Os e-mails saem em fila. Falha no e-mail nunca desfaz o pagamento: vira pendência para reenviar.

### 6.1 Ao prestador [RH]

- **Para:** e-mail do `Prestador Eventual`.
- **Assunto:** `Seu recibo de pagamento (RPA) - {Empresa} - {mês}`.
- **Anexo:** PDF do RPA.
- **Corpo:**
  - agradecimento;
  - plantões (data, unidade, quantidade);
  - bruto, retenções, líquido e data do PIX;
  - uma frase neutra dizendo que o INSS foi retido e será recolhido pela empresa.
- **Prestador sem e-mail:** o PDF vai pelo WhatsApp, pelas travas de `whatsapp.enviar` [Sugestão].

### 6.2 Dossiê para a auditoria/contabilidade [RH, com ajuste da Sugestão]

- **Para** [Decisão do RH, D-5]: o **administrador** (System Manager) e o **RH** (papel RH Ponto), pelos e-mails dos
  usuários ativos. A configuração permite acrescentar outros endereços.
- **Assunto:** `[RPA {número}] Pagamento - {Prestador} - {mês}`.
- **Anexos:** PDF do RPA e PDF do dossiê.
- **Dossiê, por plantão:**
  - a vaga (unidade, data, horário, motivo);
  - cada mensagem de oferta enviada (texto, enviada, entregue, lida, pela `Notificacao WhatsApp`);
  - o aceite: quando, IP e aparelho;
  - a confirmação do gerente (quem, quando, quantidade, estrelas).
- **Correções ao PRD do RH:**
  - O programa **não lê** mensagens do WhatsApp (regra do projeto): o "Quero este turno" é o **clique na página
    `/ponto/cobertura`**, e não uma resposta escrita.
  - Hoje a `Oferta de Cobertura` guarda só `respondido_em`. **Passa a guardar IP e aparelho no aceite** [Sugestão].
    Plantões anteriores a essa mudança saem sem IP no dossiê.
  - O registro é a Oferta de Cobertura, e não a `Resposta WhatsApp Ponto` (essa é a resposta do dia seguinte).
- **LGPD** [Sugestão]: o e-mail leva o CPF mascarado e **não leva conta nem PIX**. Os dados bancários ficam só no
  programa, para quem tem permlevel 2.

## 7. Dados (DocTypes)

| DocType | O que guarda |
|---|---|
| **Recibo de Pagamento Autonomo** (novo) | número (por empresa, no Pago), prestador, company, situação (Prévia / Aguardando pagamento / Pago / Cancelado / Estornado), mês do INSS, data prevista, data real, bruto, INSS, ISS, IRRF, ajuste do RPA anterior, líquido, diferença para o próximo, INSS empresa, base e memória do cálculo (JSON), comprovante do PIX, PDF, exportado em, motivo do estorno |
| Plantao do RPA (filha) | plantão, data, quantidade, valor |
| **Tabela Fiscal Autonomo** (nova, com vigência; só o administrador edita) | % INSS, teto do RGPS, mês de referência do INSS (serviço/pagamento), dedução por dependente, desconto simplificado, faixas do IRRF (filha), parâmetros da redução da Lei 15.270 |
| **Aliquota ISS Municipio** (nova, com vigência) | município, alíquota |
| **Declaracao Outros Vinculos** (nova) | prestador, mês, remuneração, INSS já retido, anexo (permlevel 2) |
| **Exportacao RPA** (nova) | company, mês, arquivo (XLSX e CSV), RPAs incluídos, quem exportou, quando |
| Configuracao Banco de Talentos (campos novos) | e-mails do dossiê, limites do aviso de habitualidade |
| Prestador Eventual (campos novos) | data de nascimento, NIS/PIS (opcional), endereço completo (rua, número, cidade, UF), dependentes para o IR (com anexo), inscrição municipal e município dela; tudo em permlevel 2 |
| Company (campo novo, fixture) | % INSS da empresa sobre autônomo |
| Oferta de Cobertura (campos novos) | IP e aparelho do aceite |
| Plantao Eventual (campos novos) | rpa (Link), nfse_anexo |
| Designation (campo novo, fixture) | CBO (vai no arquivo da contabilidade) |

**Por que a data de nascimento e o CBO:** o S-1200 de um autônomo sem cadastro prévio no eSocial pede nome e data de
nascimento, e a contabilidade precisa do CBO e da categoria (701). Sem esses dados, a exportação aponta o que falta.

## 8. Arquivo da contabilidade (fechamento do mês) [RH]

- **Onde:** botão **Exportar o mês**, por empresa e mês. Gera XLSX e CSV e registra a `Exportacao RPA`.
- **Uma linha por CPF** com:
  - identificação: CPF, nome, data de nascimento, NIS, CBO, categoria 701;
  - período: mês de apuração, data(s) de pagamento;
  - valores: bruto, INSS retido, base do INSS, outros vínculos (remuneração e INSS), IRRF, base do IR, dependentes,
    ISS, município do ISS, líquido, INSS da empresa;
  - números dos RPAs.
- Um **segundo bloco com o ISS por município** apoia a guia DAM.
- **Exportar de novo** o mesmo mês é permitido. O arquivo marca o que mudou desde a última exportação (RPA novo,
  estornado) [Sugestão].
- **Exportação com dados faltando** (CBO, data de nascimento): ela sai, mas com a coluna "falta" preenchida.
- **Formato** [Decisão do RH, D-6: "defina o melhor"]:
  - **XLSX** com três abas: **Por CPF** (uma linha por CPF, as colunas acima), **ISS por município** (base, ISS
    retido, RPAs) e **RPAs** (um por linha, com os plantões, para conferência);
  - **CSV** da aba Por CPF, separado por ponto e vírgula, decimal com vírgula e UTF-8 com BOM (abre certo no Excel e
    importa na maioria dos sistemas contábeis);
  - datas em DD/MM/AAAA, valores sem "R$", CPF só com números.
  Se a contabilidade pedir um layout próprio do sistema dela, ele vira uma opção a mais da mesma exportação.

## 9. Telas e papéis

- **Painel Banco de Talentos:** aba nova **Pagamentos**, com três listas:
  - plantões para consolidar;
  - RPAs aguardando pagamento;
  - pagos do mês.

  Os botões são Consolidar, Programar, Baixar, Estornar e Exportar o mês. As regras ficam no servidor; a tela só chama.
- **Desk:** RPA (leitura, PDF), tabelas fiscais, alíquotas de ISS e declarações.
- **Papel novo "Financeiro RPA"** (fixture): programa e baixa o pagamento e vê a conta/PIX. O RH consolida, estorna e
  exporta. RH e financeiro veem a modalidade Informal [Decisão do RH, D-10]. As tabelas fiscais só o administrador
  altera.
- **Print Format "RPA"** (`templates/rpa.html`):
  - empresa (razão social, CNPJ, endereço);
  - prestador (nome, CPF, NIS, endereço);
  - serviços (plantões);
  - bruto, INSS, ISS, IRRF, líquido;
  - data do pagamento e número.

  Não mostra o INSS da empresa.
- **Confirmação do recebimento pelo prestador** [Decisão do RH, D-4: opcional]: o recibo (e-mail e WhatsApp) leva um
  link que abre uma página só com o RPA dele. Ele informa o CPF e clica em "Confirmo que recebi R$ X em DD/MM". O
  programa guarda quando, IP e aparelho junto com o RPA. Quem não confirmar recebe **um lembrete em 3 dias**. Não trava
  nada (nem o pagamento nem os próximos plantões).
- **Nahel:** guia novo "Pagar plantão de autônomo (RPA)".

## 10. Arquitetura (regras do AGENTS.md)

- `engine/rpa.py` (puro, pytest, cobertura ≥ 90%):
  - INSS com teto e outros vínculos;
  - ISS;
  - IRRF com dependentes, desconto simplificado e redução;
  - líquido e custo;
  - consolidação do mês;
  - linhas da exportação;
  - aviso de habitualidade.
- `apuracao/rpa.py` (Frappe): consolidar, programar, baixar, estornar, e-mails, dossiê.
- `reports/exportacao_rpa.py`: arquivo do mês.
- Tabelas fiscais lidas por vigência com `configuracao_ponto/regras.py:get_regra_vigente`.
- **Mês do RPA = mês do calendário, não a competência da folha** (26 a 25). Imposto é por mês civil; o
  `apuracao/competencia.py` não é usado aqui. Fica registrado no AGENTS.md.
- **Permissões:**
  - o RPA tem o campo `prestador`, não `employee`;
  - visibilidade por papel (RH, Financeiro RPA, System Manager);
  - a modalidade restrita respeita `talentos.modalidade_visivel`.
- **Prestador nunca vira Employee nem Additional Salary:** o RPA não toca a folha do HRMS.
- Testes Frappe com e-mail e WhatsApp em mock (`testes_whatsapp.ligar()`).

## 11. Decisões pendentes

| # | Pergunta | Quem responde |
|---|---|---|
| D-1 | **Respondido:** competência = mês da prestação do serviço; INSS 11% (plano simplificado) | — |
| D-2 | Valores de 2026 da tabela fiscal. **Regra respondida:** a contabilidade passa os valores, o administrador cadastra e altera; sem tabela o RPA não é liberado e o programa avisa (5.0) | Contabilidade |
| D-3 | **Respondido:** a diferença do IRRF na baixa fica para o próximo RPA do CPF | — |
| D-4 | **Respondido:** confirmação opcional pelo link, com um lembrete em 3 dias | — |
| D-5 | **Respondido:** o dossiê vai ao administrador e ao RH | — |
| D-6 | **Respondido:** formato definido no PRD (seção 8); layout próprio da contabilidade só se ela pedir | — |
| D-7 | **Respondido:** ISS de 5% em todas as cidades | — |
| D-8 | Cada CNPJ conta só os próprios pagamentos (regra da lei: as outras empresas do grupo entram como "outros vínculos"). Confirmar com a contabilidade; não trava a implementação | Contabilidade |
| D-9 | **Respondido:** aviso com 8 RPAs ou 20 plantões em 90 dias | — |
| D-10 | **Respondido:** RH e financeiro passam a ver a modalidade Informal | — |

## 12. Casos de teste (engine)

Valores ilustrativos; as tabelas reais vêm de D-2.

1. **Bruto e INSS:** 4 h × R$ 15,60 = R$ 62,40 de bruto e R$ 6,86 de INSS (11%, arredondado).
2. **INSS no teto:** declaração de outros vínculos com o teto inteiro retido → INSS do RPA = 0.
3. **INSS perto do teto:** outros vínculos perto do teto → desconta só a diferença até 11% × teto.
4. **Dois RPAs no mês:** o segundo desconta só o que falta do mês; a soma nunca passa do teto.
5. **ISS sem inscrição:** 5% sobre R$ 400 = R$ 20,00. Com inscrição no município da unidade = 0.
6. **ISS com exceção cadastrada:** a cidade com `Aliquota ISS Municipio` usa a alíquota dela; as outras, os 5%.
7. **IRRF até R$ 5.000 no mês:** 0.
8. **IRRF na faixa de redução parcial:** imposto da tabela menos a redução.
9. **IRRF com dependentes contra o desconto simplificado:** vale o mais vantajoso.
10. **Regime de caixa:** plantão de outubro pago em novembro entra no IRRF de novembro.
11. **INSS da empresa:** 20% de R$ 400 = R$ 80,00, fora do líquido.
12. **Estorno de RPA pago:** sai do mês nos cálculos dos RPAs seguintes e aparece destacado na exportação.
13. **Habitualidade:** acima do limite → aviso; abaixo → nada.
14. **Exportação:** um CPF com três RPAs vira uma linha com as somas; os dados faltando vão na coluna "falta".
15. **Diferença para o próximo RPA:** pagou em outro mês e o IRRF mudou → o RPA fica Pago com o valor do PIX e a
    diferença entra como linha de ajuste no próximo RPA do CPF.
16. **Sem tabela fiscal vigente** ou com teto/IR em branco: erro claro, o RPA não sai da Prévia.
17. **Competência do serviço:** plantões de 28/11 e 02/12 consolidados juntos viram dois RPAs (novembro e dezembro).

## 13. Etapas de implementação

| Etapa | Entrega |
|---|---|
| RPA-E1 | `engine/rpa.py` com os casos da seção 12 + Tabela Fiscal Autonomo e Aliquota ISS Municipio (só o administrador edita), trava sem tabela e cartões de aviso no quadro de tarefas |
| RPA-E2 | Cadastro: campos novos do prestador, Declaracao Outros Vinculos, % da empresa na Company, CBO no cargo, papel Financeiro RPA |
| RPA-E3 | RPA em Prévia: consolidar e desfazer (RH) |
| RPA-E4 | Programar e baixar pagamento, IRRF final, numeração, Print Format e PDF |
| RPA-E5 | IP e aparelho no aceite da oferta, dossiê e os dois e-mails (fila, pendência de reenvio) |
| RPA-E6 | Estorno; NFS-e obrigatória para ME/MEI antes do pago |
| RPA-E7 | Exportação do mês, relatório de custo (bruto + INSS da empresa), aviso de habitualidade |
| RPA-E8 | Aba Pagamentos no painel, guia do Nahel, traduções, AGENTS.md e PROGRESS |

**Tudo pode começar agora.** O teto do INSS e a tabela do IR
o administrador cadastra quando a contabilidade mandar; até lá, o RPA fica travado na Prévia com o aviso.

## 14. Fora deste PRD

- Transmissão ao eSocial (S-1200, S-1210, S-1299, S-3000) e DCTFWeb: ficam com a contabilidade.
- Emissão da guia de ISS (DAM).
- Retenções de pessoa jurídica (ME/MEI).
- Pagamento do PIX pelo programa (integração bancária).

## 15. Riscos registrados

- **Vínculo de emprego:** RPA frequente para a mesma pessoa. Atenuado pelo limite mensal de plantões e pelo aviso
  da seção 5.7.
- **Tabela fiscal desatualizada:** sem a tabela vigente na data, o RPA não calcula (erro claro, nunca um valor
  antigo).
- **Declaração de outros vínculos falsa ou ausente:** a responsabilidade é do prestador; a declaração anexada fica
  guardada como prova.
- **Dados pessoais:** CPF, conta, PIX e declarações ficam em permlevel 2; os e-mails não levam dados bancários.
