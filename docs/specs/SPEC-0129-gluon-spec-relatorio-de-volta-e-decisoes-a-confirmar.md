---
id: SPEC-0129
title: "gluon-spec: relatório de volta e decisões a confirmar"
tier: full
type: feature
user_facing: false
status: approved
created: 2026-12-23
parent: SPEC-0124
depends_on: [SPEC-0127]
consumes_contract: []
contract_version: 2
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
mandate confirm DEC-NN --by <nome> [--via "<link>"]  |  mandate revert DEC-NN --by <nome> --reason "..."
mandate report [MAND-NNNN]
  1. Precisa de você: specs esperando H1, decisões a confirmar (com a base e a fonte), impedimentos
  2. Pronto: specs fechadas ou com G5, com o PR
  3. Andamento e o que foi pulado, com o motivo
  4. Tempo parado por falta de H1
pr (corpo): lista as decisões da spec ainda não confirmadas
merge feito pelo agente (mandato com `--allow merge`): `mandate next` não manda fazer o merge de spec com decisão pendente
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
- [ ] Red: UT-01 a UT-08 e IT-01, com a tag `SPEC-0129:<ID>`, falhando pelo motivo certo
- [ ] Green: `mandate decide`, `confirm`, `revert` e `report`, e as decisões no corpo do PR
- [ ] Green: documentação da skill, modelo do `sdd-config` e CHANGELOG

**Fase final: integração e documentação**
- [ ] Validar: lint, suíte e arquitetura (G2/G3)
- [ ] Review independente (G4)
- [ ] Integração + CI verde (G5) e H2
- [ ] Relatório de Entrega (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — b7418b0 | 2026-12-23 |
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
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0129`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 2 | 2026-12-23 | `mandate decide` exige a base da decisão (`--based-on`) e a fonte que a comprova; relatório e PR mostram as duas. UT-07 e UT-08 novos | Acompanha a Emenda v2 da SPEC-0127: a pessoa confere mais rápido quando vê de onde veio a decisão. Pedido do thomas | nenhuma | thomas, 2026-12-23 |
