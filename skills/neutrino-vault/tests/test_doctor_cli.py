"""doctor e run_adapter do vault.py (SPEC-0115: UT-05, UT-06 e IT-01).
Run: python3 -m unittest discover -s skills/neutrino-vault/tests -p test_doctor_cli.py

Contrato (seção 6 da SPEC-0115):
- `doctor [--json]`: uma linha "OK|AVISO|ERRO <item> — <detalhe>" por item, nesta ordem: config, manager
  ("keepassxc (esquema keepass)"), database, key_file (só se configurado), cli, clip_seconds. Exit 0 sem ERRO, 1 com
  ERRO, 3 sem configuração. `--json`: {"findings": [{"level", "item", "detail"}, ...]}.
- cli: ERRO "keepassxc-cli não encontrado: instale o KeePassXC ou ponha o caminho em cli"; AVISO "versão X abaixo da
  2.7 testada"; ERRO se --version falha ou passa de 10 s. Nunca exceção.
- `run_adapter(adapter, operation, args, interactive)`: monta [cli, subcomando, *args]; não interativo captura a
  saída (só `version`), com timeout de 10 s; nunca shell=True; operação fora de `operations` é erro antes de
  qualquer processo.

A CLI do KeePassXC é sempre a falsa de fakes.py; o PATH dos processos só tem a pasta dela.
"""
import json
import os
import subprocess
import time
import unittest
from unittest import mock

from fakes import recorded_argv
from vault_support import (
    CLI_MISSING,
    DOCTOR_ITEMS,
    Sandbox,
    call_main,
    doctor_rows,
    fn,
    output,
    same_path,
    vault,
)

LEVELS = {"ok": "OK", "aviso": "AVISO", "warn": "AVISO", "warning": "AVISO", "erro": "ERRO", "error": "ERRO"}
ADAPTER_CONTRACT = {
    "scheme": "keepass",
    "binary": "keepassxc-cli",
    "known_paths": ["/Applications/KeePassXC.app/Contents/MacOS/keepassxc-cli",
                    "C:\\Program Files\\KeePassXC\\keepassxc-cli.exe"],
    "operations": {"version": "--version", "add": "add", "clip": "clip", "search": "search"},
}


class DoctorCase(unittest.TestCase):
    def setUp(self):
        self.sandbox = Sandbox(self)

    def doctor(self, *extra, timeout=60, **env_kwargs):
        result = self.sandbox.run("doctor", *extra, timeout=timeout, **env_kwargs)
        self.assertNotIn("Traceback", result.stderr, output(result))
        return result

    def rows(self, result):
        rows = doctor_rows(result.stdout)
        self.assertTrue(rows, f"doctor sem linhas OK|AVISO|ERRO: {output(result)}")
        return rows

    def assert_order(self, rows, with_key_file=False):
        items = [item for _, item, _ in rows]
        expected = [item for item in DOCTOR_ITEMS if with_key_file or item != "key_file"]
        self.assertEqual([item for item in items if item in DOCTOR_ITEMS], expected, rows)

    def level_of(self, rows, item):
        found = [(level, detail) for level, name, detail in rows if name == item]
        self.assertEqual(len(found), 1, f"esperada uma linha {item}: {rows}")
        return found[0]


# ---------------------------------------------------------------- UT-05

