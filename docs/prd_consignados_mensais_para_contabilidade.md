# PRD — Consulta e Relatório Mensal de Consignados para a Contabilidade

**Projeto:** `hrms_secullum_brasil`  
**Módulo:** Apuração / Fechamento Mensal (`apuracao`)  
**Status:** Implementado em 23/12/2026 (ver docs/PROGRESS.md: diferenças pelo manual Dataprev v1.7)  
**Público-alvo:** Analistas/Gestores de RH e Escritório de Contabilidade  

---

## 1. Visão Geral e Objetivo

### 1.1 O Problema
Todos os meses (a partir do dia 21), o RH precisa levantar quais colaboradores de cada empresa do grupo possuem parcelas de empréstimo consignado (**Programa Crédito do Trabalhador / eConsignado — Lei nº 15.179/2025 e Portaria MTE nº 435/2025**) para enviar essa relação à contabilidade antes do fechamento da folha. Acessar manualmente o Portal Emprega Brasil trocando o certificado digital empresa por empresa é lento, repetitivo e sujeito a esquecimentos.

### 1.2 A Solução (Escopo Enxuto e Direto)
Criar uma tela única, simples e rápida no sistema (`Consignados`), integrada aos **Certificados Digitais A1 (`.pfx`) já cadastrados para cada empresa**, que permita ao RH:
1. Selecionar o **Mês/Ano (Competência)** e uma empresa (ou **"Todas as Empresas"** de uma só vez).
2. Clicar em um único botão **"Buscar Consignados do Mês"** para consultar automaticamente na base oficial do Governo/Dataprev (com opção de contingência por upload do arquivo JSON/CSV caso o portal do governo esteja fora do ar).
3. Visualizar a lista limpa contendo **Empresa, Nome do Funcionário, CPF, Matrícula, Banco, Nº do Contrato e Valor da Parcela a Descontar**.
4. Clicar em **"Imprimir para Contabilidade (PDF)"** ou **"Exportar Planilha (Excel/CSV)"** para entregar o documento pronto ao escritório contábil.

### 1.3 O que NÃO faz parte deste módulo (Não-Objetivos)
* **Não calcula folha de pagamento, INSS, IRRF ou margem de 35%:** toda a apuração tributária, validação de teto de margem consignável em folha/rescisão, transmissão da rubrica `9253` ao eSocial e geração da guia do FGTS Digital são responsabilidades exclusivas do **sistema da contabilidade**.
* **Não cruza nem altera banco de horas ou cartão de ponto:** o módulo atua apenas como coletor automatizado e emissor de relatório de descontos para repasse contábil.

---

## 2. Jornada do Usuário (Fluxo do RH em 3 Cliques)

```text
[1. Seleciona Competência (ex: 12/2026) e Empresa(s)]
                     │
                     ▼
[2. Clica em "Buscar Consignados nos Bancos (Gov/Dataprev)"]
   ├── O sistema percorre os Certificados Digitais A1 de cada CNPJ matriz
   ├── Busca os empréstimos ativos da competência na API Crédito do Trabalhador
   └── Vincula automaticamente cada CPF ao cadastro do Colaborador no sistema
                     │
                     ▼
[3. Confere na tela e clica em "Imprimir PDF p/ Contabilidade" ou "Exportar CSV"]
   └── Gera documento agrupado por Empresa com os dados exatos que o contador precisa
```

> **contingência sem travar o RH:** Caso o webservice da Dataprev esteja em manutenção (ou fora da janela operacional das 06h às 22h), o botão secundário **"Importar Arquivo Emprega Brasil (.json / .csv)"** permite arrastar o arquivo baixado manualmente e gerar o mesmo relatório padronizado em segundos.

---

## 3. Dados Necessários para a Contabilidade

Para que o escritório de contabilidade consiga lançar o desconto na folha (e escriturar a rubrica `9253` no eSocial sem precisar pedir dados extras ao RH), a listagem e o relatório impresso devem trazer exatamente estas colunas oficiais retornadas pela plataforma Crédito do Trabalhador:

