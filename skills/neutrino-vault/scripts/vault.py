#!/usr/bin/env python3
"""neutrino-vault: cofre de credenciais pelo gerenciador de senhas da pessoa (SPEC-0115, ADR-0028).

    python3 scripts/vault.py init --manager keepassxc --database CAMINHO [--key-file CAMINHO] [--cli CAMINHO]
                                  [--clip-seconds N] [--force] [--json]
    python3 scripts/vault.py config [--json]
    python3 scripts/vault.py doctor [--json]

A configuração é local, por máquina: $VAULT_CONFIG_HOME/config.yml ou, sem a variável,
~/.config/neutrino-vault/config.yml (references/config.md). Ela guarda só caminhos, nomes e números, nunca o valor
de um segredo nem a senha mestra.

Cada gerenciador entra por um adaptador declarado em ADAPTERS (references/adapters.md): uma tabela fechada de
operações permitidas. `run_adapter` é a única função que roda processo externo, sempre com lista de argumentos e
sem shell. O valor de um segredo nunca passa pelo script: quem digita é a pessoa, no prompt do próprio gerenciador.

Exit: 0 ok; 1 doctor com ERRO; 2 erro de uso ou de configuração; 3 sem configuração.
Só biblioteca padrão, sem rede, Python 3.9+, arquivo único (o parser YAML mínimo é copiado das skills irmãs, não
importado: ADR-0010).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

VAULT_VERSION = "2026.12.1"

CONFIG_DIR = "neutrino-vault"
CONFIG_FILE = "config.yml"
CONFIG_KEYS = ("manager", "database", "key_file", "cli", "clip_seconds")
REQUIRED_KEYS = ("manager", "database")
CREDENTIAL_WORDS = ("password", "senha", "passwd", "token", "secret", "segredo", "master", "pin")
CLIP_DEFAULT = 10
CLIP_RANGE = (1, 120)
VERSION_TIMEOUT = 10
TESTED_VERSION = (2, 7)

NOT_CONFIGURED = ("neutrino-vault não está configurado nesta máquina: rode vault.py init --manager keepassxc "
                  "--database <caminho>")
CONFIG_HEADER = ("# neutrino-vault — configuração local desta máquina (references/config.md).\n"
                 "# Só caminhos e números: nunca a senha mestra nem o valor de um segredo.\n")

# Adaptadores dos gerenciadores de senha (references/adapters.md). `operations` é fechada: nenhum comando que mostra
# ou exporta valores entra aqui (ADR-0028, regra 3).
ADAPTERS = {
    "keepassxc": {
        "scheme": "keepass",
        "binary": "keepassxc-cli",
        "known_paths": ["/Applications/KeePassXC.app/Contents/MacOS/keepassxc-cli",
                        "C:\\Program Files\\KeePassXC\\keepassxc-cli.exe"],
        "operations": {"version": "--version", "add": "add", "clip": "clip", "search": "search"},
    },
}

KEY_RE = re.compile(r"^([^\s'\"#{}\[\],:][^:]*?)\s*:(?:\s+(.*))?$")
NEEDS_QUOTES_RE = re.compile(r":\s|:$|\s#|^[\[\]{}&*!|>'\"%@`,#?:-]|^\s|\s$|\"|\\")
VERSION_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")


class VaultError(Exception):
    """Erro com código de saída; a mensagem nunca repete o valor de uma chave da configuração."""

    def __init__(self, message, code=2):
        super().__init__(message)
        self.code = code


class DuplicateKeyError(ValueError):
    """Chave repetida no config.yml; a mensagem cita a chave, nunca o valor."""


# ---------------------------------------------------------------- yaml mínimo (copiado das skills irmãs)

def strip_comment(line: str) -> str:
    """Tira o comentário ` # ...` fora de aspas (linha só de comentário vira vazia)."""
    quote, previous, skip = None, "", False
    for i, char in enumerate(line):
        if skip:
            skip = False
        elif quote:
            escape = "\\" if quote == '"' else "'"
            if char == escape and (quote == '"' or line[i + 1:i + 2] == "'"):
                skip = True
            elif char == quote:
                quote = None
        elif char in "\"'" and previous in ("", ":"):
            quote = char
        elif char == "#" and (i == 0 or line[i - 1].isspace()):
            return line[:i].rstrip()
        if not char.isspace():
            previous = char
    return line.rstrip()


def parse_scalar(value: str) -> str:
    """Valor escalar: entre aspas (simples ou duplas) ou nu; sempre texto."""
    value = value.strip()
    if value[:1] == '"':
        match = re.fullmatch(r'"((?:[^"\\]|\\.)*)"', value)
        if not match:
            raise ValueError("aspas sem fechar")
        return json.loads(match.group(0))
    if value[:1] == "'":
        match = re.fullmatch(r"'((?:[^']|'')*)'", value)
        if not match:
            raise ValueError("aspas sem fechar")
        return match.group(1).replace("''", "'")
    if value[:1] in "[{":
        raise ValueError("valor composto")
    return value


def parse_yaml(text: str) -> dict:
    """Subconjunto plano do YAML: `chave: valor` no primeiro nível, comentários e aspas. A mensagem de erro cita só
    a linha, nunca o conteúdo (que pode ser um segredo colado por engano)."""
    data = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = strip_comment(raw)
        if not line.strip():
            continue
        match = KEY_RE.match(line)
        if line[:1].isspace() or not match:
            raise ValueError(f"linha {number} fora do formato chave: valor")
        key = match.group(1).strip()
        if key in data:
            raise DuplicateKeyError(f"chave repetida: {key}")
        try:
            data[key] = parse_scalar(match.group(2) or "")
        except ValueError as error:
            raise ValueError(f"linha {number}: {error}") from error
    return data


def fmt_scalar(value) -> str:
    value = "" if value is None else str(value)
    if value == "" or NEEDS_QUOTES_RE.search(value) or "\n" in value:
        return json.dumps(value, ensure_ascii=False)
    return value


# ---------------------------------------------------------------- configuração

def config_path() -> Path:
    override = os.environ.get("VAULT_CONFIG_HOME")
    folder = Path(override) if override else Path.home() / ".config" / CONFIG_DIR
    return folder / CONFIG_FILE


def expand(path, key) -> str:
    """Caminho com `~` expandido; `~usuario` que não existe vira VaultError citando a chave, nunca o valor."""
    try:
        return str(Path(str(path)).expanduser())
    except (RuntimeError, KeyError):
        raise VaultError(f"caminho inválido na chave {key}") from None


def is_credential_key(key: str) -> bool:
    lower = key.lower()
    return any(word in lower for word in CREDENTIAL_WORDS)


def check_manager(manager):
    if manager not in ADAPTERS:
        raise VaultError(f"gerenciador sem adaptador: {manager} (existem: {', '.join(sorted(ADAPTERS))})")


def check_clip(value) -> int:
    try:
        seconds = int(str(value).strip())
    except ValueError:
        raise VaultError(f"clip_seconds fora de {CLIP_RANGE[0]}..{CLIP_RANGE[1]}") from None
    if not CLIP_RANGE[0] <= seconds <= CLIP_RANGE[1]:
        raise VaultError(f"clip_seconds fora de {CLIP_RANGE[0]}..{CLIP_RANGE[1]}")
    return seconds


def validate(data: dict) -> dict:
    """Configuração efetiva (sem a CLI resolvida) ou VaultError com exit 2; a mensagem cita a chave, nunca o valor."""
    for key in data:
        if is_credential_key(key):
            raise VaultError(f"a configuração guarda só caminhos e números: tire a chave {key}")
    for key in data:
        if key not in CONFIG_KEYS:
            raise VaultError(f"chave desconhecida: {key}")
    for key in REQUIRED_KEYS:
        if not str(data.get(key, "")).strip():
            raise VaultError(f"falta a chave obrigatória: {key}")
    check_manager(data["manager"])
    clip = data.get("clip_seconds", "")
    return {
        "manager": data["manager"],
        "database": expand(data["database"], "database"),
        "key_file": expand(data["key_file"], "key_file") if str(data.get("key_file", "")).strip() else None,
        "cli": expand(data["cli"], "cli") if str(data.get("cli", "")).strip() else None,
        "clip_seconds": check_clip(clip) if str(clip).strip() else CLIP_DEFAULT,
    }


def load_config() -> dict:
    """Configuração validada; sem config.yml: VaultError com exit 3 e a orientação do init."""
    path = config_path()
    if not path.is_file():
        raise VaultError(NOT_CONFIGURED, 3)
    try:
        data = parse_yaml(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as error:
        raise VaultError(f"não consegui ler {path}: {type(error).__name__}") from None
    except DuplicateKeyError as error:
        raise VaultError(str(error)) from None
    except ValueError as error:
        raise VaultError(f"configuração inválida em {path}: {error}") from None
    return validate(data)


def resolve_cli(adapter: str, configured=None):
    """Caminho da CLI: o configurado; senão o binário do adaptador no PATH; senão o primeiro known_paths que existe;
    senão None."""
    if configured:
        return expand(configured, "cli")
    spec = ADAPTERS[adapter]
    found = shutil.which(spec["binary"])
    if found:
        return str(Path(found).resolve())
    for candidate in spec["known_paths"]:
        if Path(candidate).is_file():
            return candidate
    return None


def configured_cli():
    """`cli` da configuração quando ela existe e é válida; senão None (run_adapter cai no PATH)."""
    try:
        return load_config()["cli"]
    except VaultError:
        return None


# ---------------------------------------------------------------- execução do adaptador

def run_adapter(adapter, operation, args, interactive, cli=None):
    """Única função que roda processo externo: [cli, subcomando, *args], sempre lista e sem shell.

    Interativo herda stdin, stdout e stderr do terminal (a pessoa digita no prompt do gerenciador). Não interativo
    captura a saída, com timeout de 10 s; só a operação `version` roda assim. Adaptador ou operação fora da tabela
    é VaultError antes de qualquer processo."""
    if adapter not in ADAPTERS:
        raise VaultError(f"gerenciador sem adaptador: {adapter} (existem: {', '.join(sorted(ADAPTERS))})")
    operations = ADAPTERS[adapter]["operations"]
    if operation not in operations:
        raise VaultError(f"operação fora do adaptador {adapter}: {operation}")
    if not interactive and operation != "version":
        raise VaultError(f"a operação {operation} só roda num terminal interativo")
    executable = cli or resolve_cli(adapter, configured_cli())
    if not executable:
        raise VaultError(f"{ADAPTERS[adapter]['binary']} não encontrado", 1)
    argv = [str(executable), operations[operation], *[str(arg) for arg in args]]
    if interactive:
        return subprocess.run(argv, check=False)
    return subprocess.run(argv, capture_output=True, text=True, timeout=VERSION_TIMEOUT, check=False)


# ---------------------------------------------------------------- comandos

def emit(text):
    print(text)


def cmd_init(args) -> int:
    values = {"manager": args.manager, "database": args.database, "key_file": args.key_file, "cli": args.cli,
              "clip_seconds": args.clip_seconds}
    validate({key: value for key, value in values.items() if value is not None})  # mesmas regras do config
    path = config_path()
    if path.exists() and not args.force:
        raise VaultError(f"já existe: {path} (use --force)")
    body = "".join(f"{key}: {fmt_scalar(value)}\n" for key, value in values.items() if value is not None)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(CONFIG_HEADER + body, encoding="utf-8")
    except OSError as error:
        raise VaultError(f"não consegui gravar {path}: {type(error).__name__}", 1) from None
    emit(json.dumps({"config": str(path)}, ensure_ascii=False) if args.json else f"gravado: {path}")
    return 0


def effective_config() -> dict:
    config = load_config()
    config["cli"] = resolve_cli(config["manager"], config["cli"])
    return config


def cmd_config(args) -> int:
    config = effective_config()
    data = {"config": str(config_path()), "manager": config["manager"],
            "scheme": ADAPTERS[config["manager"]]["scheme"], "database": config["database"],
            "key_file": config["key_file"], "cli": config["cli"], "clip_seconds": config["clip_seconds"]}
    if args.json:
        emit(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    for key, value in data.items():
        emit(f"{key}: {'—' if value is None else value}")
    return 0


def parse_version(text):
    match = VERSION_RE.search(text or "")
    if not match:
        return None, None
    return match.group(0), tuple(int(part) for part in match.groups() if part is not None)


def cli_finding(config):
    adapter = ADAPTERS[config["manager"]]
    binary = adapter["binary"]
    cli = config["cli"]
    if not cli:
        return "ERRO", f"{binary} não encontrado: instale o KeePassXC ou ponha o caminho em cli"
    if not Path(cli).is_file():
        return "ERRO", f"{cli} não existe: instale o KeePassXC ou corrija o caminho em cli"
    try:
        result = run_adapter(config["manager"], "version", [], interactive=False, cli=cli)
    except subprocess.TimeoutExpired:
        return "ERRO", f"{cli} --version passou de {VERSION_TIMEOUT} s"
    except (OSError, ValueError) as error:
        return "ERRO", f"{cli} --version não rodou ({type(error).__name__})"
    if result.returncode != 0:
        return "ERRO", f"{cli} --version saiu com {result.returncode}"
    text, version = parse_version(result.stdout)
    if version is None:
        return "AVISO", f"{cli} (versão não reconhecida na saída de --version)"
    if version < TESTED_VERSION:
        return "AVISO", f"{cli}: versão {text} abaixo da {'.'.join(map(str, TESTED_VERSION))} testada"
    return "OK", f"{cli} (versão {text})"


def path_finding(path, what):
    target = Path(path)
    if not target.exists():
        return "ERRO", f"{path} não existe ({what})"
    if not target.is_file():
        return "ERRO", f"{path} não é arquivo ({what})"
    return "OK", str(path)


def cmd_doctor(args) -> int:
    config = effective_config()
    findings = [("OK", "config", str(config_path())),
                ("OK", "manager", f"{config['manager']} (esquema {ADAPTERS[config['manager']]['scheme']})")]
    level, detail = path_finding(config["database"], "banco")
    findings.append((level, "database", detail))
    if config["key_file"]:
        level, detail = path_finding(config["key_file"], "arquivo de chave")
        findings.append((level, "key_file", detail))
    level, detail = cli_finding(config)
    findings.append((level, "cli", detail))
    findings.append(("OK", "clip_seconds", f"{config['clip_seconds']} s"))
    if args.json:
        emit(json.dumps({"findings": [{"level": lvl, "item": item, "detail": det} for lvl, item, det in findings]},
                        ensure_ascii=False, indent=2))
    else:
        for lvl, item, det in findings:
            emit(f"{lvl} {item} — {det}")
    return 1 if any(lvl == "ERRO" for lvl, _, _ in findings) else 0


def build_parser():
    parser = argparse.ArgumentParser(prog="vault.py", description="neutrino-vault: cofre de credenciais.")
    sub = parser.add_subparsers(dest="command")
    init = sub.add_parser("init", help="grava a configuração local desta máquina")
    init.add_argument("--manager", required=True)
    init.add_argument("--database", required=True)
    init.add_argument("--key-file")
    init.add_argument("--cli")
    init.add_argument("--clip-seconds", type=int)
    init.add_argument("--force", action="store_true")
    init.add_argument("--json", action="store_true")
    for name, text in (("config", "mostra a configuração efetiva"), ("doctor", "diz o que está configurado")):
        command = sub.add_parser(name, help=text)
        command.add_argument("--json", action="store_true")
    return parser


COMMANDS = {"init": cmd_init, "config": cmd_config, "doctor": cmd_doctor}


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 2
    try:
        return COMMANDS[args.command](args)
    except VaultError as error:
        print(f"vault.py: {error}", file=sys.stderr)
        return error.code


if __name__ == "__main__":
    sys.exit(main())
