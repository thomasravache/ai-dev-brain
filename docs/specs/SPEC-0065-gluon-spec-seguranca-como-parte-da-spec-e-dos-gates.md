---
id: SPEC-0065
title: "gluon-spec: segurança como parte da spec e dos gates"
tier: epic
type: feature
status: implemented
created: 2026-11-16
depends_on: []
adrs: [ADR-0030]
external: []
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0065 — gluon-spec: segurança como parte da spec e dos gates (Épico)

<!-- type: feature | migration | foundation (produto novo: ver references/greenfield.md). O épico não é executado: define visão, decisões, decomposição e entrega. Quem executa são as specs filhas (tier full ou lite, tamanho S/M, `parent: SPEC-0065`). A ordem de execução é calculada a partir do frontmatter das filhas (`spec_graph.py waves`). -->

> **Origem:** pedido do thomas em 2026-11-16 (anti-hacking, anti-DDoS, vazamento de cookies e sessão, práticas atuais) e a lista de 14 ataques comuns em apps feitos com IA, de 2026-12-23. Pesquisa de mercado feita em 2026-12-23, com as fontes em cada filha.

## 1. Visão
Uma mudança que mexe com acesso, dinheiro, dados de usuário ou IA chega à aprovação já com os abusos previstos e os testes que os bloqueiam. A pessoa vê isso na spec, antes de existir código, e a evidência dos gates diz o que foi varrido e o que não foi.

## 2. Escopo
**Objetivos (dentro do escopo):**
- **Casos de abuso na spec**, pedidos pelo tipo da mudança, com catálogo pronto para adaptar (SPEC-0132).
- **Varreduras por camada**, com a ausência visível (SPEC-0133).
- **Gatilho conferido pelos arquivos**, roteiro do revisor e decisões de base sobre sessão, abuso de recurso e IA (SPEC-0134).
- **Propriedades testadas com muitas entradas** onde há dinheiro, saldo ou limite (SPEC-0135).

**Não-objetivos (fora do escopo):**
- Substituir teste de invasão feito por especialista ou prometer app sem falha.
- Proteger contra ataque volumétrico (DDoS de rede): é da infraestrutura, e a decisão fica registrada em ADR.
- Escolher ou instalar ferramenta.
- Prova formal e reescrita por agentes: ver a nota de futuro na seção 3.

## 3. Arquitetura Alvo
**Contexto:** projeto existente. Hoje há `security_scan` opcional no G5, um item no checklist do G4 e os pilares `segredos-dados` e `seguranca-acesso`.

```text
spec: security: [dinheiro]
  G0  casos de abuso com teste, e propriedades ──► H1 (a pessoa vê os abusos previstos)
  G1  testes vermelhos ──► G2 verdes
  G4  arquivos alterados x gatilhos + roteiro do revisor ──► Registro de Achados (SPEC-0131)
  G5  segredos, dependências, código, infraestrutura ──► evidência diz o que faltou
  G6  aplicação no ar, em ambiente de teste
```

**Decisões (ADRs):** ADR-0030 — segurança por casos de abuso na spec, com requisito citado por versão; varredura complementa.

**Regras de arquitetura a garantir (G3):**
- O `spec_graph.py` continua arquivo único, só com biblioteca padrão e sem rede (ADR-0001).
- O núcleo não cita scanner nem biblioteca de teste: os nomes só aparecem como exemplo nas referências.
- Toda chave nova tem padrão, e sem ela o processo de hoje continua igual, com no máximo avisos.

