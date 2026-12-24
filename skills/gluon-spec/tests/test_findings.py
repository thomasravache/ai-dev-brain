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
from contextlib import contextmanager
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
from test_private_mode import PrivateEnv
from test_spec_graph import SCRIPT, Project, git

A, B, C = "SPEC-0001", "SPEC-0002", "SPEC-0003"
TITLE = "## Registro de Achados"
COLUMNS = ["ID", "Data", "Origem", "Severidade", "Classe", "Achado", "Destino", "Prova", "Revisar em"]
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
STAMP = "%Y-%m-%dT%H:%M:%SZ"  # "Data" do achado: data e hora em UTC, com segundos
CELL_RE = re.compile(r"(?<!\\)\|")
CLASS = "preco-negativo"
RULE_FILE = "tests/regra.py"

CONFIG = "base_branch: main\ntest_paths:\n  - \"tests/**\"\n"
LINT = shlex.join([sys.executable, RULE_FILE])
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
    (root / "docs/specs/sdd-config.yml").write_text(CONFIG + f"lint: {json.dumps(LINT)}\n", encoding="utf-8")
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
                                ("rule", "test(a): regra do preço negativo", {RULE_FILE: RULE}),
                                ("fix", "fix(a): preço positivo", {"src/a/preco.py": GOOD})):
        commit(root, f"{message}\n\nRefs: {A}", files)
        _BASE[key] = sha(root)


def tearDownModule():
    shutil.rmtree(_BASE["tmp"], ignore_errors=True)


def message_of(out) -> str:
    """Saída sem o bloco `usage:` do argparse, que cita todos os campos em qualquer erro."""
    return re.sub(r"^usage:.*\n(?:[ \t]+.*\n)*", "", out.stdout + out.stderr, flags=re.MULTILINE)


def has_count(line: str, count: int) -> bool:
    """O número aparece sozinho, fora de data, SHA e ID ("2 vezes", "2ª vez")."""
    return re.search(rf"(?<![\w-]){count}(?![\d-])", line) is not None


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, microsecond=0)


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

    @property
    def env(self):
        return {"SDD_CONFIG_HOME": str(self.tmp / "user"), "GITHUB_ACTIONS": "", "PYTHONDONTWRITEBYTECODE": "1"}

    def script(self, name, body) -> str:
        """Comando de mentira fora do repositório, igual no --red e no HEAD; roda na pasta da prova."""
        path = self.tmp / name
        path.write_text("import sys, time\nfrom pathlib import Path\n" + body, encoding="utf-8")
        return shlex.join([sys.executable, str(path)])

    def cli(self, *args):
        """Roda a CLI. Subcomando que ainda não existe reprova aqui, com a mensagem que diz isso."""
        out = self.p.run(*args, env=self.env)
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

    @property
    def good_guard(self):
        """Prova que passa no projeto base: o lint falha no commit da regra e passa no HEAD."""
        return ("guard", A, "ACH-01", "--with", "lint:preco-nao-negativo", "--run", "lint", "--rule", RULE_FILE,
                "--red", _BASE["rule"])

    def g4(self, *extra):
        return self.cli("gate", A, "G4", "--run", "--by", "revisor: APPROVED", *extra)

    def pr_check(self):
        return self.cli("pr-check", "--base", "main", "--title", f"feat(a): preço [{A}]",
                        "--body", f"## Como foi testado\n\nRefs: {A}")

    # ---- estado

    def configure(self, guardrails="", **commands):
        """`guardrails` = linhas dentro da chave; vazio = projeto sem a chave. `commands` = chaves de comando."""
        block = "guardrails:\n" + "".join(f"  {line}\n" for line in guardrails.split("\n")) if guardrails else ""
        (self.root / "docs/specs/sdd-config.yml").write_text(
            CONFIG + "".join(f"{k}: {json.dumps(v)}\n" for k, v in dict({"lint": LINT}, **commands).items()) + block,
            encoding="utf-8")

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

    def set_date(self, sid, ach, value):
        self.edit_row(sid, ach, f"| {self.row(sid, ach)['Data']} |", f"| {value} |")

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

    def assert_valid_or_refused(self, sid, word, option, *args):
        """Texto com `{{...}}`: ou o comando recusa sem escrever, ou grava o texto e a spec continua válida."""
        path = self.p.path(sid)
        before = path.read_bytes()
        out = self.cli(*args)
        if out.returncode != 0:
            self.assert_refused(out, f"{option} com marcador", option, "marcador", "{{")
            self.assertEqual(path.read_bytes(), before, f"{option} com marcador: recusado, não pode escrever nada")
            return
        self.assertIn(word, " ".join(self.rows(sid)[-1].values()), f"{option} com marcador: o texto deveria ser gravado")
        check = self.cli("validate", sid)
        self.assertEqual(check.returncode, 0, f"{option} com marcador: `{args[0]}` aceitou e a spec ficou inválida — "
                                              f"escape o texto ou recuse\n{check.stdout}")

    def assert_recorded_now(self, row, since):
        """`Data` = agora em UTC, no formato do contrato; `since` é o `utc_now()` de antes do comando."""
        try:
            recorded = dt.datetime.strptime(row["Data"], STAMP)
        except ValueError:
            self.fail(f"Data '{row['Data']}' deveria ser data e hora em UTC, como 2026-12-23T14:05:31Z")
        self.assertTrue(since <= recorded <= utc_now(), f"Data {row['Data']} deveria ser a hora do registro, em UTC")

    def assert_review_in(self, row, days, *since):
        """`Revisar em` = data do guard + `days`; `since` é o dia em que o teste começou, se virar a meia-noite."""
        due = {(day + dt.timedelta(days=days)).isoformat() for day in (*since, dt.date.today())}
        self.assertIn(row["Revisar em"], due, f"a revisão deveria ser daqui a {days} dias")

    def assert_no_worktree_left(self, expected=1):
        out = subprocess.run(["git", "worktree", "list"], cwd=self.root, check=True, capture_output=True, text=True).stdout
        self.assertEqual(len(out.splitlines()), expected, f"a worktree temporária da prova deveria ser removida\n{out}")


