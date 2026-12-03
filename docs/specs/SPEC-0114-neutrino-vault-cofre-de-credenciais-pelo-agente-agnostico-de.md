---
id: SPEC-0114
title: "neutrino-vault: cofre de credenciais pelo agente, agnóstico de gerenciador"
tier: epic
type: feature
status: approved
created: 2026-12-01
depends_on: []
adrs: [ADR-0028]
external: []
approved_by: thomas
approved_at: 2026-12-03
---

# SPEC-0114 — neutrino-vault: cofre de credenciais pelo agente, agnóstico de gerenciador (Épico)

<!-- O épico não é executado: define visão, decisões, decomposição e entrega. Quem executa são as specs filhas (`parent: SPEC-0114`). A ordem de execução vem de `spec_graph.py waves`. -->

## 1. Visão
A pessoa pede ao agente "tenho essas credenciais do trabalho, guarda pra mim" e, depois, "me dá a senha do X". O agente resolve os dois pedidos sem nunca ver o valor do segredo:
- **Guardar:** o agente monta a entrada (título, grupo, usuário, URL, notas) e roda o comando do gerenciador de senhas da pessoa num terminal interativo. A pessoa digita a senha mestra e o valor no prompt escondido do próprio gerenciador, ou deixa o gerenciador gerar uma senha nova.
- **Recuperar:** o agente acha a entrada pelo nome e a copia para a área de transferência, com tempo para limpar. O valor nunca aparece na tela nem no chat.

A capacidade fica numa skill nova do Fermion, a `neutrino-vault`, com um script `vault.py` (biblioteca padrão, sem rede). Ela segue as mesmas regras das outras skills:
- **Agnóstica:** o gerenciador vem da configuração local de cada máquina e entra por um adaptador. O primeiro adaptador é o KeePassXC.
- **Integrada à photon-brain:** cada credencial guardada pode virar uma nota `secret-ref` no vault.

## 2. Escopo
**Objetivos (dentro do escopo):**
- **Skill `neutrino-vault` registrada no plugin**, com:
  - configuração local (`~/.config/neutrino-vault/config.yml`, ou a pasta em `VAULT_CONFIG_HOME`);
  - comandos `init`, `config` e `doctor`;
  - entrada no `fermion doctor` e no SessionStart (SPEC-0115).
- **`store`:** guarda uma credencial pelo prompt do gerenciador e devolve a referência `<esquema>://<grupo>/<título>` (SPEC-0116).
- **`copy` e `find`:** `copy` copia senha, usuário, URL ou TOTP para a área de transferência; `find` lista caminhos de entradas. Nenhum dos dois mostra valores (SPEC-0117).
- **Fluxo do agente no `SKILL.md`:**
  - terminal interativo ou comando entregue à pessoa;
  - o que fazer se o segredo for colado no chat;
  - `secret-ref` na photon-brain com a referência do `store`;
  - `references/confidential.md` da photon-brain apontando para a skill (SPEC-0118).
- **Adaptador `keepassxc`**, mais `references/adapters.md` explicando como escrever outro.

**Não-objetivos (fora do escopo):**
- Adaptadores do Bitwarden (`bw`), do 1Password (`op`), do Keychain do macOS e de outros. Cada um vira uma spec própria quando for pedido.
- Ferramenta MCP para guardar ou copiar: o MCP não tem terminal interativo para o prompt do gerenciador.
- Mostrar o valor de um segredo, exportar o cofre, editar ou apagar entradas existentes.
- Criar grupos no cofre: se o grupo não existe, o `store` falha com a mensagem do gerenciador e a orientação de criá-lo no app.
- Guardar sessão destravada ou a senha mestra.
- Migrar notas antigas da photon-brain.

## 3. Arquitetura Alvo
**Contexto:** projeto existente (brownfield). Hoje o Fermion tem três skills, cada uma com um script Python de arquivo único, só biblioteca padrão:
- gluon-spec (`spec_graph.py`);
- photon-brain (`brain.py`, ADR-0007);
- boson-atlas (`atlas.py`, ADR-0010).

