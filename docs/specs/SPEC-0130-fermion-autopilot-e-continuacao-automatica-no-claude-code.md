---
id: SPEC-0130
title: "fermion: autopilot e continuação automática no Claude Code"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent: SPEC-0124
depends_on: [SPEC-0137]
consumes_contract: [SPEC-0127@2]
contract_version: 2
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, hooks/**, commands/**, tests/plugin/**, README.md, .claude-plugin/plugin.json]
adrs: [ADR-0029]
external: []
size: S
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0130 — fermion: autopilot e continuação automática no Claude Code

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
No Claude Code, o comando `/fermion:autopilot` cria o mandato, confere a máquina e começa. Um hook de parada mantém o trabalho andando enquanto o mandato está ativo.

## 2. Motivação & Escopo
**Motivação:** o núcleo funciona em qualquer agente, mas depende de o agente lembrar de perguntar o próximo passo.

**Objetivos (dentro do escopo):**
- Comando `/fermion:autopilot`: mostra o mandato, espera o "sim" e faz a checagem de saída.
- Hook de parada que consulta o `mandate next`.
- Guia `references/autonomy.md` para outros agentes, com o `supervise` ou um laço de shell.

**Não-objetivos (fora do escopo):**
- Mudar permissões ou configurações do agente.
- Agendar mandatos.
- Adaptador de hook para outros agentes: o guia cobre, e cada um pode virar spec própria.

## 3. Dependências
- **Implementações necessárias:** SPEC-0137 (conferência e retomada); por ela, a SPEC-0127.
- **Contratos consumidos:** [SPEC-0127@2] (a v2 só acrescenta `doubts` à resposta; nada muda aqui)
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** o plugin já tem o hook de início de sessão (SPEC-0058), que nunca falha a sessão, e o comando `/fermion:deliver`.

**Decisão:** hook e comando ficam na pasta do plugin; o `spec_graph.py` não cita nenhum.

**Justificativa:** cumpre o princípio 1: sem adaptador, o modo continua funcionando. O formato do hook foi conferido na [documentação do Claude Code](https://code.claude.com/docs/en/hooks) em 2026-12-23:
- `{"decision": "block", "reason": "..."}` faz o agente continuar, e o texto chega a ele.
- Depois de 8 continuações seguidas sem uso de ferramenta, o Claude Code encerra o turno mesmo assim. É uma proteção a mais contra laço sem fim, e não vamos mudá-la.
- O hook não dispara quando a pessoa interrompe nem em erro da API. Nesse segundo caso quem retoma é a pessoa ou o `supervise`.

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** só documentar (o agente para no fim do turno); usar um recurso nativo do Claude Code como base (preso a uma ferramenta).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0029.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** o hook de parada responde em até 5 s.
- **Segurança:** o hook só lê o mandato e nunca libera permissão; sem mandato ativo, não interfere.
- **Privacidade e dados pessoais:** N/A — não lê dados.
- **Disponibilidade e resiliência:** hook que falha não derruba a sessão: deixa parar.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `hooks/stop.py | /fermion:autopilot`

```text
hooks/stop.py (evento Stop, só na sessão principal; timeout de 5 s no hooks.json)
  mandate next = continue → {"decision": "block", "reason": "<texto de step, com spec e motivo>"}, exit 0
  stop, erro, subagente ou sem mandato → sem saída, exit 0: deixa parar
  sem a marca local da worktree, ou com a marca de outro mandato → sem saída, exit 0 (v2)
hooks/stop.py --arm MAND-NNNN (v2): grava a marca local na pasta do git desta worktree; exit 0, ou 1 com o motivo
/fermion:autopilot "<objetivo>" até <hora>
  1. mostra escopo, prazo e limites e espera o "sim"
  2. checagem de saída: permissões que vão pedir resposta, conta do git, árvore limpa e machine.py check
     (memória, swap, disco, energia); mostra o que pode parar o trabalho e como resolver
  3. mandate start e stop.py --arm (v2)   4. machine.py keep-awake   5. segue o mandate next
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Hook continua | `mandate next` = continue | pede para seguir com a spec e o passo | UT-01, IT-01, CT-01 |
| Hook espera | `kind: wait` | repassa o motivo e o tempo | UT-02 |
| Hook deixa parar | stop, erro, subagente, sem mandato ou sem o projeto | não interfere | UT-03, IT-01 |
| Marca local (v2) | sem marca, marca de outro mandato, outra worktree ou outro clone | não interfere; sem marca válida, nem roda o `mandate next` | UT-03, IT-01 |
| Núcleo agnóstico | `spec_graph.py` | não cita ferramenta de agente nem de sistema dos adaptadores | UT-04 |
| Comando e guia | `commands/autopilot.md` e `references/autonomy.md` | têm a confirmação antes do `start`, os itens da checagem e o caminho sem hook | UT-05 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — Com `continue`, a saída do hook traz a spec e o passo.
- **UT-02** — Com `kind: wait`, a saída traz o motivo e o tempo de espera.
- **UT-03** — Nos demais casos, a saída é vazia e o exit é 0.
- **UT-04** — Teste de arquitetura: o núcleo não cita os adaptadores.
- **UT-05** — O comando pede confirmação antes do `mandate start` e lista os itens da checagem; o guia cobre agente sem hook.

### 7.3 Testes de Integração
- **IT-01** — O hook real, com um projeto temporário, continua com mandato ativo e para depois do `stop`.

### 7.4 Testes de Contrato
- **CT-01** — A saída de `mandate next --json` lida pelo hook segue o contrato da SPEC-0127 (chaves `action`, `kind`, `spec`, `step`, `reason` e exits 0 e 3).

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
Nenhuma

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: comportamento**
- [x] Red: UT-01 a UT-05, IT-01 e CT-01, com a tag `SPEC-0130:<ID>`, falhando pelo motivo certo
- [x] Green: hook de parada, `/fermion:autopilot` e `references/autonomy.md`
- [x] Green: documentação da skill, modelo do `sdd-config` e CHANGELOG

**Fase final: integração e documentação**
- [x] Validar: lint, suíte e arquitetura (G2/G3)
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Relatório de Entrega (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — 1695a0c | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; suítes afetadas 4/6: gluon-spec exit 0 (verde: OK (skipped=1)); neutrino-vault exit 0 (verde: OK); plugin exit 1 (red: FAILED (failures=56)); mcp exit 0 (verde: OK) — 679499a | 2026-12-24 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — c71e995 | 2026-12-24 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 060bb75 | 2026-12-24 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em 3723600, 0 blocker, 0 major, 5 minors; os 2 majors da primeira revisão estão resolvidos — 17a57a8 | 2026-12-24 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — c79f9b8 | 2026-12-24 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-24 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-24 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — d5dd1f0 | 2026-12-24 |

### Histórico de reprovações
- G4 FAIL 2026-12-24 — CHANGES_REQUESTED em 5822193: 2 majors (o hook aceita mandato de outra worktree e de outro clone) e minors — 1446a6d
- G4 PASS 2026-12-24 — depois de 1 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-24T13:07:34Z | review | major | escopo-alem-da-worktree | 5822193: no modo privado, o hook continua em qualquer worktree e em outro clone do mesmo repositório | teste:tests/plugin/test_stop_hook.py::test_the_mark_in_the_private_mode | falhou em 805f680, antes da correção; passa em 3723600 (também test_the_mark_is_only_for_its_worktree) (manual) | 2027-06-22 |
| ACH-02 | 2026-12-24T13:07:34Z | review | major | mandato-de-outro-clone | 5822193: mandato que chega pelo git faz a sessão de quem não o autorizou trabalhar, e o health_command do repositório roda sem pedido de permissão | teste:tests/plugin/test_stop_hook.py::test_without_the_mark_nothing_runs | falhou em 805f680, antes da correção; passa em 3723600; num clone real, o health_command não rodou (manual) | 2027-06-22 |
| ACH-03 | 2026-12-24T13:07:34Z | review | minor | doc-que-engana | 5822193: o texto não diz o que fazer se a pessoa pedir para parar; o guia não cita monorepo, passo repetido nem hook morto no meio; o comando não mostra que o agente decide dúvidas | teste:tests/plugin/test_stop_hook.py::test_the_limits_of_the_hook_are_written | falhou em 805f680, antes da correção; passa em 3723600 (também test_who_decides_the_doubts_is_shown_before_the_yes) (manual) | 2027-06-22 |
| ACH-04 | 2026-12-24T13:07:34Z | review | minor | caso-de-borda-sem-saida | 5822193: folga curta para abrir o Python, saída diferente de 0 com stdout fechado e erro cortado no começo do traceback | teste:tests/plugin/test_stop_hook.py::test_output_closed_or_full | falhou em 805f680, antes da correção; passa em 3723600 (também test_the_line_of_the_error_is_the_last_one) (manual) | 2027-06-22 |
| ACH-05 | 2026-12-24T13:07:35Z | review | minor | texto-invisivel-aceito | 5822193: U+E0100, U+FE0F, U+3164 e U+2800 saem crus no texto do hook | teste:tests/plugin/test_stop_hook.py::test_blank_characters_are_shown_as_escapes | falhou em 805f680, antes da correção; passa em 3723600 (manual) | 2027-06-22 |
| ACH-06 | 2026-12-24T13:07:35Z | review | minor | regra-sem-teste | 5822193: 25 de 45 quebras propositais passam, várias no comando (não esperar o sim, sempre liberar merge) e no guia (laço sem fim) | teste:tests/plugin/test_stop_hook.py::test_the_person_decides | com os testes de 805f680, 30 de 35 quebras propositais foram pegas, e as outras 5 não mudam o comportamento (também test_the_shell_loop_ends) (manual) | 2027-06-22 |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
No Claude Code, a pessoa liga o piloto automático com um comando, confere e autoriza, e o agente segue de passo em passo até o prazo ou até acabar o trabalho.

- **`/fermion:autopilot "<objetivo>" até <hora>`:** mostra objetivo, escopo, prazo, limites e quem decide as dúvidas, e só começa depois do "sim". Antes de criar o mandato, confere permissões, conta do git, árvore limpa e máquina. Só a pessoa pode iniciá-lo.
- **Hook de parada (`hooks/stop.py`):** no fim de cada turno, pergunta ao `mandate next` e devolve o próximo passo. Na dúvida, deixa o agente parar.
- **Marca local (`--arm`):** a continuação só vale na worktree em que a pessoa ligou o piloto. Um clone ou outra worktree não continua nem roda comando do projeto.
- **Guia `references/autonomy.md`:** como usar em qualquer agente, com o hook, com o `supervise` ou com um laço de shell, e os limites de cada um.

Sem a marca, nada muda para quem já usa o plugin. Este PR não sobe versão: ela sai no próximo PR de versão.

### Como foi feito
- **Núcleo agnóstico (ADR-0029):** hook e comando ficam na pasta do plugin; o `spec_graph.py` não os cita, e um teste de arquitetura confere.
- **Revisão independente:** a primeira pediu mudanças (2 majors: o hook aceitava mandato de outra worktree e de outro clone). A segunda aprovou. Os achados e as suas proteções estão no Registro de Achados.
- **Emenda v2, para o thomas conferir:** criou a marca local. Foi decidida pelo Architect no modo autônomo, sob a liberação geral do thomas no chat em 2026-12-24, assim como os esclarecimentos (a) a (z).
- **Teste em sessão real do Claude Code,** num projeto temporário: o hook devolveu o passo a cada fim de turno, e o comando mostrou o mandato e esperou o "sim" sem criar nada. Um mandato inteiro, até o PR, ainda não foi testado.
- **Limites aceitos** (os dois primeiros estão no guia):
  - qualquer sessão principal na worktree marcada continua;
  - o hook não percebe falta de progresso; só o prazo ou o `mandate stop` encerra;
  - copiar a pasta inteira, com o `.git`, leva a marca junto, e uma marca antiga valeria para um mandato futuro de mesmo número;
  - `--arm` não confere se o mandato existe.

### Prova de Correção
N/A — `type: feature`. Red em 120e88b e c37251c (G1) e em 805f680 (revisão); green em 5822193 e 3723600 (G2 em c71e995; o G5 repete a suíte no resultado final).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Com `continue`, a saída do hook traz a spec e o passo | PASS | `tests/plugin/test_stop_hook.py` (78 testes); G2 PASS em c71e995; G5 PASS em c79f9b8; G4 `verify` |
| UT-02 | Com `kind: wait`, a saída traz o motivo e o tempo de espera | PASS | `tests/plugin/test_stop_hook.py` (78 testes); G2 PASS em c71e995; G5 PASS em c79f9b8; G4 `verify` |
| UT-03 | Nos demais casos, a saída é vazia e o exit é 0 | PASS | `tests/plugin/test_stop_hook.py` (78 testes); G2 PASS em c71e995; G5 PASS em c79f9b8; G4 `verify` |
| UT-04 | Teste de arquitetura: o núcleo não cita os adaptadores | PASS | `tests/plugin/test_stop_hook.py` (78 testes); G2 PASS em c71e995; G5 PASS em c79f9b8; G4 `verify` |
| UT-05 | O comando pede confirmação antes do `mandate start` e lista os itens da checagem; o guia cobre agente sem hook | PASS | `tests/plugin/test_stop_hook.py` (78 testes); G2 PASS em c71e995; G5 PASS em c79f9b8; G4 `verify` |
| IT-01 | O hook real, com um projeto temporário, continua com mandato ativo e para depois do `stop` | PASS | `tests/plugin/test_stop_hook.py` (78 testes); G2 PASS em c71e995; G5 PASS em c79f9b8; G4 `verify` |
| CT-01 | A saída de `mandate next --json` lida pelo hook segue o contrato da SPEC-0127 (chaves `action`, `kind`, `spec`, `step`, `reason` e exits 0 e 3) | PASS | `tests/plugin/test_stop_hook.py` (78 testes); G2 PASS em c71e995; G5 PASS em c79f9b8; G4 `verify` |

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
Sem deploy: chega pelo plugin `fermion` no próximo PR de versão, depois do merge. G5 PASS em c79f9b8; CI verde no PR #114 em bc79680 (`ci`, com os grupos em 3.9 e 3.15, e `sdd`, execuções 51599326398 e 51599326432).

### Pendências
- Proposta de spec: `--arm` conferir o mandato, e a marca guardar a hora da autorização e a pasta, para não valer em cópia nem em mandato futuro de mesmo número.
- SPEC-0143 (proposta) divide a CI em dois grupos: as rodadas estão estourando os 25 min.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0130`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (a) Formato do hook conferido de novo na documentação em 2026-12-24. O hook lê do stdin só `cwd`, `hook_event_name`, `agent_id`, `background_tasks` e `session_crons`; nunca a conversa. (b) Roda o `mandate next --json` do `spec_graph.py` do próprio plugin, na raiz do repositório do `cwd`, com prazo próprio de 4 s, para caber nos 5 s. Passou do prazo ou deu erro: deixa parar, com uma linha no stderr. Quem usa um `health_command` lento perde a continuação: o guia avisa. (c) Trabalho em segundo plano que chama a sessão de volta quando termina (subagente, colega, workflow, sessão na nuvem, tarefa MCP ou despertar agendado): deixa parar. Comando de shell ou monitor pode nunca terminar, como um servidor ou o `keep-awake`: continua, e o texto diz que, se o agente espera por ele, espere com uma ferramenta. (d) O hook vale para qualquer sessão principal aberta na worktree do mandato, porque não há como saber qual o iniciou. O texto manda atender primeiro a pessoa, se ela falou nesta sessão, e lembra que `mandate stop` encerra. Limite aceito, escrito no guia. (e) O texto do hook traz a spec, o passo, `health` e `parallel` quando houver, escapados e com até 2000 caracteres. São dados dos arquivos do projeto. (f) `kind: wait` pede para esperar o tempo dito com uma ferramenta e rodar `mandate next` de novo. `check_approvals` e `write_spec` seguem como `spec`. (g) O limite de 8 continuações seguidas sem ferramenta não é tocado nem contornado. (h) A checagem de permissões do `/fermion:autopilot` lista os comandos do `sdd-config.yml` que o trabalho vai usar e os que enviam (push, PR), para a pessoa ver o que pode pedir resposta. Se a gluon-spec instalada tiver o `mandate rehearse` (SPEC-0144), o comando usa esse; a SPEC-0144 não é dependência. O comando não muda permissão nem configuração. Sem objetivo, escopo ou prazo, pergunta; prazo acima de 24 h é recusado pelo `mandate start`. (i) O "sim" vem antes do `mandate start` e vale para o que foi mostrado: mudou escopo, prazo ou limite, pergunta de novo. Se a checagem achar algo que pode parar o trabalho, mostra e espera a pessoa resolver ou mandar seguir. (j) O `keep-awake` roda em segundo plano com o prazo e o mandato. Exit 4 é aviso, não parada. (k) O CHANGELOG e a versão ficam para o PR de versão. (l) Passou do prazo de (b): o hook encerra o `mandate next` com pedido de término, espera uma folga curta e só então mata, tudo dentro dos 5 s, para não deixar o `health_command` órfão. (m) UT-04 confere os scripts do núcleo e só a parte nova: nome do hook, do comando e dos eventos. A nota do `vendor` que já cita o Claude Code é exceção conhecida, anterior a esta spec. (n) Deixam parar: `cwd` ausente ou relativo, que nunca vira a pasta do processo; e `action` que não combina com o código de saída, que é erro. Tarefa em segundo plano de tipo desconhecido ou sem `status` conta como a que acorda a sessão. (o) A documentação não lista os valores de `status`; `completed`, `failed` e `killed` contam como tarefa terminada, e qualquer outro como em andamento, o que no pior caso deixa parar. (p) Agendamento recorrente na sessão, mesmo distante, desliga a continuação, como em (c). O guia avisa. (q) O comando não usa `allowed-tools` nem comando embutido, porque os dois agiriam antes do "sim" da pessoa. (r) Limite aceito: um `health_command` que ignora o pedido de término ainda pode ficar órfão, porque o `mandate next` espera por ele mais do que o hook pode esperar. Encurtar essa espera é do contrato da SPEC-0137. (s) O hook dá 4 s ao `mandate next` e 0,5 s de folga; só o passo é cortado para caber em 2000 caracteres, com spec e motivo da máquina limitados a 300 cada. | Preparação da implementação | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 | 2026-12-24 | (t) A marca fica em `<pasta do git da worktree>/fermion/autopilot.json`, com o ID do mandato na chave `mandate`. O git não a leva em clone nem em push, e cada worktree tem a sua, também no modo privado. O hook acha a pasta lendo `.git`, sem abrir processo. Marca ausente, ilegível ou estranha: deixa parar, sem rodar nada. Marca de outro mandato: compara com a resposta do `mandate next` e deixa parar. `--arm` de novo substitui a marca. (u) Se a pessoa pediu para parar, o texto manda rodar `mandate stop --by <nome dela>`; se o agente fez uma pergunta que só ela responde, manda seguir com o que não depende da resposta. (v) O `mandate next` tem até 3,5 s, para sobrar tempo de abrir o Python. Com stdout ou stderr fechado também sai com 0. De um erro, mostra a última linha. (w) Caracteres sem desenho próprio, como os seletores de variação, U+3164, U+2800, U+115F, U+1160, U+FFA0 e U+034F, são escapados no texto. (x) O comando mostra, antes do "sim", que dúvidas que dão para desfazer são decididas pelo agente e anotadas, e só a pessoa pode iniciá-lo (`disable-model-invocation: true`). (y) O guia diz também: monorepo com `docs/specs` numa subpasta não continua sozinho; o hook não percebe falta de progresso, e só o prazo encerra; hook morto no meio pode deixar o comando vivo por alguns segundos; e como marcar uma worktree sem o comando. (z) Limite aceito: a marca não é apagada quando o mandato acaba, e valeria para outro mandato com o mesmo número que chegasse depois pelo git. | Primeira revisão (ACH-01 a ACH-06): o hook aceitava mandato de outra worktree e de outro clone | nenhuma | decidido pelo Architect no modo autônomo, sob a liberação geral do thomas no chat em 2026-12-24, para ele conferir |
