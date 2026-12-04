"""Testes de arquitetura da neutrino-vault (ADR-0028, SPEC-0115:UT-07).
Run: python3 -m unittest discover -s skills/neutrino-vault/tests -p test_architecture.py

Cada regra (vault_architecture_rules.py) é testada contra um exemplo que a viola e contra o scripts/vault.py real:
- arquivo único, só biblioteca padrão, nenhum módulo de rede;
- nenhum import de outra skill nem de tools/, nem caminho para elas;
- processo externo só em run_adapter (que existe e roda o processo), nunca shell=True;
- nenhuma operação `show`, `export` ou `attachment-export` em `operations` de algum adaptador;
- nenhuma leitura de segredo: input(, getpass, sys.stdin (read, readline, readlines, iteração) nem opção de linha
  de comando para o valor (ADR-0028, Confirmação: "por argumento");
- variável de ambiente só VAULT_CONFIG_HOME, HOME, USERPROFILE, PATH e PATHEXT.
"""
import unittest

from vault_architecture_rules import (
    adapter_operations,
    cross_skill_path_findings,
    environment_findings,
    forbidden_operation_findings,
    import_findings,
    run_adapter_problems,
    secret_argument_findings,
    secret_input_findings,
    shell_findings,
    subprocess_findings,
)
from vault_support import SCRIPT

NAME = "scripts/vault.py"


def report(findings):
    return "\n".join(findings)


def lines(findings):
    return [int(f.split(" — ")[0].rsplit(":", 1)[1]) for f in findings]


def script_source():
    if not SCRIPT.exists():
        raise AssertionError(f"{NAME} não existe (SPEC-0115)")
    return SCRIPT.read_text(encoding="utf-8")


