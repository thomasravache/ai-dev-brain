---
id: SPEC-0126
title: "gluon-spec: só os testes afetados até o G5"
tier: full
type: feature
user_facing: false
status: proposed
created: 2026-12-23
parent: SPEC-0124
depends_on: []
consumes_contract: []
contract_version: 1
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, docs/specs/sdd-config.yml, tests/plugin/**, .github/workflows/ci.yml, .claude-plugin/plugin.json]
adrs: [ADR-0029]
external: []
size: S
approved_by:
approved_at:
---

# SPEC-0126 — gluon-spec: só os testes afetados até o G5

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
Os gates intermediários (G1 e G2) rodam só os testes ligados ao que mudou. A suíte completa continua obrigatória no G5 e no CI.

## 2. Motivação & Escopo
**Motivação:** a suíte completa deste repositório leva uns 15 minutos e roda no G1, no G2 e no G5 de cada spec. Boa parte desse tempo testa skills que a mudança não tocou.

**Objetivos (dentro do escopo):**
- Chave opcional `test_map` no `sdd-config.yml`, que liga caminhos a comandos de teste.
- G1 e G2 escolhem os comandos pelos arquivos alterados e escrevem na evidência o que rodou e por quê.
- Checagem de que o CI roda as mesmas suítes do comando `test`. Hoje a `neutrino-vault` está no `sdd-config.yml` e falta no `ci.yml`.

**Não-objetivos (fora do escopo):**
- Descobrir dependências lendo o código.
- Mudar o G3, o G5 ou o CI para parcial.

## 3. Dependências
- **Implementações necessárias:** N/A
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** o `gate --run` executa o comando único `test`; o `verify` já calcula os arquivos alterados contra a base.

**Decisão:** mapa declarado pelo projeto e regra segura: arquivo alterado sem entrada no mapa faz rodar a suíte completa.

**Justificativa:** segue as chaves de comando do `sdd-config.yml` e serve para qualquer stack, porque o projeto diz o comando.

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** seleção automática por importação (presa a uma linguagem); rodar tudo em paralelo (a memória da máquina é o limite).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0029.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** numa mudança só da `neutrino-vault`, G2 roda só as suítes mapeadas para ela; medir o tempo antes e depois no relatório.
- **Segurança:** N/A — comandos do próprio projeto, como hoje.
- **Privacidade e dados pessoais:** N/A — não lê dados.
- **Disponibilidade e resiliência:** mapa inválido reprova no `validate`; dúvida sempre cai na suíte completa.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `sdd-config.yml: test_map`

```text
test_map:
  - paths: ["skills/neutrino-vault/**"]
    run: "python3 -m unittest discover -s skills/neutrino-vault/tests"
  - paths: ["docs/**"]
    run: ""                              # nada a rodar

gate G1/G2 --run:
  arquivos alterados contra a base → entradas que casam → comandos únicos, na ordem do mapa
  algum arquivo sem entrada, ou sem test_map → comando `test` completo
  evidência: "testes afetados (2 de 6 entradas): <comandos> exit 0" | "suíte completa: <arquivo> sem entrada"
gate G1/G2 --run --full → sempre a suíte completa
gate G5 → sempre a suíte completa
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Mudança mapeada | só arquivos de uma skill | roda só o comando dela | UT-01, IT-01 |
| Arquivo sem entrada | um arquivo fora do mapa | suíte completa, com o motivo | UT-02 |
| Sem mapa | projeto sem `test_map` | como hoje | UT-03 |
| G5 | com `test_map` | suíte completa | UT-04, IT-01 |
| Mapa inválido | entrada sem `paths` ou `run` | `validate` reprova | UT-05 |
| CI incompleto | suíte no `test` e fora do `ci.yml` | teste do repositório acusa a suíte | UT-06 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — Dados arquivos de uma entrada, quando os comandos são escolhidos, então sai só o dela, sem repetição.
- **UT-02** — Dado um arquivo sem entrada, quando os comandos são escolhidos, então sai o `test` e o motivo.
- **UT-03** — Dado um projeto sem `test_map`, quando o G2 roda, então usa `test`.
- **UT-04** — Dado `test_map`, quando o G5 roda, então usa `test`.
- **UT-05** — Dada uma entrada malformada, quando `validate` roda, então acusa a entrada.
- **UT-06** — Dados o `sdd-config.yml` e o `ci.yml` deste repositório, quando comparados, então toda suíte de um está no outro.

### 7.3 Testes de Integração
- **IT-01** — Num repositório temporário com dois módulos, mudar um deles roda só a suíte dele no G2 e as duas no G5.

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
- **Compatibilidade:** `test_map` é opcional.
- **Observabilidade:** a evidência do gate diz o que rodou e o motivo.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
- [ ] Uma falha fora do mapa só aparece no G5. O ganho de tempo compensa? Recomendado: sim, porque nada entra na base sem o G5 e o CI (thomas)

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. Cada fase começa pelos testes. -->

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PENDING | | |
| G1 Red | PENDING | | |
| G2 Green | PENDING | | |
| G3 Arquitetura | PENDING | | |
| G4 Review | PENDING | | |
| G5 Integração & CI | PENDING | | |
| H2 Integração aprovada | PENDING | | |
| G6 Deploy | PENDING | | |
| G7 Pronto & Docs | PENDING | | |

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
<!-- comportamento entregue do ponto de vista do usuário/sistema -->

### Como foi feito
<!-- decisões de implementação, módulos/arquivos principais, desvios e emendas (com versão), dívidas assumidas -->

### Prova de Correção
<!-- type fix: o teste de regressão falhou antes da correção (commit red + saída) e passa depois (commit green + execução). Outros tipos: "N/A". -->

### Verificação
<!-- Uma linha por teste do plano (todos os IDs da seção 7). Resultado: PASS. Evidência: execução de CI, commit ou relatório. -->
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|

### Definição de Pronto
- [ ] Todos os testes do plano passando e listados na Verificação
- [ ] Todo comportamento do Mapa de Comportamentos coberto e verificado
- [ ] Suíte completa, arquitetura e CI verdes no resultado integrado (G5)
- [ ] Review independente sem achados blocker/major (G4)
- [ ] Padrão arquitetural existente mantido, ou desvio coberto por ADR aprovado
- [ ] Requisitos não-funcionais medidos com evidência (ou N/A justificado)
- [ ] Disponível no ambiente-alvo via pipeline, com smoke/E2E passando no ambiente (G6)
- [ ] Observabilidade e rollback prontos conforme o Plano de Rollout
- [ ] Documentação raiz e CHANGELOG atualizados (G7)
- [ ] Guia de jornadas e mapa do sistema atualizados quando a entrega muda uma jornada ou um componente (G7)
- [ ] Pendências registradas como novas specs (ou nenhuma)

### Deploy
<!-- ambiente(s), versão/tag, data, estratégia, estado da feature flag, execução do pipeline -->

### Pendências
<!-- specs criadas para o que ficou de fora, ou "Nenhuma" -->

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0126`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
