"""PRs sem conflito de índice e versão (SPEC-0125): `index_policy` e o comando `release`.

Run: python3 -m unittest discover -s skills/gluon-spec/tests -p test_release.py

O projeto nasce uma vez (`setUpModule`) e cada teste recebe uma cópia, num repositório git temporário. O marcador da
versão é `app/version.txt`, e o último commit que o mudou é a versão 1.0.0, com o INDEX.md daquele momento. Antes dela só
a SPEC-0001 foi entregue:

    SPEC-0001 feature, entregue antes da versão    SPEC-0004 épico
    SPEC-0002 feature, aprovada                    SPEC-0005 refactor, filha do épico, aprovada
    SPEC-0003 fix, aprovada                        SPEC-0006 feature, aprovada; nunca é entregue

A CLI roda pelo `main()` importado, no mesmo processo; o IT-01 e o modo privado usam processos de verdade. O
`release_prepare` dos testes é um programa fora do repositório que anota, num arquivo de rastro, a variável, a pasta e o
que já estava gravado quando ele rodou: "não executou" é conferido pelo rastro, não pelo texto da saída.
"""
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
from test_properties import PrivateRepo, Repo, process
from test_spec_graph import SCRIPT, SKILL, Project, sg

CONFIG = "docs/specs/sdd-config.yml"
INDEX = "docs/specs/INDEX.md"
CHANGELOG = "CHANGELOG.md"
MARKER = "app/version.txt"
DIRTY = r"árvore suja|sem commit|não commitad"
# Frases que só valem quando algo voltou ou nada foi commitado; "não voltaram" pode.
CLAIMS = r"(?<!não )(?:voltaram|voltou|foram restaurados)|nada foi commitado"
CATEGORIES = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")

HEADER = "# Changelog\n\nMudanças do projeto.\n\n"
UNRELEASED = """## [Unreleased]

### Added
- Nota escrita à mão
  que continua na linha de baixo

### Security
- Aviso escrito à mão

"""
RELEASED = """## [1.0.0] - 2026-01-10

### Added
- Entrega antiga (SPEC-0001)

## [0.9.0] - 2025-12-01

### Fixed
- Correção sem spec
"""

# Programa do release_prepare: anota o que viu e faz o que o modo pede. Uso: prepare.py RASTRO MODO CÓDIGO
# `edit` faz o papel da pessoa que edita um arquivo enquanto o comando roda; `wait` faz o mesmo e espera um sinal.
PREPARE = '''import json
import os
import subprocess
import sys
import time
from pathlib import Path

trace, mode, code = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])


def read(name):
    path = Path(name)
    return path.read_bytes().decode("utf-8") if path.exists() else None


with trace.open("a", encoding="utf-8") as f:
    f.write(json.dumps({"specs": os.environ.get("SDD_RELEASE_SPECS"), "cwd": os.getcwd(),
                        "index": read("docs/specs/INDEX.md"), "changelog": read("CHANGELOG.md")}) + "\\n")
if mode in ("bump", "mess", "mess-staged"):
    with Path("app/version.txt").open("a", encoding="utf-8") as f:
        f.write("mais uma\\n")
if mode.startswith("mess"):
    Path("README.md").unlink()
    Path("gerado").mkdir()
    Path("gerado/novo.txt").write_text("feito pelo comando\\n", encoding="utf-8")
if mode == "mess-staged":
    subprocess.run(["git", "add", "-A", "."], check=True)
if mode in ("edit", "wait"):
    Path("src/a.txt").write_text("edição da pessoa\\n", encoding="utf-8")
if mode == "wait":
    print("já subi o número", flush=True)
    print("falta publicar", file=sys.stderr, flush=True)
    Path(str(trace) + ".ready").touch()
    time.sleep(60)
if mode in ("branch", "branch-commit"):
    subprocess.run(["git", "checkout", "-q", "-b", "do-comando"], check=True)
if mode in ("commit", "branch-commit"):
    subprocess.run(["git", "commit", "-qam", "commit do comando"], check=True)
if mode == "lock":
    Path("README.md").write_text("do comando\\n", encoding="utf-8")
    Path(".git/index.lock").touch()
if mode == "special":
    for path in Path("especial").iterdir():
        if path.name != "a.txt":
            path.write_text("do comando\\n", encoding="utf-8")
if mode == "folder":
    Path("README.md").unlink()
    Path("README.md").mkdir()
    Path("README.md/novo.txt").write_text("feito pelo comando\\n", encoding="utf-8")
if mode.startswith("submodule"):
    with Path("libs/moeda/taxa.txt").open("a", encoding="utf-8") as f:
        f.write("mudada durante o comando\\n")
if mode == "submodule-commit":
    subprocess.run(["git", "commit", "-qam", "commit no submódulo"], check=True, cwd="libs/moeda")
if mode.startswith("touch:"):
    with Path(mode[6:]).open("a", encoding="utf-8") as f:
        f.write("mexido depois do release\\n")
if mode.startswith("drop:"):
    Path(mode[5:]).unlink()
if mode.startswith("swap:"):
    Path(mode[5:]).unlink()
    Path(mode[5:]).mkdir()
    Path(mode[5:], "novo.txt").write_text("feito pelo comando\\n", encoding="utf-8")
if mode.startswith("link:"):
    os.replace(mode[5:], str(trace) + ".destino")
    Path(mode[5:]).symlink_to(str(trace) + ".destino")
if mode == "chmod":
    for name in ("docs/specs/INDEX.md", "CHANGELOG.md", "app/version.txt"):
        Path(name).chmod(0o755)
if mode.startswith("deny:"):
    Path(mode[9:]).chmod(int(mode[5:8], 8))
if mode == "break-status":
    Path(".git/index").write_bytes(b"estragado")
if mode == "explain":
    print("o servidor de versões recusou o número: " + "motivo comprido, " * 12 + "fim do motivo", file=sys.stderr)
    print("última linha do comando", file=sys.stderr)
sys.exit(code)
'''

ENV = {"GITHUB_ACTIONS": "", "SDD_RELEASE_SPECS": "", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull,
       "GIT_CONFIG_NOSYSTEM": "1", "PYTHONDONTWRITEBYTECODE": "1"}
# Volta os sinais ao padrão e vira o programa pedido, com o mesmo PID: quem roda em segundo plano herda o SIGINT ignorado.
DEFAULT_SIGNALS = """import os, signal, sys
for name in ("SIGINT", "SIGTERM", "SIGHUP"):
    if hasattr(signal, name):
        signal.signal(getattr(signal, name), signal.SIG_DFL)
os.execv(sys.executable, [sys.executable, *sys.argv[1:]])"""
_BASE = {}


def setUpModule():
    tmp = Path(tempfile.mkdtemp()).resolve()
    env = {**ENV, "SDD_CONFIG_HOME": str(tmp / "user")}
    _BASE.update(tmp=tmp, env={name: os.environ.get(name) for name in env})
    os.environ.update(env)
    root = tmp / "base"
    root.mkdir()
    Project(root)
    p = Repo(root)
    for tier, title, kind, parent in (("full", "Entrega antiga", "feature", None), ("full", "Carrinho", "feature", None),
                                      ("full", "Preço com centavos", "fix", None), ("epic", "Loja", "", None),
                                      ("full", "Pagamento em um módulo só", "refactor", "SPEC-0004"),
                                      ("full", "Frete", "feature", None)):
        sid = p.new(tier, title, parent)
        p.fill(sid, **({"type": kind, "touches": f"[src/{sid.lower()}/**]"} if kind else {}))
        p.set(sid, status="approved", approved_by="ana", approved_at="2026-01-02")
    p.set("SPEC-0001", status="implemented")
    write(root, MARKER, "1.0.0\n")
    _BASE["index"] = p.run("index", "--stdout").stdout[:-1].encode("utf-8")
    write(root, INDEX, _BASE["index"].decode("utf-8"))
    write(root, CHANGELOG, HEADER + UNRELEASED + RELEASED)
    commit(root, "chore: versão 1.0.0")
    write(root, "src/a.txt", "depois da versão\n")
    commit(root, "feat: mudança sem spec")


def tearDownModule():
    for name, value in _BASE["env"].items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    shutil.rmtree(_BASE["tmp"], ignore_errors=True)


# ---------------------------------------------------------------- apoio

def write(root: Path, rel: str, content: str):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8"))


def git(root: Path, *args, ok=True) -> str:
    out = subprocess.run(["git", *args], check=False, cwd=root, capture_output=True, encoding="utf-8", errors="replace")
    if ok and out.returncode != 0:
        raise AssertionError(f"preparo do teste: git {' '.join(args)}\n{out.stdout}{out.stderr}")
    return out.stdout


def commit(root: Path, message: str):
    git(root, "add", "-A")
    git(root, "commit", "-qm", message)


def groups(text: str) -> dict:
    """{categoria: entradas} dos títulos `### Added`, `### Fixed`… de um trecho; outra linha de título fecha a categoria."""
    found, current = {}, None
    for line in text.splitlines():
        title = re.match(r"^\s*(#+) (.+?)\s*$", line)
        if title:
            current = title.group(2) if title.group(1) == "###" and title.group(2) in CATEGORIES else None
        elif current and line.strip().startswith("- "):
            found.setdefault(current, []).append(line.strip())
    return found


