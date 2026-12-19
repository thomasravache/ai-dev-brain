"""copy e find do vault.py como processo, num pseudo-terminal e fora dele (SPEC-0117: IT-01).
Run: python3 -m unittest discover -s skills/neutrino-vault/tests -p test_copy_find_cli.py

- Dentro de um pty (`pty.fork`, só POSIX): `copy keepass://Trabalho/Sistema X` faz o `keepassxc-cli` falso receber
  `clip -a password <DB> Trabalho/Sistema X 10` com o stdin em TTY e imprime a frase de cópia; `find sistema` imprime
  só os caminhos que a CLI falsa devolveu.
- Sem pty (subprocess com pipes): os dois saem com 3 e a CLI falsa não é chamada.

Isolamento: VAULT_CONFIG_HOME, HOME e PATH temporários (vault_support.Sandbox); nunca o KeePassXC real nem a área de
transferência real.
"""
import os
import shlex
import subprocess
import sys
import unittest

from fakes import STDOUT_ENV, make_store_cli, recorded_calls, run_in_pty
from vault_support import SCRIPT, Sandbox, require_script

ENTRY = "Trabalho/Sistema X"
SEARCH_OUTPUT = "/Trabalho/Sistema X\n/Trabalho/Sistema Y\n" + "Pass" + "word: " + "abc" + "\n"
COMMANDS = (["copy", "keepass://" + ENTRY], ["find", "sistema"])


class CopyFindProcessTest(unittest.TestCase):
    def setUp(self):
        require_script()
        self.sandbox = Sandbox(self)
        make_store_cli(self.sandbox.bin)
        self.database = self.sandbox.database()
        self.sandbox.minimal_config(database=self.database)

    def pty(self, *args, extra=None):
        sb = self.sandbox
        return run_in_pty([sys.executable, str(SCRIPT), *args], sb.env(extra=extra), cwd=sb.root, timeout=60)

    @unittest.skipUnless(os.name == "posix", "pty.fork só existe em POSIX")
    def test_copy_inside_a_pty_reaches_the_manager_with_a_tty(self):
        """SPEC-0117:IT-01 (copy no pty: argv clip do contrato, stdin em TTY e a frase de cópia)"""
        # SPEC-0117:IT-01
        code, text = self.pty("copy", "keepass://" + ENTRY)
        self.assertEqual(code, 0, text)
        self.assertIn(f"copiado: password de {ENTRY} (a área de transferência limpa em 10 s)", text)
        self.assertEqual(recorded_calls(self.sandbox.bin),
                         [{"argv": ["clip", "-a", "password", str(self.database), ENTRY, "10"], "stdin_tty": True}])

    @unittest.skipUnless(os.name == "posix", "pty.fork só existe em POSIX")
    def test_find_inside_a_pty_prints_only_paths(self):
        """SPEC-0117:IT-01 (find no pty: só os caminhos que a CLI falsa devolveu)"""  # SPEC-0117:IT-01
        code, text = self.pty("find", "sistema", extra={STDOUT_ENV: SEARCH_OUTPUT})
        self.assertEqual(code, 0, text)
        self.assertEqual([line.strip() for line in text.splitlines() if line.strip()],
                         ["/Trabalho/Sistema X", "/Trabalho/Sistema Y"])
        self.assertNotIn("abc", text)
        calls = recorded_calls(self.sandbox.bin)
        self.assertEqual(calls, [{"argv": ["search", str(self.database), "sistema"], "stdin_tty": True}])

    def test_without_a_pty_both_exit_3_and_never_call_the_manager(self):
        """SPEC-0117:IT-01 (subprocess com pipes: exit 3, comando impresso, CLI falsa não chamada)"""
        # SPEC-0117:IT-01
        sb = self.sandbox
        for args in COMMANDS:
            with self.subTest(comando=args[0]):
                result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=str(sb.root),
                                        env=sb.env(extra={STDOUT_ENV: SEARCH_OUTPUT}), input="", capture_output=True,
                                        text=True, timeout=60, check=False)
                self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
                tokens = shlex.split(result.stdout.strip()) if result.stdout.strip() else []
                self.assertIn(str(SCRIPT), tokens, f"a linha de comando não tem o vault.py: {result.stdout!r}")
                self.assertEqual(recorded_calls(sb.bin), [], "a CLI falsa foi chamada sem terminal")


if __name__ == "__main__":
    unittest.main()
