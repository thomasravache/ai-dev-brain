---
id: SPEC-0140
title: "gluon-spec: caminho sensível que não casa ou fica fora dos commits da spec"
tier: lite
type: fix
user_facing: false
security: none
status: proposed
created: 2026-12-23
parent:
depends_on: [SPEC-0134]
consumes_contract: []
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/references/security.md, skills/gluon-spec/CHANGELOG.md, .claude-plugin/plugin.json]
adrs: [ADR-0001]
external: []
size: S
approved_by:
approved_at:
---

# SPEC-0140 — gluon-spec: caminho sensível que não casa ou fica fora dos commits da spec

<!-- Tier lite: bug fix ou mudança pequena, um módulo, sem mudança de contrato público, tamanho S. type: fix | feature | refactor. user_facing: true se o defeito aparece numa jornada do usuário (o teste de regressão deveria ser E2E). Se qualquer condição falhar, use o tier full. Substitua todos os marcadores com chaves duplas. -->

## 1. Problema
A SPEC-0134 compara os arquivos alterados com `security.paths`. A revisão dela achou duas situações em que a proteção fica desligada sem ninguém saber:
- **Caminho que nunca casa:** um padrão com erro de digitação, começando com `/`, com `\` ou com `//` passa no `validate` e nunca casa com nada.
- **Arquivo fora da conta:** arquivo sensível alterado dentro de um commit de merge, num commit sem `Refs` ou num commit de spec que o PR não cita não é comparado, nem no `verify` nem no `pr-check`.

O esperado é avisar sobre o padrão que não casa e comparar o PR inteiro.

**Reprodução:** o revisor da SPEC-0134 reproduziu os casos em dc56fd6. Contorno: conferir os padrões à mão e olhar no review os commits de merge.

## 2. Causa Raiz
O `validate` confere só o formato dos padrões, sem olhar os arquivos do repositório. O gatilho usa a lista de commits da spec, que deixa de fora merges e commits sem `Refs`; o `pr-check` já compara o PR inteiro com `touches`, mas não com `paths`.

## 3. Mudança Proposta
- `validate` avisa (WARN), por gatilho, o padrão de `security.paths` que não casa com nenhum arquivo versionado. Não reprova, porque a pasta pode ser criada pela própria mudança.
- `pr-check` compara todos os arquivos do PR com `security.paths`: gatilho atingido que nenhuma spec citada declarou, com caso de abuso, segue a política de `security.cases`. Se todas as specs citadas foram aprovadas sem o campo `security`, só avisa, como na SPEC-0134. O gatilho que o `verify` de uma spec já acusou não é repetido. PR `[no-spec]` recebe aviso.
- `pr-check` mostra uma vez só o erro de configuração de `security`, e não uma vez por spec.
- `references/security.md` diz que um padrão com curinga no último nome de pasta (`src/*/**`) também conta um arquivo solto ali.
- Não muda: o `verify` por spec, os gatilhos em `waived` e o projeto sem `security.paths`.

**Padrão seguido:** a comparação de `touches` que o `pr-check` já faz.

**Rollback:** reverter o merge.

**Outras ocorrências:** Nenhuma conhecida.

### Casos de Abuso
N/A — a mudança só amplia uma conferência que já existe; não trata acesso, dado de usuário nem serviço externo.

## 4. Plano de Testes (TDD)
<!-- Mínimo: um teste de regressão que reproduz o problema e FALHA antes da correção, no nível em que o defeito aparece (IT para fronteiras de I/O, E2E para jornadas de usuário). Código sem cobertura: primeiro CH-xx fixando o comportamento atual. Tag no código: `SPEC-0140:<ID>`. Modo privado: sem tag no código; aponte o teste no fim da linha com `→ caminho::nome` (ex.: `→ tests/test_soma.py::test_soma`). Categoria sem teste: "N/A — motivo" SEM ID. -->
- Caracterização: N/A — os testes da SPEC-0134 já fixam a comparação por spec.
- **UT-01** — Dado um padrão que não casa com nenhum arquivo versionado, quando `validate` roda, então há aviso com o gatilho e o padrão, sem reprovar; padrão que casa não gera aviso.
- **UT-02** — Dado um arquivo sensível alterado em commit de merge, sem `Refs` ou de spec não citada, quando `pr-check` roda, então segue a política e diz o arquivo e o gatilho; declarado com caso por uma spec citada, não há mensagem; com specs aprovadas sem o campo, só há aviso; e o que o `verify` já acusou aparece uma vez.
- **UT-03** — Dado um PR com duas specs e `security` inválida, quando `pr-check` roda, então o erro aparece uma vez.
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
| G0 Spec | PASS | validate: 0 erro(s) — e5552c1 | 2026-12-23 |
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