def unreleased(changelog: str) -> str:
    """Miolo da seção `[Unreleased]`."""
    match = re.search(r"^## \[Unreleased\][ \t]*\n(.*?)(?=^## |\Z)", changelog, re.MULTILINE | re.DOTALL)
    if match is None:
        raise AssertionError(f"o CHANGELOG está sem a seção [Unreleased]:\n{changelog}")
    return match.group(1)


def seen(out) -> str:
    return f"\nexit {out.returncode}\n{out.stdout}{out.stderr}"


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.trace = self.tmp / "trace.jsonl"
        self.program = self.tmp / "prepare.py"
        self.program.write_text(PREPARE, encoding="utf-8")
        self.count = 0

    def command(self, mode="ok", code=0) -> str:
        return shlex.join([sys.executable, str(self.program), str(self.trace), mode, str(code)])

    def project(self, policy="index_policy: release\n", marker=f'release_marker: "{MARKER}"\n', prepare=None) -> Repo:
        """Cópia do projeto com as três chaves no sdd-config, já commitadas. prepare=None: o comando que só anota."""
        self.count += 1
        self.trace.unlink(missing_ok=True)
        root = self.tmp / f"repo{self.count}"
        shutil.copytree(_BASE["tmp"] / "base", root, symlinks=True)
        p = Repo(root)
        self.configure(p, policy, marker, f"release_prepare: {json.dumps(self.command())}\n" if prepare is None else prepare)
        return p

    def configure(self, p: Repo, *blocks):
        base = (_BASE["tmp"] / "base" / CONFIG).read_text(encoding="utf-8")
        write(p.root, CONFIG, base + "".join(blocks))
        if git(p.root, "status", "--porcelain"):
            commit(p.root, "chore: configura a versão")

    def close(self, p: Repo, *ids):
        """Um commit por spec entregue, na ordem pedida."""
        for sid in ids:
            p.set(sid, status="implemented")
            commit(p.root, f"docs: entrega {sid}")

    def ran(self) -> list:
        """O que o release_prepare anotou desde a última leitura, uma entrada por execução."""
        lines = self.trace.read_text(encoding="utf-8").splitlines() if self.trace.exists() else []
        self.trace.unlink(missing_ok=True)
        return [json.loads(line) for line in lines]

    def state(self, root: Path):
        """Conteúdo de tudo o que está no disco, o commit atual e o que o git vê como mudado."""
        files = {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*")
                 if path.is_file() and ".git" not in path.relative_to(root).parts}
        return files, git(root, "rev-parse", "HEAD"), git(root, "status", "--porcelain", "--untracked-files=all")

    def entries(self, p: Repo, *ids) -> dict:
        """As entradas esperadas: as do `report SPEC-X --changelog` de cada spec, juntas por categoria."""
        expected = {}
        for sid in ids:
            found = groups(p.run("report", sid, "--changelog").stdout)
            self.assertTrue(found, f"preparo do teste: report {sid} --changelog sem entrada")
            for category, lines in found.items():
                expected.setdefault(category, []).extend(lines)
        return expected

    def refused(self, p: Repo, code: int, *args, words=()):
        """`release` sai com `code`, diz `words` e não grava nem executa nada."""
        before = self.state(p.root)
        out = p.run("release", *args)
        self.assertEqual(out.returncode, code, f"release {' '.join(args)} deveria sair com {code}{seen(out)}")
        for word in words:
            self.assertIn(word, (out.stdout + out.stderr).lower(), f"a mensagem deveria citar {word!r}{seen(out)}")
        self.assertEqual(self.state(p.root), before, f"release com exit {code} não grava nada{seen(out)}")
        self.assertEqual(self.ran(), [], f"release com exit {code} não roda o release_prepare")
        return out

    def new_version(self, p: Repo):
        """O PR de versão: o marcador sobe, o INDEX.md fica em dia e tudo vira um commit."""
        write(p.root, MARKER, "1.1.0\n")
        write(p.root, INDEX, p.run("index", "--stdout").stdout[:-1])
        commit(p.root, "chore: versão 1.1.0")

    def failing(self, mode: str, code=1, **options) -> Repo:
        """Projeto com uma spec entregue e um release_prepare que faz o que `mode` pede e sai com `code`."""
        p = self.project(prepare=f"release_prepare: {json.dumps(self.command(mode, code))}\n", **options)
        self.close(p, "SPEC-0002")
        return p

    def alone(self, p: Repo, mode: str, top=None):
        """(arquivos, status) de uma cópia do repositório em que só o comando rodou, sem o `release`: é o que sobra da falha."""
        top, root = top or p.root, self.tmp / "sozinho"
        shutil.rmtree(root, ignore_errors=True)
        shutil.copytree(top, root, symlinks=True)
        subprocess.run([sys.executable, str(self.program), str(self.trace), mode, "0"], check=True,
                       cwd=root / p.root.relative_to(top))
        self.trace.unlink()
        files, _, status = self.state(root)
        return files, self.others(status)

    def others(self, status: str) -> list:
        """As linhas do `git status` que não são do INDEX.md nem do CHANGELOG."""
        return [line for line in status.splitlines() if not line.endswith((INDEX, CHANGELOG))]

    def told(self, out) -> str:
        """O que a saída diz que ficou: sem as linhas `escrito:` e sem as que dizem que algo voltou."""
        return "\n".join(line for line in (out.stdout + out.stderr).splitlines()
                         if not line.startswith("escrito:") and not re.search(CLAIMS, line.lower()))

    def undo(self, root: Path, out, *names):
        """Executa o comando do git que a saída dá para desfazer; `<arquivo>` vira `names`."""
        found = re.search(r"desfazer.*?(git (?:restore|checkout|reset|switch|stash|symbolic-ref)\b[^`\n]*)",
                          out.stdout + out.stderr, re.DOTALL | re.IGNORECASE)
        self.assertIsNotNone(found, f"a saída não traz um comando do git para desfazer{seen(out)}")
        command = re.sub(r"<[^<>]+>", lambda _: shlex.join(names), found.group(1))
        done = subprocess.run(command, shell=True, check=False, cwd=root, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, f"o conselho de desfazer falhou: {command}\n{done.stderr}{seen(out)}")

    def released(self, p: Repo, *ids):
        """`release` com sucesso; confere a lista de specs que o comando de versão recebeu."""
        out = p.run("release")
        self.assertEqual(out.returncode, 0, f"release deveria sair com 0{seen(out)}")
        self.assertEqual([run["specs"] for run in self.ran()], [" ".join(ids)],
                         "o release_prepare roda uma vez, com SDD_RELEASE_SPECS em ordem crescente")
        return out

    def check_changelog(self, p: Repo, *ids, header=HEADER, hand=UNRELEASED, released=RELEASED):
        """Só o miolo do `[Unreleased]` muda: ganha as entradas de `ids` e mantém o que estava escrito."""
        text = (p.root / CHANGELOG).read_bytes().decode("utf-8")
        self.assertTrue(text.startswith(header), f"o cabeçalho mudou:\n{text}")
        self.assertTrue(text.endswith(released), f"as versões anteriores mudaram:\n{text}")
        self.assertEqual(text.count("## [Unreleased]"), 1, text)
        section = unreleased(text)
        titles = re.findall(r"^### (.+?)\s*$", section, re.MULTILINE)
        self.assertEqual(len(titles), len(set(titles)), f"cada categoria aparece uma vez só:\n{section}")
        written = groups(hand)
        wanted = self.entries(p, *ids) if ids else {}
        self.assertEqual({category: sorted(lines) for category, lines in groups(section).items()},
                         {category: sorted(written.get(category, []) + wanted.get(category, []))
                          for category in {*written, *wanted}}, section)
        for lines in wanted.values():
            self.assertEqual([line for line in section.splitlines() if line in lines], lines, "em ordem crescente de spec")
        for block in re.findall(r"^- .*(?:\n  .*)*", hand, re.MULTILINE):
            self.assertIn(block + "\n", section, "a entrada escrita à mão continua inteira")


# ---------------------------------------------------------------- index_policy

class IndexPolicyTest(ReleaseTest):
    def test_common_pr_does_not_touch_the_index(self):
        """SPEC-0125:UT-01"""
        p = self.project()
        for args in (("gate", "SPEC-0002", "G0", "--run"), ("gate", "SPEC-0002", "G1", "--fail", "sem teste novo"),
                     ("set", "SPEC-0002", "status=in-progress"), ("index",)):
            with self.subTest(command=args[0]):
                out = p.run(*args)
                self.assertEqual(out.returncode, 0, seen(out))
                self.assertEqual((p.root / INDEX).read_bytes(), _BASE["index"],
                                 f"com index_policy: release, `{args[0]}` não toca no INDEX.md{seen(out)}")
        text = out.stdout + out.stderr
        self.assertIn("release", text, "o `index` avisa que o índice só muda no release")
        self.assertIn("--stdout", text, "o `index` avisa como ver o índice atual")

    def test_index_is_not_created_outside_the_release(self):
        """SPEC-0125:UT-01 (projeto que ainda não tem INDEX.md)"""
        p = self.project()
        (p.root / INDEX).unlink()
        out = p.run("index")
        self.assertEqual(out.returncode, 0, seen(out))
        self.assertFalse((p.root / INDEX).exists(), f"com index_policy: release, `index` não cria o INDEX.md{seen(out)}")

    def test_stdout_shows_the_current_index(self):
        """SPEC-0125:UT-01 — `index --stdout` mostra o atual, igual ao da política commit, sem aviso no meio."""
        p = self.project()
        p.set("SPEC-0002", status="in-progress")
        current = p.run("index", "--stdout")
        self.assertEqual(current.returncode, 0, seen(current))
        self.assertRegex(current.stdout, r"\[SPEC-0002\].*\| in-progress \|")
        self.assertEqual((p.root / INDEX).read_bytes(), _BASE["index"])
        self.configure(p, "index_policy: commit\n")
        self.assertEqual(p.run("index", "--stdout").stdout, current.stdout)

    def test_private_mode_ignores_the_policy(self):
        """SPEC-0125:UT-01 (modo privado: o índice não está no repositório do time, e o `index` grava como sempre)"""
        e = PrivateRepo(self.tmp / "privado")
        e.init()
        write(e.spec_root, "sdd-config.yml", "base_branch: main\nindex_policy: release\n")
        self.assertEqual(e.run("new", "--tier", "full", "--title", "Carrinho").returncode, 0)
        out = e.run("index")
        self.assertEqual(out.returncode, 0, seen(out))
        self.assertIn("escrito: ", out.stdout)
        self.assertNotIn("--stdout", out.stdout + out.stderr, "sem o aviso da política")
        index = e.spec_root / "specs/INDEX.md"
        self.assertTrue(index.exists(), f"o `index` grava no spec_root{seen(out)}")
        self.assertIn("[SPEC-0001]", index.read_text(encoding="utf-8"))


