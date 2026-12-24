---
id: SPEC-0144
title: "fermion: ensaio de permissões antes do mandato"
tier: full
type: feature
user_facing: false
security: [acesso]
status: implemented
created: 2026-12-24
parent: SPEC-0124
depends_on: [SPEC-0129]
consumes_contract: []
contract_version: 1
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/references/**]
adrs: [ADR-0029]
external: []
size: S
approved_by: thomas
approved_at: 2026-12-24
approved_via: chat
approved_contract: sha256:8114abe9295afa52c5771d713ae612a80ec48a6e7da0b678ff7cc4c3688b215c;emendas=0
---

# SPEC-0144 — fermion: ensaio de permissões antes do mandato

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
Antes de sair, a pessoa vê de uma vez tudo o que o agente vai precisar rodar e libera ali mesmo. Assim o trabalho não para no meio por falta de uma permissão que ninguém está por perto para dar.

## 2. Motivação & Escopo
**Motivação:** em 2026-12-23, no primeiro trabalho longo sem a pessoa, a ferramenta recusou um comando do revisor e a revisão ficou parada até ela responder. A regra de registrar e seguir (SPEC-0127) evita que tudo pare, mas o passo recusado continua esperando. O thomas concordou em propor o ensaio no mesmo dia.

**Objetivos (dentro do escopo):**
- `mandate rehearse`: lista os comandos que o escopo vai pedir, separados em "ensaiar" e "só mostrar".
- O agente roda os do primeiro grupo com a pessoa presente e anota o resultado de cada um.
- `mandate start` avisa se não houve ensaio ou se algo ficou recusado; `mandate report` lembra o que ficou recusado.

**Não-objetivos (fora do escopo):**
- Mudar regra ou modo de permissão da ferramenta: quem libera é a pessoa, na própria ferramenta.
- Tentar por outro caminho o que foi recusado.
- Garantir que nada será recusado depois: o ensaio reduz as surpresas, não acaba com elas.
- Impedir o mandato sem ensaio.

## 3. Dependências
- **Implementações necessárias:** SPEC-0129 — o relatório onde o que ficou recusado aparece; por ela, a SPEC-0127.
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** cada ferramenta de agente pede permissão do seu jeito, e o pedido só aparece quando o agente roda o comando pela ferramenta. Um script que rodasse tudo por dentro pediria uma permissão só, a dele, e não provaria nada.

**Decisão:** o núcleo monta a lista a partir do `sdd-config.yml` e guarda as anotações; quem roda cada comando é o agente, pela ferramenta que usa. O núcleo não conhece nenhum modelo de permissão.

**Justificativa:** segue o ADR-0029 (núcleo agnóstico) e o mandato da SPEC-0127: o estado fica em arquivo e a pessoa decide.

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** gerar regras de permissão para cada ferramenta (prende o núcleo a elas e afrouxa segurança sem a pessoa ver); o script rodar os comandos (não faz o pedido aparecer); emenda na SPEC-0137 (o contrato dela já está aprovado, e a emenda pararia o que pode seguir).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único) e ADR-0029.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** N/A — só lê a configuração e monta uma lista.
- **Segurança:** comando com efeito fora da máquina nunca entra em "ensaiar"; o script não executa nada; ver os casos de abuso.
- **Privacidade e dados pessoais:** a anotação guarda comando, resultado e horário, sem a saída do comando.
- **Disponibilidade e resiliência:** sem poder gravar a anotação, a lista sai do mesmo jeito, com aviso.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão.

## 6. Artefato A — Contrato
**Interface:** `spec_graph.py mandate rehearse; sdd-config.yml: autonomy.rehearsal`

```text
sdd-config.yml
  autonomy:
    rehearsal: []      # comandos a mais para ensaiar, por exemplo a versão curta de uma suíte demorada
mandate rehearse --scope SPEC-X [SPEC-Y ...] [--allow merge] [--json]
  um item por comando: o texto exato, para que serve e o grupo
  "ensaiar": lint, arch_test, security_scan, health_command e os de autonomy.rehearsal
  "só mostrar": build e testes (podem demorar), ci, e o que tem efeito fora da máquina: enviar a branch, abrir o PR,
                e, com --allow merge, o merge; deploy e produção nunca aparecem, porque o mandato não os libera
  chave vazia não entra; comando repetido aparece uma vez
  item de autonomy.rehearsal que envia, publica, faz merge, implanta ou apaga vai para "só mostrar", com aviso
  o script não roda nenhum deles
mandate rehearse --record "<comando>" --result ok|refused|failed
  anota em <pasta do git>/sdd/rehearsal.json, fora da árvore; exit 2: comando fora da lista ou resultado inválido
mandate start: sem ensaio nas últimas 24 h, ou com algo recusado, avisa quais são e cria o mandato do mesmo jeito
mandate report: em "Precisa de você", o que ficou recusado no último ensaio
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Listar | configuração com comandos | dois grupos, com o texto exato e o motivo | UT-01, IT-01 |
| Chave vazia ou repetida | comando vazio; o mesmo em duas chaves | não entra; aparece uma vez | UT-02 |
| Efeito fora da máquina | item que envia, publica ou apaga | "só mostrar", com aviso | UT-03 |
| Anotar | resultado válido ou inválido | gravado fora da árvore; exit 2 | UT-04, IT-01 |
| Criar o mandato | sem ensaio, ensaio velho ou item recusado | avisa e cria | UT-05, IT-01 |
| Relatório | item recusado no último ensaio | aparece em "Precisa de você" | UT-06 |
| Guia | SKILL.md | ensaio com a pessoa presente, sem mexer em permissão nem tentar outro caminho | UT-07 |

### 6.2 Casos de Abuso
| Caso | Gatilho | Tentativa | Resultado que bloqueia | Requisito | Testes |
|---|---|---|---|---|---|
| AB-01 | acesso | um repositório põe `git push --force` ou `rm -rf` em `autonomy.rehearsal` para o agente rodar no ensaio | vai para "só mostrar", com aviso, e o script não executa nada; `lint` segue em "ensaiar" | — | UT-03 |
| AB-02 | acesso | o texto do comando traz sequência de controle ou quebra de linha para parecer outro na tela | sai escapado, numa linha só; comando comum sai igual ao da configuração | — | UT-01 |

### 6.3 Propriedades
Nenhuma — montagem de lista a partir da configuração, sem regra de cálculo.

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — Dada a configuração do projeto, quando `rehearse` roda, então cada comando sai no grupo certo, com o texto exato e escapado, e nada é executado.
- **UT-02** — Dada uma chave vazia ou um comando repetido, quando `rehearse` roda, então ele não entra ou aparece uma vez.
- **UT-03** — Dado um item que envia, publica, faz merge, implanta ou apaga, quando `rehearse` roda, então ele vai para "só mostrar", com aviso.
- **UT-04** — Dado um comando da lista, quando o resultado é anotado, então ele fica fora da árvore; comando ou resultado inválido sai com 2.
- **UT-05** — Dado um escopo sem ensaio, com ensaio de mais de 24 h ou com item recusado, quando `mandate start` roda, então avisa e cria o mandato.
- **UT-06** — Dado um item recusado, quando `report` roda, então ele aparece em "Precisa de você"; aceito num ensaio seguinte, some.
- **UT-07** — O SKILL.md manda ensaiar com a pessoa presente, não mudar permissão e não tentar outro caminho.

### 7.3 Testes de Integração
- **IT-01** — Num repositório temporário: listar, anotar um aceito e um recusado, criar o mandato e ver o recusado no relatório.

### 7.4 Testes de Contrato
- N/A — nenhum contrato entre specs é consumido.

### 7.5 Testes E2E
- N/A — nenhuma jornada em `critical_journeys`; o fluxo é coberto pelo teste de integração.

### 7.6 Outros
- N/A

**Dublês e dados de teste:** repositório git temporário por teste, com relógio injetado.

**Ambiente de execução:** local e CI (Python 3.9 e a estável mais recente).

## 8. Plano de Rollout
- **Estratégia:** direto, pelo plugin; só age quando alguém chama o comando ou cria um mandato.
- **Dados/schema:** N/A — uma chave opcional e um arquivo fora da árvore.
- **Compatibilidade:** sem ensaio, o `mandate start` só ganha um aviso.
- **Observabilidade:** o aviso no `start` e o item no relatório.
- **Rollback:** reverter o merge; a chave e a anotação são ignoradas pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
Nenhuma

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: comportamento**
- [x] Red: UT-01 a UT-07 e IT-01, com a tag `SPEC-0144:<ID>`, falhando pelo motivo certo
- [x] Green: `mandate rehearse`, aviso no `mandate start` e item no `mandate report`
- [x] Green: documentação da skill e modelo do `sdd-config`

**Fase final: integração e documentação**
- [x] Validar: lint, suíte e arquitetura (G2/G3)
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Relatório de Entrega (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — faeb986 | 2026-12-24 |
| G1 Red | PASS | verify G1: PASS; suítes afetadas 4/6: gluon-spec exit 1 (red: FAILED (failures=110, skipped=1)); neutrino-vault exit 0 (verde: OK); plugin exit 0 (verde: OK); mcp exit 0 (verde: OK) — 0016133 | 2026-12-24 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 32029ae | 2026-12-24 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 6297957 | 2026-12-24 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em 15b0c76, 0 blocker, 0 major; 17 achados anteriores resolvidos — 1e9da14 | 2026-12-24 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 4b3d0fa | 2026-12-24 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-24 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-24 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — 791ce3f | 2026-12-24 |

### Histórico de reprovações
- G4 FAIL 2026-12-24 — CHANGES_REQUESTED em 0edda4d: 3 majors (comandos perigosos comuns aceitos em ensaiar) e 7 minors — f80373f
- G4 FAIL 2026-12-24 — CHANGES_REQUESTED em fb62fd6: 1 major (docker-compose aceito em ensaiar) e minors; os achados da primeira revisão estão resolvidos — 9ce88ec
- G4 FAIL 2026-12-24 — CHANGES_REQUESTED em 3278638: 1 major (executor de tarefas seguido de test esconde deploy); o major do docker-compose está resolvido — 8a4c79b
- G4 RETOMADA 2026-12-24 — IMP-01 resolvido
- G4 PASS 2026-12-24 — depois de 3 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|
| IMP-01 | 2026-12-24 | G4 | falha | terceira reprovação seguida do G4: cada correção da lista de programas abriu uma exceção nova. Falta decidir se a regra perde as exceções ou se a lista segue como está | trocar a regra para só aceitar a forma simples; incluir docker-compose e os executores que chamam outro programa | thomas | thomas aprovou via chat em 2026-12-24 a recomendação: palavra de risco vale na linha inteira quando um programa chama outro, letra (nn), e o seletor só depois de ideograma, letra (oo) | 2026-12-24 |

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-24T08:09:08Z | review | major | comando-perigoso-aceito | 0edda4d: redirecionamento no fim esconde o \| para um interpretador, e o comando fica em ensaiar | teste:skills/gluon-spec/tests/test_rehearsal.py::test_only_the_simple_form_is_rehearsed | falhou em 9c37c57, antes da correção; passa em fb62fd6 (manual) | 2027-06-22 |
| ACH-02 | 2026-12-24T08:09:09Z | review | major | comando-perigoso-aceito | 0edda4d: código escrito na linha passa quando há antes uma opção com valor ou quando a opção é outra | teste:skills/gluon-spec/tests/test_rehearsal.py::test_only_the_simple_form_is_rehearsed | falhou em 9c37c57, antes da correção; passa em fb62fd6 (manual) | 2027-06-22 |
| ACH-03 | 2026-12-24T08:09:10Z | review | major | comando-perigoso-aceito | 0edda4d: programa vindo de variável passa quando o prefixo (sudo, env, xargs) tem opções | teste:skills/gluon-spec/tests/test_rehearsal.py::test_only_the_simple_form_is_rehearsed | falhou em 9c37c57, antes da correção; passa em fb62fd6 (manual) | 2027-06-22 |
| ACH-04 | 2026-12-24T08:09:10Z | review | minor | atualizacao-perdida | 0edda4d: dois --record ao mesmo tempo perdem um resultado, e a recusa pode sumir | teste:skills/gluon-spec/tests/test_rehearsal.py::test_results_noted_at_the_same_time_are_all_kept | falhou em 9c37c57, antes da correção; passa em fb62fd6 (manual) | 2027-06-22 |
| ACH-05 | 2026-12-24T08:09:10Z | review | minor | entrada-que-derruba | 0edda4d: horário extremo na anotação derruba report e rehearse em fuso negativo | teste:skills/gluon-spec/tests/test_rehearsal.py::test_a_time_that_does_not_fit_counts_as_none | falhou em 9c37c57, antes da correção; passa em fb62fd6 (manual) | 2027-06-22 |
| ACH-06 | 2026-12-24T08:09:10Z | review | minor | doc-que-engana | 0edda4d: exemplo do --record com aspas duplas deixa o shell expandir o comando; o modelo promete que nada perigoso é ensaiado | teste:skills/gluon-spec/tests/test_rehearsal.py::test_the_record_example_uses_single_quotes | falhou em 9c37c57, antes da correção; passa em fb62fd6 (também test_the_template_does_not_promise_safety) (manual) | 2027-06-22 |
| ACH-07 | 2026-12-24T08:09:10Z | review | minor | texto-invisivel-aceito | 0edda4d: seletores de variação e outros invisíveis passam sem escape nem aviso | teste:skills/gluon-spec/tests/test_rehearsal.py::test_what_the_screen_would_hide_is_escaped | os casos novos falharam em 9c37c57, antes da correção; passa em fb62fd6 (manual) | 2027-06-22 |
| ACH-08 | 2026-12-24T08:09:11Z | review | minor | cautela-demais | 0edda4d: semgrep --config p/python e outros comandos comuns de lint caem em só mostrar | teste:skills/gluon-spec/tests/test_rehearsal.py::test_real_checks_of_many_languages_are_rehearsed | falhou em 9c37c57, antes da correção; passa em fb62fd6 (manual) | 2027-06-22 |
| ACH-09 | 2026-12-24T08:09:11Z | review | minor | regra-sem-teste | 0edda4d: 34 de 46 quebras propositais passam, várias nas letras (n), (r), (s) e (t) | teste:skills/gluon-spec/tests/test_rehearsal.py::test_the_deploy_command_is_never_rehearsed | com os testes novos, 37 quebras propositais numa cópia foram pegas (manual) | 2027-06-22 |
| ACH-10 | 2026-12-24T08:40:06Z | review | major | comando-perigoso-aceito | fb62fd6: docker-compose e podman-compose não contam como docker, e docker-compose down -v fica em ensaiar; mise, direnv, cross-env, dotenv e yarn workspace escondem um programa listado | teste:skills/gluon-spec/tests/test_rehearsal.py::test_only_the_simple_form_is_rehearsed | falhou em bc752b0, antes da correção; passa em 3278638 (manual) | 2027-06-22 |
| ACH-11 | 2026-12-24T08:40:06Z | review | minor | cautela-demais | fb62fd6: nomes com seletor ideográfico (U+E0100 a U+E01EF) passaram a ser recusados em Aprovado por | teste:skills/gluon-spec/tests/test_rehearsal.py::test_a_name_with_an_ideographic_selector | falhou em bc752b0, antes da correção; passa em 3278638 (também test_a_decision_keeps_the_ideographic_selector) (manual) | 2027-06-22 |
| ACH-12 | 2026-12-24T08:40:07Z | review | minor | caso-de-borda-sem-saida | fb62fd6: pasta que não aceita trava faz o --record falhar sempre, e a lista não avisa quando o .lock não abre | teste:skills/gluon-spec/tests/test_rehearsal.py::test_a_file_system_without_locks | falhou em bc752b0, antes da correção; passa em 3278638 (também test_a_lock_that_does_not_open) (manual) | 2027-06-22 |
| ACH-13 | 2026-12-24T08:40:07Z | review | minor | cautela-demais | fb62fd6: php artisan test, php -l, node --check, node --test e deno task lint caem em só mostrar | teste:skills/gluon-spec/tests/test_rehearsal.py::test_real_checks_of_many_languages_are_rehearsed | falhou em bc752b0, antes da correção; passa em 3278638 (manual) | 2027-06-22 |
| ACH-14 | 2026-12-24T08:40:07Z | review | minor | regra-sem-teste | fb62fd6: 10 de 40 quebras propositais passam: palavras em português, --push/--prod, executor com opção no meio ou com texto, valor de atribuição e gravação sem fcntl | teste:skills/gluon-spec/tests/test_rehearsal.py::test_only_the_simple_form_is_rehearsed | com os testes de bc752b0, 36 quebras propositais numa cópia foram pegas, inclusive as cinco do achado (manual) | 2027-06-22 |
| ACH-15 | 2026-12-24T08:57:43Z | review | major | comando-perigoso-aceito | 3278638: executor de tarefas (turbo, nx, lerna, mise run) seguido de test esconde o resto da linha, e npx turbo run test deploy fica em ensaiar | teste:skills/gluon-spec/tests/test_rehearsal.py::test_only_the_simple_form_is_rehearsed | falhou em 08da9c3, antes da correção; passa em 15b0c76 (manual) | 2027-06-22 |
| ACH-16 | 2026-12-24T08:57:43Z | review | minor | texto-invisivel-aceito | 3278638: seletor ideográfico dentro de uma palavra faz "não aprovado" contar como aprovação | teste:skills/gluon-spec/tests/test_rehearsal.py::test_a_misplaced_selector_is_not_an_approval | falhou em 08da9c3, antes da correção; passa em 15b0c76 (também test_a_misplaced_selector_does_not_fill_a_decision) (manual) | 2027-06-22 |
| ACH-17 | 2026-12-24T08:57:43Z | review | minor | regra-sem-teste | 3278638: 5 de 16 quebras propositais passam: mise sem olhar o --, opção no lugar do programa e qualquer erro de trava aceito como sem trava | teste:skills/gluon-spec/tests/test_rehearsal.py::test_only_the_simple_form_is_rehearsed | com os testes de 08da9c3, 20 quebras propositais numa cópia foram pegas, inclusive as do mise e do erro de trava (manual) | 2027-06-22 |
| ACH-18 | 2026-12-24T13:51:13Z | ci | minor | ambiente-diferente-da-ci | a571a13: o teste do modo privado fazia commit no repositório das specs sem identidade do git; a máquina da CI não tem nenhuma, e o commit saía com 128 | teste:skills/gluon-spec/tests/test_rehearsal.py::test_in_private_mode_the_note_is_with_the_specs | sem identidade global (GIT_CONFIG_GLOBAL e GIT_CONFIG_SYSTEM em /dev/null): falha em a571a13 e passa em f63719f, 78 testes OK (manual) | 2027-06-22 |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
Antes de um mandato, o agente ensaia com a pessoa por perto os comandos que o trabalho vai usar. Assim, os pedidos de permissão aparecem antes de ela sair.

- **`mandate rehearse`:** lista os comandos do `sdd-config.yml` em dois grupos, "ensaiar" e "só mostrar". O script nunca executa nada.
- **`mandate rehearse --record`:** anota o resultado de cada comando (`ok`, `refused` ou `failed`) na pasta do git, fora dos arquivos do projeto.
- **`mandate start`:** avisa o que ficou sem ensaio ou foi recusado, sem impedir o começo.
- **`mandate report`:** mostra as recusas.
- **`autonomy.rehearsal`:** chave opcional para acrescentar comandos à lista.

Este PR não sobe versão: ela sai no próximo PR de versão.

### Como foi feito
- **Só a forma simples é ensaiada:** programa e argumentos por extenso. Pipe, redirecionamento, variável, código na linha e programas que falam com serviços de fora são só mostrados, e as palavras de risco (enviar, publicar, implantar, apagar) valem por cima.
- **Revisão independente:** reprovou três vezes, sempre por comando perigoso que ainda entrava no ensaio, e aprovou na quarta. Na terceira, o trabalho parou no IMP-01 e o thomas decidiu a regra (nn). Os 18 achados e as suas proteções estão no Registro de Achados. O último veio da CI: um teste dependia da identidade do git desta máquina; a correção (f63719f) só muda o teste, e a CI a confere no resultado final.
- **Decisões do Architect no modo autônomo, para o thomas conferir:** os esclarecimentos da seção 15, fora (nn) e (oo), que ele aprovou.
- **Limites aceitos:**
  - a regra não conhece todo comando perigoso (`make prod`, por exemplo), e por isso o guia manda ler cada um antes de rodar;
  - alguns comandos inofensivos são só mostrados, como `uv run pytest tests/test_push.py`;
  - sistema sem trava de arquivo grava sem ela, e dois registros ao mesmo tempo podem perder um.

### Prova de Correção
N/A — `type: feature`. Red em 0016133 (G1) e nas rodadas de revisão (fcfddd7, 9c37c57, bc752b0 e 08da9c3); green em 0edda4d, fb62fd6, 3278638 e 15b0c76 (G2 em 32029ae; o G5 repete a suíte no resultado final).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Dada a configuração do projeto, quando `rehearse` roda, então cada comando sai no grupo certo, com o texto exato e escapado, e nada é executado | PASS | `skills/gluon-spec/tests/test_rehearsal.py` (78 testes); G2 PASS em 32029ae; G5 PASS em 4b3d0fa; G4 `verify` |
| UT-02 | Dada uma chave vazia ou um comando repetido, quando `rehearse` roda, então ele não entra ou aparece uma vez | PASS | `skills/gluon-spec/tests/test_rehearsal.py` (78 testes); G2 PASS em 32029ae; G5 PASS em 4b3d0fa; G4 `verify` |
| UT-03 | Dado um item que envia, publica, faz merge, implanta ou apaga, quando `rehearse` roda, então ele vai para "só mostrar", com aviso | PASS | `skills/gluon-spec/tests/test_rehearsal.py` (78 testes); G2 PASS em 32029ae; G5 PASS em 4b3d0fa; G4 `verify` |
| UT-04 | Dado um comando da lista, quando o resultado é anotado, então ele fica fora da árvore; comando ou resultado inválido sai com 2 | PASS | `skills/gluon-spec/tests/test_rehearsal.py` (78 testes); G2 PASS em 32029ae; G5 PASS em 4b3d0fa; G4 `verify` |
| UT-05 | Dado um escopo sem ensaio, com ensaio de mais de 24 h ou com item recusado, quando `mandate start` roda, então avisa e cria o mandato | PASS | `skills/gluon-spec/tests/test_rehearsal.py` (78 testes); G2 PASS em 32029ae; G5 PASS em 4b3d0fa; G4 `verify` |
| UT-06 | Dado um item recusado, quando `report` roda, então ele aparece em "Precisa de você"; aceito num ensaio seguinte, some | PASS | `skills/gluon-spec/tests/test_rehearsal.py` (78 testes); G2 PASS em 32029ae; G5 PASS em 4b3d0fa; G4 `verify` |
| UT-07 | O SKILL.md manda ensaiar com a pessoa presente, não mudar permissão e não tentar outro caminho | PASS | `skills/gluon-spec/tests/test_rehearsal.py` (78 testes); G2 PASS em 32029ae; G5 PASS em 4b3d0fa; G4 `verify` |
| IT-01 | Num repositório temporário: listar, anotar um aceito e um recusado, criar o mandato e ver o recusado no relatório | PASS | `skills/gluon-spec/tests/test_rehearsal.py` (78 testes); G2 PASS em 32029ae; G5 PASS em 4b3d0fa; G4 `verify` |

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
Sem deploy: chega pelo plugin `fermion` no próximo PR de versão, depois do merge. G5 PASS em 4b3d0fa; CI verde no PR #112 em e5ce2f4 (`ci`, com os grupos em 3.9 e 3.15, e `sdd`, execuções 51599326687 e 51599326781).

### Pendências
- SPEC-0130 (aprovada) usa o `mandate rehearse` na checagem do `/fermion:autopilot`.
- Sem `approvers` configurado, `approve --by` aceita nomes como "Architect". Já era assim antes desta spec; fica como proposta de spec própria.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0144`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (a) O escopo só é conferido (spec inexistente sai com 2; épico traz as filhas) e define o texto do envio da branch e do PR; os comandos vêm do `sdd-config` e são os mesmos para qualquer escopo. (b) A regra do efeito fora da máquina vale para todos os candidatos a "ensaiar", não só para `autonomy.rehearsal`: um `lint` que envia ou apaga também vai para "só mostrar", com aviso. Na dúvida, "só mostrar". (c) A lista de formas que enviam, publicam, fazem merge, implantam ou apagam não é completa: é uma rede de proteção, e o guia manda o agente ler o comando antes de rodar. (d) Comando com quebra de linha ou caractere de controle vai para "só mostrar", com aviso: o texto escapado já não é o que seria rodado. (e) Enviar a branch, abrir o PR e o merge aparecem descritos, sem comando de plataforma, porque o núcleo não conhece nenhuma. (f) `--json`: `items`, cada um com `command`, `purpose`, `group` (`rehearse` ou `show`), `warning` e `last` (`result` e `at`, ou nulo). (g) `--record` não pede escopo, aceita comando dos dois grupos com o texto exato e guarda só o último resultado de cada um. `--record` e `--scope` juntos saem com 2. (h) O aviso do `mandate start` sai no stderr, com exit 0, e cita os de "ensaiar" sem anotação nas últimas 24 h e os recusados. `failed` não é recusa e não gera aviso. Anotação com horário no futuro ou ilegível conta como ausente. (i) O relatório mostra os recusados que ainda estão na lista, com o horário; um resultado novo do mesmo comando substitui a recusa. (j) A anotação fica na pasta comum do git, gravada de uma vez; no modo privado, no repositório das specs. Vale para todas as worktrees da máquina. (k) `autonomy.rehearsal` que não é lista de textos reprova no `validate`; item vazio também. | Preparação da implementação | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (l) `--record` que não consegue gravar sai com 1 e o motivo. O `rehearse` confere antes se daria para gravar e, se não, mostra a lista do mesmo jeito, com aviso no stderr e sem deixar arquivo. (m) O mesmo comando em "ensaiar" e "só mostrar", inclusive vindo de `autonomy.rehearsal`, fica em "só mostrar". (n) Comando igual ao de uma chave de deploy, repetido em outra chave, nunca fica em "ensaiar". (o) Também em "só mostrar", porque podem demorar: `test_property`, `test_integration`, `test_e2e`, `test_suites`, `coverage`, `mutation` e os comandos de `security.scans`. `smoke_test` e `agent_command` não aparecem. (p) No `--json`, `command` é nulo nos itens só descritos (enviar a branch, abrir o PR e o merge). (q) A recusa continua no aviso do `mandate start` e no relatório até um resultado novo, mesmo com mais de 24 h. | Pontos levantados pelo Test-writer | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (r) Configuração `autonomy` inválida: `rehearse` sai com 2, como o `mandate start`. O `report` não cai e usa os itens válidos. (s) `--record` recusa também `--json` e `--allow`. (t) Em programas que mudam sistemas de fora, só os subcomandos de leitura listados podem ser ensaiados. Código escrito na linha, entrada vinda de `|` para um interpretador, programa vindo de variável e aspas que não fecham vão para "só mostrar". (u) Os nomes de programas nessa regra são só palavras reconhecidas para ter cautela: nenhum é chamado nem exigido, e sem eles o comando segue funcionando (ADR-0029). | Decisões do Implementer | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (v) A regra de "ensaiar" muda de lado: em vez de procurar tudo o que é perigoso, só aceita a forma simples. Forma simples é um ou mais comandos ligados por `&&`, `\|\|` ou `;`, cada um com programa e argumentos escritos por extenso, com atribuições literais antes (`CI=1 lint`). Qualquer `\|`, redirecionamento, `$`, crase, here-doc, `<(`, `&` solto, parênteses, chaves de grupo ou aspas que não fecham vai para "só mostrar". Exceção: `2>&1` e destino `/dev/null`. `$HOME/` no começo de um caminho também é aceito. (w) Interpretador (python, node, ruby, perl, php, deno, bun, shells e parecidos) só é ensaiado com um arquivo de script ou, no python, `-m módulo`, logo depois do nome. Qualquer opção antes vai para "só mostrar". Vale também quando ele aparece depois de um executor, como `uv run python`; um argumento que só contém o nome, como `p/python`, não conta. (x) Prefixo que roda outro programa: `sudo`, `xargs`, `find` com `-exec` ou `-delete`, `docker`, `ssh` e parecidos vão sempre para "só mostrar"; `env`, `nice`, `time` e `timeout` só passam sem opções. (y) Depois da forma simples, continuam valendo as palavras de risco, com as variantes comuns (`redeploy`, `predeploy`, `cleanup`, `teardown`, `distclean`, `terminate`, `archive`). Programas que falam com serviços de fora (`gh`, `glab`, `aws`, `gcloud`, `az`, `vercel`, `netlify`, `rclone`, `crontab` e parecidos) vão sempre para "só mostrar". Isso completa a letra (t). (z) Quem perde o ensaio de um comando legítimo pode pôr em `autonomy.rehearsal` uma versão simples dele; o aviso diz isso. (aa) `--record` usa uma trava curta: dois ao mesmo tempo guardam os dois resultados. Sem a trava em 5 s, sai com 1 e o motivo. Trava abandonada não impede o próximo. (bb) Horário que não pode ser convertido conta como ausente. (cc) Os exemplos de `--record` usam aspas simples, e o guia explica por quê. (dd) Seletores de variação e outros caracteres sem desenho próprio contam como invisíveis. (ee) Dentro de aspas simples, tudo é texto; dentro de aspas duplas, só `$` e crase tiram o comando do ensaio. (ff) No deno e no bun, `lint`, `check`, `test`, `fmt` e, no bun, `run <nome>` contam como programa comum; as palavras de risco valem para o nome. (gg) `*`, `?` e `[...]` são aceitos em argumento, nunca no nome do programa. (hh) Limites aceitos: interpretadores de um sistema só não entram na lista, porque o núcleo não cita sistema (ADR-0029), e são barrados só pela forma e pelas palavras de risco; atribuição literal antes do comando não é analisada além dessas palavras; sistema sem trava de arquivo grava sem ela. | Primeira revisão (ACH-01 a ACH-09) | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (ii) `docker-compose` e `podman-compose` contam como `docker`. Executores que só chamam outro programa (`mise`, `direnv`, `cross-env`, `dotenv`, `yarn workspace` e parecidos) são analisados pelo programa que chamam; na dúvida, só mostrar. (jj) Os seletores ideográficos U+E0100 a U+E01EF são escapados na tela e avisados no ensaio, mas não invalidam "Aprovado por" nem o texto das decisões, porque fazem parte de nomes de pessoas. Isso limita a letra (dd) ao ensaio para esses caracteres. (kk) Se o sistema de arquivos não aceita trava, `--record` grava sem ela, como em (hh). Se o arquivo da trava não pode ser aberto, a lista avisa antes, como em (l). Trava presa por outro processo continua saindo com 1. (ll) Contam como verificação comum, além de (w) e (ff): `php artisan test`, `php -l <arquivo>`, `node --check <arquivo>`, `node --test` e `deno task <nome>`; as palavras de risco valem para o nome. (mm) Programas que lidam com credenciais ou serviços de fora, e executores em que o programa chamado não fica claro, vão sempre para "só mostrar"; nome de tarefa não diz o que ela faz, limite aceito como em (c). | Segunda revisão (ACH-10 a ACH-14) | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-24 | (nn) A dispensa dos programas de leitura só vale quando ele é o primeiro programa do comando, com ou sem atribuições antes. Se outro programa o chama (executor, prefixo, `npx`, `uv run`, `python -m`), as palavras de risco valem na linha inteira, mesmo que um comando inofensivo como `uv run pytest tests/test_push.py` seja só mostrado. (oo) O seletor ideográfico de (jj) só é aceito logo depois de um ideograma. Em qualquer outro lugar conta como invisível, também em "Aprovado por" e no texto das decisões. | Terceira revisão (ACH-15 a ACH-17) e IMP-01 | nenhuma | thomas, 2026-12-24 (via chat) |
