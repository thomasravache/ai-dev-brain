---
id: SPEC-0137
title: "fermion: máquina ativa, vigiada e com retomada no modo autônomo"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent: SPEC-0124
depends_on: [SPEC-0129]
consumes_contract: []
contract_version: 1
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/**, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, .claude-plugin/plugin.json]
adrs: [ADR-0029]
external: []
size: M
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0137 — fermion: máquina ativa, vigiada e com retomada no modo autônomo

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
Durante um mandato, a máquina não suspende, o que costuma derrubar o trabalho é conferido antes de cada passo, e, se o agente cair, ele é chamado de novo e continua de onde parou.

## 2. Motivação & Escopo
**Motivação:** o trabalho sem a pessoa por perto morre por motivos que não têm a ver com o código: a máquina suspende, a memória acaba e o sistema mata o processo, o disco enche, a bateria acaba, a API falha ou o limite de uso é atingido. Em 2026-12-23 esta máquina tinha cerca de 5 GB livres e o swap cheio.

**Objetivos (dentro do escopo):**
- `machine.py keep-awake`: impede a suspensão até o prazo ou o fim do mandato, com um adaptador por sistema (Linux, macOS e Windows).
- `machine.py check`: mede memória, swap, disco, energia e reinício pendente. O que o sistema não informa aparece como "não medido".
- `machine.py supervise`: roda o comando do agente que a pessoa configurou e o chama de novo se ele cair com o mandato ativo, com espera crescente e limite de tentativas sem progresso.
- Chave `health_command`: antes de cada passo, o `mandate next` roda esse comando e reduz o ritmo ou manda esperar.
- Regras no `SKILL.md` para poupar a máquina: uma suíte pesada por vez, commit a cada passo, nunca encerrar processo que não iniciou.
- Paradas e retomadas no relatório de volta (SPEC-0129).

**Não-objetivos (fora do escopo):**
- Encerrar programas da pessoa para liberar memória.
- Mudar configurações de energia do sistema de forma permanente.
- Evitar queda de energia, atualização forçada do sistema ou desligamento pela pessoa: nesses casos vale a retomada.
- Contornar limite de uso ou permissão do agente.
- Religar uma sessão aberta num aplicativo: o `supervise` só cuida de agente chamado por comando.

## 3. Dependências
- **Implementações necessárias:** SPEC-0129, que traz o relatório; por ela, a SPEC-0127 (`mandate next`).
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** o estado do trabalho já está nos arquivos e commits, então retomar é só perguntar de novo ao `mandate next`. O núcleo não pode conhecer o sistema operacional (ADR-0029).

**Decisão:** um script separado, `machine.py`, com os adaptadores por sistema. O núcleo só conhece um comando declarado no `sdd-config.yml` e o código de saída dele.

**Justificativa:** quem usa outro monitor troca o comando, e sem a chave o modo funciona. A retomada depende só dos arquivos, por isso serve para qualquer agente de linha de comando.

**Desvio do padrão existente:** um segundo script na pasta da gluon-spec, fora da regra de arquivo único do ADR-0001; o ADR-0029 cobre.

**Alternativas descartadas:** medir dentro do `spec_graph.py` (prende o núcleo ao sistema); usar um serviço do sistema (instalação, permissão e um formato por sistema); matar processos para liberar memória (perigoso).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0029.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** `check` responde em até 2 s.
- **Segurança:** `supervise` roda só o comando que a pessoa configurou, sem acrescentar opção que afrouxe permissão; `machine.py` nunca encerra processo que não iniciou.
- **Privacidade e dados pessoais:** o registro guarda horário, medida e motivo, sem conteúdo da conversa.
- **Disponibilidade e resiliência:** falha ao medir conta como "não medido" e nunca para o trabalho; o inibidor de suspensão é encerrado mesmo com erro.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `machine.py keep-awake | check | supervise; sdd-config.yml: health_command, machine, agent_command`

```text
sdd-config.yml
  health_command: "python3 <pasta da skill>/scripts/machine.py check"   # vazio = não confere
  agent_command: ""                 # usado só pelo supervise
  machine:                          # 0 desliga o item
    min_free_memory_mb: 1024
    max_swap_pct: 90
    min_free_disk_mb: 2048
    min_battery_pct: 30             # só quando está na bateria

machine.py check [--json]     mede e compara; cada item: valor | "não medido"
  exit 0  tudo certo
  exit 1  atenção: um item passou do limite
  exit 2  crítico: memória ou disco abaixo da metade do mínimo, ou bateria abaixo da metade
mandate next, com health_command:
  0 → normal | 1 → acrescenta "parallel": 1 e "health": "<motivo>"
  2 → "kind": "wait", com o motivo e "rode de novo em 5 minutos"
  outro código, erro ou mais de 5 s → normal, com aviso

machine.py keep-awake --until <ISO> [--mandate MAND-NNNN]
  Linux: systemd-inhibit | macOS: caffeinate | Windows: SetThreadExecutionState
  exit 0 terminou no prazo ou com o mandato | exit 4 sistema sem adaptador (avisa; o trabalho segue)

machine.py supervise --mandate MAND-NNNN
  enquanto o mandate next disser continue: liga o keep-awake e roda agent_command
  o processo terminou: espera 1, 5 e depois 15 minutos e chama de novo; commit novo zera a contagem
  5 chamadas seguidas sem commit novo → para e registra
  exit 0 mandato acabou | exit 2 sem agent_command | exit 5 parou sem progresso
registro: <pasta do git>/sdd/machine.log, fora da árvore, para não sujar os gates
mandate report: bloco "Paradas da máquina ou do agente", lido desse registro
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Manter ligada | sistema com adaptador | comando certo por sistema, encerrado no prazo ou no fim do mandato | UT-01, IT-01 |
| Sistema sem adaptador | desconhecido | exit 4 com mensagem | UT-02 |
| Medir | cada item dentro, acima e muito acima do limite | exit 0, 1 e 2, com o item e o valor | UT-03 |
| Não medido ou desligado | sistema não informa; limite 0 | aparece como "não medido"; não é conferido | UT-04 |
| Reduzir o ritmo | `health_command` sai com 1 | `parallel: 1` e motivo | UT-05 |
| Esperar | `health_command` sai com 2 | `kind: wait` com o motivo | UT-06 |
| Conferência quebrada | erro, demora ou chave vazia | segue normal; com aviso nos dois primeiros | UT-07 |
| Agente caiu | comando termina com o mandato ativo | chama de novo com espera crescente | UT-08, IT-02 |
| Sem progresso | 5 chamadas sem commit novo | para, exit 5, registra | UT-09 |
| Mandato acabou | `mandate next` diz stop | não chama de novo, exit 0 | UT-10 |
| Relatório | registro com paradas; sem registro | bloco com horário e motivo; "nada" | UT-11 |
| Configuração inválida | limite negativo ou `supervise` sem comando | `validate` reprova; exit 2 | UT-12 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — O comando montado para cada um dos três sistemas é o esperado.
- **UT-02** — Sistema desconhecido sai com 4 e mensagem.
- **UT-03** — Com medidas simuladas, cada item sai com 0, 1 ou 2 conforme o limite, e a saída diz item e valor.
- **UT-04** — Item que o sistema não informa aparece como "não medido"; com limite 0, não é conferido.
- **UT-05** — Com `health_command` saindo com 1, `mandate next` traz `parallel: 1` e o motivo.
- **UT-06** — Com `health_command` saindo com 2, `mandate next` traz `kind: wait` e o motivo.
- **UT-07** — Com erro, demora ou chave vazia, `mandate next` segue como sem a chave, com aviso quando houve falha.
- **UT-08** — Quando o comando do agente termina com o mandato ativo, ele é chamado de novo depois da espera (relógio injetado).
- **UT-09** — Depois de 5 chamadas sem commit novo, o `supervise` para com 5; um commit no meio zera a contagem.
- **UT-10** — Com o mandato encerrado ou vencido, o `supervise` sai com 0 sem nova chamada.
- **UT-11** — O `mandate report` lista as paradas do registro na ordem, e diz "nada" sem registro.
- **UT-12** — Limite inválido reprova no `validate`, e `supervise` sem `agent_command` sai com 2.

### 7.3 Testes de Integração
- **IT-01** — No Linux, `keep-awake` com prazo curto inicia e encerra o processo do sistema (comando falso no PATH), também quando é interrompido.
- **IT-02** — Num repositório temporário, um agente falso é morto no meio do trabalho; o `supervise` o chama de novo, ele continua na mesma spec e a mudança sem commit não é descartada.

### 7.4 Testes de Contrato
- N/A — nenhum contrato entre specs é consumido.

### 7.5 Testes E2E
- N/A — nenhuma jornada em `critical_journeys`; o fluxo é coberto pelos testes de integração.

### 7.6 Outros
- N/A

**Dublês e dados de teste:** repositório git temporário por teste, com relógio injetado onde há prazo.

**Ambiente de execução:** local e CI (Python 3.9 e a estável mais recente).

## 8. Plano de Rollout
- **Estratégia:** direto, pelo plugin; o comportamento novo só vale quando a chave ou o mandato existe.
- **Dados/schema:** N/A — só arquivos Markdown e YAML novos ou chaves opcionais.
- **Compatibilidade:** sem `health_command` e sem usar os comandos, nada muda.
- **Observabilidade:** `machine.log` e o bloco de paradas no relatório.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
Nenhuma

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: comportamento**
- [x] Red: UT-01 a UT-12, IT-01 e IT-02, com a tag `SPEC-0137:<ID>`, falhando pelo motivo certo
- [x] Green: `machine.py` com `keep-awake`, `check` e `supervise`, e `health_command` no `mandate next`
- [x] Green: documentação da skill e modelo do `sdd-config` (CHANGELOG no PR de versão)

**Fase final: integração e documentação**
- [x] Validar: lint, suíte e arquitetura (G2/G3)
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Relatório de Entrega (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — d02d3c3 | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; suítes afetadas 4/6: gluon-spec exit 1 (red: FAILED (failures=224, skipped=1)); neutrino-vault exit 0 (verde: OK); plugin exit 1 (red: FAILED (failures=1)); mcp exit 0 (verde: OK) — 0ec7f8a | 2026-12-24 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 963216d | 2026-12-24 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 24ff018 | 2026-12-24 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em c5971a3, depois de CHANGES_REQUESTED em e3fc912; 13 achados com proteção — 5f20cf8 | 2026-12-24 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 6a66594 | 2026-12-24 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-24 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-24 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — a0bfbe4 | 2026-12-24 |

### Histórico de reprovações
- G4 FAIL 2026-12-24 — CHANGES_REQUESTED em e3fc912: 3 majors (saída sem limite do health_command, dois agentes na mesma árvore, aviso tardio da suspensão) e 9 minors — 9386bef
- G4 PASS 2026-12-24 — depois de 1 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-24T05:27:22Z | review | major | saida-externa-sem-limite | e3fc912: health_command que escreve muito esgota a memória e derruba mandate next e supervise | teste:skills/gluon-spec/tests/test_machine.py::test_an_endless_output_has_a_limit | falhou em 9d12332, antes da correção; passa em 5f0aa73 (manual) | 2027-06-22 |
| ACH-02 | 2026-12-24T05:27:22Z | review | major | trava-nao-cobre-o-recurso | e3fc912: dois agentes na mesma árvore: supervise morto e reiniciado, mandato trocado ou trava que não pode ser criada | teste:skills/gluon-spec/tests/test_machine.py::test_the_lock_lasts_as_long_as_the_agent | falhou em 9d12332, antes da correção; passa em 5f0aa73 (também test_one_agent_for_each_tree e test_a_lock_that_cannot_be_created) (manual) | 2027-06-22 |
| ACH-03 | 2026-12-24T05:27:23Z | review | major | falha-de-protecao-avisada-tarde | e3fc912: supervise só avisa que a suspensão não está impedida depois que o agente termina | teste:skills/gluon-spec/tests/test_machine.py::test_a_refused_inhibitor_is_told_at_once | falhou em 9d12332, antes da correção; passa em 5f0aa73 (também test_an_inhibitor_that_falls_is_told_at_once) (manual) | 2027-06-22 |
| ACH-04 | 2026-12-24T05:27:23Z | review | minor | resumo-que-nao-resume | e3fc912: esperas com valores diferentes não se juntam no relatório, e o motivo traz itens que estão bem | teste:skills/gluon-spec/tests/test_machine.py::test_a_reason_that_changes_only_in_the_numbers | falhou em 9d12332, antes da correção; passa em 5f0aa73 (também test_the_reason_has_only_what_is_wrong) (manual) | 2027-06-22 |
| ACH-05 | 2026-12-24T05:27:23Z | review | minor | resposta-que-engana | e3fc912: saída 2 com motivo é descartada quando um filho segura o stdout | teste:skills/gluon-spec/tests/test_machine.py::test_a_child_that_holds_the_output | falhou em 9d12332, antes da correção; passa em 5f0aa73 (manual) | 2027-06-22 |
| ACH-06 | 2026-12-24T05:27:23Z | review | minor | erro-lido-como-sucesso | e3fc912: falha passageira do git conta como commit novo; disco com total 0 vira crítico | teste:skills/gluon-spec/tests/test_machine.py::test_a_git_failure_is_not_progress | falhou em 9d12332, antes da correção; passa em 5f0aa73 (também test_a_disk_without_size) (manual) | 2027-06-22 |
| ACH-07 | 2026-12-24T05:27:23Z | review | minor | configuracao-aceita-sem-sentido | e3fc912: health_command true/false passa no validate; 2>&1 e # sem aspas não são explicados | teste:skills/gluon-spec/tests/test_machine.py::test_a_command_that_is_not_a_command | falhou em 9d12332, antes da correção; passa em 5f0aa73 (também test_the_reference_explains_the_quotes) (manual) | 2027-06-22 |
| ACH-08 | 2026-12-24T05:27:24Z | review | minor | leitura-sem-limite | e3fc912: registro enorme ou que não é arquivo comum trava o mandate report | teste:skills/gluon-spec/tests/test_machine.py::test_a_log_that_is_not_a_common_file | falhou em 9d12332, antes da correção; passa em 5f0aa73 (também test_only_the_end_of_a_big_log_is_read) (manual) | 2027-06-22 |
| ACH-09 | 2026-12-24T05:27:24Z | review | minor | regra-sem-teste | e3fc912: 36 de 47 quebras propositais passam; 16 em regra que importa | teste:skills/gluon-spec/tests/test_machine.py::test_one_supervise_for_each_mandate | com as guardas de 9d12332: 20 quebras propositais numa cópia, 20 pegas (manual) | 2027-06-22 |
| ACH-10 | 2026-12-24T06:34:31Z | review | minor | erro-lido-como-sucesso | 5f0aa73: link quebrado no lugar do registro aparece como "nada" no relatório | teste:skills/gluon-spec/tests/test_machine.py::test_a_log_that_is_a_broken_link | falhou em ff26507, antes da correção; passa em c5971a3 (manual) | 2027-06-22 |
| ACH-11 | 2026-12-24T06:34:31Z | review | minor | resumo-que-nao-resume | 5f0aa73: quedas seguidas com códigos de saída diferentes viram uma linha só, com o último código | teste:skills/gluon-spec/tests/test_machine.py::test_falls_with_different_codes_stay_apart | falhou em ff26507, antes da correção; passa em c5971a3 (manual) | 2027-06-22 |
| ACH-12 | 2026-12-24T06:34:31Z | review | minor | doc-incompleta | 5f0aa73: machine.md não diz que dois projetos no mesmo repositório dividem travas e registro, nem que filho solto pode anular a resposta | teste:skills/gluon-spec/tests/test_machine.py::test_the_reference_tells_the_accepted_limits | falhou em ff26507, antes da correção; passa em c5971a3 (manual) | 2027-06-22 |
| ACH-13 | 2026-12-24T06:34:31Z | review | minor | regra-sem-teste | 5f0aa73: 8 de 43 quebras propositais passam, 5 delas em regra que importa | teste:skills/gluon-spec/tests/test_machine.py::test_a_log_that_is_not_a_common_file | com as guardas novas de ff26507: 5 quebras propositais numa cópia, 5 pegas (manual) | 2027-06-22 |
| ACH-14 | 2026-12-24T07:37:13Z | ci | minor | ambiente-diferente-da-ci | 52c4fe6: o conferidor de arquitetura reprova msvcrt no Python 3.9 do Linux, porque ali não há a lista de módulos padrão | teste:skills/gluon-spec/tests/test_architecture.py::test_modules_of_another_system_without_the_list_of_names | falha sem a correção; passa em 9365820, com a lista de módulos ausente simulada (manual) | 2027-06-22 |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
Durante um mandato, a máquina não suspende, o que costuma derrubar o trabalho é conferido antes de cada passo e, se o agente cair, ele é chamado de novo e continua de onde parou.

- **`machine.py keep-awake`:** impede a suspensão até o prazo ou o fim do mandato, no Linux, macOS e Windows. Em outro sistema, avisa e o trabalho segue.
- **`machine.py check`:** mede memória, swap, disco, bateria e reinício pendente, com limites configuráveis em `machine`.
- **`machine.py supervise`:** roda o `agent_command` da pessoa, sem acrescentar nada, e o chama de novo depois de 1, 5 e 15 minutos. Para depois de 5 chamadas seguidas sem commit. Só um agente por árvore de trabalho.
- **`health_command`:** o `mandate next` roda esse comando antes de cada passo e reduz o ritmo (`parallel: 1`) ou manda esperar 5 minutos (`kind: wait`). Conferência quebrada avisa e não para o trabalho.
- **`mandate report`:** bloco novo com as paradas da máquina ou do agente.

Sem as chaves novas, o `mandate next` responde como antes; o relatório ganha o bloco, com "nada". Este PR não sobe versão: ela sai no próximo PR de versão.

### Como foi feito
- **Núcleo agnóstico (ADR-0029):** o `spec_graph.py` só conhece um comando declarado no `sdd-config.yml` e o código de saída dele. O que é de cada sistema fica no `machine.py`, que pode ser trocado por outro monitor.
- **Revisão independente:** a primeira pediu mudanças (3 majors: memória sem limite, dois agentes na mesma árvore e aviso tardio da suspensão). Os 14 achados e as suas proteções estão no Registro de Achados. O último veio da CI: no Python 3.9, o conferidor de arquitetura não reconhecia um módulo padrão do Windows; a correção (9365820) só muda testes, e a CI a confere no resultado final.
- **Decisões do Architect no modo autônomo, para o thomas conferir:** os esclarecimentos da seção 15, sem mudança de contrato. Os de maior efeito: `supervise` morto à força leva o agente junto (x), um agente por árvore (ee) e saída 2 sem motivo conta como conferência quebrada (o).
- **Limites aceitos,** detalhados em `references/machine.md`:
  - a tela acesa, a tampa fechada, queda de energia e desligamento pela pessoa não são cobertos;
  - agente que trava sem encerrar prende o `supervise` sem prazo, porque o contrato manda nunca encerrá-lo;
  - `supervise` e vigia mortos à força juntos, ou programa solto em sessão própria, ainda permitem dois agentes;
  - macOS e Windows foram testados só com medidas e comandos simulados.

### Prova de Correção
N/A — `type: feature`. Red em a535e46 e 3dc481c (G1) e nas rodadas de revisão; green em e3fc912 e c5971a3 (G2 em 963216d; o G5 repete a suíte no resultado final).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | O comando montado para cada um dos três sistemas é o esperado | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| UT-02 | Sistema desconhecido sai com 4 e mensagem | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| UT-03 | Com medidas simuladas, cada item sai com 0, 1 ou 2 conforme o limite, e a saída diz item e valor | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| UT-04 | Item que o sistema não informa aparece como "não medido"; com limite 0, não é conferido | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| UT-05 | Com `health_command` saindo com 1, `mandate next` traz `parallel: 1` e o motivo | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| UT-06 | Com `health_command` saindo com 2, `mandate next` traz `kind: wait` e o motivo | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| UT-07 | Com erro, demora ou chave vazia, `mandate next` segue como sem a chave, com aviso quando houve falha | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| UT-08 | Quando o comando do agente termina com o mandato ativo, ele é chamado de novo depois da espera (relógio injetado) | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| UT-09 | Depois de 5 chamadas sem commit novo, o `supervise` para com 5; um commit no meio zera a contagem | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| UT-10 | Com o mandato encerrado ou vencido, o `supervise` sai com 0 sem nova chamada | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| UT-11 | O `mandate report` lista as paradas do registro na ordem, e diz "nada" sem registro | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| UT-12 | Limite inválido reprova no `validate`, e `supervise` sem `agent_command` sai com 2 | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| IT-01 | No Linux, `keep-awake` com prazo curto inicia e encerra o processo do sistema (comando falso no PATH), também quando é interrompido | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |
| IT-02 | Num repositório temporário, um agente falso é morto no meio do trabalho; o `supervise` o chama de novo, ele continua na mesma spec e a mudança sem commit não é descartada | PASS | `skills/gluon-spec/tests/test_machine.py` (113 testes); G2 PASS em 963216d; G5 PASS em 6a66594; G4 `verify` |

### Definição de Pronto
- [x] Todos os testes do plano passando e listados na Verificação
- [x] Todo comportamento do Mapa de Comportamentos coberto e verificado
- [x] Suíte completa, arquitetura e CI verdes no resultado integrado (G5)
- [x] Review independente sem achados blocker/major (G4)
- [x] Padrão arquitetural existente mantido, ou desvio coberto por ADR aprovado
- [x] Requisitos não-funcionais medidos com evidência (ou N/A justificado)
- [x] Disponível no ambiente-alvo via pipeline, com smoke/E2E passando no ambiente (G6)
- [x] Observabilidade e rollback prontos conforme o Plano de Rollout
- [x] Documentação raiz e CHANGELOG atualizados (G7)
- [x] Guia de jornadas e mapa do sistema atualizados quando a entrega muda uma jornada ou um componente (G7)
- [x] Pendências registradas como novas specs (ou nenhuma)

### Deploy
Sem deploy: chega pelo plugin `fermion` no próximo PR de versão, depois do merge. G5 PASS em 6a66594; CI verde no PR #111 em 9015610 (`ci (3.9)`, `ci (3.15)` e `sdd`, execuções 51537591003 e 51537581009).

### Pendências
- SPEC-0144 e SPEC-0130 (aprovadas) completam o modo autônomo.
- Emenda proposta ao thomas: `machine.keep_awake_command`, para manter também a tela acesa.
- SPEC-0143 (proposta) divide a CI em dois grupos: as rodadas estão perto do limite de 25 min.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0137`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (a) O `health_command` roda na raiz do projeto, pelo mesmo caminho dos comandos do `sdd-config`, e só quando a resposta seria `continue`: um `stop` sai sem ele. O motivo é a saída do comando, numa linha, escapada e com até 200 caracteres; é dado, nunca instrução. Passou de 5 s: o processo que o script iniciou é encerrado, com os filhos. (b) Com saída 2, a resposta é `action: continue`, `kind: wait`, sem `spec`, com `health` (o motivo) e `step` (guardar o que está pronto em commit, não começar trabalho pesado e rodar `mandate next` de novo em 5 minutos), exit 0. O prazo do mandato continua valendo e encerra a espera. (c) `machine` parcial usa o padrão no que falta. O `validate` reprova chave desconhecida, valor que não é inteiro, negativo e porcentagem acima de 100. (d) Memória é a disponível, não só a livre; disco é o da pasta do projeto; bateria só conta quando está descarregando. Swap acima do limite é atenção, nunca crítico. Reinício pendente aparece como informação e não muda a saída. Medir usa só leitura, com tempo curto por item, para o `check` caber em 2 s. (e) `keep-awake` roda em primeiro plano e termina no que vier antes: prazo, fim do mandato em qualquer worktree, ou interrupção. Se ele for morto à força, o inibidor também acaba em poucos segundos. Programa do sistema ausente, recusado ou que cai no meio: exit 4 com o motivo. Prazo sem fuso ou mandato inexistente: exit 2. (f) O inibidor evita a suspensão. Manter a tela acesa depende do ambiente gráfico e não está no contrato aprovado: fica como proposta para o thomas. (g) O `supervise` usa um inibidor só, do começo ao fim. Sem adaptador, avisa e segue. Um por mandato na máquina: o segundo sai com 2, e a trava some sozinha se o processo morrer. (h) Commit novo é qualquer branch local que mudou de ponta, em qualquer worktree, contando o repositório das specs no modo privado. Agente que termina com exit 0 e sem commit também conta como chamada sem progresso. (i) Com `kind: wait`, o `supervise` espera 5 minutos sem chamar o agente e sem contar. Qualquer `stop` termina com 0 e mostra o motivo; erro do `mandate next` termina com 2. (j) O `supervise` nunca encerra o agente por causa do prazo: quem para é o agente, na resposta do `mandate next`. Interrompido pela pessoa, encerra só o que iniciou e não chama de novo. Mostra o `agent_command` antes da primeira chamada e não acrescenta nada a ele. (k) O registro fica na pasta comum do git, uma linha JSON por evento, com horário, mandato, evento e motivo; nunca a saída nem o texto do comando do agente. Quem grava: `supervise`, `keep-awake` e, nas esperas, `mandate next`. Falha ao gravar avisa e não para o trabalho. (l) O bloco do relatório mostra só os eventos do mandato dele, na ordem, juntando repetições seguidas do mesmo motivo com o primeiro e o último horário. Linha ilegível é ignorada e contada. (m) `machine.py` lê configuração, mandato e pasta do git pelo `spec_graph.py` da mesma pasta, sem repetir o leitor; o `spec_graph.py` nunca o importa nem o cita. O `SKILL.md` não cita sistema operacional: os detalhes ficam em `references/machine.md` (ADR-0029). (n) macOS e Windows são cobertos por testes com medidas e comandos simulados; não houve execução real neles. | Preparação da implementação | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (o) Saída 2 do `health_command` só vale com o motivo no stdout; sem nada nele, conta como conferência quebrada, com aviso: caminho errado e erro de argumento também saem com 2 e fariam o agente esperar o mandato inteiro. (p) `machine.py check` com `machine` inválido avisa no stderr, usa o padrão no item inválido e sai conforme as medidas. (q) `check --json`: `status` (`ok`, `attention`, `critical`) e `items`, cada um com `item`, `value`, `limit` e `state`. Registro: `at`, `mandate`, `event` e `reason`. (r) Interrompido, `keep-awake` e `supervise` saem com 130 (Ctrl+C) ou 143 (encerrado pelo sistema). (s) A espera segue o número de chamadas seguidas sem commit: 1, 5, 15 e 15 minutos. Depois de um commit são 1 minuto e a contagem do zero, então a primeira chamada sem commit também espera 1. (t) `supervise` de mandato inexistente sai com 2. Outro mandato no lugar do original o encerra com 0. (u) No modo privado, o registro fica no repositório das specs, como a anotação das aprovações. (v) MB é 1024² bytes; só conta a bateria que alimenta a máquina; o fim do mandato é notado em até 5 minutos. (w) No `check --json`, item sem medida tem `state: unmeasured`, e com limite 0, `off`; os cinco itens saem sempre. A trava do `supervise` fica junto do registro. | Pontos levantados pelo Test-writer | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (x) `supervise` morto à força leva o agente junto, para não haver dois na mesma árvore quando ele for chamado de novo; e os filhos que o agente deixou no grupo dele são encerrados antes da próxima chamada. Processo solto numa sessão própria não é alcançado. (y) O `agent_command` é lido uma vez, no início, e roda com a entrada vazia. (z) Branch nova numa ponta que já existia não conta como progresso. (aa) `health_command` com saída 1 e sem motivo reduz o ritmo, com um texto padrão. (bb) Também vão para o registro: suspensão não impedida e erro do `mandate next` no `supervise`, só o tipo do erro. | Decisões do Implementer | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (cc) Do `health_command` são lidos até 64 KB do stdout; o stderr é descartado. Passou disso, o grupo é encerrado e conta como conferência quebrada, com aviso. O prazo de 5 s cobre também o tratamento da saída. (dd) A resposta do `health_command` é a do processo principal: quando ele termina, valem o código e o que já escreveu, mesmo com um filho segurando a saída, e o que sobrou no grupo é encerrado. (ee) Um agente por árvore de trabalho, além de um `supervise` por mandato. A trava da árvore só é solta quando o grupo do agente acabou, também se o `supervise` for morto à força; enquanto isso, outro `supervise`, de qualquer mandato, sai com 2 e o motivo. O agente não herda a trava. Sem conseguir criar uma trava, sai com 2. As duas ficam junto do registro, nunca no repositório do time. (ff) O `supervise` confere o inibidor antes da primeira chamada e a cada minuto, também com o agente rodando; se ele falhou ou caiu, avisa e registra na hora, uma vez por queda. (gg) Quando o mandato acaba com o agente ainda rodando, o `supervise` solta o inibidor, avisa e registra uma vez, e continua sem encerrar o agente. (hh) O relatório junta repetições seguidas do mesmo evento cujo motivo só muda nos números, com o primeiro e o último horário e o último motivo. (ii) Com saída 1 ou 2, o texto do `check` põe no stdout só o que passou do limite e no stderr o resto. O `--json` não muda. (jj) Erro do git ao ler as branches mantém a leitura anterior. Disco com tamanho total 0 é "não medido". (kk) `health_command` ou `agent_command` com `true`, `false` ou número reprova no `validate`. `references/machine.md` recomenda aspas em volta do comando e avisa para não usar `2>&1`. (ll) O relatório lê só arquivo comum e no máximo o último 1 MB do registro, e diz quando cortou. (mm) Limite aceito: `mandate next` morto à força (`kill -9`) pode deixar o `health_command` rodando. (nn) `true` e `false` são recusados com ou sem aspas. Registro que não é arquivo comum ou não pode ser aberto aparece no relatório como "não pôde ser lido", nunca como "nada". | Primeira revisão (ACH-01 a ACH-09) | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (oo) Link quebrado no lugar do registro também é "não pôde ser lido". (pp) Ao juntar repetições, o código ou o sinal com que o agente terminou não é ignorado: quedas com códigos diferentes ficam em linhas separadas. (qq) Limites aceitos, escritos em `references/machine.md`: dois projetos no mesmo repositório dividem a trava da árvore e o registro, então paradas de mandatos com o mesmo número aparecem nos dois; e filho solto do `health_command`, em sessão própria, que escreve sem parar faz a resposta contar como conferência quebrada. (rr) Vigia do agente que não pode ser criado é como a trava: o `supervise` sai com 2, sem chamar o agente. | Segunda revisão (ACH-10 a ACH-13) | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
