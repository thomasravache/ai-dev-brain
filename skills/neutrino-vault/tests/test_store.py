"""store do vault.py (SPEC-0116: UT-01 a UT-07).
Run: python3 -m unittest discover -s skills/neutrino-vault/tests -p test_store.py

Contrato (seção 6 da SPEC-0116):
- `store --title T [--group G] [--username U] [--url URL] [--notes N] (--prompt | --generate [--length N]) [--json]`.
- Validação (exit 2, nada roda): título 1..100, sem "/", sem controle, sem espaço nas pontas; grupo 1..200 em
  segmentos como o título; username, url e notes até 500 (só notes aceita quebra de linha); exatamente um modo;
  --length só com --generate, 8..128, padrão 24; texto com cara de segredo em qualquer campo é recusado com
  "isso parece um segredo em --<campo>: ..." sem repetir o valor; sem configuração: exit 3.
- Sem TTY (`os.isatty(0)` ou `os.isatty(1)` falso): exit 3, stderr com a orientação, stdout com a linha de comando.
- Com TTY: `run_adapter("keepassxc", "add", argv, interactive=True)`, argv
  [-k KEY] [-u U] [--url URL] [--notes N] (-p | -g -L N -l -U -n -s) DATABASE ENTRADA; exit 0 → "ref: keepass://..."
  (--json: ref, entry, manager, generated); exit ≠ 0 → exit 1 com a orientação, sem nova tentativa.

Isolamento: VAULT_CONFIG_HOME, HOME e PATH temporários (vault_support.Sandbox); a CLI é sempre a falsa de fakes.py.
Segredos de teste são falsos e montados por concatenação.
"""
import json
import os
import re
import shlex
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from fakes import EXIT_ENV, make_store_cli, recorded_calls
from vault_support import (
    ADAPTERS_MD,
    NOT_CONFIGURED,
    REPO,
    SCRIPT,
    SKILL_MD,
    Sandbox,
    call_main,
    fn,
    vault,
)

SPEC = "SPEC-0116"
NO_TTY = "store precisa de um terminal interativo: o gerenciador pede a senha mestra e o valor lá. Rode:"
MANAGER_FAILED = ("o gerenciador não guardou a entrada (exit {code}): confira a senha mestra, se a entrada já existe e "
                  "se o grupo existe (crie o grupo no app). A mensagem dele está acima.")
SECRET_MESSAGE = "isso parece um segredo em --{field}: o valor vai só no prompt do gerenciador (--prompt)"
GENERATE_FLAGS = ["-l", "-U", "-n", "-s"]

# Segredos falsos, montados por concatenação (nunca o prefixo completo de provedor num literal).
FAKE_PASSWORD = "Xy9" + "kLm2" + "Pq7w"
GITHUB_TOKEN = "gh" + "p_" + "aB3dE5" * 6
OPENAI_TOKEN = "s" + "k-" + "Zx8Yw7Vu6Ts5Rq4Po3Nm2"
PEM_BODY = "MIIEow" + "IBAAKCAQEA7a9f" + "Qk3Z"
PEM_BLOCK = ("-----" + "BEGIN RSA PRIVATE KEY-----\n" + PEM_BODY + "\n-----" + "END RSA PRIVATE KEY-----")


def tty(stdin=True, stdout=True):
    """Dublê de os.isatty: fd 0 e 1 conforme o caso; os outros, falso."""
    return lambda fd: {0: stdin, 1: stdout}.get(fd, False)


def adapter_argv(call):
    """(adapter, operation, argv, interactive) de uma chamada a run_adapter (posicional ou nomeada)."""
    args, kwargs = call
    names = ("adapter", "operation", "args", "interactive")
    values = dict(zip(names, args))
    values.update({k: v for k, v in kwargs.items() if k in names})
    argv = values.get("args")
    return (values.get("adapter"), values.get("operation"), None if argv is None else [str(a) for a in argv],
            values.get("interactive"))


