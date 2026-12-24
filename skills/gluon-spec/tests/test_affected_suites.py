"""Só as suítes afetadas até o G5 (SPEC-0126): `test_suites`, `affected_gates` e `gate --full`.

Run: python3 -m unittest discover -s skills/gluon-spec/tests -p test_affected_suites.py

Tudo é observado pela CLI como processo: código de saída, evidência gravada na linha do gate e quais comandos rodaram
de fato. Cada comando dos projetos de teste escreve o próprio nome num arquivo fora do repositório (`ran()`), então
"rodou só essa suíte, uma vez" é conferido pela execução, não só pelo texto da evidência.

Projetos: repositório git temporário por teste. A spec aprovada já está na `main`, e a branch `work` só tem os arquivos
que o teste altera; assim o diff desde o merge-base é exatamente o que o teste escreveu.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
from test_spec_graph import SCRIPT, Project, git

GATE_PENDING_RE = r"\| ({gate} [^|]*)\| PENDING \| \| \|"
SID = "SPEC-0001"

RUNNER = """import sys
name, code, log = sys.argv[1], int(sys.argv[2]), sys.argv[3]
with open(log, "a", encoding="utf-8") as f:
    f.write(name + "\\n")
print("OK" if code == 0 else "FAILED")
sys.exit(code)
"""


def suites_yaml(suites) -> str:
    """Bloco `test_suites` no formato do contrato; `suites` = [(nome, caminhos, comando)]."""
    lines = ["test_suites:"]
    for name, paths, command in suites:
        lines += [f"  {name}:", f"    paths: {json.dumps(paths)}", f"    run: {json.dumps(command)}"]
    return "\n".join(lines) + "\n"


class SuitesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.env = {"SDD_CONFIG_HOME": str(self.tmp / "user"), "PYTHONDONTWRITEBYTECODE": "1"}
        self.log = self.tmp / "ran.log"
        self.runner = self.tmp / "runner.py"
        self.runner.write_text(RUNNER, encoding="utf-8")
        self.count = 0

    def cmd(self, name, code=0) -> str:
        """Comando que registra `name`, imprime OK ou FAILED e sai com `code`."""
        return shlex.join([sys.executable, str(self.runner), name, str(code), str(self.log)])

    def ran(self):
        """Comandos executados desde a última leitura, na ordem."""
        names = self.log.read_text(encoding="utf-8").split() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return names

    def project(self, config: str, passed=("G0", "G1"), base_files=None) -> Project:
        """Projeto com a spec na main, os gates de `passed` em PASS e a branch `work` ativa."""
        self.count += 1
        root = self.tmp / f"repo{self.count}"
        root.mkdir()
        p = Project(root, config)
        self.cli(p, "new", "--tier", "full", "--title", "Suítes")
        p.fill(SID)
        self.cli(p, "set", SID, "touches=[src/**, tests/**, shared/**, docs/**, scripts/**]")
        spec = p.path(SID)
        text = spec.read_text(encoding="utf-8")
        for gate in passed:
            text, n = re.subn(GATE_PENDING_RE.format(gate=gate), r"| \1| PASS | preparado pelo teste | 2026-01-01 |", text)
            self.assertEqual(n, 1, f"preparo do teste: linha do {gate} não encontrada no Registro de Gates")
        spec.write_text(text, encoding="utf-8")
        self.commit(p, base_files or {}, "docs: spec aprovada", "docs/specs")
        git(root, "checkout", "-qb", "work")
        return p

    def cli(self, p: Project, *args):
        out = p.run(*args, env=self.env)
        self.assertEqual(out.returncode, 0, f"{' '.join(args)}\n{out.stdout}{out.stderr}")
        return out

    def commit(self, p: Project, files, message, *also):
        """Commit só com `files` e `also`: o registro dos gates na spec fica fora, para não entrar no diff avaliado."""
        for name, content in files.items():
            path = p.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        git(p.root, "add", "--", *files, *also)
        git(p.root, "commit", "-qm", message)

    def change(self, p: Project, *paths):
        """Um commit da spec na branch que altera `paths`."""
        self.commit(p, {path: f"mudança em {path}\n" for path in paths}, f"feat: muda\n\nRefs: {SID}")

    def gate(self, p: Project, gate, *extra):
        return p.run("gate", SID, gate, "--run", *extra, env=self.env)

    def row(self, p: Project, gate):
        """(status, evidência) gravados na linha do gate da spec."""
        for line in p.path(SID).read_text(encoding="utf-8").splitlines():
            if line.startswith(f"| {gate} "):
                cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
                return cells[1], cells[2]
        self.fail(f"linha do {gate} não encontrada na spec")

    def assert_gate(self, p, out, gate, status, *evidence):
        got_status, got_evidence = self.row(p, gate)
        detail = f"\nevidência gravada: {got_evidence}\nsaída: {out.stdout}{out.stderr}"
        self.assertEqual(out.returncode, 0 if status == "PASS" else 1, f"{gate} deveria sair como {status}{detail}")
        self.assertEqual(got_status, status, f"{gate} deveria ficar {status} na spec{detail}")
        for text in evidence:
            self.assertIn(text, got_evidence, f"falta na evidência do {gate}: {text!r}{detail}")
        return got_evidence

    def three_suites(self) -> str:
        return f"test: {json.dumps(self.cmd('completa'))}\n" + suites_yaml([
            ("modulo-a", ["src/a/**", "tests/a/**"], self.cmd("modulo-a")),
            ("modulo-b", ["src/b/**", "tests/b/**"], self.cmd("modulo-b")),
            ("modulo-c", ["src/c/**", "tests/c/**"], self.cmd("modulo-c")),
        ])


class SelectionTest(SuitesTest):
    def test_only_the_suite_of_the_changed_module_runs_once(self):
        """SPEC-0126:UT-01 — três arquivos do mesmo módulo: só a suíte dele, uma vez; os outros comandos do G2 seguem."""
        p = self.project(self.three_suites() + f"lint: {json.dumps(self.cmd('lint'))}\n")
        self.change(p, "src/a/x.py", "src/a/sub/y.py", "tests/a/test_x.py")
        out = self.gate(p, "G2")
        ran = self.ran()
        self.assertEqual([n for n in ran if n != "lint"], ["modulo-a"],
                         f"a mudança só toca o modulo-a: o G2 deveria rodar só a suíte dele, uma vez; rodou {ran}")
        self.assertEqual(ran.count("lint"), 1, "a seleção troca só o comando `test`; o lint do G2 continua rodando")
        self.assert_gate(p, out, "G2", "PASS", "suítes afetadas 1/3: modulo-a exit 0 (OK)", "lint exit 0 (OK)")

    def test_file_in_two_suites_runs_both_in_declared_order(self):
        """SPEC-0126:UT-02 — a ordem é a declarada (não a alfabética nem a dos arquivos), sem repetição."""
        p = self.project(f"test: {json.dumps(self.cmd('completa'))}\n" + suites_yaml([
            ("zeta", ["src/z/**", "shared/**"], self.cmd("zeta")),
            ("meio", ["src/m/**"], self.cmd("meio")),
            ("alfa", ["shared/**", "src/a/**"], self.cmd("alfa")),
        ]))
        self.change(p, "shared/comum.py", "src/a/x.py")
        out = self.gate(p, "G2")
        self.assertEqual(self.ran(), ["zeta", "alfa"],
                         "shared/comum.py casa com zeta e alfa: rodam as duas, uma vez cada, na ordem declarada")
        self.assert_gate(p, out, "G2", "PASS", "suítes afetadas 2/3: zeta exit 0 (OK); alfa exit 0 (OK)")

    def test_file_without_suite_runs_everything_and_is_named(self):
        """SPEC-0126:UT-03 — na dúvida roda o `test` completo, e a evidência diz qual arquivo ficou sem suíte."""
        p = self.project(self.three_suites())
        self.change(p, "src/a/x.py", "scripts/x.py")
        out = self.gate(p, "G2")
        self.assertEqual(self.ran(), ["completa"],
                         "scripts/x.py não casa com nenhuma suíte: só o comando `test` completo deveria rodar")
        self.assert_gate(p, out, "G2", "PASS", "suíte completa (scripts/x.py sem suíte): test exit 0 (OK)")

    def test_without_merge_base_runs_everything(self):
        """SPEC-0126:UT-03 — sem ponto em comum com a base não há como saber o que mudou: roda o `test` completo."""
        def unrelated(root):
            git(root, "checkout", "-q", "--orphan", "outra")
            git(root, "commit", "-qm", "chore: outra história")
            git(root, "branch", "-f", "main", "outra")
            git(root, "checkout", "-q", "work")

        cases = {"base com outra história": unrelated, "base inexistente": lambda root: git(root, "branch", "-D", "main")}
        for label, break_base in cases.items():
            with self.subTest(label):
                p = self.project(self.three_suites())
                self.change(p, "src/a/x.py")
                break_base(p.root)
                out = self.gate(p, "G2")
                self.assertEqual(self.ran(), ["completa"],
                                 f"{label}: só o `test` completo deveria rodar\n{out.stdout}{out.stderr}")
                self.assert_gate(p, out, "G2", "PASS", "suíte completa", "test exit 0 (OK)")

    def test_moved_file_counts_in_both_paths(self):
        """SPEC-0126:UT-03 — arquivo movido afeta a suíte de onde saiu e a de onde chegou."""
        p = self.project(self.three_suites(), base_files={"src/a/x.py": "x = 1\n" * 20, "src/b/y.py": "y = 1\n"})
        git(p.root, "mv", "src/a/x.py", "src/b/x.py")
        git(p.root, "commit", "-qm", f"refactor: move\n\nRefs: {SID}")
        out = self.gate(p, "G2")
        self.assertEqual(self.ran(), ["modulo-a", "modulo-b"],
                         "src/a/x.py foi para src/b/x.py: as suítes dos dois módulos deveriam rodar")
        self.assert_gate(p, out, "G2", "PASS", "modulo-a exit 0 (OK)", "modulo-b exit 0 (OK)")

    def docs_config(self) -> str:
        return f"test: {json.dumps(self.cmd('completa'))}\n" + suites_yaml([
            ("modulo-a", ["src/a/**"], self.cmd("modulo-a")),
            ("docs", ["docs/**"], ""),
        ])

    def test_only_suites_without_command_run_everything(self):
        """SPEC-0126:UT-04 — só documentação mudou: o gate não passa sem rodar teste, então roda o `test` completo."""
        p = self.project(self.docs_config())
        self.change(p, "docs/guia.md")
        out = self.gate(p, "G2")
        self.assertEqual(self.ran(), ["completa"], "todas as suítes escolhidas têm run vazio: roda o `test` completo")
        evidence = self.assert_gate(p, out, "G2", "PASS", "test exit 0 (OK)")
        self.assertIn("suíte completa", evidence, "a evidência deveria dizer que rodou a suíte completa")

    def test_suite_without_command_does_not_force_everything(self):
        """SPEC-0126:UT-04 — documentação junto com código: o arquivo de docs tem suíte, roda só a do código."""
        p = self.project(self.docs_config())
        self.change(p, "docs/guia.md", "src/a/x.py")
        out = self.gate(p, "G2")
        self.assertEqual(self.ran(), ["modulo-a"], "docs tem suíte (run vazio): só a suíte do modulo-a deveria rodar")
        self.assert_gate(p, out, "G2", "PASS", "modulo-a exit 0 (OK)")

    def test_failure_names_the_suite_and_the_others_still_run(self):
        """SPEC-0126:UT-05"""
        p = self.project(f"test: {json.dumps(self.cmd('completa'))}\n" + suites_yaml([
            ("modulo-a", ["src/a/**"], self.cmd("modulo-a", 3)),
            ("modulo-b", ["src/b/**"], self.cmd("modulo-b")),
        ]))
        self.change(p, "src/a/x.py", "src/b/x.py")
        out = self.gate(p, "G2")
        self.assertEqual(self.ran(), ["modulo-a", "modulo-b"], "a falha da primeira suíte não pode impedir a segunda")
        self.assert_gate(p, out, "G2", "FAIL",
                         "suítes afetadas 2/2: modulo-a exit 3 (FAILED); modulo-b exit 0 (OK)")


class FullSuiteTest(SuitesTest):
    def test_without_selection_the_evidence_is_the_same_as_today(self):
        """SPEC-0126:UT-06 — sem `test_suites`, ou com `affected_gates: []`, nada muda (passa antes da mudança)."""
        cases = {
            "sem test_suites": f"test: {json.dumps(self.cmd('completa'))}\n",
            "affected_gates: []": self.three_suites() + "affected_gates: []\n",
        }
        for label, config in cases.items():
            with self.subTest(label):
                p = self.project(config)
                self.change(p, "src/a/x.py")
                sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=p.root, check=True,
                                     capture_output=True, text=True).stdout.strip()
                out = self.gate(p, "G2")
                self.assertEqual(self.ran(), ["completa"], f"{label}: só o comando `test` deveria rodar")
                evidence = self.assert_gate(p, out, "G2", "PASS")
                self.assertEqual(evidence, f"test exit 0 (OK) — {sha}", f"{label}: a evidência deveria ser a de hoje")

    def test_gate_out_of_affected_gates_runs_everything(self):
        """SPEC-0126:UT-06 — `affected_gates: [G1]`: o G2 não seleciona (passa antes da mudança)."""
        p = self.project(self.three_suites() + "affected_gates: [G1]\n")
        self.change(p, "src/a/x.py")
        out = self.gate(p, "G2")
        self.assertEqual(self.ran(), ["completa"], "o G2 está fora de affected_gates: só o `test` completo deveria rodar")
        self.assert_gate(p, out, "G2", "PASS", "test exit 0 (OK)")

    def test_g5_runs_everything(self):
        """SPEC-0126:UT-07 — G5 com `test_suites`: sempre o `test` completo (passa antes da mudança)."""
        p = self.project(self.three_suites(), passed=("G0", "G1", "G2", "G3", "G4"))
        self.change(p, "src/a/x.py")
        out = self.gate(p, "G5")
        self.assertEqual(self.ran(), ["completa"], "o G5 é a prova da base: sempre a suíte completa")
        self.assert_gate(p, out, "G5", "PASS", "test exit 0 (OK)")

    def test_full_flag_runs_everything_in_g2(self):
        """SPEC-0126:UT-07 — `gate G2 --run --full` ignora a seleção."""
        p = self.project(self.three_suites())
        self.change(p, "src/a/x.py")
        out = self.gate(p, "G2", "--full")
        self.assertEqual(self.ran(), ["completa"], f"--full deveria rodar só o `test` completo\n{out.stdout}{out.stderr}")
        self.assert_gate(p, out, "G2", "PASS", "test exit 0 (OK)")


class ConfigTest(SuitesTest):
    TEST = 'test: "true"\n'
    A = '  modulo-a:\n    paths: ["src/a/**"]\n    run: "true"\n'

    def validate(self, config):
        self.count += 1
        root = self.tmp / f"repo{self.count}"
        root.mkdir()
        return Project(root, config).run("validate", env=self.env)

    def test_invalid_config_is_an_error_that_names_the_field(self):
        """SPEC-0126:UT-08"""
        cases = {
            "suíte sem paths": (self.TEST + "test_suites:\n" + self.A + '  modulo-b:\n    run: "true"\n',
                                ("modulo-b", "paths")),
            "suíte sem a chave run": (self.TEST + "test_suites:\n" + self.A + '  modulo-b:\n    paths: ["src/b/**"]\n',
                                      ("modulo-b", "run")),
            "affected_gates com G5": (self.TEST + "test_suites:\n" + self.A + "affected_gates: [G1, G5]\n",
                                      ("affected_gates", "G5")),
            "test_suites sem test": ("test_suites:\n" + self.A, ("test_suites", "test")),
        }
        for label, (config, names) in cases.items():
            with self.subTest(label):
                out = self.validate(config)
                self.assertEqual(out.returncode, 1, f"{label}: o validate deveria reprovar\n{out.stdout}{out.stderr}")
                errors = [line for line in out.stdout.splitlines() if line.startswith("ERROR")]
                # \b separa a chave `test` de `test_suites`: o `_` conta como letra.
                self.assertTrue(any(all(re.search(rf"\b{re.escape(n)}\b", line) for n in names) for line in errors),
                                f"{label}: falta um ERROR que cite {' e '.join(names)}; erros: {errors}")

    def test_valid_config_is_accepted(self):
        """SPEC-0126:UT-08 — `run` vazio e `affected_gates` vazio ou com um gate só são válidos (passa antes da mudança)."""
        docs = '  docs:\n    paths: ["docs/**"]\n    run: ""                 # nada a rodar\n'
        for gates in ("", "affected_gates: [G1, G2]\n", "affected_gates: [G2]\n", "affected_gates: []\n"):
            with self.subTest(gates.strip() or "sem affected_gates"):
                out = self.validate(self.TEST + "test_suites:\n" + self.A + docs + gates)
                self.assertEqual(out.returncode, 0, f"configuração válida reprovada\n{out.stdout}{out.stderr}")


class UnreadableSuiteTest(SuitesTest):
    """Suíte escrita de um jeito que o leitor de YAML do script não entende: erro, nunca sumiço em silêncio.

    A suíte `inteira` cobre os mesmos arquivos e passa; a outra, mal escrita, falha. Se a mal escrita sumir, o G2 fica
    verde só com a `inteira`.
    """

    def forms(self) -> dict:
        """{forma: (bloco da suíte mal escrita, nome, trecho da linha com o problema)}."""
        run = f"    run: {json.dumps(self.cmd('quebrada', 1))}\n"
        body = '    paths: ["shared/x/**"]\n' + run
        forms = {f"nome {key}": (f"  {key}\n{body}", key.strip(':"'), key)
                 for key in ('"b":', "api.b:", "api b:", "2b:")}
        other = f"    run: {json.dumps(self.cmd('modulo-c'))}\n"
        forms["nome repetido"] = (
            f'  modulo-b:\n{body}  modulo-b:\n    paths: ["src/c/**"]\n{other}', "modulo-b", "modulo-b:")
        forms["paths em várias linhas"] = (
            f'  modulo-b:\n    paths: [\n      "shared/x/**",\n      "src/b/**"\n    ]\n{run}', "modulo-b", "paths: [")
        forms["vírgula dentro das aspas"] = (
            f'  modulo-b:\n    paths: ["shared/{{x,y}}/**"]\n{run}', "modulo-b", "{x,y}")
        forms["recuo de 3 espaços"] = (f"   modulo-b:\n{body}", "modulo-b", "modulo-b:")
        forms["campo repetido"] = (f'  modulo-b:\n{body}    paths: ["src/c/**"]\n', "modulo-b", "src/c/**")
        return forms

    def config(self, block) -> str:
        return (f"test: {json.dumps(self.cmd('completa', 1))}\n"
                + suites_yaml([("inteira", ["shared/**"], self.cmd("inteira"))]) + block)

    def test_validate_rejects_and_points_to_the_suite(self):
        """SPEC-0126:UT-08 — o erro cita `test_suites` e o nome da suíte ou a linha do sdd-config.yml."""
        for label, (block, name, snippet) in self.forms().items():
            with self.subTest(label):
                self.count += 1
                root = self.tmp / f"repo{self.count}"
                root.mkdir()
                p = Project(root, self.config(block))
                out = p.run("validate", env=self.env)
                self.assertEqual(out.returncode, 1, f"{label}: o validate deveria reprovar\n{out.stdout}{out.stderr}")
                lines = (root / "docs/specs/sdd-config.yml").read_text(encoding="utf-8").splitlines()
                places = [rf"\b{re.escape(name)}\b"]
                places += [rf"(?:linha |:){n}\b" for n, line in enumerate(lines, 1) if snippet in line]
                errors = [line for line in out.stdout.splitlines() if line.startswith("ERROR")]
                self.assertTrue(any("test_suites" in e and any(re.search(x, e) for x in places) for e in errors),
                                f"{label}: falta um ERROR com test_suites e o nome ({name}) ou a linha; erros: {errors}")

    def test_long_unquoted_list_is_checked_quickly(self):
        """SPEC-0126:UT-08 — 40 caminhos sem aspas, com espaço antes da vírgula: resposta em segundos, válida ou não."""
        limit = 20  # segundos; o normal é bem menos de 1, a folga é para máquina lenta
        items = [f"src/m{n:02}/**" for n in range(40)]
        for label, last, code in (("lista válida", "src/fim/**", 0), ("item inválido no fim", '"src/fim/**', 1)):
            with self.subTest(label):
                self.count += 1
                root = self.tmp / f"repo{self.count}"
                root.mkdir()
                Project(root, self.config(f"  modulo-b:\n    paths: [{' , '.join([*items, last])}]\n    run: \"true\"\n"))
                try:
                    out = subprocess.run([sys.executable, str(SCRIPT), "validate"], cwd=root, capture_output=True,
                                         text=True, check=False, timeout=limit, env=dict(os.environ, **self.env))
                except subprocess.TimeoutExpired:
                    self.fail(f"{label}: o validate passou de {limit} s com {len(items) + 1} caminhos em paths; "
                              "o tempo não pode crescer de forma exponencial com o tamanho da lista")
                self.assertEqual(out.returncode, code, f"{label}: código de saída errado\n{out.stdout}{out.stderr}")
                if code:
                    errors = [e for e in out.stdout.splitlines() if e.startswith("ERROR") and "test_suites" in e]
                    self.assertTrue(any("modulo-b" in e for e in errors), f"{label}: falta o ERROR do modulo-b: {errors}")

    def test_gate_never_passes_without_the_unreadable_suite(self):
        """SPEC-0126:UT-08 — configuração inválida roda o `test` completo, que inclui a suíte que falha."""
        for label, (block, _, _) in self.forms().items():
            with self.subTest(label):
                p = self.project(self.config(block))
                self.change(p, "shared/x/comum.py")
                out = self.gate(p, "G2")
                self.assertEqual(self.ran(), ["completa"],
                                 f"{label}: só o `test` completo deveria rodar\n{out.stdout}{out.stderr}")
                self.assert_gate(p, out, "G2", "FAIL", "suíte completa", "test exit 1 (FAILED)")

    def test_supported_forms_are_accepted_and_selected(self):
        """SPEC-0126:UT-08 — o que o leitor entende continua válido, e cada suíte é escolhida (passa antes da mudança)."""
        p = self.project(f"""test: {json.dumps(self.cmd('completa'))}
