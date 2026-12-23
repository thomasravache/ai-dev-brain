---
id: SPEC-0123
title: "Fermion: o que é o conjunto e seus princípios, com agnóstico em primeiro"
tier: lite
type: feature
user_facing: false
status: implemented
created: 2026-12-23
parent:
depends_on: []
consumes_contract: []
touches: [README.md, AGENTS.md, .claude-plugin/plugin.json, .claude-plugin/marketplace.json, skills/gluon-spec/SKILL.md, skills/gluon-spec/CHANGELOG.md, skills/gluon-spec/scripts/spec_graph.py, tests/plugin/**, skills/gluon-spec/tests/test_delivery_verify2.py]
adrs: []
external: []
size: S
approved_by: thomas
approved_at: 2026-12-23
---

# SPEC-0123 — Fermion: o que é o conjunto e seus princípios, com agnóstico em primeiro

<!-- Tier lite: bug fix ou mudança pequena, um módulo, sem mudança de contrato público, tamanho S. type: fix | feature | refactor. user_facing: true se o defeito aparece numa jornada do usuário (o teste de regressão deveria ser E2E). Se qualquer condição falhar, use o tier full. Substitua todos os marcadores com chaves duplas. -->

## 1. Problema
Cada skill diz no próprio `SKILL.md` que é agnóstica, mas nada diz o que é o conjunto nem quais princípios valem para todas:
- **`README.md`:** abre com "Skills e materiais de apoio" e só cita o Fermion no meio de um parágrafo sobre nomes. A descrição de uma skill na tabela chega a 900 caracteres. A seção de instalação fala em "três skills", e são quatro.
- **`plugin.json`:** descreve o conjunto "como skills do Claude Code", o contrário de agnóstico.
- **`marketplace.json`:** não cita a `neutrino-vault`.
- **`AGENTS.md`:** é o que qualquer agente lê ao mudar este repositório, e não cita princípio nenhum.
- **`gluon-spec`:** é agnóstica na introdução, mas isso não está entre os mandatos inegociáveis.

**Impacto:** quem chega (pessoa ou agente) não entende o conjunto. Em 2026-12-23, o primeiro desenho do modo autônomo dependia de recursos do Claude Code e do Linux, e só a revisão do thomas pegou.

## 2. Causa Raiz
O README cresceu por entrega, uma spec por vez, sem um lugar para a identidade do conjunto. Nada confere se as listas de skills do README, do `plugin.json` e do `marketplace.json` batem com a pasta `skills/`, então a `neutrino-vault` entrou sem atualizar todas.

## 3. Mudança Proposta
**1. `README.md`: seção nova `## O que é o Fermion`,** logo depois do título e antes de `## Skills`, com este texto (princípios confirmados pelo thomas em 2026-12-23):

> **Fermion** é um conjunto de skills que dá a qualquer agente de IA processo, memória, contexto e segurança para desenvolver software. Funciona com o agente, a stack, o provedor e o sistema que você já usa.
>
> 1. **Agnóstico:** o núcleo é Markdown e scripts Python só com a biblioteca padrão. Recurso de uma ferramenta específica entra só como adaptador opcional.
> 2. **A pessoa decide:** o agente propõe e executa; aprovação e produção são humanas.
> 3. **O estado fica nos arquivos,** não na conversa.
> 4. **Evidência acima de afirmação:** teste antes do código e prova em cada gate.
> 5. **Script no que é determinístico,** agente no que exige julgamento.
> 6. **Segredo nunca passa pelo agente.**

**2. `README.md`: leitura mais curta.**
- A tabela de skills fica com uma frase por skill, de até 200 caracteres, com o link para o `SKILL.md` e o nome antigo onde houver. O detalhe já está em cada `SKILL.md`.
- "Próximos passos e nomes" vira `## Nomes e histórico` e vai para o fim do arquivo, com o mesmo conteúdo, a nota de compatibilidade inteira e a `neutrino-vault` na tabela de nomes (o neutrino atravessa a matéria quase sem interagir, como o segredo atravessa o agente sem ser visto).
- "traz as três skills" vira "traz as skills da tabela acima", sem número que envelheça.
- A instalação diz que o plugin do Claude Code é um adaptador e que as skills funcionam sem ele.

**3. `plugin.json` e `marketplace.json`:** as descrições citam as quatro skills e não prendem o conjunto a uma ferramenta. O `plugin.json` sobe a `version`, porque `skills/**` muda (SPEC-0056).

**4. `AGENTS.md`:** seção `## Princípios do Fermion`, fora do bloco `sdd:start`/`sdd:end` (que o `vendor` regrava), com os seis princípios e a regra: mudança que fere um deles precisa de ADR aprovado.

**5. `gluon-spec`:** "Agnostic by design" vira o **mandato 0** do `SKILL.md`, em inglês como os outros: o núcleo do processo nunca exige uma stack, um agente, um provedor ou um sistema operacional; integração específica é adaptador opcional, e sem ele o processo continua funcionando. É o 0, e não o 1, porque o ADR-0024 e a SPEC-0011 citam os mandatos 8 e 5 pelo número. `SDD_TOOL_VERSION` sobe, com a seção no CHANGELOG. A cópia em `tools/sdd/` fica para um PR próprio, depois do merge (ADR-0005; Emenda 1).

**Não muda:** comportamento de script ou comando, nomes, instalação, os mandatos 1 a 10, o `agents-snippet.md` (vai para projetos de terceiros, e os princípios são deste repositório) e o nome do repositório.

**Padrão seguido:** testes de documentação e manifesto em `tests/plugin/` (SPEC-0053, SPEC-0055, SPEC-0056) e uma seção de CHANGELOG por versão (ADR-0005).

**Rollback:** reverter o commit de merge.

**Outras ocorrências:** Nenhuma. O modo autônomo terá épico próprio, que cita o princípio 1.

## 4. Plano de Testes (TDD)
- Caracterização: N/A — a nota de compatibilidade do README já é coberta por `tests/plugin/test_old_technical_names.py`, que tem de continuar verde.
- **UT-01** — Dado o `README.md`, quando é lido, então `## O que é o Fermion` é a primeira seção, vem antes de `## Skills` e lista os seis princípios na ordem da §3, com "Agnóstico" em primeiro; `## Nomes e histórico` é a última seção.
- **UT-02** — Dadas as pastas de `skills/` que têm `SKILL.md`, quando comparadas com a tabela de skills do README, a descrição do `plugin.json` e a do plugin no `marketplace.json`, então os três citam exatamente essas skills; com uma skill a mais ou a menos numa fonte de exemplo, a checagem acusa a fonte e a skill.
- **UT-03** — Dada a tabela de skills do README, quando cada linha é lida, então a descrição tem até 200 caracteres e o link aponta para um `SKILL.md` que existe.
- **UT-04** — Dadas as descrições do `plugin.json` e do `marketplace.json` e a seção do Fermion no README, quando são lidas, então nenhuma descreve o conjunto como sendo de uma ferramenta específica (ex.: "skills do Claude Code").
- **UT-05** — Dado o `AGENTS.md`, quando é lido, então `## Princípios do Fermion` fica fora do bloco `sdd:start`/`sdd:end` e lista os mesmos seis princípios do README, na mesma ordem.
- **UT-06** — Dado o `SKILL.md` da `gluon-spec`, quando a lista de mandatos é lida, então o 0 é o agnóstico e os de 1 a 10 mantêm número e título.
- Integração/E2E: N/A — só documentação e manifestos; a instalação do plugin já é coberta pelo teste da SPEC-0053.

## 5. Questões em Aberto
- [x] Os seis princípios representam o que é o Fermion? — Sim (thomas, 2026-12-23)

## 6. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado".

## 7. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. -->
- [x] Red: UT-01 a UT-06 em `tests/plugin/test_fermion_identity.py` com a tag `SPEC-0123:<ID>`, falhando pelo motivo certo
- [x] Green: README, `AGENTS.md`, `plugin.json`, `marketplace.json`, mandato 0 e versão da `gluon-spec`
- [x] Validar: suíte completa + lint + arquitetura (G2/G3)
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Relatório de Entrega (G7)

## 8. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência. -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — fe27567 | 2026-12-23 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=11)) — 5dfe651 | 2026-12-23 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 8d4a995 | 2026-12-23 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — b950771 | 2026-12-23 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: Reviewer independente: APPROVED em 8d4a995, sem blocker, major ou minor em aberto; achados anteriores resolvidos em 8ad8394 e eb2fc45 — 1c7f4f9 | 2026-12-23 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — cde96a4 | 2026-12-23 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-23 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-23 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — 9299dc3 | 2026-12-23 |

### Histórico de reprovações
- G2 FAIL 2026-12-23 — test exit 1 (FAILED (failures=1, skipped=1)); lint exit 0 (All checks passed!) — 49500e5
- G2 PASS 2026-12-23 — depois de 1 reprovação(ões)

## 9. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|
| IMP-01 | 2026-12-23 | G2 | spec | O teste SPEC-0105:IT-02 (skills/gluon-spec/tests/test_delivery_verify2.py) exige que a versão atual do CHANGELOG cite a SPEC-0105, então reprova qualquer versão nova da gluon-spec; o arquivo está fora de touches | G2 completo em 49500e5 e suíte da gluon-spec isolada: 280 testes, só este falha | thomas (emenda) | Emenda 2 — teste SPEC-0105:IT-02 confere a versão que trouxe a SPEC-0105 | 2026-12-23 |

## 10. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Para status implemented o validate exige tudo preenchido, todo teste do plano com PASS + evidência e a Definição de Pronto marcada. -->

### O que foi entregue
Quem abre o repositório entende em uma tela o que é o Fermion e quais são os seis princípios, com "Agnóstico" em primeiro:
- **`README.md`:** primeira seção `O que é o Fermion`, tabela curta de skills, o plugin descrito como adaptador e `Nomes e histórico` no fim.
- **`AGENTS.md`:** os mesmos princípios, e a regra de que mudança que fere um deles precisa de ADR aprovado.
- **`gluon-spec` 2026.12.1:** mandato 0, "Agnostic by design".
- **`plugin.json` (2026.12.8) e `marketplace.json`:** as quatro skills, com descrição que não prende a uma ferramenta.

### Como foi feito
- O mandato agnóstico é o 0, e não o 1, porque o ADR-0024 e a SPEC-0011 citam os outros pelo número.
- **Textos atualizados além do pedido, em `Nomes e histórico`:** as specs 0030, 0046, 0047, 0048, 0056 e 0057 aparecem como entregues, a frase sobre a marca e sobre as skills renomeadas foi ajustada, e o domínio passou para "no futuro". Este último diverge da SPEC-0031, linha 44; falta o thomas confirmar o estado do domínio.
- **Emendas:** a 1 tirou a cópia em `tools/sdd/` desta spec (ADR-0005); a 2 incluiu o teste SPEC-0105:IT-02, que reprovava qualquer versão nova da gluon-spec (IMP-01).
- **Achados da revisão corrigidos com teste:** a checagem de "conjunto preso a uma ferramenta" passou a pegar outras preposições (8ad8394). Limite aceito: é uma lista de frases, então não pega todas.

### Prova de Correção
N/A — `type: feature`. Red em 5dfe651 (G1, 11 falhas), green em 8d4a995 (G2).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | `## O que é o Fermion` é a primeira seção do README, com os seis princípios e "Agnóstico" em primeiro; `## Nomes e histórico` é a última | PASS | `tests/plugin/test_fermion_identity.py`; G2 PASS em 8d4a995; G5 PASS em cde96a4; G4 `verify` |
| UT-02 | README, `plugin.json` e `marketplace.json` citam exatamente as skills que existem | PASS | `tests/plugin/test_fermion_identity.py`; G2 PASS em 8d4a995; G5 PASS em cde96a4; G4 `verify` |
| UT-03 | cada linha da tabela de skills tem até 200 caracteres e link para um `SKILL.md` que existe | PASS | `tests/plugin/test_fermion_identity.py`; G2 PASS em 8d4a995; G5 PASS em cde96a4; G4 `verify` |
| UT-04 | nenhuma descrição prende o conjunto a uma ferramenta | PASS | `tests/plugin/test_fermion_identity.py`; G2 PASS em 8d4a995; G5 PASS em cde96a4; G4 `verify` |
| UT-05 | `AGENTS.md` lista os mesmos princípios, na mesma ordem, fora do bloco `sdd` | PASS | `tests/plugin/test_fermion_identity.py`; G2 PASS em 8d4a995; G5 PASS em cde96a4; G4 `verify` |
| UT-06 | a gluon-spec tem o mandato 0, agnóstico; os de 1 a 10 mantêm número e título | PASS | `tests/plugin/test_fermion_identity.py`; G2 PASS em 8d4a995; G5 PASS em cde96a4; G4 `verify` |

### Definição de Pronto
- [x] Teste de regressão falhou antes e passa depois da correção
- [x] Suíte completa, arquitetura e CI verdes (G2, G3, G5)
- [x] Review independente sem achados blocker/major (G4)
- [x] Padrão existente mantido
- [x] Disponível no ambiente-alvo via pipeline (G6)
- [x] Documentação/CHANGELOG atualizados quando aplicável (G7)
- [x] Outras ocorrências registradas como novas specs (ou nenhuma)

### Deploy
Sem deploy: chega pelo plugin `fermion` 2026.12.8 depois do merge. G5 PASS em cde96a4; CI verde no PR #100 em 8ea7267 (`ci (3.9)`, `ci (3.15)` e `sdd`, execução 51268458986).

### Pendências
- PR próprio, depois do merge, para atualizar a cópia em `tools/sdd/` (ADR-0005).
- Estado do domínio `fermion-lab`: resposta do thomas.

## 11. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda, aprovada pelo humano. -->
| Versão | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 1 (sem mudança de contrato público) | 2026-12-23 | A cópia em `tools/sdd/` sai desta spec (§3 item 5, `touches` e checklist) e vai num PR próprio, depois do merge | Erro da spec: o ADR-0005 ("Cópia julgadora") proíbe atualizar a cópia no PR que muda o script | Nenhuma | thomas (2026-12-23, no chat) |
| 2 (sem mudança de contrato público) | 2026-12-23 | `touches` inclui `skills/gluon-spec/tests/test_delivery_verify2.py`: o teste SPEC-0105:IT-02 passa a conferir a versão do CHANGELOG que trouxe a SPEC-0105, e não a mais nova | IMP-01: o teste reprovava qualquer versão nova da gluon-spec | SPEC-0105 (implemented; a proteção não muda) | thomas (2026-12-23, no chat) |
