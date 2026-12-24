---
id: SPEC-0129
title: "gluon-spec: relatório de volta e decisões a confirmar"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent: SPEC-0124
depends_on: [SPEC-0127]
consumes_contract: []
contract_version: 3
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, .claude-plugin/plugin.json]
adrs: [ADR-0029]
external: []
size: S
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0129 — gluon-spec: relatório de volta e decisões a confirmar

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
Na volta, a pessoa lê um relatório curto: o que ficou pronto, o que travou, o que ela precisa aprovar e as decisões que o agente tomou por ela, cada uma com o jeito de desfazer.

## 2. Motivação & Escopo
**Motivação:** decisões tomadas durante a ausência hoje se perdem na conversa, e retomar o trabalho exige reler tudo.

**Objetivos (dentro do escopo):**
- `mandate decide`: registra cada decisão com a base, a fonte, a regra aplicada e o jeito de desfazer; recusa o que não dá para desfazer.
- `mandate report`: relatório gerado dos arquivos, na ordem do que a pessoa precisa fazer.
- `mandate confirm` e `mandate revert`: a pessoa fecha cada decisão.

**Não-objetivos (fora do escopo):**
- Desfazer código automaticamente: `revert` marca a decisão e cria o trabalho, quem muda é uma spec ou emenda.
- Painel gráfico.

## 3. Dependências
- **Implementações necessárias:** SPEC-0127 — as decisões e o relatório pertencem a um mandato.
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** `report` já monta o resumo de uma spec só pelos arquivos; impedimentos já têm tipo `decisão`.

**Decisão:** tabela "Decisões" no arquivo do mandato, escrita só pelo script, e relatório montado de mandato, gates e impedimentos.

**Justificativa:** segue "evidência acima de afirmação": o relatório não depende do que o agente lembra.

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** relatório escrito pelo agente (pode omitir ou enfeitar).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0029.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** N/A — comando local.
- **Segurança:** `decide` recusa decisão sem forma de desfazer; o caminho é `impede --type decisão`.
- **Privacidade e dados pessoais:** N/A — nenhum dado pessoal além do nome de quem aprova, que a spec já registra.
- **Disponibilidade e resiliência:** relatório funciona com o mandato ativo, vencido ou encerrado.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `spec_graph.py mandate decide | confirm | revert | report`