class FindingTest(FindingsTest):
    def test_first_finding_creates_the_section_and_the_next_one_uses_it(self):
        """SPEC-0131:UT-01 — a seção nasce antes do Relatório de Entrega; o resto do arquivo não muda."""
        before = self.text(A)
        start = utc_now()
        out = self.finding(A, what="aceita a | b")
        self.assertIn("ACH-01", out.stdout, "`finding` deveria dizer o ID criado")
        row = self.row(A)
        self.assert_recorded_now(row, start)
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

    def test_marker_in_the_text_does_not_break_the_spec(self):
        """SPEC-0131:UT-01 — `{{x}}` no achado (código de template, por exemplo) não vira marcador por preencher."""
        self.assert_valid_or_refused(A, "preco", "--what", "finding", A, "--from", "review", "--severity", "minor",
                                     "--class", CLASS, "--what", "o template mostra {{preco}} negativo")

    def test_private_mode_commits_the_record_and_keeps_the_title_out_of_the_repo(self):
        """SPEC-0131:UT-01 — modo privado: `finding` faz commit no spec_root; o leak-check conhece o título da seção."""
        e = PrivateEnv(self.tmp / "privado")
        e.init()
        sid = e.run("new", "--tier", "full", "--title", "Preço").stdout.split()[0]
        before = e.root_log()
        out = e.run("finding", sid, "--from", "review", "--severity", "major", "--class", CLASS, "--what", "aceita negativo")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(len(e.root_log()), len(before) + 1, "`finding` deveria fazer um commit no spec_root")
        status = subprocess.run(["git", "status", "--porcelain"], cwd=e.spec_root, check=True, capture_output=True,
                                text=True, env=e.env).stdout
        self.assertEqual((status, e.repo_status()), ("", ""), "nada sem commit no spec_root, nada no repositório do time")

        (e.repo / "notas.txt").write_text(f"ok\n{TITLE}\n", encoding="utf-8")
        subprocess.run(["git", "add", "notas.txt"], cwd=e.repo, check=True, env=e.env)
        out = e.run("leak-check", "--staged")
        self.assertEqual(out.returncode, 1, f"o título da seção é marca do SDD\n{out.stdout}{out.stderr}")
        self.assertIn("notas.txt:2", out.stdout)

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
        """SPEC-0131:UT-03 — a segunda vez pede destino mesmo sendo `minor`; o limite é configurável e 0 desliga."""
        self.configure("policy: warn")
        self.finding(A)
        self.guard(A, "ACH-01", "--with", "teste:tests/a/test_preco.py", "--proof", "falhou em abc1234")
        out = self.finding(B, severity="minor")
        for name, what in ((A, "a spec anterior"), ("tests/a/test_preco.py", "a proteção anterior")):
            self.assertIn(name, out.stdout + out.stderr, f"classe repetida: `finding` deveria avisar {what}")
        self.assertTrue(has_count(out.stdout + out.stderr, 2), f"a contagem inclui o achado novo: 2 vezes\n{out.stdout}")
        self.assertTrue(self.pending(B), "a segunda vez da classe deveria pedir destino, mesmo com severidade minor")

        self.configure("policy: warn\nrepeat_threshold: 3")
        self.assertFalse(self.pending(B), "com repeat_threshold: 3, a segunda vez ainda não pede destino")
        out = self.finding(C, severity="minor")
        for sid in (A, B):
            self.assertIn(sid, out.stdout + out.stderr, "o aviso deveria citar todas as specs com a classe")
        self.assertTrue(self.pending(C), "com repeat_threshold: 3, a terceira vez deveria pedir destino")
        self.configure("policy: warn\nrepeat_threshold: 0")
        self.assertFalse(self.pending(C), "repeat_threshold: 0 desliga a cobrança por repetição")

    def test_repetition_charges_only_the_new_finding(self):
        """SPEC-0131:UT-03 — o achado anterior não muda, mesmo numa spec de número maior: vale a data."""
        self.configure("policy: warn")
        self.finding(B, severity="minor")
        self.set_date(B, "ACH-01", "2026-01-01T09:00:00Z")
        self.finding(A, severity="minor")
        self.assertTrue(self.pending(A), "o achado novo repete a classe: deveria pedir destino")
        self.assertFalse(self.pending(B), "o achado anterior era minor e único: não passa a pedir destino")

    def test_every_occurrence_after_the_limit_is_charged(self):
        """SPEC-0131:UT-03 — a cobrança vale da 2ª vez em diante, não só na 2ª."""
        self.configure("policy: warn")
        for sid, date in ((A, "2026-01-01T09:00:00Z"), (B, "2026-02-01T09:00:00Z"), (C, "2026-03-01T09:00:00Z")):
            self.finding(sid, severity="minor")
            self.set_date(sid, "ACH-01", date)
        self.assertEqual([bool(self.pending(sid)) for sid in (A, B, C)], [False, True, True],
                         "1ª, 2ª e 3ª vez da classe: a 1ª não muda, a 2ª e a 3ª pedem destino")

    def test_date_has_the_time_in_utc(self):
        """SPEC-0131:UT-17 — `finding` grava data e hora em UTC, mesmo com a máquina em outro fuso."""
        start = utc_now()
        out = self.p.run("finding", A, "--from", "review", "--severity", "minor", "--class", CLASS, "--what", "x",
                         env=dict(self.env, TZ="XXX-9"))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assert_recorded_now(self.row(A), start)

    def test_same_day_charges_the_second_finding(self):
        """SPEC-0131:UT-17 — no mesmo dia vale a hora, não o número da spec; no mesmo segundo, spec e depois ID."""
        self.configure("policy: warn")
        self.finding(B, severity="minor")
        self.finding(A, severity="minor")
        for label, first, second, charged in (("B antes de A", "2026-12-01T08:00:00Z", "2026-12-01T17:30:00Z", A),
                                              ("mesmo segundo", "2026-12-01T08:00:00Z", "2026-12-01T08:00:00Z", B)):
            with self.subTest(label):
                self.set_date(B, "ACH-01", first)
                self.set_date(A, "ACH-01", second)
                for sid in (A, B):
                    self.assertFalse(lines_with(self.cli("validate", sid).stdout, "ERROR", "ACH-01"),
                                     f"{sid}: data e hora em UTC é o formato do contrato, não pode ser erro")
                self.assertEqual([sid for sid in (A, B) if self.pending(sid)], [charged],
                                 f"{label}: só o achado mais novo da classe deveria pedir destino")

    def test_two_findings_in_a_row_charge_only_the_second(self):
        """SPEC-0131:UT-17 — registrados um logo depois do outro, no mesmo segundo do relógio, a ordem não se perde."""
        self.configure("policy: warn")
        self.finding(B, severity="minor")
        time.sleep(1 - time.time() % 1)  # começo de um segundo: o próximo comando cabe dentro dele
        self.set_date(B, "ACH-01", utc_now().strftime(STAMP))
        self.finding(A, severity="minor")
        self.assertEqual([sid for sid in (A, B) if self.pending(sid)], [A],
                         f"só o segundo achado deveria pedir destino; Data: {B} {self.row(B)['Data']}, {A} {self.row(A)['Data']}")

    def test_date_out_of_the_format_is_an_error(self):
        """SPEC-0131:UT-17 — sem a hora não dá para saber a ordem: o `validate` acusa o achado."""
        self.configure("policy: off")
        self.finding(A, severity="minor")
        for value in ("2026-12-23", "2026-12-23T14:05Z", "2026-12-23T14:05:31", "2026-12-23 14:05:31Z",
                      "2026-12-23T14:05:31+00:00", "2026-13-23T14:05:31Z", ""):
            with self.subTest(value):
                self.set_date(A, "ACH-01", value)
                out = self.cli("validate", A)
                self.assertTrue(lines_with(out.stdout, "ERROR", A, "ACH-01"),
                                f"Data '{value}': o validate deveria dar ERROR e citar o ACH-01\n{out.stdout}")


