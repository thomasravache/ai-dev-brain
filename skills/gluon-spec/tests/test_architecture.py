"""Testes de arquitetura da skill (ADR-0001 e ADR-0029). Run: python3 -m unittest discover -s tests -p test_architecture.py

Cada regra é testada contra um exemplo que a viola e contra o código real (guarda).
"""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

from architecture_rules import (
    adapter_findings,
    agent_findings,
    import_findings,
    kill_by_name_findings,
    subprocess_findings,
    system_findings,
    vendor_copy_findings,
)

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "spec_graph.py"
MACHINE = SKILL / "scripts" / "machine.py"
SKILLS_ROOT = SKILL.parent
# Únicas funções que podem abrir processos: git e o comando que o projeto declara no sdd-config (gate --run).
ALLOWED_PROCESS_FUNCTIONS = ("run_git", "run_shell")


def report(findings):
    return "\n".join(findings)


class ImportRulesTest(unittest.TestCase):
    def test_third_party_and_local_imports_are_reported(self):
        """SPEC-0001:UT-01"""
        source = "import os\nimport yaml\nfrom helpers import x\n"
        findings = import_findings(source, "scripts/spec_graph.py", local_modules=["helpers"])
        self.assertEqual(len(findings), 2, report(findings))
        self.assertIn("scripts/spec_graph.py:2", findings[0])
        self.assertIn("'yaml'", findings[0])
        self.assertIn("scripts/spec_graph.py:3", findings[1])
        self.assertIn("'helpers'", findings[1])
        self.assertIn("arquivo único", findings[1])

    def test_modules_of_another_system_without_the_list_of_names(self):
        """SPEC-0137:UT-01 — no Python 3.9 não há `sys.stdlib_module_names`, e o `find_spec` não acha o módulo padrão que só existe em
        outro sistema: ele é aceito do mesmo jeito, e o pacote de terceiro continua apontado."""
        real = importlib.util.find_spec
        system_only = ("msvcrt", "winreg", "winsound", "_winapi", "fcntl", "termios", "pwd", "grp", "resource")
        source = "".join(f"import {name}\n" for name in ("json", *system_only, "pacote_de_terceiro"))
        with mock.patch.object(sys, "stdlib_module_names", None, create=True), \
                mock.patch.object(sys, "builtin_module_names", ("sys",)), \
                mock.patch.object(importlib.util, "find_spec", lambda name: None if name in system_only else real(name)):
            findings = import_findings(source, "x.py")
        self.assertEqual(len(findings), 1, report(findings))
        self.assertIn("'pacote_de_terceiro'", findings[0])

    def test_script_imports_only_standard_library(self):
        """SPEC-0001:UT-02 (guarda)"""
        local = [p.stem for p in SCRIPT.parent.glob("*.py") if p != SCRIPT]
        findings = import_findings(SCRIPT.read_text(encoding="utf-8"), "scripts/spec_graph.py", local_modules=local)
        self.assertEqual(findings, [], report(findings))


class ProcessRulesTest(unittest.TestCase):
    def test_process_outside_allowed_functions_is_reported(self):
        """SPEC-0001:UT-03"""
        source = (
            "import subprocess\n"
            "def run_git(root, *args):\n"
            "    return subprocess.run(['git', *args])\n"
            "def open_pr():\n"
            "    subprocess.run(['gh', 'pr', 'list'])\n"
        )
        findings = subprocess_findings(source, "scripts/spec_graph.py", ALLOWED_PROCESS_FUNCTIONS)
        self.assertEqual(len(findings), 1, report(findings))
        self.assertIn("scripts/spec_graph.py:5", findings[0])
        self.assertIn("open_pr", findings[0])

    def test_script_runs_only_git_and_configured_commands(self):
        """SPEC-0001:UT-04 (guarda)"""
        findings = subprocess_findings(SCRIPT.read_text(encoding="utf-8"), "scripts/spec_graph.py",
                                       ALLOWED_PROCESS_FUNCTIONS)
        self.assertEqual(findings, [], report(findings))


class VendorCopyRulesTest(unittest.TestCase):
    def test_loading_the_vendored_copy_is_reported_and_citing_its_path_is_not(self):
        """SPEC-0001:UT-05"""
        source = (
            "import sys\n"
            "from tools.sdd import spec_graph\n"
            "sys.path.insert(0, \"tools/sdd\")\n"
        )
        findings = vendor_copy_findings(source, "tests/x.py")
        self.assertEqual(len(findings), 2, report(findings))
        self.assertIn("tests/x.py:2", findings[0])
        self.assertIn("tests/x.py:3", findings[1])
        self.assertEqual(vendor_copy_findings('VENDORED_TOOL = "tools/sdd/spec_graph.py"\n', "s.py"), [])

    def test_skills_never_load_the_vendored_copy(self):
        """SPEC-0001:UT-06 (guarda)"""
        findings = []
        for path in sorted(SKILLS_ROOT.rglob("*.py")):
            rel = path.relative_to(SKILLS_ROOT.parent).as_posix()
            findings += vendor_copy_findings(path.read_text(encoding="utf-8"), rel)
        self.assertEqual(findings, [], report(findings))


