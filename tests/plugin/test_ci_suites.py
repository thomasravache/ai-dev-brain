"""As suítes do sdd-config.yml são as mesmas que o CI roda (SPEC-0126).

Run: python3 -m unittest discover -s tests/plugin -p test_ci_suites.py

O G1 e o G2 rodam só as suítes de `test_suites` ligadas à mudança; a prova completa fica no G5 e no CI. Uma suíte que
só existe num dos lados deixa um buraco: fora do CI, ninguém a roda no PR; fora do `test_suites`, a seleção não a vê.

A comparação é pelo comando: `python3` e `python` são o mesmo, e o `-v` do CI não conta. Suíte com `run` vazio não tem o
que rodar e fica de fora. A leitura dos dois arquivos é só do trecho necessário, sem PyYAML (ADR-0001).

A SPEC-0143 divide a CI em grupos paralelos, com um job final `ci`: as regras dela ficam em `ci_workflow.py`, ao lado.
"""
import json
import re
import shutil
import unittest
from pathlib import Path

import ci_workflow

REPO = Path(__file__).resolve().parents[2]
SDD_CONFIG = REPO / "docs" / "specs" / "sdd-config.yml"
CI = REPO / ".github" / "workflows" / "ci.yml"

UNITTEST_RE = re.compile(r"\bpython3?\s+-m\s+unittest\b[^#&;|\"']*")


def normalized(command: str) -> str:
    words = ["python" if w == "python3" else w for w in command.split()]
    return " ".join(w for w in words if w not in ("-v", "--verbose"))


def declared_suites(config: str) -> dict:
    """{nome: comando normalizado} do bloco `test_suites`; o comando é "" quando a suíte não tem o que rodar."""
    suites, inside, name = {}, False, None
    for line in config.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            inside, name = line.startswith("test_suites:"), None
            continue
        if not inside:
            continue
        key = re.match(r"^( +)([\w-]+):\s*(.*)$", line)
        if key and len(key.group(1)) == 2:
            name = key.group(2)
            suites[name] = ""
        elif key and name and key.group(2) == "run":
            value = key.group(3)
            quoted = re.match(r'"(?:[^"\\]|\\.)*"', value)
            suites[name] = normalized(json.loads(quoted.group(0)) if quoted else re.split(r"\s+#", value)[0].strip("'"))
    return suites


def ci_suites(workflow: str) -> list:
    """Comandos de teste do workflow, normalizados, fora dos comentários."""
    lines = [line for line in workflow.splitlines() if not line.lstrip().startswith("#")]
    return [normalized(m.group(0)) for line in lines for m in UNITTEST_RE.finditer(line)]


def suite_findings(config: str, workflow: str) -> list:
    """Uma linha por suíte que está só de um lado; lista vazia = iguais."""
    declared = {name: command for name, command in declared_suites(config).items() if command}
    in_ci = ci_suites(workflow)
    findings = [f"{name}: está em test_suites (sdd-config.yml) e o ci.yml não roda `{command}`"
                for name, command in declared.items() if command not in in_ci]
    findings += [f"{command}: o ci.yml roda e nenhuma suíte de test_suites (sdd-config.yml) declara"
                 for command in in_ci if command not in declared.values()]
    return findings


class CiSuitesTest(unittest.TestCase):
    def test_repository_suites_match_ci(self):
        """SPEC-0126:UT-09"""
        config, workflow = SDD_CONFIG.read_text(encoding="utf-8"), CI.read_text(encoding="utf-8")
        self.assertTrue(ci_suites(workflow), "nenhum comando de teste reconhecido no ci.yml: a comparação não vale")
        self.assertTrue(declared_suites(config), "docs/specs/sdd-config.yml não declara test_suites")
        findings = suite_findings(config, workflow)
        self.assertEqual(findings, [], "suítes diferentes entre sdd-config.yml e ci.yml:\n" + "\n".join(findings))

    def test_suite_on_one_side_only_is_named(self):
        """SPEC-0126:UT-09 — a própria comparação acusa os dois lados (passa antes da mudança)."""
        config = ('test: "python3 -m unittest discover -s fora/do/bloco"\n'
                  "test_suites:\n"
                  '  cofre:\n    paths: ["cofre/**"]\n    run: "python3 -m unittest discover -s cofre/tests"\n'
                  '  mapa:\n    paths: ["mapa/**"]\n    run: "python3 -m unittest discover -s mapa/tests"  # nota\n'
                  '  docs:\n    paths: ["docs/**"]\n    run: ""   # nada a rodar\n'
                  "affected_gates: [G1, G2]\n")
        cofre = "      - run: python -m unittest discover -s cofre/tests -v\n"
        mapa = "      - run: |\n          python -m unittest discover -s mapa/tests -v\n"
        comment = "      # python -m unittest discover -s comentario/tests\n"
        self.assertEqual(suite_findings(config, comment + cofre + mapa), [])
        only_config = suite_findings(config, mapa)
        self.assertEqual(len(only_config), 1, only_config)
        self.assertTrue(only_config[0].startswith("cofre:"), only_config)
        only_ci = suite_findings(config, cofre + mapa + "      - run: python -m unittest discover -s nova/tests -v\n")
        self.assertEqual(len(only_ci), 1, only_ci)
        self.assertIn("nova/tests", only_ci[0])


