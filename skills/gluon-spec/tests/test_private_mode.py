"""Modo privado (SPEC-0002): o estado do SDD fica fora do repositório do time (ADR-0006).

Cada teste isola HOME, SDD_CONFIG_HOME e XDG_* num diretório temporário: nada lê ou grava o registro real.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "spec_graph.py"
sys.path.insert(0, str(SCRIPT.parent))
import spec_graph as sg

BANNER = "MODO PRIVADO"


def limite(linha_de_base):
    """Limite de tempo (s) do leak-check: 2 s ou 3x a linha de base medida na mesma execução.

    A linha de base roda um `git show` por commit do intervalo, o mesmo perfil de processos do leak-check.
    """
    return max(2.0, 3 * linha_de_base)


def git(cwd, *args, env=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout


class PrivateEnv:
    """Diretório temporário com um repositório "do time", um remoto bare e o ambiente do usuário isolado."""

    def __init__(self, tmp: Path, remote_url="git@github.com:Org/Repo.git"):
        self.tmp = tmp
        tmp.mkdir(parents=True, exist_ok=True)
        self.home = tmp / "home"
        self.config_home = tmp / "config"
        self.home.mkdir()
        # CLAUDE_CONFIG_DIR temporário (SPEC-0068): o hook do leak-check procura a ferramenta no plugin e nas
        # cópias de skill do usuário; nenhuma variável CLAUDE_* do ambiente real chega aos processos.
        self.claude_config = tmp / "claude-config"
        self.claude_config.mkdir()
        base_env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_")}
        self.env = dict(base_env, HOME=str(self.home), SDD_CONFIG_HOME=str(self.config_home),
                        CLAUDE_CONFIG_DIR=str(self.claude_config),
                        XDG_CONFIG_HOME=str(tmp / "xdg-config"), XDG_DATA_HOME=str(tmp / "xdg-data"),
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                        GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1")
        self.repo = tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main", env=self.env)
        (self.repo / "README.md").write_text("# time\n", encoding="utf-8")
        git(self.repo, "add", "-A", env=self.env)
        git(self.repo, "commit", "-qm", "init", env=self.env)
        if remote_url:
            git(self.repo, "remote", "add", "origin", remote_url, env=self.env)
        self.spec_root = tmp / "sdd" / "Org" / "Repo"

    @property
    def registry(self) -> Path:
        return self.config_home / "projects.json"

    def run(self, *args, cwd=None):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.repo, capture_output=True,
                              text=True, env=self.env, check=False)

    def init(self, *extra):
        out = self.run("private", "init", "--spec-root", str(self.spec_root), *extra)
        assert out.returncode == 0, out.stdout + out.stderr
        return out

    def repo_status(self) -> str:
        return git(self.repo, "status", "--porcelain", "--untracked-files=all", env=self.env)

    def root_log(self) -> list:
        return git(self.spec_root, "log", "--format=%s", env=self.env).splitlines()


class PrivateTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.e = PrivateEnv(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class RemoteNormalizationTest(unittest.TestCase):
    def test_same_repository_in_every_url_form_gives_the_same_key(self):
        """SPEC-0003:UT-01"""
        for url in ("git@github.com:Org/Repo.git", "https://user@github.com/Org/Repo",
                    "ssh://git@GitHub.com:22/Org/Repo.git"):
            self.assertEqual(sg.normalize_remote(url), "github.com/Org/Repo", url)
        self.assertEqual(sg.normalize_remote("https://gitlab.example.com/grupo/sub/repo.git"),
                         "gitlab.example.com/grupo/sub/repo")


class ResolveModeTest(unittest.TestCase):
    def test_lookup_by_remote_by_path_and_missing(self):
        """SPEC-0003:UT-02"""
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        with_remote = PrivateEnv(tmp / "a").repo
        no_remote_env = PrivateEnv(tmp / "b", remote_url=None)
        other = PrivateEnv(tmp / "c", remote_url="git@github.com:Org/Other.git")
        config = tmp / "config"
        config.mkdir()
        (config / "projects.json").write_text(json.dumps({"projects": {
            "github.com/Org/Repo": {"mode": "private", "spec_root": str(tmp / "sdd/repo"), "sync": "none"},
            str(no_remote_env.repo.resolve()): {"mode": "private", "spec_root": str(tmp / "sdd/local"), "sync": "push"},
        }}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"SDD_CONFIG_HOME": str(config)}):
            mode = sg.resolve_mode(with_remote)
            self.assertEqual((mode["mode"], Path(mode["spec_root"]), mode["sync"]), ("private", tmp / "sdd/repo", "none"))
            mode = sg.resolve_mode(no_remote_env.repo)
            self.assertEqual((Path(mode["spec_root"]), mode["sync"]), (tmp / "sdd/local", "push"))
            self.assertIsNone(sg.resolve_mode(other.repo))
        with mock.patch.dict(os.environ, {"SDD_CONFIG_HOME": str(tmp / "nowhere")}):
            self.assertIsNone(sg.resolve_mode(with_remote))


class ModeContractTest(PrivateTestCase):
    def test_project_exposes_the_mode_api(self):
        """SPEC-0003:CT-01"""
        with mock.patch.dict(os.environ, self.e.env, clear=True):
            full = sg.Project(self.e.repo)
            self.assertFalse(full.private)
            self.assertIsNone(full.spec_root)
            self.assertEqual(full.specs_dir, self.e.repo / "docs" / "specs")
            self.assertEqual(full.adr_dir, self.e.repo / "docs" / "adr")
            self.assertEqual(full.config_path, self.e.repo / "docs" / "specs" / "sdd-config.yml")
        self.e.init()
        with mock.patch.dict(os.environ, self.e.env, clear=True):
            private = sg.Project(self.e.repo)
            self.assertTrue(private.private)
            root = self.e.spec_root.resolve()
            self.assertEqual(private.spec_root, root)
            self.assertEqual(private.sync, "none")
            self.assertEqual(private.specs_dir, root / "specs")
            self.assertEqual(private.adr_dir, root / "adr")
            self.assertEqual(private.config_path, root / "sdd-config.yml")
            (private.specs_dir / "nota.md").write_text("x\n", encoding="utf-8")
            before = len(self.e.root_log())
            sg.commit_records(private, "sdd: teste")
            self.assertEqual(len(self.e.root_log()), before + 1)


class PrivateInitTest(PrivateTestCase):
    def test_init_registers_and_creates_versioned_spec_root(self):
        """SPEC-0003:IT-01
        SPEC-0012:UT-02 (o esperado é o caminho resolvido, como o private init grava)
        """
        out = self.e.init()
        self.assertIn("modo privado ativado para github.com/Org/Repo", out.stdout)
        entry = json.loads(self.e.registry.read_text(encoding="utf-8"))["projects"]["github.com/Org/Repo"]
        self.assertEqual((entry["mode"], Path(entry["spec_root"]), entry["sync"]),
                         ("private", self.e.spec_root.resolve(), "none"))
        for name in ("specs", "adr", "sdd-config.yml", ".git"):
            self.assertTrue((self.e.spec_root / name).exists(), name)
        self.assertEqual(len(self.e.root_log()), 1)
        self.assertEqual(self.e.repo_status(), "")

    def test_repository_with_versioned_sdd_is_refused(self):
        """SPEC-0003:IT-07"""
        (self.e.repo / "docs/specs").mkdir(parents=True)
        (self.e.repo / "docs/specs/sdd-config.yml").write_text("base_branch: main\n", encoding="utf-8")
        git(self.e.repo, "add", "-A", env=self.e.env)
        git(self.e.repo, "commit", "-qm", "sdd", env=self.e.env)
        out = self.e.run("private", "init", "--spec-root", str(self.e.spec_root))
        self.assertEqual(out.returncode, 2, out.stdout)
        self.assertIn("modo completo", out.stderr)
        self.assertFalse(self.e.registry.exists())

    def test_spec_root_inside_the_repository_is_refused(self):
        """SPEC-0008:UT-01"""
        for inside in (self.e.repo / "notas", self.e.repo):
            out = self.e.run("private", "init", "--spec-root", str(inside))
            self.assertEqual(out.returncode, 2, out.stdout + out.stderr)
            self.assertIn(str(self.e.repo), out.stderr)
            self.assertFalse(self.e.registry.exists())
        self.assertFalse((self.e.repo / "notas").exists())
        self.assertEqual(self.e.repo_status(), "")
        outside = self.e.run("private", "init", "--spec-root", str(self.tmp / "fora"))
        self.assertEqual(outside.returncode, 0, outside.stderr)

    def test_invalid_registry_stops_every_command(self):
        """SPEC-0003:IT-08"""
        self.e.config_home.mkdir()
        self.e.registry.write_text("{ quebrado", encoding="utf-8")
        out = self.e.run("status")
        self.assertEqual(out.returncode, 2)
        self.assertIn(str(self.e.registry), out.stderr)

    def test_off_removes_entry_and_keeps_spec_root(self):
        """SPEC-0003:IT-09"""
        self.e.init()
        out = self.e.run("private", "off")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn(str(self.e.spec_root), out.stdout)
        self.assertNotIn("github.com/Org/Repo", json.loads(self.e.registry.read_text(encoding="utf-8"))["projects"])
        self.assertTrue(self.e.spec_root.is_dir())
        self.assertNotIn(BANNER, self.e.run("status").stderr)


class PrivateWorkTest(PrivateTestCase):
    def test_commands_write_only_to_spec_root_and_commit_there(self):
        """SPEC-0003:IT-02"""
        self.e.init()
        before = len(self.e.root_log())
        for args in (("new", "--tier", "lite", "--title", "Corrige soma"), ("set", "SPEC-0001", "external=[jira:PAY-1]"),
                     ("gate", "SPEC-0001", "G0", "--run"), ("index",)):
            out = self.e.run(*args)
            self.assertTrue(out.stderr.startswith(BANNER), (args, out.stderr))
        self.assertTrue(list((self.e.spec_root / "specs").glob("SPEC-0001-*.md")))
        self.assertTrue((self.e.spec_root / "specs" / "INDEX.md").exists())
        self.assertGreaterEqual(len(self.e.root_log()), before + 4)
        self.assertEqual(self.e.repo_status(), "")
        self.assertFalse((self.e.repo / "docs").exists())

    def test_repository_only_commands_are_refused(self):
        """SPEC-0003:IT-03"""
        self.e.init()
        for args in (("vendor", "--ci", "generic"), ("pr-check",)):
            out = self.e.run(*args)
            self.assertEqual(out.returncode, 2, args)
            self.assertIn("não se aplica em modo privado", out.stderr)
        self.assertEqual(self.e.repo_status(), "")

    def test_worktree_resolves_the_same_spec_root(self):
        """SPEC-0003:IT-05"""
        self.e.init()
        wt = self.tmp / "wt"
        git(self.e.repo, "worktree", "add", "-q", "-b", "feat/x", str(wt), env=self.e.env)
        out = self.e.run("status", cwd=wt)
        self.assertIn(str(self.e.spec_root), out.stderr)

    def test_sync_push_none_failure_and_pending_warnings(self):
        """SPEC-0003:IT-06"""
        bare = self.tmp / "remote.git"
        git(self.tmp, "init", "-q", "--bare", str(bare), env=self.e.env)
        self.e.init("--sync", "push")
        git(self.e.spec_root, "remote", "add", "origin", str(bare), env=self.e.env)
        git(self.e.spec_root, "push", "-q", "-u", "origin", "HEAD", env=self.e.env)
        self.assertEqual(self.e.run("new", "--tier", "lite", "--title", "Um").returncode, 0)
        head = git(self.e.spec_root, "rev-parse", "HEAD", env=self.e.env).strip()
        self.assertIn(head, git(bare, "log", "--all", "--format=%H", env=self.e.env))

        self.e.run("private", "init", "--spec-root", str(self.e.spec_root), "--sync", "none")
        self.assertEqual(self.e.run("new", "--tier", "lite", "--title", "Dois").returncode, 0)
        head = git(self.e.spec_root, "rev-parse", "HEAD", env=self.e.env).strip()
        self.assertNotIn(head, git(bare, "log", "--all", "--format=%H", env=self.e.env))

        self.e.run("private", "init", "--spec-root", str(self.e.spec_root), "--sync", "push")
        git(self.e.spec_root, "remote", "set-url", "origin", str(self.tmp / "inexistente.git"), env=self.e.env)
        out = self.e.run("new", "--tier", "lite", "--title", "Tres")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("push", out.stderr)

        (self.e.spec_root / "specs" / "rascunho.md").write_text("x\n", encoding="utf-8")
        for args in (("status",), ("private", "status")):
            out = self.e.run(*args)
            self.assertIn("sem commit", out.stdout + out.stderr, args)


class FullModeGuardTest(PrivateTestCase):
    def test_entry_for_another_repository_keeps_full_mode(self):
        """SPEC-0003:IT-04 (guarda)"""
        self.e.config_home.mkdir()
        self.e.registry.write_text(json.dumps({"projects": {"github.com/Org/Other": {
            "mode": "private", "spec_root": str(self.tmp / "sdd/other"), "sync": "none"}}}), encoding="utf-8")
        for args in (("new", "--tier", "lite", "--title", "Corrige soma"), ("validate",), ("index",), ("status",)):
            out = self.e.run(*args)
            self.assertNotIn(BANNER, out.stderr, args)
        self.assertTrue(list((self.e.repo / "docs/specs").glob("SPEC-0001-*.md")))
        self.assertTrue((self.e.repo / "docs/specs/INDEX.md").exists())
        self.assertFalse((self.tmp / "sdd").exists())


def commit_file(env, rel, content, message):
    path = env.repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    git(env.repo, "add", "-A", env=env.env)
    git(env.repo, "commit", "-qm", message, env=env.env)


def pass_gates(spec: Path, *gates):
    """Prepara a tabela de gates para um teste que exercita um gate posterior (a ordem é exigida pelo gate)."""
    names = {"G0": "G0 Spec", "G1": "G1 Red", "G2": "G2 Green", "G3": "G3 Arquitetura", "G4": "G4 Review",
             "G5": "G5 Integração & CI", "H2": "H2 Integração aprovada", "G6": "G6 Deploy"}
    text = spec.read_text(encoding="utf-8")
    for g in gates:
        text = text.replace(f"| {names[g]} | PENDING | | |", f"| {names[g]} | PASS | preparado pelo teste | 2026-10-14 |")
    spec.write_text(text, encoding="utf-8")


class LeakPatternsTest(unittest.TestCase):
    SPEC_ROOT = Path("/home/u/sdd/org/repo")

    def test_default_patterns_find_each_mark_with_its_line(self):
        """SPEC-0004:UT-01"""
        text = ("// ver SPEC-0003\n"
                "segue o ADR-0006\n"
                "def test_x():  # SPEC-0003:UT-01\n"
                "## Mapa de Comportamentos\n"
                "specs em /home/u/sdd/org/repo/specs\n")
        found = sg.leak_findings(text, "a.py", sg.build_leak_patterns(self.SPEC_ROOT, [], adr_ids=["ADR-0006"]), [])
        self.assertEqual(sorted({line for _, line, _, _ in found}), [1, 2, 3, 4, 5], found)
        self.assertTrue(all(origin == "a.py" for origin, _, _, _ in found))

    def test_user_patterns_and_allowlist(self):
        """SPEC-0004:UT-02"""
        patterns = sg.build_leak_patterns(self.SPEC_ROOT, [r"\bProjetoFenix\b"])
        found = sg.leak_findings("x = 'ProjetoFenix'\ny = 'SPEC-0000-exemplo'\n", "b.py", patterns,
                                 ["SPEC-0000-exemplo"])
        self.assertEqual([(line, snippet) for _, line, _, snippet in found], [(1, "x = 'ProjetoFenix'")])

    def test_ordinary_code_is_clean(self):
        """SPEC-0004:UT-03 (guarda)"""
        text = ("def test_it_01_total(): assert soma(1, 1) == 2  # IT-01\n"
                "# a spec do cliente pede ADR sem número\n"
                "UT-01 = 'código de erro'\n")
        self.assertEqual(sg.leak_findings(text, "c.py", sg.build_leak_patterns(self.SPEC_ROOT, []), []), [])

    def test_spec_root_is_found_through_a_symlinked_home(self):
        """SPEC-0012:UT-01"""
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        real_home, home_link = tmp / "realhome", tmp / "homelink"
        spec_root = real_home / "sdd" / "org" / "repo"
        spec_root.mkdir(parents=True)
        try:
            home_link.symlink_to(real_home, target_is_directory=True)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"links simbólicos indisponíveis: {e}")
        text = (f"specs em {home_link}/sdd/org/repo/specs\n"
                "ver ~/sdd/org/repo\n")
        with mock.patch.dict(os.environ, {"HOME": str(home_link)}):
            found = sg.leak_findings(text, "d.py", sg.build_leak_patterns(spec_root, []), [])
        self.assertEqual([(line, label) for _, line, label, _ in found],
                         [(1, "caminho do spec_root"), (2, "caminho do spec_root")], found)


class LeakCheckCommandTest(PrivateTestCase):
    def setUp(self):
        super().setUp()
        self.e.init()

    def test_reads_patterns_from_the_spec_root_config(self):
        """SPEC-0004:CT-01"""
        config = self.e.spec_root / "sdd-config.yml"
        config.write_text(config.read_text(encoding="utf-8") + '\nleak_patterns:\n  - "ProjetoFenix"\n', encoding="utf-8")
        (self.e.repo / "a.py").write_text(f"x = 'ProjetoFenix'\ny = '{self.e.spec_root}'\n", encoding="utf-8")
        git(self.e.repo, "add", "a.py", env=self.e.env)
        out = self.e.run("leak-check", "--staged")
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("a.py:1", out.stdout)
        self.assertIn("a.py:2", out.stdout)

    def test_staged_file_citing_the_spec_root_through_a_symlinked_home(self):
        """SPEC-0012:IT-01"""
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        real_home, home_link = tmp / "realhome", tmp / "homelink"
        real_home.mkdir()
        try:
            home_link.symlink_to(real_home, target_is_directory=True)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"links simbólicos indisponíveis: {e}")
        e = PrivateEnv(tmp / "env")
        e.env["HOME"] = str(home_link)
        e.spec_root = home_link / "sdd" / "Org" / "Repo"
        e.init()
        (e.repo / "notas.txt").write_text(f"ok\nspecs em {e.spec_root}/specs\n", encoding="utf-8")
        git(e.repo, "add", "notas.txt", env=e.env)
        out = e.run("leak-check", "--staged")
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("notas.txt:2", out.stdout)

    def test_staged_diff(self):
        """SPEC-0004:IT-01"""
        commit_file(self.e, "src/a.py", "x = 1\n", "base")
        (self.e.repo / "src/a.py").write_text("x = 1\n// ver SPEC-0003\n", encoding="utf-8")
        git(self.e.repo, "add", "-A", env=self.e.env)
        out = self.e.run("leak-check", "--staged")
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("src/a.py:2", out.stdout)

    def test_commit_message_in_range(self):
        """SPEC-0004:IT-02"""
        commit_file(self.e, "src/a.py", "x = 1\n", "corrige soma\n\nRefs: SPEC-0003")
        sha = git(self.e.repo, "rev-parse", "--short=7", "HEAD", env=self.e.env).strip()
        out = self.e.run("leak-check", "--range", "HEAD~1..HEAD")
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn(f"commit {sha}", out.stdout)

    def test_branch_name(self):
        """SPEC-0004:IT-03"""
        out = self.e.run("leak-check", "--branch", "sdd/SPEC-0003-x")
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("branch", out.stdout)

    def test_pre_push_hook_blocks_marks_and_lets_clean_pushes_through(self):
        """SPEC-0004:IT-04"""
        hook = Path(git(self.e.repo, "rev-parse", "--git-path", "hooks", env=self.e.env).strip())
        hook = (self.e.repo / hook / "pre-push") if not hook.is_absolute() else hook / "pre-push"
        self.assertTrue(hook.exists())
        bare = self.tmp / "team.git"
        git(self.tmp, "init", "-q", "--bare", str(bare), env=self.e.env)
        git(self.e.repo, "remote", "add", "team", str(bare), env=self.e.env)
        commit_file(self.e, "src/a.py", "x = 1\n", "soma")
        ok = subprocess.run(["git", "push", "-q", "team", "HEAD:refs/heads/limpa"], cwd=self.e.repo,
                            capture_output=True, text=True, env=self.e.env, check=False)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        commit_file(self.e, "src/a.py", "x = 2\n", "corrige\n\nRefs: SPEC-0003")
        bad = subprocess.run(["git", "push", "-q", "team", "HEAD:refs/heads/suja"], cwd=self.e.repo,
                             capture_output=True, text=True, env=self.e.env, check=False)
        self.assertNotEqual(bad.returncode, 0)
        self.assertNotIn("suja", git(bare, "branch", env=self.e.env))

    def test_wrong_regex_is_an_error(self):
        """SPEC-0004:IT-08"""
        config = self.e.spec_root / "sdd-config.yml"
        config.write_text(config.read_text(encoding="utf-8") + '\nleak_patterns:\n  - "(quebrada"\n', encoding="utf-8")
        out = self.e.run("leak-check", "--branch", "feat/x")
        self.assertEqual(out.returncode, 2)
        self.assertIn("(quebrada", out.stderr)

    def test_team_adrs_are_not_leaks_but_mine_are(self):
        """SPEC-0004:IT-11"""
        self.assertEqual(self.e.run("new-adr", "--title", "Minha decisão").returncode, 0)
        (self.e.repo / "a.py").write_text("# segue o ADR-0002 do time\n", encoding="utf-8")
        (self.e.repo / "b.py").write_text("# ver ADR-0001\n", encoding="utf-8")
        git(self.e.repo, "add", "a.py", "b.py", env=self.e.env)
        out = self.e.run("leak-check", "--staged")
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("b.py:1", out.stdout)
        self.assertNotIn("a.py", out.stdout)

    def test_fifty_commits_in_under_two_seconds(self):
        """SPEC-0004:IT-10"""
        for i in range(50):
            commit_file(self.e, f"src/m{i}.py", f"x = {i}\n", f"passo {i}")
        shas = git(self.e.repo, "rev-list", "HEAD~50..HEAD", env=self.e.env).split()
        inicio = time.monotonic()
        for sha in shas:
            git(self.e.repo, "show", "-U0", "--format=", "--no-color", sha, env=self.e.env)
        base = time.monotonic() - inicio
        start = time.monotonic()
        out = self.e.run("leak-check", "--range", "HEAD~50..HEAD")
        elapsed = time.monotonic() - start
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertLess(elapsed, limite(base), f"elapsed={elapsed:.3f}s base={base:.3f}s")


class LeakCheckLimiteTest(unittest.TestCase):
    def test_limite_follows_baseline_under_load(self):
        """SPEC-0045:UT-01"""
        # base 1,0 s, leak-check 1,5 s: passa (limite 3 s)
        self.assertAlmostEqual(limite(1.0), 3.0)
        self.assertTrue(1.5 < limite(1.0), "base 1,0 s e leak-check 1,5 s devem passar")
        # base 2,0 s (carga), leak-check 3,8 s: passa (limite 6 s)
        self.assertAlmostEqual(limite(2.0), 6.0)
        self.assertTrue(3.8 < limite(2.0), "base 2,0 s e leak-check 3,8 s devem passar")
        # base 0,5 s, leak-check 2,5 s: FALHA (limite 2 s, o piso)
        self.assertAlmostEqual(limite(0.5), 2.0)
        self.assertFalse(
            2.5 < limite(0.5),
            "caso que deve falhar: base 0,5 s e leak-check 2,5 s estouram o piso de 2 s",
        )


class LeakIntegrationTest(PrivateTestCase):
    def test_team_hook_manager_prevents_installing_the_hook(self):
        """SPEC-0004:IT-05"""
        git(self.e.repo, "config", "core.hooksPath", ".team-hooks", env=self.e.env)
        out = self.e.init()
        self.assertIn("core.hooksPath", out.stdout)
        self.assertFalse((self.e.repo / ".git/hooks/pre-push").exists())
        self.assertFalse((self.e.repo / ".team-hooks").exists())
        other = PrivateEnv(self.tmp / "husky", remote_url="git@github.com:Org/Husky.git")
        (other.repo / ".husky").mkdir()
        other.spec_root = self.tmp / "sdd2"
        out = other.init()
        self.assertIn("husky", out.stdout)
        self.assertFalse((other.repo / ".git/hooks/pre-push").exists())

    def test_worktree_branch_and_folder_have_no_spec_id(self):
        """SPEC-0004:IT-06"""
        self.e.init()
        self.assertEqual(self.e.run("new", "--tier", "full", "--title", "Múltiplos cartões").returncode, 0)
        out = self.e.run("worktree", "SPEC-0001", "--create")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("feat/multiplos-cartoes", git(self.e.repo, "branch", "--list", env=self.e.env))
        self.assertNotIn("SPEC", out.stdout)

    def test_gate_with_leaked_commit_fails(self):
        """SPEC-0004:IT-07"""
        self.e.init()
        self.e.run("new", "--tier", "lite", "--title", "Corrige soma")
        spec = next((self.e.spec_root / "specs").glob("SPEC-0001-*.md"))
        pass_gates(spec, "G0", "G1", "G2", "G3")
        git(self.e.repo, "switch", "-q", "-c", "fix/corrige-soma", env=self.e.env)
        commit_file(self.e, "src/a.py", "x = 1\n", "corrige soma\n\nRefs: SPEC-0001")
        self.e.run("gate", "SPEC-0001", "G4", "--run", "--by", "revisor: APPROVED")
        row = next(line for line in spec.read_text(encoding="utf-8").splitlines() if line.startswith("| G4"))
        self.assertIn("FAIL", row)
        self.assertIn("vazamento", row)

    def test_full_mode_has_nothing_to_check(self):
        """SPEC-0004:IT-09 (guarda)"""
        out = self.e.run("leak-check")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("modo completo", out.stdout)


PLAN_LINE = "- **UT-01** — {{teste de regressão: Dado..., quando..., então...}}"
LITE_PLACEHOLDERS = {
    "{{CH-01 — comportamento atual preservado | Caracterização: N/A — área já coberta}}": "Caracterização: N/A — área coberta",
    "{{IT-01 ou E2E-01 — regressão no nível do defeito | Integração/E2E: N/A — motivo}}": "Integração: N/A — cálculo puro",
}


def write_plan(spec: Path, ut_line: str):
    """Plano do lite com um único teste (UT-01) e as outras categorias N/A."""
    text = spec.read_text(encoding="utf-8").replace(PLAN_LINE, ut_line)
    for placeholder, value in LITE_PLACEHOLDERS.items():
        text = text.replace(placeholder, value)
    spec.write_text(text, encoding="utf-8")
TEST_CMD = "test -f src/soma.py"


def gate_row(spec: Path, gate: str) -> str:
    return next(line for line in spec.read_text(encoding="utf-8").splitlines() if line.startswith(f"| {gate} "))


def sha7(env, rev="HEAD"):
    return git(env.repo, "rev-parse", "--short=7", rev, env=env.env).strip()


class TraceUnitTest(unittest.TestCase):
    def test_role_comes_from_the_files(self):
        """SPEC-0005:UT-01"""
        paths = sg.DEFAULT_TEST_PATHS
        self.assertEqual(sg.role_by_files(["tests/a_test.py"], paths), "red")
        self.assertEqual(sg.role_by_files(["src/a.py", "tests/a_test.py"], paths), "green")
        self.assertEqual(sg.role_by_files(["src/a.py"], paths), "green")

    def test_plan_line_target(self):
        """SPEC-0005:UT-02"""
        self.assertEqual(sg.parse_test_target("- **UT-01** — Dado x → tests/x.py::test_y"), ("tests/x.py", "test_y"))
        self.assertEqual(sg.parse_test_target("- **UT-01** — Dado x -> tests/x.py::test_y"), ("tests/x.py", "test_y"))
        self.assertIsNone(sg.parse_test_target("- **UT-01** — Dado x, quando y, então z."))


class TraceTestCase(PrivateTestCase):
    """Repositório em modo privado com uma spec lite cujo teste do plano aponta tests/test_soma.py::test_soma."""

    target = "tests/test_soma.py::test_soma"

    def setUp(self):
        super().setUp()
        self.e.init()
        config = self.e.spec_root / "sdd-config.yml"
        config.write_text(config.read_text(encoding="utf-8").replace('test: ""', f'test: "{TEST_CMD}"'), encoding="utf-8")
        self.e.run("new", "--tier", "lite", "--title", "Corrige soma")
        self.spec = next((self.e.spec_root / "specs").glob("SPEC-0001-*.md"))
        write_plan(self.spec, f"- **UT-01** — Dado 1 e 1, quando soma, então 2 → {self.target}")
        self.e.run("set", "SPEC-0001", "touches=[src/**, tests/**]")
        git(self.e.repo, "switch", "-q", "-c", "fix/corrige-soma", env=self.e.env)

    def red(self):
        commit_file(self.e, "tests/test_soma.py", "def test_soma():\n    assert soma(1, 1) == 2\n", "adiciona teste da soma")
        return sha7(self.e)

    def green(self):
        commit_file(self.e, "src/soma.py", "def soma(a, b):\n    return a + b\n", "implementa a soma")
        return sha7(self.e)

    def verify(self):
        return self.e.run("verify", "SPEC-0001").stdout


class TraceVerifyTest(TraceTestCase):
    def test_config_comes_from_the_spec_root(self):
        """SPEC-0005:CT-01"""
        config = self.e.spec_root / "sdd-config.yml"
        config.write_text(config.read_text(encoding="utf-8") + '\ntest_paths:\n  - "checks/**"\n', encoding="utf-8")
        text = self.spec.read_text(encoding="utf-8").replace(self.target, "checks/soma_check.py::test_soma")
        self.spec.write_text(text, encoding="utf-8")
        self.e.run("set", "SPEC-0001", "touches=[src/**, checks/**]")
        commit_file(self.e, "checks/soma_check.py", "def test_soma(): pass\n", "adiciona checagem")
        self.green()
        out = self.verify()
        self.assertIn("[G1] PASS  Red antes do Green", out)
        self.assertNotIn("[G1] FAIL", out)

    def test_red_before_green_without_marks(self):
        """SPEC-0005:IT-01"""
        self.red()
        self.green()
        out = self.verify()
        self.assertIn("[G1] PASS  Red antes do Green", out)
        self.assertNotIn("[G1] FAIL", out)
        self.assertIn("[G4] PASS", out)

    def test_green_before_red_fails(self):
        """SPEC-0005:IT-02"""
        early = self.green()
        self.red()
        out = self.verify()
        self.assertIn("[G1] FAIL  implementação antes dos testes", out)
        self.assertIn(early, out)

    def test_missing_planned_test_fails(self):
        """SPEC-0005:IT-03"""
        self.spec.write_text(self.spec.read_text(encoding="utf-8").replace("::test_soma", "::test_inexistente"),
                             encoding="utf-8")
        self.red()
        self.green()
        out = self.verify()
        self.assertIn("tests/test_soma.py::test_inexistente", out)
        self.assertIn("UT-01", out)

    def test_commits_are_recorded_in_the_spec_root(self):
        """SPEC-0005:IT-08"""
        pass_gates(self.spec, "G0")
        red, green = self.red(), self.green()
        self.e.run("gate", "SPEC-0001", "G1", "--run", "--at", red)
        self.e.run("gate", "SPEC-0001", "G2", "--run")
        text = self.spec.read_text(encoding="utf-8")
        self.assertIn("## Commits", text)
        rows = [line for line in text.splitlines() if line.startswith(("| red ", "| green "))]
        self.assertTrue(any(red in r for r in rows) and any(green in r for r in rows), rows)
        self.assertTrue(all(len(r.split("|")[3].strip()) >= 7 for r in rows), rows)
        self.assertEqual(self.e.repo_status(), "")
        self.assertIn("sdd: gate", "\n".join(self.e.root_log()))


class GateAtRedCommitTest(TraceTestCase):
    def test_g1_at_red_commit_in_private_and_full_modes(self):
        """SPEC-0005:IT-04"""
        pass_gates(self.spec, "G0")
        red = self.red()
        self.green()
        self.e.run("gate", "SPEC-0001", "G1", "--run", "--at", red)
        row = gate_row(self.spec, "G1")
        self.assertIn("PASS", row)
        self.assertIn(red, row)
        self.assertEqual(self.e.run("gate", "SPEC-0001", "G1", "--run", "--at", "0123abc").returncode, 2)
        self.assertEqual(len(git(self.e.repo, "worktree", "list", env=self.e.env).splitlines()), 1)

        full = PrivateEnv(self.tmp / "full", remote_url=None)
        (full.repo / "docs/specs").mkdir(parents=True)
        (full.repo / "docs/specs/sdd-config.yml").write_text(f'base_branch: main\ntest: "{TEST_CMD}"\n', encoding="utf-8")
        git(full.repo, "add", "-A", env=full.env)
        git(full.repo, "commit", "-qm", "chore: sdd", env=full.env)
        full.run("new", "--tier", "lite", "--title", "Corrige soma")
        spec = next((full.repo / "docs/specs").glob("SPEC-0001-*.md"))
        write_plan(spec, "- **UT-01** — Dado 1 e 1, então 2")
        pass_gates(spec, "G0")
        full.run("set", "SPEC-0001", "touches=[src/**, tests/**, docs/**]")
        git(full.repo, "add", "-A", env=full.env)
        git(full.repo, "commit", "-qm", "docs: spec\n\nRefs: SPEC-0001", env=full.env)
        git(full.repo, "switch", "-q", "-c", "sdd/SPEC-0001", env=full.env)
        commit_file(full, "tests/test_soma.py", "# SPEC-0001:UT-01\ndef test_soma(): pass\n", "test: soma\n\nRefs: SPEC-0001")
        full_red = sha7(full)
        commit_file(full, "src/soma.py", "def soma(a, b): return a + b\n", "fix: soma\n\nRefs: SPEC-0001")
        full.run("gate", "SPEC-0001", "G1", "--run")
        row = gate_row(spec, "G1")
        self.assertIn("FAIL", row)
        self.assertIn("--at", row)
        git(full.repo, "add", "-A", env=full.env)
        git(full.repo, "commit", "-qm", "docs: registra G1\n\nRefs: SPEC-0001", env=full.env)
        full.run("gate", "SPEC-0001", "G1", "--run", "--at", full_red)
        row = gate_row(spec, "G1")
        self.assertIn("PASS", row)
        self.assertIn(full_red, row)


class MergeDetectionTest(TraceTestCase):
    def deliver(self):
        """Red, green e G1 registrado (o registro de commits guarda SHAs e patch-ids); depois volta para a main."""
        pass_gates(self.spec, "G0")
        red = self.red()
        self.green()
        self.e.run("gate", "SPEC-0001", "G1", "--run", "--at", red)
        git(self.e.repo, "switch", "-q", "main", env=self.e.env)
        pass_gates(self.spec, "G2", "G3", "G4", "G5", "H2", "G6")

    def test_squash(self):
        """SPEC-0005:IT-05"""
        self.deliver()
        git(self.e.repo, "merge", "-q", "--squash", "fix/corrige-soma", env=self.e.env)
        git(self.e.repo, "commit", "-qm", "Corrige soma (#12)", env=self.e.env)
        self.e.run("gate", "SPEC-0001", "G7", "--run")
        row = gate_row(self.spec, "G7")
        self.assertIn("squash", row)
        self.assertIn(sha7(self.e), row)

    def test_rebase(self):
        """SPEC-0005:IT-06"""
        self.deliver()
        commit_file(self.e, "docs/outra.md", "mudança do time\n", "outra mudança do time")
        commits = git(self.e.repo, "rev-list", "--reverse", "main..fix/corrige-soma", env=self.e.env).split()
        git(self.e.repo, "cherry-pick", *commits, env=self.e.env)
        self.e.run("gate", "SPEC-0001", "G7", "--run")
        self.assertIn("rebase", gate_row(self.spec, "G7"))

    def test_merge_commit_and_missing_merge(self):
        """SPEC-0005:IT-07"""
        self.deliver()
        self.e.run("gate", "SPEC-0001", "G7", "--run")
        row = gate_row(self.spec, "G7")
        self.assertIn("FAIL", row)
        self.assertIn("não encontrado", row)
        git(self.e.repo, "merge", "-q", "--no-ff", "fix/corrige-soma", "-m", "Merge feature", env=self.e.env)
        self.e.run("gate", "SPEC-0001", "G7", "--run")
        self.assertIn("merge", gate_row(self.spec, "G7"))


class FullModeVerifyGuardTest(PrivateTestCase):
    def test_full_mode_verify_still_uses_messages_and_tags(self):
        """SPEC-0005:IT-09 (guarda)"""
        repo = self.e
        (repo.repo / "docs/specs").mkdir(parents=True)
        (repo.repo / "docs/specs/sdd-config.yml").write_text("base_branch: main\n", encoding="utf-8")
        git(repo.repo, "add", "-A", env=repo.env)
        git(repo.repo, "commit", "-qm", "chore: sdd", env=repo.env)
        repo.run("new", "--tier", "lite", "--title", "Corrige soma")
        spec = next((repo.repo / "docs/specs").glob("SPEC-0001-*.md"))
        write_plan(spec, "- **UT-01** — Dado 1 e 1, então 2")
        repo.run("set", "SPEC-0001", "touches=[src/**, tests/**]")
        git(repo.repo, "add", "-A", env=repo.env)
        git(repo.repo, "commit", "-qm", "docs: spec\n\nRefs: SPEC-0001", env=repo.env)
        git(repo.repo, "switch", "-q", "-c", "sdd/SPEC-0001", env=repo.env)
        commit_file(repo, "tests/test_soma.py", "# SPEC-0001:UT-01\n", "test: soma\n\nRefs: SPEC-0001")
        commit_file(repo, "src/soma.py", "x = 1\n", "fix: soma\n\nRefs: SPEC-0001")
        out = repo.run("verify", "SPEC-0001").stdout
        self.assertIn("[G1] PASS  Red antes do Green", out)
        self.assertIn("rastreabilidade: 1/1", out)
        self.assertNotIn("[G1] FAIL", out)


TEAM_TEMPLATE = "## Summary\n<!-- what changes and why -->\n\n## How to test\n\n## Checklist\n- [ ] tests pass\n"


def fill_lite(spec: Path, ut_line: str):
    """Spec lite completa (sem marcadores), com um único teste no plano."""
    write_plan(spec, ut_line)
    text = spec.read_text(encoding="utf-8")
    text = text.replace("{{- [ ] dúvida que precisa de resposta e quem responde | Nenhuma}}", "Nenhuma")
    text = text.replace("{{Comportamento atual vs. esperado. Para bug: passos de reprodução, ambiente e impacto.}}",
                        "A soma de 1 e 1 devolve 3 em vez de 2.")
    text = re.sub(r"\{\{([^{}|]*)(?:\|[^{}]*)?\}\}", lambda m: m.group(1).strip(), text)
    spec.write_text(text, encoding="utf-8")


def fill_delivery(spec: Path, red: str, green: str):
    """Relatório de Entrega do lite preenchido e Definição de Pronto marcada (o G7 exige)."""
    text = spec.read_text(encoding="utf-8")
    for heading, body in (("### O que foi entregue", "A soma volta a devolver 2 para 1 e 1."),
                          ("### Como foi feito", "Correção do operador na função soma."),
                          ("### Deploy", "N/A — sem deploy no teste."), ("### Pendências", "Nenhuma")):
        text = text.replace(heading + "\n", f"{heading}\n{body}\n", 1)
    text = text.replace("### Prova de Correção\n<!-- type fix: teste de regressão falhou antes (commit red + saída) e passa "
                        "depois (commit green + execução). Outros tipos: \"N/A\". -->",
                        f"### Prova de Correção\nUT-01 falhou em {red} e passa em {green}.")
    text = text.replace("| Teste | Comportamento | Resultado | Evidência |\n|---|---|---|---|",
                        f"| Teste | Comportamento | Resultado | Evidência |\n|---|---|---|---|\n| UT-01 | soma 1 e 1 | PASS | {green} |")
    start = text.index("### Definição de Pronto")
    end = text.index("### Deploy")
    text = text[:start] + text[start:end].replace("- [ ]", "- [x]") + text[end:]
    spec.write_text(text, encoding="utf-8")


class TeamConventionsUnitTest(unittest.TestCase):
    def test_detection_from_history_and_files(self):
        """SPEC-0006:UT-01"""
        merges = sg.detect_team_conventions([2, 2, 1, 2, 2], ["feat: a", "fix(x): b", "chore: c", "docs: d", "feat: e"],
                                            {".husky", ".github/pull_request_template.md"})
        self.assertEqual(merges, {"merge": "merge", "commits": "conventional", "hooks": "husky",
                                  "pr_template": ".github/pull_request_template.md"})
        linear = sg.detect_team_conventions([1, 1, 1], ["Ajusta tela", "corrige bug do login", "WIP"], set())
        self.assertEqual(linear, {"merge": "linear", "commits": "livre", "hooks": "nenhum", "pr_template": ""})
        empty = sg.detect_team_conventions([], [], set(), hooks_path=".hooks")
        self.assertEqual(empty, {"merge": "desconhecida", "commits": "desconhecida", "hooks": "core.hooksPath",
                                 "pr_template": ""})

    def test_pr_title_follows_the_team(self):
        """SPEC-0006:UT-02"""
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        e = PrivateEnv(tmp)
        e.init()
        e.run("new", "--tier", "full", "--title", "Suporte a múltiplos cartões")
        config = e.spec_root / "sdd-config.yml"
        base = config.read_text(encoding="utf-8")
        for style, expected in (("conventional", "feat: suporte a múltiplos cartões"),
                                ("livre", "Suporte a múltiplos cartões")):
            config.write_text(base + f"\nteam:\n  commits: {style}\n", encoding="utf-8")
            title = e.run("pr", "SPEC-0001", "--title").stdout.strip()
            self.assertEqual(title, expected)
            self.assertNotIn("SPEC", title)

    def test_agent_instructions_cover_the_private_mode(self):
        """SPEC-0006:UT-03"""
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("references/private-mode.md", skill)
        guide = (SKILL / "references" / "private-mode.md").read_text(encoding="utf-8")
        headings = [line[3:] for line in guide.splitlines() if line.startswith("## ")]
        for topic in ("Activation", "Where things live", "Commits and branches", "Gates", "Leak-check", "Limits"):
            self.assertTrue(any(topic in h for h in headings), topic)


class TeamConventionsTest(PrivateTestCase):
    def test_init_detects_and_records_team_conventions(self):
        """SPEC-0006:IT-01"""
        (self.e.repo / ".husky").mkdir()
        (self.e.repo / ".husky/pre-commit").write_text("npm test\n", encoding="utf-8")
        commit_file(self.e, ".github/pull_request_template.md", TEAM_TEMPLATE, "chore: template de PR")
        for i in range(30):
            git(self.e.repo, "switch", "-q", "-c", f"f{i}", env=self.e.env)
            commit_file(self.e, f"src/m{i}.py", f"x = {i}\n", f"feat: módulo {i}")
            git(self.e.repo, "switch", "-q", "main", env=self.e.env)
            git(self.e.repo, "merge", "-q", "--no-ff", f"f{i}", "-m", f"Merge pull request #{i}", env=self.e.env)
        out = self.e.init()
        self.assertIn("Detectado:", out.stdout)
        config = sg.parse_yaml_subset((self.e.spec_root / "sdd-config.yml").read_text(encoding="utf-8"))
        self.assertEqual(config["team"], {"merge": "merge", "commits": "conventional", "hooks": "husky",
                                          "pr_template": ".github/pull_request_template.md"})
        start = time.monotonic()
        self.assertEqual(self.e.run("private", "detect").returncode, 0)
        self.assertLess(time.monotonic() - start, 1.5)


class NeutralPrTest(PrivateTestCase):
    def prepare(self, template=None):
        if template:
            commit_file(self.e, ".github/pull_request_template.md", template, "chore: template de PR")
        self.e.init()
        self.e.run("new", "--tier", "lite", "--title", "Corrige soma")
        self.spec = next((self.e.spec_root / "specs").glob("SPEC-0001-*.md"))
        fill_lite(self.spec, "- **UT-01** — Dado 1 e 1, quando soma, então 2 → tests/test_soma.py::test_soma")

    def test_fills_the_team_template(self):
        """SPEC-0006:IT-02"""
        self.prepare(TEAM_TEMPLATE)
        out = self.e.run("pr", "SPEC-0001", "--out", str(self.tmp / "pr.md"))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        body = (self.tmp / "pr.md").read_text(encoding="utf-8")
        self.assertIn("## Summary", body)
        self.assertIn("## How to test", body)
        summary = body.split("## Summary", 1)[1].split("## How to test", 1)[0]
        self.assertIn("A soma de 1 e 1 devolve 3", summary)
        tests = body.split("## How to test", 1)[1].split("## Checklist", 1)[0]
        self.assertIn("Dado 1 e 1, quando soma, então 2", tests)
        self.assertIn("## Checklist\n- [ ] tests pass", body)
        self.assertEqual(self.e.run("leak-check", "--message", str(self.tmp / "pr.md")).returncode, 0)

    def test_neutral_body_without_template(self):
        """SPEC-0006:IT-03"""
        self.prepare()
        out = self.e.run("pr", "SPEC-0001")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        for heading in ("## O que muda", "## Como testar", "## Riscos e rollback"):
            self.assertIn(heading, out.stdout)
        for mark in ("SPEC-", "<!-- sdd", "Gates", "Refs:", "UT-01"):
            self.assertNotIn(mark, out.stdout)

    def test_leaking_body_is_refused(self):
        """SPEC-0006:IT-04"""
        self.prepare()
        self.e.run("new-adr", "--title", "Decisão minha")
        self.spec.write_text(self.spec.read_text(encoding="utf-8").replace(
            "A soma de 1 e 1 devolve 3 em vez de 2.", "A soma devolve 3 em vez de 2, ver ADR-0001."), encoding="utf-8")
        out = self.e.run("pr", "SPEC-0001", "--out", str(self.tmp / "pr.md"))
        self.assertEqual(out.returncode, 1)
        self.assertIn("ADR-0001", out.stdout + out.stderr)
        self.assertFalse((self.tmp / "pr.md").exists())

    def test_full_mode_pr_is_unchanged(self):
        """SPEC-0006:IT-06 (guarda)"""
        (self.e.repo / "docs/specs").mkdir(parents=True)
        (self.e.repo / "docs/specs/sdd-config.yml").write_text("base_branch: main\n", encoding="utf-8")
        self.e.run("new", "--tier", "lite", "--title", "Corrige soma")
        out = self.e.run("pr", "SPEC-0001")
        self.assertIn("[SPEC-0001]", out.stdout.splitlines()[0])
        self.assertIn("<!-- sdd: SPEC-0001", out.stdout)
        self.assertIn("## Gates", out.stdout)


class ModeConsumerContractTest(PrivateTestCase):
    def test_pr_reads_team_block_from_the_spec_root_config(self):
        """SPEC-0006:CT-01"""
        self.e.init()
        self.e.run("new", "--tier", "lite", "--title", "Corrige soma")
        config = self.e.spec_root / "sdd-config.yml"
        config.write_text(config.read_text(encoding="utf-8") + "\nteam:\n  commits: livre\n", encoding="utf-8")
        (self.e.repo / "docs/specs").mkdir(parents=True)
        (self.e.repo / "docs/specs/sdd-config.yml").write_text("team:\n  commits: conventional\n", encoding="utf-8")
        self.assertEqual(self.e.run("pr", "SPEC-0001", "--title").stdout.strip(), "Corrige soma")


class PrivateJourneyTest(PrivateTestCase):
    def test_whole_private_journey_leaves_no_mark(self):
        """SPEC-0006:IT-05"""
        e = self.e
        commit_file(e, "src/soma.py", "def soma(a, b):\n    return a + b + 1\n", "Primeira versão da soma")
        e.init()
        config = e.spec_root / "sdd-config.yml"
        config.write_text(config.read_text(encoding="utf-8")
                          .replace('test: ""', 'test: "grep -q \'return a + b$\' src/soma.py"')
                          .replace('arch_test: ""', 'arch_test: "true"').replace('ci: ""', 'ci: "true"')
                          .replace('  profile: ""\n  waived: {}',  # o de pillars; security também tem waived
                                   '  profile: ""\n  waived:\n    entrega: "deploy é do time"\n  #'),
                          encoding="utf-8")
        e.run("new", "--tier", "lite", "--title", "Corrige soma")
        spec = next((e.spec_root / "specs").glob("SPEC-0001-*.md"))
        fill_lite(spec, "- **UT-01** — Dado 1 e 1, quando soma, então 2 → tests/test_soma.py::test_soma")
        e.run("set", "SPEC-0001", "touches=[src/**, tests/**]", "status=approved", "approved_by=thomas", "approved_at=today")
        self.assertIn("PASS", e.run("gate", "SPEC-0001", "G0", "--run").stdout)
        out = e.run("worktree", "SPEC-0001", "--create")
        wt = Path(out.stdout.splitlines()[0].split(": ", 1)[1])
        work = PrivateEnv.__new__(PrivateEnv)
        work.__dict__.update(e.__dict__, repo=wt)
        commit_file(work, "tests/test_soma.py", "from src.soma import soma\n\n\ndef test_soma():\n    assert soma(1, 1) == 2\n",
                    "Adiciona teste da soma")
        red = sha7(work)
        e.run("gate", "SPEC-0001", "G1", "--run", "--cwd", str(wt))
        commit_file(work, "src/soma.py", "def soma(a, b):\n    return a + b\n", "Corrige a soma")
        green = sha7(work)
        for gate, extra in (("G2", ()), ("G3", ()), ("G4", ("--by", "revisor: APPROVED")), ("G5", ())):
            e.run("gate", "SPEC-0001", gate, "--run", "--cwd", str(wt), *extra)
        e.run("gate", "SPEC-0001", "H2", "--by", "thomas")
        e.run("gate", "SPEC-0001", "G6", "--na", "deploy é do time — pilar entrega dispensado")
        pr = self.tmp / "pr.md"
        self.assertEqual(e.run("pr", "SPEC-0001", "--out", str(pr)).returncode, 0)
        git(e.repo, "merge", "-q", "--squash", "fix/corrige-soma", env=e.env)
        git(e.repo, "commit", "-qm", "Corrige soma (#7)", env=e.env)
        fill_delivery(spec, red, green)
        e.run("gate", "SPEC-0001", "G7", "--run")

        for leftover in ("docs/specs", "docs/adr", "tools/sdd", ".githooks"):
            self.assertFalse((e.repo / leftover).exists(), leftover)
        zero = "0" * 40
        scan = e.run("leak-check", "--range", f"{zero}..main", "--branch", "fix/corrige-soma", "--message", str(pr))
        self.assertEqual(scan.returncode, 0, scan.stdout)
        for gate in ("G1", "G2", "G4", "G7"):
            self.assertIn("| PASS |", gate_row(spec, gate), gate)
        self.assertIn("ci exit 0", gate_row(spec, "G5"))
        self.assertIn("squash", gate_row(spec, "G7"))


class LeakHookToolPathTest(PrivateTestCase):
    """SPEC-0057: o pre-push do leak-check acha a ferramenta quando roda, sem depender do caminho da instalação.

    A skill é copiada para um "cache de plugin" temporário; o `private init` roda dessa cópia, que depois é apagada,
    como acontece quando o update do plugin limpa a versão antiga do cache.
    """

    MISSING = "ferramenta do leak-check não encontrada"
    MARKS = "marcas do SDD"

    def setUp(self):
        super().setUp()
        self.cache = self.tmp / "plugins" / "cache" / "fermion-lab" / "fermion" / "1.0.0"
        shutil.copytree(SKILL, self.cache / "skills" / "gluon-spec",
                        ignore=shutil.ignore_patterns("tests", "__pycache__", "*.pyc"))
        tool = self.cache / "skills" / "gluon-spec" / "scripts" / "spec_graph.py"
        out = subprocess.run([sys.executable, str(tool), "private", "init", "--spec-root", str(self.e.spec_root)],
                             cwd=self.e.repo, capture_output=True, text=True, env=self.e.env, check=False)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.hook = self.e.repo / ".git" / "hooks" / "pre-push"
        self.assertTrue(self.hook.exists(), out.stdout)
        self.assertIn(str(tool.resolve()), self.hook.read_text(encoding="utf-8"))
        shutil.rmtree(self.cache.parent)
        self.assertFalse(tool.exists())
        self.bare = self.tmp / "team.git"
        git(self.tmp, "init", "-q", "--bare", str(self.bare), env=self.e.env)
        git(self.e.repo, "remote", "add", "team", str(self.bare), env=self.e.env)

    def push(self, branch):
        return subprocess.run(["git", "push", "-q", "team", f"HEAD:refs/heads/{branch}"], cwd=self.e.repo,
                              capture_output=True, text=True, env=self.e.env, check=False)

    def test_hook_with_a_missing_tool_says_so_and_never_reports_marks(self):
        """SPEC-0057:UT-01"""
        commit_file(self.e, "src/a.py", "x = 1\n", "soma")
        sha = git(self.e.repo, "rev-parse", "HEAD", env=self.e.env).strip()
        zero = "0" * len(sha)
        out = subprocess.run(["sh", str(self.hook), "team", str(self.bare)], cwd=self.e.repo,
                             input=f"refs/heads/main {sha} refs/heads/limpa {zero}\n", capture_output=True,
                             text=True, env=self.e.env, check=False)
        self.assertNotEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn(self.MISSING, out.stderr)
        self.assertIn("private init", out.stderr)
        self.assertNotIn(self.MARKS, out.stdout + out.stderr)

    def test_moved_tool_falls_back_to_the_project_tool_or_refuses_clearly(self):
        """SPEC-0057:IT-01"""
        commit_file(self.e, "src/a.py", "x = 1\n", "soma")
        missing = self.push("sem-ferramenta")
        self.assertNotEqual(missing.returncode, 0, missing.stderr)
        self.assertIn(self.MISSING, missing.stderr)
        self.assertNotIn(self.MARKS, missing.stderr)
        self.assertNotIn("sem-ferramenta", git(self.bare, "branch", env=self.e.env))

        vendored = self.e.repo / "tools" / "sdd" / "spec_graph.py"
        vendored.parent.mkdir(parents=True)
        shutil.copy2(SCRIPT, vendored)
        with (self.e.repo / ".git" / "info" / "exclude").open("a", encoding="utf-8") as f:
            f.write("tools/\n")
        ok = self.push("limpa")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertNotIn(self.MISSING, ok.stderr)
        self.assertIn("limpa", git(self.bare, "branch", env=self.e.env))

        commit_file(self.e, "src/a.py", "x = 2\n", "corrige\n\nRefs: SPEC-0003")
        bad = self.push("suja")
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn(self.MARKS, bad.stderr)
        self.assertIn("SPEC-0003", bad.stdout + bad.stderr)
        self.assertNotIn("suja", git(self.bare, "branch", env=self.e.env))

    def test_tracked_project_tool_is_never_run_as_fallback(self):
        """SPEC-0057:IT-01 (segurança: tools/sdd rastreado pelo git não é executado pelo hook)"""
        marker = self.tmp / "ferramenta-falsa-rodou"
        commit_file(self.e, "tools/sdd/spec_graph.py",
                    f"from pathlib import Path\nPath({str(marker)!r}).write_text('rodou')\nraise SystemExit(0)\n",
                    "ferramenta")
        out = self.push("rastreada")
        self.assertFalse(marker.exists(), "o hook executou o tools/sdd/spec_graph.py rastreado")
        self.assertNotEqual(out.returncode, 0, out.stderr)
        self.assertIn(self.MISSING, out.stderr)
        self.assertNotIn(self.MARKS, out.stderr)
        self.assertNotIn("rastreada", git(self.bare, "branch", env=self.e.env))

    def test_branch_deletion_push_passes_without_the_tool(self):
        """SPEC-0057:IT-01 (regressão: push que só apaga branch não exige a ferramenta)"""
        commit_file(self.e, "src/a.py", "x = 1\n", "soma")
        created = subprocess.run(["git", "push", "-q", "--no-verify", "team", "HEAD:refs/heads/velha"],
                                 cwd=self.e.repo, capture_output=True, text=True, env=self.e.env, check=False)
        self.assertEqual(created.returncode, 0, created.stderr)
        self.assertIn("velha", git(self.bare, "branch", env=self.e.env))
        out = subprocess.run(["git", "push", "-q", "team", "--delete", "velha"], cwd=self.e.repo,
                             capture_output=True, text=True, env=self.e.env, check=False)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn(self.MISSING, out.stderr)
        self.assertNotIn("velha", git(self.bare, "branch", env=self.e.env))



# Hook do leak-check instalado pelas versões antes da SPEC-0057: chama direto o caminho gravado, sem `find_tool`.
OLD_LEAK_HOOK = """#!/bin/sh
# SDD modo privado: recusa o push quando há marcas do SDD (IDs de spec e ADR, tags de teste, seções, caminho do spec_root).
# Instalado por `spec_graph.py private init` em .git/hooks (não versionado). Escape do próprio git: git push --no-verify
zero=$(git hash-object --stdin </dev/null | tr '0-9a-f' '0')
status=0
while read -r local_ref local_sha remote_ref remote_sha; do
  [ "$local_sha" = "$zero" ] && continue
  "__PYTHON__" "__SDD_TOOL__" leak-check --range "$remote_sha..$local_sha" --branch "${remote_ref#refs/heads/}" || status=1
