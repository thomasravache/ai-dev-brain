---
id: SPEC-0127
title: "gluon-spec: mandato e laço, o que fazer agora ou por que parar"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent: SPEC-0124
depends_on: [SPEC-0131]
consumes_contract: []
contract_version: 2
# breaking: "o que quebra para consumidores e como migrar"   # só se houver quebra; vai para o PR e pede `!` no título
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/references/**, .claude-plugin/plugin.json]
adrs: [ADR-0029]
external: []
size: M
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0127 — gluon-spec: mandato e laço, o que fazer agora ou por que parar

<!-- type: feature | fix | refactor | migration | foundation. user_facing: true quando a mudança altera uma jornada do usuário (UI ou API pública) — exige teste E2E. Substitua todos os marcadores com chaves duplas: o G0 (`spec_graph.py validate`) reprova a spec enquanto restar algum. As seções de Checklist em diante são preenchidas depois da aprovação, sem marcadores. -->

## 1. Visão Geral
A pessoa dá um **mandato** (objetivo, prazo, escopo e limites) e o agente pergunta ao script, a cada passo, o que fazer. O script responde "continue com X" ou "pare, porque Y".

## 2. Motivação & Escopo
**Motivação:** hoje a autorização para trabalhar sozinho é um texto na conversa: some quando o contexto é compactado, não tem prazo nem limite e só vale na sessão em que foi escrita.

**Objetivos (dentro do escopo):**
- Arquivo de mandato versionado, criado por `mandate start` com as palavras da pessoa.
- `mandate next`: próximo passo calculado dos arquivos, pulando spec com impedimento aberto ou 3 falhas seguidas no mesmo gate.
- `mandate status` e `mandate stop`; o `status` geral mostra o mandato ativo.
- Seção "Modo autônomo" no `SKILL.md`, com o que o mandato nunca libera.
- Regra padrão para dúvidas, configurável: onde o agente procura a resposta e em que ordem, antes de decidir (Emenda v2).

**Não-objetivos (fora do escopo):**
- Aprovar spec: o mandato só trabalha com H1 já dado (o resto é da SPEC-0128).
- Contornar permissões do agente ou da plataforma.
- Dividir um mandato entre várias sessões ao mesmo tempo.
- Limitar tokens ou dinheiro: o script não consegue medir isso em qualquer agente.

## 3. Dependências
- **Implementações necessárias:** SPEC-0131, para que o trabalho sem a pessoa por perto já nasça com as proteções.
- **Contratos consumidos:** N/A
- **Pré-requisitos externos:** N/A

## 4. Decisão Arquitetural
**Contexto:** `status` e `next` já dizem a fase e o próximo lote só pelos arquivos; o `gate` já conta 3 falhas seguidas.

**Decisão:** comando `mandate` no `spec_graph.py`, sobre as funções de `status` e `next`; estado em `docs/mandates/` (no modo privado, dentro do `spec_root`).

**Justificativa:** mantém "o estado fica nos arquivos" e "script no que é determinístico", e funciona em qualquer agente com shell.

**Desvio do padrão existente:** Nenhum

**Alternativas descartadas:** guardar o mandato na memória do agente (presa a uma ferramenta); H1 provisório (o agente faria horas de trabalho sobre um contrato que pode ser rejeitado).

**ADRs:** ADR-0001 (só biblioteca padrão, arquivo único), ADR-0005 (fluxo de mudança) e ADR-0029.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** `mandate next` responde em até 2 s neste repositório.
- **Segurança:** lista fixa do que nunca é liberado: produção, gastos, apagar dados, credenciais. Merge só com `--allow merge` e com H1, G5 e CI verdes. Não há comando para ampliar ou renovar.
- **Privacidade e dados pessoais:** N/A — nenhum dado pessoal além do nome de quem aprova, que a spec já registra.
- **Disponibilidade e resiliência:** mandato vencido ou ilegível responde "pare"; nunca "continue" na dúvida.
- **Acessibilidade (UI):** N/A — sem interface gráfica.
- **Custo:** N/A — só biblioteca padrão e ferramentas já usadas.

## 6. Artefato A — Contrato
**Interface:** `spec_graph.py mandate start | next | status | stop`

```text
mandate start --by <nome> --until <ISO 8601 com fuso> --objective "<palavras da pessoa>"
              --scope SPEC-X [SPEC-Y ...] [--rule "<regra para dúvidas>"] [--allow merge]
  grava docs/mandates/MAND-NNNN.md (id, granted_by, granted_at, until, scope, rule, allow, status)
  grava também doubt_sources, a ordem em vigor na criação; mudar a configuração depois não muda o mandato
  exit 2: sem --by, prazo passado ou acima de 24 h, spec inexistente, outro mandato ativo, autonomy inválido
sdd-config.yml
  autonomy:
    doubt_sources: [adr, padrao, pesquisa]    # padrão, na ordem de consulta; tirar `pesquisa` desliga a busca fora
  adr       o que a spec e os ADRs aceitos já dizem; sempre o primeiro, não pode sair
  padrao    o que o projeto já faz e as convenções confirmadas do atlas
  pesquisa  fontes oficiais e de mercado: 2 ou 3 opções, link e data, sem enviar dados do projeto
  sem resposta nas fontes → a opção recomendada; no empate, a mais fácil de desfazer
  --rule completa essa ordem; não libera contrariar ADR aceito (isso é impedimento do tipo decisão)
mandate next [--json]
  {"action": "continue", "kind": "spec", "mandate": "MAND-0001", "spec": "SPEC-0126", "step": "<próximo passo do status>",
   "doubts": {"sources": ["adr", "padrao", "pesquisa"], "rule": "<texto do --rule ou vazio>"}}   exit 0
  {"action": "stop", "reason": "expired | no_work | stopped | none", "detail": "..."}                          exit 3
  "skipped": [{"spec": "SPEC-0125", "why": "IMP-01 aberto"}]   nas duas respostas
  `kind` pode ganhar valores novos; quem consome segue o texto de `step`, sem depender do `kind`
mandate status    mandato ativo, tempo restante, limites e regra para dúvidas
mandate stop --by <nome>    encerra e grava o horário
Escopo com um épico inclui as filhas.
```

**Design:** N/A — sem interface

**Arquivos/módulos afetados:** ver `touches` no frontmatter.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Criar | dados válidos | arquivo gravado com o texto literal | UT-01, IT-01 |
| Criar inválido | sem `--by`, prazo ruim, escopo inexistente ou outro ativo | exit 2, nada gravado | UT-02 |
| Continuar | spec aprovada no escopo | `continue` com a spec e o passo | UT-03, IT-01, CT-01 |
| Pular | impedimento aberto ou 3 falhas | vai para outra e lista em `skipped` | UT-04, IT-01 |
| Fora do escopo | spec aprovada que não está no mandato | nunca é devolvida | UT-05 |
| Parar | vencido, encerrado, ilegível ou sem trabalho | `stop` com o motivo, exit 3 | UT-06, IT-01 |
| Lembrar | mandato ativo | `status` mostra mandato e prazo | UT-07 |
| Regra para dúvidas | sem a chave, com a chave ou com `--rule` | ordem gravada no mandato e devolvida por `next` e `status` | UT-08, CT-01 |
| Regra inválida | fonte desconhecida, repetida, sem `adr` no começo ou bloco que o leitor não entende | exit 2 e erro no `validate`, dizendo a chave ou a linha | UT-09 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A — a suíte atual da área já fixa o comportamento e continua verde.

### 7.2 Testes Unitários
- **UT-01** — Dados válidos gravam o arquivo com o objetivo palavra por palavra.
- **UT-02** — Cada entrada inválida sai com 2 e não grava nada.
- **UT-03** — Dada uma spec aprovada no escopo, quando `next` roda, então devolve a spec e o mesmo passo do `status`.
- **UT-04** — Dada uma spec com impedimento ou 3 falhas, quando `next` roda, então devolve outra e explica a pulada.
- **UT-05** — Dada uma spec fora do escopo, quando não há outro trabalho, então responde `no_work`.
- **UT-06** — Dado mandato vencido, encerrado ou com arquivo ilegível, quando `next` roda, então responde `stop`.
- **UT-07** — Dado um mandato ativo, quando `status` roda, então mostra o prazo; vencido, mostra que venceu.
- **UT-08** — Sem a chave, o mandato grava `adr, padrao, pesquisa`; com a chave, grava a ordem dela; mudar a configuração depois não muda o mandato; o `--rule` aparece junto, palavra por palavra.
- **UT-09** — Cada `autonomy` inválido sai com 2 no `start`, reprova no `validate` e diz a chave ou a linha.

### 7.3 Testes de Integração
- **IT-01** — Ciclo completo num repositório temporário: `start`, `next`, impedimento numa spec, `next` devolve outra, prazo vence, `next` para.

### 7.4 Testes de Contrato
- **CT-01** — A saída de `mandate next --json` tem as chaves e os códigos de saída do contrato (`action`, `kind`, `mandate`, `spec`, `step`, `doubts`, `reason`, `skipped`; exits 0 e 3), que a SPEC-0130 consome.

### 7.5 Testes E2E
- N/A — nenhuma jornada em `critical_journeys`; o fluxo é coberto pelos testes de integração.

### 7.6 Outros
- N/A

**Dublês e dados de teste:** repositório git temporário por teste, com relógio injetado onde há prazo.

**Ambiente de execução:** local e CI (Python 3.9 e a estável mais recente).

## 8. Plano de Rollout
- **Estratégia:** direto, pelo plugin; o comportamento novo só vale quando a chave ou o mandato existe.
- **Dados/schema:** N/A — só arquivos Markdown e YAML novos ou chaves opcionais.
- **Compatibilidade:** comando novo; sem mandato, `status` e `next` não mudam.
- **Observabilidade:** o arquivo do mandato e o `skipped` de cada resposta.
- **Rollback:** reverter o merge; as chaves e os arquivos novos são ignorados pela versão anterior.
- **Etapas de migração/coexistência:** N/A

## 9. Questões em Aberto
- [x] Prazo máximo de 24 h por mandato? — Sim; em viagem longa, um novo mandato por dia pelo celular (thomas, 2026-12-23)
- [x] O mandato fica versionado no repositório, visível para o time? — Sim, é a prova da autorização; no modo privado fica no `spec_root` (thomas, 2026-12-23)

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
**Fase 1: comportamento**
- [x] Red: UT-01 a UT-09, IT-01 e CT-01, com a tag `SPEC-0127:<ID>`, falhando pelo motivo certo
- [x] Green: `mandate start`, `next`, `status` e `stop`, e a seção "Modo autônomo" no `SKILL.md`
- [x] Green: documentação da skill e modelo do `sdd-config` (o CHANGELOG sai no PR de versão)

**Fase final: integração e documentação**
- [x] Validar: lint, suíte e arquitetura (G2/G3)
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Relatório de Entrega (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — 367ade9 | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=205, skipped=1)) — 82ddb9b | 2026-12-23 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 3b1b3a4 | 2026-12-23 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — d5a7fdb | 2026-12-23 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em 3b1b3a4, depois de CHANGES_REQUESTED em 6412008; 11 achados com proteção; depois dele, só os ajustes que ele sugeriu no SKILL.md e nos testes (064e23d, 8141642) — 81a5a86 | 2026-12-23 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 5f67079 | 2026-12-23 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-23 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-23 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — fcf06bc | 2026-12-23 |

### Histórico de reprovações
- G4 FAIL 2026-12-23 — Reviewer independente: CHANGES_REQUESTED em 6412008, 3 majors e 3 minors registrados (ACH-01 a ACH-06) — 6412008
- G4 PASS 2026-12-23 — depois de 1 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## Registro de Achados
<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->
| ID | Data | Origem | Severidade | Classe | Achado | Destino | Prova | Revisar em |
|---|---|---|---|---|---|---|---|---|
| ACH-01 | 2026-12-23T21:34:21Z | review | major | h1-aceito-sem-prova | 6412008: spec com conflito de merge, campo repetido ou approved_by nulo passa como aprovada em mandate next | teste:skills/gluon-spec/tests/test_mandate.py::test_an_approval_that_is_not_intact_is_not_h1 | falhou em 2f45cfb, antes da correção; passa em e784e3b (manual) | 2027-06-21 |
| ACH-02 | 2026-12-23T21:34:21Z | review | major | laco-sem-avanco | 6412008: next devolve para sempre passo que o agente não pode fazer (merge não liberado, CI, H2 automático com pergunta, questão em aberto) e esconde o resto do escopo | teste:skills/gluon-spec/tests/test_mandate.py::test_the_automatic_h2_is_a_command_and_not_a_question | falhou em 2f45cfb, antes da correção; passa em e784e3b (manual) | 2027-06-21 |
| ACH-03 | 2026-12-23T21:34:22Z | review | major | parada-que-nao-para | 6412008: mandate stop diz encerrado, mas o mandato segue ativo em outra worktree; start não vê mandato ativo em outra | teste:skills/gluon-spec/tests/test_mandate.py::test_stop_ends_the_mandate_everywhere | falhou em 2f45cfb, antes da correção; passa em e784e3b (manual) | 2027-06-21 |
| ACH-04 | 2026-12-23T21:34:22Z | review | minor | texto-imita-campo | 6412008: objetivo ou regra com quebra de linha ou ANSI imita linha verdadeira em mandate status | teste:skills/gluon-spec/tests/test_mandate.py::test_words_of_the_person_never_look_like_a_field | falhou em 2f45cfb, antes da correção; passa em e784e3b (manual) | 2027-06-21 |
| ACH-05 | 2026-12-23T21:34:22Z | review | minor | erro-sem-tratamento | 6412008: start dá traceback quando docs/mandates é arquivo ou pasta sem permissão | teste:skills/gluon-spec/tests/test_mandate.py::test_a_folder_without_permission_is_explained | falhou em 2f45cfb, antes da correção; passa em e784e3b (manual) | 2027-06-21 |
| ACH-06 | 2026-12-23T21:34:22Z | review | minor | regra-sem-teste | 6412008: dez quebras propositais passam: approved_at, H2 sem G5 PASS, impedimento do épico, PASS depois de 3 FAILs, campo repetido, isenção ampla, stop de vários, --by não imprimível, numeração e ciclo | teste:skills/gluon-spec/tests/test_mandate.py::test_a_cycle_out_of_scope_stops | falha com a regra quebrada de propósito numa cópia; passa em 2f45cfb (manual) | 2027-06-21 |
| ACH-07 | 2026-12-23T21:49:06Z | review | minor | guia-com-brecha | e784e3b, por leitura: o SKILL.md deixa o agente resolver sozinho impedimento que espera a pessoa, e o passo repetido vira laço de novo | teste:skills/gluon-spec/tests/test_mandate.py::test_the_skill_says_when_an_impediment_is_solved | falhou em bdbcc77, antes da correção; passa em d1d1810 (manual) | 2027-06-21 |
| ACH-08 | 2026-12-23T21:49:07Z | review | minor | parada-que-nao-para | e784e3b, por leitura: stop ignora em silêncio worktree que não consegue confirmar: caminho com quebra de linha, .git quebrado, git worktree list que falha, disco desmontado | teste:skills/gluon-spec/tests/test_mandate.py::test_stop_tells_which_worktree_it_could_not_check | falhou em bdbcc77, antes da correção; passa em d1d1810 (manual) | 2027-06-21 |
| ACH-09 | 2026-12-23T21:49:07Z | review | minor | erro-sem-tratamento | e784e3b, por leitura: erro de sistema fora de pasta inexistente ou sem permissão derruba o stop antes de encerrar qualquer mandato | teste:skills/gluon-spec/tests/test_mandate.py::test_stop_tells_which_worktree_it_could_not_check | falhou em bdbcc77, antes da correção; passa em d1d1810 (casos de laço de links) (manual) | 2027-06-21 |
| ACH-10 | 2026-12-23T22:03:54Z | review | minor | regra-sem-teste | e784e3b: quebras propositais que passam: outro repositório no lugar de uma worktree, PASS só na tabela depois de 3 FAILs, pasta e raiz sem permissão, motivo sem escape e campo repetido entre aspas | teste:skills/gluon-spec/tests/test_mandate.py::test_another_repository_in_place_of_a_worktree_is_left_alone | falha com a regra quebrada de propósito numa cópia, como as outras cinco guardas do mesmo commit; passa em 4b91e4d (manual) | 2027-06-21 |
| ACH-11 | 2026-12-23T22:21:42Z | review | minor | regra-sem-teste | 3b1b3a4: passam sem a comparação com --show-toplevel e sem o aviso de caminho com quebra de linha no git sem -z | teste:skills/gluon-spec/tests/test_mandate.py::test_a_folder_inside_the_main_checkout_is_not_a_worktree | falha sem a comparação numa cópia, e test_an_older_git_without_z falha sem o aviso; passam em 8141642 (manual) | 2027-06-21 |

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
A autorização para o agente trabalhar sem a pessoa por perto vira um arquivo, o mandato, com as palavras dela, prazo de até 24 h, escopo e limites. A cada passo, o agente pergunta ao script o que fazer agora ou por que parar.

- **`mandate start`, `next`, `status` e `stop`:** `next` devolve a spec e o passo, ou o motivo da parada, também em JSON, e lista as specs puladas com o porquê.
- **Só anda spec com aprovação íntegra e dentro do escopo.** Produção, gastos, apagar dados e credenciais nunca entram; merge, só se liberado no mandato.
- **`stop` vale para todas as worktrees do repositório** e avisa quando não consegue conferir alguma.
- **Regra para dúvidas** em `autonomy.doubt_sources`: ADR, padrão do projeto e pesquisa, nessa ordem por padrão, gravada no mandato.
- **Seção "Modo autônomo" no `SKILL.md`,** com o que fazer num passo impossível ou numa ação recusada pela plataforma: registrar, seguir com o resto e pôr no relatório.

Sem mandato e sem a chave, tudo funciona como antes. Este PR não sobe versão: ela sai no próximo PR de versão.

### Como foi feito
- **`scripts/spec_graph.py`:** comando `mandate` sobre as funções de `status` e `next`; o relógio é a função `now()`, sem opção para mudá-lo. O `resolve` de um impedimento `falha` grava a linha RETOMADA no histórico.
- **Revisão independente:** a primeira pediu mudanças (3 majors); a segunda aprovou, e uma conferência final cobriu a última correção. Os 11 achados e as suas proteções estão no Registro de Achados.
- **Decisões do Architect no modo autônomo, para o thomas conferir:** os esclarecimentos (a) a (t) da seção 15; o (u) foi confirmado pelo thomas. Os de maior efeito: o escopo é congelado na criação (g) e o `stop` encerra em todas as worktrees (q).
- **Limites aceitos:**
  - o script não sabe quem rodou o `start` nem percebe edição à mão bem-feita; a prova é o histórico do git;
  - o `stop` não alcança outros clones e não faz commit sozinho; ele pede o commit no fim;
  - `start` recusa se houver worktree que não dá para conferir;
  - o script não percebe passo repetido: a regra está no `SKILL.md`.

### Prova de Correção
N/A — `type: feature`. Red em 10b2997, 5dc6467 e 82ddb9b (G1), 2f45cfb e bdbcc77 (revisões); green em 6412008, e784e3b e d1d1810 (G2 em 3b1b3a4).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Dados válidos gravam o arquivo com o objetivo palavra por palavra | PASS | `skills/gluon-spec/tests/test_mandate.py` (90 testes); G2 PASS em 3b1b3a4; G5 PASS em 5f67079; G4 `verify` |
| UT-02 | Cada entrada inválida sai com 2 e não grava nada | PASS | `skills/gluon-spec/tests/test_mandate.py` (90 testes); G2 PASS em 3b1b3a4; G5 PASS em 5f67079; G4 `verify` |
| UT-03 | Dada uma spec aprovada no escopo, quando `next` roda, então devolve a spec e o mesmo passo do `status` | PASS | `skills/gluon-spec/tests/test_mandate.py` (90 testes); G2 PASS em 3b1b3a4; G5 PASS em 5f67079; G4 `verify` |
| UT-04 | Dada uma spec com impedimento ou 3 falhas, quando `next` roda, então devolve outra e explica a pulada | PASS | `skills/gluon-spec/tests/test_mandate.py` (90 testes); G2 PASS em 3b1b3a4; G5 PASS em 5f67079; G4 `verify` |
| UT-05 | Dada uma spec fora do escopo, quando não há outro trabalho, então responde `no_work` | PASS | `skills/gluon-spec/tests/test_mandate.py` (90 testes); G2 PASS em 3b1b3a4; G5 PASS em 5f67079; G4 `verify` |
| UT-06 | Dado mandato vencido, encerrado ou com arquivo ilegível, quando `next` roda, então responde `stop` | PASS | `skills/gluon-spec/tests/test_mandate.py` (90 testes); G2 PASS em 3b1b3a4; G5 PASS em 5f67079; G4 `verify` |
| UT-07 | Dado um mandato ativo, quando `status` roda, então mostra o prazo; vencido, mostra que venceu | PASS | `skills/gluon-spec/tests/test_mandate.py` (90 testes); G2 PASS em 3b1b3a4; G5 PASS em 5f67079; G4 `verify` |
| UT-08 | Sem a chave, o mandato grava `adr, padrao, pesquisa`; com a chave, grava a ordem dela; mudar a configuração depois não muda o mandato; o `--rule` aparece junto, palavra por palavra | PASS | `skills/gluon-spec/tests/test_mandate.py` (90 testes); G2 PASS em 3b1b3a4; G5 PASS em 5f67079; G4 `verify` |
| UT-09 | Cada `autonomy` inválido sai com 2 no `start`, reprova no `validate` e diz a chave ou a linha | PASS | `skills/gluon-spec/tests/test_mandate.py` (90 testes); G2 PASS em 3b1b3a4; G5 PASS em 5f67079; G4 `verify` |
| IT-01 | Ciclo completo num repositório temporário: `start`, `next`, impedimento numa spec, `next` devolve outra, prazo vence, `next` para | PASS | `skills/gluon-spec/tests/test_mandate.py` (90 testes); G2 PASS em 3b1b3a4; G5 PASS em 5f67079; G4 `verify` |
| CT-01 | A saída de `mandate next --json` tem as chaves e os códigos de saída do contrato (`action`, `kind`, `mandate`, `spec`, `step`, `doubts`, `reason`, `skipped`; exits 0 e 3), que a SPEC-0130 consome | PASS | `skills/gluon-spec/tests/test_mandate.py` (90 testes); G2 PASS em 3b1b3a4; G5 PASS em 5f67079; G4 `verify` |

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
Sem deploy: chega pelo plugin `fermion` no próximo PR de versão, depois do merge. G5 PASS em 5f67079; CI verde no PR #108 em 700736a (`ci (3.9)`, `ci (3.15)` e `sdd`, execuções 51455112593 e 51455112472).

### Pendências
- SPEC-0128, SPEC-0129, SPEC-0137 e SPEC-0130 (aprovadas) completam o modo autônomo.
- Na SPEC-0137, propor por emenda um ensaio de permissões no começo do mandato (combinado com o thomas em 2026-12-23).

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0127`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 2 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (a) Mandato ilegível, ou editado à mão para passar de 24 h: `next` responde `stop` com `reason: none` e o arquivo em `detail`; `start` recusa com 2 enquanto ele existir. Mandato vencido não impede um novo. (b) `next` devolve primeiro a spec em andamento, depois a ordem do `next` geral. Spec do escopo sem H1, ou cujo próximo passo é da pessoa (H1, H2 sem política automática), vai para `skipped` com o motivo. (c) `mandate status` sem mandato sai com 0 e diz que não há; `mandate stop` sem mandato ativo sai com 2. (d) `docs/mandates/**` não conta como arquivo fora do `touches`. (e) Não há opção nem variável de ambiente para mudar o relógio; os testes trocam a função no código. (f) O CHANGELOG e a versão saem no PR de versão (SPEC-0125). | Casos que o contrato deixava em aberto; na dúvida, parar | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (g) As filhas do épico são gravadas no mandato quando ele é criado; filha criada ou ligada ao épico depois não entra. (h) Três falhas seguidas no mesmo gate pulam a spec até a pessoa resolver o impedimento `falha`; a resolução libera nova tentativa, e a contagem recomeça dali. (i) Épico com todas as filhas entregues não é trabalho do mandato: `no_work`. (j) Spec do escopo que mexe nos mesmos arquivos de outra em andamento vai para `skipped` com o motivo. (k) Arquivo de mandato com campo faltando, valor desconhecido, `granted_at` no futuro ou conflito de merge conta como ilegível; dois mandatos ativos também param. No instante exato do prazo, o mandato já venceu. | Casos achados ao escrever os testes; (g) segue o ADR-0029: nada amplia o mandato | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (l) Duas specs em andamento que mexem nos mesmos arquivos: se as duas estão no escopo, segue a de menor ID e a outra é pulada; se uma é de fora, a do escopo é pulada. (m) Ao resolver um impedimento `falha`, o `resolve` acrescenta uma linha ao Histórico de reprovações, para a ordem ficar gravada; `falha` resolvido antes desta versão, sem a linha, continua pulando a spec. | (l) sem isso as duas seriam puladas e o mandato pararia; (m) o histórico só guarda o dia, e falhar, resolver e falhar de novo cabe no mesmo dia | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (n) H1 só vale com prova íntegra: spec com marcador de conflito, com `status`, `approved_by` ou `approved_at` repetido, ou com valor vazio, `null` ou `~`, vai para `skipped`. (o) Spec com questão em aberto vai para `skipped`: a resposta é da pessoa. Com H2 automático e G5 PASS, o `step` é o comando que registra o H2, e não a pergunta. (p) Passo que depende de merge não liberado, CI, acesso ou resposta da pessoa, ou passo repetido sem avanço: o agente registra um impedimento e chama `next` de novo, que segue para outra spec. A regra fica no `SKILL.md`. (q) `stop` encerra os mandatos ativos de todas as worktrees do repositório e lista cada uma; se não conseguir encerrar algum, diz qual e sai com 1. `start` recusa com 2 se houver mandato ativo ou ilegível em outra worktree. `next` lê só a worktree atual. (r) Texto da pessoa sai entre aspas e escapado na saída para leitura. Pasta de mandatos que não dá para gravar: exit 2 com o motivo. | ACH-01 a ACH-06 da revisão | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (s) O `stop` só deixa de lado a worktree que não existe mais e que o git marca para limpeza. Qualquer outra que ele não consiga conferir (git que falha, pasta ausente e bloqueada, erro de disco) aparece na saída, com exit 1, e as demais são encerradas. No fim, ele pede o commit em cada pasta que mudou. (t) O agente só usa `resolve` quando a causa sumiu de fato, como CI que terminou ou acesso que voltou. Impedimento que espera a pessoa (merge, resposta, decisão, `falha`) fecha só com a resposta dela. | ACH-07 a ACH-09, achados por leitura na segunda revisão | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 (esclarecimento, sem mudar o contrato) | 2026-12-23 | (u) Ação recusada pela ferramenta ou pela plataforma, no meio de um mandato: o agente não tenta por outro caminho e não para para perguntar. Registra o impedimento com o que foi recusado e o motivo, faz tudo o que não depende daquilo, segue com `mandate next` e põe o pedido no relatório. | Aconteceu na segunda revisão desta spec: o agente terminou a resposta com uma pergunta, embora houvesse trabalho a fazer. Cobrado pelo thomas | nenhuma | thomas, 2026-12-23 |
| 2 (limites escritos, sem mudar o contrato) | 2026-12-23 | O script não sabe quem rodou o `start` nem percebe edição à mão bem-feita: a prova é o histórico do git. Spec em andamento com dependência não entregue segue oferecida, por causa de branches empilhadas. Filha aprovada de épico cancelado segue oferecida. Apagar o último mandato reutiliza o número. Ciclo entre specs fora do escopo para o mandato. O `start` também recusa quando há worktree que não dá para conferir. Com `--separate-git-dir`, `start` e `stop` precisam rodar no checkout principal. Disco desmontado sem `git worktree lock`, ou pasta movida sem `git worktree move`, parece worktree apagada e fica de fora. Outros clones não são alcançados. | Minors da revisão sem dano real | nenhuma | decidido pelo Architect no modo autônomo, para o thomas conferir |
| 2 | 2026-12-23 | Regra padrão para dúvidas: `autonomy.doubt_sources` (ADR, padrão do projeto, pesquisa), gravada no mandato e devolvida em `doubts` por `mandate next`. UT-08 e UT-09 novos | O `--rule` era opcional e sem valor padrão: sem ele, o agente não tinha ordem a seguir. Pedido do thomas | SPEC-0129, SPEC-0130 | thomas, 2026-12-23 |
