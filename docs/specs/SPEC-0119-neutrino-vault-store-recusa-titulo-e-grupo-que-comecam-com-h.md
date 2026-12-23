---
id: SPEC-0119
title: "neutrino-vault: store, copy e find recusam nome e termo que começam com hífen"
tier: lite
type: fix
user_facing: false
status: proposed
created: 2026-12-11
parent: SPEC-0114
depends_on: [SPEC-0116, SPEC-0117]
consumes_contract: []
touches: [skills/neutrino-vault/scripts/vault.py, skills/neutrino-vault/tests/test_store.py, skills/neutrino-vault/tests/test_copy_find.py, skills/neutrino-vault/CHANGELOG.md, .claude-plugin/plugin.json]
adrs: []
security: [integracao]
external: []
size: S
approved_by:
approved_at:
---

# SPEC-0119 — neutrino-vault: store, copy e find recusam nome e termo que começam com hífen

<!-- Tier lite: bug fix ou mudança pequena, um módulo, sem mudança de contrato público, tamanho S. type: fix | feature | refactor. user_facing: true se o defeito aparece numa jornada do usuário (o teste de regressão deveria ser E2E). Se qualquer condição falhar, use o tier full. Substitua todos os marcadores com chaves duplas. -->

## 1. Problema
O `vault.py store` (SPEC-0116) aceita um título ou um segmento de grupo que começa com `-`, por exemplo `--title=-g`.

- **Sem grupo:** a ENTRADA `-g` vai como argumento posicional depois do DATABASE. O `keepassxc-cli` a lê como opção e falha.
- **O que a pessoa vê:** exit 1, com a orientação "confira a senha mestra, se a entrada já existe e se o grupo existe". Essa orientação é enganosa, porque o erro foi do nome.

Achado 4 da revisão G4 da SPEC-0116. O mesmo vale para o `copy` e o `find` da SPEC-0117 (achado M2 da revisão G4 dela): `copy -- -t` monta `clip -a password DB -t 10`, e `find -- -q` monta `search DB -q`. Nenhum dos dois mostra valor; o efeito é falha ou um comportamento diferente do pedido.

**Esperado:** `store`, `copy` e `find` recusam o nome ou o termo antes de chamar o gerenciador, com exit 2 e uma mensagem que cita o campo.

## 2. Causa Raiz
`check_name` em `skills/neutrino-vault/scripts/vault.py` valida o tamanho, a `/`, os caracteres de controle e os espaços nas pontas, mas não valida o primeiro caractere. `store_argv`, `copy_argv` e o argv do `search` põem a ENTRADA ou o TERMO como posicional, sem `--` antes.

## 3. Mudança Proposta
- **O que muda:** a validação do título e de cada segmento de grupo (`store`), da entrada e de cada segmento dela (`copy`, direta ou pela referência) e do termo (`find`) passa a recusar `-` no começo, com exit 2 e uma mensagem que cita o campo. É uma regra nova na validação dos contratos das SPEC-0116 e SPEC-0117.
- **O que NÃO muda:** o argv do `add`, do `clip` e do `search`, que continuam sem `--`, e os outros campos. Usuário, URL e notas vão como valor de opção e não são afetados.

**Padrão seguido:** `check_name` e as mensagens de exit 2 da SPEC-0116 (`skills/neutrino-vault/scripts/vault.py`).

**Rollback:** reverter o commit.

**Outras ocorrências:** nenhuma além das três cobertas aqui.

### Casos de Abuso
| Caso | Gatilho | Tentativa | Resultado que bloqueia | Requisito | Testes |
|---|---|---|---|---|---|
| AB-01 | integracao | um nome ou termo que começa com hífen, como `-t`, chega ao gerenciador de senhas como opção, e não como nome | exit 2 citando o campo, sem chamar o gerenciador; `a-b` continua aceito | — | UT-01, UT-02 |

## 4. Plano de Testes (TDD)
- Caracterização: N/A, porque a área já está coberta pelos testes da SPEC-0116.
- **UT-01** — Dado `store --title=-g --prompt` ou `store --group=-x --title T --prompt`, quando o comando roda com TTY, então sai com 2, a mensagem cita o campo e o `run_adapter` não é chamado. Um título com hífen no meio, como `a-b`, continua aceito.
- **UT-02** — Dado `copy -- -t`, `copy keepass://-t`, `copy G/-x` ou `find -- -q`, quando o comando roda com TTY, então sai com 2, a mensagem cita a entrada ou o termo e o `run_adapter` não é chamado. `copy a-b` e `find a-b` continuam aceitos.
- Integração/E2E: N/A. O defeito está na validação, antes de qualquer processo externo, e o UT-01 o reproduz nesse nível.

## 5. Questões em Aberto
Nenhuma.

## 6. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado".

## 7. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. -->

## 8. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência. -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — d039150 | 2026-12-23 |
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
