---
id: SPEC-0133
title: "gluon-spec: varreduras de segurança por camada, com ausência visível"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent: SPEC-0065
depends_on: [SPEC-0132]
consumes_contract: []
contract_version: 2
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, docs/specs/sdd-config.yml, .claude-plugin/plugin.json]
adrs: [ADR-0001, ADR-0005, ADR-0030]
external: []
size: S
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0133 — gluon-spec: varreduras de segurança por camada, com ausência visível

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
O projeto declara um comando de varredura por camada: segredos, dependências, código, infraestrutura e aplicação no ar. Os gates rodam as que existem e escrevem na evidência as que faltam.

## 2. Motivação & Escopo
**Motivação:** hoje há uma chave só, `security_scan`. Quando ela está vazia e outros comandos existem, o G5 passa sem dizer que nenhuma varredura rodou. Quem lê a evidência acha que está coberto.

**Objetivos (dentro do escopo):**
- Chave opcional `security.scans` com cinco camadas: `secrets`, `dependencies`, `code`, `iac` e `dynamic`.
- G5 roda as quatro primeiras; G6 roda a `dynamic`, no ambiente de teste.
- Camada sem comando aparece na evidência; dispensa com motivo na própria chave.
- Exemplos de ferramentas gratuitas por camada no `references/security.md`, com licença, cuidados e a regra de fixar a versão.

**Não-objetivos (fora do escopo):**
- Instalar, baixar ou escolher scanner.
- Reprovar por camada não configurada: quem quer obrigar declara o comando.
- Varredura ativa em produção.
- Trocar `security_scan`, que continua valendo.

## 3. Dependências
- **Implementações necessárias:** SPEC-0132, que cria a chave `security` e o `references/security.md`.
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** `GATE_COMMANDS` e `gate_run` já rodam os comandos de cada gate e juntam o resultado na evidência.

**Decisão:** as camadas entram como comandos do G5 e do G6, com a ausência escrita na evidência.

**Justificativa:** mesma forma das chaves de comando de hoje. Quem diz o comando é o projeto, então serve para qualquer linguagem e CI.

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** embutir um scanner no núcleo (prende a uma ferramenta e exige rede); reprovar quando falta camada (trava projeto sem infraestrutura ou sem servidor).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0030 (casos de abuso com requisito citado por versão). A cópia em `tools/sdd/` é atualizada num PR próprio, depois do merge.

