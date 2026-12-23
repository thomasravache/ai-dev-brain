---
id: SPEC-0132
title: "gluon-spec: casos de abuso na spec, por tipo de mudança"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent: SPEC-0065
depends_on: [SPEC-0131]
consumes_contract: []
contract_version: 1
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, docs/specs/sdd-config.yml, .claude-plugin/plugin.json]
adrs: [ADR-0001, ADR-0005, ADR-0030]
external: []
size: M
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0132 — gluon-spec: casos de abuso na spec, por tipo de mudança

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
A spec diz se mexe com acesso, dinheiro, dados de usuário, upload, integração, IA ou recurso caro. Quando mexe, precisa listar os casos de abuso daquela mudança, cada um com o teste que prova o bloqueio, antes da aprovação (H1).

## 2. Motivação & Escopo
**Motivação:** os ataques mais comuns em apps feitos com IA (trocar o ID na URL, mudar o preço, usar o cupom 100 vezes, virar admin no cadastro) são falhas de regra e de permissão. Hoje a spec tem só um campo livre de segurança, e nada pede teste para esses casos.

**Objetivos (dentro do escopo):**
- Campo `security` no frontmatter: lista de gatilhos, ou `none`.
- Tabela `Casos de Abuso` na spec `full` (seção 6.2) e na `lite` (dentro de Mudança Proposta).
- Catálogo em `references/security.md`: por gatilho, as perguntas, os casos prontos para adaptar, o requisito e o teste que prova. Cobre os 14 ataques da lista do thomas, sessão e cookies, e abuso de recurso (a parte da aplicação no anti-DDoS).
- Cobrança no `validate` (G0), conforme `security.cases`.
- Gatilhos próprios do projeto (`security.extra`) e dispensa com motivo (`security.waived`).
- Checklist do G4: cada negação tem o par que mostra o acesso permitido, e o caso é da funcionalidade, não genérico.

**Não-objetivos (fora do escopo):**
- Varreduras (SPEC-0133) e conferência pelos arquivos alterados (SPEC-0134).
- Nota de risco, planilha ou workshop de modelagem de ameaças.
- Substituir teste de invasão feito por especialista.
- Cobrar casos em specs já aprovadas.

## 3. Dependências
- **Implementações necessárias:** SPEC-0131, porque as duas mudam os modelos de spec e o `validate`.
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** `validate_contract_map` já confere toda tabela da seção de contrato que tem a coluna `Testes`: cada linha precisa citar testes que existem no plano. O catálogo segue o formato das referências atuais.

**Decisão:** casos de abuso curtos, pedidos pelo tipo da mudança e ligados a testes comuns (UT, IT, E2E). Sem prefixo nem marca nova.

**Justificativa:** scanner quase não acha falha de permissão e de regra: num teste com 30 falhas reais de acesso, CodeQL e Semgrep acharam 0. O caso precisa ser escrito para a funcionalidade. O formato é só Markdown, então serve para qualquer linguagem e agente.

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** checklist completo do ASVS nível 1 em toda spec (genérico e burocrático); só mais itens no G4 (chega tarde, depois do código); prefixo novo de teste `AB-xx` (quebra cópias antigas da ferramenta e perde o nível do teste).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0030 (casos de abuso com requisito citado por versão). A cópia em `tools/sdd/` é atualizada num PR próprio, depois do merge.

