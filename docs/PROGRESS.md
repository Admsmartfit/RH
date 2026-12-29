# PROGRESS

Registro de andamento por etapa (PRD, Seção 11). Atualizar ao final de cada etapa.

| Etapa | Status |
|---|---|
| 0 — Fundação do projeto | Concluída (install-app validado no Docker); falta CI no GitHub |
| 1 — Cadastros base e configuração | Concluída; testes Frappe verdes |
| 2 — Cliente API Secullum e sync de colaboradores | Concluída em mock; testes Frappe verdes; falta teste com credenciais reais |
| 3 — Coleta de batidas | Concluída em mock; testes Frappe verdes; falta teste com banco real |
| 4 — Motor de apuração diária | Concluída; 305 testes pytest (99,7% de cobertura), zero import frappe |
| 5 — Apuração persistida, tratamentos e painel | Concluída; 79 testes Frappe verdes; falta conferência visual do painel |
| 6 — Banco de horas | Concluída; 93 testes Frappe e 332 pytest verdes |
| 7 — Perfis especiais e DSR | Concluída; 106 testes Frappe e 372 pytest verdes |
| 8 — Atestados, CID e alerta INSS | Concluída; 116 testes Frappe e 395 pytest verdes |
| 9 — Benefícios e premiações | Concluída; 127 testes Frappe e 418 pytest verdes |
| 10 — Fechamento, valoração, Additional Salary e espelho | Concluída; 139 testes Frappe e 446 pytest verdes; ponta a ponta até o Payroll Entry |
| 11 — Endurecimento e entrega | Concluída; 140 testes Frappe e 532 pytest verdes; 500 × 31 em 199 s |

---




## Conferência do recibo de salário x Fechamento de Ponto (29/12/2026) — docs/PRD-conferencia-recibo.md

- `engine/recibo_prosoft.py` lê o PDF do recibo (duas vias, continuação de página, colunas pela posição);
  `engine/conferencia_recibo.py` confere com o Fechamento de Ponto pelo "Código na folha".
- `payroll_handoff/conferencia_recibo.py` busca o PDF no sistema de gestão (23h45 e botão), grava a
  `Conferencia Recibo Salario`; o PDF não é guardado.
- Testes: pytest do engine e do cliente OK (dados inventados); parte Frappe **não rodou** (sem Docker).

## Envio dos totais da folha ao sistema de gestão (29/12/2026) — docs/PRD-envio-sistema-gestao.md

- Toda noite às 23h30, os totais por empresa × competência do eSocial **já baixado** (trabalhadores com S-1200,
  líquido do S-1210 pelo `perRef`) vão ao sistema de gestão (`engine/totais_gestao.py`, `integrations/gestao/`,
  `payroll_handoff/envio_gestao.py`, Single `Configuracao Sistema Gestao`, só System Manager). Nenhuma consulta nova ao
  eSocial e nenhum dado de pessoa.
- A conferência eSocial passou das 5h30 para as **22h** (RH: acessos do dia com a contabilidade fechada).
- Testes: pytest do engine e do cliente OK (6 novos); `test_envio_gestao` (Frappe) escrito, **não rodou** (Docker
  desligado na máquina de desenvolvimento). Pendente: rodar `bench migrate` (DocType novo) e os testes Frappe.

## Documentos do prontuário: estado civil opcional (29/12/2026)

- Sem estado civil no cadastro, a emissão não é mais barrada: o texto sai sem ele e sem a vírgula sobrando
  (`OPCIONAIS`, `limpar_vazios`). Testes: engine 1572 OK; o Frappe `test_documentos_prontuario` foi ajustado, mas não
  rodou (Docker desligado na máquina de desenvolvimento).

## Banco de Talentos v3 (26/12/2026) — docs/PRD-banco-talentos-v3.md

- Captação em uma tela no QR Code (código de 4 dígitos com envio automático; a regra do projeto, antes eram 6) e
  passagem direta para a Entrevista quando a triagem automática está desligada.
- Gaveta do candidato: perfil conferido pelo gerente (cargo, turnos, CEP/bairro/e-mail, CREF com validade e aulas,
  modalidade sugerida, observações), entrevista rápida (Modo A) ou por vídeo com 1 horário (Modo B), "Marcar todos",
  resumo do RH sem conta/PIX e `DialogoTexto` no lugar do `window.prompt`. Ao aprovar, o link de complemento sai na
  hora; o complemento pede por tipo (PJ, autônomo com dados do RPA/eSocial, CLT com CTPS).
- Cascata por turno, aula e estrelas; "Nova convocação rápida" (vaga só do Banco de Talentos); contador X/6, liberar
  limite, documentos e CREF no cartão do Banco Ativo (aba "Limite do mês" retirada); N+1 da `lista` corrigido.
- Plantões: estrelas e horário na linha, "Faltou", "Confirmar selecionados".
- Pagamentos: Autônomos (consolidar o mês, "Pagar hoje" com o PIX copiável, agendar) e PJ/MEI (uma NFS-e por mês pelo
  link `/ponto/nfse` ou anexada pelo RH, baixa só com a nota).
- Talento em várias unidades (v2026.12.26.1): unidade de origem + "Também atende as unidades" marcadas pelo gerente;
  QR de outra unidade inclui a unidade no cadastro existente (código ao celular salvo). Teste `test_v3_talento_em_varias_unidades`.
- Mudança de comportamento: o PJ não manda mais a CTPS (só a CLT); o autônomo passa a informar nascimento e endereço
  antes da aprovação do RH (o RPA e a exportação já pediam).
- Testes: 1837 pytest (engine + integrações); Frappe `test_talentos_v2` 13 OK (5 casos `test_v3_*`), `test_cobertura` 14 OK, `test_rpa` 9 OK; `yarn lint` e `yarn build` ok. Pendência antiga: `test_tarefas` falha por acúmulo de dados no banco de testes (resumo com 1.496 itens), sem relação com esta etapa.

## Consignados do mês para a contabilidade (23/12/2026)

- docs/prd_consignados_mensais_para_contabilidade.md. Tela `/ponto/consignados` (só RH Ponto e System Manager; o
  sócio não vê). Busca na API pública da Dataprev "Dados de consignações para empregadores" (manual v1.7: GET com TLS
  mútuo, sem token, pela raiz do CNPJ) com o certificado A1 da Configuracao eSocial; contingência pelo arquivo do
  Portal Emprega Brasil (.json/.csv).
- Diferenças do PRD, pelo manual oficial: o serviço funciona 24h (não 6h-22h); a API não traz o número da parcela
  (calculado pelos meses desde o início do desconto) nem, em geral, a filial (a empresa vem do cadastro do
  colaborador pelo CPF; sem cadastro, a matriz); o nome do banco vem da própria API (sem tabela COMPE).
- Pedidos do RH: avisos automáticos (desligado, férias/afastamento, sem cadastro), comparação com o mês anterior
  (novo, valor mudou, saíram) e a tarefa do dia 21 (`consignados_do_mes`, fecha ao baixar o PDF/planilha).
- Falta: primeira consulta real com o certificado de uma empresa (o código só foi testado com o mock).

## Pausa paga só na folha e horista com intervalo na escala (22/12/2026)

- Horista (cargo com pausa paga) escalado com intervalo recebe o intervalo feito como PAUSA_PAGA (5h escaladas = 4h45
  trabalhadas + 15 min pagos).
- O +00:15 não vira mais tarefa de Ajuste parcial no Secullum (patch `pausa_paga_so_na_folha` dispensa as pendentes);
  relatório "Pausa Remunerada" para o RH/contabilidade.

## Termo presencial, reincidentes do mês e horista na escala (22/12/2026)

- Termo: sem assinatura pelo celular; aviso neutro sem link; orientação do gestor no registro e no PDF.
- Aba "Reincidentes do mês" na tela Termos (emitir ou "Não precisa" com motivo) e cartão mensal no quadro de tarefas.
- Cartão "Escala do próximo mês" a partir do dia 20.
- Horista: intervalo dentro do turno sem estender; dia útil não travado.
- Pendências: o pagamento das 5h do horista com intervalo de 15 min aguarda decisão do RH; o teste
  `test_seguranca_pendente_e_do_rh_e_o_gestor_da_unidade_ve` falha no site de testes por dados acumulados (anterior).

## Painel de cobertura mais simples (17/12/2026)

- Barra do dia (`engine/folga_casada.barra_do_dia`), "Coberto" com quem já está no horário (`quem_cobre`), uma
  sugestão principal com Aplicar e as outras opções recolhidas; botões mostram o horário.
- Turno em dia útil que hoje é folga não pede mais justificativa (`cockpit_escala._travado` recebe o dia atual).

## Folga casada pendente e gerente terceirizado (16/12/2026)

- A folga casada fica **pendente até alguém assumir o horário de quem folgou**: selo "Cobrir folga: Nome" na linha
  "Horas sem ninguém" (abre a cobertura do dia), aviso no Publicar e aviso ao fechar o seletor sem escolher ("nada foi
  gravado"). Regra pura `folga_casada.descoberto`; `cockpit_escala.mes` devolve `folgas_sem_cobertura`. A pendência
  some ao publicar (o rascunho vira escala).
- Gerente terceirizado (usuário que não é funcionário, RH 16/12/2026): a grade lia o Employee com permissão
  (`get_list`) e dava "Permissão insuficiente para Employee"; agora lê pela visibilidade do ponto. Conferido como
  gerente geral sem cadastro de funcionário: painel, cartão, inconsistências, escalas (mês/semana), cobertura e
  tarefas abrem.

## Perfis de acesso: RH, gerentes e sócio (16/12/2026)

- Tela **Acessos** (Pessoas, só RH e administrador): um perfil por pessoa e o programa dá os papéis e marca a tabela
  de gestores. Decisões do RH: sócio vê tudo e não altera (sem CID); gerente geral só gestão (sem folha/cadastros);
  RH com RH Saúde (vê o CID quando houver). Quem deixa de ser gerente sai da tabela de gestores; ninguém muda o
  próprio perfil (só o administrador).
- Sócio somente leitura pelo modo READ ONLY do próprio Frappe (banco recusa toda gravação, inclusive com
  ignore_permissions); conferido como sócio: painel, inconsistências, cartão, escalas e tarefas abrem; insert,
  insert com ignore_permissions e set_value são barrados.
- Testes: 6 pytest (engine), 4 Frappe (`utils/test_perfis_acesso.py`).
- Pendência: o sócio vê os botões de ação (o clique dá "Acesso somente leitura"); esconder por tela fica para depois.

## Folga casada 5x2 e cobertura rápida (16/12/2026) — docs/PRD-folga-casada-5x2.md

- Engine `engine/folga_casada.py` (19 testes pytest, 99% de cobertura): FC-01 a FC-05, caso Vila Velha.
- Endpoints em `apuracao/folga_casada.py` (desvio do PRD 6.2, que os punha em `cockpit_escala.py`: módulo próprio
  para não crescer o cockpit; usa as funções dele). 5 testes Frappe (CLT x 5x2, dois rascunhos com a justificativa,
  dia passado/fechado/fora da semana recusados, ajuste e Desfazer, colaborador fora da equipe).
- Tela: ao escalar sábado/domingo que tira a folga, o balão pergunta o dia útil; depois abre a cobertura do dia (também
  pelo "Ver quem pode cobrir" no balão das horas sem ninguém). O painel usa o `Balao.vue` (folha inferior no celular)
  em vez de um drawer novo.
- Pendências: conferência visual com o RH; `yarn test:e2e` não roda nesta máquina.

## Etapa 0 — Fundação do projeto (14/10/2026)

### Feito
- Estrutura do app Frappe criada à mão, no formato do `bench new-app` v15 (não havia bench no ambiente Windows): `pyproject.toml` (flit), `hooks.py`, `modules.txt`, `patches.txt`, `config/`, `public/`, `templates/`.
- Pastas da Seção 3.2: `integrations/secullum`, `ingestion`, `engine`, `apuracao`, `payroll_handoff`, `reports`.
- `AGENTS.md` com as regras gerais da Seção 11 + convenções; `CLAUDE.md` importando o `AGENTS.md`.
- `docs/PRD.md` (cópia do PRD v2).
- ruff + pytest + coverage configurados no `pyproject.toml`; ferramentas fixadas em `requirements-dev.txt`.
- Teste `engine/tests/test_isolamento.py`: falha se algum arquivo do engine importar `frappe`, `erpnext` ou `hrms`.
- GitHub Actions: job de lint e job de pytest do engine (Python 3.10/3.11/3.12), sem bench.
- `README.md` com setup sem bench (engine) e com bench (WSL2/Docker no Windows).
- Nenhuma regra de negócio implementada.

### Decisões
1. **Versão alvo: v15** (Frappe, ERPNext e HRMS `version-15`). É o alvo principal do PRD (Seção 3.1). Mudar para v16 exige revisar `pyproject.toml`, README e CI.
2. **Módulos Frappe:** `Ingestion`, `Apuracao`, `Payroll Handoff`, `Reports`. `integrations` e `engine` são pacotes Python e não módulos: o Module Def `Integrations` já existe no core do Frappe. DocTypes da integração Secullum ficam no módulo `Ingestion`.
3. **Idioma do código:** nomes de domínio em português sem acento (como no PRD); termos técnicos genéricos em inglês.
4. **Estilo:** tabs (convenção Frappe), ruff com linha de 110.
5. **Meta de cobertura do engine (≥ 90%)** já aplicada no CI (`fail_under = 90`).

### Validação pendente
- [x] `bench install-app` em site limpo com ERPNext + HRMS v15 — validado no ambiente Docker (`docker/`).
- [ ] CI verde no GitHub (o repositório ainda não tem remoto).

### Pendências / perguntas para o negócio
- **Licença do app:** marcada como proprietária. O HRMS é GPLv3; confirmar com o jurídico se o app será distribuído para fora da empresa.
- ~~Módulo dos DocTypes de cadastro da Etapa 1~~ → resolvido na Etapa 1 (`Configuracao Ponto`).
- ~~Documentação da API Secullum~~ → recebida (repositório de exemplo oficial); resumo em `docs/secullum_api.md`. Credenciais de um banco PRO ainda são necessárias para testar de verdade.
- Confirmar Secullum como espelho oficial (PRD, Seção 3.3 / Seção 13, item 1).

---

## Etapa 1 — Cadastros base e configuração (14/10/2026)

### Feito
- **Novo módulo Frappe `Configuracao Ponto`** (`configuracao_ponto/`), registrado em `modules.txt`.
- **DocTypes:**
  - `Configuracao Secullum` (Single, módulo `Ingestion`): campos alinhados à API real — `url_auth`, `url_api`, `client_id` (3), `usuario`, `senha` (Password), `id_banco` (GUID normalizado para 32 hex), intervalo de coleta, dias de reprocessamento, espelhamento em Employee Checkin, timeout e tentativas. Exige credenciais só quando ativa e fora do modo mock; exige https.
  - `Regra Sindical CCT` + children `Faixa Hora Extra` e `Regra CCT Cargo`: tolerância, HE por tipo de dia e faixa, noturno, intrajornada, interjornada, DSR, banco de horas e parâmetros de professor, todos com defaults legais da Seção 5.
  - `Perfil de Jornada` + child `Perfil Jornada Dia` (até 3 períodos/dia, inclusive atravessando a meia-noite): calcula minutos previstos por dia e na semana.
- **Defaults legais** centralizados em `engine/defaults_legais.py`; as faixas de HE padrão (Útil/Sábado 50%, Domingo/Feriado/Folga 100%) são preenchidas no formulário novo e no servidor ao criar uma CCT.
- **Validações bloqueantes** (no engine, testadas com pytest): tolerância negativa; faixas de HE com buraco, fora de ordem ou abaixo de 50% (Art. 7º, XVI CF); adicional noturno abaixo de 20%; intervalo reduzido abaixo de 30 min (Art. 611-A, III); prazo do banco acima do legal (1/6/12 meses); períodos de jornada incompletos ou sobrepostos.
- **Avisos não bloqueantes:** tolerância acima de 5/10 min (Art. 58, §1º); carga semanal acima de 44h; carga semanal diferente do total dos horários.
- **Vigência:** `engine/vigencia.py` + `configuracao_ponto/regras.py`. Sobreposição bloqueada com `VigenciaSobrepostaError`.
- **`get_regra_vigente(employee, data)`** e **`get_perfil_vigente(employee, data)`** em `configuracao_ponto/regras.py`.
- **Custom Fields (fixtures)**: Employee (aba "Ponto" com os 13 campos da 4.2), Company (`uf`, `municipio`, `holiday_list_ponto`), Additional Salary (`minutos_base`).
- **Roles (fixtures):** `RH Ponto`, `RH Saúde`, `Gestor Ponto`, `Colaborador`. Permissões: RH Ponto edita regras e a configuração; Gestor Ponto só lê regras.
- **Employee:** CPF e PIS gravados só com dígitos e validados pelo dígito verificador; regra CCT e perfil precisam ser da mesma empresa; a seção "Outros vínculos da pessoa" lista os Employees com o mesmo CPF.
- **Testes:** 127 testes pytest no engine (100% de cobertura) + testes `FrappeTestCase` para CCT, `get_regra_vigente`, Perfil de Jornada e Configuração Secullum.

### Decisões
1. **Escopo de versionamento da CCT = (empresa, sindicato).** Versões do mesmo escopo não podem se sobrepor para cargos em comum; tabela de cargos vazia = todos os cargos (então conflita com qualquer outra versão do escopo). Cargos diferentes no mesmo sindicato podem ter CCTs simultâneas (ex.: professores × auxiliares).
2. **`Employee.regra_cct` aponta para qualquer versão da CCT;** `get_regra_vigente` usa só o escopo dela e escolhe a versão vigente na data, filtrando pelo cargo (designation). Sem `regra_cct`, procura em todas as CCTs da empresa do colaborador e lança `RegraAmbiguaError` se houver mais de uma candidata. Sem candidata, devolve `None` (a apuração tratará como inconsistência na Etapa 5).
3. **Escopo de versionamento do Perfil de Jornada = `codigo`.** `Employee.perfil_jornada` aponta para qualquer versão; `get_perfil_vigente` resolve pela data.
4. **Folga trabalhada = 100%** por padrão (folga é o DSR de quem trabalha em escala). Ajustável por CCT.
5. **Mínimos legais bloqueiam:** HE < 50%, adicional noturno < 20% e intervalo reduzido < 30 min não podem ser salvos, nem por CCT.
6. **`dias_reprocessamento` padrão = 7** (o PRD não define).
7. **`Leave Application.atestado_medico` e `Additional Salary.origem_fechamento` foram adiados:** o Frappe não aceita Custom Field Link para DocType inexistente. Entram nas Etapas 8 e 10, junto com `Atestado Medico` e `Fechamento de Ponto`.
8. **`pessoa_cpf_vinculos`** é um campo HTML calculado no formulário (sempre atualizado), não um valor gravado.
9. **Role `Colaborador` com acesso ao desk**, para que possa abrir o próprio espelho. A restrição "só o próprio espelho" entra com o Espelho de Ponto (Etapa 10).

### Validação pendente
- [x] DocTypes e fixtures aplicados no install (5 módulos, 4 Roles, 30 Custom Fields, 11 DocTypes).
- [x] `run-tests --app hrms_secullum_brasil` verde (63 testes).
- [ ] Conferir no navegador: CCT nova já mostra as faixas de HE; salvar com tolerância 10/20 mostra aviso laranja e salva; aba "Ponto" no Employee.

### Pendências
- **Regra com vigência usada em período fechado não pode ser editada (PRD, 3.6):** depende de `Fechamento de Ponto` (Etapa 10).
- **VA/VR:** o PRD cita "regras VA/VR" na CCT, mas há o DocType próprio `Regra de Beneficio` na Etapa 9. Nada foi colocado na CCT.
- **Mascaramento de CPF/PIS** para perfis não-RH (PRD, 3.7): não implementado; sugestão de usar `permlevel` nos campos.
- **Intervalo > 2h sem `permite_intervalo_estendido`:** validação fica para a Etapa 7.
- Perguntas para o jurídico (alimentam a Seção 13): percentual da folga trabalhada; se o banco Mensal deve existir em CCTs que proíbem banco de horas.

---

## Etapa 2 — Cliente da API Secullum e sincronização de colaboradores (14/10/2026)

### Feito
- **Documentação da API:** repositório oficial `Secullum/PontoWebIntegracaoExternaExemplo` (código C# + manual PDF de 80 páginas). Resumo e mapeamento de campos em `docs/secullum_api.md`.
- **`integrations/secullum/`** (Python puro, testado sem bench):
  - `SecullumClient` (interface) com `HttpSecullumClient` e `MockSecullumClient` (fixtures JSON em `integrations/secullum/fixtures/`).
  - Token em cache (Redis via `FrappeTokenStore` no Frappe), renovado 60 s antes de expirar; HTTP 401 descarta o token e reautentica uma vez.
  - Retry com backoff exponencial (1 s, 2 s...) em timeout, falha de rede, 429 (respeita `Retry-After`) e 5xx; até `max_tentativas` (3). Sem retry em 400 (vira `SecullumValidacaoError` com as mensagens da API) e outros 4xx.
  - Timeout configurável (30 s). Cada chamada gera um registro no `Secullum Sync Log`, com CPF/PIS mascarados e sem a senha.
  - `mapeamento.py`: payload do `POST Funcionarios`, campos obrigatórios, hash do payload e comparação para a reconciliação.
- **DocTypes:** `Secullum Sync Log` (somente leitura, limpeza automática após 90 dias via Log Settings), `Divergencia Cadastro Secullum` (relatório da reconciliação) e `Inconsistencia de Ponto` (versão mínima; a Etapa 5 completa painel e ações).
- **Campos novos:** `Perfil de Jornada.numero_horario_secullum`; Employee `secullum_hash` (oculto) e `secullum_sincronizado_em`; `Company.id_banco_secullum`.
- **Sync Employee → Secullum:** `on_update` do Employee calcula o payload e só enfileira (`frappe.enqueue`, fila `long`, deduplicado por colaborador, após o commit) se o hash mudou. O job garante Departamento e Função, faz o POST, busca o `Id` pelo CPF e grava hash, data e `id_secullum`. Erros viram `Inconsistencia de Ponto` tipo `erro_sync_cadastro` (atualizada, não duplicada) e são resolvidos no próximo sucesso.
- **Reconciliação diária** (`scheduler_events.daily`): por banco, compara Secullum × Frappe e grava o retrato em `Divergencia Cadastro Secullum` (somente no Frappe, somente no Secullum, campo divergente). Não altera nada em nenhum dos lados.
- **Configuracao Secullum:** botões "Testar conexão" (autentica e lista os bancos do Ponto Web) e "Enviar todos os colaboradores" (carga inicial).
- **Testes:** 175 testes pytest (engine + integrations, 100% de cobertura) cobrindo token expirado, 401, 429, 500, timeout e erro de validação; testes `FrappeTestCase` do sync, incluindo o aceite "telefone não dispara, PIS dispara".

### Decisões
1. **Diff por hash do payload**, não por campos do `doc_before_save`: capta também mudanças em dados vindos de outros documentos (CNPJ da empresa, horário do perfil) quando o Employee é salvo, e reenvia automaticamente quem falhou antes (o hash só é gravado após sucesso).
2. **Bloqueio de vínculos ativos com o mesmo CPF no mesmo banco** (severidade Alta), porque o Secullum usa o CPF como chave. Vínculo anterior com status Left não bloqueia.
3. **Banco Secullum por empresa** (`Company.id_banco_secullum`), com fallback para o banco da configuração. Permite separar escolas (PR) e academias (ES).
4. **`HorarioNumero` vem do Perfil de Jornada vigente hoje.** O app não cria horários no Secullum: o número precisa ser cadastrado lá e informado no perfil.
5. **Só os campos necessários são enviados** (nome, CPF, PIS, matrícula, admissão, demissão, empresa, departamento, função, horário). Endereço, RG, filiação e foto não saem do Frappe.
6. **`Inconsistencia de Ponto` foi criada já nesta etapa** (versão mínima) porque a Seção 6.2 manda registrar ali os erros de sync.
7. **Reconciliação compara só campos presentes na resposta do `GET Funcionarios`.** O manual não documenta o formato da resposta; isso evita falsos positivos até termos um retorno real.

### Validação pendente
- [x] `run-tests --app hrms_secullum_brasil` verde.
- [ ] Com credenciais reais (banco PRO com integração habilitada): "Testar conexão", enviar um colaborador de teste e conferir no Ponto Web.
- [ ] Confirmar o formato da resposta de `GET Funcionarios` (nomes dos campos) e se `POST Funcionarios` devolve o `Id`, para eliminar o GET extra.
- [ ] Confirmar no Swagger se há `refresh_token`; hoje o app pede novo token com usuário e senha.

### Pendências
- Mudança só no Perfil de Jornada (ex.: número do horário) não dispara sync até o Employee ser salvo; a reconciliação diária mostra a divergência. Avaliar na Etapa 3 um hook no Perfil.
- Demissão: o app envia `Demissao`, mas não `MotivoDemissaoDescricao` (opcional). Confirmar com o RH se é necessário.
- Credenciais e banco reais da Secullum (PRD, Seção 13, item 8).

---

## Etapa 3 — Coleta de batidas (14/10/2026)

### Feito
- **Fonte:** rota `FonteDados` (marcações originais, com Tipo e Origem). Parsing, hash e plano de sincronização em `integrations/secullum/batidas.py` (Python puro); `listar_fonte_dados` no cliente HTTP e no mock (fixture com datas relativas a hoje).
- **`Secullum Checkin Raw`** (somente leitura, sem criação/edição/exclusão pela UI; `validate` e `on_trash` bloqueiam qualquer alteração por código também). Guarda colaborador, data/hora, Id do Secullum, tipo, origem, equipamento, banco, hash SHA-256 do registro e o payload original.
- **Chave única** employee + data_hora + origem_id em `chave_unica` (UNIQUE), preenchida enquanto a marcação está Ativa.
- **Job agendado:** `tick` a cada 5 min dispara a coleta quando vence o `intervalo_coleta`; o job (fila `long`, deduplicado) busca a janela [hoje − `dias_reprocessamento`, hoje], uma chamada por dia e por banco.
- **Idempotência:** mesmo Id e mesmo hash não é regravado.
- **Alterações no Secullum:**
  - registro com hash diferente: a raw antiga vira "Substituida" (com motivo e link para a nova versão) e a nova é gravada;
  - registro que sumiu de um dia lido com sucesso: a raw vira "Substituida" ("excluída no Secullum");
  - nada é apagado; o Employee Checkin espelhado da versão antiga é removido.
- **Espelho em `Employee Checkin`** com `skip_auto_attendance` configurável e link de volta para a raw (Custom Field `secullum_checkin_raw`). Batidas desconsideradas não são espelhadas.
- **Reapuração:** todo dia com batida nova ou substituída ganha um registro em `Reapuracao Pendente` (um por colaborador e dia).
- **Período fechado:** `Company.ponto_fechado_ate`. Batida incluída, alterada ou excluída em dia fechado não muda nada no Frappe e gera `Inconsistencia de Ponto` tipo `batida_periodo_fechado` (severidade Alta).
- **Saúde da coleta** na Configuracao Secullum (última coleta, status, resumo com contagens e erros) + linha "Coleta Batidas" no Sync Log + botão "Coletar batidas agora".
- **Testes:** 206 testes pytest (99,9% de cobertura) e `FrappeTestCase` da coleta: rodar 2× não duplica; batida excluída vira substituída e marca o dia; alteração e desconsideração geram nova versão; período fechado não muda; falha de API num dia não marca exclusões; raw imutável; intervalo do agendamento.

### Decisões
1. **Chave única só entre marcações ativas.** Com a chave da PRD aplicada a todas as linhas, uma batida desconsiderada no Secullum (mesmo Id, mesmo horário, só o Tipo muda) não poderia ganhar nova versão. A coluna `chave_unica` é preenchida na raw Ativa e esvaziada quando ela é substituída: a chave da PRD vale para as marcações vigentes e o histórico completo fica guardado.
2. **Mudança detectada por hash do registro** (todos os campos do FonteDados), não só pelo horário: também capta mudança de Tipo (desconsiderar/reconsiderar), equipamento e origem.
3. **Exclusão só é concluída para dias lidos com sucesso.** Se a chamada de um dia falhar, as raws daquele dia ficam como estão.
4. **Espelho em Employee Checkin é melhor esforço.** O HRMS recusa checkin de colaborador inativo, horário duplicado ou sem geolocalização (quando exigida); nesses casos a raw é gravada e o resumo conta "sem espelho".
5. **Período fechado = `Company.ponto_fechado_ate`** até a Etapa 10, quando o Fechamento de Ponto passará a atualizar essa data. O RH já pode usá-la manualmente.
6. **"Enfileirar reapuração" = registro em `Reapuracao Pendente`.** O motor e a Apuracao Diaria chegam nas Etapas 4 e 5; o job que consome a fila entra na Etapa 5.
7. **Batidas cujo CPF/PIS/Id não corresponde a nenhum Employee do banco são ignoradas** e contadas no resumo (não há colaborador para vincular a raw).
8. **`raw.data` = data civil da batida.** A atribuição de batidas após a meia-noite ao dia de trabalho anterior ("virada de dia", PRD 5.1) é responsabilidade do motor na Etapa 4.

### Validação pendente
- [x] Testes da coleta verdes no bench.
- [ ] Com banco real: volume de uma resposta de `FonteDados` de um dia e se a API impõe limite (como os 5.000 do `APartirDoId`).
- [ ] Confirmar o formato de `Data`/`Hora` devolvido pela API real (o parser aceita "yyyy-MM-dd[THH:mm:ss]" e "HH:mm[:ss]"/"HH-mm").

### Pendências
- Workspace "Ponto" com o painel de saúde e inconsistências: Etapa 5 (por ora: seção "Saúde da coleta" + listas do Sync Log e da raw).
- Batidas sem colaborador: avaliar se o RH quer uma lista dedicada (hoje só a contagem no resumo).
- Permissões da raw para `Gestor Ponto` ainda sem filtro por equipe (Etapa 5).

---

## Ambiente de desenvolvimento e primeira execução dos testes Frappe (14/10/2026)

### Feito
- **Ambiente Docker** em `docker/` (MariaDB 10.6, Redis, bench com Python 3.12 e Node 20; o app aponta para a pasta do Windows). Guia em `docker/README.md`.
- **Primeira execução dos testes Frappe das Etapas 1 a 3: 63/63 verdes**, depois das correções abaixo.

### Bugs encontrados só no Frappe real (corrigidos)
1. **Campos `Time` recebem a hora atual em documentos novos criados no servidor** (Frappe v15, `create_new.set_dynamic_default_values`), passando por cima até do `default` do JSON. Efeitos: perfil com menos de 3 períodos não salvava ("entrada e saída iguais"); CCT criada por API/importação teria o início do noturno na hora da criação, e não em 22:00. Correção: `configuracao_ponto/horarios.py:descartar_hora_automatica` (o valor automático tem fração de segundo, que nunca vem da tela nem da API) no `before_validate` de Perfil de Jornada e Regra Sindical CCT; teste dos defaults do noturno acrescentado.
2. **Testes do sync contavam enfileiramentos do próprio Frappe** (criação de contato do usuário); agora filtram só o job do app.
3. **Ambiente de testes:** `before_tests` do app reaproveita o do HRMS (conclui o assistente com `_Test Company`); o pytest foi instalado no ambiente do bench porque o `run-tests` importa todos os `test_*.py`.

---

## Etapa 4 — Motor de apuração diária (14/10/2026)

### Feito
- **Engine em Python puro** (`hrms_secullum_brasil/engine/`), com os testes escritos antes do código:
  - `models.py`: `EntradaDia` (marcações do dia, jornada prevista, regra vigente, feriado, abono, marcações do dia anterior) → `ResultadoDia` (previsto, trabalhado, normais, atraso, falta, HE total e por faixa, noturno real e ficto, intrajornada e interjornada suprimidas, inconsistências);
  - `pareamento.py`: truncar segundos, ignorar duplicadas (< N min), parear, minutos relativos ao dia, agrupar por dia de trabalho com hora de virada;
  - `tolerancia.py`: Art. 58, §1º / Súmula 366 e saldo de atraso/HE;
  - `horas_extras.py`: tipo do dia (Útil, Sábado, Domingo, Feriado, Folga) e distribuição em faixas da CCT;
  - `noturno.py`: minutos noturnos com prorrogação (Súmula 60, II) e hora ficta com `Decimal`/ROUND_HALF_UP no total do dia;
  - `intervalos.py`: intrajornada por faixa (4h/6h, redução por CCT, alerta de intervalo > 2h) e interjornada de 11h;
  - `apuracao_dia.py`: orquestra tudo.
- **Casos dourados da Seção 12 da etapa:** T1-T9, T10 (parte da falta) e T13, todos verdes. T5 em R$ e o DSR do T10 ficam para valoração/DSR (Etapas 7 e 10).
- **Regra Sindical CCT:** novos campos `compensar_atraso_com_he` (padrão ligado) e `duplicidade_minutos` (padrão 2). Inconsistencia de Ponto ganhou o tipo `marcacao_duplicada`. Testes conferem que todo tipo emitido pelo engine existe no DocType.

### Decisões (confirmadas com o negócio em 14/10/2026)
1. **Atraso e HE pelo saldo do dia, com compensação** (padrão). O T3 do PRD (08:06…17:06) dá **atraso 0 e HE 0**; com `compensar_atraso_com_he` desligado na CCT, dá atraso 6 + HE 6 ("todo o tempo computado").
2. **Intervalo flexível:** horários de saída/retorno do intervalo não geram atraso nem HE; vale a duração (T8 = só 30 min de intrajornada).
3. **Tolerância** (5 min por marcação, 10 no dia) só zera o dia se o saldo do dia também ficar dentro da tolerância diária; assim, não fazer o intervalo (08:00-17:00 direto) não é escondido pela tolerância.
4. **Prorrogação noturna** só quando a jornada do dia cobriu integralmente o período noturno (começou até as 22:00 e terminou depois das 05:00). Quem começa às 23:00 não tem prorrogação.
5. **Intrajornada** usa o maior intervalo do dia e o total trabalhado. Uma jornada prevista sem pausa acima de 6h (ex.: T6, 22:00-05:00) gera 60 min de intrajornada suprimida — exigência do Art. 71.
6. **Folga, domingo de folga e feriado trabalhados:** todo o tempo é HE na faixa do tipo do dia (100% por padrão em domingo, feriado e folga).
7. **Dia abonado** (atestado/abono do dia inteiro): sem falta nem atraso; conta o previsto como normal.

### Pendências
- **Hora ficta na jornada:** o engine informa noturno real e ficto, mas compara jornada e HE em minutos reais. Para quem tem jornada noturna prevista de 8h reais, o excedente ficto como HE precisa de definição do jurídico/contador.
- **Descanso semanal de 35h** (Art. 67 + 66) exige visão da semana: fica para a Etapa 7 (DSR).
- **Hora de virada do dia** (`agrupar_por_dia_de_trabalho`): falta o campo de configuração (sugestão: no Perfil de Jornada) — entra com o adaptador da Etapa 5.
- **Banco de horas** (HE vira crédito): Etapa 6. **Abono parcial / tratamentos por período:** Etapa 5.
- **PRD, T3:** o resultado esperado da Seção 12 descreve o modo sem compensação; o padrão adotado pelo negócio é com compensação.

---

## Etapa 5 — Apuração persistida, tratamentos e painel (15/10/2026)

### Feito
- **Adaptador Frappe → engine** (`apuracao/adaptador.py`): raws ativas da janela do dia (com hora de virada do perfil), menos as desconsideradas no Secullum ou por tratamento, mais inclusões aprovadas; jornada do dia da semana do Perfil vigente; `RegraApuracao` da CCT vigente; feriado pela Holiday List (`Company.holiday_list_ponto` → do colaborador → padrão da empresa, ignorando folgas semanais); marcações do dia anterior de todos os vínculos do CPF na empresa (interjornada); abono do dia.
- **`Apuracao Diaria`** (somente leitura; `AP-{employee}-{data}`; HE por faixa em tabela filha), substituída a cada reapuração; status Ok / Inconsistente / Tratado / Não Apurado.
- **Inconsistências da apuração abertas e fechadas automaticamente** a cada reapuração (sem duplicar); as de sync/coleta mantêm ciclo próprio. Inconsistencia de Ponto ganhou filial, departamento, gestor e link para a apuração.
- **`Tratamento de Ponto`** submetível: inclusão (Datetime), desconsideração (link para a raw) e abono do dia, sempre com motivo e anexo opcional. Submeter = aprovar (RH Ponto; registra quem e quando); cancelar = revogar; ambos reapuram o dia na hora. Bloqueado em período fechado e contra duplicidade. **Nunca altera a raw** (há teste).
- **Fila e jobs:** `Reapuracao Pendente` processada a cada 10 min; job diário marca o dia anterior de todos os ativos com perfil (para apurar faltas); `apurar_periodo` (RH) reapura até 62 dias em segundo plano.
- **Permissões:** Gestor Ponto vê a si mesmo e a sua hierarquia (`reports_to`, árvore do Employee) em Apuração, Inconsistência, Tratamento, raw e fila; Colaborador vê só o próprio; RH Ponto vê tudo. Gestor cria tratamentos, mas só o RH aprova.
- **Painel:** Workspace "Ponto" (8 atalhos com contadores, listas rápidas de inconsistências abertas e tratamentos pendentes, cards de regras, integração e apuração). Lista de Inconsistência abre filtrada em "Aberta", com indicador por severidade, filtros padrão (filial, departamento, gestor, tipo, data, severidade, status) e ações em lote: abonar, lançar atestado, incluir marcação, desconsiderar marcação, atribuir ao gestor.
- **Testes:** 79 testes Frappe (16 novos nesta etapa) + 305 pytest.

### Decisões
1. **Aprovação = submit do Tratamento.** Usa o mecanismo nativo (permissão de submit só para RH Ponto) e dá trilha de auditoria sem workflow extra.
2. **Inclusão por Datetime**, não Time: aceita batida da madrugada seguinte e evita o preenchimento automático de hora do Frappe.
3. **Status "Inconsistente"** só para inconsistências de severidade Média ou Alta; atraso e marcação duplicada (Baixa) aparecem no painel, mas o dia fica "Ok"/"Tratado".
4. **Sem CCT vigente:** apura com os padrões legais e abre inconsistência Média. **Sem Perfil vigente:** não apura (inconsistência Alta).
5. **Perfis Horista, Intermitente e Professor sem horário previsto não são apurados ainda** (inconsistência Alta explicando). Regras próprias na Etapa 7.
6. **"Lançar atestado" = abono do dia com motivo "Atestado médico"** e anexo. O Atestado Médico com CID e alerta do INSS chega na Etapa 8.
7. **Departamento:** restrição pelo User Permission nativo do Frappe (os DocTypes têm o campo `department`); hierarquia pelo `reports_to`.

### Validação pendente
- [ ] Conferência visual do Workspace "Ponto" e das ações em lote no navegador (`bench start`).

### Pendências
- Abono parcial (horas) e tratamento por período: hoje o abono é do dia inteiro.
- Fechamento bloqueado por inconsistências altas: Etapa 10.
- Desempenho da apuração em lote (500 × 31): Etapa 11.

---

## Etapa 6 — Banco de horas (15/10/2026)

### Feito
- **Engine** (`engine/banco_horas.py`, Python puro): vencimento por modalidade (Mensal: fim do mês; Semestral/Anual: prazo da CCT a partir da formação), compensação **FIFO pelo vencimento** recalculada do zero, lançamentos vencidos não compensam nem são compensados, liquidação preserva a compensação anterior (`liquidado_em`), resumo do ciclo (crédito vencido/a vencer por percentual, débitos, créditos a vencer em breve) e separação HE banco × folha por faixa.
- **`Banco de Horas Movimento`** (somente leitura): créditos por percentual e débito de atraso gerados a cada Apuracao Diaria de quem participa; saldo e status (Aberto, Compensado, Vencido, Pago, Descontado, Abonado) recalculados a cada mudança; saldo no Employee (`saldo_banco_horas`).
- **Apuracao Diaria** ganhou `he_banco` e `atraso_banco` e, por faixa, a marca "No banco" — a Etapa 10 paga só a HE que não foi para o banco e só desconta o atraso não debitado.
- **Regra Sindical CCT**: "vai para o banco" por faixa de HE (padrão: Útil e Sábado) e "atrasos debitam o banco" (padrão: sim).
- **`Fechamento Banco de Horas`** (submetível, RH Ponto): "Carregar colaboradores" monta as linhas por categoria com ação sugerida; regras: crédito vencido → Pagar; crédito a vencer → Pagar ou Manter; débito → Descontar (só se a CCT permitir), Manter (a vencer) ou Abonar. Submit liquida os movimentos (bloqueia se o banco mudou desde o carregamento); cancelar desfaz. Linhas "Pagar" guardam os minutos por percentual da formação; `minutos_pagos(employee, inicio, fim)` entrega isso à Etapa 10.
- **Alertas:** job diário avisa (Notification Log) os usuários RH Ponto e o gestor sobre créditos que vencem dentro da antecedência da CCT (padrão 30 dias), uma vez por crédito.
- **Rescisão:** salvar Employee desligado com saldo positivo abre inconsistência Alta `banco_horas_rescisao`.
- **Workspace "Ponto"**: card "Banco de horas".

### Decisões (confirmadas com o negócio em 15/10/2026)
1. Vão ao banco só as HE de **dia útil e sábado**; domingo, feriado e folga (100%) são pagos em folha. Configurável por faixa na CCT.
2. **Atrasos e saídas antecipadas debitam** o banco; **faltas** continuam descontadas em folha (e perda de DSR na Etapa 7).
3. Crédito **hora a hora (1:1)**, guardando o percentual da formação para o pagamento se vencer.
4. Prazo **por crédito, a partir da formação** (não ciclo fixo).
5. **Opção "Abonar" no fechamento** (além de Pagar/Manter/Descontar do PRD): sem ela, um débito vencido numa CCT que não permite desconto não teria destino.

### Pendências
- "Saldo vencido pago com o percentual da época (parametrizável)": hoje sempre o percentual da formação; a alternativa (percentual vigente no pagamento) fica para quando o contador pedir.
- Fechamento de Ponto (Etapa 10) deve exigir o Fechamento Banco de Horas no fim do ciclo e transformar as linhas "Pagar" em Additional Salary (BH_PAG).
- Reapurar um dia já liquidado num fechamento não altera os lançamentos dele (ficam congelados); dias de período fechado já não são reapurados.

---

## Etapa 7 — Perfis especiais: horista, professor, instrutor e DSR (15/10/2026)

### Feito
- **Engine:**
  - `dsr.py`: semana seg-dom, contagem de dias úteis/descanso, DSR perdido do mensalista (falta; feriado da semana e atraso se a CCT mandar), DSR do horista, reflexo de HE/adicional noturno no DSR (Súmula 172) em `Decimal`.
  - `professor.py`: remuneração das aulas (Art. 320, 4,5 semanas), DSR 1/6 (Súmula 351), hora-atividade %, janelas e seu valor, desconto de aula não dada com reflexo no DSR, apuração do dia contra a Grade de Aulas (aula dada, recesso, limite de aulas por dia).
  - `intermitente.py`: proporcionais por convocação (férias 1/12, terço 1/36, 13º 1/12, DSR 1/6 — a validar com o contador).
  - Horista/intermitente em `apurar_dia`: trabalhado até 8h é normal, acima é HE; domingo/feriado é HE; sem marcação não há falta.
- **Casos dourados:** T10 (DSR), T11, T12 e T18 verdes no engine; T10 e T13 também ponta a ponta no Frappe.
- **DocTypes:** `Grade de Aulas` (aulas por dia da semana, período letivo, recessos; sem sobreposição de aulas nem de períodos), `Configuracao Apuracao` (flag do intermitente, antecedência e bloqueio do CREF) e `DSR Semanal` (consolidação da semana, atualizada a cada dia apurado).
- **Apuração no Frappe:** perfil Professor apurado pela Grade (aulas previstas/dadas/não dadas, janelas, recesso e férias escolares sem falta; abono do dia vale como recesso); Horista apurado; Intermitente só com a flag ligada.
- **Instrutores:** job diário do CREF (vencido → inconsistência Média, ou Alta se a configuração mandar bloquear; a vencer em 30 dias → notificação única ao RH e ao gestor; renovado → resolve); Perfil de Jornada avisa intervalo > 2h sem "permite intervalo estendido" (a apuração já gera `intervalo_superior_2h` desde a Etapa 4).

### Decisões (confirmadas com o negócio em 15/10/2026)
1. **Dias úteis = todos exceto domingos e feriados** (sábado é útil). O T11 do PRD (5 dias úteis) passa no engine porque os dias úteis são entrada da função; no Frappe, uma semana sem feriado tem 6.
2. **DSR perdido do mensalista = 1/30 do salário** = divisor x 2 minutos (440 min no divisor 220), independentemente do número de faltas na semana; com "perde feriado da semana", soma um DSR por feriado em dia útil.
3. **Aula dada = presença do início ao fim**, com a tolerância por marcação da CCT nas pontas.
4. **Reflexo da Súmula 172 sobre toda HE e adicional noturno pagos no mês** (HE que foi ao banco não entra).
5. **Atraso que foi para o banco de horas não conta para perda de DSR.**
6. **Professor fora do período letivo de qualquer grade = férias escolares** (sem falta); sem grade nenhuma = não apurado.
7. **"Bloqueio" do CREF vencido** = inconsistência Alta, que bloqueará o Fechamento de Ponto (Etapa 10).

### Pendências
- Recessos ficam na Grade de cada professor; se a escola quiser um calendário único, criar um "Calendário Escolar" por empresa.
- Descanso semanal de 35h (pendente desde a Etapa 4): exige olhar a semana e a segunda-feira seguinte; não implementado.
- Valores em R$ (aulas, DSR do professor, hora-atividade, janelas, reflexos, proporcionais do intermitente): valoração na Etapa 10.

---

## Etapa 8 — Atestados, CID e alerta INSS (16/10/2026)

### Feito
- **Engine** (`engine/previdenciario.py`): grupo do CID (3 primeiros caracteres), "mesma doença" por grupo ou correlação manual (union-find), cadeias pelo prazo de 60 dias após o retorno, soma de dias distintos (sobrepostos contam uma vez) e data do 16º dia. Testes: T14, virada de mês e de ano, fevereiro bissexto, sobreposição, exatamente 15 dias, CID ausente com e sem correlação, grupos diferentes, correlação entre grupos.
- **`Atestado Medico`** (submetível; `track_changes` e `track_views` para o log de acesso): CID opcional, grupo automático, correlação manual com atestado da mesma pessoa, médico emitente (nome, conselho, número, UF), "relacionado ao trabalho". Ao submeter: Leave Application aprovada do tipo "Atestado Médico" (fixture; só para os dias ainda sem licença, para aceitar atestados sobrepostos), abono dos dias na apuração e recálculo do alerta. Cancelar desfaz tudo.
- **`Alerta Previdenciario`**: um por cadeia que passa de 15 dias (chave = primeiro atestado), no vínculo do atestado que contém o 16º dia; lista dos atestados; rascunho do S-2230 (JSON) com `cpfTrab`, matrícula, `dtIniAfast`, `codMotAfast` (01 trabalho / 03 não relacionado), `infoAtestado` com CID e emitente. Notifica RH Ponto e RH Saúde. Pendente até o RH decidir (Encaminhado ao INSS / Descartado, com ação obrigatória e registro de quem decidiu); cadeia desfeita vira Cancelado. `alertas_pendentes(company, inicio, fim)` entrega à Etapa 10 o bloqueio do fechamento.
- **Soma por CPF:** atestados de todos os vínculos da pessoa entram na mesma regra (PRD 4.3).
- **LGPD (PRD 3.7):** CID, grupo, correlação, anexo e dados do médico em permlevel 1 (só RH Saúde e System Manager); RH Ponto registra datas sem ver o CID; o CID nunca vai para a Leave Application; anexo convertido em arquivo privado e bloqueado para quem não é RH Saúde (hook `has_permission` de File); gestores não acessam atestados nem alertas.
- **Configuracao Apuracao:** gerar Leave Application (padrão sim) e o Leave Type usado. **Leave Application** ganhou o link `atestado_medico` (adiado desde a Etapa 1).
- **Workspace:** atalho "Alertas INSS pendentes" e card "Saúde (RH Saúde)".

### Decisões
1. **60 dias contados do retorno do afastamento anterior** (Decreto 3.048, Art. 75, §§4º-5º), confirmado com o negócio; a cadeia se estende enquanto houver afastamentos dentro desse prazo.
2. **Atestado sem CID só soma por correlação manual** do RH Saúde.
3. **`dtIniAfast` do rascunho = início do atestado que contém o 16º dia**; a data de encaminhamento ao INSS vai em "informativo". O enquadramento exato no eSocial deve ser conferido pela contabilidade.
4. **Atestado abona o dia inteiro** na apuração (como o abono do tratamento) e, para professor, conta como recesso (sem falta de aula).

### Pendências
- Validar com a contabilidade o preenchimento do S-2230 nos casos de soma de atestados (Seção 13, item 6: critério de doença correlata com Medicina do Trabalho).
- Mascaramento de CPF/PIS em listagens para perfis não-RH (PRD 3.7) continua pendente.

---

## Etapa 9 — Benefícios e premiações (16/10/2026)

### Feito
- **Engine:** `beneficios.py` (VA/VR proporcional ou fixo, ausências que reduzem o benefício por tipo — falta, atestado, afastamento, férias, abono —, desconto por dia configurável, coparticipação, aviso acima de 20% do PAT) e `premiacao.py` (condições métrica/operador/limite combinadas com "Todas" ou "Qualquer", com detalhe por condição).
- **Casos dourados:** T15 (0 faltas e 14 min de atraso: prêmio devido) e T16 (1 falta: prêmio perdido) no engine e ponta a ponta; aceite "VA proporcional desconta falta e não desconta atestado".
- **DocTypes:** `Regra de Beneficio` e `Regra de Premiacao` (empresa, vigência sem sobreposição no mesmo escopo, cargos), `Condicao Premiacao`, `Avaliacao Mensal` (métricas do mês, benefícios com valor e coparticipação, prêmios devidos com o Salary Component e o detalhe das condições).
- **Métricas do mês** (`apuracao/beneficios.py:metricas_do_mes`) a partir das Apuracoes Diarias: dias previstos, trabalhados, faltas injustificadas, minutos de atraso, atestados e dias de atestado, férias, afastamentos, abonos, HE e aulas não dadas.
- **`avaliar_mes(company, ano, mes)`** (RH, em segundo plano) e `avaliar_colaborador` (reavaliar substitui a avaliação do mês).
- **Apuração:** dias com **Leave Application aprovada** (férias, afastamentos e outras licenças) agora são abonados — antes viravam falta. A Configuracao Apuracao ganhou o Leave Type de férias, usado para classificar as ausências.
- **Workspace:** card "Benefícios e prêmios".

### Decisões
1. **Benefício como informação + desconto:** o valor do VA/VR é registrado (crédito no cartão, fora da folha); vai para a folha só a coparticipação (rubrica VA_DESC, Etapa 10).
2. **VA fixo:** desconto por dia de ausência = valor mensal ÷ dias previstos, salvo valor definido na regra.
3. **Abono do dia (tratamento) conta como trabalhado** no benefício, salvo se a regra marcar "desconta abono".
4. **Atraso no prêmio:** a métrica `minutos_atraso` usa o atraso total do mês, inclusive o que foi debitado do banco de horas (o prêmio mede assiduidade).
5. **Regra do mesmo benefício (VA ou VR) ou do mesmo prêmio** não pode ter vigências sobrepostas para cargos em comum.

### Pendências
- Natureza do prêmio (liberalidade × previsto em CCT) e incidências do VA/VR: validar com o contador (Seção 13, item 5) ao configurar os Salary Components na Etapa 10.
- Avaliação mensal automática: será disparada pelo Fechamento de Ponto (Etapa 10); hoje é manual (`avaliar_mes`).

---

## Etapa 10 — Fechamento, valoração, Additional Salary e espelho (16/10/2026)

### Feito
- **Engine `valoracao.py`:** minutos -> R$ por rubrica em `Decimal`, arredondamento só no valor final de cada rubrica. Valor-hora = salário vigente / divisor. Rubricas: HE50 (faixas < 100%), HE100, ADN (sobre minutos fictos), DSR_HE (Súmula 172), HORAS e DSR_HOR (horista/intermitente), AULAS, DSR_PROF, HATIV, JANELA (professor), INTRA_IND (+50%), INTER (HE útil), BH_PAG (percentual da formação), PREMIO, FALTA (minutos x valor-hora + aulas não dadas), ATRASO (sem o que foi ao banco), DSR_DESC (DSR perdido + reflexo das aulas não dadas), VA_DESC (coparticipação). Casos T5 (R$ 30,00), T12 e T18 no engine.
- **Salary Components** da Seção 9.4 + HORAS como fixtures (18).
- **`Fechamento de Ponto`** (submetível): "Calcular prévia" (colaboradores, lançamentos com memória de cálculo e pendências); no submit, valida as **pendências bloqueantes** (inconsistências altas abertas, alertas previdenciários pendentes, banco de horas com saldo vencido sem decisão, dias aguardando reapuração, colaborador sem Salary Structure Assignment), roda a Avaliação Mensal (mês inteiro), recalcula, grava o **hash SHA-256** (apurações + lançamentos + versão), gera um **Additional Salary submetido por colaborador x rubrica** (`ref_doctype`/`ref_docname`, `origem_fechamento`, `minutos_base`, `overwrite_salary_structure_amount`), **trava o período** (`Company.ponto_fechado_ate`) e gera os **Espelhos de Ponto**.
- **Reabertura versionada:** cancelar (bloqueado se houver Salary Slip submetido no período) cancela os Additional Salary, destrava o período e marca os espelhos como substituídos; a correção (amend) vira versão 2 com motivo obrigatório. T17: fechar, reabrir e fechar de novo mantém o mesmo número de Additional Salary.
- **Travas do período fechado:** coleta, tratamentos, reapuração e atestados não alteram dias fechados; **regras com vigência usada em período fechado** (CCT, Perfil, Grade, Benefício, Premiação) só aceitam encerrar a vigência depois do último dia fechado (pendência da Seção 3.6 desde a Etapa 1).
- **`Espelho de Ponto`** (imutável, por colaborador e fechamento): dias com previsto, marcações, marca de tratamento, normais, HE, falta, atraso, noturno e ocorrências; totais (normais, faltas, atrasos, HE por faixa paga/banco, noturnas reais e fictas, DSR perdido, banco de horas anterior/créditos/débitos/atual); Print Format com área de assinatura e os hashes do espelho e do fechamento no rodapé; PDF validado com o site no ar.
- **Divergência Secullum x Frappe:** rota `Calcular/SomenteTotais` no cliente HTTP e no mock; parser "HH:MM"; mapeamento coluna -> categoria configurável na Configuracao Secullum; job que grava `Divergencia Totais Secullum` por colaborador e categoria (botão no Fechamento).
- **Ponta a ponta:** apuração -> fechamento -> Additional Salary -> **Payroll Entry -> Salary Slip** com "Horas Extras 50%" R$ 30,00, "DSR s/ HE" R$ 4,62, "Desconto Faltas" R$ 80,00 e "Desconto DSR" R$ 73,33.
- **Workspace:** atalho "Fechamentos" e card "Fechamento e folha".

### Decisões (confirmadas com o negócio em 16/10/2026)
1. **Falta = minutos x valor-hora** (PRD 5.9): 480 min x R$ 10,00 = R$ 80,00 por dia.
2. **Rubrica HORAS** para as horas normais de horista e intermitente.
3. **Salário vigente = `base` do Salary Structure Assignment** submetido mais recente até o fim do período; sem ele, o fechamento bloqueia.
4. **HE entre 50% e 99% vai na rubrica HE50** (com a memória de cálculo por faixa); 100% ou mais, na HE100.
5. **INTER usa o percentual de HE de dia útil da CCT** (OJ 355).
6. **Período de no máximo um mês** por fechamento; o DSR Semanal entra no mês em que a semana termina (domingo).

### Achados técnicos
- O `frappe.copy_doc` do servidor ignora `no_copy` por padrão (o amend da tela respeita); os links para Additional Salary e Espelho foram marcados `no_copy` e são limpos no rascunho.
- O `submit` do Payroll Entry faz `frappe.db.commit()` ao criar os holerites; o teste neutraliza o commit para não gravar dados no site (uma execução anterior chegou a gravar dados de teste, que foram removidos).
- O PDF depende de o site responder (estilos baixados pelo `wkhtmltopdf`); ver `docker/README.md`.

### Pendências (para o contador/jurídico)
- Incidências INSS/FGTS/IRRF de cada Salary Component (só `is_tax_applicable` foi marcado; INTRA_IND como indenizatório).
- Valor-hora sobre o salário-base: confirmar se adicionais fixos (insalubridade etc.) entram na base de HE.
- Limite de 100 consultas por hora por banco na divergência de totais: empresas com mais de 100 colaboradores precisam rodar em partes.

---

## Etapa 11 — Endurecimento e entrega (14/10/2026)

### Feito
- **Teste de carga** (`utils/carga.py`): cria N colaboradores com batidas de D dias (3% de faltas, 2% de marcações ímpares), apura pela fila e desfaz tudo. `perfilar()` dá o cProfile.
  - Linha de base: 8,4 dias/s (500 × 31 ≈ 31 min). Resultado final: **500 × 31 = 15.500 dias em 199 s (77,9 dias/s), num único processo**. Antes do último ajuste: 565 s.
- **Otimizações:**
  - **Modo lote** (`apuracao/lote.py`): cache por job do colaborador, perfil/CCT vigentes, feriados, vínculos, configurações e período fechado.
  - Batidas, tratamentos, atestados e licenças **pré-carregados por colaborador** para a janela do lote.
  - DSR da semana e recálculo do banco de horas **adiados** para o fim de cada colaborador.
  - Commit e savepoint por colaborador (um erro num dia não derruba o lote).
  - A fila é dividida em **jobs de 50 colaboradores** (`frappe.enqueue` por chunk; workers `long` em paralelo). `apurar_periodo` usa o mesmo despacho.
  - Consultas do caminho de cada dia trocadas de `frappe.get_all` por `frappe.db.get_values` (`lote.consultar`). O `get_all` do Frappe v15 valida cada SQL com sqlparse, o que custava ~7 ms por consulta.
  - Sem aviso em tempo real (socket.io) por documento salvo no modo lote (`lote.silenciar`). Gravação de `he_banco`/`atraso_banco` só quando muda.
- **Permissões revisadas** (`docs/permissoes.md`, gerado dos JSONs).
  - Novo `engine/tests/test_permissoes.py`: Colaborador só lê; Gestor nunca submete/cancela; saúde, folha e configurações só para o RH; permlevel 1 só para RH Saúde; todo DocType por colaborador visível a papéis restritos tem filtro de linha.
  - **Corrigido:** Espelho de Ponto não tinha filtro por colaborador. Teste Frappe novo: o colaborador só vê o próprio espelho.
- **Botão "Reapurar período"** no Fechamento de Ponto em rascunho. Antes, `apurar_periodo` não tinha tela.
- **Documentação:** `docs/manual_rh.md`, `docs/manual_gestor.md`, `docs/implantacao.md`, `docs/checklist_validacao.md` (PRD Seção 13, itens 1-10 com o que está implementado e o que validar) e `docs/permissoes.md`.
- **Corrigido (achado pelos seeds):** o perfil Professor ignorava feriados: num feriado, as aulas da grade viravam "aula não registrada" e seriam descontadas. Agora o feriado da Holiday List vale como dia sem aulas devidas (tipo de dia "Feriado"). Teste novo no engine.
- **Seeds de exemplo** (`utils/seeds.py`, `criar_exemplos`/`remover_exemplos`):
  - **Escola Exemplo Curitiba/PR:** CCT de professores (hora-aula 50 min, hora-atividade 20%, janela) e de auxiliares (banco semestral); perfis Professor e Fixa 44h; grades com recesso de julho; VA proporcional com coparticipação.
  - **Academia Exemplo Vitória/ES:** CCT com intervalo reduzido e banco anual; perfis Fragmentada (intervalo estendido), Fixa e Horista; instrutores com CREF (um vencendo em 10/11/2026); VR fixo; prêmio assiduidade.
  - Feriados nacionais, estaduais e municipais de 2026. Todos os valores são fictícios.

### Decisões
1. **Meta de desempenho medida num processo só** (um worker). Em produção, os chunks de 50 colaboradores permitem paralelizar com mais workers `long`.
2. **Cache só dentro do modo lote:** ações da tela (tratamento aprovado, atestado) continuam lendo tudo na hora, sem risco de dado velho.

### Pendências
- **Professor que dá aula em feriado:** hoje as marcações contam como trabalhado, mas não geram pagamento extra. Definir com o jurídico (CCT) se a aula em feriado é paga em dobro.
- Mascaramento de CPF/PIS em listagens para perfis não-RH (PRD 3.7).
- CI no GitHub (repositório sem remoto) e primeiro commit.
- Validações da Seção 13: ver `docs/checklist_validacao.md`.

---

# PRD de alterações (`docs/PRD-alteracoes.md`)

## Alterações — Etapa 0: cadastros da ES Fitness (15/10/2026)

### Feito
- Script idempotente `utils/config_es_fitness.py:aplicar` (C-01, C-03, C-04, C-07) e guia de conferência para o RH em `docs/etapa0_rh.md`.
- **C-07:** empresa ES Fitness Ltda (Vila Velha/ES, CNPJ 23.620.822/0002-51) e Holiday List 2026-2027 com os feriados nacionais e o estadual N. Sra. da Penha (data móvel: Páscoa + 8).
- **C-01/C-04:** Regra Sindical CCT "SENALBA-ES × SINDELIVRE-ES 2026/2027": vigência 01/05/2026 a 30/04/2027, adicional noturno 25%, banco anual de 12 meses, sem redução do intervalo.
- **C-03:** VR proporcional, descontando falta, atestado, férias, afastamento e abono. Para a ES Fitness, o script só cria a regra se receber o valor do dia (`valor_dia_vr`).
- A academia de exemplo (seeds e site) recebeu as mesmas correções.

### Decisões (15/10/2026)
1. Etapa 0 feita por **script + guia** para o RH conferir.
2. **Feriados municipais de Vila Velha** são cadastrados à mão pelo RH; o script não inventa datas.
3. Ausências que tiram o dia do VR: falta, atestado, férias, afastamento e abono.

### Pendências
- RH: feriados municipais de Vila Velha e valor diário do VR da ES Fitness.
- CCT cl. 22ª (banco de horas pago a 50% na rescisão) não é opção do programa; precisa de requisito novo no PRD de alterações.
- CCT cl. 23ª (intervalo > 2h): continua liberado por Perfil de Jornada ("Permite intervalo estendido").
- O PRD pede cópia em `prd/PRD-alteracoes.md` na pasta do projeto: essa pasta não existe neste ambiente.

## Alterações — Etapa 1: DSR em duas rubricas e engine do VT (15/10/2026)

### Feito
- **AJ-13:** o reflexo no DSR (Súmula 172) sai em duas rubricas, **DSR_HE** (horas extras) e **DSR_ADN** (adicional noturno, novo Salary Component "DSR s/ Adicional Noturno").
  - O componente antigo "DSR s/ HE e Adicional Noturno" foi renomeado para "DSR s/ Horas Extras" pelo patch `patches/renomear_dsr_he.py` (mantém os vínculos de Additional Salary já gerados).
  - Aceite de setembro/2026: HE de R$ 165,00 → DSR_HE R$ 33,00; adicional noturno de R$ 59,86 → DSR_ADN R$ 11,97.
- **Código da rubrica na folha (Prosoft):** novo campo "Código na folha" no Salary Component, preenchido no `after_migrate` só quando vazio (HE100 163, ADN 170, DSR_ADN 9188, DSR_HE 9189, HORAS 2, DSR_HOR 3). Aparece em cada lançamento do Fechamento de Ponto.
- **AJ-06, parte 1:** `engine/vale_transporte.py` com dias previstos do mês, acerto do mês anterior, sugestão de carga, desconto de 6% limitado ao benefício (0% para estagiário), média das últimas cargas, travas de 15%/30% e pendências de cadastro (CPF, RG, CartãoGV). Todos os aceites do AJ-06 que não dependem do arquivo estão em `engine/tests/test_vale_transporte.py`.
- Testes: 552 pytest (engine 99%) e 140 Frappe verdes.

### Decisões (15/10/2026)
1. A branch `claude/project-thread-fsnf1q` não estava disponível: AJ-13 e o engine do VT foram refeitos do zero.
2. A geração das linhas do arquivo GVBus fica para quando o layout de 27 campos for enviado (até a Etapa 9).
3. O mapa de códigos da folha é um campo do Salary Component (editável pelo RH), não uma tabela separada.
4. As travas do VT valem só para **aumento** em relação à média; queda não trava (confirmado em 15/10/2026).

### Pendências
- Layout do arquivo GVBus (27 campos).

## Alterações — Etapa 2: opções da CCT e do cargo (15/10/2026)

### Feito
- **Tabela "Parâmetros por cargo" na Regra Sindical CCT** (child `Regra CCT Parametro Cargo`): piso (mensalista R$/mês ou horista R$/hora), carga semanal de referência, adicional noturno do cargo e banco de horas padrão. Validações: cargo repetido, cargo fora da lista de cargos da CCT, noturno abaixo de 20% ou do percentual da CCT, piso mensalista sem carga de referência.
- **AJ-01 (piso):** `engine/piso.py` (piso proporcional = piso x carga do perfil / carga de referência; horista sem proporção). Alerta laranja ao salvar a Salary Structure Assignment; "Avisos (não bloqueiam)" no Fechamento de Ponto; salário vigente e piso lado a lado no cadastro do colaborador.
- **AJ-04 (noturno por cargo):** a valoração usa o percentual do cargo, se preenchido, senão o da CCT (`configuracao_ponto/cargo.py:percentual_noturno`).
- **AJ-05 (banco padrão por cargo):** na admissão e na troca de cargo o colaborador recebe o padrão do cargo. Toda mudança da opção grava "Banco de horas: situação vale a partir de" (`banco_horas_desde`) = 1º dia do mês seguinte; até lá vale a situação anterior. Voltar atrás antes de a mudança valer desfaz a mudança. `banco_horas.participa(employee, data)` passou a receber a data.
- **AJ-15 (interjornada):** percentual próprio na CCT (padrão 50%), no lugar do percentual de HE de dia útil. Campos "Incide INSS / FGTS / férias e 13º" no Salary Component para as rubricas do app; o padrão é aplicado uma vez por componente (INTER, INTRA_IND e VA_DESC sem incidência; as demais com) e depois vale o que o RH mudar.
- **AJ-16 (duplicadas):** opção "Marcações duplicadas: Ignorar automaticamente / Só sinalizar" na CCT. Só sinalizar: inconsistência Alta e dia sem apuração até o tratamento (também no ramo do professor).
- `configuracao_ponto/regras.py:regra_vigente_para` resolve a CCT a partir dos dados do cadastro em edição (troca de cargo antes de salvar).
- Testes: 570 pytest (engine 99%) e 152 Frappe verdes (12 novos em `configuracao_ponto/test_parametros_cargo.py`).

### Decisões (15/10/2026)
1. Parâmetros por cargo numa tabela própria da CCT, e não na `Regra CCT Cargo` (essa tabela também é usada por Benefício e Prêmio).
2. AJ-05: mudança da opção (manual ou por troca de cargo) vale a partir do 1º dia do mês seguinte; na admissão, desde o início; o padrão do cargo vem da CCT vigente na data do cadastro.
3. AJ-15: incidências em campos do Salary Component (para as fórmulas do contador e a exportação); IRRF continua no campo nativo.
4. AJ-16: duplicada no modo "só sinalizar" é inconsistência Alta (bloqueia o fechamento até o tratamento).

### Pendências
- Cadastrar os pisos e o banco padrão de cada cargo na CCT da ES Fitness (RH).
- Contador: conferir as incidências padrão das 19 rubricas.

## Alterações — Etapa 3: feriados (15/10/2026)

### Feito
- **AJ-11 (módulo de feriados):**
  - `integrations/feriados/client.py`: cliente da BrasilAPI (retry em 429/5xx e rede, modo mock com fixture). Modo mock também por "Feriados nacionais em modo mock" na Configuracao Apuracao.
  - DocType **Feriado Regional** (estadual, municipal ou ponto facultativo; data fixa ou móvel = dias depois da Páscoa; fonte/lei). Fixtures dos pontos facultativos nacionais: Carnaval (segunda e terça) e Corpus Christi.
  - Empresa → **Pontos facultativos adotados**: só esses entram na lista da empresa.
  - `apuracao/feriados.py:gerar_feriados(ano, company)` (RH): inclui na lista de feriados do ponto de cada empresa os nacionais obrigatórios + estaduais da UF + municipais do município + facultativos adotados. Não duplica, não traz de volta o que o RH removeu (`Holiday List.datas_removidas`), não mexe em período fechado. Cria a lista "Feriados - {empresa}" se não houver.
  - Job anual (1º/12, 06:00): feriados do ano seguinte + aviso ao RH Ponto para revisar antes de 1º de janeiro.
  - Holiday List: incluir/remover feriado em período fechado é recusado; dias alterados até hoje são marcados para reapuração.
  - Engine `engine/feriados.py`: Páscoa (Meeus), datas fixas/móveis, classificação da fonte (Carnaval e Corpus Christi = ponto facultativo; domingo de Páscoa ignorado), novos sem duplicar.
- **AJ-03 (folga de feriado trabalhado):**
  - CCT: "Feriado trabalhado" (Pagar 100% — padrão / Compensar com folga / Escolher caso a caso) e "Prazo para dar a folga (dias)" (0 = até o domingo da semana do feriado).
  - Tratamento de Ponto tipo **Compensação de feriado** (dia de trabalho = feriado; "Data da folga compensatória"): recusado se a CCT manda pagar 100%, se a folga sai do prazo ou se o dia não é feriado. Aprovar reapura os dois dias.
  - Apuração: feriado compensado → horas normais, sem HE (`Apuracao Diaria.feriado_compensado`); dia da folga abonado (sem falta).
  - Fechamento: no modo "Compensar com folga", feriado trabalhado sem compensação e ainda dentro do prazo é pendência bloqueante; depois do prazo, paga 100%.
- Testes: 599 pytest (engine 99%) e 161 Frappe verdes (9 novos em `apuracao/test_feriados.py`).

### Decisões (15/10/2026)
1. Estaduais e municipais são cadastrados pelo RH (Feriado Regional); o programa não traz datas regionais prontas. N. Sra. da Penha é data móvel (Páscoa + 8): 05/04 em 2027 (o aceite do PRD foi corrigido).
2. Carnaval e Corpus Christi são pontos facultativos (só para a empresa que adotar); o domingo de Páscoa da BrasilAPI é ignorado.
3. Mudança de feriado em período fechado é recusada (reabrir o fechamento).
4. AJ-03: Pagar 100% recusa compensação; Caso a caso paga 100% salvo compensação no prazo; Compensar com folga segura o fechamento até a folga ou o fim do prazo.
5. Uma lista de feriados por empresa, que vai acumulando os anos (o vínculo da empresa não muda na virada do ano).

### Pendências
- Prazo da folga de feriado: a empresa ainda vai definir (padrão: mesma semana).
- RH: cadastrar os feriados estaduais/municipais de cada filial em Feriado Regional e rodar `gerar_feriados`.

## Alterações — Etapa 4: escala do mês, trocas e repouso semanal (15/10/2026)

### Feito
- **Escala Mensal** (por colaborador e mês, `ESC-{employee}-{ano}-{mm}`): cada dia é Trabalho (com horários), Repouso semanal ou Folga compensada. Botão "Preencher pelo perfil". Toda semana inteira precisa de exatamente um repouso (erro). Avisos que não impedem: interjornada < 11h, jornada > 6h sem 1h de intervalo, 7º dia seguido de trabalho, domingos seguidos (próximo domingo precisa ser de folga). Mudança em período fechado é recusada; dias alterados até hoje são reapurados.
- **Troca de Escala** (submetível): linhas livres por colaborador e dia (troca entre dois, cobertura por outro colaborador ou folga sem cobertura). Quem cobre cumpre o horário do colaborador coberto (ou o horário informado). Se uma semana perde o repouso, a troca inclui uma linha marcando outra folga como repouso (ajuste automático, visível). Aprovar muda a Escala do Mês dos envolvidos (guardando a situação anterior); cancelar desfaz. Avisos de descanso e domingos simulando a escala com a troca.
- **Aprovação:** RH ou o Gestor Ponto da equipe (exceção registrada em `engine/tests/test_permissoes.py` e `docs/permissoes.md`).
- **Apuração:** a jornada do dia vem da Escala Mensal (com as trocas) e, sem ela, do Perfil de Jornada (`configuracao_ponto/escala.py:dia_da_escala`).
- **AJ-02:** novo tipo de dia **Folga compensada** (faixa padrão 50%, pode ir para o banco; patch `faixa_folga_compensada` incluiu a faixa nas CCTs existentes). Folga que é o repouso: Domingo/Folga (100%); a outra folga: Folga compensada. Domingo escalado para trabalho é dia útil. Sem escala, o repouso é o domingo, se for folga, senão a primeira folga da semana (ou o dia configurado em "Repouso semanal padrão" no perfil).
- **Domingos (AJ-09):** pelas batidas, inconsistência Média `domingos_sem_folga` quando os domingos trabalhados seguidos chegam ao limite (mulheres 2, homens 3 — campos na Empresa); resolve quando a pessoa folga.
- **Relatório "Escala do Mes"**: calendário por colaborador (horário, R, FC, F), respeitando a equipe do gestor.
- **C-05:** "Apuração de HE por compensação semanal" escondida no perfil (ainda não muda o cálculo); o tipo "Escala" passa a usar a Escala do Mês.
- Testes: 624 pytest (engine 99%) e 168 Frappe verdes (7 novos em `configuracao_ponto/test_escala.py`). Carga 500 × 31: 223 s (meta < 300 s mantida).

### Decisões (15/10/2026)
1. O gestor aprova as trocas da própria equipe (o RH também).
2. Troca flexível: qualquer colaborador pode cobrir, ou ninguém; o sistema avisa (interjornada, intervalo, 7 dias, domingos), mas não impede.
3. HE em domingo escalado para trabalho segue a faixa de dia útil; o 100% fica para o repouso semanal trabalhado.
4. Domingos seguidos: inconsistência Média pelas batidas e aviso na escala.
5. Horista continua com a regra antiga de tipo de dia até a Etapa 6 (AJ-14).

### Pendências
- RH: cadastrar os perfis 5x2 (C-02) e gerar as escalas do mês da recepção.

## Alterações — Etapa 5: descanso semanal de 35h e 7 dias seguidos (15/10/2026)

### Feito
- `engine/descanso_semanal.py`: maior descanso seguido da semana (segunda a domingo, atravessando folgas e a virada da semana), diferença até o mínimo da CCT (`descanso_semanal_minimo`, 35h) e 7º dia seguido.
- **DSR Semanal** ganhou "Maior descanso seguido" e "Descanso suprimido"; abaixo de 35h abre a inconsistência Média `descanso_semanal` no domingo (resolve sozinha quando corrigido).
- **Pagamento (Súmula 110):** a diferença é paga na rubrica **INTER**, com o percentual da interjornada da CCT e as mesmas incidências; a memória de cálculo mostra as duas parcelas.
- **7º dia seguido (OJ 410):** as horas do 7º dia de trabalho seguido viram HE de 100% (tipo de dia "Folga") e abrem a inconsistência Alta `sete_dias_seguidos`.
- Desempenho: as batidas do lote são pré-carregadas com 9 dias de margem (o descanso lê a semana e a vizinhança). Carga 500 × 31: 226 s (sem a margem: 375 s).
- Testes: 633 pytest (engine 99%) e 171 Frappe verdes (3 novos em `apuracao/test_descanso_semanal.py`).

### Decisões (15/10/2026)
1. Descanso semanal suprimido pago junto da INTER (mesma natureza e incidências da interjornada).
2. 7 dias seguidos: o 7º dia é pago a 100% e gera inconsistência Alta.

### Pendências
- Se um dia anterior for reapurado e deixar de ter trabalho, os 6 dias seguintes não são reapurados automaticamente (o 7º dia pode ficar desatualizado até a próxima reapuração do período).

## Alterações — Etapa 6: horista com escala e mínimo de horas (16/10/2026)

### Feito
- **AJ-14 — horista com escala** (Escala do Mês no mês ou semana padrão no Perfil de Jornada "Horista"):
  - dia previsto sem batida = falta das horas previstas (inconsistência Média); sem tolerância (paga o trabalhado; meia jornada não vira falta);
  - folga e fim de semana trabalhados = horas normais; HE só acima de 8h no dia, acima de 44h na semana (`DSR Semanal.he_semanal_minutos`, faixa de dia útil) ou em feriado sem folga compensatória (AJ-03);
  - **FALTA informativa**: vai ao Fechamento de Ponto e ao Additional Salary com a quantidade (minutos) e valor R$ 0,00 (as horas não trabalhadas já não são pagas; a falta conta para DSR e férias na folha);
  - **mínimo de horas** no colaborador (horas, por mês ou semana, "faltas reduzem o mínimo"): a diferença é paga em HORAS, com a memória de cálculo. Mínimo semanal entra no mês em que a semana termina.
  - Horista **sem** escala nem semana padrão continua como antes (domingo trabalhado = HE 100%).
- **AJ-12 — DSR do horista:** CCT "DSR do horista: Semanal (padrão) / Mensal", "Incluir HE na base" (padrão não) e "Falta do horista desconta o DSR" (padrão não). Mensal: horas normais do mês (+ complemento do mínimo) / dias úteis do mês x (domingos + feriados), sem arredondar os minutos no meio.
- **C-06:** o script da ES Fitness liga o DSR mensal na CCT SENALBA/SINDELIVRE.
- Testes: 649 pytest (engine 99%) e 177 Frappe verdes (6 novos em `apuracao/test_horista_escala.py`). Carga 500 × 31: 239 s.

### Decisões (16/10/2026)
1. Falta do horista: HORAS paga só o trabalhado e a FALTA vai com valor zero (só a quantidade).
2. Regra nova de HE só para horista com escala ou semana padrão; os demais mantêm o resultado antigo.
3. DSR do horista semanal por padrão; mensal ligado só na CCT da ES Fitness.
4. Mínimo semanal: a semana entra no mês em que termina.

### Pendências
- AJ-12, aceite de setembro/2026: o PRD dá R$ 268,85 com as horas arredondadas (81,47h); com os minutos exatos (81h28 = 81,4667h) o programa dá R$ 268,84.
- Contador: tirar as horas extras da base do DSR (código 3) na folha de setembro (PRD de alterações, seção 8).

## Alterações — Etapa 7: prêmio com regras SE / E / ENTÃO (16/10/2026)

### Feito
- **Regra de Premiacao → "Regras (SE / ENTÃO)"** (child `Regra Premiacao Regra`): ordem, descrição, SE = Todas (E) ou Qualquer (OU), ENTÃO = Pagar percentual / Pagar valor / Não pagar, ativa. **SENÃO** configurável (padrão: pagar 100%). Vale a primeira regra verdadeira pela ordem.
- **Condições** ganharam "Regra nº" (a que regra pertencem; vazio = formato antigo, tudo ou nada) e "N / horário".
- **Métricas novas** (`engine/premiacao.py`): dias com atraso acima de N min, maior sequência de dias de trabalho seguidos com atraso acima de N min (folga, feriado e dia abonado não quebram nem contam), chegadas depois de HH:MM.
- **Simular** (botão na Regra de Premiacao): colaborador e mês → regra aplicada, valor, detalhe de cada regra e valor de cada métrica.
- **Avaliação Mensal** grava a regra aplicada; o **Espelho de Ponto** mostra os prêmios do mês com a regra aplicada e os números das métricas.
- Mudança de regras vale a partir da nova vigência (a Regra de Premiacao já é versionada por vigência; meses fechados não mudam).
- Regras antigas (sem a tabela de regras) continuam iguais.
- Testes: 660 pytest (engine 99%) e 183 Frappe verdes (6 novos em `apuracao/test_premio_regras.py`).

### Decisões (16/10/2026)
1. Um conector por regra (todas = E ou qualquer = OU); para misturar, cria-se outra regra na ordem.
2. "Dias seguidos" com atraso = dias de trabalho seguidos.
3. Atestado pode reduzir o prêmio (decisão da empresa no PRD; risco registrado).

## Alterações — Etapa 8: custeio do benefício social da CCT (18/10/2026)

### Feito
- `engine/custeio_cct.py`: quem conta no mês de referência (vínculo no mês; afastado pelo INSS até o 12º mês; estagiário fora), total, vencimento (mês seguinte, dia da CCT) e início da cobrança.
- **Regra Sindical CCT → "Custeio do benefício social"**: valor por trabalhador, dia do vencimento, início da cobrança.
- **Relatório "Contribuicoes da CCT"** (Reports): por empresa e CCT, trabalhadores do mês de referência (padrão: mês anterior), valor, total e vencimento.
- **E-mail todo dia 1º** (07:00) com o relatório da folha anterior para os e-mails de "Configuração Apuração → Custeio da CCT" (vazio: usuários RH Ponto). A verba nunca vira desconto em folha.
- Script da ES Fitness: R$ 26,00 por trabalhador, vencimento dia 10, cobrança a partir de 10/08/2026.
- Testes: 665 pytest (engine 99%) e 186 Frappe verdes (3 novos em `apuracao/test_custeio_cct.py`).

### Decisões (16/10/2026)
1. Contagem pelo cadastro ativo no mês de referência (inclui afastados), tirando os afastados pelo INSS (Alerta Previdenciário "Encaminhado ao INSS", desde o 16º dia) há mais de 12 meses.
2. Só empregados CLT: estagiário (tipo de remuneração "Estagiario" ou tipo de emprego "Intern") não conta; aprendiz conta.

### Pendências
- O tipo de emprego "Intern" do HRMS tira o colaborador da contagem: conferir o cadastro dos empregados.

## Alterações — Etapa 9: vale-transporte, telas e folha (18/10/2026)

### Feito
- **Colaborador → Vale-transporte**: usa VT, declaração de recusa, CartãoGV, RG e órgão emissor, tarifa 1/2 e passagens por dia. **CPF, RG e CartãoGV no nível de permissão 2** (só RH Ponto, RH Saúde, HR Manager e System Manager; o `after_migrate` cria as permissões copiando as do Employee para Custom DocPerm).
- **Tarifa VT** (por empresa, código GVBus, valores com vigência).
- **Carga de VT** (por empresa e mês de uso, submetível = confirmar depois da compra no portal):
  - "Gerar sugestão": dias de trabalho do mês (Escala do Mês ou perfil, sem feriados e sem ausências já lançadas) menos o acerto do mês anterior (dias da carga anterior em que a pessoa não trabalhou); valor = dias x tarifas vigentes.
  - Média das últimas cargas confirmadas (3 a 6 meses, Configuração Apuração); aumento a partir de 15% pede motivo; acima de 30% trava até a liberação do **Gestor DP** (papel novo). Queda não trava.
  - Sem CPF válido, RG ou CartãoGV: "Erro de cadastro" (fora do arquivo e do total). "Inativo a partir de" limita os dias.
  - Dias editáveis com justificativa; **edição em lote** (filtros por cargo, departamento, perfil, nome/CPF ou linhas selecionadas): mudar tarifa, passagens por dia, abonar/descontar dias, inativar. Tudo no **Log Carga VT** (usuário, data, valor anterior, novo e justificativa), além do histórico de versões.
  - Cancelar uma carga de mês com o ponto fechado é recusado.
- **Folha:** VT (informativo, componente fora do total) e **VT_DESC** (percentual por tipo de colaborador na Configuração Apuração; padrão 6%, estagiário 0%; horista: sobre as horas pagas no mês), a partir da carga confirmada do mês.
- "Emitir arquivo GVBus" avisa que o layout está pendente (`payroll_handoff/vale_transporte.py:linhas_do_arquivo`).
- Testes: 678 pytest e 194 Frappe verdes (8 novos em `payroll_handoff/test_vale_transporte.py`).

### Decisões (18/10/2026)
1. Arquivo GVBus fica para quando o layout chegar.
2. VT informativo + VT_DESC na folha.
3. Papel novo **Gestor DP** libera as cargas travadas; o RH Ponto edita e confirma.
4. CPF, RG e CartãoGV restritos ao RH por nível de permissão.

### Pendências
- Layout do arquivo GVBus (27 campos) e endereço/CEP do colaborador para o arquivo.
- As permissões do Employee passaram a ser Custom DocPerm (cópia das padrão): mudanças futuras do HRMS nas permissões do Employee não entram sozinhas.

## Alterações — Etapa 10: adicional de insalubridade ou periculosidade (18/10/2026)

### Feito
- `engine/adicional_risco.py`: validação (periculosidade só 30%; insalubridade 10/20/40% ou aviso), valor mensal, 1/30 por dia de falta (mensalista), horas pagas / 220 (horista), sem acumular (vale o maior), EPI que neutraliza = sem pagamento.
- **Regra de Adicional de Risco** (vigência, cargos e/ou colaboradores, tipo, percentual, base = salário mínimo vigente / salário base / piso da CCT, laudo com arquivo, número, data e validade, "EPI neutraliza"). **Salario Minimo** com vigência.
- **Folha:** rubricas **INSALUB** e **PERIC**; o adicional entra no valor-hora da HE, do adicional noturno, do banco pago e da interjornada (OJ 47). Laudo vencido ou ausente: aviso no Fechamento de Ponto.
- Aceites: R$ 1.800,00 a 20% = R$ 360,00 (1 falta: R$ 348,00); mínimo R$ 1.621,00 = R$ 324,20 (1 falta: R$ 313,39); periculosidade de 20% recusada.
- Testes: engine 590+ e 6 Frappe novos em `configuracao_ponto/test_adicional_risco.py`.

### Decisões (18/10/2026)
1. "EPI neutraliza" marcado: o adicional não é pago.

### Pendências
- RH: cadastrar o salário mínimo vigente e a regra de insalubridade do ASG com o laudo (C-08).

## Alterações — Etapa 11: EPI e uniforme (18/10/2026)

### Feito
- **Módulo novo `Seguranca Trabalho`** (`seguranca_trabalho/`, em `modules.txt`).
- **Item de Seguranca** (EPI ou uniforme; CA e validade; troca a cada N dias; valor; cargos — vazio = todos).
- **Entrega de EPI** (submetível; entrega ou devolução; motivo admissão/troca/perda/dano; filial do estoque). Confirmação pelo colaborador no sistema ("Confirmar recebimento", só o próprio usuário) ou ficha assinada anexada. **Ficha de EPI** (print format) com o histórico e a declaração da NR-6.
- **Entrada de EPI** (submetível) e estoque por filial = entradas − entregas + devoluções (aviso na entrega sem saldo).
- **Alertas diários** (`seguranca_trabalho/alertas.py:verificar_epi`): sem primeira entrega após N dias da admissão (Configuração Apuração, padrão 5), troca vencida (no dia N+1), CA vencido e devolução pendente na demissão. Cada um é inconsistência Média (some quando resolvida) e notificação ao RH e ao gestor na primeira vez.
- **Desconto só por dano doloso:** na entrega por dano, o RH marca "Dano doloso" com valor e justificativa (decisão registrada) → rubrica **DESC_EPI** no fechamento. Sem isso, nunca há desconto.
- Gestor vê as entregas da equipe; colaborador vê as próprias (filtros de linha).
- Testes: 7 Frappe em `seguranca_trabalho/test_epi.py` + engine `engine/epi.py`.

### Decisões (18/10/2026)
1. Estoque por filial (Branch). 2. Confirmação por PDF assinado ou pelo colaborador no sistema. 3. Alertas = notificação + inconsistência Média. 4. Desconto por dano doloso com decisão registrada (DESC_EPI).

## Alterações — Etapa 12: ASO e treinamentos (18/10/2026)

### Feito
- **ASO** (admissional, periódico, retorno, mudança de risco, demissional; data; próximo vencimento — vazio sugere 1 ano; resultado, médico, CRM e anexo em **permlevel 1**, só RH Saúde e System Manager).
- **Tipo de Treinamento** (validade em meses, cargos — vazio = todos) e **Treinamento Realizado** (validade calculada; certificado).
- **Alertas diários** (`verificar_aso_treinamentos`): aviso único ao RH e ao gestor 30 dias antes do vencimento; vencido = inconsistência Média `aso_vencido` / `treinamento_vencido` (some com o novo registro) e linha nos "Avisos (não bloqueiam)" do Fechamento de Ponto.
- Testes: 5 Frappe em `seguranca_trabalho/test_aso.py` + engine `engine/aso.py`.

### Decisões (18/10/2026)
1. ASO vencido não bloqueia o fechamento (aviso). 2. Vencimento informado pelo RH (PCMSO), com sugestão de 1 ano.

## Alterações — Etapa 13: estágio, regras puras (18/10/2026)

### Feito
- `engine/estagio.py` (100% de cobertura) e constantes em `engine/defaults_legais.py`: limites por nível de ensino (6h/30h superior, profissional de nível médio e médio regular; 4h/20h educação especial e fundamental EJA), erros do TCE (carga diária/semanal, cadeia de aditivos acima de 24 meses salvo PcD, não obrigatório sem bolsa ou auxílio-transporte, supervisor com mais de 10, fim antes do início), aviso de seguro, dia de prova (metade da jornada, para baixo), meses completos e saldo de recesso (2,5 dias/mês), datas de alerta (30/15/5), relatórios semestrais devidos, proporção no quadro (art. 17) e desconto da bolsa (dia = bolsa/30; minuto = bolsa/(carga semanal x 5)/60).
- Todos os testes mínimos da etapa no `engine/tests/test_estagio.py`.

## Alterações — Etapa 14: estágio no motor de apuração (18/10/2026)

### Feito
- `EntradaDia.estagio`, `EntradaDia.limite_diario_estagio` e `ResultadoDia.excesso_estagio`. Com a flag: o que passa do previsto (ou da carga diária do TCE) vai para `excesso_estagio`, nunca HE nem banco, com inconsistência Alta `excesso_jornada_estagio`; sem intervalo indenizado nem interjornada paga; noturno só registrado; atraso e falta normais. Sem a flag, nada muda.
- Tipos novos no Select de Inconsistencia de Ponto: `excesso_jornada_estagio`, `excesso_semanal_estagio`, `tce_vencido`, `relatorio_estagio_pendente`, `seguro_estagio_vencido`.
- Testes em `engine/tests/test_apuracao_estagio.py` (651 pytest no total).

## Alterações — Etapa 15: estágio, módulo e cadastros (18/10/2026)

### Feito
- **Módulo novo `Estagio`** (`estagio/`): Instituicao de Ensino, Agente de Integracao (fixtures CIEE-ES e IEL-ES), **Termo de Compromisso de Estagio** (submetível; nível de ensino, obrigatório, PcD, vigência, carga diária/semanal, dia de prova, bolsa, auxílio-transporte, supervisor, seguro, TCE assinado, termo aditivo por `tce_anterior`) e a filha **Calendario Academico Estagio** (prova, férias escolares, suspensão de calendário com "abonar os dias").
- Validações pelo engine (Etapa 13) e sem sobreposição de TCEs do mesmo estagiário; `estagio/tce.py:get_tce_vigente(employee, data)`.
- Ao submeter: o colaborador vira "Estagiario" (nova opção do tipo de remuneração), tipo de emprego "Intern", e sai do banco de horas na hora.
- **EST-03:** perfil com dia acima da carga diária ou semana acima da semanal do TCE é recusado (no submit do TCE e ao trocar o perfil do estagiário); perfis Horista, Professor e Intermitente não servem para estagiário.
- Gestor vê os TCEs da equipe; colaborador vê só o próprio.
- **Correção encontrada nos testes:** o HRMS cria User Permission de Employee para o usuário do colaborador, e um segundo link para Employee (gestor, supervisor, cobrindo) escondia os registros do próprio colaborador. Todos esses links passaram a ignorar a User Permission (a visibilidade por linha é do app); teste em `engine/tests/test_permissoes.py` e regressão em `apuracao/test_visibilidade.py`.
- Testes: 7 Frappe em `estagio/test_tce.py`.

## Alterações — Etapa 16: apuração do estagiário no Frappe (18/10/2026)

### Feito
- Adaptador: estagiário ("Estagiario") com TCE vigente → `EntradaDia.estagio` e limite diário do TCE (TCE em `lote.memo`). Dia de prova (calendário do TCE, com "reduz a jornada") = primeira metade da jornada prevista; suspensão de calendário marcada para abonar = dia abonado.
- `Apuracao Diaria.excesso_estagio`; semana acima da carga semanal do TCE = inconsistência Alta `excesso_semanal_estagio` no domingo.
- Estagiário não gera DSR Semanal nem Banco de Horas Movimento. Mudar o calendário acadêmico (TCE submetido) reapura os dias afetados.
- Testes: 5 Frappe em `estagio/test_apuracao_estagio.py`. Carga 500 × 31: 211 s.

## Alterações — Etapa 17: recesso do estagiário (18/10/2026)

### Feito
- Leave Type **Recesso de Estagio** (fixture). `estagio/recesso.py`: saldo = 2,5 dias por mês completo da cadeia de TCEs − recessos aprovados; Leave Application acima do saldo é recusada; fora das férias escolares do calendário, aviso; sem bolsa, aviso de recesso não remunerado. Saldo somente leitura no TCE, atualizado ao aprovar/cancelar. O dia aprovado já fica abonado na apuração.
- Testes: 3 Frappe em `estagio/test_recesso.py`.

## Alterações — Etapa 18: relatórios semestrais e alertas do estágio (18/10/2026)

### Feito
- DocType **Relatorio de Estagio** (TCE, período, relatório do estagiário, avaliação do supervisor, entrega, enviado à instituição).
- Job diário `estagio/alertas.py:verificar_estagios`: TCE vencendo em 30/15/5 dias (notificação ao RH e ao supervisor), TCE vencido com batida (`tce_vencido`, Alta), seguro vencido (`seguro_estagio_vencido`, Alta), relatório no 5º mês (aviso) e semestre vencido sem relatório (`relatorio_estagio_pendente`), cadeia chegando a 24 meses (aviso 60 dias antes), TCE encerrado com saldo de recesso (aviso para pagar o proporcional). Erros viram log.
- Termo aditivo recusado se houver relatório semestral vencido sem anexo na cadeia. Proporção no quadro (art. 17): aviso na gravação do TCE.
- Testes: 5 Frappe em `estagio/test_alertas_estagio.py`.

### Decisões (18/10/2026)
1. `relatorio_estagio_pendente` com severidade **Média** (não bloqueia o fechamento) — o PRD não define; confirmar.

## Alterações — Etapa 19: folha do estagiário (18/10/2026)

### Feito
- `engine/valoracao.py`, ramo de estágio: só **BOLSA_DESC** (falta = bolsa/30; atraso = bolsa/(carga semanal x 5)/60) e o VT (com 0% de desconto). Nunca HE, ADN, DSR, banco, intrajornada ou interjornada.
- O Fechamento de Ponto usa a bolsa e a carga semanal do TCE vigente. Salary Components novos: **BOLSA_DESC** e **RECESSO_EST** (26 no total); Salary Structure "Estágio" documentada em `docs/implantacao.md`.
- Aceite: bolsa R$ 1.200,00, 1 falta e 30 min de atraso → BOLSA_DESC R$ 44,00 e nenhuma outra rubrica (`estagio/test_folha_estagio.py`).

### Pendências
- RECESSO_EST (recesso proporcional no fim do estágio) é lançado pelo RH a partir do aviso do job diário.

## Alterações — Etapa 20: documentação final (18/10/2026)

### Feito
- `docs/manual_rh.md`: escala do mês e trocas, feriados, opções da CCT por cargo, horista com escala, prêmio SE/ENTÃO, vale-transporte, insalubridade, EPI e uniforme, ASO e treinamentos, estagiários.
- `docs/manual_gestor.md`: escala e trocas (aprovação do gestor).
- `docs/implantacao.md`: papéis, fixtures, 26 Salary Components, permissões do Employee (nível 2), Salary Structure "Estágio".
- `docs/checklist_validacao.md`: decisões do PRD de alterações a validar com jurídico e contador.
- `docs/permissoes.md`: matriz regenerada (41 DocTypes).
- Situação final: 806 pytest (engine 99%) e 234 testes Frappe verdes; carga 500 × 31 em 211 s.

### Pendências gerais do PRD de alterações
- Layout do arquivo GVBus (27 campos).
- C-02: o RH cadastra os perfis 5x2 e as escalas do mês; C-07: feriados municipais de Vila Velha; C-03: valor diário do VR.
- Confirmar: severidade de `relatorio_estagio_pendente` (Média).

## Documentação de regras por cargo e ambiente de teste no Windows (18/10/2026)

### Feito
- `docs/regras_por_cargo.md`: todas as regras e parâmetros. A **Regra padrão para todos os cargos** fica numa única seção (cadastro, marcações, HE, feriados, noturno, intervalos, escala, faltas/DSR, banco, atestados, benefícios, VT, saúde e segurança, fechamento), com valor legal x ES Fitness e onde muda. Depois, só as diferenças de recepcionista, ASG, instrutor horista, estagiário, professor, outros mensalistas e intermitente.
- `docs/manual_teste_windows.md`: passo a passo com 14 cenários de batida conferidos (setembro/2026), correção, fechamento com os valores esperados (proventos R$ 2.162,85, descontos R$ 132,00, 12 Additional Salary) e testes de tela das demais funções.
- `utils/demo.py`: cenário de teste da ES Fitness (um colaborador por cargo, estrutura salarial "TESTE ES Fitness"; horista com base = valor da hora e divisor 1), batidas simuladas e `limpar_teste` (só com developer_mode). `docker/teste.ps1`: atalhos `ligar`, `iniciar`, `preparar`, `bater`, `semana`, `apurar`, `limpar`, `feriados`, `alertas`, `migrar`, `testes`, `desligar`.
- Correções achadas no teste: opção "Pagar 100%" do feriado trabalhado virou **"Pagar em dobro"** (o migrate dobrava o `%` no default da coluna; patch `feriado_pagar_em_dobro`); noturno do cargo vazio (recarregado como 0) não bloqueia mais o salvamento da CCT.
- Testes: 709 pytest do engine (cobertura 99%) e 235 testes Frappe verdes; ruff limpo.
- Teste completo sem o Secullum: `utils/demo.py` passou a 8 colaboradores (2 recepcionistas diurnos, 1 noturno, 2 ASG, 2 instrutores horistas, 1 estagiária) e `gerar_agosto` (`t agosto`) cria agosto/2026 inteiro (530 batidas, 24 inconsistências, 5 Altas) com ocorrências roteirizadas. Conferido: depois dos tratamentos do manual, fechamento de agosto com proventos R$ 4.303,57 e descontos R$ 436,00. A integração Secullum fica desligada (`ativo` = 0): sem coleta, sem envio de cadastro e sem reconciliação.
- Observação do teste: intervalo de almoço de 58–59 min ou jornada de 4h02 sem pausa já geram inconsistência e indenização (não há tolerância no intervalo). Confirmar com o jurídico se a empresa quer tolerância.
- Português e menu enxuto: o site tinha sido criado com o padrão da Índia (inglês, INR, Asia/Kolkata, número indiano). `utils/localizacao.py`: `aplicar_brasil` (pt-BR, Brasil, BRL, America/Sao_Paulo, dd/mm/aaaa, 1.234,56; usuários em pt-BR com o espaço Ponto inicial), `ocultar_recursos` (esconde 26 espaços do ERPNext/HRMS e cria o Perfil de Módulos "Ponto (usuários)") e `mostrar_tudo`. `translations/pt-BR.csv`: 190 traduções (rótulos que faltavam ou estavam errados no ERPNext/HRMS, como "Leaves" = "Sai", e os nomes acentuados das telas do app). Atalhos `t brasil`, `t enxugar`, `t mostrar`.
- Testes depois da troca de idioma/fuso: 235 testes Frappe verdes; ruff limpo.

## PRD do painel de ponto (docs/PRD-frontend.md)

### Etapa 1 — Regras puras do painel (19/10/2026)
- `engine/painel.py`: `taxa_conformidade` (D-2: Ok + Tratado ÷ apurados, "Não Apurado" à parte), `somar_he_por_faixa` (50% = abaixo de 100%, como as rubricas; minutos, colaboradores e quanto foi ao banco), `segmentos_do_dia` (previsto, tolerância, trabalhado, extra, atraso, falta, intervalo e noturno, em minutos a partir da virada; jornada que atravessa a meia-noite fica contínua), `sugerir_horario` (D-4) e `mascarar_documento` (D-5: CPF `***.***.*89-01`, PIS `***.****5.67-8`).
- Extra e atraso só aparecem na linha do tempo quando o desvio passa da tolerância por marcação; marcações ímpares não formam pares (só previsto e tolerância).
- `engine/tests/test_painel.py`: 26 testes com os aceites da etapa. Engine: 733 pytest, cobertura 99%.

### Etapa 2 — API: resumo do mês e lista de inconsistências (19/10/2026)
- `apuracao/painel.py`: `resumo(competencia, company, branch, department)` e `inconsistencias(filtros, inicio, quantidade)`. Acesso só para RH Ponto, Gestor Ponto e System Manager (D-3); toda leitura por `frappe.get_list` mais o filtro de `employees_visiveis`. Filtro de empresa/filial/departamento em DocType sem o campo (ex.: filial no Banco de Horas) passa pelos colaboradores.
- Blocos que o usuário não pode ler (alertas do INSS, log do Secullum e fila de reapuração para o Gestor Ponto) vêm como `null`. Alertas só com contagem, colaborador e data do 16º dia.
- A lista pagina na ordem Alta → Média → Baixa (depois tipo, data e nome), 50 por página (máx. 200), com `tipo_dia` e `status_apuracao` da apuração.
- Cenário de agosto (ES Fitness): 24 abertas, 5 Altas, conformidade 92,7% (229 de 247; 1 não apurado).
- `apuracao/test_painel.py`: 9 testes (gestor só a equipe, colaborador recusado, sem CID, paginação, filial em DocType sem filial).
- Achado: analista de RH com Employee vinculado fica restrito ao próprio cadastro pela User Permission que o HRMS cria; orientação em `docs/implantacao.md` (desmarcar "Create User Permission").

### Etapa 3 — API: dia e mês do colaborador (19/10/2026)
- `apuracao/painel.py`: `dia(employee, data)` com jornada prevista (`dia_da_escala`), tolerâncias da CCT vigente, marcações consideradas e ignoradas (as mesmas funções da apuração: `adaptador.marcacoes` e `remover_duplicadas`), segmentos da linha do tempo, sugestão D-4, totais da Apuração Diária (com as faixas de HE), marcações originais com a auditoria (origem, equipamento, inclusão no Secullum, substituta, tratamento que desconsiderou), tratamentos (aprovados e aguardando), inconsistências do dia e se o período está fechado.
- `mes(employee, competencia)`: um item por dia (sem a auditoria da raw), totais do mês nas mesmas fontes do Espelho de Ponto (DSR pela semana que termina no mês, créditos/débitos do banco), competência fechada e o Espelho de Ponto vigente. Usa `modo_lote` para ler as batidas do mês de uma vez.
- PIS e CPF completos para RH Ponto/System Manager; mascarados (D-5) para o Gestor Ponto.
- `apuracao/test_painel.py`: 15 testes (6 novos: dia completo, sugestão na marcação ímpar, substituída com a substituta, PIS por papel, gestor fora da equipe, mês com um item por dia).

### Etapa 4 — Esqueleto do app /ponto (19/10/2026)
- `frontend/` no formato do app `roster` do HRMS v15: Vue 3.5, Vite 5, frappe-ui 0.1.105 (a mesma do HRMS `version-15`), Tailwind 3, `lucide-vue-next`, ESLint (`yarn lint`, zero aviso). `package.json` na raiz do app com `build`/`postinstall`/`lint`: o `bench build --app hrms_secullum_brasil` gera `public/frontend/` e `www/ponto.html` (ambos no `.gitignore`).
- `www/ponto.py`: sem login → `/login?redirect-to=/ponto`; sem RH Ponto, Gestor Ponto ou System Manager → `/app`. `hooks.py`: `website_route_rules` para `/ponto/<path>`. `painel.sessao()`: nome, papéis e se é RH.
- Página inicial com o título "Painel de ponto" e o nome do usuário. `docker/README.md`: build, lint e `yarn dev` (porta 8080 acrescentada ao compose).
- Conferido no ambiente docker: `/ponto` sem login → login; com login → página (inclusive sub-rotas). `apuracao/test_painel_rota.py`: 5 testes (sem login, sem papel, colaborador, RH e gestor, sessão).

### Etapa 5 — Design system e CI (19/10/2026)
- `frontend/src/styles/tokens.css`: `--background`, `--surface`, `--primary`, `--status-compliant`, `--status-warning`, `--status-danger` (e neutro), cada um com o tom de texto (`-text`, ≥ 4,5:1 sobre o fundo) e o fundo suave; modo escuro por `prefers-color-scheme`; cores da linha do tempo (`--tl-*`). No Tailwind: `primario`, `conforme`, `alerta`, `perigo`, `neutro`, `superficie`, `borda`, `texto`.
- Suposição registrada: o PDF do design system não está no repositório; além dos valores citados no PRD (#0284C7/#0369A1, #059669/#047857), os tons de alerta, perigo e do modo escuro foram escolhidos para passar no contraste AA (a conferir com o PDF).
- Fontes servidas pelo próprio app (empacotadas pelo Vite em `public/frontend`): Inter (do frappe-ui) e JetBrains Mono (`@fontsource/jetbrains-mono`). Foco visível em tudo (`:focus-visible`).
- Componentes: `BadgeStatus` (status da apuração, severidade, situação da inconsistência e do tratamento; sempre ícone + texto), `Minutos` (HH:MM em fonte mono, lido por extenso pelo leitor de tela), `SkeletonCockpit` (animação só com `motion-safe`). Vitrine temporária na página inicial.
- CI: job `frontend` (Node 18, `yarn install --frozen-lockfile`, `yarn lint`, `yarn build`), simulado no container com Node 18.

### Etapa 6 — Estrutura da tela e filtros (19/10/2026)
- `Layout.vue`: cabeçalho fixo com o menu (Cockpit, Inconsistências, Colaborador, "Abrir no Desk"), nome do usuário, link "Pular para o conteúdo" e `FiltrosPeriodo` (competência, empresa, filial, departamento, status). Os filtros ficam na URL (`useFiltros`): trocar um filtro faz `router.replace` e as telas recarregam só os blocos; filial e departamento dependem da empresa.
- `Bloco.vue`: cada bloco carrega e falha sozinho (esqueleto próprio, mensagem do servidor e "Tentar de novo").
- `painel.opcoes_filtros()`: empresas, filiais e departamentos dos colaboradores visíveis; status, severidades e tipos de inconsistência.
- Testes de navegador (Playwright no container, com o Chromium do Debian; `yarn test:e2e`): URL muda com a competência, recarga mantém os filtros, só os blocos recarregam, erro simulado num bloco não derruba o outro, menu mantém os filtros. Usuários de teste `rh.teste@esfitness.local` e `gestor.teste@esfitness.local` (senha `Ponto@teste1`) criados por `demo.usuarios_de_teste` (o gestor chefia Renata, Bruno e Marcos; a Elisa fica abaixo da Renata).
- Achado no cenário de teste: `reports_to` gravado com `set_value` não atualiza a árvore do Employee (lft/rgt) e o gestor deixava de ver a estagiária; `demo.py` agora salva pelo documento e reconstrói a árvore.

### Etapa 7 — Cockpit (19/10/2026)
- `pages/Cockpit.vue` com `CardNumero`: Conformidade (e não apurados), Horas extras 50%/100% (minutos, colaboradores, banco), Faltas e atrasos, Banco a vencer em 30 dias, Alertas INSS (sem CID), Inconsistências abertas por severidade, Integração Secullum, Fila de reapuração e Período fechado até. Cards que o papel não lê não aparecem. Mais o bloco "Inconsistências de severidade Alta" (5 primeiras).
- Cada card leva à lista filtrada: Inconsistências → central do painel (com a severidade); os demais → lista do Desk com os mesmos filtros (`utils/desk.js`).
- Testes de navegador (`cockpit.spec.js`): agosto da ES Fitness com 24 abertas (5 Altas, 15 Médias, 4 Baixas), conformidade 92,7%, 1 não apurado, 8 dias com falta; os filtros dos links do Desk contados no servidor dão os mesmos números; o gestor de teste vê 11 (3 Altas) e não vê alertas, Secullum nem fila.

### Etapa 8 — Linha do tempo do dia (19/10/2026)
- `components/TimelineDay.vue`: faixa de 24 h a partir da virada (SVG que só desenha os segmentos do servidor): previsto ao fundo, tolerância nas pontas, trabalhado, extra, atraso, falta (hachurada), intervalo e faixa do noturno. Marcações são botões sobre a faixa (teclado e leitor de tela), com formatos diferentes para original, incluída por tratamento, desconsiderada, substituída e ignorada. Texto alternativo com o previsto, as marcações e os totais; legenda só com o que aparece no dia; modo compacto para o mês.
- API: cada marcação (consideradas, ignoradas, originais e inclusões dos tratamentos) traz a `posicao` na faixa (`engine/painel.py:posicao_na_linha`) e se foi incluída por tratamento; `painel.colaboradores()` lista os colaboradores visíveis.
- Tela Colaborador (provisória até a Etapa 13): escolher colaborador e dia (`/ponto/colaborador/<employee>?data=AAAA-MM-DD`).
- `demo.cenarios_setembro` (`t setembro`): os 14 cenários do manual. Testes: os 14 dias desenham exatamente os segmentos de `painel.dia` (Playwright), jornada 22:00–06:00 com virada às 12h contínua (Playwright com resposta simulada e Frappe com perfil noturno real: segmento (600, 1080)).

### Etapa 9 — Gaveta de auditoria da marcação (19/10/2026)
- `components/AuditoriaMarcacao.vue`: gaveta lateral (diálogo modal, foco preso dentro) ao clicar ou dar Enter numa marcação: data e hora, origem (nomes em português), tipo no Secullum, equipamento, inclusão no Secullum, importação, situação (substituída riscada, com a substituta, o motivo e o link), tratamento que desconsiderou ou incluiu (com situação, motivo, quem pediu e quem aprovou), PIS conforme D-5 e link para a marcação original no Desk. Sem NSR e sem localização (aviso na gaveta). `Esc` fecha e devolve o foco à marcação.
- `TimelineDay`: marcações a menos de 25 min uma da outra ficam em alturas diferentes (o teste mostrou que 08:00 e 08:05 se sobrepunham e uma não era clicável).
- Cenário: `demo.cenarios_setembro` cria o 21/09 da Renata com a batida das 08:00 substituída pela das 08:05 e o PIS 120.12345.67-8. Testes (Playwright): substituída riscada e substituta na gaveta; gestor vê `***.****5.67-8`; Esc devolve o foco.

### Etapa 10 — Central de inconsistências: lista e ações (19/10/2026)
- `pages/Inconsistencias.vue`: lista agrupada por severidade (Alta, Média, Baixa) e tipo (`utils/inconsistencias.js` com os nomes em português), filtros de severidade e tipo além do cabeçalho, "Carregar mais" de 50 em 50; ao lado, o dia selecionado (linha do tempo, gaveta de auditoria, tratamentos e inconsistências do dia, aviso de período fechado, link para o Desk).
- As cinco ações chamam `apuracao/acoes.py` sem mudar nada nele (`DialogoAcao.vue`): abonar, lançar atestado, incluir marcação (com o horário sugerido de D-4 pré-preenchido), desconsiderar marcação (lista do `marcacoes_do_dia`) e atribuir ao gestor. Motivo sempre obrigatório; erro do servidor aparece no diálogo.
- Testes (Playwright, desfazendo o que criam): lista agrupada; RH abona a falta de 17/09 → tratamento aprovado e a linha some; gestor abona → tratamento em rascunho e a linha continua; período fechado → mensagem do servidor no diálogo e a tela continua; sugestão 17:48 na marcação ímpar de 19/08; a lista do Desk continua abrindo.

### Etapa 11 — Central: teclado, lote e avisos (19/10/2026)
- `composables/useAtalhos.js`: `J`/`K` próxima/anterior (seleciona, mostra o dia e põe o foco na linha), `X` marca para lote, `Enter` leva o foco ao dia, `A` abonar, `I` incluir marcação, `D` desconsiderar, `Esc` desmarca (diálogos e gaveta fecham no próprio Esc). Desligados com foco em campo de texto/seleção, com diálogo aberto ou com Ctrl/Alt/Cmd.
- Lote: caixas de marcação nas linhas e barra "Ações em lote" (abonar, lançar atestado, atribuir ao gestor); o servidor cria um abono por colaborador e dia. Incluir/desconsiderar continuam de um em um.
- Resultado de cada ação em `role="status"` `aria-live="polite"`; quando a reapuração fecha a inconsistência, a linha some e a seleção passa para a seguinte. A central não seleciona nada ao abrir (J escolhe a primeira).
- Testes (Playwright): abonar só pelo teclado; três marcadas com X → três abonos aprovados (um por colaborador e dia); "jjj" no motivo não mexe na seleção; Enter leva ao dia e K volta.

### Etapa 12 — Aprovação de tratamentos no painel (19/10/2026)
- Aba "Aguardando aprovação" na central (só RH Ponto; `role="tablist"`, setas trocam de aba, `?aba=aprovacao` na URL): `painel.tratamentos_pendentes(filtros)` lista os Tratamentos de Ponto em rascunho (gestor recebe erro de permissão). Aprovar = `frappe.client.submit` (permissão de submit que já existe; o submit reapura o dia); recusar = `frappe.client.delete` do rascunho, com confirmação. Os atalhos da central só valem na aba da lista.
- Testes: Frappe (pendentes só para RH) e Playwright (tratamento do gestor aparece e aprovar fecha a marcação ímpar de 19/08; recusar exclui o rascunho; gestor não vê a aba).

### Etapa 13 — Espelho do mês na tela (19/10/2026)
- `pages/Colaborador.vue`: escolher colaborador (só os visíveis) e competência; totais do mês no topo (normais, HE 50% paga e no banco, HE 100%, noturno real e ficto, faltas, atrasos, DSR perdido, créditos, débitos e saldo do banco); tabela com um dia por linha (linha do tempo compacta, status, normais, extra, falta e atraso); o link do dia abre o detalhe (linha do tempo completa e gaveta) em `?data=`. Competência fechada: botão para o PDF do Espelho de Ponto (Print Format atual); aberta: aviso de que os números podem mudar.
- Na linha do tempo compacta as marcações são só desenho (o texto alternativo lista os horários): evita centenas de botões repetidos para o teclado e o leitor de tela.
- Conferido no cenário real: agosto tratado como no manual e fechado → proventos R$ 4.303,57 e descontos R$ 436,00 (iguais aos registrados) e os totais da tela iguais aos do Espelho de Ponto dos 8 colaboradores (zero diferença); o cenário foi restaurado depois. Teste Frappe permanente `apuracao/test_painel_espelho.py` (fecha fevereiro/2027 e compara totais e dias) e testes Playwright (31 linhas, totais da API, aviso de aberta, botão do PDF, detalhe do dia).

### Etapa 14 — Acessibilidade e desempenho (19/10/2026)
- Auditoria axe (WCAG 2.1 A/AA, `tests/e2e/acessibilidade.spec.js`) em Cockpit, Inconsistências (dia aberto, linha marcada e diálogo), Aguardando aprovação e Colaborador (mês, dia e gaveta), nos modos claro e escuro: zero violação séria ou crítica. Corrigido o que apareceu: texto secundário do modo escuro (#a5b4c8 → #b6c2d3) e botão principal com par próprio de cores (`--primary-strong`/`--on-primary-strong`).
- Teclado (`foco.spec.js`): Tab começa em "Pular para o conteúdo", segue menu, filtros e conteúdo, sempre com contorno de foco de 2 px (regra fora das camadas do Tailwind, inclusive `:focus-within` dos campos de mês, cujo foco fica num subcampo do navegador); o link de pular leva o foco ao conteúdo.
- Desempenho com `utils/carga.py` (500 × 31 = 15.500 dias, empresa ES Fitness, no ambiente docker): `resumo` 0,97 s na primeira chamada (0,27 s nas seguintes) e `inconsistencias` (50 itens) 0,016 s; apuração em 248 s. `carga.medir_painel` entra no resultado (`painel_meta`). Corrigido no `carga.py`: o perfil de jornada da carga é criado na empresa da carga (antes caía na empresa padrão e a carga falhava em outra empresa).
- Suíte de navegador: 42 testes Playwright verdes.

### Etapa 15 — Atalho, manuais e regras (19/10/2026)
- Atalho "Painel de ponto" (URL `/ponto`) no Workspace "Ponto" (`apuracao/workspace/ponto/ponto.json`), logo abaixo do título; teste Playwright abre o espaço no Desk e segue o atalho.
- `docs/manual_rh.md`: seção "Painel de ponto" (cockpit, central com linha do tempo, auditoria, ações, lote, tabela de atalhos de teclado, aba "Aguardando aprovação", espelho do mês). `docs/manual_gestor.md`: o painel do ponto de vista do gestor (só a equipe, PIS mascarado, tratamentos aguardando o RH, atalhos). `docs/manual_teste_windows.md` 7.11: como testar o painel com os usuários de teste; `t painel` (gera a tela) e `t testes-tela` (testes de navegador) no `docker/teste.ps1`.
- `AGENTS.md`: `frontend/` na tabela de estrutura e as regras da seção 4 do PRD (painel só leitura, endpoints em `apuracao/painel.py` com `employees_visiveis` e sem permlevel 1, cadastros no Desk, novo tipo/status também no `BadgeStatus` e na central, `yarn lint`/`yarn build`/`yarn test:e2e`).
- Achado: o `migrate` ressincroniza os espaços padrão do ERPNext/HRMS e desfazia o menu enxuto (`t enxugar`). Agora a escolha fica gravada no site (`ponto_menu_enxuto`) e o `after_migrate` a reaplica (`utils/localizacao.py:reaplicar_apos_migrate`, com teste).

### Situação do PRD do painel
- As 15 etapas e os requisitos FE-01 a FE-08 estão atendidos. Testes: engine (pytest) 831 com cobertura 99%; 262 testes Frappe verdes (260 da suíte + 2 do menu enxuto); Frappe do painel em `apuracao/test_painel.py`, `test_painel_rota.py`, `test_painel_espelho.py` e `utils/test_localizacao.py`; 43 testes de navegador (Playwright + axe) em `frontend/tests/e2e`.
- Pendências: conferir os tons de alerta, perigo e do modo escuro com o PDF do design system (não está no repositório); os testes de navegador rodam no ambiente `docker/` (precisam do bench e do cenário de teste), não no CI do GitHub, que roda lint e build do frontend.

## PRD de importação do Secullum (docs/PRD-importacao-secullum.md)

### Planejamento (19/10/2026)
- PRD escrito a partir do Swagger oficial (`/swagger/v1/swagger.json`, 80 rotas) e do manual `Integracao_Externa_Ponto_Web.pdf` (80 páginas): o Secullum passa a ser a origem dos cadastros (empresas, funções, departamentos, horários → perfis, funcionários, estruturas → hierarquia, justificativas, afastamentos, equipamentos e batidas); o que a API não tem (CCT, salário, banco de horas, feriados, VR/VT, EPI, ASO, estágio) é completado na revisão.
- Decisões: recriar o site do zero (DI-1); origem Secullum com campos somente leitura (DI-2); batidas desde o 1º dia do mês anterior (DI-3); 3 primeiros períodos de horários com 4–5 e aviso (DI-4); CCT padrão por empresa com as sugestões do horário (DI-5); sem nascimento → 01/01/1900 e inconsistência (DI-6, novo tipo de inconsistência a criar); demitidos dos últimos 12 meses (DI-7); usuários de gestores com e-mail (DI-8); pendências depois (DI-9).
- Risco principal: o Swagger não descreve as respostas dos GETs; a Etapa 2 grava amostras reais anonimizadas antes do mapeamento (precisa das credenciais do Secullum do cliente).

### Etapa 1 — Base limpa e site de testes separado (19/10/2026)
- `testes.localhost` (`docker/site_testes.sh`, `t site-testes`): site só para testes, com a preparação do ERPNext/HRMS (`before_tests`), os registros de teste do ERPNext e a `_Test Company` como empresa padrão (os testes criam perfis e CCTs sem empresa), e o cenário ES Fitness (agosto e setembro) dos testes de navegador. `t testes`, `t testes-tela` e os comandos do cenário (`preparar`, `bater`, `agosto`...) agem nele; o Playwright usa `http://testes.localhost:8000`.
- `ponto.localhost` recriado do zero (`docker/zerar.sh`, `t zerar` com confirmação "APAGAR"; cópia do site antigo em `archived/sites`): só Administrator, nenhuma empresa, colaborador, CCT, perfil ou cargo de exemplo, em português, menu enxuto, assistente do ERPNext concluído sem empresa (`utils/localizacao.py:concluir_instalacao`).
- `docker/multisite.sh`: o `bench start` serve os dois sites pelo nome (linha `web` do Procfile sem site fixo) e `http://localhost:8000` continua abrindo a operação (apelido `sites/localhost`). `docker/setup.sh` já faz isso numa instalação nova.
- Defeitos de instalação achados ao criar sites novos (o site antigo tinha sido montado aos poucos e não os mostrava): o padrão "Atestado Médico" da Configuração Apuração apontava para uma fixture que ainda não existe na instalação e quebrava o `install-app`; os códigos das rubricas na folha (ex.: DSR_HE 9189) só eram preenchidos no `after_migrate`. Novo `install.py:after_install` importa as fixtures, liga o Leave Type e preenche os códigos.
- Testes no site de testes: 262 Frappe (depois da correção dos códigos, o módulo que falhou passou) e 43 de navegador verdes.

### Etapa 2 — Descoberta das respostas reais do Secullum (19/10/2026)
- Conexão com o banco real "ES FITNESS LTDA". **Defeito corrigido:** o header `secullumidbancoselecionado` precisa
  do **id numérico** do banco (73365), não do GUID. Com o GUID, toda rota dava HTTP 401. Corrigidos:
  - `filtrar_bancos` (devolve `id_banco`);
  - "Testar conexão" (mostra o número);
  - validação e rótulo do campo ("Número do banco") e descrição do campo da empresa;
  - testes que usavam um GUID de exemplo.
- `ingestion/amostras_secullum.py`:
  - `estrutura` lista só os nomes dos campos e os tipos de cada GET;
  - `gravar` grava amostras anonimizadas em `integrations/secullum/fixtures/reais/`: as 7 empresas, 17 funções,
    7 departamentos, 64 horários, 23 justificativas, 9 motivos e 8 equipamentos; 120 funcionários (todos os
    ativos e 30 demitidos); 80 afastamentos e 32 batidas desses funcionários.
- `integrations/secullum/anonimizar.py` (puro, testado):
  - troca CPF, PIS e CNPJ por fictícios válidos e consistentes entre os arquivos;
  - troca nomes, contatos, endereço, RG, CTPS, filiação e o texto livre do afastamento;
  - nascimento vira 1990-01-01;
  - se algum documento real sobrar, nada é gravado.
- `test_amostras_reais.py` protege o repositório: CPFs e CNPJs só da faixa fictícia, e-mails só example.com, nomes
  só fictícios, ligações entre os arquivos mantidas.
- Formato real documentado em `docs/secullum_api.md`; achados registrados no PRD:
  - objetos aninhados no funcionário;
  - nenhuma estrutura (chefe definido no programa);
  - horários semanais com até 2 períodos;
  - `Compensado` não é folga;
  - 90 ativos e 66 demitidos em 12 meses;
  - 59 sem nascimento.

### Etapa 3 — Cliente: leitura de todos os cadastros (19/10/2026)
- `SecullumClient` (abstrato), `HttpSecullumClient` e `MockSecullumClient` ganham: `listar_empresas`, `listar_funcoes`, `listar_departamentos`, `listar_horarios`, `listar_estruturas` (com responsáveis e funcionários vinculados; banco sem estrutura → HTTP 400 "Nenhuma estrutura encontrada." vira lista vazia), `listar_justificativas`, `listar_motivos_demissao`, `listar_equipamentos` e `listar_afastamentos(inicio, fim)`.
- O mock aceita `fixtures_dir=REAIS_DIR` (amostras reais anonimizadas, formato do GET); com a pasta padrão, os testes de envio continuam com o formato do POST e os cadastros vêm das amostras reais.
- Achado: no formato real cada registro é um **vínculo** com `Id` próprio; a mesma pessoa (CPF) pode ter um vínculo demitido numa empresa e outro noutra (2 casos na amostra). A chave da importação passa a ser o `Id` do Secullum (`id_secullum`); o CPF liga os vínculos. PRD atualizado.
- Testes: `integrations/secullum/tests/test_leitura_cadastros.py` (17: rotas e parâmetros, objeto único, estruturas vazias e com responsáveis, mock com as amostras, afastamentos por período, vínculos da mesma pessoa). Integração: 129 pytest verdes.

### Etapa 4 — Mapeamento puro Secullum → programa (19/10/2026)
- `integrations/secullum/importacao.py` (sem frappe): `empresa_do_secullum` + `sugerir_abbr`; `perfil_do_horario` (dias, até 3 períodos, folgas, carga, divisor 220/210/200/180/150, virada, tolerância, intervalo > 2h, faixas de HE); `sugestao_de_cct` (tolerância e faixas mais comuns, mínimo legal de 50%); `colaborador_do_secullum` (lê os objetos aninhados `Empresa`, `Horario`, `Departamento`, `Funcao`; sem nascimento → 01/01/1900 com aviso; demitido → Left); `selecionar_vinculos` (ativos + demitidos nos últimos 12 meses); `hierarquia_das_estruturas`; `efeito_da_justificativa` (Abona, Falta, Férias, Atestado, INSS); `afastamento_do_secullum` (sem o texto livre "Motivo", que pode ter dado de saúde). Cada resultado traz `problemas` (não importa) e `avisos` (importa e mostra na revisão).
- Achados nas amostras reais: dias **neutros com horário** (ex.: sábado neutro) viram folga com aviso; horários com **todos os dias neutros** ("HORISTA GINASTICA", "HORISTA ESCOLA") viram perfil **Horista** sem semana padrão e divisor 1. Todos os 64 horários, 120 funcionários, 7 empresas, 23 justificativas e 80 afastamentos da amostra convertem sem problema; a CCT sugerida pelos horários reais é úteis 50%, sábado 50%, domingo 100%, feriado 100%, folga 100%, tolerância 5/10.
- `test_importacao.py`: 30 testes (aceites do PRD + amostras reais); cobertura do módulo 99%.

### Etapa 5 — Origem dos cadastros = Secullum (19/10/2026)
- `Configuracao Secullum.origem_cadastros` ("Secullum" padrão; "Programa" = modo antigo). `ingestion/secullum.py`: `origem_secullum()` (vazio vale Secullum), `envio_ligado()` (ativa **e** origem Programa) e `CAMPOS_DO_SECULLUM`.
- Com origem Secullum nada é enviado: `on_update_employee`, o job `sincronizar_colaborador`, `enfileirar_todos` (recusa com mensagem) e a reconciliação diária param. A coleta de batidas continua dependendo só de "Ativo".
- `configuracao_ponto/employee.py`: colaborador importado (`id_secullum`) não muda aqui nome, CPF, PIS, sexo, nascimento, admissão, desligamento, situação, empresa, departamento, cargo, perfil, matrícula e Id (validação no servidor, mensagem "vêm do Secullum: altere no Secullum e importe de novo"); só a importação grava (flag `importacao_secullum`). O chefe e os demais campos continuam editáveis; colaborador criado no programa continua livre. `onload` + `public/js/employee.js`: os campos aparecem bloqueados com a explicação.
- Testes: `ingestion/test_origem_secullum.py` (8); os testes do envio antigo passam a declarar a origem "Programa".
- Suíte completa no site de testes: 270 testes Frappe verdes.

### Etapa 6 — Importação de empresas, funções, departamentos e horários (19/10/2026)
- `ingestion/importacao_secullum.py`: `ImportacaoSecullum(client, hoje, simular).executar(passos)` e o método `importar(passos, simular)` (RH Ponto/System Manager). Passos desta etapa: empresas (Company com CNPJ, UF, município, Id/inscrição/CEI/código na folha, endereço, BRL, plano de contas padrão; casa pelo CNPJ), funções (Designation), departamentos (um por empresa que tem funcionário nele, `<descrição> - <sigla>`, raiz "All Departments" criada se faltar) e horários (Perfil de Jornada `SEC-<número>`, ou `SEC-<número>-<sigla>` quando mais de uma empresa usa; vigência desde a menor admissão; horário alterado no Secullum fecha a versão vigente e abre outra a partir do dia). Upsert por chave do Secullum: repetir não duplica e só grava o que mudou; cada registro num savepoint (erro desfaz só ele) e numa linha do novo DocType **Log de Importacao Secullum** (limpeza automática em 180 dias). `simular` calcula tudo e não grava. Usados só os vínculos selecionados (ativos e demitidos em 12 meses): função, departamento ou horário sem funcionário importado é "Ignorado".
- Campos novos: Company `id_secullum_empresa`, `inscricao_estadual`, `cei`, `codigo_folha_empresa`; Department `codigo_folha`. O mock usa as amostras reais quando a origem é Secullum.
- Resultado com as amostras reais: 7 empresas, 15 funções novas (+2 já existentes), 6 departamentos, 61 perfis (horários compartilhados entre empresas viram um perfil por empresa), 22 horários sem uso ignorados, nenhum erro; ~33 s.
- Achado: comparação dos horários gravados precisava converter `8:00:00`/timedelta em minutos (senão a segunda importação via "mudança"). Testes: `ingestion/test_importacao_secullum.py` (10).
- **Dia neutro (DI-10, decisão de 19/10/2026: rodízio com horas normais).** 51 dos 90 ativos têm o sábado neutro com
  horário (26 também o domingo). Novo campo `neutro` em Perfil Jornada Dia (o horário fica de referência, fora da
  carga e dos minutos previstos) e situação "Neutro" na Escala Mensal Dia. Engine: `JornadaPrevista.neutro` (não é
  folga); sem batida não há falta; trabalhado = normal até 8h, o resto é HE do tipo do dia (mesma regra do horista
  com escala, AJ-14); feriado e 7º dia continuam como antes. DSR Semanal: `he_semanal_minutos` também para quem não é
  horista quando o perfil tem dia neutro (acima de 44h na semana), pago no fechamento na faixa de dia útil.
  Vale-transporte não conta o dia neutro; a Escala do Mês gerada marca "Neutro" e, sem folga na semana, escolhe o
  repouso entre os dias neutros (domingo). Relatório Escala do Mês: "N". Testes: `engine/tests/test_dia_neutro.py`
  (7), `apuracao/test_dia_neutro.py` (5). Suíte: 904 pytest (engine 99%) e 285 Frappe OK.

### Etapa 7 — CCT padrão por empresa e feriados (19/10/2026)
- Passos `cct` e `feriados` em `ingestion/importacao_secullum.py` (depois de `horarios`). Só para empresas com
  funcionário importado (nas amostras: 6 das 7; a "Empresa Exemplo 05" não tem ninguém).
- **CCT padrão (IS-07):** `Regra Sindical CCT` com sindicato "Importada do Secullum", vigente desde a menor admissão
  dos vínculos importados da empresa (inclui demitidos em 12 meses, para nenhum dia ficar sem CCT), UF da empresa,
  sem cargos (vale para todos), defaults legais + `sugestao_de_cct` dos horários fixos (tolerância por marcação e
  diária; faixas de HE por tipo de dia; Folga compensada fica no padrão). Avisos da sugestão vão para o log.
  Empresa que já tem CCT vigente cadastrada no programa (outro sindicato): não cria outra; `cct_por_documento`
  guarda a CCT para ligar os funcionários na Etapa 8. Depois de criada, a CCT é do programa: a importação só
  antecipa a vigência se aparecer admissão anterior (não sobrescreve ajustes do RH).
- Resultado com as amostras: tolerância 5/10 min; HE Útil 50, Sábado 50, Domingo 100, Feriado 100, Folga 100,
  Folga compensada 50 (padrão).
- **Feriados (IS-10):** `apuracao/feriados.py:gerar_feriados` do ano corrente e do seguinte para cada empresa
  (lista "Feriados - <empresa>", nacionais + Feriado Regional da UF/município). Sem feriado municipal cadastrado
  para o município → linha "Aviso" pedindo para cadastrar (não inventamos feriados municipais). Divergência do
  PRD: o nome da lista segue o padrão já existente (uma por empresa, todos os anos), não "Feriados <ano> - <cidade>".
- Testes: `ingestion/test_importacao_secullum.py` agora com 14 (CCT por empresa com os valores do Secullum,
  nenhum vínculo sem CCT vigente na admissão, CCT do programa respeitada, feriados 2026/2027 + aviso municipal).
  904 pytest e 289 Frappe OK; ruff limpo.
- Pendências: cadastrar os feriados municipais de Vitória, Vila Velha, Serra (ES) e São José dos Pinhais (PR) e
  o estadual do PR (19/12) em Feriado Regional — dados que o Secullum não tem; confirmar com o RH as datas.

### Etapa 8 — Funcionários, estruturas e usuários dos gestores (19/10/2026)
- Passos `funcionarios` e `estruturas` em `ingestion/importacao_secullum.py` (depois de `feriados`).
- **Funcionários (3.5):** upsert pelo `id_secullum` (cada vínculo é um colaborador; o mesmo CPF em duas empresas
  gera dois). Grava nome, CPF, PIS, sexo, nascimento, admissão, demissão/status/motivo, empresa, departamento e
  cargo (pelo nome gravado no programa: o banco ignora maiúsculas), matrícula, e-mail pessoal (se válido),
  celular, endereço, RG, CTPS e código do holerite. Perfil de Jornada = versão vigente do código `SEC-<n>` (ou
  `SEC-<n>-<sigla>`) da empresa. Só na criação: `regra_cct` = CCT da empresa (Etapa 7), `tipo_remuneracao`
  Horista quando o perfil é Horista (senão Mensalista), `create_user_permission` 0 e `banco_horas_desde` =
  admissão quando o cargo tem banco padrão. Na atualização, regra CCT, tipo e banco ficam com o RH; troca de
  horário no Secullum troca o perfil (a data da troca é a Etapa 13).
- **DI-6:** sem nascimento → 01/01/1900 e inconsistência Média `nascimento_ausente` (novo tipo no Select e no
  `frontend/src/utils/inconsistencias.js`), resolvida quando o Secullum informar a data.
- **Estruturas (3.6):** sem estruturas no Secullum, uma linha "Aviso" (chefes definidos no programa). Com
  estruturas: `reports_to` pelo responsável (CPF → vínculo ativo), `rebuild_tree` no fim e **DI-8**
  `garantir_usuario_gestor` (usuário com Gestor Ponto, sem e-mail de boas-vindas, ligado ao `user_id`; reusado
  pela revisão da Etapa 11).
- Campos novos no Employee: `codigo_holerite`, `invisivel_secullum` (somente leitura), `ctps` (permlevel 2).
- Achados no site limpo (`t zerar`), testados com os dados reais numa transação desfeita: a raiz "All
  Departments" exige empresa (criada com `ignore_mandatory`, como o ERPNext faz) e os registros de Gender só
  existem com o assistente de configuração (`install.garantir_generos`, também no `after_install`). PIS
  inválido (4 casos, 12 dígitos) entra sem PIS com aviso; celular gravado só com dígitos.
- **Resultado com o banco real** (ponto.localhost, rollback no fim, 169 s): 7 empresas, 17 funções, 6
  departamentos, 69 perfis, 6 CCTs, 6 listas de feriados, **156 colaboradores (90 ativos, 66 demitidos; 144
  Mensalistas, 12 Horistas)**, todos com perfil, CCT, cargo e departamento; 108 sem nascimento no Secullum.
- Testes: `ingestion/test_importacao_secullum.py` com 23 (campos de cada colaborador, demitido com motivo,
  horista, CPF em duas empresas, nascimento ausente, troca de cargo no Secullum, CPF inválido vira erro e os
  outros entram, sem estruturas = aviso, estrutura define o chefe e cria o usuário do gestor). 905 pytest e 298
  Frappe OK; ruff limpo.
- Pendências: 108 colaboradores sem data de nascimento e 4 com PIS inválido — corrigir no Secullum; definir os
  chefes no programa (o Secullum não tem estruturas).

### Etapa 9 — Justificativas, afastamentos e equipamentos (20/10/2026)
- DocTypes novos no módulo Ingestion: **Justificativa Secullum** (catálogo somente leitura; só o "Efeito no ponto"
  é editável: Abona o dia, Falta, Férias, Atestado, Afastamento INSS — sugerido por `efeito_da_justificativa` na
  criação, depois é do RH), **Afastamento Secullum** (colaborador, justificativa, efeito, início, fim, Id,
  chave, data de inclusão, "Removido no Secullum"; sem o motivo em texto livre) e **Equipamento Secullum** (nome
  = Id do relógio).
- Passos `justificativas` (depois de empresas), `afastamentos` e `equipamentos` (no fim). Afastamentos lidos do
  1º dia do mês do ano passado até um ano à frente; vínculo = o do CPF empregado no período; afastamento que
  sumiu do Secullum na janela vira "Removido no Secullum". Novo, alterado ou removido → reapura os dias **já
  apurados** do intervalo (fora de período fechado; os fechados viram aviso). Mudar o efeito de uma
  justificativa reapura os afastamentos dela.
- Apuração (`apuracao/adaptador.py:abonos_do_dia`, inclusive no modo lote): afastamento não removido abona o dia,
  menos quando a justificativa tem efeito "Falta". Não cria Leave Application nem Atestado Médico (a regra dos 15
  dias do INSS continua só com o Atestado Médico).
- Painel: a auditoria da marcação mostra o nome do relógio (`equipamento_nome`) no lugar do número.
- Testes: `ingestion/test_importacao_secullum.py` com 29 (efeitos sugeridos, afastamento só de vínculo importado,
  abona/falta, apagado no Secullum, alterado reapura, equipamentos). Frontend: `yarn lint` e `yarn build` OK.

### Etapa 10 — Carga inicial das batidas e apuração (20/10/2026)
- `ingestion/carga_batidas.py`: `iniciar(desde, ativar)` (assistente; enfileira na fila long) e `carregar(desde,
  hoje, ativar)`. Lê dia a dia, de `desde` (padrão DI-3: 1º do mês anterior, `data_inicial_padrao`) até hoje, com a
  coleta de sempre (`_Coleta` de `coleta_batidas.py`: idempotente, Raw imutável, período fechado bloqueado); commit
  por dia. Depois marca **todos os dias de cada vínculo importado** de `desde` até ontem, dentro do contrato
  (admissão a demissão) — inclusive os sem batida, que viram falta — e processa a fila `Reapuracao Pendente` em
  lotes de 2000 até esvaziar (para se só sobrarem dias que falharam). `ativar=1` liga a coleta automática
  (`Configuracao Secullum.ativo`) no fim. Uma linha "Batidas" no Log de Importacao Secullum com o resumo.
- Progresso no novo single **Importacao Secullum** (`carga_status`, `carga_etapa`, `carga_percentual`,
  `carga_resultado`…) e em `publish_realtime("importacao_secullum_carga")`: o cache do Frappe não serve, porque é
  limpo quando a importação grava empresas e cargos.
- Testes: `ingestion/test_carga_batidas.py` (5): batidas entram e os dias ficam apurados (8h trabalhadas no dia com
  4 batidas), dias sem batida também são apurados, demitido só até a demissão, rodar de novo não duplica e liga a
  coleta, data inicial padrão.

### Etapa 11 — Assistente de importação (20/10/2026)
- Single **Importacao Secullum** (espaço Ponto → "Importação Secullum"), com botões por passo:
  1. **Conectar** (`conectar`): diálogo com usuário, senha e número do banco, gravados só na Configuracao Secullum
     (Password); lista os bancos da conta e escolhe sozinho quando há um só.
  2. **Conferir** (`conferir`): simulação completa (nada é gravado): contagens no Secullum (empresas, horários,
     ativos), o que será importado (ativos, demitidos em 12 meses, sem nascimento), contagem por cadastro e os
     problemas com "o que fazer" (ex.: "Corrija o CPF no Secullum").
  3. **Importar** (`importar` → job `executar_importacao`): cadastros e a carga das batidas desde a data escolhida
     (padrão DI-3), com progresso na tela (realtime) e opção de ligar a coleta no fim; **Repetir só os cadastros**;
     **Ver o log**.
- Na simulação, afastamento de quem ainda vai ser importado conta como "Criado".
- Testes: `ingestion/doctype/importacao_secullum/test_importacao_secullum.py` (3).

### Etapa 12 — Revisão pós-importação (20/10/2026)
- `ingestion/revisao_importacao.py`, no passo 4 do assistente: tabela por cargo (ativos, tipos de remuneração, no
  banco) e pendências (sem nascimento, sem chefe, sem salário; horários com intervalo > 2h; avisos de horários com
  mais de 3 períodos, da CCT padrão e dos feriados municipais).
- **Tipo de remuneração por cargo** (`aplicar_tipo_por_cargo`): todos os ativos do cargo; Horista/Intermitente
  passam para a cópia Horista do perfil (`<código>-H`, mesmos dias, divisor 1) e a volta religa o original. A
  importação trata `-H` como o mesmo horário (não desfaz o ajuste do RH). Limitação: se o horário mudar no
  Secullum, a cópia `-H` não acompanha (refaça o lote).
- **Banco de horas por cargo** (`aplicar_banco_por_cargo`): liga/desliga nos ativos do cargo e grava o padrão do
  cargo nos Parâmetros por cargo da CCT importada da empresa (as próximas admissões herdam).
- Testes no mesmo arquivo do assistente.

### Etapa 13 — Sincronização diária e mudanças (20/10/2026)
- Job diário `importacao_secullum.sincronizar` (hooks `daily`): repete os passos dos cadastros (menos feriados)
  quando a origem é Secullum e **Configuracao Secullum → Sincronizar cadastros todo dia** está ligada (botão no
  assistente). Nunca levanta exceção (erro → Error Log).
- **Troca de horário**: novo child **Historico Perfil Jornada** no Employee (`historico_perfil_jornada`: desde,
  perfil). A primeira troca grava o perfil antigo desde a admissão e o novo desde o dia da sincronização (aviso no
  log para o RH acertar a data). `get_perfil_vigente` usa o perfil da data (`perfil_na_data`, memoizado no modo
  lote). O Employee ordena o histórico, recusa datas repetidas e mantém o Perfil de Jornada = última linha;
  mudança no histórico reapura os dias já apurados desde a primeira data alterada.
- **Demissão**: status Left e `relieving_date`; os dias depois dela já apurados são reapurados e
  `reapurar_dia` passa a descartar a apuração fora do contrato (apaga a Apuracao Diaria e os lançamentos não
  liquidados do banco, resolve as inconsistências ligadas).
- **Sumido do Secullum** sem demissão: inconsistência Alta `colaborador_nao_encontrado_secullum` (não apaga, não
  demite), resolvida quando volta. **Afastamento em período fechado**: nada muda e abre
  `alteracao_periodo_fechado`. Os dois tipos novos estão no Select e no `frontend/src/utils/inconsistencias.js`.
- Testes: `ingestion/test_sincronizacao_secullum.py` (6).

### Etapa 14 — Planilha de salários (20/10/2026)
- Puro: `engine/planilha_salarios.py` (`ler_planilha`: colunas flexíveis CPF/Salário ou Valor hora/Início/CNPJ,
  valor brasileiro "R$ 1.234,56" em Decimal ROUND_HALF_UP, datas dd/mm/aaaa, CPF sem o zero à esquerda do Excel,
  erros por linha). pytest: `engine/tests/test_planilha_salarios.py` (19).
- Frappe: `payroll_handoff/planilha_salarios.py`: CSV (; , ou tab, UTF-8 ou Windows-1252) ou Excel → Salary
  Structure Assignment na Salary Structure **"Padrão Ponto - <sigla>"** (componente "Salário Base", fórmula
  `base`; criada e submetida na primeira vez; conta Payroll Payable da empresa ligada se faltar). Vínculo pelo
  CPF ativo (com dois, a coluna CNPJ decide); início antes da admissão vira a admissão, com aviso; mesma linha de
  novo = sem mudança; mesmo início com outro valor cancela a atribuição anterior e cria outra; `simular`.
  `modelo()` gera o CSV dos ativos sem salário. Botões no assistente (5. Salários).
- Testes: `payroll_handoff/test_planilha_salarios.py` (6).

### Etapa 15 — Aceite com o banco real; manuais e implantação (20/10/2026)
- **Importação real no site de operação** (ponto.localhost), pelo mesmo job do assistente
  (`executar_importacao(desde=01/09/2026, ativar=1)`): conferência = 7 empresas, 64 horários, 90 ativos, nenhum
  problema; importados 7 empresas, 23 justificativas, 17 funções, 6 departamentos, 69 perfis, 6 CCTs, 6 listas de
  feriados, **156 colaboradores (90 ativos, 66 demitidos)**, 318 afastamentos, 8 relógios; **8.324 batidas** de
  01/09 a 20/10 e **4.294 dias apurados**, fila vazia, coleta automática ligada (Configuracao Secullum → Ativo).
- **Achados e correções durante o aceite:**
  - `FonteDados.Origem = 16` (fora do manual) recusava a batida e derrubava a carga → código desconhecido vira
    "Desconhecido"; um dia com erro na carga não para mais os outros (fica no resumo e no Error Log).
  - **Cartão do Secullum** (rota GET Batidas): folgas do rodízio e justificativas lançadas pelo RH no Secullum não
    chegavam ao programa (o dobro das faltas). Novo DocType **Cartao Secullum Dia** (`ingestion/cartao_secullum.py`,
    lido na carga inicial e na coleta) e `engine/cartao.py` aplicado em `adaptador.montar_entrada` (folga lançada =
    folga compensada; neutro; justificativa no dia inteiro = abonado; em parte = períodos fora da jornada; efeito
    "Falta" não abona). No banco real: 1.524 dias, 28 folgas, 387 com justificativa. Testes:
    `engine/tests/test_cartao.py` (6), `integrations/secullum/tests/test_cartao.py` (4),
    `ingestion/test_cartao_secullum.py` (6).
  - Conferência de totais (`divergencia_totais`) não lia as colunas reais `Horas Ad.`, `Atras.`, `Adian.`,
    `Ajuste/Abono2..4` → incluídas no mapeamento padrão.
- **Conferência com o Secullum (Calcular/SomenteTotais), setembro, 2 empresas, 14 colaboradores:** hora extra
  80h41 (programa) × 79h13 (Secullum); noturno 33h09 × 32h06. Diferenças explicadas:
  - **faltas** 78h20 × 45h40: o Secullum tem o feriado municipal de 08/09 (Vitória) e o programa ainda não (feriados
    municipais a cadastrar em Feriado Regional);
  - **normais**: nos dias de férias/licença o programa conta o dia abonado como horas normais e o Secullum não conta
    hora nenhuma (3 colaboradores afastados; sem eles a diferença é de ~4h);
  - **atrasos** 26h05 × 48h55: a CCT padrão usa a tolerância do art. 58 (5 min por marcação, 10 no dia) e
    "Compensar atraso com HE"; o RH confere na CCT se quer a regra do Secullum.
- Documentação: `docs/implantacao.md` (3A — implantação pelo Secullum), `docs/manual_rh.md` (Importação do
  Secullum), `docs/manual_teste_windows.md` (Parte 9 — roteiro de aceite), `docs/secullum_api.md` (uso na importação
  e achados do banco real), `AGENTS.md` (regras da importação), PRD (3.8A, IS-08).
- **Etapa 16 (Pendências do Secullum)** adiada (DI-9): a sincronização diária completa é rápida o bastante.
- **Pendências para o RH no site de operação:** cadastrar os feriados municipais (Vitória, Vila Velha, Serra, São
  José dos Pinhais) e o estadual do PR e gerar os feriados; marcar os cargos horistas e o banco por cargo; completar a
  CCT padrão (noturno, banco, DSR, tolerâncias); definir os chefes; importar a planilha de salários; corrigir no
  Secullum 110 nascimentos ausentes e 4 PIS inválidos; ligar a sincronização diária; tratar as inconsistências de
  setembro/outubro (intervalo, atraso, faltas, marcações ímpares).
- Testes ao fim do PRD de importação: 958 pytest (engine 99%), 330 Frappe OK; ruff limpo; frontend lint/build OK.

## Migração para Frappe/ERPNext/HRMS v16 (decisão de 20/10/2026)

- **Por que v15 até agora:** o PRD (Seção 3.1) dizia "v15 (ou v16, se já estável no ambiente)"; na Etapa 0 ficou o
  v15 por ser o alvo principal. Não havia motivo técnico. Hoje o v16 é estável (Frappe 16.52, ERPNext 16.51, HRMS
  16.51) e o Ricardo pediu a atualização ("se não tiver motivo, atualize para a versão 16"), também para usar o
  swift_theme, que só roda no v16.
- **Requisitos do v16:** Python 3.14, Node 24 (a imagem `frappe/bench` já traz os dois); MariaDB 10.6 continua servindo.
- **Como:** bench novo em `/workspace/frappe-bench-16` (o v15 fica em `/workspace/frappe-bench` como volta de
  segurança até a validação); o site de operação vai por backup do v15 → restore no v16 → `bench migrate` (caminho
  oficial de atualização, preserva a importação do Secullum e as credenciais); o site de testes é recriado.
- **Suspenso:** a implementação do `docs/PRD-areas-modernas.md` parou na etapa 4 (tema do Desk), a pedido, para
  instalar o swift_theme depois da migração.
- **Feito (20/10/2026):** bench v16 montado (`docker/setup.sh` com `VERSAO=version-16`, Python 3.14, Node 24): Frappe
  16.52.0, ERPNext 16.51.1, HRMS 16.51.0. Site de operação restaurado do backup do v15 (com a `encryption_key` do
  v15, para a senha do Secullum abrir) e migrado: 156 colaboradores, 4.294 apurações, 8.324 batidas, 1.524 dias de
  cartão, conexão com o Secullum funcionando. Site de testes recriado (`docker/site_testes.sh`).
- **Ajustes do v16 no código:** agregados do painel (`apuracao/painel.py`) e da conferência de totais
  (`ingestion/divergencia_totais.py`) no formato de dicionário (`TOTAL`, `_distintos`); conta "Payroll Payable" com
  tipo "Payable" (`planilha_salarios._garantir_conta_da_folha`, também usado no teste do Payroll Entry); códigos da
  folha preenchidos de novo ao concluir a instalação (`concluir_instalacao` e `site_testes.sh`), porque no v16 as
  fixtures entram depois do `after_install`. Scripts: `utils/site_testes.py` (preparação do HRMS com
  `frappe.in_test`, pelo console), política de senha desligada só no site de testes, app `payments` só no site de
  testes. CI em Python 3.14 (e 3.12 para o engine) e Node 24.
- **swift_theme 3.0.0** (version-16, commit 29673e2, revisado: endpoints só gravam preferências do próprio usuário,
  sem chamadas externas além de três fontes opcionais do Google Fonts) instalado no site de operação; o tema próprio
  do Desk foi desligado.
- **Testes no v16:** 333 Frappe OK (1 pulado), 958 pytest (engine 99%), ruff limpo, `yarn lint` e `yarn build` (Node 24) OK.
- **Pendências:** apagar o bench v15 (`/workspace/frappe-bench`) quando o Ricardo validar o v16; decidir as fontes do
  Google no swift_theme; retomar o PRD das áreas na etapa 6.
- **Depois da migração (20/10/2026):** a restauração deixa o agendador do site desligado — a coleta automática não
  rodava; religado com `bench --site ponto.localhost enable-scheduler` (registrado no manual de teste). Tema padrão do
  swift_theme (preset "Iron Man", rosa) trocado por cores próprias iguais às do painel (`localizacao.aplicar_tema`,
  comando `t tema`, chamado no `concluir_instalacao`; o `t zerar` instala o swift_theme), com a fonte do sistema (sem
  Google Fonts). Ícone **Ponto e RH** na tela inicial do v16 (`add_to_apps_screen`, `localizacao.pode_ver_app`,
  `public/images/ponto-logo.svg`). Manual de teste atualizado para o v16.

## Traduções pt-BR (20/10/2026)

- **Causa do inglês na tela:** no v16 as traduções pt-BR dos apps de base estão incompletas — HRMS 100% sem tradução
  (2.172 textos), ERPNext 74% sem tradução, Frappe 14%. Por isso Colaborador, Licença, Holerite, Estrutura salarial,
  Empresa etc. apareciam em inglês mesmo com o sistema em português.
- **Correção:** o CSV do app (`translations/pt-BR.csv`, carregado depois dos outros apps e com prioridade) passou de
  190 para 1.543 traduções: todo o HRMS usado nas cinco áreas (licenças, folha, colaborador, aprovações, relatórios,
  avisos), as telas de pessoas/empresa do ERPNext, a interface do Frappe que faltava, os nomes acentuados dos
  DocTypes do app e os textos do swift_theme. Termos: Leave Application = Licença, Leave Allocation = Concessão de
  licença, Salary Slip = Holerite, Earnings/Deductions = Proventos/Descontos, Additional Salary = Lançamento
  adicional, Salary Structure Assignment = Atribuição de salário, Payroll Entry = Processamento da folha.
- Ficaram de fora, de propósito: módulos escondidos do HRMS (recrutamento, avaliação de desempenho, despesas,
  viagens, turnos, empréstimos, imposto de renda indiano) e códigos (A+, IBAN, séries HR-EMP-).
- Auditoria dos campos das telas das cinco áreas: de 428 rótulos em inglês para 62, todos já em português (nomes do
  app), códigos ou campos do imposto indiano (escondidos).
- Teste novo `engine/tests/test_traducoes.py` (linhas válidas, sem repetição, marcadores `{0}` preservados — pegou
  um deslocamento de linhas na revisão — e termos principais). 961 pytest OK.

## PRD do cartão ponto (docs/PRD-cartao-ponto.md, 22/10/2026)

- **Decisões:** DC-1 confirmada com o envio ao Secullum (trava na Configuração Secullum, pergunta no Salvar); DC-2 a
  DC-7 confirmadas como propostas no "implementar".
- **Etapa 1 — Jornada fragmentada por cargo (CP-06):** campo `jornada_fragmentada` em Regra CCT Parametro Cargo;
  `cargo.jornada_fragmentada`; o adaptador liga `permite_intervalo_estendido` quando perfil OU cargo permitem; a
  importação cria a linha do cargo dos horistas na CCT importada (sem mexer na linha que o RH já tem; aviso no log e na
  revisão); `cargo.permitir_jornada_fragmentada` (RH) liga nas CCTs vigentes do cargo e reapura os dias com
  `intervalo_superior_2h` aberto; botões na central, no cartão e na revisão da importação. Banco real: 9 abertas
  (PROFESSOR REGENTE 5, PROFESSOR(A) DE MÚSICA 2 — horista —, INSTRUTOR 1, PROFESSOR(A) ASSISTENTE 1); não alterei
  nada lá: a próxima sincronização liga só o cargo horista; os de horário fixo são decisão do RH ("Permitir para este
  cargo").
- **Etapa 2 — Engine:** `engine/cartao_edicao.py` (grade editada → incluir / desconsiderar / desfazer inclusão /
  abonar / tirar abono; resumo do Salvar) e `engine/sugestoes.py` (explicação e sugestões para todos os tipos do
  Select; teste de cobertura). 100% e 99% de cobertura.
- **Etapas 3 e 4 — API:** `apuracao/cartao_ponto.py` com `painel.cartao` (mês numa chamada, modo lote; 0,05 s com
  dados reais) e `acoes.salvar_cartao` (simular=1 para o resumo; um savepoint por dia; flag `cartao_ponto_lote` faz o
  Tratamento não reapurar sozinho; reapura cada dia uma vez). Gestor cria pendentes; período fechado e horário
  inválido viram erro só do dia.
- **Etapa 5 — Envio ao Secullum (CP-10):** contrato das rotas `CartaoPonto/*` conferido no Swagger e no manual
  (págs. 45-52) e registrado em `docs/secullum_api.md`. Trava `envio_correcoes` (Bloqueado / Perguntar ao salvar /
  Sempre enviar; padrão Bloqueado). DocType `Envio Cartao Secullum` (um por dia, fila `short`, situação, operações,
  resposta, tentativas); `integrations/secullum/edicao_cartao.py` calcula as operações por coluna para o Secullum
  ficar igual ao programa (reenviar é seguro); `SecullumClient.editar_cartao` e `listar_cartao(cpf=)`; mock aplica as
  operações e devolve a batida manual na FonteDados (Origem 8). Tratamento ganha `justificativa`, `enviar_secullum`
  e `envio_secullum`; o do gestor só sai no submit. Erro → inconsistência `envio_cartao_secullum` com Reenviar. A
  batida que volta no mesmo minuto da inclusão conta uma vez (`adaptador.marcacoes` e a grade).
- **Etapas 6 a 8 — Tela:** `/ponto/cartao/<colaborador>` (`CartaoPonto.vue`, `DialogoSalvarCartao.vue`,
  `PainelDoDia.vue`, `utils/cartao.js`): grade editável, colunas dinâmicas, teclado, alterações marcadas até o Salvar,
  resumo do servidor, motivos prontos (o último lembrado), caixa do envio conforme a trava, painel "o que está
  errado" com sugestões; "Abrir no cartão ponto" (e tecla C) na central; botão "Abrir cartão ponto" no Desk
  (Inconsistência, Apuração Diária, Colaborador); link no Colaborador.
- **Etapas 9 e 10:** seleção de dias com Shift e "Abonar os dias"; "Alterações do período" (quem, quando, motivo,
  aprovação, envio).
- **Etapa 11:** `fechamento.pendencias_guiadas` + botão "O que impede fechar" com "Abrir no cartão" por colaborador.
- **Etapa 12:** tabela "Lançamentos manuais" no Fechamento de Ponto (`Fechamento Ponto Ajuste Manual`), valor por
  `engine/valoracao.valor_manual`, somado à rubrica do ponto (o HRMS não aceita dois Additional Salary da mesma
  rubrica na mesma data), validação de colaborador e valor.
- **Etapas 13 e 14:** e2e `frontend/tests/e2e/cartao.spec.js` (leitura, central → cartão, sugestão, editar e salvar,
  horário inválido, axe nos dois modos); manuais do RH, do gestor e de teste (7.11 e 7.11A); regras no AGENTS.md.
  O Chromium do container tinha sumido na recriação do v16: reinstalado e agora no `docker/setup.sh`. O Playwright
  1.47 travava no Node 24 (nem o `--list` respondia: os testes de navegador estavam parados desde a migração):
  atualizado para 1.56.1 (`frontend/package.json`, só desenvolvimento). Teste de foco ajustado ao item novo do menu.
  Suíte de navegador: 50 testes verdes (7 do cartão).
- **Testes ao fim do PRD:** 357 Frappe OK (1 pulado, 24 min), 1.007 pytest (engine 99%), ruff limpo, `yarn lint`,
  `yarn build` e 50 testes de navegador OK.
- **Fora / pendente:** "Folga" e "Observação" no menu do dia não existem como tratamento (só abono); "Abonar
  período" (horas parciais) idem — ficam para uma decisão do RH. Primeiro envio real ao Secullum com o RH num
  colaborador de teste (confirmar se o abono deve ir em todos os grupos ou só no 1º).

## Tela única do cargo (docs/PRD-cargo.md, 22/10/2026)

- Pedido: configurar num lugar só "instrutor, recebe por hora, valor de X, todos os parâmetros do cargo". Decisões:
  um valor para todos do cargo; mudar o tipo no cargo muda todos os ativos.
- Campos novos no Cargo (Designation, fixtures): tipo de remuneração, valor e data, adicional noturno, banco padrão,
  jornada fragmentada, piso (tipo, valor, carga) e o resumo "Colaboradores e CCTs do cargo". Ao salvar
  (`cargo_padrao.on_update_designation`): tipo → todos os ativos (cópia horista do horário); valor → Atribuição de
  salário de cada ativo com salário diferente na data (reaproveita `planilha_salarios._gravar`); parâmetros → linha
  do cargo nas CCTs vigentes (CCT usada em período fechado não muda e vira aviso). CCT nova nasce com as linhas
  (`preencher_cct_nova`). Admissão ou troca de cargo recebe tipo e valor. `copiar_das_ccts` (after_migrate) faz o
  cargo herdar o que já estava nas CCTs (ex.: jornada fragmentada dos horistas), sem sobrescrever.
- Corrigido junto: "Tipo de remuneração por cargo" da revisão contava (e salvava) todos os colaboradores, mesmo sem
  mudança (`has_value_changed` sem documento anterior devolve verdadeiro).
- Testes: `configuracao_ponto/test_cargo_padrao.py` (7) e regressão de parâmetros por cargo, CCT, importação,
  revisão, planilha de salários e origem Secullum: OK.
- Pendência: o papel RH Ponto não edita o Designation (o ERPNext dá a escrita só a HR User/HR Manager). Para o RH
  editar, dar a ele também o papel HR User (não mudei permissões padrão).
- **Preenchimento no site de operação (22/10/2026):** tipo de remuneração dos 11 cargos com ativos (o do horário do
  Secullum, igual em cada cargo) e jornada fragmentada nos 3 cargos horistas (INSTRUTOR DE GINASTICA, PROFESSOR(A) DE
  MÚSICA, PROFESSOR DE EDUCAÇÃO FISICA; 16 dias reapurados). A pedido, **INSTRUTOR passou a Horista** (26 ativos, cópia
  horista do horário). Valor, piso, noturno e banco ficam para o Ricardo informar (nenhum salário lançado ainda).
- **Corrigido:** trocar o tipo (no cargo ou em "Tipo de remuneração por cargo") não reapurava os dias já apurados;
  agora vão para a fila (`cargo_padrao.reapurar_colaborador`). Instrutores: 1.310 dias reapurados em 24 s; atrasos
  259 → 0 e HE acima do limite 48 → 22 (regras de horista).

## Monitoramento de horistas (docs/PRD-monitoramento-horistas.md, 23/10/2026)

- Origem: `docs/prd_monitoramento_de_horistas.md` (proposta do RH), adaptada à estrutura; decisões DH-1 a DH-10
  confirmadas. Ajustes à proposta: aviso uma vez por limite (a regra "% N == 0" repetiria todo dia), Evolution v2
  (`number`/`text`; o servidor do Ricardo é 2.3.7), job às 19h, resolução sozinha abaixo do limite ou "Ciente".
- Feito: `engine/monitoramento_horista.py` (pytest 100%); Configuração Apuração (parâmetros e WhatsApp, botão de
  teste); DocTypes Alerta Horista (+ dias), Notificacao WhatsApp; tipos `excesso_jornada_horista` e
  `whatsapp_nao_enviado` (Select, sugestões, frontend); job `monitoramento_horistas.verificar` (cron 19h) e
  `whatsapp.enviar_pendentes` (de hora em hora, 8h-20h); `recontar` no Salvar do cartão e no Tratamento de Ponto;
  cliente `integrations/evolution/client.py` com mock; formato de impressão "Termo de Ajuste de Intervalo"; no cartão,
  sugestão "Incluir o intervalo do termo assinado", motivo pronto e anexo obrigatório (upload privado); card no Cockpit.
- Testes: 13 Frappe novos (`apuracao/test_monitoramento_horistas.py`) e regressão do cartão, envio, painel, fechamento,
  horista com escala e cargo; 862+ pytest; 8 do cliente Evolution; 50 testes de navegador; ruff e lint limpos.
- Aceite (banco real, só leitura): outubro teria 22 dos 26 INSTRUTORES no limite (186 ocorrências); ginástica, música
  e educação física: nenhuma. 10 horistas sem celular válido no cadastro.
- No site de operação o monitoramento ficou **desligado** (campos novos em branco no single): nada acontece até o RH
  ligar na Configuração Apuração. WhatsApp desligado.
- Pendências: o RH ligar o monitoramento e decidir o que fazer com os 22 instrutores de outubro (termos ou "Ciente");
  primeiro envio real do WhatsApp com a URL/chave/instância da Evolution; corrigir os celulares ausentes no Secullum.
- **Ajuste (23/10/2026, pedido do Ricardo):** com o monitoramento ligado, o dia de horista até 4h + tolerância sem
  pausa não gera mais a inconsistência diária `intrajornada` (o intervalo continua indenizado e o dia conta no alerta
  do mês); acima da tolerância (ex.: 5h10) continua aparecendo. `EntradaDia.tolerancia_aviso_intervalo`, preenchida
  pelo adaptador só com o monitoramento ligado. Site de operação: monitoramento **ligado** (15 min, limite 4, WhatsApp
  desligado); outubro dos horistas reapurado (791 dias): intrajornada diárias 220 → 34; 22 alertas no limite viraram
  22 inconsistências Altas (`excesso_jornada_horista`); 22 mensagens registradas como "não enviada (desligado)".

## Cenário por cargo e guia dos recursos (23/10/2026)

- Pedido: entender os recursos (Employee Grade, regra de premiação, regra de benefício...) com um exemplo real de cada
  cargo. Decisão do Ricardo: no **site de testes** (não mistura com os dados reais).
- `utils/cenario_cargos.py:montar` (`t cargos`, idempotente, um savepoint por recurso): 9 colaboradores novos na ES
  Fitness, um por cargo da operação, com outubro/2026 simulado; tela do Cargo preenchida; Employee Grade (Operacional,
  Docente, Administrativo); Regra de Benefício VA e Regra de Premiação (assiduidade); ASO, treinamento, uniforme;
  Grade de Aulas; Escala do mês + Troca de escala; Holiday List Assignment; férias pelo HRMS; atestado; correções pelo
  cartão; monitoramento de horistas; alertas diários; Fechamento de Ponto de outubro em rascunho com lançamento manual.
  Conferido: cada pessoa mostra só as situações planejadas; 50 testes de navegador continuam verdes.
- `docs/guia_recursos.md`: para que serve cada recurso, onde fica e o exemplo correspondente; onde configurar e testar o
  WhatsApp. Espaço **Ponto** ganhou o cartão **Horistas e WhatsApp** (alertas, mensagens, configuração).
- **Achado do HRMS v16:** férias e atestados exigem a **Holiday List Assignment** da empresa. `feriados.gerar_feriados`
  agora cria (e liga `default_holiday_list`) via `garantir_lista_no_hrms`; aplicado no site de operação a 6 empresas
  (`atribuir_listas_ao_hrms`). A "Live VV Ltda" não tem lista de feriados: gerar os feriados dela.
- Observação do cenário: o "Banco de horas por padrão" do cargo vale para admissões; quem já está no cargo é ajustado no
  cadastro (ou "Banco de horas por cargo" da revisão).

## Configuração do site de operação e WhatsApp geral (24/10/2026)

- Decisões CO-1 a CO-4 (`docs/configuracao_operacao.md`): SENALBA × SINDELIVRE para todas as empresas do ES;
  ginástica por hora trabalhada; Employee Grade por área; WhatsApp começa pelo ponto do dia.
- Feito no site de operação (backup antes): CCT nova em 6 empresas (as genéricas encerradas em 30/04/2026),
  colaboradores ligados, 3.024 dias reapurados; Employee Grade por área (campo Grade visível de novo); regras de envio
  criadas (envio geral desligado). Rotinas em `utils/config_operacao.py`.
- WhatsApp como recurso geral: DocType **Regra Envio WhatsApp** (evento, colaborador/gestor, empresas e cargos, hora,
  textos, Testar e Simular), `apuracao/regras_whatsapp.py` (cron de hora em hora do ponto do dia, sem repetir pela
  chave), `engine/comunicacao.py`; o alerta de horista usa a regra quando existe. Testes: 3 pytest, 5 + 1 Frappe.
- Traduções: 97 itens do menu do HRMS (licenças, turnos e frequência, desempenho, recrutamento, impostos, despesas) e
  "Relatórios"; tipos de licença padrão renomeados para português (`localizacao.traduzir_tipos_de_licenca`, também no
  `concluir_instalacao`).
- Pendente: os valores da seção "A informar pelo RH" de `docs/configuracao_operacao.md`.
- Textos das 3 regras de WhatsApp gravados no site de operação (batida esquecida, falta, horista — este com o texto
  aprovado no `docs/prd_monitoramento_de_horistas.md`, 7.1); filtro do cargo INSTRUTOR na regra do horista. Nomes nas
  mensagens no formato próprio ("Leandro da Silva"; o Secullum guarda em maiúsculas): `comunicacao.nome_proprio`.

## Respostas do RH aplicadas no site de operação (26/10/2026)

- `utils/config_operacao.py:aplicar_respostas_rh` (idempotente; backup antes): tela do Cargo de recepção (R$ 1.776,50),
  ASG (R$ 1.650,00), ginástica (R$ 40,15/h) e musculação (R$ 16,50/h) com salário = piso desde 01/11/2026 (36
  atribuições de salário); VR R$ 22/dia trabalhado (recepção e ASG) e prêmio assiduidade da recepção (250/150/0) em
  cada empresa do ES desde 01/11/2026; tarifa VT R$ 5,10 e 2 trajetos/dia para 25 de recepção e ASG; 36 Escalas de
  novembro pelo horário do Secullum. Detalhes e pendências em `docs/configuracao_operacao.md`.
- Segunda rodada (`aplicar_respostas_rh_2`): banco ligado para os 28 atuais de recepção/ASG (desde 01/11/2026);
  mínimo de 40 h semanais para os 34 instrutores horistas; insalubridade de 20% sobre o salário base do ASG em cada
  empresa do ES (desde 01/11/2026); WhatsApp às 9h (já era o padrão).
- Pendente: CartãoGV e RG de cada um e código GVBus; laudo LTCAT, EPI, uniforme, treinamentos e ASO do ASG;
  credenciais da Evolution.

## Atualização minor do v16 (26/10/2026)

- Frappe 16.52.0 → **16.53.0**, ERPNext 16.51.1 → **16.52.1**, HRMS 16.51.0 → **16.52.0** (branch `version-16`, pedido
  do Ricardo pelo aviso do Desk). Backup dos 3 sites antes; commits anteriores em `/workspace/antes_update_20261026.txt`
  (frappe 4515014c, erpnext 5af6561f, hrms 2478afc7) para voltar atrás. Migração dos 3 sites sem erro; `bench build`.
- Aviso "Novas atualizações estão disponíveis" desligado (System Settings → `disable_system_update_notification`) nos
  3 sites. Próximas atualizações: mesmo roteiro (backup, pull, migrate, build, suíte no site de testes).
- Suíte no site de testes: 383 testes, 2 falhas que não eram da atualização, corrigidas nos testes: `Employee.grade`
  visível desde a CO-3 e cargo com/sem acento na importação (o banco compara sem acento e reaproveita o cargo já
  cadastrado, ex.: "Educação Física" do cenário de exemplo).

## Cockpit de escalas — etapa 1 do plano conjunto (CE 1, 26/10/2026)

- `docs/PRD-tratamento-inconsistencias.md` criado (proposta do RH em PDF, decisões DT-1 a DT-11) e intercalado com o
  cockpit no plano conjunto (`docs/PRD-cockpit-escalas.md`, 8.1).
- `engine/escala_validacao.py` (puro, CE-04/CE-05): `quebras_da_escala`, `validar` (só as quebras novas e as do dia
  alterado; batidas reais no lugar da escala nos dias passados; antecedência com `agora`), `solucoes_ajuste`
  (solução A: pausa mantendo as horas, começar mais tarde, terminar mais cedo, intervalo de no máximo 2h — só entra
  o ajuste que resolve sem criar outra quebra) e `substitutos` (solução B: colegas sem nenhuma quebra somando o turno
  ao que já têm no dia, menor carga da semana primeiro). Quebras: interjornada, intervalo (15 min acima de 4h, 1h ou
  o reduzido da CCT acima de 6h), intervalo acima de 2h sem jornada fragmentada, excesso acima de 10h e sobreposição
  (bloqueiam), 7º dia, domingos pelo limite do gênero, feriado sem folga (modo e prazo da CCT), indisponibilidade
  e antecedência de 48h. `minutos` de cada quebra é a base do custo (CE 2).
- Defaults novos: `JORNADA_MAXIMA_COM_HE_MIN` (600) e `ANTECEDENCIA_ESCALA_MIN` (48h).
- Testes: 27 pytest novos (cobertura do módulo 98%); engine 900 testes, cobertura 99%; ruff limpo.
- Pendente para as próximas etapas: a leitura dos dados (escala, batidas, CCT, cargo, indisponibilidade) fica na API
  do cockpit (CE 4); o custo das quebras é a etapa 4 do plano conjunto (CE 2). Próxima: TI-E1.

## Tratamento de inconsistências — TI-E1 (etapa 2 do plano conjunto, 26/10/2026)

- `engine/sugestoes.py`: ações novas `jornada_completa` (todas as batidas previstas, DT-9), `atestado` (DT-5),
  `abono_parcial` (DT-6), `folga_compensatoria` (sete dias, domingos e descanso semanal, DT-8) e `cobrar_whatsapp`
  (batida ímpar e falta, TI-08); `Sugestao.minutos` para pré-preencher vários horários; `intervalo_do_termo` (meio
  do trecho contínuo mais longo com o intervalo exigido pela jornada: 07:00–17:00 → 12:00 às 13:00, DT-10);
  "Manter" diz o efeito sem criar verba: falta pelo tipo de remuneração (mensalista perde o dia e o DSR; horista as
  horas e, se a CCT mandar, o DSR proporcional), atraso e HE pelo destino (banco ou folha).
- `cartao_ponto.dia_do_cartao`: contexto com o intervalo curto/limites da CCT e, só nos dias com inconsistência, banco
  na data (`banco_horas.participa`, `debita_atrasos`) e `falta_horista_desconta_dsr`; as sugestões levam `horas`.
- Frontend (mínimo, até a TI-E5): "Preencher a jornada prevista" e o intervalo do termo já calculado entram na grade
  do cartão. As ações novas sem tela (atestado, abono parcial, folga, WhatsApp) ficam escondidas pelo `usavel` do
  painel até as etapas delas; na TI-E5, tirar o "Ajustar a Escala do Mês" (Desk) duplicado pela folga compensatória.
- Testes: pytest 907 (engine 99%); Frappe `test_cartao_ponto` (+1), `test_monitoramento_horistas`, `test_painel`
  verdes; `yarn lint` e `yarn build` ok.

## Tratamento de inconsistências — TI-E2 (etapa 3 do plano conjunto, 27/10/2026)

- Inconsistencia de Ponto: status **Mantida** (`motivo_manter`, `mantida_por`, `mantida_em`; `resolvido_em` também
  preenchido). `inconsistencias.manter` (gestor/RH com permissão de escrita; Alta exige motivo) e `desfazer_manter`
  (só RH); `registrar_inconsistencia` não reabre a mantida (só atualiza descrição e severidade).
- Apuracao Diaria: status **Ressalva** quando todas as inconsistências de severidade Média/Alta do dia estão mantidas
  (`servico._status` + `inconsistencias.tipos_mantidos`); conta como conforme (`engine/painel.taxa_conformidade`).
  Nada muda nos minutos: o intervalo suprimido continua pago pelo ponto real (DT-2).
- Endpoints `acoes.manter` / `acoes.desfazer_manter`; ação "Manter com ressalva" na lista do Desk; filtro "Mantidas"
  no painel; `BadgeStatus` "OK (ressalva)" e "Mantida (ressalva)"; espelho mostra "(tratada)".
- Testes: `apuracao/test_inconsistencia_mantida.py` (5), `test_painel` do engine (+1); `test_apuracao`, `test_painel`,
  `test_cartao_ponto` verdes.

## Cockpit CE 2 e TI-E3 (etapas 4 e 5 do plano conjunto, 27/10/2026)

- `engine/escala_custo.py` (CE-06): `custo_quebra` (interjornada como HE com o % da CCT; intervalo com o % da
  indenização; 7º dia e feriado sem folga = horas do dia +100%; domingos, intervalo > 2h, indisponibilidade e
  antecedência sem valor, com o risco escrito; excesso/sobreposição = None, bloqueiam), `custos`, `total` e
  `custo_turno` (horas x valor-hora + noturno com hora ficta + dobro). Base = `valoracao.BaseValoracao`, com o
  adicional de risco no valor-hora das extras (OJ 47). Só previsão: o pagamento continua pela apuração (DE-3).
- Abono parcial (TI-06): Tratamento de Ponto tipo **"Abono parcial"** com `minutos_abonados` (obrigatório, > 0; não
  vai ao Secullum); `adaptador.abonos_parciais` (memo no lote) → `EntradaDia.minutos_abonados` → `apurar_dia` reduz só
  o atraso/saída antecipada (os minutos viram normais). Endpoint `acoes.abono_parcial`.
- Testes: engine 914 (+6 custo, +1 abono); Frappe `test_inconsistencia_mantida` (6, com o abono parcial),
  `test_apuracao` verdes.

## Cockpit CE 3 (etapa 6 do plano conjunto, 27/10/2026)

- DocType **Turno Padrao** (Configuracao Ponto): empresa, nome, cargo (vazio = todos), entrada, saída (menor = dia
  seguinte), pausa em minutos (padrão 15) e início da pausa (vazio = meio do turno), cor, ativo; calcula os minutos
  trabalhados e avisa (sem impedir) as quebras do turno isolado. Regra pura em `engine/turno_padrao.py`.
- DocType **Indisponibilidade** (colaborador, período, dia inteiro ou faixa de horário, motivo sem dado de saúde,
  situação Pendente/Aprovada/Recusada, origem Gestor/Colaborador); visibilidade em `permissoes` e `hooks`.
- `configuracao_ponto/turnos.py`: `turnos_da_empresa` (com os períodos) e `indisponibilidades` (aprovadas →
  `escala_validacao.Indisponibilidade`).
- Escala Mensal Dia: `turno_padrao`, `quebras`, `justificativa`, `custo_estimado`, `alterado_por`, `alterado_em` (CE-10).
- Testes: pytest do turno padrão (2, cobertura 100%); Frappe `configuracao_ponto/test_turnos.py` (4).

## Tratamento de inconsistências — TI-E4 e TI-E5 (etapas 7 e 8 do plano conjunto, 27/10/2026)

- Componentes: `Balao.vue` (ancorado no elemento clicado, abaixo ou acima conforme o espaço; folha inferior abaixo de
  640 px; `role="dialog"`, foco preso, Esc devolve o foco, clique fora fecha), `PopoverInconsistencia.vue` (itens com
  severidade, explicação, custo e ações vindas do servidor — reaproveitado pelo cockpit) e `DialogoTexto.vue` (modal
  central com texto e, se preciso, minutos).
- Cartão ponto: `PainelDoDia.vue` removido; o "! n" e a data abrem o balão do dia. Ações executáveis no balão:
  "Manter" (motivo obrigatório na Alta → `acoes.manter`), "Abonar só os minutos do atraso" (`acoes.abono_parcial`,
  minutos sugeridos = atraso do dia), "Lançar atestado" (`acoes.lancar_atestado`) e "Dar folga compensatória (Escala
  do mês)" (abre a Escala Mensal do mês no Desk; substitui o antigo "Ajustar a Escala do Mês"). Badges: "Alterado"
  (já existia) e "OK (ressalva)".
- Testes: e2e `cartao.spec.js` 8/8 (balão no lugar do painel, axe nos modos claro e escuro, manter com ressalva e
  desfazer); engine 924; `yarn lint`/`yarn build` ok.

## Cockpit CE 4 (etapa 9 do plano conjunto, 27/10/2026)

- `apuracao/cockpit_escala.py`: `mes` (grade colaboradores x dias com a escala vigente — dias passados pelas batidas
  reais —, quebras do mês, travas de dia útil (DE-8), período fechado, indisponibilidade, auditoria, equidade e
  paleta de turnos), `validar` (quebras novas com custo, solução A por dia, custo do turno, dias travados/fechados),
  `substitutos` (solução B: mesma empresa e cargo, visíveis ao usuário) e `gravar` (bloqueio não grava; quebra ou dia
  útil exige justificativa; grava na Escala Mensal com `turno_padrao`, `quebras`, `justificativa`, `custo_estimado`,
  `alterado_por/em`). Leituras no `modo_lote`; parâmetros da CCT/cargo/perfil (intervalo reduzido, jornada
  fragmentada, limite de HE, feriados e modo/prazo do feriado, domingos por gênero e empresa).
- `engine/escala_equidade.py` (verde/laranja/vermelho com texto pela média da equipe; 3 meses pela apuração) e
  `fechamento.base_para_custo` (mesmas fontes da folha).
- Testes: Frappe `apuracao/test_cockpit_escala.py` (7); pytest da equidade (1).

## Cockpit CE 5, CE 9 e CE 6 (etapas 10 a 12 do plano conjunto, 27/10/2026)

- **Rascunho → Publicar (CE-11):** DocTypes `Rascunho de Escala` (um por colaborador e dia; a apuração não lê),
  `Publicacao de Escala` + `Publicacao de Escala Linha` (antes/depois por dia). `cockpit_escala.salvar_rascunho`
  (mudança a < 48h publica na hora, com justificativa), `descartar_rascunho`, `publicar` (Escala Mensal, registro e
  resolução da `escala_nao_publicada`), job `avisar_rascunhos_esquecidos` (de hora em hora). Tipo novo de
  inconsistência `escala_nao_publicada` (Select, `sugestoes`, `inconsistencias.js`).
- **Repouso semanal:** `escala_validacao.ajustar_repouso` — turno no dia de repouso move o repouso para outro dia livre
  da semana (domingo primeiro); a API devolve `ajustes` e grava junto (a Escala Mensal exige um repouso por semana).
- **Tela `/ponto/escalas` (CE-01 a CE-03, CE-07):** grade colaboradores x dias, modo "Fim de semana e feriados" /
  "Mês completo", filtro de cargo, paleta de turnos padrão (arrastar com clone, vue-draggable-plus 0.6.1), cartão
  tracejado = rascunho, dias passados/fechados sem arraste, dia útil travado, indisponível listrado, equidade com
  texto, botões Publicar (n) e Descartar. Teclado: setas, Enter/Espaço pega e solta, C copia, Delete remove, Esc
  cancela, anúncios em `aria-live`. Lógica de montagem em `utils/escalas.js`.
- **Assistente (CE-05/CE-06):** depois de cada movimento a tela chama `validar`; sem quebra grava o rascunho; com
  quebra abre o balão com cada quebra, o custo de manter e as soluções A (ajuste), B (colegas sem conflito, menor carga
  primeiro) e C (manter com justificativa; desabilitado quando bloqueia) e "Desfazer".
- Testes: Frappe `test_cockpit_escala` 12; pytest `ajustar_repouso`; e2e `escalas.spec.js` 4/4 (teclado, rascunho,
  descartar, assistente com a solução A, axe claro/escuro).

## Cockpit CE 7 e TI-E6 (etapas 13 e 14 do plano conjunto, 27/10/2026)

- Regra Envio WhatsApp: eventos **"Escala: turno incluído/alterado/removido"** e **"Cobrança de inconsistência"**;
  homologação **Em teste / Em produção** (`situacao`, padrão Em teste; regra sem situação conta como em teste) e
  contador `envios_teste`. Só RH Ponto/System Manager colocam em produção. Decisão: as regras que já existiam também
  passam por teste (o envio geral do site de operação estava desligado; nada tinha saído).
- `whatsapp.enviar`: regra em teste → "Aguardando envio manual"; `whatsapp.enviar_manual` (RH, sem esperar o horário,
  conta o envio de teste; botão "Enviar agora" na Notificação). Notificacao WhatsApp ganhou `inconsistencia`,
  `publicacao`, `id_mensagem` (key.id da Evolution), `entregue_em`, `lida_em` e as situações Entregue/Lida.
- `apuracao/whatsapp_escala.py`: `avisar_publicacao` (uma mensagem por pessoa com `{mudancas}` — "• sáb 07/11:
  08:00-11:00, 11:15-14:15 (antes: Neutro)" — e `{empresa}`, DE-4; sem regra que alcance, ninguém recebe) chamado ao
  registrar cada publicação; `texto_cobranca` e `cobrar_inconsistencia` (TI-08, texto editável, nunca com CID).
- Cartão: ação "Cobrar pelo WhatsApp" (modal com o texto pronto) e marca "✓ WhatsApp enviado/entregue/lido" sob a data.
- Testes: Frappe `test_whatsapp_escala` (5); `test_regras_whatsapp` e `test_monitoramento_horistas` com as regras em
  produção (cobrem o envio automático); `test_cockpit_escala`, `test_cartao_ponto` verdes.

## Cockpit CE 10, CE 8 + TI-E7, CE 11, CE 12 e CE 13 (etapas 15 a 17 do plano conjunto, 27/10/2026)

- **Comprovante de ciência (CE-12):** parser puro `integrations/evolution/webhook.py` (messages.update; status em texto
  ou número do Baileys; só avança Enviada → Entregue → Lida) e `whatsapp.webhook_evolution` (allow_guest, POST, token
  secreto em Configuração Apuração `evolution_webhook_token`, comparação em tempo constante). Cockpit mostra "✓ aviso
  enviado / ✓✓ entregue / ✓✓ lido" e "Sem leitura e com turno em até 24h".
- **Fechamento conjunto (CE 8 + TI-E7):** relatório **Quebras Assumidas** (previsto x realizado da apuração); espaço
  Ponto com Cockpit de escalas, Turnos padrão, Indisponibilidades, Publicações e o relatório; manuais do gestor e do RH;
  seção nova no AGENTS.md. Site de testes recriado (`docker/site_testes.sh`): a deriva de dados acabou e a suíte de
  navegador ficou 57/57 (teste de foco estabilizado: espera a lista antes do Tab; ordem do menu com "Escalas").
- **Copiar, modelo e distribuição justa (CE-13):** `engine/escala_sugestao.py` (origem da cópia por semana/mês, modelo
  pelo turno mais frequente por dia da semana, distribuição gulosa sem quebra pela menor carga — a carga não conta os
  turnos sendo redistribuídos). DocType `Modelo de Escala` (+ linha). Endpoints `copiar`, `salvar_modelo`,
  `aplicar_modelo`, `distribuicao_justa`, `aplicar_distribuicao` (gravam em rascunho só os dias sem quebra/trava; os
  outros voltam listados para o assistente). Barra "Ferramentas" na tela.
- **Indisponibilidade pelo colaborador (CE-14):** `apuracao/disponibilidade.py` (token HMAC-SHA256 com a chave do site,
  7 dias, só o mês pedido; `pedir` pelo evento "Escala: pedido de disponibilidade"; `dados`/`enviar` sem login;
  `pendentes`/`decidir` no cockpit), prazo `Configuração Apuração.dia_limite_disponibilidade` (padrão dia 20 do mês
  anterior), página `www/disponibilidade` em `/ponto/disponibilidade` (rota antes da regra geral do painel).
- **Celular (CE-15):** abaixo de 640 px a grade vira agenda por dia (Cobrir este turno → colegas sem conflito, Remover,
  Incluir turno; alvos de 44 px; sem rolagem horizontal).
- Testes: pytest webhook (4) e sugestão (5); Frappe `test_cockpit_escala` 16, `test_disponibilidade` 4,
  `test_whatsapp_escala` 6; e2e 59 (escalas 5, disponibilidade 1).

## Cockpit CE 14 a 16 — horário fixo com assinatura (etapas finais do plano conjunto, 27/10/2026)

- `engine/alteracao_jornada.py`: classificação Ciência / Concordância / Proibida (lei: excesso, intervalo,
  interjornada, sobreposição, intervalo > 2h, 44h; redução de salário), noturno, turno (manhã/tarde/noite), resumo do
  horário e comparação. Só dias flexíveis mudando = **Dispensada** (sem assinatura).
- Cadastro: `Employee.escala_flexivel` e `dias_flexiveis` (fixtures); o cockpit não trava dia útil flexível.
- DocTypes `Alteracao de Jornada` (+ linha: perfil desejado, impacto, classificação, perfil SEC igual e número,
  assinatura, trilha, envio ao Secullum). `apuracao/jornada_assinatura.py`: `validar_cenario`, `enviar_para_assinatura`
  (regra "Jornada: documento para assinar"), página `/ponto/assinar` (`documento`, `pedir_codigo` — 6 dígitos, 15 min,
  pelo WhatsApp sem homologação —, `assinar` — CPF + código, PDF com a trilha, SHA-256, anexado ao Employee —,
  `recusar`), `registrar_papel`, `imprimir`, `_tentar_liberar` (só com todos e com o perfil SEC: histórico desde a data
  de início e reapuração), job diário `acompanhar` (vencidos, liga o horário criado no Secullum, envio) e
  `enviar_ao_secullum` (trava `Configuracao Secullum.envio_horarios`, padrão Bloqueado). Tipos novos de inconsistência
  `alteracao_jornada` e `envio_horario_secullum`.
- Diferença do PRD: o cenário é montado no Desk (novo horário = um Perfil de Jornada escolhido), com o impacto
  (carga, noturno, classificação) na própria linha, em vez da simulação na grade do cockpit.
- Testes: pytest `test_alteracao_jornada` (5); Frappe `test_jornada_assinatura` (9); e2e da página de assinatura.

## Plano conjunto concluído — sites de operação (27/10/2026)

- `ponto.localhost` e `localhost` com backup e `migrate` (DocTypes e campos novos). `config_operacao.aplicar_cockpit`
  no site de operação: turnos T1 08:00–14:15 e T2 14:00–20:15 (15 min de pausa, DE-1) nas 6 empresas do ES e as
  regras de WhatsApp "Aviso de escala publicada", "Cobrança de inconsistência", "Pedido de disponibilidade" e
  "Documento de horário para assinar", todas **Em teste** (envio geral continua como estava).
- Conferência com os dados reais (novembro): `cockpit_escala.mes` de 0,7 s a 3,3 s por empresa (até 15 pessoas),
  nenhuma quebra na escala gerada do horário do Secullum.
- Pendências para ligar no site de operação: credenciais e webhook da Evolution (token em Configuração Apuração),
  passar as regras para "Em produção" depois dos envios de teste, e decidir a trava `envio_horarios` do Secullum.
- Verificação final: ruff limpo; pytest 1144 (engine 99%); **suíte Frappe completa 429 testes OK**; e2e 58/58.
  Site de testes recém-recriado precisa de `throttle_user_limit` alto (a suíte cria centenas de usuários em minutos e o
  Frappe recusa com "Throttled" acima de 60 por hora): `docker/site_testes.sh` já grava (`set-config -p`, número).

## Cockpit: horário fora do padrão direto na grade (27/10/2026, pedido do RH)

- Clique no dia (ou Enter pelo teclado; "Editar horário"/"Outro horário…" no celular) abre o editor do dia
  (`DialogoTurno.vue`): Trabalho com 1 a 3 períodos de entrada/saída (a pausa é o espaço entre eles; total e virada do
  dia mostrados), Folga (sem turno) ou Repouso semanal; mostra as quebras atuais do dia. Aplicar passa pela mesma
  validação/assistente e vira rascunho. O clique que encerra um arraste não abre o editor.
- e2e `escalas.spec.js` 6/6 (criar 09:00–13:00 + 14:00–16:00 e editar para folga).

## Correção: limite de HE (art. 59) em feriado e folga (27/10/2026)

- Erro: em feriado/folga/dia sem jornada todo o tempo é pago como extra (certo), mas o alerta `he_acima_limite`
  comparava esse total com as 2h do art. 59 — um feriado de 8h15 (instrutor, 12/10) acusava 495 min de HE.
- `engine/apuracao_dia.py`: nesses dias o limite vale só para o que passa de 8h no dia (a jornada normal); o
  pagamento não muda. Mensagem nova: "N min além da jornada do dia...". Testes: 3 pytest novos (o caso real, feriado
  acima de 10h e folga trabalhada).
- Site de operação: as 79 inconsistências abertas foram reapuradas; 55 resolveram (o 12/10 ficou "Ok", com as 495 min
  de HE a 100% mantidas) e 24 continuam (passaram de fato de 10h no dia).

## Cartão ponto: banco de horas no cabeçalho (27/10/2026, pedido do RH)

- `cartao_ponto.banco_do_cartao` (só para quem participa do banco no mês, por `banco_horas.participa`): saldo na data
  (fim do mês ou hoje) pelo engine FIFO (`estado_banco`), créditos e débitos do mês, o que vence no prazo de alerta da
  CCT e o link "Ver movimentos". Bloco "Banco de horas" no cartão. Teste Frappe novo (`test_cartao_ponto` 10);
  e2e do cartão 8/8.
- No site de operação o banco da recepção/ASG vale desde 01/11/2026 (AJ-05): o bloco aparece a partir de novembro.

## Cobrança em todo o ponto do dia e convite para um turno (27/10/2026, pedido do RH)

- `engine/sugestoes.py`: "Cobrar pelo WhatsApp" (texto pronto e editável) no fim de toda inconsistência do ponto do
  dia (`COBRAVEIS`: batidas, falta, atraso, HE, intervalos, interjornada, descanso, domingos, 7º dia, aula, estágio,
  horista); cadastro, EPI e Secullum continuam sem.
- **Convite para um turno** (amplia o CE-14): DocTypes `Convite de Turno` (+ resposta por pessoa), evento de WhatsApp
  "Escala: convite para turno", `apuracao/convite_turno.py` (`candidatos` — quem do cargo faz sem quebra, somando ao
  que já tem no dia, menor carga primeiro —, `convidar`, página sem login `/ponto/convite` com "Posso"/"Não posso",
  `abertos`, `preencher`, `cancelar`). No cockpit: "Convidar para um turno" (dia, turno padrão ou outro horário,
  cargo, pessoas pré-marcadas quando sem quebra) e a seção "Convites para turno" com as respostas e "Escalar" (passa
  pela validação/assistente e vira rascunho). O link do mês continua como "Pedir disponibilidade do mês".
- Testes: pytest 960; Frappe `test_convite_turno` (3); e2e escalas 7, cartão 8, páginas sem login 2.
- Site de operação migrado (backup antes); regra "Convite para turno" criada Em teste.

## Cobrança com a mensagem padrão já escrita (27/10/2026)

- Erro: o modal da cobrança abria vazio — `DialogoTexto` só lia o texto inicial ao mudar de fechado para aberto, e as
  telas o montam já aberto. Agora lê na montagem (`immediate`); vale também para os minutos do abono parcial.
- Mensagem padrão com o motivo em linguagem de RH (`whatsapp_escala.motivo_da_cobranca`: a explicação do tipo + o
  detalhe do dia). Ex.: "Motivo: O intervalo de almoço ficou menor que o mínimo (Intervalo de 0 min; exigido 60 min)."
- Sem celular no cadastro o modal abre do mesmo jeito (texto pronto para copiar) com o aviso.
- e2e: turnos de teste ficam inativos no fim (turno usado em escala não pode ser apagado); cartão + escalas 16/16.

## Cobrança: "procure o seu gerente" e atalho para a mensagem padrão (27/10/2026)

- Texto padrão da cobrança termina em "Por favor, procure o seu gerente para justificar o mais breve possível" (o
  colaborador não tem o aplicativo do Secullum). No site de operação, as 5 regras novas (cobrança, aviso de escala,
  convite, disponibilidade, assinatura) receberam o texto padrão no campo da mensagem, para o RH ver e editar.
- O modal de cobrança do RH tem o link "Editar a mensagem padrão (regra de envio)". Caminho no Desk: espaço Ponto →
  cartão "Horistas e WhatsApp" → "Regras de envio do WhatsApp".

## Intervalo do termo: ordem no cartão, só sem pausa e pausa remunerada (28/10/2026, decisões do RH)

- Tela: o intervalo do termo entra na ordem do dia (`utils/cartao.inserirEmOrdem`): 09:18 / 13:34 + 11:26 e 11:41 →
  E1 09:18, S1 11:26, E2 11:41, S2 13:34 (a saída original vai para a Saída 2). Antes ocupava Entrada 3/Saída 3.
- Sugestão só no dia **sem nenhuma pausa** (entrada e saída): com pausa, mesmo curta (12/10: 14 min de 15), o termo não
  aparece — fica Corrigir batida, Manter e Cobrar (`sugestoes.intervalo_do_termo`).
- Pagamento: a pausa do termo é **remunerada** — o intervalo conta como dado (sem intervalo suprimido/indenização), mas
  os minutos são pagos como trabalhados (02/10: 4h16). `adaptador.pausas_do_termo` → `EntradaDia.minutos_pausa_termo`,
  somado ao `trabalhado` em `apuracao_dia`. Nada vai ao banco.
- **Horista não tem banco de horas** (RH mudou de ideia no mesmo dia): `config_operacao.desligar_banco_horistas`
  desligou os 34 instrutores ligados mais cedo (ainda não vigentes: `banco_horas_desde` volta a vazio, nenhum
  movimento existia) e tirou o banco padrão dos cargos de instrutor; `ligar_banco_atuais` ignora horistas. Backup antes.
- Testes: pytest 961 (termo só sem pausa; caso 02/10 → 11:26 às 11:41; pausa remunerada 4h16); Frappe
  `TestPausaDoTermo` (9h com 1h do termo → 9h pagas, intervalo suprimido 0); e2e do cartão 9/9.

## PRD do termo de ocorrências (29/10/2026)

- Criado `docs/PRD-termo-ocorrencias.md` (TO-01…TO-13, decisões DO-1…DO-13, etapas TO-E1…TO-E7): termo por
  colaborador com as ocorrências e a correção sugerida, WhatsApp ao colaborador, e-mail com PDF ao gerente da unidade,
  página de confirmação (conforme / com alteração item a item / recusa com 2 testemunhas) que aplica direto, cobrança
  diária ao gerente após 3 dias úteis e aviso ao RH no 10º, assinatura pelo celular, lote no cockpit, reincidência.
- Revisão do RH (29/10/2026): o gerente é o **Reporta a** (cadastro que já existe) e a conta de e-mail é a tela
  **Email Account** do Frappe (Google). Implementadas as etapas TO-E1 a TO-E7 (abaixo).

## Termo de ocorrências: implementação (29/10/2026)

- Engine `engine/termo_ocorrencias.py`: itens por dia, regularização proposta (batida repetida → batida prevista →
  intervalo do termo; o resto "Ciente: …" com o texto do Manter), resumo do WhatsApp, dias úteis, cobrança
  (`avisos_do_dia`) e reincidência. 13 testes; engine 978 testes, 98,85%.
- DocTypes **Termo de Ocorrencias** (TOP-AAAA-#####, com trilha da confirmação e testemunhas) e **Item do Termo de
  Ocorrencias**; status **Aguardando termo** e campo `termo` na Inconsistencia de Ponto (registrar/resolver/servico
  tratam como Mantida: não reabre; se o problema some, resolve); tipos `termo_sem_gerente`, `termo_nao_assinado`,
  `email_termo_nao_enviado` (sugestões, nomes no painel); Notificacao WhatsApp com destinatário RH e link `termo`;
  eventos de regra "Termo de ocorrências", "Termo pendente — gerente/RH" com textos padrão; seção "Termo de
  ocorrências" na Configuracao Apuracao; permissões por colaborador visível.
- `apuracao/termo_ocorrencias.py`: `preparar`/`emitir` (um termo em aberto por colaborador), PDF (texto da seção 4 do
  PRD, QR code para a página do gestor), e-mail ao Reporta a com cópia ao RH (sem gestor/sem conta → pendência),
  WhatsApp ao colaborador, página `/ponto/termo` (`www/termo`: gestor confirma conforme / com alteração item a item /
  recusa com 2 testemunhas; colaborador assina com CPF + código), aplicação direta pelo `cartao_ponto.salvar` (um
  savepoint por dia; intervalo do termo com `MOTIVO_TERMO`), `cobrar_pendentes` (cron 9h, dias úteis),
  `lista_semanal` (segunda 8h, se ligada), `lote`/`emitir_lote`/`pendentes`, `cancelar`, `reenviar`.
  `cartao_ponto.contexto_do_dia` passou a ser a fonte única do contexto das sugestões (cartão e termo).
- Painel: botão **Termo de ocorrências** no cartão (DialogoTermo), tela **Termos** (lote por problema + aguardando
  assinatura), cartão no cockpit e "Aguardando termo" no balão do dia. Corrigido o link dos cartões do cockpit
  ("Abrir a central", "Ver na central"), que saía sem href.
- Testes: Frappe `test_termo_ocorrencias` (9: conforme, com alteração/não reconhece/ciente, recusa, intervalo do termo,
  link inválido/papel errado, um aberto por vez/cancelar, sem gestor/sem conta, cobrança em dias úteis, lote); e2e
  `termo.spec.js` (3, com axe). PDF real conferido (wkhtmltopdf + QR).
- Suíte completa: Frappe 443 testes (2 falhas corrigidas depois: `test_monitoramento_horistas` esperava 4h01 — a pausa
  do termo agora é paga, 252 min — e o commit dos testes do termo vazava dados; neutralizado com
  `patch.object(frappe.db, "commit")`); e2e 64 (o teste de foco ganhou o item "Termos" do menu). Site de operação
  migrado (backup antes) e `config_operacao.aplicar_termo` criou as 3 regras do termo Em teste.
- Complemento (29/10/2026, o resto do PRD): filtro "Aguardando termo" na central; período desde o último termo
  (editável) e "Ver PDF (prévia)" (`previa_pdf`) no diálogo; dias úteis restantes nos termos do cartão; explicação de
  cada ocorrência no e-mail; **comprovante** da confirmação (PDF do termo + registro: quem, quando, IP, aparelho,
  respostas, testemunhas) anexado ao termo e aos tratamentos — na via celular é o PDF assinado; histórico (`Version`)
  das mudanças de status; "Ciente" do Alerta Horista no limite quando o termo tratou dias de intervalo; lote em fila
  com barra de progresso (`emitir_lote`/`progresso_lote`); "Sugestão da semana" (`lista_sugerida`) e filtro de
  atrasados na tela Termos; relatório **Termos de Ocorrencias** (`engine.termo_ocorrencias.estatisticas`). PRD ajustado
  em dois pontos (link do colaborador na mesma página; batida repetida propõe desconsiderar). Testes: engine 979
  (98,86%), Frappe `test_termo_ocorrencias` 12, e2e `termo.spec.js` 4 + central/filtros/foco.
- Pendências: conta Google no Email Account (senha de app); preencher o Reporta a e o celular/e-mail dos gestores;
  celular/e-mail do RH na Configuração; homologar as regras novas (Em teste); revisão do texto do termo por advogado;
  migrar o site de operação.

## Termo: quem recebe por empresa (30/10/2026, revisão do RH)

- O RH pediu que o destinatário seja **por empresa, uma ou mais pessoas, colaborador ou usuário** (o RH é
  terceirizado; contabilidade e outros têm acesso e não são funcionários). Nova tabela filha **Destinatario do Termo**
  na Configuracao Apuracao (empresa; Colaborador — cargo para filtrar e a pessoa — ou Usuário; e-mail e celular do
  cadastro ou digitados; recebe e-mail; recebe cobrança). `termo_ocorrencias.destinatarios(emp)`: a tabela da empresa;
  sem ninguém, o Reporta a. E-mail único para todos os destinatários; cobrança diária a cada um (chave por celular);
  lista semanal agrupada por destinatário; pendentes e diálogo mostram os nomes. `whatsapp.reenviar` não troca o
  número de mensagem de termo.
- A conta Google o RH cadastra direto no Email Account.
- Testes: `test_termo_ocorrencias` 13 (novo: colaborador + usuário não funcionário recebem e-mail e cobrança). Suíte
  completa antes desta mudança: Frappe 446 OK, e2e 65 OK.


## PRD do planejador de escalas 5x2 (29/10/2026)

- Analisado o PDF "PRD: Módulo Simulador de Transição 5x2" e criado `docs/PRD-planejador-5x2.md` (PE-01…PE-12,
  DP-1…DP-10, Q-1…Q-8, etapas PE-E0…PE-E6). Principais mudanças em relação ao PDF: divisor 210 com 42h (não 200);
  DSR do horista proporcional (não "exponencial"); Timefold descartado (repositório arquivado em 06/10/2025, só
  Python ≤ 3.12 + JDK) → OR-Tools CP-SAT em `otimizacao/` com heurística pura de reserva; proposta D (contratar);
  aplicação via Rascunho de Escala e Alteração de Jornada; e a etapa urgente PE-E0: jornada legal com vigência na
  apuração (44h e divisor 220 estão fixos em `defaults_legais`).
- Nada implementado. Aguardando as respostas Q-1 a Q-8.

## PE-E0: jornada legal com vigência e ativação manual (30/10/2026)

- Respostas do RH no PRD (`docs/PRD-planejador-5x2.md`): a troca não está garantida (nada muda sozinho, o RH ativa);
  compensação na CCT preparada e desligada; alunos depois (layout PE-13); 6º turno não existe com 2 folgas; domingos
  como hoje; semana da troca proporcional; planejador só para instrutores de musculação; OR-Tools liberado; **o
  planejador é só simulação** (a aplicação na escala é manual, DP-9/PE-10 reescritos).
- `engine/regime_jornada.py` (puro): regime na data, teto semanal proporcional (44h × 1/7 + 42h × 6/7 ≈ 2537 min),
  divisor, dias de descanso do DSR do horista,
  folgas da semana. 5 testes.
- DocType **Regime de Jornada Legal** (Preparado/Ativo; início previsto; jornada; divisor; folgas; repousos
  remunerados; quem ativou). Patch `regimes_ec141` cria "EC 141/2026 — 42h" (15/12/2026, 210, 2 folgas) e "— 40h"
  (15/12/2027, 200) **Preparados**. `configuracao_ponto/regime_jornada.py`: `ativar` (RH; nunca antes do último
  fechamento; reapura desde a segunda da semana do início), `lembrar_depois`, `lembrar` (job diário: WhatsApp ao RH
  uma vez por semana a partir de 30 dias antes) e o cartão do cockpit com o botão **Ativar regime**.
- A apuração usa o regime da data: HE semanal do horista e do dia neutro (`dsr.py`), dias úteis/descanso do DSR,
  divisor padrão (`dsr.py`, `fechamento.py`), aviso de carga do Perfil de Jornada e da Alteração de Jornada; nova
  inconsistência **folgas_semanais** (semana com menos folgas que o regime). CCT ganhou "permite compensação de
  jornada" e "jornada diária máxima com compensação" (para o planejador).
- Testes: engine 988; Frappe `test_regime_jornada` 4. Com nenhum regime ativo, tudo continua como antes (44h/220).
- Revisão do RH (30/10/2026): os 2 repousos **não têm dia fixo** (qualquer dia, um preferencialmente no domingo; a
  regra de domingos — 1 por mês homem, quinzenal mulher — é a que já está parametrizada): o DSR do horista conta os
  repousos do regime + feriados fora do domingo, sem fixar o sábado. **Divisor:** o do contrato/perfil limitado ao do
  regime (220 → 210; perfis com carga menor ficam como estão; na operação os perfis têm 220, 217, 183, 144…) e, no
  fechamento do mês da troca, **proporcional** aos dias (`divisor_do_periodo`: dezembro 220×14 + 210×17 → 214,5161).
  O cockpit avisa quantos perfis passam do teto do regime preparado (horário a rever no Secullum).

## Planejador de escalas 5x2: PE-E1 a PE-E6 (30/10/2026)

- **Engine puro `engine/planejador/`:** `modelos` (Turno com pausa, Pessoa, Horizonte de semanas, Regras do regime,
  Demanda, Premissas, diária permitida/quem pode ampliar); `turnos` (candidatos de 4h/6h/8h a cada hora das 06h às 23h
  com a pausa legal, mais os de hoje e os Turnos Padrão); `demanda` (presença histórica por faixa de 30 min: mediana =
  mínimo, p75 = ideal, mais os mínimos do gestor); `restricoes` (diária, teto semanal, mínimo semanal, folgas, 7º dia,
  interjornada, indisponibilidade, domingos seguidos, supervisão e cota de estagiário); `custo` (horista com o mínimo
  semanal pago, DSR proporcional e HE; mensalista; bolsa); `indice` (DP-6, pesos à mostra); `avaliacao` (perfis A–E,
  cobertura, mapa de calor, indicadores, mudanças com motivo); `heuristica` (busca local incremental de reserva).
- **`otimizacao/` (OR-Tools CP-SAT 9.15, cp314):** modelo pessoa × dia × turno com as restrições duras e o objetivo
  (déficit, ideal, sobra, custo pago, mudanças, ampliação, vagas, equidade, budget), rodízio por turmas na C,
  contratação na D, travas, parada pelo Redis. `gerar_propostas` confere cada proposta com as restrições do engine.
  Dependência no `pyproject.toml`; teste de isolamento: engine sem `ortools`, `otimizacao` sem `frappe`.
- **Frappe:** DocType **Simulacao de Escala**; `apuracao/planejador.py` (opções, criar/refazer em fila com progresso,
  parar, resultado, escolher, marcar lançado, exportar CSV, consulta para a tela Escalas, acompanhamento planejado ×
  realizado com alertas) e a conferência de cada proposta pelo `escala_validacao` do cockpit (DP-5).
- **Painel:** página **Planejador** (premissas, comparador, grade com travas, mapa de calor animado, o que mudar,
  quebras, acompanhamento), painel de consulta e botão na tela Escalas, item no menu e atalhos no Desk.
- Erros achados e corrigidos: o "parar" é lido pelas threads do CP-SAT (Redis direto, sem `frappe.local`); o budget
  comparava horas trabalhadas com o custo de hoje que já inclui o mínimo de 40h (passou a usar o custo pago); o
  `bench start` de desenvolvimento tinha um worker de 28/10 com o Frappe antigo (reiniciado).
- **Simulação real (ponto.localhost, MATRIZ, 7 instrutores, 4 semanas, regime de 42h, 20 s/proposta, 83 s):** hoje
  cobre o mínimo em 20,9% das faixas; A 91,9% sem ampliar; B 99,2% (5 ampliações); C 93,5%; E 98,3% — todas válidas e
  com o mesmo custo (R$ 27.720/mês), porque os instrutores já recebem o mínimo de 40h semanais.
- Testes: pytest 1200 (97,93%); Frappe `test_planejador` 3 + `test_regime_jornada` 4; e2e `planejador.spec.js` 2 (com
  axe) e `foco.spec.js` com o item novo do menu.

## Instrutores: 40h é teto, não mínimo; "hoje" = o realizado (30/10/2026, revisão do RH)

- O RH esclareceu que as 40h semanais dos instrutores horistas são a **margem da escala** (para nunca chegar à hora
  extra das 44h), **não um mínimo pago**. A leitura de 26/10 tinha cadastrado `minimo_horas = 40` nos 34 instrutores
  (musculação e ginástica), e a apuração calculou 1.626 h de complemento em 70 semanas (07/09 a 26/10). **Nada foi
  pago:** nenhum Additional Salary e o único Fechamento de Ponto (FP-2026-00001) é rascunho e vazio.
  `config_operacao.tirar_minimo_instrutores` (operação, backup antes) zerou o mínimo e recalculou as 70 semanas (0
  complementos restantes). `docs/configuracao_operacao.md` corrigido.
- Planejador: premissa **teto semanal do horista** (padrão 40h) e a **escala de hoje = o realizado** das últimas semanas
  inteiras (`planejador.base_do_realizado`; o resultado mostra o período usado). O otimizador passou ao paralelo comum
  (o determinístico ficava preso em soluções piores).
- Simulação real (MATRIZ, 7 instrutores, 4 semanas, 42h, 20 s/proposta): hoje (realizado 28/09–25/10) cobre o mínimo em
  70,9% das faixas por R$ 12.976,83/mês; A 89,5% (+8,5%); B 99,9% (+18,7%, acima do budget de 15%); C 97,1% (+16,3%);
  E 98,3% (+14,1%). Todas válidas.

## Relatório "Cumprimento da Escala" e o termo do Arthur (30/10/2026)

- Pedido do RH: ver quem não cumpre a escala, do com mais problema ao com menos. `engine/cumprimento_escala.py` compara
  a escala do dia com as batidas: falta, atraso e saída antecipada (acima da tolerância, padrão 10 min), **horário
  diferente** (presente em menos da metade do escalado — não vira "atraso" de horas), minutos não cumpridos, dias fora da
  escala; cumprimento = minutos escalados com a pessoa presente; ranking do menor ao maior. Relatório Desk **Cumprimento
  da Escala** (empresa, cargo, período, tolerância, "comparar com": escala publicada no cockpit ou perfil do cadastro),
  com gráfico; atalho no espaço Ponto.
- Achado: para os horistas, o perfil que vem do Secullum é nominal (ex.: Eidinara cadastrada 07-11 e trabalha 19-23) e a
  Escala Mensal só existe a partir de novembro (gerada a partir dos perfis). Setembro/outubro pela escala publicada ficam
  vazios; pelo perfil, quase todos os dias aparecem como "outro horário". **Decisão do RH:** para horista, a referência é
  o **padrão habitual** (`cumprimento_escala.padrao_habitual`: por dia da semana, a mediana da entrada e da saída nos dias
  em que trabalhou, se trabalhou em ≥ 50% das vezes; o histórico só conta a partir da primeira batida). O relatório tem
  "Comparar com: Automático" (escala publicada no dia; sem ela, o costume do horista ou o perfil dos demais). Real
  (MATRIZ, outubro): Gabrielle 77,1% (10 atrasos, 589 min), Lúcio 80,9% (11 saídas antes), Renata 91,8%, Monalisa 92,6%,
  Leandro 93,3%, Eidinara 93,8%.
- Termo TOP-2026-00001 (Arthur Lyrio Rangel): o texto de mensalista ("atraso descontado", "desconta o dia e o DSR") é
  porque os dois vínculos dele (MATRIZ e VILA VELHA, ambos desligados) estão como **Mensalista** com perfil fixo
  SEC-2-EFM; os 26 instrutores ativos são horistas. **Feito (decisão do RH):** termo cancelado; os dois vínculos passaram
  a Horista com a cópia -H do perfil (SEC-2-EFM-H, SEC-2-EFVV-H); 01 a 09/09 reapurados — os atrasos sumiram, ficaram 2
  faltas (dias escalados sem batida). Backup antes. O termo pode ser emitido de novo pelo cartão.

## Conferência com o Secullum, aviso retroativo e trava do fechamento (30/10/2026, pedido do RH)

- Diagnóstico: a coleta (de hora em hora) relê só os últimos `dias_reprocessamento` (7 na operação); mudanças no
  Secullum em dias mais antigos do período aberto (batida manual, atestado, folga) não chegavam.
- `engine/conferencia_secullum.py` (puro): início da conferência (dia seguinte ao menor fechamento das empresas do
  banco, no máximo 62 dias), periodicidade (a cada N dias, folga de 30 min), mudança retroativa (> 3 dias) e as travas
  do fechamento (conferência há menos de 24h, batidas chegadas depois, divergências sem justificativa).
- `ingestion/retroativas.py` (`Avisos`): a coleta e o cartão anotam o que mudou (batida incluída/alterada/excluída com
  hora e origem; folga/justificativa) e, no fim, uma pendência `alteracao_retroativa_secullum` por dia (Média se o dia
  tem termo aguardando ou correção do programa). Primeira carga de um dia (sem apuração) não é mudança.
- `coletar_batidas(hoje, inicio, bancos, gravar_saude)`; `ingestion/conferencia_secullum.py`:
  `conferir_periodo_aberto` (cron 02:30; roda a cada `conferencia_intervalo_dias`; batidas + cartão + afastamentos;
  WhatsApp/e-mail ao RH com as retroativas), `conferir_agora` (botão na Configuração Secullum),
  `conferir_fechamento`/`executar_conferencia_do_fechamento` (botão no Fechamento: relê o período, processa a fila de
  reapuração, compara os totais e grava situação, resumo e divergências) e `bloqueios_do_fechamento` (no before_submit).
- Configuração Secullum: intervalo (3), máximo de dias (62), aviso retroativo (3), tolerância de totais (5 min),
  validade da conferência (24h) e a saúde da última conferência. Fechamento de Ponto: situação, data, resumo,
  divergências e justificativa.
- Parâmetros vazios ou 0 da Configuração Secullum (campos novos numa configuração já existente) valem o padrão.
  Testes que concluem Fechamento de Ponto neutralizam a trava (`TRAVA_CONFERENCIA`); ela tem teste próprio.
- Testes: conferência 4, coleta 11, cartão 6, fechamento 16, painel/espelho 2, estágio 1 OK; engine 1207 OK (99%);
  `yarn lint`/`yarn build` OK.

## Perfis de acesso (Role Profile) como fixture (30/10/2026)

- `fixtures/role_profile.json`: RH Ponto, RH Saúde, Gestor Ponto, Gestor DP e Colaborador aparecem em "Perfis de
  Função" no Novo Usuário. O gestor também precisa do usuário ligado ao Employee dele (campo "ID do Usuário") e ser o
  "Reporta a" da equipe para ver os colaboradores.

## Gerente da unidade (30/10/2026, pedido do RH)

- O gerente (funcionário ou terceirizado) é ligado à empresa na mesma tabela de quem recebe o termo (Configuração
  Apuração → "Gestores e responsáveis da unidade"), com as marcações novas **Gestor da unidade** (`ve_ponto`) e
  **Avisos do gestor no WhatsApp** (`recebe_avisos`). Decisão do RH: cadastro por unidade (não preencher o Reporta a
  de cada um) e lista única com o termo.
- `configuracao_ponto/gestores.py`: `empresas_do_gestor`, `usuarios_gestores`, `contatos_de_aviso`, `garantir_papel`
  (ao salvar a configuração, quem é gestor ganha o papel Gestor Ponto). Sem ninguém na unidade, vale o Reporta a.
- Usam o gestor da unidade: visibilidade (`permissoes.employees_visiveis`, inclusive usuário sem cadastro de
  funcionário), "Atribuir ao gestor", alertas do banco de horas, regras de WhatsApp e monitoramento de horistas (uma
  mensagem por gestor) e o reenvio do WhatsApp. O termo só vai para as linhas com e-mail/cobrança marcados.
- Testes: `configuracao_ponto/test_gestores.py` (3) e os de termo, regras de WhatsApp, monitoramento, banco de horas e
  painel OK. Operação: backup e migrate em ponto.localhost (a tabela estava vazia; ninguém ganhou acesso sozinho).

## Auditoria de dados, desempenho e cálculo (02/11/2026)

- Relatório em `docs/auditoria-2026-11.md`; script `utils/higienizacao.py` (`diagnosticar`, `corrigir(aplicar=0)`).
- Operação: nenhum dado duplicado; nenhum erro de cálculo. Pendências propostas (não implementadas): índices
  compostos (Raw, Apuracao Diaria, Inconsistencia, Reapuracao Pendente, Tratamento), limpeza diária da fila
  processada, importação do Secullum em fila, `painel.mes` sem consulta por dia, validação de virada do dia em perfil
  que cruza a meia-noite, decisão jurídica sobre prorrogação noturna em jornada iniciada após 22h.

## Correções da auditoria (02/11/2026, "faça tudo")

- Índices compostos (`on_doctype_update`): Apuracao Diaria (employee, data) e (company, data); Inconsistencia de
  Ponto (employee, data, status) e (status, tipo, data); Reapuracao Pendente (status, creation) e (employee, data);
  Tratamento de Ponto (employee, data, docstatus); Secullum Checkin Raw (employee, status, data_hora).
- Job diário `reapuracao.limpar_fila_processada` (só "Processada" com mais de 30 dias; pendente nunca é apagada).
- Importação do Secullum: o botão "Conferir" (simulação) vai para a fila (`executar_conferencia`/`simular_importacao`)
  e a tela recarrega pelo aviso em tempo real `importacao_conferida`. O "Importar" já era em fila.
- `painel.mes`: totais e faixas de HE do mês em 2 consultas (`_totais_do_periodo`, memo do modo lote).
  `fechamento.calcular`: nomes e pendências de ASO/treinamento lidos uma vez; `regras_whatsapp.avisos_do_dia`: os
  cadastros numa consulta.
- Perfil de Jornada: `engine/jornada_prevista.py:erro_virada` / `virada_sugerida` — período fora do dia de trabalho
  que começa na hora de virada é erro (sugere a hora). Os 75 perfis da operação passam.
- Regra Sindical CCT: `prorrogacao_inicio_noturno` (padrão desligado, `defaults_legais.PRORROGACAO_INICIO_NOTURNO`):
  jornada que começa no período noturno e tem metade ou mais nele também prorroga (decisão do RH: opção na CCT).
- Descrição de `Company.holiday_list_ponto` com a ordem real das listas de feriados.
- Orçamento do planejador: continua preferência (decisão do RH, 02/11/2026).
- Índices criados pelo patch `patches/indices_auditoria.py` (o `on_doctype_update` só roda quando o JSON muda);
  operação migrada com backup: buscas por colaborador e dia passam de varredura (4.508/11.164 linhas) a 1-2 linhas;
  painel `mes` 0,18 s → 0,06 s (113 → 56 consultas).
- Suíte Frappe completa: 464 testes, 1 falha que dependia do relógio (`test_cockpit_escala`, datas de novembro dentro
  da antecedência de 48h): o teste fixa "agora" em 20/10/2026 e passa. Engine 1214 OK (99%).

## Dia de fechamento da folha por empresa (02/11/2026, pedido do RH)

- Campo `Company.dia_fechamento_folha` (fixture). Regra pura `engine/competencia.py` (`periodo_da_competencia`,
  `competencia_da_data`; nome = mês em que o período termina; dia maior que o mês = último dia; vazio = mês cheio).
- `apuracao/competencia.py`: `resolver`/`periodo` (empresa, ou a do colaborador; sem empresa, o dia comum das empresas
  visíveis ou mês cheio com `misto`), `periodo_do_painel` (cabeçalho do /ponto mostra as datas e o aviso),
  `periodo_sugerido` (Fechamento de Ponto novo: último período encerrado), `competencia_do_periodo` e
  `validar_empresa` (Company.validate, 1 a 31).
- `painel.periodo_da_competencia(competencia, company, employee)`: resumo, central de inconsistências, aprovações,
  mês do colaborador e cartão ponto (`cartao_ponto.periodo(..., employee)`, `salvar_cartao`). O link "Abrir no
  cartão" do Fechamento usa a competência do fim do período.
- Testes: `apuracao/test_competencia.py` (4), `engine/tests/test_competencia.py` (5); painel, cartão e fechamento OK;
  `yarn lint`/`build` e e2e (67) OK. Operação migrada com backup; o campo está vazio (mês cheio) até o RH preencher.

## Horário fixo no cartão ponto (02/11/2026, pedido do RH)

- O cartão (`cartao_ponto.cartao` → `horario`) traz o perfil vigente, a semana, o histórico de horário e a alteração
  com assinatura em andamento (`jornada_assinatura.horario_do_colaborador`, `semana_do_perfil`).
- "Alterar horário fixo" (`HorarioColaborador.vue`): `perfis_para_troca` e `nova_alteracao` criam a Alteração de
  Jornada em rascunho (data futura) e abrem no Desk; classificação, termo e assinatura seguem o fluxo CE-16. Nada muda
  no ponto antes de assinado.
- Testes: `apuracao/test_horario_cartao.py` (2), cartão e assinatura OK; e2e do cartão 10/10 (com axe no diálogo).

## Recepcionistas: tolerância do intervalo, pendência de atraso e escala real (02/11/2026, pedido do RH)

- Análise (set/out, 15 recepcionistas): intrajornada 159 (118 de 54-59 min), atraso 109 (metade até 10 min), falta 77
  (61 em quinta/sexta: rodízio sábado a quarta lançado como seg-sex com fim de semana neutro), domingos sem folga 11.
- Decisões do RH: CCT `tolerancia_intervalo` (padrão 5; redução ínfima não é supressão — `engine/intervalos.py`) e
  `atraso_minimo_pendencia` (padrão 15; o desconto/débito não muda — `engine/apuracao_dia.py`). Defaults em
  `defaults_legais` (TOLERANCIA_INTERVALO_MIN, ATRASO_MINIMO_PENDENCIA_MIN), testes no engine.
- Operação: backup, migrate (as 12 CCTs ficaram 5/15) e reapuração de 01/09 a 01/11 de todos.
- Escala real de set/out do rodízio (Vaniere, Diego, Caroline, Arthur Muzzi): proposta montada pelas batidas (folga = até
  2 dias sem batida por semana, preferindo os dias habituais de folga; a partir da admissão); aplicação aguardando a
  conferência do RH. Carlos ficou de fora (trabalha seg-sex).

## Escala real aplicada, feriado de Vitória, conferência com o Secullum e PRD do PDF (02/11/2026)

- Escala de set/out do rodízio sábado a quarta gravada pelo cockpit (`gravar`, com justificativa; repouso = domingo
  se folga, senão a 1ª folga; a 2ª folga como "Folga compensada"): faltas dos quatro de 48 para 3.
- Feriado Regional "Aniversário de Vitória" (ES/Vitória, 08/09) e listas 2026/2027 das empresas de Vitória; 08/09
  reapurado (faltas zeradas). Não há outros feriados estaduais/municipais cadastrados (a confirmar com o RH).
- Conferência das folhas do Secullum (26/09-25/10, instrutores VV e ASG Praia): relatório com dados reais em
  `privado/` (fora do git, novo no `.gitignore`). Pendências de decisão: banco de horas desde 01/11 × Secullum já em
  outubro; tolerância quando o intervalo é feito em outro horário (provável ajuste no `engine/tolerancia.py`);
  tolerância também para horista (Art. 58); horário de sábado de uma ASG desatualizado no Secullum.
- `docs/PRD-relatorios-pdf.md`: Cartão Ponto e Extrato do Período com o layout do Secullum (sem a marca do Secullum —
  RP-D5), modelos de colunas, três pontos de geração, etapas RP-1 a RP-6.

## Decisões da conferência com o Secullum aplicadas (02/11/2026)

- P1: banco de horas dos 13 Auxiliares de Serviços Gerais vale desde 26/09/2026 (igual ao Secullum); recepcionistas
  continuam desde 01/11 (a confirmar).
- P2 (`engine/tolerancia.py`): com compensação (intervalo flexível), a tolerância compara só a entrada e a saída da
  jornada e o saldo do dia — o horário do intervalo não tira a tolerância.
- P3 (`engine/apuracao_dia.py`, AJ-14): horista com jornada prevista — até `tolerancia_diaria` a menos que a carga
  vale a carga (sem desconto); a mais, paga o real (horas normais). Pelo total do dia (perfil Horista = carga).
- Operação reapurada (01/09 a 01/11) e bench reiniciado. Conferência 26/09-25/10: Alvaro e Pablo idênticos ao
  Secullum; Heytor −8 e Nathalia −5 (sábado/domingo neutros no perfil); Flavio +1:33 (o Secullum descarta o tempo
  antes das 19:00). Isaias: banco −2:15 (Secullum −2:21); Maria de Lourdes +3:52 (Secullum +3:06; sábado — P4).
- PRD do PDF v2: idêntico às referências, identidade (logo, linha de emissão, rodapé) editável pelo RH (RP-D6),
  Nº FOLHA = matrícula do Secullum, colaborador não emite.

## Parecer de conformidade trabalhista (02/11/2026)

- `docs/parecer-trabalhista-2026-11.md`: alto risco — A1 três perfis de 45h/semana sem HE (CF art. 7º, XIII; o
  programa não calcula HE semanal do mensalista), A2 instrutores horistas sem jornada contratual (jornada móvel e
  variável; tempo parcial × intermitente), A3 Escola Canadense sem a CCT dos professores, A4 obrigações do programa de
  tratamento (AEJ, INPI — Portaria 671), A5 feriados municipais/estaduais faltando; médio — M1 INTER sem encargos,
  M2 licenças do art. 473/maternidade/paternidade/amamentação, M3 prêmio × atestado, M4 domingos em serviços,
  M5 saldo do banco a 50% na rescisão, M6 valores "Exemplo" na CCT, M7 reflexo do DSR majorado (OJ 394).
- `docs/plano-conformidade-2026-11.md`: problemas × soluções; arquitetura recomendada = Secullum como sistema oficial
  (registro, tratamento, espelho, AEJ) alimentado pelo programa (envio de correções já existe, trava desligada) e
  o programa como gestão/pré-folha; ajustes de regra no Secullum e no programa; decisões pendentes.
- Suíte Frappe completa depois das mudanças do motor (tolerância do intervalo, atraso, horista, intervalo flexível, virada, prorrogação, competência, horário no cartão): 470 testes OK (1 pulado).

## Envio de tudo ao Secullum — análise da API (02/11/2026)

- Swagger público lido (rotas completas em `docs/secullum_api.md`). Dá para enviar: funcionário e horário vigente,
  correções do cartão, justificativas (inclusive **criar** justificativas, com `calcularComoFolga`), afastamentos,
  estruturas, documentos para assinatura. **Não dá:** criar/alterar horários (onde ficam tolerância, carga, faixas de
  extra, noturno, DSR e banco), feriados, escalas.
- `docs/integracao-secullum-envio.md`: escala → horário de carga no Secullum + folgas por justificativa "FOLGA" dia a
  dia; ginástica → um horário por padrão semanal (ficha para o RH criar uma vez) ou o horário "HORISTA GINASTICA";
  auditoria noturna da configuração dos horários (GET) contra a CCT; testes necessários no banco real.
- `docs/PRD-sincronizacao-secullum.md`: fila única de envio ao Secullum com travas por tipo (Bloqueado → Teste →
  Ligado), Tarefa Secullum (passo a passo que bloqueia até o RH confirmar e o programa verificar pelo GET), Caso de
  Teste Secullum (teste caso a caso com funcionário real, sem banco de homologação), folgas da escala por
  justificativa "FOLGA", licenças legais, afastamentos, horários de carga (ginástica 3h/2h: falta e atestado pela
  carga do dia — SS-D4), auditoria noturna dos horários; etapas SS-0 a SS-9.
- PRD de sincronização v2: ginástica (e musculação) por **justificativas por quantidade** (AT/FT com `valorDia`, passos de 30 min) em vez de um horário por padrão; fim de semana pela escala; teste com qualquer funcionário (caso aberto) + matriz de cobertura; banco do Secullum: se ligado, continua.
- PRD de sincronização: SS-D8 (passos de 30 min; fora do passo, atestado para cima e falta para baixo) — sem perguntas em aberto; pronto para a etapa SS-0.
- SS-0 (02/11/2026): leitura somente leitura dos 64 horários do banco 73365 (`GET Horarios`); 40 em uso (90
  colaboradores com número de horário). Relatório em `privado/horarios_secullum_2026-11-02.md` (fora do git):
  art. 58 desligado e tolerância 0/0 com limite de 10 min/dia na maioria (extras de 6–10 min não pagas), horistas
  sem 2ª faixa acima de 8h, escola com folga trabalhada a 0%, horário 63 com 45h, interjornada desligada no 11.
  Grupos de faixas do Secullum: 0 Úteis, 1 Sábado, 2 Domingo, 3 Feriado, 4 Folga. Banco não fica no horário.
- Prints da tela do Secullum (menu, horários, justificativas, motivos) recebidos. Justificativas lidas pela API: 23, todas sem opções (ATESTAD sem Ajuste: atestado sem horas em coluna); TREINAM com valorDia 02:00 (confirma o campo). PRD: reutilizar as existentes (L-GALA, FALECIM, L-MATER, L-PATER…), caso T-J3 (atualizar opções pelo POST). Telas Escalas Mensais e Importação de Dados a investigar.

## Sincronização programa → Secullum — implementação (02/11/2026, PRD-sincronizacao-secullum)

- **SS-1 Base:** DocTypes `Envio Secullum` (fila única), `Tarefa Secullum`, `Caso de Teste Secullum`, `Empresa
  Liberada Secullum`; travas por tipo na Configuração Secullum (Bloqueado/Teste/Ligado; cartão e horários ganharam
  "Teste"); "Suspender todos os envios"; Ligado só com os casos obrigatórios aprovados; matriz de testes. Puro:
  `integrations/secullum/sincronizacao.py` (catálogo de 23 casos, AT/FT com arredondamento SS-D8, operações, conferência).
- **SS-2 Auditoria:** `integrations/secullum/auditoria_horarios.py` (achados com passo a passo e campos para conferir:
  art. 58, tolerância do dia, limites, "qualquer minuto", interjornada, faixas, 8h do horista, noturno, DSR, 44h);
  `ingestion/auditoria_secullum.py` (job 03:00, "Auditar agora", "Marquei como feita" relê e confirma, "Dispensar").
- **SS-3 Justificativas e licenças:** 11 Leave Types legais (fixture, com limite de dias); justificativas da regra e
  AT/FT (32) pelo `POST Justificativas`, reaproveitando as existentes (L-GALA, FALECIM, L-PATER, ATESTAD, FOLGA…).
- **SS-4 Horista:** job 06:20 (ontem e anteontem): falta → FT<carga>, atestado → AT<carga>; retira a FT se a batida
  chegar. A carga vem da apuração (escala/perfil).
- **SS-5 Folgas:** Escala Mensal on_update → FOLGA nos dias futuros de repouso/folga compensada; desfaz quando vira
  trabalho; dia com batida cancela. Opção "FOLGA em todos os períodos do dia" (decidida pelo caso T-F2).
- **SS-6 Afastamentos:** Leave Application aprovada → dia a dia (até 3 dias) ou afastamento (mais longa, férias,
  maternidade); cancelada → desfaz.
- **SS-7 Cartão/horários:** modo Teste nas travas existentes (`envio_cartao`, `jornada_assinatura.envio_liberado`).
- **SS-8 Estrutura:** `POST Estruturas` com gestores (funcionários) e ativos da empresa. **Documentos para assinatura
  no app do Secullum: não implementado** (opcional; depende do tipo de arquivo e do fluxo de assinatura no Secullum).
- **SS-9:** "Empresas liberadas" para ligar uma empresa por vez.
- Fechamento de Ponto bloqueia com envio Erro/Divergente no período ou Tarefa Secullum pendente que muda valor.
- Testes: `ingestion/test_sincronizacao_secullum.py` (13), `integrations/secullum/tests/test_sincronizacao.py` (24);
  envio do cartão, assinatura, fechamento, conferência, coleta, cartão, cockpit, escala e recesso OK; pytest 1263
  (engine+integrações 97%).

## Dia de fechamento mais fácil de achar (03/11/2026)

- Empresa: campos do ponto agrupados na seção "Ponto e folha (programa)", com o dia de fechamento em primeiro.
- Painel: com a empresa escolhida, o RH define/altera o dia ao lado do período (`competencia.definir_dia_fechamento`,
  só RH; a tela recarrega no período novo). Teste em `apuracao/test_competencia.py`; lint, build e e2e OK.

## "Manter: será tratada no Secullum" em toda inconsistência (03/11/2026, pedido do RH)

- `engine/sugestoes.py`: `MANTER_SECULLUM` (ação `manter`, referência `secullum`) sempre como última sugestão de
  todo tipo; o termo de ocorrências ignora essa opção no texto de ciência.
- Cartão ponto: a opção mantém direto com o motivo "Será tratada no Secullum" (sem pedir texto). Central: botão
  "Manter (tratar no Secullum)" na inconsistência e em lote.
- Testes: engine 1044 (98%), cartão/painel/termo OK, e2e da central 7/7 (novo caso) e do cartão OK.

## Enviar ao Secullum correções já salvas (03/11/2026)

- `cartao_ponto.enviar_correcoes` / `acoes.enviar_cartao_secullum` (RH): correções aprovadas do período (ou dos dias)
  que ainda não foram ao Secullum entram na fila do cartão (com a justificativa do abono); respeita a trava (Bloqueado
  explica o que fazer; Teste só com caso aberto), pula o já enviado e o período fechado, avisa abono sem justificativa.
- Cartão: botões "Enviar ao Secullum o que ainda não foi" (Alterações do período) e "Enviar este dia ao Secullum"
  (balão). Teste novo em `ingestion/test_envio_cartao.py`; lint, build e e2e do cartão OK.

## Intervalo no começo ou no fim do expediente (03/11/2026, pedido do RH)

- `engine/intervalos.py:posicao_do_intervalo`: com intervalo exigido no dia, o maior intervalo (até o máximo; dois
  turnos ficam de fora) precisa de `trabalho_minimo_apos_intervalo` (CCT, padrão 60 — "1 ou 2 horas" do RH) de
  trabalho depois da volta e antes da saída. Tipo novo `intervalo_fora_de_hora` (Média): Select, sugestões (explica o
  termo escrito de alteração do intervalo), central, termo de ocorrências, WhatsApp de cobrança.
- Testes: engine 1050 (98%).
- Operação (03/11): reapurado 01/09–02/11 (5.670 dias em 43 s): 35 pendências `intervalo_fora_de_hora`.

## Escalas: feriado em aberto, convite por dia e turnos por tipo de dia (03/11/2026, pedido do RH)

- **Feriado é dia de escala:** `cockpit_escala.dias_do_colaborador` e `escala.linhas_do_perfil` deixam o feriado neutro
  (em aberto) até alguém ser escalado; o perfil não vale no feriado. Apuração sem mudança (feriado já tem previsto 0;
  trabalhado = feriado trabalhado). Operação: 27 linhas de 20/11 copiadas do perfil (sem turno nem justificativa)
  voltaram para Neutro.
- **Convite para turno:** a lista de quem recebe não carregava ao abrir (o `watch` não era imediato) — corrigido;
  turnos filtrados pelo tipo do dia; "Outro horário" com pausa; marcar todos / só sem quebra / desmarcar. O botão
  "Pedir disponibilidade do mês" saiu da tela (backend mantido).
- **Turnos por tipo de dia:** `Turno Padrao.tipo_dia` (Dia útil, Sábado, Domingo, Feriado; vazio = todos) e
  `dias_semana`. Regra pura `engine/turno_padrao.py` (`tipo_do_dia`, `turno_do_dia`, `sugerir_turnos`,
  `periodos_das_marcacoes`); Frappe `configuracao_ponto/turnos.py` (`sugeridos`, `criar_sugeridos`), tela
  "Turnos pelo histórico" (`DialogoTurnosSugeridos.vue`). Operação: 145 turnos criados por empresa × cargo × tipo de
  dia (90 dias de batidas); os 12 genéricos T1/T2 sem cargo foram desativados (`ativo` = 0, reversível).
- Testes: engine 1282 (98%); `apuracao/test_feriado_escala.py` (2), turnos, escala, dia neutro, cockpit, convite e
  planejador OK; `test_convite_turno` deixou de depender da data de hoje; lint, build e e2e 71/71 (foco ajustado ao
  atalho do dia de fechamento).

## Horista: intervalos do termo no cartão, alerta e termo com 4h15+ (03/11/2026, pedido do RH)

- O botão "Incluir os intervalos no cartão" do alerta do horista era só "editar" (punha o foco na batida). Agora é a
  ação `incluir_intervalos`: `monitoramento_horistas.intervalos_do_alerta` devolve o intervalo de cada dia (meio do
  expediente, `sugestoes.intervalo_do_termo`, só dia sem pausa) e o cartão põe nas células (a saída original vai para
  a Saída 2). Salvo com o motivo do termo, a pausa é paga (`adaptador.pausas_do_termo`): as horas do dia não mudam
  (ex.: 12:08-17:00 = 4:52 → 12:08, 14:34, 14:49, 17:00 = 4:52). Texto da tela corrigido (não vai mais ao banco).
- Alerta do horista (DH-1): todo dia acima de 4h com intervalo suprimido conta, inclusive 4h15 ou mais seguidas (antes
  só até a tolerância). A tolerância continua só tirando a pendência do dia na apuração. `Alerta Horista Dia` ganhou
  batidas e o intervalo proposto; o Termo de Ajuste de Intervalo sai com os horários preenchidos e a cláusula da
  pausa paga (decisão de 28/10) no lugar de "não é remunerado".
- Termo de ocorrências: os dias do alerta no período entram com "Incluir o intervalo X às Y" mesmo sem pendência
  própria no dia (`termo_ocorrencias._dias_do_alerta`).
- Operação: alerta de out/2026 da EIDINARA recalculado (12 dias, com 31/10) e termo TOP-2026-00005 emitido (12 dias,
  prazo 06/11). WhatsApp não saiu: trava geral `whatsapp_envio` Desligado e o link usa ponto.localhost (sem endereço
  público).
- Testes: engine 1283 (98%); monitoramento (15), termo (13), cartão, painel OK; lint, build, e2e cartão/central 17/17.

## Escalas mais enxuta e pendência do horista no dia certo (03/11/2026, pedido do RH)

- Tela Escalas: sem o botão "Planejador 5x2" (o planejador continua no menu). Ferramentas num menu recolhível
  ("Ferramentas ▾": Copiar, Modelos, Sugestões); à vista só "Convidar para um turno". Paleta de turnos recolhível
  (lembrada no navegador), com abas por tipo de dia e chips compactos (só o horário; o nome no rótulo acessível).
  Corrigido: a paleta mostrava os turnos de todos os cargos (o filtro do cargo não era usado no template).
- "Horista além de 4 h sem intervalo": a pendência do mês ficava no último dia do mês (31/10, às vezes um dia neutro
  sem trabalho); agora fica no último dia em que aconteceu (a que está no termo ou mantida não muda de dia).
  Operação: 23 pendências de out/2026 recalculadas sem WhatsApp (a de EIDINARA, no termo, ficou em 31/10).
- Testes: engine 1283; monitoramento 15 OK; lint, build e e2e 70/70.

## Páginas sem login recusavam a resposta em navegador logado (03/11/2026)

- Convite de turno: "Não foi possível responder" ao abrir o link num navegador com sessão do Frappe (o RH testando):
  o POST ia sem `X-Frappe-CSRF-Token` e o Frappe recusava (CSRFTokenError). No celular do colaborador (visitante)
  funcionava. `utils/sem_login.preparar` põe o token da sessão no contexto de www/convite, assinar, disponibilidade e
  termo, e as páginas mandam o cabeçalho. Conferido com sessão logada e como visitante; e2e 70/70.

## Convite aprovado não chegava ao cartão (03/11/2026)

- Escalar quem respondeu "Posso" grava **rascunho** (o cartão e a apuração só leem a escala publicada). Pelo
  assistente de quebras (turno no lugar do fixo, com justificativa) o convite ainda ficava aberto.
- `convite_turno.marcar_escalado` (chamado em `cockpit_escala.salvar_rascunho`): o convite aberto do dia fica
  Preenchido quando quem disse "Posso" é escalado, por qualquer caminho. Tela: depois de escalar, pergunta se publica já
  só a escala daquela pessoa.
- Operação: CONV-00002 preenchido e a escala do Alvaro publicada (PUB-ESC-00001): 11/11 = 05:00-09:00. Rascunhos de
  outras pessoas seguem aguardando publicação.
- Testes: convite 4 (novo caso), cockpit 16 (duas rodadas seguidas, sem sobra no banco); lint, build, e2e escalas 8/8.

## Manual de teste do envio ao Secullum (03/11/2026)

- `docs/manual-teste-envio-secullum.md`: passo a passo para o RH (receita de todo caso, os 23 casos em ordem com o
  que conferir no Secullum, o passo obrigatório "Preparar justificativas" com um caso de justificativa aberto, como
  ligar por empresa, links e problemas comuns). Estado da operação: integração ativa, travas em Teste, nenhum caso.

## Tolerância de 10 min para exigir o intervalo (04/11/2026, decisão do RH)

- Pergunta do RH: 5 a 10 min a mais no dia não deveriam ser inconsistência. Atraso e HE já tinham a tolerância do art.
  58, § 1º; o que acusava era o intervalo (4h06 sem pausa = 15 min suprimidos + alerta do horista). Decisão: aplicar
  a tolerância do art. 58 também à exigência do intervalo (Súmula 437, IV: "habitualmente"); risco registrado: parte
  dos tribunais trata o intervalo como norma de saúde, sem tolerância.
- `defaults_legais.TOLERANCIA_JORNADA_INTERVALO_MIN = 10`; CCT `tolerancia_jornada_intervalo` (padrão 10, 0 = sem);
  `engine/intervalos.intervalo_exigido` e `sugestoes.intervalo_exigido` somam a tolerância aos limites de 4h e 6h.
- Operação (backup 20261104_062314): reapurado 01/09–03/11 (2 min): dias com supressão no período aberto 356 → 60;
  alertas de horista no limite 23 → 1. Termo TOP-2026-00005 (EIDINARA) cancelado com motivo e reemitido como
  TOP-2026-00006 (só 31/10, 4h52; WhatsApp aguardando envio manual, trava geral desligada).
- Testes: engine 1288 (novos casos 4h10/4h11, CCT 0); monitoramento 16 (novo: até 4h10 não conta), termo, cartão,
  apuração, CCT, painel e dia neutro OK.

## Batida incluída sempre na ordem do dia (04/11/2026, pedido do RH)

- "Inserir a batida prevista 05:00" punha a hora na primeira coluna vazia (Saída 2); e a inclusão ordenada tratava
  horário antes da primeira batida como do dia seguinte. Agora `utils/cartao.js` (`ordenarCelulas`,
  `inserirEmOrdem`) mantém as batidas em ordem crescente: só passa para o dia seguinte o horário antes da hora de
  virada do perfil (`hora_virada`). Vale para inserir batida, jornada prevista, intervalo do termo (um dia e todos os
  dias do alerta) e para o horário digitado à mão (as outras batidas se movem).
- Testes: função (Node, 6 casos: 05:00 antes de 11:00, intervalo no meio, virada às 12h, digitação fora do lugar,
  texto inválido, sem espaço) e e2e novo do cartão; lint e build OK.

## Prévia dos totais no cartão e feriado na coluna Previsto (04/11/2026, pedido do RH)

- Prévia: dia alterado e não salvo mostra normais/extra/falta/atraso em itálico e "prévia · N pendência(s)".
  `painel.previa_do_dia` → `cartao_ponto.previa`: a entrada do dia (`montar_entrada`) com as batidas da grade (e o
  abono marcado) passa por `engine.apuracao_dia.apurar_dia`; nada é gravado; respeita a equipe (employees_visiveis).
  O oficial continua sendo a reapuração do Salvar (DSR e banco da semana ficam fora da prévia).
- Feriado: a coluna Previsto mostra "Feriado" (o dia não tem jornada prevista; o trabalhado é HE de feriado). Dúvida
  do RH: 02/11 (Finados) do Artur, 8h14 trabalhadas = 8h14 de extra, normais 0 — correto.
- Testes: cartão 13 (3 novos: prévia sem gravar, extra/abono, equipe e horário inválido); e2e do cartão com a prévia;
  acessibilidade OK; lint e build OK.

## "Abrir no cartão ponto" na competência da folha (04/11/2026)

- A central abria o cartão no mês da data (30/10 → outubro). Agora `painel.inconsistencias` manda a `competencia` de
  cada item (`competencia.competencia_do_periodo`, pelo dia de fechamento da empresa: 30/10 com fechamento no dia 25 =
  2026-11) e o link usa esse valor. Teste em `apuracao/test_competencia.py`; painel 18, e2e central/cartão/teclado 22.

## Página do termo mais simples: incluir horário com ordem e prévia (04/11/2026, pedido do RH)

- `www/termo.html`: no lugar da caixa "Horários certos do dia", cada dia mostra as batidas em ordem com o rótulo
  (Entrada 1, Saída 1...), "Incluir um horário" (campo de hora + Incluir), × para tirar, "Desfazer as mudanças deste
  dia" e um quadro com as horas normais e as pendências que sobram. Editar muda a resposta para "Corrigir horário";
  voltar ao original, "De acordo". Corrigido: o campo de texto aparecia com "De acordo" (`label {display:block}`
  anulava o `hidden`; agora `[hidden] {display:none !important}`).
- Servidor: `termo_ocorrencias.previa` (público, POST, link assinado, só termo aberto e item do próprio termo) →
  `cartao_ponto.previa_sem_checar` (o mesmo cálculo da prévia do cartão; devolve as batidas ordenadas e rotuladas).
- Testes: termo 14 (novo: ordem, rótulos, pendência que sobra, horário inválido, item de outro termo, termo
  cancelado), cartão 13; e2e da página com o servidor simulado (incluir, ordem, prévia, resposta, axe) — termo 5/5.
- Depois (mesmo dia): sem a lista "De acordo / Corrigir horário / Não reconheço" (redundante, pedido do RH). A
  resposta sai do que a pessoa fez (mexeu = Alterado; não mexeu = De acordo); "Não reconheço este dia" é uma caixa à
  parte que esconde a correção. Texto do "Assinado com alteração" do gestor ajustado. e2e do termo 6/6 (novo: o que
  vai na assinatura e o "Não reconheço").

## WhatsApp do dia seguinte — W-1 a W-7 (04/11/2026, docs/PRD-whatsapp-dia-seguinte.md)

- **W-1** Evento "Ponto do dia (D+1)" com `tipo_inconsistencia` na Regra Envio WhatsApp (uma regra por tipo; os
  tipos são os do "Cobrar", `sugestoes.COBRAVEIS`); textos padrão por tipo em `engine/dia_seguinte.py`; o link de
  resposta entra sozinho no texto que não tem {link}. Patch `regras_dia_seguinte`: as 2 regras antigas viraram D+1
  com o tipo fixo (situação, texto e filtros mantidos) e os padrões da Configuração Apuração ficam gravados.
- **W-2** Filtros de segurança puros (`engine/dia_seguinte.bloqueio`): tipo fora, desligado, período fechado, dia em
  termo, já respondido, já cobrado, ausência justificada (abono/licença), falta/atraso sem jornada (neutro, feriado,
  folga), falta de perfil de escala (Escala, Horista, Intermitente, Fragmentada) sem Escala do Mês publicada,
  pendência aberta há menos de N horas. Barrada = Notificacao "Barrada" com o motivo. Uma mensagem por pessoa e dia.
- **W-3** Fila "WhatsApp do dia seguinte" (aba da central; `dia_seguinte.fila/enviar/enviar_todas/descartar`):
  editar e enviar, descartar com motivo (erro de escala, erro de batida, outro), barradas e respostas.
- **W-4** Liberação gradual: produção só com `d1_minimo_conferidas` (20) envios conferidos; em produção, 3 descartes
  por erro em 7 dias devolvem a regra a teste (`voltou_para_teste_em`, comentário na regra).
- **W-5** Página `/ponto/resposta` (link HMAC, vale 7 dias, um uso): editor de horários compartilhado com o termo
  (`public/js/editor_horarios.js`), explicação, "não reconheço" e confirmação por CPF + código de 6 dígitos (a
  assinatura do colaborador). Comprovante PDF anexado à `Resposta WhatsApp Ponto` (IP, aparelho, hora, o que
  confirmou).
- **W-6** Horários mudados → `cartao_ponto.solicitar`: tratamentos AGUARDANDO aprovação (motivo "Informado pelo
  colaborador no WhatsApp em ..." e o comprovante); `aprovar_resposta` (gestor da equipe ou RH) aprova (submit +
  reapuração) ou recusa (com motivo). Aviso ao gestor pela regra "Resposta do colaborador (D+1) — gestor".
- **W-7** `escalonar` (07:30): sem resposta em 2 dias úteis marca a notificação; o termo diz "(avisado pelo
  WhatsApp em dd/mm, sem resposta)". No cartão, dia em termo aberto troca "Cobrar" por "Reenviar o link do termo"
  (`termo_ocorrencias.reenviar_link`).
- Operação (backup 20261104_095532): migrado; as 2 regras seguem Em teste (falta desligada); envio geral de
  WhatsApp Desligado. Simulação de 03/11 (sem gravar): 3 pessoas iriam para a fila; 1 falta barrada (perfil de
  escala sem escala publicada).
- Testes: engine 1315 (99%; `test_dia_seguinte` 24); Frappe `apuracao/test_dia_seguinte.py` 11 (fila, várias
  pendências, filtros, recente, liberação e volta, descarte, resposta com CPF+código→solicitação→aprovação, não
  reconhece/recusa, link adulterado, escalonamento, reenviar o termo), regras de WhatsApp 5, termo 14, cartão 13,
  monitoramento 16, WhatsApp da escala 6; e2e 26 (2 novos: fila e página de resposta; termo com o editor
  compartilhado); lint e build OK.

## Página do termo mobile-first (04/11/2026, pedido do RH)

- `www/termo.html` refeita para o celular: coluna única (16–18px nas bordas), toque mínimo de 48px (botões, ×,
  caixa "Não reconheço" 24px numa linha de 48px), inputs de 16px (sem zoom no iOS), card de resumo (termo, nome,
  empresa, período, dias para conferir, prazo), termo integral num bloco recolhível com rolagem interna, cada dia com
  a situação (De acordo / Corrigido / Não reconheço) e "Corrigir este dia" (o editor só abre quando precisa), CPF com
  máscara e conferência dos dígitos em tempo real, código de 6 caixas com foco automático, colar e preenchimento
  automático do celular, reenvio com contador de 60 s, ação principal fixa no rodapé (Receber o código → Assinar o
  termo) que trava com indicador durante o envio, e tela de sucesso (ou "Recusa registrada").
- Não há assinatura desenhada: a assinatura continua sendo CPF + código (Portaria 671 aceita; não exige desenho).
  "Horas totais/saldo" não entram no resumo: o termo não traz esse número (seriam inventados).
- `termo_ocorrencias.CLAUSULAS`: as cláusulas do termo numa lista só — o PDF e a página leem a mesma (`dados`
  devolve `clausulas`).
- Testes: termo 14 (Frappe); e2e do termo, D+1 e acessibilidade 16/16 (novo: resumo, termo integral, corrigir o dia,
  CPF inválido/válido com máscara, código preenchido de uma vez, botão travado no envio, sucesso). Achado no teste:
  `maxlength=1` cortava o código preenchido pelo celular — removido.

## Central e cartão acompanham o WhatsApp do dia seguinte (04/11/2026, pedido do RH)

- Central: as caixas do lote ficam escondidas atrás de "Tratar várias de uma vez" (casos coletivos; o atalho X liga
  sozinho). Cada linha mostra o selo do aviso (`engine/dia_seguinte.selo_whatsapp`: "WhatsApp 04/11 · lido ·
  aguardando resposta até 06/11", "Respondeu — aprovar", "barrado: motivo", "sem resposta (vai para o termo)").
  O que foi avisado e está no prazo sem resposta sai da lista ("Com o colaborador (N)", filtro `com_colaborador`;
  `dia_seguinte.com_o_colaborador`); volta sozinho quando o prazo vence ou ele responde; aprovado, some (reapurado).
- Cartão: cada dia corrigido mostra a origem e a aprovação ("Corrigido pelo colaborador (WhatsApp) · aprovado por X
  em 05/11", "aguardando aprovação", "Correção recusada: motivo") e o envio ao Secullum (`cartao_ponto.
  correcao_do_dia`); no topo, o resumo do período (`resumo_das_correcoes`: corrigidos por origem, aguardando,
  recusados, erro no Secullum).
- Testes: engine (selos, com o colaborador, origem e resumo); Frappe D+1 12 (novo: central separa, volta ao
  responder, some ao aprovar; cartão com a correção e o resumo), painel 18, cartão 13; e2e 76 (novo: lote escondido
  e filtro); lint e build OK.

## Balão do cartão: cobrar = WhatsApp do dia seguinte; edição só do RH (04/11/2026, pedido do RH)

- "Cobrar pelo WhatsApp" virou "Enviar o WhatsApp do dia seguinte (conferir o texto)": a mesma mensagem do D+1 (todas
  as pendências do dia numa só, com o link de resposta) aparece para conferir e editar antes de enviar
  (`dia_seguinte.previa_cobranca` / `cobrar`; respeita o envio geral de WhatsApp). Só libera se o dia não foi avisado,
  ou foi e ficou sem resposta além do prazo (`engine/dia_seguinte.pode_cobrar`); senão a ação fica travada com o
  motivo visível ("enviado em 04/11: aguardando resposta até 06/11", "na fila de conferência", "já respondeu").
- No balão, inserir/incluir/desconsiderar batida, intervalo, jornada prevista, abonar, abono parcial e atestado
  aparecem só para o RH e o Administrador; o gestor fica com termo, manter, folga e o WhatsApp.
- Testes: engine (pode_cobrar); Frappe D+1 13 (novo: prévia com {link}, envio com o link, trava no prazo, libera depois
  do prazo, sugestão travada no cartão), cartão 13, WhatsApp da escala 6; e2e cartão/central 20 (novo: gestor não vê
  as ações de edição); lint e build OK.

## Escala conjunta de empresas no mesmo endereço (04/11/2026, pedido do RH)

- Empresa ganhou o campo "Grupo de escala (escala junto com)" (`Company.grupo_escala`, fixture). Empresas com o mesmo
  grupo são montadas juntas só na tela Escalas: `cockpit_escala.empresas_da_escala` alimenta a grade
  (`_colaboradores`), a paleta (`_turnos_da_escala`: turnos das duas, cada um cadastrado e editado na sua empresa;
  horário igual aparece uma vez), a publicação, copiar/modelo/distribuição, substitutos, convites (`abertos`,
  `candidatos`; a mensagem leva a empresa de cada pessoa) e as indisponibilidades. A grade mostra a empresa de cada
  pessoa e o aviso "Escala conjunta". Apuração, folha, CCT, perfis e turnos continuam por empresa.
- Operação (backup 20261104_120743): FUNCIONAL DA PRAIA FITNESS LTDA e PRAIA FITNESS LTDA no grupo "Praia":
  INSTRUTOR mostra 3 + 4 instrutores e 14 turnos padrão das duas.
- Testes: cockpit 17 (novo: grupo junta as duas, empresa de cada pessoa, rascunho da outra entra na publicação, sem
  grupo fica sozinha), convite 4; e2e escalas e planejador 10; lint e build OK.
- Correção (mesmo dia): com a escala conjunta a grade sumia — o aviso entrou entre o `v-if` "escolha a empresa" e o
  `v-else` da grade. O aviso virou uma etiqueta pequena ao lado do título ("+ PRAIA FITNESS LTDA", com as empresas no
  title). e2e novo: escala conjunta mostra a grade e a etiqueta (escalas 9/9).

## Atalhos para o cadastro dos turnos padrão (04/11/2026)

- Na paleta da tela Escalas: "+ Novo turno" (Desk, com empresa e cargo) e "Editar ou apagar turnos" (lista do Desk
  filtrada pela empresa — as duas na escala conjunta — e pelo cargo); clique duplo num turno abre o cadastro dele. Só
  aparece para quem pode criar Turno Padrão (`mes.pode_cadastrar_turnos`). O cadastro continua no Desk (regra do
  painel). e2e escalas 10/10, cockpit 17.

## Pausa paga do instrutor e horas além da jornada sem autorização (04/11/2026, decisões do RH)

- **Decisões do RH:** o instrutor tem uma pausa de **15 min por liberalidade**. A pausa **não é trabalho** e é paga à
  parte, só **quando foi feita** (batida ou incluída no cartão). Mais de 25 min além da jornada sem a pausa viram uma
  **mensagem oficial na fila**, que nunca sai sozinha.
- **Parâmetro do cargo** `pausa_paga_min`: Designation e linha do cargo na CCT (`cargo.pausa_paga`, propagado por
  `cargo_padrao`). Com a pausa do cargo, o adaptador não soma a pausa do termo às horas.
- **Engine:**
  - `ResultadoDia.pausa_paga` = a maior pausa do dia, até o limite;
  - `excesso_nao_autorizado` abre `excesso_jornada_nao_autorizada` (Média) quando trabalhado − jornada − (pausa não
    feita) passa da tolerância do dia;
  - feriado e neutro ficam de fora.
  - **Revisão do RH (04/11/2026):** só a pausa **incluída pelo sistema** (WhatsApp, termo, RH) é paga; a batida no
    relógio é só trabalho (`EntradaDia.marcacoes_incluidas`, de `adaptador.horarios_incluidos`). Com uma pausa feita
    (batida ou incluída), o excesso conta sobre o trabalhado (jornada + 10 min). Pelo WhatsApp, o cargo com pausa paga
    inclui uma pausa por dia (`d1.pausas_incluidas`, trava em `dia_seguinte.responder`). Na operação, os 113 dias
    com pausa batida deixaram de ter pausa paga; seguem 9 pendências de excesso.
  - Exemplos de 4h sem pausa:

    | Dia | Resultado |
    |---|---|
    | até 4h25 | nada |
    | 4h52 | a pendência |
    | com a pausa | só o que passar de 4h + 10 min |
- **Folha:** a rubrica **PAUSA_PAGA** ("Pausa Paga por Liberalidade") é paga a hora normal (`valoracao`) e somada no
  `fechamento`. Fica em `Apuracao Diaria.pausa_paga`. Incide INSS e FGTS (confirmado pelo RH).
- **WhatsApp:** `dia_seguinte.SEMPRE_CONFERIR` manda a mensagem oficial à parte (`_notificacao_oficial`, sempre
  "Aguardando envio manual"). A regra desse tipo não pode ir Em produção. Na sugestão, "Manter" quer dizer que as
  horas são pagas.
- **Secullum (API pública):**
  - a justificativa tem valor fixo, e o cartão só recebe "Justificativa no Grupo"; não há rota para minutos livres;
  - solução: a justificativa fixa **PAUSA15** (0:15, Ajuste), lançada no primeiro grupo **vazio** do dia, sem cobrir
    a batida (`s.cabe_no_dia`, `grupo_livre`, `op_justificativa_grupo`). A fila confere o grupo antes de enviar e
    relê o grupo certo depois;
  - casos opcionais **T-P1** (cadastro) e **T-P2** (dia trabalhado). O desfazer retira só aquele grupo. Etapa H no
    manual de teste.
- **Testes:** pytest 1105 (engine) + 25 (sincronizacao); Frappe `test_pausa_paga` (3) e o aviso oficial no
  `test_dia_seguinte` (15).
- **Pendências:**
  - pôr 15 min no cargo dos instrutores na operação e reapurar;
  - rodar T-P1/T-P2 com o Secullum, se for usar o envio;
  - confirmado pelo RH (04/11/2026): a PAUSA_PAGA incide INSS e FGTS, e o tempo acima da pausa do horista é hora
    normal (a HE só vale acima de 8h/44h, AJ-14; "hora extra" era a regra antiga).


## Envio do cartão: a batida do relógio nunca é apagada para abrir espaço (04/11/2026, teste T-C1)

- No T-C1, o RH incluiu a volta do intervalo (11:00) entre 10:45 e 14:02. O envio refazia as colunas a partir da
  Entrada1: o 14:02 original ficou desconsiderado e virou um 14:02 manual ("Integração"), sem a origem do relógio.
- Agora `edicao_cartao.operacoes` usa `CartaoPonto/Troca` para mudar de coluna a batida que fica no dia: sempre para
  uma coluna vazia, da última para a primeira. Só apaga o horário que sai do dia. Sem como reorganizar, dá erro
  (`ValueError` → envio em Erro + pendência) e nunca apaga a batida do relógio. Uma batida sobre uma justificativa
  libera o par dela (o Secullum apaga o par).
- Mock com a Troca; `ROTAS` com a Troca; T-C1 e o manual de teste explicam o que conferir (ícone do relógio nas
  batidas que andaram).
- Testes: pytest 1328; Frappe: envio do cartão 8, cartão ponto 13, sincronização 14.
- **Pendência:** o dia do teste (01/11, AMANDA) ficou no Secullum com o 14:02 original desconsiderado e um 14:02
  manual. A API não tem rota para voltar a considerar uma batida: ajustar direto no Secullum. Confirmar no próximo
  T-C1 que a Troca mantém a origem.

## Trava da batida do relógio: confirmação dupla para tirar do dia (04/11/2026, pedido do RH)

- **Regra:** nenhuma batida feita pelo colaborador num aparelho sai do dia sem confirmação dupla de quem corrige.
  - Conta como aparelho: relógio, tablet, app ou Central do Funcionário (`tipo_fonte` Original; não conta o que foi
    lançado à mão).
  - Regra em `apuracao/batida_relogio.py`.
- **Auditoria** dos caminhos que tiram uma batida:
  - **Tratamento de Ponto "Desconsiderar marcação"**: o `before_submit` exige `confirmou_apagar_relogio`, que é um
    campo novo. No Desk, a caixa é a 1ª confirmação e a pergunta ao aprovar é a 2ª.
  - **Cartão ponto**: a prévia devolve `apaga_relogio`. O diálogo de salvar mostra o alerta, pede a caixa e a
    segunda pergunta, e manda `confirmar_relogio`.
  - **Central (painel e Desk)**: `marcacoes_do_dia` marca `do_relogio`; são duas perguntas antes de
    `desconsiderar_marcacao(confirmar_relogio=1)`.
  - **Resposta do WhatsApp**: `_resposta_dict.apaga_relogio`; a Fila pergunta duas vezes e
    `aprovar_resposta(confirmar_relogio=1)`.
  - **Termo assinado pelo colaborador**: não confirma. O dia dá erro e volta para o RH, pelo fluxo que já existia.
  - **Envio do cartão ao Secullum**: `_sem_apagar_sem_tratamento` só apaga um horário que o programa tirou com
    tratamento (`horas_que_podem_sair`). Senão nada vai e o envio fica em Erro + pendência.
  - **Filas de justificativa** (folga, licença, horista, desfazer de casos): `s.sem_apagar_batida` pula o DELETE
    numa coluna com horário. Se não sobra nada, o envio fica Cancelado.
- **Testes:**
  - pytest 1329;
  - Frappe: apuração 16, cartão 14, D+1 16, termo 14, envio do cartão 9, sincronização 14, mantida 7, horário 2;
  - `yarn lint` e `yarn build` OK.
- **Operação:** migrada, com backup antes.

## Envio da estrutura (gestor da unidade) desativado (04/11/2026, decisão do RH)

- Os gestores não acessam o Secullum: `s.DESATIVADOS[ESTRUTURA]` faz `liberado` recusar, `validar_travas` não deixa a
  trava sair de Bloqueado, `envios.estrutura` recusa (nem o caso T-E1 envia) e `processar` bloqueia o que estiver na
  fila. A leitura das estruturas na importação (chefes) continua. Para religar: tirar de `DESATIVADOS`.
- Operação: a trava estava em Teste; posta em Bloqueado. Etapa G do manual de teste marcada como desativada.

## Entrada no programa: /ponto para todos, Desk só RH e administrador, planejador só admin (04/11/2026, pedido do RH)

- `utils/acesso.py`:
  - **página inicial** = /ponto para quem usa o painel (hook `get_website_user_home_page`);
  - o endereço raiz `/` faz 302 para /ponto (`website_redirects`);
  - o painel abre na competência corrente (`competenciaAtual`, como já era);
  - o **workspace padrão** do usuário vencia a página inicial: o patch `entrada_no_painel` tira esse workspace dos
    usuários do painel, e o `aplicar_brasil` não grava mais o workspace para eles.
- **Desk:** só RH Ponto e System Manager (e o Administrator). O hook `before_request` (`barrar_desk`) manda ao
  /ponto o usuário do painel que não é RH nem administrador (hoje, o Gestor Ponto) quando ele abre /app ou /desk.
  - Quem não usa o painel continua no Desk; senão haveria vaivém, porque o /ponto o mandaria de volta.
  - O link "Abrir no Desk" do painel só aparece com `sessao.pode_abrir_desk`.
- **Planejador:**
  - só System Manager (`planejador.PAPEIS`); o menu e a rota escondem o planejador de quem não é `sessao.admin`;
  - `consulta_escalas` volta vazio para os outros usuários, então o atalho na tela Escalas some.
- **Operação:**
  - backup e migrate feitos;
  - conferido que `/` dá 302 para /ponto;
  - `ralandeiro@gmail.com` (gestor) passa a entrar no /ponto sem o Desk.
- **Testes:** acesso 4, planejador 5, painel 18; lint e build OK.

## WhatsApp com aceite e modo de teste; relatório de auditoria (05/11/2026, docs/PRD-whatsapp-aceite-auditoria.md)

- **Decisões do RH:**
  - gestores sem aceite;
  - CPF + data de nascimento na página do QR;
  - relatório só para o RH, **semanal + mensal**;
  - parte C (desempenho) fora.
- **Etapa 1, modo de teste:**
  - `whatsapp_envio` passa a ter Desligado / Teste / Ligado, com `whatsapp_numero_teste`;
  - em Teste: cabeçalho `[TESTE] para: ...`, situação "Enviada (teste)", sem `id_mensagem`. Não conta como aviso;
  - links marcados com `&teste=` (`utils/sem_login.assinar_teste`) e faixa nas 5 páginas sem login;
  - o hook `recusar_post_de_teste` recusa o POST, e a resposta do D+1 de teste é recusada;
  - regra pura em `engine/whatsapp_envio.py`.
- **Etapa 2, ritmo:**
  - `enviar` agenda `sair_em` (intervalo sorteado 20-90 s, 8h-20h); o job de minuto `enviar_na_hora` manda até o
    limite do dia (150), com aquecimento do chip (30 → 150 em 7 dias);
  - `ignorar_horario` (código de confirmação, manual, reenviar, "Enviar teste") sai já. Intervalo máximo 0 = sem
    espaçamento;
  - índice `(situacao, sair_em)`.
- **Etapa 3, aceite:**
  - página `/ponto/whatsapp` (`apuracao/aceite_whatsapp.py`, regra pura em `engine/aceite_whatsapp.py`): CPF +
    nascimento → celular mascarado → "Aceito receber" → .vcf e link wa.me com a primeira mensagem;
  - erros: 5 por CPF e 20 por IP, com bloqueio de 30 min;
  - token de 15 min; DocType `Aceite WhatsApp`, imutável;
  - campos do Employee em fixture e patch para Pendente;
  - celular trocado volta a Pendente; "Parar o WhatsApp" na tela Colaborador (`acoes.parar_whatsapp`);
  - cartão "Aceitaram o WhatsApp" no Cockpit; botão "Cartaz do WhatsApp" (PDF com QR).
- **Etapa 4, sem aceite não envia:** em Ligado, o Colaborador sem aceite fica Barrado ("sem aceite do WhatsApp"),
  sem pendência. A fila mostra a contagem por empresa. Interruptor "Exigir o aceite do colaborador".
- **Etapa 5:** `docs/manual-teste-whatsapp.md` e seções no `manual_rh.md`.
- **Etapas 6 e 7, auditoria:**
  - regra pura em `engine/auditoria.py`: descrições, ordem, resumo, índice; sem CID (atestado aparece só como
    "Atestado");
  - coleta em `reports/auditoria.py` (uma consulta por seção); DocType `Relatorio de Auditoria` com o PDF privado;
  - semanal na segunda às 7h e mensal no `on_submit` do Fechamento (em fila, anexado ao fechamento);
  - e-mail para `auditoria_emails`. Sem lista ou sem conta: registro + aviso ao RH.
- **Testes:**
  - pytest 1359 (cobertura do engine + integrações 97%);
  - Frappe: envio 10, aceite 7, auditoria 5, D+1 16, horista 16, regras 5;
  - testes antigos que enviam WhatsApp usam `testes_whatsapp.ligar()`;
  - `yarn lint` e `yarn build` OK.
- **Testes da escala que quebraram com a data real** (`test_cockpit_escala` 1, `test_convite_turno` 1,
  `test_whatsapp_escala` 4), corrigidos:
  - **Causa:** os testes usam datas fixas (quarta 04/11 e sábado 07/11/2026), mas o código lê o relógio real. No
    dia passado, o cockpit mostra as batidas reais no lugar da escala (CE-04); o convite e a publicação aplicam a
    regra das 48h. Em 05/11 a quarta virou passado e o sábado ficou a menos de 48h.
  - **Correção:** só nos testes. O ajudante `apuracao/testes_relogio.congelar(caso, agora)` fixa `getdate()`,
    `today()` e `now_datetime()` no cockpit, no convite e no WhatsApp da escala. A regra não mudou.
  - **e2e:** 78 de 79 passaram. O da escala conjunta passava do prazo de 15 s: a `_Test Company` acumulou 756
    colaboradores das rodadas da suíte Frappe e a grade levava 26 s. O teste passou a juntar a `_Test Company 1`
    (sem colaboradores); a regra não mudou.
- **Operação:**
  - backup e migrate feitos;
  - 92 ativos em Pendente;
  - padrões preenchidos pelo patch `whatsapp_padroes` (o migrate não grava o default de Single);
  - conferido: faixa só com marcador válido, POST de teste recusado, página do QR no ar;
  - envio continua **Desligado**.
- **Pendências do RH:** domínio público, chip da empresa, Evolution, e-mails do relatório e os aceites (manual).

## Falta, atestado, férias, licença e afastamento direto no cartão (08/11/2026, pedido do RH)

- **Decisões do RH:**
  - falta = **falta com justificativa** do Secullum (efeito "Falta");
  - atestado cria o **Atestado Médico** do período;
  - férias e licenças **sem controle de saldo**, indo ao Secullum pela fila;
  - **RH e gestor** lançam; o do gestor aguarda a aprovação do RH.
- **Tela:**
  - botão **Lançar ausência** no cartão, e **Lançar ausência nos dias** na barra dos dias marcados;
  - diálogo `DialogoLancamento.vue`: Falta / Atestado médico / Férias, licença ou afastamento, com período ou dias
    marcados e motivo;
  - a coluna Abono mostra "Falta (sigla)", o tipo da licença (ex.: "Férias") e liga ao documento no Desk (RH);
  - a aba "Aguardando aprovação" mostra também atestados e licenças do gestor (aprovar/recusar).
- **Servidor:**
  - regra pura em `engine/lancamentos.py`: em que dia cabe a falta, tipos de licença, período e texto do abono;
  - Frappe em `apuracao/lancamentos.py`; endpoints `acoes.lancar_ausencia`, `aprovar_lancamento` e
    `recusar_lancamento`;
  - **falta:** novo tipo **Falta justificada** no Tratamento de Ponto. Exige justificativa com efeito Falta e só entra
    em dia de trabalho passado, sem batida e sem abono. O dia **continua com falta** (desconto e DSR); a
    inconsistência de falta fica Mantida com o motivo (cancelar o tratamento a reabre). Vai ao Secullum pela fila do
    cartão, como o abono;
  - **atestado:** cria o Atestado Médico (alerta de 15 dias do INSS). CID, anexo e médico ficam para o RH Saúde no
    Desk (LGPD);
  - **licença:** cria a Leave Application. A licença não remunerada (`is_lwp`) e o atestado não entram por ela.
- **Correções encontradas no caminho:**
  - **Leave Application aprovada não reapurava os dias:** novo hook `lancamentos.reapurar_licenca` no submit/cancel
    (vale também para a lançada no Desk; a do atestado continua pelo próprio atestado);
  - **o HR Settings da operação exige o aprovador da licença:** sem ele, todo Atestado Médico submetido lá falharia
    ao criar a licença. Agora o aprovador é o do cadastro ou departamento e, sem ele, quem lança
    (`lancamentos.aprovador_da_licenca`, usado também pelo atestado);
  - **HRMS v16 exige a lista de feriados atribuída:** antes de criar licença ou atestado,
    `feriados.garantir_lista_da_empresa`;
  - **tipos sem saldo negativo** (Férias, Licença médica, Licença ocasional, Folga compensatória) recusariam por
    saldo: o patch `licencas_sem_saldo` liga o "Permitir saldo negativo" nos tipos remunerados e cria "Férias" se
    faltar.
- **Testes:**
  - pytest `test_lancamentos` (7);
  - Frappe `test_lancamentos` (8: falta e cancelamento, justificativa errada, gestor, atestado com aprovador
    obrigatório, aprovação do RH, férias, recusa, equipe);
  - atestados, cartão e painel OK;
  - e2e do cartão 13/13 (inclui lançar licença, com axe no diálogo); `yarn lint` e `yarn build` OK.
- **Pendências:**
  - **licença não remunerada:** a apuração abona todo dia de Leave Application, inclusive a não remunerada
    (`is_lwp`), que não deveria virar dia pago. Ela ficou fora do cartão; falta decidir como a apuração a trata;
  - migrar o site de operação (patch e novo tipo do Tratamento).

## Texto do WhatsApp do dia seguinte (08/11/2026, pedido do RH)

- Modelos novos em `engine/dia_seguinte.py` (`TEXTO_COLABORADOR`, `TEXTO_VARIOS`, `FECHO`): "Olá, Fulano!" /
  "Identificamos duas pendências no seu registro de ponto de 26/10 (segunda-feira):" / uma linha "•" por pendência /
  "Para justificar o ocorrido ou solicitar a correção, acesse o seu link exclusivo: {link}". Marcador novo
  `{quantidade}` (por extenso: uma, duas, três...).
- O texto do RH veio em português de Portugal ("Identificámos", "registo", "aceda"); foi adaptado ao pt-BR do
  programa ("Identificamos", "registro", "acesse").
- **Nunca "pausa paga" nem orientação interna:** a mensagem usava a explicação do balão do cartão, escrita para o RH
  ("mesmo contando a pausa paga...", "envie a notificação oficial pelo WhatsApp"). Agora cada pendência tem a sua
  descrição para o colaborador (`DESCRICOES_COLABORADOR`); o balão continua com a explicação do RH. Teste que barra
  "pausa paga", "notificação oficial", "fila", "conferir", "termo" e "cartão" em todo texto ao colaborador.
- Mensagens já geradas não mudam (3 "Aguardando envio manual" na operação têm o texto antigo e podem ter sido
  editadas pelo RH); as novas e a prévia do "Cobrar pelo WhatsApp" já saem no modelo novo.
- Testes: pytest do D+1 29; Frappe `test_dia_seguinte` 16 e `test_regras_whatsapp` 5; **suíte Frappe completa 547 OK**
  (1 pulado), com os lançamentos pelo cartão.

## Pausa paga no Secullum: caso de teste T-P3 (09/11/2026, pedido do RH)

- **T-P2 deu errado:** a PAUSA15 no 2º par vazio não gerou Ajuste (os totais do Secullum mostraram Ajuste 0:00). A
  justificativa só abona o horário previsto do par, e o 2º par do instrutor não tem horário.
- **A API não grava a coluna Ajuste:** revisados o Swagger (45 rotas) e o manual da Integração Externa (21/09/2026).
  O cartão só aceita Manual, Troca, TrocaDia, DELETE e Justificativa por par.
- **T-P3, fluxo completo:**
  - regra pura em `integrations/secullum/sincronizacao.py` (`horario_da_pausa`, `ops_pausa_paga`,
    `ops_desfazer_pausa`);
  - Troca Saída1→Saída2 (a batida continua original), intervalo de 15 min no meio como batida manual, PAUSA15 no 3º
    par;
  - depois do envio, o caso relê o cartão e os **totais calculados** (`Calcular/SomenteTotais`) e mostra o Ajuste;
  - o desfazer tira só o intervalo e a PAUSA15. A fila só apaga a hora marcada em `apagar_hora` (a batida do relógio
    continua protegida por `sem_apagar_batida`).
- **Testes:** pytest 1374 (cobertura 97%); Frappe `test_sincronizacao_secullum` 14 OK. Operação com backup e
  migrada; prévia conferida no dia 26/10 do Enzo (16:55-21:27 → intervalo 19:03-19:18).
- **Próximo:** se o T-P3 der Ajuste 00:15, ligar o envio automático da pausa paga aprovada e a conferência antes do
  fechamento. Se der 00:00, lista mensal para digitar o Ajuste à mão no Secullum, com conferência pela leitura.

## Instrutor horista que passou de 4h15 sem intervalo: WhatsApp só ao RH, intervalo não pago e termo (09/11/2026)

- **Decisões do RH:**
  - só o instrutor horista; limite **exato de 4h15**;
  - acima disso, o intervalo **não é pago**; até 4h15, a pausa incluída continua paga;
  - **um WhatsApp por dia ao RH**, com todos;
  - o intervalo lançado pelo RH **vale na hora** e o termo do mês confirma.
- **Motor:**
  - `apuracao_dia.intervalo_nao_marcado` abre `intervalo_nao_marcado_horista` (Média) quando trabalhado + intervalo
    lançado passa de 4h + pausa do cargo e não há intervalo batido no relógio;
  - nesse dia `pausa_paga` = 0, sem `intrajornada` nem `excesso_jornada_nao_autorizada` (que deixou de valer para
    todo horista; o instrutor mensalista segue a regra de 04/11);
  - o intervalo lançado não muda a decisão, então a pendência continua até o termo;
  - regra pura do RH em `engine/intervalo_horista.py` (intervalo no meio, texto do WhatsApp).
- **Termo:** o tipo entra em `NOMES` e em `SO_NO_TERMO` (fora dos `COBRAVEIS`). A linha diz "Ciente: excedi o
  horário de trabalho de 4 h e deveria ter marcado o intervalo" + "o intervalo de 15 min foi lançado pelo RH, sem
  remuneração" quando lançado. É só ciência: o ponto não muda na assinatura.
- **RH:**
  - campo `whatsapp_rh_intervalo` (Configuração Apuração);
  - cron 8h30 `intervalo_horista.avisar_rh`: um WhatsApp por número e dia, só quando há dia novo, com os anteriores
    contados;
  - no cartão, a sugestão "Lançar o intervalo de 15 min (não remunerado)" chama `acoes.lancar_intervalo`, que inclui
    as duas batidas pelo `cartao_ponto.salvar` com o motivo próprio.
- **Testes:**
  - pytest 1382 (cobertura 97%): `test_pausa_paga` reescrito (horista × mensalista), `test_intervalo_horista` e o
    termo;
  - Frappe `test_intervalo_horista` 3;
  - lint e build OK.
- **Pendências:**
  - o alerta mensal do monitoramento de horistas ainda manda WhatsApp ao instrutor quando passa do limite de dias
    sem intervalo: falta o RH dizer se desliga para o instrutor horista;
  - preencher na operação o número do RH (`whatsapp_rh_intervalo`).
- **Operação:**
  - backup feito e migrada;
  - 35 instrutores horistas reapurados (1575 dias, últimos 45 dias, período aberto);
  - **6 pendências novas**, entre elas o Enzo em 26/10 (4h32);
  - nenhuma mensagem antiga ao instrutor na fila.
- **Bug corrigido no caminho:** `servico.TIPOS_DA_APURACAO` não tinha `excesso_jornada_nao_autorizada`, então a
  reapuração nunca fechava essa pendência. Fecharam as 10 que ficaram dos instrutores horistas. O tipo novo também
  entrou na lista.

## Textos do termo de ocorrências e a correção do colaborador pelo link (09/11/2026, decisões do RH)

- **Decisões do RH:**
  - os textos sugeridos foram aprovados: fato neutro, **sem citar lei** e **sem dizer o efeito** na folha;
  - o "Horário correto" fica aberto só onde o colaborador pode informar um horário (batida faltando, falta, aula);
    nas outras linhas sai **hachurado**;
  - **sem sugestão de horário**;
  - "Não reconheço" continua em todas as linhas;
  - o que o colaborador corrigiu pelo link **aparece no termo**;
  - **interjornada fora do termo** (pode ser da escala ou de ter chegado antes);
  - no instrutor horista, sem a frase sobre o intervalo lançado pelo RH.
- **Engine** (`engine/termo_ocorrencias.py`):
  - `propor_dia` reescrito, um texto por tipo calculado das batidas e do previsto (`duracao`: "1 h", "30 min",
    "2h30");
  - `Proposta.sem_horario`; `COM_HORARIO_CORRETO`;
  - `CorrecaoColaborador` + `texto_da_correcao`: aprovado, aguardando, não aprovado, não reconhece, explicação;
  - `montar_itens` põe no termo o dia corrigido mesmo já resolvido. Aguardando o RH, o item fica sem
    inconsistências (a assinatura não mexe; a aprovação continua com o RH); recusado, o registro vem antes do fato;
  - `ContextoDia.limite_he_diaria` (o limite de HE da CCT do dia);
  - o termo não inclui mais o intervalo do horista (só registra).
- **Frappe:**
  - `montar` lê as respostas confirmadas do período (`_correcoes_do_colaborador`) e os tipos do dia;
  - campo `sem_horario` no Item do Termo;
  - PDF com a célula hachurada (conferido renderizando a prévia) e "Situação do dia" no lugar de "Regularização
    proposta";
  - página `/ponto/termo`: linha hachurada sem "Corrigir este dia", só "Não reconheço";
  - linha só de registro ignora horário enviado;
  - **batida faltando assinada "De acordo" sem horário volta ao RH (Aberta)**, em vez de virar Mantida e deixar o dia
    sem a batida.
- **Testes:**
  - pytest 1380 (97%);
  - Frappe: termo 14, monitoramento 16, dia seguinte 16 (com o termo antes e depois da aprovação);
  - e2e termo + cartão 19/19; lint e build OK.
- **Operação:** backup e migrate. Os termos já emitidos (ex.: TOP-2026-00008) continuam com o texto antigo; para o
  novo, cancele e emita de novo.
- **Cláusulas fixas do PDF** (1: Portaria 671; 4: CLT e "as horas serão pagas ou descontadas"): o RH decidiu
  mantê-las como estão (09/11/2026). A regra "sem lei e sem efeito" vale só para as linhas do quadro.
- **Revisão do RH (09/11/2026, TOP-2026-00009):** o **intervalo** também deixa o "Horário correto" aberto. Quem não
  respondeu pelo link escreve no termo o horário do intervalo: "… Se fez o intervalo, escreva o horário." Assinado com
  o horário, entra pelo `cartao_ponto.salvar` (motivo do termo). Testes: engine 1154; Frappe termo 14 e
  monitoramento 16.

## Planejador dos instrutores: montar a escala 5x2 com o mouse (10/11/2026, docs/PRD-planejador-instrutores.md)

- **PI-E0 a PI-E5 implementadas.** Continua **só simulação**: nada grava Escala Mensal, Rascunho de Escala ou
  cadastro (há teste). Só System Manager; só o cargo INSTRUTOR; mês do calendário; unidades das 05h às 23h.
- **Engine** (`engine/planejador/montagem.py`, puro):
  - cobertura por hora (fora, descoberta ✕, parcial, 1, 2 ou mais) contada minuto a minuto;
  - pausa acima de 4 h (15 min; acima de 6 h, 1 h), no meio do turno e de 15 em 15 min, ou onde o gestor puser;
    "pausa sem outro instrutor" é aviso, não furo;
  - pendências: bloqueantes (menos de 2 folgas na semana, mais de 8 h, interjornada, estagiário sem instrutor) e
    avisos (acima de 4 h, folga no pico, hora descoberta, turno de fim de semana vazio, mês sem fim de semana livre,
    equidade);
  - turnos de sábado/feriado (08h–13h e 12h–17h) e domingo (08h–14h), editáveis por simulação;
  - `sugerir_rodizio` (fins de semana para quem trabalhou menos; folgas onde abrem menos furo e fora do pico; o
    estagiário de 5 h vai, dia a dia, para a janela de movimento com instrutor presente);
  - custo previsto e índice de DSR (com a comparação 6x1); equipe: retirar, voltar, incluir, substituir;
  - `ler_lista`: a lista colada do RH ("Nome 05:00 às 09:00"), com casamento de nomes sem acento.
- **Frappe:** DocType `Planejamento de Escala` (PLE-); `apuracao/planejamento_escala.py` (unidades, criar com a
  lista, abrir, avaliar, salvar, sugerir, candidatos, mudar_equipe, duplicar, excluir, comparar, o_que_mudar,
  imprimir em PDF paisagem no formato dos slides, `templates/planejamento_escala.html`).
- **Tela** (`/ponto/planejador`): abas **Montar escala** (grade da semana com arrastar, editor do turno, linha das
  horas do dia com barras de arrastar, mapa da semana, pendências, equipe, desfazer/refazer) e **Propostas**
  (simulações lado a lado, na unidade e mês abertos, + as propostas A a E do otimizador antigo).
- **Testes:** pytest 1393 (engine 99%; `montagem.py` 99%); Frappe `test_planejamento_escala` 4 e `test_planejador`
  5; e2e planejador 3/3 (com axe); suíte e2e completa 80/81: o `aprovacao.spec.js` esperava o texto antigo
  da aprovação (mudou para "aprovado; dia(s) reapurado(s)" na etapa dos lançamentos); corrigido, 3/3. Lint e build OK.
- **Operação:** backup e migrate (10/11/2026). Criadas 4 simulações de dezembro/2026 a partir da lista do RH (27 de
  28 nomes casaram com o cadastro; o Keven entra como previsto, e cada unidade ganha 2 estagiários previstos):
  Vila Velha 35 h descobertas no mês, Serra 40, Praia do Canto 6, Reta da Penha 60 (05h–07h sem ninguém); 1
  bloqueante na Serra (dia em que nenhuma janela de 5 h do estagiário tem instrutor).

## Modelo da rede (Smart) no planejador (10/11/2026, docs/PRD-modelo-rede.md)

- Aba **Modelo da rede**:
  - a escala de hoje (ou uma simulação) contra o modelo da Smart;
  - encaixe pelo horário mais perto, com a vaga trocável à mão e o "Reforço";
  - vaga vazia em ✕ ou como pessoa prevista;
  - grade da semana no formato dos slides, com as mudanças destacadas;
  - cenário do dia, hoje e no modelo;
  - lista do que muda;
  - "Criar simulação com o modelo".
- **Modelo editável:** DocTypes `Modelo de Escala da Rede` / `Vaga do Modelo de Escala`; patch `modelo_smart` (semana 1
  em 14/12/2026).
- **Engine:** `engine/planejador/modelo_rede.py` (100%); os slides conferem: sextas das semanas 01 e 03 → 09h e 22h;
  semana 02 → 05h e 18h.
- **Testes:** Frappe `test_modelo_rede` 3; e2e "modelo da rede" 1.
- **Suíte Frappe completa** (antes desta etapa): 555 testes OK, 1 pulado.

## Planejador: mudar pouco o horário, 6 h opcional, instruções em texto, sugestões e tela mais limpa (10/11/2026)

- **Pedido do RH, depois de usar as simulações:** nunca mudar muito o horário de quem trabalha, não tirar horas de
  um para dar a outro, 4 h normal e 6 h em alguns casos, tela mais simples, um campo de texto para refazer a escala e
  uma aba de sugestões. Revisão R-1 a R-6 no `docs/PRD-planejador-instrutores.md` (8.1).
- **Decisões do RH:** frases prontas (sem IA); entrada até 1 h; as duas opções de 6 h ("só quem eu liberar" ou "para
  tapar buraco"), escolhidas na simulação; sugestões com "Aplicar".
- **Engine (`montagem.py`):**
  - `membro.hoje`;
  - parâmetros `mudanca_max`, `regra_6h`, `teto_dia`, `instrucoes` e `restricoes`;
  - avisos `mudanca_horario`, `horas_desiguais`, `instrucao`, `sem_liberacao_6h` e `acima_de_6h`. O
    `acima_de_4h` só vale no dia de semana (o turno do fim de semana é por desenho);
  - rodízio com folga fixa, dia de trabalho e horário das instruções;
  - `tapar_buracos`: move a entrada no limite ou estende até 6 h, dividindo entre os colegas;
  - `sugestoes`.
- **Instruções em texto:** `engine/planejador/instrucoes.py` (100%), com quem (nome, "quem entra/sai às", "quem
  abre/fecha", "todos", "estagiários") e o quê (folga, trabalha, não mudar, até N h, 6 h, horário).
- **Otimizador:** premissa `mudanca_max_entrada` (padrão 1 h; `turnos.perto_de_hoje` na heurística e no CP-SAT);
  os dois testes que exigiam levar a manhã para a noite usam "sem limite".
- **Frappe:** `planejamento_escala.instrucoes` e `planejamento_escala.sugestoes`.
- **Tela:** "Mais", totais em faixa, "Regras e instruções", "⋯" na pessoa, abas Horas do dia / Semana / Pendências /
  Sugestões / Equipe.
- **Testes:**
  - pytest 1417 (engine 99%);
  - Frappe: `test_planejamento_escala` 4, `test_modelo_rede` 3, `test_planejador` 5;
  - e2e planejador 4/4; suíte e2e completa 82/82;
  - lint e build OK.
- **Operação:** backup e migrate (10/11/2026; Modelo Smart criado). As simulações já criadas não foram refeitas: use
  "Mais → Sugerir rodízio" ou "Entender e refazer" em cada uma para aplicar as regras novas.

## Pendências respondidas pelo RH (10/11/2026)

- **Licença não remunerada (`is_lwp`):** dia não pago, sem falta.
  - `EntradaDia.licenca_nao_remunerada` → `ResultadoDia.nao_remunerado` (dia sem batida: sem falta e sem
    inconsistência; o DSR não é perdido);
  - campo `Apuracao Diaria.nao_remunerado`;
  - rubrica `LICENCA_NR` (Salary Component "Desconto Licença Não Remunerada"; horista só a quantidade);
  - `adaptador.licencas_nao_remuneradas` separa a não remunerada dos abonos;
  - o cartão mostra o tipo e aceita o lançamento.
- **Monitoramento de horistas:** o aviso mensal não vai mais ao instrutor horista (`instrutor_horista`: horista com
  pausa paga no cargo). O alerta, a pendência e o aviso ao gestor continuam.
- **Operação** (backup 10/11/2026 12:44 e migrate):
  - TOP-2026-00009 cancelado e emitido de novo como **TOP-2026-00012** (textos novos; WhatsApp em "Aguardando envio
    manual");
  - a regra "Batida esquecida (ponto do dia)" tinha o modelo antigo gravado no texto do colaborador, por isso as
    mensagens saíam no texto antigo. O texto foi limpo e passa a valer o texto do programa;
  - WPP-00072 descartada (pendência já resolvida);
  - WPP-00099/00100/00104/00105 descartadas e geradas de novo no texto novo (WPP-00114 a 00117), na fila.
- **Testes:**
  - pytest do engine (licença: apuração, valoração, lançamentos);
  - Frappe: `test_lancamentos` 9, `test_monitoramento_horistas` 17, `test_fechamento` 16.
- **Ficou na fila da operação** (decidir): 17 avisos mensais antigos "Horista além de 4h sem intervalo" (29/10) em
  "Aguardando envio manual", que pela decisão de hoje não iriam mais aos instrutores.

## Horário de cada instrutor horista no cadastro (11/11/2026, pedido do RH)

- **Antes:** os instrutores horistas de cada unidade usavam o mesmo perfil, a cópia "-H" do horário 2 do Secullum
  (seg a sex 07:00–11:00, sáb 07:00–12:00), então a apuração media atraso e saída contra 07–11.
- **Decisões do RH:** um perfil por pessoa com o horário da lista, **desde 26/10/2026** (período aberto) e **sem
  horário no sábado** (a escala do mês define o fim de semana).
- **Operação** (backup 10/11 14:11):
  - 27 perfis novos `PJ-00091` a `PJ-00117` (código `<perfil da unidade>-<NOME>`, mesmo número de horário do
    Secullum);
  - histórico de horário de cada um: o perfil da unidade desde a admissão e o individual desde 26/10;
  - reapuração dos dias abertos;
  - o Keven não está no cadastro (fica para quando for admitido);
  - Marcos = Marco Aurélio; Patuzo = Sthefanne Patuzo.
- **Importação do Secullum:** passou a comparar o horário por código **ou** pelo número do horário no Secullum na
  mesma empresa (`importacao_secullum.mesmo_horario_do_secullum`). Sem isso, a próxima importação "trocaria" o
  horário de volta ao perfil da unidade. Teste: `ingestion/test_mesmo_horario.py`; `test_importacao_secullum` OK.
- **Secullum:** nada foi enviado. Lá o horário continua o 2 (HORISTA).

## Turno padrão no balão da tela Escalas (11/11/2026, pedido do RH)

- **Pedido:** só o administrador acessa o Desk; criar, alterar e excluir o turno padrão na tela Escalas, com um balão
  ao clicar no horário.
- **Servidor** (`configuracao_ponto/turnos.py`):
  - `dados_turno`, `salvar_turno` (a validação é a do DocType) e `excluir_turno`. O turno em uso numa escala,
    rascunho ou convite fica inativo em vez de apagado;
  - permissões do DocType: RH Ponto e System Manager escrevem; o Gestor Ponto só lê.
- **Tela:**
  - `BalaoTurno.vue`: o clique no turno abre o balão (alterar, excluir, "Escolher para pôr no dia"); "+ Novo turno"
    abre o balão vazio;
  - saíram os links "Editar ou apagar turnos" e o clique duplo para o Desk;
  - `Balao.vue` agora se reposiciona quando o conteúdo cresce, para não sair da janela.
- **Testes:**
  - Frappe `test_turnos` 7 (criar, alterar, validação, em uso, gestor sem permissão);
  - e2e `escalas.spec.js` 10/10 (o clique no turno passa pelo "Escolher para pôr no dia");
  - lint e build OK.

## Horas sem ninguém na tela Escalas (11/11/2026, pedido do RH)

- **Pedido:** avisar se, na escala do dia, alguma hora fica sem instrutor/profissional, sem poluir a página.
- **Como ficou:** uma linha "Horas sem ninguém" logo abaixo das datas da grade, com um sinal pequeno por dia (✓,
  "2h sem ninguém" em vermelho ou "só pausa"); o clique abre um balão com as faixas de horário e de quem é a pausa.
  No celular, o sinal aparece ao lado da data, só quando há furo.
- **Regra** (`engine/escala_cobertura.py`, pytest 100%): funcionamento do planejador (útil 05h-23h, sábado e feriado
  08h-17h, domingo 08h-14h); conta quem está na grade filtrada (o cargo escolhido); a pausa sozinha não é furo.
  `cockpit_escala.mes` devolve `cobertura` só de hoje em diante (o passado não se corrige pela escala).
- **Pendência:** o funcionamento é o padrão para todas as unidades; se alguma abrir em outro horário, falta um
  cadastro por empresa.

## PRD de cobertura de faltas e Banco de Talentos (11/11/2026)

- Analisado o "PRD V2 - Gestão de Substituições e Notificações de Ponto" e criado `docs/PRD-substituicoes.md`
  (CS-E1 a CS-E6), com as decisões do RH: aceite por link com "primeiro ganha" (sem ler respostas do WhatsApp);
  PJ com cadastro próprio e trava de frequência; vaga aberta pelo gestor e aviso automático de falta sem batida só
  ao gestor; pagamento interno pela apuração (sem HE fixa de 50%); oferta na hora das 5h às 22h; Nível 1 na
  unidade e depois na rede; valor do PJ por hora trabalhada; convocação relâmpago fora do escopo.
- Pendências do RH (Seção 12): limite de plantões do PJ no mês, valor-hora por unidade, texto do Termo de
  Credenciamento, tempos da cascata.

## Feriado no domingo usa os turnos de domingo (11/11/2026, pedido do RH)

- `engine/turno_padrao.tipo_do_dia`: domingo vence o feriado (antes, 15/11 mostrava só os turnos de "Feriado").
  Vale para a paleta, o convite para turno, os turnos sugeridos e o horário da linha "Horas sem ninguém" (08h-14h).
  A apuração não muda: o dia continua feriado para o pagamento (`horas_extras.tipo_do_dia`).
- Testes: engine 1200, Frappe cockpit, turnos e convite OK.

## Cobertura de faltas e Banco de Talentos: CS-E1 a CS-E6 (11/11/2026, docs/PRD-substituicoes.md)

- **CS-E1 (engine):** `engine/cobertura.py` (pytest 100%): níveis pelo tempo, escolha dos internos (sem quebra,
  menos horas na semana), travas do prestador (aprovado, CREF, termo da versão vigente, CNPJ, conta, não é CLT,
  limite do mês com liberação do RH), primeiro ganha, vaga sem ninguém, valor do plantão, cadastro, aviso sem batida.
  Textos novos em `engine/comunicacao.py` (`EVENTOS_COBERTURA`).
- **CS-E2:** DocTypes `Vaga de Cobertura` (+ `Oferta de Cobertura`), `Prestador Eventual`, `Aceite de
  Credenciamento` (imutável), `Termo de Credenciamento` (versão), `Plantao Eventual`, `Valor de Cobertura por
  Empresa`; campos na Configuração Apuração; destinatário "Prestador" e campo `prestador` na Notificação WhatsApp.
  `apuracao/cobertura.py`: abrir, rodada (unidade → rede → Banco), `tick` de minuto, aceite com trava de linha, o
  interno entra publicado (urgente), o prestador ganha o plantão; avisos ao gestor (preenchida, não preenchida).
  Patch `cobertura_padroes`: padrões e as 7 regras de WhatsApp **desligadas e Em teste** (o RH liga cada uma).
- **CS-E3:** tela Escalas: "Procurar substituto" (faixa sem ninguém, editor do dia "Faltou?", "Cobrir este turno"),
  selo "Procurando" e `BalaoVaga.vue`; página `/ponto/cobertura` ("Quero este turno" / "Não posso").
- **CS-E4:** `apuracao/banco_talentos.py` + `/ponto/talentos` (QR Code da unidade): formulário, anexos privados,
  código de 6 dígitos, aceite do termo (IP, aparelho, versão), fila de aprovação, aviso de CREF vencendo (diário),
  limite por IP. Aba **Banco de Talentos** no painel.
- **CS-E5:** plantão: confirmação do realizado pelo gestor (valor pelo engine), NFS-e pelo RH, relatório "Plantoes
  Eventuais a Pagar"; os plantões contam na linha "Horas sem ninguém".
- **CS-E6:** `cobertura.avisar_sem_batida` (a cada 10 min, das 5h às 22h): escalado sem batida X min depois do
  início, com coleta nova → WhatsApp ao gestor, uma vez por dia; nunca abre a vaga.
- Documentos e conta do prestador em **permlevel 2** (o 1 continua só de saúde; `test_permissoes` confere os dois).
- **Testes:** pytest 1459 (engine 98%); Frappe `test_cobertura` 14; e2e `cobertura.spec.js` 3 (+ escalas, base e
  acessibilidade); lint e build OK.
- **Pendências do RH:** texto do Termo de Credenciamento (jurídico) e marcar "Vigente"; ligar as 7 regras de
  WhatsApp (nascem desligadas), conferir e passar para "Em produção"; confirmar os padrões (6 plantões/mês bloqueia, R$ 30/h, 15 e 30 min).

## Banco de Talentos: limite de 6 plantões e "sem limite" (11/11/2026, pedido do RH)

- Limite padrão de plantões por prestador no mês passou de 4 para **6**; **0 = sem limite** (engine
  `travas_do_prestador` e `perto_do_limite`; tela mostra "(sem limite)"). Gravado 6 na Configuração Apuração dos
  dois sites (estava 4).
- O valor-hora do prestador (R$ 30) já é um só para todos: mudar na Configuração Apuração aumenta ou diminui para
  todos; a tabela por unidade ficou como "opcional".

## WhatsApp automático liberado por unidade (11/11/2026, pedido do RH)

- **Pedido:** sair do teste do WhatsApp automático por unidade (empresa), nunca todas de uma vez.
- Configuração Apuração ganhou **Unidades liberadas para o envio automático** (DocType filho `Unidade Liberada
  WhatsApp`: unidade, liberada em, liberada por, observação). A gravação recusa duas unidades novas de uma vez.
- `whatsapp.enviar`: em Ligado, a mensagem com regra de unidade fora da lista vai para "Aguardando envio manual"
  (filtro "unidade ainda não liberada para o envio automático"); envio manual do RH, códigos (sem regra) e o modo
  Teste não passam pela trava. Regra pura `engine/whatsapp_envio.segura_pela_unidade` / `liberacoes_novas`.
- `Notificacao WhatsApp.company` (preenchida pelo colaborador ou prestador; a cobertura passa a unidade nos avisos
  ao gestor).
- Testes: engine `test_whatsapp_envio` (+2); Frappe `TestUnidadesLiberadas` (fora da lista, liberada, duas de uma
  vez).
- Na operação, a lista começa **vazia**: ligar o envio sem liberar nenhuma unidade não manda nada sozinho.

## PRD da Ajuda Nahel (11/11/2026)

- Criado `docs/PRD-ajuda-nahel.md` (NH-E1 a NH-E6) a partir do PRD de exemplo e do roteiro do assistente enviados
  pelo RH. Decisões do RH: **sem IA** (busca por palavras e sinônimos em guias prontos e conferidos), só links e
  verificações de leitura (o assistente não dispara ação), progresso no perfil do usuário (servidor) e escopo só do
  que existe no sistema.
- Pendências do RH (Seção 12): revisar os textos dos guias, confirmar nome e atalho, escolher os primeiros guias de
  segurança do trabalho.

## Ajuda Nahel: NH-E1 a NH-E6 (11/11/2026, docs/PRD-ajuda-nahel.md)

- **NH-E1:** `engine/nahel.py` (pytest 99%): leitura do guia (cabeçalho + 4 seções, trechos com links e
  verificações), normalização sem acento, sinônimos, vários assuntos numa frase, pontuação, fora do escopo, tema
  amplo, resposta, progresso, papéis → públicos, detector de dado pessoal.
- **NH-E2:** 30 guias em `nahel/guias/` (implantação, Secullum, WhatsApp e liberação por unidade, jornada e CCT,
  adicional de risco, regime 5x2, escalas, horas sem ninguém, cobertura, Banco de Talentos, inconsistências,
  cartão, ausências, termo, fechamento, estágio, EPI, ASO, ambiente e backup). Teste de integridade: rotas do
  painel e DocTypes existem, verificações conhecidas, manual de origem existe, sem CPF/telefone.
- **NH-E3/E4:** `apuracao/nahel.py` (inicio, buscar, guia, verificar, marcar_passo, implantacao) com 17
  verificações só de leitura (teste lê o código e recusa gravação); DocTypes `Progresso Nahel` e `Pergunta sem
  Guia`; `painel.sessao.nahel`. Frappe `test_nahel` 7.
- **NH-E5:** `NahelAssistente.vue` (botão Ajuda no cabeçalho, Ctrl+K, painel lateral com foco preso, busca, um
  passo por vez, Feito, ✓/⚠, links do Desk só para quem abre o Desk, guias da tela atual, aba Implantação do RH) e
  `components/nahel/`; menu Ajuda do Desk → "Ajuda Nahel" (`standard_help_items`). e2e `nahel.spec.js`;
  `foco.spec` com o botão Ajuda na ordem de tabulação.
- **NH-E6:** manuais (RH e gestor), AGENTS (guia acompanha a tela) e este registro.
- **Pendências do RH:** revisar os textos dos 30 guias antes de liberar aos gestores.

## Cabeçalho mais compacto e dia em andamento sem inconsistência (13/11/2026, pedido do RH)

- **Cabeçalho do painel:** menu, Ajuda e usuário numa linha; Competência, Empresa, Filial, Departamento e Status
  numa linha (o período da folha ao lado do título "Competência"; o aviso de empresas com fechamentos diferentes virou
  "⚠ mês cheio" com o texto no título). O conteúdo (Cockpit) sobe. e2e foco/filtros/base/acessibilidade/cockpit 20 OK.
- **Dia em andamento:** `servico.dia_em_andamento` — o dia de hoje é apurado, mas não abre inconsistência de ponto
  (o colaborador ainda pode bater); ela nasce quando o dia é reapurado depois de terminar (`marcar_dia_anterior` de
  madrugada ou a coleta). Teste `test_dia_em_andamento_nao_abre_inconsistencia`; Frappe apuração 17, cartão 14 e
  dia seguinte 16 OK. Na operação, 28 dias de hoje reapurados: nenhuma inconsistência de hoje aberta.

## Pausa paga no Secullum: intervalo + PAUSA15 uma vez (13/11/2026, pedido do RH)

- O T-P3 mostrou que a PAUSA15 num par com batidas dá Ajuste 0:00, e só o Secullum é homologado. Conferido no
  Swagger da Integração Externa: **não há rota que grave a coluna Ajuste** (sem PUT; `AtividadesLancamentos` só
  registra atividade por período). O RH testou "+00:15" digitado no Ajuste: funciona.
- Decisão do RH: o envio do cartão manda o intervalo (batidas) e **uma** PAUSA15 por dia no primeiro par livre
  (`edicao_cartao.operacoes(pausa_paga=)`, `par_livre`; `envio_cartao.marcador_da_pausa`, campo
  `Envio Cartao Secullum.pausa_enviada`). O RH apaga a PAUSA15 e lança +00:15 no Ajuste. Sem lista, conferência
  nem trava no fechamento.
- Testes: pytest `test_edicao_cartao` 18 (3 novos); Frappe `test_envio_cartao` com 2 novos (rodar quando o
  container voltar).

## Nada de "pausa/intervalo pago" no Secullum nem no WhatsApp do colaborador (13/11/2026, pedido do RH)

- Textos de origem neutros: motivo do intervalo do horista ("Intervalo não marcado — lançado pelo RH"), motivo do
  T-P3 ("Intervalo de 15 min incluído no cartão ponto") e o nome completo da PAUSA15 ("PAUSA 15 MINUTOS").
- Trava geral `engine/texto_externo.py`: o motivo que vai ao Secullum vira "Intervalo incluído no cartão ponto" se
  falar de pausa/intervalo pago, remunerado, indenizado ou "liberalidade" (`edicao_cartao.operacoes`); a mensagem
  de WhatsApp ao colaborador/prestador com esse texto fica Barrada (`whatsapp.enviar`), mesmo no envio manual.
- **Pendência do RH no Secullum:** renomear a justificativa PAUSA15 (nome completo criado no T-P1 como "PAUSA PAGA
  LIBERALIDADE") e conferir o motivo das batidas 10:23/10:38 do teste T-P3 (31/10).
- Testes: pytest 1550 (16 novos em `test_texto_externo`). Frappe pendente (containers desligados).

## Pacote de instalação no servidor Linux e botão de atualizar (13/11/2026, pedido do RH)

- Servidor limpo pelo RH (fica só o Evolution; removidos secullum10, Smartfit análise/Metabase, gmm-flask, redis e
  nginx do sistema, com backup em `~/backup_remocao`). Memória: 3,7 GB → instalação **enxuta**.
- `.github/workflows/imagem.yml`: tag `v...` → imagem (frappe_docker `images/custom`, Frappe/ERPNext/HRMS
  version-16, Python 3.14, Node 24, app na tag) em `ghcr.io/admsmartfit/rh:<tag>`.
- `deploy/`: `docker-compose.yml` enxuto (db 384M de buffer, 2 workers gunicorn, uma fila para tudo, limites de
  memória; porta 127.0.0.1:5020 para o túnel), `env.exemplo`, `instalar.sh` (site novo ou `--restaurar` o backup do
  computador de desenvolvimento, com a `encryption_key`), atualizador (`atualizar.sh` + systemd path/service:
  baixa, backup, troca, migra, confere; volta e restaura o banco se falhar; estado em `controle/estado.json`).
- Tela **Atualizacao do Sistema** (`utils/atualizacao.py`, `integrations/github/versoes.py`), guia do Nahel
  "Atualizar o sistema" e `docs/manual_instalacao_servidor.md`.
- Testes: pytest 1560 (versões do GitHub; integridade do guia). Frappe `utils/test_atualizacao.py` (5) pendente:
  containers desligados.
- **Pendências:** primeira montagem no GitHub (conferir o Actions verde e deixar o pacote público); o tema do Desk
  (swift_theme) não entra na imagem (não temos o endereço do repositório dele); o cliente de backup automático
  externo (cópia dos backups para fora do servidor) fica para depois.

## Tela Termos: atrasos no termo, aviso de atraso pelo WhatsApp, lista organizada (14/11/2026, pedido do RH)

- **Atraso sem pendência no termo:** atraso/saída antecipada abaixo do mínimo da pendência (15 min) entra no termo
  como **registro** (sem inconsistência; assinatura "Registro: ciente", nada muda no ponto). Fica de fora: hoje, dia
  com pendência de atraso e dia já registrado num termo. Entra no termo individual (tudo) e no lote com "todas" ou
  com o tipo "Atraso ou saída antecipada" escolhido. A Sugestão da semana continua só com pendências.
- **Aviso de atraso pelo WhatsApp** (botão na tela Termos): mensagem neutra com os dias (`MODELO_AVISO_ATRASO`,
  editável na tela), sem emitir termo, envio manual pelas travas do WhatsApp (interruptor, aceite, celular, ritmo),
  uma vez por dia por pessoa.
- **Tela:** Sugestão da semana em uma linha (nomes recolhidos), problemas em grupos (Batidas, Ausência, Horário,
  Intervalo), lista com ordenação (mais críticos = soma das severidades; mais problemas; nome A–Z, lembrada no
  navegador), coluna de gravidade, unidade sob o nome, total de atrasos por pessoa, mensagens recolhidas.
- Testes: pytest 1561; Frappe `test_termo_ocorrencias` (15), `test_dia_seguinte` (16), `test_monitoramento_horistas`
  (17) OK; `yarn lint` e `yarn build` OK. e2e não rodado.

## Retirada do planejador de escalas (18/11/2026, pedido do RH)

- **Saiu:** a aba Planejador do painel (Montar escala, Modelo da rede, Propostas, Comparador), o painel de consulta
  na tela Escalas, os atalhos do workspace, `engine/planejador/`, `otimizacao/` (CP-SAT) e a dependência OR-Tools,
  `apuracao/planejador.py`, `planejamento_escala.py`, `modelo_rede.py`, a impressão `planejamento_escala.html`,
  o patch `modelo_smart` e os testes. Os DocTypes Simulacao de Escala, Planejamento de Escala, Modelo de Escala da
  Rede e Vaga do Modelo de Escala **e os dados** são apagados pelo patch `remover_planejador` (backup antes).
- **Ficou:** regime de jornada com vigência (EC 141/2026), tela Escalas, cobertura de faltas. O horário de
  funcionamento das "Horas sem ninguém" passou para `engine/escala_cobertura.FUNCIONAMENTO` (mesmos valores).
- Próximo: quadro de tarefas (docs/PRD-quadro-tarefas.md), aguardando a confirmação do resumo diário.
- Backup local antes: `ponto.localhost/private/backups/20261118_112606-*`. Migrado `ponto.localhost` e
  `testes.localhost` (0 DocTypes/tabelas restantes).
- Testes: pytest 1509 (cobertura 97,7%); ruff OK; Frappe `test_acesso` (4), `test_cockpit_escala` (17),
  `test_cobertura` (14) OK; `yarn lint` e `yarn build` OK. e2e não rodado (`foco.spec` ajustado ao menu).

## Quadro de tarefas no painel (18/11/2026, pedido do RH; docs/PRD-quadro-tarefas.md)

- **Tela /ponto/tarefas:**
  - 4 colunas fixas (A fazer, Fazendo, Aguardando, Feito) e filtros Minhas/Todas/Atrasadas, unidade, origem,
    prioridade e busca;
  - arrastar ou "Mover para…"; "+ Nova tarefa" com atalhos (`@nome`, `!urgente`, prazo no fim) e prévia do que foi
    entendido;
  - painel lateral do cartão: prazo, para quem (pessoa, RH, gestores da unidade, alguém da equipe), checklist,
    anexos, comentários com @menção e histórico;
  - "Pegar para mim" nos cartões de grupo;
  - atualiza sozinho a cada minuto.
- **Sem poluição:**
  - automáticos iguais viram pilha;
  - "Ocultar até…", "Silenciar este tipo" (1/7/30 dias, só para quem silenciou) e "Não mostrar mais" (com motivo);
  - botão "Ocultos".
- **Avisos:**
  - sininho no topo do painel e número no menu;
  - atalho "Minhas tarefas" no Cockpit;
  - Urgente sai também pelo WhatsApp;
  - atraso de 2 dias úteis avisa o RH uma vez;
  - resumo da manhã (8h, seg-sáb) só para quem escolheu WhatsApp ou E-mail.
- **Equipe sem acesso:** WhatsApp só com aceite, com link pessoal `/ponto/minha-tarefa` (Feito / Não consigo +
  recado); sem aceite, o cartão avisa "avise pessoalmente".
- **Cartões automáticos** (Configuracao Tarefas, todos desligados):
  - Tarefa Secullum aberta;
  - fechamento de ponto bloqueado (`FechamentodePonto.bloqueios()`, extraído do `before_submit`);
  - inconsistência Alta parada há N dias úteis (um cartão por colaborador, para os gestores da unidade).
  - Fecham sozinhos quando o caso se resolve.
- **Cadastros:** Cartao de Tarefa (+ Item de Checklist de Tarefa), Tarefa Oculta, Preferencia de Tarefas,
  Configuracao Tarefas. Jobs: `tarefas_auto.sincronizar` e `tarefas.avisar_atrasos` (hora em hora),
  `tarefas.resumo_da_manha` (8h seg-sáb), `limpar_ocultacoes_vencidas` (diário). Guia do Nahel `quadro-tarefas`.
- **Pendências:**
  - ligar as automações na operação, uma por vez;
  - cada pessoa escolher o canal do resumo;
  - rodar o e2e (`foco.spec` ajustado ao menu novo).

## Banco de Talentos v2 — BT-E1, regra pura (20/11/2026; docs/PRD-banco-talentos-v2.md)

- **PRD v3** aprovado pelo RH em 20/11/2026:
  - mantidas a Informal (só administrador) e a CLT Intermitente;
  - valores fixos por cargo, sem vigência;
  - hora-aula cheia sem ponto, com acréscimos da CLT editáveis por cargo: noturno 20% das 22h às 5h, domingo e
    feriado em dobro;
  - diária negociada, sem acréscimo;
  - Google Meet pela conta Google da empresa;
  - triagem só com o contrato até o serviço existir.
- `engine/talentos.py` com 16 testes (99% de cobertura):
  - funil pelos fatos (dupla aprovação, suspenso) e triagem ("Não consultado" nunca reprova);
  - 90 dias do recusado;
  - erros por passo do wizard e do "completar cadastro";
  - disponibilidade x horário da vaga;
  - estrelas, média e nota mínima 3,5 com justificativa;
  - modalidade bloqueada por cargo e restrita;
  - valor do plantão (hora-aula por minuto com acréscimos; feriado e domingo não somam entre si);
  - textos neutros.
- Pytest completo: 1555 passaram, cobertura 97,8%. Ruff OK.
- Próximas: BT-E2 a BT-E8. Precisam do ambiente Docker, que está parado desde 18/11.

## Banco de Talentos v2 — BT-E2 a BT-E8 (22/11/2026; docs/PRD-banco-talentos-v2.md)

- **Cadastro:**
  - wizard de 3 passos no `/ponto/talentos` (CREF e modalidades de aula só para cargo com
    `talentos_pede_cref`; turnos e Plantão Total);
  - CNPJ e conta saem do cadastro inicial e vão para `/ponto/talentos-completar` (só PJ; CTPS em PDF quando o cargo
    pede);
  - recusado só volta depois de 90 dias.
- **Funil** (aba Funil no painel Banco de Talentos): Triagem → Entrevista → Validação → Banco Ativo, pelos fatos
  (`sincronizar_etapa`). Gaveta do candidato com tela dividida.
- **Triagem:** manual pelo RH (`liberar_triagem`); automática só com o contrato e o mock
  (`integrations/triagem/`, `apuracao/triagem.py`, desligada) e revalidação diária do Banco Ativo vencido.
- **Entrevista** (`apuracao/entrevistas.py`, `/ponto/entrevista`):
  - 2 a 6 horários, escolha ou contraproposta;
  - evento com Google Meet na agenda Google da empresa (Configuracao Banco de Talentos);
  - lembrete 2 h antes e "não compareceu";
  - scorecard (checklist + 4 critérios) com nota mínima 3,5 ou justificativa.
- **Dupla aprovação:**
  - gerente (`entrevistas.avaliar`) + RH (`definir_modalidade`, `aprovar_rh`);
  - a aprovação simples (`aprovar`) saiu.
- **Modalidades** (`Modalidade de Contratacao`, patch `talentos_v2`):
  - CLT Horista, CLT Mensalista 5x2, CLT Intermitente, PJ ME, MEI (bloqueado para professor) e Informal (restrita ao
    administrador, inclusive no relatório);
  - valor por cargo: hora-aula (+ domingo, feriado e noturno) ou diária.
- **Cobertura:**
  - a cascata e o novo "Convidar" filtram por cargo e modalidade (CLT fora);
  - hora-aula só em horas cheias;
  - valor fixado no aceite (sem ponto);
  - estrelas no plantão (média no talento);
  - relatório a pagar com a modalidade.
- **CLT:** ficha de admissão em PDF para cadastrar no Secullum; o hook `Employee.after_insert` liga o funcionário ao
  talento pelo CPF (campo `funcionario`).
- **Testes:**
  - pytest 1573 (cobertura 97,8%) e ruff OK;
  - Frappe `test_talentos_v2` (8), `test_cobertura` (14), `test_tarefas` (11), `test_nahel` (7),
    `test_fechamento` (16) e `test_acesso` (4) OK;
  - `yarn lint` e `yarn build` OK; migração de `ponto.localhost` e `testes.localhost` OK;
  - e2e não rodado.
- **Pendências do RH:**
  - informar os valores por cargo em cada modalidade;
  - marcar nos cargos "Pede CREF" e "Pede CTPS";
  - ligar a agenda Google (Google Settings + Google Calendar) e escolhê-la na Configuração Banco de Talentos;
  - escolher o serviço de triagem.

## Secullum sem justificativas novas; licenças como afastamento; Ajuste parcial (27/11/2026)

Pedido do RH: apagar as justificativas que o programa criou no Secullum. A empresa usa o Cadastro de afastamento
(que abona o dia inteiro) para atestado, férias e licenças, e o Ajuste parcial para o comparecimento ao médico.

- **No Secullum real:**
  - lidas as 63 justificativas: 23 originais (Id 1 a 23) e 40 criadas pelo programa;
  - antes de apagar, conferido que nenhuma das 40 estava em cartão (setembro a dezembro) nem em afastamento;
  - as 40 foram apagadas (DELETE `Justificativas?descricao=`, uma primeiro e conferida); as 23 originais estão
    intactas;
  - continuam com "Ajuste" ligado em FALECIM, L-GALA e L-PATER e com as opções de folga em FOLGA, mudanças que o
    programa fez em 04/11 (o RH decidiu manter, 27/11/2026).
- **Programa:**
  - nunca cria nem altera justificativa: `JUSTIFICATIVA_CADASTRO`, `JUSTIFICATIVA_DIA` e `HORISTA` em `DESATIVADOS`;
    saíram `salvar_justificativa`, `preparar_justificativas`, `preparar_horistas` (job das 6h20), AT/FT, PAUSA15 e os
    casos T-J1-3, T-Q1-6, T-M1, T-L1 e T-P1-3;
  - toda Leave Application aprovada vai como afastamento, de 1 dia ou mais, com a justificativa que já existe
    (`LICENCAS`; a licença do Atestado Medico sempre ATESTAD; licenças legais curtas com LICENÇA; sem linha, não vai);
  - caso novo T-A3 (atestado de 1 dia), obrigatório para ligar Afastamentos;
  - Tarefa Secullum de **Ajuste parcial** (`ingestion/ajuste_parcial.py`): Tratamento "Abono parcial" aprovado e a pausa
    paga do dia (+00:15). Bloqueia o fechamento só da empresa do colaborador, e "Marquei como feita" relê a coluna
    Ajuste. Cancelado antes do lançamento → Dispensada; depois → tarefa de retirar;
  - patch `sem_justificativas_secullum`: travas retiradas em Bloqueado e envios desses tipos na fila cancelados.
- **Testes:** pytest 1563 (engine 99%) e ruff OK; Frappe `test_sincronizacao_secullum` (15), `test_envio_cartao`
  (11), `test_fechamento` (16), `test_tarefas` (11) e `test_importacao_secullum` (31) OK; migração de
  `testes.localhost` OK (o site `ponto.localhost` não foi migrado).

## RPA do autônomo (27/11/2026; docs/PRD-rpa-autonomos.md)

PRD aprovado pelo RH com as decisões D-1 a D-10 e implementado:

- **Regra pura `engine/rpa.py`:** quem gera RPA (só Informal), tabela fiscal e o que falta, INSS 11% com teto e
  outros vínculos (competência = mês do serviço), ISS (5% padrão, isento com inscrição no município), IRRF pelo mês do
  pagamento com dependentes, desconto simplificado e redução da Lei 15.270/2025, ajuste do RPA anterior, aviso de
  habitualidade (8 RPAs ou 20 plantões em 90 dias), lembrete e exportação por CPF. 20 testes, 100%.
- **Frappe `apuracao/rpa.py`:**
  - consolidar (um RPA por prestador, empresa e mês), programar (líquido do PIX) e baixar (número, PDF, dossiê);
  - e-mail ao prestador e dossiê ao administrador e ao RH; WhatsApp com o link `/ponto/recibo` (confirmação
    opcional, um lembrete em 3 dias);
  - cancelar, estornar e exportar o mês (XLSX com três abas e CSV com ponto e vírgula);
  - a diferença do IRRF na baixa vai para o próximo RPA.
- **DocTypes:** Recibo de Pagamento Autonomo (+ Plantao do RPA), Tabela Fiscal Autonomo (+ Faixa IRRF Autonomo; só o
  System Manager edita), Aliquota ISS Municipio, Declaracao Outros Vinculos e Exportacao RPA. Papel novo "Financeiro
  RPA", que usa o Desk (botões no formulário do RPA).
- **Campos novos:**
  - no prestador (permlevel 2): nascimento, NIS, endereço, dependentes e inscrição municipal;
  - no plantão: rpa e anexo da NFS-e;
  - na oferta de cobertura: IP e aparelho do aceite;
  - CBO no cargo e % do INSS da empresa na Company.
- **Regras e telas:**
  - o "pago" do Informal só pela baixa do RPA; o de ME/MEI só com a NFS-e anexada;
  - modalidade Informal visível para RH e financeiro;
  - aba **Pagamentos** no Banco de Talentos (RH);
  - cartão automático "tabela fiscal faltando" no quadro de tarefas (ligado pelo patch `rpa_inicial`, que cria a
    tabela de 2026 com INSS 11% e ISS 5%);
  - guia do Nahel `talentos-rpa`.
- **Testes:**
  - pytest e ruff OK;
  - Frappe `test_rpa` (9), `test_talentos_v2` (8), `test_cobertura` (14), `test_tarefas` (11), `test_nahel` (7),
    `test_acesso` (4) e `test_sincronizacao_secullum` (15) OK;
  - `yarn lint` e `yarn build` OK; migração de `testes.localhost` OK (`ponto.localhost` não migrado); e2e não rodado.
- **Pendências:**
  - o administrador cadastra o teto do INSS e a tabela do IR quando a contabilidade mandar (até lá o RPA fica em
    Prévia);
  - D-8 (cada CNPJ como fonte) a confirmar com a contabilidade;
  - cadastrar o CBO nos cargos e a data de nascimento dos autônomos.

## Simulador de funcionário e cartão ponto no formato do Secullum (28/11/2026; docs/PRD-simulador-funcionario.md)

- **Pedido:** o administrador quer testar o sistema "como funcionário" por uma semana, do aceite do WhatsApp à
  demissão, com o tempo acelerado e poucas mensagens, e ver o cartão ponto no formato do Secullum.
- **Simulador** (`Simulacao de Funcionario`, só System Manager):
  - cria a EMPRESA SIMULADA (TESTE) (`Company.simulacao`), a CCT, o perfil de 44h e o colaborador, com CPF e
    nascimento fictícios;
  - a cada avanço (botão ou cron de 5 min, padrão a cada 60 min), um dia do roteiro: batida, atraso compensado, hora
    extra acima do limite com noturno, batida esquecida (D+1 na hora), intervalo curto, falta com atestado, saída
    antecipada e domingo;
  - o avanço automático espera o aceite; no fim vêm o termo de ocorrências, a demissão e o PDF.
- **Isolamento** (`configuracao_ponto/simulacao.py`): a empresa simulada nunca vai ao Secullum; o WhatsApp dela sai
  como Ligado, sem mexer no interruptor geral e ainda exigindo o aceite.
- **Cartão ponto no formato do Secullum** (`engine/cartao_secullum.py`, `reports/cartao_secullum.py`): pares
  Entrada/Saída, Normais, Faltas, Atraso, extras por percentual, noturno, banco e ocorrências (FALTA, ATESTAD, DSR...).
- **Atualizador do servidor:** reinicia o `frontend` depois do backend. O nginx guardava o endereço antigo do backend e
  dava 502 depois da atualização de 27/11; a seção Problemas do manual ganhou o caso.
- **Guia do Nahel:** `simulador-funcionario`.
- **Testes:**
  - pytest 1618 (cobertura 98%) e ruff OK;
  - Frappe `test_simulador` (4), `test_dia_seguinte` (16), `test_whatsapp_envio` (13),
    `test_sincronizacao_secullum` (15), `test_envio_cartao` (11), `test_nahel` (7) e `test_termo_ocorrencias` (15) OK;
  - a semana inteira simulada em `testes.localhost`, com o PDF conferido.
- **Pendências:** `ponto.localhost` não migrado; e2e não rodado; o teste real com o celular será feito pelo
  administrador no servidor.

## Aprovações pendentes no quadro de tarefas (30/11/2026, pedido do administrador)

- **Problema relatado:** a resposta do colaborador simulado esperando aprovação não aparecia nas tarefas do
  administrador. O quadro não tinha cartão automático para aprovação.
- **Feito:**
  - fonte nova `aprovacao_pendente` (`tarefas_auto._aprovacoes`): um cartão por Resposta WhatsApp Ponto aguardando
    aprovação (gestores da unidade ou RH, prioridade Alta) e um por colaborador e dia com Tratamento de Ponto em
    rascunho (RH);
  - fecha sozinho quando aprovado, recusado ou apagado;
  - o cartão nasce na hora (fila curta depois da resposta, da aprovação e do tratamento), além do job de hora em hora;
  - liga/desliga na Configuracao Tarefas, ligado pelo patch `aprovacoes_no_quadro`.
- **Simulador:** a empresa simulada ganhou a Holiday List Assignment. Sem ela, o atestado era recusado.
- **Testes:** Frappe `test_tarefas` (12), `test_simulador` (4), `test_dia_seguinte` (16), `test_cartao_ponto` (14),
  `test_lancamentos` (9) e `test_termo_ocorrencias` (15) OK; pytest 1618 OK.
- **Em andamento:** os roteiros completos do simulador (PRD-simulador-funcionario.md, seção 6).

## Simulador: roteiros completos (30/11/2026; PRD-simulador-funcionario.md, seção 6)

- **Pedido do administrador:** "preciso de roteiros completos, não exclua nada". Também relatou que, na semana de
  teste, só uma mensagem chegou.
- **Causa da mensagem única:** o D+1 só avisa os tipos com regra ativa, e no sistema só a batida esquecida tem regra
  ativa. Na empresa simulada, os tipos sem regra ativa usam o texto padrão, e só o colaborador recebe.
- **Roteiros (8):** `semana`, `mes`, `horista`, `escala`, `estagiario`, `professor`, `comunicacao` e `ausencias`.
  Juntos cobrem todas as tarefas e ações do catálogo (há teste).
- **Frappe:**
  - uma empresa por simulação, com o administrador como gestor da unidade;
  - dias normais entre os passos;
  - ações do sistema só para o colaborador simulado (`escalonar` e `cobrar_pendentes` ganharam `employee`);
  - conferência de cada tarefa e o botão "Marquei como feita";
  - auditoria de horários e envio de horário ao Secullum ignoram a simulação.
- **Testes:**
  - pytest do engine (roteiros, datas, catálogo completo);
  - Frappe `test_simulador` (9), que roda os 8 roteiros de ponta a ponta sem erro.
- **Também:**
  - a vaga de cobertura do roteiro de escala abre para daqui a 3 dias, por causa da regra das 48h; fora do horário
    das ofertas (5h-22h), o histórico avisa que elas saem no tick;
  - testes com data fixa que quebraram com o calendário: `test_jornada_assinatura` (prazo de assinatura) e
    `test_dia_seguinte` (a fila mostra 200 por vez, o teste filtra pelo dia).
- **Testes Frappe OK:** `test_simulador` (9), `test_dia_seguinte` (16), `test_termo_ocorrencias` (15),
  `test_jornada_assinatura` (9), `test_tarefas` (12), `test_nahel` (7), `test_whatsapp_envio` (13) e
  `test_sincronizacao_secullum` (15).

## Quadro de tarefas: resumos por unidade (01/12/2026, pedido do administrador)

- **Pedido:** termos aguardando assinatura precisam de cartão; tudo o que está aguardando alguém deve aparecer no
  quadro, mas sem poluir.
- **Feito:**
  - um cartão por assunto e unidade, com a contagem no título e os mais antigos na descrição (`engine/tarefas.RESUMOS`,
    `tarefas_auto.CONSULTAS` e `garantir_resumo`);
  - "A fazer": aprovações (agora resumo, eram 88 cartões no site de testes), licenças aguardando o RH, envio manual
    do WhatsApp, indisponibilidades, candidatos e RPAs;
  - "Aguardando" (sem sininho): termos e horários sem assinatura, convites e vagas abertos, avisos sem resposta e
    plantões a confirmar;
  - dois liga/desliga novos na Configuração Tarefas, ligados pelo patch `resumos_no_quadro`.
- **Resultado no site de testes:** 10 cartões automáticos no total.
- **Testes:** pytest (resumo, catálogo) e Frappe `test_tarefas` (13) OK.

## Avisos de WhatsApp e resposta sem alterar batida (01/12/2026, pedido do administrador)

- Pelo link o colaborador não inclui nem tira batida (resposta do D+1 e termo pelo celular): explica, marca "Não
  reconheço" ou manda a foto da declaração de comparecimento (Abono parcial: gestor aprova e RH confirma, em
  qualquer ordem; sem gestor na unidade, o RH basta). Fila e quadro de tarefas mostram quem falta validar.
- Parecer jurídico/DP dos avisos: padrão único só com o fato + `comunicacao.LINK_PESSOAL`; saíram "serão pagas",
  "siga a jornada", "justificar", "Notei" e "gerente" (teste com `PALAVRAS_PROIBIDAS`); textos antigos de batida
  esquecida/falta saíram do catálogo (as regras já eram do D+1); um campo de explicação só na resposta.
- "Abrir a origem" das aprovações abre a aba do WhatsApp; a aba "Aguardando aprovação" mostra todos os meses.
- Testes: engine 1407; Frappe dia_seguinte 15, termo 15, whatsapp_envio 13, tarefas 13, simulador 9.
- Pendências: aviso de atraso manual (tela Termos) ainda pode sair no mesmo dia do D+1 de atraso; a foto da
  declaração é arquivo privado visível a quem vê a resposta (não está no nível de saúde, para o gestor aprovar).

## Simulador: roteiro "Completo" e lista de roteiros clara (01/12/2026, pedido do administrador)

- Roteiro `completo` (`engine/simulador.COMPLETO`, montado por `_juntar`): o mês do mensalista + os dias da semana
  e da comunicação nos dias livres, 27 passos. Horista, estagiário, professor, escala e ausências longas continuam
  nos roteiros próprios (outros contratos).
- Formulário: o campo Roteiro mostra nome e número de passos, o resumo do escolhido e fica travado depois de iniciar.
- Testes: engine 1409; Frappe test_simulador 10.

## Telas da resposta por caso (02/12/2026, análise do administrador "PRD - Telas dinâmicas via WhatsApp")

- `engine/telas_resposta.py`: tela por ocorrência (duplicada, esquecida, atraso, hora extra, falta, intervalo,
  interjornada, genérica), rótulos pelo pareamento ("Duplicada?" não empurra as outras), opções e validação
  (`montar_pedido`) e a medida preventiva sugerida (orientação → advertência; nunca aplicada).
- `/ponto/resposta` monta a tela do caso; `responder` grava tela/opção/pedido e cria os tratamentos aguardando
  aprovação; a fila mostra original × pedido, documento e a sugestão; a recusa pode lançar o horário comprovado e
  avisa o colaborador pelo WhatsApp.
- Decisões: AEJ e espelho oficial ficam no Secullum; nenhum espelho é enviado ao colaborador; mantidas a pendência
  de atraso só acima de 15 min e a folga de 5 min no intervalo.
- Testes: engine 1419; Frappe dia_seguinte (novos: batida esquecida, recusa com comprovado, declaração, falta com
  atestado), termo 15, tarefas 13, simulador 10; painel lint e build.
- Pendência: `test_filtros_barram_e_registram_o_motivo` falha no site de testes por dados acumulados (já falhava
  antes desta etapa).

## Segurança do trabalho no quadro de tarefas (02/12/2026, pedido do administrador)

- Resumo `seguranca_pendente` (A fazer, RH, Alta, por unidade): ASO admissional não registrado (admitidos há até
  90 dias) e alertas abertos de EPI/uniforme, ASO vencido e treinamento vencido (`tarefas_auto._seguranca`). O gestor
  da unidade vê o cartão (não depende dele) e pode cobrar pelos comentários; o administrador vê tudo.
- Testes: test_tarefas 14; engine 1419.
- 02/12/2026: o "Não reconheço" saiu de todas as telas; no lugar, a opção "Outro" (texto obrigatório com o que a
  pessoa pede) vai "Para o RH" (`telas_resposta.OUTRO`). Testes: engine 1420; dia_seguinte 16 de 17 (a falha é a
  antiga `test_filtros_barram_e_registram_o_motivo`, por dados acumulados no site de testes).

## Aprovar, recusar e pedir detalhes no cartão da tarefa (02/12/2026, pedido do administrador)

- `apuracao/aprovacoes.py` (pendentes, aprovar_tratamento, aprovar_resposta, recusar, pedir_detalhes): o pedido da
  resposta do WhatsApp é decidido pela resposta inteira; batida do relógio devolve `precisa_confirmar` (a tela
  pergunta duas vezes) — a aba "Aguardando aprovação" falhava por não confirmar. Recusa com motivo avisa quem pediu.
- `AprovacoesPendentes.vue` no balão do cartão "Aprovações pendentes" (`PainelTarefa.vue`).
- Falta por motivo pessoal: o recado é opcional e o texto é leve (privacidade).
- Testes: engine 1420; test_dia_seguinte (novo teste de aprovação pelo quadro); test_tarefas 14; lint e build.

## Simulação e aceite mais simples (02/12/2026, pedido do administrador)

- Participante da simulação: CPF 111.222.333-44 (`simulador.CPF_SIMULACAO`, aceito só na empresa de simulação) e
  nascimento 01/01/2001.
- Empresas de simulação sem simulação em andamento somem das listas de unidades (`simulacao.encerradas`).
- WhatsApp do dia seguinte: "Descartar todas" na conferência (`dia_seguinte.descartar_todas`, categoria Outro).
- Aceite: um botão salva o contato e abre o WhatsApp com a mensagem pronta (o Enviar continua com a pessoa).
- Testes: simulador 10, tarefas 14, aceite 7, engine 1420; lint e build.

## ASO e uniforme resolvidos no cartão (02/12/2026, pedido do administrador)

- `seguranca_trabalho/rapido.py` (pendentes, registrar_aso, registrar_entrega): no balão do cartão "Segurança do
  trabalho pendente" (`SegurancaPendente.vue`) o RH registra o ASO admissional (data e resultado) e a entrega dos
  itens que faltam; o alerta é conferido de novo e o cartão recontado (some ao zerar).
- Testes: test_tarefas 15; engine 1420; lint e build.

## Celular, Gantt da semana e "Solicitação inválida" (02/12/2026, pedido do administrador)

- Páginas sem login (resposta, termo, aceite): token CSRF velho (o navegador entrou/saiu do sistema depois de abrir a
  página) dava "Solicitação inválida"; agora pegam um token novo (`utils/sem_login.csrf`) e tentam de novo uma vez.
- Escalas: botão "Ocupação da semana" abre o Gantt (`GanttSemana.vue` → `cockpit_escala.semana`, regra pura em
  `engine/escala_gantt.py`): dia a dia, uma linha por pessoa, ocupação por hora, semana anterior/próxima.
- Celular: menu em faixa que rola para o lado, filtros recolhidos atrás do botão "Filtros", margens menores.
- Testes: engine 1423; test_cockpit_escala (Gantt); lint e build.
- 02/12/2026 (celular, parte 2): Cartão ponto vira lista dia a dia no celular (batidas, totais, situação, botão das
  pendências; edição só no computador); botões com 44px de toque no celular (Tarefas, aprovações, fila do WhatsApp,
  ASO/uniforme); abas da central rolam para o lado; tabela do Colaborador rola para o lado. Cockpit já empilhava.
  Lint e build ok (sem teste em aparelho).


## 03/12/2026 — termo só ciência, código de 4 dígitos e dia não reconhecido no quadro

- Termo pelo celular: só ciência. Cada dia mostra a data, a ocorrência e o que o colaborador informou pelo link
  (pedido da tela do caso e recado); a observação vai ao RH. O servidor ignora respostas por dia vindas do colaborador.
- Código do WhatsApp (resposta D+1, termo, assinatura de horário): 4 dígitos, 15 min, trava em 5 erros.
- "Não reconhece" num termo (gestor/papel) vira o cartão do RH "Dias não reconhecidos no termo" por unidade.
- Simulador: a tarefa do passo "Prazo do termo" virou "assinar com observação".
- Termo de ciência (pedido de 03/12/2026, simulação): o termo emitido com as ocorrências escolhidas não trazia o
  que o colaborador já tinha informado pelo link. Agora sempre traz (coluna "O que o(a) empregado(a) informou"); o
  PDF virou "Termo de ciência de ocorrências de ponto", sem as colunas De acordo/Horário correto/Não reconheço, sem
  pedir horário no texto e com o aviso de termo repetido (Nº termo nos últimos N dias).
- Página do aceite (/ponto/whatsapp): sem o "WhatsApp da empresa (chip da Evolution)" na Configuração Apuração o
  botão não aparece; agora a página diz que o número não foi cadastrado e pede para avisar o RH.


## 03/12/2026 — Conferência da folha com o eSocial (A1, só leitura)

- Parecer sobre o "Auditor de Conformidade Contábil e eSocial": vale em versão enxuta e só de leitura
  (docs/PRD-conferencia-folha-esocial.md). Cliente eSocial puro, busca idempotente sem CID, conferência com 15 regras,
  divergências com justificativa que persiste, resumo no quadro de tarefas, tela `/ponto/conferencia-folha`, planilha
  para o contador e guia do Nahel.
- Pendências: conferir os endereços dos webservices na primeira busca em Produção restrita; preencher o
  "Código na folha" dos componentes igual ao da contabilidade.

## 04/12/2026 — Ajustes do painel, aceite do WhatsApp e e-mail à contabilidade

- Menu agrupado (Cockpit · Ponto ▾ · Escalas · Tarefas · Pessoas ▾ · conta ▾ com tema e Desk); no celular, botão
  "Menu". Tema Automático/Claro/Escuro guardado no navegador. Tarefas e Conferência eSocial sem os filtros de cima.
- Aceite do WhatsApp (texto v2): destaque de que o número só envia e ninguém lê as respostas.
- Banco de Talentos: explicação em balão; QR Code com imprimir cartaz, salvar em PDF e baixar só o QR.
- Conferência eSocial: todas as empresas juntas (empresa em cada pessoa), "Conferir agora" para todas, lançamentos por
  colaborador (ponto × eSocial), "Sem dados do eSocial" quando nada foi baixado (o erro da busca fica visível) e
  e-mail formal à contabilidade com motivo provável escolhido, texto editável e faixa "Sistema Automático RH".
- Pendência: o e-mail precisa da conta de saída (Email Account "Default Outgoing").
- Conferência eSocial (04/12/2026, tarde): cada achado de admissão/desligamento diz de onde vem cada data ("Falta o
  evento" × "Data diferente", o que veio do eSocial para o CPF); CPF cuja consulta ao eSocial falhou vira o aviso
  `CONC-SEM-CONSULTA` em vez de acusar falta de evento; a chave da justificativa passou a ser um resumo (hash) da
  descrição (justificativas feitas antes desta versão precisam ser refeitas).
- Conferência eSocial segue as regras oficiais do download (04/12/2026, noite): as 11 falhas da PRAIA eram o eSocial
  recusando (dia 1 a 7 bloqueado, janela de 365 dias > 31, limite de 10 acessos/dia). A busca virou planejada por CPF e
  janela, em sequência, com o limite diário; quem falta consultar fica "Consulta em andamento" em vez de aviso.
  Limitação: sem a consulta do empregador, CPF que está no eSocial e não no programa não é descoberto (CONC-SEM-CADASTRO
  só com eventos já baixados).
- Teto de 3 acessos por dia por empresa (configurável) e importação do arquivo baixado no portal do eSocial, com
  manual passo a passo e link (04/12/2026). Pendência: conferir a importação com um ZIP real do portal (o formato foi
  feito pelo manual; o usuário ainda não tem o arquivo).

## Gantt da semana: semana inteira e horas sem ninguém em vermelho (07/12/2026, pedido do administrador)

- "Ocupação da semana" (Escalas) mostra os sete dias numa página com rolagem (fonte menor, régua de horas fixa no
  topo de cada dia) em vez de um dia por aba.
- Faixa sem ninguém trabalhando, dentro do horário de funcionamento (mesma regra das "Horas sem ninguém",
  `escala_cobertura`; pausa de quem volta não é furo), vira uma linha vermelha na linha de quem saiu antes do
  buraco, até a chegada do próximo; na abertura, na linha de quem chega; dia sem ninguém, linha "Ninguém escalado".
  Regra pura em `engine/escala_gantt.sem_ninguem`; `cockpit_escala.semana` devolve `sem_ninguem` por pessoa e por dia.
- Testes: engine 1711; test_cockpit_escala (18 OK); lint e build.

## Horário de funcionamento por empresa (07/12/2026, pedido do administrador)

- A escola abre 07h-19h de segunda a sexta e fecha no fim de semana e no feriado (exceto eventos); as academias seguem
  o padrão (seg-sex 05h-23h, sáb 08h-17h, dom 08h-14h). Campos novos na Company, seção "Horário de funcionamento":
  `funcionamento_semana`, `_sabado`, `_domingo`, `_feriado` ("07:00-19:00", "Fechado" ou vazio = padrão; feriado
  vazio segue o sábado). Regra pura em `engine/escala_cobertura` (`ler_faixa`, `tabela_da_empresa`,
  `erros_da_empresa`); leitura em `configuracao_ponto/funcionamento.py` (validação no Company.validate).
- Vale para as "Horas sem ninguém" da tela Escalas e para o Gantt (a régua cobre também o funcionamento, então a
  faixa vermelha da abertura não fica cortada).
- Patch `funcionamento_escola`: cria os campos e preenche a empresa com "ESCOLA" no nome (só se vazia). O patch não
  chama `sync_fixtures` (rodar duas vezes numa migração trava o Role Profile: DocumentLockedError).
- Testes: engine 1714; test_cockpit_escala 19 OK; Nahel.

## Sem WhatsApp do intervalo do horista e sem tarefas da Conferência eSocial (07/12/2026, pedido do administrador)

- Retirados o WhatsApp diário das 8h30 ao RH (`intervalo_horista.avisar_rh`, campo `whatsapp_rh_intervalo` sem uso)
  e a ação `lista_rh_horista` do simulador (que mandava a mesma lista ao celular do participante). No lugar, o resumo
  `intervalo_horista` no quadro de tarefas (A fazer, RH; dias ainda sem o intervalo lançado): a pendência é Média e
  não virava cartão pelas inconsistências Altas.
- A Conferência eSocial não cria mais o resumo `conferencia_folha`; o patch `tarefas_sem_conferencia_esocial`
  conclui os cartões abertos.

## Documentos do prontuário: modelos em Word, kits e PDF (15/12/2026, PRD v2 do administrador)

### Feito
- DocTypes Modelo de Documento, Kit de Documentos, Documento do Prontuario (+ filhas); campos "Dados para
  contratos" na Company e nacionalidade no Employee.
- Conversão .docx → HTML pura, parametrização das minutas, validador, catálogo e Jinja com sandbox.
- Emissão em lote (tudo ou nada), PDF privado com hash e snapshot, PDF único do lote, assinado, cancelamento.
- Tela `/ponto/modelos-documento` e a seção "Prontuário & Contratos" no Colaborador (só RH); resumo
  `experiencia_vencendo` no quadro (10 dias antes); guia do Nahel `documentos-prontuario`.
- As 6 minutas da recepção convertidas no site de operação: todas Válidas; kits experiência e indeterminado.

### Pendências
- Preencher "Dados para contratos" de cada empresa e estado civil/salário dos colaboradores.
- Aceite/assinatura pelo WhatsApp e documentos do prestador ficaram fora.