| Campo na Tela / PDF | Origem do Dado | Por que a Contabilidade precisa? |
| :--- | :--- | :--- |
| **Empresa (Nome + CNPJ)** | Cadastro `Company` + Retorno API (`nrInsc`) | Identificar em qual CNPJ a folha será processada (matriz e filiais vêm juntas na consulta da matriz). |
| **Colaborador (Nome)** | Cruzamento interno (`Employee`) ou Nome retornado na API | Identificação rápida visual para o RH e contador. |
| **CPF** | Retorno API (`cpfTrabalhador`) formatado `000.000.000-00` | Chave primária do trabalhador na folha contábil. |
| **Matrícula eSocial** | Retorno API (`matricula`) / Cadastro `Employee` | **Obrigatório** quando o funcionário teve mais de um vínculo ou transferência. |
| **Banco (Código + Nome)** | Retorno API (`instFinanc` - 3 dígitos COMPE) | **Obrigatório no eSocial** (`instFinanc`, ex: `104 - Caixa`, `001 - BB`, `237 - Bradesco`). |
| **Nº do Contrato** | Retorno API (`nrDoc` / `numeroContrato`) | **Obrigatório no eSocial** (`nrDoc`) para individualizar múltiplos empréstimos do mesmo funcionário. |
| **Parcela Ref.** | Retorno API (`nrParcela` / `qtdParcelas`, ex: `04/24`) | Controle visual para o RH saber em qual parcela o funcionário está. |
| **Valor a Descontar (R$)** | Retorno API (`vrParcela`) | Valor nominal da parcela enviado pelo banco para desconto na competência. |

---

## 4. Arquitetura Técnica e Adaptação ao `hrms_secullum_brasil`

O módulo respeita integralmente as diretrizes do `AGENTS.md` e a arquitetura existente no projeto (código, rotas, DocTypes e interface 100% em Português do Brasil).

### 4.1 Uso dos Certificados Digitais já cadastrados
* O backend localizará automaticamente o arquivo `.pfx` / `.p12` e a respectiva senha armazenados no cadastro de cada empresa (`Company` ou DocType de configuração fiscal/eSocial já existente no banco).
* **Regra de Matriz e Filiais:** Na plataforma Crédito do Trabalhador (Dataprev), a consulta pelo e-CNPJ da **Matriz (raiz do CNPJ de 8 dígitos)** retorna os contratos de **todos os estabelecimentos (matriz + filiais)**. O sistema agrupará empresas pela raiz do CNPJ para evitar consultas duplicadas na API governamental e depois separará os funcionários por filial/unidade na impressão usando o CNPJ do estabelecimento (`nrInscEstab`) ou o vínculo atual em `Employee.company`.
* **Segurança:** A chave privada do certificado `.pfx` será extraída em memória (`cryptography.hazmat.primitives.serialization.pkcs12`) apenas durante o handshake TLS/mTLS com o Gateway da Dataprev, sem gravar chaves abertas em disco permanente.
* **Alerta de Certificado:** Se uma empresa estiver com certificado vencido, sem certificado ou com erro de senha, o sistema **não aborta as demais empresas** — ele conclui a busca das empresas válidas e exibe um aviso claro no topo indicando qual empresa falhou e o motivo.

### 4.2 Modelagem de Dados (Frappe DocTypes em `hrms_secullum_brasil/apuracao/doctype/`)

#### 1. `remessa_consignado` (DocType Mestre — Histórico de Consultas por Competência)
Guarda a sincronização realizada pelo RH para auditoria (saber quando foi consultado e por quem) e evita ter que consultar o governo repetidas vezes ao reimprimir o PDF.
* `competencia` (`Data`, obrigatório, formato `YYYY-MM`, ex: `2026-12`)
* `data_hora_consulta` (`Datetime`, preenchido automaticamente)
* `consultado_por` (`Link -> User`)
* `origem_dados` (`Select`: `API Certificado Digital` | `Arquivo Portal Emprega Brasil`)
* `qtd_empresas_consultadas` (`Int`)
* `qtd_contratos` (`Int`)
* `valor_total_competencia` (`Currency`)
* `log_execucao` (`Long Text` — registra sucesso/erros por CNPJ)

