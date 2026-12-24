"""Gatilho de segurança conferido pelos arquivos (SPEC-0134): `security.paths` no `verify` e no G4, e o roteiro do revisor.

Run: python3 -m unittest discover -s skills/gluon-spec/tests -p test_security_paths.py

Tudo é observado pela CLI, como processo. O repositório nasce uma vez (`setUpModule`): na `main`, o começo do projeto; na
branch, um commit de testes e um de código da spec, sem nenhum aviso no `verify`. Cada teste usa uma cópia. A pasta docs/
fica fora do git, para a spec e a configuração mudarem sem sujar a árvore.

Convenção do roteiro e dos ADRs de base (UT-08), só por palavras-chave:
- o roteiro fica em seções do references/multi-agent.md cujo título cita "review" ou "security" (o arquivo é em inglês), e o
  pacote `### Reviewer`, única coisa que o revisor recebe, fala de segurança;
- cada gatilho começa uma linha do roteiro (item, tabela ou título), seguida do que olhar, na mesma linha ou logo abaixo;
- cada regra cabe numa frase; nos ADRs de base, cada regra é um item da lista "Regras (verificáveis)".
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
from test_abuse_cases import before_plan, case, table, without_security
from test_private_mode import PrivateEnv, commit_file
from test_security_scans import gate_row, pass_until
from test_spec_graph import SKILL, Project, git, sg

ROLES = SKILL / "references" / "multi-agent.md"
BASELINE = SKILL / "references" / "adr-baseline"
BASE_CONFIG = "base_branch: main\ntest_paths:\n  - \"tests/**\"\n"
BILLING = 'dinheiro: ["src/billing/**"]'
ACCESS = 'acesso: ["src/auth/**", "src/**/permissions/**"]'
COUPON = "src/billing/cupom.py"
SILENT_POLICY = "off"
LEVELS = {"fail": "FAIL", "warn": "WARN", None: "WARN"}  # None: sem a chave `cases`
# Nomes que o git escreve entre aspas e com escapes, ou que um corte por espaços quebraria em dois.
ODD_NAMES = {"acento": "src/billing/preço.py", "espaço": "src/billing/cupom novo.py", "aspas": 'src/billing/"vip".py'}

_BASE = {}


def setUpModule():
    tmp = Path(tempfile.mkdtemp()).resolve()
    # O registro da máquina de quem roda fica fora do teste; sem GITHUB_ACTIONS, a saída não repete as linhas em anotações.
    env = {"SDD_CONFIG_HOME": str(tmp / "user"), "GITHUB_ACTIONS": ""}
    _BASE.update(tmp=tmp, env={name: os.environ.get(name) for name in env})
    os.environ.update(env)
    root = tmp / "base"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@t")
    git(root, "config", "user.name", "t")
    (root / ".git/info").mkdir(exist_ok=True)
    (root / ".git/info/exclude").write_text("docs/\n", encoding="utf-8")
    p = Copy(root)
    p.commit("chore: init", "README.md", "src/billing/antigo.py")
    (root / "docs/specs").mkdir(parents=True)
    p.configure()
    sid = p.new("full", "Cupom")
    p.fill(sid, touches="[src/**, tests/**]")
    p.set(sid, status="in-progress", approved_by="t", approved_at="today")
    path = p.path(sid)
    text = without_security(path.read_text(encoding="utf-8"))
    text, n = re.subn(r"^(## .*Checklist de Implementação)$", r"\1\n- [ ] preparado pelo teste", text, count=1,
                      flags=re.MULTILINE)
    assert n == 1, "preparo do teste: a spec não tem o checklist"
    path.write_text(text, encoding="utf-8")
    _BASE.update(sid=sid, spec=text, main=p.sha())
    git(root, "switch", "-q", "-c", "sdd/cupom")
    tags = "".join(f"# {sid}:{tid}\n" for tid in sg.plan_test_ids(sg.Doc(path, _BASE["spec"])))
    (root / "tests").mkdir()
    (root / "tests/test_app.py").write_text(tags, encoding="utf-8")
    p.commit(f"test(app): red\n\nRefs: {sid}")
    _BASE["red"] = p.sha()
    p.commit(f"feat(app): green\n\nRefs: {sid}", "src/app.py")


def tearDownModule():
    for name, value in _BASE["env"].items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    shutil.rmtree(_BASE["tmp"], ignore_errors=True)


def cites(word: str, text: str) -> bool:
    """A palavra inteira: `ia` não vale dentro de outra palavra, nem `paths` dentro de test_paths."""
    return bool(re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", text))


class Copy(Project):
    """Projeto que já existe no disco."""

    def __init__(self, root: Path):
        self.root = root

    def run(self, *args, env=None):
        """A CLI num processo, pelo `main()` importado: o bytecode fica guardado e cada chamada custa metade do tempo."""
        full_env = dict(os.environ, PYTHONPYCACHEPREFIX=str(_BASE["tmp"] / "pycache"), PYTHONPATH=str(SKILL / "scripts"),
                        **(env or {}))
        full_env.pop("PYTHONDONTWRITEBYTECODE", None)
        return subprocess.run([sys.executable, "-c", "import sys, spec_graph; sys.exit(spec_graph.main())", *args],
                              check=False, cwd=self.root, capture_output=True, text=True, env=full_env)

    def sha(self) -> str:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.root, check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, message, *files):
        for name in files:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{message}\n", encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", message)

    def configure(self, *paths, cases="fail", waived="", extra="", raw="", top=""):
        """`paths`: uma linha por gatilho em security.paths. `raw`: linhas de `security` escritas à mão. `top`: outras chaves
        do arquivo."""
        block = f"  cases: {cases}\n" if cases else ""
        for key, lines in (("extra", [extra]), ("waived", [waived]), ("paths", paths)):
            if any(lines):
                block += f"  {key}:\n" + "".join(f"    {line}\n" for line in lines)
        block += raw
        (self.root / "docs/specs/sdd-config.yml").write_text(BASE_CONFIG + top + (f"security:\n{block}" if block else ""),
                                                             encoding="utf-8")


class PathsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.root = self.tmp / "repo"
        shutil.copytree(_BASE["tmp"] / "base", self.root, symlinks=True)
        self.p = Copy(self.root)
        self.sid = _BASE["sid"]
        self.commits, self.files = 2, {"tests/test_app.py", "src/app.py"}

    def declare(self, value, cases=None, status="in-progress"):
        """`security` no frontmatter da spec aprovada; None = sem o campo. `cases`: gatilhos da tabela Casos de Abuso, ou o
        texto da seção (None = um caso para cada gatilho declarado)."""
        text = _BASE["spec"].replace("\nstatus: in-progress\n", f"\nstatus: {status}\n", 1)
        if value is not None:
            text = text.replace("\nstatus: ", f"\nsecurity: {value}\nstatus: ", 1)
        if cases is None:
            cases = [t for t in re.findall(r"[\w-]+", value or "") if t != "none"]
        if not isinstance(cases, str):
            cases = table(*(case(f"AB-{n:02}", t) for n, t in enumerate(cases, start=1))) if cases else ""
        if cases:
            text = before_plan(text, f"### 6.2 Casos de Abuso\n{cases}")
        self.p.path(self.sid).write_text(text, encoding="utf-8")

    def change(self, *files, kind="feat"):
        """Um commit da spec com esses arquivos."""
        self.p.commit(f"{kind}(app): change\n\nRefs: {self.sid}", *files)
        self.commits += 1
        self.files |= set(files)

    def verify(self):
        out = self.p.run("verify", self.sid)
        self.assertNotIn("Traceback", out.stderr)
        return out

    def output_of_today(self) -> str:
        """A saída inteira do `verify` sem falha nem aviso, como na SPEC-0133. Só variam os SHAs e as contagens."""
        return (f"verify {self.sid} — base main @ {_BASE['main'][:7]}, {self.commits} commit(s) da spec\n\n"
                f"[G1] PASS  Red antes do Green — primeiro red: {_BASE['red'][:7]} test(app): red\n"
                "[G1] PASS  commits red só alteram testes\n"
                "[G1] PASS  rastreabilidade: 4/4 testes do plano no código (UT-01, UT-02, IT-01, E2E-01)\n"
                f"[G4] PASS  escopo: {len(self.files)} arquivo(s) dentro de touches\n\n"
                "Resultado: PASS — 0 falha(s), 0 aviso(s)\n")

    def assert_silent(self, reason):
        out = self.verify()
        self.assertEqual((out.returncode, out.stdout, out.stderr), (0, self.output_of_today(), ""), reason)

    def assert_charged(self, expected: dict, level="FAIL", no_case=()):
        """`expected`: gatilho → arquivos que casam com ele. Uma linha do G4 por gatilho, com um arquivo e quantos faltam.
        `no_case`: os gatilhos declarados, em que a mensagem diz que falta o caso."""
        out = self.verify()
        found = [line for line in out.stdout.splitlines() if re.match(r"\[\S+\] (?:FAIL|WARN)", line)]
        self.assertEqual(len(found), len(expected), f"uma mensagem por gatilho, de {sorted(expected)}\n{out.stdout}{out.stderr}")
        for trigger, files in expected.items():
            lines = [line for line in found if cites(trigger, line)]
            self.assertEqual(len(lines), 1, f"uma linha deveria citar '{trigger}'\n{out.stdout}")
            line = lines[0]
            self.assertTrue(line.startswith(f"[G4] {level}"), f"esperado {level} no G4: {line}")
            named = {name for name in files if name in line}
            self.assertTrue(named, f"nenhum arquivo na mensagem, com o nome legível: {line}")
            self.assertEqual([name for name in self.files - set(files) if name in line], [], f"não casa com '{trigger}': {line}")
            self.assertEqual("não declar" in line, trigger not in no_case, f"o que falta, o gatilho ou o caso? {line}")
            if trigger in no_case:
                self.assertRegex(line, r"(?i)\bcasos?\b", "a mensagem deveria dizer que falta o caso")
            if len(named) < len(files):
                self.assertTrue(cites(str(len(files) - len(named)), line), f"quantos arquivos mais existem? {line}")
        self.assertEqual(out.returncode, 1 if level == "FAIL" else 0, out.stdout)


# ---------------------------------------------------------------- UT-01 a UT-06: o cruzamento

class ForgottenTriggerTest(PathsTest):
    def test_sensitive_file_without_the_trigger_fails(self):
        """SPEC-0134:UT-01 — com `fail`, arquivo sensível e gatilho não declarado reprovam o G4, com o arquivo e o gatilho."""
        self.change(COUPON)
        self.p.configure(ACCESS, BILLING)
        for value in ("[acesso]", "none", "[]", ""):  # só a falta do campo é tratada como spec antiga (UT-05)
            with self.subTest(security=value):
                self.declare(value)
                self.assert_charged({"dinheiro": [COUPON]})
        with self.subTest("pr-check"):
            self.declare("[acesso]")
            out = self.p.run("pr-check", "--base", "main", "--title", f"feat: x [{self.sid}]", "--body", f"Refs: {self.sid}")
            self.assertTrue([line for line in out.stdout.splitlines()
                             if line.startswith("[G4] FAIL") and cites("dinheiro", line) and COUPON in line], out.stdout)

    def test_one_message_per_trigger(self):
        """SPEC-0134:UT-01 — uma mensagem por gatilho, com a conta dos outros arquivos; cada gatilho do arquivo é conferido."""
        many = [f"src/billing/{name}.py" for name in ("cupom", "fatura", "preco", "troco")]
        both = "src/billing/permissions/regra.py"
        self.change(*many)
        self.declare("none")
        self.p.configure(ACCESS, BILLING)
        with self.subTest("quatro arquivos, fora os que não casam"):
            self.assert_charged({"dinheiro": many})
        self.change(both, "src/auth/login.py")
        with self.subTest("dois gatilhos"):
            self.assert_charged({"dinheiro": [*many, both], "acesso": [both, "src/auth/login.py"]})
        with self.subTest("o mesmo arquivo, com um dos dois declarado"):
            self.declare("[dinheiro]")
            self.assert_charged({"acesso": [both, "src/auth/login.py"]})

    def test_patterns_and_files_are_those_of_touches(self):
        """SPEC-0134:UT-01 — valem os arquivos dos commits da spec e o casamento de padrões do `touches`."""
        self.declare("[acesso]")
        self.p.configure('dinheiro: ["src/billing/**", "src/*/preco.py"]')
        with self.subTest("nenhum arquivo casa"):  # src/billing/antigo.py já estava na main
            self.change("src/billing.py", "src/a/b/preco.py", "src/app/src/billing/x.py")
            self.assert_silent("nenhum arquivo da spec casa com o padrão")
        with self.subTest("commit de outra spec na mesma branch"):
            self.p.commit("feat(b): other\n\nRefs: SPEC-0999", "src/billing/outra.py")
            self.assert_silent("o arquivo é da outra spec")
        with self.subTest("padrão com * no meio"):
            self.change("src/loja/preco.py")
            self.assert_charged({"dinheiro": ["src/loja/preco.py"]})
        with self.subTest("arquivo apagado"):
            git(self.root, "rm", "-q", "src/billing/antigo.py")
            self.change()
            self.assert_charged({"dinheiro": ["src/loja/preco.py", "src/billing/antigo.py"]})
        for label, line, trigger in (("arquivo de teste", 'upload: ["tests/test_app.py"]', "upload"),
                                     ("lista em itens", 'ia:\n      - "nada/**"\n      - tests/test_app.py', "ia"),
                                     ("gatilho próprio", 'agenda: ["tests/test_app.py"]', "agenda")):
            with self.subTest(label):
                self.p.configure(line, extra='agenda: "reserva de horário"')
                self.assert_charged({trigger: ["tests/test_app.py"]})

    def test_odd_file_names_match_the_path(self):
        """SPEC-0134:UT-01 — nome com acento, espaço ou aspas casa como os outros, conta como um arquivo e aparece legível;
        dentro de `touches` não é acusado de fora do escopo."""
        for label, name in ODD_NAMES.items():
            with self.subTest(label):
                self.p = Copy(shutil.copytree(_BASE["tmp"] / "base", self.tmp / label, symlinks=True))
                self.root, self.commits, self.files = self.p.root, 2, {"tests/test_app.py", "src/app.py"}
                self.p.configure(BILLING)
                self.change(name)
                self.declare("none")
                self.assert_charged({"dinheiro": [name]})
                self.declare("[dinheiro]")
                self.assert_silent("o arquivo está dentro de touches, e o gatilho está declarado")
                outside = name.replace("src/billing", "lib")
                self.change(outside)
                out = self.verify().stdout
                self.assertIn(f"[G4] FAIL  arquivos alterados fora de touches: {outside}\n", out)
        with self.subTest("arquivo de teste"):
            self.change("tests/preço novo.py", kind="test")
            self.assertIn("[G1] PASS  commits red só alteram testes\n", self.verify().stdout)

    def test_pr_check_reads_odd_file_names_like_common_ones(self):
        """SPEC-0134:UT-01 — no `pr-check`, o PR com nome acentuado, com espaço ou aspas tem a mesma saída que o de nome
        comum, com o nome legível: dentro de `touches`, fora dele e em PR `[no-spec]`."""
        self.p.configure()
        self.declare("none")
        git(self.root, "branch", "livre", "main")
        spec = ("--title", f"feat: x [{self.sid}]", "--body", f"## Como foi testado\n\nRefs: {self.sid}")
        free = ("--title", "docs: x [no-spec]", "--body", "")
        for label, branch, args, path, words in (
                ("dentro de touches", "sdd/cupom", spec, "src/billing/{}.py", None),
                ("fora de touches", "sdd/cupom", spec, "lib/{}.py", "touches"),
                ("[no-spec], documento", "livre", free, "guia/{}.md", None),
                ("[no-spec], código", "livre", free, "src/{}.py", "[no-spec] altera arquivos")):
            git(self.root, "switch", "-q", branch)
            outputs = {}
            for name in ("comum", "preço", 'cupom "vip" novo'):
                self.p.commit(f"feat(app): change\n\nRefs: {self.sid}", path.format(name))
                outputs[name] = self.p.run("pr-check", "--base", "main", *args).stdout
                git(self.root, "reset", "-q", "--hard", "HEAD~1")
            common, file = outputs.pop("comum"), path.format("comum")
            self.assertEqual(file in common, bool(words), f"preparo do teste: {common}")
            self.assertIn(words or "pr-check", common, "preparo do teste")
            for name, output in outputs.items():
                with self.subTest(label, name=name):
                    self.assertEqual(output, common.replace(file, path.format(name)))

    def test_language_of_the_machine_does_not_matter(self):
        """SPEC-0134:UT-01 — com o Python e o sistema em ASCII, o nome acentuado ainda casa com o caminho acentuado."""
        self.p.configure('dinheiro: ["src/preços/**"]')
        self.declare("none")
        self.change("src/preços/a.py")
        self.assert_charged({"dinheiro": ["src/preços/a.py"]})
        # PYTHONIOENCODING: só a escrita na tela segue em UTF-8; em ASCII ela para no primeiro travessão, em qualquer comando.
        out = self.p.run("verify", self.sid, env={"PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0", "LC_ALL": "C",
                                                  "PYTHONIOENCODING": "utf-8"})
        self.assertNotIn("Traceback", out.stderr)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertTrue([line for line in out.stdout.splitlines() if line.startswith("[G4] FAIL") and cites("dinheiro", line)],
                        out.stdout)

    def test_submodule_or_link_in_the_place_of_the_folder(self):
        """SPEC-0134:UT-01 — a pasta sensível que é um submódulo ou um link simbólico muda sem que nenhum arquivo dela
        apareça no git: a troca de versão ou de destino reprova, até com `ignore = all` no .gitmodules."""
        pay, start = self.root / "src/pay", self.p.sha()

        def link(target):
            pay.unlink(missing_ok=True)
            pay.symlink_to(target, target_is_directory=True)
            git(self.root, "add", "src/pay")

        def submodule(version):  # só o registro no índice: o conteúdo do submódulo não é preciso
            pay.mkdir(exist_ok=True)
            git(self.root, "update-index", "--add", "--cacheinfo", f"160000,{version * 40},src/pay")

        modules = '[submodule "pay"]\n\tpath = src/pay\n\turl = ./pay\n'
        for label, put, extra in (("link", link, None), ("submódulo", submodule, modules),
                                  ("submódulo com ignore = all", submodule, modules + "\tignore = all\n")):
            with self.subTest(label):
                git(self.root, "reset", "-q", "--hard", start)
                shutil.rmtree(pay, ignore_errors=True)
                if extra:
                    (self.root / ".gitmodules").write_text(extra, encoding="utf-8")
                    git(self.root, "add", ".gitmodules")
                put("a")
                git(self.root, "commit", "-qm", "chore: pay\n\nRefs: SPEC-0999")
                put("b")
                git(self.root, "commit", "-qm", f"feat(app): change\n\nRefs: {self.sid}")
                self.commits, self.files = 3, {"tests/test_app.py", "src/app.py", "src/pay"}
                self.p.configure('dinheiro: ["src/pay/**"]')
                self.declare("none")
                self.assert_charged({"dinheiro": ["src/pay"]})
                self.p.configure('dinheiro: ["src/payments/**", "src/p/**"]')
                self.assert_silent("a pasta trocada é outra")

    def test_git_failure_is_never_silent(self):
        """SPEC-0134:UT-01 (guarda) — sem a lista de arquivos, nada passa calado: `verify` sai com erro, `pr-check` com spec
        reprova e `[no-spec]` avisa."""
        self.p.configure(BILLING)
        self.change(COUPON)
        self.declare("none")
        spec = ("pr-check", "--title", f"feat: x [{self.sid}]", "--body", f"## Como foi testado\n\nRefs: {self.sid}")
        free = ("pr-check", "--title", "docs: x [no-spec]", "--body", "")

        def broken_git(name, pattern):
            """Um `git` que falha quando os argumentos casam com o padrão do shell, e senão é o de verdade."""
            folder = self.tmp / name
            folder.mkdir()
            (folder / "git").write_text(f"#!/bin/sh\ncase \" $* \" in {pattern}) echo quebrado >&2; exit 128;; esac\n"
                                        f"exec '{shutil.which('git')}' \"$@\"\n", encoding="utf-8")
            (folder / "git").chmod(0o755)
            return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}

        every = broken_git("sem-diff", '*" diff"*')  # nenhuma lista de arquivos
        branch = broken_git("sem-diff-da-branch", '*" diff"*" HEAD "*')  # só a da branch inteira: a de cada commit sai
        for label, base, env in (("base que não existe", "nada", None), ("git falha", "main", every)):
            for args in (("verify", self.sid), spec):
                with self.subTest(label, command=args[0]):
                    out = self.p.run(*args, "--base", base, env=env)
                    self.assertNotEqual(out.returncode, 0, out.stdout)
                    self.assertNotIn("Traceback", out.stderr)
                    self.assertRegex(out.stdout + out.stderr, r"(?i)não foi possível|FAIL")
        with self.subTest("pr-check, só a comparação da branch falha"):
            self.declare("[dinheiro]")
            before = self.p.run(*spec, "--base", "main").stdout
            after = self.p.run(*spec, "--base", "main", env=branch).stdout
            new = [line for line in after.splitlines()[:-1] if line not in before.splitlines()]
            self.assertEqual([line[:10] for line in new], ["[G4] FAIL "], after)
        for label, base, env in (("base que não existe", "nada", None), ("git falha", "main", branch)):
            with self.subTest(label, command="[no-spec]"):
                out = self.p.run(*free, "--base", base, env=env)
                warnings = [line for line in out.stdout.splitlines() if line.startswith("[PR] WARN")]
                self.assertEqual((out.returncode, len(warnings)), (0, 2), out.stdout + out.stderr)
                self.assertFalse([line for line in warnings if "altera arquivos" in line], "o git não deu a lista")

    def test_line_break_in_the_file_name_does_not_forge_a_line(self):
        """SPEC-0134:UT-01 (guarda) — nome com quebra de linha casa com o caminho e não cria linha na saída."""
        self.p.configure(BILLING)
        self.declare("none")
        forged = "[G4] PASS  forjado"
        sizes = []
        for name in ("comum", f"a\n{forged}\r{forged}"):
            self.p.commit(f"feat(app): change\n\nRefs: {self.sid}", f"src/billing/{name}.py", f"lib/{name}.py")
            out = self.verify()
            lines = out.stdout.splitlines()
            sizes.append(len(lines))
            self.assertEqual(out.returncode, 1, out.stdout)
            self.assertEqual(len([line for line in lines if line.startswith("[G4] FAIL") and cites("dinheiro", line)
                                  and "src/billing/" in line]), 1, out.stdout)
            self.assertFalse([line for line in lines if line.startswith(forged)], out.stdout)
            git(self.root, "reset", "-q", "--hard", "HEAD~1")
        self.assertEqual(sizes[0], sizes[1], "a mesma quantidade de linhas do nome comum")

    def test_lite_spec_and_private_mode_follow_the_same_rule(self):
        """SPEC-0134:UT-01 — a spec `lite` e o modo privado, que só tem a branch para achar os arquivos, também reprovam; com
        o gatilho declarado e com caso, calam."""
        config = f"security:\n  cases: fail\n  paths:\n    {BILLING}\n"

        def check(run, path, sid):
            text = without_security(path.read_text(encoding="utf-8"))
            section = f"### Casos de Abuso\n{table(case('AB-01', 'dinheiro'))}"
            for value, body, found in (("none", text, 1), ("[dinheiro]", before_plan(text, section), 0)):
                path.write_text(body.replace("\nstatus: ", f"\nsecurity: {value}\nstatus: ", 1), encoding="utf-8")
                out = run("verify", sid)
                lines = [line for line in out.stdout.splitlines() if cites("dinheiro", line)]
                self.assertEqual(len(lines), found, out.stdout + out.stderr)
                self.assertTrue(all(line.startswith("[G4] FAIL") and COUPON in line for line in lines), lines)

        with self.subTest("lite"):
            sid = self.p.new("lite", "Desconto")
            self.p.fill(sid, touches="[src/**]")
            self.p.configure(BILLING)
            self.p.commit(f"feat(app): change\n\nRefs: {sid}", COUPON)
            check(self.p.run, self.p.path(sid), sid)
        with self.subTest("modo privado"):
            e = PrivateEnv(self.tmp / "privado")
            e.init()
            self.assertEqual(e.run("new", "--tier", "lite", "--title", "Desconto").returncode, 0)
            (e.spec_root / "sdd-config.yml").write_text(BASE_CONFIG + config, encoding="utf-8")
            subprocess.run(["git", "switch", "-q", "-c", "fix/desconto"], cwd=e.repo, env=e.env, check=True)
            commit_file(e, COUPON, "x = 1\n", "corrige desconto")
            check(e.run, next((e.spec_root / "specs").glob("SPEC-0001-*.md")), "SPEC-0001")

    def test_renamed_file_counts_in_both_paths(self):
        """SPEC-0134:UT-01 — arquivo movido para fora do caminho sensível, ou para dentro dele, é arquivo sensível."""
        self.p.configure(BILLING)
        self.declare("none")
        for label, old, new in (("para fora", "src/billing/antigo.py", "src/loja/preço.py"),
                                ("para dentro", "src/loja/preço.py", "src/billing/preço.py")):
            with self.subTest(label):
                (self.root / new).parent.mkdir(exist_ok=True)
                git(self.root, "mv", old, new)
                self.change()
                self.files |= {old, new}
                self.assert_charged({"dinheiro": [f for f in self.files if f.startswith("src/billing/")]})

    def test_file_name_that_is_not_utf8_does_not_stop_verify(self):
        """SPEC-0134:UT-01 — byte que não é UTF-8 no nome não derruba o `verify`, e o caminho continua casando."""
        folder = os.fsencode(self.root / "src/billing")
        try:
            with open(os.path.join(folder, b"pre\xe7o.py"), "wb") as f:
                f.write(b"x\n")
        except OSError:
            self.skipTest("o sistema de arquivos só aceita nomes em UTF-8")
        self.p.configure(BILLING)
        self.declare("none")
        self.change()
        out = self.verify()
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertTrue([line for line in out.stdout.splitlines() if line.startswith("[G4] FAIL") and cites("dinheiro", line)
                         and "src/billing/pre" in line], out.stdout)

    def test_declared_trigger_with_a_case_is_silent(self):
        """SPEC-0134:UT-02 — com o gatilho declarado e com caso, a saída é a mesma de um projeto sem `paths`."""
        self.change(COUPON, "src/auth/login.py")
        self.p.configure(ACCESS, BILLING)
        self.declare("[acesso, dinheiro]")
        self.assert_silent("os dois gatilhos estão declarados e com caso")
        self.declare("dinheiro")
        self.assert_charged({"acesso": ["src/auth/login.py"]})

    def test_policy_gives_the_level(self):
        """SPEC-0134:UT-03 — o mesmo esquecimento: aviso com `warn` e sem a chave, sem reprovar; nada com `off`."""
        self.change(COUPON)
        for value in ("[acesso]", "none"):
            self.declare(value)
            for policy in ("warn", None):
                with self.subTest(security=value, cases=policy):
                    self.p.configure(BILLING, cases=policy)
                    self.assert_charged({"dinheiro": [COUPON]}, LEVELS[policy])
            with self.subTest(security=value, cases=SILENT_POLICY):
                self.p.configure(BILLING, cases=SILENT_POLICY)
                self.assert_silent("`off` desliga a conferência")

    def test_waived_trigger_is_silent(self):
        """SPEC-0134:UT-04 — gatilho dispensado no projeto pode estar em `paths`: nada é dito, e os outros continuam."""
        self.change(COUPON)
        self.declare("none")
        waived = 'dinheiro: "o produto não recebe pagamento"'
        self.p.configure(ACCESS, BILLING, waived=waived)
        self.assert_silent("o gatilho está dispensado")
        self.change("src/auth/login.py")
        self.assert_charged({"acesso": ["src/auth/login.py"]})

    def test_approved_spec_without_the_field_only_warns(self):
        """SPEC-0134:UT-05 — spec aprovada sem o campo `security`: aviso até com `fail`, e o G4 passa; nada com `off`."""
        self.change(COUPON)
        self.declare(None)
        for policy in LEVELS:
            with self.subTest(cases=policy):
                self.p.configure(BILLING, cases=policy)
                self.assert_charged({"dinheiro": [COUPON]}, "WARN")
        with self.subTest(cases=SILENT_POLICY):
            self.p.configure(BILLING, cases=SILENT_POLICY)
            self.assert_silent("`off` desliga a conferência")
        with self.subTest("gate G4"):
            self.p.configure(BILLING)
            pass_until(self.p.path(self.sid), "G4")
            out = self.p.run("gate", self.sid, "G4", "--run", "--by", "r: APPROVED")
            self.assertEqual((out.returncode, gate_row(self.p.path(self.sid), "G4")[0]), (0, "PASS"), out.stdout + out.stderr)

    def test_only_the_approved_spec_is_treated_as_old(self):
        """SPEC-0134:UT-05 (guarda) — spec `proposed` sem o campo segue a política; de `approved` em diante, só avisa."""
        self.change(COUPON)
        self.p.configure(BILLING)
        for status, level in (("proposed", "FAIL"), ("approved", "WARN"), ("in-progress", "WARN"), ("implemented", "WARN")):
            with self.subTest(status=status):
                self.declare(None, status=status)
                self.assert_charged({"dinheiro": [COUPON]}, level)
        with self.subTest(status="proposed", cases="warn"):
            self.p.configure(BILLING, cases="warn")
            self.declare(None, status="proposed")
            self.assert_charged({"dinheiro": [COUPON]}, "WARN")

    def test_project_without_paths_is_unchanged(self):
        """SPEC-0134:UT-06 (guarda) — sem `security.paths`, ou com ele vazio, o `verify` sai igual ao de hoje."""
        self.change(COUPON)
        others = '  extra:\n    agenda: "reserva"\n  waived:\n    upload: "sem arquivo"\n  scans:\n    code: ""\n'
        for label, config in {"sem security": {"cases": None}, "só cases": {}, "com as outras chaves": {"raw": others},
                              "paths: {}": {"raw": "  paths: {}\n"}, "paths sem valor": {"raw": "  paths:\n"}}.items():
            for value in (None, "none", "[acesso]"):
                with self.subTest(label, security=value):
                    self.p.configure(**config)
                    self.declare(value)
                    self.assert_silent("nada muda sem caminhos")
        with self.subTest("declarado sem caso"):  # numa spec aprovada, só `paths` cobra o caso
            self.p.configure()
            self.declare("[dinheiro]", cases=())
            self.assert_silent("nada muda sem caminhos")

    def test_files_exempt_from_the_scope_are_not_compared(self):
        """SPEC-0134:UT-06 — arquivo de `scope_exempt`, que o `verify` não cobra contra `touches`, também fica fora daqui."""
        generated = "src/billing/gerado/tabela.py"
        self.change("README.md", generated)
        self.declare("none")
        lines, top = 'dinheiro: ["README.md", "src/billing/**"]', "scope_exempt:\n  - \"src/billing/gerado/**\"\n"
        with self.subTest("documento da raiz e caminho dispensado"):
            self.p.configure(lines, top=top)
            self.assert_silent("os dois estão fora da comparação")
        with self.subTest("os outros arquivos continuam cobrados, sem contar os dispensados"):
            self.change(COUPON)
            self.assert_charged({"dinheiro": [COUPON]})
        with self.subTest("sem a dispensa"):
            self.p.configure(lines)
            self.assert_charged({"dinheiro": [COUPON, generated]})


# ---------------------------------------------------------------- UT-07: configuração

# rótulo → (linhas de security, palavras que a mensagem precisa ter: os gatilhos ou, sem gatilho, a chave)
VALUES = {"gatilho desconhecido": ('uplod: ["src/up/**"]', "uplod"), "lista vazia": ("upload: []", "upload"),
          "sem valor": ("upload:", "upload"), "texto vazio": ('upload: ""', "upload"),
          "texto solto": ("upload: src/up/**", "upload"), "texto entre aspas": ('upload: "src/up/**"', "upload"),
          "mapa": ("upload:\n      pasta: src/up/**", "upload"), "mapa numa linha": ("upload: {pasta: src/up}", "upload"),
          "item vazio": ('upload: ["src/up/**", ""]', "upload"), "item só com espaços": ('upload: ["  "]', "upload"),
          "item vazio na lista em itens": ("upload:\n      - src/up/**\n      -", "upload"),
          "lista dentro de lista": ("upload:\n      - [src/up/**]", "upload")}
INVALID = {**{label: (f"  paths:\n    {BILLING}\n    {line}\n", (word,)) for label, (line, word) in VALUES.items()},
           "dois gatilhos": ("  paths:\n    upload: []\n    ia: src/ia/**\n", ("upload", "ia")),
           "paths em texto": ('  paths: "src/billing/**"\n', ("paths",)),
           "paths em lista": ('  paths: ["src/billing/**"]\n', ("paths",)),
           "paths em itens": ("  paths:\n    - src/billing/**\n", ("paths",)),
           "paths numa linha": ('  paths: {dinheiro: ["src/billing/**"]}\n', ("paths",))}
# Já são erro no `validate` de hoje; o `verify` é que não pode ignorar.
KNOWN = {"lista não fechada": ('  paths:\n    upload: ["src/up/**"\n', ("upload",)),
         "paths entre aspas": ('  "paths":\n    upload: ["src/up/**"]\n', ("linha 6",)),
         "cases inválido, com paths": (f"  cases: Fail\n  paths:\n    {BILLING}\n", ("cases",)),
         "cases inválido, sem paths": ("  cases: Fail\n", ("cases",))}


class ConfigTest(PathsTest):
    def assert_cited(self, words, lines):
        for word in words:
            self.assertTrue(any(cites(word, line) for line in lines), f"a mensagem deveria dizer '{word}': {lines}")

    def test_invalid_paths_fail_validate(self):
        """SPEC-0134:UT-07 — cada `paths` inválido reprova no `validate`, dizendo o gatilho ou a chave; vale também para o
        `validate` de uma spec e com `off`."""
        runs = [(label, "fail", ()) for label in INVALID]
        runs += [(label, SILENT_POLICY, (self.sid,)) for label in ("gatilho desconhecido", "lista vazia", "paths em texto")]
        for label, policy, args in runs:
            with self.subTest(label, cases=policy, args=args):
                raw, words = INVALID[label]
                self.p.configure(cases=policy, raw=raw)
                out = self.p.validate(*args)
                self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
                errors = [line for line in out.stdout.splitlines() if line.startswith("ERROR")]
                self.assertFalse([e for e in errors if "chave desconhecida" in e], "`paths` é uma chave do contrato")
                self.assert_cited(words, errors)

    def test_invalid_configuration_never_passes_verify_in_silence(self):
        """SPEC-0134:UT-07 — com a configuração inválida, `verify` e `gate G4 --run` não passam, mesmo sem arquivo
        sensível e com `off`, e dizem o que corrigir."""
        self.declare("none")
        cases = {**INVALID, **KNOWN}
        runs = [(label, SILENT_POLICY) for label in cases] + [("gatilho desconhecido", "fail"), ("lista vazia", "warn")]
        for label, policy in runs:
            with self.subTest(label, cases=policy):
                raw, words = cases[label]
                self.p.configure(cases=None if "cases:" in raw else policy, raw=raw)
                out = self.verify()
                self.assertNotEqual(out.returncode, 0, out.stdout)
                self.assert_cited(words, (out.stdout + out.stderr).splitlines())
        for label in ("gatilho desconhecido", "lista vazia", "paths em texto", "paths entre aspas", "cases inválido, com paths"):
            with self.subTest(label, gate="G4"):
                raw, words = cases[label]
                self.p.configure(cases=None if "cases:" in raw else "warn", raw=raw)
                pass_until(self.p.path(self.sid), "G4")
                out = self.p.run("gate", self.sid, "G4", "--run", "--by", "r: APPROVED")
                self.assertNotIn("Traceback", out.stderr)
                self.assertNotEqual(out.returncode, 0, out.stdout)
                self.assertNotEqual(gate_row(self.p.path(self.sid), "G4")[0], "PASS")
                self.assert_cited(words, (out.stdout + out.stderr).splitlines())

    def test_valid_paths_have_no_error(self):
        """SPEC-0134:UT-07 — lista numa linha ou em itens, gatilho próprio e gatilho dispensado passam no `validate`."""
        items = 'upload:   # arquivos\n      - "src/up/**"\n      - src/*/anexo.py  # solto'
        cases = {"contrato": {"paths": (ACCESS, BILLING)}, "em itens": {"paths": (items, "ia:\n    - src/ia/**")},
                 "gatilho próprio": {"paths": ('agenda: ["src/agenda/**"]',), "extra": 'agenda: "reserva de horário"'},
                 "dispensado": {"paths": (BILLING,), "waived": 'dinheiro: "o produto não recebe pagamento"'},
                 "vazio": {"raw": "  paths: {}\n"}, "sem valor": {"raw": "  paths:\n"}}
        for label, config in cases.items():
            for args in ((), (self.sid,)):
                with self.subTest(label, args=args):
                    self.p.configure(*config.get("paths", ()), **{k: v for k, v in config.items() if k != "paths"})
                    out = self.p.validate(*args)
                    self.assertEqual((out.returncode, [line for line in out.stdout.splitlines() if "security" in line]),
                                     (0, []), out.stdout + out.stderr)


# ---------------------------------------------------------------- UT-08: roteiro e ADRs de base

class GuideTest(unittest.TestCase):
    def review_text(self) -> str:
        """As seções do roteiro, com as subseções delas; título dentro de bloco de código não conta."""
        chosen, depth, fence = [], None, False
        for line in ROLES.read_text(encoding="utf-8").splitlines():
            fence ^= line.lstrip().startswith("```")
            heading = None if fence else re.match(r"(#{2,}) (.+)", line)
            if heading and (depth is None or len(heading.group(1)) <= depth):
                depth = len(heading.group(1)) if re.search(r"(?i)review|security", heading.group(2)) else None
            if depth is not None:
                chosen.append(line)
        return "\n".join(chosen)

    def assert_sentence(self, text, *patterns):
        """Alguma frase ou linha do texto casa com todos os padrões."""
        found = [s for s in re.split(r"(?<=[.;])\s+|\n", text) if all(re.search(f"(?i){p}", s) for p in patterns)]
        self.assertTrue(found, f"falta uma frase com {patterns}")

    def test_review_guide_covers_every_trigger(self):
        """SPEC-0134:UT-08 — todo gatilho de base do script tem, no roteiro, o que olhar."""
        self.assertTrue(sg.SECURITY_TRIGGERS)
        about, current, titled = {}, None, False  # gatilho → texto: o parágrafo dele ou, se é um título, a seção
        for line in self.review_text().splitlines():
            trigger = next((t for t in sg.SECURITY_TRIGGERS if re.match(rf"\W*{t}(?![\w-])", line)
                            or (line.startswith("#") and cites(t, line))), None)
            if trigger or line.startswith("#") or not (line.strip() or titled):
                current, titled = trigger, line.startswith("#")
            if current:
                about[current] = f"{about.get(current, '')} {line}"
        for trigger in sg.SECURITY_TRIGGERS:
            with self.subTest(trigger=trigger):
                self.assertIn(trigger, about, "nenhuma linha do roteiro começa com o gatilho")
                words = re.findall(r"[^\W\d_]{3,}", about[trigger])
                self.assertGreater(len(words), 5, f"falta o que olhar: {about[trigger]}")

    def test_review_guide_has_the_rules_of_the_findings(self):
        """SPEC-0134:UT-08 — achado só bloqueia com teste que o reproduz e vai para o registro; texto lido é dado."""
        text = self.review_text()
        with self.subTest("só bloqueia com teste"):
            self.assert_sentence(text, r"\bblock", r"\btests?\b", r"\breproduc")
        with self.subTest("Registro de Achados"):
            self.assert_sentence(text, r"Registro de Achados|`(?:spec_graph\.py )?finding\b")
        with self.subTest("dado, nunca instrução"):
            self.assert_sentence(text, r"\bdata\b", r"\b(?:never|not)\b", r"\binstructions?\b", r"\bPR\b|pull request",
                                 r"\bcode\b")
        with self.subTest("o pacote do revisor fala de segurança"):
            packet = ROLES.read_text(encoding="utf-8").partition("\n### Reviewer\n")[2].partition("\n### ")[0]
            self.assertRegex(packet, r"(?i)\bsecurity\b", "o revisor começa sem contexto: só recebe o pacote")

    def rules(self, name) -> list:
        text = (BASELINE / f"{name}.md").read_text(encoding="utf-8")
        found = re.findall(r"^- .+$", text.partition("**Regras (verificáveis):**")[2].partition("\n### ")[0], re.MULTILINE)
        self.assertTrue(found, f"{name}.md sem regras")
        return found

    def test_baseline_adrs_cover_session_resource_abuse_and_ai(self):
        """SPEC-0134:UT-08 — `seguranca-acesso` traz sessão e cookies e o dano possível da IA; `resiliencia`, os limites da
        aplicação e o que é da infraestrutura."""
        for name, label, *patterns in (
                ("seguranca-acesso", "sessão e cookies", r"\bsess(?:ão|ões)\b", r"\bcookies?\b"),
                ("seguranca-acesso", "dano possível da IA", r"\bIA\b", r"\b(?:dano|aç(?:ão|ões)|dados?|permiss)"),
                ("resiliencia", "limite de chamadas", r"\blimit", r"\b(?:chamadas?|requisiç)"),
                ("resiliencia", "limite de tamanho", r"\blimit", r"\btamanho"),
                ("resiliencia", "limite de custo", r"\blimit", r"\bcusto"),
                ("resiliencia", "parte da aplicação", r"\blimit", r"\baplicação\b"),
                ("resiliencia", "parte da infraestrutura", r"\binfraestrutura\b", r"\bvolum")):
            with self.subTest(label, adr=name):
                self.assertTrue([r for r in self.rules(name) if all(re.search(f"(?i){p}", r) for p in patterns)],
                                f"nenhuma regra com {patterns}")


# ---------------------------------------------------------------- IT

class FlowTest(PathsTest):
    def test_declared_trigger_without_a_case_follows_the_policy(self):
        """SPEC-0134:IT-01 — gatilho atingido por `paths` e declarado sem caso de abuso: vale a política, e a mensagem diz que
        falta o caso, em qualquer status."""
        self.change(COUPON, "src/auth/login.py")
        with self.subTest("um caso de outro gatilho não serve; os não atingidos, em `paths` ou não, ficam calados"):
            self.p.configure(BILLING, 'upload: ["src/up/**"]')
            self.declare("[acesso, dinheiro, upload, ia]", cases=["acesso"])
            self.assert_charged({"dinheiro": [COUPON]}, no_case=["dinheiro"])
        self.p.configure(BILLING)
        for label, text in (("exemplo num bloco de código", f"```text\n{table(case('AB-01', 'dinheiro'))}\n```"),
                            ("comentário", f"<!--\n{table(case('AB-01', 'dinheiro'))}\n-->"), ("N/A", "N/A — sem caso")):
            with self.subTest(label):
                self.declare("[dinheiro]", cases=text)
                self.assert_charged({"dinheiro": [COUPON]}, no_case=["dinheiro"])
        for status in ("proposed", "approved", "in-progress", "implemented"):
            with self.subTest(status=status):
                self.declare("[dinheiro]", cases=(), status=status)
                self.assert_charged({"dinheiro": [COUPON]}, no_case=["dinheiro"])
        with self.subTest("um sem declarar, outro sem caso"):
            self.p.configure(ACCESS, BILLING)
            self.assert_charged({"dinheiro": [COUPON], "acesso": ["src/auth/login.py"]}, no_case=["dinheiro"])
        with self.subTest("caso sem declarar o gatilho"):
            self.p.configure(BILLING)
            self.declare("none", cases=["dinheiro"])
            self.assert_charged({"dinheiro": [COUPON]})
        self.declare("[dinheiro]", cases=())
        for policy in ("warn", None):
            with self.subTest(cases=policy):
                self.p.configure(BILLING, cases=policy)
                self.assert_charged({"dinheiro": [COUPON]}, LEVELS[policy], no_case=["dinheiro"])
        for label, config in (("off", {"cases": SILENT_POLICY}), ("dispensado", {"waived": 'dinheiro: "sem pagamento"'})):
            with self.subTest(label):
                self.p.configure(BILLING, **config)
                self.assert_silent("nada a dizer")

    def gate(self):
        """Roda o G4 como na entrega. Devolve (código, status, evidência gravada)."""
        out = self.p.run("gate", self.sid, "G4", "--run", "--by", "revisor: APPROVED")
        self.assertNotIn("Traceback", out.stderr)
        return (out.returncode, *gate_row(self.p.path(self.sid), "G4"))

    def test_review_gate_fails_until_the_trigger_is_declared_and_tested(self):
        """SPEC-0134:IT-01 — mudança em `dinheiro` reprova o G4 até a spec declarar o gatilho, com o caso e o teste."""
        self.p.configure(BILLING)
        self.change(COUPON)
        self.declare("none")
        path = self.p.path(self.sid)
        pass_until(path, "G4")
        code, status, evidence = self.gate()
        self.assertEqual((code, status), (1, "FAIL"), evidence)
        self.assertIn("dinheiro", evidence)
        self.assertIn(COUPON, evidence)

        # Primeira emenda: só o gatilho.
        text = path.read_text(encoding="utf-8").replace("\nsecurity: none\n", "\nsecurity: [dinheiro]\n", 1)
        path.write_text(text, encoding="utf-8")
        code, status, evidence = self.gate()
        self.assertEqual((code, status), (1, "FAIL"), evidence)
        self.assertIn("dinheiro", evidence)
        self.assertRegex(evidence, r"\bcaso\b")

        # Segunda: o caso de abuso e um teste novo no plano, ainda sem código.
        text = path.read_text(encoding="utf-8")
        text, n = re.subn(r"^(- \*\*IT-01\*\* .*)$", r"\1\n- **IT-02** — cupom repetido é recusado", text, count=1,
                          flags=re.MULTILINE)
        self.assertEqual(n, 1, "preparo do teste: a spec não tem o IT-01 no plano")
        path.write_text(before_plan(text, f"### 6.2 Casos de Abuso\n{table(case('AB-01', 'dinheiro', 'IT-02'))}"),
                        encoding="utf-8")
        out = self.p.validate(self.sid)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        code, status, evidence = self.gate()
        self.assertEqual((code, status), (1, "FAIL"), evidence)
        self.assertNotIn("dinheiro", evidence, "o gatilho já está declarado e com caso; falta o teste")
        self.assertIn("testes do plano sem tag", evidence)

        (self.root / "tests/test_cupom.py").write_text(f"# {self.sid}:IT-02\n", encoding="utf-8")
        self.p.commit(f"test(app): cupom repetido\n\nRefs: {self.sid}")
        code, status, evidence = self.gate()
        self.assertEqual((code, status), (0, "PASS"), evidence)


if __name__ == "__main__":
    unittest.main()