class DoctorFindingsTest(DoctorCase):
    def test_missing_database_is_an_error(self):
        """SPEC-0115:UT-05 (banco ausente: ERRO database, exit 1)"""  # SPEC-0115:UT-05
        sb = self.sandbox
        sb.fake_cli()
        sb.minimal_config(database=sb.database(create=False))
        result = self.doctor()
        self.assertEqual(result.returncode, 1, output(result))
        rows = self.rows(result)
        self.assert_order(rows)
        level, detail = self.level_of(rows, "database")
        self.assertEqual(level, "ERRO", rows)
        self.assertIn(str(sb.cofres / "pessoal.kdbx"), detail)

    def test_database_that_is_a_folder_is_an_error(self):
        """SPEC-0115:UT-05 (banco que não é arquivo: ERRO database)"""  # SPEC-0115:UT-05
        sb = self.sandbox
        sb.fake_cli()
        folder = sb.cofres / "pasta.kdbx"
        folder.mkdir()
        sb.minimal_config(database=folder)
        result = self.doctor()
        self.assertEqual(result.returncode, 1, output(result))
        self.assertEqual(self.level_of(self.rows(result), "database")[0], "ERRO")

    def test_missing_cli_is_an_error_with_the_install_hint(self):
        """SPEC-0115:UT-05 (CLI ausente: ERRO cli com a orientação; known_paths trocado no teste)"""
        # SPEC-0115:UT-05
        sb = self.sandbox
        module = vault()
        sb.minimal_config()
        adapters = getattr(module, "ADAPTERS", None)
        self.assertIsInstance(adapters, dict, "vault.ADAPTERS não existe (SPEC-0115)")
        missing = str(sb.root / "nao-existe" / "keepassxc-cli")
        with mock.patch.dict(os.environ, sb.env(with_cli_path=False), clear=True), \
                mock.patch.dict(adapters["keepassxc"], {"known_paths": [missing]}):
            try:
                code, out, err = call_main(module, ["doctor"])
            except Exception as exc:  # noqa: BLE001 — o doctor nunca lança exceção
                self.fail(f"doctor levantou {type(exc).__name__}: {exc}")
        self.assertEqual(code, 1, out + err)
        rows = doctor_rows(out)
        self.assert_order(rows)
        level, detail = self.level_of(rows, "cli")
        self.assertEqual(level, "ERRO", rows)
        self.assertIn(CLI_MISSING, f"{detail}", rows)

    def test_configured_cli_that_does_not_exist_is_an_error(self):
        """SPEC-0115:UT-05 (cli configurada que não existe: ERRO cli, nunca exceção)"""  # SPEC-0115:UT-05
        sb = self.sandbox
        sb.fake_cli()
        sb.minimal_config(extra=f"cli: {sb.root / 'nao-existe' / 'keepassxc-cli'}\n")
        result = self.doctor()
        self.assertEqual(result.returncode, 1, output(result))
        self.assertEqual(self.level_of(self.rows(result), "cli")[0], "ERRO")

    def test_old_version_is_a_warning(self):
        """SPEC-0115:UT-05 (versão 2.6.6: AVISO cli; sem ERRO, exit 0)"""  # SPEC-0115:UT-05
        sb = self.sandbox
        sb.fake_cli(version="2.6.6")
        sb.minimal_config()
        result = self.doctor()
        rows = self.rows(result)
        level, detail = self.level_of(rows, "cli")
        self.assertEqual(level, "AVISO", rows)
        self.assertIn("versão 2.6.6 abaixo da 2.7 testada", detail)
        self.assertNotIn("ERRO", [lvl for lvl, _, _ in rows], rows)
        self.assertEqual(result.returncode, 0, output(result))

    def test_failing_version_is_an_error(self):
        """SPEC-0115:UT-05 (--version que sai com erro: ERRO cli)"""  # SPEC-0115:UT-05
        sb = self.sandbox
        sb.fake_cli(exit_code=1)
        sb.minimal_config()
        result = self.doctor()
        self.assertEqual(result.returncode, 1, output(result))
        self.assertEqual(self.level_of(self.rows(result), "cli")[0], "ERRO")

    def test_stuck_cli_is_an_error_after_the_10_second_timeout(self):
        """SPEC-0115:UT-05 (CLI que dorme 30 s: ERRO cli por timeout, sem esperar os 30 s)"""  # SPEC-0115:UT-05
        sb = self.sandbox
        sb.fake_cli(sleep=30)
        sb.minimal_config()
        started = time.monotonic()
        result = self.doctor(timeout=40)
        elapsed = time.monotonic() - started
        self.assertEqual(result.returncode, 1, output(result))
        rows = self.rows(result)
        self.assert_order(rows)
        level, detail = self.level_of(rows, "cli")
        self.assertEqual(level, "ERRO", rows)
        self.assertNotIn(CLI_MISSING, detail, "timeout virou 'não encontrado'")
        self.assertLess(elapsed, 25, f"doctor esperou {elapsed:.1f} s (timeout do contrato: 10 s)")

    def test_missing_key_file_is_an_error_and_its_line_comes_after_database(self):
        """SPEC-0115:UT-05 (key_file configurado e ausente: ERRO key_file, na ordem do contrato)"""
        # SPEC-0115:UT-05
        sb = self.sandbox
        sb.fake_cli()
        sb.minimal_config(extra=f"key_file: {sb.cofres / 'nao-existe.keyx'}\n")
        result = self.doctor()
        self.assertEqual(result.returncode, 1, output(result))
        rows = self.rows(result)
        self.assert_order(rows, with_key_file=True)
        self.assertEqual(self.level_of(rows, "key_file")[0], "ERRO")

    def test_json_has_one_finding_per_item_in_order(self):
        """SPEC-0115:UT-05 (--json: findings com level, item e detail na ordem do texto)"""  # SPEC-0115:UT-05
        sb = self.sandbox
        sb.fake_cli()
        sb.minimal_config(database=sb.database(create=False))
        result = self.doctor("--json")
        self.assertEqual(result.returncode, 1, output(result))
        data = json.loads(result.stdout)
        findings = data.get("findings")
        self.assertIsInstance(findings, list, data)
        for finding in findings:
            self.assertEqual(sorted(finding), ["detail", "item", "level"], finding)
        self.assertEqual([f["item"] for f in findings if f["item"] in DOCTOR_ITEMS],
                         [i for i in DOCTOR_ITEMS if i != "key_file"], findings)
        database = next(f for f in findings if f["item"] == "database")
        self.assertEqual(LEVELS.get(str(database["level"]).lower()), "ERRO", database)


