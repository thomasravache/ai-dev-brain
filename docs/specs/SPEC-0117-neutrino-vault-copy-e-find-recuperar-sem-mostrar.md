---
id: SPEC-0117
title: "neutrino-vault: copy e find, recuperar sem mostrar"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-01
parent: SPEC-0114
depends_on: [SPEC-0116]
consumes_contract: []
contract_version: 1
touches: [skills/neutrino-vault/scripts/vault.py, skills/neutrino-vault/SKILL.md, skills/neutrino-vault/references/adapters.md, skills/neutrino-vault/CHANGELOG.md, skills/neutrino-vault/tests/test_copy_find.py, skills/neutrino-vault/tests/test_copy_find_cli.py, skills/neutrino-vault/tests/fakes.py, .claude-plugin/plugin.json, README.md]
adrs: [ADR-0028]
external: []
size: S
approved_by: thomas
approved_at: 2026-12-03
---

# SPEC-0117 — neutrino-vault: copy e find, recuperar sem mostrar

<!-- user_facing: false — CLI de uso do agente. -->

## 1. Visão Geral
Dois comandos novos, que pedem a senha mestra no terminal e nunca mostram um valor:
- **`vault.py copy`** copia para a área de transferência a senha, o usuário, a URL ou o TOTP de uma entrada, pelo caminho ou pela referência `keepass://…`. A área de transferência é limpa depois de `clip_seconds`.
- **`vault.py find`** lista os caminhos das entradas que casam com um termo, para o agente achar a entrada certa.

## 2. Motivação & Escopo
**Motivação:** o pedido "me dá a senha do X" precisa entregar o valor à pessoa sem que ele apareça na tela ou no chat. A decisão do thomas foi só copiar (ADR-0028, regra 3).

**Objetivos (dentro do escopo):**
- **`copy`:** com `--attribute` limitado a `password`, `username`, `url` e `totp`; `--seconds`; e aceitando uma referência `keepass://…`.
- **`find`:** devolve só caminhos, em texto ou `--json`.
- **TTY:** os dois exigem terminal interativo, como o `store`.
- **Documentação:** o `SKILL.md` e o `references/adapters.md` (as operações `clip` e `search`).

**Não-objetivos (fora do escopo):**
- Mostrar o valor (`show`), exportar ou copiar notas e anexos.
- Achar a entrada por semelhança: o `find` usa a busca do próprio gerenciador.

## 3. Dependências
- **Implementações necessárias:** SPEC-0116 (mesmo `vault.py`, com o helper de TTY e a CLI falsa de `tests/fakes.py`).
- **Contratos consumidos:** N/A.
- **Pré-requisitos externos:** o `keepassxc-cli` 2.7 ou mais novo no uso real. Na área de transferência, quem copia e limpa é o próprio KeePassXC.

## 4. Decisão Arquitetural
**Contexto:** `run_adapter` e a checagem de TTY vêm da SPEC-0115 e da SPEC-0116. Na tabela `ADAPTERS`, `clip` e `search` já estão entre as operações permitidas.

**Decisão:**
- **`copy`** chama `run_adapter("keepassxc", "clip", ...)` de forma interativa, herdando o terminal. A cópia e a limpeza ficam com o gerenciador.
- **`find`** chama `run_adapter("keepassxc", "search", ...)` com stdin e stderr herdados, para o prompt da senha mestra, e o stdout capturado. Imprime só as linhas que começam com `/` (caminhos de entrada), e qualquer outra linha da CLI é descartada.

**Justificativa:** ADR-0028, regra 3. Filtrar o stdout do `search` é uma segunda defesa, caso uma versão da CLI passe a imprimir outros campos.

**Desvio do padrão existente:** nenhum.

**Alternativas descartadas:** `show` com o valor mascarado. Isso pediria o valor ao processo, e a decisão foi só copiar.

**ADRs:** ADR-0028.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** N/A.
- **Segurança:**
  - Nenhum comando de mostrar ou exportar (UT-05; regra de arquitetura da SPEC-0115).
  - O stdout do `find` é filtrado para caminhos (UT-03).
  - Uma referência com outro esquema é recusada (UT-02).
- **Privacidade e dados pessoais:** só os caminhos das entradas aparecem.
- **Disponibilidade e resiliência:** uma falha do gerenciador vira exit 1 com orientação (UT-04).
- **Acessibilidade (UI):** N/A.
- **Custo:** N/A.

## 6. Artefato A — Contrato
**Interface:** `vault.py copy` e `vault.py find`

