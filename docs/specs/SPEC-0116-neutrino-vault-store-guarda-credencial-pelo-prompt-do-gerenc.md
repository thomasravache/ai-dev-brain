---
id: SPEC-0116
title: "neutrino-vault: store guarda credencial pelo prompt do gerenciador"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-01
parent: SPEC-0114
depends_on: [SPEC-0115]
consumes_contract: []
contract_version: 1
touches: [skills/neutrino-vault/scripts/vault.py, skills/neutrino-vault/SKILL.md, skills/neutrino-vault/references/adapters.md, skills/neutrino-vault/CHANGELOG.md, skills/neutrino-vault/tests/test_store.py, skills/neutrino-vault/tests/test_store_cli.py, skills/neutrino-vault/tests/fakes.py, .claude-plugin/plugin.json, README.md]
adrs: [ADR-0028]
external: []
size: M
approved_by: thomas
approved_at: 2026-12-03
---

# SPEC-0116 — neutrino-vault: store guarda credencial pelo prompt do gerenciador

<!-- user_facing: false — CLI de uso do agente. -->

## 1. Visão Geral
`vault.py store` guarda uma credencial no cofre da pessoa:
- o agente passa só o que não é segredo: título, grupo, usuário, URL e notas;
- o valor é digitado pela pessoa no prompt escondido do gerenciador (`--prompt`) ou gerado pelo próprio gerenciador (`--generate`);
- o comando só roda num terminal interativo e, no fim, imprime a referência `keepass://<grupo>/<título>` para a photon-brain.

## 2. Motivação & Escopo
**Motivação:** o pedido "guarda essas credenciais pra mim" precisa de um jeito de levar o valor ao cofre sem passar pelo agente (ADR-0028).

**Objetivos (dentro do escopo):**
- **O comando `store`:**
  - validação dos campos;
  - recusa de texto com cara de segredo;
  - exigência de TTY;
  - execução pelo `run_adapter` com a operação `add`;
  - saída em texto e `--json`.
- **Detector de segredo** do `vault.py`, copiado das regras da photon-brain (`TOKEN_RE_SECRET`, `SECRET_LABEL_RE`, `SECRET_PIN_RE`) sem import entre skills, mais blocos PEM (`-----BEGIN`).
- **Documentação:** o `store` no `SKILL.md`, e o mapeamento das opções do `add` do `keepassxc` em `references/adapters.md`.

**Não-objetivos (fora do escopo):**
- Criar grupo no cofre ou editar ou apagar entrada.
- Guardar anexo.
- Guardar mais de uma entrada por chamada: o agente chama o `store` uma vez por credencial.
- Gerenciadores além do `keepassxc`.

## 3. Dependências
- **Implementações necessárias:** SPEC-0115, que entrega a configuração, `ADAPTERS` e `run_adapter`.
- **Contratos consumidos:** N/A.
- **Pré-requisitos externos:** o `keepassxc-cli` 2.7 ou mais novo, só no uso real. Os testes usam a CLI falsa.

## 4. Decisão Arquitetural
**Contexto:** a SPEC-0115 deixa `run_adapter` como o único ponto de processo externo e a tabela `ADAPTERS` com a operação `add`. A photon-brain já detecta segredo em texto livre (SPEC-0050 e SPEC-0112), com as expressões de `brain.py`.

**Decisão:**
- **Exigência de TTY:** `cmd_store` valida os campos e checa `os.isatty(0) and os.isatty(1)`.
- **Com TTY:** chama `run_adapter("keepassxc", "add", argv, interactive=True)`. O processo herda o terminal, e o próprio `keepassxc-cli` pede a senha mestra e o valor com `-p`, ou gera o valor com `-g`.
- **Sem TTY:** imprime a linha de comando para a pessoa rodar e sai com 3, sem chamar o adaptador.
- **Detector de segredo:** as expressões são copiadas do `brain.py`, com um comentário que aponta a origem.

**Justificativa:** ADR-0028, regras 1 e 2.

**Desvio do padrão existente:** nenhum.

**Alternativas descartadas:**
- **Ler o valor com `getpass` e passá-lo por stdin ao `keepassxc-cli`:** o `vault.py` passaria a segurar o valor, e o agente poderia canalizar um texto.
- **Passar o valor em argumento:** visível no `ps`.

