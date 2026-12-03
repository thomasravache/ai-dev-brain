"""Dublê do `keepassxc-cli` para as suítes da neutrino-vault (SPEC-0115).

`make_fake_cli(folder, version="2.7.11", sleep=0, exit_code=0)` grava em `folder` um script Python executável chamado
`keepassxc-cli` (shebang com o interpretador atual) que:
- acrescenta o argv recebido (sem o nome do programa) como uma linha JSON em `<folder>/keepassxc-cli.argv.jsonl`;
- dorme `sleep` segundos (o caso da CLI que trava);
- com `--version`, imprime `version` e sai com `exit_code`; com outra operação, só sai com `exit_code`.

Nunca abre banco, nunca lê stdin, nunca usa rede. O KeePassXC real nunca é chamado pelos testes.
"""
import json
import os
import stat
import sys
from pathlib import Path

CLI_NAME = "keepassxc-cli"
ARGV_LOG = CLI_NAME + ".argv.jsonl"

_TEMPLATE = '''#!{python}
import json
import sys
import time

with open({log!r}, "a", encoding="utf-8") as stream:
    stream.write(json.dumps(sys.argv[1:]) + "\\n")
time.sleep({sleep!r})
if sys.argv[1:2] == ["--version"]:
    print({version!r})
sys.exit({exit_code!r})
'''


def make_fake_cli(folder, version="2.7.11", sleep=0, exit_code=0, name=CLI_NAME):
    """Cria a CLI falsa em `folder` (criada se preciso) e devolve o caminho dela."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(_TEMPLATE.format(python=sys.executable, log=str(folder / ARGV_LOG), sleep=sleep,
                                     version=version, exit_code=exit_code), encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def recorded_argv(folder):
    """Lista dos argv que a CLI falsa de `folder` recebeu, na ordem."""
    log = Path(folder) / ARGV_LOG
    if not log.is_file():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]


def path_with(*folders):
    """Valor de PATH só com as pastas dadas: nenhum keepassxc-cli real da máquina entra no teste."""
    return os.pathsep.join(str(Path(folder)) for folder in folders)
