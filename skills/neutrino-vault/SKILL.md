---
name: neutrino-vault
description: >-
  Cofre de credenciais pelo gerenciador de senhas da pessoa (KeePassXC hoje, outros por adaptador): guarda e copia credenciais sem que o valor do segredo passe pelo agente, pelo chat, pela linha de comando ou por arquivo. Use quando o usuário quiser configurar o cofre nesta máquina (onboarding: qual gerenciador, onde fica o banco, arquivo de chave, CLI e tempo da cópia), ver a configuração (config) ou diagnosticar o que falta (doctor), e sempre que pedir para guardar uma credencial ("guarda essas credenciais do trabalho pra mim") ou recuperar uma ("me dá a senha do X"). O valor de um segredo nunca passa pelo chat: quem digita é a pessoa, no prompt do próprio gerenciador.
---

# Neutrino Vault

Você ajuda a pessoa a guardar e recuperar credenciais no **gerenciador de senhas dela**, sem nunca ver o valor. O `vault.py` só monta e roda o comando da CLI oficial do gerenciador; quem digita a senha mestra e o valor do segredo é a pessoa, no prompt do próprio gerenciador (ADR-0028).

A skill é **agnóstica de gerenciador, de sistema operacional e de agente**: o gerenciador vem da configuração local (`manager:`) e entra por um adaptador declarado (`references/adapters.md`). O primeiro adaptador é o `keepassxc` (KeePassXC 2.7 ou mais novo, `keepassxc-cli`). O `vault.py` só precisa de Python 3.9+ e não usa rede.

## Regra de ouro

**O valor de um segredo nunca passa pelo chat.** Nem pela linha de comando, variável de ambiente, arquivo ou stdin canalizado pelo agente.

- Nunca peça a senha, o token ou a senha mestra à pessoa. Se ela colar um segredo na conversa, não o repita nem o use: oriente a guardá-lo pelo prompt do gerenciador e a considerar trocá-lo, porque ele já ficou no histórico.
- Recuperar é **copiar** para a área de transferência, com tempo para limpar (`clip_seconds`). Nenhum comando da skill mostra o valor de um segredo: nada que mostra ou exporta valores é permitido.

## Ferramenta

Rode `python3 <skill-dir>/scripts/vault.py <comando>`, onde `<skill-dir>` é a pasta deste `SKILL.md`.

| Comando | Uso |
|---|---|
| `vault.py init --manager keepassxc --database CAMINHO [--key-file CAMINHO] [--cli CAMINHO] [--clip-seconds N] [--force] [--json]` | Grava a configuração local desta máquina (`$VAULT_CONFIG_HOME/config.yml`, senão `~/.config/neutrino-vault/config.yml`) e imprime o caminho. Arquivo existente sem `--force` sai com 2 (`já existe: <caminho> (use --force)`). Gerenciador sem adaptador ou `--clip-seconds` fora de 1..120 sai com 2 sem gravar. |
| `vault.py config [--json]` | Configuração efetiva: os padrões (`clip_seconds` 10) e a CLI resolvida (a de `cli`, senão o PATH, senão os locais conhecidos do adaptador). Exit 3 sem configuração; exit 2 com configuração inválida. |
| `vault.py doctor [--json]` | Uma linha `OK\|AVISO\|ERRO <item> — <detalhe>` por item, nesta ordem: `config`, `manager`, `database`, `key_file` (só se configurado), `cli` (caminho e versão; roda só `--version`, com timeout de 10 s) e `clip_seconds`. Exit 0 sem ERRO, 1 com ERRO, 3 sem configuração. |
| `vault.py store --title TITULO [--group GRUPO] [--username U] [--url URL] [--notes TEXTO] (--prompt \| --generate [--length N]) [--json]` | Guarda uma credencial no cofre (veja **Guardar uma credencial**). Só roda num terminal interativo; imprime `ref: keepass://GRUPO/TITULO`. Exit 0 guardou, 1 o gerenciador não guardou, 2 campo inválido ou com cara de segredo, 3 sem terminal interativo ou sem configuração. |
| `vault.py copy ENTRADA\|REF [--attribute password\|username\|url\|totp] [--seconds N] [--json]` | Copia um atributo da entrada para a área de transferência, pelo gerenciador (veja **Copiar uma credencial**). Só roda num terminal interativo; imprime `copiado: <atributo> de <ENTRADA> (a área de transferência limpa em N s)`. Exit 0 copiou, 1 o gerenciador não copiou, 2 referência de outro gerenciador ou opção inválida, 3 sem terminal interativo ou sem configuração. |
| `vault.py find TERMO [--json]` | Acha entradas e imprime só os caminhos, um por linha (veja **Achar uma entrada**). Só roda num terminal interativo. Exit 0 achou, 1 nada achado ou senha mestra errada, 2 termo inválido, 3 sem terminal interativo ou sem configuração. |

