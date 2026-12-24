"""As suítes do sdd-config.yml são as mesmas que o CI roda (SPEC-0126).

Run: python3 -m unittest discover -s tests/plugin -p test_ci_suites.py

O G1 e o G2 rodam só as suítes de `test_suites` ligadas à mudança; a prova completa fica no G5 e no CI. Uma suíte que
só existe num dos lados deixa um buraco: fora do CI, ninguém a roda no PR; fora do `test_suites`, a seleção não a vê.

A comparação é pelo comando: `python3` e `python` são o mesmo, e o `-v` do CI não conta. Suíte com `run` vazio não tem o
que rodar e fica de fora. A leitura dos dois arquivos é só do trecho necessário, sem PyYAML (ADR-0001).
"""
import json
import re
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
