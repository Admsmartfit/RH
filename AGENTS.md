# AGENTS.md — regras permanentes do projeto

Leia este arquivo e `docs/PROGRESS.md` no início de **cada** etapa. A especificação completa está em `docs/PRD.md`.

## Regras gerais (PRD, Seção 11)

- Nunca altere o core do Frappe/HRMS. Tudo no app hrms_secullum_brasil.
- Regras de cálculo ficam em hrms_secullum_brasil/engine/ (Python puro, sem import frappe).
- Todo cálculo novo vem com testes unitários (pytest) com casos da Seção 12 do PRD.
- Tempos em minutos inteiros; dinheiro em Decimal com ROUND_HALF_UP no final.
- Custom Fields e Roles como fixtures. Nada de Server Script.
- Ao terminar a etapa: rodar testes, atualizar docs/PROGRESS.md e listar pendências.
- Se uma regra do PRD estiver ambígua, pare e pergunte em vez de inventar.

## Versão alvo

- **Frappe Framework v16 + ERPNext v16 + HRMS v16** (branch `version-16`) desde 20/10/2026, Python 3.14 e Node 24
  (CI: Python 3.14 e 3.12 para o engine puro; Node 24 para o frontend). Decisão e motivo em `docs/PROGRESS.md`.
- Fixada em `pyproject.toml` (`[tool.bench.frappe-dependencies]`). Mudar de versão exige decisão registrada em
  `docs/PROGRESS.md`.
- Bench de desenvolvimento em `/workspace/frappe-bench-16` (o v15 antigo, em `/workspace/frappe-bench`, só como volta
  de segurança). O app **payments** fica instalado **só no site de testes** (o ERPNext v16 depende dele para montar os
  registros de teste). O visual do Desk é o app **swift_theme** (só no site de operação).
- **Diferenças do v16 que já pegaram o projeto:** funções SQL em `fields` de `get_all`/`get_list`/`get_value` só no
  formato de dicionário (`{"COUNT": "*", "as": "total"}`, `{"SUM": "campo", "as": "campo"}`; não há COUNT DISTINCT:
  busque os distintos com `distinct=True` e conte); a conta "Payroll Payable" precisa do tipo "Payable"; o aviso de
  teste é `frappe.in_test` (não só `frappe.flags.in_test`), e o `bench execute` não deixa ligá-lo — preparações de
  teste do HRMS rodam pelo `bench console` (`utils/site_testes.py`); a política de senha vem ligada.

## Produção e atualização — docs/manual_instalacao_servidor.md

- Servidor Linux com Docker (`deploy/`): `docker-compose.yml` (versão ENXUTA, marcas `ENXUTO`), `instalar.sh` e o
  atualizador (`deploy/atualizador/`: `atualizar.sh` + systemd `ponto-atualizador.path`). A imagem é montada pelo
  GitHub Actions (`.github/workflows/imagem.yml`) **só a partir de tags `v...`** e publicada em
  `ghcr.io/admsmartfit/rh`; o painel `/ponto` é montado no build (`package.json` da raiz).
- O botão é a tela **Atualizacao do Sistema** (Single, só System Manager; `utils/atualizacao.py`): verifica as tags
  (`integrations/github/versoes.py`) e só grava `/controle/pedido.json`. Backup, troca, migração e volta automática
  são do `atualizar.sh`. A versão instalada vem de `PONTO_VERSAO` (sem ela = "desenvolvimento", sem atualizador).
- Repositório **público**: nunca senha, token ou `.env` no código.

## Estrutura (PRD, Seção 3.2)

| Camada | Pasta | Tipo |
|---|---|---|
| 1 | `hrms_secullum_brasil/integrations/secullum/` | Pacote Python puro (cliente HTTP, auth, retries, mock, mapeamento) — **sem** frappe |
| 2 | `hrms_secullum_brasil/ingestion/` | Módulo Frappe `Ingestion` |
| 3 | `hrms_secullum_brasil/engine/` | Pacote Python puro — **sem** frappe/erpnext/hrms |
| 4 | `hrms_secullum_brasil/apuracao/` | Módulo Frappe `Apuracao` |
| 5 | `hrms_secullum_brasil/payroll_handoff/` | Módulo Frappe `Payroll Handoff` |
| 6 | `hrms_secullum_brasil/reports/` | Módulo Frappe `Reports` |
| — | `hrms_secullum_brasil/configuracao_ponto/` | Módulo Frappe `Configuracao Ponto`: regras com vigência (CCT, Perfil de Jornada) e hooks de Employee |
| — | `frontend/` | App Vue 3 + frappe-ui do painel `/ponto` (só tela; build em `public/frontend` e `www/ponto.html`) |

- `integrations` **não** é módulo Frappe: o nome de Module Def `Integrations` já existe no core do Frappe. DocTypes da integração (`Configuracao Secullum`, `Secullum Sync Log`) ficam no módulo `Ingestion`; o código do cliente fica em `integrations/secullum/`.
- Novos módulos Frappe: adicionar em `modules.txt` e criar a pasta com o nome "scrubbed" (minúsculas, `_`).
- `engine/` importa apenas a biblioteca padrão; `integrations/` importa só a biblioteca padrão, `requests` e o engine. O teste `engine/tests/test_isolamento.py` falha se qualquer um dos dois importar `frappe|erpnext|hrms`.
- O código Frappe da integração (fábrica do cliente, Sync Log, jobs) fica em `ingestion/` (`secullum.py`, `sync_colaboradores.py`).

## Padrões estabelecidos

- **Controllers Frappe são adaptadores finos:** convertem o documento em dataclasses/valores, chamam funções do engine e transformam `erros_*` em `frappe.throw` e `avisos_*` em `frappe.msgprint(indicator="orange")`.
- **Defaults legais** vivem em `engine/defaults_legais.py`. O `default` de cada campo no JSON do DocType deve repetir o valor; `engine/tests/test_defaults_legais.py` falha se divergirem.
- **Regras com vigência:** usar `configuracao_ponto/regras.py` (`validar_sem_sobreposicao`, `get_regra_vigente`, `get_perfil_vigente`). Nunca resolver vigência com SQL ad hoc.
- **Classe do controller:** nome do DocType sem espaços, preservando maiúsculas/minúsculas (`Perfil de Jornada` → `PerfildeJornada`).
- **API Secullum:** referência em `docs/secullum_api.md`. Toda chamada passa por `SecullumClient`; nunca use `requests` direto fora dos clientes de `integrations/` (`secullum/client.py`, `feriados/client.py`). Testes Frappe usam o modo mock (`Configuracao Secullum.modo_mock`).
- **Trava da batida do relógio** (`apuracao/batida_relogio.py`): desconsiderar batida feita pelo colaborador num
  aparelho exige `Tratamento de Ponto.confirmou_apagar_relogio` (a tela pergunta duas vezes); todo caminho novo que
  tire batida passa `confirmar_relogio`. Envio ao Secullum nunca apaga horário sem tratamento do programa
  (`envio_cartao._sem_apagar_sem_tratamento`, `s.sem_apagar_batida`).
- **Marcação original (`Secullum Checkin Raw`) é imutável:** nunca use `doc.save()`/`delete_doc` nela. Só `ingestion/coleta_batidas.py` muda os campos de controle (status, substituição, espelho) via `frappe.db.set_value`. Correções do RH vão para Tratamento de Ponto (Etapa 5).
- **Competência da folha:** o período de uma competência vem sempre de `apuracao/competencia.py` (`periodo`,
  `resolver`; regra pura em `engine/competencia.py`), pelo `Company.dia_fechamento_folha` (25 = de 26 a 25; a
  competência leva o nome do mês em que termina; vazio/0 = mês cheio). Nunca `calendar.monthrange` para o que vai à
  folha. Escala e planejamento continuam por mês do calendário.
