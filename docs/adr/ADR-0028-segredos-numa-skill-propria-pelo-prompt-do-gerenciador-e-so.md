---
id: ADR-0028
title: Segredos numa skill própria, pelo prompt do gerenciador e só por cópia
status: accepted
origin: decision
date: 2026-12-01
pillars: [segredos-dados, arquitetura]
decision_makers: [thomas]
consulted: []
informed: []
supersedes:
superseded_by:
enforced_by: skills/neutrino-vault/tests/test_architecture.py (regras em skills/neutrino-vault/tests/vault_architecture_rules.py)
---

# ADR-0028 — Segredos numa skill própria, pelo prompt do gerenciador e só por cópia

## Contexto e Problema
A pessoa quer pedir ao agente "guarda essas credenciais do trabalho pra mim" e, depois, "me dá a senha do X". Hoje o Fermion só aponta para o segredo:
- a photon-brain grava uma nota `secret-ref` que diz em que entrada do gerenciador de senhas o segredo está, sem o valor (`references/confidential.md`);
- a boson-atlas guarda credenciais só pelo nome (ADR-0010).

Ninguém guarda o valor nem o recupera. Falta decidir três coisas:
- onde fica essa capacidade;
- como o valor chega ao cofre sem passar pelo agente;
- como a pessoa recebe o valor de volta.

Tudo isso precisa funcionar com qualquer gerenciador de senhas, sistema operacional ou agente.

## Direcionadores da Decisão
- **O Fermion é agnóstico e configurável.** Nenhuma ferramenta é fixa: a escolha vem da configuração local da máquina, e cada ferramenta entra por um adaptador.
- **O valor do segredo nunca passa pelo agente.** Ele não aparece no chat, na linha de comando (o `ps` mostra os argumentos), em variável de ambiente, em arquivo nem em stdin canalizado pelo agente. O que entra no chat fica no histórico, e nenhum cofre desfaz isso.
- **O agente não digita senha por ninguém.** Quem digita a senha mestra e o valor do segredo é a pessoa, no prompt do próprio gerenciador.
- **Biblioteca padrão, sem rede** (como no ADR-0007 da photon-brain): quem fala com o cofre é a CLI oficial do gerenciador.
- **Mesmo modelo de configuração das outras skills:** camada local por máquina, como na boson-atlas (ADR-0010) e na photon-brain, e o `doctor` mostra o que falta.

## Opções Consideradas
- **A — Skill própria (`neutrino-vault`) que orquestra a CLI do gerenciador num terminal interativo.**
  - O script monta e roda o comando do gerenciador com o terminal da pessoa; o próprio gerenciador pede a senha mestra e o valor em prompt escondido.
  - Recuperar é só copiar para a área de transferência, com tempo para limpar.
  - Cada gerenciador é um adaptador declarado; o primeiro é o KeePassXC.
- **B — Comando novo dentro da photon-brain.** O mesmo mecanismo, mas no `brain.py`.
- **C — Cofre próprio do Fermion.** Os valores ficam criptografados num arquivo, dentro do vault ou ao lado dele, com uma chave guardada na máquina.

## Resultado da Decisão
**Opção escolhida:** "A".
- **Contra a B:** credencial é assunto de várias skills (photon-brain, boson-atlas, servidores MCP), não só do segundo cérebro. Colocar o mecanismo no `brain.py` prenderia as outras skills à photon-brain.
- **Contra a C:** seria um cofre caseiro concorrendo com gerenciadores auditados. A chave teria que estar em cada máquina, e o arquivo viajaria pelo provedor de sincronização.

### Regras
1. **Comandos que mexem no cofre (`store`, `copy`, `find`) exigem terminal interativo** (stdin e stdout em TTY). Sem TTY, o script não roda nada: sai com 3 e imprime a linha de comando exata para a pessoa rodar num terminal. Assim o shell não interativo do agente nunca consegue canalizar um valor. `config` e `doctor` só leem a configuração e rodam em qualquer lugar.
2. **O valor do segredo nunca é parâmetro do script nem do adaptador:**
   - não existe opção, variável de ambiente ou leitura de stdin para ele;
   - o adaptador só usa os modos do gerenciador que pedem o valor no próprio terminal (`-p`) ou o geram lá dentro (`-g`);
   - texto que parece segredo em título, usuário, URL ou notas é recusado com exit 2, sem repetir o valor.
