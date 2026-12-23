---
id: SPEC-0131
title: "gluon-spec: achado grave ou repetido vira proteção automática"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent: SPEC-0124
depends_on: []
consumes_contract: []
contract_version: 3
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, docs/specs/sdd-config.yml, .claude-plugin/plugin.json]
adrs: [ADR-0001, ADR-0005, ADR-0019]
external: []
size: M
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0131 — gluon-spec: achado grave ou repetido vira proteção automática

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
Cada achado grave ou repetido (revisão, CI ou produção) fica registrado na spec e precisa terminar num destino: uma proteção automática, com prova de que ela pega o erro, ou um motivo aceito por uma pessoa. Sem destino, a spec não passa do G4. A ferramenta que faz a proteção rodar é sempre a do projeto.

## 2. Motivação & Escopo
**Motivação:** hoje o G4 guarda só o veredito, em texto livre. O achado é corrigido naquela spec e o mesmo erro pode voltar na seguinte, sem ninguém notar que se repetiu. Com mais trabalho feito por agentes, e depois sem a pessoa por perto (SPEC-0127), isso se multiplica.

**Objetivos (dentro do escopo):**
- Seção `Registro de Achados` na spec, escrita só pela ferramenta, como a de impedimentos.
- Comandos `finding` (registra), `guard` (dá o destino) e `guardrails` (lista tudo, com repetições e revisões vencidas).
- Repetição contada pela `Classe` do achado, somando todas as specs do projeto.
- Cobrança no G4, no `validate` e no `pr-check`, conforme a chave `guardrails.policy`.
- Prova da proteção gerada pela ferramenta: o comando do projeto falha no commit que tem a regra e ainda não tem a correção, e passa no atual, os dois em checkouts limpos.
- Referência nova `references/guardrails.md`: ordem de preferência dos destinos, como escrever a mensagem de erro, quando não criar regra, como aposentar uma, legado com baseline e exemplos de ferramentas por linguagem.
- Tabela de testes de arquitetura do `gates.md` com ArchUnitNET antes do NetArchTest, que não tem release no GitHub desde 2021.

**Não-objetivos (fora do escopo):**
- Escolher, instalar ou configurar linter: o projeto declara os comandos dele.
- Criar regra sozinho a partir do texto do achado.
- Diminuir a revisão independente do G4.
- Preencher achados de specs já entregues.
- Contagem de achados no `retro`: spec própria, depois que houver dados.

## 3. Dependências
- **Implementações necessárias:** N/A
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** `cmd_impede` e `cmd_resolve` já escrevem uma tabela na spec, com ID, validação e cobrança no `pr-check` (`impediments`, `validate_impediments`). O `gate G1 --at` já roda um comando num commit antigo, numa worktree temporária.

**Decisão:** o núcleo cobra o destino do achado, não a ferramenta. A proteção roda nos comandos que o projeto já declara (`lint`, `arch_test`, `test`, `security_scan`).

