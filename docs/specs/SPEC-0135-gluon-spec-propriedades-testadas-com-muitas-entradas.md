---
id: SPEC-0135
title: "gluon-spec: propriedades testadas com muitas entradas"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent: SPEC-0065
depends_on: [SPEC-0132]
consumes_contract: []
contract_version: 1
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, docs/specs/sdd-config.yml, .claude-plugin/plugin.json]
adrs: [ADR-0001, ADR-0005]
external: []
size: M
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0135 — gluon-spec: propriedades testadas com muitas entradas

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
A spec passa a declarar propriedades: regras que valem para toda entrada, como "o total nunca é negativo" ou "o cupom vale no máximo uma vez". Cada uma aponta os testes que a provam com muitas entradas geradas.

## 2. Motivação & Escopo
**Motivação:** teste com um exemplo só prova aquele exemplo. Preço, quantidade, saldo e cupom quebram nos casos que ninguém pensou, e são os alvos dos ataques da SPEC-0132.

**Objetivos (dentro do escopo):**
- Tabela opcional `Propriedades` na spec `full` (seção 6.3) e na `lite`.
- Cobrança por risco: specs com o gatilho `dinheiro` (configurável) dizem as propriedades, ou por que não há.
- Chave opcional `test_property`: rodada maior, no G5.
- Prática no `testing.md`: como escolher a regra, não copiar a implementação, tamanho, semente, contraexemplo que vira teste fixo e uso simultâneo.
- Opções por linguagem no ADR de base `testes`, com licença e estado de manutenção.

**Não-objetivos (fora do escopo):**
- Exigir propriedade em toda spec.
- Instalar biblioteca.
- Obrigar teste de mutação: recomendado nas áreas com propriedade.
- Prova formal: só a nota de futuro da SPEC-0065.

## 3. Dependências
- **Implementações necessárias:** SPEC-0132, que traz os gatilhos.
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** `validate_contract_map` já confere as tabelas com coluna `Testes`; a chave `mutation` já é um sinal opcional de qualidade.

**Decisão:** propriedade é uma técnica, não um nível de teste: fica numa tabela da spec e é provada por testes UT, IT, CT ou E2E comuns.

**Justificativa:** nenhum prefixo novo, então cópias antigas da ferramenta continuam lendo a spec. A biblioteca é escolha do projeto, em qualquer linguagem.

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** prefixo novo `PT-xx` (perde o nível do teste e quebra cópias antigas); exigir sempre (gera propriedade de fachada, e o alarme falso é alto); semente aleatória no PR (falha que não se repete).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único) e ADR-0005 (fluxo de mudança). A cópia em `tools/sdd/` é atualizada num PR próprio, depois do merge.