ALONE = ("boson-atlas", "gluon-spec")  # SPEC-0143, letra (a): um grupo para cada, e um para as demais
CONFIG = ("test_suites:\n"
          '  boson-atlas:\n    run: "python3 -m unittest discover -s boson/tests"\n'
          '  gluon-spec:\n    run: "python3 -m unittest discover -s gluon/tests"\n'
          '  mcp:\n    run: "python3 -m unittest discover -s mcp/tests"\n'
          '  plugin:\n    run: "python3 -m unittest discover -s tests/plugin"\n'
          '  docs:\n    run: ""\n')
HEAD = """\
name: ci
on:
  pull_request:
  push:
    branches: [main]
permissions:
  contents: read
jobs:
"""
CHECKOUT = f"""\
      - uses: {ci_workflow.CHECKOUT} # v7
        with:
          persist-credentials: false
          fetch-depth: 0
"""
LINT = f"""\
  lint:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    steps:
{CHECKOUT}      - uses: {ci_workflow.SETUP_PYTHON}
        with:
          python-version: "3.15"
      - name: Lint
        run: |
          python -m pip install --disable-pip-version-check ruff==0.17.0
          ruff check
      - name: Versão
        if: github.event_name == 'pull_request'
        env:
          BASE_REF: ${{{{ github.base_ref }}}}
        run: python3 tests/plugin/check_plugin_version.py --base "origin/$BASE_REF"
"""
SETUP = f"""\
      - uses: {ci_workflow.SETUP_PYTHON}
        with:
          python-version: ${{{{ matrix.python }}}}
"""
# Matriz com nome de grupo, e cada passo diz de que grupo é.
BY_STEP = f"""\
  suites:
    runs-on: ubuntu-24.04
    timeout-minutes: 25
    strategy:
      fail-fast: false
      matrix:
        python: ["3.9", "3.15"]
        group: [boson-atlas, gluon-spec, demais]
    steps:
{CHECKOUT}{SETUP}      - if: matrix.group == 'boson-atlas'
        run: python -m unittest discover -s boson/tests -v
      - if: ${{{{ matrix.group == 'gluon-spec' }}}}
        run: python -m unittest discover -s gluon/tests -v
      - if: matrix.group == 'demais'
        run: python -m unittest discover -s mcp/tests -v
      - if: matrix.group != 'boson-atlas' && matrix.group != 'gluon-spec'
        run: python -m unittest discover -s tests/plugin -v
"""
# Matriz em que o `include` leva os comandos de cada grupo.
BY_INCLUDE = f"""\
  suites:
    runs-on: ubuntu-24.04
    timeout-minutes: 25
    strategy:
      fail-fast: false
      matrix:
        python: ["3.9", "3.15"]
        group: [boson-atlas, gluon-spec, demais]
        include:
          - group: boson-atlas
            tests: python -m unittest discover -s boson/tests -v
          - {{group: gluon-spec, tests: "python -m unittest discover -s gluon/tests -v"}}
          - group: demais
            tests: |
              python -m unittest discover -s mcp/tests -v
              python -m unittest discover -s tests/plugin -v
    steps:
{CHECKOUT}{SETUP}      - run: ${{{{ matrix.tests }}}}
"""


def separate(name, *folders):
    """Um job por grupo."""
    tests = "".join(f"      - run: python -m unittest discover -s {folder} -v\n" for folder in folders)
    return (f"  {name}:\n    runs-on: ubuntu-24.04\n    timeout-minutes: 25\n    strategy:\n      fail-fast: false\n      matrix:\n"
            f'        python: ["3.9", "3.15"]\n    steps:\n{CHECKOUT}{SETUP}{tests}')


BY_JOB = separate("boson", "boson/tests") + separate("gluon", "gluon/tests") + separate("demais", "mcp/tests", "tests/plugin")