class CompatibilityTest(ReleaseTest):
    def test_without_the_key_everything_is_as_before(self):
        """SPEC-0125:UT-02 — a saída de cada comando é a da versão anterior, sem a chave e com `commit`."""
        for label, policy in (("sem a chave", ""), ("commit", "index_policy: commit\n"),
                              ("commit entre aspas", 'index_policy: "commit"  # o padrão\n')):
            with self.subTest(policy=label):
                p = self.project(policy, marker="", prepare="")
                sha = git(p.root, "rev-parse", "--short", "HEAD").strip()
                p.path("SPEC-0001").unlink()  # entregue sem relatório: o validate dela tem achados que não vêm daqui
                for args, expected in (
                        (("set", "SPEC-0002", "size=M"), "SPEC-0002: size = M\n"),
                        (("gate", "SPEC-0002", "G0", "--run"),
                         f"SPEC-0002 G0 = PASS — validate: 0 erro(s) — {sha} (árvore suja)\n"),
                        (("index",), f"escrito: {INDEX}\n"),
                        (("validate", "SPEC-0002"),
                         "WARN  SPEC-0002: checklist de implementação ainda não preenchido (fase PLAN)\n\n"
                         + "G0 [SPEC-0002]: PASS — 0 erro(s), 1 aviso(s)\n")):
                    out = p.run(*args)
                    self.assertEqual((out.returncode, out.stdout, out.stderr), (0, expected, ""), f"`{args[0]}` mudou")
                self.assertEqual((p.root / INDEX).read_text(encoding="utf-8") + "\n", p.run("index", "--stdout").stdout)
                self.assertNotIn("index_policy", p.run("validate").stdout)

    def test_template_brings_the_keys_with_todays_behavior(self):
        """SPEC-0125:UT-02 (o modelo do sdd-config traz as três chaves, e o padrão é `commit`)"""
        config = sg.parse_yaml_subset((SKILL / "references" / "sdd-config.template.yml").read_text(encoding="utf-8"))
        self.assertEqual(config.get("index_policy"), "commit")
        self.assertEqual({key: config.get(key) for key in ("release_marker", "release_prepare")},
                         {"release_marker": "", "release_prepare": ""}, "sem valor: cada projeto escolhe o seu")

    def test_guides_say_when_the_index_is_written(self):
        """SPEC-0125:UT-02 — os guias não prometem índice sempre atual sem dizer o que muda com a política `release` (ACH-10)."""
        release = r"index_policy|`release(?: [^`]*)?`"
        skill, roles = ((SKILL / name).read_text(encoding="utf-8") for name in ("SKILL.md", "references/multi-agent.md"))
        for name, text in (("SKILL.md", skill), ("multi-agent.md", roles)):
            with self.subTest("frase que promete o índice em dia", guide=name):
                promises = [line for line in re.split(r"(?<=\.)\s+|\n", text) if re.search(r"(?i)\bindex\b", line)
                            and re.search(r"(?i)\bcurrent\b|\breal[- ]time\b|\bup[- ]to[- ]date\b", line)]
                self.assertEqual([line for line in promises if not re.search(release, line)], [])
        with self.subTest("trecho do multi-agent.md que fala do INDEX.md"):
            parts = [part for part in re.split(r"\n\s*\n", roles) if "INDEX.md" in part]
            self.assertTrue(parts, "o multi-agent.md deveria dizer quando o INDEX.md é gravado")
            self.assertEqual([part for part in parts if not re.search(release, part)], [])
        with self.subTest("SKILL.md cita o comando e a chave"):
            self.assertRegex(skill, r"`release(?: [^`]*)?`")
            self.assertRegex(skill, r"\bindex_policy\b")


# ---------------------------------------------------------------- release: o que entra

COMMIT, RELEASE = "index_policy: commit\n", "index_policy: release\n"


class ReleaseScopeTest(ReleaseTest):
    def preview(self, p: Repo, *ids, mode="ok"):
        """`release --dry-run` lista exatamente `ids`, com as entradas e o comando, e não grava nem executa."""
        before = self.state(p.root)
        out = p.run("release", "--dry-run")
        self.assertEqual(out.returncode, 0, f"release --dry-run deveria sair com 0{seen(out)}")
        self.assertEqual(self.state(p.root), before, "--dry-run não grava nada")
        self.assertEqual(self.ran(), [], "--dry-run não roda o release_prepare")
        self.assertEqual(sorted(set(re.findall(r"SPEC-\d{4}", out.stdout))), list(ids), f"specs da versão{seen(out)}")
        self.assertEqual(groups(out.stdout), self.entries(p, *ids), f"entradas erradas{seen(out)}")
        self.assertIn(self.command(mode), out.stdout, "--dry-run mostra o comando que rodaria")

    def test_dry_run_lists_the_specs_closed_since_the_version(self):
        """SPEC-0125:UT-03 — fecha fora de ordem; o épico entregue não entra, a filha dele sim."""
        for policy in (COMMIT, RELEASE):
            with self.subTest(policy=policy):
                p = self.project(policy)
                self.close(p, "SPEC-0005", "SPEC-0003", "SPEC-0002", "SPEC-0004")
                self.preview(p, "SPEC-0002", "SPEC-0003", "SPEC-0005")

    def test_old_delivery_touched_again_is_not_new(self):
        """SPEC-0125:UT-03 — conta o status no commit do marcador, não o arquivo ter mudado de texto ou de nome."""
        for policy in (COMMIT, RELEASE):
            with self.subTest(policy=policy):
                p = self.project(policy)
                old = p.path("SPEC-0001")
                p.edit("SPEC-0001", "# SPEC-0001", "Nota acrescentada depois.\n\n# SPEC-0001")
                git(p.root, "mv", old.relative_to(p.root).as_posix(), "docs/specs/SPEC-0001-nome-novo.md")
                self.close(p, "SPEC-0002")
                self.preview(p, "SPEC-0002")

    def test_delivery_from_a_branch_older_than_the_version_is_new(self):
        """SPEC-0125:UT-03 — a branch fechou a spec antes da versão, mas só entrou na base depois dela."""
        for policy in (COMMIT, RELEASE):
            with self.subTest(policy=policy):
                p = self.project(policy)
                git(p.root, "checkout", "-qb", "antiga")
                self.close(p, "SPEC-0003")
                git(p.root, "checkout", "-q", "main")
                self.new_version(p)
                git(p.root, "merge", "-q", "--no-ff", "-m", "merge", "antiga")
                self.preview(p, "SPEC-0003")

    def test_delivery_parallel_to_the_version_pr_is_not_lost(self):
        """SPEC-0125:UT-09 — fechada na base com o PR de versão aberto: entra na seguinte, com merge, squash ou rebase."""
        def merge(p):
            git(p.root, "merge", "-q", "--no-ff", "-m", "chore: versão 1.1.0", "versao")

        def squash(p):
            git(p.root, "merge", "-q", "--squash", "versao")
            git(p.root, "commit", "-qm", "chore: versão 1.1.0")

        def rebase(p):
            git(p.root, "rebase", "-q", "main", "versao")
            git(p.root, "checkout", "-q", "main")
            git(p.root, "merge", "-q", "--ff-only", "versao")

        for enter in (merge, squash, rebase):
            with self.subTest(how=enter.__name__):
                p = self.project(prepare=f"release_prepare: {json.dumps(self.command('bump'))}\n")
                self.close(p, "SPEC-0002")
                git(p.root, "checkout", "-q", "-b", "versao")
                self.released(p, "SPEC-0002")
                commit(p.root, "chore: versão 1.1.0")
                git(p.root, "checkout", "-q", "main")
                self.close(p, "SPEC-0003")
                enter(p)
                self.preview(p, "SPEC-0003", mode="bump")
                self.released(p, "SPEC-0003")
                commit(p.root, "chore: versão 1.2.0")
                self.refused(p, 3)  # entrou uma vez só

    def test_marker_changed_for_another_reason_does_not_hide_a_delivery(self):
        """SPEC-0125:UT-09 (commit comum que muda o arquivo do marcador, sem PR de versão)"""
        p = self.project()
        p.set("SPEC-0003", title='"Estado | implemented | na lista"')  # o título não é o status
        self.new_version(p)
        self.close(p, "SPEC-0002", "SPEC-0003", "SPEC-0004")
        write(p.root, MARKER, "1.1.0\noutro campo\n")
        commit(p.root, "feat: muda outro campo do arquivo do marcador")
        self.preview(p, "SPEC-0002", "SPEC-0003")

    def test_index_already_up_to_date_does_not_hide_a_delivery(self):
        """SPEC-0125:UT-09 (projeto que adota a política: o INDEX.md já mostra a entrega que ainda não tem versão)"""
        p = self.project()
        self.close(p, "SPEC-0002")
        write(p.root, INDEX, p.run("index", "--stdout").stdout[:-1])
        commit(p.root, "docs: índice em dia")
        self.preview(p, "SPEC-0002")

    def test_only_the_marker_counts_without_an_index(self):
        """SPEC-0125:UT-09 (sem INDEX.md na HEAD, ou com `index_policy: commit`, as entregas antigas não voltam)"""
        def removed(p):
            git(p.root, "rm", "-q", INDEX)

        def ignored(p):
            removed(p)
            write(p.root, ".gitignore", INDEX + "\n")
            write(p.root, INDEX, "# índice que só existe nesta máquina\n")

        def outdated(p):
            write(p.root, INDEX, "# índice que ninguém regravou\n")

        for policy, change in ((RELEASE, removed), (RELEASE, ignored), (COMMIT, outdated), ("", outdated)):
            with self.subTest(policy=policy, index=change.__name__):
                p = self.project(policy)
                change(p)
                self.close(p, "SPEC-0002")
                self.preview(p, "SPEC-0002")

    def test_nothing_closed_since_the_version(self):
        """SPEC-0125:UT-04"""
        def epic_only(p):
            self.close(p, "SPEC-0004")

        def already_released(p):
            self.close(p, "SPEC-0002")
            self.new_version(p)

        for label, prepare in (("nenhuma", lambda p: None), ("só o épico", epic_only),
                               ("entregue e já versionada", already_released)):
            p = self.project()
            prepare(p)
            for args in ((), ("--dry-run",)):
                with self.subTest(case=label, args=args):
                    self.refused(p, 3, *args)