As três têm configuração em duas camadas, um `doctor` e testes de arquitetura (G3). A `neutrino-vault` copia esse padrão.
- **Referência para a configuração local:** `atlas.py` (`ATLAS_CONFIG_HOME`).
- **Referência para a função única de processo externo:** `run_processor` do `brain.py` (regra `RULE_PROCESS` em `brain_architecture_rules.py`).

**Como fica ao final:**
```text
skills/neutrino-vault/
  SKILL.md                    fluxo do agente (guardar, recuperar, sem terminal, segredo colado no chat)
  CHANGELOG.md
  scripts/vault.py            init | config | doctor | store | copy | find   (VAULT_VERSION)
  references/config.md        configuração local
  references/adapters.md      contrato de adaptador; keepassxc
  tests/                      unittest; keepassxc-cli falso no PATH; TTY simulado com pty

vault.py store ──(TTY)──► run_adapter("add", ...) ──► keepassxc-cli add -p|-g ... <db> <grupo>/<título>
                                                         └─ a pessoa digita a senha mestra e o valor no prompt do gerenciador
vault.py copy  ──(TTY)──► run_adapter("clip", ...) ──► keepassxc-cli clip -a <atributo> <db> <entrada> <segundos>
vault.py find  ──(TTY)──► run_adapter("search", ...) ─► keepassxc-cli search <db> <termo>   (só caminhos)
store ──► "ref: keepass://Trabalho/Sistema X" ──► agente ──► brain.py new-note --type secret-ref --vault-ref ...
```

**Contratos entre as filhas:**
- A SPEC-0115 define a configuração e a tabela de adaptadores (`ADAPTERS`, com os comandos permitidos), mais a função única `run_adapter`.
- A SPEC-0116 e a SPEC-0117 acrescentam os comandos a essa base.
- A SPEC-0118 consome a saída do `store` (a referência) e a do `copy`/`find`.

**Decisões (ADRs):** ADR-0028 — segredos numa skill própria, pelo prompt do gerenciador e só por cópia. Também valem o ADR-0007 e o ADR-0010 (fronteiras das skills irmãs, sem import entre skills).

**Regras de arquitetura a garantir (G3):** todas em `skills/neutrino-vault/tests/test_architecture.py`.
- Só biblioteca padrão, arquivo único e nenhum import de outra skill.
- Sem módulo de rede.
- Processo externo só em `run_adapter`.
- Nenhum comando proibido (`show`, `export`, `attachment-export`) na tabela `ADAPTERS`.
- Nenhum `input`, `getpass` ou leitura de `sys.stdin` no `vault.py`, e só as variáveis de ambiente da configuração e do sistema (`VAULT_CONFIG_HOME`, `HOME`, `USERPROFILE`, `PATH`, `PATHEXT`).

## 4. Decomposição
| Spec | Título | Tier | Tipo | Tamanho | Depende de | Consome contrato de |
|---|---|---|---|---|---|---|
| SPEC-0115 | neutrino-vault: fundação da skill (configuração local, doctor e registro no plugin) | full | feature | M | — | — |
| SPEC-0116 | neutrino-vault: store guarda credencial pelo prompt do gerenciador | full | feature | M | SPEC-0115 | — |
| SPEC-0117 | neutrino-vault: copy e find, recuperar sem mostrar | full | feature | S | SPEC-0116 | — |
| SPEC-0118 | neutrino-vault: fluxo do agente e referência no photon-brain | full | feature | M | SPEC-0117 | — |

A SPEC-0116 e a SPEC-0117 mexem no mesmo `vault.py`, por isso andam em sequência.

## 5. Estratégia de Entrega
- **Ambientes:** não há servidor. Cada filha entra no plugin `fermion` por PR com a `version` do `.claude-plugin/plugin.json` subida (SPEC-0056), e chega a quem usa por `claude plugin update`.
- **Entrega por onda:** uma filha por onda, cada uma utilizável sozinha:
  - depois da 0115, o `doctor` já diz o que falta configurar;
  - depois da 0116, já dá para guardar;
  - depois da 0117, já dá para recuperar;
  - a 0118 ensina o fluxo ao agente.