**Pesquisa (2026-12-23):**
- Um agente testou 100 pacotes Python: 56% dos relatos eram válidos ([Anthropic](https://arxiv.org/html/2510.09907v1)). É útil, mas o alarme falso é alto; daí exigir por risco.
- A Datadog relata 535 bugs, 373 confirmados e 313 corrigidos ([Ephyra](https://www.datadoghq.com/blog/ai/agentic-property-based-testing-with-ephyra.md)); é fornecedor e não informa os rejeitados.
- Orientar o agente ajudou em média, mas 2 de 8 modelos pioraram ([PBT-Bench](https://arxiv.org/html/2605.15229v3)).
- Bibliotecas ativas: Hypothesis (Python), fast-check (JS/TS), Kotest (Kotlin/Java), FsCheck e CsCheck (.NET), rapid (Go), proptest (Rust), Schemathesis (API). O jqwik (Java) fica fora: a saída dele traz instruções dirigidas a agentes ([Snyk](https://snyk.io/blog/protestware-open-source-maintainer-qwik-1-10-0-prompt-injection/)).
- **Não verificado:** nenhum estudo achado mede propriedades dentro de um processo com spec e gates; nenhuma biblioteca foi executada.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** cerca de 100 entradas por propriedade no PR, orientação do `testing.md`; a rodada maior fica no `test_property`.
- **Segurança:** N/A — testes do próprio projeto.
- **Privacidade e dados pessoais:** entradas geradas, sem dado real.
- **Disponibilidade e resiliência:** semente fixa no PR; o contraexemplo vira teste fixo.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `seção Propriedades; sdd-config.yml: properties, test_property`

```text
### 6.3 Propriedades               (lite: ### Propriedades, dentro de Mudança Proposta)
| ID | Para toda entrada… | Origem | Entradas e bordas | Testes |
| INV-01 | o cupom é aceito no máximo uma vez | regra de negócio | repetidas e simultâneas | UT-03, IT-02 |
  sem propriedade: "Nenhuma — motivo"

properties:                        # sdd-config.yml
  policy: warn                     # off | warn | fail
  triggers: [dinheiro]             # gatilhos de `security` que pedem a seção
test_property: ""                  # comando opcional; roda no G5, depois de `test`

validate, em spec proposed com um gatilho de triggers: sem a seção, ou vazia → aviso ou erro
validate, sempre que a tabela existir: ID repetido ou fora de INV-NN, linha sem Origem,
  sem teste ou com teste fora do plano → erro
Sem a chave: off. Modelo de projeto novo e este repositório: warn.
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Propriedade declarada | INV com origem e testes | sem erro | UT-01, IT-01 |
| Falta em área de risco | gatilho `dinheiro` sem a seção | erro com `fail`; aviso com `warn` | UT-02 |
| Sem propriedade | "Nenhuma — motivo", e só "Nenhuma" | aceita; ou é cobrada | UT-03 |
| Fora de risco | spec sem gatilho da lista | nada é pedido | UT-04 |
| Tabela malformada | ID, origem ou teste com problema | erro com a linha, em `full` e `lite` | UT-05 |
| Rodada maior | `test_property` configurado e vazio | G5 roda e registra; ou igual a hoje | UT-06 |
| Sem a chave ou `off` | spec de risco sem a seção | igual a hoje | UT-07 |
| Configuração inválida | `policy` ou gatilho fora do aceito | `validate` reprova e diz a chave | UT-08 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — Dada uma propriedade com origem e testes do plano, quando `validate` roda, então não há erro.
- **UT-02** — Dada uma spec com `dinheiro` e sem a seção, quando `validate` roda, então há erro com `fail` e aviso com `warn`.
- **UT-03** — Dada a seção com "Nenhuma", quando falta o motivo, então é cobrada; com ele, passa.
- **UT-04** — Dada uma spec sem gatilho da lista, quando `validate` roda, então nada é pedido.
- **UT-05** — Dada cada tabela malformada, quando `validate` roda, então há erro com a linha, em `full` e em `lite`.
- **UT-06** — Dado `test_property`, quando o G5 roda, então o comando roda e entra na evidência; vazio, nada muda.
- **UT-07** — Dado um projeto sem a chave ou com `off`, quando `validate` roda, então a saída é igual à de hoje.
- **UT-08** — Dada cada configuração inválida, quando `validate` roda, então reprova e diz a chave.

### 7.3 Testes de Integração
- **IT-01** — Num projeto temporário, uma spec de `dinheiro` reprova no G0 com `fail` até declarar a propriedade com teste; o G5 roda `test_property`.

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
- **Compatibilidade:** sem a chave, nada muda.
- **Observabilidade:** mensagens da CLI e a evidência nos gates.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
Nenhuma

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: comportamento**
- [x] Red: UT-01 a UT-08 e IT-01 em `skills/gluon-spec/tests/test_properties.py`, com a tag `SPEC-0135:<ID>`, falhando pelo motivo certo
- [x] Green: `properties` e `test_property`, tabela nos modelos, `testing.md` e ADR de base `testes`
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
| G0 Spec | PASS | validate: 0 erro(s) — bf2767d | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=636, skipped=1)) — 63a5684 | 2026-12-23 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 3c5cf0d | 2026-12-23 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 455a989 | 2026-12-23 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em 02781ca e em 3c5cf0d, sem blocker nem major aberto — d860610 | 2026-12-23 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 110edd7 | 2026-12-23 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-23 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-23 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — 8c89829 | 2026-12-23 |

### Histórico de reprovações
- G4 FAIL 2026-12-23 — Reviewer independente: CHANGES_REQUESTED em 9177868, 1 major e 4 minors (ACH-01 a ACH-05) — 9177868
- G4 PASS 2026-12-23 — depois de 1 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-23T16:45:25Z | review | major | erro-falso-em-texto | 9177868: seção Propriedades de outro assunto, com coluna Origem ou Testes ou linha sem barra, passa a reprovar spec aprovada em projeto sem a chave | teste:skills/gluon-spec/tests/test_properties.py::test_section_of_another_subject_is_not_checked | vermelho em 95f8c8b, verde em 45edd8a (manual) | 2027-06-21 |
| ACH-02 | 2026-12-23T16:45:25Z | review | minor | linha-de-tabela-ignorada | 9177868: linha INV-NN em segunda tabela, em tabela sem a barra inicial ou em segunda seção some sem aviso | teste:skills/gluon-spec/tests/test_properties.py::test_property_row_never_disappears | vermelho em 95f8c8b, verde em 45edd8a (manual) | 2027-06-21 |
| ACH-03 | 2026-12-23T16:45:26Z | review | minor | requisito-nao-corresponde | 9177868: ADR de base diz que toda biblioteca fixa a semente, mas no CsCheck ela só repete a primeira entrada | teste:skills/gluon-spec/tests/test_properties.py::test_guides_explain_the_practice | vermelho em 95f8c8b, verde em 45edd8a (manual) | 2027-06-21 |
| ACH-04 | 2026-12-23T16:45:26Z | review | minor | motivo-de-fachada | 9177868: 'Nenhuma — <motivo>', '…', 'N/A' e o texto da própria mensagem passam como motivo | teste:skills/gluon-spec/tests/test_properties.py::test_placeholder_is_not_a_reason | vermelho em 95f8c8b, verde em 45edd8a (manual) | 2027-06-21 |
| ACH-05 | 2026-12-23T16:45:26Z | review | minor | regra-sem-teste | 9177868: linha não lida não deve gerar também o aviso de seção ausente, e nenhum teste prova | teste:skills/gluon-spec/tests/test_properties.py::test_unread_row_is_not_also_a_missing_section | guarda em 95f8c8b; tirar a peça derruba só este teste (manual) | 2027-06-21 |
| ACH-06 | 2026-12-23T17:04:45Z | review | minor | erro-falso-em-texto | 02781ca: número de fatura como INV-2024-001 numa célula faz a seção de outro assunto ser lida como propriedades | teste:skills/gluon-spec/tests/test_properties.py::test_invoice_number_is_not_a_property_id | vermelho em 94dc9b5, verde em 4a36c06 (manual) | 2027-06-21 |
| ACH-07 | 2026-12-23T17:04:45Z | review | minor | motivo-valido-recusado | 02781ca: motivo de verdade escrito entre < e > é recusado, e a mensagem mostra o formato com esses sinais | teste:skills/gluon-spec/tests/test_properties.py::test_placeholder_is_not_a_reason | vermelho em 94dc9b5, verde em 4a36c06 (manual) | 2027-06-21 |
| ACH-08 | 2026-12-23T17:04:45Z | review | minor | regra-sem-teste | 02781ca: seis quebras propositais em is_property_table, linhas não lidas e written_reason passam nos testes | teste:skills/gluon-spec/tests/test_properties.py::test_two_contract_columns_make_a_property_table | quatro guardas em 94dc9b5; cada quebra derruba a sua (manual) | 2027-06-21 |
| ACH-09 | 2026-12-23T17:24:56Z | review | minor | motivo-de-fachada | 3c5cf0d: o exemplo <reason> do testing.md, copiado, passa como motivo; o guia agora mostra <motivo>, que é recusado | teste:skills/gluon-spec/tests/test_properties.py::test_placeholder_is_not_a_reason | o teste recusa <motivo>, o texto que o guia passou a mostrar (manual) | 2027-06-21 |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
Spec que mexe com um gatilho de risco (por padrão, `dinheiro`) diz quais regras valem para toda entrada, na seção "Propriedades", ou por que não há nenhuma. Essas regras são testadas com muitas entradas geradas.
- **Tabela `INV-NN`** com origem, entradas e testes do plano. Linha malfeita ou fora da tabela é erro, nunca some.
- **Política configurável** em `properties`: `fail` reprova, `warn` avisa, `off` cala; os gatilhos também se escolhem.
- **Comando opcional `test_property`:** a rodada maior, no G5, logo depois de `test`.
- **Guia no `testing.md`** e opções por linguagem no ADR de base `testes`, com licença, manutenção e o que a semente garante. Nenhuma biblioteca é exigida.

`gluon-spec` 2026.12.7 e plugin 2026.12.14. Projeto sem a chave `properties` funciona como antes.

### Como foi feito
- **`scripts/spec_graph.py`:** `properties` e `validate_properties` leem e cobram a seção; `check_rows` e `block_problems` passaram a servir também a Casos de Abuso e a `security`, com as mesmas mensagens.
- **Três rodadas de revisão independente:** a primeira pediu mudanças (1 major). Os 9 achados e as suas proteções estão no Registro de Achados.
- **Decisões do Architect no modo autônomo, para o thomas conferir:** os três esclarecimentos da seção 15, entre eles o que identifica uma tabela de propriedades.
- **Mudança que aparece em projetos existentes:** texto de enfeite, como `<motivo>`, deixa de valer também no "N/A" de Casos de Abuso.
- **Limites aceitos:**
  - faltando uma barra numa linha, as linhas `INV-N` de baixo também são acusadas;
  - só o hífen separa número de fatura de ID: `INV-2024/001` conta como propriedade;
  - tabela de outro assunto, numa seção chamada exatamente "Propriedades", com duas colunas do contrato é conferida;
  - a documentação do proptest não diz se a semente repete a rodada toda; o guia manda confirmar.

### Prova de Correção
N/A — `type: feature`. Red em 63a5684 (G1), 95f8c8b e 94dc9b5 (revisões); green em 16a76a0, 45edd8a e 4a36c06 (G2 em 3c5cf0d).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Dada uma propriedade com origem e testes do plano, quando `validate` roda, então não há erro | PASS | `skills/gluon-spec/tests/test_properties.py` (38 testes); G2 PASS em 3c5cf0d; G5 PASS em 110edd7; G4 `verify` |
| UT-02 | Dada uma spec com `dinheiro` e sem a seção, quando `validate` roda, então há erro com `fail` e aviso com `warn` | PASS | `skills/gluon-spec/tests/test_properties.py` (38 testes); G2 PASS em 3c5cf0d; G5 PASS em 110edd7; G4 `verify` |
| UT-03 | Dada a seção com "Nenhuma", quando falta o motivo, então é cobrada; com ele, passa | PASS | `skills/gluon-spec/tests/test_properties.py` (38 testes); G2 PASS em 3c5cf0d; G5 PASS em 110edd7; G4 `verify` |
| UT-04 | Dada uma spec sem gatilho da lista, quando `validate` roda, então nada é pedido | PASS | `skills/gluon-spec/tests/test_properties.py` (38 testes); G2 PASS em 3c5cf0d; G5 PASS em 110edd7; G4 `verify` |
| UT-05 | Dada cada tabela malformada, quando `validate` roda, então há erro com a linha, em `full` e em `lite` | PASS | `skills/gluon-spec/tests/test_properties.py` (38 testes); G2 PASS em 3c5cf0d; G5 PASS em 110edd7; G4 `verify` |
| UT-06 | Dado `test_property`, quando o G5 roda, então o comando roda e entra na evidência; vazio, nada muda | PASS | `skills/gluon-spec/tests/test_properties.py` (38 testes); G2 PASS em 3c5cf0d; G5 PASS em 110edd7; G4 `verify` |
| UT-07 | Dado um projeto sem a chave ou com `off`, quando `validate` roda, então a saída é igual à de hoje | PASS | `skills/gluon-spec/tests/test_properties.py` (38 testes); G2 PASS em 3c5cf0d; G5 PASS em 110edd7; G4 `verify` |
| UT-08 | Dada cada configuração inválida, quando `validate` roda, então reprova e diz a chave | PASS | `skills/gluon-spec/tests/test_properties.py` (38 testes); G2 PASS em 3c5cf0d; G5 PASS em 110edd7; G4 `verify` |
| IT-01 | Num projeto temporário, uma spec de `dinheiro` reprova no G0 com `fail` até declarar a propriedade com teste; o G5 roda `test_property` | PASS | `skills/gluon-spec/tests/test_properties.py` (38 testes); G2 PASS em 3c5cf0d; G5 PASS em 110edd7; G4 `verify` |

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
Sem deploy: chega pelo plugin `fermion` 2026.12.14 depois do merge. G5 PASS em 110edd7; CI verde no PR #106 em b6a93b2 (`ci (3.9)`, `ci (3.15)` e `sdd`, execuções 51396779919 e 51396779921).

### Pendências
- SPEC-0139 (proposta) cobre linha de configuração dentro do texto de outra chave, em `security` e `properties`.
- PR próprio, depois do merge, para atualizar a cópia em `tools/sdd/` (ADR-0005).

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0135`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-23 | Bloco `properties` sem `policy` vale `warn`; sem `triggers`, vale `[dinheiro]`; `triggers: []` não pede nada. Gatilho dispensado em `security.waived` não é cobrado. A seção que falta só é cobrada em spec `proposed`; erro de tabela ou de "Nenhuma" ao lado de tabela preenchida vale sempre. Configuração inválida ou que o leitor não entende reprova no `validate`, no G0 e no `pr-check`. `test_property` roda no G5 logo depois de `test`, também no modo privado, e pode ser usado em `guard --run` | Pontos que o contrato deixava em aberto, achados no G1 | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-23 | É tabela de propriedades a que tem ao menos duas das cinco colunas do contrato ou alguma célula `INV-N`. Seção chamada Propriedades sem isso, e sem "Nenhuma — motivo", é de outro assunto e não é conferida; em spec `proposed` com gatilho pedido, conta como seção ausente. Toda linha `INV-N` da seção é lida ou acusada, também em segunda tabela ou segunda seção. | ACH-01 e ACH-02 da revisão | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-23 | `INV-N` com outro número depois (`INV-2024-001`, número de fatura) não é ID de propriedade. Motivo escrito entre `<` e `>` vale; não valem vazio, "motivo", "N/A" e o texto de exemplo das mensagens, com ou sem os sinais. | ACH-06 e ACH-07 da segunda revisão | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
