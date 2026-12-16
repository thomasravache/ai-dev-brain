#!/usr/bin/env python3
"""neutrino-vault: cofre de credenciais pelo gerenciador de senhas da pessoa (SPEC-0115, ADR-0028).

    python3 scripts/vault.py init --manager keepassxc --database CAMINHO [--key-file CAMINHO] [--cli CAMINHO]
                                  [--clip-seconds N] [--force] [--json]
    python3 scripts/vault.py config [--json]
    python3 scripts/vault.py doctor [--json]
    python3 scripts/vault.py store --title TITULO [--group GRUPO] [--username U] [--url URL] [--notes TEXTO]
                                   (--prompt | --generate [--length N]) [--json]
    python3 scripts/vault.py copy ENTRADA|REF [--attribute password|username|url|totp] [--seconds N] [--json]
    python3 scripts/vault.py find TERMO [--json]

A configuração é local, por máquina: $VAULT_CONFIG_HOME/config.yml ou, sem a variável,
~/.config/neutrino-vault/config.yml (references/config.md). Ela guarda só caminhos, nomes e números, nunca o valor
de um segredo nem a senha mestra.

Cada gerenciador entra por um adaptador declarado em ADAPTERS (references/adapters.md): uma tabela fechada de
operações permitidas. `run_adapter` é a única função que roda processo externo, sempre com lista de argumentos e
sem shell. O valor de um segredo nunca passa pelo script: quem digita é a pessoa, no prompt do próprio gerenciador.

Exit: 0 ok; 1 doctor com ERRO ou gerenciador que não guardou, não copiou ou não achou; 2 erro de uso ou de
configuração; 3 sem configuração ou store, copy e find fora de um terminal interativo.
Só biblioteca padrão, sem rede, Python 3.9+, arquivo único (o parser YAML mínimo é copiado das skills irmãs, não
importado: ADR-0010).
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

VAULT_VERSION = "2026.12.3"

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

# store (SPEC-0116)
TITLE_MAX = 100
GROUP_MAX = 200
FIELD_MAX = 500
LENGTH_DEFAULT = 24
LENGTH_RANGE = (8, 128)
GENERATE_FLAGS = ("-l", "-U", "-n", "-s")
STORE_FIELDS = ("title", "group", "username", "url", "notes")
NO_TTY = "store precisa de um terminal interativo: o gerenciador pede a senha mestra e o valor lá. Rode:"
SECRET_FIELD = "isso parece um segredo em --{field}: o valor vai só no prompt do gerenciador (--prompt)"
BAD_ARGUMENTS = ("argumentos inválidos ou não reconhecidos: confira o uso acima; os valores não são repetidos "
                 "por segurança")
MANAGER_FAILED = ("o gerenciador não guardou a entrada (exit {code}): confira a senha mestra, se a entrada já existe e "
                  "se o grupo existe (crie o grupo no app). A mensagem dele está acima.")

# copy e find (SPEC-0117)
ATTRIBUTES = ("password", "username", "url", "totp")
TERM_MAX = 100
REF_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://(.*)$", re.DOTALL)
NEEDS_TERMINAL = "{command} precisa de um terminal interativo: o gerenciador pede a senha mestra lá. Rode:"
COPY_FAILED = ("o gerenciador não copiou (exit {code}): confira a senha mestra e o caminho da entrada (use vault.py "
               "find). A mensagem dele está acima.")
FIND_FAILED = ("nenhuma entrada para \"{term}\", ou a senha mestra não confere. A mensagem do gerenciador está "
               "acima.")

# Detector de segredo: TOKEN_RE_SECRET, SECRET_LABEL_RE, SECRET_PIN_RE, SECRET_PLACEHOLDER_RE e SECRET_MIN copiados de
# skills/photon-brain/scripts/brain.py (SPEC-0050, SPEC-0112), sem import entre skills (ADR-0028, regra 6). Mude lá e
# aqui juntos.
TOKEN_RE_SECRET = re.compile(r"(?<![\w-])(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,}|AKIA[0-9A-Z]{16}"
                             r"|xox[abpr]-[A-Za-z0-9-]{10,}|sk-[A-Za-z0-9_-]{20,})(?![\w-])")
SECRET_LABEL_RE = re.compile(r"(?i)(?<![\w-])(?:senha|password|passwd|pwd|pin|token|api[ _-]?key|secret|segredo)"
                             r"(?![\w-])(?:[ \t]+[^\W\d_][\w'-]*){0,3}?[*_]*[ \t]*[:=][*_]*[ \t]*(\S*)")
SECRET_PIN_RE = re.compile(r"(?i)(?<![\w-])pin(?![\w-])[*_]*[ \t]+[*_]*(\d{4,8})(?![\w-])")  # "PIN 1234", sem ":"
SECRET_PLACEHOLDER_RE = re.compile(r"(?i)^(?:\*+|<.*|\$\{.*|\{\{.*|x{3,}\W*|\.{3,}|…|true|false|null|none|yes|no)$")
SECRET_MIN = 4
PEM_BEGIN = "-----BEGIN"  # bloco PEM (chave privada, certificado): nunca vai em campo de texto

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

def run_adapter(adapter, operation, args, interactive, cli=None, capture_stdout=False):
    """Única função que roda processo externo: [cli, subcomando, *args], sempre lista e sem shell.

    Interativo herda stdin, stdout e stderr do terminal (a pessoa digita no prompt do gerenciador); com
    `capture_stdout` só o stdout vem por pipe, como texto (o `find` filtra os caminhos), e stdin e stderr continuam
    com o terminal. Não interativo captura a saída, com timeout de 10 s; só a operação `version` roda assim.
    Adaptador ou operação fora da tabela é VaultError antes de qualquer processo."""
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
    if interactive and capture_stdout:
        return subprocess.run(argv, stdout=subprocess.PIPE, text=True, check=False)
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


# ---------------------------------------------------------------- store (SPEC-0116)

def looks_secret(text) -> bool:
    """Texto com cara de segredo: token de provedor conhecido, valor rotulado (senha:, token=, ...), PIN ou bloco
    PEM. Marcadores (***, <...>, ${...}, xxx) não contam."""
    text = text or ""
    if PEM_BEGIN in text or TOKEN_RE_SECRET.search(text):
        return True
    for regex in (SECRET_LABEL_RE, SECRET_PIN_RE):
        for match in regex.finditer(text):
            value = match.group(1).strip("\"'`")
            if len(value) >= SECRET_MIN and not SECRET_PLACEHOLDER_RE.match(value):
                return True
    return False


def has_control(text, allowed="") -> bool:
    return any((ord(char) < 32 or ord(char) == 127) and char not in allowed for char in text)


def check_name(value, what, limit=TITLE_MAX):
    """Título ou segmento de grupo: 1..limit caracteres, sem "/", sem controle, sem espaço nas pontas. A mensagem
    nunca repete o valor."""
    if not 1 <= len(value) <= limit:
        raise VaultError(f"{what} precisa ter de 1 a {limit} caracteres")
    if "/" in value:
        raise VaultError(f"{what} não pode ter /")
    if has_control(value):
        raise VaultError(f"{what} não pode ter caractere de controle")
    if value != value.strip():
        raise VaultError(f"{what} não pode ter espaço nas pontas")


def check_store(args) -> int:
    """Valida os campos do store (exit 2, nada roda) e devolve o tamanho do valor gerado."""
    for field in STORE_FIELDS:
        value = getattr(args, field)
        if value is not None and looks_secret(value):
            raise VaultError(SECRET_FIELD.format(field=field))
    check_name(args.title, "--title")
    if args.group is not None:
        if not 1 <= len(args.group) <= GROUP_MAX:
            raise VaultError(f"--group precisa ter de 1 a {GROUP_MAX} caracteres")
        for segment in args.group.split("/"):
            check_name(segment, "cada segmento de --group")
    for field in ("username", "url", "notes"):
        value = getattr(args, field)
        if value is None:
            continue
        if len(value) > FIELD_MAX:
            raise VaultError(f"--{field} passa de {FIELD_MAX} caracteres")
        if field != "notes" and ("\n" in value or "\r" in value):
            raise VaultError(f"--{field} não aceita quebra de linha")
    if args.length is not None and not args.generate:
        raise VaultError("--length só vale com --generate")
    length = LENGTH_DEFAULT if args.length is None else args.length
    if not LENGTH_RANGE[0] <= length <= LENGTH_RANGE[1]:
        raise VaultError(f"--length fora de {LENGTH_RANGE[0]}..{LENGTH_RANGE[1]}")
    return length


def entry_path(group, title) -> str:
    """Caminho da entrada no banco: "GRUPO/TITULO" ou, sem grupo (a raiz), só "TITULO"."""
    return f"{group}/{title}" if group else title


def store_argv(config, args, length=LENGTH_DEFAULT) -> list:
    """Argumentos do `add`, na ordem do contrato:
    [-k KEY_FILE] [-u U] [--url URL] [--notes TEXTO] (-p | -g -L N -l -U -n -s) DATABASE ENTRADA."""
    argv = ["-k", config["key_file"]] if config.get("key_file") else []
    for option, value in (("-u", args.username), ("--url", args.url), ("--notes", args.notes)):
        if value is not None:
            argv += [option, value]
    argv += ["-g", "-L", str(length), *GENERATE_FLAGS] if args.generate else ["-p"]
    return argv + [config["database"], entry_path(args.group, args.title)]


def command_line(argv) -> str:
    """Linha de comando do vault.py (interpretador e caminho absolutos) para a pessoa rodar no terminal dela, com
    cada argumento citado (shlex.quote)."""
    full = [sys.executable, str(Path(__file__).resolve()), *argv]
    return " ".join(shlex.quote(str(arg)) for arg in full)


def store_command(args) -> str:
    """Linha de comando do store para a pessoa rodar no terminal dela, com cada argumento citado."""
    argv = ["store", f"--title={args.title}"]
    for field in ("group", "username", "url", "notes"):
        value = getattr(args, field)
        if value is not None:
            argv.append(f"--{field}={value}")
    if args.generate:
        argv += ["--generate"] + ([f"--length={args.length}"] if args.length is not None else [])
    else:
        argv.append("--prompt")
    if args.json:
        argv.append("--json")
    return command_line(argv)


def cmd_store(args) -> int:
    length = check_store(args)
    config = load_config()
    if not (os.isatty(0) and os.isatty(1)):
        print(NO_TTY, file=sys.stderr)
        emit(store_command(args))
        return 3
    manager = config["manager"]
    try:
        result = run_adapter(manager, "add", store_argv(config, args, length), interactive=True)
    except OSError as error:
        raise VaultError(f"o gerenciador não rodou ({type(error).__name__})", 1) from None
    if result.returncode != 0:
        print(MANAGER_FAILED.format(code=result.returncode), file=sys.stderr)
        return 1
    entry = entry_path(args.group, args.title)
    ref = f"{ADAPTERS[manager]['scheme']}://{entry}"
    if args.json:
        emit(json.dumps({"ref": ref, "entry": entry, "manager": manager, "generated": bool(args.generate)},
                        ensure_ascii=False))
    else:
        emit(f"ref: {ref}")
    return 0


# ---------------------------------------------------------------- copy e find (SPEC-0117)

def has_terminal() -> bool:
    return os.isatty(0) and os.isatty(1)


def no_terminal(command, argv) -> int:
    """Sem TTY: orientação no stderr, a linha de comando no stdout, exit 3; nada roda."""
    print(NEEDS_TERMINAL.format(command=command), file=sys.stderr)
    emit(command_line([command, *argv]))
    return 3


def parse_ref(text, scheme) -> str:
    """ENTRADA de "GRUPO/TITULO", "TITULO" ou "<esquema>://GRUPO/TITULO"; esquema diferente do adaptador
    configurado é VaultError (exit 2)."""
    match = REF_RE.match(text)
    entry = text
    if match:
        if match.group(1).lower() != scheme:
            raise VaultError(f"referência de outro gerenciador: {match.group(1)} (configurado: {scheme})")
        entry = match.group(2)
    if not entry.strip("/") or has_control(entry):
        raise VaultError("entrada inválida: use GRUPO/TITULO, TITULO ou a referência devolvida pelo store")
    return entry


def copy_argv(config, attribute, entry, seconds) -> list:
    """Argumentos do `clip`: [-k KEY_FILE] -a ATRIBUTO DATABASE ENTRADA SEGUNDOS."""
    argv = ["-k", config["key_file"]] if config.get("key_file") else []
    return argv + ["-a", attribute, config["database"], entry, str(seconds)]


def cmd_copy(args) -> int:
    if args.seconds is not None and not CLIP_RANGE[0] <= args.seconds <= CLIP_RANGE[1]:
        raise VaultError(f"--seconds fora de {CLIP_RANGE[0]}..{CLIP_RANGE[1]}")
    config = load_config()
    manager = config["manager"]
    entry = parse_ref(args.entry, ADAPTERS[manager]["scheme"])
    seconds = config["clip_seconds"] if args.seconds is None else args.seconds
    if not has_terminal():
        argv = [f"--attribute={args.attribute}"]
        argv += [f"--seconds={args.seconds}"] if args.seconds is not None else []
        argv += ["--json"] if args.json else []
        return no_terminal("copy", [*argv, "--", args.entry])
    try:
        result = run_adapter(manager, "clip", copy_argv(config, args.attribute, entry, seconds), interactive=True)
    except OSError as error:
        raise VaultError(f"o gerenciador não rodou ({type(error).__name__})", 1) from None
    if result.returncode != 0:
        print(COPY_FAILED.format(code=result.returncode), file=sys.stderr)
        return 1
    if args.json:
        emit(json.dumps({"copied": args.attribute, "entry": entry, "seconds": seconds}, ensure_ascii=False))
    else:
        emit(f"copiado: {args.attribute} de {entry} (a área de transferência limpa em {seconds} s)")
    return 0


def entry_paths(text) -> list:
    """Só as linhas que começam com "/" (caminhos de entrada); qualquer outra linha da CLI é descartada."""
    return [line.rstrip("\r") for line in (text or "").splitlines() if line.startswith("/")]


def cmd_find(args) -> int:
    if not 1 <= len(args.term) <= TERM_MAX or has_control(args.term):
        raise VaultError(f"o termo precisa ter de 1 a {TERM_MAX} caracteres, sem caractere de controle")
    config = load_config()
    if not has_terminal():
        return no_terminal("find", [*(["--json"] if args.json else []), "--", args.term])
    argv = ["-k", config["key_file"]] if config.get("key_file") else []
    try:
        result = run_adapter(config["manager"], "search", [*argv, config["database"], args.term], interactive=True,
                             capture_stdout=True)
    except OSError as error:
        raise VaultError(f"o gerenciador não rodou ({type(error).__name__})", 1) from None
    if result.returncode != 0:
        print(FIND_FAILED.format(term=args.term), file=sys.stderr)
        return 1
    stdout = result.stdout.decode("utf-8", "replace") if isinstance(result.stdout, bytes) else result.stdout
    paths = entry_paths(stdout)
    if args.json:
        emit(json.dumps({"entries": paths}, ensure_ascii=False))
    else:
        for path in paths:
            emit(path)
    return 0


class Parser(argparse.ArgumentParser):
    """argparse cujos erros nunca repetem texto do argv: um erro de digitação (--pasword=<valor>), uma opção
    abreviada ou um valor no lugar errado vazaria o segredo na mensagem (SPEC-0116). Todo erro de argumento vira o
    uso do comando e uma mensagem fixa, exit 2, sem depender do texto do argparse."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: {BAD_ARGUMENTS}\n")