def final(needs, steps, condition="always()"):
    return f"  ci:\n    if: {condition}\n    needs: [{needs}]\n    runs-on: ubuntu-24.04\n    timeout-minutes: 5\n    steps:\n{steps}"


BY_CONDITION = """\
      - if: contains(needs.*.result, 'failure') || contains(needs.*.result, 'cancelled') || contains(needs.*.result, 'skipped')
        run: exit 1
"""
BY_LOOP = """\
      - env:
          RESULTS: ${{ join(needs.*.result, ' ') }}
        run: |
          for result in $RESULTS; do
            [ "$result" = success ] || exit 1
          done
"""
BY_JSON = """\
      - shell: python
        env:
          NEEDS: ${{ toJSON(needs) }}
        run: |
          import json, os, sys
          sys.exit(any(job["result"] != "success" for job in json.loads(os.environ["NEEDS"]).values()))
"""
BY_NAME = """\
      - run: |
          test "${{ needs.lint.result }}" = success
          test "${{ needs.suites.result }}" = success
"""
GOOD = {
    "matriz, um passo por suíte": HEAD + LINT + BY_STEP + final("lint, suites", BY_CONDITION),
    "matriz com include": HEAD + LINT + BY_INCLUDE + final("lint, suites", BY_LOOP, "${{ always() }}"),
    "jobs separados": HEAD + LINT + BY_JOB + final("lint, boson, gluon, demais", BY_JSON),
    "um teste por job": HEAD + LINT + BY_STEP + final("lint, suites", BY_NAME),
}


def group_findings(config, workflow):
    suites = {name: command for name, command in declared_suites(config).items() if command}
    return ci_workflow.group_findings(suites, ALONE, workflow)


def closing_findings(workflow):
    return ci_workflow.final_findings(workflow) + ci_workflow.once_findings(workflow) + ci_workflow.setting_findings(workflow)