Chaves e recusas da configuração: `references/config.md`. Contrato do adaptador e operações permitidas e proibidas: `references/adapters.md`.

## Antes de qualquer fluxo

Rode sempre `vault.py config` antes, em toda conversa; não confie na memória:

- **Exit 0** → siga o fluxo pedido.
- **Exit 3** ("neutrino-vault não está configurado nesta máquina") → faça o onboarding abaixo.
- **Exit 2** (configuração inválida) → mostre a mensagem. Se ela pede para tirar uma chave com nome de credencial, peça para a pessoa apagar essa linha do `config.yml`; nunca leia nem copie o valor.
- **Valores estranhos** → rode `vault.py doctor` e mostre o resultado.

## Onboarding (exit 3)

Converse com a pessoa; o `vault.py init` não é interativo e recebe tudo por flags.

1. **Gerenciador:** pergunte qual usa. Hoje só existe o adaptador `keepassxc`; outro gerenciador ainda não é suportado (diga isso e pare).
2. **Banco:** pergunte o caminho do arquivo `.kdbx` (`--database`). Se a pessoa ainda não tem um, peça para ela criar no KeePassXC; a skill não cria cofres.
3. **Arquivo de chave (opcional):** se o banco usa um, o caminho dele (`--key-file`).
4. **CLI (opcional):** só se o `keepassxc-cli` não estiver no PATH nem nos locais conhecidos (`--cli`).
5. Rode `vault.py init --manager keepassxc --database <caminho> [...]` e depois `vault.py doctor`. Mostre os ERRO e AVISO e como resolver cada um.

A senha mestra nunca entra na configuração: a pessoa a digita no prompt do KeePassXC a cada operação.

## Guardar uma credencial (`store`)

Quando a pessoa pede "guarda essas credenciais pra mim", o agente **nunca pede o valor** do segredo (senha, token, PIN): ele passa ao `vault.py store` só o que não é segredo, e o valor é digitado ou gerado dentro do próprio gerenciador. Uma chamada por credencial.

1. Combine com a pessoa o **título** (`--title`, 1..100 caracteres, sem `/`), o **grupo** (`--group`, ex.: `Trabalho` ou `Trabalho/Sistemas`; sem ele, a raiz do banco) e, se houver, **usuário** (`--username`), **URL** (`--url`) e **notas** (`--notes`). O grupo precisa existir no cofre: a skill não cria grupos (peça para a pessoa criar no app).
2. Escolha o modo:
   - `--prompt`: a pessoa digita o valor no prompt escondido do `keepassxc-cli`;
   - `--generate [--length N]`: o próprio gerenciador gera o valor (padrão 24, de 8 a 128 caracteres), com letras, números e símbolos.
3. O `store` **só roda num terminal interativo**, porque o gerenciador pede a senha mestra e o valor lá. Se o agente não tem terminal interativo (o caso comum), o comando sai com 3 e imprime a linha completa: mostre essa linha à pessoa e peça para ela rodar num terminal à parte, fora do Claude Code (outra janela de terminal; o modo de comando do próprio agente também roda sem terminal interativo, e o `store` sairia com 3 de novo). Nunca canalize nada para o stdin dele.
4. A referência é determinística: `keepass://GRUPO/TITULO` (sem grupo: `keepass://TITULO`), com os mesmos valores de `--group` e `--title`. O agente monta a referência a partir deles, sem precisar ver a saída do `store` (que roda no terminal da pessoa); a pessoa só confirma que o gerenciador guardou a entrada. O `store` também a imprime no fim (`ref: keepass://GRUPO/TITULO`; com `--json`: `ref`, `entry`, `manager` e `generated`). É essa referência, e nunca o valor, que pode ir para uma nota (por exemplo, na photon-brain).

