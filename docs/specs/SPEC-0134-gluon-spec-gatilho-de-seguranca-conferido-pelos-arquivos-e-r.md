---
id: SPEC-0134
title: "gluon-spec: gatilho de segurança conferido pelos arquivos e roteiro do revisor"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent: SPEC-0065
depends_on: [SPEC-0131, SPEC-0132]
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

# SPEC-0134 — gluon-spec: gatilho de segurança conferido pelos arquivos e roteiro do revisor

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
O projeto liga caminhos do código aos gatilhos de segurança. Se a mudança toca um caminho sensível e a spec não declarou o gatilho, o G4 acusa. O revisor ganha um roteiro de segurança, e as decisões de base passam a cobrir sessão, abuso de recurso e IA.

## 2. Motivação & Escopo
**Motivação:** na SPEC-0132 quem declara o gatilho é quem escreve a spec. Se esquecer, nada percebe. E a revisão de segurança hoje é uma linha no checklist do G4.

**Objetivos (dentro do escopo):**
- Chave opcional `security.paths`: gatilho e caminhos.
- `verify` (G4) compara os arquivos alterados com esses caminhos.
- Roteiro de revisão de segurança no `multi-agent.md`: o que olhar por gatilho e como relatar.
- Achado de segurança só bloqueia com teste que o reproduz, e entra no Registro de Achados (SPEC-0131).
- ADRs de base: sessão e cookies em `seguranca-acesso`; limite de chamadas, tamanho e custo em `resiliencia`, separando o que é da aplicação do que é da infraestrutura; dano possível da IA em `seguranca-acesso`.

**Não-objetivos (fora do escopo):**
- Descobrir caminho sensível lendo o código.
- Agente revisor obrigatório ou de um fornecedor.
- Proteção contra ataque volumétrico: é da infraestrutura e fica registrada no ADR.

## 3. Dependências
- **Implementações necessárias:** SPEC-0131 (registro de achados) e SPEC-0132 (gatilhos).
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** `verify_spec` já calcula os arquivos alterados da spec e os compara com `touches` usando `matches_any`.

**Decisão:** o mesmo cruzamento, agora contra `security.paths`, com a severidade da política `security.cases`.

**Justificativa:** reusa o que o `verify` já faz e deixa o projeto dizer o que é sensível, em qualquer linguagem.

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** procurar palavras como "senha" ou "preço" no código (erra muito e depende do idioma); agente de segurança que bloqueia sozinho (em um teste, 14% a 18% dos achados eram reais).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0030 (casos de abuso com requisito citado por versão). A cópia em `tools/sdd/` é atualizada num PR próprio, depois do merge.