# ---------------------------------------------------------------- release: falhas

NOT_ROOT = unittest.skipIf(getattr(os, "geteuid", lambda: 1)() == 0, "root lê e escreve em arquivo sem permissão")


class ReleaseFailureTest(ReleaseTest):
    def docs(self, p: Repo, kind: str):
        """O INDEX.md e o CHANGELOG no git, fora dele, ou o INDEX.md sem existir."""
        if kind == "sem INDEX.md":
            git(p.root, "rm", "-q", INDEX)
            commit(p.root, "chore: sem índice")
        elif kind == "ignorados pelo git":
            git(p.root, "rm", "-q", "--cached", INDEX, CHANGELOG)
            write(p.root, ".gitignore", f"/{INDEX}\n/{CHANGELOG}\n")
            commit(p.root, "chore: índice e mudanças fora do git")
            write(p.root, INDEX, "# meu índice\r\n")

    def test_failed_prepare_brings_back_only_index_and_changelog(self):
        """SPEC-0125:UT-05 — os dois voltam byte a byte; o que o comando fez fica como está, no disco e no stage, e é listado."""
        changed = ("app/version.txt", "README.md", "gerado/novo.txt")
        for docs in ("no git", "ignorados pelo git", "sem INDEX.md"):
            for mode, code, left in (("ok", 7, ()), ("mess", 1, changed), ("mess-staged", 3, changed)):
                with self.subTest(docs=docs, mode=mode):
                    p = self.failing(mode, code)
                    self.docs(p, docs)
                    files, head, _ = self.state(p.root)
                    expected, status = self.alone(p, mode)
                    out = p.run("release")
                    self.assertEqual(out.returncode, 1, f"release_prepare com exit {code}: release sai com 1{seen(out)}")
                    self.assertRegex(out.stderr, rf"release_prepare.*\b{code}\b")
                    ran = self.ran()
                    self.assertEqual(len(ran), 1, "o release_prepare rodou uma vez")
                    self.assertNotIn(ran[0]["index"], (None, files.get(INDEX, b"").decode("utf-8")), "o release tinha gravado")
                    after, new_head, new_status = self.state(p.root)
                    self.assertEqual(new_head, head, "nada é commitado")
                    self.assertEqual(after, expected, f"o disco é o de antes, mais só o que o comando fez{seen(out)}")
                    self.assertEqual(self.others(new_status), status, "o stage que o comando deixou fica")
                    for name in left:
                        self.assertIn(name, self.told(out), f"a saída lista {name}{seen(out)}")
                    if mode == "mess-staged" and docs == "no git":
                        self.assertEqual(git(p.root, "show", f":{INDEX}"), ran[0]["index"], "também o INDEX.md no stage")
                        self.assertIn(INDEX, self.told(out), f"e a saída lista{seen(out)}")
                    if left:
                        self.undo(p.root, out, *changed[:2])
                        now = self.state(p.root)[0]
                        self.assertEqual([now.get(name) for name in changed[:2]], [files[name] for name in changed[:2]],
                                         f"o comando da saída desfaz a mudança{seen(out)}")
                        self.assertEqual(git(p.root, "diff", "--cached", "--name-only", "--", *changed[:2]), "", "e o stage dela")

    def test_index_or_changelog_changed_after_the_release_stays(self):
        """SPEC-0125:UT-05 — alguém mexeu num dos dois depois do `release`: esse não volta e é listado; o outro volta."""
        for docs, how, name in (("no git", "touch", INDEX), ("no git", "touch", CHANGELOG), ("no git", "drop", INDEX),
                                ("no git", "swap", INDEX), ("ignorados pelo git", "touch", INDEX),
                                ("ignorados pelo git", "touch", CHANGELOG), ("ignorados pelo git", "drop", CHANGELOG),
                                ("sem INDEX.md", "touch", INDEX)):
            with self.subTest(docs=docs, how=how, file=name):
                p = self.failing(f"{how}:{name}")
                self.docs(p, docs)
                expected = self.state(p.root)[0]
                expected.pop(name, None)
                out = p.run("release")
                self.assertEqual(out.returncode, 1, seen(out))
                written = self.ran()[0]["index" if name == INDEX else "changelog"]
                if how == "touch":
                    expected[name] = (written + "mexido depois do release\n").encode("utf-8")
                elif how == "swap":
                    expected[f"{name}/novo.txt"] = b"feito pelo comando\n"
                self.assertEqual(self.state(p.root)[0], expected, seen(out))
                self.assertIn(name, self.told(out), f"a saída diz que ele não voltou{seen(out)}")

    def test_index_or_changelog_swapped_by_a_link_stays(self):
        """SPEC-0125:UT-05 e SPEC-0125:UT-10 — o comando levou o arquivo para outro lugar e deixou um link: o destino fica igual."""
        target = Path(str(self.trace) + ".destino")
        for docs in ("no git", "ignorados pelo git"):
            for name, key in ((INDEX, "index"), (CHANGELOG, "changelog")):
                with self.subTest(docs=docs, file=name):
                    p = self.failing(f"link:{name}")
                    self.docs(p, docs)
                    before = self.state(p.root)[0]
                    out = p.run("release")
                    self.assertEqual(out.returncode, 1, seen(out))
                    self.assertEqual(target.read_bytes().decode("utf-8"), self.ran()[0][key],
                                     f"o release não escreve no destino do link{seen(out)}")
                    self.assertTrue((p.root / name).is_symlink(), "o link do comando fica")
                    after = self.state(p.root)[0]
                    del before[name], after[name]
                    self.assertEqual(after, before, "o outro volta")
                    self.assertIn(name, self.told(out), f"a saída diz que ele não voltou{seen(out)}")

    def test_index_or_changelog_that_is_a_broken_link_is_refused(self):
        """SPEC-0125:UT-10 (link para arquivo que não existe: exit 2, o link fica e o destino não nasce)"""
        target = self.tmp / "nao-existe.md"
        for name in (INDEX, CHANGELOG):
            with self.subTest(file=name):
                p = self.failing("ok")
                (p.root / name).unlink()
                (p.root / name).symlink_to(target)
                commit(p.root, "chore: link pendurado")
                self.refused(p, 2, words=[name.lower()])
                self.assertTrue((p.root / name).is_symlink(), "o link continua no lugar")
                self.assertEqual(os.readlink(p.root / name), str(target))
                self.assertFalse(target.exists(), "nada é gravado no destino")

    @NOT_ROOT
    def test_read_only_index_or_changelog_is_refused(self):
        """SPEC-0125:UT-10 (sem permissão de escrita: exit 2 com a mensagem, antes de gravar qualquer um dos dois)"""
        for name in (CHANGELOG, INDEX):
            with self.subTest(file=name):
                p = self.failing("ok")
                (p.root / name).chmod(0o444)
                before = self.state(p.root)
                out = process(p.root, "release")
                self.assertEqual(out.returncode, 2, seen(out))
                self.assertNotIn("Traceback", out.stderr)
                self.assertIn(name, out.stderr)
                self.assertEqual(self.state(p.root), before, "nada é gravado")
                self.assertEqual(self.ran(), [])

    @NOT_ROOT
    def test_folder_without_write_permission_is_refused(self):
        """SPEC-0125:UT-10 (o INDEX.md ainda não existe e a pasta dele não aceita arquivo novo: exit 2, nada gravado)"""
        p = self.failing("ok")
        self.docs(p, "sem INDEX.md")
        folder = (p.root / INDEX).parent
        self.addCleanup(folder.chmod, 0o755)  # sem isso a pasta temporária não pode ser apagada
        folder.chmod(0o555)
        before = self.state(p.root)
        out = process(p.root, "release")
        self.assertEqual(out.returncode, 2, seen(out))
        self.assertNotIn("Traceback", out.stderr)
        self.assertIn(INDEX, out.stderr)
        self.assertEqual(self.state(p.root), before, "nem o CHANGELOG é gravado")
        self.assertEqual(self.ran(), [])

    @NOT_ROOT
    def test_permission_taken_by_the_command_is_told(self):
        """SPEC-0125:UT-05 — o `release` não consegue devolver o arquivo: ele é listado, o outro volta, e não há traceback."""
        folder = str(Path(INDEX).parent)
        for docs, mode, denied, name in (("no git", "000", INDEX, INDEX), ("no git", "444", INDEX, INDEX),
                                         ("no git", "000", CHANGELOG, CHANGELOG), ("no git", "444", CHANGELOG, CHANGELOG),
                                         ("ignorados pelo git", "444", INDEX, INDEX), ("sem INDEX.md", "555", folder, INDEX)):
            with self.subTest(docs=docs, denied=denied, mode=mode):
                p = self.failing(f"deny:{mode}:{denied}")
                self.docs(p, docs)
                expected, path = self.state(p.root)[0], p.root / denied
                self.addCleanup(path.chmod, 0o755)
                out = process(p.root, "release")
                path.chmod(0o755 if path.is_dir() else 0o644)
                self.assertEqual(out.returncode, 1, seen(out))
                self.assertNotIn("Traceback", out.stderr)
                self.assertIn(name, self.told(out), f"a saída diz que ele não voltou{seen(out)}")
                expected[name] = self.ran()[0]["index" if name == INDEX else "changelog"].encode("utf-8")
                self.assertEqual(self.state(p.root)[0], expected, f"só ele fica como o `release` gravou{seen(out)}")

    def test_each_file_is_in_one_list(self):
        """SPEC-0125:UT-05 — nenhum arquivo aparece como voltou e como ficou, nem em duas listas do que ficou."""
        mess = (INDEX, CHANGELOG, "app/version.txt", "README.md", "gerado/novo.txt")
        for mode, names in (("mess", mess), ("mess-staged", mess), ("chmod", (INDEX, CHANGELOG, "app/version.txt")),
                            (f"touch:{INDEX}", (INDEX, CHANGELOG)), (f"link:{CHANGELOG}", (INDEX, CHANGELOG)),
                            ("folder", (INDEX, CHANGELOG, "README.md", "README.md/novo.txt"))):
            with self.subTest(mode=mode):
                out = self.failing(mode).run("release")
                self.assertEqual(out.returncode, 1, seen(out))
                lists = "\n".join(line for line in (out.stdout + out.stderr).splitlines() if "desfazer" not in line.lower())
                self.assertEqual({name: len(re.findall(rf"(?<![\w/]){re.escape(name)}(?![\w/])", lists)) for name in names},
                                 dict.fromkeys(names, 1), f"vezes que cada arquivo aparece{seen(out)}")

    def test_advice_says_what_the_command_discards(self):
        """SPEC-0125:UT-05 — a lista pode ter mudança da pessoa, e o comando descarta o que estiver no lugar do arquivo."""
        for mode in ("edit", "folder"):
            with self.subTest(mode=mode):
                out = self.failing(mode).run("release")
                self.assertEqual(out.returncode, 1, seen(out))
                for words in (r"pode[^.\n]*(?:mudança|edição|trabalho)", r"descarta|apaga", r"`git status`", r"`git diff HEAD`"):
                    self.assertRegex(out.stderr, words, seen(out))

    def test_status_that_fails_after_the_command_is_told(self):
        """SPEC-0125:UT-05 (o comando estragou o índice do git: a lista não sai, e a saída avisa)"""
        p = self.failing("break-status")
        before = [(p.root / name).read_bytes() for name in (INDEX, CHANGELOG)]
        out = p.run("release")
        self.assertEqual(out.returncode, 1, seen(out))
        self.assertEqual([(p.root / name).read_bytes() for name in (INDEX, CHANGELOG)], before, "os dois voltam assim mesmo")
        self.assertRegex(out.stderr, r"git status.*(?:falh|incomplet)", seen(out))

    def test_failure_shows_the_whole_reason(self):
        """SPEC-0125:UT-05 (o que o comando escreveu sai inteiro, sem corte)"""
        out = self.failing("explain", 5).run("release")
        self.assertEqual(out.returncode, 1, seen(out))
        self.assertIn("recusou o número: " + "motivo comprido, " * 12 + "fim do motivo\n", out.stdout + out.stderr)

    def test_command_that_does_not_exist_is_a_failure(self):
        """SPEC-0125:UT-05 (comando que o shell não acha)"""
        p = self.project(prepare='release_prepare: "comando-que-nao-existe-0125"\n')
        self.close(p, "SPEC-0002")
        before = self.state(p.root)
        out = p.run("release")
        self.assertEqual(out.returncode, 1, seen(out))
        self.assertEqual(self.state(p.root), before, "o INDEX.md e o CHANGELOG voltam")

    def test_invalid_marker_names_the_key(self):
        """SPEC-0125:UT-06 — vem antes da árvore suja e de não haver spec nova."""
        outside = self.tmp / "fora.txt"
        outside.write_text("1.0.0\n", encoding="utf-8")
        for label, marker in (("sem a chave", None), ("vazio", ""), ("não existe", "nada.txt"),
                              ("nunca commitado", "ignorado.txt"), ("fora do repositório", "../fora.txt"),
                              ("caminho absoluto", str(outside)), ("absoluto, dentro do repositório", "{root}/" + MARKER)):
            with self.subTest(case=label):
                p = self.project(marker="")
                write(p.root, ".gitignore", "ignorado.txt\n")
                write(p.root, "ignorado.txt", "1.0.0\n")
                block = "" if marker is None else f"release_marker: {json.dumps(marker.format(root=p.root))}\n"
                self.configure(p, "index_policy: release\n", block, f"release_prepare: {json.dumps(self.command())}\n")
                self.refused(p, 2, words=["release_marker"])  # nada novo
                self.close(p, "SPEC-0002")
                self.refused(p, 2, "--dry-run", words=["release_marker"])
                write(p.root, "README.md", "mudança sem commit\n")
                self.refused(p, 2, words=["release_marker"])

    def test_invalid_policy_names_the_key(self):
        """SPEC-0125:UT-06 (index_policy inválida: exit 2 no release e erro no validate)"""
        for label, policy in (("valor desconhecido", "index_policy: sempre\n"), ("lista", "index_policy: [release]\n"),
                              ("chave entre aspas, que o leitor não lê", '"index_policy": release\n'),
                              ("repetida", "index_policy: commit\nindex_policy: release\n")):
            with self.subTest(case=label):
                p = self.project(policy)
                self.close(p, "SPEC-0002")
                self.refused(p, 2, words=["index_policy"])
                out = p.run("validate")
                self.assertEqual(out.returncode, 1, seen(out))
                self.assertRegex(out.stdout, r"(?m)^ERROR sdd-config: .*index_policy", "o validate reprova a política")

    def test_dirty_tree_comes_before_nothing_new(self):
        """SPEC-0125:UT-06 (árvore suja: exit 2, também com arquivo novo e com o stage)"""
        def edited(root):
            write(root, "README.md", "mudança sem commit\n")

        def staged(root):
            edited(root)
            git(root, "add", "-A")

        for label, dirty in (("arquivo mudado", edited), ("no stage", staged),
                             ("arquivo novo", lambda root: write(root, "novo.txt", "x\n"))):
            for closed in ((), ("SPEC-0002",)):
                with self.subTest(case=label, closed=closed):
                    p = self.project()
                    self.close(p, *closed)
                    dirty(p.root)
                    out = self.refused(p, 2)
                    self.assertRegex((out.stdout + out.stderr).lower(), DIRTY,
                                     f"a mensagem deveria dizer que há mudança sem commit{seen(out)}")
                    self.assertNotIn("release_marker", out.stdout + out.stderr, "o marcador está certo")

    def test_shallow_clone_is_refused(self):
        """SPEC-0125:UT-06 (clone raso: o último commit do marcador pode ser outro)"""
        origin = self.project()
        self.close(origin, "SPEC-0002")
        root = self.tmp / "raso"
        git(self.tmp, "clone", "-q", "--depth", "1", origin.root.as_uri(), str(root))
        out = self.refused(Repo(root), 2)
        self.assertRegex((out.stdout + out.stderr).lower(), "raso|shallow")

    def test_unreadable_changelog_is_refused(self):
        """SPEC-0125:UT-06 (CHANGELOG fora de UTF-8: mensagem com o arquivo, e não um traceback)"""
        p = self.project()
        (p.root / CHANGELOG).write_bytes((HEADER + UNRELEASED + RELEASED).encode("latin-1"))
        self.close(p, "SPEC-0002")
        before = self.state(p.root)
        for args in ((), ("--dry-run",)):
            with self.subTest(args=args):
                out = process(p.root, "release", *args)
                self.assertEqual(out.returncode, 2, seen(out))
                self.assertNotIn("Traceback", out.stderr)
                self.assertIn(CHANGELOG, out.stderr)
                self.assertEqual(self.state(p.root), before)
                self.assertEqual(self.ran(), [])

    def test_private_mode_is_refused(self):
        """SPEC-0125:UT-06 (modo privado: o índice não está no repositório do time)"""
        e = PrivateRepo(self.tmp / "privado")
        e.init()
        write(e.spec_root, "sdd-config.yml", 'base_branch: main\nindex_policy: release\nrelease_marker: "README.md"\n'
                                             f"release_prepare: {json.dumps(self.command())}\n")
        self.assertEqual(e.run("new", "--tier", "full", "--title", "Carrinho").returncode, 0)
        self.assertEqual(e.run("set", "SPEC-0001", "status=implemented").returncode, 0)
        before = self.state(e.repo), self.state(e.spec_root)
        out = e.run("release")
        self.assertEqual(out.returncode, 2, seen(out))
        message = [line for line in out.stderr.splitlines() if not line.startswith(sg.PRIVATE_BANNER)]
        self.assertIn("privado", "\n".join(message), "a mensagem de erro, e não só a faixa do modo, diz o motivo")
        self.assertEqual((self.state(e.repo), self.state(e.spec_root)), before, "nada muda nos dois repositórios")
        self.assertEqual(self.ran(), [])