- **Período fechado:** consulte `apuracao/periodos.py` (`periodo_fechado`, `fechado_ate`) antes de alterar qualquer dado de ponto de um dia.
- **Mudou o dado de um dia → `apuracao/reapuracao.py:marcar_para_reapuracao`.**
- **Campos `Time`:** o Frappe (v15 e v16) grava a hora atual em todo campo Time vazio de documento novo criado no servidor (inclusive sobre o `default`). Todo DocType com campo Time deve chamar `configuracao_ponto/horarios.py:descartar_hora_automatica` no `before_validate`.
- **Testes Frappe:** rode no ambiente `docker/` (`cd /workspace/frappe-bench-16 && bench --site testes.localhost run-tests --app hrms_secullum_brasil`). Em testes que fazem `patch` de `frappe.enqueue`, filtre as chamadas pelo método do app (o Frappe também enfileira).
- **Motor de apuração:** entrada única `engine.models.EntradaDia` → `engine.apuracao_dia.apurar_dia` → `ResultadoDia`. Regras da CCT chegam em `RegraApuracao`; nunca leia DocType dentro do engine. Todo tipo de inconsistência emitido pelo engine deve existir no Select de Inconsistencia de Ponto (há teste).
- **Código do WhatsApp** (RH, 03/12/2026): 4 dígitos, 15 min, no máximo 5 erros (`utils/sem_login.gerar_codigo`,
  `conferir_codigo`, `zerar_erros`); todo código novo passa por eles.
- **Dia não reconhecido no termo** vira o resumo do RH `termo_nao_reconhecido` no quadro de tarefas.
- **Dia em andamento** (RH, 13/11/2026): o dia de hoje (ou futuro) é apurado, mas **não abre inconsistência de
  ponto** (`servico.dia_em_andamento`); elas nascem quando o dia é reapurado depois de terminar
  (`marcar_dia_anterior` de madrugada ou a coleta seguinte).
- **Apuração no Frappe:** sempre via `apuracao/servico.py:reapurar_dia` (ou a fila `Reapuracao Pendente`); nunca grave `Apuracao Diaria` direto. Novas fontes de dados entram em `apuracao/adaptador.py:montar_entrada`.
- **Visibilidade:** DocTypes com campo `employee` usados por gestores/colaboradores devem entrar em `permission_query_conditions` e `has_permission` (`apuracao/permissoes.py`).
- **Gestor da unidade:** um cadastro por empresa (Configuracao Apuracao, tabela `termo_destinatarios`: colaborador ou
  usuário que não é funcionário). `ve_ponto` = vê e trata o ponto de todos da empresa e ganha o papel Gestor Ponto;
  `recebe_avisos` = WhatsApp do gestor; `recebe_email`/`recebe_whatsapp` = termo. Quem é o gestor de um colaborador
  vem sempre de `configuracao_ponto/gestores.py` (`usuarios_gestores`, `contatos_de_aviso`, `empresas_do_gestor`);
  sem ninguém na unidade vale o Reporta a. Não leia `reports_to` direto para achar o gestor. **Gerente geral**
  (RH, 16/12/2026): linha com `todas_unidades` vale para todas as empresas e soma ao gestor local ou ao Reporta a
  (`gestores.e_geral`, `linhas(..., gerais=False)` para "a unidade tem gestor").
- **Perfis de acesso** (RH, 16/12/2026): tela `/ponto/acessos` (`utils/perfis_acesso.py`, regra pura em
  `engine/perfis_acesso.py`): RH (RH Ponto + RH Saúde), Gerente de unidade e Gerente geral (Gestor Ponto + linha na
  tabela de gestores) e **Sócio** (RH Ponto para ler + papel `Sócio`). O sócio é **somente leitura**:
  `utils/acesso.travar_socio` (before_request) e `travar_socio_na_fila` (before_job) põem o banco em READ ONLY, e o
  `has_permission` "*" nega escrita. Endpoint novo que grava não precisa de nada a mais (o banco recusa), mas não
  mande nada para fora (WhatsApp, Secullum) antes de gravar no banco.
- **Banco de horas:** saldo e status vêm sempre de `apuracao/banco_horas.py:recalcular_colaborador` (engine FIFO); não edite `saldo`/`status` de Banco de Horas Movimento à mão. Lançamentos nascem só da apuração; liquidação só pelo Fechamento Banco de Horas.
- **Dados de saúde (LGPD):** CID e anexos de atestado ficam em permlevel 1 (RH Saúde). Nunca copie o CID para outro DocType sem permlevel 1 (ex.: Leave Application, Inconsistência, notificações).
- **Folha:** valores só pelo `engine/valoracao.py` e Additional Salary só pelo Fechamento de Ponto (`payroll_handoff/fechamento.py`). Período fechado = `Company.ponto_fechado_ate`, mantido por `atualizar_trava`; regras com vigência chamam `validar_edicao_em_periodo_fechado` no `validate`.
- **Testes que usam rotinas do HRMS** (Payroll Entry, `get_payroll_entry`) podem fazer `frappe.db.commit()`: neutralize com `patch.object(frappe.db, "commit")`.
- **Desempenho / modo lote** (`apuracao/lote.py`): leituras repetidas por dia (Employee, perfil/CCT vigentes, feriados, configurações) passam por `lote.memo`/`lote.documento`/`lote.valor_single`, que só fazem cache dentro de `modo_lote()` (fila de reapuração). Fora dele tudo é lido na hora. Efeitos por semana/colaborador (DSR, recálculo do banco) usam `adiar_semana`/`adiar_banco` e são concluídos em `servico._concluir_colaborador`. Nova leitura no caminho de `reapurar_dia` → memoize ou pré-carregue na `janela()`; meça com `utils/carga.py` (meta: 500 × 31 em < 5 min). Consulta frequente nova numa tabela grande → índice composto
  no `on_doctype_update` do controller (padrão da auditoria de 02/11/2026, `docs/auditoria-2026-11.md`); nada de
  consulta ao banco por dia/colaborador dentro de laço quando dá para ler o período de uma vez.
- **Parâmetros do cargo** (piso, noturno, banco padrão) vêm de `configuracao_ponto/cargo.py`; participação no banco é sempre por data (`banco_horas.participa(employee, data)`, que respeita `banco_horas_desde`).
- **Jornada do dia:** sempre por `configuracao_ponto/escala.py:dia_da_escala` (Escala Mensal com as trocas, senão o perfil). Troca de Escala nunca é lida na apuração: ao ser aprovada, ela grava na Escala Mensal.
- **Erros operacionais** (sync, coleta) viram `Inconsistencia de Ponto` via `apuracao/inconsistencias.py`; jobs não devem levantar exceção por erro de negócio.

## Importação do Secullum — docs/PRD-importacao-secullum.md

- **Origem dos cadastros = Secullum** (`Configuracao Secullum.origem_cadastros`, vazio vale Secullum): nada é enviado ao Secullum (`ingestion/secullum.py:envio_ligado`) e os campos de `CAMPOS_DO_SECULLUM` ficam somente leitura no Employee; só a importação (`frappe.flags.importacao_secullum`) os grava.
- **Mapeamento puro** (Secullum → valores do programa) fica em `integrations/secullum/importacao.py` (pytest, sem frappe); a gravação em `ingestion/importacao_secullum.py` (`ImportacaoSecullum`, um método `_passo_<nome>` por passo de `PASSOS`).
- **Toda importação é idempotente e tem log:** upsert pela chave do Secullum (Id do vínculo, CNPJ, número do horário...), só grava o que mudou, um savepoint por registro (erro desfaz só ele) e uma linha no `Log de Importacao Secullum` por registro; `simular=True` não grava nada.
- O que o RH ajusta depois de importado (efeito da justificativa, tipo de remuneração, CCT, banco, chefe, cópia `-H` do perfil, histórico de horário) **não é sobrescrito** pela importação seguinte.
- **Perfil na data:** a troca de horário vai para o Histórico de horário do colaborador (`historico_perfil_jornada`); a apuração usa `regras.perfil_na_data` (via `get_perfil_vigente`), nunca só o `perfil_jornada` do cadastro.
- **Mudança que afeta dias já apurados** (afastamento, demissão, histórico) → `importacao_secullum.reapurar_dias_apurados` (respeita período fechado; o fechado vira inconsistência). Dia fora do contrato perde a apuração em `servico.reapurar_dia`.
- **Conferência com o Secullum** (`ingestion/conferencia_secullum.py`, regras puras em `engine/conferencia_secullum.py`):
  a coleta de hora em hora relê só `dias_reprocessamento`; de madrugada, a cada `conferencia_intervalo_dias` (3), o
  período aberto inteiro é relido (batidas, cartão, afastamentos). Mudança em dia antigo vira a pendência
  `alteracao_retroativa_secullum` (`ingestion/retroativas.py`; a primeira carga de um dia não conta). O Fechamento de
  Ponto só é concluído com a conferência recente do período (`bloqueios_do_fechamento`): botão "Conferir com o Secullum".