Recusas (exit 2, nada roda):

- texto com cara de segredo em qualquer campo (`senha: ...`, `token=...`, token de provedor, `PIN 1234`, bloco PEM): `isso parece um segredo em --<campo>`. A mensagem não repete o valor; o valor vai só no prompt do gerenciador (`--prompt`);
- título ou segmento de grupo vazio, longo, com `/`, caractere de controle ou espaço nas pontas; usuário, URL ou notas com mais de 500 caracteres; quebra de linha fora das notas;
- os dois modos juntos, nenhum modo, ou `--length` sem `--generate` ou fora de 8..128.

Exit 1 quando o gerenciador não guarda (senha mestra errada, entrada que já existe, grupo que não existe): a mensagem dele aparece acima da orientação, e o `store` não tenta de novo.

Usuário, URL e notas vão em argumento para o `keepassxc-cli` (não são segredos, mas aparecem na lista de processos enquanto ele roda): **não ponha dado pessoal sensível nas notas** (documento, dado de saúde, endereço); deixe isso para o próprio app do gerenciador.

## Copiar uma credencial (`copy`)

Quando a pessoa pede "me dá a senha do X", o agente nunca mostra nem lê o valor: o `vault.py copy` pede ao gerenciador que copie o atributo para a área de transferência, e o próprio gerenciador a limpa depois do tempo combinado.

1. Identifique a entrada pelo caminho completo, com o grupo: `GRUPO/TITULO` ou a referência `keepass://GRUPO/TITULO` guardada numa nota. Um `TITULO` sozinho, sem grupo, casa a primeira entrada com esse título em qualquer grupo (o `keepassxc-cli` procura primeiro no topo do banco e depois desce pelos grupos), então pode copiar a entrada errada quando há títulos repetidos. Na dúvida, ou com títulos repetidos, rode o `find` antes e use o caminho que ele devolver. Uma referência de outro esquema (ex.: `bitwarden://...`) sai com 2 (`referência de outro gerenciador: <esquema> (configurado: keepass)`).
2. Escolha o atributo com `--attribute`: `password` (padrão), `username`, `url` ou `totp` (o código de seis dígitos do momento). Outro valor sai com 2.
3. `--seconds N` (1..120) muda o tempo até a área de transferência ser limpa; sem ele vale o `clip_seconds` da configuração (padrão 10).
4. O `copy` **só roda num terminal interativo**, porque o gerenciador pede a senha mestra lá. Sem terminal interativo, ele sai com 3 e imprime a linha completa: mostre essa linha e peça para a pessoa rodar num terminal à parte, fora do Claude Code.
5. Exit 0: `copiado: <atributo> de <ENTRADA> (a área de transferência limpa em N s)` (com `--json`: `copied`, `entry` e `seconds`). Diga à pessoa para colar onde precisa dentro desse tempo. Exit 1: o gerenciador não copiou (senha mestra errada ou caminho que não existe); a mensagem dele aparece acima da orientação.

## Achar uma entrada (`find`)

`vault.py find TERMO` (1..100 caracteres, sem caractere de controle) procura no cofre pelo `search` do gerenciador e imprime só os caminhos das entradas, um por linha (`/Trabalho/Sistema X`; com `--json`: `{"entries": [...]}`). Qualquer outra linha que o gerenciador imprimir é descartada: o `find` nunca mostra valor, usuário, URL nem notas. Também só roda num terminal interativo (sem ele, exit 3 e a linha para a pessoa rodar num terminal à parte). Exit 1 quando não há entrada para o termo ou a senha mestra não confere.

Use no `copy` o caminho exatamente como o `find` devolveu, com a `/` do começo (ex.: `vault.py copy "/Trabalho/Sistema X"`): com a `/`, o gerenciador casa só o caminho exato; sem ela, um título no topo do banco pode casar uma entrada de outro grupo. Nenhum comando da skill mostra o valor de um segredo: recuperar é sempre copiar.
