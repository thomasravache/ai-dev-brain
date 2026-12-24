---
id: SPEC-0126
title: "gluon-spec: só os testes afetados até o G5"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent: SPEC-0124
depends_on: []
consumes_contract: []
contract_version: 1
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, docs/specs/sdd-config.yml, tests/plugin/**, .github/workflows/ci.yml, .claude-plugin/plugin.json]
adrs: [ADR-0001, ADR-0005]
external: []
size: M
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0126 — gluon-spec: só os testes afetados até o G5

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
Os gates intermediários (G1 e G2) rodam só as suítes ligadas ao que mudou. A suíte completa continua obrigatória no G5 e no CI. O projeto declara as suítes e os caminhos de cada uma; sem essa declaração, nada muda.

## 2. Motivação & Escopo
**Motivação:** a suíte completa deste repositório leva uns 15 minutos e roda no G1, no G2 e no G5 de cada spec, mesmo quando a mudança toca uma skill só. Uma falha simples no G2 custa mais uma rodada inteira.

**Objetivos (dentro do escopo):**
- Chave opcional `test_suites` no `sdd-config.yml`: nome da suíte, caminhos e comando.
- Chave opcional `affected_gates`: em quais gates vale a seleção (padrão `[G1, G2]`; `[]` desliga).
- G1 e G2 escolhem as suítes pelos arquivos alterados desde a base e escrevem na evidência o que rodou e por quê.
- Quando uma suíte falha, a evidência diz qual, e as outras selecionadas rodam até o fim.
- Neste repositório: `test_suites` preenchida e um teste que compara as suítes do `sdd-config.yml` com as do `ci.yml`. Hoje a `neutrino-vault` falta no CI.

**Não-objetivos (fora do escopo):**
- Descobrir dependências lendo o código: quem conhece as ligações é o projeto.
- Seleção parcial no G3, no G5 ou no CI.
- Rodar suítes em paralelo.

## 3. Dependências
- **Implementações necessárias:** N/A
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** o `gate --run` executa o comando único `test` (`gate_run`); o `verify` já calcula os arquivos alterados desde o merge-base (`spec_commits`) e já casa caminhos com padrões (`matches_any`).

**Decisão:** mapa declarado pelo projeto, com regra segura: arquivo alterado que não casa com nenhuma suíte faz rodar o `test` completo.

**Justificativa:** segue as chaves de comando do `sdd-config.yml` e serve para qualquer stack, agente e CI, porque quem diz o comando é o projeto. O formato usa só o que o leitor de YAML do script já aceita (mapas aninhados e listas).

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** seleção automática pelas importações do código (presa a uma linguagem); usar o cache de uma ferramenta de build (presa a uma ferramenta; quem já usa pode chamá-la no comando `run`); suíte parcial também no G5 (a base deixaria de ter prova completa).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único) e ADR-0005 (fluxo de mudança). A cópia em `tools/sdd/` é atualizada num PR próprio, depois do merge.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** tempo do G2 numa mudança só da `neutrino-vault`, medido antes e depois no relatório de entrega.
- **Segurança:** N/A — comandos do próprio projeto, como hoje.
- **Privacidade e dados pessoais:** N/A — não lê dados.
- **Disponibilidade e resiliência:** configuração inválida reprova no `validate`; na dúvida, roda a suíte completa.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `sdd-config.yml: test_suites, affected_gates`

```text
test_suites:
  neutrino-vault:
    paths: ["skills/neutrino-vault/**"]
    run: "python3 -m unittest discover -s skills/neutrino-vault/tests"
  plugin:
    paths: ["skills/**", "tests/plugin/**", ".claude-plugin/**", "README.md", "AGENTS.md"]
    run: "python3 -m unittest discover -s tests/plugin"
  docs:
    paths: ["docs/**"]
    run: ""                                # nada a rodar
affected_gates: [G1, G2]                   # padrão; [] desliga; aceita só G1 e G2

gate G1|G2 --run
  arquivos = diff do merge-base com base_branch até o commit avaliado
  cada arquivo pode casar com várias suítes; roda todas as que casaram, uma vez, na ordem declarada
  algum arquivo sem suíte → comando `test` completo
  todas as suítes escolhidas com run vazio → comando `test` completo (gate nunca passa sem rodar teste)
  evidência: "suítes afetadas 2/6: neutrino-vault exit 0 (OK); plugin exit 0 (OK)"
             "suíte completa (scripts/x.py sem suíte): test exit 0 (OK)"
gate G1|G2 --run --full   sempre a suíte completa
gate G5                   sempre a suíte completa
validate → ERRO: suíte sem paths ou sem a chave run, affected_gates com outro gate, test_suites sem `test`
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Mudança de um módulo | todos os arquivos casam com suítes | roda só essas, uma vez cada | UT-01, IT-01 |
| Arquivo em várias suítes | um caminho casa com duas | roda as duas, na ordem declarada | UT-02 |
| Arquivo sem suíte | um arquivo fora do mapa | `test` completo, com o arquivo na evidência | UT-03 |
| Só documentação | todas as escolhidas com `run` vazio | `test` completo | UT-04 |
| Falha | a primeira suíte falha | gate reprova, a evidência diz qual, e as demais rodam | UT-05 |
| Sem configuração | projeto sem `test_suites` ou `affected_gates: []` | igual a hoje | UT-06 |
| G5 e `--full` | com `test_suites` | `test` completo | UT-07, IT-01 |
| Configuração inválida | suíte sem `paths` ou `run`, gate não aceito, sem `test` | `validate` reprova e diz o campo | UT-08 |
| CI incompleto | suíte só no `sdd-config.yml` ou só no `ci.yml` | teste do repositório acusa a suíte | UT-09 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — Dados arquivos de um módulo, quando as suítes são escolhidas, então saem só as dele, sem repetição.
- **UT-02** — Dado um arquivo que casa com duas suítes, quando são escolhidas, então saem as duas na ordem declarada.
- **UT-03** — Dado um arquivo sem suíte, quando são escolhidas, então sai a suíte completa com o nome do arquivo.
- **UT-04** — Dados só arquivos de suítes com `run` vazio, quando são escolhidas, então sai a suíte completa.
- **UT-05** — Dadas duas suítes em que a primeira falha, quando o G2 roda, então reprova, cita a que falhou e roda a segunda.
- **UT-06** — Dado um projeto sem `test_suites` ou com `affected_gates: []`, quando o G2 roda, então usa `test` com a evidência de hoje.
- **UT-07** — Dado `test_suites`, quando roda o G5 ou o G2 com `--full`, então usa `test`.
- **UT-08** — Dada cada configuração inválida, quando `validate` roda, então acusa a suíte e o campo.
- **UT-09** — Dados o `sdd-config.yml` e o `ci.yml` deste repositório, quando comparados, então as suítes são as mesmas.

### 7.3 Testes de Integração
- **IT-01** — Num repositório git temporário com dois módulos, mudar um deles roda só a suíte dele no G1 (vermelho) e no G2 (verde), e as duas no G5.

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
- **Compatibilidade:** as chaves são opcionais; o `whats-new` mostra as novas aos projetos.
- **Observabilidade:** a evidência do gate diz o que rodou e o motivo.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
- [x] Uma falha fora das suítes escolhidas só aparece no G5. O ganho compensa? — Sim; é a primeira da fila (thomas, 2026-12-23)

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: seleção das suítes**
- [x] Red: UT-01 a UT-08 e IT-01 em `skills/gluon-spec/tests/test_affected_suites.py`, UT-09 em `tests/plugin/test_ci_suites.py`, com a tag `SPEC-0126:<ID>`
- [x] Green: `test_suites`, `affected_gates` e `gate --full` no `spec_graph.py`; `validate`; modelo do `sdd-config`, `SKILL.md`, `gates.md` e CHANGELOG
- [x] Green: `sdd-config.yml` e `ci.yml` deste repositório

**Fase final: integração e documentação**
- [x] Validar: lint, suíte e arquitetura (G2/G3)
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Relatório de Entrega, com o tempo do G2 antes e depois (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — 56f9504 | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=15, skipped=1)) — 74c56f7 | 2026-12-23 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 631b5fd | 2026-12-23 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 1b7b967 | 2026-12-23 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em 631b5fd, sem blocker, major ou minor em aberto; major anterior resolvido em 51f8f66 e lentidão em 631b5fd — 73629cb | 2026-12-23 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — b74cdf2 | 2026-12-23 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-23 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-23 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — eaaa637 | 2026-12-23 |

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
Um projeto pode dizer quais testes cobrem cada pasta (`test_suites` no `sdd-config.yml`), e os gates G1 e G2 rodam só os que a mudança afeta. O G5 e o CI continuam rodando tudo.
- **Na dúvida, roda tudo:** arquivo sem suíte, configuração inválida ou branch sem ponto em comum com a base.
- **A evidência do gate diz o que rodou e por quê**, por exemplo `suítes afetadas 3/6`.
- **`gate --full`** força a suíte completa, e `affected_gates` escolhe em quais gates a seleção vale.
- **Sem a chave, nada muda.**

`gluon-spec` 2026.12.2 e plugin 2026.12.9.

### Como foi feito
- **`scripts/spec_graph.py`:** `changed_files` (arquivos desde o ponto em comum com a base; arquivo movido conta nos dois caminhos), `select_suites` e `suite_config_problems`.
- **Este repositório:** seis suítes no `sdd-config.yml`. O CI passou a rodar a da `neutrino-vault`, que faltava, e o limite do job subiu de 20 para 25 minutos.
- **Achados da revisão, corrigidos com teste antes:**
  - suíte com nome ou lista que o leitor de YAML não entende sumia em silêncio, e o gate passava sem rodá-la (51f8f66);
  - o `validate` ficava lento numa lista longa com item inválido (631b5fd).
- **Emenda 1:** dois testes da SPEC-0013 usavam `2026.99.1` como versão futura e quebrariam em 2027.
- **Limites aceitos:**
  - com `--allow-dirty`, mudança sem commit não entra na escolha das suítes;
  - `paths: {a: b}` passa no `validate`, mas não casa com arquivo nenhum;
  - ` #` dentro de um caminho entre aspas é recusado, com uma mensagem que fala em lista não fechada;
  - suíte escrita sem recuo nenhum vira outra chave do arquivo e não é acusada.

### Prova de Correção
N/A — `type: feature`. Red em 74c56f7 (G1), green em 631b5fd (G2).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Dados arquivos de um módulo, quando as suítes são escolhidas, então saem só as dele, sem repetição | PASS | `skills/gluon-spec/tests/test_affected_suites.py` (21 testes); G2 PASS em 631b5fd; G5 PASS em b74cdf2; G4 `verify` |
| UT-02 | Dado um arquivo que casa com duas suítes, quando são escolhidas, então saem as duas na ordem declarada | PASS | `skills/gluon-spec/tests/test_affected_suites.py` (21 testes); G2 PASS em 631b5fd; G5 PASS em b74cdf2; G4 `verify` |
| UT-03 | Dado um arquivo sem suíte, quando são escolhidas, então sai a suíte completa com o nome do arquivo | PASS | `skills/gluon-spec/tests/test_affected_suites.py` (21 testes); G2 PASS em 631b5fd; G5 PASS em b74cdf2; G4 `verify` |
| UT-04 | Dados só arquivos de suítes com `run` vazio, quando são escolhidas, então sai a suíte completa | PASS | `skills/gluon-spec/tests/test_affected_suites.py` (21 testes); G2 PASS em 631b5fd; G5 PASS em b74cdf2; G4 `verify` |
| UT-05 | Dadas duas suítes em que a primeira falha, quando o G2 roda, então reprova, cita a que falhou e roda a segunda | PASS | `skills/gluon-spec/tests/test_affected_suites.py` (21 testes); G2 PASS em 631b5fd; G5 PASS em b74cdf2; G4 `verify` |
| UT-06 | Dado um projeto sem `test_suites` ou com `affected_gates: []`, quando o G2 roda, então usa `test` com a evidência de hoje | PASS | `skills/gluon-spec/tests/test_affected_suites.py` (21 testes); G2 PASS em 631b5fd; G5 PASS em b74cdf2; G4 `verify` |
| UT-07 | Dado `test_suites`, quando roda o G5 ou o G2 com `--full`, então usa `test` | PASS | `skills/gluon-spec/tests/test_affected_suites.py` (21 testes); G2 PASS em 631b5fd; G5 PASS em b74cdf2; G4 `verify` |
| UT-08 | Dada cada configuração inválida, quando `validate` roda, então acusa a suíte e o campo | PASS | `skills/gluon-spec/tests/test_affected_suites.py` (21 testes); G2 PASS em 631b5fd; G5 PASS em b74cdf2; G4 `verify` |
| UT-09 | Dados o `sdd-config.yml` e o `ci.yml` deste repositório, quando comparados, então as suítes são as mesmas | PASS | `tests/plugin/test_ci_suites.py`; G2 PASS em 631b5fd; G5 PASS em b74cdf2; G4 `verify` |
| IT-01 | Num repositório git temporário com dois módulos, mudar um deles roda só a suíte dele no G1 (vermelho) e no G2 (verde), e as duas no G5 | PASS | `skills/gluon-spec/tests/test_affected_suites.py` (21 testes); G2 PASS em 631b5fd; G5 PASS em b74cdf2; G4 `verify` |

**Tempo dos testes no G2, nesta máquina, em 2026-12-23:**

| Mudança em | Antes (tudo) | Depois (só as afetadas) |
|---|---|---|
| `skills/neutrino-vault/**` | 729 a 859 s | cerca de 64 s (`neutrino-vault` 17 s, `plugin` 26 s, `mcp` 21 s) |
| `skills/gluon-spec/**` | 729 a 859 s | cerca de 136 s (`gluon-spec` 89 s, `plugin` 26 s, `mcp` 21 s) |

O "antes" são os gates G5 e G2 desta spec, com outras tarefas na máquina. O "depois" é a soma das suítes que a seleção escolhe, medidas uma a uma, sem o lint.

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
Sem deploy: chega pelo plugin `fermion` 2026.12.9 depois do merge. G5 PASS em b74cdf2; CI verde no PR #101 em b940cd1 (`ci (3.9)`, `ci (3.15)` e `sdd`, execuções 51317108198 e 51317108182).

### Pendências
- PR próprio, depois do merge, para atualizar a cópia em `tools/sdd/` (ADR-0005). Só então os gates deste repositório passam a usar a seleção.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0126`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 1 (sem mudança de contrato) | 2026-12-23 | Dois testes de `skills/gluon-spec/tests/test_whats_new.py` (SPEC-0013:IT-01 e SPEC-0013:IT-04) trocam `2026.99.1` por um ano distante como "versão futura" | Quebrariam na primeira versão de 2027; o arquivo já está em `touches` | SPEC-0013 (implemented; a proteção não muda) | thomas (2026-12-23, no chat) |