class GuardTest(FindingsTest):
    WITH = ("--with", "lint:preco-nao-negativo")
    LINT = ("--run", "lint", "--rule", RULE_FILE)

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
                self.guard(A, f"ACH-{n:02d}", *self.WITH, *self.LINT, "--red", _BASE["rule"])
                row = self.row(A, f"ACH-{n:02d}")
                self.assertIn("lint:preco-nao-negativo", row["Destino"], "falta o destino na linha do achado")
                self.assertIn(f"lint: {_BASE['rule']} exit 1 → {sha(self.root)} exit 0 (regra: {RULE_FILE})", row["Prova"],
                              "a prova deveria ter os dois commits, o resultado de cada um e o arquivo da regra")
                if days is None:
                    self.assertNotRegex(row["Revisar em"], DATE_RE, "review_days: 0 desliga a data de revisão")
                else:
                    self.assert_review_in(row, days, start)
        self.assert_no_worktree_left()

    def test_run_in_another_worktree(self):
        """SPEC-0131:UT-04 — `--cwd`: a prova roda na worktree do código e é gravada na spec do checkout atual."""
        code = self.tmp / "codigo"
        git(self.root, "worktree", "add", "-q", "--detach", str(code), _BASE["fix"])
        git(self.root, "reset", "-q", "--hard", _BASE["bad"])  # aqui não há regra nem correção
        self.found(commit_records=False)  # e o registro sem commit não suja a pasta da prova
        self.guard(A, "ACH-01", *self.WITH, *self.LINT, "--red", _BASE["rule"], "--cwd", str(code))
        self.assertIn(f"lint: {_BASE['rule']} exit 1 → {_BASE['fix']} exit 0", self.row(A)["Prova"],
                      "o HEAD da prova deveria ser o da pasta de --cwd")
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=code, check=True, capture_output=True, text=True).stdout
        self.assertEqual(dirty, "", "a pasta de --cwd só roda a prova: nada deveria ser escrito nela")
        self.assert_no_worktree_left(expected=2)

    def test_run_refuses_a_guard_that_does_not_guard(self):
        """SPEC-0131:UT-05 — passa no --red, falha no HEAD, ou a regra não é a mesma nos dois: recusa e diz o motivo."""
        self.found()
        changed = {RULE_FILE: RULE + "# regra alterada\n"}
        cases = (("passa no --red", None, "fix", ("--red", _BASE["fix"])),
                 ("regra ausente no --red", None, "bad", ("--rule", "regra")),
                 ("regra mudou depois do --red", changed, "rule", ("--rule", "regra")),
                 ("falha no HEAD", {"src/a/preco.py": BAD, RULE_FILE: RULE}, "rule", ("HEAD",)))
        messages = {}
        for label, files, red, names in cases:
            if files:
                commit(self.root, f"fix(a): {label}\n\nRefs: {A}", files)
            with self.subTest(label), self.nothing_written(label):
                out = self.cli("guard", A, "ACH-01", *self.WITH, *self.LINT, "--red", _BASE[red])
                messages[label] = re.sub(r"\b[0-9a-f]{7,40}\b", "", self.assert_refused(out, label, *names))
        self.assertEqual(len(set(messages.values())), len(cases), f"cada recusa deveria dizer o seu motivo: {messages}")
        self.assert_no_worktree_left()

    def use_subfolder(self, rule=None, fix=None) -> dict:
        """Passa o teste para um projeto em `app/` de um repositório maior, com a mesma história do projeto base.
        `rule` e `fix` = arquivos a mais nos dois últimos commits. Devolve o SHA de cada commit."""
        mono, specs = self.tmp / "mono", self.root / "docs"
        self.root = mono / "app"
        self.p = Copy(self.root)
        shutil.copytree(specs, self.root / "docs")
        git(mono, "init", "-q", "-b", "main")
        git(mono, "config", "user.email", "t@t")
        git(mono, "config", "user.name", "t")
        self.configure("policy: warn", test=LINT, test_paths="app/tests/**")
        commit(mono, "docs: specs")
        git(mono, "checkout", "-qb", "work")
        tags = "\n".join(f"# {A}:{t}" for t in ("UT-01", "UT-02", "IT-01", "E2E-01")) + "\n"
        shas = {}
        for key, message, files in (("red", "test(a): red", {"app/tests/a/test_a.py": tags}),
                                    ("bad", "feat(a): preço", {"app/src/a/preco.py": BAD}),
                                    ("rule", "test(a): regra", {f"app/{RULE_FILE}": RULE, **(rule or {})}),
                                    ("fix", "fix(a): preço", {"app/src/a/preco.py": GOOD, **(fix or {})})):
            commit(mono, f"{message}\n\nRefs: {A}", files)
            shas[key] = sha(mono)
        return shas

    def test_run_in_a_project_inside_a_subfolder(self):
        """SPEC-0131:UT-04 — projeto em `app/`: o comando roda em `app/` do checkout limpo, não na raiz do repositório."""
        shas = self.use_subfolder()
        self.found()
        args = ("guard", A, "ACH-01", *self.WITH, "--run", "lint", "--rule", f"app/{RULE_FILE}", "--red", shas["rule"])
        out = self.cli(*args)
        self.assertEqual(out.returncode, 0, f"regra e correção certas em app/: a prova deveria passar\n{message_of(out)}")
        self.assertIn(f"lint: {shas['rule']} exit 1 → {sha(self.root)} exit 0", self.row(A)["Prova"])

        code = self.tmp / "codigo"
        git(self.root, "worktree", "add", "-q", "--detach", str(code), shas["fix"])
        git(self.root, "reset", "-q", "--hard", shas["bad"])
        for folder in (code, code / "app"):
            with self.subTest(f"--cwd {folder.relative_to(self.tmp)}"):
                self.finding(A)
                ach = self.rows(A)[-1]["ID"]
                out = self.cli("guard", A, ach, *args[3:], "--cwd", str(folder))
                self.assertEqual(out.returncode, 0, f"a prova na outra worktree deveria passar\n{message_of(out)}")
                self.assertIn(f"lint: {shas['rule']} exit 1 → {shas['fix']} exit 0", self.row(A, ach)["Prova"])
        self.assert_no_worktree_left(expected=2)

    def test_g1_at_a_commit_runs_in_the_project_folder(self):
        """SPEC-0131:UT-04 — `gate G1 --at` usa o mesmo checkout temporário: o vermelho é o do teste do projeto."""
        shas = self.use_subfolder()
        out = self.cli("gate", A, "G1", "--run", "--at", shas["rule"])
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue(lines_with(self.text(A), "| G1 ", "exit 1", "use Preco.positivo()"),
                        f"o teste deveria falhar pela regra, rodando em app/, e não por falta do arquivo\n{out.stdout}")

    def test_run_ignores_a_same_name_script_at_the_repository_root(self):
        """SPEC-0131:UT-05 — a raiz tem um script de mesmo caminho que pega o erro dela; o de `app/` não pega nada."""
        shas = self.use_subfolder(rule={f"app/{RULE_FILE}": "print('ok')\n", RULE_FILE: RULE, "src/a/preco.py": BAD},
                                  fix={"src/a/preco.py": GOOD})
        self.found()
        with self.nothing_written("script errado"):
            out = self.cli("guard", A, "ACH-01", *self.WITH, "--run", "lint", "--rule", f"app/{RULE_FILE}",
                           "--red", shas["rule"])
            self.assert_refused(out, "a regra de app/ não pega o erro", "--red", shas["rule"])

    def exit_only_on_error(self, code) -> str:
        """Comando que sai com `code` enquanto o erro existe e com 0 depois da correção."""
        return self.script(f"sai{code}.py", "bad = 'ERRO' in Path('src/a/preco.py').read_text(encoding='utf-8')\n"
                                            f"sys.exit({code} if bad else 0)\n")

    def assert_lint_refused(self, label, command, *names):
        """`guard --run` com `command` no lint, da regra (vermelho) ao HEAD: recusa e não escreve."""
        self.configure("policy: warn", lint=command)
        self.save_records()
        with self.subTest(label), self.nothing_written(label):
            out = self.cli("guard", A, "ACH-01", *self.WITH, *self.LINT, "--red", _BASE["rule"])
            self.assert_refused(out, label, *names)

    def test_run_refuses_a_command_that_did_not_run(self):
        """SPEC-0131:UT-05 — tempo esgotado (124), sem permissão (126) e não encontrado (127) não provam a regra."""
        self.finding(A)
        for code in (124, 126, 127):
            self.assert_lint_refused(f"exit {code} no --red", self.exit_only_on_error(code), str(code))

    def test_run_refuses_a_command_killed_by_a_signal(self):
        """SPEC-0131:UT-20 — exit 128 ou maior no --red é comando morto (memória, falha do programa), não a regra."""
        self.finding(A)
        for code in (128, 130, 137, 139):
            self.assert_lint_refused(f"exit {code} no --red", self.exit_only_on_error(code), str(code), "sinal")
        if os.name != "nt":  # morte de verdade: conforme o shell, chega como 137 ou como -9
            killed = self.script("morre.py", "import os\nif 'ERRO' in Path('src/a/preco.py').read_text(encoding='utf-8'):\n"
                                             "    os.kill(os.getpid(), 9)\n")
            self.assert_lint_refused("SIGKILL no --red", killed, "137", "-9", "sinal")
        self.assert_no_worktree_left()

    def test_run_refuses_a_command_that_only_passes_in_this_folder(self):
        """SPEC-0131:UT-18 — o HEAD também roda num checkout limpo: arquivo fora do git não entra na prova."""
        self.finding(A)
        commit(self.root, f"chore: ignora o arquivo local\n\nRefs: {A}", {".gitignore": "ignorado.txt\n"})
        for name in ("ignorado.txt", "sem-versao.txt"):
            command = self.script(f"pede-{name}.py", "bad = 'ERRO' in Path('src/a/preco.py').read_text(encoding='utf-8')\n"
                                  f"missing = not Path({name!r}).exists()\n"
                                  f"print('preço negativo' if bad else 'falta {name}' if missing else 'ok')\n"
                                  "sys.exit(int(bad or missing))\n")
            self.configure("policy: warn", lint=command)
            self.save_records()
            local = self.root / name
            local.write_text("só nesta máquina\n", encoding="utf-8")
            here = subprocess.run(command, shell=True, cwd=self.root, check=False, capture_output=True, text=True)
            self.assertEqual(here.returncode, 0, "preparo do teste: nesta pasta o comando passa")
            with self.subTest(name), self.nothing_written(name):
                out = self.cli("guard", A, "ACH-01", *self.WITH, *self.LINT, "--red", _BASE["rule"])
                message = self.assert_refused(out, f"HEAD que só passa com {name}", "HEAD", sha(self.root))
                self.assertIn(f"falta {name}", message, "a recusa deveria mostrar a saída do comando no checkout limpo")
                self.assertIn("--proof", message, "a recusa deveria sugerir --proof")
            self.assertTrue(local.exists(), f"a prova não pode apagar {name} da pasta da pessoa")
            local.unlink()
        self.assert_no_worktree_left()

    def test_run_refuses_a_red_commit_from_another_line(self):
        """SPEC-0131:UT-19 — mesma regra e falha de verdade, mas numa branch que o HEAD não contém."""
        self.found()
        git(self.root, "checkout", "-q", "-b", "lado", _BASE["bad"])
        commit(self.root, f"test(a): a mesma regra em outra branch\n\nRefs: {A}", {RULE_FILE: RULE})
        side = sha(self.root)
        git(self.root, "checkout", "-q", "work")
        with self.nothing_written("--red de outra linha"):
            out = self.cli("guard", A, "ACH-01", *self.WITH, *self.LINT, "--red", side)
            self.assert_refused(out, "--red que não é ancestral do HEAD", "ancestral")
        self.assert_no_worktree_left()

    def test_run_refuses_head_as_the_red_commit(self):
        """SPEC-0131:UT-05 — um comando instável falha e depois passa no mesmo commit: isso não prova nada."""
        self.finding(A)
        state = self.tmp / "ja-rodou"
        self.configure("policy: warn", lint=self.script("instavel.py", f"state = Path({str(state)!r})\n"
                                                        "first = not state.exists()\nstate.touch()\nsys.exit(int(first))\n"))
        self.save_records()
        for red in ("HEAD", sha(self.root)):
            state.unlink(missing_ok=True)
            with self.subTest(red), self.nothing_written("--red igual ao HEAD"):
                out = self.cli("guard", A, "ACH-01", *self.WITH, *self.LINT, "--red", red)
                self.assert_refused(out, "--red igual ao HEAD", "HEAD")

    def test_run_refuses_a_key_that_is_not_a_check(self):
        """SPEC-0131:UT-06 — deploy e smoke têm comando no sdd-config, mas não verificam código."""
        self.finding(A)
        self.configure("policy: warn", smoke_test=LINT, deploy_production=LINT)
        self.save_records()
        for key in ("smoke_test", "deploy_production"):
            with self.subTest(key), self.nothing_written(key):
                out = self.cli("guard", A, "ACH-01", *self.WITH, "--run", key, "--red", _BASE["rule"], "--rule", RULE_FILE)
                self.assert_refused(out, f"--run {key}", "--run", key)

    def test_run_refuses_another_repository(self):
        """SPEC-0131:UT-06 — a prova de outro repositório não vale, mesmo com regra, falha e correção lá."""
        self.found()
        other = self.tmp / "outro"
        other.mkdir()
        git(other, "init", "-q", "-b", "main")
        git(other, "config", "user.email", "t@t")
        git(other, "config", "user.name", "t")
        commit(other, "test: regra", {RULE_FILE: RULE, "src/a/preco.py": BAD, "outro.txt": "outro projeto\n"})
        red = sha(other)
        commit(other, "fix: preço", {"src/a/preco.py": GOOD})
        with self.nothing_written("--cwd em outro repositório"):
            out = self.cli("guard", A, "ACH-01", *self.WITH, *self.LINT, "--red", red, "--cwd", str(other))
            self.assert_refused(out, "--cwd em outro repositório", "--cwd", "repositório")

    def test_cwd_only_makes_sense_with_run(self):
        """SPEC-0131:UT-06 — `--cwd` sem `--run` é recusado, como `--red` e `--rule`."""
        self.found(commit_records=False)
        for extra in (("--cwd", str(self.root)), ("--red", _BASE["rule"]), ("--rule", RULE_FILE)):
            for target in ((*self.WITH, "--proof", "não compila"), ("--none", "código removido", "--accepted-by", "Fulana")):
                with self.subTest(f"{extra[0]} com {target[-2]}"), self.nothing_written(extra[0]):
                    out = self.cli("guard", A, "ACH-01", *target, *extra)
                    self.assert_refused(out, f"{extra[0]} sem --run", extra[0])

    def test_table_without_a_column_is_refused(self):
        """SPEC-0131:UT-16 — tabela editada à mão, sem uma coluna: o `guard` diz qual falta."""
        self.found(commit_records=False)
        original = self.text(A)
        for column in ("Destino", "Prova", "Revisar em"):
            start, end = self.section(A)
            lines, skip = original.split("\n"), COLUMNS.index(column)
            for i in range(start, end):
                if lines[i].startswith("|"):
                    cells = CELL_RE.split(lines[i].strip()[1:-1])
                    lines[i] = "|" + "|".join(cells[:skip] + cells[skip + 1:]) + "|"
            self.p.path(A).write_text("\n".join(lines), encoding="utf-8")
            with self.subTest(column), self.nothing_written(f"sem {column}"):
                out = self.cli("guard", A, "ACH-01", "--with", "api:Preco.positivo", "--proof", "não compila")
                self.assert_refused(out, f"tabela sem a coluna {column}", column)
            self.p.path(A).write_text(original, encoding="utf-8")

    def test_marker_is_read_back_as_it_was_written(self):
        """SPEC-0131:UT-07 — o escape de `{{` e `|` é só do arquivo: quem lê o registro recebe o texto original."""
        self.found(commit_records=False)
        target = "lint:sem-{{modelo}}|{{{x}}}"
        self.guard(A, "ACH-01", "--with", target, "--proof", "falhou")
        self.assertEqual(self.cli("validate", A).returncode, 0, "a spec com o texto escapado continua válida")
        data = json.loads(self.ok("guardrails", "--json").stdout)
        self.assertEqual(data["classes"][0]["findings"][0]["guard"], target)

    def test_run_and_proof_together_are_refused(self):
        """SPEC-0131:UT-07 — a prova é da ferramenta ou manual, nunca as duas."""
        self.found()
        with self.nothing_written("--run com --proof"):
            out = self.cli("guard", A, "ACH-01", *self.WITH, *self.LINT, "--red", _BASE["rule"], "--proof", "falhou")
            self.assert_refused(out, "--run com --proof", "--proof")

    def test_marker_in_the_guard_does_not_break_the_spec(self):
        """SPEC-0131:UT-07 — `{{x}}` na prova ou na referência."""
        self.found(commit_records=False)
        for option, word, args in (("--proof", "preco", ("--with", "api:Preco", "--proof", "falha com {{preco}}")),
                                   ("--with", "modelo", ("--with", "lint:sem-{{modelo}}", "--proof", "falhou"))):
            with self.subTest(option):
                self.assert_valid_or_refused(A, word, option, "guard", A, "ACH-01", *args)

    def test_marker_in_the_accepted_reason_does_not_break_the_spec(self):
        """SPEC-0131:UT-08 — `{{x}}` no motivo ou no nome."""
        self.found(commit_records=False)
        for option, word, args in (("--none", "tela", ("--none", "a {{tela}} vai sair", "--accepted-by", "Fulana")),
                                   ("--accepted-by", "nome", ("--none", "código vai sair", "--accepted-by", "{{nome}}"))):
            with self.subTest(option):
                self.assert_valid_or_refused(A, word, option, "guard", A, "ACH-01", *args)

    def test_run_refuses_unknown_key_or_commit_and_missing_options(self):
        """SPEC-0131:UT-06 — só chaves de comando do sdd-config (nunca um comando livre), com --red e --rule."""
        self.found()
        marker = self.tmp / "rodou"
        free = shlex.join([sys.executable, "-c", f"open({str(marker)!r}, 'w').close()"])
        both = ("--red", _BASE["rule"], "--rule", RULE_FILE)
        cases = {
            "chave sem comando": (("--run", "security_scan", *both), ("security_scan",)),
            "comando livre": (("--run", free, *both), ("--run", "chave")),
            "commit que não existe": ((*self.LINT, "--red", "deadbeef"), ("deadbeef",)),
            "sem --red": (self.LINT, ("--red",)),
            "sem --rule": (("--run", "lint", "--red", _BASE["rule"]), ("--rule",)),
        }
        for label, (args, names) in cases.items():
            with self.subTest(label), self.nothing_written(label):
                self.assert_refused(self.cli("guard", A, "ACH-01", *self.WITH, *args), label, *names)
        self.assertFalse(marker.exists(), "`guard --run` não pode executar um comando que não está no sdd-config")

    def test_run_refuses_uncommitted_changes(self):
        """SPEC-0131:UT-06 — a prova aponta commits: árvore suja é recusada, e o mesmo comando passa com ela limpa."""
        self.found()
        args = ("guard", A, "ACH-01", *self.WITH, *self.LINT, "--red", _BASE["rule"])
        (self.root / "src/a/preco.py").write_text(GOOD + "outro = 2\n", encoding="utf-8")
        with self.nothing_written("árvore suja"):
            self.assert_refused(self.cli(*args), "árvore suja", "commit", "suja")
        git(self.root, "checkout", "-q", "--", "src/a/preco.py")
        self.ok(*args)

    def test_manual_proof_is_marked(self):
        """SPEC-0131:UT-07"""
        self.found(commit_records=False)
        self.guard(A, "ACH-01", "--with", "api:Preco.positivo", "--proof", "não compila com valor negativo")
        row = self.row(A)
        self.assertIn("api:Preco.positivo", row["Destino"], "falta o destino na linha do achado")
        self.assertIn("não compila com valor negativo", row["Prova"], "falta o texto da prova")
        self.assertIn("(manual)", row["Prova"], "a prova em texto livre deveria levar a marca (manual)")
        self.assert_review_in(row, 180)

    def test_second_guard_replaces_the_first(self):
        """SPEC-0131:UT-07 — troca destino, prova e data, por exemplo quando a revisão venceu."""
        self.found(commit_records=False)
        self.finding(A, cls="sem-estoque")
        self.guard(A, "ACH-01", "--with", "api:Preco.positivo", "--proof", "prova antiga")
        self.edit_row(A, "ACH-01", f"| {self.row(A)['Revisar em']} |", "| 2026-01-01 |")
        other = self.row(A, "ACH-02")
        self.guard(A, "ACH-01", "--with", "tipo:Preco", "--proof", "prova nova")
        row = self.row(A)
        self.assertIn("tipo:Preco", row["Destino"], "o segundo guard deveria trocar o destino")
        self.assertIn("prova nova", row["Prova"], "o segundo guard deveria trocar a prova")
        for old in ("api:Preco.positivo", "prova antiga"):
            self.assertNotIn(old, " ".join(row.values()), "o destino anterior fica no git, não na linha")
        self.assert_review_in(row, 180)
        self.assertEqual(self.row(A, "ACH-02"), other, "os outros achados não podem mudar")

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
        self.assert_review_in(self.row(A), 180)
        text = " ".join(self.row(A).values())
        for value, what in (("código removido na próxima entrega", "o motivo"), ("Fulana", "o nome de quem aceitou")):
            self.assertIn(value, text, f"a linha do achado deveria guardar {what}")
        self.assertFalse(self.pending(A), "motivo aceito por uma pessoa é um destino: o achado não é mais cobrado")

    def test_spec_as_destination(self):
        """SPEC-0131:UT-09 — spec que existe dispensa prova; spec que não existe é recusada."""
        self.found(commit_records=False)
        with self.nothing_written("spec que não existe"):
            self.assert_refused(self.cli("guard", A, "ACH-01", "--with", "spec:SPEC-9999"), "spec que não existe", "SPEC-9999")
        with self.nothing_written("a própria spec"):
            self.assert_refused(self.cli("guard", A, "ACH-01", "--with", f"spec:{A}"), "a própria spec", A)
        self.guard(A, "ACH-01", "--with", f"spec:{B}")
        self.assertIn(f"spec:{B}", self.row(A)["Destino"], "falta a spec de destino na linha do achado")
        self.assertEqual(self.row(A)["Revisar em"], "—", "destino `spec:` não tem data de revisão")
        self.assertFalse(self.pending(A), "achado que virou spec não é mais cobrado")