class CiGroupsTest(unittest.TestCase):
    """SPEC-0143: grupos em paralelo e um job final que não deixa falha passar."""

    def assert_refused(self, findings, good, changes):
        """Cada mudança (antes, depois, trecho do aviso) no exemplo `good` é acusada."""
        for old, new, notice in changes:
            with self.subTest(old=old.strip()[:70], new=new.strip()[:70]):
                text = GOOD[good].replace(old, new, 1)
                self.assertNotEqual(text, GOOD[good], "preparo do teste: a mudança não pegou")
                found = findings(text)
                self.assertTrue(any(notice in line for line in found), f"falta o aviso {notice!r} em {found}")

    def test_each_suite_runs_in_one_group(self):
        """SPEC-0143:UT-01"""
        config, workflow = SDD_CONFIG.read_text(encoding="utf-8"), CI.read_text(encoding="utf-8")
        self.assertLessEqual({*ALONE}, {*declared_suites(config)})
        findings = group_findings(config, workflow)
        self.assertEqual(findings, [], "grupos do ci.yml:\n" + "\n".join(findings))

    @unittest.skipUnless(shutil.which("bash"), "o job final roda em bash")
    def test_the_last_job_hides_no_failure(self):
        """SPEC-0143:UT-02"""
        findings = closing_findings(CI.read_text(encoding="utf-8"))
        self.assertEqual(findings, [], "job final e passos únicos do ci.yml:\n" + "\n".join(findings))

    @unittest.skipUnless(shutil.which("bash"), "o job final roda em bash")
    def test_valid_ways_are_accepted(self):
        """SPEC-0143:UT-01, SPEC-0143:UT-02 (guarda) — matriz ou jobs separados, e quatro jeitos de conferir os resultados."""
        for name, workflow in GOOD.items():
            with self.subTest(name):
                self.assertEqual(suite_findings(CONFIG, workflow), [])
                self.assertEqual(group_findings(CONFIG, workflow), [])
                self.assertEqual(closing_findings(workflow), [])

    def test_bad_groups_are_named(self):
        """SPEC-0143:UT-01 (guarda)"""
        def findings(text):
            return group_findings(CONFIG, text)
        mcp = "run: python -m unittest discover -s mcp/tests -v"
        self.assert_refused(findings, "matriz, um passo por suíte", (
            ('python: ["3.9", "3.15"]', 'python: ["3.15"]', "roda 0 vezes no Python 3.9"),
            ('python: ["3.9", "3.15"]', 'python: ["3.9", "3.15", "3.12"]', "fora de"),
            ("group: [boson-atlas, gluon-spec, demais]", "group: [boson-atlas, demais]", "gluon-spec: roda 0 vezes"),
            ("group: [boson-atlas, gluon-spec, demais]",
             "group: [boson-atlas, gluon-spec, demais]\n        exclude: [{python: '3.9', group: demais}]", "mcp: roda 0 vezes"),
            ("if: matrix.group == 'demais'", "if: matrix.group != 'x'", "mcp: roda 3 vezes"),
            ("if: matrix.group == 'demais'", "if: matrix.group == 'gluon-spec'", "grupos no Python"),
            ("if: matrix.group == 'demais'", "if: matrix.group == 'demais' && github.event_name == 'push'", "em pull_request"),
            ("if: matrix.group == 'demais'", "if: failure()", "mcp: roda 0 vezes"),
            ("      fail-fast: false", "      max-parallel: 1", "fila"),
            ("    timeout-minutes: 25", "    timeout-minutes: 60", "limite"),
            ("    timeout-minutes: 25\n", "    timeout-minutes: 25\n    if: github.event_name == 'push'\n", "roda 0 vezes"),
            (mcp, mcp + " || true", "sozinho na linha"),
            ("      - if: matrix.group == 'boson-atlas'", "      - run: git checkout origin/main\n      - if: matrix.group == 'boson-atlas'",
             "passo antes das suítes"),
            ("      - if: matrix.group == 'demais'", "      - uses: actions/cache@v5\n      - if: matrix.group == 'demais'", "passo antes das suítes"),
            (mcp, "run: echo python -m unittest discover -s mcp/tests -v", "sozinho na linha"),
            (mcp, "run: |\n          set +e\n          python -m unittest discover -s mcp/tests -v\n          exit 0", "`exit 0`"),
            (mcp, mcp + "\n        shell: bash {0}", "`shell`"),
            (mcp, mcp + "\n        working-directory: outra", "`working-directory`"),
        ))
        self.assert_refused(findings, "jobs separados", (
            ("  gluon:\n", "  gluon:\n    needs: boson\n", "gluon: espera o grupo boson"),
            ("  gluon:\n", "  gluon:\n    concurrency: suites\n", "fila"),
            ("  gluon:\n", "  gluon:\n    defaults: {run: {shell: 'bash {0}'}}\n", "`defaults`"),
        ))
        whole = GOOD["jobs separados"]
        chained = whole.replace("  lint:\n", "  lint:\n    needs: boson\n").replace("  gluon:\n", "  gluon:\n    needs: [lint]\n")
        self.assertIn("gluon: espera o grupo boson", group_findings(CONFIG, chained), "a espera também conta por um job no meio")
        shallow = whole.replace("          fetch-depth: 0\n", "")
        self.assertTrue(any("demais: o checkout" in line for line in group_findings(CONFIG, shallow)))

    @unittest.skipUnless(shutil.which("bash"), "o job final roda em bash")
    def test_a_last_job_that_hides_a_failure_is_named(self):
        """SPEC-0143:UT-02 (guarda)"""
        self.assert_refused(ci_workflow.final_findings, "matriz, um passo por suíte", (
            ("needs: [lint, suites]", "needs: [suites]", "`needs`"),
            ("    if: always()\n", "", "termina em skipped"),
            ("if: always()", "if: ${{ !cancelled() }}", "termina em skipped"),
            ("if: always()", "if: success() || failure()", "termina em skipped"),
            ("if: always()", "if: always() && github.event_name == 'pull_request'", "termina em skipped"),
            (" || contains(needs.*.result, 'cancelled')", "", "termina em success"),
            (" || contains(needs.*.result, 'skipped')", "", "termina em success"),
            ("contains(needs.*.result, 'failure') || ", "", "termina em success"),
            ("run: exit 1", "run: echo falhou", "termina em success"),
            ("run: exit 1", "run: 'false || true'", "termina em success"),
            ("  ci:\n", "  ci:\n    name: resultado\n", "o nome `ci`"),
            ("  ci:\n", "  ci:\n    strategy: {matrix: {python: ['3.9']}}\n", "o nome `ci`"),
            ("  ci:\n", "  final:\n", "falta o job final"),
        ))
        self.assert_refused(ci_workflow.final_findings, "matriz com include", (
            ("|| exit 1", "|| echo ruim", "termina em success"),
            ("|| exit 1", "&& exit 1", "não passa com todos"),
        ))
        self.assert_refused(ci_workflow.final_findings, "um teste por job", (
            ('          test "${{ needs.lint.result }}" = success\n', "", "termina em success"),
            ('"${{ needs.lint.result }}" = success', '"${{ needs.lint.result }}" != failure', "termina em success"),
        ))

    def test_other_changes_are_named(self):
        """SPEC-0143:UT-02 (guarda) — passos únicos, `continue-on-error`, permissões, actions e gatilhos."""
        name = "matriz, um passo por suíte"
        self.assert_refused(ci_workflow.once_findings, name, (
            ("          ruff check\n", "", "lint: roda 0 vezes"),
            ("ruff==0.17.0", "ruff", "sem versão fixa"),
            ("ruff==0.17.0", "ruff==0.*", "sem versão fixa"),
            ("          python -m pip install --disable-pip-version-check ruff==0.17.0\n", "", "sem versão fixa"),
            ("          ruff check\n", "          uvx ruff@latest check\n", "sem versão fixa"),
            ("ruff check\n", "ruff check --exit-zero\n", "sozinho na linha"),
            ("  lint:\n", "  lint:\n    strategy: {matrix: {python: ['3.9', '3.15']}}\n", "lint: roda 2 vezes"),
            ("  lint:\n", "  lint:\n    if: github.event_name == 'pull_request'\n", "lint: roda 0 vezes em push"),
            ("        if: github.event_name == 'pull_request'\n", "", "checagem da versão: roda 1 vezes em push"),
            ("          BASE_REF: ${{ github.base_ref }}", "          OUTRA: x", "BASE_REF"),
            ("          fetch-depth: 0\n", "", "fetch-depth"),
            ("      - name: Lint\n", "      - run: python -m unittest discover -s x\n      - name: Lint\n", "job próprio"),
        ))
        self.assert_refused(ci_workflow.setting_findings, name, (
            ("      - name: Lint\n", "      - name: Lint\n        continue-on-error: true\n", "continue-on-error"),
            ("  suites:\n", "  suites:\n    continue-on-error: ${{ matrix.python == '3.15' }}\n", "continue-on-error"),
            ("  contents: read\n", "  contents: write\n", "permissões"),
            ("permissions:\n  contents: read\n", "", "permissões"),
            ("  suites:\n", "  suites:\n    permissions: {contents: read, pull-requests: write}\n", "suites: permissões"),
            (ci_workflow.CHECKOUT, "actions/checkout@v7", "outro SHA"),
            ("persist-credentials: false", "persist-credentials: true", "persist-credentials"),
            ("          fetch-depth: 0\n", "          fetch-depth: 0\n          ref: main\n", "opção do checkout"),
            ("run: exit 1", "run: echo '${{ github.event.pull_request.title }}'; exit 1", "dentro de um `run`"),
            ("    runs-on: ubuntu-24.04\n", "    runs-on: ubuntu-latest\n", "runs-on"),
            ("    runs-on: ubuntu-24.04\n", "    runs-on: [self-hosted]\n", "runs-on"),
            ("jobs:\n", "concurrency: ci\njobs:\n", "sem o número do PR"),
            ("jobs:\n", "concurrency:\n  group: ci-${{ github.ref_name }}\n  cancel-in-progress: true\njobs:\n", "sem o número do PR"),
            ("fail-fast: false", "fail-fast: true", "fail-fast"),
            ("      fail-fast: false\n", "", "fail-fast"),
            ("jobs:\n", "env:\n  PYTHONPATH: outra\njobs:\n", "workflow: `env`"),
            ("  suites:\n", "  suites:\n    env: {PYTHONPATH: outra}\n", "suites: `env`"),
            ("  pull_request:\n", "  pull_request:\n    paths-ignore: [docs/**]\n", "gatilhos"),
            ("    timeout-minutes: 5\n", "", "ci: falta `timeout-minutes`"),
            ("          BASE_REF: ${{ github.base_ref }}", "          BASE_REF: ${{ secrets.X }}", "segredo"),
        ))

    def test_what_is_not_understood_is_refused(self):
        """SPEC-0143:UT-01, SPEC-0143:UT-02 (guarda) — âncora, matriz calculada, `if` sempre verdadeiro e chave repetida."""
        good = GOOD["matriz, um passo por suíte"]
        for old, new in (("group: [boson-atlas, gluon-spec, demais]", "group: ${{ fromJSON(github.event_name) }}"),
                         ("if: matrix.group == 'demais'", "if: ${{ matrix.group }} == 'demais'"),
                         ("if: matrix.group == 'demais'", "if: hashFiles('x') != ''"), ("  suites:\n", "  suites: &todos\n"),
                         ("    timeout-minutes: 25\n", "    timeout-minutes: 25\n    timeout-minutes: 60\n")):
            with self.subTest(new=new.strip()):
                self.assertIn(old, good)
                with self.assertRaises(ci_workflow.Unreadable):
                    group_findings(CONFIG, good.replace(old, new, 1))


if __name__ == "__main__":
    unittest.main()