3. **Recuperar é copiar.** O adaptador só usa o comando de cópia do gerenciador (`clip`), com tempo configurável para limpar. Comandos que mostram ou exportam valores (`show`, `export`, `attachment-export` e equivalentes) nunca estão na tabela do adaptador. O `find` mostra só os caminhos das entradas.
4. **A senha mestra nunca é guardada pela skill.** A configuração aceita só caminhos (banco, arquivo de chave, CLI) e números, e recusa chaves com nome de credencial (`password`, `token`, `secret` e variações).
5. **Adaptador por gerenciador, escolhido na configuração local** (`manager:`). O adaptador é uma tabela de comandos permitidos e não faz rede. Gerenciador sem adaptador é erro de configuração com a lista dos que existem.
   - **Primeiro adaptador:** `keepassxc` (KeePassXC 2.7, `keepassxc-cli`).
   - **Próximos:** como adicionar outro está em `references/adapters.md`. Bitwarden (`bw`) e 1Password (`op`) ficam para specs futuras.
6. **Integração com as outras skills só por texto.**
   - O `store` devolve a referência `<esquema>://<grupo>/<título>` (o esquema do KeePassXC é `keepass`). A photon-brain grava essa referência numa `secret-ref` com o próprio `brain.py`.
   - Nenhuma skill importa código de outra.

### Consequências
- **Boa:** o segredo vai do teclado da pessoa direto para o cofre dela, e volta para a área de transferência sem aparecer na tela, no chat ou no histórico do terminal.
- **Boa:** para trocar de gerenciador, basta mudar a configuração e escrever um adaptador. O fluxo do agente não muda.
- **Ruim:** a pessoa digita a senha mestra a cada operação. A skill não guarda sessão nem destrava o cofre sozinha.
- **Ruim:** numa sessão sem terminal interativo (nuvem, celular, conector), a skill só entrega o comando para a pessoa rodar.
- **Ruim:** se a pessoa colar o segredo no chat mesmo assim, ele já vazou para a conversa. A skill só pode orientar a guardar pelo prompt e a considerar trocar a senha.

### Confirmação (G3)
`skills/neutrino-vault/tests/test_architecture.py` (com as regras em `vault_architecture_rules.py`, no padrão de `skills/photon-brain/tests/brain_architecture_rules.py`) reprova:
- módulo de rede ou de terceiros no `vault.py`;
- um comando proibido (`show`, `export`, `attachment-export`) na tabela de qualquer adaptador;
- qualquer chamada a `subprocess` fora da função única de execução do adaptador;
- leitura de valor de segredo por argumento, variável de ambiente ou stdin.

## Prós e Contras das Opções
| Critério (peso) | A | B | C |
|---|---|---|---|
| Valor nunca passa pelo agente (3) | sim | sim | depende do fluxo |
| Agnóstica de gerenciador (3) | sim, por adaptador | sim, por adaptador | não, cofre próprio |
| Serve a várias skills (2) | sim | não | sim |
| Segurança auditada do cofre (2) | do gerenciador | do gerenciador | caseira |
| Esforço (1) | médio | médio | alto |

## Mais Informações
- Opções do `keepassxc-cli` 2.7.11 conferidas no `--help` local em 2026-12-01:
  - `add`, com `-u`, `--url`, `--notes`, `-p` (pede a senha), `-g` e `-L` (gera a senha);
  - `clip`, com `-a` (atributo) e tempo em segundos;
  - `search`, `ls` e `mkdir`;
  - todos com `-k` (arquivo de chave) e `--no-password`.
- A documentação oficial (keepassxc.org/docs) não foi consultada nesta data.
- Relacionados: ADR-0007 (photon-brain sem rede), ADR-0010 (credenciais só pelo nome), ADR-0027 (integrações por orientação e configuração).
