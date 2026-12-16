"""copy e find do vault.py (SPEC-0117: UT-01 a UT-06).
Run: python3 -m unittest discover -s skills/neutrino-vault/tests -p test_copy_find.py

Contrato (seção 6 da SPEC-0117):
- `copy ENTRADA|REF [--attribute password|username|url|totp] [--seconds N] [--json]`: REF com outro esquema sai com 2
  ("referência de outro gerenciador: <esquema> (configurado: keepass)"); --seconds 1..120, padrão clip_seconds; sem
  TTY exit 3 com o comando no stdout; com TTY run_adapter("keepassxc", "clip", [-k KEY] -a ATRIBUTO DB ENTRADA N,
  interactive=True); exit 0 → "copiado: <atributo> de <ENTRADA> (a área de transferência limpa em N s)"
  (--json: copied, entry, seconds); exit ≠ 0 → exit 1 com a orientação.
- `find TERMO [--json]`: TERMO 1..100 sem controle; sem TTY exit 3; com TTY run_adapter("keepassxc", "search",
  [-k KEY] DB TERMO, interactive=True, capture_stdout=True); imprime só as linhas que começam com "/" (--json:
  {"entries": [...]}); exit ≠ 0 → exit 1 com a orientação.

Isolamento: VAULT_CONFIG_HOME, HOME e PATH temporários (vault_support.Sandbox); a CLI é sempre a falsa de fakes.py,
e quem "copia" é ela: nunca a área de transferência real.
"""
import ast
import json
import os
import re
import shlex
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from fakes import EXIT_ENV, STDOUT_ENV, make_store_cli, recorded_calls
from vault_architecture_rules import forbidden_operation_findings
from vault_support import (
    ADAPTERS_MD,
    REPO,
    SCRIPT,
    SKILL_MD,
    Sandbox,
    call_main,
    fn,
    vault,
)

SPEC = "SPEC-0117"
ENTRY = "Trabalho/Sistema X"
SEARCH_OUTPUT = "/Trabalho/Sistema X\n/Trabalho/Sistema Y\n" + "Pass" + "word: " + "abc" + "\n"
PATHS = ["/Trabalho/Sistema X", "/Trabalho/Sistema Y"]
COPY_FAILED = ("o gerenciador não copiou (exit {code}): confira a senha mestra e o caminho da entrada (use vault.py "
               "find). A mensagem dele está acima.")
FIND_FAILED = ("nenhuma entrada para \"{term}\", ou a senha mestra não confere. A mensagem do gerenciador está "
               "acima.")
FORBIDDEN = ("show", "export", "attachment-export")


def tty(stdin=True, stdout=True):
    """Dublê de os.isatty: fd 0 e 1 conforme o caso; os outros, falso."""
    return lambda fd: {0: stdin, 1: stdout}.get(fd, False)


def adapter_call(call):
    """(adapter, operation, argv, kwargs) de uma chamada a run_adapter (posicional ou nomeada)."""
    args, kwargs = call
    names = ("adapter", "operation", "args", "interactive")
    values = dict(zip(names, args))
    values.update(kwargs)
    argv = values.get("args")
    return (values.get("adapter"), values.get("operation"), None if argv is None else [str(a) for a in argv],
            values)