#### 2. `item_consignado_colaborador` (DocType / Tabela de Contratos da Competência)
Armazena cada linha de empréstimo retornada para aquela competência. Chave de unicidade lógica: `(competencia, cpf, numero_contrato)`.
* `remessa` (`Link -> Remessa Consignado`)
* `competencia` (`Data`, indexado, `YYYY-MM`)
* `empresa` (`Link -> Company`, resolvido pelo CNPJ do estabelecimento ou vínculo ativo do `Employee`)
* `cnpj_estabelecimento` (`Data`, 14 dígitos)
* `colaborador` (`Link -> Employee`, opcional — preenchido automaticamente via match de CPF/Matrícula)
* `nome_colaborador` (`Data`, obrigatório — prioriza nome do cadastro `Employee`; se não achar, usa o nome vindo da API e marca badge `"Não encontrado no cadastro"`)
* `cpf` (`Data`, 11 dígitos, indexado)
* `matricula_esocial` (`Data`)
* `codigo_banco` (`Data`, 3 dígitos COMPE — ex: `104`)
* `nome_banco` (`Data` — resolvido por dicionário COMPE oficial do Banco Central + retorno API)
* `numero_contrato` (`Data` — `nrDoc`)
* `numero_parcela` (`Int`)
* `total_parcelas` (`Int`)
* `valor_parcela` (`Currency`, obrigatório)
* `observacao_rh` (`Small Text`, editável opcionalmente pelo RH — ex: *"Funcionário em férias"* ou *"Rescisão em andamento"* para alertar a contabilidade na impressão).

---

### 4.3 Backend Python (`hrms_secullum_brasil/apuracao/consignados.py`)

Endpoints `@frappe.whitelist()` expostos para o Frontend Vue:

1. `listar_consignados(competencia: str, empresa: str | None = None, busca: str | None = None)`
   * Retorna os registros salvos da competência filtrados por empresa/texto, totalizadores (Total em R$, Total de Funcionários com Consignado, Total de Contratos, Última Sincronização) e status dos certificados das empresas.
2. `sincronizar_consignados_certificado(competencia: str, empresas: list[str] | None = None)`
   * Valida janela operacional da Dataprev (06:00 às 22:00 BRT; se fora do horário, informa mensagem amigável).
   * Agrupa as empresas solicitadas por raiz de CNPJ, carrega o `.pfx` cadastrado de cada uma, autentica no Gateway Crédito do Trabalhador da Dataprev (`Manual Técnico para Empregadores`), faz *upsert* dos contratos da competência (removendo contratos que deixaram de vir no arquivo oficial por quitação/portabilidade) e vincula ao `Employee` pelo CPF.
   * Retorna resumo imediato: `{"sucesso": [...], "falhas": [...], "total_contratos": N, "valor_total": X}`.
3. `importar_arquivo_emprega_brasil(competencia: str, arquivo_url: str)`
   * Lê arquivos `.json` ou `.csv` (leiautes oficiais v1.0 a v1.4+ do Portal Emprega Brasil), normaliza os campos e grava na mesma estrutura de `Item Consignado Colaborador`.
4. `salvar_observacao_item(item_name: str, observacao: str)`
   * Permite ao RH anotar um recado rápido em uma linha específica antes de imprimir para a contabilidade (ex: *"Desligado dia 18/12"*).
5. `gerar_pdf_contabilidade(competencia: str, empresa: str | None = None)`
   * Renderiza HTML limpo (seguindo o padrão de `PRD-relatorios-pdf.md`) e entrega o PDF pronto para impressão ou envio por WhatsApp/E-mail ao contador.
6. `exportar_csv_contabilidade(competencia: str, empresa: str | None = None)`
   * Gera planilha CSV/Excel com codificação UTF-8 BOM (`;`), pronta para abrir direto no Excel ou importar no sistema contábil (Domínio, Alterdata, Contmatic, Senior, TOTVS).

---

### 4.4 Frontend Vue 3 (`frontend/src/pages/Consignados.vue`)

Seguindo o Design System do projeto (`Layout.vue`, `Bloco.vue`, `CardNumero.vue`, `BadgeStatus.vue`, `tokens.css`), a página será adicionada ao menu lateral na seção de **Folha / Fechamento** (ao lado de `Conferência Folha`):

#### Estrutura Visual da Tela
1. **Cabeçalho de Ação Rápida:**
   * Seletor de **Competência** (Mês/Ano — padrão: mês atual).
   * Seletor de **Empresa** (`Todas as Empresas` ou empresa específica).
   * Campo de busca rápida por Nome, CPF ou Banco.
   * Botão Primário em destaque: **`Buscar Consignados (Certificado Digital)`** (com spinner e feedback por empresa).
   * Menu/Botão Secundário: **`Importar Arquivo (.json/.csv)`**.
   * Botões de Saída (habilitados assim que houver dados): **`Imprimir PDF p/ Contabilidade`** e **`Baixar Planilha (Excel/CSV)`**.

