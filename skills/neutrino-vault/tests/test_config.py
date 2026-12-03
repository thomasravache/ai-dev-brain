"""Configuração local, init e config do vault.py (SPEC-0115: UT-01 a UT-04).
Run: python3 -m unittest discover -s skills/neutrino-vault/tests -p test_config.py

Contrato (seção 6 da SPEC-0115):
- config.yml em $VAULT_CONFIG_HOME/config.yml; sem a variável, ~/.config/neutrino-vault/config.yml.
- chaves: manager (obrigatória), database (obrigatória, ~ expandido), key_file, cli, clip_seconds (1..120, padrão 10).
- `init --manager M --database CAMINHO [--key-file] [--cli] [--clip-seconds N] [--force] [--json]`: grava o arquivo;
  existente sem --force sai com 2 e "já existe: <caminho> (use --force)".
- `config [--json]`: configuração efetiva, com os padrões e a CLI resolvida (cli da configuração, senão PATH, senão
  known_paths do adaptador). Sem configuração: exit 3 com a orientação do init (também no doctor).
- Erros de configuração: exit 2, mensagem cita a chave e nunca o valor.

Isolamento: HOME, XDG_CONFIG_HOME e VAULT_CONFIG_HOME temporários; PATH só com a pasta da CLI falsa (fakes.py).
"""
import json
import os
import re
import unittest
from unittest import mock

from vault_support import (
    CREDENTIAL_NAMES,
    NOT_CONFIGURED,
    Sandbox,
    call_main,
    config_json,
    output,
    same_path,
    vault,
)


def yaml_value(text, key):
    """Valor de `key: valor` de primeiro nível (aspas simples ou duplas tiradas); None quando ausente."""
    match = re.search(rf"^{re.escape(key)}:\s*(.*?)\s*(?:#.*)?$", text, re.MULTILINE)
    if not match:
        return None
    return match.group(1).strip().strip("'\"")


class ConfigCase(unittest.TestCase):
    def setUp(self):
        self.sandbox = Sandbox(self)


# ---------------------------------------------------------------- UT-01

class InitTest(ConfigCase):
    def test_init_writes_config_and_refuses_to_overwrite_without_force(self):
        """SPEC-0115:UT-01"""  # SPEC-0115:UT-01
        sb = self.sandbox
        first = sb.database("a.kdbx")
        result = sb.run("init", "--manager", "keepassxc", "--database", first)
        self.assertEqual(result.returncode, 0, output(result))
        self.assertTrue(sb.config_file.is_file(), f"init não gravou {sb.config_file}")
        self.assertIn(str(sb.config_file), result.stdout, "init não imprimiu o caminho gravado")
        text = sb.config_file.read_text(encoding="utf-8")
        self.assertEqual(yaml_value(text, "manager"), "keepassxc", text)
        self.assertTrue(same_path(yaml_value(text, "database"), first), text)
        self.assertFalse((sb.home / ".config" / "neutrino-vault").exists(),
                         "init gravou na pasta padrão com VAULT_CONFIG_HOME definido")

        before = sb.config_file.read_bytes()
        second = sb.database("b.kdbx")
        again = sb.run("init", "--manager", "keepassxc", "--database", second)
        self.assertEqual(again.returncode, 2, output(again))
        self.assertIn(f"já existe: {sb.config_file} (use --force)", output(again))
        self.assertEqual(sb.config_file.read_bytes(), before, "init sem --force mudou o arquivo")

        forced = sb.run("init", "--manager", "keepassxc", "--database", second, "--force")
        self.assertEqual(forced.returncode, 0, output(forced))
        self.assertTrue(same_path(yaml_value(sb.config_file.read_text(encoding="utf-8"), "database"), second))

    def test_init_json_prints_the_config_path(self):
        """SPEC-0115:UT-01 (--json: {"config": <caminho>})"""  # SPEC-0115:UT-01
        sb = self.sandbox
        result = sb.run("init", "--manager", "keepassxc", "--database", sb.database(), "--json")
        self.assertEqual(result.returncode, 0, output(result))
        data = json.loads(result.stdout)
        self.assertTrue(same_path(data.get("config"), sb.config_file), data)

    def test_init_writes_the_optional_keys(self):
        """SPEC-0115:UT-01 (--key-file, --cli e --clip-seconds entram no arquivo)"""  # SPEC-0115:UT-01
        sb = self.sandbox
        key_file = sb.cofres / "pessoal.keyx"
        key_file.write_bytes(b"")
        cli = sb.fake_cli()
        result = sb.run("init", "--manager", "keepassxc", "--database", sb.database(), "--key-file", key_file,
                        "--cli", cli, "--clip-seconds", "25")
        self.assertEqual(result.returncode, 0, output(result))
        text = sb.config_file.read_text(encoding="utf-8")
        self.assertTrue(same_path(yaml_value(text, "key_file"), key_file), text)
        self.assertTrue(same_path(yaml_value(text, "cli"), cli), text)
        self.assertEqual(yaml_value(text, "clip_seconds"), "25", text)

    def test_init_without_variable_writes_the_default_folder_under_home(self):
        """SPEC-0115:UT-01 (sem VAULT_CONFIG_HOME: ~/.config/neutrino-vault/config.yml)"""  # SPEC-0115:UT-01
        sb = self.sandbox
        result = sb.run("init", "--manager", "keepassxc", "--database", sb.database(), config_home=False)
        self.assertEqual(result.returncode, 0, output(result))
        default = sb.home / ".config" / "neutrino-vault" / "config.yml"
        self.assertTrue(default.is_file(), f"init não gravou {default}")
        self.assertFalse(sb.config_file.exists())


