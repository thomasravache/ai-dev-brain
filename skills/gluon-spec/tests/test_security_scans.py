"""Varreduras de segurança por camada (SPEC-0133): `security.scans` no G5 e no G6, com a ausência visível na evidência.

Run: python3 -m unittest discover -s skills/gluon-spec/tests -p test_security_scans.py

Tudo é observado pela CLI, como processo: código de saída, saída e linha do gate gravada na spec. Cada comando
configurado é um script de mentira que anota num arquivo o próprio nome e a pasta em que rodou; esse rastro, e não a
evidência, diz o que rodou e em que ordem.

O repositório é montado uma vez (`setUpModule`) e copiado por teste. Os arquivos de docs/specs ficam fora do git: gravar um
gate não suja a árvore, e a evidência termina sempre no mesmo commit.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
from test_abuse_cases import without_security
from test_private_mode import PrivateEnv, commit_file
from test_spec_graph import SKILL, Project, git, sg

CATALOG = SKILL / "references" / "security.md"
CONFIG_TEMPLATE = SKILL / "references" / "sdd-config.template.yml"
G5_LAYERS = ("secrets", "dependencies", "code", "iac")
LAYERS = (*G5_LAYERS, "dynamic")
TIERS = ("full", "lite")
MISSING = "varredura não configurada"
REASON = "sem infraestrutura como código"
WAIVED = f"N/A — {REASON}"
MARK = "¶"  # no fim da linha que o leitor de YAML não entende; sai do arquivo e diz o número da linha

BASE_CONFIG = "base_branch: main\ntest_paths:\n  - \"tests/**\"\n"
FAKE = """import os, sys
trace, name, code, *lines = sys.argv[1:]
with open(trace, "a", encoding="utf-8") as f:
    f.write(name + "\\t" + os.getcwd() + "\\n")
for line in lines or ["ok " + name]:  # "2>texto" vai para o stderr
    err = line.startswith("2>")
    os.write(2 if err else 1, (line[2 if err else 0:] + "\\n").encode("utf-8"))