class StoreCase(unittest.TestCase):
    """Sandbox com configuração mínima e o ambiente do processo trocado pelo dela."""

    key_file = False

    def setUp(self):
        self.sandbox = Sandbox(self)
        self.module = vault()
        fn("cmd_store", SPEC)  # sem o comando, todos os casos falham aqui, pelo motivo certo
        self.cli = make_store_cli(self.sandbox.bin)
        self.database = self.sandbox.database()
        extra = ""
        if self.key_file:
            self.key = self.sandbox.cofres / "pessoal.keyx"
            self.key.write_bytes(b"")
            extra = f"key_file: {self.key}\n"
        self.sandbox.minimal_config(database=self.database, extra=extra)
        patcher = mock.patch.dict(os.environ, self.sandbox.env(), clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def store(self, *args, stdin=True, stdout=True, returncode=0):
        """(exit, stdout, stderr, chamadas de run_adapter) de `main(["store", *args])` com run_adapter trocado."""
        fake = mock.Mock(return_value=subprocess.CompletedProcess([], returncode))
        with mock.patch.object(self.module.os, "isatty", side_effect=tty(stdin, stdout)), \
                mock.patch.object(self.module, "run_adapter", fake), \
                mock.patch.object(self.module.subprocess, "run", side_effect=AssertionError("processo aberto")), \
                mock.patch.object(self.module.subprocess, "Popen", side_effect=AssertionError("processo aberto")):
            code, out, err = call_main(self.module, ["store", *args])
        return code, out, err, fake.call_args_list

    def only_call(self, calls):
        self.assertEqual(len(calls), 1, calls)
        adapter, operation, argv, interactive = adapter_argv(calls[0])
        self.assertEqual((adapter, operation, interactive), ("keepassxc", "add", True), calls[0])
        return argv


# ---------------------------------------------------------------- UT-01

class StoreArgvTest(StoreCase):
    def test_prompt_with_group_and_every_field(self):
        """SPEC-0116:UT-01 (--prompt com grupo, usuário, URL e notas: argv na ordem do contrato e ref)"""
        # SPEC-0116:UT-01
        notes = "conta do sistema\nfalar com o time de infra"
        code, out, err, calls = self.store("--group", "Trabalho", "--title", "Sistema X", "--username",
                                           "usuario.trabalho", "--url", "https://intranet.exemplo/login",
                                           "--notes", notes, "--prompt")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.only_call(calls),
                         ["-u", "usuario.trabalho", "--url", "https://intranet.exemplo/login", "--notes", notes,
                          "-p", str(self.database), "Trabalho/Sistema X"])
        self.assertIn("ref: keepass://Trabalho/Sistema X", out)

    def test_generate_with_length(self):
        """SPEC-0116:UT-01 (--generate --length 32: -g -L 32 -l -U -n -s; --json com generated: true)"""
        # SPEC-0116:UT-01
        code, out, err, calls = self.store("--group", "Trabalho", "--title", "Sistema X", "--generate",
                                           "--length", "32", "--json")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.only_call(calls),
                         ["-g", "-L", "32", *GENERATE_FLAGS, str(self.database), "Trabalho/Sistema X"])
        self.assertEqual(json.loads(out), {"ref": "keepass://Trabalho/Sistema X", "entry": "Trabalho/Sistema X",
                                           "manager": "keepassxc", "generated": True})

    def test_generate_default_length_is_24(self):
        """SPEC-0116:UT-01 (--generate sem --length: -L 24)"""  # SPEC-0116:UT-01
        code, out, err, calls = self.store("--title", "Sistema X", "--generate")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.only_call(calls), ["-g", "-L", "24", *GENERATE_FLAGS, str(self.database), "Sistema X"])

    def test_without_group_the_entry_is_the_title(self):
        """SPEC-0116:UT-01 (sem grupo: ENTRADA e ref só com o título; --json com generated: false)"""
        # SPEC-0116:UT-01
        code, out, err, calls = self.store("--title", "Sistema X", "--prompt")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.only_call(calls), ["-p", str(self.database), "Sistema X"])
        self.assertIn("ref: keepass://Sistema X", out)
        code, out, err, _ = self.store("--title", "Sistema X", "--prompt", "--json")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(json.loads(out), {"ref": "keepass://Sistema X", "entry": "Sistema X",
                                           "manager": "keepassxc", "generated": False})


