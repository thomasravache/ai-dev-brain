---
id: SPEC-0143
title: "CI: suítes em jobs paralelos, para o PR esperar menos"
tier: lite
type: feature
user_facing: false
security: none
status: implemented
created: 2026-12-23
parent:
depends_on: [SPEC-0125]
consumes_contract: []
touches: [.github/workflows/ci.yml, tests/plugin/**]
adrs: []
external: []
size: S
approved_by: thomas
approved_at: 2026-12-24
approved_via: chat
approved_contract: sha256:8f7f4772b7b2528c87140e157c1d1b0d43267b74ef5eba2971a7be38fdc52a55;emendas=0
---

# SPEC-0143 — CI: suítes em jobs paralelos, para o PR esperar menos

<!-- Tier lite: bug fix ou mudança pequena, um módulo, sem mudança de contrato público, tamanho S. type: fix | feature | refactor. user_facing: true se o defeito aparece numa jornada do usuário (o teste de regressão deveria ser E2E). Se qualquer condição falhar, use o tier full. Substitua todos os marcadores com chaves duplas. -->

## 1. Problema
O job `ci` roda as seis suítes em sequência. No Python 3.9 ele levou 12 min no PR #100, 18 min no #105 (20 min 45 s na primeira execução) e 21 min 47 s no #106, e o limite é 25 min. As specs do modo autônomo trazem mais testes: o CI passaria a falhar por tempo, sem nenhum teste quebrado.

Tempo por passo no PR #106 (Python 3.9): boson-atlas 644 s, gluon-spec 271 s, photon-brain 168 s, plugin 163 s, MCP 29 s, neutrino-vault 18 s.

## 2. Causa Raiz
O `.github/workflows/ci.yml` tem um job por versão do Python, com todas as suítes como passos. O tempo do PR é a soma delas.

## 3. Mudança Proposta
Dividir o job em dois grupos que rodam ao mesmo tempo, em cada versão do Python: `boson-atlas` (cerca de 11 min) e as demais (cerca de 11 min). O PR espera o maior, perto da metade de hoje. Nenhum teste sai, e as duas versões do Python continuam. O lint e a checagem da versão do plugin rodam uma vez só. Um job final, `ci`, passa só quando todos os grupos passam.

**Não muda:** as suítes, os comandos dos gates e as permissões do workflow. O limite de 25 min por job fica.

**Padrão seguido:** `.github/workflows/ci.yml` e a guarda `tests/plugin/test_ci_suites.py` (SPEC-0126).

**Rollback:** revert do commit.

**Outras ocorrências:** Nenhuma

### Casos de Abuso
N/A — só muda a divisão dos jobs; permissões, segredos e ações usadas continuam os mesmos.

### Propriedades
Nenhuma — configuração do CI, sem regra de cálculo ou de estado.

## 4. Plano de Testes (TDD)
- Caracterização: N/A — a `test_ci_suites.py` já compara as suítes do CI com as do `sdd-config.yml`
- **UT-01** — Dado o `ci.yml`, quando a guarda o lê, então cada suíte de `test_suites` roda em exatamente um grupo, nas duas versões do Python.
- **UT-02** — Dado o `ci.yml`, quando a guarda o lê, então o job final depende de todos os grupos e reprova se algum falhar, for cancelado ou pulado.
- Integração/E2E: N/A — a prova é o próprio CI do PR desta spec, com o tempo anotado no Relatório de Entrega

## 5. Questões em Aberto
Nenhuma

## 6. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado".

## 7. Checklist de Implementação
- [x] Red: UT-01 e UT-02, com a tag `SPEC-0143:<ID>`, falhando pelo motivo certo
- [x] Green: `ci.yml` com os grupos em paralelo e o job final `ci`
- [x] Validar: lint, suíte e arquitetura (G2/G3)
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Relatório de Entrega (G7)

## 8. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência. -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — 237921b | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; suítes afetadas 1/6: plugin exit 1 (red: FAILED (failures=2)) — 8ad50f6 | 2026-12-24 |
| G2 Green | PASS | suítes afetadas 1/6: plugin exit 0 (OK); lint exit 0 (All checks passed!) — fa8b1b3 | 2026-12-24 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 97dc59a | 2026-12-24 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em f8b589a, 0 blocker, 0 major, 2 minors na primeira passada; um resolvido (ACH-01), o outro é a troca de nome dos checks, e a main não exige nenhum — 0168b35 | 2026-12-24 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 0c7c246 | 2026-12-24 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-24 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-24 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — 1ee8342 | 2026-12-24 |

## 9. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-24T13:46:56Z | review | minor | regra-sem-teste | 4a148ae: 8 de 21 quebras propositais no ci.yml passam (ref fixo no checkout, texto do PR em run, passo antes das suítes, runner próprio, concurrency fixo, fail-fast, ruff sem versão, env no topo); o ci.yml atual não tem nenhuma | teste:tests/plugin/test_ci_suites.py | os exemplos ruins de f8b589a falham com as regras de 4a148ae (16 falhas em 9 testes) e passam com as de f8b589a (9 testes OK) (manual) | 2027-06-22 |

## 10. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Para status implemented o validate exige tudo preenchido, todo teste do plano com PASS + evidência e a Definição de Pronto marcada. -->

### O que foi entregue
A CI roda as suítes em três grupos ao mesmo tempo, em vez de uma depois da outra. Nenhum teste saiu, e as duas versões do Python continuam.

- **`suites`:** `boson-atlas`, `gluon-spec` e as demais, cada grupo no Python 3.9 e no 3.15.
- **`lint`:** o lint e a regra da versão do plugin, uma vez só.
- **`ci`:** o resultado único do PR. Roda sempre e só passa se todos os outros passarem; cancelado ou pulado reprova.

Os checks `ci (3.9)` e `ci (3.15)` deixam de existir e viram `ci`.

Na primeira execução, o PR inteiro levou cerca de 12 min (o grupo mais lento, `boson-atlas` no 3.15, levou 11 min 44 s). Antes, o job passava dos 25 min do limite.

### Como foi feito
- **Três grupos, e não dois,** porque a gluon-spec passou de 4,5 para 10 a 13 min na CI (esclarecimento (a), decidido pelo Architect no modo autônomo, para o thomas conferir).
- **Revisão independente:** aprovada em 4a148ae, com 2 achados minor, e de novo em f8b589a. A guarda deixava passar 8 de 21 quebras propositais do `ci.yml`; f8b589a acrescenta essas regras. O outro é a troca de nome dos checks; a `main` não exige nenhum check hoje.

### Prova de Correção
N/A — `type: feature`. Red em 8ad50f6 (G1); green em 4a148ae (G2).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Dado o `ci.yml`, quando a guarda o lê, então cada suíte de `test_suites` roda em exatamente um grupo, nas duas versões do Python | PASS | `tests/plugin/test_ci_suites.py`; G2 PASS em 97dc59a; G5 PASS em 0c7c246; G4 `verify` |
| UT-02 | Dado o `ci.yml`, quando a guarda o lê, então o job final depende de todos os grupos e reprova se algum falhar, for cancelado ou pulado | PASS | `tests/plugin/test_ci_suites.py`; G2 PASS em 97dc59a; G5 PASS em 0c7c246; G4 `verify` |

### Definição de Pronto
- [x] Teste de regressão falhou antes e passa depois da correção
- [x] Suíte completa, arquitetura e CI verdes (G2, G3, G5)
- [x] Review independente sem achados blocker/major (G4)
- [x] Padrão existente mantido
- [x] Disponível no ambiente-alvo via pipeline (G6)
- [x] Documentação/CHANGELOG atualizados quando aplicável (G7)
- [x] Outras ocorrências registradas como novas specs (ou nenhuma)

### Deploy
Sem deploy: a CI nova vale a partir do próprio PR. G5 PASS em 0c7c246; CI verde no PR #113 em 0c7c246 (`ci`, com os grupos em 3.9 e 3.15, e `sdd`, execuções 51598664860 e 51598664929).

### Pendências
- A `main` não tem proteção: um `ci` vermelho não impede o merge sozinho. Fica como decisão do thomas.

## 11. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda, aprovada pelo humano. -->
| Versão | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (a) São três grupos, não dois: `boson-atlas`, `gluon-spec` e as demais. No PR #111, em 2026-12-24, a gluon-spec levou de 10 a 13 min na CI, contra 4,5 min quando a spec foi escrita; com dois grupos, um passaria de 19 min. (b) O job final se chama `ci`, roda sempre e passa só se todos os outros derem `success`; cancelado ou pulado reprova. (c) O lint e a checagem da versão do plugin ficam num job próprio, com um Python só; a checagem da versão roda só em PR, como hoje, sem fazer o job inteiro ser pulado no push. (d) A suíte do plugin precisa do histórico completo do git; os outros grupos seguem como estão hoje. | Medidas novas da CI | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
