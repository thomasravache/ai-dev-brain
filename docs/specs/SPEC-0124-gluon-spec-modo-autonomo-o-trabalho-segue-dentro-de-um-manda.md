---
id: SPEC-0124
title: "gluon-spec: modo autônomo, o trabalho segue dentro de um mandato enquanto a pessoa está fora"
tier: epic
type: feature
status: implemented
created: 2026-12-23
depends_on: []
adrs: [ADR-0029, ADR-0031]
external: []
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0124 — gluon-spec: modo autônomo, o trabalho segue dentro de um mandato enquanto a pessoa está fora (Épico)

<!-- type: feature | migration | foundation (produto novo: ver references/greenfield.md). O épico não é executado: define visão, decisões, decomposição e entrega. Quem executa são as specs filhas (tier full ou lite, tamanho S/M, `parent: SPEC-0124`). A ordem de execução é calculada a partir do frontmatter das filhas (`spec_graph.py waves`). -->

## 1. Visão
A pessoa sai, diz o que quer adiantado e até quando, e o trabalho anda sem ela, com as mesmas regras de sempre: contrato aprovado por ela, teste antes do código, revisor separado e prova em cada gate. Na volta, ela lê em poucos minutos o que ficou pronto e o que precisa dela.

O modo muda **quando** a pessoa aprova, nunca **se** aprova.

## 2. Escopo
**Objetivos (dentro do escopo):**
- **Tirar o que faz o trabalho parar ou se repetir**, com ou sem modo autônomo: conflito entre PRs (SPEC-0125) e suíte completa em todo gate (SPEC-0126).
- **Falha que não se repete:** todo achado grave ou repetido vira proteção automática ou motivo registrado (SPEC-0131).
- **Mandato e laço:** objetivo, prazo, escopo e limites num arquivo, e um comando que diz o que fazer agora ou por que parar (SPEC-0127).
- **Aprovação que não trava:** em lote antes de sair e por comentário no PR quando a pessoa está fora (SPEC-0128).
- **Volta rápida:** relatório gerado e decisões a confirmar (SPEC-0129).
- **Máquina que não para:** sem suspender, com memória, disco e energia vigiados, e retomada se o agente cair (SPEC-0137).
- **Conforto no Claude Code:** um comando para sair e a continuação automática (SPEC-0130).

**Não-objetivos (fora do escopo):**
- H1 provisório ou aprovação dada por agente. Se o relatório mostrar muito tempo parado por falta de H1, o assunto volta com esses números.
- Deploy em produção, gastos, apagar dados e uso de credenciais: nunca entram num mandato.
- Contornar permissões do agente ou da plataforma.
- Várias sessões no mesmo mandato.

## 3. Arquitetura Alvo
**Contexto:** projeto existente. O `spec_graph.py` já diz a fase e o próximo passo só pelos arquivos (`status`, `next`), já registra impedimentos e já tem H2 automático (`h2_policy: auto-on-green`). Falta a autorização com prazo, o laço e a aprovação à distância.

```text
pessoa ── objetivo, prazo, escopo ──► mandate start ──► docs/mandates/MAND-NNNN.md
                                                             │
   ┌─────────────────────────────────────────────────────────┘
   ▼
mandate next ── continue: SPEC-X, passo ──► agente segue a gluon-spec (G1 a G5, PR) ──┐
   ▲   │                                                                              │
   │   ├── check_approvals ──► lê o comentário no PR ──► approve --via <link>         │
   │   └── stop: prazo, sem trabalho, encerrado ──► mandate report ──► pessoa         │
   └──────────────────────────────────────────────────────────────────────────────────┘
Fora do núcleo, opcionais: machine.py (não suspender, vigiar, retomar), hook de parada, /fermion:autopilot
```

**Decisões (ADRs):** ADR-0029 — autonomia por mandato em arquivo, núcleo agnóstico e adaptadores opcionais. ADR-0031 — índice, CHANGELOG e versão mudam só num PR de versão; muda a regra de versão do ADR-0005.

**Regras de arquitetura a garantir (G3):**
- O `spec_graph.py` continua arquivo único, só com biblioteca padrão e sem rede (ADR-0001).
- O núcleo não cita agente, plataforma de PR nem sistema operacional dos adaptadores (SPEC-0130:UT-04).
- Nenhum comando amplia ou renova um mandato (SPEC-0127).