```text
vault.py copy ENTRADA|REF [--attribute password|username|url|totp] [--seconds N] [--json]
  ENTRADA: "GRUPO/TITULO" ou "TITULO"; REF: "<esquema>://GRUPO/TITULO" com o esquema do adaptador configurado
  outro esquema: exit 2 "referência de outro gerenciador: <esquema> (configurado: keepass)"
  --attribute: padrão password; outro valor: exit 2 (escolhas do argparse)
  --seconds: 1..120; padrão clip_seconds da configuração; fora: exit 2
  sem terminal: exit 3, comando impresso no stdout (como no store), nada roda
  com terminal: run_adapter("keepassxc", "clip", [-k KEY_FILE] -a ATRIBUTO DATABASE ENTRADA SEGUNDOS, interactive=True)
     exit 0 → exit 0, stdout: "copiado: <atributo> de <ENTRADA> (a área de transferência limpa em N s)"
        --json: {"copied": "<atributo>", "entry": "...", "seconds": N}
     exit ≠ 0 → exit 1, stderr: "o gerenciador não copiou (exit N): confira a senha mestra e o caminho da entrada (use vault.py find). A mensagem dele está acima."

vault.py find TERMO [--json]
  TERMO: 1..100 caracteres, sem caractere de controle; senão exit 2
  sem terminal: exit 3, comando impresso, nada roda
  com terminal: run_adapter("keepassxc", "search", [-k KEY_FILE] DATABASE TERMO, interactive=True, capture_stdout=True)
     exit 0 → stdout: um caminho por linha, só as linhas da CLI que começam com "/"
        --json: {"entries": ["/Trabalho/Sistema X", ...]}
     exit ≠ 0 → exit 1, stderr: "nenhuma entrada para \"TERMO\", ou a senha mestra não confere. A mensagem do gerenciador está acima."
```

**Design:** N/A.

**Arquivos/módulos afetados:**
- `scripts/vault.py`: `cmd_copy`, `cmd_find`, `parse_ref` e o parser. `run_adapter` ganha `capture_stdout`.
- `SKILL.md`, `references/adapters.md` e `CHANGELOG.md`.
- Os testes.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Copiar senha | TTY, `copy Trabalho/Sistema X` | argv `clip -a password DB Trabalho/Sistema X 10`, exit 0 | UT-01, IT-01 |
| Copiar por referência e atributo | `copy keepass://Trabalho/Sistema X --attribute totp --seconds 30` | argv com `-a totp` e `30` | UT-01 |
| Referência de outro esquema / atributo inválido / segundos fora | `bitwarden://x`, `--attribute notes`, `--seconds 0` | exit 2, CLI não chamada | UT-02 |
| Achar entradas | TTY, `find sistema`, CLI devolve caminhos e uma linha estranha | só os caminhos impressos | UT-03, IT-01 |
| Falha do gerenciador | CLI falsa sai com 1 | exit 1 com a orientação | UT-04 |
| Sem terminal | `copy` ou `find` sem TTY | exit 3, comando impresso, CLI não chamada | UT-04, IT-01 |
| Nada mostra valor | tabela `ADAPTERS` e chamadas | só `clip` e `search`, nunca `show` ou `export` | UT-05 |
| Documentação | `SKILL.md`, `adapters.md` | `copy` e `find` descritos, com a regra de nunca mostrar | UT-06 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A: comandos novos. Os testes do `store` seguem passando.

### 7.2 Testes Unitários
- **UT-01** — `copy_argv` monta:
  - para `Trabalho/Sistema X`, `[-a, password, DB, "Trabalho/Sistema X", "10"]`;
  - para `keepass://Trabalho/Sistema X --attribute totp --seconds 30`, `[-a, totp, DB, "Trabalho/Sistema X", "30"]`;
  - com `key_file`, `-k` e o caminho no começo.
- **UT-02** — Saem com 2, sem chamar `run_adapter`:
  - `bitwarden://Trabalho/X`;
  - `--attribute notes`;
  - `--seconds 0` e `121`;
  - `find` com termo vazio, com 101 caracteres ou com `\x1b`.
- **UT-03** — Dada a saída `"/Trabalho/Sistema X\n/Trabalho/Sistema Y\nPassword: abc\n"`, o `find` imprime só as duas primeiras linhas. O `--json` traz `entries` com as duas.
- **UT-04** — Com a CLI falsa saindo com 1, `copy` e `find` saem com 1 e as mensagens do contrato. Sem TTY, os dois saem com 3, imprimem um comando que o `shlex.split` divide de volta e não chamam `run_adapter`.
- **UT-05** — Em `ADAPTERS["keepassxc"]["operations"]`, as chaves são exatamente `version`, `add`, `clip` e `search`. Nenhum código do `vault.py` monta `show`, `export` ou `attachment-export`; a regra de arquitetura da SPEC-0115 continua sem violações.
- **UT-06** — O `SKILL.md` descreve o `copy` (atributos, tempo, referência) e o `find` (só caminhos), e diz que nenhum comando mostra valor. O `references/adapters.md` mapeia `clip` e `search`.