**Pesquisa (2026-12-23):**
- Exemplos para a referência, nunca padrão do núcleo: Betterleaks ou Gitleaks (segredos), OSV-Scanner (dependências), Opengrep ou Semgrep CE (código), Checkov (infraestrutura) e [ZAP baseline](https://www.zaproxy.org/docs/docker/baseline-scan/), que é passivo (aplicação no ar).
- O [Trivy teve versões maliciosas em 2026](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23): a referência manda fixar a ferramenta por versão ou hash.
- **Não verificado:** nenhuma ferramenta foi executada na pesquisa.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** N/A — o tempo é o dos comandos do projeto.
- **Segurança:** a camada `secrets` grava e mostra só o código de saída, sem nenhum texto do comando; as outras, o código e a última linha, cortada em 90 caracteres como hoje. O exemplo de varredura de segredos usa a opção que oculta o valor.
- **Privacidade e dados pessoais:** N/A — não lê dados.
- **Disponibilidade e resiliência:** falha de uma camada reprova o gate e não impede as outras de rodar.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `sdd-config.yml: security.scans`

```text
security:
  scans:
    secrets: "<comando>"
    dependencies: "<comando>"
    code: ""                              # não configurada: aparece na evidência
    iac: "N/A — sem infraestrutura como código"   # dispensada, com motivo
    dynamic: "<comando>"                  # só no G6, em ambiente que não é produção

gate G5 --run → comandos de hoje, depois secrets, dependencies, code, iac
gate G6 --run → smoke_test, depois dynamic
evidência: "secrets exit 0; dependencies exit 0 (<última linha>); varredura não configurada: code; dispensada: iac (sem infraestrutura como código)"
gate G6 --run em spec com deploy de produção: `dynamic` não roda; a evidência diz o motivo
  (o ambiente vem de --env production; sem a opção, é ambiente de teste. Maiúsculas não importam, e prod, prd,
  producao e produção valem production. --env fora do G6 é recusado)
gate G5/G6 --run com `security` inválida → não passa; a mensagem diz a chave ou a camada
camada secrets: nenhum texto do comando vai para a spec nem para a saída do gate, passe ou falhe
validate → ERRO: camada desconhecida em scans, ou "N/A" sem motivo
Sem `security.scans`: tudo como hoje, mais o aviso "varredura não configurada" quando `security_scan` também está vazio
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Camadas configuradas | duas camadas passam | G5 passa com as duas na evidência | UT-01, IT-01 |
| Camada falha | a primeira falha | G5 reprova; as outras rodam | UT-02 |
| Camada vazia | sem comando | gate não reprova; evidência diz qual falta | UT-03 |
| Dispensada | "N/A — motivo" | não roda; motivo na evidência | UT-04 |
| Aplicação no ar | `dynamic` no G5 e no G6 | só roda no G6 | UT-05 |
| Produção | `gate G6 --run --env production` | `dynamic` não roda; evidência diz | UT-06 |
| Segredo na saída | `secrets` imprime um valor, passando ou falhando | só o código de saída na spec e na saída | UT-09 |
| Sem a chave | com e sem `security_scan` | igual a hoje; ou igual mais o aviso | UT-07 |
| Configuração inválida | camada desconhecida ou "N/A" sem motivo | `validate` reprova e diz a camada | UT-08 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — Dadas duas camadas que passam, quando o G5 roda, então passa e a evidência traz as duas.
- **UT-02** — Dada uma camada que falha, quando o G5 roda, então reprova e as demais ainda rodam.
- **UT-03** — Dada uma camada vazia, quando o G5 roda, então a evidência diz que ela não está configurada, sem reprovar.
- **UT-04** — Dada uma camada dispensada, quando o G5 roda, então não executa e registra o motivo.
- **UT-05** — Dada a camada `dynamic`, quando rodam o G5 e o G6, então só o G6 a executa.
- **UT-06** — Dado `--env production`, quando o G6 roda, então `dynamic` não executa e a evidência diz por quê.
- **UT-07** — Dado um projeto sem `security.scans`, quando o G5 roda, então nada muda, exceto o aviso se `security_scan` estiver vazio.
- **UT-08** — Dada cada configuração inválida, quando `validate` roda, então reprova e diz a camada.
- **UT-09** — Dada a camada `secrets` que imprime um valor, passando ou falhando, quando o G5 roda, então nem a spec nem a saída trazem texto do comando, e as outras camadas continuam com a última linha.

### 7.3 Testes de Integração
- **IT-01** — Num repositório temporário com comandos de mentira por camada, o G5 e o G6 gravam na spec o que rodou, o que faltou e o que foi dispensado.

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
- **Compatibilidade:** `security_scan` continua valendo; a chave nova é opcional.
- **Observabilidade:** a ausência de varredura passa a aparecer na evidência.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
Nenhuma

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: comportamento**
- [x] Red: UT-01 a UT-08 e IT-01 em `skills/gluon-spec/tests/test_security_scans.py`, com a tag `SPEC-0133:<ID>`, falhando pelo motivo certo
- [x] Red: UT-09 no mesmo arquivo (Emenda v2)
- [x] Green: `security.scans` no G5 e no G6, `gate --env` e exemplos por camada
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
| G0 Spec | PASS | validate: 0 erro(s) — aeccc9e | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=76, skipped=1)) — 93bbc1a | 2026-12-23 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 70981b5 | 2026-12-23 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — f489c2e | 2026-12-23 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em 70981b5, sem achado aberto que bloqueie — fe8265d | 2026-12-23 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — c233654 | 2026-12-23 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-23 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-23 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — a241f89 | 2026-12-23 |

### Histórico de reprovações
- G2 FAIL 2026-12-23 — test exit 1 (FAILED (failures=3, skipped=1)); lint exit 0 (All checks passed!) — 8d7efeb
- G4 FAIL 2026-12-23 — Reviewer independente: CHANGES_REQUESTED em 8d7efeb, 1 major e 5 minors (ACH-01 a ACH-06) — 251bc57
- G4 FAIL 2026-12-23 — Reviewer independente: CHANGES_REQUESTED em 6c4743f, 1 major de texto e 4 minors (ACH-07 a ACH-11) — 6c4743f
- G2 PASS 2026-12-23 — depois de 1 reprovação(ões)
- G4 PASS 2026-12-23 — depois de 2 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|
| IMP-01 | 2026-12-23 | G1 | spec | A seção 5 diz que a última linha da varredura vai para a evidência 'já mascarada como hoje', mas não existe máscara: run_shell só corta em 90 caracteres. Um segredo na última linha da camada secrets seria gravado na spec e visto pelo agente | busca por máscara no spec_graph.py: nenhuma. Proposta de emenda: na camada secrets a evidência e a saída trazem só o código de saída; nas outras, a última linha cortada em 90 caracteres, como hoje | thomas (emenda) | Emenda v2 — a camada secrets grava e mostra só o código de saída; aprovada por thomas em 2026-12-23 | 2026-12-23 |

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-23T13:52:32Z | review | major | configuracao-invalida-falha-aberta | 8d7efeb: linha de security que o leitor de YAML não entende some em silêncio: 'secrets: >-' roda '>-' e passa; valor em duas linhas, chave entre aspas, tabulação, recuo diferente e chave repetida perdem a varredura | teste:skills/gluon-spec/tests/test_security_scans.py::test_line_the_reader_does_not_understand_never_passes_the_gate | falha em 678773a, passa em 4be91bf (e o par no validate) (manual) | 2027-06-21 |
| ACH-02 | 2026-12-23T13:52:32Z | review | minor | saida-nao-utf8-derruba-o-gate | 8d7efeb: saída que não é UTF-8 derruba o gate com traceback, sem rodar as outras camadas nem registrar | teste:skills/gluon-spec/tests/test_security_scans.py::test_output_that_is_not_utf8_does_not_stop_the_gate | falha em 678773a, passa em 4be91bf (manual) | 2027-06-21 |
| ACH-03 | 2026-12-23T13:52:33Z | review | minor | documentacao-incompleta | 8d7efeb: SKILL.md (etapa 7) e multi-agent.md não citam --env production nem as camadas do G5 | teste:skills/gluon-spec/tests/test_security_scans.py::test_guides_of_the_roles_cite_production_and_the_layers | falha em 678773a, passa em 4be91bf (manual) | 2027-06-21 |
| ACH-04 | 2026-12-23T13:52:33Z | review | minor | regra-sem-teste | 8d7efeb: espaços em volta do --env e --env vazio não têm teste | teste:skills/gluon-spec/tests/test_security_scans.py::test_empty_env_is_refused | em 4be91bf, tirar a recusa de --env vazio faz este teste falhar, e tirar o strip() faz falhar test_dynamic_never_runs_in_production (manual) | 2027-06-21 |
| ACH-05 | 2026-12-23T13:52:33Z | review | minor | evidencia-de-etapa-perdida | 8d7efeb: o G6 de produção sobrescreve o resultado da varredura feita em teste |  |  |  |
| ACH-06 | 2026-12-23T13:52:33Z | review | minor | ambiente-desconhecido-roda-varredura | 8d7efeb: --env live e --env prod-eu contam como teste e rodam dynamic |  |  |  |
| ACH-07 | 2026-12-23T14:18:44Z | review | major | segredo-visto-pelo-agente | 6c4743f: multi-agent.md manda o Integrator rodar a camada secrets no próprio shell, onde veria a saída inteira | teste:skills/gluon-spec/tests/test_security_scans.py::test_guides_of_the_roles_cite_production_and_the_layers | falha em 9c3562d, passa em 423741f (manual) | 2027-06-21 |
| ACH-08 | 2026-12-23T14:18:44Z | review | minor | configuracao-invalida-falha-aberta | 6c4743f: restos raros: scans na raiz do arquivo, 'Security:' com maiúscula e chave com ?, & ou !! ainda somem sem erro | spec:SPEC-0139 | — | — |
| ACH-09 | 2026-12-23T14:18:45Z | review | minor | configuracao-valida-recusada | 6c4743f: linha 'security: ...' dentro do texto de outra chave é acusada como chave não lida | spec:SPEC-0139 | — | — |
| ACH-10 | 2026-12-23T14:18:45Z | review | minor | erro-sem-mensagem | 6c4743f: barra invertida entre aspas duplas (grep \\d) derruba a CLI com traceback, sem dizer a linha; anterior a esta spec | spec:SPEC-0139 | — | — |
| ACH-11 | 2026-12-23T14:18:45Z | review | minor | regra-sem-teste | 6c4743f: lista sem aspas no início do comando e BOM colado em security não têm teste | teste:skills/gluon-spec/tests/test_security_scans.py::test_line_the_reader_does_not_understand_fails_validate | em 9c3562d, retirar flow_list_problem ou o BOM de SECURITY_KEY_RE faz o teste falhar (relato do Test-writer; o Reviewer confere no G4) (manual) | 2027-06-21 |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
O projeto declara um comando de varredura por camada em `security.scans`: segredos, dependências, código, infraestrutura e aplicação no ar. O G5 roda as quatro primeiras e o G6 roda a última, só fora de produção.
- **Ausência visível:** camada sem comando aparece na evidência, e a dispensada aparece com o motivo. Antes, o gate passava calado.
- **Segredo protegido:** a camada `secrets` grava e mostra só o código de saída, sem nenhum texto do comando.
- **Produção protegida:** `gate G6 --run --env production` (ou `prod`, `prd`, `producao`, `produção`) não roda a varredura ativa.
- **Configuração que o leitor não entende é recusada,** com a linha e a chave, em vez de a varredura sumir.
- **Agnóstico:** o núcleo não cita ferramenta. O `references/security.md` traz um exemplo gratuito por camada, com licença, cuidados e a regra de fixar a versão.

`gluon-spec` 2026.12.5 e plugin 2026.12.12. Projeto sem a chave `security` funciona como antes, só com o aviso de varredura não configurada.

### Como foi feito
- **`scripts/spec_graph.py`:** `security_settings` valida `scans`; `plan_scans` separa o que roda; `scan_text` é o único ponto que monta o texto da camada; `security_block_problems` confere o bloco `security` linha a linha. As camadas não entram em `GATE_COMMANDS`.
- **Emenda v2,** aprovada por thomas: a spec citava uma máscara de segredo que não existia (IMP-01).
- **Três rodadas de revisão independente.** As duas primeiras pediram mudanças: a configuração que sumia em silêncio e um guia que mandava o agente rodar o scanner de segredos direto. Os 11 achados e seus destinos estão no Registro de Achados.
- **O primeiro G2 falhou** porque a branch ainda não tinha a correção de teste da SPEC-0132 (ACH-14 dela).
- **Decisões do Architect no modo autônomo, para o thomas conferir:**
  - o G6 de produção só com `dynamic` configurada dá erro, para não gravar PASS sem prova;
  - nomes como `live` e `prod-eu` contam como teste, como diz o contrato; o guia manda usar `--env production`;
  - o registro de produção substitui o de teste na spec; o guia manda repetir o resultado de teste com `--evidence`;
  - neste repositório, `iac` e `dynamic` foram dispensadas com motivo; `secrets`, `dependencies` e `code` aparecem como não configuradas até a escolha das ferramentas.
- **Limites aceitos:**
  - a chave antiga `security_scan` continua gravando a última linha da saída; para segredos, usar `security.scans.secrets`;
  - comando que começa com `[` precisa de aspas;
  - nenhum scanner foi executado: as opções vêm da documentação oficial de cada um;
  - não testado em Windows nem macOS.

### Prova de Correção
N/A — `type: feature`. Red em 93bbc1a e 2c19bb3 (G1), 678773a e 9c3562d (revisões); green em 423741f (G2 em 70981b5).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Dadas duas camadas que passam, quando o G5 roda, então passa e a evidência traz as duas | PASS | `skills/gluon-spec/tests/test_security_scans.py` (25 testes); G2 PASS em 70981b5; G5 PASS em c233654; G4 `verify` |
| UT-02 | Dada uma camada que falha, quando o G5 roda, então reprova e as demais ainda rodam | PASS | `skills/gluon-spec/tests/test_security_scans.py` (25 testes); G2 PASS em 70981b5; G5 PASS em c233654; G4 `verify` |
| UT-03 | Dada uma camada vazia, quando o G5 roda, então a evidência diz que ela não está configurada, sem reprovar | PASS | `skills/gluon-spec/tests/test_security_scans.py` (25 testes); G2 PASS em 70981b5; G5 PASS em c233654; G4 `verify` |
| UT-04 | Dada uma camada dispensada, quando o G5 roda, então não executa e registra o motivo | PASS | `skills/gluon-spec/tests/test_security_scans.py` (25 testes); G2 PASS em 70981b5; G5 PASS em c233654; G4 `verify` |
| UT-05 | Dada a camada `dynamic`, quando rodam o G5 e o G6, então só o G6 a executa | PASS | `skills/gluon-spec/tests/test_security_scans.py` (25 testes); G2 PASS em 70981b5; G5 PASS em c233654; G4 `verify` |
| UT-06 | Dado `--env production`, quando o G6 roda, então `dynamic` não executa e a evidência diz por quê | PASS | `skills/gluon-spec/tests/test_security_scans.py` (25 testes); G2 PASS em 70981b5; G5 PASS em c233654; G4 `verify` |
| UT-07 | Dado um projeto sem `security.scans`, quando o G5 roda, então nada muda, exceto o aviso se `security_scan` estiver vazio | PASS | `skills/gluon-spec/tests/test_security_scans.py` (25 testes); G2 PASS em 70981b5; G5 PASS em c233654; G4 `verify` |
| UT-08 | Dada cada configuração inválida, quando `validate` roda, então reprova e diz a camada | PASS | `skills/gluon-spec/tests/test_security_scans.py` (25 testes); G2 PASS em 70981b5; G5 PASS em c233654; G4 `verify` |
| UT-09 | Dada a camada `secrets` que imprime um valor, passando ou falhando, quando o G5 roda, então nem a spec nem a saída trazem texto do comando, e as outras camadas continuam com a última linha | PASS | `skills/gluon-spec/tests/test_security_scans.py` (25 testes); G2 PASS em 70981b5; G5 PASS em c233654; G4 `verify` |
| IT-01 | Num repositório temporário com comandos de mentira por camada, o G5 e o G6 gravam na spec o que rodou, o que faltou e o que foi dispensado | PASS | `skills/gluon-spec/tests/test_security_scans.py` (25 testes); G2 PASS em 70981b5; G5 PASS em c233654; G4 `verify` |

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
Sem deploy: chega pelo plugin `fermion` 2026.12.12 depois do merge. G5 PASS em c233654; CI verde no PR #104 em cb9afb9 (`ci (3.9)`, `ci (3.15)` e `sdd`, execuções 51360517178 e 51360517163).

### Pendências
- SPEC-0139 (proposta): erro claro nos formatos raros de configuração que ainda escapam (ACH-08 a ACH-10).
- PR próprio, depois do merge, para atualizar a cópia em `tools/sdd/` (ADR-0005). Só então os gates deste repositório mostram as camadas.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0133`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 2 | 2026-12-23 | A camada `secrets` grava e mostra só o código de saída (UT-09). Ficam escritos também: nomes equivalentes a production, `--env` recusado fora do G6 e gate que não passa com `security` inválida | IMP-01: a seção 5 citava uma máscara que não existe, e um segredo na última linha iria para a spec e para o chat | nenhuma | thomas (2026-12-23) |