# ---------------------------------------------------------------- UT-02

class EffectiveConfigTest(ConfigCase):
    def test_defaults_and_cli_resolved_from_path(self):
        """SPEC-0115:UT-02 (clip_seconds 10 e a CLI falsa do PATH)"""  # SPEC-0115:UT-02
        sb = self.sandbox
        cli = sb.fake_cli()
        database = sb.database()
        sb.minimal_config(database)
        data = config_json(self, sb.run("config", "--json"))
        self.assertEqual(data.get("manager"), "keepassxc", data)
        self.assertTrue(same_path(data.get("database"), database), data)
        self.assertEqual(str(data.get("clip_seconds")), "10", data)
        self.assertTrue(same_path(data.get("cli"), cli), f"cli não é a falsa do PATH: {data}")

        text = sb.run("config")
        self.assertEqual(text.returncode, 0, output(text))
        self.assertIn(str(database), text.stdout)

    def test_configured_cli_wins_over_path(self):
        """SPEC-0115:UT-02 (cli da configuração antes do PATH)"""  # SPEC-0115:UT-02
        sb = self.sandbox
        sb.fake_cli()
        other = sb.root / "outra-cli" / "keepassxc-cli"
        other.parent.mkdir()
        other.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        other.chmod(0o755)
        sb.minimal_config(extra=f"cli: {other}\n")
        data = config_json(self, sb.run("config", "--json"))
        self.assertTrue(same_path(data.get("cli"), other), data)

    def test_database_with_tilde_is_expanded(self):
        """SPEC-0115:UT-02 (~ expandido no caminho do banco)"""  # SPEC-0115:UT-02
        sb = self.sandbox
        sb.fake_cli()
        (sb.home / "Cofres").mkdir()
        (sb.home / "Cofres" / "pessoal.kdbx").write_bytes(b"")
        sb.write_config("manager: keepassxc\ndatabase: ~/Cofres/pessoal.kdbx\n")
        data = config_json(self, sb.run("config", "--json"))
        self.assertTrue(same_path(data.get("database"), sb.home / "Cofres" / "pessoal.kdbx"), data)

    def test_cli_falls_back_to_known_paths(self):
        """SPEC-0115:UT-02 (sem a falsa no PATH: o primeiro known_paths que existe)"""  # SPEC-0115:UT-02
        sb = self.sandbox
        module = vault()
        known = sb.root / "Applications" / "KeePassXC.app" / "Contents" / "MacOS" / "keepassxc-cli"
        known.parent.mkdir(parents=True)
        known.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        known.chmod(0o755)
        sb.minimal_config()
        adapters = getattr(module, "ADAPTERS", None)
        self.assertIsInstance(adapters, dict, "vault.ADAPTERS não existe (SPEC-0115)")
        self.assertIn("keepassxc", adapters)
        env = sb.env(with_cli_path=False)
        missing = str(sb.root / "nao-existe" / "keepassxc-cli")
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.dict(adapters["keepassxc"], {"known_paths": [missing, str(known)]}):
            code, out, err = call_main(module, ["config", "--json"])
        self.assertEqual(code, 0, out + err)
        data = json.loads(out)
        self.assertTrue(same_path(data.get("cli"), known), data)

    def test_without_config_config_and_doctor_exit_3_with_the_init_hint(self):
        """SPEC-0115:UT-02 (sem configuração: exit 3 e a frase do contrato)"""  # SPEC-0115:UT-02
        sb = self.sandbox
        sb.fake_cli()
        for command in (("config",), ("config", "--json"), ("doctor",), ("doctor", "--json")):
            with self.subTest(command=" ".join(command)):
                result = sb.run(*command)
                self.assertEqual(result.returncode, 3, output(result))
                self.assertIn(NOT_CONFIGURED, output(result))
                self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(sb.config_home.exists() and any(sb.config_home.iterdir()), "config/doctor gravou algo")


