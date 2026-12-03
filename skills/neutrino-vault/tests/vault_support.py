"""Apoio comum das suítes da neutrino-vault: carrega scripts/vault.py e roda a CLI isolada (SPEC-0115).

- `vault()` importa scripts/vault.py pelo caminho (importlib), sem sys.path de outra skill (ADR-0028). Ausente ou
  com erro de import vira falha clara do teste ("vault.py não existe"), nunca erro do próprio teste.
- `Sandbox` cria um diretório temporário resolvido (macOS: /var -> /private/var) com HOME, XDG_CONFIG_HOME e
  VAULT_CONFIG_HOME próprios e um PATH só com a pasta da CLI falsa (fakes.py), e roda
  `python3 scripts/vault.py ...` como subprocesso. Nunca toca o ~/.config real nem o KeePassXC real.
- `call_main(module, argv)` roda `main(argv)` do módulo no processo, com stdout e stderr capturados (para os casos
  que trocam `ADAPTERS` no teste, como os `known_paths`).

Interface de scripts/vault.py que estes testes exigem (contrato da seção 6 da SPEC-0115):
- `main(argv=None) -> int` (ou `sys.exit` com o código): `init`, `config [--json]`, `doctor [--json]`.
- `ADAPTERS = {"keepassxc": {"scheme", "binary", "known_paths", "operations"}}`.
- `run_adapter(adapter, operation, args, interactive)`: única chamada a `subprocess` do script.
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from fakes import make_fake_cli, path_with

TESTS = Path(__file__).resolve().parent
SKILL = TESTS.parent
SCRIPT = SKILL / "scripts" / "vault.py"
SKILL_MD = SKILL / "SKILL.md"
CONFIG_MD = SKILL / "references" / "config.md"
ADAPTERS_MD = SKILL / "references" / "adapters.md"
REPO = SKILL.parent.parent

NOT_CONFIGURED = ("neutrino-vault não está configurado nesta máquina: rode vault.py init --manager keepassxc "
                  "--database <caminho>")
CLI_MISSING = "keepassxc-cli não encontrado: instale o KeePassXC ou ponha o caminho em cli"
DOCTOR_LINE = re.compile(r"^(OK|AVISO|ERRO) (\S+) — (.*)$")
DOCTOR_ITEMS = ("config", "manager", "database", "key_file", "cli", "clip_seconds")
CREDENTIAL_NAMES = ("password", "senha", "passwd", "token", "secret", "segredo", "master", "pin")
RUN_TIMEOUT = 60

_CACHE = {}


def load_vault():
    if "module" not in _CACHE:
        module = None
        if SCRIPT.exists():
            spec = importlib.util.spec_from_file_location("neutrino_vault", SCRIPT)
            module = importlib.util.module_from_spec(spec)
            previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
            try:
                spec.loader.exec_module(module)
            except Exception as exc:  # noqa: BLE001 — vira falha clara no teste
                _CACHE["error"] = f"{type(exc).__name__}: {exc}"
                module = None
            finally:
                sys.dont_write_bytecode = previous
        _CACHE["module"] = module
    return _CACHE["module"]


def vault():
    module = load_vault()
    if module is None:
        detail = _CACHE.get("error") or "arquivo não existe"
        raise AssertionError(f"scripts/vault.py não pôde ser carregado ({detail}) — SPEC-0115")
    return module


def fn(name, spec="SPEC-0115"):
    """Nome de vault.py exigido pela spec; ausente = o teste falha pelo motivo certo."""
    found = getattr(vault(), name, None)
    if found is None:
        raise AssertionError(f"vault.{name} não existe ({spec})")
    return found


def require_script():
    if not SCRIPT.is_file():
        raise AssertionError(f"{SCRIPT.relative_to(REPO)} não existe (SPEC-0115)")


def call_main(module, argv):
    """(exit, stdout, stderr) de `module.main(argv)` no processo; SystemExit vira o código."""
    main = getattr(module, "main", None)
    if not callable(main):
        raise AssertionError("vault.main não existe (SPEC-0115)")  # noqa: TRY004 — falha do teste
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main([str(a) for a in argv])
        except SystemExit as exit_:
            code = exit_.code
    if code is None:
        code = 0
    return code, out.getvalue(), err.getvalue()


def output(result):
    return result.stdout + result.stderr


def doctor_rows(text):
    """(nível, item, detalhe) de cada linha "OK|AVISO|ERRO <item> — <detalhe>"."""
    rows = []
    for line in text.splitlines():
        match = DOCTOR_LINE.match(line.strip())
        if match:
            rows.append((match.group(1), match.group(2), match.group(3).strip()))
    return rows


class Sandbox:
    """Pasta temporária com HOME, XDG_CONFIG_HOME, VAULT_CONFIG_HOME e PATH isolados."""

    def __init__(self, test):
        tmp = tempfile.TemporaryDirectory()
        test.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "home"
        self.config_home = self.root / "vault-config"
        self.bin = self.root / "bin"
        self.empty_bin = self.root / "bin-vazio"
        self.cofres = self.root / "cofres"
        for folder in (self.home, self.bin, self.empty_bin, self.cofres):
            folder.mkdir()
        real_home = Path(os.environ.get("HOME") or Path.home()).resolve()
        assert self.home != real_home

    @property
    def config_file(self):
        return self.config_home / "config.yml"

    def database(self, name="pessoal.kdbx", create=True):
        path = self.cofres / name
        if create:
            path.write_bytes(b"")
        return path

    def fake_cli(self, **kwargs):
        return make_fake_cli(self.bin, **kwargs)

    def env(self, with_cli_path=True, config_home=True, extra=None):
        environ = {k: v for k, v in os.environ.items() if not k.startswith(("VAULT_", "CLAUDE_"))}
        environ.update({"HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config"),
                        "PATH": path_with(self.bin if with_cli_path else self.empty_bin),
                        "PYTHONDONTWRITEBYTECODE": "1"})
        if config_home:
            environ["VAULT_CONFIG_HOME"] = str(self.config_home)
        environ.update(extra or {})
        return environ

    def run(self, *args, timeout=RUN_TIMEOUT, **env_kwargs):
        require_script()
        return subprocess.run([sys.executable, str(SCRIPT), *[str(a) for a in args]], cwd=str(self.root),
                              env=self.env(**env_kwargs), capture_output=True, text=True, timeout=timeout,
                              check=False)

    def write_config(self, text):
        self.config_home.mkdir(parents=True, exist_ok=True)
        self.config_file.write_text(text, encoding="utf-8")
        return self.config_file

    def minimal_config(self, database=None, extra=""):
        database = database or self.database()
        return self.write_config(f"manager: keepassxc\ndatabase: {database}\n{extra}")

    def clean(self, text):
        """Texto sem os caminhos da sandbox (para procurar um valor curto sem casar com a pasta temporária)."""
        return text.replace(str(self.root), "<sandbox>")


def config_json(test, result):
    test.assertEqual(result.returncode, 0, output(result))
    try:
        return json.loads(result.stdout)
    except ValueError as exc:
        test.fail(f"config --json não imprimiu JSON ({exc}): {result.stdout[:300]!r}")


def same_path(a, b):
    return a is not None and Path(str(a)).resolve() == Path(str(b)).resolve()

