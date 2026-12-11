"""store do vault.py como processo, num pseudo-terminal e fora dele (SPEC-0116: IT-01).
Run: python3 -m unittest discover -s skills/neutrino-vault/tests -p test_store_cli.py

- Dentro de um pty (`pty.fork`, só POSIX): o `keepassxc-cli` falso do PATH recebe o argv do contrato com o stdin em
  TTY, e o stdout tem "ref: keepass://Trabalho/Sistema X".
- Sem pty (subprocess com pipes): exit 3, a linha de comando no stdout e a CLI falsa não é chamada.

Isolamento: VAULT_CONFIG_HOME, HOME e PATH temporários (vault_support.Sandbox); nunca o KeePassXC real.
"""
import os
import shlex
import subprocess
import sys
import unittest

from fakes import make_store_cli, recorded_calls, run_in_pty
from vault_support import SCRIPT, Sandbox, require_script

ARGS = ["store", "--group", "Trabalho", "--title", "Sistema X", "--username", "u", "--prompt"]
NO_TTY = "store precisa de um terminal interativo"


class StoreProcessTest(unittest.TestCase):
    def setUp(self):
        require_script()
        self.sandbox = Sandbox(self)
        make_store_cli(self.sandbox.bin)
        self.database = self.sandbox.database()
        self.sandbox.minimal_config(database=self.database)

    @unittest.skipUnless(os.name == "posix", "pty.fork só existe em POSIX")
    def test_store_inside_a_pty_reaches_the_manager_with_a_tty(self):
        """SPEC-0116:IT-01 (dentro do pty: argv do contrato, stdin em TTY e ref no stdout)"""  # SPEC-0116:IT-01
        sb = self.sandbox
        code, text = run_in_pty([sys.executable, str(SCRIPT), *ARGS], sb.env(), cwd=sb.root, timeout=60)
        self.assertEqual(code, 0, text)
        self.assertIn("ref: keepass://Trabalho/Sistema X", text)
        self.assertEqual(recorded_calls(sb.bin),
                         [{"argv": ["add", "-u", "u", "-p", str(self.database), "Trabalho/Sistema X"],
                           "stdin_tty": True}])

    def test_store_without_a_pty_exits_3_and_never_calls_the_manager(self):
        """SPEC-0116:IT-01 (subprocess com pipes: exit 3, comando impresso, CLI falsa não chamada)"""
        # SPEC-0116:IT-01
        sb = self.sandbox
        result = subprocess.run([sys.executable, str(SCRIPT), *ARGS], cwd=str(sb.root), env=sb.env(), input="",
                                capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn(NO_TTY, result.stderr)
        tokens = shlex.split(result.stdout.strip()) if result.stdout.strip() else []
        self.assertIn(str(SCRIPT), tokens, f"a linha de comando não tem o vault.py: {result.stdout!r}")
        self.assertEqual(recorded_calls(sb.bin), [], "a CLI falsa foi chamada sem terminal")


if __name__ == "__main__":
    unittest.main()