- **Feature flags:** N/A. A skill só age quando a pessoa a configura (`init`); sem configuração, o SessionStart não a anuncia.
- **Rollback:** reverter o merge da filha. Como a configuração local é só leitura de caminhos, voltar a versão não deixa dado para trás, e o cofre da pessoa não é alterado pelo rollback.
- **Métricas de sucesso pós-release:** uso real pelo thomas nas duas semanas seguintes ao fechamento.
  - Guardar e recuperar credenciais do trabalho pelo agente, sem colar valor no chat.
  - O `doctor` com OK em todas as máquinas configuradas.

## 6. Riscos & Mitigações
- **O agente roda o `store` sem terminal e o processo fica esperando o prompt.** Mitigação: sem TTY o `vault.py` sai com 3 antes de chamar o gerenciador e imprime o comando para a pessoa (SPEC-0116:UT-02).
- **A pessoa cola a senha no chat.** Mitigação: o `SKILL.md` manda não repetir o valor, não passá-lo a nenhum comando e orientar a guardar pelo prompt e considerar trocar a senha (SPEC-0118).
- **O valor aparece em argumento de processo (`ps`).** Mitigação: o adaptador só usa `-p` e `-g`, e um texto com cara de segredo em outro campo é recusado (SPEC-0116:UT-04). O teste de arquitetura vigia leituras de segredo.
- **Uma versão diferente do `keepassxc-cli` muda as opções.** Mitigação: o `doctor` mostra a versão (`--version`) e avisa abaixo da 2.7. O contrato do adaptador está em `references/adapters.md`.
- **A área de transferência fica com o valor.** Mitigação: o `clip` do gerenciador limpa depois de `clip_seconds` (padrão 10, de 1 a 120).

## 7. Critérios de Aceite do Épico
- [ ] Numa máquina com a configuração feita, o `doctor` mostra o gerenciador, o banco e a CLI encontrados, e um item que falta como ERRO com a correção — SPEC-0115:IT-01
- [ ] O `store` num terminal guarda a entrada pelo prompt do gerenciador e imprime a referência. Sem terminal, sai com 3 sem rodar nada e imprime o comando — SPEC-0116:IT-01
- [ ] O `copy` copia o atributo pedido com o tempo configurado, e o `find` lista só os caminhos. Nenhum comando mostra valor — SPEC-0117:IT-01
- [ ] O fluxo do agente leva da frase "guarda essas credenciais" até a `secret-ref` na photon-brain, com a referência do `store` — SPEC-0118:IT-01

## 8. Questões em Aberto
- [x] Onde fica a capacidade: na photon-brain ou numa skill nova? — Skill nova do Fermion, usada pelas outras (thomas, 2026-12-01).
- [x] Qual o primeiro gerenciador? — KeePassXC. As outras escolhas ficam por configuração e adaptador, porque o Fermion é sempre agnóstico (thomas, 2026-12-01).
- [x] Recuperar é mostrar ou copiar? — Só copiar (thomas, 2026-12-01).
- [x] Nome da skill? — `neutrino-vault` (thomas, 2026-12-01).
- [x] Prioridade? — Antes de terminar a SPEC-0093, que fica pausada (thomas, 2026-12-01).

## 9. Aprovação (H1)
Uma aprovação humana cobre o épico e as specs filhas apresentadas junto com ele. Registrada no frontmatter (`approved_by`, `approved_at`) do épico e de cada filha.

## 10. Registro de Impedimentos
<!-- Problemas que envolvem várias filhas. Impedimento que trava uma filha específica vai na própria filha. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 11. Relatório de Entrega
<!-- Preenchido ao fechar o épico. `spec_graph.py report SPEC-0114` ajuda a montar. -->

## 12. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda, aprovada pelo humano. -->
| Versão | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