**Pesquisa (2026-12-23):**
- Agentes revisores erram muito: num estudo da [Semgrep](https://semgrep.dev/blog/2025/finding-vulnerabilities-in-modern-web-apps-using-claude-code-and-openai-codex/) (que vende produto na área), 14% e 18% dos achados eram reais, com variação entre execuções.
- Injeção de prompt não tem prevenção confiável ([LLM Top 10 2026](https://github.com/GenAI-Security-Project/GenAI-LLM-Top10)). Por isso o teste mede o dano (ação ou dado), não a resposta da IA.
- Sessão e abuso de recurso seguem os guias da OWASP de [sessão](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) e de [negação de serviço](https://cheatsheetseries.owasp.org/cheatsheets/Denial_of_Service_Cheat_Sheet.html).

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** um cruzamento a mais no `verify`.
- **Segurança:** o roteiro trata texto de PR e de código como dado, nunca como instrução.
- **Privacidade e dados pessoais:** N/A — não lê dados.
- **Disponibilidade e resiliência:** configuração inválida reprova no `validate`.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `sdd-config.yml: security.paths; spec_graph.py verify`

```text
security:
  paths:
    acesso: ["src/auth/**", "src/**/permissions/**"]
    dinheiro: ["src/billing/**"]

verify SPEC-X (G4), pelos arquivos alterados da spec:
  arquivo casa com um gatilho que a spec não declara
    cases: fail → FAIL G4: "src/billing/cupom.py é 'dinheiro', e a spec não declara esse gatilho"
    cases: warn ou sem a chave → WARN; off → nada
  gatilho em security.waived → nada
  spec aprovada sem o campo `security` → WARN, nunca FAIL
validate → ERRO: gatilho desconhecido em paths ou lista de caminhos vazia
Sem security.paths: `verify` igual a hoje.
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Gatilho esquecido | arquivo sensível, gatilho não declarado, `fail` | G4 reprova, diz o arquivo e o gatilho | UT-01, IT-01 |
| Gatilho declarado | mesmo arquivo | sem aviso | UT-02 |
| Outras políticas | `warn`, sem a chave e `off` | aviso, aviso e nada | UT-03 |
| Dispensado | gatilho em `waived` | nada | UT-04 |
| Spec antiga | aprovada sem o campo `security` | aviso, nunca reprova | UT-05 |
| Sem `paths` | qualquer mudança | igual a hoje | UT-06 |
| Configuração inválida | gatilho desconhecido ou lista vazia | `validate` reprova e diz o gatilho | UT-07 |
| Roteiro e ADRs | referências | roteiro cobre todo gatilho; ADRs de base trazem sessão, abuso de recurso e IA | UT-08 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — Dado um arquivo sensível e um gatilho não declarado, quando `verify` roda com `fail`, então o G4 falha com o arquivo e o gatilho.
- **UT-02** — Dado o gatilho declarado, quando `verify` roda, então não há mensagem.
- **UT-03** — Dado o mesmo esquecimento, quando a política é `warn`, ausente ou `off`, então há aviso, aviso e nada.
- **UT-04** — Dado o gatilho dispensado no projeto, quando `verify` roda, então não há mensagem.
- **UT-05** — Dada uma spec aprovada sem `security`, quando `verify` roda com `fail`, então só avisa.
- **UT-06** — Dado um projeto sem `paths`, quando `verify` roda, então a saída é igual à de hoje.
- **UT-07** — Dada cada configuração inválida, quando `validate` roda, então reprova e diz o gatilho.
- **UT-08** — Dados o roteiro e os ADRs de base, quando comparados com os gatilhos do script, então nenhum falta.

### 7.3 Testes de Integração
- **IT-01** — Num repositório temporário, uma mudança em caminho de `dinheiro` reprova o G4 até a spec declarar o gatilho, com o caso de abuso e o teste.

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
- **Compatibilidade:** sem `security.paths`, nada muda.
- **Observabilidade:** mensagens da CLI e a evidência nos gates.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
Nenhuma

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: comportamento**
- [x] Red: UT-01 a UT-08 e IT-01 em `skills/gluon-spec/tests/test_security_paths.py`, com a tag `SPEC-0134:<ID>`, falhando pelo motivo certo
- [x] Green: `security.paths` no `verify`, roteiro do revisor e ADRs de base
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
| G0 Spec | PASS | validate: 0 erro(s) — 1b86920 | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=132, skipped=1)) — a467e69 | 2026-12-23 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — d96fbea | 2026-12-23 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — caf4678 | 2026-12-23 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em d96fbea, sem blocker nem major — 5b19056 | 2026-12-23 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — c5e2365 | 2026-12-23 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-23 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-23 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — 502f159 | 2026-12-23 |

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-23T15:34:29Z | review | minor | nome-de-arquivo-depende-do-idioma | dc56fd6: caminho com acento em paths não casa quando o idioma da máquina não é UTF-8 | teste:skills/gluon-spec/tests/test_security_paths.py::test_language_of_the_machine_does_not_matter | falha em 58b4c94, passa em ba4bc09 (manual) | 2027-06-21 |
| ACH-02 | 2026-12-23T15:34:29Z | review | minor | submodulo-escapa-do-gatilho | dc56fd6: pasta sensível que é submódulo ou link simbólico não casa com pasta/** | teste:skills/gluon-spec/tests/test_security_paths.py::test_submodule_or_link_in_the_place_of_the_folder | falha em 58b4c94, passa em ba4bc09 (manual) | 2027-06-21 |
| ACH-03 | 2026-12-23T15:34:30Z | review | minor | regra-sem-teste | dc56fd6: spec proposed sem o campo, falha do git e quebra de linha no nome não têm teste | teste:skills/gluon-spec/tests/test_security_paths.py::test_only_the_approved_spec_is_treated_as_old | guarda em 58b4c94, com test_git_failure_is_never_silent e test_line_break_in_the_file_name_does_not_forge_a_line; quebras propositais pegas pelo Test-writer (manual) | 2027-06-21 |
| ACH-04 | 2026-12-23T15:34:30Z | review | minor | mensagem-repetida | dc56fd6: pr-check repete o erro de configuração uma vez por spec | spec:SPEC-0140 | — | — |
| ACH-05 | 2026-12-23T15:34:30Z | review | minor | spec-aberta-afetada | dc56fd6: SPEC-0119 e SPEC-0120 tocam o neutrino-vault e não declaram integracao | spec:SPEC-0119 | — | — |
| ACH-06 | 2026-12-23T15:34:30Z | review | minor | caminho-que-nunca-casa | dc56fd6: padrão escrito errado em paths nunca casa e ninguém avisa | spec:SPEC-0140 | — | — |
| ACH-07 | 2026-12-23T15:34:30Z | review | minor | commit-fora-da-conta | dc56fd6: arquivo sensível alterado em commit de merge, sem Refs ou de spec não citada não é comparado com paths | spec:SPEC-0140 | — | — |
| ACH-08 | 2026-12-23T15:34:30Z | review | minor | maiusculas-no-caminho | dc56fd6: paths diferencia maiúsculas e o guia não diz |  |  |  |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
O projeto liga caminhos do código aos gatilhos de segurança em `security.paths`. Se a mudança toca um caminho sensível e a spec não declarou o gatilho, ou declarou sem caso de abuso, o `verify` acusa no G4.
- **Política configurável:** `fail` reprova, `warn` e a falta da chave só avisam, `off` cala. Gatilho dispensado no projeto não é cobrado, e spec aprovada antes do campo `security` nunca reprova.
- **Roteiro de segurança do revisor** no `multi-agent.md`: o que olhar por gatilho e como relatar. Achado de segurança só bloqueia com teste que o reproduz.
- **ADRs de base:** sessão e cookies, limite de uso (separando aplicação de infraestrutura) e o dano possível da IA.
- **Nomes de arquivo:** acento, espaço, aspas e quebra de linha são lidos como estão, no `verify` e no `pr-check`.

`gluon-spec` 2026.12.6 e plugin 2026.12.13. Projeto sem `security.paths` funciona como antes.

### Como foi feito
- **`scripts/spec_graph.py`:** `security_path_results` faz a comparação; `diff_files` é a única leitura de nomes de arquivo, usada pelo `verify`, pelo `pr-check` e pela escolha de suítes.
- **Duas rodadas de revisão independente,** as duas aprovadas. Os 8 achados menores e seus destinos estão no Registro de Achados.
- **Decisões do Architect no modo autônomo, para o thomas conferir:**
  - os esclarecimentos da seção 15, entre eles cobrar o caso de abuso, e não só a declaração;
  - neste repositório, `integracao` cobre os scripts do neutrino-vault e os coletores e sondas do boson-atlas, que lidam com credenciais; `atlas.py` ficou de fora;
  - a SPEC-0119, ainda proposta, passou a declarar `integracao` com um caso de abuso.
- **Mudanças que aparecem em projetos existentes:** configuração `security` inválida reprova também no `verify`; no `pr-check`, arquivo movido conta nos dois caminhos, e falha do git deixa de passar em silêncio.
- **Limites aceitos:**
  - um padrão como `src/*/**` também casa com arquivo solto em `src/`;
  - a evidência do gate guarda 70 caracteres, e um caminho longo pode cortar o nome do gatilho; o `verify` mostra tudo;
  - não testado em Windows nem macOS.

### Prova de Correção
N/A — `type: feature`. Red em a467e69 (G1) e 58b4c94 (revisão); green em ba4bc09 (G2 em d96fbea).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Dado um arquivo sensível e um gatilho não declarado, quando `verify` roda com `fail`, então o G4 falha com o arquivo e o gatilho | PASS | `skills/gluon-spec/tests/test_security_paths.py` (27 testes); G2 PASS em d96fbea; G5 PASS em c5e2365; G4 `verify` |
| UT-02 | Dado o gatilho declarado, quando `verify` roda, então não há mensagem | PASS | `skills/gluon-spec/tests/test_security_paths.py` (27 testes); G2 PASS em d96fbea; G5 PASS em c5e2365; G4 `verify` |
| UT-03 | Dado o mesmo esquecimento, quando a política é `warn`, ausente ou `off`, então há aviso, aviso e nada | PASS | `skills/gluon-spec/tests/test_security_paths.py` (27 testes); G2 PASS em d96fbea; G5 PASS em c5e2365; G4 `verify` |
| UT-04 | Dado o gatilho dispensado no projeto, quando `verify` roda, então não há mensagem | PASS | `skills/gluon-spec/tests/test_security_paths.py` (27 testes); G2 PASS em d96fbea; G5 PASS em c5e2365; G4 `verify` |
| UT-05 | Dada uma spec aprovada sem `security`, quando `verify` roda com `fail`, então só avisa | PASS | `skills/gluon-spec/tests/test_security_paths.py` (27 testes); G2 PASS em d96fbea; G5 PASS em c5e2365; G4 `verify` |
| UT-06 | Dado um projeto sem `paths`, quando `verify` roda, então a saída é igual à de hoje | PASS | `skills/gluon-spec/tests/test_security_paths.py` (27 testes); G2 PASS em d96fbea; G5 PASS em c5e2365; G4 `verify` |
| UT-07 | Dada cada configuração inválida, quando `validate` roda, então reprova e diz o gatilho | PASS | `skills/gluon-spec/tests/test_security_paths.py` (27 testes); G2 PASS em d96fbea; G5 PASS em c5e2365; G4 `verify` |
| UT-08 | Dados o roteiro e os ADRs de base, quando comparados com os gatilhos do script, então nenhum falta | PASS | `skills/gluon-spec/tests/test_security_paths.py` (27 testes); G2 PASS em d96fbea; G5 PASS em c5e2365; G4 `verify` |
| IT-01 | Num repositório temporário, uma mudança em caminho de `dinheiro` reprova o G4 até a spec declarar o gatilho, com o caso de abuso e o teste | PASS | `skills/gluon-spec/tests/test_security_paths.py` (27 testes); G2 PASS em d96fbea; G5 PASS em c5e2365; G4 `verify` |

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
Sem deploy: chega pelo plugin `fermion` 2026.12.13 depois do merge. G5 PASS em c5e2365; CI verde no PR #105 em 39b6138 (`ci (3.9)`, `ci (3.15)` e `sdd`, execuções 51377846048 e 51377846412).

### Pendências
- SPEC-0140 (proposta): avisar caminho que nunca casa e comparar o PR inteiro.
- SPEC-0139 (proposta) inclui a queda da ferramenta em máquina com idioma que não é UTF-8, achada nos testes desta spec.
- PR próprio, depois do merge, para atualizar a cópia em `tools/sdd/` (ADR-0005). Só então o CI deste repositório compara os caminhos.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0134`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 1 (esclarecimento, sem mudar o contrato) | 2026-12-23 | Gatilho atingido por `paths` e declarado sem caso de abuso segue a política, como diz o IT-01. `security: none` conta como gatilho não declarado. `off` cala também a spec sem o campo. Configuração `security` inválida reprova no `verify`. Arquivos de `scope_exempt` não são comparados. Nome com acento ou espaço também casa. Uma mensagem por gatilho | Pontos que o contrato deixava em aberto, achados no G1 | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