## 4. Decomposição
| Spec | Título | Tier | Tipo | Tamanho | Depende de | Consome contrato de |
|---|---|---|---|---|---|---|
| SPEC-0126 | Só os testes afetados até o G5 | full | feature | M | — | — |
| SPEC-0131 | Achado grave ou repetido vira proteção | full | feature | M | — | — |
| SPEC-0125 | PRs sem conflito de índice e versão | full | feature | M | — | — |
| SPEC-0127 | Mandato e laço | full | feature | M | SPEC-0131 | — |
| SPEC-0128 | Fila, aprovação em lote e pelo celular | full | feature | M | SPEC-0127 | — |
| SPEC-0129 | Relatório de volta e decisões a confirmar | full | feature | S | SPEC-0127 | — |
| SPEC-0137 | Máquina ativa, vigiada e com retomada | full | feature | M | SPEC-0129 | — |
| SPEC-0130 | Autopilot e continuação automática no Claude Code | full | feature | S | SPEC-0137 | SPEC-0127@2 |
| SPEC-0144 | Ensaio de permissões antes do mandato | full | feature | S | SPEC-0129 | — |

Todas mexem no `spec_graph.py` ou nos testes dele, então andam **em sequência**, na ordem da tabela, mesmo quando não dependem uma da outra. As proteções vêm antes da autonomia (thomas, 2026-12-23): o épico de segurança, SPEC-0065, entra entre a SPEC-0131 e a SPEC-0125.

## 5. Estratégia de Entrega
- **Ambientes:** não há servidor. Cada filha entra por PR e chega pelo plugin ou pela cópia da pasta da skill.
- **Entrega por onda:** cada filha serve sozinha.
  - Com a 0125 e a 0126, o trabalho de hoje já fica mais rápido.
  - Com a 0127, já dá para sair e deixar specs aprovadas andando.
  - A 0128 evita a parada por falta de aprovação, a 0129 encurta a volta, a 0137 evita e supera as quedas e a 0130 dá conforto.
- **Feature flags:** N/A — sem mandato e sem as chaves novas do `sdd-config.yml`, nada muda.
- **Rollback:** reverter o merge da filha.
- **Métricas de sucesso pós-release:** nos três primeiros mandatos, contar specs que chegaram ao PR, conflitos entre PRs, tempo parado por falta de H1 e decisões revertidas.

## 6. Riscos & Mitigações
- **O agente se dá um mandato ou uma aprovação.** O script não tem como provar quem digitou. Mitigação: texto literal, autor e origem registrados, como no `approved_by` de hoje; a regra no `SKILL.md`; o relatório mostra tudo o que foi aprovado e por onde.
- **Trabalho em cima de contrato ruim.** Mitigação: só anda spec com H1; o `brief` deixa a leitura curta, e o contrato aprovado tem impressão digital (SPEC-0128).
- **Laço sem fim.** Mitigação: prazo obrigatório de até 24 h, 3 falhas pulam a spec e a dúvida sempre responde "pare" (SPEC-0127).
- **Falha que só aparece no G5.** Mitigação: arquivo sem mapa roda tudo, e nada entra na base sem a suíte completa (SPEC-0126).
- **Parada inesperada** (suspensão, memória, disco, bateria, erro da API, limite de uso). Em 2026-12-23 esta máquina tinha cerca de 5 GB livres e o swap cheio. Mitigação: conferência antes de cada passo, uma suíte pesada por vez e retomada pelos arquivos (SPEC-0137). Queda de energia e atualização forçada não dá para evitar, só retomar.
- **O agente para e pede permissão.** O mandato não resolve isso. Mitigação: checagem antes de a pessoa sair (SPEC-0130).

## 7. Critérios de Aceite do Épico
- [x] Dois PRs de specs diferentes entram na base, em sequência, sem conflito de índice ou versão — SPEC-0125:IT-02
- [x] Uma mudança em um módulo roda só a suíte dele no G2 e todas no G5 — SPEC-0126:IT-01
- [x] Um achado grave reprova o G4 até ter proteção provada — SPEC-0131:IT-01
- [x] Um mandato anda de spec em spec, pula a que travou e para no prazo — SPEC-0127:IT-01
- [x] Specs são aprovadas em lote, e contrato mudado depois do H1 é acusado — SPEC-0128:IT-01
- [x] O relatório mostra o que está pronto, o que travou e o que precisa da pessoa — SPEC-0129:IT-01
- [x] Um agente morto no meio do trabalho é chamado de novo e continua na mesma spec, sem perder mudança — SPEC-0137:IT-02
- [x] No Claude Code, o trabalho continua enquanto o mandato está ativo e para com ele — SPEC-0130:IT-01

