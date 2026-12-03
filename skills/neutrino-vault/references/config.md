# Configuração local da neutrino-vault

A configuração é **desta máquina**: o caminho do banco muda de uma máquina para outra e nunca vai para um repositório (ADR-0028, ADR-0010).

## Onde fica

- `$VAULT_CONFIG_HOME/config.yml`, quando a variável `VAULT_CONFIG_HOME` está definida;
- senão `~/.config/neutrino-vault/config.yml`.

Quem grava é o `vault.py init`; `config` e `doctor` só leem.

## Chaves

```yaml
manager: keepassxc                 # obrigatória; um adaptador de ADAPTERS (references/adapters.md)
database: ~/Cofres/pessoal.kdbx    # obrigatória; caminho do banco (~ expandido)
key_file: ~/Cofres/pessoal.keyx    # opcional; caminho do arquivo de chave
cli: /caminho/keepassxc-cli        # opcional; sem ele: PATH (binary do adaptador), depois known_paths
clip_seconds: 10                   # opcional; 1..120; padrão 10
```

| Chave | Obrigatória | O que é |
|---|---|---|
| `manager` | sim | O gerenciador de senhas; precisa ter adaptador (hoje só `keepassxc`). |
| `database` | sim | Caminho do arquivo do banco; `~` é expandido. O `doctor` dá ERRO se ele não existe ou não é arquivo. |
| `key_file` | não | Caminho do arquivo de chave do banco; o `doctor` dá ERRO se ele não existe. |
| `cli` | não | Caminho da CLI do gerenciador. Sem ele, o `vault.py` procura o `binary` do adaptador no PATH e depois os `known_paths`. |
| `clip_seconds` | não | Quantos segundos a cópia fica na área de transferência; de 1..120, padrão 10. |

O formato é YAML simples: uma `chave: valor` por linha, comentários com `#` e valores entre aspas quando preciso.

## Recusas

A configuração guarda **só caminhos, nomes e números**. Qualquer erro sai com 2 e a mensagem cita a chave, nunca o valor:

- **Nome de credencial:** uma chave cujo nome contém `password`, `senha`, `passwd`, `token`, `secret`, `segredo`, `master` ou `pin` (sem diferenciar maiúsculas) é recusada com `a configuração guarda só caminhos e números: tire a chave <k>`. A senha mestra nunca é guardada pela skill.
- **Gerenciador sem adaptador:** `gerenciador sem adaptador: <m> (existem: keepassxc)`.
- **Chave desconhecida:** `chave desconhecida: <k>` (só as cinco chaves acima existem).
- **Faixa:** `clip_seconds fora de 1..120`.
- **Falta a chave obrigatória:** `falta a chave obrigatória: <k>` (`manager` ou `database`).
- **Caminho inválido:** `caminho inválido na chave <k>` quando `database`, `key_file` ou `cli` não dá para expandir (por exemplo `~usuarioinexistente/...`).
- **Chave repetida:** `chave repetida: <k>` quando a mesma chave aparece duas vezes no arquivo.

O `init` aplica as mesmas regras aos valores antes de gravar: com um valor inválido (`--database ""`, caminho inválido, `--clip-seconds` fora da faixa) ele sai com 2 sem gravar nada. O arquivo é lido como UTF-8 e aceita BOM no começo (como o Bloco de Notas grava).

Sem o arquivo, `config` e `doctor` saem com 3 e a orientação: `neutrino-vault não está configurado nesta máquina: rode vault.py init --manager keepassxc --database <caminho>`.