class PolicyTest(FindingsTest):
    BY_HAND = (("--manual", "--evidence", "revisão feita em reunião"), ("--na", "revisão independente dispensada pelo time"))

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

    def test_g4_by_hand_is_charged_under_fail(self):
        """SPEC-0131:UT-10 — `--manual` e `--na` não passam por cima do achado pendente."""
        self.configure("policy: fail")
        self.finding(A)
        for args in self.BY_HAND:
            with self.subTest(args[0]), self.nothing_written(f"G4 {args[0]}"):
                self.assert_refused(self.cli("gate", A, "G4", *args), f"G4 {args[0]} com achado pendente", "ACH-01")

    def test_g4_by_hand_only_warns_under_warn(self):
        """SPEC-0131:UT-11 — `--manual` e `--na` com `policy: warn`: grava e avisa."""
        self.configure("policy: warn")
        self.finding(A)
        for args, status in zip(self.BY_HAND, ("PASS", "N/A")):
            with self.subTest(args[0]):
                out = self.ok("gate", A, "G4", *args)
                self.assertIn("ACH-01", out.stdout + out.stderr, f"G4 {args[0]} deveria avisar do ACH-01")
                self.assertTrue(lines_with(self.text(A), "| G4 ", f"| {status} |"), f"o G4 deveria ficar {status}")

    def test_inconsistent_rows_are_errors(self):
        """SPEC-0131:UT-11 — a tabela é validada: ID repetido, destino sem prova e falta de proteção sem quem aceitou."""
        def errors():
            return lines_with(self.cli("validate", A).stdout, "ERROR", A, "ACH-01")
        self.configure("policy: warn")
        self.finding(A)
        self.finding(A, cls="sem-estoque")
        for label, args in (("destino sem prova", ("--with", "api:Preco.positivo", "--proof", "não compila")),
                            ("sem quem aceitou", ("--none", "código vai sair", "--accepted-by", "Fulana"))):
            with self.subTest(label):
                self.guard(A, "ACH-01", *args)
                self.assertFalse(errors(), f"{label}: a linha escrita pela ferramenta é válida")
                self.edit_row(A, "ACH-01", f"| {self.row(A)['Prova']} |", "|  |")
                self.assertTrue(errors(), f"{label}: o validate deveria acusar o ACH-01")
        self.guard(A, "ACH-01", "--with", f"spec:{B}")
        self.assertFalse(errors())
        self.edit_row(A, "ACH-02", "| ACH-02 |", "| ACH-01 |")
        self.assertTrue(errors(), "ID repetido: o validate deveria acusar o ACH-01")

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
        """SPEC-0131:UT-14 — só em spec aberta e com política diferente de `off`; some quando o achado é registrado."""
        def warnings():
            return [line for line in lines_with(self.cli("validate", A).stdout, "WARN", A, "G4")
                    if re.search(r"achado|finding", line, re.IGNORECASE)]
        self.configure("policy: fail")
        self.ok("gate", A, "G2", "--fail", "suíte vermelha")
        self.assertFalse(warnings(), "só a reprovação do G4 pede registro de achado")
        self.ok("gate", A, "G4", "--fail", "CHANGES_REQUESTED: aceita preço negativo")
        for status, config, expected in (("approved", "policy: fail", True), ("implemented", "policy: fail", False),
                                         ("in-progress", "policy: off", False), ("in-progress", "", True),
                                         ("in-progress", "policy: fail", True)):
            with self.subTest(f"{status}, {config or 'sem a chave'}"):
                self.set_line(A, r"^status: .*$", f"status: {status}")
                self.configure(config)
                self.assertEqual(bool(warnings()), expected, "G4 reprovado sem nenhum achado: o validate deveria "
                                 + ("avisar" if expected else "ficar em silêncio"))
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
                 ("review_days: nunca", "review_days"), ("review_days: -1", "review_days"),
                 ("politica: fail", "politica"), ("policy: fail\nrepeat_treshold: 3", "repeat_treshold"))
        for config, key in cases:
            with self.subTest(config):
                self.configure(config)
                out = self.cli("validate")
                errors = lines_with(out.stdout, "ERROR")
                self.assertEqual(out.returncode, 1, f"{config}: o validate deveria reprovar\n{out.stdout}")
                # \b separa `policy` de `h1_policy`: o `_` conta como letra.
                self.assertTrue(any(re.search(rf"\b{key}\b", line) for line in errors),
                                f"{config}: falta um ERROR que cite {key}; erros: {errors}")

    def test_invalid_config_blocks_g4_and_pr_check(self):
        """SPEC-0131:UT-16 — política escrita errada não pode virar `warn` em silêncio."""
        self.configure("policy: fial")
        self.g4_row_pass()
        for name, out in (("pr-check", self.pr_check()), ("G4", self.g4("--allow-dirty"))):
            with self.subTest(name):
                self.assertEqual(out.returncode, 1, f"{name} com configuração inválida deveria reprovar\n{out.stdout}")
                self.assertTrue(any(re.search(r"\bpolicy\b", line) for line in lines_with(out.stdout, "FAIL")),
                                f"{name} deveria citar a chave policy\n{out.stdout}")

    def test_valid_config_is_accepted(self):
        """SPEC-0131:UT-16 — os valores do contrato, com 0 nos dois números, são válidos (passa antes da mudança)."""
        for policy in ("off", "warn", "fail"):
            with self.subTest(policy):
                self.configure(f"policy: {policy}\nseverities: [blocker]\nrepeat_threshold: 0\nreview_days: 0")
                out = self.cli("validate")
                self.assertEqual(out.returncode, 0, f"configuração válida reprovada\n{out.stdout}{out.stderr}")