# ---------------------------------------------------------------- UT-03

class CredentialKeyTest(ConfigCase):
    def assert_refused(self, key, value):
        sb = self.sandbox
        sb.minimal_config(extra=f"{key}: {value}\n")
        for command in (("config",), ("config", "--json"), ("doctor",), ("doctor", "--json")):
            with self.subTest(key=key, command=" ".join(command)):
                result = sb.run(*command)
                self.assertEqual(result.returncode, 2, output(result))
                text = sb.clean(output(result))
                self.assertIn(f"a configuração guarda só caminhos e números: tire a chave {key}", text)
                self.assertNotIn(value, text, f"o valor de {key} apareceu na saída")
                self.assertNotIn("Traceback", result.stderr)

    def test_password_and_master_token_are_refused_without_the_value(self):
        """SPEC-0115:UT-03"""  # SPEC-0115:UT-03
        self.sandbox.fake_cli()
        self.assert_refused("password", "abc123")
        self.assert_refused("Master_Token", "zz")

    def test_every_credential_name_is_refused_ignoring_case(self):
        """SPEC-0115:UT-03 (password, senha, passwd, token, secret, segredo, master, pin; maiúsculas ou não)"""
        # SPEC-0115:UT-03
        self.sandbox.fake_cli()
        for name in CREDENTIAL_NAMES:
            for key in (name, name.upper()):
                self.assert_refused(key, "VALOR" + "-NAO-REPETIR")


# ---------------------------------------------------------------- UT-04

CASES_INVALID = {
    "gerenciador sem adaptador": ("manager: bitwarden\ndatabase: {db}\n",
                                  "gerenciador sem adaptador: bitwarden (existem: keepassxc)", None),
    "chave desconhecida": ("manager: keepassxc\ndatabase: {db}\ncor: azul\n", "chave desconhecida: cor", "azul"),
    "clip_seconds 0": ("manager: keepassxc\ndatabase: {db}\nclip_seconds: 0\n", "clip_seconds fora de 1..120",
                       None),
    "clip_seconds 121": ("manager: keepassxc\ndatabase: {db}\nclip_seconds: 121\n",
                         "clip_seconds fora de 1..120", None),
    "sem database": ("manager: keepassxc\n", "falta a chave obrigatória: database", None),
    "sem manager": ("database: {db}\n", "falta a chave obrigatória: manager", None),
}


class InvalidConfigTest(ConfigCase):
    def test_each_invalid_config_exits_2_with_the_contract_message(self):
        """SPEC-0115:UT-04"""  # SPEC-0115:UT-04
        sb = self.sandbox
        sb.fake_cli()
        database = sb.database()
        for label, (text, message, hidden) in CASES_INVALID.items():
            sb.write_config(text.format(db=database))
            for command in (("config",), ("config", "--json"), ("doctor",), ("doctor", "--json")):
                with self.subTest(caso=label, command=" ".join(command)):
                    result = sb.run(*command)
                    self.assertEqual(result.returncode, 2, output(result))
                    self.assertIn(message, output(result))
                    self.assertNotIn("Traceback", result.stderr)
                    if hidden:
                        self.assertNotIn(hidden, sb.clean(output(result)), "o valor apareceu na saída")

    def test_init_refuses_unknown_manager_and_clip_out_of_range(self):
        """SPEC-0115:UT-04 (init valida como config e doctor, sem gravar)"""  # SPEC-0115:UT-04
        sb = self.sandbox
        database = sb.database()
        cases = {
            "gerenciador": (["--manager", "bitwarden"], "gerenciador sem adaptador: bitwarden (existem: keepassxc)"),
            "clip 0": (["--manager", "keepassxc", "--clip-seconds", "0"], "clip_seconds fora de 1..120"),
            "clip 121": (["--manager", "keepassxc", "--clip-seconds", "121"], "clip_seconds fora de 1..120"),
        }
        for label, (args, message) in cases.items():
            with self.subTest(caso=label):
                result = sb.run("init", *args, "--database", database)
                self.assertEqual(result.returncode, 2, output(result))
                self.assertIn(message, output(result))
                self.assertFalse(sb.config_file.exists(), "init gravou uma configuração inválida")