## 8. Questões em Aberto
- [x] H1 provisório para specs criadas na ausência? — Não; aprovação em lote e por comentário (thomas, 2026-12-23)
- [x] As abordagens novas mudam este épico, ou viram épicos próprios? — Regra por falha entra aqui (SPEC-0131), antes do mandato; casos de abuso e testes de propriedade vão para a SPEC-0065; prova formal e reescrita ficam anotadas para o futuro (thomas, 2026-12-23)

## 9. Aprovação (H1)
Uma aprovação humana cobre o épico e as specs filhas apresentadas junto com ele. Registrada no frontmatter (`approved_by`, `approved_at`) do épico e de cada filha.

## 10. Registro de Impedimentos
<!-- Problemas que envolvem várias filhas (conflito de integração da onda, CI quebrado, decisão transversal). Impedimento que trava uma filha específica vai na própria filha. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 11. Relatório de Entrega
<!-- Preenchido ao fechar o épico: o que foi entregue, como (ondas e deploys com versão/data), resultado dos critérios de aceite com os testes que os provam, métricas pós-release, pendências como novas specs. `spec_graph.py report SPEC-0124` ajuda a montar. -->

### O que foi entregue
O modo autônomo. A pessoa diz o objetivo e o prazo, autoriza e sai; o agente segue de spec em spec, com os mesmos gates, e na volta ela lê um relatório curto. Nada muda para quem não abre um mandato.

- **Base mais rápida:** PRs sem conflito de índice e versão (SPEC-0125), só os testes afetados até o G5 (SPEC-0126) e achado grave que vira proteção (SPEC-0131).
- **Mandato:** objetivo, escopo e prazo num arquivo, e o próximo passo por comando (SPEC-0127); aprovação em lote e por comentário (SPEC-0128); relatório de volta (SPEC-0129).
- **Trabalho que não para:** máquina ativa, vigiada e com retomada (SPEC-0137); ensaio de permissões antes de sair (SPEC-0144); `/fermion:autopilot` e continuação automática no Claude Code (SPEC-0130).

### Como foi entregue
- As nove filhas entraram na `main` por PR, cada uma com revisão independente e a suíte completa. As últimas vieram nos PRs #111 (SPEC-0137), #112 (SPEC-0144) e #114 (SPEC-0130), em 2026-12-24.
- **Versão:** plugin `fermion` 2026.12.15 e gluon-spec 2026.12.8, no PR #115, em 2026-12-24.
- A SPEC-0143 (CI em grupos paralelos, PR #113) não é filha deste épico, mas foi necessária: a CI passava do limite de 25 min.

### Critérios de aceite
| Critério | Prova |
|---|---|
| PRs sem conflito de índice ou versão | SPEC-0125:IT-02 PASS; G5 em aced9bc |
| Só a suíte afetada no G2 e todas no G5 | SPEC-0126:IT-01 PASS; G5 em b74cdf2 |
| Achado grave reprova até ter proteção | SPEC-0131:IT-01 PASS; G5 em 69ed4d3 |
| Mandato anda, pula a spec travada e para no prazo | SPEC-0127:IT-01 PASS; G5 em 5f67079 |
| Aprovação em lote, com contrato mudado acusado | SPEC-0128:IT-01 PASS; G5 em 32d3ee6 |
| Relatório com pronto, travado e o que precisa da pessoa | SPEC-0129:IT-01 PASS; G5 em cac73cb |
| Agente morto é chamado de novo e continua na mesma spec | SPEC-0137:IT-02 PASS; G5 em 6a66594 |
| No Claude Code, continua com o mandato e para com ele | SPEC-0130:IT-01 PASS; G5 em c79f9b8 |

### Métricas pós-release
Ainda sem números: saem dos três primeiros mandatos, como diz a seção 5.

### Pendências
- **Primeiro mandato inteiro numa sessão real,** do "sim" da pessoa até o PR. Até aqui, o comando e o hook foram testados separados numa sessão real do Claude Code.
- **Para o thomas conferir:** as decisões marcadas nas filhas como tomadas pelo Architect no modo autônomo, entre elas a Emenda v2 da SPEC-0130.
- **Propostas de spec:** a marca do piloto não valer em cópia da pasta nem em mandato futuro de mesmo número; `approve --by` recusar nome de agente; `machine.keep_awake_command`, para manter também a tela acesa.

## 12. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda, aprovada pelo humano. -->
| Versão | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