class GuardrailsTest(FindingsTest):
    def as_json(self, *args):
        data = json.loads(self.ok("guardrails", *args, "--json").stdout)
        return {c["class"]: c for c in data["classes"]}

    def test_lists_classes_destinations_and_overdue_reviews(self):
        """SPEC-0131:UT-13 — três specs: uma classe em todas, outra vencida e outra em dia."""
        self.finding(A)
        self.guard(A, "ACH-01", "--with", f"spec:{B}")
        self.finding(B, severity="minor")
        self.finding(C, severity="minor")
        review = {}
        for sid, cls, ref in ((A, "cupom-vencido", "teste:tests/cupom.py"), (B, "sem-estoque", "tipo:Estoque")):
            self.finding(sid, cls=cls, origin="production")
            self.guard(sid, "ACH-02", "--with", ref, "--proof", "falhou antes")
            review[cls] = self.row(sid, "ACH-02")["Revisar em"]
        self.edit_row(A, "ACH-02", f"| {review['cupom-vencido']} |", "| 2026-01-01 |")

        with self.nothing_written("guardrails só lê"):
            text, due = self.ok("guardrails").stdout, self.ok("guardrails", "--due").stdout
            data, due_data = self.as_json(), self.as_json("--due")

        for name in (CLASS, "cupom-vencido", "sem-estoque", f"spec:{B}", "teste:tests/cupom.py", "tipo:Estoque"):
            self.assertIn(name, text, "`guardrails` deveria listar todas as classes e os destinos")
        self.assertTrue([line for line in lines_with(text, CLASS) if has_count(line, 3)],
                        f"`guardrails` deveria mostrar que {CLASS} apareceu 3 vezes\n{text}")
        self.assertEqual({name: c["count"] for name, c in data.items()}, {CLASS: 3, "cupom-vencido": 1, "sem-estoque": 1})
        found = {(f["spec"], f["id"]): (f["severity"], f["guard"] or None, f["due"])
                 for c in data.values() for f in c["findings"]}
        self.assertEqual(found, {(A, "ACH-01"): ("major", f"spec:{B}", False), (B, "ACH-01"): ("minor", None, False),
                                 (C, "ACH-01"): ("minor", None, False),
                                 (A, "ACH-02"): ("major", "teste:tests/cupom.py", True),
                                 (B, "ACH-02"): ("major", "tipo:Estoque", False)}, "achados do --json fora do contrato")
        dates = {name: data[name]["findings"][0]["review_at"] for name in ("cupom-vencido", "sem-estoque")}
        self.assertEqual(dates, {"cupom-vencido": "2026-01-01", "sem-estoque": review["sem-estoque"]})

        self.assertIn("cupom-vencido", due, "--due: falta a proteção com a revisão vencida")
        for name in (CLASS, "sem-estoque"):
            self.assertNotIn(name, due, f"--due: {name} não tem revisão vencida")
        self.assertEqual({name: [f["id"] for f in c["findings"]] for name, c in due_data.items()},
                         {"cupom-vencido": ["ACH-02"]}, "--due --json: só as revisões vencidas")

    def test_review_is_due_on_its_day(self):
        """SPEC-0131:UT-13 — a revisão marcada para hoje já aparece em `--due`."""
        self.finding(A)
        self.guard(A, "ACH-01", "--with", "api:Preco.positivo", "--proof", "não compila")
        for days, due in ((0, True), (2, False)):
            with self.subTest(f"daqui a {days} dias"):
                date = (dt.date.today() + dt.timedelta(days=days)).isoformat()
                self.edit_row(A, "ACH-01", f"| {self.row(A)['Revisar em']} |", f"| {date} |")
                self.assertEqual(CLASS in self.ok("guardrails", "--due").stdout, due)
                self.assertEqual(self.as_json()[CLASS]["findings"][0]["due"], due)

    def test_project_without_findings(self):
        """SPEC-0131:UT-13 — sem achados, a lista sai vazia e com 0."""
        self.ok("guardrails")
        self.assertEqual(json.loads(self.ok("guardrails", "--json").stdout), {"classes": []})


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
        commit(self.root, f"test(a): regra do preço negativo\n\nRefs: {A}", {RULE_FILE: RULE})
        rule = sha(self.root)
        commit(self.root, f"fix(a): preço positivo\n\nRefs: {A}", {"src/a/preco.py": GOOD})
        head = sha(self.root)
        self.guard(A, "ACH-01", "--with", "lint:preco-nao-negativo", "--run", "lint", "--red", rule,
                   "--rule", RULE_FILE)
        self.assertIn(f"lint: {rule} exit 1 → {head} exit 0 (regra: {RULE_FILE})", self.row(A)["Prova"],
                      "falta a prova gerada pela ferramenta")
        self.assert_no_worktree_left()

        self.save_records()
        out = self.g4()
        self.assertEqual(out.returncode, 0, f"com a proteção provada, o G4 deveria passar\n{out.stdout}{out.stderr}")
        self.save_records()
        out = self.pr_check()
        self.assertEqual(out.returncode, 0, f"com a proteção provada, o pr-check deveria passar\n{out.stdout}{out.stderr}")

    def test_checkout_hook_does_not_touch_the_proof(self):
        """SPEC-0131:IT-01 — `post-checkout` que falha ou muda um arquivo não impede, não altera e não deixa registro."""
        self.finding(A)
        self.save_records()
        hook = self.root / ".git/hooks/post-checkout"
        hook.parent.mkdir(exist_ok=True)
        for label, body in (("falha", "exit 1"), ("muda um arquivo", f"echo '{BAD.strip()}' > src/a/preco.py")):
            hook.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
            hook.chmod(0o755)
            with self.subTest(label):
                out = self.cli(*self.good_guard)
                self.assert_no_worktree_left()
                self.assertEqual(out.returncode, 0, f"hook que {label}: a prova deveria passar\n{message_of(out)}")
                self.assertIn(f"lint: {_BASE['rule']} exit 1 → {sha(self.root)} exit 0", self.row(A)["Prova"])
            hook.unlink()
            git(self.root, "checkout", "-q", "--", "docs")
            git(self.root, "worktree", "prune")  # um caso não pode reprovar o outro


