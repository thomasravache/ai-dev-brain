# Adaptadores de gerenciador de senhas

Cada gerenciador entra na neutrino-vault por um **adaptador**: uma entrada da tabela `ADAPTERS` no `scripts/vault.py`, escolhida pela chave `manager` da configuração local (ADR-0028, regra 5). O adaptador é só uma tabela de comandos permitidos: não tem código próprio, não faz rede e não é carregado de fora do arquivo único.

## Campos

| Campo | O que é |
|---|---|
| `scheme` | Esquema da referência devolvida ao guardar (`<scheme>://<grupo>/<título>`). |
| `binary` | Nome da CLI oficial do gerenciador, procurado no PATH. |
| `known_paths` | Locais conhecidos da CLI, tentados em ordem quando ela não está no PATH nem em `cli`. |
| `operations` | Tabela fechada: nome da operação → subcomando da CLI. Só o que está aqui pode rodar. |

## `keepassxc`

```python
"keepassxc": {
    "scheme": "keepass",
    "binary": "keepassxc-cli",
    "known_paths": ["/Applications/KeePassXC.app/Contents/MacOS/keepassxc-cli",
                    "C:\\Program Files\\KeePassXC\\keepassxc-cli.exe"],
    "operations": {"version": "--version", "add": "add", "clip": "clip", "search": "search"},
}
```

## Operações permitidas

- `version`: a única que roda sem terminal interativo, com a saída capturada e timeout de 10 s (o `doctor` usa).
- `add`: guarda uma entrada; o valor é pedido pelo próprio gerenciador (`-p`) ou gerado lá dentro (`-g`). Usada pela SPEC-0116.
- `clip`: copia um atributo para a área de transferência, com o tempo de `clip_seconds`. Usada pela SPEC-0117.
- `search`: acha entradas e mostra só os caminhos. Usada pela SPEC-0117.

## Operações proibidas

Comandos que mostram ou exportam valores nunca entram em `operations` de nenhum adaptador: `show`, `export`, `attachment-export` e equivalentes de outros gerenciadores. Os testes de arquitetura (`tests/vault_architecture_rules.py`) reprovam a tabela que os tiver.

## `run_adapter`

`run_adapter(adapter, operation, args, interactive)` é a **única** função do `vault.py` que roda processo externo:

- monta `[cli, subcomando, *args]`, sempre lista e nunca `shell=True`;
- interativo herda stdin, stdout e stderr do terminal da pessoa, que digita no prompt do gerenciador;
- não interativo captura a saída, com timeout de 10 s; só `version` roda assim;
- adaptador ou operação fora da tabela é erro antes de qualquer processo.

## Como adicionar um gerenciador

1. Escreva uma spec (o Bitwarden `bw` e o 1Password `op` ficaram para specs futuras).
2. Acrescente a entrada em `ADAPTERS` com os quatro campos, só com operações que pedem o valor no próprio terminal ou copiam para a área de transferência.
3. Documente aqui e no `references/config.md`, e rode os testes de arquitetura.
