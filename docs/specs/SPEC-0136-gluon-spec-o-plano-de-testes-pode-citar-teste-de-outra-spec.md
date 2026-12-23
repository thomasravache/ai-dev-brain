---
id: SPEC-0136
title: "gluon-spec: o plano de testes pode citar teste de outra spec"
tier: lite
type: fix
user_facing: false
status: proposed
created: 2026-12-23
parent:
depends_on: [SPEC-0131]
consumes_contract: []
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/CHANGELOG.md, .claude-plugin/plugin.json]
adrs: [ADR-0001]
security: none
external: []
size: S
approved_by:
approved_at:
---

# SPEC-0136 — gluon-spec: o plano de testes pode citar teste de outra spec

<!-- Tier lite: bug fix ou mudança pequena, um módulo, sem mudança de contrato público, tamanho S. type: fix | feature | refactor. user_facing: true se o defeito aparece numa jornada do usuário (o teste de regressão deveria ser E2E). Se qualquer condição falhar, use o tier full. Substitua todos os marcadores com chaves duplas. -->

## 1. Problema
Quando o Plano de Testes de uma spec cita um teste de outra, como `SPEC-0078:CH-02`, a ferramenta lê `CH-02` como teste da própria spec. O `verify` então reprova o G1, o G4 e o `pr-check` pedindo uma tag que não deveria existir. O esperado é ignorar o ID que vem com o prefixo de outra spec.

**Reprodução:** aconteceu na SPEC-0131 em 34898fe: `verify` respondeu "testes do plano sem tag no código versionado: SPEC-0131:CH-02" (achado ACH-04 daquela spec). Foi contornado tirando o ID do texto.

## 2. Causa Raiz
`plan_test_ids`, no `spec_graph.py`, procura IDs (`UT-01`, `CH-02`) em todo o texto da seção, sem olhar o que vem antes deles.

## 3. Mudança Proposta
`plan_test_ids` ignora o ID precedido de `SPEC-NNNN:` quando o número é de outra spec. ID sem prefixo, ou com o prefixo da própria spec, continua contando. O resto da leitura do plano não muda.

**Padrão seguido:** as expressões regulares e as funções de leitura do próprio `spec_graph.py`.

**Rollback:** reverter o merge.

**Outras ocorrências:** Nenhuma conhecida; os outros usos de `plan_test_ids` ganham a correção junto.

### Casos de Abuso
N/A — leitura do texto da própria spec, sem acesso, dado de usuário nem dinheiro.

## 4. Plano de Testes (TDD)
<!-- Mínimo: um teste de regressão que reproduz o problema e FALHA antes da correção, no nível em que o defeito aparece (IT para fronteiras de I/O, E2E para jornadas de usuário). Código sem cobertura: primeiro CH-xx fixando o comportamento atual. Tag no código: `SPEC-0136:<ID>`. Modo privado: sem tag no código; aponte o teste no fim da linha com `→ caminho::nome` (ex.: `→ tests/test_soma.py::test_soma`). Categoria sem teste: "N/A — motivo" SEM ID. -->
- Caracterização: N/A — a suíte atual já fixa a leitura do plano.
- **UT-01** — Dado um plano que cita o teste de outra spec com o prefixo dela, quando `validate` e `verify` rodam, então esse ID não é cobrado; o ID sem prefixo e o ID com o prefixo da própria spec continuam cobrados.
- Integração e E2E: N/A — leitura de texto, sem outra fronteira.

## 5. Questões em Aberto
<!-- Dúvidas que impedem fechar a spec, respondidas ANTES do H1. Aberta: `- [ ] pergunta (quem responde)`. Respondida: `- [x] pergunta — resposta (quem, data)`. Com alguma aberta o G0 reprova. Sem dúvidas: escreva "Nenhuma". Dúvida que surge depois da aprovação vira impedimento (seção Registro de Impedimentos). -->
Nenhuma

## 6. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado".

## 7. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. -->

## 8. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência. -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — 759ce89 (árvore suja) | 2026-12-23 |
| G1 Red | PENDING | | |
| G2 Green | PENDING | | |
| G3 Arquitetura | PENDING | | |
| G4 Review | PENDING | | |
| G5 Integração & CI | PENDING | | |
| H2 Integração aprovada | PENDING | | |
| G6 Deploy | PENDING | | |
| G7 Pronto & Docs | PENDING | | |

## 9. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 10. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Para status implemented o validate exige tudo preenchido, todo teste do plano com PASS + evidência e a Definição de Pronto marcada. -->

### O que foi entregue

### Como foi feito

### Prova de Correção
<!-- type fix: teste de regressão falhou antes (commit red + saída) e passa depois (commit green + execução). Outros tipos: "N/A". -->

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|

### Definição de Pronto
- [ ] Teste de regressão falhou antes e passa depois da correção
- [ ] Suíte completa, arquitetura e CI verdes (G2, G3, G5)
- [ ] Review independente sem achados blocker/major (G4)
- [ ] Padrão existente mantido
- [ ] Disponível no ambiente-alvo via pipeline (G6)
- [ ] Documentação/CHANGELOG atualizados quando aplicável (G7)
- [ ] Outras ocorrências registradas como novas specs (ou nenhuma)

### Deploy

### Pendências

## 11. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda, aprovada pelo humano. -->
| Versão | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