- **Cartão do Secullum** (`Cartao Secullum Dia`, rota GET Batidas): folga, neutro e justificativas lançadas no Secullum valem na apuração via `engine/cartao.py` em `adaptador.montar_entrada`; é lido junto com as batidas (carga e coleta).
- Nada de dados reais de pessoas no repositório: amostras só anonimizadas (`integrations/secullum/anonimizar.py`, `fixtures/reais/`); credenciais só no campo Password da Configuracao Secullum.

## Sincronização programa → Secullum — docs/PRD-sincronizacao-secullum.md

- O Secullum é o sistema oficial (batida, cartão, espelho, totais). O programa envia o que a API aceita **só pela
  fila** `Envio Secullum` (`ingestion/sincronizacao.py:agendar`); o que enviar fica puro em
  `integrations/secullum/sincronizacao.py` (operações, catálogo de casos, `LICENCAS`). Quando enviar:
  `ingestion/envios_secullum.py` (folgas da escala, licenças como afastamento, estrutura).
- **O programa nunca cria nem altera justificativas no Secullum** (RH, 27/11/2026): só usa as que já existem lá
  (`sincronizacao.LICENCAS`; teste contra `fixtures/reais/justificativas.json`). Toda licença (atestado de 1 dia ou
  mais, férias, licenças) vai como **afastamento** (`FuncionariosAfastamentos`, abona o dia inteiro). Cadastro de
  justificativas, licença do dia e AT/FT do horista ficam em `DESATIVADOS`. Abono de horas (Tratamento "Abono
  parcial", declaração de comparecimento) viram **Tarefa Secullum de Ajuste parcial** (a pausa paga não: vai só na folha)
  (`ingestion/ajuste_parcial.py`: bloqueia o fechamento da empresa do colaborador; "Marquei como feita" relê a coluna
  Ajuste do GET Batidas). A API não tem a rota do Ajuste parcial.
- Toda trava por tipo: Bloqueado → Teste (só quem tem `Caso de Teste Secullum` aberto) → Ligado (empresas liberadas);
  Ligado só com os casos obrigatórios aprovados (`validar_travas`). "Suspender todos os envios" vence tudo.
- Nunca cobrir batida original: justificativa em dia com batida é cancelada. Depois de enviar, relê o Secullum
  (Confirmado/Divergente). Falha vira Erro + pendência; nunca desfaz o programa.
- O que a API não altera (horários, feriados, opções de cálculo, banco) vira `Tarefa Secullum` com passo a passo,
  bloqueia o fechamento e é conferida pelo `GET` (`ingestion/auditoria_secullum.py`, regra pura em
  `integrations/secullum/auditoria_horarios.py`). Nunca chame rotas de escrita do Secullum fora desses módulos e do
  `envio_cartao`/`jornada_assinatura`.

## Painel de ponto (/ponto) — docs/PRD-frontend.md

- O painel `/ponto` (`frontend/`, Vue 3 + frappe-ui) é só leitura e atalho para ações que já existem (`apuracao/acoes.py`, submit/delete padrão do Frappe). Regra de negócio nunca fica no `frontend/`; números, segmentos da linha do tempo e posições vêm do servidor (`engine/painel.py`).
- Endpoints do painel ficam em `apuracao/painel.py`, sempre via `frappe.get_list` e filtrados por `employees_visiveis`, sem campos de `permlevel` 1 (nunca CID); PIS/CPF mascarados para quem não é RH Ponto (D-5).
- Cadastros e regras continuam no Desk; não criar formulário de cadastro no `frontend/`. Exceção (RH, 11/11/2026): o
  **turno padrão** é criado, alterado e excluído no balão da tela Escalas (`BalaoTurno.vue` →
  `configuracao_ponto/turnos.py`: `dados_turno`, `salvar_turno`, `excluir_turno`; permissões do DocType; em uso só
  fica inativo).
- **Entrada** (`utils/acesso.py`): todo usuário do painel entra no /ponto (e o `/` redireciona); só RH Ponto e
  System Manager abrem o Desk (`barrar_desk`). Tela nova só para admin usa
  `sessao.admin`; link para o Desk só com `sessao.pode_abrir_desk`.
- Novo tipo de inconsistência ou status de apuração entra também no `BadgeStatus` (`frontend/src/components/BadgeStatus.vue`) e nos nomes/grupos da central (`frontend/src/utils/inconsistencias.js`).
- Antes de concluir mudança no `frontend/`: `yarn lint` e `yarn build` (e, no ambiente `docker/` com o `bench start` ligado, `yarn test:e2e`), além do que este arquivo já pede.

## WhatsApp do dia seguinte — docs/PRD-whatsapp-dia-seguinte.md

- Regra pura em `engine/dia_seguinte.py` (filtros de segurança `bloqueio`, textos por tipo, liberação gradual,
  prazo de resposta); Frappe em `apuracao/dia_seguinte.py` (rodada `processar`, fila, descarte, página
  `/ponto/resposta`, aprovação, escalonamento). Nunca envie o D+1 por fora dele: toda mensagem passa pelos filtros
  e, com a regra em teste, pela fila do RH; mensagem barrada fica registrada com o motivo.
- **Telas da resposta por caso** (análise do administrador, 02/12/2026): a ocorrência decide a tela
  (`engine/telas_resposta.py`: `tela_do_dia`, `TELAS`, `rotular` pelo pareamento com a "Duplicada?", `montar_pedido`).
  O colaborador pode informar o horário que faltou, pedir para desconsiderar a duplicada ou mandar documento: tudo
  vira tratamento **aguardando aprovação** (a batida original nunca é apagada); declaração = Abono parcial com
  gestor + RH (`dia_seguinte._falta_validar`); atestado/licença da falta vão "Para o RH" com o documento. Na falta
  não há "Não reconheço"; a interjornada não pede resposta. A recusa exige motivo, pode lançar o horário comprovado
  e avisa o colaborador. Não há "Não reconheço": toda tela tem "Outro" (texto obrigatório, vai "Para o RH"). Pelo
  termo no celular é **só ciência** (RH, 03/12/2026): o colaborador vê data, ocorrência e o que informou em
  cada caso (`texto_da_correcao`), não escolhe nada por dia e pode deixar uma observação ao RH.
- **Texto ao colaborador** (parecer jurídico/DP, 01/12/2026): só o fato do registro + `comunicacao.LINK_PESSOAL`;
  nunca "justificar", "falta" como acusação, efeito na folha ou pedido de horário (`comunicacao.PALAVRAS_PROIBIDAS`,
  há teste).

## Cartão ponto editável — docs/PRD-cartao-ponto.md

- **Correção de ponto é sempre Tratamento de Ponto com motivo**; a tela nunca grava Apuracao Diaria nem altera a
  batida. "O que mudou no cartão → quais tratamentos" fica em `engine/cartao_edicao.py` e a explicação/sugestão por
  tipo de inconsistência em `engine/sugestoes.py` (todo tipo novo do Select precisa de entrada lá; há teste).
- O cartão lê por `apuracao/painel.py:cartao` e grava por `apuracao/acoes.py:salvar_cartao` (lógica em
  `apuracao/cartao_ponto.py`): um savepoint por dia, `frappe.flags.cartao_ponto_lote` para os tratamentos não
  reapurarem sozinhos e uma reapuração por dia no fim.
- **Envio ao Secullum** só pela fila de `ingestion/envio_cartao.py` (`Envio Cartao Secullum`) e só com a trava
  `Configuracao Secullum.envio_correcoes` permitindo; nunca chame `CartaoPonto/*` fora dela. O mapeamento
  (colunas Entrada1..Saida5) é puro, em `integrations/secullum/edicao_cartao.py`. Falha no envio nunca desfaz a
  correção do programa (vira a inconsistência `envio_cartao_secullum`). A batida que fica no dia nunca é apagada e
  recriada no Secullum (perderia a origem): muda de coluna por `CartaoPonto/Troca`. Tratamento do gestor só é enviado no submit.
- A inclusão do programa e a batida que volta do Secullum no mesmo minuto contam uma vez (`adaptador.marcacoes`).
- **Ausências pelo cartão** (falta justificada, atestado, férias/licença/afastamento): regra pura em
  `engine/lancamentos.py`, gravação só por `apuracao/lancamentos.py` (`acoes.lancar_ausencia`). Falta justificada
  não abona (o dia segue com falta) e exige justificativa de efeito Falta. Leave Application criada pelo programa
  passa por `aprovador_da_licenca` e `feriados.garantir_lista_da_empresa`; aprovada/cancelada reapura pelo hook
  `reapurar_licenca`. Licença não remunerada (`is_lwp`, RH 10/11/2026) entra pelo cartão, **não abona**: o dia vai
  para `nao_remunerado` (sem falta, sem inconsistência e sem perder o DSR) e a folha desconta só o dia (rubrica
  LICENCA_NR; horista só a quantidade). Separação em `adaptador.licencas_nao_remuneradas`.
- **Pausa paga por liberalidade** (instrutor, 15 min) é parâmetro do cargo (`cargo.pausa_paga`): só a pausa
  **incluída pelo sistema** (tratamento: WhatsApp, termo, RH; `EntradaDia.marcacoes_incluidas`) é paga, na rubrica
  PAUSA_PAGA, e não é trabalho; a batida no relógio é só trabalho. Pelo WhatsApp, uma pausa por dia
  (`d1.pausas_incluidas`); passar disso + tolerância abre `excesso_jornada_nao_autorizada`, cujo aviso é
  `dia_seguinte.SEMPRE_CONFERIR` (sempre fila manual). No Secullum (RH, 13/11/2026; 27/11/2026): o intervalo vai
  como batida pelo envio do cartão e o +00:15 fica **só na folha** (RH, 22/12/2026: rubrica PAUSA_PAGA, conferência
  no relatório "Pausa Remunerada"), sem tarefa de Ajuste parcial. Não existe a PAUSA15. **Horista com intervalo na
  escala** (cargo com pausa paga): o intervalo feito é pago até o previsto na escala e o limite do cargo
  (`apuracao_dia.intervalo_da_escala`).
- **Nunca "pausa/intervalo pago, remunerado ou por liberalidade" fora do programa** (RH, 13/11/2026): no Secullum
  (motivo da batida, nome da justificativa) e no WhatsApp ao colaborador/prestador. Regra pura em
  `engine/texto_externo.py`: `edicao_cartao.operacoes` troca o motivo pelo neutro (`motivo_para_o_secullum`) e
  `whatsapp.enviar` barra a mensagem (`tem_texto_proibido`). O pagamento fica só na folha (PAUSA_PAGA) e no Ajuste.
- **Instrutor horista** (horista + pausa paga no cargo, RH 09/11/2026): passou de 4h15 (exato) sem intervalo no
  relógio → só `intervalo_nao_marcado_horista` (`apuracao_dia.intervalo_nao_marcado`), sem `intrajornada` nem
  `excesso_jornada_nao_autorizada`, e o intervalo lançado nesse dia **não é pago**. O tipo está em
  `termo_ocorrencias.SO_NO_TERMO`: entra no termo, nunca em `COBRAVEIS` (o instrutor não recebe WhatsApp). O RH
  vê o resumo `intervalo_horista` no quadro de tarefas (sem WhatsApp, 07/12/2026) e lança pelo `acoes.lancar_intervalo` (`apuracao/intervalo_horista.py`, regra pura em
  `engine/intervalo_horista.py`). O aviso mensal do monitoramento também não vai ao instrutor horista
  (`monitoramento_horistas.instrutor_horista`; o gestor continua recebendo, RH 10/11/2026).
- **Jornada fragmentada** (intervalo > 2h permitido) é parâmetro do cargo na CCT (`cargo.jornada_fragmentada`); o
  adaptador combina perfil OU cargo. Lançamento manual da folha só na tabela do Fechamento de Ponto
  (`fechamento.ajustes_manuais`, valor por `engine/valoracao.valor_manual`, somado à rubrica do ponto).

## Tela única do cargo — docs/PRD-cargo.md

- O que vale para todos do cargo (tipo de remuneração, valor, piso, noturno, banco padrão, jornada fragmentada) é
  editado no **Designation** (`configuracao_ponto/cargo_padrao.py`): o tipo vai para todos os ativos, o valor vira
  Atribuição de salário de cada um e os parâmetros vão para a linha do cargo nas CCTs vigentes. A apuração e a folha
  continuam lendo a CCT (`cargo.parametro_do_cargo`) e o salário (`fechamento.salario_vigente`).
- Comparar antes e depois explicitamente: `has_value_changed` num documento carregado com `get_doc` devolve sempre
  "mudou" antes do save.

## Monitoramento de horistas — docs/PRD-monitoramento-horistas.md

- Regra pura em `engine/monitoramento_horista.py` (ocorrência, limite, aviso uma vez por limite, telefone, mensagem);
  job em `apuracao/monitoramento_horistas.py` (Alerta Horista por competência, inconsistência Alta
  `excesso_jornada_horista`, "Ciente"); correção no ponto chama `recontar` (cartão e Tratamento de Ponto).
- O programa **nunca** inclui o intervalo sozinho e não muda os limites legais (240 min, 8h/44h): o intervalo entra
  pelo cartão com o motivo `cartao_ponto.MOTIVO_TERMO`, que exige o anexo do termo.
- WhatsApp só por `apuracao/whatsapp.py` (Notificacao WhatsApp, trava `whatsapp_envio`, horário 8h-20h, pendência
  `whatsapp_nao_enviado`); cliente puro em `integrations/evolution/client.py` (Evolution v2: `number`/`text`).
  Testes usam `frappe.flags.whatsapp_mock`.

## WhatsApp com aceite, modo de teste e auditoria — docs/PRD-whatsapp-aceite-auditoria.md

- **Interruptor** `Configuracao Apuracao.whatsapp_envio` = Desligado / Teste / Ligado. Toda mensagem passa por
  `apuracao/whatsapp.py:enviar`, com as travas nesta ordem: regra em teste (não em Teste), interruptor, **unidade
  liberada**, aceite, celular, ritmo. Regra pura em `engine/whatsapp_envio.py`.
- **Liberação por unidade** (RH, 11/11/2026): em Ligado, a mensagem com regra só sai sozinha nas unidades da tabela
  `whatsapp_unidades_liberadas` (`segura_pela_unidade`); as outras ficam "Aguardando envio manual". A tabela aceita
  **uma unidade nova por gravação** (nunca todas de uma vez). A unidade é `Notificacao WhatsApp.company` (do
  colaborador, do prestador ou passada no `criar`): aviso sem colaborador passa `company=`. Nos testes Frappe,
  `testes_whatsapp.ligar()` libera todas (`todas_unidades=False` para testar a trava).
- **Modo de teste:**
  - vai só ao `whatsapp_numero_teste`, com o cabeçalho `[TESTE]`;
  - situação "Enviada (teste)", sem `id_mensagem`: **nunca conta como aviso**. Filtros de "enviado" usam só
    Enviada/Entregue/Lida;
  - os links ganham `&teste=` (`utils/sem_login.assinar_teste`) e a página mostra a faixa `{{ faixa_teste }}`. O
    hook `recusar_post_de_teste` recusa o POST (menos as prévias de `SO_LEITURA`).
  - Página sem login nova: põe `{{ faixa_teste or "" }}` depois do `<body>`.
- **Ritmo:**
  - `enviar` sem `ignorar_horario` só agenda (`sair_em`, intervalo sorteado);
  - o job de minuto `enviar_na_hora` manda até o limite do dia, com aquecimento do chip;
  - `ignorar_horario=True` = sai já. É só para código de confirmação, envio manual, reenviar e "Enviar teste".
- **Testes Frappe** que enviam WhatsApp chamam `apuracao/testes_whatsapp.ligar()` (sem ritmo e sem exigir aceite).
- **Teste com data fixa** que passa pelo cockpit, pelo convite ou pela publicação da escala congela o relógio com
  `apuracao/testes_relogio.congelar(self, agora)`. Sem isso, ele quebra quando o calendário real passa da data.
- **Aceite:**
  - em Ligado, só o destinatário **Colaborador** precisa de `Employee.whatsapp_situacao` = Aceito (decisão do RH:
    gestores não). Sem aceite a mensagem fica Barrada (`filtro` "sem aceite do WhatsApp"), sem pendência;
  - o aceite só nasce na página `/ponto/whatsapp` (`apuracao/aceite_whatsapp.py`, regra pura em
    `engine/aceite_whatsapp.py`). O registro `Aceite WhatsApp` é imutável;
  - revogar só por `aceite_whatsapp.revogar` (gestor que vê o colaborador ou RH);
  - celular trocado volta o aceite a Pendente (validate do Employee). O programa **não lê** mensagens recebidas.
- **Relatório de auditoria:**
  - regra pura em `engine/auditoria.py` (descrições, ordem, resumo, **nunca CID**: o atestado aparece só como
    "Atestado"); coleta em `reports/auditoria.py`, uma consulta por seção no período;
  - registro `Relatorio de Auditoria` (PDF privado);
  - semanal na segunda às 7h e mensal no `on_submit` do Fechamento de Ponto, em fila. Falha nunca impede o
    fechamento;
  - e-mail só à lista `auditoria_emails`. Fonte nova de alteração do ponto → nova `linha_*` no engine e a consulta no
    `coletar`.

## Simulador de funcionário — docs/PRD-simulador-funcionario.md

- Roteiros (`ROTEIROS`: passos com batidas, ações do sistema e tarefas), datas, CPF fictício e avanço automático em
  `engine/simulador.py`; gravação em `apuracao/simulador.py` (DocType `Simulacao de Funcionario`, só System Manager;
  cron de 5 min `avancar_pendentes`). O simulador bate o ponto, reapura, dispara o D+1 (`dia_seguinte.avisar_dia`) e
  faz o que um job faria (`ACOES`), sempre só para o colaborador simulado; o resto é o fluxo real feito pelo
  participante, conferido em `VERIFICACOES` (`simulador.verificar`). Tarefa ou ação nova entra no catálogo do engine e
  em algum roteiro (há teste: "não exclua nada"). Uma empresa por simulação.
- **Empresa de simulação** (`Company.simulacao`): consulte por `configuracao_ponto/simulacao.py:e_simulacao`. Nada dela
  vai ao Secullum (`sincronizacao.liberado`, `envio_cartao.agendar`, `ajuste_parcial.abrir`); o WhatsApp dela sai como
  Ligado, liberado e na hora (`whatsapp.enviar`), sem mexer no interruptor geral e ainda exigindo o aceite. Rota nova
  de escrita no Secullum ou trava nova de WhatsApp → respeite `e_simulacao`.
- **Cartão ponto no formato do Secullum:** colunas e totais em `engine/cartao_secullum.py`, coleta e PDF em
  `reports/cartao_secullum.py` (`baixar`, RH). Nunca CID: o atestado aparece só como ATESTAD.

## Documentos do prontuário — docs/PRD-documentos-prontuario.md

- Só **RH Ponto** e **System Manager** (`documentos_prontuario.exigir_permissao_documentos_rh` em todo endpoint).
- O RH envia o modelo em .docx; conversão pura em `engine/docx_html.py` (sem python-docx), troca dos espaços em
  branco, validador, extenso e prazo da experiência em `engine/documento_prontuario.py`; contexto e Jinja com sandbox
  em `apuracao/catalogo_variaveis_documento.py`; endpoints em `apuracao/documentos_prontuario.py`.
- **Modelos por cargo** (RH, 15/12/2026): o envio exige o cargo; código `<cargo>_<tipo>`
  (`documento_prontuario.codigo_do_modelo`) e um kit por contrato do cargo (`kits_do_cargo`, `garantir_kits_do_cargo`:
  kit existente só ganha o que falta).
- **Campos do Word** (RH, 15/12/2026): o RH escreve `{{nome_funcionario}}`, `{{salario}}`... no .docx
  (`documento_prontuario.ATALHOS`, traduzidos por `traduzir_atalhos` na importação e no `validate`). Modelo com campos
  `{{ }}` segue o texto do RH: só o espaço em branco que sobrou (XXXX, [..], ___) é trocado; campo curto desconhecido = Inválido.
- **Estado civil é opcional** (RH, 29/12/2026): `documento_prontuario.OPCIONAIS` não barra a emissão; vazio sai sem
  a vírgula sobrando (`limpar_vazios`, no `renderizar`).
- Variável nova entra em `documento_prontuario.CATALOGO` e no `contexto`. Modelo Inválido nunca fica ativo.
- `Documento do Prontuario` nasce só pelo `emitir` (`frappe.flags.emissao_prontuario`), é imutável e nunca apagado
  (só Cancelado com motivo); PDF privado com hash e snapshot. Faltou dado = a emissão inteira é recusada.
- As minutas reais (.docx) nunca vão para o git (repositório público): ficam só no banco.

## Convenções de código

- **Traduções:** o HRMS v16 não traz pt-BR e o ERPNext traz pouco; texto em inglês visível nas cinco áreas é traduzido em `translations/pt-BR.csv` (origem, tradução, contexto), preservando os marcadores `{0}`; `engine/tests/test_traducoes.py` valida o arquivo.
- **Idioma:** interface em pt-BR. Nomes de domínio em português sem acento, como no PRD (`apuracao_dia.py`, `Regra Sindical CCT`, `minutos_atraso`); termos técnicos genéricos em inglês (`client`, `sync`, `retry`, `hash`).
- **Formatação:** ruff (lint + format), indentação com **tabs** (convenção Frappe), linha de 110.
- **Testes:**
  - Engine: `pytest` puro, em `hrms_secullum_brasil/engine/tests/`, roda sem bench. Cobertura do engine ≥ 90%.
  - Integração Frappe: `FrappeTestCase` dentro da pasta de cada DocType, rodados com `bench run-tests`.
- Antes de concluir qualquer mudança: `ruff check .`, `ruff format --check .` e `pytest --cov`.

## Cockpit de escalas e tratamento de inconsistências — docs/PRD-cockpit-escalas.md e docs/PRD-tratamento-inconsistencias.md

- **Horas sem ninguém** na tela Escalas (RH, 11/11/2026): regra pura em `engine/escala_cobertura.py` (funcionamento
  em `FUNCIONAMENTO`, ou o da empresa pelos campos `funcionamento_*` da Company via
  `configuracao_ponto/funcionamento.tabela`, pausa não é furo); `cockpit_escala.mes` devolve `cobertura` por dia (de hoje em diante) e a
  tela só mostra um sinal por dia e o balão.
- **Validação da escala** só no engine: `engine/escala_validacao.py` (quebras, soluções A/B, `ajustar_repouso`),
  `engine/escala_custo.py` (custo previsto; nunca gera verba — DE-3), `engine/escala_equidade.py`,
  `engine/turno_padrao.py`. O Frappe fica em `apuracao/cockpit_escala.py` (mês, validar, rascunho, publicar).
- **Feriado é dia de escala:** fica neutro (em aberto) no cockpit e na Escala do Mês gerada até alguém ser escalado; o
  perfil não vale no feriado. Turno Padrão tem `tipo_dia` (útil/sábado/domingo/feriado; vazio = todos) e os sugeridos
  vêm das batidas (`engine/turno_padrao.sugerir_turnos`, `configuracao_ponto/turnos.sugeridos`).
- **Rascunho → Publicar:** o cockpit grava `Rascunho de Escala`; só `cockpit_escala.publicar` (ou a mudança urgente
  < 48h) escreve na Escala Mensal, registra a `Publicacao de Escala` e chama `whatsapp_escala.avisar_publicacao`.
  A apuração nunca lê rascunho. Turno no dia de repouso move o repouso (`ajustar_repouso`).
- **"Manter" nunca cria verba** (DT-2): no cartão vira o status `Mantida` da Inconsistencia de Ponto
  (`inconsistencias.manter`; a reapuração não reabre; dia "Ressalva"); na escala, a justificativa e o custo previsto
  ficam no dia. O pagamento é sempre o da apuração do ponto real.
- **Regras de WhatsApp têm homologação** (CE-09): regra em teste deixa a mensagem "Aguardando envio manual";
  `whatsapp.enviar_manual` (RH) envia. Retorno de entregue/lida só pelo `whatsapp.webhook_evolution` (token secreto;
  parser puro em `integrations/evolution/webhook.py`), ligado pelo `id_mensagem`.
- **Balão compartilhado:** `Balao.vue` / `PopoverInconsistencia.vue` / `DialogoTexto.vue` servem ao cartão e ao
  cockpit; ações e textos vêm do servidor (`engine/sugestoes.py`, `cockpit_escala.validar`).
- **Horário fixo com assinatura (CE-16):** classificação só em `engine/alteracao_jornada.py`; fluxo em
  `apuracao/jornada_assinatura.py` (o horário só entra no `historico_perfil_jornada` quando todos assinaram e o
  perfil SEC-n igual existe; envio ao Secullum só pela trava `Configuracao Secullum.envio_horarios`, na data de
  início, mandando o cadastro lido com só o `HorarioNumero` trocado). Páginas sem login (`www/disponibilidade`,
  `www/assinar`) abrem só com token HMAC e mostram só os dados do próprio colaborador. O contexto delas vem de `utils/sem_login.preparar` e todo
  POST manda `X-Frappe-CSRF-Token` (navegador logado recusa sem ele).

- **Escala impressa** (RH, 22/12/2026): `engine/escala_impressao.py` (uma semana por página, horário por extenso, FOLGA,
  totais) e `apuracao/escala_impressao.baixar` (PDF, só a escala publicada); botão "Imprimir escala" em `Escalas.vue`.

## Consignados para a contabilidade — docs/prd_consignados_mensais_para_contabilidade.md

- Regra pura em `engine/consignados.py` (leitura da API/arquivo, parcela da competência, avisos, mês anterior, PDF/CSV);
  cliente puro em `integrations/dataprev/` (TLS mútuo com o A1, códigos 412: LF = lista vazia); Frappe em
  `apuracao/consignados.py` (uma `Remessa Consignado` por competência, `Item Consignado Colaborador` por contrato,
  upsert preservando a observação). Certificado = o da `Configuracao eSocial`. Só leitura: nada é averbado.
- Só RH Ponto e System Manager, nunca o sócio nem gestores (LGPD). Uma linha por contrato, nunca somadas.
  Testes usam `frappe.flags.consignado_mock`.

## Cobertura de faltas e Banco de Talentos — docs/PRD-substituicoes.md

- Regra pura em `engine/cobertura.py` (níveis unidade → rede → Banco de Talentos pelo tempo, travas do prestador,
  limite de plantões no mês, "primeiro ganha", valor = horas × valor-hora, aviso de falta sem batida, cadastro);
  Frappe em `apuracao/cobertura.py` (vaga, rodada, `tick` de minuto, aceite com `select ... for update`) e
  `apuracao/banco_talentos.py` (QR Code, cadastro, código, aprovação, plantões). Páginas sem login
  `www/cobertura` e `www/talentos`; tela `BalaoVaga.vue` e `pages/BancoTalentos.vue`.
- O interno só recebe sem nenhuma quebra da CLT (as do `escala_validacao`), conferido de novo no clique; ganhou →
  `cockpit_escala._aplicar` + `_registrar_publicacao(urgente=True, avisar=False)`. Pagamento só pela apuração.
- O prestador (`Prestador Eventual`) **não é colaborador**: nunca entra na folha nem no ponto; documentos e conta em
  permlevel 2 (o 1 é só saúde). Aceite do termo imutável. O plantão conta na linha "Horas sem ninguém".
- Ofertas e confirmações saem na hora (`ignorar_horario`), só no horário da configuração (5h-22h). Nada lê resposta
  do WhatsApp; o aviso de falta sem batida nunca abre a vaga.

## Banco de Talentos v2 — docs/PRD-banco-talentos-v2.md

- Regra pura em `engine/talentos.py`:
  - funil pelos fatos (`etapa_devida`: Triagem → Entrevista → Validação → Banco Ativo; suspenso, recusado);
  - erros por passo do wizard e do "completar cadastro";
  - estrelas e nota mínima;
  - recandidatura em 90 dias;
  - modalidade bloqueada/restrita;
  - valor do plantão: hora-aula cheia com domingo/feriado (vale o maior) + noturno, ou diária sem acréscimo.
- Frappe:
  - leituras comuns em `apuracao/talentos.py` (configuração, o que o cargo pede, modalidades, `valor_previsto`);
  - funil, dupla aprovação, completar cadastro e ficha em `apuracao/banco_talentos.py`;
  - entrevista e Meet em `apuracao/entrevistas.py`;
  - triagem em `apuracao/triagem.py`, com o cliente puro em `integrations/triagem/` (só o contrato; mock).
- **Banco Ativo = situação Aprovado.** Só chega lá pelas duas aprovações (`aprovado_gerente_em` + `aprovado_rh_em`)
  e por `sincronizar_etapa`; nunca grave `etapa`/`situacao` à mão. A cascata e o "Convidar" usam
  `cobertura.prestadores_da_vaga` (cargo, modalidade não-CLT) e `_travas_da_vaga` (+ hora-aula em horas cheias).
- **Modalidades:**
  - CLT não pega plantão (vira funcionário pela ficha de admissão; o Secullum cria o Employee e o hook `after_insert`
    liga pelo CPF);
  - a restrita (Informal) só aparece para o System Manager (cadastro, funil, relatório);
  - MEI bloqueado para cargo com `talentos_pede_cref`.
- Mensagens do funil ao candidato saem por `banco_talentos._mensagem` (`whatsapp.enviar`, manual, na hora); textos
  neutros no engine.

## Banco de Talentos v3 — docs/PRD-banco-talentos-v3.md

- **Captação em uma tela** (`www/talentos.html`, `banco_talentos.cadastrar`): nome, CPF, celular, cargo, CREF (número)
  e turnos; código de 4 dígitos por `sem_login.gerar_codigo`. Com a triagem desligada, a confirmação passa direto para
  a Entrevista (`PASSAGEM_DIRETA`). O resto do perfil é do gerente na entrevista (`banco_talentos.gravar_perfil`:
  só as chaves enviadas mudam o cadastro; aprovar valida por `tl.erros_dados_entrevista_gerente`).
- Entrevista: Modo A `entrevistas.entrevista_rapida` (Agenda Realizada agora) ou Modo B `propor` (1 a 6 horários);
  aprovado → `mandar_link_completar`. O complemento é pelo tipo (`tipo_da_modalidade`: PJ, Autônomo, CLT) em
  `tl.erros_do_complemento`; a gaveta nunca mostra conta nem PIX (`_resumo_para_o_rh`).
- Cascata: `prestadores_da_vaga` → `tl.ordenar_prestadores_elegiveis` (turno, `modalidade_aula`, estrelas, plantões no
  mês por `cobertura.plantoes_no_mes_de`). Convocação rápida só por `cobertura.convocacao_rapida` (vaga
  `so_banco_talentos`: a `rodada` não oferece aos internos).
- **Várias unidades** (RH, 26/12/2026): um cadastro por pessoa; `company` é a unidade de origem e a tabela
  `unidades` (Unidade do Talento) as outras que o gerente marca (qualquer unidade). Quem atende uma unidade vem sempre
  de `talentos.prestadores_nas_empresas`/`unidades_do_prestador` (funil, lista, cascata, permissão da gaveta, convites);
  nunca filtre talento só por `company`. O QR de outra unidade com CPF já cadastrado não cria outro: o código ao
  celular salvo inclui a unidade (`_cadastro_em_outra_unidade`, sem recomeçar o funil).
- NFS-e do PJ: uma por prestador/empresa/mês do calendário, só por `apuracao/nfse_pj.py` (página `/ponto/nfse`, token
  HMAC; o RH anexa por `nfse_pj.anexar`); pagamento do PJ só por `nfse_pj.baixar` (com a nota). Autônomo: "Pagar hoje"
  = `rpa.programar` + `rpa.baixar` com a data de hoje; `rpa.consolidar_mes` junta o mês.

## RPA do autônomo — docs/PRD-rpa-autonomos.md

- Regra pura em `engine/rpa.py` (quem gera RPA, tabela fiscal e `faltas_da_tabela`, INSS 11% com teto e outros
  vínculos, ISS, IRRF com a redução da Lei 15.270/2025, líquido com o ajuste do RPA anterior, habitualidade,
  exportação); Frappe em `apuracao/rpa.py` (consolidar → programar → baixar → estornar, PDF, dossiê, e-mails, página
  `/ponto/recibo`, exportação, aba Pagamentos `components/talentos/PagamentosRpa.vue`).
- Só a modalidade sem CLT e sem CNPJ (Informal) gera RPA; o "pago" dela só pela baixa do RPA, e o de ME/MEI só com a
  NFS-e anexada (`rpa.validar_plantao`). A modalidade restrita aparece para administrador, RH e "Financeiro RPA"
  (`talentos.ve_restrita`).
- **Nenhum valor fiscal fixo no código:** tudo vem da `Tabela Fiscal Autonomo` (com vigência; só o System Manager
  altera). Sem tabela completa o RPA não sai da Prévia e o quadro de tarefas avisa (`tarefas_auto._tabela_fiscal`).
- INSS por competência = **mês do serviço** (um RPA só junta plantões do mesmo mês); IRRF por **mês do pagamento**.
  O mês é do calendário, não a competência da folha (`apuracao/competencia.py` não vale aqui).
- Na baixa o IRRF é refeito só com os RPAs pagos; a diferença para o valor do PIX vai ao próximo RPA do prestador
  (`diferenca_proximo` → `ajuste_anterior`). RPA pago nunca é apagado: só estornado.
- O programa não transmite nada ao governo: a contabilidade importa o arquivo do mês (`rpa.exportar`).

## Ajuda Nahel — docs/PRD-ajuda-nahel.md

- Guias passo a passo **sem IA**: um arquivo por guia em `nahel/guias/*.md` (cabeçalho + Objetivo, Pré-requisitos,
  Passo a passo, Como testar; links `[[painel:rota|rótulo]]`, `[[desk:DocType]]`, `[[desk-lista:DocType]]` e
  `{{verificar:chave}}`). Leitura, busca (sinônimos, vários assuntos, fora do escopo, tema amplo) e resposta em
  `engine/nahel.py`; endpoints, verificações e progresso em `apuracao/nahel.py`; tela `NahelAssistente.vue` (Ctrl+K)
  e `components/nahel/`.
- **Tela nova, botão renomeado ou fluxo mudado → atualize o guia do Nahel.** O teste de integridade
  (`engine/tests/test_nahel.py`) recusa link para rota ou DocType que não existe, verificação desconhecida e dado
  pessoal no guia.
- Verificação nova: chave em `engine/nahel.VERIFICACOES` + função em `apuracao/nahel.VERIFICACOES` (só leitura: o
  teste recusa `insert`, `save`, `db_set`, `set_value`, `commit`, `sql`...). O Nahel nunca dispara ação.

## Termo de ocorrências — docs/PRD-termo-ocorrencias.md

- Regra pura em `engine/termo_ocorrencias.py` (o que entra no termo, a regularização proposta de cada dia — a mesma
  sugestão do cartão —, resumo, prazos em dias úteis e reincidência); Frappe em `apuracao/termo_ocorrencias.py`
  (emissão, PDF, e-mail, página `/ponto/termo`, cobrança diária e lote). Tipo novo que caiba num termo entra em
  `termo_ocorrencias.NOMES` (há teste).
- Quem recebe o termo vem de `termo_ocorrencias.destinatarios(emp)`: a tabela por empresa da Configuracao Apuracao
  (colaborador ou **usuário que não é funcionário**: RH terceirizado, contabilidade) e, sem ninguém, o Reporta a. O
  e-mail sai pela conta padrão do Email Account (Google). Sem destinatário ou sem conta: pendência, nunca erro.
- Inconsistência no termo fica **Aguardando termo** (a reapuração não reabre; se o problema some, resolve). Um termo
  em aberto por colaborador.
- A confirmação (link do e-mail/QR do gestor ou assinatura pelo celular) **aplica direto** pelo
  `cartao_ponto.salvar` (motivo "Termo de ocorrências X assinado"; o intervalo do termo com `MOTIVO_TERMO` e o PDF como
  anexo); "Ciente" vira Mantida; "não reconhece" e recusa (2 testemunhas) devolvem ao RH. Um GET nunca confirma.
- Toda confirmação gera o **comprovante** (PDF do termo + página do registro: quem, quando, IP, aparelho, respostas),
  que é o anexo dos tratamentos; mudança de status grava `Version` (`_versao`). O lote roda em fila
  (`emitir_lote` → `progresso_lote`); o relatório "Termos de Ocorrencias" usa `engine.termo_ocorrencias.estatisticas`.
- **Textos do termo** (RH, 09/11/2026): fato neutro do dia, **sem citar lei e sem dizer o efeito na folha**
  (`propor_dia`, há teste). Não sugere horário. **O termo é de ciência** (RH, 03/12/2026): o PDF mostra dia, ocorrência, o que aconteceu e
  o que o colaborador já informou pelo link (`ItemTermo.informado`, campo `informado` do item, inclusive no termo
  emitido só com as ocorrências escolhidas), avisa o termo repetido na janela de reincidência e não pede horário. O "Horário correto" só fica aberto nos tipos de
  `COM_HORARIO_CORRETO` (batida faltando, intervalo, falta, aula); o resto sai hachurado (`Proposta.sem_horario`, campo `sem_horario` do item). A interjornada
  não entra no termo. O que o colaborador mandou pelo link (Resposta WhatsApp Ponto) entra como registro
  (`texto_da_correcao`); aguardando o RH, o item fica sem inconsistências (a assinatura não mexe no dia). Batida
  faltando assinada "De acordo" sem horário volta ao RH (Aberta), nunca Mantida.
- **Atraso sem pendência e aviso de atraso** (RH, 14/11/2026): o atraso/saída antecipada abaixo do
  `atraso_minimo_pendencia` entra no termo **só como registro** (`DiaTermo.registros`, linha sem inconsistência,
  assinatura = "Registro: ciente"), lido por `termo_ocorrencias.atrasos_sem_pendencia` (pula hoje, dia com
  pendência de atraso e dia já num termo). Entra quando o termo leva tudo ou o tipo "atraso" foi escolhido no lote.
  O botão "Avisar por WhatsApp" da tela Termos (`avisar_atrasos`, texto `MODELO_AVISO_ATRASO`, neutro) é envio
  manual pelas travas de `whatsapp.enviar`, uma vez por dia por pessoa (`ATRS:`). Grupos dos problemas e gravidade
  ("mais críticos") vêm do engine (`GRUPOS`, `criticidade`; todo tipo de `NOMES` num grupo, há teste).

- **Termo presencial e reincidentes do mês** (RH, 22/12/2026): o caso do dia é resolvido pelo WhatsApp do dia seguinte;
  o termo é a conversa presencial do gestor com quem repete o problema. O colaborador **não assina pelo celular**
  (`pedir_codigo`/`assinar` recusam com `ASSINA_COM_GESTOR`) e o aviso do WhatsApp é neutro, sem link ("procure o
  seu gestor até {prazo}"). O gestor registra pelo QR, com a `orientacao_gestor`. Quem é reincidente vem de
  `engine/termo_ocorrencias.reincidencias` (mesmo problema 3x, 3 dias de trabalho seguidos, termo nos últimos 90 dias
  e repetiu); lista, "Emitir" e "Não precisa" (motivo obrigatório, `Decisao de Reincidencia`) em
  `apuracao/reincidentes.py`. O termo de reincidência (`_emitir(..., reincidencia=)`) leva todas as ocorrências da
  competência, também as resolvidas, e não reabre nada.

## Quadro de tarefas — docs/PRD-quadro-tarefas.md

- Regra pura em `engine/tarefas.py` (colunas fixas, ordem, atraso em dias úteis, atalhos do título `@nome`/`!urgente`/
  prazo no fim, pilhas, ocultos, repetição, textos dos avisos); Frappe em `apuracao/tarefas.py` (tela, permissões,
  avisos, página sem login `/ponto/minha-tarefa`) e `apuracao/tarefas_auto.py` (cartões automáticos); tela
  `pages/Tarefas.vue`, `components/tarefas/` e o sininho no Layout.
- Visibilidade do `Cartao de Tarefa` por `tarefas.condicao`/`tem_permissao` (RH vê tudo; gestor, as suas unidades e o
  que é dele). Endpoints gravam com `ignore_permissions` **depois** de `_exigir`/`_checar_destino`.
- Avisos: sininho = `Notification Log` do cartão (`tarefas.notificar`); WhatsApp só por `whatsapp.enviar` (gestor/RH
  por `whatsapp_ao_usuario`; colaborador da equipe só com aceite, por `enviar_ao_colaborador`). Uma mensagem de resumo
  por dia por pessoa (`resumo_da_manha`, 8h seg-sáb, só com preferência WhatsApp/E-mail).
- **Resumo por unidade** (01/12/2026): assunto parado que só precisa ser lembrado vira UM cartão por unidade com a
  contagem (`engine/tarefas.RESUMOS` + consulta em `tarefas_auto.CONSULTAS`, gravação por `garantir_resumo`); "A fazer"
  = depende de quem vê o quadro, "Aguardando" = está com outra pessoa (sem sininho). Prefira resumo a um cartão por
  item: um cartão por item polui o quadro.
- Cartão automático novo: função em `tarefas_auto` que chama `garantir(tipo, chave, ...)` e devolve as chaves abertas
  (o `sincronizar` fecha as outras), tipo em `engine/tarefas.TIPOS_AUTOMATICOS` e liga/desliga na `Configuracao
  Tarefas` (começa desligado). Caso encerrado (concluído ou descartado) não renasce para a mesma chave.
- "Ocultar" e "Silenciar" valem só para quem fez (`Tarefa Oculta`) e nunca resolvem: o atraso continua contando.

- **Tarefas mensais do gerente** (RH, 22/12/2026): resumos `reincidentes_do_mes` (até decidir cada reincidente da
  competência que fechou) e `escala_nao_publicada` (do dia 20, unidade que usa a tela Escalas sem publicação do mês
  seguinte).
- **Horista na escala** (RH, 22/12/2026): nenhum dia dele fica travado e a solução A põe o intervalo obrigatório
  dentro do turno, sem esticar o fim (`Parametros.horista`, `escala_validacao._pausa_sem_estender`).

## Jornada legal com vigência — docs/PRD-planejador-5x2.md (PE-01)

- **Nunca** use `defaults_legais.CARGA_SEMANAL_MAXIMA_MIN` nem `DIVISOR_PADRAO` direto no Frappe: leia o regime da
  data por `configuracao_ponto/regime_jornada.py` (`teto_semanal`, `divisor_padrao`, `contar_dias`, `folgas_faltando`);
  a regra pura é `engine/regime_jornada.py`. Os regimes da EC 141/2026 ficam **Preparados** e só valem quando o RH
  ativa (`regime_jornada.ativar`, data depois do último fechamento); a semana da troca tem teto proporcional.
- **O planejador de escalas foi retirado** (RH, 18/11/2026; docs/PRD-quadro-tarefas.md, seção 6): telas,
  `engine/planejador/`, `otimizacao/` (OR-Tools) e os DocTypes de simulação (patch `remover_planejador`). Não
  recriar simulação de escala; o horário de funcionamento das "Horas sem ninguém" é `escala_cobertura.FUNCIONAMENTO`.

## Folga casada 5x2 e cobertura rápida — docs/PRD-folga-casada-5x2.md

- Regra pura em `engine/folga_casada.py` (precisa de folga pelo regime vigente, dias candidatos, pausa automática:
  até 4h sem pausa, até 6h 15 min, acima o intervalo da CCT; opções por colega sem quebra, teto semanal e folgas do
  regime; ordem: fecha buraco → já trabalha no dia → menor carga). Frappe em `apuracao/folga_casada.py`
  (`verificar_folga_casada`, `aplicar_folga_casada`, `painel_cobertura_dia`, `aplicar_ajuste_cobertura`,
  `desfazer_ajuste`); tela `BalaoFolgaCasada.vue` e `PainelCoberturaDia.vue` em `Escalas.vue`.
- Tudo grava **só** por `cockpit_escala.salvar_rascunho` com a justificativa `folga_casada.JUSTIFICATIVA`; vale após o
  Publicar do cockpit. O regime vem de `regimes_ativos()` (CLT 6x1 não pergunta).

## Conferência da folha com o eSocial — docs/PRD-conferencia-folha-esocial.md

- **Só leitura:** o programa consulta e baixa eventos do eSocial com o A1 da empresa; nunca transmite nada nem emite
  documento de folha. Cliente puro em `integrations/esocial/` (SOAP + mTLS, assinatura, parser seguro sem DOCTYPE/
  entidades); Frappe em `ingestion/esocial.py` (`Configuracao eSocial`, `Evento eSocial`, idempotente pelo Id).
- O CID/atestado nunca é gravado (`esocial.sem_dados_sensiveis`); o certificado é arquivo privado + Password, nunca no
  repositório. Testes usam `frappe.flags.esocial_mock` (`integrations/esocial/mock.py`, XMLs fictícios em `exemplos.py`).
- Regras em `engine/auditoria_folha.py` (`REGRAS`); conferência, tratamento e tela em
  `payroll_handoff/conferencia_esocial.py` e `frontend/src/pages/ConferenciaFolha.vue` (só RH Ponto/System Manager).
  De-para de rubrica = `codigo_folha` do componente. Competência = mês do calendário.
- **E-mail à contabilidade** (RH, 04/12/2026): motivos prováveis por regra e texto formal em
  `engine/email_contabilidade.py` (toda regra nova de `auditoria_folha.REGRAS` ganha motivos ou cai no genérico; mais de
  um motivo = o RH escolhe). Envio só por `conferencia_esocial.enviar_email` (texto editado pelo RH, faixa fixa
  "Sistema Automático RH", planilha anexa, marca as linhas "Cobrada do contador"); destino em
  `Configuracao eSocial.email_contabilidade`. Nenhum evento baixado = situação "Sem dados do eSocial", nunca "Conferida".
- **Menu do painel** (04/12/2026): grupos em `Layout.vue:GRUPOS` (Ponto, Pessoas; links diretos para o uso diário);
  tema e "Abrir no Desk" no menu da conta. Tela nova entra num grupo. Tela com filtros próprios usa `meta.semFiltros`.
- **Aceite do WhatsApp** (versão 2 do texto): o número é de sistema automático, só envia e não lê respostas
  (`aceite_whatsapp.AVISO_SO_ENVIA`, destaque na página `/ponto/whatsapp`).
- **Regras do download do eSocial** (Manual do Desenvolvedor v1.16, 7.7/7.8; puras em `integrations/esocial/regras.py`):
  nada do dia 1 ao 7; no máximo 10 acessos/dia por empregador (consultas + downloads, contados por CNPJ raiz em
  `esocial.acessos_hoje`); uma chamada por vez (jobs em sequência, `conferir_em_sequencia`); consulta por CPF com janela
  de até 31 dias pela data de RECEPÇÃO e fim até 1h antes de agora; 50 Ids por página/download; a consulta do
  empregador não traz evento de trabalhador. Janelas por CPF (`janelas_do_cpf`: admissão, desligamento, folha de 16/M a
  15/M+1), marcadas em `Configuracao eSocial.consultas_feitas`; só se gasta acesso com janela completa. CPF com janela
  não lida não é julgado (`EntradaConferencia.pendentes`, situação "Consulta em andamento"): nunca vira erro.
- **Sem cartão no quadro de tarefas** (07/12/2026): a Conferência eSocial é acompanhada só pela própria tela.
- **Acessos do programa** (RH, 04/12/2026): no máximo `Configuracao eSocial.acessos_por_dia` (padrão 3, até 10) por
  empresa por dia (`esocial.orcamento_de_hoje`); o resto dos 10 do eSocial fica para a contabilidade. **Importação do
  arquivo do portal** (Download > Solicitação, sem gastar acesso): leitura pura em `integrations/esocial/arquivo.py`
  (ZIP/XML, limites contra ZIP malicioso, recusa outro CNPJ), gravação e marca das janelas em
  `esocial.importar_arquivo`; o passo a passo vem de `conferencia_esocial.guia_importacao` (período da folha
  calculado). O arquivo não é guardado.

## Envio ao sistema de gestão — docs/PRD-envio-sistema-gestao.md

- Só repassa o eSocial **já baixado**: nunca chame o eSocial por causa deste envio (10 acessos/dia por CNPJ,
  divididos com a contabilidade). A conferência eSocial roda às 22h; o envio às 23h30 (`envio_gestao.noturno`).
- Só totais por empresa × competência (`engine/totais_gestao.py`); nenhum nome, CPF ou valor por pessoa sai do
  programa. Chamadas só por `integrations/gestao/client.py`; segredos só nos campos Password da
  `Configuracao Sistema Gestao` (System Manager).

## Conferência do recibo de salário — docs/PRD-conferencia-recibo.md

- O PDF do recibo (Prosoft) vem do sistema de gestão (`documentos:ler`); nunca guarde o PDF nem o ponha em teste:
  testes do `engine/recibo_prosoft.py` usam palavras inventadas. Regras puras em `engine/conferencia_recibo.py`.

