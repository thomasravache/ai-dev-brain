---
id: SPEC-0115
title: "neutrino-vault: fundação da skill (configuração local, doctor e registro no plugin)"
tier: full
type: feature
user_facing: false
status: implemented
created: 2026-12-01
parent: SPEC-0114
depends_on: []
consumes_contract: []
contract_version: 3
touches: [skills/neutrino-vault/SKILL.md, skills/neutrino-vault/CHANGELOG.md, skills/neutrino-vault/scripts/vault.py, skills/neutrino-vault/references/config.md, skills/neutrino-vault/references/adapters.md, skills/neutrino-vault/tests/**, scripts/fermion_doctor.py, hooks/session_start.py, tests/plugin/test_fermion_doctor.py, tests/plugin/test_session_start.py, tests/plugin/test_skill_names.py, tests/plugin/test_plugin.py, .claude-plugin/plugin.json, README.md]
adrs: [ADR-0028, ADR-0010]
external: []
size: M
approved_by: thomas
approved_at: 2026-12-03
---

# SPEC-0115 — neutrino-vault: fundação da skill (configuração local, doctor e registro no plugin)

<!-- user_facing: false — CLI de uso do agente, como as das skills irmãs. -->

## 1. Visão Geral
Esta spec cria a skill `neutrino-vault` com o script `vault.py` (biblioteca padrão, arquivo único). Ela entrega:
- a configuração local da máquina (qual gerenciador de senhas, onde fica o banco, onde fica a CLI e quantos segundos a cópia dura);
- os comandos `init`, `config` e `doctor`;
- a tabela de adaptadores com o primeiro deles, `keepassxc`, e a função única `run_adapter`, que é a única que roda processos externos;
- o registro da skill no plugin, no `fermion doctor` e no SessionStart.

Ainda não guarda nem copia nada: isso vem na SPEC-0116 e na SPEC-0117.

## 2. Motivação & Escopo
**Motivação:** o épico SPEC-0114 precisa de uma base agnóstica. O gerenciador vem da configuração e entra por um adaptador declarado, e o `doctor` diz o que falta antes que a pessoa tente guardar uma credencial.

**Objetivos (dentro do escopo):**
- **`vault.py init`:** grava `config.yml` na pasta `VAULT_CONFIG_HOME` ou, sem a variável, em `~/.config/neutrino-vault`.
- **`config [--json]` e `doctor [--json]`.**
- **`ADAPTERS`:**
  - `keepassxc` com o esquema `keepass`;
  - as operações permitidas: `version`, `add`, `clip` e `search`, as três últimas usadas pela 0116 e pela 0117;
  - os locais conhecidos da CLI.
- **`run_adapter`:** a única chamada a `subprocess` do script.
- **Registro no plugin:**
  - `VAULT_VERSION` no `fermion_doctor.py`, para avisar de cópia velha da skill;
  - uma linha no SessionStart quando a configuração existe;
  - a descrição do `plugin.json` e o `README.md`.
- **Documentação:** `SKILL.md` com os comandos desta spec, `references/config.md` e `references/adapters.md` (o contrato de adaptador).

**Não-objetivos (fora do escopo):**
- `store`, `copy` e `find` (SPEC-0116 e SPEC-0117).
- Adaptadores além do `keepassxc`.
- Ferramenta MCP.

## 3. Dependências
- **Implementações necessárias:** N/A.
- **Contratos consumidos:** N/A.
- **Pré-requisitos externos:**
  - Python 3.9+.
  - O `keepassxc-cli` 2.7 ou mais novo, só para o `doctor` dar OK. Os testes usam uma CLI falsa.

## 4. Decisão Arquitetural
**Contexto:** as skills irmãs têm um script de arquivo único, só biblioteca padrão, com a configuração local numa pasta trocável por variável de ambiente, nos testes também. O padrão de referência é o `atlas.py`: `ATLAS_CONFIG_HOME`, `config`, `doctor` com uma linha `OK|AVISO|ERRO <item> — <detalhe>` por item, e exit 0, 1 ou 3. O `brain.py` concentra os processos externos em `run_processor`, e a regra `RULE_PROCESS` de `brain_architecture_rules.py` vigia isso.

**Decisão:** `vault.py` segue esse padrão.
- **Configuração local:** YAML simples, lido com o mesmo parser mínimo das skills irmãs, copiado e não importado (ADR-0007 e ADR-0010 proíbem import entre skills).
- **Tabela `ADAPTERS`:** para cada adaptador, `scheme`, `binary`, `known_paths` e `operations`. Cada operação aponta para o subcomando da CLI.
- **`run_adapter(adapter, operation, args, interactive)`:** monta `[cli, subcomando, *args]`.
  - Interativo: herda stdin, stdout e stderr.
  - Não interativo: captura a saída. Só a operação `version` roda assim.
- **Testes de arquitetura:** `tests/vault_architecture_rules.py`, no padrão de `brain_architecture_rules.py`.

**Justificativa:** ADR-0028. Uma tabela fechada de operações torna verificável que nenhum comando que mostra valores existe.

**Desvio do padrão existente:** nenhum.

**Alternativas descartadas:**
- **Configuração compartilhada (num vault ou atlas):** o cofre é da máquina, e o caminho do banco muda de uma máquina para outra.
- **Adaptador por plugin dinâmico (importar um módulo por nome):** abriria a porta a código de fora do arquivo único.

**ADRs:** ADR-0028 e ADR-0010 (o modelo de configuração local por máquina).

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** N/A. A leitura é local, e o `doctor` faz uma única chamada `--version`, com timeout de 10 s.
- **Segurança:**
  - A configuração aceita só caminhos, nomes e números.
  - Uma chave com nome de credencial (`password`, `senha`, `passwd`, `token`, `secret`, `segredo`, `master`, `pin`, sem diferenciar maiúsculas) é recusada sem repetir o valor (UT-03).
  - `run_adapter` nunca usa `shell=True` e passa sempre uma lista de argumentos (UT-06).
- **Privacidade e dados pessoais:** o caminho do banco é da máquina. Ele aparece no `config` e no `doctor` locais e nunca vai para um repositório.
- **Disponibilidade e resiliência:** uma CLI ausente ou quebrada vira ERRO no `doctor`, nunca uma exceção (UT-05).
- **Acessibilidade (UI):** N/A, sem interface gráfica.
- **Custo:** N/A, local.

## 6. Artefato A — Contrato
**Interface:** `vault.py init | config | doctor` e o arquivo de configuração.

```text
config.yml   ($VAULT_CONFIG_HOME/config.yml; sem a variável, ~/.config/neutrino-vault/config.yml)
  manager: keepassxc                 # obrigatório; um adaptador de ADAPTERS
  database: ~/Cofres/pessoal.kdbx    # obrigatório; caminho do banco (~ expandido)
  key_file: ~/Cofres/pessoal.keyx    # opcional; caminho do arquivo de chave
  cli: /caminho/keepassxc-cli        # opcional; sem ele: PATH (binary do adaptador), depois known_paths
  clip_seconds: 10                   # opcional; 1..120; padrão 10
  # só essas chaves; nenhum valor de segredo

vault.py init --manager M --database CAMINHO [--key-file CAMINHO] [--cli CAMINHO] [--clip-seconds N] [--force] [--json]
  grava o config.yml; existente sem --force: exit 2 "já existe: <caminho> (use --force)"
  imprime o caminho gravado (ou {"config": ...} com --json); exit 0

vault.py config [--json]
  imprime a configuração efetiva (com os padrões e a CLI resolvida); exit 0
  sem configuração: exit 3 "neutrino-vault não está configurado nesta máquina: rode vault.py init --manager keepassxc --database <caminho>"

vault.py doctor [--json]
  uma linha "OK|AVISO|ERRO <item> — <detalhe>" por item, nesta ordem:
    config    — caminho do config.yml
    manager   — "keepassxc (esquema keepass)"
    database  — caminho; ERRO se não existe ou não é arquivo
    key_file  — só se configurado; ERRO se não existe
    cli       — caminho e versão; ERRO "keepassxc-cli não encontrado: instale o KeePassXC ou ponha o caminho em cli"
                AVISO "versão X abaixo da 2.7 testada"; ERRO se --version falha ou passa de 10 s
    clip_seconds — valor em uso
  exit 0 sem ERRO, 1 com ERRO, 3 sem configuração; --json: {"findings": [{"level","item","detail"}...]}

Erros de configuração (config, doctor, init; exit 2, mensagem cita a chave, nunca o valor):
  "gerenciador sem adaptador: <m> (existem: keepassxc)"
  "chave desconhecida: <k>"
  "a configuração guarda só caminhos e números: tire a chave <k>"   (nome de credencial)
  "clip_seconds fora de 1..120"
  "falta a chave obrigatória: <k>"

ADAPTERS (no vault.py):
  keepassxc: scheme "keepass", binary "keepassxc-cli",
             known_paths ["/Applications/KeePassXC.app/Contents/MacOS/keepassxc-cli",
                          "C:\\Program Files\\KeePassXC\\keepassxc-cli.exe"],
             operations {"version": "--version", "add": "add", "clip": "clip", "search": "search"}

SessionStart (hooks/session_start.py), só quando o config.yml existe:
  "Cofre de credenciais (neutrino-vault) configurado nesta máquina: para guardar ou copiar credenciais, use a skill neutrino-vault; o valor de um segredo nunca passa pelo chat."
fermion doctor: neutrino-vault entra na verificação de cópias velhas das skills, com VAULT_VERSION.
```

**Esclarecimentos (Emenda v2):**
- `tests/plugin/test_skill_names.py` (SPEC-0055:UT-01, pastas de `skills/`) e `tests/plugin/test_plugin.py` (SPEC-0053:UT-04, `SKILL_CLIS`) listam as três skills de hoje; com a `neutrino-vault` passam a listar quatro (pasta `neutrino-vault`, script `scripts/vault.py`). Os dois arquivos entram em `touches` só para esse ajuste, feito pelo Test-writer junto com os testes desta spec. A `neutrino-vault` não tem nome antigo, então fica fora de `RENAMES` e `BASELINE` do `test_skill_names.py`.

**Esclarecimentos (Emenda v3):**
- Caminho que não dá para expandir (`~usuarioinexistente/...` em `database`, `key_file` ou `cli`) é erro de configuração: exit 2 "caminho inválido na chave <k>", sem traceback e sem repetir o valor (UT-04).
- Chave repetida no `config.yml` é erro de configuração: exit 2 "chave repetida: <k>" (UT-04).
- O `config.yml` é lido como UTF-8 aceitando BOM no começo (arquivo salvo pelo Bloco de Notas) (UT-02).
- O `init` valida os valores com as mesmas regras do `config` antes de gravar: `--database ""`, caminho inválido ou `--clip-seconds` fora da faixa saem com 2 sem gravar nada (UT-01).

**Design:** N/A, sem interface gráfica.

**Arquivos/módulos afetados:**
- `skills/neutrino-vault/`: novo (`SKILL.md`, `CHANGELOG.md`, `scripts/vault.py`, `references/config.md`, `references/adapters.md` e `tests/`).
- `scripts/fermion_doctor.py`, `hooks/session_start.py` e os testes deles.
- `.claude-plugin/plugin.json`: descrição e versão.
- `README.md`.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Init | `init --manager keepassxc --database X` | config.yml gravado em `VAULT_CONFIG_HOME` | UT-01 |
| Init existente | config existe, sem `--force` | exit 2, arquivo intacto | UT-01 |
| Config efetiva | config válida | padrões aplicados, CLI resolvida pelo PATH ou `known_paths` | UT-02 |
| Sem configuração | nenhum config.yml | `config` e `doctor` saem com 3 e a orientação do `init` | UT-02 |
| Chave de credencial | `password: x` ou `Master_Token: y` no config | exit 2 citando a chave, sem o valor | UT-03 |
| Gerenciador desconhecido / chave desconhecida / clip fora da faixa / falta chave | config inválida | exit 2 com a mensagem certa | UT-04 |
| Doctor tudo certo | banco existe, CLI falsa responde 2.7.11 | só OK, exit 0 | IT-01 |
| Doctor com falta | banco ausente, CLI ausente, versão 2.6 ou CLI que trava | ERRO ou AVISO certos, exit 1, nenhuma exceção | UT-05, IT-01 |
| Execução segura | `run_adapter` | lista de argumentos, sem shell, versão capturada com timeout | UT-06 |
| Regras de arquitetura | código do `vault.py` | sem rede, sem import de outra skill, subprocess só em `run_adapter`, sem operação proibida, sem leitura de segredo | UT-07 |
| SessionStart | config existe ou não | linha presente só com config | UT-08 |
| fermion doctor | cópia velha da skill no projeto | aviso com a versão, como nas outras skills | UT-09 |
| Documentação | `SKILL.md`, `config.md`, `adapters.md`, `README.md` | comandos, chaves e contrato de adaptador descritos | UT-10 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- N/A: skill nova, sem código anterior. O SessionStart e o `fermion doctor` mantêm os próprios testes atuais passando.

### 7.2 Testes Unitários
- **UT-01** — Dado `VAULT_CONFIG_HOME` temporário, quando `init --manager keepassxc --database <tmp>/a.kdbx` roda, então o `config.yml` tem `manager` e `database`. Um segundo `init` sem `--force` sai com 2 e não muda o arquivo; com `--force`, regrava.
- **UT-02** — Dado um config com só `manager` e `database` e uma CLI falsa no `PATH`, quando `config --json` roda, então `clip_seconds` é 10 e `cli` é o caminho da falsa. Sem a falsa no `PATH` e com `known_paths` trocado no teste por um caminho temporário existente, `cli` é esse caminho. Sem config, `config` e `doctor` saem com 3 com a frase do contrato.
- **UT-03** — Dado um config com `password: abc123` ou `Master_Token: zz`, quando `config` e `doctor` rodam, então saem com 2 citando a chave, e nem `abc123` nem `zz` aparecem no stdout ou no stderr.
- **UT-04** — Dados configs com `manager: bitwarden`, `cor: azul`, `clip_seconds: 0`, `clip_seconds: 121` e sem `database`, então cada um sai com 2 e a mensagem do contrato.
- **UT-05** — Dado `doctor` com o banco ausente, a CLI ausente, uma CLI falsa que responde `2.6.6` e uma CLI falsa que dorme 30 s, então aparecem, na ordem, `ERRO database`, `ERRO cli` (com a orientação), `AVISO cli` (versão) e `ERRO cli` (timeout). O exit é 1 e nenhuma exceção é lançada.
- **UT-06** — `run_adapter("keepassxc", "version", [], interactive=False)` chama `subprocess.run` com uma lista que começa pela CLI resolvida e `--version`, sem `shell=True`, com `timeout=10` e a saída capturada. Uma operação fora de `operations` levanta erro antes de qualquer processo.
- **UT-07** — `vault_architecture_rules` reprova exemplos que violam cada regra:
  - import de `socket` ou de terceiros;
  - import de outra skill;
  - `subprocess` fora de `run_adapter`;
  - `"show"`, `"export"` ou `"attachment-export"` em `operations`;
  - `input(`, `getpass` ou leitura de `sys.stdin` (`read`, `readline`, `readlines`, iteração) no `vault.py`;
  - leitura de variável de ambiente fora de `VAULT_CONFIG_HOME`, `HOME`, `USERPROFILE`, `PATH` e `PATHEXT`.

  Com o `vault.py` real, nenhuma regra é violada.
- **UT-08** — `session_start.py` com `VAULT_CONFIG_HOME` apontando para uma pasta com `config.yml` imprime a linha do contrato; sem o arquivo, a linha não aparece. As linhas da photon-brain e da boson-atlas não mudam.
- **UT-09** — O `fermion_doctor.py` lê `VAULT_VERSION` do `vault.py` do plugin e avisa de uma cópia `skills/neutrino-vault` mais velha no projeto, como faz com as outras skills.
- **UT-10** — A documentação descreve o que esta spec entrega:
  - `SKILL.md` tem o `name: neutrino-vault`, os comandos `init`, `config` e `doctor` e a regra de que o valor nunca passa pelo chat;
  - `references/config.md` descreve as cinco chaves e as recusas;
  - `references/adapters.md` descreve os campos do adaptador, as operações permitidas e as proibidas;
  - o `README.md` lista a skill.

### 7.3 Testes de Integração
- **IT-01** — Dado um `VAULT_CONFIG_HOME` temporário, um banco vazio em arquivo e um `keepassxc-cli` falso no `PATH` (um script Python que imprime `2.7.11` para `--version`), quando `init` e depois `doctor` rodam como processos, então todas as linhas são OK e o exit é 0. Ao apagar o banco, o `doctor` mostra `ERRO database` e sai com 1.

### 7.4 Testes de Contrato
- N/A: a SPEC-0116 e a SPEC-0117 dependem desta (`depends_on`), não consomem contrato fixado.

### 7.5 Testes E2E
- N/A — CLI de uso do agente (`user_facing: false`): nenhuma interface gráfica nem API pública de usuário muda; a jornada da pessoa passa pelo agente e fica coberta pelos IT.

### 7.6 Outros
- N/A.

**Dublês e dados de teste:**
- `keepassxc-cli` falso, gerado pelo teste numa pasta temporária posta no `PATH`, que grava os argv recebidos num arquivo.
- `HOME`, `XDG_CONFIG_HOME` e `VAULT_CONFIG_HOME` temporários. Nunca o `~/.config` real, nunca o KeePassXC real, nunca um symlink para `/dev/zero`.

**Ambiente de execução:** local e CI (Linux e macOS).

## 8. Plano de Rollout
- **Estratégia:** deploy direto pelo plugin, com a versão do `plugin.json` subida.
- **Dados/schema:** arquivo novo, local, criado só pelo `init`.
- **Compatibilidade:** nada muda para quem não roda `init`. O SessionStart só ganha a linha com a configuração.
- **Observabilidade:** o `doctor`.
- **Rollback:** reverter o merge. O `config.yml` que sobrar é ignorado.
- **Gates:** o arquiteto acrescenta `skills/neutrino-vault/tests` ao `test` e ao `arch_test` do `docs/specs/sdd-config.yml` assim que o G1 desta spec cria a pasta.

## 9. Questões em Aberto
- [x] Nome da variável de ambiente e da pasta? — `VAULT_CONFIG_HOME` e `~/.config/neutrino-vault`, no padrão das irmãs (arquiteto, 2026-12-01; o nome da skill foi escolhido pelo thomas).

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. Cada fase começa pelos testes. -->
**Fase 1: Contrato e implementação**
- [x] Red: UT-01, UT-02, UT-03, UT-04, UT-05, UT-06, UT-07, UT-08, UT-09, UT-10, IT-01 com a tag `SPEC-0115:<ID>`, falhando pelo motivo certo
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
| G0 Spec | PASS | validate: 0 erro(s) — 141c715 | 2026-12-03 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=8)) — 201fe1d | 2026-12-03 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — d43b56e | 2026-12-04 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 4a06491 | 2026-12-04 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: reviewer (subagente): APPROVED — re-revisão após a Emenda v3; 4 achados corrigidos, sem regressão; verify PASS 11/11 — fe27888 | 2026-12-04 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 4cae0d9 | 2026-12-04 |
| H2 Integração aprovada | PASS | política auto-on-green (aprovada por thomas em 2026-10-26); G5 PASS | 2026-12-04 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0017 | 2026-12-04 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — b0616c0 | 2026-12-04 |

### Histórico de reprovações
- G2 FAIL 2026-12-03 — test exit 1 (FAILED (failures=1, skipped=1)); lint exit 0 (All checks passed!) — 253f8e2
- G2 PASS 2026-12-04 — depois de 1 reprovação(ões)
- G4 FAIL 2026-12-04 — CHANGES REQUESTED (revisão de 253f8e2): caminho ~usuario inexistente derrubava config e doctor com traceback; chave repetida, init sem validar e BOM (corrigidos pela Emenda v3) — fdd9b03
- G4 PASS 2026-12-04 — depois de 1 reprovação(ões)

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
<!-- comportamento entregue do ponto de vista do usuário/sistema -->
A skill `neutrino-vault` existe no plugin. Ela tem o script `vault.py` (biblioteca padrão, sem rede, `VAULT_VERSION` 2026.12.1) com os comandos `init`, `config` e `doctor`.
- **Configuração local:** fica em `VAULT_CONFIG_HOME` ou em `~/.config/neutrino-vault/config.yml` e diz qual gerenciador de senhas usar, onde fica o banco, a CLI e o tempo de cópia. Chaves com nome de credencial são recusadas sem repetir o valor.
- **`doctor`:** mostra o que está configurado e o que falta, inclusive a versão da CLI do gerenciador.
- **Adaptador:** o primeiro é o `keepassxc`. Ainda não guarda nem copia nada; isso chega na SPEC-0116 e na SPEC-0117.
- **Plugin:** o SessionStart anuncia a skill quando a configuração existe, e o `fermion doctor` avisa de cópia velha dela. Plugin 2026.12.1.

### Como foi feito
<!-- decisões de implementação, módulos/arquivos principais, desvios e emendas (com versão), dívidas assumidas -->
- **`scripts/vault.py`:**
  - parser YAML mínimo, copiado do padrão do `atlas.py`, sem import entre skills;
  - tabela `ADAPTERS` com as operações permitidas (`version`, `add`, `clip`, `search`);
  - `run_adapter`, o único ponto de processo externo: lista de argumentos, sem shell, com timeout no modo não interativo.
- **Arquitetura:** `tests/vault_architecture_rules.py` reprova:
  - rede e imports de fora da biblioteca padrão;
  - `subprocess` fora do `run_adapter`;
  - operação proibida (`show`, `export`);
  - leitura de stdin;
  - variáveis de ambiente fora da lista;
  - opção com cara de segredo.
- **Plugin:** `hooks/session_start.py`, `scripts/fermion_doctor.py`, `plugin.json` e `README.md`.
- **Emenda v2:** `test_skill_names.py` e `test_plugin.py` passam a esperar quatro skills.
- **Emenda v3 (achados do G4):**
  - caminho que não dá para expandir e chave repetida viram erro de configuração;
  - BOM aceito;
  - `init` valida antes de gravar.

### Prova de Correção
<!-- type fix: o teste de regressão falhou antes da correção (commit red + saída) e passa depois (commit green + execução). Outros tipos: "N/A". -->
N/A — `type: feature`. Red em 201fe1d (G1) e green em d43b56e (G2).

### Verificação
<!-- Uma linha por teste do plano (todos os IDs da seção 7). Resultado: PASS. Evidência: execução de CI, commit ou relatório. -->
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | Dado VAULT_CONFIG_HOME temporário, quando init --manager keepassxc --database <tmp>/a.kdbx roda, então o confi… | PASS | `skills/neutrino-vault/tests` e `tests/plugin`; G2 PASS em d43b56e; G3 PASS; G4 `verify` 11/11 |
| UT-02 | Dado um config com só manager e database e uma CLI falsa no PATH, quando config --json roda, então clip_second… | PASS | `skills/neutrino-vault/tests` e `tests/plugin`; G2 PASS em d43b56e; G3 PASS; G4 `verify` 11/11 |
| UT-03 | Dado um config com password: abc123 ou Master_Token: zz, quando config e doctor rodam, então saem com 2 citand… | PASS | `skills/neutrino-vault/tests` e `tests/plugin`; G2 PASS em d43b56e; G3 PASS; G4 `verify` 11/11 |
| UT-04 | Dados configs com manager: bitwarden, cor: azul, clip_seconds: 0, clip_seconds: 121 e sem database, então cada… | PASS | `skills/neutrino-vault/tests` e `tests/plugin`; G2 PASS em d43b56e; G3 PASS; G4 `verify` 11/11 |
| UT-05 | Dado doctor com o banco ausente, a CLI ausente, uma CLI falsa que responde 2.6.6 e uma CLI falsa que dorme 30 … | PASS | `skills/neutrino-vault/tests` e `tests/plugin`; G2 PASS em d43b56e; G3 PASS; G4 `verify` 11/11 |
| UT-06 | run_adapter("keepassxc", "version", [], interactive=False) chama subprocess.run com uma lista que começa pela … | PASS | `skills/neutrino-vault/tests` e `tests/plugin`; G2 PASS em d43b56e; G3 PASS; G4 `verify` 11/11 |
| UT-07 | vault_architecture_rules reprova exemplos que violam cada regra: | PASS | `skills/neutrino-vault/tests` e `tests/plugin`; G2 PASS em d43b56e; G3 PASS; G4 `verify` 11/11 |
| UT-08 | session_start.py com VAULT_CONFIG_HOME apontando para uma pasta com config.yml imprime a linha do contrato; se… | PASS | `skills/neutrino-vault/tests` e `tests/plugin`; G2 PASS em d43b56e; G3 PASS; G4 `verify` 11/11 |
| UT-09 | O fermion_doctor.py lê VAULT_VERSION do vault.py do plugin e avisa de uma cópia skills/neutrino-vault mais vel… | PASS | `skills/neutrino-vault/tests` e `tests/plugin`; G2 PASS em d43b56e; G3 PASS; G4 `verify` 11/11 |
| UT-10 | A documentação descreve o que esta spec entrega: | PASS | `skills/neutrino-vault/tests` e `tests/plugin`; G2 PASS em d43b56e; G3 PASS; G4 `verify` 11/11 |
| IT-01 | Dado um VAULT_CONFIG_HOME temporário, um banco vazio em arquivo e um keepassxc-cli falso no PATH (um script Py… | PASS | `skills/neutrino-vault/tests` e `tests/plugin`; G2 PASS em d43b56e; G3 PASS; G4 `verify` 11/11 |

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
Sem deploy: a skill chega pelo plugin `fermion` 2026.12.1 depois do merge.

### Pendências
<!-- specs criadas para o que ficou de fora, ou "Nenhuma" -->
- **Minors do caminho (instabilidade):** em duas execuções do G2 sob carga (outro agente rodando ao mesmo tempo) apareceu 1 falha que não se repete sozinha, e a suíte inteira já passa de 20 min, perto do limite de 30 min do gate. Fica para uma spec de radar: rodar as suítes do gate em paralelo, ou subir o limite.

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0115`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| 2 | 2026-12-03 | `touches` ganha `tests/plugin/test_skill_names.py` e `tests/plugin/test_plugin.py` | SPEC_DEFECT do Test-writer: os dois testes fixam as três skills de hoje | Nenhuma | thomas, 2026-12-03 (piloto automático com o recomendado) |
| 3 | 2026-12-03 | Caminho não expansível e chave repetida viram erro de configuração; BOM aceito; `init` valida antes de gravar | G4 da SPEC-0115: `~usuario` inexistente derrubava `config` e `doctor` com traceback | Nenhuma | thomas, 2026-12-03 (piloto automático com o recomendado) |