**Justificativa:** segue o padrão do Registro de Impedimentos e serve para qualquer linguagem, agente e CI. Sem nenhum linter, ainda valem API mais segura, tipo, teste, spec nova ou motivo. A prova é obrigatória porque agentes erram bastante ao escrever verificadores: 32% de acerto médio num benchmark ([CheckerBench](https://arxiv.org/abs/2610.07557), só o resumo lido).

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** ast-grep como motor padrão (boa regra com teste embutido, mas prende a skill a uma ferramenta e não cobre API nem comportamento; fica como exemplo na referência); arquivo único de achados do projeto (conflito entre worktrees); só orientar no `SKILL.md`, sem cobrança (é o que já não funciona hoje).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0019 (a ferramenta avisa que uma regra venceu, mas nunca apaga). A cópia em `tools/sdd/` é atualizada num PR próprio, depois do merge.

**Pesquisa (2026-12-23):**
- A ordem dos destinos, a contagem a partir da 2ª vez e a prova num erro real vêm da skill [`/correct`](https://github.com/cursor/plugins/blob/main/pstack/skills/correct/SKILL.md), ligada ao método da Lauren Tan ([palestra](https://ai.engineer/talks/O_zcc6Xl12g-all-code-is-slop-except-mine)).
- A mensagem que já ensina a correção é prática relatada pela [OpenAI](https://openai.com/index/harness-engineering/).
- Regra ruim precisa sair: o [Google](https://6826.csail.mit.edu/2020/papers/google-analysis-cacm.pdf) desliga o analisador que passa de 10% de avisos "não úteis" até melhorar.
- **Não verificado:** não foi achado estudo controlado que prove que "falha vira regra" reduz a repetição. Os 180 dias são proposta nossa.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** `guardrails` e `validate` leem só os arquivos de spec já carregados.
- **Segurança:** `guard --run` só aceita as chaves de verificação do contrato, nunca deploy nem um comando livre.
- **Privacidade e dados pessoais:** o achado descreve o erro, sem dado de cliente nem segredo; no modo privado o registro fica no `spec_root`.
- **Disponibilidade e resiliência:** as worktrees temporárias da prova são removidas mesmo com falha ou interrupção.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `spec_graph.py finding | guard | guardrails; sdd-config.yml: guardrails`

```text
Seção na spec (criada pelo `finding` quando não existe, antes do Relatório de Entrega):
## Registro de Achados
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |

finding SPEC-X --from review|ci|production --severity blocker|major|minor --class <slug> --what "..."
  → ACH-01; avisa quantas vezes a classe já apareceu, em quais specs e com qual proteção
  "Data" = data e hora em UTC, com segundos: 2026-12-23T14:05:31Z; outro formato é ERRO no validate
guard SPEC-X ACH-01 --with <tipo>:<referência> [--cwd <worktree>]
      (--run <chave> --red <commit> --rule <arquivo> | --proof "...")
  tipo: api | tipo | lint | arquitetura | teste | spec
  --run     chaves aceitas: build, test, lint, coverage, arch_test, test_integration, test_e2e, security_scan
            roda o comando da chave no commit --red (precisa falhar) e no HEAD (precisa passar), cada um
            num checkout temporário limpo: arquivo não versionado ou ignorado pelo git não entra na prova
            e grava: "lint: abc1234 exit 1 → def5678 exit 0 (regra: <arquivo>)"
            não passou no checkout limpo do HEAD → recusa, mostra a saída e sugere --proof
            (ex.: o projeto depende de algo que o git ignora)
            no --red, comando que não rodou (124, 126, 127) ou morto por sinal (exit >= 128) → recusa
  --red     commit que tem a regra e ainda não tem a correção; precisa ser ancestral do HEAD
  --rule    arquivo da regra; precisa existir e ser igual no --red e no HEAD: o que mudou foi o código
  --cwd     worktree de onde sai o HEAD da prova (padrão: a atual), como no `gate`; com mudança sem commit, recusa
  sem --run nem --proof, só `spec:` é aceito; --run sem --red ou sem --rule é recusado
  achado que já tem destino pode receber outro: a linha é trocada, e o anterior fica no git
  --proof   texto livre, gravado com a marca "(manual)"
  spec:SPEC-NNNN dispensa prova; a spec citada precisa existir
guard SPEC-X ACH-01 --none "motivo" --accepted-by <pessoa>
guardrails [--due] [--json]   classes, repetições, destinos e revisões vencidas; sai sempre com 0
  --json: {"classes": [{"class", "count", "findings": [{"spec", "id", "severity", "guard", "review_at", "due"}]}]}
"Revisar em" = data do `guard` + review_days, em todo destino, menos `spec:` ("—")
repetição: a contagem inclui o achado novo, e só ele passa a pedir destino; os anteriores não mudam.
  A ordem é a de "Data"; empate no mesmo segundo: por spec e depois por ID

guardrails:                        # sdd-config.yml
  policy: fail                     # off | warn | fail
  severities: [blocker, major]     # sempre pedem destino
  repeat_threshold: 2              # a partir desta vez a classe pede destino, com qualquer severidade; 0 desliga
  review_days: 180                 # 0 desliga a data de revisão

Sem a chave: policy warn, os outros valores como acima. Modelo de projeto novo e este repositório: fail.
Achado pendente = pede destino e não tem.
  warn → aviso no gate G4, no validate e no pr-check
  fail → G4 = FAIL; validate dá ERRO em spec implemented; pr-check reprova
  off  → nada é cobrado nem avisado; a tabela continua sendo validada
G4 reprovado no histórico sem nenhum achado → aviso, só em spec approved ou in-progress e com política diferente de off
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Achado novo | dados válidos | linha ACH-NN; cria a seção se faltar | UT-01 |
| Dado inválido | origem, severidade ou classe fora do formato | erro que diz o campo; nada é escrito | UT-02 |
| Classe repetida | mesma classe em outra spec, com severidade `minor` | avisa onde e com qual proteção; passa a pedir destino | UT-03 |
| Repetição no mesmo dia | o segundo achado do dia está numa spec de número menor | cobra o segundo, não o primeiro | UT-17 |
| Data sem hora | tabela com "Data" fora do formato | `validate` dá erro e cita o achado | UT-17 |
| Prova pela ferramenta | comando falha no `--red` e passa no HEAD | destino e prova gravados, com data de revisão | UT-04, IT-01 |
| Proteção que não protege | comando passa no `--red`, ou falha no HEAD | erro que diz qual lado; nada é escrito | UT-05 |
| Regra que não estava lá | `--rule` ausente no `--red`, diferente entre os commits ou não informado | erro que diz o motivo; nada é escrito | UT-05 |
| Passa só na pasta da pessoa | o comando depende de arquivo não versionado ou ignorado pelo git | recusa, mostra a saída e sugere `--proof`; nada é escrito | UT-18 |
| Commit de outra linha | `--red` que não é ancestral do HEAD | recusa; nada é escrito | UT-19 |
| Comando morto | exit 128 ou maior no `--red` | recusa; nada é escrito | UT-20 |
| Mudança sem commit | `--run` com árvore suja | recusa; nada é escrito | UT-06 |
| Trocar o destino | `guard` num achado que já tem destino | a linha passa ao destino novo, com data nova | UT-07 |
| Chave ou commit inválido | chave sem comando ou commit que não existe | erro; nada é escrito | UT-06 |
| Prova manual | `--proof` | gravada com "(manual)" | UT-07 |
| Sem regra | `--none` com e sem `--accepted-by` | grava com o nome; sem o nome, erro | UT-08 |
| Vira spec | `spec:SPEC-NNNN` que existe e que não existe | grava; ou erro | UT-09 |
| Pendente com `fail` | achado `major` sem destino | G4 reprova citando o ACH; `pr-check` reprova; `validate` dá erro se `implemented` | UT-10, IT-01 |
| Pendente com `warn`, `off` ou sem a chave | mesmo achado | aviso; nada; aviso | UT-11 |
| Achado leve e único | `minor`, primeira vez | não pede destino | UT-12 |
| Lista | `guardrails`, `--due` e `--json` | classes com contagem, destinos e revisões vencidas | UT-13 |
| Reprovação sem registro | G4 com FAIL no histórico e nenhum achado | aviso no `validate` em spec `approved` ou `in-progress`; nada em spec entregue ou com `off` | UT-14 |
| Specs antigas | spec sem a seção | nenhum aviso ou erro novo | UT-15 |
| Configuração inválida | `policy`, severidade ou número fora do aceito | `validate` reprova e diz a chave | UT-16 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde, com uma exceção: o teste de caracterização do histórico de gates (da SPEC-0078) passa a usar `guardrails` com `policy: off`, porque monta um G4 reprovado sem achado, caso em que o UT-14 manda avisar (Emenda 3).

### 7.2 Testes Unitários
- **UT-01** — Dada uma spec com e sem a seção, quando `finding` roda, então a linha ACH-NN aparece na seção certa e o resto do arquivo não muda.
- **UT-02** — Dada cada entrada inválida, quando `finding` roda, então sai com erro que cita o campo e o arquivo não muda.
- **UT-03** — Dada uma classe já registrada em outra spec, quando chega de novo como `minor`, então avisa a spec e a proteção anteriores, e o achado fica pendente.
- **UT-04** — Dado um comando que falha no commit `--red` e passa no HEAD, quando `guard --run` roda, então grava destino, prova com os dois commits e a data de revisão.
- **UT-05** — Dado um comando que passa no `--red` ou falha no HEAD, quando `guard --run` roda, então recusa, diz o lado e não grava; o mesmo se o arquivo de `--rule` não existe no `--red` ou mudou depois dele.
- **UT-06** — Dada uma chave sem comando, um commit que não existe, `--run` sem `--red` ou `--rule`, ou árvore suja, quando `guard --run` roda, então recusa e não grava.
- **UT-07** — Dado `--proof`, quando `guard` roda, então a prova é gravada com "(manual)"; um segundo `guard` troca o destino e a data.
- **UT-08** — Dado `--none`, quando falta `--accepted-by`, então recusa; com ele, grava o motivo e o nome.
- **UT-09** — Dado `spec:SPEC-NNNN`, quando a spec não existe, então recusa; quando existe, grava sem pedir prova.
- **UT-10** — Dado `policy: fail` e um achado pendente, quando rodam o G4, o `pr-check` e o `validate` com a spec `implemented`, então os três reprovam e citam o achado.
- **UT-11** — Dado o mesmo achado, quando a política é `warn`, `off` ou não existe, então há aviso, nada e aviso.
- **UT-12** — Dado um achado `minor` de classe inédita, quando o G4 roda com `fail`, então ele não é cobrado.
- **UT-13** — Dados achados em três specs, quando `guardrails` roda, então mostra contagem por classe, destinos e, com `--due`, só as revisões vencidas; `--json` traz os mesmos dados.
- **UT-14** — Dada uma spec com G4 reprovado no histórico e sem achados, quando `validate` roda, então avisa em `approved` e `in-progress`, e não avisa em `implemented` nem com `off`.
- **UT-15** — Dada uma spec sem a seção e sem reprovação no G4, quando `validate` roda com `fail`, então a saída é igual à de hoje.
- **UT-16** — Dada cada configuração inválida, quando `validate` roda, então reprova e diz a chave.

- **UT-17** — Dados dois achados da mesma classe no mesmo dia, o primeiro numa spec de número maior, quando a cobrança roda, então só o segundo pede destino; "Data" sem hora é erro no `validate`.
- **UT-18** — Dado um comando que só passa no HEAD por causa de um arquivo ignorado pelo git, quando `guard --run` roda, então recusa, sugere `--proof`, não grava e não deixa worktree para trás.
- **UT-19** — Dado um `--red` de outra linha do histórico, quando `guard --run` roda, então recusa e não grava.
- **UT-20** — Dado um comando que termina com exit 128 ou maior no `--red`, quando `guard --run` roda, então recusa e não grava.

### 7.3 Testes de Integração
- **IT-01** — Num repositório git temporário: um achado `major` reprova o G4; o commit da regra falha, o da correção passa, `guard --run` grava a prova, e o G4 e o `pr-check` passam.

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
- **Compatibilidade:** sem a chave, só avisos e só nas specs que têm achados; specs antigas não mudam.
- **Observabilidade:** `guardrails` mostra o que se repete e o que venceu.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
Nenhuma

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: comportamento**
- [x] Red: UT-01 a UT-16 e IT-01 em `skills/gluon-spec/tests/test_findings.py`, com a tag `SPEC-0131:<ID>`, falhando pelo motivo certo
- [x] Red (Emenda 4): UT-17 a UT-20 no mesmo arquivo, falhando pelo motivo certo
- [x] Green (Emenda 4): ordem por data e hora, prova em checkouts limpos, `--red` ancestral e morte por sinal
- [x] Green: `finding`, `guard`, `guardrails`, a cobrança no G4, `validate` e `pr-check`, e `references/guardrails.md`
- [x] Green: `SKILL.md`, `gates.md`, modelo do `sdd-config`, CHANGELOG e `sdd-config.yml` deste repositório

**Fase final: integração e documentação**
- [x] Validar: lint, suíte e arquitetura (G2/G3)
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Relatório de Entrega (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — 6611b96 | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=35, skipped=1)) — edc7e29 | 2026-12-23 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — c451179 | 2026-12-23 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 8578b57 | 2026-12-23 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em c451179, sem blocker nem major; 2 minor com destino na SPEC-0138 — 4264297 | 2026-12-23 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 69ed4d3 | 2026-12-23 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-23 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-23 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — a9c29d0 | 2026-12-23 |

### Histórico de reprovações
- G4 FAIL 2026-12-23 — Reviewer independente: CHANGES_REQUESTED em 34898fe — 2 major (ID de outra spec no plano de testes; prova roda na raiz do git quando o projeto fica em subpasta) e 4 minor — 1eb442f
- G4 PASS 2026-12-23 — depois de 1 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|
| IMP-01 | 2026-12-23 | G2 | spec | O teste SPEC-0078:CH-02 (skills/gluon-spec/tests/test_gate_history.py) exige a mesma saída do validate com e sem histórico de reprovações, mas o contrato v2 (UT-14) manda avisar quando há G4 reprovado sem achado; a seção 7.1 afirmava que a suíte atual continuaria verde | suíte da gluon-spec em 556a332: 326 testes, só este falha, e a única diferença é o aviso novo; com guardrails policy off o teste passa | thomas (emenda) | Emenda 3 — SPEC-0078:CH-02 roda com guardrails policy off | 2026-12-23 |
| IMP-02 | 2026-12-23 | G4 | spec | Revisão independente em 556a332 (CHANGES_REQUESTED): a tabela só guarda o dia, então dois achados da mesma classe no mesmo dia podem cobrar a spec errada; e o guard compara um checkout limpo no --red com a pasta da pessoa no HEAD, então arquivo não versionado ou dependência ignorada pelo git viram prova falsa | os três casos reproduzidos pela CLI em projetos temporários | thomas (emenda) | Emenda 4 — Data com hora em UTC, prova em checkouts limpos, --red ancestral do HEAD e morte por sinal recusada | 2026-12-23 |

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-23T11:30:44Z | review | major | repeticao-ordem-ambigua | 556a332: achados da mesma classe no mesmo dia cobravam a spec errada, porque a tabela só guardava o dia | teste:skills/gluon-spec/tests/test_findings.py::test_same_day_charges_the_second_finding | falha em f4904cf, passa em 5ee73b9 (manual) | 2027-06-21 |
| ACH-02 | 2026-12-23T11:30:44Z | review | major | prova-com-arquivo-fora-do-git | 556a332: o guard rodava o HEAD na pasta da pessoa, e arquivo não versionado fazia a prova passar | teste:skills/gluon-spec/tests/test_findings.py::test_run_refuses_a_command_that_only_passes_in_this_folder | falha em f4904cf, passa em 5ee73b9 (manual) | 2027-06-21 |
| ACH-03 | 2026-12-23T11:30:44Z | review | major | prova-com-arquivo-fora-do-git | 556a332: dependência ignorada pelo git fazia o --red falhar pelo ambiente, e não pela regra | teste:skills/gluon-spec/tests/test_findings.py::test_run_refuses_a_command_that_only_passes_in_this_folder | falha em f4904cf, passa em 5ee73b9 (caso do arquivo ignorado pelo git) (manual) | 2027-06-21 |
| ACH-04 | 2026-12-23T11:30:45Z | review | major | id-de-outra-spec-no-plano | 34898fe: citar SPEC-0078:CH-02 na seção 7 faz o verify cobrar CH-02 desta spec | spec:SPEC-0136 | — | — |
| ACH-05 | 2026-12-23T11:30:45Z | review | major | prova-fora-do-projeto | 34898fe: com o projeto numa subpasta do repositório, o guard roda o comando na raiz do git | teste:skills/gluon-spec/tests/test_findings.py::test_run_ignores_a_same_name_script_at_the_repository_root | falha em a4152a9, passa em 5ee73b9; também test_run_in_a_project_inside_a_subfolder (manual) | 2027-06-21 |
| ACH-06 | 2026-12-23T11:30:45Z | review | minor | repeticao-ordem-ambigua | 34898fe: dois finding no mesmo segundo podem cobrar o achado anterior | teste:skills/gluon-spec/tests/test_findings.py::test_two_findings_in_a_row_charge_only_the_second | falha em a4152a9, passa em 5ee73b9 (manual) | 2027-06-21 |
| ACH-07 | 2026-12-23T11:30:45Z | review | minor | limpeza-incompleta | 34898fe: hook post-checkout que falha deixa registro de worktree | teste:skills/gluon-spec/tests/test_findings.py::test_checkout_hook_does_not_touch_the_proof | falha em a4152a9, passa em 5ee73b9 (manual) | 2027-06-21 |
| ACH-08 | 2026-12-23T11:30:45Z | review | minor | limpeza-incompleta | 34898fe: SIGTERM durante a limpeza deixa a worktree temporária | teste:skills/gluon-spec/tests/test_findings.py::test_interrupted_cleanup_still_finishes | falha em a4152a9, passa em 5ee73b9 (manual) | 2027-06-21 |
| ACH-09 | 2026-12-23T11:30:45Z | review | minor | regra-sem-teste | 34898fe: seis regras quebradas de propósito não eram pegas por test_findings.py | teste:skills/gluon-spec/tests/test_findings.py::test_interruption_stops_the_whole_command | quebras plantadas pelo Test-writer em a4152a9 e pegas pelos testes novos (manual) | 2027-06-21 |
| ACH-10 | 2026-12-23T11:53:50Z | review | minor | prova-fora-do-projeto | c451179: gate --run --cwd na raiz da worktree roda na raiz do git quando o projeto fica em subpasta; já existia na main | spec:SPEC-0138 | — | — |
| ACH-11 | 2026-12-23T11:53:50Z | review | minor | regra-sem-teste | c451179: nenhum teste cobre o verify do gate G1 --at procurando tags no repositório inteiro | spec:SPEC-0138 | — | — |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
Cada achado grave ou repetido, vindo da revisão, do CI ou da produção, fica registrado na spec e precisa de um destino: uma proteção automática com prova, uma spec nova ou um motivo aceito por uma pessoa.
- **`finding`** registra o achado e avisa quando a mesma classe de erro já apareceu no projeto.
- **`guard`** dá o destino. Com `--run`, a ferramenta gera a prova: o comando do projeto falha no commit que tem a regra e ainda não tem a correção, e passa no atual, os dois em checkouts limpos.
- **`guardrails`** lista classes, repetições, destinos e revisões vencidas, também em JSON.
- **Cobrança configurável** (`guardrails.policy`): `fail` reprova o G4 e o `pr-check`; `warn` só avisa, e é o padrão sem a chave; `off` não cobra. Specs sem achados não mudam.

`gluon-spec` 2026.12.3 e plugin 2026.12.10. Este repositório passa a usar `policy: fail`.

### Como foi feito
- **`scripts/spec_graph.py`:** os três comandos, a cobrança em `validate`, G4 e `pr-check`, e a prova em worktrees temporárias, removidas mesmo com falha ou interrupção.
- **`references/guardrails.md`:** ordem de preferência dos destinos, prova, mensagem que ensina, quando não criar regra, legado e revisão.
- **Emendas:** 2 (pontos vagos do contrato), 3 (um teste antigo passa a rodar com `policy: off`) e 4 (contrato v3: data com hora e prova em checkouts limpos).
- **Três revisões independentes.** As duas primeiras pediram mudanças, e os 11 achados estão no Registro de Achados, feito com os próprios comandos: 8 viraram teste e 3 viraram as SPEC-0136 e SPEC-0138.
- **Corrigido junto:** `gate G1 --at` em projeto que fica numa subpasta, e a limpeza dele quando é interrompido.
- **Limites aceitos:**
  - a ferramenta não sabe se o arquivo de `--rule` é mesmo o da regra; quem confere é o revisor;
  - projeto que depende de algo ignorado pelo git só consegue prova automática se o comando instalar a dependência; senão, `--proof`;
  - `policy:fail`, sem espaço, é ignorado pelo leitor de YAML, e vale `warn`;
  - um achado gravado por máquina com relógio adiantado pode ser cobrado no lugar do seguinte;
  - não testado em Windows nem macOS.

### Prova de Correção
N/A — `type: feature`. Red em edc7e29 (G1), f4904cf (Emenda 4) e a4152a9 (segunda revisão); green em 5ee73b9 (G2 em c451179).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Dada uma spec com e sem a seção, quando `finding` roda, então a linha ACH-NN aparece na seção certa e o resto do arquivo não muda | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-02 | Dada cada entrada inválida, quando `finding` roda, então sai com erro que cita o campo e o arquivo não muda | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-03 | Dada uma classe já registrada em outra spec, quando chega de novo como `minor`, então avisa a spec e a proteção anteriores, e o achado fica pendente | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-04 | Dado um comando que falha no commit `--red` e passa no HEAD, quando `guard --run` roda, então grava destino, prova com os dois commits e a data de revisão | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-05 | Dado um comando que passa no `--red` ou falha no HEAD, quando `guard --run` roda, então recusa, diz o lado e não grava; o mesmo se o arquivo de `--rule` não existe no `--red` ou mudou depois dele | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-06 | Dada uma chave sem comando, um commit que não existe, `--run` sem `--red` ou `--rule`, ou árvore suja, quando `guard --run` roda, então recusa e não grava | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-07 | Dado `--proof`, quando `guard` roda, então a prova é gravada com "(manual)"; um segundo `guard` troca o destino e a data | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-08 | Dado `--none`, quando falta `--accepted-by`, então recusa; com ele, grava o motivo e o nome | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-09 | Dado `spec:SPEC-NNNN`, quando a spec não existe, então recusa; quando existe, grava sem pedir prova | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-10 | Dado `policy: fail` e um achado pendente, quando rodam o G4, o `pr-check` e o `validate` com a spec `implemented`, então os três reprovam e citam o achado | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-11 | Dado o mesmo achado, quando a política é `warn`, `off` ou não existe, então há aviso, nada e aviso | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-12 | Dado um achado `minor` de classe inédita, quando o G4 roda com `fail`, então ele não é cobrado | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-13 | Dados achados em três specs, quando `guardrails` roda, então mostra contagem por classe, destinos e, com `--due`, só as revisões vencidas; `--json` traz os mesmos dados | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-14 | Dada uma spec com G4 reprovado no histórico e sem achados, quando `validate` roda, então avisa em `approved` e `in-progress`, e não avisa em `implemented` nem com `off` | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-15 | Dada uma spec sem a seção e sem reprovação no G4, quando `validate` roda com `fail`, então a saída é igual à de hoje | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-16 | Dada cada configuração inválida, quando `validate` roda, então reprova e diz a chave | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-17 | Dados dois achados da mesma classe no mesmo dia, o primeiro numa spec de número maior, quando a cobrança roda, então só o segundo pede destino; "Data" sem hora é erro no `validate` | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-18 | Dado um comando que só passa no HEAD por causa de um arquivo ignorado pelo git, quando `guard --run` roda, então recusa, sugere `--proof`, não grava e não deixa worktree para trás | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-19 | Dado um `--red` de outra linha do histórico, quando `guard --run` roda, então recusa e não grava | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| UT-20 | Dado um comando que termina com exit 128 ou maior no `--red`, quando `guard --run` roda, então recusa e não grava | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |
| IT-01 | Num repositório git temporário: um achado `major` reprova o G4; o commit da regra falha, o da correção passa, `guard --run` grava a prova, e o G4 e o `pr-check` passam | PASS | `skills/gluon-spec/tests/test_findings.py` (58 testes); G2 PASS em c451179; G5 PASS em 69ed4d3; G4 `verify` |

**Desempenho:** o `validate` com 130 specs de 20 achados cada leva cerca de 0,3 s, medido na revisão.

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
Sem deploy: chega pelo plugin `fermion` 2026.12.10 depois do merge. G5 PASS em 69ed4d3; CI verde no PR #102 em a8435a6 (`ci (3.9)`, `ci (3.15)` e `sdd`, execuções 51328210196 e 51328210272).

### Pendências
- SPEC-0136: citar no plano o teste de outra spec sem que ele seja cobrado.
- SPEC-0138: gates na pasta certa quando o projeto fica numa subpasta do repositório.
- PR próprio, depois do merge, para atualizar a cópia em `tools/sdd/` (ADR-0005). Só então os gates deste repositório cobram os achados.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0131`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 2 | 2026-12-23 | Prova exige o arquivo da regra igual nos dois commits (`--rule`) e árvore limpa, com `--cwd`; repetição cobra só o achado novo, contando com ele, e `0` desliga; destino pode ser trocado; formato do `--json`; "Revisar em" em todo destino menos `spec:`; specs entregues não ganham aviso | Pontos vagos achados ao escrever os testes; sem o arquivo da regra, um commit anterior a ela serviria de prova falsa | Nenhuma (a SPEC-0134 depende da implementação, sem fixar a versão do contrato) | thomas (2026-12-23, no chat) |
| 3 (sem mudança de contrato público) | 2026-12-23 | O teste SPEC-0078:CH-02 (`skills/gluon-spec/tests/test_gate_history.py`) roda com `guardrails` `policy: off`; a seção 7.1 registra a exceção | IMP-01: o teste exigia saída idêntica do `validate` no caso em que o UT-14 manda avisar | SPEC-0078 (implemented; a proteção não muda: o histórico continua invisível para a leitura dos gates) | thomas (2026-12-23, no chat) |
| 4 (contrato v3) | 2026-12-23 | "Data" do achado guarda data e hora em UTC; `guard --run` roda o HEAD também num checkout limpo; `--red` precisa ser ancestral do HEAD; comando morto por sinal no `--red` é recusado; chaves aceitas em `--run` escritas no contrato; UT-17 a UT-20 | IMP-02: a revisão mostrou que a repetição no mesmo dia podia cobrar a spec errada e que arquivo fora do git virava prova falsa | Nenhuma | thomas (2026-12-23, no chat: "tá tudo aprovado, atua como se já existisse o piloto automático") |
