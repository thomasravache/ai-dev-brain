---
id: {{id}}
title: {{title}}
tier: lite
type: fix
user_facing: false
security: {{[acesso]}}   # gatilhos: acesso | dinheiro | dados-usuario | upload | integracao | ia | recurso-caro, ou none (references/security.md)
status: proposed
created: {{created}}
parent:
depends_on: []
consumes_contract: []
touches: []
adrs: []
external: []
size: S
approved_by:
approved_at:
---

# {{id}} — {{title}}

<!-- Tier lite: bug fix ou mudança pequena, um módulo, sem mudança de contrato público, tamanho S. type: fix | feature | refactor. user_facing: true se o defeito aparece numa jornada do usuário (o teste de regressão deveria ser E2E). Se qualquer condição falhar, use o tier full. Substitua todos os marcadores com chaves duplas. -->

## 1. Problema
{{Comportamento atual vs. esperado. Para bug: passos de reprodução, ambiente e impacto.}}

## 2. Causa Raiz
{{Causa identificada no código (arquivo/trecho e por que falha). Corrija a causa, não o sintoma. Para melhoria pequena: contexto técnico.}}

## 3. Mudança Proposta
{{O que muda e o que explicitamente NÃO muda.}}

**Padrão seguido:** {{arquivos de referência do padrão existente que a correção respeita}}

**Rollback:** {{revert do commit | outro procedimento}}

**Outras ocorrências:** {{o mesmo defeito existe em outro lugar? liste como novas specs | Nenhuma}}

### Casos de Abuso
<!-- Um caso por linha, escrito para esta funcionalidade: perguntas e casos prontos por gatilho em references/security.md da skill. Todo gatilho de `security` tem ao menos um caso, e todo caso cita um teste da seção 4 — o G0 verifica. O teste de negação tem um par que mostra o acesso permitido. Requisito: ID do ASVS ou do AISVS com a versão, regra do projeto, ou "—". Com `security: none`, troque a tabela por "N/A — motivo". -->
| Caso | Gatilho | Tentativa | Resultado que bloqueia | Requisito | Testes |
|---|---|---|---|---|---|
| {{AB-01}} | {{acesso}} | {{ex: usuário B abre o pedido do usuário A trocando o ID na URL}} | {{ex: 404 para B, sem nenhum dado; A continua vendo o pedido}} | {{v5.0.0-8.2.2}} | {{UT-01}} |

### Propriedades
<!-- Regras que valem para toda entrada, provadas por testes com muitas entradas geradas: como escolher em references/testing.md da skill ("Properties"). Pedida quando `security` tem um gatilho de `properties.triggers` do sdd-config (padrão: dinheiro). Todo ID é INV-NN, e toda linha tem origem (regra de negócio, contrato, defeito) e cita um teste da seção 4 — o G0 verifica. Sem propriedade, troque a tabela por "Nenhuma — " e o motivo. -->
| ID | Para toda entrada… | Origem | Entradas e bordas | Testes |
|---|---|---|---|---|
| {{INV-01}} | {{ex: o cupom é aceito no máximo uma vez}} | {{ex: regra de negócio}} | {{ex: zero, limites, repetidas e simultâneas}} | {{UT-01}} |

## 4. Plano de Testes (TDD)
<!-- Mínimo: um teste de regressão que reproduz o problema e FALHA antes da correção, no nível em que o defeito aparece (IT para fronteiras de I/O, E2E para jornadas de usuário). Código sem cobertura: primeiro CH-xx fixando o comportamento atual. Tag no código: `{{id}}:<ID>`. Modo privado: sem tag no código; aponte o teste no fim da linha com `→ caminho::nome` (ex.: `→ tests/test_soma.py::test_soma`). Categoria sem teste: "N/A — motivo" SEM ID. -->
- {{CH-01 — comportamento atual preservado | Caracterização: N/A — área já coberta}}
- **UT-01** — {{teste de regressão: Dado..., quando..., então...}}
- {{IT-01 ou E2E-01 — regressão no nível do defeito | Integração/E2E: N/A — motivo}}

## 5. Questões em Aberto
<!-- Dúvidas que impedem fechar a spec, respondidas ANTES do H1. Aberta: `- [ ] pergunta (quem responde)`. Respondida: `- [x] pergunta — resposta (quem, data)`. Com alguma aberta o G0 reprova. Sem dúvidas: escreva "Nenhuma". Dúvida que surge depois da aprovação vira impedimento (seção Registro de Impedimentos). -->
{{- [ ] dúvida que precisa de resposta e quem responde | Nenhuma}}

## 6. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado".

## 7. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. -->

## 8. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência. -->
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
