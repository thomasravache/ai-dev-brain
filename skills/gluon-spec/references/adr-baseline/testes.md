---
id: {{id}}
title: {{title}}
status: proposed
origin: decision
date: {{created}}
pillars: [testes]
baseline: testes@2026.09
decision_makers: []
consulted: []
informed: []
supersedes:
superseded_by:
enforced_by:
---

# {{id}} — {{title}}

<!-- ADR de base do pilar "Estratégia de testes" (catálogo SDD 2026.09). Fixa REGRAS verificáveis; a tecnologia é escolha do projeto (campos com chaves duplas). Ajuste as regras ao produto — remover uma regra exige registrar o motivo em Consequências — ou dispense o pilar em sdd-config.yml (pillars.waived). Só vira accepted com aprovação humana (H1). -->

## Contexto e Problema
Sem estratégia explícita, os testes ficam desbalanceados (muitos E2E instáveis ou nenhum teste de integração real) e o CI deixa de ser confiável. {{Contexto do produto que torna este pilar relevante: porte, usuários, dados, restrições}}

## Direcionadores da Decisão
- {{direcionadores do projeto (enquadramento do produto, orçamento, equipe)}}

## Opções Consideradas
- {{Opção A — ferramenta ou abordagem}}
- {{Opção B}}

## Resultado da Decisão
**Opção escolhida:** {{opção}}, porque {{motivo ligado aos direcionadores}}.

**Regras (verificáveis):**
- Níveis e obrigatoriedade conforme a skill: unitário, integração com dependências reais, contrato entre specs e E2E das jornadas de usuário.
- A suíte completa roda no CI em toda solicitação de mudança.
- As jornadas críticas estão em `critical_journeys` no sdd-config e cada uma tem ao menos um E2E.
- Teste instável é defeito: vai para quarentena por no máximo {{N}} dias com spec aberta para corrigir; nunca retry-até-passar.
- Cobertura das linhas alteradas ≥ {{meta, ex: 80%}} quando a medição estiver configurada.

**Ferramenta por nível:**
<!-- Uma linha por nível: ferramenta ou abordagem, por que, onde roda. Nível que não se aplica: "N/A — motivo" na coluna Ferramenta. Unitário, Integração e E2E são verificados pelo validate. -->
| Nível | Ferramenta / abordagem | Por quê | Onde roda |
|---|---|---|---|
| Unitário | {{ferramenta}} | {{motivo}} | {{local + CI}} |
| Integração | {{ferramenta + como as dependências reais sobem (containers, emulador, banco local)}} | {{motivo}} | {{local + CI}} |
| Contrato | {{ferramenta ou abordagem | N/A — sem contrato entre specs/serviços}} | {{motivo}} | {{CI}} |
| E2E | {{ferramenta | N/A — sem jornada de usuário (ex.: biblioteca)}} | {{motivo}} | {{local + CI + staging}} |
| Carga | {{ferramenta | N/A — sem meta de desempenho nos RNFs}} | {{motivo}} | {{staging}} |
| Acessibilidade | {{ferramenta | N/A — sem interface}} | {{motivo}} | {{CI}} |

**Propriedades (muitas entradas geradas; técnica usada nos níveis acima):** {{biblioteca, versão e como uma falha no PR se repete: semente fixa ou a semente impressa na falha | N/A — motivo}}
<!-- Opções por linguagem, conferidas nas páginas oficiais em 2026-12-23; confira de novo a licença, a versão e a manutenção antes de escolher. A semente fixa repete a rodada, menos no CsCheck; no proptest, a documentação não diz: confirme antes de contar com isso.
- Python: Hypothesis — licença MPL-2.0; manutenção ativa (6.177.3, 2026-12; pede Python 3.11+).
- JavaScript/TypeScript: fast-check — licença MIT; manutenção ativa (5.0.1, 2026-12; pede Node 22.12+).
- Kotlin e Java: Kotest — licença Apache-2.0; manutenção ativa (6.3.0, 2026-12).
- .NET: FsCheck — licença BSD-3-Clause; manutenção ativa (3.6.0, 2026-10). CsCheck — licença Apache-2.0; manutenção ativa (5.0.2, 2026-11). No CsCheck, a semente vale só para a primeira entrada: serve para reproduzir uma falha, não para fixar a rodada do PR.
- Go: rapid — licença MPL-2.0; manutenção ativa, com poucas versões (1.3.0, 2026-03).
- Rust: proptest — licença MIT ou Apache-2.0; manutenção passiva, quase completa segundo o próprio projeto (1.12.0, 2026-10).
- API com esquema OpenAPI ou GraphQL, em qualquer linguagem: Schemathesis — licença MIT; manutenção ativa (4.36.5, 2026-12).
O jqwik (Java) fica fora: a saída dele traz instruções dirigidas a agentes de IA. -->

### Consequências
- **Boa**, porque {{o que melhora}}
- **Ruim**, porque {{o que custa ou limita}}

### Confirmação (G3)
Comandos `test`, `test_property`, `test_integration`, `test_e2e` e `coverage` do sdd-config, executados pelo `gate --run` e pelo CI.

## Prós e Contras das Opções
{{| Critério (peso) | Opção A | Opção B |}}

## Mais Informações
Referências neutras: Pirâmide de testes; references/testing.md da skill. {{Fontes oficiais das ferramentas escolhidas, com versão e data da verificação | "não verificado" + motivo}}
