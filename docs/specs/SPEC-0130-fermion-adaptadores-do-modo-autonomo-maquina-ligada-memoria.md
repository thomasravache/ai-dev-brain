---
id: SPEC-0130
title: "fermion: adaptadores do modo autônomo (máquina ligada, memória e Claude Code)"
tier: full
type: feature
user_facing: false
status: proposed
created: 2026-12-23
parent: SPEC-0124
depends_on: [SPEC-0127]
consumes_contract: [SPEC-0127@1]
contract_version: 1
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/**, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, hooks/**, commands/**, tests/plugin/**, README.md, .claude-plugin/plugin.json]
adrs: [ADR-0029]
external: []
size: M
approved_by:
approved_at:
---

# SPEC-0130 — fermion: adaptadores do modo autônomo (máquina ligada, memória e Claude Code)

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
Confortos opcionais em volta do mandato: manter o computador ligado até o prazo, respeitar a memória livre e, no Claude Code, o comando `/fermion:autopilot` e a continuação automática.

## 2. Motivação & Escopo
**Motivação:** o núcleo funciona em qualquer agente, mas depende de o agente lembrar de perguntar o próximo passo e de a máquina não dormir nem ficar sem memória.

**Objetivos (dentro do escopo):**
- `keep_awake.py`: uma interface, um adaptador por sistema (Linux, macOS e Windows), encerrado no prazo ou com o fim do mandato.
- Chave `min_free_memory_mb`: com pouca memória, `mandate next` pede para não abrir outro agente.
- Claude Code: `/fermion:autopilot` (cria o mandato e faz a checagem de saída) e hook de parada que consulta o `mandate next`.
- Guia para agentes sem hook: laço de shell que chama o agente de novo enquanto a resposta for `continue`.

**Não-objetivos (fora do escopo):**
- Impedir desligamento por bateria ou pela pessoa.
- Mudar permissões ou configurações do agente.
- Agendar mandatos.

## 3. Dependências
- **Implementações necessárias:** SPEC-0127 — tudo aqui consome `mandate next`.
- **Contratos consumidos:** [SPEC-0127@1]
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** o plugin já tem o hook de início de sessão (SPEC-0058), que nunca falha a sessão, e o comando `/fermion:deliver`.

**Decisão:** cada adaptador é um arquivo à parte, chamado só se existir; o `spec_graph.py` não cita nenhum.

**Justificativa:** cumpre o princípio 1: sem adaptador, o modo continua funcionando.

**Desvio do padrão existente:** um segundo script na pasta da gluon-spec, fora da regra de arquivo único do ADR-0001; o ADR-0029 cobre.

**Alternativas descartadas:** pôr tudo no `spec_graph.py` (prende o núcleo a sistemas operacionais); só documentar o comando de cada sistema (a pessoa esquece de desligar).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0029.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** o hook de parada responde em até 5 s.
- **Segurança:** o hook só lê o mandato e nunca libera permissão; sem mandato ativo, não interfere.
- **Privacidade e dados pessoais:** N/A — não lê dados.
- **Disponibilidade e resiliência:** hook ou adaptador que falha não derruba a sessão: avisa e deixa parar.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `keep_awake.py | hooks/stop.py | /fermion:autopilot`

```text
keep_awake.py --until <ISO> [--mandate MAND-NNNN]
  Linux: systemd-inhibit | macOS: caffeinate | Windows: SetThreadExecutionState
  exit 0 terminou no prazo ou com o mandato | exit 4 sistema sem adaptador (mensagem, o trabalho segue)
sdd-config.yml: min_free_memory_mb: 0      # 0 = não checar
mandate next: memória abaixo do mínimo → "parallel": 1; sem como medir → usa max_parallel
hooks/stop.py: mandate next = continue → pede para seguir com a spec e o passo; stop, erro ou sem mandato → deixa parar
/fermion:autopilot "<objetivo>" até <hora>
  1. mostra escopo, prazo e limites e espera o "sim"   2. checa permissões, conta do git, memória e energia
  3. mandate start   4. keep_awake   5. segue o mandate next
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Manter ligado | sistema com adaptador | comando certo por sistema, encerrado no prazo | UT-01, IT-01 |
| Sem adaptador | sistema desconhecido | exit 4 com mensagem | UT-02 |
| Memória | abaixo do mínimo | `parallel: 1` | UT-03 |
| Hook continua | `mandate next` = continue | pede para seguir com a spec e o passo | UT-04, IT-02 |
| Hook deixa parar | stop, erro, sem mandato ou sem o projeto | não interfere | UT-05, IT-02 |
| Núcleo agnóstico | `spec_graph.py` | não cita ferramenta de agente nem de sistema dos adaptadores | UT-06 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — O comando montado para cada um dos três sistemas é o esperado.
- **UT-02** — Sistema desconhecido sai com 4.
- **UT-03** — Pouca memória reduz o paralelismo; sem medição, não muda.
- **UT-04** — Com `continue`, a saída do hook traz a spec e o passo.
- **UT-05** — Nos demais casos, a saída é vazia e o exit é 0.
- **UT-06** — Teste de arquitetura: o núcleo não cita os adaptadores.

### 7.3 Testes de Integração
- **IT-01** — No Linux, `keep_awake.py` com prazo curto inicia e encerra o processo do sistema (comando falso no PATH).
- **IT-02** — O hook real, com um projeto temporário, continua com mandato ativo e para depois do `stop`.

### 7.4 Testes de Contrato
- **CT-01** — A saída de `mandate next --json` lida pelo hook segue o contrato da SPEC-0127 (chaves `action`, `spec`, `step`, `reason` e exits 0 e 3).

### 7.5 Testes E2E
- N/A — nenhuma jornada em `critical_journeys`; o fluxo é coberto pelos testes de integração.

### 7.6 Outros
- N/A

**Dublês e dados de teste:** repositório git temporário por teste, com relógio injetado onde há prazo.

**Ambiente de execução:** local e CI (Python 3.9 e a estável mais recente).

## 8. Plano de Rollout
- **Estratégia:** direto, pelo plugin; o comportamento novo só vale quando a chave ou o mandato existe.
- **Dados/schema:** N/A — só arquivos Markdown e YAML novos ou chaves opcionais.
- **Compatibilidade:** sem mandato ativo, nada muda para quem já usa o plugin.
- **Observabilidade:** avisos no stderr do hook.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
- [ ] Conferir na documentação do Claude Code o formato e os limites do hook de parada antes do G0 (Architect)
- [ ] Divide em duas specs, uma para a máquina e outra para o Claude Code? Recomendado: sim, se o guia de laço e o hook passarem de 15 arquivos (Architect)

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. Cada fase começa pelos testes. -->

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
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

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
<!-- comportamento entregue do ponto de vista do usuário/sistema -->

### Como foi feito
<!-- decisões de implementação, módulos/arquivos principais, desvios e emendas (com versão), dívidas assumidas -->

### Prova de Correção
<!-- type fix: o teste de regressão falhou antes da correção (commit red + saída) e passa depois (commit green + execução). Outros tipos: "N/A". -->

### Verificação
<!-- Uma linha por teste do plano (todos os IDs da seção 7). Resultado: PASS. Evidência: execução de CI, commit ou relatório. -->
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|

### Definição de Pronto
- [ ] Todos os testes do plano passando e listados na Verificação
- [ ] Todo comportamento do Mapa de Comportamentos coberto e verificado
- [ ] Suíte completa, arquitetura e CI verdes no resultado integrado (G5)
- [ ] Review independente sem achados blocker/major (G4)
- [ ] Padrão arquitetural existente mantido, ou desvio coberto por ADR aprovado
- [ ] Requisitos não-funcionais medidos com evidência (ou N/A justificado)
- [ ] Disponível no ambiente-alvo via pipeline, com smoke/E2E passando no ambiente (G6)
- [ ] Observabilidade e rollback prontos conforme o Plano de Rollout
- [ ] Documentação raiz e CHANGELOG atualizados (G7)
- [ ] Guia de jornadas e mapa do sistema atualizados quando a entrega muda uma jornada ou um componente (G7)
- [ ] Pendências registradas como novas specs (ou nenhuma)

### Deploy
<!-- ambiente(s), versão/tag, data, estratégia, estado da feature flag, execução do pipeline -->

### Pendências
<!-- specs criadas para o que ficou de fora, ou "Nenhuma" -->

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0130`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
