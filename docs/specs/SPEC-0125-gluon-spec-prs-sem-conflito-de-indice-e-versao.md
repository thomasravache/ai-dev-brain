---
id: SPEC-0125
title: "gluon-spec: PRs sem conflito de índice e versão"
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
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, docs/specs/sdd-config.yml, docs/adr/**, tests/plugin/**, scripts/**, .github/workflows/ci.yml, AGENTS.md, README.md, .claude-plugin/plugin.json]
adrs: [ADR-0001, ADR-0005, ADR-0031]
external: []
size: M
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0125 — gluon-spec: PRs sem conflito de índice e versão

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
Vários PRs abertos ao mesmo tempo deixam de conflitar por causa do `INDEX.md`, do CHANGELOG e dos números de versão. Esses arquivos passam a mudar só num **PR de versão**, gerado por um comando.

## 2. Motivação & Escopo
**Motivação:** todo PR regrava o `INDEX.md` e sobe a versão do plugin. Em 2026-12, o PR #96 conflitou duas vezes com a `main`: na primeira, em `plugin.json` e `INDEX.md`; na segunda, no `INDEX.md`, com a mesma versão já usada na `main`. Com o modo autônomo abrindo vários PRs, isso se repetiria a cada merge.

**Objetivos (dentro do escopo):**
- Chave `index_policy: commit | release` no `sdd-config.yml` (`commit` é o de hoje e continua o padrão).
- Comando `release`: regenera o índice, monta as entradas do CHANGELOG a partir das specs fechadas desde a última versão e roda o comando de versão do projeto.
- Neste repositório: script que sobe a versão do plugin e das skills que mudaram, e a checagem da SPEC-0056 adaptada à regra nova.

**Não-objetivos (fora do escopo):**
- Publicar em marketplace, criar tag ou fazer o merge do PR de versão.
- Resolver conflito de código entre specs (isso é papel de `touches` e das ondas).

## 3. Dependências
- **Implementações necessárias:** N/A
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** o `index` grava o arquivo inteiro a cada mudança de status, e o ADR-0005 e a SPEC-0056 pedem a versão no mesmo PR da mudança.

**Decisão:** tirar dos PRs comuns tudo o que é gerado ou é contador global e concentrar num PR de versão, montado só com o que já está nas specs (`report --changelog`).

**Justificativa:** é o modelo de "PR de versão" usado no mercado (documentações lidas em 2026-12-23):
- O [release-please](https://github.com/googleapis/release-please) mantém um PR com a versão e o CHANGELOG e o atualiza conforme o trabalho entra.
- O [Changesets](https://github.com/changesets/action/blob/main/version/README.md) cria ou atualiza um PR com as versões.
- O [towncrier](https://towncrier.readthedocs.io/en/stable/) nasceu para evitar conflito no arquivo único de mudanças: cada mudança tem o seu fragmento, e o arquivo final é montado na versão.

Aqui a spec já guarda o texto da mudança e faz o papel do fragmento. Não adotamos as ferramentas porque duas exigem Node e as três trazem um formato próprio; quem já usa uma delas pode chamá-la em `release_prepare`.

**Desvio do padrão existente:** muda a regra de versão do ADR-0005 e a SPEC-0056; decidido no ADR-0031, aprovado junto com esta spec.

**Alternativas descartadas:** `merge=union` no `.gitattributes` (duplica linhas e não resolve número de versão); não versionar o índice (some da leitura no site do repositório); robô que commita na `main` (fere o mandato 7).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0031 (PR de versão).

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** N/A — comando local e raro.
- **Segurança:** o comando de versão vem do `sdd-config.yml` do próprio projeto, como os comandos dos gates.
- **Privacidade e dados pessoais:** N/A — nenhum dado pessoal além do nome de quem aprova, que a spec já registra.
- **Disponibilidade e resiliência:** `release` com árvore suja ou sem specs novas não grava nada.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `spec_graph.py release [--dry-run]`

```text
sdd-config.yml
  index_policy: commit | release        # padrão: commit
  release_marker: "<arquivo>"           # o último commit que mudou este arquivo marca a última versão
  release_prepare: "<comando>"          # opcional; recebe SDD_RELEASE_SPECS="SPEC-0125 SPEC-0126"

spec_graph.py release [--dry-run]
  exit 0  índice regenerado, entradas de CHANGELOG impressas ou gravadas, release_prepare executado
  exit 1  release_prepare falhou (nada é commitado)
  exit 3  nenhuma spec fechada desde a última versão
  exit 2  árvore suja, index_policy inválida, ou release_marker ausente ou fora do git
specs da versão = as que passaram a `implemented` depois do commit do release_marker
                  + com index_policy: release, as `implemented` que o INDEX.md da HEAD ainda não mostra assim
falha, estouro do tempo ou interrupção do release_prepare → exit diferente de 0; voltam só o INDEX.md e o CHANGELOG
                  que o próprio release escreveu, e só se ninguém mexeu neles depois; o release nunca reverte
                  outro arquivo: lista o que mudou e mostra o comando do git para desfazer
release_prepare que faz commit ou troca de branch → exit 1, nada volta, a mensagem diz o que houve e como desfazer
clone raso, git status que falha ou CHANGELOG ilegível → exit 2, nada gravado
index_policy: release → set, gate e index não tocam no INDEX.md fora do release; `index --stdout` mostra o atual
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| PR comum | `index_policy: release`, `set` e `gate` | `INDEX.md` não muda | UT-01 |
| Compatibilidade | sem a chave | comportamento de hoje | UT-02 |
| Versão | specs fechadas desde a última | índice, entradas e `release_prepare` com a lista de specs | UT-03, IT-01 |
| Nada a versionar | nenhuma spec nova | exit 3, nada gravado | UT-04 |
| Marcador inválido | sem `release_marker` ou arquivo fora do git | exit 2, diz a chave | UT-06 |
| Falha | `release_prepare` com exit diferente de 0, tempo esgotado ou interrupção | sai com erro e o motivo; índice e CHANGELOG voltam; o resto fica e é listado | UT-05 |
| Versão deste repositório | skills mudadas desde a última versão | script sobe o plugin e só as skills que mudaram, fecha os CHANGELOGs e atualiza `tools/sdd/` | UT-07 |
| Checagem da versão | `index_policy: release` | PR comum passa sem subir a versão; PR de versão precisa subir e não leva outra mudança | UT-08 |
| Nada some | PR de versão com squash ou rebase, ou marcador mudado por outro motivo | spec fechada em paralelo entra na versão seguinte | UT-09 |
| Trabalho da pessoa | `git status` falha, submódulo, arquivo em `assume-unchanged` ou editado durante o comando | nenhum arquivo que o `release` não escreveu é tocado | UT-10 |
| Comando que commita | HEAD ou branch muda durante o `release_prepare` | exit 1 e aviso de como desfazer | UT-11 |
| Dois PRs | duas branches com specs diferentes | as duas entram na base sem conflito | IT-02 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — Dado `index_policy: release`, quando `set` e `gate` rodam, então o `INDEX.md` fica igual.
- **UT-02** — Dado um projeto sem a chave, quando `index` roda, então grava como hoje.
- **UT-03** — Dadas duas specs fechadas desde a última versão, quando `release --dry-run` roda, então lista as duas e não grava nada.
- **UT-04** — Dado nenhum fechamento novo, quando `release` roda, então sai com 3.
- **UT-05** — Dado `release_prepare` que falha, estoura o tempo ou é interrompido, quando `release` roda, então sai com erro, o índice e o CHANGELOG voltam byte a byte e o que o comando mudou fica listado com o comando para desfazer.
- **UT-06** — Dado um projeto sem `release_marker` ou com um arquivo fora do git, quando `release` roda, então sai com 2 e diz a chave.
- **UT-07** — Dado este repositório copiado para um temporário com uma skill mudada, quando o script de versão roda, então sobem a versão do plugin e a dessa skill, contando desde a última vez que a constante dela mudou; as outras ficam iguais e o CHANGELOG dela ganha a seção da versão.
- **UT-08** — Dada a política `release`, a checagem da SPEC-0056 aceita PR comum sem versão nova e reprova PR de versão que não sobe ou que muda comportamento; sem a política, vale a regra de hoje.

- **UT-09** — Dada uma spec fechada na base enquanto o PR de versão estava aberto, quando ele entra por squash ou rebase, então o `release` seguinte lista essa spec; sem `INDEX.md` na HEAD, vale só o marcador.
- **UT-10** — Dado trabalho da pessoa em submódulo, em arquivo que o `git status` não mostra ou editado durante o comando, quando o `release` falha, então o conteúdo continua no lugar.
- **UT-11** — Dado um `release_prepare` que faz commit ou troca de branch, quando termina com ou sem erro, então o `release` sai com 1, não restaura nada e diz o commit anterior.

### 7.3 Testes de Integração
- **IT-01** — Num repositório git temporário, `release` grava índice e CHANGELOG e chama o comando com `SDD_RELEASE_SPECS`.
- **IT-02** — Duas branches criadas do mesmo ponto, cada uma fechando uma spec, são mescladas em sequência sem conflito.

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
- **Compatibilidade:** projetos sem a chave não mudam; neste repositório, a checagem da SPEC-0056 passa a exigir a versão só no PR de versão.
- **Observabilidade:** mensagens da CLI e a evidência nos gates.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
- [x] Quem usa o plugin só recebe a mudança quando o PR de versão entra. Tudo bem? — Sim, com o agente abrindo esse PR no fim de cada leva (thomas, 2026-12-23)
- [x] Como marcar a última versão: tag do git ou o histórico? — O commit que mudou a versão, sem depender de tag (thomas, 2026-12-23)

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: comportamento**
- [x] Red: UT-01 a UT-11, IT-01 e IT-02, com a tag `SPEC-0125:<ID>`, falhando pelo motivo certo
- [x] Green: `index_policy`, `release` e o script de versão deste repositório, com a checagem da SPEC-0056 adaptada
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
| G0 Spec | PASS | validate: 0 erro(s) — 31f6748 | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=53, skipped=1)) — 9801d1a | 2026-12-23 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 1ce0ffa | 2026-12-23 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 1eb7f50 | 2026-12-23 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em 1ce0ffa, depois de CHANGES_REQUESTED em 9e31f57 e 27bcdab; 23 achados com proteção — b8d7e5d | 2026-12-23 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — aced9bc | 2026-12-23 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-23 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-23 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — bf63e1e | 2026-12-23 |

### Histórico de reprovações
- G4 FAIL 2026-12-23 — Reviewer independente: CHANGES_REQUESTED em 9e31f57, 4 majors e 6 minors (ACH-01 a ACH-10) — 9e31f57
- G4 FAIL 2026-12-23 — Reviewer independente: CHANGES_REQUESTED em 27bcdab, 2 majors e 4 minors registrados (ACH-11 a ACH-16) — 27bcdab
- G4 PASS 2026-12-23 — depois de 2 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-23T18:22:28Z | review | major | perda-de-trabalho | 9e31f57: release que falha reverte trabalho da pessoa quando o git status falha ou o arquivo está em assume-unchanged | teste:skills/gluon-spec/tests/test_release.py::test_git_status_that_fails_stops_the_release | falhou em ebe50f5, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-02 | 2026-12-23T18:22:28Z | review | major | restauracao-incompleta | 9e31f57: release_prepare que faz commit ou troca de branch não é desfeito, e a mensagem diz que tudo voltou | teste:skills/gluon-spec/tests/test_release.py::test_command_that_commits_or_switches_branch | falhou em ebe50f5, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-03 | 2026-12-23T18:22:29Z | review | major | checagem-contornavel | 9e31f57: PR de versão aceita tools/sdd/spec_graph.py diferente do script ou apagado | teste:tests/plugin/test_release_version.py::test_version_pr_needs_the_tool_copy_equal_to_the_script | falhou em ebe50f5, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-04 | 2026-12-23T18:22:29Z | review | major | spec-some-da-versao | 9e31f57: com squash ou rebase do PR de versão, ou commit que só muda o marcador, spec fechada em paralelo some sem aviso | teste:skills/gluon-spec/tests/test_release.py::test_delivery_parallel_to_the_version_pr_is_not_lost | falhou em ebe50f5, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-05 | 2026-12-23T18:22:29Z | review | minor | omissao-sem-aviso | 9e31f57: spec fora do CHANGELOG, por já citada ou sem skill nos touches, sem nenhuma mensagem | teste:tests/plugin/test_release_version.py::test_spec_without_a_new_entry_is_listed_with_the_reason | falhou em ebe50f5, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-06 | 2026-12-23T18:22:29Z | review | minor | regra-sem-teste | 9e31f57: interrupção, GIT_LITERAL_PATHSPECS, HEAD:./ e INDEX.md ignorado pelo git sem teste que pegue a quebra | teste:skills/gluon-spec/tests/test_release.py::test_marker_and_index_are_the_ones_of_the_project | falha com a regra quebrada de propósito numa cópia; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-07 | 2026-12-23T18:22:29Z | review | minor | mensagem-enganosa | 9e31f57: restauração que falha diz também que os arquivos voltaram | teste:skills/gluon-spec/tests/test_release.py::test_only_what_the_command_did_is_left | falhou em 952e0cd, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-08 | 2026-12-23T18:22:29Z | review | minor | erro-sem-tratamento | 9e31f57: CHANGELOG fora de UTF-8 dá traceback e exit 1; clone raso lê o marcador errado | teste:skills/gluon-spec/tests/test_release.py::test_unreadable_changelog_is_refused | falhou em ebe50f5, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-09 | 2026-12-23T18:22:30Z | review | minor | edicao-concorrente | 9e31f57: arquivo editado pela pessoa enquanto o release_prepare roda é revertido se ele falhar | teste:skills/gluon-spec/tests/test_release.py::test_interruption_and_time_limit | falhou em 952e0cd, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-10 | 2026-12-23T18:22:30Z | review | minor | documentacao-desatualizada | 9e31f57: multi-agent.md diz que o índice fica sempre atual e o README promete checagem que a CI não faz | teste:skills/gluon-spec/tests/test_release.py::test_guides_say_when_the_index_is_written | falha com os textos de 9e31f57 numa cópia; passa em 5537e43 (manual) | 2027-06-21 |
| ACH-11 | 2026-12-23T18:48:04Z | review | major | perda-de-trabalho | 27bcdab: com submodule.recurse=true, a restauração apaga trabalho dentro do submódulo e diz que guardou | teste:skills/gluon-spec/tests/test_release.py::test_work_in_a_submodule_stays | falhou em 952e0cd, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-12 | 2026-12-23T18:48:05Z | review | major | skill-sem-versao | 27bcdab: skill mudada sai sem versão nova quando o marcador andou por outro motivo ou por squash | teste:tests/plugin/test_release_version.py::test_skill_counts_since_its_own_last_version | falhou em 952e0cd, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-13 | 2026-12-23T18:48:05Z | review | minor | mensagem-enganosa | 27bcdab: stage que sobra, conselho de desfazer e causa da falha descritos errado; já citadas em dobro; escrito um CHANGELOG que ficou igual | teste:tests/plugin/test_release_version.py::test_each_spec_without_an_entry_appears_once | falhou em 952e0cd, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-14 | 2026-12-23T18:48:05Z | review | minor | motivo-perdido | 27bcdab: estouro de 30 min do release_prepare aparece só como exit 124 | teste:skills/gluon-spec/tests/test_release.py::test_interruption_and_time_limit | falhou em 952e0cd, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-15 | 2026-12-23T18:48:05Z | review | minor | arquivo-novo-apagado | 27bcdab: arquivo versionado trocado por pasta de mesmo nome faz a restauração apagar arquivo novo sem listar | teste:skills/gluon-spec/tests/test_release.py::test_only_what_the_command_did_is_left | falhou em 952e0cd, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-16 | 2026-12-23T18:48:05Z | review | minor | regra-sem-teste | 27bcdab: três quebras propositais na restauração passam nos testes | teste:skills/gluon-spec/tests/test_release.py::test_second_signal_does_not_stop_the_cleanup | falha com a regra quebrada de propósito numa cópia; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-17 | 2026-12-23T19:21:28Z | review | minor | conselho-incompleto | fbb72e0: o git restore aconselhado apaga arquivo novo dentro de pasta que tomou o lugar de um arquivo, e a lista não diz que pode ter mudança da pessoa | teste:skills/gluon-spec/tests/test_release.py::test_advice_says_what_the_command_discards | falhou em 7397ddb, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-18 | 2026-12-23T19:21:28Z | review | minor | link-simbolico | fbb72e0: INDEX.md ou CHANGELOG como link pendurado é apagado na falha; trocado por link, o texto antigo é escrito no destino dele | teste:skills/gluon-spec/tests/test_release.py::test_index_or_changelog_swapped_by_a_link_stays | falhou em 7397ddb, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-19 | 2026-12-23T19:21:28Z | review | minor | erro-sem-tratamento | fbb72e0: CHANGELOG sem permissão de escrita dá traceback em vez de mensagem | teste:skills/gluon-spec/tests/test_release.py::test_read_only_index_or_changelog_is_refused | falhou em 7397ddb, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-20 | 2026-12-23T19:21:28Z | review | minor | mensagem-enganosa | fbb72e0: o mesmo arquivo pode sair em 'voltaram ao que eram' e em 'mexidos, ficam como estão' | teste:skills/gluon-spec/tests/test_release.py::test_each_file_is_in_one_list | falhou em 7397ddb, antes da correção; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-21 | 2026-12-23T19:21:28Z | review | minor | regra-sem-teste | fbb72e0: cinco quebras propositais passam: sinal repetido, git status que falha depois, submódulo na lista, saída no tempo esgotado e log.showSignature | teste:skills/gluon-spec/tests/test_release.py::test_status_that_fails_after_the_command_is_told | falha com a regra quebrada de propósito numa cópia; passa em 3b399bd (manual) | 2027-06-21 |
| ACH-22 | 2026-12-23T19:44:13Z | review | minor | teste-depende-do-ambiente | 15b5edf: dois testes de sinal falham quando a suíte roda com o SIGINT ignorado, como em segundo plano | teste:skills/gluon-spec/tests/test_release.py::test_second_signal_does_not_stop_the_cleanup | com o SIGINT ignorado, falhou em 15b5edf e passa em b48f6be (manual) | 2027-06-21 |
| ACH-23 | 2026-12-23T19:44:13Z | review | minor | regra-sem-teste | 15b5edf: tirar o except OSError do desfazer ou a conferência da pasta sem escrita passa nos testes | teste:skills/gluon-spec/tests/test_release.py::test_permission_taken_by_the_command_is_told | falha sem o except OSError numa cópia, e test_folder_without_write_permission_is_refused falha sem a conferência da pasta; passam em 12858d1 (manual) | 2027-06-21 |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
PRs paralelos não brigam mais por versão, CHANGELOG e índice: com `index_policy: release`, esses arquivos só mudam num PR de versão, gerado por um comando.

- **Comando `release`:** acha as specs fechadas desde a última versão, grava o índice e o CHANGELOG e chama o comando de versão do projeto. `--dry-run` mostra antes.
- **Três chaves opcionais:** `index_policy` (`commit` ou `release`), `release_marker` e `release_prepare`.
- **Falha segura:** se algo dá errado, o `release` desfaz só o que ele mesmo escreveu, lista o resto e mostra o comando do git para desfazer.
- **Neste repositório:** `scripts/release_version.py` sobe a versão do plugin e de cada skill mudada; a checagem de versão aceita PR comum sem versão nova e confere o PR de versão.

Projeto sem as chaves funciona como antes. Este PR não sobe versão: ela sai no próximo PR de versão.

### Como foi feito
- **`scripts/spec_graph.py`:** `cmd_release` une duas fontes, o commit do marcador e o `INDEX.md` da HEAD, para nenhuma spec fechada sumir.
- **Cinco passagens da revisão independente:** as duas primeiras pediram mudanças (6 majors); as três últimas aprovaram. Os 23 achados e as suas proteções estão no Registro de Achados.
- **Decisões do Architect no modo autônomo, para o thomas conferir:** as emendas v2 e v3 e os esclarecimentos da seção 15. A maior: o `release` não restaura mais os arquivos do projeto, porque a restauração podia apagar trabalho não salvo.
- **Limites aceitos:**
  - com squash ou rebase no PR de versão, uma skill que mudou em paralelo pode esperar mais uma versão; com merge comum, não;
  - a lista mostrada na falha não separa o que foi do comando e o que foi da pessoa, e avisa isso;
  - com `git add -A` no comando que falhou, o índice e o CHANGELOG voltam no disco, mas não no stage;
  - com `docs/specs` como link simbólico, o segundo `release` lista de novo as specs fechadas.

### Prova de Correção
N/A — `type: feature`. Red em 2762c03 e 9801d1a (G1), ebe50f5, 952e0cd e 7397ddb (revisões); green em 1543817 a d21a4e3, 6d1056b, 27bcdab, 3196733, fbb72e0 e 3b399bd (G2 em 1ce0ffa).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Dado `index_policy: release`, quando `set` e `gate` rodam, então o `INDEX.md` fica igual | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| UT-02 | Dado um projeto sem a chave, quando `index` roda, então grava como hoje | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| UT-03 | Dadas duas specs fechadas desde a última versão, quando `release --dry-run` roda, então lista as duas e não grava nada | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| UT-04 | Dado nenhum fechamento novo, quando `release` roda, então sai com 3 | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| UT-05 | Dado `release_prepare` que falha, estoura o tempo ou é interrompido, quando `release` roda, então sai com erro, o índice e o CHANGELOG voltam byte a byte e o que o comando mudou fica listado com o comando para desfazer | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| UT-06 | Dado um projeto sem `release_marker` ou com um arquivo fora do git, quando `release` roda, então sai com 2 e diz a chave | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| UT-07 | Dado este repositório copiado para um temporário com uma skill mudada, quando o script de versão roda, então sobem a versão do plugin e a dessa skill, contando desde a última vez que a constante dela mudou; as outras ficam iguais e o CHANGELOG dela ganha a seção da versão | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| UT-08 | Dada a política `release`, a checagem da SPEC-0056 aceita PR comum sem versão nova e reprova PR de versão que não sobe ou que muda comportamento; sem a política, vale a regra de hoje | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| UT-09 | Dada uma spec fechada na base enquanto o PR de versão estava aberto, quando ele entra por squash ou rebase, então o `release` seguinte lista essa spec; sem `INDEX.md` na HEAD, vale só o marcador | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| UT-10 | Dado trabalho da pessoa em submódulo, em arquivo que o `git status` não mostra ou editado durante o comando, quando o `release` falha, então o conteúdo continua no lugar | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| UT-11 | Dado um `release_prepare` que faz commit ou troca de branch, quando termina com ou sem erro, então o `release` sai com 1, não restaura nada e diz o commit anterior | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| IT-01 | Num repositório git temporário, `release` grava índice e CHANGELOG e chama o comando com `SDD_RELEASE_SPECS` | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |
| IT-02 | Duas branches criadas do mesmo ponto, cada uma fechando uma spec, são mescladas em sequência sem conflito | PASS | `skills/gluon-spec/tests/test_release.py` (54 testes) e `tests/plugin/test_release_version.py` (20 testes); G2 PASS em 1ce0ffa; G5 PASS em aced9bc; G4 `verify` |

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
Sem deploy: chega pelo plugin `fermion` no próximo PR de versão, depois do merge. G5 PASS em aced9bc; CI verde no PR #107 em 61b0697 (`ci (3.9)`, `ci (3.15)` e `sdd`, execuções 51429266898/51429266991).

### Pendências
- No primeiro PR de versão, completar à mão as seções da boson-atlas e da neutrino-vault, que saem vazias.
- SPEC-0143 (proposta) divide a CI em dois grupos, porque ela está perto do limite de 25 minutos.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0125`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 3 | 2026-12-23 | O `release` deixa de restaurar os arquivos do projeto: na falha, desfaz só o que ele mesmo escreveu e lista o resto com o comando para desfazer. Vale no lugar do esclarecimento e da v2 nesse ponto. A versão de cada skill conta desde a última mudança da constante dela, não do marcador. | Duas revisões acharam perda de trabalho na restauração (ACH-01, ACH-11): cada correção abria outro caso raro. Sem restaurar, o risco some e o código encolhe | nenhuma (ninguém consome este contrato) | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 3 (esclarecimento, sem mudar o contrato) | 2026-12-23 | O CHANGELOG e os testes de uma skill não contam como mudança dela. INDEX.md ou CHANGELOG apagado ou trocado pelo comando conta como mexido: não volta e é listado. | Sem isso, a entrada de uma spec que só mexeu em testes faria a skill subir sozinha na versão seguinte | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 3 (esclarecimento, sem mudar o contrato) | 2026-12-23 | INDEX.md ou CHANGELOG que é link simbólico para arquivo inexistente: exit 2, nada gravado. Trocado por link durante o comando, conta como mexido. Cada arquivo sai numa lista só. O conselho de desfazer avisa que a lista pode ter mudança da pessoa e que o comando descarta o que estiver no lugar do arquivo. | ACH-17 a ACH-21 da terceira revisão, que aprovou | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 3 (limite escrito, sem mudar o contrato) | 2026-12-23 | Com `docs/specs` como link simbólico versionado, o segundo `release` lista de novo as specs fechadas, porque o git não segue o link no commit antigo. Nada se perde e entrada já citada não se repete. | Caso raro achado na conferência final, que aprovou | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 | 2026-12-23 | Specs da versão também pelo `INDEX.md` da HEAD, para nenhuma sumir; restauração que nunca perde trabalho da pessoa; comando que commita vira falha avisada; clone raso, `git status` que falha e CHANGELOG ilegível saem com 2. "Já citada" passa a valer só para spec entre parênteses num item do CHANGELOG, e toda spec sem entrada é listada na saída. Neste repositório, o PR de versão exige `tools/sdd/spec_graph.py` igual ao script. UT-09 a UT-11 novos | ACH-01 a ACH-10 da revisão | nenhuma (ninguém consome este contrato) | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-23 | **Comando:** spec da versão é a `implemented` agora que não estava assim no commit do marcador; épico não entra, as filhas sim. Ordem das conferências: política e marcador, árvore suja, nada novo. Com `index_policy: release`, `index` sem `--stdout` avisa e não grava. `release` funciona também com `commit`; no modo privado sai com 2, porque o índice não está no repositório do time. Política inválida reprova também no `validate`. As entradas vão para `[Unreleased]` do arquivo de `changelog`, sem repetir spec já citada; sem o arquivo, são impressas. Nada é commitado. | Pontos em aberto achados antes do G1 | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-23 | **Falha do `release_prepare`:** os arquivos versionados voltam ao que eram; arquivo novo que o comando criou não é apagado, é listado. | Não apagar o que a ferramenta não criou | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-23 | **Neste repositório:** o PR de versão sempre sobe o plugin, para o marcador andar. UT-07 e UT-08 novos: o script e a checagem estavam nos objetivos, mas sem teste no plano. | Regra sem teste | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-23 | **Achados no G1:** no `plugin.json`, o PR de versão só muda `version`. `INDEX.md` criado pelo próprio `release` some se o comando falhar. No modo privado a política não vale: `index` grava como sempre e `release` sai com 2. Em projeto numa subpasta do repositório, só contam e só voltam os arquivos do projeto. Este PR não sobe versão nem mexe em CHANGELOG: a entrada dele sai no primeiro PR de versão. | Pontos sem regra relatados pelo Test-writer | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