def build_parser():
    parser = Parser(prog="vault.py", description="neutrino-vault: cofre de credenciais.")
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
    store = sub.add_parser("store", help="guarda uma credencial: o valor é digitado ou gerado no gerenciador")
    store.add_argument("--title", required=True)
    store.add_argument("--group")
    store.add_argument("--username")
    store.add_argument("--url")
    store.add_argument("--notes")
    mode = store.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prompt", action="store_true", help="a pessoa digita o valor no prompt do gerenciador")
    mode.add_argument("--generate", action="store_true", help="o gerenciador gera o valor")
    store.add_argument("--length", type=int, help=f"tamanho do valor gerado ({LENGTH_RANGE[0]}..{LENGTH_RANGE[1]}, "
                                                  f"padrão {LENGTH_DEFAULT})")
    store.add_argument("--json", action="store_true")
    copy = sub.add_parser("copy", help="copia um atributo da entrada para a área de transferência, pelo gerenciador")
    copy.add_argument("entry", help="GRUPO/TITULO, TITULO ou a referência keepass://GRUPO/TITULO")
    copy.add_argument("--attribute", choices=ATTRIBUTES, default="password")
    copy.add_argument("--seconds", type=int, help=f"tempo até limpar ({CLIP_RANGE[0]}..{CLIP_RANGE[1]}; padrão: "
                                                  "clip_seconds da configuração)")
    copy.add_argument("--json", action="store_true")
    find = sub.add_parser("find", help="acha entradas: mostra só os caminhos")
    find.add_argument("term")
    find.add_argument("--json", action="store_true")
    return parser


COMMANDS = {"init": cmd_init, "config": cmd_config, "doctor": cmd_doctor, "store": cmd_store, "copy": cmd_copy,
            "find": cmd_find}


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
