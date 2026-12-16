"""Dublê do `keepassxc-cli` para as suítes da neutrino-vault (SPEC-0115).

`make_fake_cli(folder, version="2.7.11", sleep=0, exit_code=0)` grava em `folder` um script Python executável chamado
`keepassxc-cli` (shebang com o interpretador atual) que:
- acrescenta o argv recebido (sem o nome do programa) como uma linha JSON em `<folder>/keepassxc-cli.argv.jsonl`;
- dorme `sleep` segundos (o caso da CLI que trava);
- com `--version`, imprime `version` e sai com `exit_code`; com outra operação, só sai com `exit_code`.

Nunca abre banco, nunca lê stdin, nunca usa rede. O KeePassXC real nunca é chamado pelos testes.

Para o `store` (SPEC-0116):
- `make_store_cli(folder)` grava em `folder` outro `keepassxc-cli` falso, que acrescenta a
  `<folder>/keepassxc-cli.calls.jsonl` uma linha JSON {"argv": [...], "stdin_tty": os.isatty(0)} e sai com o código
  da variável de ambiente `FAKE_KEEPASSXC_EXIT` (padrão 0). `recorded_calls(folder)` devolve essas linhas.
- Fora do `--version`, essa CLI imprime no stdout o texto de `FAKE_KEEPASSXC_STDOUT` (vazio por padrão): é a saída
  do `search` que o teste configura (SPEC-0117).
- `run_in_pty(argv, env, cwd, timeout)` roda um processo dentro de um pseudo-terminal (`pty.fork`, só POSIX) e
  devolve (exit, saída do terminal).
"""
import json
import os
import select
import signal
import stat
import sys
import time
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


# ---------------------------------------------------------------- store (SPEC-0116)

CALLS_LOG = CLI_NAME + ".calls.jsonl"
EXIT_ENV = "FAKE_KEEPASSXC_EXIT"
STDOUT_ENV = "FAKE_KEEPASSXC_STDOUT"  # texto que a CLI falsa imprime no stdout (o `search` da SPEC-0117)

_STORE_TEMPLATE = '''#!{python}
import json
import os
import sys

with open({log!r}, "a", encoding="utf-8") as stream:
    stream.write(json.dumps({{"argv": sys.argv[1:], "stdin_tty": os.isatty(0)}}) + "\\n")
if sys.argv[1:2] == ["--version"]:
    print("2.7.11")
else:
    sys.stdout.write(os.environ.get({stdout_env!r}, ""))
    sys.stdout.flush()
sys.exit(int(os.environ.get({exit_env!r}, "0") or "0"))
'''


def make_store_cli(folder, name=CLI_NAME):
    """Cria em `folder` a CLI falsa do store (grava argv e stdin_tty; exit de FAKE_KEEPASSXC_EXIT)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(_STORE_TEMPLATE.format(python=sys.executable, log=str(folder / CALLS_LOG), exit_env=EXIT_ENV,
                                          stdout_env=STDOUT_ENV),
                    encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def recorded_calls(folder):
    """Lista de {"argv", "stdin_tty"} que a CLI falsa do store de `folder` recebeu, na ordem."""
    log = Path(folder) / CALLS_LOG
    if not log.is_file():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_in_pty(argv, env, cwd=None, timeout=30):
    """(exit, saída) de `argv` rodado num pseudo-terminal novo: stdin, stdout e stderr do filho são o terminal.

    Só POSIX (`pty.fork`). Passou de `timeout` segundos: o filho é morto e o exit vira -9."""
    import pty  # só POSIX: importado aqui para o módulo carregar no Windows

    pid, master = pty.fork()
    if pid == 0:  # filho
        try:
            if cwd:
                os.chdir(str(cwd))
            os.execve(str(argv[0]), [str(a) for a in argv], env)
        finally:
            os._exit(127)
    chunks = []
    deadline = time.monotonic() + timeout
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                os.kill(pid, signal.SIGKILL)
                break
            ready, _, _ = select.select([master], [], [], min(remaining, 0.5))
            if not ready:
                continue
            try:
                data = os.read(master, 4096)
            except OSError:  # EIO: o filho fechou o terminal
                break
            if not data:
                break
            chunks.append(data)
    finally:
        _, status = os.waitpid(pid, 0)
        os.close(master)
    if os.WIFEXITED(status):
        code = os.WEXITSTATUS(status)
    else:
        code = -os.WTERMSIG(status) if os.WIFSIGNALED(status) else -1
    return code, b"".join(chunks).decode("utf-8", "replace").replace("\r\n", "\n")