class StoreArgvWithKeyFileTest(StoreCase):
    key_file = True

    def test_key_file_comes_first(self):
        """SPEC-0116:UT-01 (key_file configurado: -k <caminho> antes dos outros argumentos)"""  # SPEC-0116:UT-01
        code, out, err, calls = self.store("--group", "Trabalho", "--title", "Sistema X", "--username", "u",
                                           "--prompt")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.only_call(calls),
                         ["-k", str(self.key), "-u", "u", "-p", str(self.database), "Trabalho/Sistema X"])


# ---------------------------------------------------------------- UT-02

class StoreWithoutTerminalTest(StoreCase):
    ARGS = ("--group", "Trabalho", "--title", "Sistema X", "--username", "usuario.trabalho", "--notes",
            "conta d'ele", "--prompt")

    def test_no_tty_prints_the_command_and_exits_3(self):
        """SPEC-0116:UT-02 (stdin ou stdout fora de TTY: exit 3, linha de comando no stdout, nada roda)"""
        # SPEC-0116:UT-02
        parser = fn("build_parser", SPEC)()
        expected = parser.parse_args(["store", *self.ARGS])
        for stdin, stdout in ((False, True), (True, False), (False, False)):
            with self.subTest(stdin_tty=stdin, stdout_tty=stdout):
                code, out, err, calls = self.store(*self.ARGS, stdin=stdin, stdout=stdout)
                self.assertEqual(code, 3, out + err)
                self.assertEqual(calls, [], "run_adapter chamado sem terminal")
                self.assertIn(NO_TTY, err)
                lines = [line for line in out.splitlines() if line.strip()]
                self.assertEqual(len(lines), 1, f"esperada uma linha de comando no stdout: {out!r}")
                tokens = shlex.split(lines[0])
                scripts = [i for i, t in enumerate(tokens) if Path(t).is_absolute() and Path(t).resolve() == SCRIPT]
                self.assertTrue(scripts, f"a linha não tem o caminho absoluto do vault.py: {tokens}")
                rest = tokens[scripts[0] + 1:]
                self.assertEqual(rest[:1], ["store"], tokens)
                self.assertEqual(parser.parse_args(rest), expected, f"argumentos diferentes: {rest}")


# ---------------------------------------------------------------- UT-03

class StoreValidationTest(StoreCase):
    def assert_refused(self, *args):
        code, out, err, calls = self.store(*args)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(calls, [], "run_adapter chamado com entrada inválida")
        self.assertNotIn("Traceback", err)

    def test_invalid_inputs_exit_2_without_running(self):
        """SPEC-0116:UT-03 (título, grupo, --length, modos e quebra de linha inválidos: exit 2, nada roda)"""
        # SPEC-0116:UT-03
        cases = {
            "título vazio": ["--title=", "--prompt"],
            "título com /": ["--title", "Sistema/X", "--prompt"],
            "título com 101": ["--title", "a" * 101, "--prompt"],
            "título com controle": ["--title", "Sistema\x07X", "--prompt"],
            "título com espaço no começo": ["--title", " Sistema X", "--prompt"],
            "título com espaço no fim": ["--title", "Sistema X ", "--prompt"],
            "grupo com segmento vazio": ["--group", "A//B", "--title", "Sistema X", "--prompt"],
            "--length 7": ["--title", "Sistema X", "--generate", "--length", "7"],
            "--length 129": ["--title", "Sistema X", "--generate", "--length", "129"],
            "--length sem --generate": ["--title", "Sistema X", "--prompt", "--length", "30"],
            "--length sem modo": ["--title", "Sistema X", "--length", "30"],
            "--prompt e --generate": ["--title", "Sistema X", "--prompt", "--generate"],
            "nenhum modo": ["--title", "Sistema X"],
            "quebra de linha em --username": ["--title", "Sistema X", "--username", "usuario\ntrabalho", "--prompt"],
        }
        for name, args in cases.items():
            with self.subTest(caso=name):
                self.assert_refused(*args)

    def test_contract_limits_are_accepted(self):
        """SPEC-0116:UT-03 (limites válidos: título com 100, --length 8 e 128)"""  # SPEC-0116:UT-03
        for args in (["--title", "a" * 100, "--prompt"], ["--title", "Sistema X", "--generate", "--length", "8"],
                     ["--title", "Sistema X", "--generate", "--length", "128"]):
            with self.subTest(args=[a[:20] for a in args]):
                code, out, err, calls = self.store(*args)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(len(calls), 1)

    def test_without_configuration_exits_3(self):
        """SPEC-0116:UT-03 (sem configuração: exit 3 com a orientação do init, nada roda)"""  # SPEC-0116:UT-03
        self.sandbox.config_file.unlink()
        code, out, err, calls = self.store("--title", "Sistema X", "--prompt")
        self.assertEqual(code, 3, out + err)
        self.assertIn(NOT_CONFIGURED, out + err)
        self.assertEqual(calls, [])