class ViolatingExamplesTest(unittest.TestCase):
    def test_network_third_party_and_cross_skill_imports_are_reported(self):
        """SPEC-0115:UT-07 (import de socket, de terceiros e de outra skill)"""  # SPEC-0115:UT-07
        source = (
            "import os\n"                          # 1
            "import socket\n"                      # 2
            "import requests\n"                    # 3
            "import brain\n"                       # 4
            "from atlas import load_config\n"      # 5
            "import spec_graph\n"                  # 6
            "from urllib.request import urlopen\n"  # 7
            "from . import helpers\n"              # 8
            "import json\n"                        # 9
        )
        findings = import_findings(source, NAME)
        self.assertEqual(lines(findings), [2, 3, 4, 5, 6, 7, 8], report(findings))
        self.assertIn("rede", findings[0])
        self.assertIn("biblioteca padrão", findings[1])
        self.assertIn("entre skills", findings[2])
        self.assertIn("entre skills", findings[3])

    def test_paths_to_other_skills_are_reported(self):
        """SPEC-0115:UT-07 (caminho para outra skill ou tools/)"""  # SPEC-0115:UT-07
        source = ('"""Docstring que cita a photon-brain não conta."""\n'
                  'import sys\n'
                  'sys.path.insert(0, "../photon-brain/scripts")\n'
                  'X = "tools/sdd/spec_graph.py"\n'
                  'Y = "skills/boson-atlas/scripts/atlas.py"\n'
                  'OK = "config.yml"\n')
        findings = cross_skill_path_findings(source, NAME)
        self.assertEqual(lines(findings), [3, 4, 5], report(findings))

    def test_process_outside_run_adapter_and_shell_are_reported(self):
        """SPEC-0115:UT-07 (subprocess fora de run_adapter)"""  # SPEC-0115:UT-07
        source = (
            "import os\n"                                                   # 1
            "import subprocess\n"                                           # 2
            "def run_adapter(adapter, operation, args, interactive):\n"     # 3
            "    return subprocess.run(['x', 'y'], timeout=10)\n"           # 4
            "def doctor():\n"                                               # 5
            "    subprocess.run(['keepassxc-cli', '--version'])\n"          # 6
            "def other():\n"                                                # 7
            "    os.system('keepassxc-cli show')\n"                         # 8
            "from subprocess import check_output\n"                         # 9
            "def shelled():\n"                                              # 10
            "    return run_adapter_shell('x', shell=True)\n"               # 11
        )
        findings = subprocess_findings(source, NAME)
        self.assertEqual(lines(findings), [6, 8, 9], report(findings))
        self.assertIn("doctor", findings[0])
        shell = shell_findings(source, NAME)
        self.assertEqual(lines(shell), [11], report(shell))
        self.assertEqual(run_adapter_problems(source), [])
        self.assertTrue(run_adapter_problems("def run_adapter():\n    return 1\n"))
        self.assertTrue(run_adapter_problems("import subprocess\ndef run():\n    subprocess.run(['x'])\n"))

    def test_forbidden_operations_in_the_adapter_table_are_reported(self):
        """SPEC-0115:UT-07 ("show", "export" ou "attachment-export" em operations)"""  # SPEC-0115:UT-07
        source = (
            "ADAPTERS = {\n"                                                        # 1
            "    'keepassxc': {\n"                                                  # 2
            "        'scheme': 'keepass',\n"                                        # 3
            "        'operations': {\n"                                             # 4
            "            'version': '--version',\n"                                 # 5
            "            'clip': 'clip',\n"                                         # 6
            "            'reveal': 'show',\n"                                       # 7
            "            'export': 'export',\n"                                     # 8
            "            'files': ['attachment-export', '--stdout'],\n"             # 9
            "        },\n"                                                          # 10
            "    },\n"                                                              # 11
            "}\n"                                                                   # 12
            "ADAPTERS['outro'] = {'operations': {'dump': 'show'}}\n"                # 13
            "HELP = 'o comando show nunca entra'\n"                                 # 14
        )
        findings = forbidden_operation_findings(source, NAME)
        self.assertEqual(lines(findings), [7, 8, 8, 9, 13], report(findings))
        clean = "ADAPTERS = {'keepassxc': {'operations': {'version': '--version', 'add': 'add'}}}\n"
        self.assertEqual(forbidden_operation_findings(clean, NAME), [])

    def test_reading_a_secret_from_stdin_input_or_getpass_is_reported(self):
        """SPEC-0115:UT-07 (input(, getpass, sys.stdin read/readline/readlines/iteração)"""  # SPEC-0115:UT-07
        source = (
            "import sys\n"                                 # 1
            "import getpass\n"                             # 2
            "def a():\n"                                   # 3
            "    return input('senha: ')\n"                # 4
            "def b():\n"                                   # 5
            "    return getpass.getpass()\n"               # 6
            "def c():\n"                                   # 7
            "    return sys.stdin.read()\n"                # 8
            "def d():\n"                                   # 9
            "    return sys.stdin.readline()\n"            # 10
            "def e():\n"                                   # 11
            "    return sys.stdin.readlines()\n"           # 12
            "def f():\n"                                   # 13
            "    for line in sys.stdin:\n"                 # 14
            "        return line\n"                        # 15
            "def g():\n"                                   # 16
            "    return [x for x in sys.stdin]\n"          # 17
            "def h():\n"                                   # 18
            "    return sys.stdin.isatty()\n"              # 19
            "from getpass import getpass as gp\n"          # 20
        )
        findings = secret_input_findings(source, NAME)
        found = sorted(set(lines(findings)))
        self.assertEqual(found, [2, 4, 6, 8, 10, 12, 14, 17, 20], report(findings))

    def test_option_for_a_secret_value_is_reported(self):
        """SPEC-0115:UT-07 (ADR-0028: leitura de valor de segredo por argumento)"""  # SPEC-0115:UT-07
        source = (
            "import argparse\n"                                            # 1
            "p = argparse.ArgumentParser()\n"                              # 2
            "p.add_argument('--database')\n"                               # 3
            "p.add_argument('--password')\n"                               # 4
            "p.add_argument('--key-file')\n"                               # 5
            "p.add_argument('--secret-value')\n"                           # 6
            "p.add_argument('--clip-seconds', type=int)\n"                 # 7
            "p.add_argument('-t', '--token')\n"                            # 8
            "p.add_argument('--x', dest='master_password')\n"              # 9
        )
        findings = secret_argument_findings(source, NAME)
        self.assertEqual(sorted(set(lines(findings))), [4, 6, 8, 9], report(findings))

    def test_environment_outside_the_allowed_names_is_reported(self):
        """SPEC-0115:UT-07 (variável de ambiente fora de VAULT_CONFIG_HOME, HOME, USERPROFILE, PATH, PATHEXT)"""
        # SPEC-0115:UT-07
        source = (
            "import os\n"                                            # 1
            "a = os.environ.get('VAULT_CONFIG_HOME')\n"              # 2
            "b = os.environ['HOME']\n"                               # 3
            "c = os.getenv('USERPROFILE')\n"                         # 4
            "d = os.environ.get('PATH', '') + os.getenv('PATHEXT', '')\n"  # 5
            "e = os.environ.get('KEEPASS_PASSWORD')\n"               # 6
            "f = os.getenv('VAULT_SECRET')\n"                        # 7
            "g = os.environ['TOKEN']\n"                              # 8
            "name = 'X'\n"                                           # 9
            "h = os.environ.get(name)\n"                             # 10
            "i = dict(os.environ)\n"                                 # 11
            "j = 'PIN' in os.environ\n"                              # 12
            "k = 'HOME' in os.environ\n"                             # 13
        )
        findings = environment_findings(source, NAME)
        self.assertEqual(sorted(set(lines(findings))), [6, 7, 8, 10, 11, 12], report(findings))