**ADRs:** ADR-0028.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** N/A, uma chamada por credencial.
- **Segurança:**
  - Nenhum caminho do código recebe o valor do segredo (UT-03, UT-07 da SPEC-0115).
  - Um campo com cara de segredo é recusado sem repetir o valor (UT-04).
  - Os argumentos vão em lista, sem shell (UT-05).
- **Privacidade e dados pessoais:** usuário, URL e notas vão em argumento para o `keepassxc-cli`. Não são segredos, mas o `SKILL.md` orienta não pôr dado pessoal sensível nas notas.
- **Disponibilidade e resiliência:** uma falha do gerenciador (senha mestra errada, entrada que já existe, grupo que não existe) vira exit 1 com orientação, sem nova tentativa (UT-06).
- **Acessibilidade (UI):** N/A.
- **Custo:** N/A.

## 6. Artefato A — Contrato
**Interface:** `vault.py store`

```text
vault.py store --title TITULO [--group GRUPO] [--username U] [--url URL] [--notes TEXTO]
               (--prompt | --generate [--length N]) [--json]

Validação (exit 2, nada roda):
  --title: 1..100 caracteres, sem "/", sem caractere de controle, sem espaço nas pontas
  --group: 1..200 caracteres, segmentos separados por "/", cada um como o título; sem --group: a raiz do banco
  --username, --url, --notes: até 500 caracteres; notes aceita quebra de linha; os outros não
  exatamente um entre --prompt e --generate; --length só com --generate, 8..128, padrão 24
  texto com cara de segredo em qualquer campo:
    "isso parece um segredo em --<campo>: o valor vai só no prompt do gerenciador (--prompt)"  (sem repetir o valor)
  sem configuração: exit 3 como no config

Sem terminal interativo (stdin ou stdout não é TTY): exit 3, nada roda
  stderr: "store precisa de um terminal interativo: o gerenciador pede a senha mestra e o valor lá. Rode:"
  stdout: a linha de comando completa, com o caminho absoluto do vault.py e os argumentos citados (shlex.quote)

Com terminal: run_adapter("keepassxc", "add", argv, interactive=True), argv nesta ordem:
  [-k KEY_FILE] [-u U] [--url URL] [--notes TEXTO] (-p | -g -L N -l -U -n -s) DATABASE ENTRADA
  ENTRADA = "GRUPO/TITULO" ou "TITULO"
  exit 0 do gerenciador → exit 0, stdout: "ref: keepass://GRUPO/TITULO"   (sem grupo: keepass://TITULO)
     --json: {"ref": "...", "entry": "...", "manager": "keepassxc", "generated": true|false}
  exit ≠ 0 → exit 1, stderr: "o gerenciador não guardou a entrada (exit N): confira a senha mestra, se a entrada já existe e se o grupo existe (crie o grupo no app). A mensagem dele está acima."
  nenhuma nova tentativa; nada é gravado pela skill
```

**Design:** N/A.

**Arquivos/módulos afetados:**
- `scripts/vault.py`: `cmd_store`, `looks_secret`, `entry_path`, `store_argv` e o parser.
- `SKILL.md` e `references/adapters.md`.
- `CHANGELOG.md`.
- `tests/test_store.py`, `tests/test_store_cli.py` e `tests/fakes.py` (a CLI falsa e o helper de pty).

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Guardar com prompt | TTY, `--prompt`, campos válidos | argv do `add` com `-p`, exit 0, `ref:` impresso | UT-01, IT-01 |
| Guardar gerando | TTY, `--generate --length 32` | argv com `-g -L 32 -l -U -n -s`, `generated: true` | UT-01 |
| Sem terminal | stdin ou stdout não é TTY | exit 3, comando impresso, CLI não chamada | UT-02, IT-01 |
| Campos inválidos | título com `/`, vazio, longo, controle; `--length 7`; os dois modos; nenhum | exit 2, CLI não chamada | UT-03 |
| Cara de segredo | `--notes "senha: Xy9..."`, token em `--username`, bloco PEM | exit 2 citando o campo, valor ausente da saída | UT-04 |
| Execução segura | qualquer `store` | lista de argumentos, sem shell, nenhum valor de segredo no argv | UT-05 |
| Falha do gerenciador | CLI falsa sai com 1 | exit 1 com a orientação, sem nova tentativa | UT-06 |
| Arquivo de chave | `key_file` configurado | `-k <caminho>` antes dos outros argumentos | UT-01 |
| Documentação | `SKILL.md`, `adapters.md` | `store` e o mapeamento das opções descritos | UT-07 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A: comando novo. Os testes da SPEC-0115 seguem passando.