test_suites:
  # comentário dentro do bloco
  app_web-2:
    paths: ["app/[id]/**"]   # rota dinâmica

    run: {json.dumps(self.cmd('app_web-2'))}

# comentário sem recuo
  lib_x:
    paths:
      - "src/x/**"   # com aspas
      # comentário entre os itens
      - src/y/**
    run: {json.dumps(self.cmd('lib_x'))}

  _docs:
    paths: [docs/**, README.md]
    run: ""
  outra:
    paths: ["outra/**"]
    run: "teste --filtro 'a, b' --caso [x]  # não é comentário"
affected_gates: [G1, G2]
""")
        self.cli(p, "validate")
        self.change(p, "app/[id]/page.tsx", "src/y/y.py", "README.md")
        out = self.gate(p, "G2")
        self.assertEqual(self.ran(), ["app_web-2", "lib_x"], f"as duas suítes deveriam rodar\n{out.stdout}{out.stderr}")
        self.assert_gate(p, out, "G2", "PASS", "app_web-2 exit 0 (OK)", "lib_x exit 0 (OK)")


class TwoModulesTest(SuitesTest):
    """Suítes de verdade (unittest) em dois módulos: o teste do módulo falha enquanto src/<m>/<m>.py não existe."""

    def suite_cmd(self, module) -> str:
        return shlex.join([sys.executable, "-m", "unittest", "discover", "-s", f"tests/{module}"])

    def module_test(self, module) -> str:
        tags = "\n".join(f"# {SID}:{t}" for t in ("UT-01", "UT-02", "IT-01", "E2E-01"))
        return (f"{tags}\nimport unittest\nfrom pathlib import Path\n\n\n"
                f"class ModuleTest(unittest.TestCase):\n    def test_module(self):\n"
                f"        with open({str(self.log)!r}, 'a', encoding='utf-8') as f:\n            f.write('{module}\\n')\n"
                f"        self.assertTrue(Path('src/{module}/{module}.py').exists())\n")

    def two_modules(self) -> Project:
        config = (f"test: {json.dumps(self.suite_cmd('b') + ' && ' + self.suite_cmd('a'))}\n"
                  + suites_yaml([(m, [f"src/{m}/**", f"tests/{m}/**"], self.suite_cmd(m)) for m in ("a", "b")]))
        return self.project(config, passed=("G0",),
                            base_files={"src/b/b.py": "x = 1\n", "tests/b/test_b.py": self.module_test("b")})

    def test_one_module_until_g2_and_both_in_g5(self):
        """SPEC-0126:IT-01 — vermelho no G1 e verde no G2 só com a suíte do módulo; as duas no G5."""
        p = self.two_modules()
        # A main anda depois da branch: a mudança dela não é da spec, porque o diff é desde o merge-base.
        git(p.root, "checkout", "-q", "main")
        self.commit(p, {"src/b/outro.py": "y = 1\n"}, "feat(b): outra entrega")
        git(p.root, "checkout", "-q", "work")

        self.commit(p, {"tests/a/test_a.py": self.module_test("a")}, f"test(a): red\n\nRefs: {SID}")
        out = self.gate(p, "G1")
        self.assertEqual(self.ran(), ["a"], f"G1: só a suíte do módulo a deveria rodar\n{out.stdout}{out.stderr}")
        self.assert_gate(p, out, "G1", "PASS", "suítes afetadas 1/2: a exit 1 (")

        self.commit(p, {"src/a/a.py": "x = 1\n"}, f"feat(a): green\n\nRefs: {SID}")
        out = self.gate(p, "G2", "--allow-dirty")
        self.assertEqual(self.ran(), ["a"], f"G2: só a suíte do módulo a deveria rodar\n{out.stdout}{out.stderr}")
        self.assert_gate(p, out, "G2", "PASS", "suítes afetadas 1/2: a exit 0 (OK)")

        for gate in ("G3", "G4"):
            self.cli(p, "gate", SID, gate, "--manual", "--evidence", "fora do alcance deste teste")
        out = self.gate(p, "G5", "--allow-dirty")
        self.assertEqual(self.ran(), ["b", "a"], f"G5: as duas suítes deveriam rodar\n{out.stdout}{out.stderr}")
        self.assert_gate(p, out, "G5", "PASS", "test exit 0 (OK)")

    def test_full_flag_runs_everything_in_g1(self):
        """SPEC-0126:UT-07 — `gate G1 --run --full` ignora a seleção e continua exigindo o vermelho."""
        p = self.two_modules()
        self.commit(p, {"tests/a/test_a.py": self.module_test("a")}, f"test(a): red\n\nRefs: {SID}")
        out = self.gate(p, "G1", "--full")
        self.assertEqual(self.ran(), ["b", "a"], f"--full deveria rodar o `test` completo\n{out.stdout}{out.stderr}")
        self.assert_gate(p, out, "G1", "PASS")

    def test_g1_at_red_commit_ignores_later_changes(self):
        """SPEC-0126:IT-01 — com `--at`, o diff vai até o commit avaliado: o que veio depois não muda a escolha."""
        p = self.two_modules()
        self.commit(p, {"tests/a/test_a.py": self.module_test("a")}, f"test(a): red\n\nRefs: {SID}")
        self.commit(p, {"src/a/a.py": "x = 1\n", "src/b/b.py": "x = 2\n"}, f"feat(a): green\n\nRefs: {SID}")
        out = self.gate(p, "G1", "--at", "HEAD~1")
        self.assertEqual(self.ran(), ["a"], f"o commit red só toca o módulo a\n{out.stdout}{out.stderr}")
        self.assert_gate(p, out, "G1", "PASS", "suítes afetadas 1/2: a exit 1 (")


if __name__ == "__main__":
    unittest.main()
