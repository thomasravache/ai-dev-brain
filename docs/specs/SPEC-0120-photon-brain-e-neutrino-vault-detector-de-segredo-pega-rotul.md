---
id: SPEC-0120
title: "photon-brain e neutrino-vault: detector de segredo pega rótulo com valor na linha seguinte e frase"
tier: lite
type: fix
user_facing: false
status: proposed
created: 2026-12-11
parent:
depends_on: []
consumes_contract: []
touches: [skills/photon-brain/scripts/brain.py, skills/photon-brain/tests/test_confidential.py, skills/photon-brain/CHANGELOG.md, skills/neutrino-vault/scripts/vault.py, skills/neutrino-vault/tests/test_store.py, skills/neutrino-vault/CHANGELOG.md, .claude-plugin/plugin.json]
adrs: []
external: []
size: S
approved_by:
approved_at:
---

# SPEC-0120 — photon-brain e neutrino-vault: detector de segredo pega rótulo com valor na linha seguinte e frase

<!-- Tier lite: bug fix ou mudança pequena, um módulo, sem mudança de contrato público, tamanho S. type: fix | feature | refactor. user_facing: true se o defeito aparece numa jornada do usuário (o teste de regressão deveria ser E2E). Se qualquer condição falhar, use o tier full. Substitua todos os marcadores com chaves duplas. -->

## 1. Problema
O detector de segredo deixa passar dois formatos comuns de colar credencial:

- **Valor na linha de baixo do rótulo:** `senha:` seguido de quebra de linha e do valor.
- **Rótulo em frase:** `a senha é Abc123Secret`.

O detector é o mesmo nas duas skills: `SECRET_LABEL_RE` em `skills/photon-brain/scripts/brain.py`, copiado para `skills/neutrino-vault/scripts/vault.py` (SPEC-0116).

- **Na photon-brain:** a nota é guardada com o segredo em claro.
- **No `store` da neutrino-vault:** as `--notes` aceitam quebra de linha. Sem TTY, o valor volta inteiro na linha de comando impressa.

Achado 3 da revisão G4 da SPEC-0116.

## 2. Causa Raiz
`SECRET_LABEL_RE` só aceita `[ \t]*` entre o `:`/`=` e o valor, então uma quebra de linha corta o casamento. A expressão também exige `:` ou `=` depois do rótulo, então "senha é X" e "senha X" não casam.

## 3. Mudança Proposta
- **O que muda:** a expressão passa a aceitar uma quebra de linha entre o rótulo com `:`/`=` e o valor. Também passa a aceitar o verbo de ligação ("é", "is", "eh") entre o rótulo e o valor. A mudança é a mesma nas duas cópias, e cada uma mantém o comentário que aponta a origem.
- **O que NÃO muda:**
  - o que já é detectado hoje;
  - as máscaras e as mensagens;
  - os falsos positivos já testados: um rótulo sem valor e uma frase sobre senha sem valor não são acusados.

**Padrão seguido:** `SECRET_LABEL_RE` e `_labeled_spans` em `brain.py` (SPEC-0050 e SPEC-0112), e a cópia em `vault.py` (SPEC-0116).

**Rollback:** reverter o commit.

**Outras ocorrências:** são as duas cópias citadas; esta spec cobre as duas.

## 4. Plano de Testes (TDD)
- Caracterização: N/A, porque os casos atuais já estão cobertos em `test_confidential.py` e no UT-04 da SPEC-0116 e seguem verdes.
- **UT-01** — Dado o texto com `senha:`, uma quebra de linha e um valor falso montado por concatenação, quando a photon-brain checa a nota, então acusa o segredo e mascara o valor.
- **UT-02** — Dado `a senha é <valor falso>`, quando a photon-brain checa, então acusa o segredo. "a senha é forte" e "troque a senha" não são acusados.
- **UT-03** — Dado `--notes` com os mesmos dois formatos, quando o `store` roda, então sai com 2 sem repetir o valor. O `looks_secret` acusa os dois.
- Integração/E2E: N/A. É regra de texto pura, coberta em unidade nas duas skills.

## 5. Questões em Aberto
- [ ] Quais verbos de ligação entram além de "é" e "is", e em quais idiomas, sem gerar falso positivo em texto comum? (thomas)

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