2. **Cards de Resumo (`CardNumero.vue`):**
   * **Total a Descontar no Mês:** `R$ 14.850,40`
   * **Colaboradores com Consignado:** `23 colaboradores`
   * **Total de Contratos Ativos:** `27 contratos` (destaca automaticamente quando 1 colaborador tem 2+ empréstimos)
   * **Última Atualização:** `23/12/2026 às 10:15 (via Certificado Digital)`

3. **Banner Informativo de Calendário Oficial:**
   * Caso o RH consulte **antes do dia 21** do mês, exibe um aviso discreto amarelo: *"Atenção: O lote oficial fechado do Crédito do Trabalhador é disponibilizado pelo MTE/Dataprev a partir do dia 21 de cada mês. Consultas feitas antes do dia 21 podem não refletir contratos averbados nos últimos dias."*

4. **Tabela Agrupada por Empresa:**
   * Cabeçalho de cada grupo mostra: **Razão Social — CNPJ** | Quantidade de contratos daquela empresa | **Subtotal da Empresa (R$)**.
   * Colunas da tabela:
     * **Colaborador** (Nome clicável para abrir `Colaborador.vue` + badge `"2 contratos"` caso possua mais de um empréstimo no mês)
     * **CPF** (`000.000.000-00`)
     * **Matrícula**
     * **Banco** (`104 - Caixa Econômica Federal`)
     * **Nº Contrato** (com botão copiar rápido)
     * **Parcela** (`03/24`)
     * **Valor a Descontar** (alinhado à direita, em negrito, ex: `R$ 412,50`)
     * **Obs. p/ Contabilidade** (ícone de lápis rápido caso o RH queira adicionar observação)

---

## 5. Leiaute do Relatório Impresso (PDF) para a Contabilidade

O PDF foi desenhado para que o operador do escritório contábil bata o olho e lance na folha sem dúvidas, com **quebra de página opcional por empresa** (ideal quando empresas diferentes do grupo são atendidas por analistas diferentes na contabilidade):

```text
================================================================================
RELAÇÃO MENSAL DE EMPRÉSTIMOS CONSIGNADOS (CRÉDITO DO TRABALHADOR - RUBRICA 9253)
Competência de Desconto: 12/2026
Extraído em: 23/12/2026 às 10:25 | Fonte: Base Oficial MTE/Dataprev (e-CNPJ)
================================================================================

EMPRESA: ACADEMIA UNIDADE CENTRO LTDA — CNPJ: 12.345.678/0001-90
--------------------------------------------------------------------------------
COLABORADOR            CPF             MATRÍCULA   BANCO (IF)   Nº CONTRATO     PARC.     VALOR (R$)
--------------------------------------------------------------------------------
ANA PAULA SOUZA        123.456.789-00  000142      104 - CAIXA  88492019283     04/24      R$ 350,00
CARLOS EDUARDO LIMA    234.567.890-11  000089      001 - BB     99102384711     02/12      R$ 520,00
CARLOS EDUARDO LIMA    234.567.890-11  000089      260 - NUBANK 44019283744     01/18      R$ 210,50
  ↳ [!] Colaborador possui 2 contratos ativos nesta competência (Total: R$ 730,50)
MARCOS VINICIUS REIS   345.678.901-22  000201      237 - BRAD.  77382910023     06/36      R$ 480,00
  ↳ Obs. RH: Gozo de férias de 10/12 a 29/12.
--------------------------------------------------------------------------------
SUBTOTAL EMPRESA (3 colaboradores / 4 contratos):                                        R$ 1.560,50


================================================================================
RESUMO GERAL DO GRUPO (COMPETÊNCIA 12/2026)
Total de Empresas com Descontos: 04 | Total Contratos: 27 | TOTAL GERAL: R$ 14.850,40
================================================================================
Observação Técnica à Contabilidade:
Valores nominais oficiais extraídos da plataforma Crédito do Trabalhador (Portaria MTE nº 435/2025).
Cabe ao processamento da folha aplicar o limite legal de 35% da remuneração disponível e escriturar
no eSocial sob natureza de rubrica 9253 informando tpDesc=1, instFinanc (Banco) e nrDoc (Nº Contrato).

_______________________________                  _______________________________
      Responsável RH (Envio)                         Recebido Contabilidade
```