### 7.3 Testes de Integração
- **IT-01** — Dado o `vault.py` real, a configuração de teste e a CLI falsa no `PATH`, dentro de um pseudo-terminal (POSIX):
  - `copy keepass://Trabalho/Sistema X` faz a CLI receber `clip -a password <DB> Trabalho/Sistema X 10` com o stdin em TTY e imprime a frase de cópia;
  - `find sistema` imprime só os caminhos que a CLI falsa devolveu.

  Sem pty, os dois saem com 3 e a CLI não é chamada.

### 7.4 Testes de Contrato
- N/A: a SPEC-0118 depende desta e testa o fluxo inteiro.

### 7.5 Testes E2E
- N/A — CLI de uso do agente (`user_facing: false`): nenhuma interface gráfica nem API pública de usuário muda; a jornada da pessoa passa pelo agente e fica coberta pelos IT.

### 7.6 Outros
- N/A.

**Dublês e dados de teste:**
- A CLI falsa de `tests/fakes.py`, com o modo `search`, imprime linhas configuradas pelo teste.
- `VAULT_CONFIG_HOME` temporário.
- Nunca o KeePassXC real nem a área de transferência real: quem copia é a CLI, que nos testes é falsa.

**Ambiente de execução:** local e CI. O IT com pty só em POSIX.

## 8. Plano de Rollout
- **Estratégia:** deploy direto pelo plugin, com a versão subida.
- **Dados/schema:** N/A.
- **Compatibilidade:** comandos novos.
- **Observabilidade:** exit codes e mensagens.
- **Rollback:** reverter o merge.

## 9. Questões em Aberto
Nenhuma.

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. Cada fase começa pelos testes. -->
**Fase 1: Contrato e implementação**
- [x] Red: UT-01, UT-02, UT-03, UT-04, UT-05, UT-06, IT-01 com a tag `SPEC-0117:<ID>`, falhando pelo motivo certo
- [x] Green: implementar o mínimo para passar, seguindo o padrão de referência da seção 4
- [x] Refactor mantendo tudo verde
- [x] Validar: suíte completa + lint + arquitetura (G2/G3)

**Fase final: Integração, entrega e documentação**
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Deploy (G6): N/A — skills distribuídas pelo plugin
- [x] Relatório de Entrega, CHANGELOG e versão do plugin (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — db0be7a (árvore suja) | 2026-12-01 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=32)) — 99a2a06 | 2026-12-16 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 696b08f | 2026-12-16 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — b87060d | 2026-12-16 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: reviewer (subagente): APPROVED — re-revisão após as correções do M1 e do R1 (conferidas nas fontes do KeePassXC 2.7.9); M2 foi para a SPEC-0119; nits nas Pendências — c79a276 | 2026-12-16 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — af74734 | 2026-12-18 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-18 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-18 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — 0e26897 | 2026-12-18 |

### Histórico de reprovações
- G4 FAIL 2026-12-16 — CHANGES REQUESTED (revisão de fc817dc): SKILL.md diz que TITULO sem grupo pega a entrada da raiz, mas o keepassxc-cli casa o título em qualquer grupo e pode copiar a credencial errada (M1); M2 vai para a SPEC-0119 — 35d34ce
- G4 PASS 2026-12-16 — depois de 1 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
<!-- comportamento entregue do ponto de vista do usuário/sistema -->
Dois comandos novos, e nenhum deles mostra o valor de um segredo:
- **`vault.py copy`:** copia a senha, o usuário, a URL ou o TOTP de uma entrada (`--attribute`) para a área de transferência, pelo caminho ou pela referência `keepass://GRUPO/TITULO`. O próprio KeePassXC limpa a área de transferência depois de `--seconds` (1 a 120, padrão `clip_seconds`).
- **`vault.py find`:** lista só os caminhos das entradas que casam com um termo, em texto ou `--json`.

Os dois pedem a senha mestra no terminal. Sem terminal interativo, imprimem a linha de comando para a pessoa rodar num terminal à parte. `VAULT_VERSION` 2026.12.3 e plugin 2026.12.7 (depois do merge da `main` com a SPEC-0121, a SPEC-0116 e a SPEC-0122).

### Como foi feito
<!-- decisões de implementação, módulos/arquivos principais, desvios e emendas (com versão), dívidas assumidas -->
- **`scripts/vault.py`:**
  - `parse_ref`, `copy_argv`, `cmd_copy`, `cmd_find` e `entry_paths`, que filtra as linhas com `/`;
  - helpers comuns `has_terminal`, `no_terminal` e `command_line`, também usados pelo `store`;
  - a linha impressa sem TTY põe `--` antes da entrada ou do termo;
  - `run_adapter` ganhou `capture_stdout`: o stdout vai para `PIPE` e stdin e stderr são herdados, porque o prompt da senha mestra vai para o stderr (conferido nas fontes do KeePassXC 2.7.9);
  - `ADAPTERS` continua com `version`, `add`, `clip` e `search`.
