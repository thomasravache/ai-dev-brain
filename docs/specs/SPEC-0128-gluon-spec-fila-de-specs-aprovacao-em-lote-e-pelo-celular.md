---
id: SPEC-0128
title: "gluon-spec: fila de specs, aprovação em lote e pelo celular"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent: SPEC-0124
depends_on: [SPEC-0127]
consumes_contract: []
contract_version: 2
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, .claude-plugin/plugin.json]
adrs: [ADR-0029]
external: []
size: M
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0128 — gluon-spec: fila de specs, aprovação em lote e pelo celular

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
A pessoa aprova várias specs de uma vez antes de sair e, fora do computador, aprova as novas com um comentário no PR. O H1 continua sendo dela, sempre sobre um contrato que ela viu.

## 2. Motivação & Escopo
**Motivação:** o H1 é o ponto em que o trabalho mais para. Specs são aprovadas uma a uma, só no chat, e quem está fora não tem como responder.

**Objetivos (dentro do escopo):**
- `brief`: resumo curto e padronizado de todas as specs que esperam H1.
- `approve`: registra H1 de uma ou mais specs com a origem (chat ou link) e a impressão digital do contrato aprovado.
- `validate` acusa contrato ou plano de testes que mudou depois do H1 sem emenda.
- Guia para aprovar por comentário num PR só de spec, com GitHub como primeiro exemplo.
- `mandate next` devolve "conferir aprovações" e "escrever a próxima spec" quando não há spec aprovada pronta.

**Não-objetivos (fora do escopo):**
- Aprovar em nome da pessoa ou por silêncio.
- Notificar por outro canal: a plataforma do PR já avisa no celular.
- Acesso à rede no `spec_graph.py`: quem lê os comentários é o agente, com a CLI da plataforma.

## 3. Dependências
- **Implementações necessárias:** SPEC-0127 — `mandate next` ganha dois passos novos.
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** `h1_policy: pr-approval` já aceita a aprovação formal de um PR com `approved_via`; os adaptadores de board ficam em guias (`references/trackers/`).

**Decisão:** comandos `brief` e `approve`, valor novo `h1_policy: pr-comment` e guia por plataforma em `references/approvals/`.

**Justificativa:** estende a política que já existe e mantém o script sem rede. A impressão digital vale também para quem aprova no chat.

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** aprovação formal do PR (o GitHub não deixa o autor aprovar o próprio PR, e aqui autor e aprovador usam a mesma conta); H1 provisório (ver ADR-0029).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0029.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** N/A — comandos locais.
- **Segurança:** vale só comentário de quem está em `approvers`, com o texto exato e posterior ao último commit da spec; o agente nunca escreve esse texto. Limite conhecido: se o agente usa a conta da pessoa, a plataforma não distingue os dois; o link fica registrado para conferência.
- **Privacidade e dados pessoais:** N/A — nenhum dado pessoal além do nome de quem aprova, que a spec já registra.
- **Disponibilidade e resiliência:** comentário ambíguo, de outra pessoa ou anterior à última mudança não aprova.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `spec_graph.py brief | approve`