sys.exit(int(code))
"""

_BASE = {}


def setUpModule():
    tmp = Path(tempfile.mkdtemp()).resolve()
    _BASE["tmp"] = tmp
    root = tmp / "base"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@t")
    git(root, "config", "user.name", "t")
    (root / "README.md").write_text("# demo\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "chore: init")
    (root / "docs/specs").mkdir(parents=True)
    p = Copy(root)
    p.configure()
    for tier in TIERS:
        sid = p.new(tier, f"Spec {tier}")
        p.fill(sid, touches="[src/a/**]")
        path = p.path(sid)
        path.write_text(without_security(path.read_text(encoding="utf-8")), encoding="utf-8")
        _BASE[tier] = sid


def tearDownModule():
    shutil.rmtree(_BASE["tmp"], ignore_errors=True)


def yaml_block(scans) -> str:
    """`scans`: dict (camada → valor), texto (YAML escrito à mão, já com `security:`) ou None (sem a chave)."""
    if scans is None:
        return ""
    if isinstance(scans, str):
        return scans
    return "security:\n  scans:\n" + "".join(f"    {k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in scans.items())


class Copy(Project):
    """Projeto que já existe no disco; o registro da máquina de quem roda fica fora do teste."""

    def __init__(self, root: Path):
        self.root = root

    def run(self, *args, env=None):
        """A CLI num processo, como `python3 spec_graph.py ...`, mas pelo `main()` importado: o bytecode fica guardado na
        pasta temporária da suíte e cada chamada custa metade do tempo."""
        full_env = dict(os.environ, SDD_CONFIG_HOME=str(_BASE["tmp"] / "user"), GITHUB_ACTIONS="",
                        PYTHONPYCACHEPREFIX=str(_BASE["tmp"] / "pycache"), PYTHONPATH=str(SKILL / "scripts"), **(env or {}))
        full_env.pop("PYTHONDONTWRITEBYTECODE", None)
        return subprocess.run([sys.executable, "-c", "import sys, spec_graph; sys.exit(spec_graph.main())", *args],
                              check=False, cwd=self.root, capture_output=True, text=True, env=full_env)

    def configure(self, scans=None, **commands):
        (self.root / "docs/specs/sdd-config.yml").write_text(
            BASE_CONFIG + "".join(f"{k}: {json.dumps(v)}\n" for k, v in commands.items()) + yaml_block(scans),
            encoding="utf-8")


def pass_until(path: Path, gate: str):
    """Marca como PASS os gates anteriores a `gate`; ele e os seguintes voltam a PENDING."""
    order = list(sg.GATE_ROWS)
    text = path.read_text(encoding="utf-8")
    for g in order:
        row = "PASS | preparado pelo teste | 2026-01-01" if order.index(g) < order.index(gate) else "PENDING | | "
        text, n = re.subn(rf"^\| ({g} [^|]*)\|.*$", rf"| \1| {row} |", text, count=1, flags=re.MULTILINE)
        assert n == 1, f"preparo do teste: a spec não tem a linha do {g}"
    path.write_text(text, encoding="utf-8")


def gate_row(path: Path, gate: str):
    """(status, evidência) da linha do gate na spec."""
    row = next(line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith(f"| {gate} "))
    cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", row)[1:-1]]
    return cells[1], cells[2]


def layers_in(evidence: str, words: str) -> set:
    """Camadas citadas nos trechos da evidência (separados por `;`) que têm `words`."""
    return {layer for part in evidence.split(";") if words in part for layer in LAYERS if re.search(rf"\b{layer}\b", part)}


def errors(out) -> list:
    return [line for line in out.stdout.splitlines() if line.startswith("ERROR")]


class ScansTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        shutil.copytree(_BASE["tmp"] / "base", self.tmp / "repo", symlinks=True)
        self.root = self.tmp / "repo"
        self.p = Copy(self.root)
        self.trace = self.tmp / "rastro.txt"
        self.script = self.tmp / "comando.py"
        self.script.write_text(FAKE, encoding="utf-8")
        self.sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=self.root, check=True, capture_output=True,
                                  text=True).stdout.strip()

    def cmd(self, name, code=0, *lines) -> str:
        return shlex.join([sys.executable, "-I", "-S", str(self.script), str(self.trace), name, str(code), *lines])

    def cmds(self, *names) -> dict:
        return {name: self.cmd(name) for name in names}

    def runs(self) -> list:
        """[(nome, pasta)] do que rodou desde a última leitura, na ordem."""
        text = self.trace.read_text(encoding="utf-8") if self.trace.exists() else ""
        self.trace.unlink(missing_ok=True)
        return [tuple(line.split("\t")) for line in text.splitlines()]

    def ran(self) -> list:
        return [name for name, _ in self.runs()]

    def gate(self, gate, *extra, tier="full"):
        """Roda o gate com os anteriores em PASS. Devolve (processo, status, evidência gravada)."""
        path = self.p.path(_BASE[tier])
        pass_until(path, gate)
        out = self.p.run("gate", _BASE[tier], gate, "--run", *extra)
        self.assertNotIn("Traceback", out.stderr)
        self.assertNotIn("unrecognized arguments", out.stderr, "falta a opção no comando gate")
        return (out, *gate_row(path, gate))

    def passes(self, gate, *extra, tier="full") -> str:
        out, status, evidence = self.gate(gate, *extra, tier=tier)
        self.assertEqual((out.returncode, status), (0, "PASS"), f"o {gate} deveria passar\n{out.stdout}{out.stderr}")
        self.assertIn(evidence, out.stdout, "a saída deveria mostrar a evidência gravada")
        return evidence

    def fails(self, gate, *extra, tier="full") -> str:
        out, status, evidence = self.gate(gate, *extra, tier=tier)
        self.assertEqual((out.returncode, status), (1, "FAIL"), f"o {gate} deveria reprovar\n{out.stdout}{out.stderr}")
        return evidence


# ---------------------------------------------------------------- G5

class IntegrationGateTest(ScansTest):
    def test_configured_layers_run_after_the_commands_of_today(self):
        """SPEC-0133:UT-01 — as camadas rodam depois dos comandos de hoje, na ordem do contrato, e entram na evidência."""
        for tier in TIERS:
            with self.subTest("só duas camadas, sem outro comando", tier=tier):
                self.p.configure(self.cmds("secrets", "dependencies"))
                evidence = self.passes("G5", tier=tier)
                self.assertEqual(self.ran(), ["secrets", "dependencies"])
                self.assertIn("secrets exit 0", evidence)
                self.assertIn("dependencies exit 0 (ok dependencies)", evidence)
        with self.subTest("ordem do contrato, não a do arquivo; security_scan continua valendo"):
            today = ("build", "test", "test_integration", "test_e2e", "arch_test", "security_scan")
            self.p.configure(self.cmds(*reversed(G5_LAYERS)), **self.cmds(*today))
            evidence = self.passes("G5")
            self.assertEqual(self.ran(), [*today, *G5_LAYERS])
            self.assertNotIn(MISSING, evidence, "nenhuma camada do G5 está faltando")

    def test_layer_output_is_reduced_to_the_last_line(self):
        """SPEC-0133:UT-01 — da saída da camada só vai a última linha, cortada: um valor impresso antes não é gravado."""
        self.p.configure({"dependencies": self.cmd("dependencies", 1, "achado: chave=VALOR-FALSO-1",
                                                   "1 achado " + "x" * 200 + "FIM"),
                          "code": self.cmd("code", 0, "achado: chave=VALOR-FALSO-2", "0 achados")})
        out, status, evidence = self.gate("G5")
        self.assertEqual(status, "FAIL")
        self.assertIn("dependencies exit 1 (1 achado", evidence)
        self.assertIn("code exit 0 (0 achados)", evidence)
        for place in (self.p.path(_BASE["full"]).read_text(encoding="utf-8"), out.stdout + out.stderr):
            self.assertNotIn("VALOR-FALSO", place)
            self.assertNotIn("xFIM", place)

    def test_failing_layer_fails_the_gate_and_the_others_still_run(self):
        """SPEC-0133:UT-02 — qualquer camada que falha reprova o G5, e todas as outras rodam."""
        for bad in G5_LAYERS:
            with self.subTest(falha=bad):
                self.p.configure({**self.cmds(*G5_LAYERS), bad: self.cmd(bad, 3)}, test=self.cmd("test"))
                evidence = self.fails("G5")
                self.assertEqual(self.ran(), ["test", *G5_LAYERS])
                for layer in G5_LAYERS:
                    self.assertRegex(evidence, rf"\b{layer} exit {3 if layer == bad else 0}\b")
        with self.subTest("ferramenta que não está instalada"):
            self.p.configure({"secrets": "sdd-scanner-que-nao-existe", "code": self.cmd("code")}, test=self.cmd("test"))
            self.assertRegex(self.fails("G5"), r"secrets exit [1-9]")
            self.assertEqual(self.ran(), ["test", "code"])

    def test_secrets_layer_never_shows_text_of_the_command(self):
        """SPEC-0133:UT-09 — da camada `secrets` só aparece o código de saída, passe ou falhe; as outras camadas seguem
        com a última linha."""
        path = self.p.path(_BASE["full"])
        missing_tool = "sdd-scanner-que-nao-existe --token VALOR-FALSO"
        cases = [(f"{'stderr' if stream else 'stdout'}, exit {code}", str(code), ("VALOR-FALSO", "chave=", "lendo"),
                  self.cmd("secrets", code, f"{stream}lendo src/a.py", f"{stream}chave=VALOR-FALSO"))
                 for stream in ("", "2>") for code in (1, 0)]
        cases.append(("ferramenta que não está instalada", r"[1-9]\d*", ("VALOR-FALSO", "sdd-scanner", "not found"), missing_tool))
        for label, code, texts, command in cases:
            with self.subTest(label):
                self.p.configure({"secrets": command, "dependencies": self.cmd("dependencies", 0, "0 vulnerabilidades")})
                out, status, evidence = self.gate("G5")
                self.assertEqual((out.returncode, status), (0, "PASS") if code == "0" else (1, "FAIL"), out.stdout + out.stderr)
                self.assertRegex(evidence.split(";")[0], rf"^secrets exit {code}$", "só o código de saída, sem texto nenhum")
                self.assertIn("dependencies exit 0 (0 vulnerabilidades)", evidence)
                for text in texts:
                    self.assertFalse(text in path.read_text(encoding="utf-8"), f"a spec guardou {text!r} do comando")
                    self.assertFalse(text in out.stdout + out.stderr, f"a saída do gate mostrou {text!r} do comando")
        with self.subTest("histórico de reprovações"):
            history = [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("- G5 FAIL")]
            self.assertEqual(len(history), 3, "as três reprovações acima ficam no histórico")
            for line in history:
                self.assertRegex(line, r"secrets exit [1-9]\d*;")

    def test_output_that_is_not_utf8_does_not_stop_the_gate(self):
        """SPEC-0133:UT-02 e SPEC-0133:UT-09 — byte que não é UTF-8 (ACH-02) não derruba o gate: tudo roda e fica
        registrado, e `secrets` continua sem texto."""
        for code, stream in ((0, ""), (3, ""), (3, " >&2")):
            with self.subTest(exit=code, stream=stream.strip()):
                self.p.configure({"secrets": rf"printf 'SEGREDO\351\n'{stream}; exit {code}",
                                  "dependencies": rf"printf 'aviso\351\n'{stream}; exit {code}", "code": self.cmd("code")})
                out, status, evidence = self.gate("G5")
                self.assertEqual((out.returncode, status), (1, "FAIL") if code else (0, "PASS"), out.stdout + out.stderr)
                self.assertEqual(self.ran(), ["code"], "as camadas seguintes rodam")
                self.assertEqual(evidence.split(";")[0], f"secrets exit {code}")
                self.assertIn(f"dependencies exit {code} (aviso", evidence)
                self.assertIn("code exit 0 (ok code)", evidence)
                self.assertFalse("SEGREDO" in out.stdout + out.stderr + self.p.path(_BASE["full"]).read_text(encoding="utf-8"),
                                 "nenhum texto da camada secrets aparece")

    def test_layer_without_command_is_written_in_the_evidence(self):
        """SPEC-0133:UT-03 — camada vazia, ou que nem está na chave, aparece como não configurada e não reprova."""
        cases = {"vazia": ({**self.cmds("secrets", "dependencies", "iac"), "code": ""}, {"code"}),
                 "fora da chave": (self.cmds("secrets"), {"dependencies", "code", "iac"}),
                 "todas vazias": (dict.fromkeys(LAYERS, ""), set(G5_LAYERS))}
        for label, (scans, missing) in cases.items():
            for scan in ({}, self.cmds("security_scan")):
                with self.subTest(label, security_scan=bool(scan)):
                    self.p.configure(scans, test=self.cmd("test"), **scan)
                    evidence = self.passes("G5")
                    self.assertEqual(layers_in(evidence, MISSING), missing, evidence)
                    self.assertEqual(self.ran(), ["test", *scan, *(k for k in G5_LAYERS if scans.get(k))])

    def test_waived_layer_does_not_run_and_keeps_its_reason(self):
        """SPEC-0133:UT-04 — "N/A — motivo" (ou com `-` e `:`) não executa e leva o motivo para a evidência."""
        for separator in (" — ", " - ", ": "):
            with self.subTest(separator=separator):
                self.p.configure({**self.cmds("secrets", "dependencies", "code"), "iac": f"N/A{separator}{REASON}"})
                evidence = self.passes("G5")
                self.assertEqual(self.ran(), ["secrets", "dependencies", "code"])
                self.assertEqual(layers_in(evidence, "dispensada"), {"iac"}, evidence)
                self.assertIn(REASON, evidence)
                self.assertNotIn("iac exit", evidence)
                self.assertNotIn(MISSING, evidence, "dispensada não é o mesmo que não configurada")

    def test_nothing_to_run_is_the_error_of_today(self):
        """SPEC-0133:UT-03 — sem nenhum comando para o G5, a chave não vira um PASS vazio: vale o erro de hoje."""
        for label, scans in {"sem a chave": None, "vazias": dict.fromkeys(LAYERS, ""), "dispensadas":
                             dict.fromkeys(LAYERS, WAIVED), "só dynamic": self.cmds("dynamic")}.items():
            with self.subTest(label):
                self.p.configure(scans)
                out, status, _ = self.gate("G5")
                self.assertEqual((out.returncode, status), (2, "PENDING"), out.stdout + out.stderr)
                self.assertIn("nenhum comando configurado para G5", out.stderr)
                self.assertEqual(self.ran(), [])


class WithoutTheKeyTest(ScansTest):
    def test_project_with_security_scan_is_unchanged(self):
        """SPEC-0133:UT-07 (guarda) — sem `security.scans` e com `security_scan`, saída e evidência são as de hoje."""
        for label, security, code, status in (("sem security", None, 0, "PASS"), ("sem security", None, 1, "FAIL"),
                                              ("com security.cases", "security:\n  cases: fail\n", 0, "PASS")):
            with self.subTest(label, exit=code):
                self.p.configure(security, test=self.cmd("test"), security_scan=self.cmd("security_scan", code),
                                 smoke_test=self.cmd("smoke_test"))
                out, got, evidence = self.gate("G5")
                self.assertEqual((out.returncode, got), (code, status))
                self.assertEqual(evidence, f"test exit 0 (ok test); security_scan exit {code} (ok security_scan) — {self.sha}")
                self.assertEqual(out.stdout, f"{_BASE['full']} G5 = {status} — {evidence}\n")
                self.assertEqual(self.passes("G6"), f"smoke_test exit 0 (ok smoke_test) — {self.sha}")
                self.assertEqual(self.ran(), ["test", "security_scan", "smoke_test"])

    def test_project_without_any_scan_gets_the_warning(self):
        """SPEC-0133:UT-07 — sem `security.scans` e com `security_scan` vazio, o G5 é o de hoje mais o aviso."""
        for label, security in {"sem security": None, "com security.cases": "security:\n  cases: fail\n",
                                "scans: {}": "security:\n  scans: {}\n"}.items():
            with self.subTest(label):
                self.p.configure(security, test=self.cmd("test"), security_scan="")
                evidence = self.passes("G5")
                self.assertEqual(self.ran(), ["test"])
                self.assertTrue(evidence.startswith("test exit 0 (ok test)"), evidence)
                self.assertTrue(evidence.endswith(f"— {self.sha}"), evidence)
                self.assertIn(MISSING, evidence)
        with self.subTest("o aviso é só do G5"):
            self.p.configure(smoke_test=self.cmd("smoke_test"))
            self.assertEqual(self.passes("G6"), f"smoke_test exit 0 (ok smoke_test) — {self.sha}")


# ---------------------------------------------------------------- G6

class DeployGateTest(ScansTest):
    def test_dynamic_runs_only_in_the_deploy_gate(self):
        """SPEC-0133:UT-05 — `dynamic` não entra no G5; no G6 roda depois do smoke_test, ou sozinha, e reprova se falha."""
        self.p.configure(self.cmds("dynamic", "secrets"), test=self.cmd("test"), smoke_test=self.cmd("smoke_test"))
        with self.subTest("G5"):
            evidence = self.passes("G5")
            self.assertEqual(self.ran(), ["test", "secrets"])
            self.assertNotIn("dynamic", evidence, "o G5 só fala das camadas dele")
        for env in ((), ("--env", "staging"), ("--env", "preprod")):
            with self.subTest("G6", env=env):
                evidence = self.passes("G6", *env)
                self.assertEqual(self.ran(), ["smoke_test", "dynamic"])
                self.assertIn("dynamic exit 0 (ok dynamic)", evidence)
                self.assertEqual(layers_in(evidence, MISSING), set(), "as camadas do G5 não são assunto do G6")
        with self.subTest("smoke_test vazio"):
            self.p.configure(self.cmds("dynamic"), smoke_test="")
            self.assertIn("dynamic exit 0", self.passes("G6"))
            self.assertEqual(self.ran(), ["dynamic"])
        with self.subTest("dynamic falha"):
            self.p.configure({"dynamic": self.cmd("dynamic", 2)}, smoke_test=self.cmd("smoke_test"))
            self.assertIn("dynamic exit 2", self.fails("G6"))
            self.assertEqual(self.ran(), ["smoke_test", "dynamic"])

    def test_dynamic_missing_or_waived_is_visible_in_the_deploy_gate(self):
        """SPEC-0133:UT-05 — no G6, `dynamic` sem comando ou dispensada também aparece na evidência, sem reprovar."""
        for value, words in (("", MISSING), ("N/A — sem servidor", "dispensada")):
            with self.subTest(value=value):
                self.p.configure({**self.cmds("secrets"), "dynamic": value}, smoke_test=self.cmd("smoke_test"))
                evidence = self.passes("G6")
                self.assertEqual(self.ran(), ["smoke_test"])
                self.assertEqual(layers_in(evidence, words), {"dynamic"}, evidence)
                self.assertIn(value.replace("N/A — ", ""), evidence)

    def test_dynamic_never_runs_in_production(self):
        """SPEC-0133:UT-06 — com `--env production`, só o smoke_test roda, e a evidência diz por que `dynamic` não rodou."""
        names = ("production", "Production", "prod", "PRD", "prd", "producao", "produção", "PRODUÇÃO",
                 " production ", unicodedata.normalize("NFD", "produção"))
        for tier, name in (("lite", "production"), *(("full", name) for name in names)):
            with self.subTest(tier=tier, env=name):
                self.p.configure(self.cmds("dynamic"), smoke_test=self.cmd("smoke_test"))
                evidence = self.passes("G6", "--env", name, tier=tier)
                self.assertEqual(self.ran(), ["smoke_test"])
                self.assertIn("smoke_test exit 0", evidence)
                self.assertNotIn("dynamic exit", evidence)
                self.assertEqual(layers_in(evidence, MISSING), set(), "a camada está configurada")
                self.assertTrue(any("dynamic" in part and "produ" in part.lower() for part in evidence.split(";")),
                                f"a evidência deveria dizer que `dynamic` não roda em produção: {evidence}")
        with self.subTest("sem smoke_test"):
            self.p.configure(self.cmds("dynamic"))
            out, status, _ = self.gate("G6", "--env", "production")
            self.assertEqual(self.ran(), [], "nem sem outro comando a varredura ativa roda em produção")
            self.assertEqual((out.returncode, status), (2, "PENDING"), "nada rodou: vale o erro de hoje, não um PASS vazio")
            self.assertIn("nenhum comando configurado para G6", out.stderr)

    def test_env_is_refused_outside_the_deploy_gate(self):
        """SPEC-0133:UT-06 — `--env` em outro gate é recusado, dizendo que vale no G6, sem rodar nem gravar nada."""
        self.p.configure(self.cmds("secrets"), build=self.cmd("build"), test=self.cmd("test"))
        for gate in ("G0", "G2", "G5"):
            with self.subTest(gate=gate):
                out, status, _ = self.gate(gate, "--env", "production")
                self.assertNotEqual(out.returncode, 0)
                self.assertEqual(status, "PENDING", "a recusa não é uma reprovação do gate")
                self.assertIn("--env", out.stderr)
                self.assertIn("G6", out.stderr)
                self.assertEqual(self.ran(), [])

    def test_empty_env_is_refused(self):
        """SPEC-0133:UT-06 — `--env` vazio ou só com espaços (ACH-04) não vira ambiente de teste: é recusado."""
        self.p.configure(self.cmds("dynamic"), smoke_test=self.cmd("smoke_test"))
        for name in ("", "  "):
            with self.subTest(env=name):
                out, status, _ = self.gate("G6", "--env", name)
                self.assertNotEqual(out.returncode, 0)
                self.assertEqual(status, "PENDING")
                self.assertIn("--env", out.stderr)
                self.assertEqual(self.ran(), [])

    def test_guides_of_the_roles_cite_production_and_the_layers(self):
        """SPEC-0133:UT-06 — a etapa de deploy da SKILL e os papéis do multi-agent.md dizem o que rodar (ACH-03).

        SPEC-0133:UT-09 — o Integrator não roda a camada `secrets` no próprio shell, onde veria a saída: só pelo gate."""
        roles = SKILL / "references" / "multi-agent.md"

        def section_of(path, title):
            section = path.read_text(encoding="utf-8").partition(f"\n{title}\n")[2]
            self.assertTrue(section, f"{path.name}: seção {title} não encontrada")
            return re.split(r"^##+ ", section, flags=re.MULTILINE)[0]

        for path, title, words in ((SKILL / "SKILL.md", "### 7. DEPLOY (G6)", "--env production"),
                                   (roles, "### Release", "--env production"), (roles, "### Integrator", "security.scans")):
            with self.subTest(f"{path.name}, {title}"):
                self.assertTrue(words in section_of(path, title), f"a seção não cita {words}")
        integrator = section_of(roles, "### Integrator")
        with self.subTest("comandos do pacote, entre <>, sem a camada secrets"):
            self.assertEqual([c for c in re.findall(r"<[^<>]*>", integrator) if re.search(r"\bsecrets\b", c)], [],
                             "o agente rodaria a varredura de segredos no próprio shell")
        with self.subTest("secrets só pelo gate"):
            told = [line for line in re.split(r"(?<=\.)\s+|\n", integrator)
                    if re.search(r"\bsecrets\b", line) and re.search(r"\bgate\b.*\bG5 --run\b", line)]
            self.assertTrue(any(re.search(r"(?i)\b(only|never|not)\b", line) for line in told),
                            "uma frase deveria dizer que `secrets` só roda por `gate ... G5 --run`")


# ---------------------------------------------------------------- configuração

class ConfigTest(ScansTest):
    def invalid(self) -> dict:
        """rótulo → (configuração, palavra que a mensagem precisa ter: a camada ou, sem camada, a chave)."""
        run = json.dumps(self.cmd("secrets"))
        return {
            "camada desconhecida": ({**self.cmds("secrets"), "container": self.cmd("container")}, "container"),
            **{f"{value!r} sem motivo": ({**self.cmds("secrets"), layer: value}, layer)
               for layer, value in zip(G5_LAYERS, ("N/A", "N/A —", "N/A - ", "N/A:"))},
            "camada em lista": ("security:\n  scans:\n    secrets: [a, b]\n", "secrets"),
            "camada em mapa": (f"security:\n  scans:\n    secrets:\n      run: {run}\n", "secrets"),
            "mapa numa linha só": (f"security:\n  scans: {{secrets: {run}}}\n", "scans"),
            "lista": (f"security:\n  scans:\n    - {run}\n", "scans"),
            "texto": (f"security:\n  scans: {run}\n", "scans"),
            "security numa linha só": (f"security: {{scans: {{secrets: {run}}}}}\n", "security"),
        }

    def test_invalid_configuration_fails_validate(self):
        """SPEC-0133:UT-08 — o `validate` do projeto e o de uma spec proposta reprovam e dizem a camada ou a chave."""
        shapes = ("camada desconhecida", "mapa numa linha só", "lista", "texto", "security numa linha só")
        cases = {label: (scans, (word,)) for label, (scans, word) in self.invalid().items() if label in shapes}
        cases["todas sem motivo"] = (dict(zip(LAYERS, ("N/A", "N/A —", "N/A - ", "N/A:", "N/A"))), LAYERS)
        cases["camadas em lista e em mapa"] = ("security:\n  scans:\n    secrets: [a, b]\n    code:\n      run: a\n",
                                               ("secrets", "code"))
        for label, (scans, words) in cases.items():
            self.p.configure(scans)
            for args in ((), (_BASE["full"],)):
                with self.subTest(label, args=args):
                    out = self.p.validate(*args)
                    self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
                    found = [line for line in errors(out) if "security" in line]
                    for word in words:
                        self.assertTrue(any(re.search(rf"\b{word}\b", line) for line in found), f"sem '{word}': {found}")
                    self.assertFalse([line for line in found if "scans: chave desconhecida" in line],
                                     "`scans` é uma chave do contrato")

    def test_invalid_configuration_never_skips_the_scan_in_silence(self):
        """SPEC-0133:UT-08 — com os outros comandos verdes, o gate reprova ou recusa dizendo a camada: nunca passa."""
        invalid = self.invalid()
        cases = [("G5", label, *invalid[label]) for label in invalid]
        cases += [("G6", label, *invalid[label]) for label in ("camada desconhecida", "mapa numa linha só")]
        cases += [("G6", "dynamic sem motivo", {"dynamic": "N/A"}, "dynamic")]
        for gate, label, scans, word in cases:
            with self.subTest(label, gate=gate):
                self.p.configure(scans, test=self.cmd("test"), smoke_test=self.cmd("smoke_test"))
                out, status, _ = self.gate(gate)
                self.assertNotEqual(out.returncode, 0, out.stdout)
                self.assertNotEqual(status, "PASS")
                self.assertRegex(out.stdout + out.stderr, rf"\b{word}\b", "a mensagem deveria dizer o que corrigir")

    def unread(self, layer) -> dict:
        """rótulo → (bloco `security` com uma linha que o leitor não entende, palavra que o erro pode citar).

        A outra camada, `iac`, é sempre válida: sem a conferência, só a linha com MARK some, e o gate passa."""
        raw = self.cmd(layer)
        run = json.dumps(raw)
        head = f"security:\n  scans:\n    iac: \"{WAIVED}\"\n"
        return {
            **{f"valor em bloco {mark}": (f"{head}    {layer}: {mark}{MARK}\n      {raw}{MARK}\n", layer)
               for mark in (">-", ">", "|", "|-")},
            "valor continuado": (f"{head}    {layer}: {raw}{MARK}\n      --mais{MARK}\n", layer),
            "valor continuado com aspas": (f"{head}    {layer}: {run[:-1]}{MARK}\n      --mais\"{MARK}\n", layer),
            "texto depois das aspas": (f"{head}    {layer}: {run} --mais{MARK}\n", layer),
            "camada entre aspas": (f"{head}    \"{layer}\": {run}{MARK}\n", layer),
            "camada entre aspas simples": (f"{head}    '{layer}': {run}{MARK}\n", layer),
            "scans entre aspas": (f"security:\n  cases: warn\n  \"scans\":{MARK}\n    {layer}: {run}\n", "scans"),
            "security entre aspas": (f"\"security\":{MARK}\n  scans:\n    {layer}: {run}\n", "security"),
            "sem espaço depois dos dois-pontos": (f"{head}    {layer}:{run}{MARK}\n", layer),
            "camada com tabulação": (f"{head}\t{layer}: {run}{MARK}\n", layer),
            "bloco com tabulação": (f"security:\n\tscans:{MARK}\n\t\t{layer}: {run}{MARK}\n", "scans"),
            "camada mais funda que a irmã": (f"{head}      {layer}: {run}{MARK}\n", layer),
            "camada mais rasa que a irmã": (f"{head}   {layer}: {run}{MARK}\n", layer),
            "scans mais fundo que cases": (f"security:\n  cases: warn\n    scans:{MARK}\n      {layer}: {run}\n", "scans"),
            "scans mais raso que cases": (f"security:\n    cases: warn\n  scans:{MARK}\n    {layer}: {run}\n", "scans"),
            "security com recuo": (f" security:{MARK}\n   scans:\n     {layer}: {run}\n", "security"),
            "camada repetida": (f"{head}    {layer}: {run}{MARK}\n    {layer}: \"\"{MARK}\n", layer),
            "scans repetido": (f"security:\n  scans:{MARK}\n    {layer}: {run}\n  scans:{MARK}\n    iac: \"\"\n", "scans"),
            "security repetido": (f"security:{MARK}\n  scans:\n    {layer}: {run}\nsecurity:{MARK}\n  cases: warn\n",
                                  "security"),
            "teste do shell sem aspas": (f"{head}    {layer}: [ -f README.md ] && {raw}{MARK}\n", layer),
            "BOM colado em security": (f"\ufeffsecurity:{MARK}\n  scans:\n    {layer}: {run}\n", "security"),
        }

    def write_marked(self, block, word, **commands):
        """Grava a configuração sem as marcas e devolve o padrão da mensagem: a palavra ou o número de uma linha marcada.
        O bloco que começa com BOM vai para o começo do arquivo, onde um editor o põe."""
        self.p.configure(block, **commands)
        path = self.root / "docs/specs/sdd-config.yml"
        text = path.read_text(encoding="utf-8")
        if block.startswith("\ufeff"):
            text = block + text[:-len(block)]
        lines = [str(n) for n, line in enumerate(text.split("\n"), start=1) if line.endswith(MARK)]
        assert lines, "preparo do teste: nenhuma linha marcada"
        path.write_text(text.replace(MARK, ""), encoding="utf-8")
        return rf"(?<![\w-])(?:{'|'.join([word, *lines])})(?![\w-])"

    def config_errors(self, *ids) -> list:
        """Erros do sdd-config no `validate` do projeto ou da spec, pela função por trás do comando."""
        with mock.patch.dict(os.environ, SDD_CONFIG_HOME=str(_BASE["tmp"] / "user")):
            found = sg.validate(sg.Project(self.root), set(ids) or None)
        return [msg for level, subject, msg in found if level == "ERROR" and subject == "sdd-config"]

    def test_line_the_reader_does_not_understand_fails_validate(self):
        """SPEC-0133:UT-08 — linha de `security` que o leitor descartaria (ACH-01) é erro no `validate` do projeto e no da
        spec proposta, com o número da linha, a chave ou a camada."""
        for label, (block, word) in self.unread("secrets").items():
            pattern = self.write_marked(block, word, test=self.cmd("test"))
            for ids in ((), (_BASE["full"],)):
                with self.subTest(label, ids=ids):
                    self.assertRegex("\n".join(self.config_errors(*ids)), pattern)
        with self.subTest("pela CLI"):
            self.assertEqual([self.p.validate(*ids).returncode for ids in ((), (_BASE["full"],))], [1, 1])

    def test_line_the_reader_does_not_understand_never_passes_the_gate(self):
        """SPEC-0133:UT-08 — com a mesma linha (ACH-01), o gate não passa, diz onde está e não roda nada no lugar dela."""
        g5, g6 = self.unread("secrets"), self.unread("dynamic")
        cases = [("G5", label, {"security_scan": self.cmd("security_scan")}) for label in g5]
        cases += [("G5", label, {}) for label in ("valor em bloco >-", "camada com tabulação", "security entre aspas")]
        cases += [("G6", label, {}) for label in ("valor em bloco >-", "valor continuado", "camada entre aspas",
                                                 "bloco com tabulação", "scans mais fundo que cases", "camada repetida",
                                                 "security repetido")]
        before = sorted(os.listdir(self.root))
        for gate, label, scan in cases:
            with self.subTest(label, gate=gate, security_scan=bool(scan)):
                block, word = (g5 if gate == "G5" else g6)[label]
                pattern = self.write_marked(block, word, test=self.cmd("test"), smoke_test=self.cmd("smoke_test"), **scan)
                out, status, _ = self.gate(gate)
                ran, created = set(self.ran()), sorted(set(os.listdir(self.root)) - set(before))
                for name in created:
                    (self.root / name).unlink()
                self.assertEqual((ran & set(LAYERS), created), (set(), []), "nada roda no lugar da linha que não foi entendida")
                self.assertNotEqual(out.returncode, 0, out.stdout)
                self.assertNotEqual(status, "PASS")
                self.assertRegex(out.stdout + out.stderr, pattern)

    def test_formats_that_stay_valid(self):
        """SPEC-0133:UT-08 — o que o leitor entende continua sem erro e roda: comentário, linha em branco, recuo de 2 ou
        4, CRLF e comando com `#`, `:`, aspas, `|` e `>`."""
        text = "a#b http://c:1 \"d: e\" | f > g"
        quoted, plain = self.cmd("dependencies", 0, text), self.cmd("code", 0, "a#b http://c:1 \"d\" | f > g")
        single = self.cmd("iac", 0, text).replace("'", "''")
        block = ("# security: comentário antes\nsecurity:   # comentário\n\n  # recuo do bloco\n  cases: warn  # off | warn\n"
                 "# sem recuo\n  extra:\n    agenda: \"reserva: de horário # 1\"\n  waived:  # dispensas\n"
                 "    dinheiro: 'o produto não recebe: nada'\n  scans:  # camadas\n        # recuo maior\n"
                 f"    secrets: {json.dumps(self.cmd('secrets'))}   # \"aspas\" e: dois-pontos\n   \n"
                 f"    dependencies: {json.dumps(quoted)}\n    code: {plain}  # fim\n\n    iac: '{single}'\n"
                 "    dynamic:   # sem comando ainda\n")
        after = "pillars:\n  extra:\n    custo: \"Custo\"\n    security: \"Segurança\"\n    scans: \"Varreduras\"\n"
        after += "notas: >-\n  fora de security, nada muda: hoje é aceito\n\"outra\":1\n"
        wide = re.sub(r"^ +(?=\S)", lambda m: m.group() * 2, block, flags=re.MULTILINE)
        path = self.root / "docs/specs/sdd-config.yml"
        for label, body, newline in (("recuo de 2", block + after, "\n"), ("recuo de 4", wide + after, "\n"),
                                     ("CRLF", block + after, "\r\n"), ("sem quebra no fim", block.rstrip(), "\n")):
            with self.subTest(label):
                path.write_bytes((BASE_CONFIG + body).replace("\n", newline).encode("utf-8"))
                self.assertEqual((self.config_errors(), self.config_errors(_BASE["full"])), ([], []))
                evidence = self.passes("G5")
                self.assertEqual(self.ran(), list(G5_LAYERS))
                for shown in (f"dependencies exit 0 ({text})", "code exit 0 (a#b http://c:1 \"d\" | f > g)", f"iac exit 0 ({text})"):
                    self.assertIn(shown, evidence, "o comando chega inteiro ao shell")
        for label, body in {"tudo vazio": "security:\n  cases: fail\n  extra: {}  # nenhum\n  waived: {}\n  scans: {}\n",
                            "security sem valor": "security:\n", "security: {}": "security: {}\n"}.items():
            with self.subTest(label):
                path.write_text(BASE_CONFIG + body, encoding="utf-8")
                self.assertEqual(self.config_errors(), [])
        with self.subTest("teste do shell entre aspas"):
            self.p.configure({"secrets": f"[ -f README.md ] && {self.cmd('secrets')}"})
            self.assertEqual(self.config_errors(), [])
            self.passes("G5")
            self.assertEqual(self.ran(), ["secrets"])
        with self.subTest("configuração deste repositório"):
            own = SKILL.parent.parent / "docs/specs/sdd-config.yml"
            if not own.exists():
                self.skipTest("a skill está fora do repositório dela")
            shutil.copy(own, path)
            self.assertEqual([msg for msg in self.config_errors() if "security" in msg or "linha" in msg], [])

    def test_valid_configuration_has_no_error(self):
        """SPEC-0133:UT-08 — a configuração do contrato, a vazia e a do modelo passam no `validate`."""
        template = CONFIG_TEMPLATE.read_text(encoding="utf-8")
        scans = (sg.parse_yaml_subset(template).get("security") or {}).get("scans")
        self.p.configure()
        baseline = errors(self.p.validate())
        cases = {"contrato": {**self.cmds("secrets", "dependencies", "dynamic"), "code": "", "iac": WAIVED},
                 "scans: {}": "security:\n  scans: {}\n", "scans sem valor": "security:\n  scans:\n  cases: warn\n",
                 "vazias": dict.fromkeys(LAYERS, "")}
        for label, config in cases.items():
            with self.subTest(label):
                self.p.configure(config)
                self.assertEqual(errors(self.p.validate()), baseline)
        with self.subTest("modelo do sdd-config"):
            self.assertIsInstance(scans, dict, "sdd-config.template.yml deveria trazer security.scans")
            self.assertEqual(set(scans), set(LAYERS), "o modelo deveria trazer as cinco camadas")
            (self.root / "docs/specs/sdd-config.yml").write_text(template, encoding="utf-8")
            self.assertEqual([line for line in errors(self.p.validate()) if "sdd-config" in line], [])

    def test_reference_covers_every_layer_and_the_pinning_rule(self):
        """SPEC-0133:UT-08 — references/security.md explica `security.scans`, cada camada e a regra de fixar a versão."""
        text = CATALOG.read_text(encoding="utf-8")
        for name in ("security.scans", *LAYERS):
            with self.subTest(name=name):
                self.assertTrue(f"`{name}`" in text, f"security.md não cita `{name}`")
        for word in ("pin", "hash"):  # a referência é em inglês: "pin the tool by version or hash"
            with self.subTest(word=word):
                self.assertTrue(re.search(rf"\b{word}", text, re.IGNORECASE), f"security.md não diz '{word}'")


# ---------------------------------------------------------------- IT

class FlowTest(ScansTest):
    def scans(self) -> dict:
        return {**self.cmds("secrets", "dependencies", "dynamic"), "code": "", "iac": WAIVED}

    def assert_g5_evidence(self, evidence):
        self.assertIn("secrets exit 0", evidence)
        self.assertIn("dependencies exit 0", evidence)
        self.assertEqual(layers_in(evidence, MISSING), {"code"}, evidence)
        self.assertEqual(layers_in(evidence, "dispensada"), {"iac"}, evidence)
        self.assertIn(REASON, evidence)

    def step(self, sid, gate, *args) -> str:
        """Roda o gate como na entrega, sem preparar os anteriores, e devolve a evidência gravada."""
        out = self.p.run("gate", sid, gate, *args)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        status, evidence = gate_row(self.p.path(sid), gate)
        self.assertEqual(status, "PASS")
        return evidence

    def test_gates_record_what_ran_what_is_missing_and_what_was_waived(self):
        """SPEC-0133:IT-01 — do G5 ao G6 de produção, a spec guarda o que rodou, na pasta do `--cwd`, e o que não rodou."""
        worktree = self.tmp / "wt"
        git(self.root, "worktree", "add", "-q", "--detach", str(worktree))
        self.p.configure(self.scans(), test=self.cmd("test"), smoke_test=self.cmd("smoke_test"))
        for tier in TIERS:
            with self.subTest(tier=tier):
                sid = _BASE[tier]
                path = self.p.path(sid)
                self.p.set(sid, status="in-progress", approved_by="t", approved_at="today")
                pass_until(path, "G5")
                before = errors(self.p.validate(sid))
                self.assert_g5_evidence(self.step(sid, "G5", "--run", "--cwd", str(worktree)))
                self.assertEqual(self.runs(), [(name, str(worktree)) for name in ("test", "secrets", "dependencies")],
                                 "a varredura olha a mesma pasta que os testes")
                self.step(sid, "H2", "--by", "t")
                self.assertIn("dynamic exit 0", self.step(sid, "G6", "--run"))
                self.assertEqual(self.ran(), ["smoke_test", "dynamic"])
                self.assertNotIn("dynamic exit", self.step(sid, "G6", "--run", "--env", "production"))
                self.assertEqual(self.ran(), ["smoke_test"])
                self.assert_g5_evidence(gate_row(path, "G5")[1])
                self.assertEqual(errors(self.p.validate(sid)), before, "a evidência não pode quebrar a spec")

    def test_private_mode_records_the_same_evidence(self):
        """SPEC-0133:IT-01 — no modo privado as camadas rodam depois do `ci`, e nada é escrito no repositório do time."""
        e = PrivateEnv(self.tmp / "privado")
        e.init()
        self.assertEqual(e.run("new", "--tier", "lite", "--title", "Corrige soma").returncode, 0)
        path = next((e.spec_root / "specs").glob("SPEC-0001-*.md"))
        commands = self.cmds("test", "ci", "smoke_test")
        (e.spec_root / "sdd-config.yml").write_text(
            BASE_CONFIG + "".join(f"{k}: {json.dumps(v)}\n" for k, v in commands.items()) + yaml_block(self.scans()),
            encoding="utf-8")
        subprocess.run(["git", "switch", "-q", "-c", "fix/soma"], cwd=e.repo, env=e.env, check=True)
        commit_file(e, "src/a.py", "x = 1\n", "corrige soma")
        for gate, expected in (("G5", ["test", "ci", "secrets", "dependencies"]), ("G6", ["smoke_test", "dynamic"])):
            pass_until(path, gate)
            out = e.run("gate", "SPEC-0001", gate, "--run")
            status, evidence = gate_row(path, gate)
            self.assertEqual((out.returncode, status), (0, "PASS"), out.stdout + out.stderr)
            self.assertEqual(self.ran(), expected)
            if gate == "G5":
                self.assert_g5_evidence(evidence)
        self.assertEqual(e.repo_status(), "")


if __name__ == "__main__":
    unittest.main()