### 7.2 Testes Unitários
- **UT-01** — `store_argv` com a configuração de teste monta, na ordem do contrato:
  - com grupo `Trabalho`, título `Sistema X`, usuário, URL, notas e `--prompt`: `[-u, U, --url, URL, --notes, N, -p, DB, "Trabalho/Sistema X"]`;
  - com `--generate --length 32`: `-g -L 32 -l -U -n -s`;
  - com `key_file`: `-k` e o caminho no começo;
  - sem grupo: a entrada é só o título.
- **UT-02** — Com `os.isatty` falso para stdin ou para stdout, `cmd_store` sai com 3. O stdout tem a linha de comando, que o `shlex.split` divide de volta nos mesmos argumentos, e `run_adapter` não é chamado.
- **UT-03** — Cada entrada inválida do contrato sai com 2 sem chamar `run_adapter`:
  - título vazio, com `/`, com 101 caracteres, com `\x07` ou com espaço nas pontas;
  - segmento de grupo vazio (`A//B`);
  - `--length 7` ou `129`, ou `--length` sem `--generate`;
  - `--prompt` com `--generate`, ou nenhum dos dois;
  - quebra de linha em `--username`.
- **UT-04** — `looks_secret` acusa:
  - `senha: Abc123xyz!`;
  - `token=` com um valor longo;
  - um token no formato dos provedores que a photon-brain conhece, montado por concatenação nos testes (nunca o prefixo completo num literal);
  - `PIN 1234`;
  - um bloco PEM.

  Não acusa `usuario.trabalho`, `https://intranet.exemplo/login` nem `conta do sistema de pagamentos`. No `store`, um campo acusado sai com 2, a mensagem cita o campo, e o valor não aparece no stdout nem no stderr.
- **UT-05** — Com `subprocess.run` trocado por um dublê, o `store` com TTY chama uma vez, com uma lista, sem `shell=True` e sem `input=` nem `stdin=PIPE`.
- **UT-06** — Com a CLI falsa saindo com 1, o `store` sai com 1, a mensagem do contrato aparece e houve uma única chamada.
- **UT-07** — O `SKILL.md` descreve o `store` (os dois modos, a exigência de terminal, a referência devolvida e que o agente nunca pede o valor). O `references/adapters.md` mapeia `add` às opções `-k -u --url --notes -p -g -L -l -U -n -s` do `keepassxc-cli` 2.7.

### 7.3 Testes de Integração
- **IT-01** — Dado o `vault.py` real, a configuração de teste e um `keepassxc-cli` falso no `PATH`, que grava o argv e se o stdin era TTY:
  - rodando `store --group Trabalho --title "Sistema X" --username u --prompt` dentro de um pseudo-terminal (`pty.fork`, só POSIX; o teste é pulado no Windows), a CLI falsa recebe o argv do contrato com o stdin em TTY, e o stdout tem `ref: keepass://Trabalho/Sistema X`;
  - o mesmo comando sem pty (com `subprocess` e pipes) sai com 3, e a CLI falsa não é chamada.

### 7.4 Testes de Contrato
- N/A: a SPEC-0118 depende desta (`depends_on`) e testa a referência de ponta a ponta no IT dela.

### 7.5 Testes E2E
- N/A — CLI de uso do agente (`user_facing: false`): nenhuma interface gráfica nem API pública de usuário muda; a jornada da pessoa passa pelo agente e fica coberta pelos IT.

### 7.6 Outros
- N/A.

**Dublês e dados de teste:**
- A CLI falsa vem de `tests/fakes.py`: escreve o argv e `os.isatty(0)` num arquivo JSON, e o código de saída é controlado por uma variável de ambiente do teste.
- A configuração fica em `VAULT_CONFIG_HOME` temporário.
- Os segredos de teste são falsos, montados por concatenação, sem prefixo completo de provedor.
- Nunca o KeePassXC real, nunca o `~/.config` real.

**Ambiente de execução:** local e CI. O IT com pty só em POSIX.

## 8. Plano de Rollout
- **Estratégia:** deploy direto pelo plugin, com a versão subida.
- **Dados/schema:** N/A. A skill não grava nada; quem grava é o gerenciador, no cofre da pessoa.
- **Compatibilidade:** comando novo.
- **Observabilidade:** exit codes e mensagens. O `doctor` da SPEC-0115 mostra a CLI.
- **Rollback:** reverter o merge. As entradas já guardadas continuam no cofre da pessoa.

