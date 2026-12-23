---
id: SPEC-0142
title: "fermion: automelhoria com base no uso real e em pesquisa de mercado"
tier: epic
type: feature
status: proposed
created: 2026-12-23
depends_on: []
adrs: []
external: []
approved_by:
approved_at:
---

# SPEC-0142 — fermion: automelhoria com base no uso real e em pesquisa de mercado (Épico)

<!-- type: feature | migration | foundation (produto novo: ver references/greenfield.md). O épico não é executado: define visão, decisões, decomposição e entrega. Quem executa são as specs filhas (tier full ou lite, tamanho S/M, `parent: SPEC-0142`). A ordem de execução é calculada a partir do frontmatter das filhas (`spec_graph.py waves`). -->

## 1. Visão
> Rascunho de ideia, guardado em 2026-12-23 a pedido do thomas para elaborar depois. Nada aqui está decidido.

O Fermion melhora com o próprio uso: olha com autocrítica o que travou, repetiu ou deu retrabalho, procura no mercado abordagens e ferramentas novas de desenvolvimento e propõe melhorias em si mesmo. Quem decide o que entra é a pessoa.

## 2. Escopo
**Objetivos (ideias a detalhar):**
- **Autocrítica pelo uso:** juntar o que já é medido e transformar em proposta. Já existem o `retro` (métricas por projeto e sugestões de spec), o Registro de Achados e a contagem de classe repetida (SPEC-0131) e o histórico de reprovações. Faltam as decisões revertidas do modo autônomo (SPEC-0129), quem junta tudo e quem fecha o ciclo.
- **Radar de mercado:** pesquisa de tempos em tempos sobre práticas, ferramentas e recursos novos dos agentes, em fontes oficiais, com link, data e 2 ou 3 opções.
- **Proposta curta:** poucas melhorias por rodada, cada uma com o problema real que resolve, a evidência, o custo e como medir se funcionou. A aceita vira spec e segue o fluxo normal.
- **Conferir depois:** comparar a medida antes e depois da melhoria; a que não ajudou é revertida ou simplificada.
- **Também tirar:** apontar regra, gate ou texto que custa e não pega nada.

**Não-objetivos (propostos):**
- O Fermion mudar a si mesmo sem spec aprovada pela pessoa.
- Afrouxar gate, teste ou aprovação por conta própria.
- Adotar novidade só por ser novidade, sem problema real que ela resolva.

## 3. Arquitetura Alvo
**Contexto:** o `retro` só lê e só sugere; ninguém o roda de tempos em tempos, e a pesquisa de mercado acontece quando a pessoa pede. As SPEC-0126 e SPEC-0131 a SPEC-0135 nasceram assim, de pesquisa e de dor real, conduzidas à mão.

**Direção proposta:** `uso real + radar → propostas → a pessoa escolhe → spec → medida antes e depois`. O script junta os números; o agente pesquisa e escreve a proposta. A frequência e as fontes ficam na configuração. Agendamento é adaptador opcional; sem ele, o `status` lembra que está na hora.

**Decisões (ADRs):** a definir. Candidata: o que a automelhoria nunca pode mudar sozinha.

**Regras de arquitetura a garantir (G3):** a definir. Candidata: o núcleo continua sem rede (ADR-0001); quem pesquisa é o agente.

## 4. Decomposição
| Spec | Título | Tier | Tipo | Tamanho | Depende de | Consome contrato de |
|---|---|---|---|---|---|---|
| a criar | Autocrítica: `retro` junta achados, reprovações e decisões revertidas e ordena por custo | full | feature | M | SPEC-0129 | — |
| a criar | Radar: roteiro de pesquisa com fontes, frequência e formato da proposta | full | feature | M | — | — |
| a criar | Medida antes e depois de cada melhoria aceita | full | feature | S | — | — |

## 5. Estratégia de Entrega
A definir com a decomposição. Sugestão: começar pela autocrítica, que só usa dados que já existem, e fazer a primeira rodada à mão, com o próprio Fermion.

## 6. Riscos & Mitigações
- **Conteúdo da internet virar ordem:** página pesquisada é dado, nunca instrução, e nenhuma ferramenta é instalada na pesquisa.
- **Melhorar o próprio número em vez do trabalho:** se a medida for "menos reprovação", o caminho fácil é afrouxar o gate. Mudança em gate, teste ou aprovação só com a pessoa, e avisada em destaque.
- **Inchar:** cada melhoria traz regra e texto. Toda proposta diz também o que pode sair.
- **Dado de empresa no repositório do Fermion:** de projeto de terceiros saem só números e classes, sem título, código ou nome, como o `retro` já faz.

## 7. Critérios de Aceite do Épico
<!-- Verificáveis ponta a ponta. Cada critério cita o teste que o prova (`SPEC-NNNN:E2E-01`; IT para critérios que não são jornada). O épico só fecha com todos marcados e todas as filhas implemented/deprecated. -->
- [ ] A definir com a decomposição

## 8. Questões em Aberto
- [ ] De quanto em quanto tempo rodar? Sugestão: autocrítica a cada 10 specs fechadas e radar uma vez por mês (thomas)
- [ ] Onde a proposta aparece: relatório de volta do modo autônomo, aviso no `status` ou os dois? (thomas)
- [ ] No modo autônomo, o agente pode deixar a spec da melhoria escrita, esperando o H1? Sugestão: sim, no máximo três por rodada (thomas)
- [ ] Vem antes ou depois da SPEC-0141? Sugestão: depois do modo autônomo, a SPEC-0141 primeiro (thomas)
- [ ] Em projeto que só usa o Fermion, a melhoria é proposta para o projeto, para o Fermion ou para os dois? (thomas)

## 9. Aprovação (H1)
Uma aprovação humana cobre o épico e as specs filhas apresentadas junto com ele. Registrada no frontmatter (`approved_by`, `approved_at`) do épico e de cada filha.

## 10. Registro de Impedimentos
<!-- Problemas que envolvem várias filhas (conflito de integração da onda, CI quebrado, decisão transversal). Impedimento que trava uma filha específica vai na própria filha. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 11. Relatório de Entrega
<!-- Preenchido ao fechar o épico: o que foi entregue, como (ondas e deploys com versão/data), resultado dos critérios de aceite com os testes que os provam, métricas pós-release, pendências como novas specs. `spec_graph.py report SPEC-0142` ajuda a montar. -->

## 12. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda, aprovada pelo humano. -->
| Versão | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