**Nota de futuro (2026-12-23), sem trabalho previsto:**
- **Prova formal** já é útil em núcleos críticos, mas não substitui teste. Com a especificação pronta, modelos acertaram 82% em Dafny, 44% em Verus e 27% em Lean ([Vericoding](https://arxiv.org/abs/2509.22908)). O [Cedar](https://lean-lang.org/use-cases/cedar/), da AWS, usa prova e teste juntos. Uma [análise das previsões do Jarred Sumner](https://news.sulat.com/2026/12/20/sumner-2027-predictions/) não achou projeto que tenha feito a troca.
- **Reescrita por agentes** já acontece apoiada em testes: o [Bun](https://bun.com/blog/bun-in-rust) relata ter portado 535 mil linhas em 11 dias, validado pela suíte que já existia, com 19 regressões. O que prepara um projeto para isso é o que o Fermion já pede: contrato e testes que não dependem da implementação.
- **Quando reabrir:** um projeto real com núcleo crítico, ou uma reescrita planejada.

## 4. Decomposição
| Spec | Título | Tier | Tipo | Tamanho | Depende de | Consome contrato de |
|---|---|---|---|---|---|---|
| SPEC-0132 | Casos de abuso na spec, por tipo de mudança | full | feature | M | SPEC-0131 | — |
| SPEC-0133 | Varreduras por camada, com ausência visível | full | feature | S | SPEC-0132 | — |
| SPEC-0134 | Gatilho conferido pelos arquivos e roteiro do revisor | full | feature | M | SPEC-0131, SPEC-0132 | — |
| SPEC-0135 | Propriedades testadas com muitas entradas | full | feature | M | SPEC-0132 | — |

Todas mexem no `spec_graph.py`, então andam em sequência, na ordem da tabela, depois da SPEC-0131 e antes do mandato (SPEC-0127).

## 5. Estratégia de Entrega
- **Ambientes:** não há servidor. Cada filha entra por PR e chega pelo plugin ou pela cópia da pasta da skill.
- **Entrega por onda:** cada filha serve sozinha; a 0132 já cobre os ataques que nenhuma ferramenta pega.
- **Feature flags:** N/A — as chaves `security` e `properties` ligam e desligam.
- **Rollback:** reverter o merge da filha.
- **Métricas de sucesso pós-release:** nas dez primeiras specs com gatilho, contar casos que mudaram o contrato antes do H1, achados de segurança no G4 e dispensas.

## 6. Riscos & Mitigações
- **Caso de fachada.** O gate prova que o caso e o teste existem, não que são bons. Mitigação: checklist e roteiro no G4.
- **Gatilho esquecido.** Mitigação: `security.paths` (SPEC-0134); sem ele, só a declaração.
- **Burocracia.** Mitigação: uma linha por caso, `none` com motivo e dispensa por projeto.
- **Falsa segurança.** Mitigação: a evidência diz o que não foi varrido, e os não-objetivos dizem o que isto não cobre.
- **Requisito desatualizado.** Mitigação: ID sempre com a versão (`v5.0.0-…`).

## 7. Critérios de Aceite do Épico
- [x] Uma spec que mexe com dinheiro não passa do G0 sem caso de abuso com teste — SPEC-0132:IT-01
- [x] A evidência do G5 e do G6 diz o que foi varrido, o que faltou e o que foi dispensado — SPEC-0133:IT-01
- [x] Mudança em caminho sensível sem gatilho declarado reprova o G4 — SPEC-0134:IT-01
- [x] Uma spec de risco declara a propriedade com teste, e a rodada maior entra no G5 — SPEC-0135:IT-01

## 8. Questões em Aberto
- [x] A regra por falha, os casos de abuso e as propriedades vêm antes do modo autônomo? — Sim, nesta ordem (thomas, 2026-12-23)
- [x] Prova formal e reescrita entram agora? — Não; só a nota de futuro (thomas, 2026-12-23)

## 9. Aprovação (H1)
Uma aprovação humana cobre o épico e as specs filhas apresentadas junto com ele. Registrada no frontmatter (`approved_by`, `approved_at`) do épico e de cada filha.

## 10. Registro de Impedimentos
<!-- Problemas que envolvem várias filhas (conflito de integração da onda, CI quebrado, decisão transversal). Impedimento que trava uma filha específica vai na própria filha. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 11. Relatório de Entrega
### O que foi entregue
Segurança passou a fazer parte da spec e dos gates, sempre configurável e sem exigir ferramenta:
- **SPEC-0132:** casos de abuso por tipo de mudança, cada um com teste (PR #103).
- **SPEC-0133:** varreduras por camada, com o que faltou e o que foi dispensado na evidência (PR #104).
- **SPEC-0134:** gatilho conferido pelos arquivos mudados e roteiro de segurança do revisor (PR #105).
- **SPEC-0135:** propriedades testadas com muitas entradas e rodada maior no G5 (PR #106).

### Como foi feito
Em sequência, na ordem da decomposição, cada filha no seu PR, com CI verde. Chega pelo plugin 2026.12.11 a 2026.12.14, depois do merge.

### Critérios de aceite
| Critério | Prova |
|---|---|
| Spec com dinheiro não passa do G0 sem caso de abuso | SPEC-0132:IT-01 PASS |
| G5 e G6 dizem o que foi varrido, faltou e foi dispensado | SPEC-0133:IT-01 PASS |
| Caminho sensível sem gatilho reprova o G4 | SPEC-0134:IT-01 PASS |
| Spec de risco declara a propriedade e a rodada maior entra no G5 | SPEC-0135:IT-01 PASS |

### Pendências
- SPEC-0119, SPEC-0139 e SPEC-0140, propostas, esperam o H1.
- Escolher as ferramentas de varredura deste repositório (SPEC-0133).
- Métrica pós-release: acompanhar as dez primeiras specs com gatilho, como a seção 5 pede.

## 12. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda, aprovada pelo humano. -->
| Versão | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
