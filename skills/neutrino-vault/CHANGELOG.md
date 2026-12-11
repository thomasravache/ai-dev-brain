# Changelog

Todas as mudanças relevantes da skill `neutrino-vault` são documentadas aqui. Este arquivo viaja com a skill (fica na
pasta dela).

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
As versões são as de `VAULT_VERSION` (`AAAA.MM.N`), uma seção por versão, a mais nova primeiro (ADR-0028).
Cada entrada cita a spec de origem (`SPEC-NNNN`).

## [Unreleased]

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