@unittest.skipIf(os.name == "nt", "SIGTERM não chega ao processo no Windows")
class InterruptionTest(FindingsTest):
    # Todo processo de mentira sai sozinho: quando a pasta do teste some ou em 30 s.
    LOOP = "end = time.monotonic() + 30\nwhile here.exists() and time.monotonic() < end:\n"

    def setUp(self):
        super().setUp()
        self.temp = self.tmp / "temporarios"
        self.temp.mkdir()
        self.finding(A)

    def interrupt(self, ready: Path, **env) -> int:
        """Roda `guard --run`, espera o arquivo `ready` e manda SIGTERM só para a ferramenta. Devolve o exit."""
        self.save_records()
        process = subprocess.Popen([sys.executable, str(SCRIPT), *self.good_guard], cwd=self.root, text=True,
                                   env=dict(os.environ, **self.env, TMPDIR=str(self.temp), **env),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            end = time.monotonic() + 30
            while not ready.exists() and process.poll() is None and time.monotonic() < end:
                time.sleep(0.02)
            self.assertTrue(ready.exists(), "preparo do teste: a prova não chegou ao ponto da interrupção")
            process.send_signal(signal.SIGTERM)
            process.communicate(timeout=30)
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
        return process.returncode

    def assert_nothing_left(self):
        self.assert_no_worktree_left()
        self.assertEqual([f.name for f in self.temp.iterdir()], [], "a pasta temporária da prova deveria ser removida")

    def test_interrupted_proof_leaves_nothing_behind(self):
        """SPEC-0131:IT-01 — SIGTERM com o comando rodando no --red: sem worktree temporária e sem nada escrito."""
        ready = self.tmp / "rodando"
        self.configure("policy: warn", lint=self.script("espera.py", f"here = Path({str(ready)!r})\nhere.touch()\n"
                                                        + self.LOOP + "    time.sleep(0.05)\nsys.exit(1)\n"))
        with self.nothing_written("guard interrompido"):
            self.assertNotEqual(self.interrupt(ready), 0, "guard interrompido não pode sair com sucesso")
        self.assert_nothing_left()

    def test_interrupted_cleanup_still_finishes(self):
        """SPEC-0131:IT-01 — SIGTERM enquanto o git remove a worktree temporária: a limpeza termina assim mesmo."""
        ready, folder = self.tmp / "limpando", self.tmp / "bin"
        folder.mkdir()
        fake = folder / "git"  # só atrasa a primeira limpeza; o resto vai direto para o git de verdade
        fake.write_text(f"#!/bin/sh\ncase \"$*\" in *'worktree remove'*|*'worktree prune'*)\n"
                        f"  if [ ! -e {shlex.quote(str(ready))} ]; then touch {shlex.quote(str(ready))}; sleep 1; fi;;\nesac\n"
                        f"exec {shlex.quote(shutil.which('git'))} \"$@\"\n", encoding="utf-8")
        fake.chmod(0o755)
        self.interrupt(ready, PATH=f"{folder}{os.pathsep}{os.environ['PATH']}")
        self.assert_nothing_left()

    def test_interruption_stops_the_whole_command(self):
        """SPEC-0131:IT-01 — os filhos do comando também param: primeiro o pedido (SIGTERM), depois do prazo, à força."""
        ready, asked, beats = self.tmp / "rodando", self.tmp / "pediu", [self.tmp / "educado", self.tmp / "teimoso"]
        child = self.script("filho.py", "import signal\nhere, stubborn = Path(sys.argv[1]), sys.argv[2] == '1'\n"
                            f"def leave(*_):\n    Path({str(asked)!r}).touch()\n    sys.exit(0)\n"
                            "signal.signal(signal.SIGTERM, signal.SIG_IGN if stubborn else leave)\n"
                            "here.touch()\n" + self.LOOP
                            + "    with here.open('a') as f:\n        f.write('.')\n    time.sleep(0.05)\n")
        self.configure("policy: warn", lint=self.script(
            "pai.py", f"import subprocess\nbeats = {[str(b) for b in beats]!r}\nchild = {shlex.split(child)!r}\n"
            "children = [subprocess.Popen([*child, b, str(n)]) for n, b in enumerate(beats)]\n"
            "while not all(Path(b).exists() for b in beats):\n    time.sleep(0.02)\n"
            f"Path({str(ready)!r}).touch()\nfor c in children:\n    c.wait()\nsys.exit(1)\n"))
        self.assertNotEqual(self.interrupt(ready), 0, "guard interrompido não pode sair com sucesso")
        sizes = [b.stat().st_size for b in beats]
        time.sleep(0.3)
        alive = [b.name for b, size in zip(beats, sizes) if b.stat().st_size != size]
        self.assertEqual(alive, [], "processos do comando continuaram rodando depois da interrupção")
        self.assertTrue(asked.exists(), "o comando deveria receber SIGTERM antes de ser encerrado à força")
        self.assert_nothing_left()


if __name__ == "__main__":
    unittest.main()