## 9. Questões em Aberto
Nenhuma.

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. Cada fase começa pelos testes. -->
**Fase 1: Contrato e implementação**
- [x] Red: UT-01, UT-02, UT-03, UT-04, UT-05, UT-06, UT-07, IT-01 com a tag `SPEC-0116:<ID>`, falhando pelo motivo certo
- [x] Green: implementar o mínimo para passar, seguindo o padrão de referência da seção 4
- [x] Refactor mantendo tudo verde
- [x] Validar: suíte completa + lint + arquitetura (G2/G3)

**Fase final: Integração, entrega e documentação**
- [x] Review independente (G4)
- [x] Integração + CI verde (G5) e H2
- [x] Deploy (G6): N/A — skills distribuídas pelo plugin
- [x] Relatório de Entrega, CHANGELOG e versão do plugin (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — db0be7a (árvore suja) | 2026-12-01 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=24)) — 714689d | 2026-12-11 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 43f76c3 | 2026-12-11 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 199102b | 2026-12-11 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: reviewer (subagente): APPROVED — re-revisão após as correções dos achados 1, 2, 5 e R1/R2; achados 3 e 4 viraram SPEC-0120 e SPEC-0119; nits nas Pendências — 74fdfad | 2026-12-11 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 71a672b | 2026-12-11 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-11 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-11 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — 94cccab | 2026-12-11 |

### Histórico de reprovações
- G2 FAIL 2026-12-11 — test exit 0 (OK); lint exit 127 (/bin/sh: 1: uvx: not found) — c066181
- G2 PASS 2026-12-11 — depois de 1 reprovação(ões)
- G4 FAIL 2026-12-11 — CHANGES REQUESTED (revisão de 599820e): SKILL.md manda rodar o store com ! no Claude Code, que não tem TTY (major); ref não chega ao agente quando a pessoa roda no terminal dela; argparse ecoa o valor em flag desconhecida — 113599c
- G4 PASS 2026-12-11 — depois de 1 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
<!-- comportamento entregue do ponto de vista do usuário/sistema -->
O comando `vault.py store` guarda uma credencial no cofre da pessoa.
- **O que o agente passa:** só título, grupo, usuário, URL e notas.
- **O valor:** a pessoa digita no prompt escondido do `keepassxc-cli` (`--prompt`), ou o gerenciador gera o valor (`--generate`, `--length` 8 a 128).
- **Terminal:** o comando só roda num terminal interativo. Sem um, imprime a linha de comando para a pessoa rodar num terminal à parte e sai com 3.
- **Saída:** imprime `ref: keepass://GRUPO/TITULO` (`--json` com `ref`, `entry`, `manager` e `generated`). A referência é determinística, e o agente a monta de `--group`/`--title` sem precisar da saída.
- **Recusas:** campos com cara de segredo e argumentos inválidos são recusados com exit 2, sem repetir o valor.
- **Versão:** plugin e `VAULT_VERSION` 2026.12.2.

### Como foi feito
<!-- decisões de implementação, módulos/arquivos principais, desvios e emendas (com versão), dívidas assumidas -->
- **`scripts/vault.py`:**
  - `check_name`, `check_store`, `entry_path`, `store_argv`, `store_command` e `cmd_store`, mais o subparser `store`, com `--prompt` e `--generate` num grupo exclusivo obrigatório;
  - a execução passa só pelo `run_adapter("keepassxc", "add", argv, interactive=True)` da SPEC-0115, e o processo herda o terminal;
  - o detector `looks_secret` copia de `brain.py` as expressões `TOKEN_RE_SECRET`, `SECRET_LABEL_RE`, `SECRET_PIN_RE` e `SECRET_PLACEHOLDER_RE`, com um comentário que aponta a origem, e acrescenta o bloco PEM;
  - ordem das checagens: campos (exit 2), configuração (exit 3), TTY (exit 3);
  - a linha impressa sem TTY começa por `sys.executable` e usa `--opt=valor` com `shlex.quote`.
- **Fora do contrato e aceito no G4:**
  - um `OSError` ao iniciar o gerenciador, inclusive a CLI não encontrada, vira exit 1 com mensagem própria;
  - a subclasse `Parser` faz todo erro de argumento sair com o usage, uma mensagem fixa e exit 2, sem nunca repetir o argv. Isso vale para todos os subcomandos.