# ---------------------------------------------------------------- Emenda v3

BAD_USER_PATH = "~nosuchuserxyz/a.kdbx"
BAD_USER = "nosuchuserxyz"
COMMANDS = (("config",), ("config", "--json"), ("doctor",), ("doctor", "--json"))


class AmendmentV3ConfigTest(ConfigCase):
    def test_unexpandable_path_exits_2_naming_the_key_without_the_value(self):
        """SPEC-0115:UT-04 (Emenda v3: ~usuarioinexistente em database, key_file ou cli)"""  # SPEC-0115:UT-04
        sb = self.sandbox
        sb.fake_cli()
        database = sb.database()
        configs = {
            "database": f"manager: keepassxc\ndatabase: {BAD_USER_PATH}\n",
            "key_file": f"manager: keepassxc\ndatabase: {database}\nkey_file: {BAD_USER_PATH}\n",
            "cli": f"manager: keepassxc\ndatabase: {database}\ncli: {BAD_USER_PATH}\n",
        }
        for key, text in configs.items():
            sb.write_config(text)
            for command in COMMANDS:
                with self.subTest(chave=key, command=" ".join(command)):
                    result = sb.run(*command)
                    self.assertFalse("Traceback" in result.stderr, f"traceback: {result.stderr.strip().splitlines()[-1:]}")
                    self.assertEqual(result.returncode, 2, output(result))
                    self.assertIn(f"caminho inválido na chave {key}", output(result))
                    self.assertNotIn(BAD_USER, output(result), "o valor apareceu na saída")

    def test_repeated_key_exits_2(self):
        """SPEC-0115:UT-04 (Emenda v3: chave repetida)"""  # SPEC-0115:UT-04
        sb = self.sandbox
        sb.fake_cli()
        sb.write_config(f"manager: keepassxc\ndatabase: {sb.database()}\nmanager: keepassxc\n")
        for command in COMMANDS:
            with self.subTest(command=" ".join(command)):
                result = sb.run(*command)
                self.assertFalse("Traceback" in result.stderr, f"traceback: {result.stderr.strip().splitlines()[-1:]}")
                self.assertEqual(result.returncode, 2, output(result))
                self.assertIn("chave repetida: manager", output(result))

    def test_config_with_utf8_bom_is_read(self):
        """SPEC-0115:UT-02 (Emenda v3: config.yml com BOM UTF-8, como o Bloco de Notas grava)"""  # SPEC-0115:UT-02
        sb = self.sandbox
        cli = sb.fake_cli()
        database = sb.database()
        sb.config_home.mkdir(parents=True, exist_ok=True)
        sb.config_file.write_bytes(b"\xef\xbb\xbf" + f"manager: keepassxc\ndatabase: {database}\n".encode("utf-8"))
        data = config_json(self, sb.run("config", "--json"))
        self.assertEqual(data.get("manager"), "keepassxc", data)
        self.assertTrue(same_path(data.get("database"), database), data)
        self.assertEqual(str(data.get("clip_seconds")), "10", data)
        self.assertTrue(same_path(data.get("cli"), cli), data)


class AmendmentV3InitTest(ConfigCase):
    def test_init_validates_before_writing(self):
        """SPEC-0115:UT-01 (Emenda v3: init valida com as regras do config e não grava nada)"""  # SPEC-0115:UT-01
        sb = self.sandbox
        sb.fake_cli()
        cases = {
            "database vazio": ["--database", ""],
            "database com usuário inexistente": ["--database", BAD_USER_PATH],
            "clip_seconds 0": ["--database", sb.database(), "--clip-seconds", "0"],
        }
        for label, args in cases.items():
            with self.subTest(caso=label):
                if sb.config_file.exists():
                    sb.config_file.unlink()  # sobra de um caso anterior que falhou
                result = sb.run("init", "--manager", "keepassxc", *args)
                self.assertFalse("Traceback" in result.stderr, f"traceback: {result.stderr.strip().splitlines()[-1:]}")
                self.assertEqual(result.returncode, 2, output(result))
                self.assertFalse(sb.config_file.exists(), "init gravou uma configuração inválida")
                if label == "database com usuário inexistente":
                    self.assertIn("caminho inválido na chave database", output(result))
                    self.assertNotIn(BAD_USER, output(result), "o valor apareceu na saída")


if __name__ == "__main__":
    unittest.main()