- **Fora do contrato e aceito no G4:**
  - `parse_ref` recusa entrada vazia ou com caractere de controle (exit 2) e aceita o esquema sem diferenciar caixa;
  - `--attribute` inválido sai com a mensagem genérica de argumento da SPEC-0116, e o usage mostra as escolhas;
  - sem configuração, um esquema estranho sai com 3 antes de ser checado.
- **Correções do G4, com teste antes:**
  - M1: o `SKILL.md` dizia que o título sem grupo pega a entrada da raiz, mas ele casa em qualquer grupo;
  - R1: o caminho do `find` vai intacto, com a `/`, para o `copy`.
- **Emenda:** só a de escopo (`README.md` no `touches`).

### Prova de Correção
<!-- type fix: o teste de regressão falhou antes da correção (commit red + saída) e passa depois (commit green + execução). Outros tipos: "N/A". -->
N/A — `type: feature`. Red em 99a2a06 (G1), green em 696b08f (G2).

### Verificação
<!-- Uma linha por teste do plano (todos os IDs da seção 7). Resultado: PASS. Evidência: execução de CI, commit ou relatório. -->
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | argv do `clip` com o atributo, a entrada, os segundos e `-k` primeiro; referência `keepass://`; caminho do `find` com `/` intacto | PASS | `skills/neutrino-vault/tests` (94 testes); G2 PASS em 696b08f; G3 PASS; G4 `verify` 7/7 |
| UT-02 | esquema de outro gerenciador, atributo, segundos e termo inválidos saem com 2 sem chamar o adaptador | PASS | `skills/neutrino-vault/tests` (94 testes); G2 PASS em 696b08f; G3 PASS; G4 `verify` 7/7 |
| UT-03 | `find` imprime só as linhas com `/`, em texto e `--json` | PASS | `skills/neutrino-vault/tests` (94 testes); G2 PASS em 696b08f; G3 PASS; G4 `verify` 7/7 |
| UT-04 | falha do gerenciador vira exit 1 com a orientação; sem TTY, exit 3 com a linha de comando e sem chamar a CLI | PASS | `skills/neutrino-vault/tests` (94 testes); G2 PASS em 696b08f; G3 PASS; G4 `verify` 7/7 |
| UT-05 | só `version`, `add`, `clip` e `search`; nada de `show`/`export`; `find` herda stdin e stderr e captura só o stdout | PASS | `skills/neutrino-vault/tests` (94 testes); G2 PASS em 696b08f; G3 PASS; G4 `verify` 7/7 |
| UT-06 | `SKILL.md` (copy, find, nenhum comando mostra valor, título sem grupo casa em qualquer grupo, caminho do find com a `/`) e `adapters.md` (clip e search) | PASS | `skills/neutrino-vault/tests` (94 testes); G2 PASS em 696b08f; G3 PASS; G4 `verify` 7/7 |
| IT-01 | `vault.py` real com a CLI falsa no pty: `copy` com o argv do contrato e stdin em TTY; `find` só com os caminhos; sem pty, exit 3 | PASS | `skills/neutrino-vault/tests` (94 testes); G2 PASS em 696b08f; G3 PASS; G4 `verify` 7/7 |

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
<!-- ambiente(s), versão/tag, data, estratégia, estado da feature flag, execução do pipeline -->
Sem deploy: a skill chega pelo plugin `fermion` 2026.12.7 depois do merge. G5 PASS em af74734 (suíte completa e arquitetura no resultado integrado com a `main`).

### Pendências
<!-- specs criadas para o que ficou de fora, ou "Nenhuma" -->
- **SPEC-0119**, ampliada: recusar entrada ou termo que começa com `-` também no `copy` e no `find` (achado M2 do G4).
- **Nits do G4, sem spec por enquanto:**
  - o `find` decodifica pela codificação do locale (`text=True`), e no Windows um título UTF-8 pode quebrar; seria melhor `encoding="utf-8", errors="replace"`;
  - o termo do `find` e a entrada do `copy` não passam pelo `looks_secret`;
  - o `SKILL.md` exagera um pouco o risco de tirar a `/`: o risco real é a entrada sair do topo entre o `find` e o `copy`.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0117`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 1 (sem mudança de contrato) | 2026-12-16 | `touches` passa a incluir `README.md` | A linha da `neutrino-vault` no README dizia que copiar chegaria nesta spec; documentação raiz do G7 | Nenhuma | thomas (2026-12-16, no chat) |
