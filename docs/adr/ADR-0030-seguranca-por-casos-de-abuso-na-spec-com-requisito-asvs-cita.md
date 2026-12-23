---
id: ADR-0030
title: Segurança por casos de abuso na spec, com requisito ASVS citado por versão; varredura complementa
status: proposed
origin: decision
date: 2026-12-23
pillars: []
decision_makers: [thomas]
consulted: []
informed: []
supersedes:
superseded_by:
enforced_by: "SPEC-0132:UT-11 (catálogo cobre todos os gatilhos)"
---

# ADR-0030 — Segurança por casos de abuso na spec, com requisito ASVS citado por versão; varredura complementa

<!-- Formato MADR (Markdown Architectural Decision Records). status: proposed | accepted | rejected | deprecated | superseded — vira accepted quando a spec que o introduz é aprovada (H1); superseded exige superseded_by. origin: decision (recomendada: compare 2–3 opções e cite fontes com data, ou declare "não verificado") | user (escolhida pelo usuário: respeite, sem reabrir a discussão, e registre riscos e custo) | as-is (documenta um padrão que já existe no projeto). enforced_by: teste de arquitetura que garante a decisão (G3), ou "N/A — motivo". -->

## Contexto e Problema
Os ataques mais comuns em apps feitos com IA são falhas de permissão e de regra de negócio. O processo tem só um campo livre e uma varredura opcional. Em que a skill deve se apoiar para prevenir esses ataques, sem prender o projeto a uma ferramenta e sem virar burocracia?

## Direcionadores da Decisão
- Agnóstico de linguagem, agente, fornecedor e sistema operacional.
- Pegar falha de permissão e de regra, que ferramenta quase não vê.
- Barato: a pessoa lê em um minuto, antes de existir código.
- Verificável por script.

## Opções Consideradas
- A: casos de abuso curtos na spec, pedidos pelo tipo da mudança, com requisito do ASVS 5.0 (AISVS 1.0 para IA) citado por versão; varreduras complementam.
- B: checklist do ASVS nível 1 em toda spec.
- C: só varreduras nos gates.

## Resultado da Decisão
**Opção escolhida:** A, porque liga cada ataque a um teste antes do código e só aparece quando a mudança pede.

Regras:
- O caso é da funcionalidade, com tentativa, resultado que bloqueia e teste.
- O requisito é citado pelo ID com a versão (`v5.0.0-8.2.2`), e o texto do catálogo é nosso.
- Varredura é comando declarado pelo projeto; a falta dela aparece na evidência.
- Achado de agente revisor só bloqueia com teste que o reproduz.

### Consequências
- **Boa**, porque cobre o que scanner não vê e a pessoa aprova sabendo o que foi previsto.
- **Boa**, porque funciona sem nenhuma ferramenta instalada.
- **Ruim**, porque depende de quem escreve a spec pensar no caso; o catálogo e o G4 reduzem isso, sem eliminar.
- **Ruim**, porque os IDs do ASVS mudam entre versões e o catálogo precisa de revisão.

### Confirmação (G3)
SPEC-0132:UT-11 compara o catálogo com os gatilhos do script. A qualidade dos casos é conferida na revisão (G4).

## Prós e Contras das Opções
| Critério (peso) | A: casos de abuso | B: checklist ASVS | C: só varredura |
|---|---|---|---|
| Pega permissão e regra (3) | sim | em parte: genérico | quase nada |
| Custo por spec (2) | baixo, só quando pede | alto, sempre | nenhum |
| Agnóstico (3) | sim | sim | depende da ferramenta |
| Verificável por script (2) | sim | só que foi marcado | sim |

## Mais Informações
- [ASVS 5.0.0](https://github.com/OWASP/ASVS/tree/v5.0.0_release/5.0/en): IDs, licença CC BY-SA 4.0 e limites da automação — lido em 2026-12-23.
- [AISVS 1.0](https://github.com/OWASP/AISVS/tree/v1.0/1.0/en): requisitos para IA — lido em 2026-12-23.
- [ABSENTIA](https://arxiv.org/abs/2610.00977): CodeQL e Semgrep com 0 de 30 falhas de acesso; preprint — lido em 2026-12-23.
- [EPAM](https://arxiv.org/pdf/2606.00167): 17, 15 e 9 falhas de regra; um app só — lido em 2026-12-23.
- SPEC-0065 e filhas.