class RealVaultTest(unittest.TestCase):
    def test_vault_is_a_single_file_with_only_the_standard_library(self):
        """SPEC-0115:UT-07 (código real: arquivo único, stdlib, sem rede, sem outra skill)"""  # SPEC-0115:UT-07
        source = script_source()
        others = sorted(p.name for p in SCRIPT.parent.glob("*.py") if p != SCRIPT)
        self.assertEqual(others, [], "scripts/ deve ter só vault.py (arquivo único)")
        findings = import_findings(source, NAME) + cross_skill_path_findings(source, NAME)
        self.assertEqual(findings, [], report(findings))

    def test_vault_runs_processes_only_in_run_adapter_without_shell(self):
        """SPEC-0115:UT-07 (código real: subprocess só em run_adapter, que existe; nunca shell)"""  # SPEC-0115:UT-07
        source = script_source()
        self.assertEqual(run_adapter_problems(source), [])
        findings = subprocess_findings(source, NAME) + shell_findings(source, NAME)
        self.assertEqual(findings, [], report(findings))

    def test_vault_adapter_table_has_no_forbidden_operation(self):
        """SPEC-0115:UT-07 (código real: ADAPTERS literal, sem show/export/attachment-export)"""  # SPEC-0115:UT-07
        source = script_source()
        operations = adapter_operations(source)
        self.assertIn("keepassxc", operations, "ADAPTERS não é uma tabela literal com keepassxc")
        self.assertEqual(sorted(operations["keepassxc"]), ["add", "clip", "search", "version"], operations)
        findings = forbidden_operation_findings(source, NAME)
        self.assertEqual(findings, [], report(findings))

    def test_vault_never_reads_a_secret(self):
        """SPEC-0115:UT-07 (código real: sem stdin, input, getpass, opção de segredo nem ambiente fora da lista)"""
        # SPEC-0115:UT-07
        source = script_source()
        findings = (secret_input_findings(source, NAME) + secret_argument_findings(source, NAME)
                    + environment_findings(source, NAME))
        self.assertEqual(findings, [], report(findings))


if __name__ == "__main__":
    unittest.main()
