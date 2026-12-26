# PRD — Banco de Talentos v3 (captação expressa, entrevista rápida, pagamentos em 1 passo)

Status: **implementado em 26/12/2026** (BT3-E1 a E7). Evolui o [PRD-banco-talentos-v2.md](PRD-banco-talentos-v2.md) e o
[PRD-rpa-autonomos.md](PRD-rpa-autonomos.md); o que não está aqui continua valendo como lá.

## 1. Problema
O funil v2 funcionava, mas tinha atrito em cada etapa: um wizard de 3 passos no QR Code (desistência), triagem manual
mesmo sem o serviço automático, entrevista que exigia 2 horários e o Meet, dados de pagamento pedidos de uma vez a todos
os tipos, cascata sem olhar o turno nem a aula, `window.prompt` nas telas e o pagamento em vários cliques.

## 2. Requisitos

### RF-01 — Captação expressa
Uma tela só em `/ponto/talentos`: nome, CPF e celular (com máscara), cargo (botões), número do CREF só se o cargo pede,
turnos opcionais e o aceite do termo (expansível). Código de **4 dígitos** (regra do projeto:
`utils/sem_login.gerar_codigo`), enviado automaticamente ao digitar o 4º. O resto do perfil é conferido na entrevista.

### RF-02 — Sem triagem automática, passa direto
Com `triagem_ligada = 0`, a confirmação do código já libera a triagem (`triagem_liberada`, motivo
`PASSAGEM_DIRETA`) e o candidato vai para a Entrevista.

### RF-03 — Entrevista pelo gerente
- **Modo A — entrevista rápida/já realizada** (`entrevistas.entrevista_rapida`): registra a Agenda como Realizada agora
  e avalia na mesma hora.
- **Modo B — vídeo**: de 1 a 6 horários (atalhos amanhã/depois de amanhã 9h, 14h, 19h); o Meet nasce na escolha.
- **Perfil** na gaveta: cargo, turnos/Plantão Total, CEP, bairro, e-mail; professor: CREF número + validade +
  modalidades de aula; modalidade sugerida; observações. Validação pura em `tl.erros_dados_entrevista_gerente`.
- Scorecard com "Marcar todos". Aprovado → o link "Complete seu cadastro" sai na hora (`mandar_link_completar`).

### RF-04 — Complemento pelo tipo da modalidade
`tl.erros_do_complemento(dados, tipo, pede_ctps, pede_foto_cref)`:
- **PJ** (ME/MEI): CNPJ, razão social e PIX/conta;
- **Autônomo** (RPA): PIX/conta, nascimento, endereço com cidade/UF, dependentes de IR e NIS opcional;
- **CLT**: nascimento, endereço, PIS e CTPS (quando o cargo pede);
- professor sem foto do CREF envia a foto aqui.
O RH aprova em 1 clique a partir do resumo da gaveta (sem mostrar conta nem PIX).

### RF-05 — Cascata e convocação rápida
- `cobertura.prestadores_da_vaga` usa `tl.ordenar_prestadores_elegiveis`: só quem atende o turno da vaga
  (`disponivel_no_turno`; cadastro sem turno = qualquer horário) e, se a vaga pede (`modalidade_aula`), a aula; ordem
  por estrelas dos plantões (senão da entrevista), depois quem fez menos plantões no mês. Contagem do mês numa consulta
  (`plantoes_no_mes_de`, GROUP BY).
- **Nova convocação rápida** (`cobertura.convocacao_rapida`): data, início e fim → cria a Vaga de Cobertura já no
  nível Banco de Talentos, marcada `so_banco_talentos` (a cascata não oferece aos internos), e manda a oferta ao
  talento escolhido pelas travas de sempre.

### RF-06 — Plantões sem prompt
Estrelas na linha, início/fim realizados na linha (quando bate ponto), "Confirmar realizado", "Faltou" e
"Confirmar selecionados" em lote.

### RF-07 — NFS-e do PJ e pagamento em 1 passo
- Página sem login `/ponto/nfse?t=` (`apuracao/nfse_pj.py`, `www/nfse`): token HMAC por prestador + empresa + mês,
  CSRF, limite por IP, faixa de teste. **Uma NFS-e** (número + PDF/XML) vale para todos os plantões realizados do mês.
- Aba Pagamentos dividida em **Autônomos (RPA)** — "Consolidar todos do mês" (`rpa.consolidar_mes`), "Pagar hoje"
  (programar + baixar hoje, com o líquido e a chave PIX copiável) e "Agendar data futura" — e **PJ e MEI** — por
  prestador, situação da NFS-e, "Pedir a NFS-e" (WhatsApp com o link, uma vez por mês), "Anexar NFS-e" e "Baixar
  pagamento" (só com a nota; `rpa.validar_plantao` confere).
- Mês do calendário (não a competência da folha).

### RF-08 — Telas
Três abas (Funil, Plantões, Pagamentos): a aba "Limite do mês" saiu; o contador X/6, "Liberar limite", "Documentos" e o
alerta do CREF ficam no cartão do Banco Ativo. `banco_talentos.lista` sem N+1. `window.prompt` trocado pelo
`DialogoTexto` na gaveta e nos plantões.

### Seção 5 — Talento em várias unidades (RH, 26/12/2026)
Um cadastro por pessoa. A unidade de origem é a do QR; o gerente marca na gaveta "Também atende as unidades" (qualquer
unidade, uma ou várias; no Banco Ativo só essa lista muda). O talento aparece no funil, na busca SOS e na cascata de
todas elas, e o convite exige que ele atenda a unidade da vaga. O QR de outra unidade com o mesmo CPF manda o código ao
celular já salvo e, confirmado, inclui a unidade sem recomeçar o funil. O limite de plantões do mês é da pessoa (soma
todas as unidades); o plantão, o RPA e a NFS-e continuam por empresa.

## 3. Fora do escopo
Emissão da NFS-e pelo programa; leitura de respostas do WhatsApp; transmissão ao eSocial (continua com a contabilidade).

## 4. Testes
Engine: `engine/tests/test_talentos.py` (captação, perfil, complemento por tipo, ordenação). Frappe:
`apuracao/test_talentos_v2.py` (funil v2 ajustado e os casos `test_v3_*`: passagem direta, entrevista rápida, cascata
por turno/aula/estrelas, convocação rápida só no Banco, NFS-e pelo link e baixa).