# ---------------------------------------------------------------- release: o trabalho da pessoa

class WorkSafetyTest(ReleaseTest):
    def files(self, p: Repo) -> dict:
        """{arquivo: bytes} do disco, sem depender do `git status`."""
        return {path.relative_to(p.root).as_posix(): path.read_bytes() for path in p.root.rglob("*")
                if path.is_file() and ".git" not in path.relative_to(p.root).parts}

    def interrupted(self, p: Repo, number: int, **env):
        """`release` num processo de verdade, que recebe o sinal com o release_prepare no meio do trabalho."""
        ready = Path(str(self.trace) + ".ready")
        ready.unlink(missing_ok=True)
        with subprocess.Popen([sys.executable, "-c", DEFAULT_SIGNALS, str(SCRIPT), "release"], cwd=p.root,
                              env=dict(os.environ, PYTHONUTF8="1", **env), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              encoding="utf-8") as run:
            try:
                end = time.monotonic() + 30
                while not ready.exists() and run.poll() is None and time.monotonic() < end:
                    time.sleep(0.02)
                self.assertTrue(ready.exists(), "preparo do teste: o release_prepare não chegou a rodar")
                run.send_signal(number)
                out, err = run.communicate(timeout=30)
            finally:
                run.kill()
        return subprocess.CompletedProcess("release", run.returncode, out, err)

    def out_of_time(self, p: Repo):
        """`release` com o limite de tempo do comando vencido assim que ele termina o trabalho: o caminho é o de verdade, só
        a espera encurta."""
        ready, communicate = Path(str(self.trace) + ".ready"), subprocess.Popen.communicate
        ready.unlink(missing_ok=True)

        def short(process, input=None, timeout=None):
            if timeout is not None and timeout >= 60:
                end = time.monotonic() + 30
                while not ready.exists() and process.poll() is None and time.monotonic() < end:
                    time.sleep(0.02)
                timeout = 0.3
            return communicate(process, input=input, timeout=timeout)

        with mock.patch.object(subprocess.Popen, "communicate", short):
            out = p.run("release")
        self.assertTrue(ready.exists(), "preparo do teste: o release_prepare não chegou a rodar")
        return out

    def check_only_the_command(self, p: Repo, mode: str, *names, run=None, alone=None):
        """A árvore depois da falha é a de antes, mais só o que o comando fez, e a saída lista `names`."""
        head = git(p.root, "rev-parse", "HEAD")
        expected, status = self.alone(p, alone or mode)
        out = run(p) if run else p.run("release")
        self.assertNotEqual(out.returncode, 0, f"a falha não é sucesso{seen(out)}")
        after, new_head, new_status = self.state(p.root)
        self.assertEqual(after, expected, seen(out))
        self.assertEqual((new_head, new_status.splitlines()), (head, status), seen(out))
        for name in names:
            self.assertRegex(self.told(out), rf"(?<![\w/]){re.escape(name)}(?!\w)", f"a saída lista {name}{seen(out)}")
        return out

    def test_git_status_that_fails_stops_the_release(self):
        """SPEC-0125:UT-10 — com um submódulo quebrado não dá para saber se há trabalho sem commit."""
        for mode, code in (("ok", 0), ("mess", 1)):
            with self.subTest(mode=mode):
                p = self.failing(mode, code)
                git(p.root, "update-index", "--add", "--cacheinfo", f"160000,{git(p.root, 'rev-parse', 'HEAD').strip()},sub")
                git(p.root, "commit", "-qm", "chore: submódulo")
                write(p.root, "sub/.git", "gitdir: /nao-existe\n")
                write(p.root, "src/a.txt", "trabalho da pessoa\n")
                broken = subprocess.run(["git", "status", "--porcelain"], check=False, cwd=p.root, capture_output=True)
                self.assertNotEqual(broken.returncode, 0, "preparo do teste: o git status deveria falhar")
                before = self.files(p)
                out = p.run("release")
                self.assertEqual(out.returncode, 2, f"git status que falha: release sai com 2{seen(out)}")
                self.assertEqual(self.files(p), before, "nada é gravado nem revertido")
                self.assertEqual(self.ran(), [])
                self.assertIn("git status", out.stdout + out.stderr)

    def test_hidden_local_change_stays(self):
        """SPEC-0125:UT-10 — arquivo que o `git status` não mostra, também quando é o CHANGELOG."""
        for flag in ("--assume-unchanged", "--skip-worktree"):
            for rel in ("src/a.txt", CHANGELOG):
                for mode in ("ok", "mess"):
                    with self.subTest(flag=flag, file=rel, mode=mode):
                        p = self.failing(mode)
                        git(p.root, "update-index", flag, rel)
                        write(p.root, rel, HEADER + "trabalho da pessoa\n\n" + RELEASED)
                        self.check_only_the_command(p, mode)

    def test_work_in_a_submodule_stays(self):
        """SPEC-0125:UT-10 (com `submodule.recurse=true`: trabalho de antes, que o status não mostra, e feito durante o comando)"""
        library = self.tmp / "moeda"
        library.mkdir()
        git(library, "init", "-q", "-b", "main")
        write(library, "taxa.txt", "v1\n")
        write(library, "nota.txt", "v1\n")
        commit(library, "feat: moeda")
        for mode, ignore in (("submodule", "none"), ("submodule", "all"), ("submodule-commit", "dirty")):
            with self.subTest(mode=mode, ignore=ignore):
                p = self.failing(mode)
                git(p.root, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(library), "libs/moeda")
                commit(p.root, "chore: submódulo")
                git(p.root, "config", "submodule.recurse", "true")
                git(p.root, "config", "submodule.libs/moeda.ignore", ignore)
                if mode == "submodule-commit":
                    git(p.root / "libs/moeda", "update-index", "--assume-unchanged", "nota.txt")
                    write(p.root, "libs/moeda/nota.txt", "trabalho da pessoa\n")
                    write(p.root, "libs/moeda/novo.txt", "trabalho da pessoa\n")
                self.check_only_the_command(p, mode, "libs/moeda")

    def test_only_what_the_command_did_is_left(self):
        """SPEC-0125:UT-10 — editado durante o comando, trocado por pasta, nome que parece padrão e git travado."""
        for mode, names in (("edit", ["src/a.txt"]), ("folder", ["README.md/novo.txt"]), ("lock", ["README.md"]),
                            ("special", ["especial/[a].txt", "especial/:topo.txt", "especial/com espaço é.txt"])):
            with self.subTest(mode=mode):
                p = self.failing(mode)
                for name in ("[a].txt", ":topo.txt", "com espaço é.txt", "a.txt"):
                    write(p.root, f"especial/{name}", "v1\n")
                commit(p.root, "docs: nomes especiais")
                self.check_only_the_command(p, mode, *names)

    def test_command_that_commits_or_switches_branch(self):
        """SPEC-0125:UT-11 — exit 1, nada volta, a mensagem diz de qual commit partiu, e o conselho de desfazer funciona."""
        for mode, code, detached in (("commit", 0, False), ("commit", 4, False), ("branch", 0, False), ("branch", 4, False),
                                     ("branch-commit", 0, False), ("branch", 0, True), ("commit", 4, True)):
            with self.subTest(mode=mode, code=code, detached=detached):
                p = self.failing(mode, code)
                if detached:
                    git(p.root, "checkout", "-q", "--detach")
                start = git(p.root, "rev-parse", "HEAD", "--abbrev-ref", "HEAD").split()
                out = p.run("release")
                text = out.stdout + out.stderr
                self.assertEqual(out.returncode, 1, f"o comando não pode mexer na história nem na branch{seen(out)}")
                self.assertIn(start[0][:7], text, f"a mensagem cita o commit anterior{seen(out)}")
                self.assertNotRegex(text.lower(), CLAIMS)
                files = self.state(p.root)[0]
                self.assertEqual(files[INDEX].decode("utf-8") + "\n", p.run("index", "--stdout").stdout,
                                 "o INDEX.md do release continua lá")
                self.assertIn("- Carrinho (SPEC-0002)\n", files[CHANGELOG].decode("utf-8"))
                if "commit" in mode:
                    self.assertEqual(git(p.root, "log", "-1", "--format=%s %P").strip(), f"commit do comando {start[0]}")
                if "branch" in mode:
                    self.assertEqual(git(p.root, "rev-parse", "--abbrev-ref", "HEAD").strip(), "do-comando")

                self.undo(p.root, out)
                self.assertEqual(git(p.root, "rev-parse", "HEAD", "--abbrev-ref", "HEAD").split(), start,
                                 f"depois do conselho, o commit e a branch são os de antes{seen(out)}")
                self.assertEqual(self.state(p.root)[0], files, f"e nenhum arquivo muda no disco{seen(out)}")

    def test_interruption_and_time_limit(self):
        """SPEC-0125:UT-05 e SPEC-0125:UT-10 — a saída diz o motivo, o INDEX.md e o CHANGELOG voltam e a edição feita
        enquanto o comando rodava fica no lugar."""
        for label, reason, run in (("SIGTERM", "interromp", lambda p: self.interrupted(p, signal.SIGTERM)),
                                   ("Ctrl-C", "interromp", lambda p: self.interrupted(p, signal.SIGINT)),
                                   ("tempo esgotado", r"tempo|timeout|30 min", self.out_of_time)):
            with self.subTest(case=label):
                out = self.check_only_the_command(self.failing("wait"), "wait", "src/a.txt", run=run, alone="edit")
                self.assertRegex(out.stderr.lower(), reason, f"a saída diz o motivo{seen(out)}")
                self.assertRegex(out.stderr, r"git (restore|checkout|stash|reset)", "e como desfazer")
                if run == self.out_of_time:
                    self.assertIn("já subi o número\n", out.stdout, "o que o comando escreveu antes de o tempo acabar")
                    self.assertIn("falta publicar\n", out.stderr)

    def test_second_signal_does_not_stop_the_cleanup(self):
        """SPEC-0125:UT-05 — o `git` do teste manda outro sinal ao `release` quando a limpeza o chama, antes de os dois voltarem."""
        program = self.tmp / "bin" / "git"
        ready = shlex.quote(str(self.trace) + ".ready")
        for first, second in ((signal.SIGTERM, signal.SIGTERM), (signal.SIGINT, signal.SIGINT), (signal.SIGTERM, signal.SIGINT)):
            with self.subTest(first=first.name, second=second.name):
                write(program.parent, "git", f"#!/bin/sh\n[ -e {ready} ] && kill -{int(second)} $PPID && : > {ready}.sinal\n"
                                             f'exec {shlex.quote(shutil.which("git"))} "$@"\n')
                program.chmod(0o755)
                sent = Path(str(self.trace) + ".ready.sinal")
                sent.unlink(missing_ok=True)
                self.check_only_the_command(
                    self.failing("wait"), "wait", "src/a.txt", alone="edit",
                    run=lambda p, first=first: self.interrupted(p, first, PATH=f"{program.parent}{os.pathsep}{os.environ['PATH']}"))
                self.assertTrue(sent.exists(), "preparo do teste: o segundo sinal não foi mandado")

    def test_marker_with_pathspec_characters(self):
        """SPEC-0125:UT-06 (o marcador é um nome, não um padrão que casa com outro arquivo)"""
        p = self.project(COMMIT, marker='release_marker: "app/v[1].txt"\n')
        write(p.root, "app/v[1].txt", "1.0.0\n")
        commit(p.root, "chore: marcador novo")
        self.close(p, "SPEC-0002")
        write(p.root, "app/v1.txt", "outro arquivo\n")
        commit(p.root, "chore: arquivo que o padrão pegaria")
        self.released(p, "SPEC-0002")