```text
brief [SPEC-X ...]
  por spec em proposed com G0 PASS: título, o que muda, contrato em até 5 linhas, nº de testes, riscos, ADRs novos
approve SPEC-X [SPEC-Y ...] --by <nome> --via "chat" | --via "<link do comentário>"
  grava status=approved, approved_by, approved_at, approved_via, approved_contract=<sha256 das seções de contrato e testes>
  exit 2: spec sem G0 PASS, --by fora de approvers (quando declarado), --via ausente
sdd-config.yml
  h1_policy: chat | pr-approval | pr-comment
  approvers: [thomas=github:<login>]
validate: contrato diferente do approved_contract, sem linha nova aprovada em Emendas → ERRO
  spec sem approved_contract (anterior a esta versão) → nada muda
mandate next, sem spec aprovada pronta: "kind": "check_approvals" (há spec esperando H1) ou "write_spec" (não há);
  em "write_spec" o agente escreve até o G0 e para: nunca aprova
  "write_spec" só para rascunho do escopo: proposed sem G0 PASS e sem questão em aberto
mandate next --approvals-checked: o agente já conferiu e não há aprovação nova; anota isso em <pasta do git>/sdd/,
  fora da árvore, e responde "write_spec" ou "stop" (no_work, com as specs que esperam H1 em detail)
  a anotação vale para o mandato e as specs em espera daquele momento, por autonomy.approvals_recheck_minutes (30)
approve em spec já aprovada: só com linha nova aprovada em Emendas; atualiza approved_contract
mandate next pula a spec cujo contrato não bate com approved_contract
Comentário que vale: "Aprovado SPEC-0126" ou "Aprovado" num PR com uma spec só
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Resumo | três specs esperando H1 | três blocos curtos | UT-01 |
| Lote | duas specs com G0 PASS | as duas aprovadas com origem e impressão digital | UT-02, IT-01 |
| Recusa | sem G0, sem `--via` ou aprovador desconhecido | exit 2, nenhuma muda | UT-03 |
| Contrato alterado | seção 6 ou 7 mudou depois do H1 | `validate` reprova | UT-04, IT-01 |
| Emenda aprovada | mudança com linha em Emendas | `validate` passa | UT-05 |
| Spec antiga | sem `approved_contract` | como hoje | UT-06 |
| Fila vazia | mandato ativo sem spec aprovada | `next` manda conferir aprovações ou escrever a próxima | UT-07 |
| Sem laço | conferiu e não há aprovação nova | não repete `check_approvals` até a espera mudar ou o prazo passar | UT-09 |
| Mandato e contrato | contrato mudou depois do H1, sem emenda | `mandate next` pula a spec com o motivo | UT-10 |
| Guia | `references/approvals/github.md` | diz as três condições e que o agente nunca comenta a aprovação | UT-08 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — `brief` lista só as que têm G0 PASS e esperam H1.
- **UT-02** — `approve` com duas specs grava os cinco campos nas duas.
- **UT-03** — Uma spec inválida no lote impede todas.
- **UT-04** — Mudar a seção 6 ou 7 depois do H1 reprova; mudar o checklist não.
- **UT-05** — Com emenda aprovada, a mudança passa.
- **UT-06** — Spec sem `approved_contract` não gera achado.
- **UT-07** — Sem spec aprovada, `mandate next` devolve `check_approvals` se há spec esperando H1 e `write_spec` se não há.
- **UT-08** — O guia do GitHub traz as condições e a proibição.

- **UT-09** — Dado `check_approvals`, quando o agente roda `next --approvals-checked`, então a resposta passa a ser `write_spec` ou `stop`, também para quem chama `next` sem a opção, até mudar a espera ou vencer o prazo.
- **UT-10** — Dada uma spec do escopo com contrato diferente do aprovado, quando `mandate next` roda, então ela vai para `skipped`; com emenda aprovada, volta.

### 7.3 Testes de Integração
- **IT-01** — Num repositório temporário: aprovar duas, mudar o contrato de uma, `validate` acusa só ela.

### 7.4 Testes de Contrato
- N/A — nenhum contrato entre specs é consumido.

### 7.5 Testes E2E
- N/A — nenhuma jornada em `critical_journeys`; o fluxo é coberto pelos testes de integração.

### 7.6 Outros
- N/A

**Dublês e dados de teste:** repositório git temporário por teste, com relógio injetado onde há prazo.

**Ambiente de execução:** local e CI (Python 3.9 e a estável mais recente).

## 8. Plano de Rollout
- **Estratégia:** direto, pelo plugin; o comportamento novo só vale quando a chave ou o mandato existe.
- **Dados/schema:** N/A — só arquivos Markdown e YAML novos ou chaves opcionais.
- **Compatibilidade:** `chat` e `pr-approval` continuam iguais; as specs antigas não ganham achado novo.
- **Observabilidade:** `approved_via` e o achado do `validate`.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
- [x] O agente usa a conta do GitHub da pessoa, então o comentário não prova sozinho quem escreveu. Aceita com o link registrado? — Sim, por agora; avaliar uma conta separada depois (thomas, 2026-12-23)

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: comportamento**
- [x] Red: UT-01 a UT-10 e IT-01, com a tag `SPEC-0128:<ID>`, falhando pelo motivo certo
- [x] Green: `brief`, `approve`, impressão digital do contrato, `h1_policy: pr-comment` e guia do GitHub
- [x] Green: documentação da skill e modelo do `sdd-config` (o CHANGELOG sai no PR de versão)

**Fase final: integração e documentação**
- [x] Validar: lint, suíte e arquitetura (G2/G3)
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Relatório de Entrega (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — 7512946 | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; suítes afetadas 4/6: gluon-spec exit 1 (red: FAILED (failures=152, skipped=1)); neutrino-vault exit 0 (verde: OK); plugin exit 0 (verde: OK); mcp exit 0 (verde: OK) — 79fb7f6 | 2026-12-23 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 77dfa5b | 2026-12-23 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 5c4633a | 2026-12-23 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em b65af87, depois de CHANGES_REQUESTED em 8d4e625; 14 achados com proteção; depois dele, só a correção do ACH-14, que ele sugeriu (f58112c, duas expressões) — 76faf89 | 2026-12-23 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 32d3ee6 | 2026-12-23 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-23 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-23 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — af1fe2f | 2026-12-23 |

### Histórico de reprovações
- G4 FAIL 2026-12-23 — Reviewer independente: CHANGES_REQUESTED em 8d4e625 — 3 majors (ACH-01 a ACH-03) e 7 grupos de minors — f4b6095
- G4 PASS 2026-12-23 — depois de 1 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-23T23:37:50Z | review | major | h1-aceito-sem-prova | 8d4e625: recusa ou pendência em "Aprovado por" ("recusada pela ana", "não aprovado", "Architect") vale como emenda aprovada | teste:skills/gluon-spec/tests/test_approvals.py::test_only_the_approval_of_an_approver_counts | falhou em f3c6db6, antes da correção; passa em 06a26ea (sem approvers: test_only_the_approval_of_a_person_counts) (manual) | 2027-06-21 |
| ACH-02 | 2026-12-23T23:37:50Z | review | major | laco-sem-avanco | 8d4e625: write_spec volta para sempre num rascunho com 3 reprovações seguidas no G0 | teste:skills/gluon-spec/tests/test_approvals.py::test_a_draft_that_fails_g0_three_times_waits | falhou em f3c6db6, antes da correção; passa em 06a26ea (manual) | 2027-06-21 |
| ACH-03 | 2026-12-23T23:37:51Z | review | major | laco-sem-avanco | 8d4e625: sem poder gravar a anotação, mandate next pede a conferência de aprovações para sempre | teste:skills/gluon-spec/tests/test_approvals.py::test_without_a_place_for_the_note_it_never_asks_to_check | falhou em f3c6db6, antes da correção; passa em 06a26ea (manual) | 2027-06-21 |
| ACH-04 | 2026-12-23T23:37:51Z | review | minor | erro-sem-explicacao | 8d4e625: tier inválido em spec com approved_contract termina em traceback e derruba o mandato | teste:skills/gluon-spec/tests/test_approvals.py::test_a_tier_that_does_not_exist_is_a_reason | falhou em f3c6db6, antes da correção; passa em 06a26ea (manual) | 2027-06-21 |
| ACH-05 | 2026-12-23T23:37:51Z | review | minor | contrato-mudado-sem-aviso | 8d4e625: título das seções do contrato, cerca com til e comentário HTML malformado mudam o contrato sem achado | teste:skills/gluon-spec/tests/test_approvals.py::test_what_a_reader_sees_in_the_contract_counts | falhou em f3c6db6, antes da correção; passa em 06a26ea (títulos: test_the_titles_of_the_contract_count_without_the_number) (manual) | 2027-06-21 |
| ACH-06 | 2026-12-23T23:37:51Z | review | minor | falso-positivo | 8d4e625: caixa marcada em lista numerada, com + ou em citação acusa mudança de contrato | teste:skills/gluon-spec/tests/test_approvals.py::test_a_box_can_be_ticked_in_any_list | falhou em f3c6db6, antes da correção; passa em 06a26ea (manual) | 2027-06-21 |
| ACH-07 | 2026-12-23T23:37:51Z | review | minor | h1-aceito-sem-prova | 8d4e625: set aceita approved_contract e apaga o achado | teste:skills/gluon-spec/tests/test_approvals.py::test_set_never_writes_the_fingerprint | falhou em f3c6db6, antes da correção; passa em 06a26ea (manual) | 2027-06-21 |
| ACH-08 | 2026-12-23T23:37:51Z | review | minor | resposta-que-engana | 8d4e625: brief e check_approvals mostram spec que approve vai recusar | teste:skills/gluon-spec/tests/test_approvals.py::test_a_spec_that_approve_would_refuse_is_not_shown_as_ready | falhou em f3c6db6, antes da correção; passa em 06a26ea (mandato: test_a_spec_that_approve_would_refuse_is_not_to_be_checked) (manual) | 2027-06-21 |
| ACH-09 | 2026-12-23T23:37:52Z | review | minor | doc-incompleta | 8d4e625: SKILL.md e aviso do validate contraditórios em pr-approval; guia do GitHub não cita o título do PR nem comentário feito por app | teste:skills/gluon-spec/tests/test_approvals.py::test_the_github_guide_closes_the_gaps | falhou em f3c6db6, antes da correção; passa em 06a26ea (SKILL.md: test_the_guide_belongs_to_the_approval_by_comment) (manual) | 2027-06-21 |
| ACH-10 | 2026-12-23T23:37:52Z | review | minor | regra-sem-teste | 8d4e625: 24 de 34 quebras propositais passam pelos testes, 17 delas em regra que importa | teste:skills/gluon-spec/tests/test_approvals.py::test_a_failure_in_the_middle_of_the_batch_undoes_it | falha com a regra quebrada de propósito numa cópia, como as outras guardas de f3c6db6; passa em f3c6db6 (manual) | 2027-06-21 |
| ACH-11 | 2026-12-24T00:24:41Z | review | minor | falso-positivo | 06a26ea: nome legítimo (Kassim, Cancelier) e link com "cancel" fazem a aprovação de emenda ser recusada | teste:skills/gluon-spec/tests/test_approvals.py::test_the_name_of_an_approver_is_never_a_refusal | falhou em 34b31a6, antes da correção; passa em b65af87 (link: test_the_address_of_the_comment_is_not_read_as_a_refusal) (manual) | 2027-06-21 |
| ACH-12 | 2026-12-24T00:24:41Z | review | minor | resposta-que-engana | 06a26ea: mandate next rodando várias vezes ao mesmo tempo responde stop sem motivo (5 de 240) | teste:skills/gluon-spec/tests/test_approvals.py::test_another_process_in_the_folder_does_not_change_the_answer | falhou em 34b31a6, antes da correção; passa em b65af87 (manual) | 2027-06-21 |
| ACH-13 | 2026-12-24T00:24:41Z | review | minor | regra-sem-teste | 06a26ea: passam sem a exclusão de null e n/a, sem o separador entre seções e sem comparar --by e --via gravados | teste:skills/gluon-spec/tests/test_approvals.py::test_the_contract_is_each_section_in_its_place | falha com a regra quebrada de propósito numa cópia, como test_an_empty_value_is_not_an_approval e test_an_approval_that_would_be_saved_differently_is_refused; passam em 34b31a6 (manual) | 2027-06-21 |
| ACH-14 | 2026-12-24T00:40:24Z | review | minor | h1-aceito-sem-prova | b65af87: recusa colada no link por pontuação conta como aprovação; sem approvers, link http ou seguido de ")" conta sem nome | teste:skills/gluon-spec/tests/test_approvals.py::test_a_refusal_next_to_the_address_is_still_a_refusal | falhou em 8b938fd, antes da correção, com test_an_address_is_not_a_name; passam em f58112c (manual) | 2027-06-21 |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
A pessoa aprova uma ou várias specs de uma vez, no chat ou por comentário num PR, e o Fermion registra quem aprovou, por onde e qual contrato foi aprovado.

- **`brief`:** resumo curto das specs que esperam H1, para ler no celular; não apresenta como pronta uma spec que o `approve` recusaria.
- **`approve SPEC-X [SPEC-Y ...] --by --via`:** grava a aprovação de todas ou de nenhuma, com a origem e a impressão digital do contrato.
- **Contrato alterado depois do sim** vira erro no `validate` e pula a spec no mandato, até uma emenda ser aprovada pela pessoa. Specs aprovadas antes desta versão não mudam.
- **`h1_policy: pr-comment` e `approvers`** no `sdd-config.yml`, com o guia `references/approvals/github.md`: quem, texto exato e quando, e o agente nunca escreve a aprovação.
- **`mandate next`** responde `check_approvals` ou `write_spec` quando não há spec aprovada pronta; `--approvals-checked` anota a conferência por `autonomy.approvals_recheck_minutes` (30) e evita que o agente pergunte sem parar.

Sem as chaves novas e sem mandato, tudo funciona como antes. Este PR não sobe versão: ela sai no próximo PR de versão.

### Como foi feito
- **`scripts/spec_graph.py`:** comandos novos sobre as funções de `validate` e `mandate`; a anotação da conferência fica na pasta do git, fora da árvore. O núcleo não cita a plataforma: o que é do GitHub está só no guia.
- **Revisão independente:** a primeira pediu mudanças (3 majors: recusa que valia como aprovação e dois laços sem fim); a segunda aprovou, e uma conferência final cobriu a última correção; depois dela, só entraram as duas expressões que o revisor sugeriu (ACH-14). Os 14 achados e as suas proteções estão no Registro de Achados.
- **Decisões do Architect no modo autônomo, para o thomas conferir:** a emenda v2, que muda o contrato, e os esclarecimentos (a) a (u) da seção 15. Os de maior efeito: a anotação da conferência (v2), `write_spec` só para rascunho do escopo (v2) e o formato positivo de "Aprovado por" (m).
- **Limites aceitos:**
  - se o agente usa a conta da pessoa no GitHub, a plataforma não distingue os dois; o link fica em `approved_via` (aceito pelo thomas);
  - sem `approvers`, qualquer nome vale como aprovação, até o de um agente;
  - a lista de palavras de recusa não é completa, e uma nota legítima com "?" ou "não" é recusada, com o motivo;
  - `set status=approved` continua aprovando sem impressão digital, como antes;
  - seção nova fora das do contrato não acusa mudança.

### Prova de Correção
N/A — `type: feature`. Red em 7d5f31f e 79fb7f6 (G1), f3c6db6, 34b31a6 e 8b938fd (revisões); green em 8d4e625, 06a26ea, b65af87 e f58112c (G2 em 77dfa5b; o G5 repete a suíte no resultado final).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | `brief` lista só as que têm G0 PASS e esperam H1 | PASS | `skills/gluon-spec/tests/test_approvals.py` (91 testes); G2 PASS em 77dfa5b; G5 PASS em 32d3ee6; G4 `verify` |
| UT-02 | `approve` com duas specs grava os cinco campos nas duas | PASS | `skills/gluon-spec/tests/test_approvals.py` (91 testes); G2 PASS em 77dfa5b; G5 PASS em 32d3ee6; G4 `verify` |
| UT-03 | Uma spec inválida no lote impede todas | PASS | `skills/gluon-spec/tests/test_approvals.py` (91 testes); G2 PASS em 77dfa5b; G5 PASS em 32d3ee6; G4 `verify` |
| UT-04 | Mudar a seção 6 ou 7 depois do H1 reprova; mudar o checklist não | PASS | `skills/gluon-spec/tests/test_approvals.py` (91 testes); G2 PASS em 77dfa5b; G5 PASS em 32d3ee6; G4 `verify` |
| UT-05 | Com emenda aprovada, a mudança passa | PASS | `skills/gluon-spec/tests/test_approvals.py` (91 testes); G2 PASS em 77dfa5b; G5 PASS em 32d3ee6; G4 `verify` |
| UT-06 | Spec sem `approved_contract` não gera achado | PASS | `skills/gluon-spec/tests/test_approvals.py` (91 testes); G2 PASS em 77dfa5b; G5 PASS em 32d3ee6; G4 `verify` |
| UT-07 | Sem spec aprovada, `mandate next` devolve `check_approvals` se há spec esperando H1 e `write_spec` se não há | PASS | `skills/gluon-spec/tests/test_approvals.py` (91 testes); G2 PASS em 77dfa5b; G5 PASS em 32d3ee6; G4 `verify` |
| UT-08 | O guia do GitHub traz as condições e a proibição | PASS | `skills/gluon-spec/tests/test_approvals.py` (91 testes); G2 PASS em 77dfa5b; G5 PASS em 32d3ee6; G4 `verify` |
| UT-09 | Dado `check_approvals`, quando o agente roda `next --approvals-checked`, então a resposta passa a ser `write_spec` ou `stop`, também para quem chama `next` sem a opção, até mudar a espera ou vencer o prazo | PASS | `skills/gluon-spec/tests/test_approvals.py` (91 testes); G2 PASS em 77dfa5b; G5 PASS em 32d3ee6; G4 `verify` |
| UT-10 | Dada uma spec do escopo com contrato diferente do aprovado, quando `mandate next` roda, então ela vai para `skipped`; com emenda aprovada, volta | PASS | `skills/gluon-spec/tests/test_approvals.py` (91 testes); G2 PASS em 77dfa5b; G5 PASS em 32d3ee6; G4 `verify` |
| IT-01 | Num repositório temporário: aprovar duas, mudar o contrato de uma, `validate` acusa só ela | PASS | `skills/gluon-spec/tests/test_approvals.py` (91 testes); G2 PASS em 77dfa5b; G5 PASS em 32d3ee6; G4 `verify` |

### Definição de Pronto
- [x] Todos os testes do plano passando e listados na Verificação
- [x] Todo comportamento do Mapa de Comportamentos coberto e verificado
- [x] Suíte completa, arquitetura e CI verdes no resultado integrado (G5)
- [x] Review independente sem achados blocker/major (G4)
- [x] Padrão arquitetural existente mantido, ou desvio coberto por ADR aprovado
- [x] Requisitos não-funcionais medidos com evidência (ou N/A justificado)
- [x] Disponível no ambiente-alvo via pipeline, com smoke/E2E passando no ambiente (G6)
- [x] Observabilidade e rollback prontos conforme o Plano de Rollout
- [x] Documentação raiz e CHANGELOG atualizados (G7)
- [x] Guia de jornadas e mapa do sistema atualizados quando a entrega muda uma jornada ou um componente (G7)
- [x] Pendências registradas como novas specs (ou nenhuma)

### Deploy
Sem deploy: chega pelo plugin `fermion` no próximo PR de versão, depois do merge. G5 PASS em 32d3ee6; CI verde no PR #109 em c27e3d4 (`ci (3.9)`, `ci (3.15)` e `sdd`, execuções 51478210904 e 51478210886).

### Pendências
- SPEC-0129, SPEC-0137 e SPEC-0130 (aprovadas) completam o modo autônomo.
- Avaliar uma conta separada do GitHub para o agente (registrado na seção 9).

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0128`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 2 | 2026-12-23 | `mandate next --approvals-checked` e `autonomy.approvals_recheck_minutes`; `write_spec` só para rascunho que já está no escopo; `approve` também registra a emenda aprovada; `mandate next` pula spec com contrato diferente do aprovado. UT-09 e UT-10 novos | Sem a anotação, `next` responderia "conferir aprovações" para sempre enquanto a pessoa não respondesse, e o hook da SPEC-0130 não deixaria o agente parar. Escrever spec nova por conta própria ampliaria o mandato (ADR-0029) | nenhuma (ninguém consome este contrato) | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (a) Entram na impressão digital: full, seções 6 e 7; lite, "Mudança Proposta" e "Plano de Testes"; épico, "Escopo" e "Critérios de Aceite". Fim de linha, espaço no fim, comentário HTML e caixa marcada não contam. (b) `approved_contract` guarda também quantas linhas aprovadas havia em Emendas. Linha vazia, "pendente" ou "decidido pelo Architect" em "Aprovado por" não conta; com `approvers` declarado, precisa citar um deles. (c) `approve` só aceita `proposed` com G0 PASS, ou a emenda da v2; qualquer spec inválida no lote impede todas, e nada é gravado. (d) `--via` aceita `chat` ou link `https://`. (e) `approve` lista os ADRs ainda propostos das specs aprovadas e não muda o status deles. (f) Spec que já estava no escopo e ganha H1 no meio do mandato vira trabalho; spec criada depois, só no mandato seguinte (SPEC-0127, letra g). | Casos que o contrato deixava em aberto | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (g) Épico não tem gates: `brief` e `approve` o aceitam com o `validate` limpo, e um épico proposto no escopo do mandato também conta como espera. (h) `h1_policy: pr-comment` sem `approvers`, ou com a lista vazia, é erro no `validate`; nas outras políticas, lista vazia vale como não declarada. (i) `approved_contract` presente e vazio é malformado. (j) A conferência vence no instante exato em que o prazo se completa. (k) Aprovar uma emenda não muda o status da spec. (l) Em test_mandate.py, `test_with_only_blocked_specs_it_stops` perde os dois casos de spec proposta com G0 PASS, que pela v2 respondem `check_approvals`. Limite aceito: sem `approvers` declarado, qualquer texto em "Aprovado por" fora das exceções da letra (b) conta como aprovação, e apagar `approved_contract` à mão tira a conferência; a prova é o histórico do git. | Pontos que o Test-writer levantou no G1 | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (m) "Aprovado por" só conta no formato positivo: data opcional, nome inteiro de quem aprovou (um dos `approvers`, quando declarados) e, depois dele, fim, vírgula, parêntese, travessão ou data. Mesmo assim não conta com palavra de recusa ou pendência (não, recus, reprov, rejeit, cancel, pendente, aguard, falta, conferir, a definir, TBD), com caractere invisível ou com Architect, arquiteto ou agente no lugar do nome; na dúvida, não conta, e o motivo aparece. Isto troca o limite da letra (l). (n) Rascunho com 3 reprovações seguidas no G0 vai para `skipped`, como na SPEC-0127, letra (h). (o) Se não dá para gravar a anotação, `mandate next` responde como se já tivesse conferido, com ou sem a opção, e o `detail` diz quais specs esperam e que a conferência não pôde ser anotada; nunca repete `check_approvals`. (p) O texto do título das seções do contrato, sem o número, entra na impressão digital; cerca com til vale como a de crase; `<!-->`, `<!--->` e `--!>` fecham o comentário, como no HTML; caixa marcada não conta em nenhum tipo de lista, nem em citação. (q) `set` recusa `approved_contract`. (r) `brief` e `check_approvals` usam a mesma conferência do `approve`: spec que ele recusaria não é apresentada como pronta, e o motivo aparece. (s) O tier inválido vira motivo, nunca traceback. Limites aceitos: seção nova fora das do contrato não acusa mudança; um segundo título com o mesmo nome de seção do contrato acusa; mudar `approvers` depois do H1 muda quais linhas de Emendas contam, por isso o guia pede para declará-los desde o começo. | Primeira revisão (ACH-01 a ACH-10) | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (t) Com `approvers`, as palavras de recusa e pendência são procuradas só depois do nome; endereço https sai antes da procura; "sim" ou "ok" só exclui quando é a palavra inteira. (u) `mandate next` ao mesmo tempo que outro não responde `stop` porque a pasta da anotação apareceu ou sumiu: tenta de novo antes de concluir que não dá para anotar. Limites aceitos: trocar um comentário HTML por conteúdo dentro de citação ou de código recuado não acusa mudança; sem `approvers`, qualquer nome vale, até o de um agente; a lista de palavras de recusa não é completa. | Segunda revisão (ACH-11 a ACH-13) | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