# ---------------------------------------------------------------- UT-04

class LooksSecretTest(StoreCase):
    def test_detects_secrets(self):
        """SPEC-0116:UT-04 (senha rotulada, token=, token de provedor, PIN e bloco PEM)"""  # SPEC-0116:UT-04
        looks_secret = fn("looks_secret", SPEC)
        for text in ("senha: " + "Abc123" + "xyz!", "token=" + "q8W2e4R6t8Y0u2I4o6P8", GITHUB_TOKEN,
                     "chave " + OPENAI_TOKEN + " da api", "PIN " + "1234", PEM_BLOCK):
            with self.subTest(texto=text[:12]):
                self.assertTrue(looks_secret(text))

    def test_ignores_ordinary_text(self):
        """SPEC-0116:UT-04 (usuário, URL e descrição comuns não são segredo)"""  # SPEC-0116:UT-04
        looks_secret = fn("looks_secret", SPEC)
        for text in ("usuario.trabalho", "https://intranet.exemplo/login", "conta do sistema de pagamentos"):
            with self.subTest(texto=text):
                self.assertFalse(looks_secret(text))

    def test_store_refuses_a_field_that_looks_secret_without_repeating_it(self):
        """SPEC-0116:UT-04 (store: exit 2 citando o campo, valor ausente do stdout e do stderr)"""
        # SPEC-0116:UT-04
        cases = (
            ("notes", "senha: " + FAKE_PASSWORD, FAKE_PASSWORD),
            ("username", GITHUB_TOKEN, GITHUB_TOKEN),
            ("notes", PEM_BLOCK, PEM_BODY),
            ("url", "https://intranet.exemplo/login?token=" + FAKE_PASSWORD + "q1w2", FAKE_PASSWORD),
            ("title", "senha: " + FAKE_PASSWORD, FAKE_PASSWORD),
        )
        for field, value, secret in cases:
            with self.subTest(campo=field):
                args = [f"--{field}={value}", "--prompt"]
                if field != "title":
                    args.insert(0, "--title=Sistema X")
                code, out, err, calls = self.store(*args)
                self.assertEqual(code, 2, out + err)
                self.assertEqual(calls, [], "run_adapter chamado com segredo num campo")
                self.assertIn(SECRET_MESSAGE.format(field=field), err)
                self.assertNotIn(secret, out)
                self.assertNotIn(secret, err)


    def test_unknown_argument_is_refused_without_echoing_the_value(self):
        """SPEC-0116:UT-04 (argumento desconhecido ou posicional solto: exit 2, valor ausente da saída)"""
        # SPEC-0116:UT-04
        secret = "Qw7" + "eR9t" + "Yu3i"
        cases = {
            "opção desconhecida": ["--title", "Sistema X", "--prompt", "--pas" + "word=" + secret],
            "posicional solto": ["--title", "Sistema X", "--prompt", secret],
        }
        for name, args in cases.items():
            with self.subTest(caso=name):
                code, out, err, calls = self.store(*args)
                self.assertEqual(code, 2, out + err)
                self.assertEqual(calls, [], "run_adapter chamado com argumento desconhecido")
                self.assertNotIn(secret, out)
                self.assertNotIn(secret, err)
                self.assertRegex(err.lower(), r"n[ãa]o reconhecid|unrecognized",
                                 "a mensagem não diz que há argumento não reconhecido")


    def test_argparse_errors_never_echo_the_argv(self):
        """SPEC-0116:UT-04 (nenhum erro do argparse repete texto do argv: exit 2, valor ausente da saída)"""
        # SPEC-0116:UT-04
        secret = "Zp4" + "mK8v" + "Lq2x"
        cases = {
            "--prompt=valor": ["store", "--title", "Sistema X", "--prompt=" + secret],
            "prefixo de --generate": ["store", "--title", "Sistema X", "--gen=" + secret],
            "opção ambígua": ["store", "--u=" + secret, "--title", "Sistema X", "--prompt"],
            "valor como subcomando": [secret],
            "--length não numérico": ["store", "--title", "Sistema X", "--generate", "--length=" + secret],
        }
        for name, argv in cases.items():
            with self.subTest(caso=name):
                fake = mock.Mock(return_value=subprocess.CompletedProcess([], 0))
                with mock.patch.object(self.module.os, "isatty", side_effect=tty()), \
                        mock.patch.object(self.module, "run_adapter", fake), \
                        mock.patch.object(self.module.subprocess, "run", side_effect=AssertionError("processo")), \
                        mock.patch.object(self.module.subprocess, "Popen", side_effect=AssertionError("processo")):
                    code, out, err = call_main(self.module, argv)
                self.assertEqual(code, 2, out + err)
                self.assertEqual(fake.call_args_list, [], "run_adapter chamado com argumento inválido")
                self.assertNotIn(secret, out)
                self.assertNotIn(secret, err)
                self.assertTrue(err.strip(), "erro sem mensagem no stderr")


