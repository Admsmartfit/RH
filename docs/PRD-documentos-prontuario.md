# PRD — Modelos de documento, kits de admissão e documentos do prontuário (v2, 15/12/2026)

Resumo do PRD v2 aprovado pelo administrador, com as decisões tomadas na implementação.

## 1. Objetivo
Emitir os documentos da admissão (contrato de experiência ou por prazo indeterminado, regulamentos internos, anexos)
preenchidos com os dados do cadastro, em **PDF**, guardados no prontuário do colaborador sem possibilidade de
alteração, e avisar o RH antes do fim da experiência.

## 2. Decisões do administrador (15/12/2026)
- **Acesso:** só **RH Ponto** e **System Manager** (nem HR Manager/HR User, nem gestor).
- **Formato:** o RH envia o modelo em **Word (.docx)**; o programa converte para HTML (que pode ser editado na tela),
  e o modelo pode ser apagado e trocado por outro .docx. Os documentos gerados são sempre **PDF**.
- **Minutas reais** da recepção ficam só no banco de dados (e em `docs/modelos_recepcao/`, fora do git): o
  repositório é público.

## 3. Cadastros (módulo Apuracao)
- **Modelo de Documento** (código único, título, categoria, ativo, situação da validação, versão, .docx original,
  HTML, variáveis detectadas, marcas esquecidas, cargos e empresas onde se aplica, variáveis manuais).
- **Kit de Documentos** (código, título, cargo padrão, itens: ordem, modelo, obrigatório).
- **Documento do Prontuario** (DOC-PRT-.#####): colaborador, empresa, modelo e versão, kit e lote, vigência, quem e
  quando gerou, PDF privado, hash SHA-256, cópia dos dados usados (snapshot), situação Gerado → Assinado/Aceito, ou
  Cancelado com motivo. Nasce só pela emissão; é imutável (fora a situação e o cancelamento) e nunca é apagado.
- **Company** ganha a seção "Dados para contratos" (razão social, sede, sócio administrador e CPF, endereço da
  unidade, Cidade/UF, região de mobilidade); **Employee** ganha a nacionalidade.

## 4. Conversão e parametrização
- Regra pura em `engine/docx_html.py` (só biblioteca padrão: zip + XML, sem DOCTYPE/entidades, limites de tamanho):
  parágrafos, negrito/itálico/sublinhado, alinhamento, tabelas e numeração automática do Word.
- `engine/documento_prontuario.py`: troca dos espaços em branco das minutas (XXXX, `__/__/____`, `[endereço]`...)
  pelas variáveis, reconhecimento da categoria pelo título, kits da recepção.
- **Validador (lint):** modelo com marca esquecida ou variável fora do catálogo fica **Inválido** e não pode ser
  ativado; variável manual desconhecida = aviso.

## 5. Campos do Word (modelo do RH, 15/12/2026)
O RH escreve no .docx os campos entre chaves (`docs/modelos_recepcao`): empresa_nome, empresa_cnpj, empresa_endereco,
empresa_socio, socio_cpf, nome_funcionario, cpf_funcionario, endereco_func, estado_civil, salario, salario_extenso,
data_admissao, inicio_experiencia, fim_experiencia, experiencia_dias, data_hoje, auxilio_alimentacao (e outros da
lista "Campos do Word" no editor). Com esses campos, o texto fixo do RH é mantido como está.

## 5.1 Catálogo de variáveis
`empresa.*`, `unidade.*`, `colaborador.*`, `jornada.*`, `contrato.*`, `documento.*` e `manual.*` (perguntadas na
emissão, ex.: modalidade e valor do auxílio). Filtros: `moeda_br`, `data_br`, `extenso`, `data_extenso`. Renderização
em Jinja com sandbox e escape automático (`apuracao/catalogo_variaveis_documento.py`).

## 5.2 Valores fixos do cargo (RH, 15/12/2026)
- Salário: Atribuição de salário do colaborador; sem ela, o valor do cargo (Designation `valor_cargo`) se Mensalista.
- Prêmio: maior valor da Regra de Premiação vigente da empresa para o cargo.
- Auxílio-alimentação: valor por dia e forma de entrega (`forma_entrega`) da Regra de Benefício vigente da empresa
  para o cargo, na data da emissão. O que o RH digita na emissão vence.

## 6. Regras
- **Experiência:** término = início + prazo − 1; prazo de 1 a 90 dias (padrão 45; botões 30/45/90).
- **Emissão bloqueada** se faltar qualquer dado usado pelo modelo: a tela lista o que falta, com o link do cadastro.
- **Kit:** tudo ou nada, num mesmo lote; PDF único do lote para impressão (sem os cancelados).
- **Aviso:** 10 dias antes do fim da experiência, resumo `experiencia_vencendo` no quadro de tarefas.

## 7. Telas
- `/ponto/modelos-documento` (menu Pessoas, só RH): enviar .docx, validar, editar o HTML com prévia, ativar,
  substituir, excluir (o usado só fica inativo), catálogo com cópia.
- Colaborador → **Prontuário & Contratos**: emitir (kit ou avulso, prazo, conferência, faltantes), ver preenchido,
  baixar PDF, PDF único do lote, marcar assinado, cancelar com motivo.

## 8. Fora desta entrega
Assinatura eletrônica/aceite pelo WhatsApp e documentos do prestador (Banco de Talentos).