# ---------------------------------------------------------------- integração

class ReleaseFlowTest(ReleaseTest):
    def test_release_writes_index_and_changelog_and_calls_the_command(self):
        """SPEC-0125:IT-01 — processo de verdade, chamado de uma subpasta."""
        p = self.project(prepare=f"release_prepare: {json.dumps(self.command('bump'))}\n")
        self.close(p, "SPEC-0005", "SPEC-0003", "SPEC-0002")
        head = git(p.root, "rev-parse", "HEAD")
        out = process(p.root / "src", "release")
        self.assertEqual(out.returncode, 0, seen(out))

        index = (p.root / INDEX).read_text(encoding="utf-8")
        self.assertEqual(index + "\n", p.run("index", "--stdout").stdout, "o INDEX.md é o atual")
        self.check_changelog(p, "SPEC-0002", "SPEC-0003", "SPEC-0005")
        self.assertEqual(self.ran(), [{"specs": "SPEC-0002 SPEC-0003 SPEC-0005", "cwd": str(p.root), "index": index,
                                       "changelog": (p.root / CHANGELOG).read_text(encoding="utf-8")}],
                         "o comando roda uma vez, na raiz, depois do índice e do CHANGELOG gravados")
        self.assertEqual(git(p.root, "rev-parse", "HEAD"), head, "nada é commitado")
        self.assertEqual(set(git(p.root, "diff", "HEAD", "--name-only").split()), {INDEX, CHANGELOG, MARKER})

        commit(p.root, "chore: versão 1.1.0")  # o PR de versão entrou: o marcador andou
        self.refused(p, 3)

    def test_spec_already_in_the_changelog_is_not_repeated(self):
        """SPEC-0125:IT-01 (spec já citada: no [Unreleased] ou numa versão; o comando recebe a lista inteira)"""
        p = self.project()
        hand = UNRELEASED.replace("- Aviso escrito à mão", "- Carrinho não vaza o preço (SPEC-0002)")
        released = RELEASED.replace("- Correção sem spec", "- Preço com centavos, adiantado (SPEC-0003)")
        write(p.root, CHANGELOG, HEADER + hand + released)
        self.close(p, "SPEC-0002", "SPEC-0003", "SPEC-0005")
        self.released(p, "SPEC-0002", "SPEC-0003", "SPEC-0005")
        self.check_changelog(p, "SPEC-0005", hand=hand, released=released)

    def test_only_a_spec_in_parentheses_in_an_item_is_already_there(self):
        """SPEC-0125:UT-03 — citada de passagem ganha entrada; a que fica sem entrada é listada com o motivo."""
        p = self.project()
        hand = ("## [Unreleased]\n\nLeia antes o guia (SPEC-0006).\n\n### Added\n- Carrinho e preço juntos (SPEC-0002, SPEC-0003)\n"
                "- O total aparece na tela, como pede a SPEC-0005\n\n")
        write(p.root, CHANGELOG, HEADER + hand + RELEASED)
        self.close(p, "SPEC-0002", "SPEC-0003", "SPEC-0005", "SPEC-0006")
        for args in (("--dry-run",), ()):
            with self.subTest(args=args):
                out = p.run("release", *args)
                self.assertEqual(out.returncode, 0, seen(out))
                lines = [line for line in (out.stdout + out.stderr).splitlines() if "citad" in line.lower()]
                self.assertEqual(set(re.findall(r"SPEC-\d{4}", "\n".join(lines))), {"SPEC-0002", "SPEC-0003"},
                                 f"a saída diz quais já estavam citadas{seen(out)}")
        self.check_changelog(p, "SPEC-0005", "SPEC-0006", hand=hand)
        self.assertIn("\nLeia antes o guia (SPEC-0006).\n", (p.root / CHANGELOG).read_text(encoding="utf-8"))

    def test_only_a_file_that_changed_is_reported_as_written(self):
        """SPEC-0125:IT-01 (`escrito` não cita o INDEX.md que já estava em dia nem o CHANGELOG que já tinha as entradas)"""
        def current_index(p):
            write(p.root, INDEX, p.run("index", "--stdout").stdout[:-1])

        def current_changelog(p):
            write(p.root, CHANGELOG, HEADER + "## [Unreleased]\n\n### Added\n- Carrinho (SPEC-0002)\n\n" + RELEASED)

        for prepare, names in ((current_index, {CHANGELOG}), (current_changelog, {INDEX})):
            with self.subTest(case=prepare.__name__):
                p = self.project()
                self.close(p, "SPEC-0002")
                prepare(p)
                commit(p.root, "docs: já em dia")
                out = self.released(p, "SPEC-0002")
                lines = "\n".join(re.findall(r"^.*\bescrit.*$", out.stdout + out.stderr, re.MULTILINE))
                self.assertEqual({name for name in (INDEX, CHANGELOG) if name in lines}, names, seen(out))
                self.assertEqual(set(git(p.root, "diff", "HEAD", "--name-only").split()), names)

    def test_signed_commits_shown_by_git_log(self):
        """SPEC-0125:IT-01 (`log.showSignature=true` põe a conferência da assinatura na saída do `git log`)"""
        signer = self.tmp / "assina"
        signer.write_text('#!/bin/sh\ncase "$*" in *--verify*) echo "assinatura conferida" >&2;; *) cat > /dev/null; '
                          'echo "[GNUPG:] SIG_CREATED x" >&2; printf -- "-----BEGIN PGP SIGNATURE-----\\nx\\n'
                          '-----END PGP SIGNATURE-----\\n";; esac\n', encoding="utf-8")
        signer.chmod(0o755)
        p = self.project()
        for key, value in (("gpg.program", str(signer)), ("commit.gpgSign", "true"), ("log.showSignature", "true")):
            git(p.root, "config", key, value)
        self.new_version(p)
        self.assertIn("assinatura conferida", git(p.root, "log", "-1", "--format=%H"), "preparo do teste: commit sem assinatura")
        self.close(p, "SPEC-0002")
        self.released(p, "SPEC-0002")
        self.check_changelog(p, "SPEC-0002")

    def test_changelog_shapes(self):
        """SPEC-0125:IT-01 (sem [Unreleased], a seção nasce antes da versão mais nova; vazia no fim do arquivo, é usada)"""
        for label, header, hand, released in (("sem Unreleased", HEADER, "", RELEASED),
                                              ("Unreleased vazio", HEADER, "## [Unreleased]\n\n", RELEASED),
                                              ("só o Unreleased", HEADER, "## [Unreleased]\n", "")):
            with self.subTest(case=label):
                p = self.project()
                write(p.root, CHANGELOG, header + hand + released)
                self.close(p, "SPEC-0002", "SPEC-0003")
                self.released(p, "SPEC-0002", "SPEC-0003")
                self.check_changelog(p, "SPEC-0002", "SPEC-0003", header=header, hand=hand, released=released)

    def test_configured_changelog_and_missing_file(self):
        """SPEC-0125:IT-01 (o arquivo é o de `changelog`; sem ele, as entradas são impressas)"""
        p = self.project(marker=f'release_marker: "{MARKER}"\nchangelog: docs/mudancas.md\n')
        self.close(p, "SPEC-0002", "SPEC-0003")
        out = self.released(p, "SPEC-0002", "SPEC-0003")
        self.assertEqual(groups(out.stdout), self.entries(p, "SPEC-0002", "SPEC-0003"), f"entradas impressas{seen(out)}")
        self.assertFalse((p.root / "docs/mudancas.md").exists(), "o release não cria o CHANGELOG")
        self.assertEqual(git(p.root, "diff", "HEAD", "--name-only").split(), [INDEX])

        git(p.root, "checkout", "-q", "--", ".")
        write(p.root, "docs/mudancas.md", HEADER + UNRELEASED + RELEASED)
        commit(p.root, "docs: cria o arquivo de mudanças")
        self.released(p, "SPEC-0002", "SPEC-0003")
        self.assertEqual(set(git(p.root, "diff", "HEAD", "--name-only").split()), {INDEX, "docs/mudancas.md"})

    def test_release_without_the_command_and_with_the_commit_policy(self):
        """SPEC-0125:IT-01 (release_prepare é opcional, e o release vale também com `commit` e sem a chave)"""
        for label, policy, prepare in (("sem release_prepare", "index_policy: release\n", ""),
                                       ("release_prepare vazio", "index_policy: release\n", 'release_prepare: ""\n'),
                                       ("política commit", "index_policy: commit\n", None),
                                       ("sem a política", "", None)):
            with self.subTest(case=label):
                p = self.project(policy, prepare=prepare)
                self.close(p, "SPEC-0002")
                out = p.run("release")
                self.assertEqual(out.returncode, 0, seen(out))
                self.assertEqual(len(self.ran()), 1 if prepare is None else 0)
                self.assertEqual((p.root / INDEX).read_text(encoding="utf-8") + "\n", p.run("index", "--stdout").stdout)
                self.check_changelog(p, "SPEC-0002")


