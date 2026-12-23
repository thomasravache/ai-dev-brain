---
id: ADR-0029
title: Autonomia por mandato em arquivo, com núcleo agnóstico e adaptadores opcionais
status: proposed
origin: decision
date: 2026-12-23
pillars: []
decision_makers: [thomas]
consulted: []
informed: []
supersedes:
superseded_by:
enforced_by: "skills/gluon-spec/tests/test_architecture.py (SPEC-0130:UT-04)"
---

# ADR-0029 — Autonomia por mandato em arquivo, com núcleo agnóstico e adaptadores opcionais

<!-- Formato MADR (Markdown Architectural Decision Records). status: proposed | accepted | rejected | deprecated | superseded — vira accepted quando a spec que o introduz é aprovada (H1); superseded exige superseded_by. origin: decision (recomendada: compare 2–3 opções e cite fontes com data, ou declare "não verificado") | user (escolhida pelo usuário: respeite, sem reabrir a discussão, e registre riscos e custo) | as-is (documenta um padrão que já existe no projeto). enforced_by: teste de arquitetura que garante a decisão (G3), ou "N/A — motivo". -->

## Contexto e Problema
A pessoa quer sair e deixar o trabalho andando. Como autorizar isso sem que o agente aprove o próprio trabalho (mandato 9), sem depender da memória da conversa e sem prender o Fermion a um agente ou sistema operacional?

## Direcionadores da Decisão
- A pessoa decide: H1, H2 e produção continuam dela.
- Agnóstico: precisa funcionar em qualquer agente com shell.
- O estado fica nos arquivos: a autorização sobrevive à compactação e à troca de sessão.
- Pouco retrabalho e pouca espera.

## Opções Consideradas
- **A — Mandato em arquivo:** o script calcula o próximo passo, só anda spec com H1, e os adaptadores são opcionais.
- **B — Mandato com H1 provisório:** specs criadas na ausência são implementadas antes da aprovação, com o merge bloqueado.
- **C — Recurso do agente:** hooks, memória e laço de uma ferramenta específica.

## Resultado da Decisão
**Opção escolhida:** A, porque mantém o H1 sobre um contrato que a pessoa viu, funciona sem nenhuma ferramenta específica e não gera horas de trabalho que podem ser descartadas.

**Regras:**
- O mandato tem autor, prazo de até 24 h, escopo e limites, com as palavras da pessoa. Nenhum comando o amplia ou renova.
- Só anda spec com H1. O H1 pode ser dado em lote ou à distância, e sempre registra a origem.
- Dúvida que dá para desfazer segue a regra do mandato e fica registrada. A que não dá vira impedimento.
- Produção, gastos, apagar dados e credenciais nunca entram num mandato. Merge, só se liberado nele.
- O núcleo (`spec_graph.py` e `SKILL.md`) não cita agente, plataforma ou sistema operacional. O que é específico fica em adaptador à parte, e sem ele o modo funciona.

### Consequências
- **Boa**, porque as regras de aprovação não mudam e a autorização vira evidência versionada.
- **Ruim**, porque o trabalho para quando acabam as specs aprovadas e a pessoa não responde. O relatório mede esse tempo.
- **Ruim**, porque num agente sem hook a continuação depende de ele seguir a skill ou de um laço externo.

### Confirmação (G3)
Teste de arquitetura da SPEC-0130 (UT-04): o núcleo não cita os adaptadores. As regras do mandato são testadas na SPEC-0127.

## Prós e Contras das Opções
| Critério (peso) | A — mandato em arquivo | B — com H1 provisório | C — recurso do agente |
|---|---|---|---|
| A pessoa decide (3) | sim | em parte | depende |
| Agnóstico (3) | sim | sim | não |
| Pouco retrabalho (2) | sim | não | sim |
| Não parar por falta de H1 (2) | em parte | sim | em parte |

## Mais Informações
Decisão discutida com o thomas em 2026-12-23. O formato do hook de parada foi conferido na [documentação do Claude Code](https://code.claude.com/docs/en/hooks) em 2026-12-23 (SPEC-0130).