# ---------------------------------------------------------------- UT-05

class StoreProcessTest(StoreCase):
    def test_store_runs_one_list_without_shell_and_without_piping_a_value(self):
        """SPEC-0116:UT-05 (subprocess.run uma vez, lista, sem shell, sem input= nem stdin=PIPE)"""
        # SPEC-0116:UT-05
        for mode in (["--prompt"], ["--generate"]):
            with self.subTest(modo=mode[0]):
                def fake_run(argv, *args, **kwargs):
                    return subprocess.CompletedProcess(argv, 0)
                with mock.patch.object(self.module.os, "isatty", side_effect=tty()), \
                        mock.patch.object(self.module.subprocess, "run", side_effect=fake_run) as run, \
                        mock.patch.object(self.module.subprocess, "Popen",
                                          side_effect=AssertionError("Popen não é usado")):
                    code, out, err = call_main(self.module, ["store", "--group", "Trabalho", "--title", "Sistema X",
                                                             "--username", "u", *mode])
                self.assertEqual(code, 0, out + err)
                self.assertEqual(run.call_count, 1, run.call_args_list)
                args, kwargs = run.call_args
                argv = args[0] if args else kwargs.get("args")
                self.assertIsInstance(argv, list, "argv tem de ser lista")
                self.assertEqual(Path(str(argv[0])).resolve(), self.cli.resolve(), argv)
                self.assertEqual(argv[1], "add", argv)
                self.assertNotEqual(kwargs.get("shell"), True, "shell=True")
                self.assertNotIn("input", kwargs, "o valor não vai por stdin")
                self.assertNotEqual(kwargs.get("stdin"), subprocess.PIPE, "o valor não vai por stdin")
                self.assertEqual([str(a) for a in argv[-2:]], [str(self.database), "Trabalho/Sistema X"], argv)


# ---------------------------------------------------------------- UT-06

