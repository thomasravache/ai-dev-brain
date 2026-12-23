---
id: ADR-0031
title: Índice, CHANGELOG e versão mudam só num PR de versão
status: proposed
origin: decision
date: 2026-12-23
pillars: []
decision_makers: [thomas]
consulted: []
informed: []
supersedes:
superseded_by:
enforced_by: "SPEC-0125:UT-01 e SPEC-0125:IT-02"
---

# ADR-0031 — Índice, CHANGELOG e versão mudam só num PR de versão

<!-- Formato MADR (Markdown Architectural Decision Records). status: proposed | accepted | rejected | deprecated | superseded — vira accepted quando a spec que o introduz é aprovada (H1); superseded exige superseded_by. origin: decision (recomendada: compare 2–3 opções e cite fontes com data, ou declare "não verificado") | user (escolhida pelo usuário: respeite, sem reabrir a discussão, e registre riscos e custo) | as-is (documenta um padrão que já existe no projeto). enforced_by: teste de arquitetura que garante a decisão (G3), ou "N/A — motivo". -->

## Contexto e Problema
Todo PR regrava o `INDEX.md`, o CHANGELOG e o número de versão. Com dois PRs abertos, o segundo sempre conflita, mesmo quando o código não tem nada em comum. Como deixar vários PRs abertos ao mesmo tempo sem perder índice, histórico e versão?

## Direcionadores da Decisão
- PRs independentes entram na base sem conflito.
- Nada é escrito direto na base (mandato 7).
- Agnóstico: sem exigir Node, bot nem plataforma específica.
- Opcional: projeto que não quer continua como hoje.

## Opções Consideradas
- A: PR de versão montado por um comando, a partir das specs fechadas.
- B: adotar release-please, Changesets ou towncrier.
- C: `merge=union` no `.gitattributes`.

## Resultado da Decisão
**Opção escolhida:** A, porque a spec já guarda o texto da mudança e nenhuma ferramenta nova é exigida.

Regras, com `index_policy: release`:
- O PR comum não muda `INDEX.md`, CHANGELOG nem versão.
- O PR de versão muda só isso e não leva mudança de comportamento.
- A última versão é marcada pelo último commit que mudou o arquivo de `release_marker`, sem depender de tag.
- Neste repositório, o PR de versão também atualiza a cópia em `tools/sdd/`. O ADR-0005 proíbe atualizar a cópia no PR que muda o comportamento do script; no PR de versão só o número muda.
- O merge do PR de versão segue a regra dos outros: é da pessoa, ou do agente só se ela liberar.

### Consequências
- **Boa**, porque PRs independentes deixam de conflitar e o PR extra do `vendor` some.
- **Ruim**, porque quem usa o plugin só recebe a mudança quando o PR de versão entra.
- **Ruim**, porque o `INDEX.md` da base fica atrasado entre versões; `index --stdout` mostra o atual.

### Confirmação (G3)
SPEC-0125:UT-01 (PR comum não muda o índice) e SPEC-0125:IT-02 (dois PRs entram sem conflito). A checagem da SPEC-0056 passa a exigir a versão só no PR de versão.

## Prós e Contras das Opções
| Critério (peso) | A: PR de versão próprio | B: ferramenta pronta | C: merge=union |
|---|---|---|---|
| Sem conflito (3) | sim | sim | em parte: não resolve versão |
| Agnóstico (3) | sim | Node (duas) ou Python com pacote | sim |
| Reusa a spec (2) | sim | não: outro formato por mudança | sim |
| Manutenção (1) | nossa | da comunidade | nenhuma |

## Mais Informações
- [release-please](https://github.com/googleapis/release-please), Apache-2.0: PR de versão mantido conforme o trabalho entra — lido em 2026-12-23.
- [Changesets](https://github.com/changesets/action/blob/main/version/README.md), MIT: PR criado ou atualizado com as versões — lido em 2026-12-23.
- [towncrier](https://towncrier.readthedocs.io/en/stable/), MIT: fragmento por mudança para evitar conflito — lido em 2026-12-23.
- Não verificado: nenhuma das três foi executada.
- SPEC-0125, ADR-0005, SPEC-0056.
