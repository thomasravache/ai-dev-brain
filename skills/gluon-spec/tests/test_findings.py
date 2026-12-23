"""Achado grave ou repetido vira proteção automática (SPEC-0131): `finding`, `guard`, `guardrails` e a cobrança.

Run: python3 -m unittest discover -s skills/gluon-spec/tests -p test_findings.py

Tudo é observado pela CLI como processo: saída, código de saída e conteúdo da spec. "Nada é escrito" compara os arquivos
de docs/specs antes e depois do comando.

Projeto: um repositório git montado uma vez (`setUpModule`) e copiado por teste. Três specs em andamento e, na branch
`work`, quatro commits da SPEC-0001: testes, código com o erro, regra que pega o erro e correção. A regra é um script do
próprio repositório de teste, declarado em `lint`. O tempo passa trocando a data de revisão na tabela, sem relógio falso.
"""
import datetime as dt
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
from test_spec_graph import Project, git

A, B, C = "SPEC-0001", "SPEC-0002", "SPEC-0003"
TITLE = "## Registro de Achados"
COLUMNS = ["ID", "Data", "Origem", "Severidade", "Classe", "Achado", "Destino", "Prova", "Revisar em"]
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
CELL_RE = re.compile(r"(?<!\\)\|")
CLASS = "preco-negativo"

CONFIG = "base_branch: main\ntest_paths:\n  - \"tests/**\"\n" + "lint: " + json.dumps(
    shlex.join([sys.executable, "tests/regra.py"])) + "\n"
RULE = """import sys
from pathlib import Path

bad = "ERRO" in Path("src/a/preco.py").read_text(encoding="utf-8")
print("preço negativo: use Preco.positivo()" if bad else "ok")
sys.exit(1 if bad else 0)
"""
BAD, GOOD = "preco = -1  # ERRO\n", "preco = 1\n"

_BASE = {}


class Copy(Project):
    """Projeto que já existe no disco (cópia do repositório base)."""

    def __init__(self, root: Path):
        self.root = root


