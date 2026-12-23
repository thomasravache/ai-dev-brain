---
id: SPEC-0138
title: "gluon-spec: gates em projeto que fica numa subpasta do repositório"
tier: lite
type: fix
user_facing: false
status: proposed
created: 2026-12-23
parent:
depends_on: [SPEC-0131]
consumes_contract: []
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/references/gates.md, skills/gluon-spec/CHANGELOG.md, .claude-plugin/plugin.json]
adrs: [ADR-0001]
security: none
external: []
size: S
approved_by:
approved_at:
---

# SPEC-0138 — gluon-spec: gates em projeto que fica numa subpasta do repositório

<!-- Tier lite: bug fix ou mudança pequena, um módulo, sem mudança de contrato público, tamanho S. type: fix | feature | refactor. user_facing: true se o defeito aparece numa jornada do usuário (o teste de regressão deveria ser E2E). Se qualquer condição falhar, use o tier full. Substitua todos os marcadores com chaves duplas. -->

## 1. Problema
Quando o projeto com `docs/specs` fica numa subpasta do repositório git (por exemplo `app/`):
- **`gate --run --cwd <worktree>`** roda os comandos na raiz da worktree, e não em `app/`. Quase sempre reprova por não achar o arquivo; se a raiz tiver um comando de mesmo nome, pode medir o projeto errado. O `worktree --create` mostra justamente a raiz, então é fácil cair nisso.
- **`verify` comum** procura as tags dos testes só dentro de `app/`, enquanto o `gate G1 --at` procura no repositório inteiro. Teste em `e2e/`, fora de `app/`, passa em um e reprova no outro.

O esperado é rodar os comandos na pasta do projeto e procurar as tags no repositório inteiro, nos dois casos.

**Reprodução:** o revisor da SPEC-0131 reproduziu o primeiro caso na versão da `main` (2026.11.11) e na nova. Contorno: `--cwd <worktree>/app`.

## 2. Causa Raiz
O `gate` usa a pasta de `--cwd` como veio, sem somar o caminho do projeto a partir da raiz do git, e o `verify` usa a pasta do projeto como limite da busca. A SPEC-0131 corrigiu isso só em `guard --run` e em `gate G1 --at`, na `temp_worktree`.

## 3. Mudança Proposta
- `gate --run --cwd` aceita a raiz da worktree ou a pasta do projeto dentro dela, e roda os comandos na pasta do projeto, com a mesma regra que o `guard --run` já usa.
- `verify` procura as tags no repositório inteiro, como o `gate G1 --at`.
- Não muda: projeto na raiz do repositório, modo privado e a pasta onde o registro é gravado.

**Padrão seguido:** a resolução de pasta de `guard --run` (SPEC-0131).

**Rollback:** reverter o merge.

**Outras ocorrências:** Nenhuma conhecida.

### Casos de Abuso
N/A — muda só a pasta em que rodam comandos que o projeto já declara.

## 4. Plano de Testes (TDD)
<!-- Mínimo: um teste de regressão que reproduz o problema e FALHA antes da correção, no nível em que o defeito aparece (IT para fronteiras de I/O, E2E para jornadas de usuário). Código sem cobertura: primeiro CH-xx fixando o comportamento atual. Tag no código: `SPEC-0138:<ID>`. Modo privado: sem tag no código; aponte o teste no fim da linha com `→ caminho::nome` (ex.: `→ tests/test_soma.py::test_soma`). Categoria sem teste: "N/A — motivo" SEM ID. -->
- Caracterização: N/A — a suíte atual já cobre o projeto na raiz do repositório.
- **UT-01** — Dado um projeto em `app/`, quando `gate G2 --run` roda com `--cwd` na raiz da worktree ou em `app/`, então o comando roda em `app/`, mesmo com outro de mesmo nome na raiz.
- **UT-02** — Dado um projeto em `app/` com um teste marcado em `e2e/`, quando rodam `verify` e `gate G1 --at`, então os dois acham a tag.
- Integração e E2E: N/A — os testes acima já usam a CLI num repositório git temporário.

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