**Pesquisa (2026-12-23):**
- O [ASVS 5.0](https://github.com/OWASP/ASVS/tree/v5.0.0_release/5.0/en) tem IDs estáveis e diz que ferramenta pronta não verifica regra de negócio e controle de acesso. Para IA, os requisitos vêm do [AISVS 1.0](https://github.com/OWASP/AISVS/tree/v1.0/1.0/en). O catálogo usa palavras nossas e cita só os IDs, porque os dois são CC BY-SA.
- CodeQL e Semgrep acharam 0 de 30 falhas reais de acesso ([ABSENTIA](https://arxiv.org/abs/2610.00977), preprint).
- Num estudo com um app, as falhas de regra de negócio foram de 17 para 15 só com o ASVS e para 9 com casos próprios da aplicação ([EPAM](https://arxiv.org/pdf/2606.00167), preliminar).
- A OWASP [arquivou](https://cheatsheetseries.owasp.org/cheatsheets/Abuse_Case_Cheat_Sheet.html) o guia de casos de abuso, pesado demais. Daí o formato de uma linha por caso.
- **Não verificado:** nenhum estudo achado mede este formato exato (gatilho, caso e teste).

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** N/A — leitura dos arquivos já carregados.
- **Segurança:** é o objetivo da spec; o catálogo descreve cada ataque só até onde o teste de bloqueio precisa.
- **Privacidade e dados pessoais:** exemplos sem dado real.
- **Disponibilidade e resiliência:** configuração inválida reprova no `validate` e diz a chave.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `frontmatter `security`; seção Casos de Abuso; sdd-config.yml: security`

```text
frontmatter
  security: [acesso, dinheiro]     # ou: none
  gatilhos: acesso | dinheiro | dados-usuario | upload | integracao | ia | recurso-caro | os de security.extra

### 6.2 Casos de Abuso            (lite: ### Casos de Abuso, dentro de Mudança Proposta)
| Caso | Gatilho | Tentativa | Resultado que bloqueia | Requisito | Testes |
| AB-01 | dinheiro | enviar o preço no pedido | servidor usa o preço do catálogo | v5.0.0-2.2.2 | IT-03 |
  Requisito: ID do ASVS ou do AISVS com a versão, regra do projeto, ou "—"
  security: none → a seção traz "N/A — motivo"

security:                          # sdd-config.yml
  cases: fail                      # off | warn | fail
  extra: {}                        # gatilho-proprio: "o que ele cobre"
  waived: {}                       # gatilho: "motivo"; vale para o projeto inteiro

validate, em specs full e lite com status proposed (off não confere nada):
  sem `security`; `none` sem motivo; gatilho declarado sem caso → aviso (warn) ou erro (fail)
validate, sempre que a tabela existir:
  ID repetido ou fora de AB-NN, gatilho desconhecido, caso sem teste ou com teste fora do plano → erro
Sem a chave: warn. Modelo de projeto novo e este repositório: fail.
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Spec completa | gatilhos declarados, cada um com caso e teste | sem erro | UT-01, IT-01 |
| Sem declaração | spec `proposed` sem `security` | erro com `fail`; aviso com `warn` | UT-02 |
| Gatilho sem caso | `dinheiro` declarado, tabela só com `acesso` | erro ou aviso que diz o gatilho | UT-03 |
| Nada sensível | `none` com e sem motivo | aceita; ou erro/aviso | UT-04 |
| Caso sem teste | coluna vazia ou teste fora do plano | erro que diz o caso, em `full` e `lite` | UT-05 |
| Tabela malformada | ID repetido, fora do formato ou gatilho desconhecido | erro que diz a linha | UT-06 |
| Gatilho próprio e dispensa | `extra` e `waived` | gatilho próprio aceito; dispensado não é cobrado | UT-07 |
| Sem a chave ou `off` | mesma spec incompleta | aviso; nada | UT-08 |
| Specs já aprovadas | `approved` em diante, sem `security` | saída igual à de hoje | UT-09 |
| Configuração inválida | `cases` fora do aceito ou dispensa sem motivo | `validate` reprova e diz a chave | UT-10 |
| Catálogo completo | `references/security.md` | todo gatilho do script tem seção com ao menos um caso, e os 14 ataques, sessão e abuso de recurso estão lá | UT-11 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — Dada uma spec com dois gatilhos e um caso testado para cada, quando `validate` roda com `fail`, então não há erro.
- **UT-02** — Dada uma spec `proposed` sem `security`, quando `validate` roda, então há erro com `fail` e aviso com `warn`.
- **UT-03** — Dado um gatilho declarado sem caso, quando `validate` roda, então a mensagem diz qual gatilho.
- **UT-04** — Dado `security: none`, quando falta o motivo, então é cobrado; com o motivo, passa.
- **UT-05** — Dado um caso sem teste ou com teste fora do plano, quando `validate` roda, então há erro com o ID do caso, em `full` e em `lite`.
- **UT-06** — Dada cada tabela malformada, quando `validate` roda, então há erro com a linha.
- **UT-07** — Dados `extra` e `waived`, quando `validate` roda, então o gatilho próprio vale e o dispensado não é cobrado.
- **UT-08** — Dada a mesma spec incompleta, quando não há a chave ou ela é `off`, então há aviso ou nada.
- **UT-09** — Dada uma spec aprovada antes desta mudança, quando `validate` roda com `fail`, então a saída é igual à de hoje.
- **UT-10** — Dada cada configuração inválida, quando `validate` roda, então reprova e diz a chave.
- **UT-11** — Dado o catálogo, quando comparado com os gatilhos do script, então cada um tem seção e caso, e os itens da lista de origem aparecem.

### 7.3 Testes de Integração
- **IT-01** — Num projeto temporário, `new` cria a spec com a seção nova, o G0 reprova até os casos terem teste, e passa depois.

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
- **Compatibilidade:** sem a chave, só avisos e só em specs `proposed`; specs aprovadas não mudam.
- **Observabilidade:** mensagens da CLI e a evidência nos gates.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
Nenhuma

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Lista de origem do catálogo (UT-11).** A seção 2 cita "os 14 ataques da lista do thomas" (imagem enviada no chat em 2026-12-23) sem listá-los. São estes, com o nome fixo que cada caso tem em `references/security.md`:

| Gatilho | Casos da lista | Casos a mais, pedidos pela seção 2 |
|---|---|---|
| `acesso` | `rota-admin-aberta`, `trocar-id`, `premium-sem-pagar`, `admin-no-cadastro`, `forca-bruta-codigo` | `sessao-apos-logout`, `cookie-de-sessao-exposto` |
| `dinheiro` | `preco-do-navegador`, `quantidade-negativa`, `pagamento-falso`, `cupom-repetido` | — |
| `dados-usuario` | `banco-aberto`, `script-no-texto` | — |
| `integracao` | `chave-no-navegador`, `segredo-no-repositorio` | — |
| `ia` | `instrucao-injetada` | — |
| `recurso-caro` | — | `abuso-de-recurso` |
| `upload` | — | ao menos um, à escolha |

**Fase 1: comportamento**
- [x] Red: UT-01 a UT-11 e IT-01 em `skills/gluon-spec/tests/test_abuse_cases.py`, com a tag `SPEC-0132:<ID>`, falhando pelo motivo certo
- [x] Green: `security` no frontmatter e no `sdd-config`, tabela nos modelos, `validate` e `references/security.md`
- [x] Green: `SKILL.md`, `gates.md`, modelo do `sdd-config`, CHANGELOG e `sdd-config.yml` deste repositório

**Fase final: integração e documentação**
- [x] Validar: lint, suíte e arquitetura (G2/G3)
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Relatório de Entrega (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — c201c50 | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=108, skipped=1)) — 9cc5c38 | 2026-12-23 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 6cc957c | 2026-12-23 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 7ddd29a | 2026-12-23 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em 6cc957c, sem blocker nem major; 1 minor anotado (ACH-13) — ad1bfbb | 2026-12-23 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 5284e12 | 2026-12-23 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-23 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-23 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — 87666bf | 2026-12-23 |

### Histórico de reprovações
- G4 FAIL 2026-12-23 — Reviewer independente: CHANGES_REQUESTED em 48a0864 — 3 major (configuração inválida desliga a cobrança no validate por spec e no G0; dois testes do catálogo não provam o bloqueio) e 7 minor — 48a0864
- G4 PASS 2026-12-23 — depois de 1 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-23T12:33:27Z | review | major | configuracao-invalida-falha-aberta | 48a0864: security.cases escrito errado vira warn no validate por spec e no gate G0, sem aviso | teste:skills/gluon-spec/tests/test_abuse_cases.py::test_invalid_settings_block_the_spec_and_the_pr | falha em ea8f973, passa em 8f9ad6d (manual) | 2027-06-21 |
| ACH-02 | 2026-12-23T12:33:27Z | review | major | teste-nao-prova-o-bloqueio | 48a0864: catálogo: o teste de segredo-no-repositorio passa com uma chave real commitada em outro arquivo | teste:skills/gluon-spec/tests/test_abuse_cases.py::test_catalog_covers_every_trigger_and_the_source_list | falha em ea8f973, passa em 8f9ad6d (PROOF_WORDS confere palavras; o sentido é conferido no G4) (manual) | 2027-06-21 |
| ACH-03 | 2026-12-23T12:33:28Z | review | major | teste-nao-prova-o-bloqueio | 48a0864: catálogo: o teste de instrucao-injetada não cobre a ação grave que a pessoa pode fazer | teste:skills/gluon-spec/tests/test_abuse_cases.py::test_catalog_covers_every_trigger_and_the_source_list | falha em ea8f973, passa em 8f9ad6d (PROOF_WORDS confere palavras; o sentido é conferido no G4) (manual) | 2027-06-21 |
| ACH-04 | 2026-12-23T12:33:28Z | review | minor | linha-de-tabela-ignorada | 48a0864: linha da tabela sem a barra final, ou depois de linha em branco, some em silêncio | teste:skills/gluon-spec/tests/test_abuse_cases.py::test_row_outside_every_table_is_an_error | falha em ea8f973, passa em 8f9ad6d (manual) | 2027-06-21 |
| ACH-05 | 2026-12-23T12:33:28Z | review | minor | motivo-vazio-aceito | 48a0864: security: none aceita N/A dentro de uma célula e o texto literal do modelo | teste:skills/gluon-spec/tests/test_abuse_cases.py::test_none_needs_a_reason | falha em ea8f973, passa em 8f9ad6d (manual) | 2027-06-21 |
| ACH-06 | 2026-12-23T12:33:28Z | review | minor | dispensa-de-gatilho-inexistente | 48a0864: security.waived com gatilho que não existe é aceito | teste:skills/gluon-spec/tests/test_abuse_cases.py::test_waiver_of_an_unknown_trigger_is_invalid | falha em ea8f973, passa em 8f9ad6d (manual) | 2027-06-21 |
| ACH-07 | 2026-12-23T12:33:28Z | review | minor | regra-sem-teste | 48a0864: oito regras quebradas de propósito não eram pegas por test_abuse_cases.py | teste:skills/gluon-spec/tests/test_abuse_cases.py::test_columns_are_read_by_name | as oito quebras apontadas foram replantadas pelo Test-writer em ea8f973 e são pegas (manual) | 2027-06-21 |
| ACH-08 | 2026-12-23T12:33:28Z | review | minor | requisito-nao-corresponde | 48a0864: catálogo: AISVS 2.1.3 trata de filtro, que o próprio texto diz não ser o bloqueio |  |  |  |
| ACH-09 | 2026-12-23T12:33:28Z | review | minor | bloqueio-incompleto | 48a0864: catálogo: arquivo-gigante, arquivo-disfarcado, abuso-de-recurso e chave-no-navegador cobrem só parte do ataque |  |  |  |
| ACH-10 | 2026-12-23T12:48:36Z | review | minor | linha-de-tabela-ignorada | 5eb3861: linha colada na tabela sem a barra inicial some em silêncio | teste:skills/gluon-spec/tests/test_abuse_cases.py::test_row_outside_every_table_is_an_error | falha em 342ecd2, passa em 61af2b7 (manual) | 2027-06-21 |
| ACH-11 | 2026-12-23T12:48:36Z | review | minor | motivo-valido-recusado | 5eb3861: security: none recusa o motivo escrito em item de lista ou em negrito | teste:skills/gluon-spec/tests/test_abuse_cases.py::test_none_needs_a_reason | falha em 342ecd2, passa em 61af2b7 (manual) | 2027-06-21 |
| ACH-12 | 2026-12-23T12:48:36Z | review | minor | requisito-nao-corresponde | 5eb3861: catálogo: v5.0.0-3.3.1 pede também o prefixo no nome do cookie, que o caso não testava | teste:skills/gluon-spec/tests/test_abuse_cases.py::test_catalog_covers_every_trigger_and_the_source_list | falha em 342ecd2, passa em 61af2b7 (PROOF_WORDS confere palavras; o sentido é conferido no G4) (manual) | 2027-06-21 |
| ACH-13 | 2026-12-23T13:05:10Z | review | minor | erro-falso-em-texto | 6cc957c: texto com barra vertical colado na tabela é acusado como linha dela; uma linha em branco resolve |  |  |  |
| ACH-14 | 2026-12-23T13:33:51Z | ci | major | teste-depende-do-ambiente | 759c3ac: test_without_the_key_warns_and_off_is_silent herda GITHUB_ACTIONS e falha só no CI; a suíte local passou | teste:skills/gluon-spec/tests/test_abuse_cases.py::test_without_the_key_warns_and_off_is_silent | com GITHUB_ACTIONS=true falha em 759c3ac e passa em 2c89c9b (manual) | 2027-06-21 |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
Toda spec nova diz se a mudança mexe com acesso, dinheiro, dados de usuário, upload, integração, IA ou recurso caro (`security` no frontmatter). Quando mexe, ela lista os casos de abuso, cada um com o teste que prova o bloqueio, antes da aprovação (H1).
- **Catálogo** em `references/security.md`: perguntas e casos prontos para adaptar, com o requisito do OWASP ASVS 5.0.0 ou AISVS 1.0. Cobre os 14 ataques da lista de origem, sessão, cookies, upload e abuso de recurso.
- **Cobrança configurável** (`security.cases`): `fail` reprova o G0, `warn` só avisa, e é o padrão sem a chave, e `off` não cobra o que falta. Erro numa tabela que já existe é sempre acusado.
- **Do projeto:** gatilhos próprios (`security.extra`) e dispensa com motivo (`security.waived`).
- **Specs já aprovadas não mudam.**

`gluon-spec` 2026.12.4 e plugin 2026.12.11. Este repositório passa a usar `cases: fail`.

### Como foi feito
- **`scripts/spec_graph.py`:** `security_settings`, `abuse_cases` e `validate_abuse_cases`; a tabela de abuso não conta como Mapa de Comportamentos. Configuração inválida reprova no `validate`, no G0 e no `pr-check`.
- **Modelos `full` e `lite`** com a seção nova, e checklist do G4 com o par que mostra o acesso permitido.
- **IDs do catálogo** conferidos nos arquivos oficiais da OWASP pelo Implementer e pelo Reviewer. O texto é nosso.
- **Três rodadas de revisão independente.** A primeira pediu mudanças; os achados e seus destinos estão no Registro de Achados.
- **Decisões do Architect, tomadas sob a autorização de seguir a fila sem parar, para o thomas conferir:**
  - os 14 ataques citados na seção 2 foram escritos no plano, a partir da conversa de 2026-12-23;
  - `cases: off` não desliga os erros de uma tabela existente, como diz o contrato;
  - a preparação de um teste da SPEC-0006 mudou uma linha, porque o modelo passou a ter dois `waived`; as asserções não mudaram.
- **O primeiro CI do PR falhou** num teste que herdava uma variável do GitHub Actions (ACH-14). A correção, em 2c89c9b, só isola o ambiente do teste, sem mudar asserção. O diff foi conferido pelo Architect, sem nova rodada do Reviewer, e o G5 foi refeito com a variável ligada.
- **Limites aceitos:**
  - spec antiga com uma seção "Casos de Abuso" em outro formato passa a ter erro;
  - texto com `|` colado na tabela é acusado como linha dela; uma linha em branco resolve (ACH-13);
  - o teste do catálogo confere palavras, não o sentido, que é conferido no G4;
  - o `status` não mostra configuração inválida.

### Prova de Correção
N/A — `type: feature`. Red em 9cc5c38 (G1), ea8f973 e 342ecd2 (revisões); green em 61af2b7 (G2 em 6cc957c); ajuste do ambiente do teste em 2c89c9b.

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Dada uma spec com dois gatilhos e um caso testado para cada, quando `validate` roda com `fail`, então não há erro | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |
| UT-02 | Dada uma spec `proposed` sem `security`, quando `validate` roda, então há erro com `fail` e aviso com `warn` | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |
| UT-03 | Dado um gatilho declarado sem caso, quando `validate` roda, então a mensagem diz qual gatilho | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |
| UT-04 | Dado `security: none`, quando falta o motivo, então é cobrado; com o motivo, passa | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |
| UT-05 | Dado um caso sem teste ou com teste fora do plano, quando `validate` roda, então há erro com o ID do caso, em `full` e em `lite` | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |
| UT-06 | Dada cada tabela malformada, quando `validate` roda, então há erro com a linha | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |
| UT-07 | Dados `extra` e `waived`, quando `validate` roda, então o gatilho próprio vale e o dispensado não é cobrado | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |
| UT-08 | Dada a mesma spec incompleta, quando não há a chave ou ela é `off`, então há aviso ou nada | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |
| UT-09 | Dada uma spec aprovada antes desta mudança, quando `validate` roda com `fail`, então a saída é igual à de hoje | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |
| UT-10 | Dada cada configuração inválida, quando `validate` roda, então reprova e diz a chave | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |
| UT-11 | Dado o catálogo, quando comparado com os gatilhos do script, então cada um tem seção e caso, e os itens da lista de origem aparecem | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |
| IT-01 | Num projeto temporário, `new` cria a spec com a seção nova, o G0 reprova até os casos terem teste, e passa depois | PASS | `skills/gluon-spec/tests/test_abuse_cases.py` (19 testes); G2 PASS em 6cc957c; G5 PASS em 5284e12; G4 `verify` |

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
Sem deploy: chega pelo plugin `fermion` 2026.12.11 depois do merge. G5 PASS em 5284e12; CI verde no PR #103 em 5284e12 (`ci (3.9)`, `ci (3.15)` e `sdd`, execuções 51345238408 e 51345238413).

### Pendências
- PR próprio, depois do merge, para atualizar a cópia em `tools/sdd/` (ADR-0005). Só então os gates deste repositório cobram os casos de abuso.
- Os rascunhos SPEC-0028, SPEC-0083, SPEC-0085 e SPEC-0120 precisam declarar `security` quando forem fechados.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0132`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
