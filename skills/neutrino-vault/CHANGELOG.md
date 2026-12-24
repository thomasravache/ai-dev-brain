# Changelog

Todas as mudanças relevantes da skill `neutrino-vault` são documentadas aqui. Este arquivo viaja com a skill (fica na
pasta dela).

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
As versões são as de `VAULT_VERSION` (`AAAA.MM.N`), uma seção por versão, a mais nova primeiro (ADR-0028).
Cada entrada cita a spec de origem (`SPEC-NNNN`).

## [Unreleased]

## [2026.12.4] - 2026-12-24

### Changed
- `SKILL.md` e `references/adapters.md`: fluxos de copiar e achar, que entraram depois da troca de versão da 2026.12.3 (SPEC-0117). Nenhum comando muda.

## [2026.12.3] - 2026-12-16

### Added
- Comando `copy ENTRADA|REF [--attribute password|username|url|totp] [--seconds N] [--json]`: copia um atributo da entrada para a área de transferência pelo `keepassxc-cli clip`, que a limpa depois de `--seconds` (padrão `clip_seconds`); aceita a referência `keepass://GRUPO/TITULO` e recusa a de outro gerenciador com exit 2 (SPEC-0117, ADR-0028).
- Comando `find TERMO [--json]`: acha entradas pelo `keepassxc-cli search` e imprime só os caminhos (as linhas que começam com `/`); qualquer outra linha da CLI é descartada (SPEC-0117).
- `copy` e `find` só rodam num terminal interativo: sem ele, saem com 3 e imprimem a linha de comando para a pessoa rodar num terminal à parte (SPEC-0117).
- `run_adapter` ganha `capture_stdout`: só o stdout vem por pipe, e stdin e stderr continuam com o terminal (SPEC-0117).
- `SKILL.md` com os fluxos de copiar e achar (o `copy` com um título sem grupo casa a primeira entrada com esse título em qualquer grupo: prefira `GRUPO/TITULO` ou rode o `find` antes e use o caminho exatamente como ele devolveu, com a `/` do começo), e `references/adapters.md` com o mapeamento de `clip` e `search` (SPEC-0117).

## [2026.12.2] - 2026-12-11

### Added
- Comando `store --title T [--group G] [--username U] [--url URL] [--notes N] (--prompt | --generate [--length N]) [--json]`: guarda uma credencial pelo `keepassxc-cli add`, com o valor digitado no prompt do gerenciador (`-p`) ou gerado por ele (`-g`); só roda num terminal interativo (sem ele, sai com 3 e imprime a linha de comando) e devolve a referência `keepass://GRUPO/TITULO` (SPEC-0116, ADR-0028).
- Detector de segredo `looks_secret` (expressões copiadas da photon-brain, mais blocos PEM): campo do `store` com cara de segredo sai com 2 sem repetir o valor (SPEC-0116).
- `SKILL.md` com o fluxo de guardar e `references/adapters.md` com o mapeamento do `add` às opções do `keepassxc-cli` 2.7 (SPEC-0116).
- Erro de argumento (opção desconhecida, abreviada ou ambígua, valor solto ou no lugar errado, `--length` não numérico) sai com 2 com o uso do comando e uma mensagem fixa, sem nunca repetir texto da linha de comando, para um segredo digitado por engano não vazar (SPEC-0116).

## [2026.12.1] - 2026-12-03

### Added
- Skill nova `neutrino-vault`, com o `scripts/vault.py` (arquivo único, só biblioteca padrão, sem rede) (SPEC-0115, ADR-0028).
- Configuração local da máquina em `$VAULT_CONFIG_HOME/config.yml` ou `~/.config/neutrino-vault/config.yml`, com as chaves `manager`, `database`, `key_file`, `cli` e `clip_seconds`; recusa chave com nome de credencial sem repetir o valor (SPEC-0115).
- Comandos `init`, `config [--json]` e `doctor [--json]` (SPEC-0115).
- Tabela `ADAPTERS` com o adaptador `keepassxc` (esquema `keepass`; operações `version`, `add`, `clip` e `search`) e a função única `run_adapter`, sem shell (SPEC-0115).
- `references/config.md` e `references/adapters.md` (SPEC-0115).
- Caminho que não dá para expandir em `database`, `key_file` ou `cli` sai com 2 (`caminho inválido na chave <k>`) e chave repetida no `config.yml` sai com 2 (`chave repetida: <k>`), sem repetir o valor; o `config.yml` aceita BOM UTF-8; o `init` valida os valores com as regras do `config` antes de gravar (SPEC-0115).