class ManagerFailureTest(StoreCase):
    def test_manager_failure_exits_1_once_with_the_hint(self):
        """SPEC-0116:UT-06 (CLI falsa sai com 1: exit 1 com a orientação, uma única chamada)"""  # SPEC-0116:UT-06
        with mock.patch.dict(os.environ, {EXIT_ENV: "1"}), \
                mock.patch.object(self.module.os, "isatty", side_effect=tty()):
            code, out, err = call_main(self.module, ["store", "--group", "Trabalho", "--title", "Sistema X",
                                                     "--prompt"])
        self.assertEqual(code, 1, out + err)
        self.assertIn(MANAGER_FAILED.format(code=1), err)
        self.assertNotIn("ref:", out)
        calls = recorded_calls(self.sandbox.bin)
        self.assertEqual(len(calls), 1, f"nova tentativa: {calls}")
        self.assertEqual(calls[0]["argv"], ["add", "-p", str(self.database), "Trabalho/Sistema X"], calls)


# ---------------------------------------------------------------- UT-07

class StoreDocsTest(unittest.TestCase):
    def read(self, path):
        if not path.is_file():
            self.fail(f"{path.relative_to(REPO)} não existe")
        return path.read_text(encoding="utf-8")

    def test_skill_md_describes_store(self):
        """SPEC-0116:UT-07 (SKILL.md: store, os dois modos, terminal, referência e o agente nunca pede o valor)"""
        # SPEC-0116:UT-07
        text = self.read(SKILL_MD)
        for word in ("vault.py store", "--prompt", "--generate", "--title", "--group", "keepass://"):
            with self.subTest(palavra=word):
                self.assertIn(word, text)
        lower = text.lower()
        self.assertIn("terminal interativo", lower)
        self.assertRegex(lower, r"nunca (pede|pergunta|solicita)[^.\n]*valor",
                         "SKILL.md não diz que o agente nunca pede o valor")

    def store_section(self):
        text = self.read(SKILL_MD)
        match = re.search(r"(?ms)^## Guardar uma credencial.*?(?=^## |\Z)", text)
        self.assertIsNotNone(match, "SKILL.md sem a seção ## Guardar uma credencial")
        return match.group(0)

    def test_store_section_sends_the_person_to_a_separate_terminal_not_bang(self):
        """SPEC-0116:UT-07 (o store roda num terminal à parte, nunca pelo prefixo ! do Claude Code)"""
        # SPEC-0116:UT-07
        section = self.store_section()
        self.assertNotRegex(section, r"`!`|prefixo\s+!|\bmodo\s+!", "o modo ! não tem TTY: o store sai com 3")
        self.assertRegex(section.lower(),
                         r"terminal\s+(à|a)\s+parte|terminal\s+(separado|pr[óo]prio|externo)"
                         r"|fora\s+do\s+claude\s+code|outra\s+janela\s+de\s+terminal",
                         "a seção do store não orienta rodar num terminal à parte")

    def test_store_section_says_the_reference_is_deterministic(self):
        """SPEC-0116:UT-07 (referência keepass://GRUPO/TITULO montada de --group/--title, sem a saída)"""
        # SPEC-0116:UT-07
        section = self.store_section()
        self.assertRegex(section, r"(?i)keepass://<?grupo>?/<?t[íi]tulo>?")
        for option in ("--group", "--title"):
            with self.subTest(opcao=option):
                self.assertIn(option, section)
        lower = section.lower()
        self.assertRegex(lower, r"determin[íi]stic|(monta|constr[óo]i|deriva|calcula)[^.\n]*refer[êe]ncia",
                         "a seção não diz que o agente monta a referência")
        self.assertRegex(lower, r"sem\s+(precisar|depender|ver|ler)[^.\n]*sa[íi]da",
                         "a seção não diz que a referência não depende da saída do store")


    def test_adapters_md_maps_add_options(self):
        """SPEC-0116:UT-07 (references/adapters.md: add -> -k -u --url --notes -p -g -L -l -U -n -s, 2.7)"""
        # SPEC-0116:UT-07
        text = self.read(ADAPTERS_MD)
        self.assertRegex(text, r"`add`")
        self.assertIn("2.7", text)
        for option in ("-k", "-u", "--url", "--notes", "-p", "-g", "-L", "-l", "-U", "-n", "-s"):
            with self.subTest(opcao=option):
                self.assertRegex(text, rf"`{re.escape(option)}(?=[ `])")


if __name__ == "__main__":
    unittest.main()