- **Achados do G4 corrigidos com teste antes:**
  - o `SKILL.md` mandava rodar com `!` no Claude Code, que não tem TTY;
  - a referência não chegava ao agente;
  - o argparse repetia o valor em erros de argumento.
- **Emendas:** só a de escopo, que põe `README.md` no `touches`, sem mudança de contrato.

### Prova de Correção
<!-- type fix: o teste de regressão falhou antes da correção (commit red + saída) e passa depois (commit green + execução). Outros tipos: "N/A". -->
N/A — `type: feature`. Red em 714689d (G1), green em 43f76c3 (G2).

### Verificação
<!-- Uma linha por teste do plano (todos os IDs da seção 7). Resultado: PASS. Evidência: execução de CI, commit ou relatório. -->
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | argv do `add` na ordem do contrato: `--prompt`, `--generate --length`, `-k` primeiro, entrada sem grupo | PASS | `skills/neutrino-vault/tests` (68 testes); G2 PASS em 43f76c3; G3 PASS; G4 `verify` 8/8 |
| UT-02 | sem TTY em stdin ou stdout: exit 3, linha de comando que o `shlex.split` devolve aos mesmos argumentos, CLI não chamada | PASS | `skills/neutrino-vault/tests` (68 testes); G2 PASS em 43f76c3; G3 PASS; G4 `verify` 8/8 |
| UT-03 | campos inválidos do contrato saem com 2 sem chamar o adaptador | PASS | `skills/neutrino-vault/tests` (68 testes); G2 PASS em 43f76c3; G3 PASS; G4 `verify` 8/8 |
| UT-04 | `looks_secret` e recusa de campo com cara de segredo sem repetir o valor; erros de argumento nunca repetem o argv | PASS | `skills/neutrino-vault/tests` (68 testes); G2 PASS em 43f76c3; G3 PASS; G4 `verify` 8/8 |
| UT-05 | uma chamada, em lista, sem shell, sem `input=` nem stdin em pipe | PASS | `skills/neutrino-vault/tests` (68 testes); G2 PASS em 43f76c3; G3 PASS; G4 `verify` 8/8 |
| UT-06 | gerenciador saindo com 1: exit 1 com a orientação, sem nova tentativa | PASS | `skills/neutrino-vault/tests` (68 testes); G2 PASS em 43f76c3; G3 PASS; G4 `verify` 8/8 |
| UT-07 | `SKILL.md` (modos, terminal à parte, referência determinística, nunca pede o valor) e `adapters.md` (opções do `add` do `keepassxc-cli` 2.7) | PASS | `skills/neutrino-vault/tests` (68 testes); G2 PASS em 43f76c3; G3 PASS; G4 `verify` 8/8 |
| IT-01 | `vault.py` real com `keepassxc-cli` falso: no pty recebe o argv com stdin em TTY e imprime o `ref:`; sem pty sai com 3 sem chamar a CLI | PASS | `skills/neutrino-vault/tests` (68 testes); G2 PASS em 43f76c3; G3 PASS; G4 `verify` 8/8 |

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
<!-- ambiente(s), versão/tag, data, estratégia, estado da feature flag, execução do pipeline -->
Sem deploy: a skill chega pelo plugin `fermion` 2026.12.2 depois do merge.

### Pendências
<!-- specs criadas para o que ficou de fora, ou "Nenhuma" -->
- **SPEC-0119:** recusar título e grupo que começam com `-` (achado 4 do G4).
- **SPEC-0120:** o detector de segredo pega o valor na linha seguinte ao rótulo e o rótulo em frase, nas duas skills (achado 3 do G4).
- **Nits do G4, sem spec por enquanto:**
  - o erro de argumento poderia citar o nome da opção, nunca o valor;
  - C1 e Unicode de controle (U+2028, `\x85`) são aceitos no título, e ESC é aceito em `--username`/`--url`;
  - Ctrl+C no prompt do gerenciador mostra um traceback;
  - a linha impressa sem TTY só serve em shell POSIX;
  - faltam casos-limite no UT-03 (grupo com mais de 200 caracteres, campos com mais de 500, `\r` e quebra de linha em `--url`).

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0116`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 1 (sem mudança de contrato) | 2026-12-11 | `touches` passa a incluir `README.md` | A linha da `neutrino-vault` no README dizia que o `store` chegaria nesta spec; documentação raiz do G7, como na SPEC-0115 | Nenhuma | thomas (2026-12-11, no chat) |