class CopyFindCase(unittest.TestCase):
    """Sandbox com configuração mínima e o ambiente do processo trocado pelo dela."""

    config_extra = ""
    key_file = False

    def setUp(self):
        self.sandbox = Sandbox(self)
        self.module = vault()
        fn("cmd_copy", SPEC)  # sem os comandos, todos os casos falham aqui, pelo motivo certo
        fn("cmd_find", SPEC)
        self.cli = make_store_cli(self.sandbox.bin)
        self.database = self.sandbox.database()
        extra = self.config_extra
        if self.key_file:
            self.key = self.sandbox.cofres / "pessoal.keyx"
            self.key.write_bytes(b"")
            extra += f"key_file: {self.key}\n"
        self.sandbox.minimal_config(database=self.database, extra=extra)
        patcher = mock.patch.dict(os.environ, self.sandbox.env(), clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_main(self, *argv, stdin=True, stdout=True, returncode=0, cli_stdout=""):
        """(exit, stdout, stderr, chamadas de run_adapter) de `main(argv)` com run_adapter trocado."""
        fake = mock.Mock(return_value=subprocess.CompletedProcess([], returncode, stdout=cli_stdout, stderr=None))
        with mock.patch.object(self.module.os, "isatty", side_effect=tty(stdin, stdout)), \
                mock.patch.object(self.module, "run_adapter", fake), \
                mock.patch.object(self.module.subprocess, "run", side_effect=AssertionError("processo aberto")), \
                mock.patch.object(self.module.subprocess, "Popen", side_effect=AssertionError("processo aberto")):
            code, out, err = call_main(self.module, list(argv))
        return code, out, err, fake.call_args_list

    def only_call(self, calls, operation):
        self.assertEqual(len(calls), 1, calls)
        adapter, op, argv, values = adapter_call(calls[0])
        self.assertEqual((adapter, op, values.get("interactive")), ("keepassxc", operation, True), calls[0])
        return argv, values


# ---------------------------------------------------------------- UT-01

class CopyArgvTest(CopyFindCase):
    def test_copy_entry_defaults_to_password_and_clip_seconds(self):
        """SPEC-0117:UT-01 (copy Trabalho/Sistema X: -a password DB ENTRADA 10 e a frase de cópia)"""
        # SPEC-0117:UT-01
        code, out, err, calls = self.run_main("copy", ENTRY)
        self.assertEqual(code, 0, out + err)
        argv, values = self.only_call(calls, "clip")
        self.assertEqual(argv, ["-a", "password", str(self.database), ENTRY, "10"])
        self.assertNotEqual(values.get("capture_stdout"), True, "copy herda o terminal, não captura")
        self.assertIn(f"copiado: password de {ENTRY} (a área de transferência limpa em 10 s)", out)

    def test_copy_reference_with_attribute_and_seconds(self):
        """SPEC-0117:UT-01 (copy keepass://... --attribute totp --seconds 30; --json com copied, entry e seconds)"""
        # SPEC-0117:UT-01
        code, out, err, calls = self.run_main("copy", "keepass://" + ENTRY, "--attribute", "totp", "--seconds", "30")
        self.assertEqual(code, 0, out + err)
        argv, _ = self.only_call(calls, "clip")
        self.assertEqual(argv, ["-a", "totp", str(self.database), ENTRY, "30"])
        self.assertIn(f"copiado: totp de {ENTRY} (a área de transferência limpa em 30 s)", out)
        code, out, err, _ = self.run_main("copy", "keepass://" + ENTRY, "--attribute", "username", "--json")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(json.loads(out), {"copied": "username", "entry": ENTRY, "seconds": 10})

    def test_copy_title_without_group(self):
        """SPEC-0117:UT-01 (ENTRADA só com o título)"""  # SPEC-0117:UT-01
        code, out, err, calls = self.run_main("copy", "keepass://Sistema X", "--attribute", "url")
        self.assertEqual(code, 0, out + err)
        argv, _ = self.only_call(calls, "clip")
        self.assertEqual(argv, ["-a", "url", str(self.database), "Sistema X", "10"])

    def test_copy_keeps_the_leading_slash_of_a_find_path(self):
        """SPEC-0117:UT-01 (caminho do find com "/" na frente vai intacto para o clip)"""  # SPEC-0117:UT-01
        for entry in ("/Sistema X", "/Trabalho/Sistema X"):
            with self.subTest(entrada=entry):
                code, out, err, calls = self.run_main("copy", entry)
                self.assertEqual(code, 0, out + err)
                argv, _ = self.only_call(calls, "clip")
                self.assertEqual(argv, ["-a", "password", str(self.database), entry, "10"])


class CopyArgvWithConfigTest(CopyFindCase):
    key_file = True
    config_extra = "clip_seconds: 25\n"

    def test_key_file_first_and_seconds_from_the_configuration(self):
        """SPEC-0117:UT-01 (key_file: -k <caminho> no começo; padrão de --seconds vem de clip_seconds)"""
        # SPEC-0117:UT-01
        code, out, err, calls = self.run_main("copy", ENTRY)
        self.assertEqual(code, 0, out + err)
        argv, _ = self.only_call(calls, "clip")
        self.assertEqual(argv, ["-k", str(self.key), "-a", "password", str(self.database), ENTRY, "25"])

    def test_find_with_key_file(self):
        """SPEC-0117:UT-01 (find com key_file: -k <caminho> DB TERMO)"""  # SPEC-0117:UT-01
        code, out, err, calls = self.run_main("find", "sistema", cli_stdout="")
        self.assertEqual(code, 0, out + err)
        argv, _ = self.only_call(calls, "search")
        self.assertEqual(argv, ["-k", str(self.key), str(self.database), "sistema"])


# ---------------------------------------------------------------- UT-02

class InvalidInputTest(CopyFindCase):
    def assert_refused(self, *argv):
        code, out, err, calls = self.run_main(*argv)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(calls, [], "run_adapter chamado com entrada inválida")
        self.assertNotIn("Traceback", err)
        return out, err

    def test_reference_of_another_manager(self):
        """SPEC-0117:UT-02 (bitwarden://Trabalho/X: exit 2 com a mensagem do contrato)"""  # SPEC-0117:UT-02
        _, err = self.assert_refused("copy", "bitwarden://Trabalho/X")
        self.assertIn("referência de outro gerenciador: bitwarden (configurado: keepass)", err)

    def test_invalid_copy_options(self):
        """SPEC-0117:UT-02 (--attribute notes, --seconds 0 e 121: exit 2)"""  # SPEC-0117:UT-02
        cases = {
            "--attribute notes": ["copy", ENTRY, "--attribute", "notes"],
            "--seconds 0": ["copy", ENTRY, "--seconds", "0"],
            "--seconds 121": ["copy", ENTRY, "--seconds", "121"],
        }
        for name, argv in cases.items():
            with self.subTest(caso=name):
                self.assert_refused(*argv)

    def test_seconds_limits_are_accepted(self):
        """SPEC-0117:UT-02 (limites válidos: --seconds 1 e 120)"""  # SPEC-0117:UT-02
        for seconds in ("1", "120"):
            with self.subTest(segundos=seconds):
                code, out, err, calls = self.run_main("copy", ENTRY, "--seconds", seconds)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(self.only_call(calls, "clip")[0][-1], seconds)

    def test_invalid_find_terms(self):
        """SPEC-0117:UT-02 (find com termo vazio, 101 caracteres ou \\x1b: exit 2)"""  # SPEC-0117:UT-02
        for name, term in (("vazio", ""), ("101 caracteres", "a" * 101), ("controle", "sis\x1btema")):
            with self.subTest(caso=name):
                self.assert_refused("find", term)

    def test_find_term_with_100_characters_is_accepted(self):
        """SPEC-0117:UT-02 (limite válido: termo com 100 caracteres)"""  # SPEC-0117:UT-02
        code, out, err, calls = self.run_main("find", "a" * 100)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(len(calls), 1)


# ---------------------------------------------------------------- UT-03

class FindOutputTest(CopyFindCase):
    def test_find_prints_only_paths(self):
        """SPEC-0117:UT-03 (só as linhas que começam com "/"; a linha estranha é descartada)"""  # SPEC-0117:UT-03
        code, out, err, calls = self.run_main("find", "sistema", cli_stdout=SEARCH_OUTPUT)
        self.assertEqual(code, 0, out + err)
        argv, values = self.only_call(calls, "search")
        self.assertEqual(argv, [str(self.database), "sistema"])
        self.assertIs(values.get("capture_stdout"), True, "find captura o stdout da CLI")
        self.assertEqual([line for line in out.splitlines() if line.strip()], PATHS)
        self.assertNotIn("abc", out + err)

    def test_find_json_has_only_the_paths(self):
        """SPEC-0117:UT-03 (--json: {"entries": [os dois caminhos]})"""  # SPEC-0117:UT-03
        code, out, err, _ = self.run_main("find", "sistema", "--json", cli_stdout=SEARCH_OUTPUT)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(json.loads(out), {"entries": PATHS})


# ---------------------------------------------------------------- UT-04

class ManagerFailureAndTerminalTest(CopyFindCase):
    def run_real_cli(self, *argv):
        """main(argv) com TTY simulado e a CLI falsa de verdade saindo com 1."""
        with mock.patch.dict(os.environ, {EXIT_ENV: "1", STDOUT_ENV: ""}), \
                mock.patch.object(self.module.os, "isatty", side_effect=tty()):
            return call_main(self.module, list(argv))

    def test_copy_manager_failure_exits_1(self):
        """SPEC-0117:UT-04 (copy: CLI falsa sai com 1 → exit 1 com a orientação, uma chamada)"""  # SPEC-0117:UT-04
        code, out, err = self.run_real_cli("copy", ENTRY)
        self.assertEqual(code, 1, out + err)
        self.assertIn(COPY_FAILED.format(code=1), err)
        self.assertNotIn("copiado:", out)
        calls = recorded_calls(self.sandbox.bin)
        self.assertEqual([c["argv"] for c in calls], [["clip", "-a", "password", str(self.database), ENTRY, "10"]])

    def test_find_manager_failure_exits_1(self):
        """SPEC-0117:UT-04 (find: CLI falsa sai com 1 → exit 1 com a orientação, uma chamada)"""  # SPEC-0117:UT-04
        code, out, err = self.run_real_cli("find", "sistema")
        self.assertEqual(code, 1, out + err)
        self.assertIn(FIND_FAILED.format(term="sistema"), err)
        calls = recorded_calls(self.sandbox.bin)
        self.assertEqual([c["argv"] for c in calls], [["search", str(self.database), "sistema"]])

    def test_without_terminal_both_exit_3_and_print_the_command(self):
        """SPEC-0117:UT-04 (sem TTY: exit 3, uma linha de comando que o shlex.split divide de volta, nada roda)"""
        # SPEC-0117:UT-04
        parser = fn("build_parser", SPEC)()
        commands = (["copy", "keepass://" + ENTRY, "--attribute", "totp", "--seconds", "30"],
                    ["copy", "Sistema d'ele"],
                    ["find", "sistema x", "--json"])
        for argv in commands:
            expected = parser.parse_args(argv)
            for stdin, stdout in ((False, True), (True, False)):
                with self.subTest(argv=argv, stdin_tty=stdin, stdout_tty=stdout):
                    code, out, err, calls = self.run_main(*argv, stdin=stdin, stdout=stdout)
                    self.assertEqual(code, 3, out + err)
                    self.assertEqual(calls, [], "run_adapter chamado sem terminal")
                    self.assertTrue(err.strip(), "sem orientação no stderr")
                    lines = [line for line in out.splitlines() if line.strip()]
                    self.assertEqual(len(lines), 1, f"esperada uma linha de comando no stdout: {out!r}")
                    tokens = shlex.split(lines[0])
                    scripts = [i for i, t in enumerate(tokens)
                               if Path(t).is_absolute() and Path(t).resolve() == SCRIPT]
                    self.assertTrue(scripts, f"a linha não tem o caminho absoluto do vault.py: {tokens}")
                    rest = tokens[scripts[0] + 1:]
                    self.assertEqual(rest[:1], argv[:1], tokens)
                    self.assertEqual(parser.parse_args(rest), expected, f"argumentos diferentes: {rest}")


# ---------------------------------------------------------------- UT-05

class NothingShowsValuesTest(CopyFindCase):
    def test_adapter_operations_are_exactly_the_four(self):
        """SPEC-0117:UT-05 (operations: version, add, clip e search)"""  # SPEC-0117:UT-05
        operations = fn("ADAPTERS", SPEC)["keepassxc"]["operations"]
        self.assertEqual(sorted(operations), ["add", "clip", "search", "version"])

    def test_no_code_builds_show_or_export(self):
        """SPEC-0117:UT-05 (nenhum literal show/export/attachment-export no vault.py; regra da SPEC-0115 limpa)"""
        # SPEC-0117:UT-05
        source = SCRIPT.read_text(encoding="utf-8")
        literals = [node.value for node in ast.walk(ast.parse(source))
                    if isinstance(node, ast.Constant) and isinstance(node.value, str)]
        for word in FORBIDDEN:
            with self.subTest(operacao=word):
                self.assertNotIn(word, [literal.strip().lower() for literal in literals])
        self.assertEqual(forbidden_operation_findings(source, "scripts/vault.py"), [])

    def test_copy_and_find_run_only_clip_and_search(self):
        """SPEC-0117:UT-05 (subprocess.run: copy → clip herdando o terminal; find → search com só o stdout
        capturado; sempre lista e sem shell)"""
        # SPEC-0117:UT-05
        def fake_run(argv, *args, **kwargs):
            text = kwargs.get("text") or kwargs.get("universal_newlines") or kwargs.get("encoding")
            out = SEARCH_OUTPUT if text else SEARCH_OUTPUT.encode()
            return subprocess.CompletedProcess(argv, 0, stdout=out if argv[1:2] == ["search"] else None)
        for command, operation in ((["copy", ENTRY], "clip"), (["find", "sistema"], "search")):
            with self.subTest(comando=command[0]):
                with mock.patch.object(self.module.os, "isatty", side_effect=tty()), \
                        mock.patch.object(self.module.subprocess, "run", side_effect=fake_run) as run, \
                        mock.patch.object(self.module.subprocess, "Popen",
                                          side_effect=AssertionError("Popen não é usado")):
                    code, out, err = call_main(self.module, command)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(run.call_count, 1, run.call_args_list)
                args, kwargs = run.call_args
                argv = args[0] if args else kwargs.get("args")
                self.assertIsInstance(argv, list, "argv tem de ser lista")
                self.assertEqual(Path(str(argv[0])).resolve(), self.cli.resolve(), argv)
                self.assertEqual(argv[1], operation, argv)
                self.assertNotIn(argv[1], FORBIDDEN)
                self.assertNotEqual(kwargs.get("shell"), True, "shell=True")
                self.assertNotIn("input", kwargs)
                self.assertNotEqual(kwargs.get("capture_output"), True, "stdin e stderr ficam com o terminal")
                self.assertIsNone(kwargs.get("stdin"), "o stdin é herdado (prompt da senha mestra)")
                self.assertIsNone(kwargs.get("stderr"), "o stderr é herdado (mensagens do gerenciador)")
                if operation == "search":
                    self.assertEqual(kwargs.get("stdout"), subprocess.PIPE, "find captura o stdout")
                    self.assertEqual([line for line in out.splitlines() if line.strip()], PATHS)
                else:
                    self.assertIsNone(kwargs.get("stdout"), "copy herda o stdout")


# ---------------------------------------------------------------- UT-06

class CopyFindDocsTest(unittest.TestCase):
    def read(self, path):
        if not path.is_file():
            self.fail(f"{path.relative_to(REPO)} não existe")
        return path.read_text(encoding="utf-8")

    def test_skill_md_describes_copy_and_find(self):
        """SPEC-0117:UT-06 (SKILL.md: copy com atributos, tempo e referência; find só caminhos; nada mostra valor)"""
        # SPEC-0117:UT-06
        text = self.read(SKILL_MD)
        for word in ("vault.py copy", "vault.py find", "--attribute", "password", "username", "url", "totp",
                     "--seconds", "keepass://"):
            with self.subTest(palavra=word):
                self.assertIn(word, text)
        lower = text.lower()
        self.assertRegex(lower, r"s[óo] (os )?caminhos", "SKILL.md não diz que o find mostra só caminhos")
        self.assertRegex(lower, r"nenhum comando[^.\n]*mostra[^.\n]*valor|nunca mostra[^.\n]*valor",
                         "SKILL.md não diz que nenhum comando mostra valor")

    def test_copy_section_says_a_bare_title_matches_any_group(self):
        """SPEC-0117:UT-06 (TITULO sem grupo casa em qualquer grupo, não "na raiz"; caminho completo ou find)"""
        # SPEC-0117:UT-06
        text = self.read(SKILL_MD)
        match = re.search(r"(?ms)^## Copiar uma credencial.*?(?=^## |\Z)", text)
        self.assertIsNotNone(match, "SKILL.md sem a seção ## Copiar uma credencial")
        section = match.group(0).lower()
        self.assertNotRegex(section, r"\b(na|da|à|a) raiz\b",
                            "o keepassxc-cli casa o título sem grupo em qualquer grupo, não só na raiz")
        self.assertRegex(section, r"qualquer grupo|primeir[ao] (entrada|que)",
                         "a seção não diz que o título sem grupo casa em qualquer grupo")
        self.assertRegex(section, r"caminho completo|com o grupo|`grupo/titulo`",
                         "a seção não orienta usar o caminho com o grupo")
        self.assertRegex(section, r"(d[úu]vida|certeza|repetid|mesmo t[íi]tulo|amb[íi]gu)[^\n]*`?find`?"
                                  r"|`?find`?[^\n]*(d[úu]vida|certeza|repetid|mesmo t[íi]tulo|amb[íi]gu)",
                         "a seção não orienta usar o find quando houver dúvida ou títulos repetidos")


    def test_find_section_says_to_use_the_path_as_returned(self):
        """SPEC-0117:UT-06 (find: usar o caminho como veio, com a "/"; nunca tirar a "/" do começo)"""
        # SPEC-0117:UT-06
        text = self.read(SKILL_MD)
        match = re.search(r"(?ms)^## Achar uma entrada.*?(?=^## |\Z)", text)
        self.assertIsNotNone(match, "SKILL.md sem a seção ## Achar uma entrada")
        section = match.group(0).lower()
        self.assertNotRegex(section, r"sem a .?/.? do come[çc]o|tir(e|ar|ando) a .?/.?",
                            "sem a / o keepassxc-cli casa o título em qualquer grupo")
        self.assertRegex(section, r"como (o `?find`?|ele) (o )?devolveu|exatamente como|com a .?/.?",
                         "a seção não diz para usar o caminho exatamente como o find devolveu")


    def test_adapters_md_maps_clip_and_search(self):
        """SPEC-0117:UT-06 (references/adapters.md: clip → copy com -a, search → find)"""  # SPEC-0117:UT-06
        text = self.read(ADAPTERS_MD)
        for word in ("clip", "search", "copy", "find", "-a"):
            with self.subTest(palavra=word):
                self.assertRegex(text, rf"`{re.escape(word)}[ `]")


if __name__ == "__main__":
    unittest.main()