class SubfolderTest(ReleaseTest):
    """O projeto fica em apps/loja de um repositório que tem outras coisas, com mudanças ainda sem commit."""

    def subproject(self, mode: str, code: int, policy=COMMIT, marker=MARKER):
        """(projeto, raiz do repositório). A raiz tem um arquivo com o mesmo caminho do marcador, mudado depois."""
        top = self.tmp / "mono"
        shutil.copytree(_BASE["tmp"] / "base", top / "apps/loja", ignore=shutil.ignore_patterns(".git"))
        git(top, "init", "-q", "-b", "main")
        for name in ("outro/mudado.txt", "outro/no-stage.txt", "README.md", "so-na-raiz.txt"):
            write(top, name, "v1\n")
        p = Repo(top / "apps/loja")
        self.configure(p, policy, f'release_marker: "{marker}"\n',
                       f"release_prepare: {json.dumps(self.command(mode, code))}\n")
        self.close(p, "SPEC-0003")
        write(top, MARKER, "de outro projeto\n")
        commit(top, "chore: versão de outro projeto")
        write(top, "outro/no-stage.txt", "v2\n")
        git(top, "add", "-A")
        write(top, "outro/mudado.txt", "v2\n")
        write(top, "README.md", "v2\n")
        write(top, "outro/novo.txt", "novo\n")
        return p, top

    def test_only_the_project_counts(self):
        """SPEC-0125:IT-01 (projeto numa subpasta: marcador e specs lidos em relação a ele; o resto não atrapalha)"""
        p, top = self.subproject("bump", 0)
        outside = git(top, "status", "--porcelain")
        self.released(p, "SPEC-0003")
        self.check_changelog(p, "SPEC-0003")
        changed = {f" M apps/loja/{name}" for name in (INDEX, CHANGELOG, MARKER)}
        self.assertEqual(set(git(top, "status", "--porcelain").splitlines()), {*outside.splitlines(), *changed})

    def test_marker_and_index_are_the_ones_of_the_project(self):
        """SPEC-0125:UT-06 (arquivo de mesmo nome na raiz do repositório não vale) e SPEC-0125:UT-09 (o INDEX.md também)"""
        p, top = self.subproject("ok", 0, marker="so-na-raiz.txt")
        self.refused(p, 2, words=["release_marker"])
        shutil.rmtree(top)
        p, top = self.subproject("ok", 0, RELEASE)
        write(p.root, MARKER, "outro campo\n")
        git(top, "commit", "-qm", "feat: muda o arquivo do marcador", "--", f"apps/loja/{MARKER}")
        self.released(p, "SPEC-0003")

    def test_dirty_project_in_a_subfolder(self):
        """SPEC-0125:UT-06 (na subpasta, a mudança sem commit do próprio projeto continua valendo)"""
        p, _ = self.subproject("ok", 0)
        write(p.root, "novo.txt", "x\n")
        out = self.refused(p, 2)
        self.assertRegex((out.stdout + out.stderr).lower(), DIRTY)

    def test_failure_lists_only_the_project(self):
        """SPEC-0125:UT-05 (projeto numa subpasta: a lista é só dele, com nomes a partir da raiz dele, e o stage dos outros fica)"""
        p, top = self.subproject("mess", 1)
        files, head, _ = self.state(top)
        expected, status = self.alone(p, "mess", top)
        out = p.run("release")
        self.assertEqual(out.returncode, 1, seen(out))
        after, new_head, new_status = self.state(top)
        self.assertEqual(after, expected, "sobra só o que o comando fez no projeto")
        self.assertEqual((new_head, new_status.splitlines()), (head, status))
        told = self.told(out)
        for name in ("app/version.txt", "README.md", "gerado/novo.txt"):
            self.assertRegex(told, rf"(?<![\w/]){re.escape(name)}")
        for name in ("mudado.txt", "no-stage.txt", "outro/novo.txt"):
            self.assertNotIn(name, told, f"esse arquivo não é do projeto{seen(out)}")
        self.undo(p.root, out, "app/version.txt", "README.md")
        now = self.state(top)[0]
        now.pop("apps/loja/gerado/novo.txt", None)
        self.assertEqual(now, files, "desfazer não toca fora do projeto")