# ---------------------------------------------------------------- UT-06

class RunAdapterTest(DoctorCase):
    def setUp(self):
        super().setUp()
        self.module = vault()
        self.run_adapter = fn("run_adapter")
        self.cli = self.sandbox.fake_cli()
        self.sandbox.minimal_config()
        patcher = mock.patch.dict(os.environ, self.sandbox.env(), clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_adapter_table_matches_the_contract(self):
        """SPEC-0115:UT-06 (ADAPTERS: keepassxc com scheme, binary, known_paths e operations do contrato)"""
        # SPEC-0115:UT-06
        adapters = fn("ADAPTERS")
        self.assertEqual(sorted(adapters), ["keepassxc"], adapters)
        adapter = adapters["keepassxc"]
        for key, value in ADAPTER_CONTRACT.items():
            with self.subTest(campo=key):
                actual = adapter.get(key)
                if key == "known_paths":
                    actual = list(actual or [])
                self.assertEqual(actual, value)

    def test_version_runs_a_list_without_shell_with_timeout_and_captured_output(self):
        """SPEC-0115:UT-06"""  # SPEC-0115:UT-06
        def fake_run(argv, *args, **kwargs):
            return subprocess.CompletedProcess(argv, 0, stdout="2.7.11\n", stderr="")
        with mock.patch.object(self.module.subprocess, "run", side_effect=fake_run) as run, \
                mock.patch.object(self.module.subprocess, "Popen", side_effect=AssertionError("Popen não é usado")):
            self.run_adapter("keepassxc", "version", [], interactive=False)
        self.assertEqual(run.call_count, 1, run.call_args_list)
        args, kwargs = run.call_args
        argv = args[0] if args else kwargs.get("args")
        self.assertIsInstance(argv, list, "argv tem de ser lista")
        self.assertTrue(same_path(argv[0], self.cli), f"argv[0] não é a CLI resolvida: {argv}")
        self.assertEqual(argv[1:], ["--version"], argv)
        self.assertNotEqual(kwargs.get("shell"), True, "shell=True")
        self.assertEqual(kwargs.get("timeout"), 10, kwargs)
        captured = kwargs.get("capture_output") is True or (
            kwargs.get("stdout") == subprocess.PIPE and kwargs.get("stderr") in (subprocess.PIPE, subprocess.STDOUT))
        self.assertTrue(captured, f"saída não capturada: {kwargs}")

    def test_interactive_operation_inherits_the_terminal(self):
        """SPEC-0115:UT-06 (interativo: [cli, subcomando, *args], sem capturar e sem shell)"""  # SPEC-0115:UT-06
        def fake_run(argv, *args, **kwargs):
            return subprocess.CompletedProcess(argv, 0)
        with mock.patch.object(self.module.subprocess, "run", side_effect=fake_run) as run:
            self.run_adapter("keepassxc", "clip", ["banco.kdbx", "Trabalho/Exemplo", "10"], interactive=True)
        self.assertEqual(run.call_count, 1, run.call_args_list)
        args, kwargs = run.call_args
        argv = args[0] if args else kwargs.get("args")
        self.assertIsInstance(argv, list)
        self.assertTrue(same_path(argv[0], self.cli), argv)
        self.assertEqual(argv[1:], ["clip", "banco.kdbx", "Trabalho/Exemplo", "10"], argv)
        self.assertNotEqual(kwargs.get("shell"), True)
        self.assertNotEqual(kwargs.get("capture_output"), True, "interativo não captura a saída")
        for stream in ("stdin", "stdout", "stderr", "input"):
            self.assertIsNone(kwargs.get(stream), f"interativo herda o terminal ({stream}={kwargs.get(stream)!r})")

    def test_operation_outside_the_table_fails_before_any_process(self):
        """SPEC-0115:UT-06 (show, export, attachment-export e adaptador desconhecido: erro sem processo)"""
        # SPEC-0115:UT-06
        cases = (("keepassxc", "show"), ("keepassxc", "export"), ("keepassxc", "attachment-export"),
                 ("bitwarden", "version"))
        for adapter, operation in cases:
            with self.subTest(adapter=adapter, operation=operation):
                raised = None
                with mock.patch.object(self.module.subprocess, "run") as run, \
                        mock.patch.object(self.module.subprocess, "Popen") as popen:
                    try:
                        self.run_adapter(adapter, operation, [], interactive=False)
                    except Exception as exc:  # noqa: BLE001 — o tipo do erro fica com o Implementer
                        raised = exc
                self.assertIsNotNone(raised, "operação fora da tabela não levantou erro")
                self.assertFalse(run.called, "processo aberto para operação fora da tabela")
                self.assertFalse(popen.called)
        self.assertEqual(recorded_argv(self.sandbox.bin), [], "a CLI falsa foi chamada")


# ---------------------------------------------------------------- IT-01

class InitAndDoctorProcessTest(DoctorCase):
    def test_init_then_doctor_all_ok_and_error_after_removing_the_database(self):
        """SPEC-0115:IT-01"""  # SPEC-0115:IT-01
        sb = self.sandbox
        sb.fake_cli(version="2.7.11")
        database = sb.database("vazio.kdbx")

        init = sb.run("init", "--manager", "keepassxc", "--database", database)
        self.assertEqual(init.returncode, 0, output(init))

        result = self.doctor()
        self.assertEqual(result.returncode, 0, output(result))
        rows = self.rows(result)
        self.assert_order(rows)
        self.assertEqual({level for level, _, _ in rows}, {"OK"}, rows)
        self.assertIn("keepassxc (esquema keepass)", self.level_of(rows, "manager")[1])
        self.assertIn("2.7.11", self.level_of(rows, "cli")[1])
        self.assertIn("10", self.level_of(rows, "clip_seconds")[1])
        self.assertIn(str(sb.config_file), self.level_of(rows, "config")[1])
        self.assertEqual(recorded_argv(sb.bin), [["--version"]], "o doctor só pode rodar --version")

        data = json.loads(self.doctor("--json").stdout)
        self.assertEqual({LEVELS.get(str(f.get("level")).lower()) for f in data["findings"]}, {"OK"}, data)

        database.unlink()
        broken = self.doctor()
        self.assertEqual(broken.returncode, 1, output(broken))
        self.assertEqual(self.level_of(self.rows(broken), "database")[0], "ERRO")


if __name__ == "__main__":
    unittest.main()