```text
mandate decide --spec SPEC-X --question "..." --choice "..." --why "..." --undo "..."
               --based-on adr|padrao|pesquisa|recomendada [--source "..." ...] [--option "..." ...]    → DEC-NN
  adr          --source ADR-NNNN aceito ou SPEC-NNNN aprovada
  padrao       --source com um caminho que existe no projeto ou atlas:<convenção>
  pesquisa     ao menos um --source com link e dois --option; a data da consulta é gravada pelo comando
  recomendada  sem --source; o --why diz por que as outras fontes não responderam
  exit 2: sem --undo (use impede --type decisão), sem mandato ativo, spec fora do escopo, base ausente,
          fonte que não atende a base, ou `pesquisa` fora das doubt_sources do mandato
  exit 2 também: base fora das doubt_sources do mandato (`adr` e `recomendada` valem sempre)
mandate confirm DEC-NN [DEC-MM ...] --by <nome> [--via "chat" | --via "<link>"]  |  mandate revert DEC-NN --by <nome> --reason "..."
  DEC-NN é único no repositório, contando todos os mandatos de todas as worktrees; vale com mandato vencido ou encerrado
  confirm: todas ou nenhuma; exit 2: decisão inexistente ou já fechada, --by fora de approvers (quando declarado)
  revert: em spec ainda aberta, registra também um impedimento `spec` com a decisão, o motivo e o jeito de desfazer;
          em spec entregue, mostra o comando que cria a spec do desfazer
mandate report [MAND-NNNN]
  1. Precisa de você: specs esperando H1, decisões a confirmar (com a base e a fonte), impedimentos
  2. Pronto: specs fechadas ou com G5, com o PR
  3. Andamento e o que foi pulado, com o motivo
  4. Tempo parado por falta de H1
pr (corpo): lista as decisões da spec ainda não confirmadas
merge feito pelo agente (mandato com `--allow merge`): depois do H2, `mandate next` manda fazer o merge do PR, com a CI verde;
  spec com decisão pendente vai para `skipped`, com a DEC-NN no motivo
merge feito pela pessoa: confirma as decisões listadas no PR; o agente registra com `confirm --by <nome> --via "<link do PR>"`
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Decidir | mandato ativo e `--undo` | DEC-NN gravada | UT-01, IT-01 |
| Irreversível | sem `--undo` | exit 2 e orientação para `impede` | UT-02 |
| Base e fonte | cada base com a fonte que ela pede | DEC-NN gravada com base, fonte, opções e data da consulta | UT-07 |
| Sem prova | base ausente, fonte que não atende ou pesquisa desligada | exit 2, nada gravado, diz o que falta | UT-08 |
| Confirmar ou reverter | DEC existente | estado, quem e quando | UT-03 |
| Relatório | mandato com pronto, travado e pendente | quatro blocos, o que precisa da pessoa primeiro | UT-04, IT-01 |
| PR | decisão não confirmada | aparece no corpo do PR | UT-05 |
| Confirmar em lote | várias DEC, uma delas inválida | exit 2, nenhuma confirmada | UT-03 |
| Reverter spec aberta | DEC de spec em andamento | impedimento `spec` com o jeito de desfazer | UT-09 |
| Outra worktree | mandato só na integração, `pr` na worktree da spec | as decisões aparecem mesmo assim | UT-10 |
| Merge pelo agente | mandato com `merge` e decisão pendente | `mandate next` não manda fazer o merge e diz a decisão; confirmada, manda | UT-06 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — `decide` grava a linha com todos os campos.
- **UT-02** — Sem `--undo`, sai com 2 e não grava.
- **UT-03** — `confirm` e `revert` registram quem e quando.
- **UT-04** — O relatório traz os blocos na ordem, e bloco vazio diz "nada".
- **UT-05** — O corpo do `pr` lista as decisões pendentes da spec.
- **UT-06** — Com decisão pendente, `mandate next` não devolve o merge; depois do `confirm`, devolve.
- **UT-07** — Cada base com a sua fonte é gravada, e o relatório e o corpo do PR mostram a base e a fonte.
- **UT-08** — Sem base, com ADR não aceito, caminho inexistente, pesquisa sem link ou com uma opção só, ou pesquisa fora do mandato, sai com 2 e não grava.

- **UT-09** — Dada uma decisão de spec em andamento, quando a pessoa reverte, então a spec ganha um impedimento `spec` com o motivo e o jeito de desfazer; em spec entregue, sai o comando para criar a spec.
- **UT-10** — Dado um mandato que só existe em outra worktree, quando `pr`, `report` ou `decide` roda, então as decisões e a numeração consideram todas as worktrees.

### 7.3 Testes de Integração
- **IT-01** — Mandato completo num repositório temporário: duas specs, uma decisão, um impedimento, e o relatório mostra os três.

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
- **Compatibilidade:** comandos novos; `report SPEC-X` não muda.
- **Observabilidade:** o próprio relatório.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
- [x] Decisão ainda não confirmada bloqueia o merge? — Sim quando quem faz o merge é o agente; quando é a pessoa, aparece no PR e o merge dela confirma (thomas, 2026-12-23)

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: comportamento**
- [x] Red: UT-01 a UT-10 e IT-01, com a tag `SPEC-0129:<ID>`, falhando pelo motivo certo
- [x] Green: `mandate decide`, `confirm`, `revert` e `report`, e as decisões no corpo do PR
- [x] Green: documentação da skill (o CHANGELOG sai no PR de versão)

**Fase final: integração e documentação**
- [x] Validar: lint, suíte e arquitetura (G2/G3)
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Relatório de Entrega (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — b7418b0 | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; suítes afetadas 4/6: gluon-spec exit 1 (red: FAILED (failures=307, skipped=1)); neutrino-vault exit 0 (verde: OK); plugin exit 0 (verde: OK); mcp exit 0 (verde: OK) — 5dd2953 | 2026-12-23 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — b57f116 | 2026-12-24 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — f80a806 | 2026-12-24 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em 8d7b7f0, depois de CHANGES_REQUESTED em bdb2664; 12 achados com proteção — 943642b | 2026-12-24 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — cac73cb | 2026-12-24 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-24 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-24 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — fe29fcf | 2026-12-24 |

### Histórico de reprovações
- G4 FAIL 2026-12-23 — Reviewer independente: CHANGES_REQUESTED em bdb2664 — 3 majors (ACH-01 a ACH-03) e 5 grupos de minors — 80f88e2
- G4 PASS 2026-12-24 — depois de 1 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-24T02:26:20Z | review | major | resposta-que-engana | bdb2664: report de mandato vencido ou encerrado ainda manda o agente fazer o merge, e o bloco 1 diz "nada" | teste:skills/gluon-spec/tests/test_decisions.py::test_the_missing_merge_is_for_the_person_after_the_mandate | falhou em 9aa8487, antes da correção; passa em 512b1bf (outra cópia: test_a_mandate_ended_in_another_copy_does_not_allow_the_merge) (manual) | 2027-06-22 |
| ACH-02 | 2026-12-24T02:26:20Z | review | major | merge-sem-autorizacao | bdb2664: decisão revertida deixa de segurar o merge quando outro impedimento só cita o DEC-NN | teste:skills/gluon-spec/tests/test_decisions.py::test_only_the_impediment_of_the_revert_counts | falhou em 9aa8487, antes da correção; passa em 512b1bf (manual) | 2027-06-22 |
| ACH-03 | 2026-12-24T02:26:21Z | review | major | decisao-sem-prova | bdb2664: --undo com só pontuação, caractere invisível ou "N.A." é aceito | teste:skills/gluon-spec/tests/test_decisions.py::test_a_disguised_no_is_not_a_way_to_undo | falhou em 9aa8487, antes da correção; passa em 512b1bf (manual) | 2027-06-22 |
| ACH-04 | 2026-12-24T02:26:21Z | review | minor | doc-incompleta | bdb2664: conflito de merge entre duas cópias do mandato não tem saída documentada | teste:skills/gluon-spec/tests/test_decisions.py::test_how_to_solve_the_conflict_of_the_mandate | falhou em 9aa8487, antes da correção; passa em 512b1bf (merge real: test_a_real_merge_of_two_copies) (manual) | 2027-06-22 |
| ACH-05 | 2026-12-24T02:26:22Z | review | minor | decisao-sem-prova | bdb2664: opções iguais disfarçadas em pesquisa; .git e o próprio mandato aceitos como fonte de padrao | teste:skills/gluon-spec/tests/test_decisions.py::test_disguised_equal_options_are_one_option | falhou em 9aa8487, antes da correção; passa em 512b1bf (fontes: test_the_records_of_the_tool_are_not_a_pattern) (manual) | 2027-06-22 |
| ACH-06 | 2026-12-24T02:26:22Z | review | minor | resposta-que-engana | bdb2664: report junta PRs que a evidência só cita, soma espera anterior ao mandato sem dizer, e o motivo do G5 ou H2 em N/A não diz a saída | teste:skills/gluon-spec/tests/test_decisions.py::test_the_pr_comes_only_from_the_deploy | falhou em 9aa8487, antes da correção; passa em 512b1bf (título: test_the_title_says_the_wait_includes_the_time_before_the_mandate; N/A: test_the_merge_without_a_real_gate_is_for_the_person) (manual) | 2027-06-22 |
| ACH-07 | 2026-12-24T02:26:22Z | review | minor | efeito-colateral | bdb2664: gravar decisão em mandato com CRLF troca o arquivo todo para LF | teste:skills/gluon-spec/tests/test_decisions.py::test_the_line_endings_are_kept | falhou em 9aa8487, antes da correção; passa em 512b1bf (manual) | 2027-06-22 |
| ACH-08 | 2026-12-24T02:26:22Z | review | minor | regra-sem-teste | bdb2664: 28 de 33 quebras propositais passam pelos testes de decisões, 14 delas de segurança | teste:skills/gluon-spec/tests/test_decisions.py::test_a_decision_without_who_confirmed_is_not_confirmed | falha com a regra quebrada de propósito numa cópia, como as outras guardas de 9aa8487; passa em 9aa8487 (manual) | 2027-06-22 |
| ACH-09 | 2026-12-24T03:25:17Z | review | minor | resposta-que-engana | 512b1bf: com G5 ou H2 em N/A, o report pede à pessoa o merge de spec com decisão que ela reverteu | teste:skills/gluon-spec/tests/test_decisions.py::test_the_merge_of_a_reverted_decision_is_never_asked | falhou em cb64cd2, antes da correção; passa em 8d7b7f0 (manual) | 2027-06-22 |
| ACH-10 | 2026-12-24T03:25:17Z | review | minor | laco-sem-avanco | 512b1bf: --undo repetitivo leva tempo exponencial em decide, next e pr | teste:skills/gluon-spec/tests/test_decisions.py::test_a_repeated_text_is_answered_at_once | falhou em cb64cd2, antes da correção; passa em 8d7b7f0 (leitura: test_a_long_way_to_undo_written_by_hand) (manual) | 2027-06-22 |
| ACH-11 | 2026-12-24T03:25:17Z | review | minor | doc-incompleta | 512b1bf: a receita do conflito do mandato falha com diff3 e não diz o que fazer com decisão fechada de dois jeitos | teste:skills/gluon-spec/tests/test_decisions.py::test_the_agent_does_not_choose_between_two_answers | falhou em cb64cd2, antes da correção; passa em 8d7b7f0 (receita: test_the_recipe_says_what_stays_once) (manual) | 2027-06-22 |
| ACH-12 | 2026-12-24T03:25:17Z | review | minor | regra-sem-teste | 512b1bf: 7 de 30 quebras propositais ainda passam, 5 delas em regra que importa | teste:skills/gluon-spec/tests/test_decisions.py::test_two_active_mandates | falha com a regra quebrada de propósito numa cópia, como test_an_impediment_that_could_not_be_read_is_not_written, test_what_would_be_written_unreadable_is_refused, test_a_pending_decision_holds_the_merge_in_the_report_too e test_the_person_is_warned_that_the_copies_differ; passam em cb64cd2 (manual) | 2027-06-22 |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
Na volta, a pessoa lê um relatório montado a partir dos arquivos: o que precisa dela, o que ficou pronto, o que andou ou foi pulado, e as decisões que o agente tomou no lugar dela, cada uma com a fonte e o jeito de desfazer.

- **`mandate decide`:** grava a decisão com pergunta, escolha, motivo, base (`adr`, `padrao`, `pesquisa` ou `recomendada`), fonte e jeito de desfazer. Sem prova ou sem volta, recusa.
- **`mandate confirm` e `mandate revert`:** registram a resposta da pessoa. `confirm` aceita várias de uma vez, todas ou nenhuma; `revert` para a spec aberta com um impedimento, ou mostra o comando que cria a spec do desfazer.
- **`mandate report`:** quatro blocos, com o que precisa da pessoa primeiro. Só lê.
- **Corpo do PR:** lista as decisões ainda não confirmadas; o merge feito pela pessoa as confirma.
- **Merge pelo agente,** só com `--allow merge`: depois do H2, com G5 e H2 em PASS, e nunca com decisão pendente ou revertida sem o registro.

Sem decisões e sem `--allow merge`, tudo funciona como antes, fora um aviso no stderr do `pr` quando uma worktree não pode ser lida. Este PR não sobe versão: ela sai no próximo PR de versão.

### Como foi feito
- **`scripts/spec_graph.py`:** a tabela "Decisões" fica no arquivo do mandato, escrita só pelo script; `pr`, `report` e `mandate next` leem todas as worktrees do repositório.
- **Revisão independente:** a primeira pediu mudanças (3 majors: relatório que mandava o merge sem mandato, decisão revertida que não segurava o merge e jeito de desfazer vazio); a segunda aprovou, e uma conferência final cobriu a última correção. Os 12 achados e as suas proteções estão no Registro de Achados.
- **Decisões do Architect no modo autônomo, para o thomas conferir:** a emenda v3, que muda o contrato, e os esclarecimentos (a) a (cc) da seção 15. Os de maior efeito: `confirm` em lote e impedimento no `revert` (v3), o passo do merge no `mandate next` (v3) e o merge do agente suspenso quando o mandato termina em qualquer cópia (r).
- **Limites aceitos:**
  - decisão em branch sem worktree não é lida: o commit dela precisa entrar antes de remover a worktree;
  - o script não confere `atlas:<convenção>` nem se um link de pesquisa responde o que foi dito;
  - apagar à mão a linha inteira de uma decisão não é percebido; a prova é o histórico do git;
  - a lista de formas de dizer "não dá para desfazer" não é completa;
  - decisão tomada depois de abrir o PR só aparece nele se o corpo for gerado de novo.

### Prova de Correção
N/A — `type: feature`. Red em a9bc3b9 e 5dd2953 (G1), 9aa8487 e cb64cd2 (revisões); green em bdb2664, 512b1bf e 8d7b7f0 (G2 em b57f116; o G5 repete a suíte no resultado final).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | `decide` grava a linha com todos os campos | PASS | `skills/gluon-spec/tests/test_decisions.py` (112 testes); G2 PASS em b57f116; G5 PASS em cac73cb; G4 `verify` |
| UT-02 | Sem `--undo`, sai com 2 e não grava | PASS | `skills/gluon-spec/tests/test_decisions.py` (112 testes); G2 PASS em b57f116; G5 PASS em cac73cb; G4 `verify` |
| UT-03 | `confirm` e `revert` registram quem e quando | PASS | `skills/gluon-spec/tests/test_decisions.py` (112 testes); G2 PASS em b57f116; G5 PASS em cac73cb; G4 `verify` |
| UT-04 | O relatório traz os blocos na ordem, e bloco vazio diz "nada" | PASS | `skills/gluon-spec/tests/test_decisions.py` (112 testes); G2 PASS em b57f116; G5 PASS em cac73cb; G4 `verify` |
| UT-05 | O corpo do `pr` lista as decisões pendentes da spec | PASS | `skills/gluon-spec/tests/test_decisions.py` (112 testes); G2 PASS em b57f116; G5 PASS em cac73cb; G4 `verify` |
| UT-06 | Com decisão pendente, `mandate next` não devolve o merge; depois do `confirm`, devolve | PASS | `skills/gluon-spec/tests/test_decisions.py` (112 testes); G2 PASS em b57f116; G5 PASS em cac73cb; G4 `verify` |
| UT-07 | Cada base com a sua fonte é gravada, e o relatório e o corpo do PR mostram a base e a fonte | PASS | `skills/gluon-spec/tests/test_decisions.py` (112 testes); G2 PASS em b57f116; G5 PASS em cac73cb; G4 `verify` |
| UT-08 | Sem base, com ADR não aceito, caminho inexistente, pesquisa sem link ou com uma opção só, ou pesquisa fora do mandato, sai com 2 e não grava | PASS | `skills/gluon-spec/tests/test_decisions.py` (112 testes); G2 PASS em b57f116; G5 PASS em cac73cb; G4 `verify` |
| UT-09 | Dada uma decisão de spec em andamento, quando a pessoa reverte, então a spec ganha um impedimento `spec` com o motivo e o jeito de desfazer; em spec entregue, sai o comando para criar a spec | PASS | `skills/gluon-spec/tests/test_decisions.py` (112 testes); G2 PASS em b57f116; G5 PASS em cac73cb; G4 `verify` |
| UT-10 | Dado um mandato que só existe em outra worktree, quando `pr`, `report` ou `decide` roda, então as decisões e a numeração consideram todas as worktrees | PASS | `skills/gluon-spec/tests/test_decisions.py` (112 testes); G2 PASS em b57f116; G5 PASS em cac73cb; G4 `verify` |
| IT-01 | Mandato completo num repositório temporário: duas specs, uma decisão, um impedimento, e o relatório mostra os três | PASS | `skills/gluon-spec/tests/test_decisions.py` (112 testes); G2 PASS em b57f116; G5 PASS em cac73cb; G4 `verify` |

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
Sem deploy: chega pelo plugin `fermion` no próximo PR de versão, depois do merge. G5 PASS em cac73cb; CI verde no PR #110 em 949c885 (`ci (3.9)`, `ci (3.15)` e `sdd`, execuções 51506310171 e 51506310166).

### Pendências
- SPEC-0137 e SPEC-0130 (aprovadas) completam o modo autônomo.
- SPEC-0143 (proposta) divide a CI em dois grupos: uma rodada do PR #109 passou do limite de 25 min.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0129`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 2 | 2026-12-23 | `mandate decide` exige a base da decisão (`--based-on`) e a fonte que a comprova; relatório e PR mostram as duas. UT-07 e UT-08 novos | Acompanha a Emenda v2 da SPEC-0127: a pessoa confere mais rápido quando vê de onde veio a decisão. Pedido do thomas | nenhuma | thomas, 2026-12-23 |
| 3 | 2026-12-23 | DEC-NN único no repositório; `confirm` aceita várias de uma vez; `revert` de spec aberta registra impedimento `spec`; base fora das doubt_sources é recusada também para `padrao`; com `--allow merge`, `mandate next` passa a mandar o merge depois do H2, e spec com decisão pendente vai para `skipped`. UT-09 e UT-10 novos | Com numeração por mandato, `confirm DEC-01` seria ambíguo. O passo do merge não existia no `status`, então não havia o que segurar. Sem o impedimento, uma decisão revertida poderia seguir para o merge | SPEC-0130 (segue o texto de `step`, sem mudança) | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 3 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (a) A tabela "Decisões" fica no corpo do arquivo do mandato, escrita só pelo script; linha estragada torna o mandato ilegível, como um campo. (b) `--undo` vazio, "nenhum", "n/a" ou "não dá" conta como ausente. (c) `adr` aceita ADR aceito ou spec com H1; `padrao`, caminho que existe dentro do projeto, sem sair dele, ou `atlas:<convenção>`, que o núcleo não confere; `pesquisa`, link http(s) e duas opções diferentes. (d) Texto do agente não imita linha, coluna nem sequência de controle no mandato, no relatório e no PR. (e) `pr`, `report` e `mandate next` leem as decisões de todas as worktrees; confirmada em uma cópia vale em todas; worktree que não dá para ler aparece no stderr. (f) No corpo do PR, ID de outra spec citado numa decisão não faz o `pr-check` tratá-la como spec do PR. (g) No modo privado, o corpo do PR não leva as decisões: elas saem no stderr. (h) `report` sem ID usa o mandato ativo ou, sem ele, o mais recente; ilegível, sai com 1 e o motivo. (i) "Pronto" são as specs do escopo com G5 PASS ou entregues desde o dia do mandato; o PR sai do que a spec registra, ou "PR não registrado". (j) "Tempo parado por falta de H1" é contado em dias, pelas datas do G0 PASS e do H1, sem fingir precisão de horas. (k) `confirm` sem `--via` grava "não informado". (l) Sem decisões e sem `--allow merge`, `mandate next`, `pr` e `pr-check` respondem como na SPEC-0128. | Casos que o contrato deixava em aberto | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 3 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (m) O passo do merge aparece até o G6 ser registrado, porque os arquivos não dizem se o merge já saiu: o texto manda conferir isso antes e, já feito, seguir para o G6. (n) Worktree que não dá para ler segura o merge da spec, que vai para `skipped`. (o) Mandato ativo só em outra worktree: `decide` grava lá, onde ele está. (p) O mesmo DEC-NN com conteúdo diferente em duas cópias aparece duas vezes no `report` e no `pr`, segura o merge, e `confirm` e `revert` o recusam, dizendo onde estão; estado diferente (pendente e confirmada) da mesma decisão não é conteúdo diferente. (q) `confirm` e `revert` conferem `approvers`; decisão já fechada não muda. Limite aceito: dois `decide` no mesmo instante podem repetir o número ou perder uma linha; o agente registra uma decisão por vez. | Pontos que o Test-writer levantou no G1 | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 3 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (r) `--allow merge` só vale com o mandato ativo em todas as cópias: no `report` de mandato vencido ou encerrado, o merge que falta aparece em "Precisa de você", como tarefa da pessoa, e nenhuma linha manda o agente fazê-lo. (s) Só o impedimento `spec` aberto pelo próprio `revert` (descrição que começa com "DEC-NN revertida por") conta como registro da reversão. (t) `--undo` é comparado sem pontuação nem caractere invisível: o que sobra sem letra, "não aplicável", "a definir", "pendente", "não é reversível" ou "não se desfaz" conta como ausente. A lista não é completa, e uma frase legítima parecida é recusada, com o motivo. (u) As opções de `pesquisa` são comparadas sem maiúsculas, acento composto, caractere invisível nem pontuação nas pontas. (v) `padrao` não aceita `.git/` nem `docs/mandates/`. (w) G5 ou H2 em N/A: o motivo em `skipped` diz que o merge é da pessoa e que, feito, falta registrar o G6. (x) O PR do bloco "Pronto" sai só do Deploy do Relatório de Entrega, como "PR #12", "pull request 12" ou link; com mais de um, a linha diz que são os PRs citados. (y) O bloco 4 diz no título que conta a espera inteira das specs do escopo, inclusive antes do mandato. (z) `decide`, `confirm` e `revert` mantêm o fim de linha do arquivo. No SKILL.md: rodar `decide` onde roda o `next`; no conflito de merge do mandato, manter as linhas dos dois lados e tirar só os marcadores; recomendar `approvers`. Limites aceitos: decisão em branch sem worktree não é lida, então o commit dela precisa entrar antes de remover a worktree; apagar a seção inteira ou preencher à mão todos os campos de uma confirmação não é percebido, e a prova é o histórico do git. | Primeira revisão (ACH-01 a ACH-08) | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 3 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (aa) O `report` nunca pede o merge, nem à pessoa, de spec com decisão revertida cujo impedimento não está nesta worktree, também com G5 ou H2 em N/A: a reversão aparece como motivo. (bb) `--undo` tem até 500 caracteres; acima disso é recusado com o motivo, e a conferência não fica lenta com texto repetitivo, nem no `decide` nem na leitura. (cc) No conflito do mandato, o SKILL.md manda deixar uma vez só o título, a nota e o cabeçalho; decisão fechada de dois jeitos diferentes vai para a pessoa. Limites aceitos: opções que só diferem por pontuação nas pontas ou por forma equivalente (`.NET` e `NET`, `x²` e `x2`) contam como iguais; "sem rollback" e formas em outra língua passam em `--undo`. | Segunda revisão (ACH-09 a ACH-12) | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