class MachineRulesTest(unittest.TestCase):
    """O machine.py é o adaptador: conhece o núcleo, e o núcleo não o conhece (ADR-0029; SPEC-0137, esclarecimento m)."""

    def test_only_the_core_can_be_imported(self):
        """SPEC-0137:UT-01 (guarda) — a regra aceita o spec_graph e aponta terceiros, outro módulo local e import relativo."""
        source = "import os\nimport spec_graph as sg\nimport psutil\nfrom helpers import x\nfrom . import spec_graph\n"
        findings = import_findings(source, "scripts/machine.py", ["spec_graph", "helpers"], allowed=["spec_graph"])
        self.assertEqual(len(findings), 3, report(findings))
        for finding, number, name in zip(findings, (3, 4, 5), ("psutil", "helpers", ".")):
            self.assertIn(f"scripts/machine.py:{number}", finding)
            self.assertIn(f"'{name}", finding)

    def test_the_script_follows_the_rules(self):
        """SPEC-0137:UT-01 — o machine.py só importa a biblioteca padrão e o spec_graph.py, que ele usa, e não encerra por nome."""
        self.assertTrue(MACHINE.is_file(), "scripts/machine.py ainda não existe")
        source = MACHINE.read_text(encoding="utf-8")
        local = [path.stem for path in MACHINE.parent.glob("*.py") if path != MACHINE]
        findings = import_findings(source, "scripts/machine.py", local, allowed=["spec_graph"])
        findings += kill_by_name_findings(source, "scripts/machine.py")
        self.assertEqual(findings, [], report(findings))
        self.assertRegex(source, r"(?m)^\s*(?:import|from) spec_graph\b", "lê configuração, mandato e pasta do git pelo núcleo")

    def test_citations_are_reported(self):
        """SPEC-0137:UT-01 (guarda) — sistema, programa de sistema, adaptador e encerrar por nome são apontados; o resto, não."""
        for text in ("# no Linux", "roda no macOS", "if sys.platform:", "x = platform.system()", '["systemd-inhibit"]', "open('/proc/meminfo')",
                     "caffeinate -i", "No Windows, use"):
            with self.subTest(text):
                self.assertTrue(system_findings(f"a\n{text}\n", "x.py"))
                self.assertIn("x.py:2", system_findings(f"a\n{text}\n", "x.py")[0])
        for text in ("import machine\n", "from machine import check\n", 'help="machine.py check"'):
            self.assertEqual(len(adapter_findings(text, "x.py")), 1, text)
        for text in ('config.get("machine")', '"machine.log"', "# process state machine", "machine:\n  max_swap_pct: 90"):
            self.assertEqual(system_findings(text, "x.py") + adapter_findings(text, "x.py"), [], text)
        self.assertEqual(len(kill_by_name_findings("a\nrun(['pkill', 'agente'])", "x.py")), 1)

    def test_the_core_does_not_know_the_system(self):
        """SPEC-0137:UT-01 (guarda) — o spec_graph.py não cita o machine.py, e nem ele nem o SKILL.md citam sistema operacional."""
        source = SCRIPT.read_text(encoding="utf-8")
        findings = adapter_findings(source, "scripts/spec_graph.py") + system_findings(source, "scripts/spec_graph.py")
        findings += system_findings((SKILL / "SKILL.md").read_text(encoding="utf-8"), "SKILL.md")
        self.assertEqual(findings, [], report(findings))


class AgentRulesTest(unittest.TestCase):
    """O hook de parada e o `/fermion:autopilot` conhecem o núcleo, e o núcleo não os conhece (ADR-0029)."""

    def test_citations_are_reported(self):
        """SPEC-0130:UT-04 (guarda) — hook, comando e agente são apontados; o que o núcleo já conhece, não."""
        for text in ("rode hooks/stop.py", "veja hooks.json", "/fermion:deliver", "o comando autopilot", "# no Claude Code", "SubagentStop",
                     'data["stop_hook_active"]', 'os.environ["CLAUDE_PLUGIN_ROOT"]', "claude -p continue"):
            with self.subTest(text):
                self.assertTrue(agent_findings(f"a\n{text}\n", "x.py"))
                self.assertIn("x.py:2", agent_findings(f"a\n{text}\n", "x.py")[0])
        for text in ('AGENT_FILES = ("AGENTS.md", "CLAUDE.md")', 'os.environ.get("CLAUDE_CONFIG_DIR")', "mandate stop --by ana",
                     "hook pre-push", "Claude Code lê CLAUDE.md e Gemini lê GEMINI.md"):
            self.assertEqual(agent_findings(text, "x.py"), [], text)

    def test_the_scripts_do_not_know_the_agent(self):
        """SPEC-0130:UT-04 (guarda) — nenhum script da skill cita o hook, o comando nem o Claude Code."""
        findings = [finding for path in sorted(SCRIPT.parent.glob("*.py"))
                    for finding in agent_findings(path.read_text(encoding="utf-8"), f"scripts/{path.name}")]
        self.assertEqual(findings, [], report(findings))


if __name__ == "__main__":
    unittest.main()