class TwoPullRequestsTest(ReleaseTest):
    def test_two_branches_from_the_same_point_enter_without_conflict(self):
        """SPEC-0125:IT-02 — com `commit` o índice conflita: é a prova de que o teste mede a coisa certa."""
        for policy, conflicts in (("commit", [INDEX]), ("release", [])):
            with self.subTest(policy=policy):
                p = self.project(f"index_policy: {policy}\n")
                write(p.root, INDEX, p.run("index", "--stdout").stdout[:-1])
                commit(p.root, "docs: índice em dia")
                for sid in ("SPEC-0002", "SPEC-0003"):
                    git(p.root, "checkout", "-q", "-b", sid, "main")
                    write(p.root, f"src/{sid}.txt", "entrega\n")
                    for args in (("gate", sid, "G0", "--run", "--allow-dirty"), ("set", sid, "status=implemented"), ("index",)):
                        out = p.run(*args)
                        self.assertEqual(out.returncode, 0, seen(out))
                    commit(p.root, f"feat: entrega {sid}")
                git(p.root, "checkout", "-q", "main")
                git(p.root, "merge", "-q", "--no-ff", "-m", "PR 1", "SPEC-0002")
                git(p.root, "merge", "-q", "--no-ff", "-m", "PR 2", "SPEC-0003", ok=False)
                self.assertEqual(git(p.root, "diff", "--name-only", "--diff-filter=U").split(), conflicts,
                                 f"arquivos em conflito com index_policy: {policy}")
                if not conflicts:
                    self.assertEqual(git(p.root, "log", "-1", "--format=%s").strip(), "PR 2", "a segunda branch entrou")
                    self.released(p, "SPEC-0002", "SPEC-0003")


if __name__ == "__main__":
    unittest.main()
