"""Documentação da fundação da neutrino-vault (SPEC-0115:UT-10).
Run: python3 -m unittest discover -s skills/neutrino-vault/tests -p test_docs.py

- SKILL.md: frontmatter com `name: neutrino-vault`, os comandos init, config e doctor e a regra de que o valor do
  segredo nunca passa pelo chat;
- references/config.md: as cinco chaves (manager, database, key_file, cli, clip_seconds) e as recusas (nome de
  credencial, gerenciador sem adaptador, chave desconhecida, clip_seconds fora de 1..120, chave obrigatória);
- references/adapters.md: os campos do adaptador (scheme, binary, known_paths, operations), as operações permitidas
  (version, add, clip, search) e as proibidas (show, export, attachment-export);
- README.md da raiz lista a skill com link para o SKILL.md.
"""
import re
import unittest

from vault_support import ADAPTERS_MD, CONFIG_MD, REPO, SKILL_MD


def read(test, path):
    if not path.is_file():
        test.fail(f"{path.relative_to(REPO)} não existe (SPEC-0115)")
    return path.read_text(encoding="utf-8")


def frontmatter(text):
    match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    return match.group(1) if match else ""


class DocsTest(unittest.TestCase):
    def test_skill_md_has_name_commands_and_the_chat_rule(self):
        """SPEC-0115:UT-10 (SKILL.md)"""  # SPEC-0115:UT-10
        text = read(self, SKILL_MD)
        self.assertRegex(frontmatter(text), r"(?m)^name:\s*neutrino-vault\s*$")
        self.assertRegex(frontmatter(text), r"(?m)^description:\s*\S")
        for command in ("vault.py init", "vault.py config", "vault.py doctor", "--manager", "--database"):
            with self.subTest(command=command):
                self.assertIn(command, text)
        self.assertRegex(text.lower(), r"nunca passa pelo chat")

    def test_config_md_has_the_five_keys_and_the_refusals(self):
        """SPEC-0115:UT-10 (references/config.md)"""  # SPEC-0115:UT-10
        text = read(self, CONFIG_MD)
        for key in ("manager", "database", "key_file", "cli", "clip_seconds", "VAULT_CONFIG_HOME",
                    "~/.config/neutrino-vault"):
            with self.subTest(key=key):
                self.assertIn(key, text)
        lower = text.lower()
        for refusal in ("password", "token", "secret", "1..120", "gerenciador sem adaptador", "chave desconhecida",
                        "falta a chave obrigatória"):
            with self.subTest(refusal=refusal):
                self.assertIn(refusal, lower)

    def test_adapters_md_has_fields_allowed_and_forbidden_operations(self):
        """SPEC-0115:UT-10 (references/adapters.md)"""  # SPEC-0115:UT-10
        text = read(self, ADAPTERS_MD)
        for word in ("scheme", "binary", "known_paths", "operations", "run_adapter", "keepassxc", "keepass"):
            with self.subTest(campo=word):
                self.assertIn(word, text)
        for operation in ("version", "add", "clip", "search", "show", "export", "attachment-export"):
            with self.subTest(operacao=operation):
                self.assertRegex(text, rf"`{re.escape(operation)}`")

    def test_readme_lists_the_skill(self):
        """SPEC-0115:UT-10 (README.md)"""  # SPEC-0115:UT-10
        text = (REPO / "README.md").read_text(encoding="utf-8")
        self.assertTrue("skills/neutrino-vault/SKILL.md" in text, "README.md sem link para skills/neutrino-vault/SKILL.md")
        self.assertTrue("`neutrino-vault`" in text, "README.md não lista a skill `neutrino-vault`")


if __name__ == "__main__":
    unittest.main()