def commit(root: Path, message: str, files=None):
    for name, content in (files or {}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", message)


def sha(root: Path, ref="HEAD") -> str:
    return subprocess.run(["git", "rev-parse", "--short", ref], cwd=root, check=True, capture_output=True,
                          text=True).stdout.strip()


def setUpModule():
    tmp = Path(tempfile.mkdtemp()).resolve()
    _BASE["tmp"] = tmp
    root = tmp / "base"
    root.mkdir()
    p = Project(root)
    env = {"SDD_CONFIG_HOME": str(tmp / "user")}
    (root / "docs/specs/sdd-config.yml").write_text(CONFIG, encoding="utf-8")
    for sid, title, touches in ((A, "Preço", "[src/a/**, tests/**]"), (B, "Cupom", "[src/b/**]"),
                                (C, "Estoque", "[src/c/**]")):
        out = p.run("new", "--tier", "full", "--title", title, env=env)
        assert out.stdout.startswith(sid), out.stdout + out.stderr
        p.fill(sid)
        out = p.run("set", sid, f"touches={touches}", "status=in-progress", "approved_by=t", "approved_at=today", env=env)
        assert out.returncode == 0, out.stderr
        text = p.path(sid).read_text(encoding="utf-8")
        text = re.sub(r"\| (G[0-3] [^|]*)\| PENDING \| \| \|", rf"| \1| PASS | preparado para a {sid} | 2026-01-01 |", text)
        text = text.replace("## 12. Registro de Gates", "- [ ] Red e green\n\n## 12. Registro de Gates", 1)
        p.path(sid).write_text(text, encoding="utf-8")
    commit(root, "docs: specs aprovadas")
    git(root, "checkout", "-qb", "work")
    tags = "\n".join(f"# {A}:{t}" for t in ("UT-01", "UT-02", "IT-01", "E2E-01")) + "\n"
    for key, message, files in (("red", "test(a): red", {"tests/a/test_a.py": tags}),
                                ("bad", "feat(a): preço", {"src/a/preco.py": BAD}),
                                ("rule", "test(a): regra do preço negativo", {"tests/regra.py": RULE}),
                                ("fix", "fix(a): preço positivo", {"src/a/preco.py": GOOD})):
        commit(root, f"{message}\n\nRefs: {A}", files)
        _BASE[key] = sha(root)


def tearDownModule():
    shutil.rmtree(_BASE["tmp"], ignore_errors=True)


def message_of(out) -> str:
    """Saída sem o bloco `usage:` do argparse, que cita todos os campos em qualquer erro."""
    return re.sub(r"^usage:.*\n(?:[ \t]+.*\n)*", "", out.stdout + out.stderr, flags=re.MULTILINE)


def lines_with(text: str, *needles):
    return [line for line in text.splitlines() if all(n in line for n in needles)]


class FindingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        shutil.copytree(_BASE["tmp"] / "base", self.tmp / "repo", symlinks=True)
        self.root = self.tmp / "repo"
        self.p = Copy(self.root)

    # ---- execução

    def cli(self, *args):
        """Roda a CLI. Subcomando que ainda não existe reprova aqui, com a mensagem que diz isso."""
        out = self.p.run(*args, env={"SDD_CONFIG_HOME": str(self.tmp / "user"), "GITHUB_ACTIONS": "",
                                     "PYTHONDONTWRITEBYTECODE": "1"})
        if re.search(rf"invalid choice: '{args[0]}'", out.stderr):
            self.fail(f"falta o comando `{args[0]}` no spec_graph.py")
        self.assertNotIn("Traceback", out.stderr, f"`{' '.join(args)}` quebrou")
        return out

    def ok(self, *args):
        out = self.cli(*args)
        self.assertEqual(out.returncode, 0, f"`{' '.join(args)}` deveria funcionar\n{out.stdout}{out.stderr}")
        return out

    def finding(self, sid, cls=CLASS, severity="major", origin="review", what="aceita preço negativo"):
        return self.ok("finding", sid, "--from", origin, "--severity", severity, "--class", cls, "--what", what)

    def guard(self, sid, ach, *args):
        return self.ok("guard", sid, ach, *args)

    def g4(self, *extra):
        return self.cli("gate", A, "G4", "--run", "--by", "revisor: APPROVED", *extra)

    def pr_check(self):
        return self.cli("pr-check", "--base", "main", "--title", f"feat(a): preço [{A}]",
                        "--body", f"## Como foi testado\n\nRefs: {A}")

    # ---- estado

    def configure(self, guardrails=""):
        """`guardrails` = linhas dentro da chave; vazio = projeto sem a chave."""
        block = "guardrails:\n" + "".join(f"  {line}\n" for line in guardrails.split("\n")) if guardrails else ""
        (self.root / "docs/specs/sdd-config.yml").write_text(CONFIG + block, encoding="utf-8")

    def save_records(self):
        commit(self.root, f"docs(specs): registros\n\nRefs: {A}")

    def text(self, sid) -> str:
        return self.p.path(sid).read_text(encoding="utf-8")

    def section(self, sid):
        """(início, fim) da seção de achados, ignorando blocos de código."""
        lines, fence, start = self.text(sid).split("\n"), False, None
        for i, line in enumerate(lines):
            if line.lstrip().startswith("```"):
                fence = not fence
            elif not fence and line.startswith("## "):
                if start is not None:
                    return start, i
                if line.strip() == TITLE:
                    start = i
        self.assertIsNotNone(start, f"{sid} deveria ter a seção '{TITLE}'")
        return start, len(lines)

    def rows(self, sid):
        """Linhas da tabela de achados como dicts, com as colunas do contrato."""
        start, end = self.section(sid)
        table = [[c.strip() for c in CELL_RE.split(line.strip()[1:-1])]
                 for line in self.text(sid).split("\n")[start:end] if line.startswith("|")]
        self.assertGreaterEqual(len(table), 2, f"{sid}: a seção de achados deveria ter uma tabela")
        self.assertEqual(table[0], COLUMNS, "cabeçalho do Registro de Achados fora do contrato")
        return [dict(zip(COLUMNS, cells)) for cells in table[2:]]

    def row(self, sid, ach="ACH-01"):
        found = [r for r in self.rows(sid) if r["ID"] == ach]
        self.assertEqual(len(found), 1, f"{sid} deveria ter uma linha {ach}")
        return found[0]

    def edit_row(self, sid, ach, old, new):
        lines = self.text(sid).split("\n")
        i = next(i for i, line in enumerate(lines) if line.startswith(f"| {ach} "))
        self.assertIn(old, lines[i], "preparo do teste: valor não encontrado na linha do achado")
        lines[i] = lines[i].replace(old, new)
        self.p.path(sid).write_text("\n".join(lines), encoding="utf-8")

    def set_line(self, sid, pattern, new):
        text, n = re.subn(pattern, new, self.text(sid), count=1, flags=re.MULTILINE)
        self.assertEqual(n, 1, f"preparo do teste: {pattern} não encontrado")
        self.p.path(sid).write_text(text, encoding="utf-8")

    def g4_row_pass(self):
        self.set_line(A, r"^\| (G4 [^|]*)\|.*$", r"| \1| PASS | preparado pelo teste | 2026-01-01 |")

    def pending(self, sid, ach="ACH-01"):
        """Linhas do validate que cobram o achado (a política do teste precisa ser `warn`)."""
        return lines_with(self.cli("validate", sid).stdout, "WARN", sid, ach)

    @contextmanager
    def nothing_written(self, label=""):
        def snapshot():
            return {f.name: f.read_bytes() for f in (self.root / "docs/specs").iterdir() if f.is_file()}
        before = snapshot()
        yield
        self.assertEqual(snapshot(), before, f"{label}: o comando recusado não pode escrever nada em docs/specs")

    def assert_refused(self, out, label, *names):
        """Recusa com uma mensagem que cita ao menos um de `names`."""
        message = message_of(out)
        self.assertNotEqual(out.returncode, 0, f"{label}: deveria ser recusado\n{message}")
        self.assertTrue(any(n.lower() in message.lower() for n in names),
                        f"{label}: a mensagem deveria citar {' ou '.join(names)}; saída: {message}")
        return message

    def assert_no_worktree_left(self):
        out = subprocess.run(["git", "worktree", "list"], cwd=self.root, check=True, capture_output=True, text=True).stdout
        self.assertEqual(len(out.splitlines()), 1, f"a worktree temporária da prova deveria ser removida\n{out}")


class FindingTest(FindingsTest):
    def test_first_finding_creates_the_section_and_the_next_one_uses_it(self):
        """SPEC-0131:UT-01 — a seção nasce antes do Relatório de Entrega; o resto do arquivo não muda."""
        before = self.text(A)
        days = {dt.date.today().isoformat()}
        out = self.finding(A, what="aceita a | b")
        days.add(dt.date.today().isoformat())
        self.assertIn("ACH-01", out.stdout, "`finding` deveria dizer o ID criado")
        row = self.row(A)
        self.assertIn(row["Data"], days, "a data do achado deveria ser a de hoje")
        self.assertEqual([row[c] for c in ("Origem", "Severidade", "Classe", "Achado", "Destino", "Prova")],
                         ["review", "major", CLASS, "aceita a \\| b", "", ""], "linha do achado fora do contrato")
        lines = self.text(A).split("\n")
        start, end = self.section(A)
        self.assertIn("Relatório de Entrega", lines[end], "a seção deveria ficar logo antes do Relatório de Entrega")
        rest = [line for line in lines[:start] + lines[end:] if line.strip()]
        self.assertEqual(rest, [line for line in before.split("\n") if line.strip()],
                         "criar a seção não pode mudar o resto da spec")

        first = self.text(A)
        self.assertIn("ACH-02", self.finding(A, cls="sem-estoque", severity="minor", origin="ci").stdout)
        self.assertEqual([r["ID"] for r in self.rows(A)], ["ACH-01", "ACH-02"], "a linha nova vai no fim da tabela")
        kept = [line for line in self.text(A).split("\n") if not line.startswith("| ACH-02 ")]
        self.assertEqual("\n".join(kept), first, "com a seção pronta, só a linha nova deveria entrar")

    def test_section_title_inside_a_code_block_is_not_the_section(self):
        """SPEC-0131:UT-01 — o contrato de uma spec pode citar a seção num bloco de código (como a própria SPEC-0131)."""
        block = f"```text\n{TITLE}\n| {' | '.join(COLUMNS)} |\n|{'---|' * len(COLUMNS)}\n| ACH-77 | exemplo |\n```\n"
        self.set_line(A, r"^## 7\. ", block + "\n## 7. ")
        self.finding(A)
        self.assertIn(block, self.text(A), "o bloco de código do contrato não pode mudar")
        self.assertEqual([r["ID"] for r in self.rows(A)], ["ACH-01"], "o achado deveria ir para a seção de verdade")

    def test_invalid_input_names_the_field_and_writes_nothing(self):
        """SPEC-0131:UT-02"""
        good = {"--from": "review", "--severity": "major", "--class": CLASS, "--what": "x"}
        cases = (("--from", "chute", ("--from", "origem")), ("--severity", "grave", ("--severity", "severidade")),
                 ("--class", "Preço Negativo!", ("--class", "classe")), ("--class", "", ("--class", "classe")))
        for field, value, names in cases:
            with self.subTest(f"{field} {value!r}"), self.nothing_written(field):
                args = [x for pair in dict(good, **{field: value}).items() for x in pair]
                self.assert_refused(self.cli("finding", A, *args), f"{field} {value!r}", *names)

    def test_repeated_class_warns_and_asks_for_a_destination(self):
        """SPEC-0131:UT-03 — a segunda vez pede destino mesmo sendo `minor`, e o limite é configurável."""
        self.configure("policy: warn")
        self.finding(A)
        self.guard(A, "ACH-01", "--with", "teste:tests/a/test_preco.py", "--proof", "falhou em abc1234")
        out = self.finding(B, severity="minor")
        for name, what in ((A, "a spec anterior"), ("tests/a/test_preco.py", "a proteção anterior")):
            self.assertIn(name, out.stdout + out.stderr, f"classe repetida: `finding` deveria avisar {what}")
        self.assertTrue(self.pending(B), "a segunda vez da classe deveria pedir destino, mesmo com severidade minor")

        self.configure("policy: warn\nrepeat_threshold: 3")
        self.assertFalse(self.pending(B), "com repeat_threshold: 3, a segunda vez ainda não pede destino")
        out = self.finding(C, severity="minor")
        for sid in (A, B):
            self.assertIn(sid, out.stdout + out.stderr, "o aviso deveria citar todas as specs com a classe")
        self.assertTrue(self.pending(C), "com repeat_threshold: 3, a terceira vez deveria pedir destino")


class GuardTest(FindingsTest):
    WITH = ("--with", "lint:preco-nao-negativo")

    def setUp(self):
        super().setUp()
        self.configure("policy: warn")

    def found(self, commit_records=True):
        self.finding(A)
        if commit_records:
            self.save_records()

    def test_run_writes_destination_proof_and_review_date(self):
        """SPEC-0131:UT-04 — falha no commit da regra, passa no HEAD; o prazo vem de `review_days` (0 desliga)."""
        for cls in (CLASS, "sem-estoque", "cupom-vencido"):
            self.finding(A, cls=cls)
        for n, (config, days) in enumerate((("policy: warn", 180), ("policy: warn\nreview_days: 30", 30),
                                            ("policy: warn\nreview_days: 0", None)), start=1):
            with self.subTest(config):
                self.configure(config)
                self.save_records()
                start = dt.date.today()
                self.guard(A, f"ACH-{n:02d}", *self.WITH, "--run", "lint", "--red", _BASE["rule"])
                row = self.row(A, f"ACH-{n:02d}")
                self.assertIn("lint:preco-nao-negativo", row["Destino"], "falta o destino na linha do achado")
                self.assertIn(f"lint: {_BASE['rule']} exit 1 → {sha(self.root)} exit 0", row["Prova"],
                              "a prova deveria ter os dois commits e o resultado de cada um")
                if days is None:
                    self.assertNotRegex(row["Revisar em"], DATE_RE, "review_days: 0 desliga a data de revisão")
                else:
                    due = {(d + dt.timedelta(days=days)).isoformat() for d in (start, dt.date.today())}
                    self.assertIn(row["Revisar em"], due, f"a revisão deveria ser daqui a {days} dias")
        self.assert_no_worktree_left()

    def test_run_refuses_a_guard_that_does_not_guard(self):
        """SPEC-0131:UT-05 — passa no --red, ou falha no HEAD: recusa e diz qual dos dois lados."""
        self.found()
        with self.nothing_written("passa no --red"):
            out = self.cli("guard", A, "ACH-01", *self.WITH, "--run", "lint", "--red", _BASE["fix"])
            red = self.assert_refused(out, "comando que passa no --red", "--red", _BASE["fix"])
        commit(self.root, f"fix(a): volta o erro\n\nRefs: {A}", {"src/a/preco.py": BAD})
        with self.nothing_written("falha no HEAD"):
            out = self.cli("guard", A, "ACH-01", *self.WITH, "--run", "lint", "--red", _BASE["rule"])
            head = self.assert_refused(out, "comando que falha no HEAD", "HEAD", sha(self.root))
        plain = [re.sub(r"\b[0-9a-f]{7,40}\b", "", m) for m in (red, head)]
        self.assertNotEqual(*plain, "a mensagem deveria dizer qual lado falhou, não a mesma frase nos dois casos")
        self.assert_no_worktree_left()

    def test_run_refuses_unknown_key_or_commit(self):
        """SPEC-0131:UT-06 — só chaves de comando do sdd-config, nunca um comando livre."""
        self.found()
        marker = self.tmp / "rodou"
        free = shlex.join([sys.executable, "-c", f"open({str(marker)!r}, 'w').close()"])
        cases = {
            "chave sem comando": (("--run", "security_scan", "--red", _BASE["rule"]), ("security_scan",)),
            "comando livre": (("--run", free, "--red", _BASE["rule"]), ("--run", "chave")),
            "commit que não existe": (("--run", "lint", "--red", "deadbeef"), ("deadbeef",)),
            "sem --red": (("--run", "lint"), ("--red",)),
        }
        for label, (args, names) in cases.items():
            with self.subTest(label), self.nothing_written(label):
                self.assert_refused(self.cli("guard", A, "ACH-01", *self.WITH, *args), label, *names)
        self.assertFalse(marker.exists(), "`guard --run` não pode executar um comando que não está no sdd-config")

    def test_manual_proof_is_marked(self):
        """SPEC-0131:UT-07"""
        self.found(commit_records=False)
        self.guard(A, "ACH-01", "--with", "api:Preco.positivo", "--proof", "não compila com valor negativo")
        row = self.row(A)
        self.assertIn("api:Preco.positivo", row["Destino"], "falta o destino na linha do achado")
        self.assertIn("não compila com valor negativo", row["Prova"], "falta o texto da prova")
        self.assertIn("(manual)", row["Prova"], "a prova em texto livre deveria levar a marca (manual)")

    def test_guard_without_proof_is_refused(self):
        """SPEC-0131:UT-07 — destino que não é spec pede `--run` ou `--proof`."""
        self.found(commit_records=False)
        with self.nothing_written("sem prova"):
            self.assert_refused(self.cli("guard", A, "ACH-01", *self.WITH), "sem prova", "--proof", "--run", "prova")

    def test_no_guard_needs_the_person_who_accepted(self):
        """SPEC-0131:UT-08"""
        self.found(commit_records=False)
        none = ("guard", A, "ACH-01", "--none", "código removido na próxima entrega")
        with self.nothing_written("--none sem --accepted-by"):
            self.assert_refused(self.cli(*none), "--none sem --accepted-by", "--accepted-by")
        self.assertTrue(self.pending(A), "sem destino, o achado major continua pendente")
        self.ok(*none, "--accepted-by", "Fulana")
        text = " ".join(self.row(A).values())
        for value, what in (("código removido na próxima entrega", "o motivo"), ("Fulana", "o nome de quem aceitou")):
            self.assertIn(value, text, f"a linha do achado deveria guardar {what}")
        self.assertFalse(self.pending(A), "motivo aceito por uma pessoa é um destino: o achado não é mais cobrado")

    def test_spec_as_destination(self):
        """SPEC-0131:UT-09 — spec que existe dispensa prova; spec que não existe é recusada."""
        self.found(commit_records=False)
        with self.nothing_written("spec que não existe"):
            self.assert_refused(self.cli("guard", A, "ACH-01", "--with", "spec:SPEC-9999"), "spec que não existe", "SPEC-9999")
        self.guard(A, "ACH-01", "--with", f"spec:{B}")
        self.assertIn(f"spec:{B}", self.row(A)["Destino"], "falta a spec de destino na linha do achado")
        self.assertFalse(self.pending(A), "achado que virou spec não é mais cobrado")


class PolicyTest(FindingsTest):
    def test_fail_blocks_g4_pr_check_and_implemented(self):
        """SPEC-0131:UT-10"""
        self.configure("policy: fail")
        self.finding(A)
        out = self.g4("--allow-dirty")
        self.assertEqual(out.returncode, 1, f"G4 com achado pendente deveria reprovar\n{out.stdout}{out.stderr}")
        self.assertTrue(lines_with(out.stdout, "G4 = FAIL", "ACH-01"), f"o G4 deveria citar o ACH-01\n{out.stdout}")
        gate = lines_with(self.text(A), "| G4 ", "FAIL", "ACH-01")
        self.assertTrue(gate, "a linha do G4 na spec deveria ficar FAIL e citar o ACH-01")

        self.g4_row_pass()  # sobra só o achado para reprovar o PR
        out = self.pr_check()
        self.assertEqual(out.returncode, 1, f"pr-check com achado pendente deveria reprovar\n{out.stdout}{out.stderr}")
        self.assertTrue(lines_with(out.stdout, "FAIL", "ACH-01"), f"o pr-check deveria citar o ACH-01\n{out.stdout}")

        self.assertFalse(lines_with(self.cli("validate", A).stdout, "ERROR", "ACH-01"),
                         "spec em andamento: o achado pendente ainda não é erro do validate")
        self.set_line(A, r"^status: .*$", "status: implemented")
        out = self.cli("validate", A)
        self.assertEqual(out.returncode, 1)
        self.assertTrue(lines_with(out.stdout, "ERROR", A, "ACH-01"),
                        f"spec implemented com achado pendente: falta o ERROR do validate\n{out.stdout}")

    def test_warn_and_missing_key_only_warn(self):
        """SPEC-0131:UT-11 — `policy: warn` e projeto sem a chave: aviso nos três, sem reprovar."""
        self.finding(A)
        for label, config in (("policy: warn", "policy: warn"), ("sem a chave", "")):
            with self.subTest(label):
                self.configure(config)
                self.g4_row_pass()
                for name, out in (("G4", self.g4("--allow-dirty")), ("validate", self.cli("validate", A)),
                                  ("pr-check", self.pr_check())):
                    detail = f"\n{out.stdout}{out.stderr}"
                    self.assertEqual(out.returncode, 0, f"{label}: {name} não deveria reprovar{detail}")
                    self.assertIn("ACH-01", out.stdout + out.stderr, f"{label}: {name} deveria avisar do ACH-01{detail}")

    def test_off_charges_nothing_but_still_validates_the_table(self):
        """SPEC-0131:UT-11 — `policy: off`"""
        self.configure("policy: off")
        self.finding(A)
        self.g4_row_pass()
        for name, out in (("G4", self.g4("--allow-dirty")), ("validate", self.cli("validate", A)),
                          ("pr-check", self.pr_check())):
            detail = f"\n{out.stdout}{out.stderr}"
            self.assertEqual(out.returncode, 0, f"off: {name} não deveria reprovar{detail}")
            self.assertNotIn("ACH-01", out.stdout + out.stderr, f"off: {name} não deveria cobrar o achado{detail}")
        self.edit_row(A, "ACH-01", "| major |", "| gravissima |")
        out = self.cli("validate", A)
        self.assertTrue(lines_with(out.stdout, "ERROR", A, "ACH-01"),
                        f"off: severidade inválida na tabela continua sendo erro do validate\n{out.stdout}")

    def test_single_light_finding_is_not_charged(self):
        """SPEC-0131:UT-12 — `minor` de classe inédita passa com `fail`; `severities` diz o que sempre pede destino."""
        self.finding(A, severity="minor")
        for config, status in (("policy: fail", "PASS"), ("policy: fail\nseverities: [blocker, major, minor]", "FAIL")):
            with self.subTest(config):
                self.configure(config)
                out = self.g4("--allow-dirty")
                self.assertIn(f"G4 = {status}", out.stdout, f"achado minor e único com {config!r}\n{out.stderr}")

    def test_failed_g4_without_findings_warns(self):
        """SPEC-0131:UT-14 — o aviso some quando o achado é registrado."""
        def warnings():
            return [line for line in lines_with(self.cli("validate", A).stdout, "WARN", A, "G4")
                    if re.search(r"achado|finding", line, re.IGNORECASE)]
        self.configure("policy: fail")
        self.ok("gate", A, "G2", "--fail", "suíte vermelha")
        self.assertFalse(warnings(), "só a reprovação do G4 pede registro de achado")
        self.ok("gate", A, "G4", "--fail", "CHANGES_REQUESTED: aceita preço negativo")
        self.assertTrue(warnings(), "G4 reprovado sem nenhum achado registrado: o validate deveria avisar")
        self.finding(A, severity="minor")
        self.assertFalse(warnings(), "com o achado registrado, o aviso não faz mais sentido")

    def test_specs_without_findings_stay_the_same(self):
        """SPEC-0131:UT-15 — spec sem a seção e sem reprovação no G4: nada muda (passa antes da mudança)."""
        for status in ("in-progress", "implemented"):
            self.set_line(A, r"^status: .*$", f"status: {status}")
            outputs = {}
            for config in ("", "policy: off", "policy: warn", "policy: fail"):
                self.configure(config)
                out = self.cli("validate")
                outputs[config or "sem a chave"] = (out.returncode, out.stdout)
                if status == "in-progress":
                    self.assertEqual(self.cli("validate", A).stdout, f"\nG0 [{A}]: PASS — 0 erro(s), 0 aviso(s)\n",
                                     f"{config or 'sem a chave'}: spec antiga ganhou aviso ou erro novo")
            for label, output in outputs.items():
                self.assertEqual(output, outputs["policy: off"], f"{status}, {label}: a saída do validate mudou")

    def test_invalid_config_names_the_key(self):
        """SPEC-0131:UT-16"""
        cases = (("policy: talvez", "policy"), ("severities: [major, critica]", "severities"),
                 ("repeat_threshold: duas", "repeat_threshold"), ("repeat_threshold: -1", "repeat_threshold"),
                 ("review_days: nunca", "review_days"), ("review_days: -1", "review_days"))
        for config, key in cases:
            with self.subTest(config):
                self.configure(config)
                out = self.cli("validate")
                errors = lines_with(out.stdout, "ERROR")
                self.assertEqual(out.returncode, 1, f"{config}: o validate deveria reprovar\n{out.stdout}")
                # \b separa `policy` de `h1_policy`: o `_` conta como letra.
                self.assertTrue(any(re.search(rf"\b{key}\b", line) for line in errors),
                                f"{config}: falta um ERROR que cite {key}; erros: {errors}")

    def test_valid_config_is_accepted(self):
        """SPEC-0131:UT-16 — os valores do contrato, com 0 em `review_days`, são válidos (passa antes da mudança)."""
        for policy in ("off", "warn", "fail"):
            with self.subTest(policy):
                self.configure(f"policy: {policy}\nseverities: [blocker]\nrepeat_threshold: 2\nreview_days: 0")
                out = self.cli("validate")
                self.assertEqual(out.returncode, 0, f"configuração válida reprovada\n{out.stdout}{out.stderr}")


def leaves(node):
    """Chaves e valores de um JSON, em qualquer estrutura."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from leaves(value)
    elif isinstance(node, list):
        for value in node:
            yield from leaves(value)
    else:
        yield node


class GuardrailsTest(FindingsTest):
    def test_lists_classes_destinations_and_overdue_reviews(self):
        """SPEC-0131:UT-13 — três specs: uma classe em todas, outra vencida e outra em dia."""
        self.finding(A)
        self.guard(A, "ACH-01", "--with", f"spec:{B}")
        self.finding(B, severity="minor")
        self.finding(C, severity="minor")
        for sid, cls, ref in ((A, "cupom-vencido", "teste:tests/cupom.py"), (B, "sem-estoque", "tipo:Estoque")):
            self.finding(sid, cls=cls, origin="production")
            ach = self.rows(sid)[-1]["ID"]
            self.guard(sid, ach, "--with", ref, "--proof", "falhou antes")
            date = self.row(sid, ach)["Revisar em"]
            self.assertRegex(date, DATE_RE, "a proteção deveria ganhar uma data de revisão")
            if cls == "cupom-vencido":
                self.edit_row(sid, ach, f"| {date} |", "| 2026-01-01 |")

        with self.nothing_written("guardrails só lê"):
            text, due = self.ok("guardrails").stdout, self.cli("guardrails", "--due").stdout
            data = json.loads(self.ok("guardrails", "--json").stdout)
            due_data = json.loads(self.cli("guardrails", "--due", "--json").stdout)

        classes, refs = (CLASS, "cupom-vencido", "sem-estoque"), (f"spec:{B}", "teste:tests/cupom.py", "tipo:Estoque")
        values = list(leaves(data))
        as_text = "\n".join(str(v) for v in values)
        for name in classes + refs:
            self.assertIn(name, text, "`guardrails` deveria listar todas as classes e os destinos")
            self.assertIn(name, as_text, "`guardrails --json` deveria trazer as mesmas classes e destinos")
        self.assertTrue([line for line in lines_with(text, CLASS) if re.search(r"(?<![\w-])3(?![\w-])", line)],
                        f"`guardrails` deveria mostrar que {CLASS} apareceu 3 vezes\n{text}")
        self.assertIn(3, [v for v in values if type(v) is int], "`guardrails --json` deveria trazer a contagem da classe")

        for label, output in (("--due", due), ("--due --json", "\n".join(str(v) for v in leaves(due_data)))):
            self.assertIn("cupom-vencido", output, f"{label}: falta a proteção com a revisão vencida")
            for name in (CLASS, "sem-estoque"):
                self.assertNotIn(name, output, f"{label}: {name} não tem revisão vencida")


class FullFlowTest(FindingsTest):
    def test_from_the_finding_to_the_approved_pr(self):
        """SPEC-0131:IT-01 — achado reprova o G4; regra vermelha, correção verde, prova gravada; G4 e pr-check passam."""
        git(self.root, "reset", "-q", "--hard", _BASE["bad"])
        self.configure("policy: fail")
        self.finding(A)
        self.save_records()
        out = self.g4()
        self.assertEqual(out.returncode, 1, f"o achado pendente deveria reprovar o G4\n{out.stdout}{out.stderr}")
        self.assertIn("ACH-01", out.stdout, "o G4 deveria citar o achado pendente")

        self.save_records()
        commit(self.root, f"test(a): regra do preço negativo\n\nRefs: {A}", {"tests/regra.py": RULE})
        rule = sha(self.root)
        commit(self.root, f"fix(a): preço positivo\n\nRefs: {A}", {"src/a/preco.py": GOOD})
        head = sha(self.root)
        self.guard(A, "ACH-01", "--with", "lint:preco-nao-negativo", "--run", "lint", "--red", rule)
        self.assertIn(f"lint: {rule} exit 1 → {head} exit 0", self.row(A)["Prova"], "falta a prova gerada pela ferramenta")
        self.assert_no_worktree_left()

        self.save_records()
        out = self.g4()
        self.assertEqual(out.returncode, 0, f"com a proteção provada, o G4 deveria passar\n{out.stdout}{out.stderr}")
        self.save_records()
        out = self.pr_check()
        self.assertEqual(out.returncode, 0, f"com a proteção provada, o pr-check deveria passar\n{out.stdout}{out.stderr}")


if __name__ == "__main__":
    unittest.main()