---

## 6. Regras de Negócio e Tratamento de Casos Especiais

1. **Múltiplos Contratos para o Mesmo Funcionário:**  
   É comum um trabalhador ter 2 ou mais empréstimos consignados em bancos diferentes (ou no mesmo banco). O sistema **nunca deve somar e fundir os contratos numa linha só**, pois a contabilidade é obrigada pelo eSocial a lançar cada número de contrato (`nrDoc`) e código de banco (`instFinanc`) separadamente. O relatório lista uma linha por contrato e exibe um sub-aviso visual somando o total daquele CPF apenas para facilitar a conferência.
2. **CPF Retornado pelo Governo que Não Está Cadastrado no Sistema:**  
   Se a API da Dataprev retornar um CPF vinculado ao CNPJ da empresa (por exemplo, um funcionário recém-admitido ou de setor administrativo que não bate ponto no Secullum), o sistema **não descarta a linha**: exibe normalmente no relatório com o nome/CPF vindos do governo e coloca uma tag discreta `"Sem cadastro no Ponto"` para o RH ciência, garantindo que nenhum desconto deixe de ir para a contabilidade.
3. **Atualização / Reconsulta na Mesma Competência (Idempotência):**  
   Se o RH consultar no dia 18 (prévia) e consultar novamente no dia 22 (fechamento oficial), a nova sincronização atualiza os valores da competência, preserva eventuais `observacao_rh` já digitadas para o mesmo `(competencia, cpf, numero_contrato)` e remove contratos que foram quitados/portados antes do fechamento do lote oficial.
4. **Empresa Sem Nenhum Consignado no Mês:**  
   Se o certificado digital autenticar com sucesso e a Dataprev retornar lista vazia (`[]`), o sistema registra no log `"Empresa X: Consulta realizada com sucesso — 0 empréstimos consignados para desconto neste mês"`, dando segurança ao RH de que aquela empresa realmente não tem nada a descontar (diferente de uma empresa que ainda não foi consultada).
5. **Permissões de Acesso (`docs/permissoes.md`):**  
   Dados de empréstimo pessoal são sensíveis (LGPD). Apenas usuários com perfil **RH / Gestor de DP / Administrador** terão acesso à rota `/consignados` e aos endpoints de listagem e impressão. Gestores de unidade/loja não visualizam valores de empréstimos dos funcionários.

---

## 7. Plano de Implementação em Fases (Checklist)

- [ ] **Etapa 1 — Conector de Certificados Digitais e DocTypes:**
  - Mapear leitura unificada dos certificados `.pfx` + senha já anexados às empresas (`Company`).
  - Criar os DocTypes `Remessa Consignado` e `Item Consignado Colaborador`.
- [ ] **Etapa 2 — Serviço de Busca Dataprev + Importador de Contingência:**
  - Implementar `hrms_secullum_brasil/apuracao/consignados.py` com autenticação por certificado ICP-Brasil no Gateway da Dataprev (homologação/produção configurável) e parser dos arquivos `.json` / `.csv` do Portal Emprega Brasil.
  - Criar dicionário completo dos códigos bancários COMPE (3 dígitos) e vínculo automático com `Employee` por CPF.
- [ ] **Etapa 3 — Gerador de PDF e Planilha para Contabilidade:**
  - Criar template de impressão A4 agrupado por empresa com opção de quebra de página por CNPJ e exportador CSV/Excel.
- [ ] **Etapa 4 — Tela Vue 3 (`Consignados.vue`) e Navegação:**
  - Criar página `frontend/src/pages/Consignados.vue`, registrar rota `/consignados` em `frontend/src/router.js` e adicionar item no menu lateral de `Layout.vue` restrito ao perfil RH.
- [ ] **Etapa 5 — Testes Automatizados:**
  - Testes unitários Python simulando payload da Dataprev (múltiplos contratos por CPF, matriz + filiais, certificado expirado) e teste E2E Playwright (`frontend/tests/e2e/consignados.spec.js`) validando busca, filtro por empresa e disparo de impressão PDF.