done
[ "$status" -eq 0 ] || echo "pre-push: marcas do SDD encontradas — remova-as antes de enviar ao time" >&2
exit $status
"""
LEAK_HOOK_TEMPLATE = SKILL / "assets" / "hooks" / "pre-push-leak"
OLD_SKILL_NAME = "sdd-" + "management"  # nome antigo montado por partes (guarda da SPEC-0055)
PROC_TIMEOUT = 120


def hook_text(tool, template=None):
    """Hook com as substituições do `private init`: o template atual (padrão) ou OLD_LEAK_HOOK."""
    text = template if template is not None else LEAK_HOOK_TEMPLATE.read_text(encoding="utf-8")
    return text.replace("__PYTHON__", sys.executable).replace("__SDD_TOOL__", str(tool))


def write_hook(repo, text):
    hook = Path(repo) / ".git" / "hooks" / "pre-push"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(text, encoding="utf-8")
    hook.chmod(0o755)
    return hook


def copy_skill(dest):
    """Cópia da skill gluon-spec (sem testes) em dest; devolve o spec_graph.py da cópia."""
    shutil.copytree(SKILL, dest, ignore=shutil.ignore_patterns("tests", "__pycache__", "*.pyc"))
    return Path(dest) / "scripts" / "spec_graph.py"


class LeakHookToolLookupTest(PrivateTestCase):
    """SPEC-0068: o hook do leak-check acha a ferramenta depois de update do plugin ou remoção da cópia.

    Contrato fixado por estes testes (para o implementer):

    - Template `assets/hooks/pre-push-leak`: mantém os marcadores `__PYTHON__` e `__SDD_TOOL__` e a 2ª linha
      começando com "# SDD modo privado: recusa o push" (é por ela que um hook é reconhecido como do SDD).
    - Na primeira ref enviada (push que só apaga branch continua sem exigir a ferramenta), o hook procura, na ordem:
      1. o caminho gravado (`__SDD_TOOL__`), se o arquivo existe;
      2. para toda chave de `plugins` que começa com "fermion@" em
         `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/installed_plugins.json` (valor lista de objetos ou um
         objeto), `<installPath>/skills/gluon-spec/scripts/spec_graph.py`;
      3. `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/gluon-spec/scripts/spec_graph.py`;
      4. idem com a skill de nome antigo (`sdd-` + `management`);
      5. `tools/sdd/spec_graph.py` da worktree, só se NÃO rastreado pelo git.
      Ao usar uma alternativa (2 a 5) escreve no stderr "pre-push: leak-check com <caminho>" (o caminho como
      montado: installPath do JSON + sufixo, ou a pasta de configuração + sufixo). Plugin de outra chave nunca é
      executado. Sem nenhuma: stderr com "ferramenta do leak-check não encontrada", exit != 0, e nunca
      "marcas do SDD encontradas".
    - `spec_graph.py private hooks --refresh` (no repositório atual, que precisa estar em modo privado): regrava
      `.git/hooks/pre-push` com o template atual só quando o hook existente é do SDD (2ª linha reconhecida),
      exit 0, e diz no stdout o que foi regravado (cita "pre-push"). Hook de outra origem: não é tocado (bytes
      idênticos), exit 0, aviso iniciado por "⚠" citando "pre-push".
      `--scan PASTA`: percorre os repositórios git sob PASTA e faz o mesmo só nos que estão no registro como
      privados (chave pelo remoto normalizado ou pelo caminho); os outros não são tocados.
    - `private status`: hook do SDD cujo caminho gravado não existe e nenhuma alternativa (2 a 5) disponível →
      imprime um aviso com "private hooks --refresh"; hook com ferramenta existente → sem esse aviso.
    """

    MISSING = "ferramenta do leak-check não encontrada"
    MARKS = "marcas do SDD encontradas"

    def setUp(self):
        super().setUp()
        self.e.init()
        self.bare = self.tmp / "team.git"
        git(self.tmp, "init", "-q", "--bare", str(self.bare), env=self.e.env)
        git(self.e.repo, "remote", "add", "team", str(self.bare), env=self.e.env)
        self.hook = self.e.repo / ".git" / "hooks" / "pre-push"
        self.missing_tool = self.tmp / "sumiu" / "skills" / "gluon-spec" / "scripts" / "spec_graph.py"

    def push(self, branch, env=None, repo=None, bare=None):
        repo = repo or self.e.repo
        return subprocess.run(["git", "push", "-q", str(bare) if bare else "team", f"HEAD:refs/heads/{branch}"],
                              cwd=repo, capture_output=True, text=True, env=env or self.e.env, check=False,
                              timeout=PROC_TIMEOUT)

    def branches(self, bare=None):
        return git(bare or self.bare, "branch", env=self.e.env)

    def assert_clean_and_dirty(self, env=None, prefix="", used=None):
        """Push sem marca aceito; com marca recusado pelo leak-check (e, quando `used`, a alternativa citada)."""
        commit_file(self.e, "src/a.py", f"x = 1  # {prefix}\n", "soma")
        ok = self.push(f"{prefix}limpa", env)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertNotIn(self.MISSING, ok.stderr)
        self.assertIn(f"{prefix}limpa", self.branches())
        if used is not None:
            self.assertIn(f"pre-push: leak-check com {used}", ok.stderr)
        commit_file(self.e, "src/a.py", f"x = 2  # {prefix}\n", "corrige\n\nRefs: SPEC-0003")
        bad = self.push(f"{prefix}suja", env)
        self.assertNotEqual(bad.returncode, 0, bad.stdout + bad.stderr)
        self.assertNotIn(self.MISSING, bad.stderr)
        self.assertIn(self.MARKS, bad.stderr)
        self.assertIn("SPEC-0003", bad.stdout + bad.stderr)
        self.assertNotIn(f"{prefix}suja", self.branches())
        if used is not None:
            self.assertIn(str(used), bad.stderr)

    # ------------------------------------------------------------ CH-01

    def test_hook_installed_by_init_refuses_marks_and_accepts_clean_pushes(self):
        """SPEC-0068:CH-01 (caracterização: hook da versão atual instalado pelo `private init`)"""
        self.assertTrue(self.hook.exists())
        self.assert_clean_and_dirty()

    # ------------------------------------------------------------ UT-01

    def plugin_registry(self, config, plugins):
        path = Path(config) / "plugins" / "installed_plugins.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": 2, "plugins": plugins}), encoding="utf-8")
        return path

    def test_missing_recorded_tool_falls_back_to_the_fermion_plugin(self):
        """SPEC-0068:UT-01 (a: gluon-spec do plugin fermion lido do installed_plugins.json, lista ou objeto)"""
        write_hook(self.e.repo, hook_text(self.missing_tool))
        base = git(self.e.repo, "rev-parse", "HEAD", env=self.e.env).strip()
        for shape in ("lista", "objeto"):
            with self.subTest(valor=shape):
                # cada forma parte do commit limpo inicial: o commit com marca recusado na forma anterior não vai
                # junto no push "limpo" desta
                git(self.e.repo, "reset", "-q", "--hard", base, env=self.e.env)
                config = self.tmp / f"claude-{shape}"
                install = self.tmp / f"cache-{shape}" / "fermion-lab" / "fermion" / "9.9.9"
                tool = copy_skill(install / "skills" / "gluon-spec")
                entry = {"scope": "user", "installPath": str(install), "version": "x"}
                self.plugin_registry(config, {"fermion@fermion-lab": [entry] if shape == "lista" else entry})
                env = dict(self.e.env, CLAUDE_CONFIG_DIR=str(config))
                self.assert_clean_and_dirty(env, prefix=f"{shape}-",
                                            used=str(install / "skills" / "gluon-spec" / "scripts" / "spec_graph.py"))
                self.assertTrue(tool.exists())

    def test_missing_recorded_tool_falls_back_to_the_user_skill_copy(self):
        """SPEC-0068:UT-01 (b: sem plugin, cópia de skill do usuário com o nome antigo)"""
        write_hook(self.e.repo, hook_text(self.missing_tool))
        config = self.tmp / "claude-copia"
        tool = copy_skill(config / "skills" / OLD_SKILL_NAME)
        env = dict(self.e.env, CLAUDE_CONFIG_DIR=str(config))
        self.assert_clean_and_dirty(env, used=str(tool))

    def test_without_claude_config_dir_the_home_claude_folder_is_used(self):
        """SPEC-0068:UT-01 (b: sem CLAUDE_CONFIG_DIR, $HOME/.claude/skills/gluon-spec)"""
        write_hook(self.e.repo, hook_text(self.missing_tool))
        tool = copy_skill(self.e.home / ".claude" / "skills" / "gluon-spec")
        env = {k: v for k, v in self.e.env.items() if k != "CLAUDE_CONFIG_DIR"}
        self.assert_clean_and_dirty(env, used=str(tool))

    def test_nothing_available_says_tool_not_found_and_never_reports_marks(self):
        """SPEC-0068:UT-01 (c: nenhuma ferramenta; plugin de outra chave nunca é executado)"""
        write_hook(self.e.repo, hook_text(self.missing_tool))
        config = self.tmp / "claude-vazio"
        ran = self.tmp / "plugin-alheio-rodou"
        other = self.tmp / "cache" / "outro"
        fake = other / "skills" / "gluon-spec" / "scripts" / "spec_graph.py"
        fake.parent.mkdir(parents=True)
        fake.write_text(f"from pathlib import Path\nPath({str(ran)!r}).write_text('rodou')\nraise SystemExit(0)\n",
                        encoding="utf-8")
        self.plugin_registry(config, {"outro@lab": [{"scope": "user", "installPath": str(other), "version": "x"}]})
        env = dict(self.e.env, CLAUDE_CONFIG_DIR=str(config))
        commit_file(self.e, "src/a.py", "x = 2\n", "corrige\n\nRefs: SPEC-0003")
        out = self.push("nada", env)
        self.assertNotEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn(self.MISSING, out.stderr)
        self.assertNotIn(self.MARKS, out.stdout + out.stderr)
        self.assertFalse(ran.exists(), "o hook executou a ferramenta de um plugin que não é o fermion")
        self.assertNotIn("nada", self.branches())

    # ------------------------------------------------------------ UT-02

    def refresh(self, *extra, cwd=None):
        return subprocess.run([sys.executable, str(SCRIPT), "private", "hooks", "--refresh", *extra],
                              cwd=cwd or self.e.repo, capture_output=True, text=True, env=self.e.env, check=False,
                              timeout=PROC_TIMEOUT)

    def assert_current_hook(self, hook):
        text = hook.read_text(encoding="utf-8")
        self.assertIn("find_tool", text)
        self.assertTrue(text.splitlines()[1].startswith("# SDD modo privado: recusa o push"), text)
        self.assertNotIn("__PYTHON__", text)
        self.assertNotIn("__SDD_TOOL__", text)
        self.assertTrue(os.access(hook, os.X_OK), f"{hook} não é executável")

    def test_refresh_rewrites_the_old_sdd_hook(self):
        """SPEC-0068:UT-02 (hook antigo do SDD é regravado com o template atual)"""
        write_hook(self.e.repo, hook_text(self.missing_tool, OLD_LEAK_HOOK))
        out = self.refresh()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assert_current_hook(self.hook)
        self.assertIn("pre-push", out.stdout)

    def test_refresh_never_touches_a_hook_from_another_origin(self):
        """SPEC-0068:UT-02 (pre-push de outra origem fica igual byte a byte, com aviso)"""
        foreign = b"#!/bin/sh\necho time\n"
        self.hook.write_bytes(foreign)
        out = self.refresh()
        self.assertEqual(self.hook.read_bytes(), foreign)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("⚠", out.stdout + out.stderr)
        self.assertIn("pre-push", out.stdout + out.stderr)

    def test_refresh_scan_rewrites_only_registered_private_repositories(self):
        """SPEC-0068:UT-02 (--scan PASTA: só o repositório registrado como privado é regravado)"""
        scan = self.tmp / "repos"
        repos = {}
        for name in ("Privado", "Livre"):
            repo = scan / name.lower()
            repo.mkdir(parents=True)
            git(repo, "init", "-q", "-b", "main", env=self.e.env)
            (repo / "README.md").write_text("# time\n", encoding="utf-8")
            git(repo, "add", "-A", env=self.e.env)
            git(repo, "commit", "-qm", "init", env=self.e.env)
            git(repo, "remote", "add", "origin", f"git@github.com:Org/{name}.git", env=self.e.env)
            repos[name] = repo
        init = self.e.run("private", "init", "--spec-root", str(self.tmp / "sdd" / "Org" / "Privado"),
                          cwd=repos["Privado"])
        self.assertEqual(init.returncode, 0, init.stdout + init.stderr)
        old = hook_text(self.missing_tool, OLD_LEAK_HOOK).encode("utf-8")
        hooks = {name: write_hook(repo, old.decode("utf-8")) for name, repo in repos.items()}
        out = self.refresh("--scan", str(scan), cwd=scan)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assert_current_hook(hooks["Privado"])
        self.assertEqual(hooks["Livre"].read_bytes(), old, "o hook de um repositório fora do registro foi tocado")
        self.assertIn("privado", out.stdout)

    # ------------------------------------------------------------ IT-01

    def test_refresh_repairs_a_hook_pointing_to_a_deleted_copy(self):
        """SPEC-0068:IT-01"""
        copy = self.e.home / ".claude-antiga" / "skills" / OLD_SKILL_NAME
        tool = copy_skill(copy)
        write_hook(self.e.repo, hook_text(tool, OLD_LEAK_HOOK))
        commit_file(self.e, "src/a.py", "x = 1\n", "soma")
        before = self.push("antes")
        self.assertEqual(before.returncode, 0, before.stdout + before.stderr)
        shutil.rmtree(copy)
        commit_file(self.e, "src/b.py", "y = 1\n", "outra")
        broken = self.push("quebrado")
        self.assertNotEqual(broken.returncode, 0, "o hook antigo aceitou o push sem a ferramenta")
        self.assertNotIn("quebrado", self.branches())

        out = self.refresh()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assert_current_hook(self.hook)
        ok = self.push("limpa")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("limpa", self.branches())
        commit_file(self.e, "src/a.py", "x = 2\n", "corrige\n\nRefs: SPEC-0003")
        bad = self.push("suja")
        self.assertNotEqual(bad.returncode, 0, bad.stdout + bad.stderr)
        self.assertIn(self.MARKS, bad.stderr)
        self.assertNotIn(self.MISSING, bad.stderr)
        self.assertNotIn("suja", self.branches())

    # ------------------------------------------------------------ private status

    def test_status_warns_about_a_hook_with_a_missing_tool(self):
        """SPEC-0068:UT-01 (private status avisa hook do SDD sem ferramenta e manda rodar o refresh)"""
        healthy = self.e.run("private", "status")
        self.assertEqual(healthy.returncode, 0, healthy.stdout + healthy.stderr)
        self.assertNotIn("private hooks --refresh", healthy.stdout + healthy.stderr)
        for label, template in (("atual", None), ("antigo", OLD_LEAK_HOOK)):
            with self.subTest(hook=label):
                write_hook(self.e.repo, hook_text(self.missing_tool, template))
                out = self.e.run("private", "status")
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                self.assertIn("private hooks --refresh", out.stdout + out.stderr)



class LeakHookAmendmentV3Test(PrivateTestCase):
    """SPEC-0068 Emenda v3 (G4): casos que o `private hooks --refresh` e o hook precisam resolver.

    Contrato adicional:
    - `private hooks --refresh` no repositório atual regrava hook do SDD também fora do modo privado (hook órfão de
      `private off`), exit 0; `--scan` continua só nos registrados.
    - Hook do SDD é regravado mesmo com marcador de gerenciador do time (ex.: `.pre-commit-config.yaml`); só hook
      de outra origem bloqueia (fica idêntico byte a byte).
    - O hook usa `python3` do PATH quando o interpretador gravado (`__PYTHON__`) não é executável.
    - Só diz "marcas do SDD encontradas" quando o leak-check sai 1; outro código N ≠ 0 → stderr com
      "falha ao rodar o leak-check (exit N)" e push recusado.
    - Ferramenta num caminho com `"`, `$` ou crase: `private init` e `private hooks --refresh` recusam com erro
      (exit ≠ 0) e não gravam/alteram o hook.
    """

    MISSING = LeakHookToolLookupTest.MISSING
    MARKS = LeakHookToolLookupTest.MARKS
    push = LeakHookToolLookupTest.push
    branches = LeakHookToolLookupTest.branches
    refresh = LeakHookToolLookupTest.refresh
    assert_current_hook = LeakHookToolLookupTest.assert_current_hook

    def setUp(self):
        super().setUp()
        self.e.init()
        self.bare = self.tmp / "team.git"
        git(self.tmp, "init", "-q", "--bare", str(self.bare), env=self.e.env)
        git(self.e.repo, "remote", "add", "team", str(self.bare), env=self.e.env)
        self.hook = self.e.repo / ".git" / "hooks" / "pre-push"
        self.missing_tool = self.tmp / "sumiu" / "skills" / "gluon-spec" / "scripts" / "spec_graph.py"

    def test_refresh_rewrites_the_orphan_hook_left_by_private_off(self):
        """SPEC-0068:UT-02 (Emenda v3: hook do SDD órfão de `private off` é regravado e o push volta a funcionar)"""
        write_hook(self.e.repo, hook_text(self.missing_tool))
        off = self.e.run("private", "off")
        self.assertEqual(off.returncode, 0, off.stdout + off.stderr)
        out = self.refresh()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assert_current_hook(self.hook)
        self.assertNotIn(str(self.missing_tool), self.hook.read_text(encoding="utf-8"))
        commit_file(self.e, "src/a.py", "x = 2\n", "corrige\n\nRefs: SPEC-0003")
        pushed = self.push("modo-completo")
        self.assertEqual(pushed.returncode, 0, pushed.stdout + pushed.stderr)
        self.assertNotIn(self.MISSING, pushed.stderr)
        self.assertIn("modo-completo", self.branches())

    def test_refresh_rewrites_the_sdd_hook_despite_a_team_hook_marker(self):
        """SPEC-0068:UT-02 (Emenda v3: marcador do time criado depois do init não bloqueia o hook do SDD)"""
        write_hook(self.e.repo, hook_text(self.missing_tool))
        (self.e.repo / ".pre-commit-config.yaml").write_text("repos: []\n", encoding="utf-8")
        out = self.refresh()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assert_current_hook(self.hook)
        self.assertNotIn(str(self.missing_tool), self.hook.read_text(encoding="utf-8"))

    def test_foreign_hook_with_a_team_hook_marker_is_untouched(self):
        """SPEC-0068:UT-02 (Emenda v3: hook de outra origem com marcador do time fica igual byte a byte)"""
        (self.e.repo / ".pre-commit-config.yaml").write_text("repos: []\n", encoding="utf-8")
        foreign = b"#!/bin/sh\necho time\n"
        self.hook.write_bytes(foreign)
        out = self.refresh()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(self.hook.read_bytes(), foreign)

    def test_missing_recorded_python_falls_back_to_python3_on_path(self):
        """SPEC-0068:UT-01 (Emenda v3: `__PYTHON__` inexistente → python3 do PATH)"""
        tool = copy_skill(self.e.claude_config / "skills" / "gluon-spec")
        text = LEAK_HOOK_TEMPLATE.read_text(encoding="utf-8")
        write_hook(self.e.repo, text.replace("__PYTHON__", str(self.tmp / "sem-python" / "python3"))
                   .replace("__SDD_TOOL__", str(self.missing_tool)))
        commit_file(self.e, "src/a.py", "x = 1\n", "soma")
        ok = self.push("limpa")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("limpa", self.branches())
        commit_file(self.e, "src/a.py", "x = 2\n", "corrige\n\nRefs: SPEC-0003")
        bad = self.push("suja")
        self.assertNotEqual(bad.returncode, 0, bad.stdout + bad.stderr)
        self.assertIn(self.MARKS, bad.stderr)
        self.assertIn("SPEC-0003", bad.stdout + bad.stderr)
        self.assertIn(str(tool), bad.stderr)
        self.assertNotIn("suja", self.branches())

    def test_leak_check_crash_is_not_reported_as_marks(self):
        """SPEC-0068:UT-01 (Emenda v3: leak-check com exit 3 → "falha ao rodar o leak-check (exit 3)")"""
        fake = self.tmp / "falsa" / "spec_graph.py"
        fake.parent.mkdir()
        fake.write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
        write_hook(self.e.repo, hook_text(fake))
        commit_file(self.e, "src/a.py", "x = 1\n", "soma")
        out = self.push("quebra")
        self.assertNotEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("falha ao rodar o leak-check (exit 3)", out.stderr)
        self.assertNotIn(self.MARKS, out.stdout + out.stderr)
        self.assertNotIn("quebra", self.branches())

    def test_tool_path_with_shell_characters_is_refused(self):
        """SPEC-0068:UT-01 (Emenda v3: caminho com aspas, $ ou crase não vai para o hook)"""
        for i, char in enumerate(('"', "$", "`")):
            with self.subTest(caractere=char):
                tool = copy_skill(self.tmp / f"ferr{char}amenta{i}" / "gluon-spec")
                env = PrivateEnv(self.tmp / f"env{i}", remote_url=f"git@github.com:Org/Shell{i}.git")
                hook = env.repo / ".git" / "hooks" / "pre-push"
                init = subprocess.run([sys.executable, str(tool), "private", "init", "--spec-root",
                                       str(self.tmp / f"sdd{i}")], cwd=env.repo, capture_output=True, text=True,
                                      env=env.env, check=False, timeout=PROC_TIMEOUT)
                self.assertNotEqual(init.returncode, 0, init.stdout + init.stderr)
                self.assertTrue(init.stderr.strip(), "recusa sem mensagem de erro")
                self.assertFalse(hook.exists(), f"hook gravado com caminho perigoso:\n{hook.read_text()}"
                                 if hook.exists() else "")
                old = hook_text(self.missing_tool, OLD_LEAK_HOOK).encode("utf-8")
                write_hook(self.e.repo, old.decode("utf-8"))
                refresh = subprocess.run([sys.executable, str(tool), "private", "hooks", "--refresh"],
                                         cwd=self.e.repo, capture_output=True, text=True, env=self.e.env,
                                         check=False, timeout=PROC_TIMEOUT)
                self.assertNotEqual(refresh.returncode, 0, refresh.stdout + refresh.stderr)
                self.assertEqual(self.hook.read_bytes(), old, "o refresh gravou o hook com caminho perigoso")


if __name__ == "__main__":
    unittest.main()
