"""O PR de versão deste repositório (SPEC-0125, ADR-0031): o script que sobe as versões e a checagem adaptada.

Run: python3 -m unittest discover -s tests/plugin -p test_release_version.py

UT-07: `scripts/release_version.py` roda como na vida real, chamado pelo `release` com o `sdd-config.yml` deste
repositório, numa cópia num repositório git temporário. Skills, scripts e configuração são os de verdade; versões,
CHANGELOGs e specs são trocados por valores fixos, para o teste não mudar a cada versão. O dia vem de SOURCE_DATE_EPOCH.

UT-08: `check_plugin_version.py` roda como na CI (`--base <ref>`), num repositório mínimo.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CHECK_SCRIPT = Path(__file__).resolve().parent / "check_plugin_version.py"
RELEASE_SCRIPT = "scripts/release_version.py"
PLUGIN_JSON = ".claude-plugin/plugin.json"
CONFIG = "docs/specs/sdd-config.yml"
INDEX = "docs/specs/INDEX.md"
TOOL_COPY = "tools/sdd/spec_graph.py"

# skill: (script, constante de versão, versão na cópia)
SKILLS = {
    "gluon-spec": ("spec_graph.py", "SDD_TOOL_VERSION", "2026.12.5"),
    "photon-brain": ("brain.py", "BRAIN_VERSION", "2026.11.9"),
    "boson-atlas": ("atlas.py", "ATLAS_VERSION", "2026.10.3"),
    "neutrino-vault": ("vault.py", "VAULT_VERSION", "2026.12.1"),
}
PLUGIN_VERSION = "2026.12.14"
DAY = "2026-12-23"
HAND_NOTE = "- Nota escrita à mão antes da versão\n  que continua na linha de baixo"

_BASE = {}


def script_of(skill: str) -> str:
    return f"skills/{skill}/scripts/{SKILLS[skill][0]}"


def changelog_of(skill: str) -> str:
    return f"skills/{skill}/CHANGELOG.md"


def old_changelog(skill: str) -> str:
    """CHANGELOG de uma skill na cópia; os da photon-brain e da gluon-spec têm uma nota ainda sem versão."""
    note = f"### Added\n{HAND_NOTE}\n\n" if skill in ("photon-brain", "gluon-spec") else ""
    return (f"# Changelog\n\nMudanças da `{skill}`.\n\n## [Unreleased]\n\n{note}"
            f"## [{SKILLS[skill][2]}] - 2026-10-02\n\n### Added\n- Versão anterior\n")


def setUpModule():
    tmp = Path(tempfile.mkdtemp()).resolve()
    env = {"GITHUB_ACTIONS": "", "SDD_CONFIG_HOME": str(tmp / "user"), "SDD_RELEASE_SPECS": "", "SOURCE_DATE_EPOCH": "",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
           "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    _BASE.update(tmp=tmp, env={name: os.environ.get(name) for name in env})
    os.environ.update(env)


def tearDownModule():
    for name, value in _BASE["env"].items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    shutil.rmtree(_BASE["tmp"], ignore_errors=True)


class TempRepo:
    def __init__(self, root: Path):
        self.root = root

    def git(self, *args) -> str:
        out = subprocess.run(["git", *args], check=False, cwd=self.root, capture_output=True, encoding="utf-8")
        if out.returncode != 0:
            raise AssertionError(f"preparo do teste: git {' '.join(args)}\n{out.stdout}{out.stderr}")
        return out.stdout.strip()

    def write(self, rel: str, text: str):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def append(self, rel: str, text: str):
        self.write(rel, self.read(rel) + text)

    def read(self, rel: str) -> str:
        return (self.root / rel).read_bytes().decode("utf-8")

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def python(self, script, *args, env=None):
        return subprocess.run([sys.executable, str(script), *args], check=False, cwd=self.root, capture_output=True,
                              encoding="utf-8", env={**os.environ, **(env or {})})

    def check(self, base: str):
        return self.python(CHECK_SCRIPT, "--base", base)


# ---------------------------------------------------------------- UT-07: o script de versão

def epoch(day: str) -> str:
    """11 h UTC: o mesmo dia em UTC e no fuso de quem roda o teste (de -11 h a +12 h)."""
    moment = datetime.datetime.strptime(day, "%Y-%m-%d").replace(hour=11, tzinfo=datetime.timezone.utc)
    return str(int(moment.timestamp()))


def numbers(version: str) -> tuple:
    return tuple(int(part) for part in version.split("."))


def spec_text(sid: str, title: str, kind: str, touches: str) -> str:
    return (f"---\nid: {sid}\ntitle: {title}\ntier: full\ntype: {kind}\nstatus: approved\ncreated: 2026-12-01\n"
            f"touches: [{touches}]\n---\n\n# {sid} — {title}\n")


class RepositoryCopy(TempRepo):
    """Este repositório, com versões, CHANGELOGs e specs fixos; o último commit do plugin.json é a versão anterior, que
    também subiu a neutrino-vault."""

    def set_constant(self, skill: str, version: str):
        name = SKILLS[skill][1]
        text, count = re.subn(rf'^{name} = "[^"]*"', f'{name} = "{version}"', self.read(script_of(skill)), flags=re.MULTILINE)
        if count != 1:
            raise AssertionError(f"preparo do teste: {name} aparece {count} vez(es) em {script_of(skill)}")
        self.write(script_of(skill), text)

    def constant(self, skill: str) -> str:
        return re.search(rf'^{SKILLS[skill][1]} = "([^"]*)"', self.read(script_of(skill)), re.MULTILINE).group(1)

    def set_plugin(self, version: str):
        text, count = re.subn(r'"version": "[^"]*"', f'"version": "{version}"', self.read(PLUGIN_JSON))
        if count != 1:
            raise AssertionError(f"preparo do teste: version aparece {count} vez(es) em {PLUGIN_JSON}")
        self.write(PLUGIN_JSON, text)

    def plugin(self) -> str:
        return json.loads(self.read(PLUGIN_JSON))["version"]

    def close(self, sid: str, title: str, touches: str, kind="feature", files=()):
        """O PR comum de uma spec: muda `files`, fecha a spec e não toca em índice, CHANGELOG nem versão."""
        for rel in files:
            self.append(rel, "\n")
        self.write(f"docs/specs/{sid}-x.md", spec_text(sid, title, kind, touches).replace("approved", "implemented"))
        self.commit(f"feat: {title}")

    def release(self, day=DAY):
        return self.python("skills/gluon-spec/scripts/spec_graph.py", "release", env={"SOURCE_DATE_EPOCH": epoch(day)})

    def changed(self) -> set:
        return set(self.git("diff", "HEAD", "--name-only").split()) | set(
            self.git("ls-files", "--others", "--exclude-standard").split())


def build_copy() -> Path:
    root = _BASE["tmp"] / "copy"
    if root.exists():
        return root
    root.mkdir()
    ignore = shutil.ignore_patterns("__pycache__", "tests")
    for folder in ("skills", "scripts", ".claude-plugin"):
        shutil.copytree(REPO / folder, root / folder, ignore=ignore)
    copy = RepositoryCopy(root)
    copy.git("init", "-q", "-b", "main")
    copy.write(CONFIG, (REPO / CONFIG).read_text(encoding="utf-8"))
    copy.write(INDEX, "# índice da última versão\n")
    copy.write(TOOL_COPY, 'SDD_TOOL_VERSION = "2026.10.1"  # cópia antiga\n')
    copy.write("docs/guia.md", "guia\n")
    copy.write("docs/specs/SPEC-0001-x.md", spec_text("SPEC-0001", "Carrinho", "feature", "docs/**"))
    for skill, (_, _, version) in SKILLS.items():
        copy.set_constant(skill, version)
        copy.write(changelog_of(skill), old_changelog(skill))
        copy.write(f"skills/{skill}/tests/test_x.py", "# teste\n")
    copy.set_constant("neutrino-vault", "2026.11.4")
    copy.set_plugin("2026.12.13")
    copy.commit("feat: tudo")
    copy.append("skills/neutrino-vault/SKILL.md", "\nMudança que já saiu na versão 2026.12.14.\n")
    copy.commit("feat: muda a neutrino-vault antes da versão")
    copy.set_constant("neutrino-vault", SKILLS["neutrino-vault"][2])
    copy.set_plugin(PLUGIN_VERSION)
    copy.commit("chore: versão 2026.12.14")
    return root


class ReleaseVersionTest(unittest.TestCase):
    def setUp(self):
        self.assertTrue((REPO / RELEASE_SCRIPT).is_file(), f"{RELEASE_SCRIPT} não existe (script de versão da SPEC-0125)")
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.count = 0

    def copy(self) -> RepositoryCopy:
        self.count += 1
        root = self.tmp / f"copy{self.count}"
        shutil.copytree(build_copy(), root, symlinks=True)
        return RepositoryCopy(root)

    def released(self, copy: RepositoryCopy, day=DAY):
        out = copy.release(day)
        self.assertEqual(out.returncode, 0, f"release na cópia do repositório\n{out.stdout}{out.stderr}")
        return out

    def assert_released(self, copy: RepositoryCopy, plugin: str, versions: dict):
        """Sobem o plugin e as skills de `versions`; o resto da cópia não muda."""
        self.assertEqual(copy.plugin(), plugin, "versão do plugin")
        self.assertEqual({skill: copy.constant(skill) for skill in SKILLS},
                         {skill: versions.get(skill, before) for skill, (_, _, before) in SKILLS.items()},
                         "sobe só a skill com mudança fora de tests/ desde a última vez que a constante dela mudou")
        self.assertEqual(copy.read(TOOL_COPY), copy.read(script_of("gluon-spec")), f"{TOOL_COPY} é a cópia da ferramenta")
        self.assertEqual(copy.changed(), {INDEX, PLUGIN_JSON, TOOL_COPY, *map(script_of, versions), *map(changelog_of, versions)},
                         "o PR de versão não leva outra mudança")
        for rel in (PLUGIN_JSON, *map(script_of, versions)):
            self.assertEqual(copy.git("diff", "HEAD", "--numstat", "--", rel).split()[:2], ["1", "1"],
                             f"{rel}: só a linha da versão muda")

    def section(self, copy: RepositoryCopy, skill: str, version: str, day=DAY) -> str:
        """Miolo da seção nova; confere que o [Unreleased] ficou vazio antes dela e que as anteriores não mudaram."""
        text = copy.read(changelog_of(skill))
        before, _, after = old_changelog(skill).partition("## [Unreleased]\n")
        released = after[after.index("## ["):]
        self.assertTrue(text.startswith(before + "## [Unreleased]\n"), text)
        self.assertTrue(text.endswith(released), f"as versões anteriores mudaram:\n{text}")
        middle = text[len(before + "## [Unreleased]\n"):-len(released)]
        blank, title, body = middle.partition(f"## [{version}] - {day}\n")
        self.assertTrue(title, f"{changelog_of(skill)} sem a seção [{version}] - {day}:\n{text}")
        self.assertEqual(blank.strip(), "", "o [Unreleased] novo fica vazio")
        return body

    def test_one_skill_changed(self):
        """SPEC-0125:UT-07 — sobem o plugin e a skill mudada; a entrada sai no CHANGELOG dela, e só nele."""
        copy = self.copy()
        copy.close("SPEC-0002", "Busca por contexto", "skills/photon-brain/**, docs/**", files=["skills/photon-brain/SKILL.md"])
        self.released(copy)
        self.assert_released(copy, "2026.12.15", {"photon-brain": "2026.12.1"})
        body = self.section(copy, "photon-brain", "2026.12.1")
        self.assertIn(HAND_NOTE + "\n", body, "a nota escrita à mão entra na versão")
        self.assertIn("- Busca por contexto (SPEC-0002)\n", body)
        self.assertEqual(body.count("### Added"), 1, body)

    def test_several_skills_changed(self):
        """SPEC-0125:UT-07 — cada spec no CHANGELOG das skills que ela toca; mudança só em tests/ não sobe a skill."""
        copy = self.copy()
        copy.close("SPEC-0002", "Modo novo", "skills/gluon-spec/scripts/spec_graph.py, skills/neutrino-vault/**",
                   files=[script_of("gluon-spec"), "skills/neutrino-vault/references/adapters.md"])
        copy.close("SPEC-0003", "Cópia sem eco", "skills/neutrino-vault/scripts/vault.py", kind="fix",
                   files=[script_of("neutrino-vault")])
        copy.close("SPEC-0004", "Guia revisto", "docs/**, tests/plugin/**", files=["docs/guia.md"])
        copy.append("skills/boson-atlas/tests/test_x.py", "# outro caso\n")
        copy.commit("test: mais um caso da boson-atlas")
        base = copy.git("rev-parse", "HEAD")
        self.released(copy)
        self.assert_released(copy, "2026.12.15", {"gluon-spec": "2026.12.6", "neutrino-vault": "2026.12.2"})
        entries = {skill: re.findall(r"^### .+|^- .+", self.section(copy, skill, version), re.MULTILINE)
                   for skill, version in (("gluon-spec", "2026.12.6"), ("neutrino-vault", "2026.12.2"))}
        self.assertEqual(entries, {"gluon-spec": ["### Added", HAND_NOTE.splitlines()[0], "- Modo novo (SPEC-0002)"],
                                   "neutrino-vault": ["### Added", "- Modo novo (SPEC-0002)",
                                                      "### Fixed", "- Cópia sem eco (SPEC-0003)"]})

        copy.commit("chore: versão 2026.12.15")
        accepted = copy.check(base)
        self.assertEqual(accepted.returncode, 0, f"a checagem aceita o PR que o script montou\n{accepted.stdout}{accepted.stderr}")
        again = copy.release()
        self.assertEqual(again.returncode, 3, f"o marcador andou: nada a versionar\n{again.stdout}{again.stderr}")

    def test_spec_without_a_new_entry_is_listed_with_the_reason(self):
        """SPEC-0125:UT-07 — sem skill nos `touches`, ou já citada no CHANGELOG dela; citada de passagem ganha entrada."""
        copy = self.copy()
        hand = "- Busca já anotada (SPEC-0002)\n- Limite revisto, como na SPEC-0003\n"
        copy.write(changelog_of("photon-brain"), old_changelog("photon-brain").replace(HAND_NOTE + "\n", hand))
        copy.commit("docs: anota a busca")
        copy.close("SPEC-0002", "Busca por contexto", "skills/photon-brain/**", files=["skills/photon-brain/SKILL.md"])
        copy.close("SPEC-0003", "Limite novo", "skills/photon-brain/**", files=["skills/photon-brain/SKILL.md"])
        copy.close("SPEC-0004", "Guia revisto", "docs/**", files=["docs/guia.md"])
        out = self.released(copy)
        self.assertEqual(self.section(copy, "photon-brain", "2026.12.1").strip(),
                         f"### Added\n{hand}- Limite novo (SPEC-0003)")
        for word, sid in (("citad", "SPEC-0002"), ("skill", "SPEC-0004")):
            lines = [line for line in (out.stdout + out.stderr).splitlines() if word in line.lower()]
            self.assertIn(sid, "\n".join(lines), f"a saída lista a {sid} e diz o motivo\n{out.stdout}{out.stderr}")
            self.assertNotIn("SPEC-0003", "\n".join(lines), "essa ganhou entrada")

    def test_each_spec_without_an_entry_appears_once(self):
        """SPEC-0125:UT-07 — um motivo por spec, sem repetir entre o `release` e o script; `escrito` só cita o que mudou."""
        copy = self.copy()
        for skill, ids in (("gluon-spec", ("SPEC-0002", "SPEC-0003")), ("photon-brain", ("SPEC-0004",)),
                           ("boson-atlas", ("SPEC-0004",))):
            items = "".join(f"- Já anotada ({sid})\n" for sid in ids)
            copy.write(changelog_of(skill), old_changelog(skill).replace("### Added\n- Versão", f"### Added\n{items}- Versão"))
            copy.set_constant(skill, "2026.12.20")
        copy.commit("chore: versão com as entregas já anotadas")
        for sid, touches in (("SPEC-0002", "skills/gluon-spec/tests/**"), ("SPEC-0003", "docs/**"),
                             ("SPEC-0004", "skills/photon-brain/tests/**, skills/boson-atlas/tests/**"), ("SPEC-0005", "docs/**"),
                             ("SPEC-0006", "skills/neutrino-vault/tests/**")):
            copy.close(sid, f"Entrega {sid[-1]}", touches)
        out = self.released(copy)
        lines = [line for line in (out.stdout + out.stderr).splitlines() if not line.startswith("Specs da versão")]
        self.assertEqual({sid: "\n".join(lines).count(sid) for sid in map("SPEC-000{}".format, range(2, 7))},
                         {"SPEC-0002": 1, "SPEC-0003": 1, "SPEC-0004": 1, "SPEC-0005": 1, "SPEC-0006": 0},
                         f"vezes que cada spec aparece com o motivo\n{out.stdout}{out.stderr}")
        self.assertEqual(copy.changed(), {INDEX, PLUGIN_JSON, TOOL_COPY, changelog_of("neutrino-vault")})
        written = "\n".join(line for line in lines if re.search(r"\bescrit", line))
        self.assertIn(INDEX, written)
        for skill in ("gluon-spec", "photon-brain", "boson-atlas"):
            self.assertNotIn(changelog_of(skill), written, "ficou igual ao da HEAD")

    def test_spec_of_a_skill_that_only_changed_tests(self):
        """SPEC-0125:UT-07 — a skill não sobe, e a entrada espera no `[Unreleased]` dela pela próxima versão."""
        copy = self.copy()
        copy.close("SPEC-0002", "Coletor mais coberto", "skills/boson-atlas/tests/**", kind="refactor",
                   files=["skills/boson-atlas/tests/test_x.py"])
        self.released(copy)
        atlas = changelog_of("boson-atlas")
        self.assertEqual(copy.plugin(), "2026.12.15")
        self.assertEqual({skill: copy.constant(skill) for skill in SKILLS}, {skill: SKILLS[skill][2] for skill in SKILLS})
        self.assertEqual(copy.changed(), {INDEX, PLUGIN_JSON, TOOL_COPY, atlas})
        before, title, after = old_changelog("boson-atlas").partition("## [Unreleased]\n")
        text = copy.read(atlas)
        self.assertTrue(text.startswith(before + title) and text.endswith(after.lstrip("\n")), text)
        middle = text[len(before + title):-len(after.lstrip("\n"))]
        self.assertEqual([line for line in middle.splitlines() if line], ["### Changed", "- Coletor mais coberto (SPEC-0002)"])

        copy.commit("chore: versão 2026.12.15")
        copy.close("SPEC-0003", "Guia revisto", "docs/**", files=["docs/guia.md"])
        self.released(copy)
        self.assertEqual(copy.changed(), {INDEX, PLUGIN_JSON}, "a entrada que o PR de versão gravou não conta como mudança da skill")

    def test_no_skill_changed(self):
        """SPEC-0125:UT-07 — o plugin sobe sempre, para o marcador andar; nenhum CHANGELOG muda."""
        copy = self.copy()
        copy.close("SPEC-0002", "Guia revisto", "docs/**", files=["docs/guia.md"])
        self.released(copy)
        self.assert_released(copy, "2026.12.15", {})

    def test_skill_counts_since_its_own_last_version(self):
        """SPEC-0125:UT-07 — o plugin.json mudou por outro motivo, ou só outra skill subiu nele: a mudança não some."""
        def other_field(copy):
            text = copy.read(PLUGIN_JSON)
            copy.write(PLUGIN_JSON, re.sub(r'("description": ")', r"\1Outro texto. ", text, count=1))
            copy.commit("docs: descrição do plugin")

        def other_skill(copy):
            copy.set_constant("neutrino-vault", "2026.12.2")
            copy.set_plugin("2026.12.15")
            copy.commit("chore: versão 2026.12.15")

        for change, plugin in ((other_field, "2026.12.15"), (other_skill, "2026.12.16")):
            with self.subTest(marker=change.__name__):
                copy = self.copy()
                copy.close("SPEC-0002", "Busca por contexto", "skills/photon-brain/**", files=["skills/photon-brain/SKILL.md"])
                change(copy)
                self.released(copy)
                self.assertEqual((copy.plugin(), copy.constant("photon-brain")), (plugin, "2026.12.1"))
                self.assertIn("- Busca por contexto (SPEC-0002)\n", self.section(copy, "photon-brain", "2026.12.1"))

    def test_constant_only_mentioned_is_not_a_version(self):
        """SPEC-0125:UT-07 — o commit que cita o nome da constante não conta como versão."""
        copy = self.copy()
        copy.close("SPEC-0002", "Modo novo", "skills/gluon-spec/**", files=["skills/gluon-spec/SKILL.md"])
        copy.append(script_of("gluon-spec"), '\n# a versão fica em SDD_TOOL_VERSION = "AAAA.MM.N"\n')
        copy.commit("docs: comentário que cita a constante")
        self.released(copy)
        self.assert_released(copy, "2026.12.15", {"gluon-spec": "2026.12.6"})

    def test_skill_changed_in_parallel_to_the_version_pr(self):
        """SPEC-0125:UT-07 — a skill mudada na base com o PR de versão aberto sobe na seguinte; a que já subiu fica igual."""
        def squash(copy):
            copy.git("merge", "-q", "--squash", "versao")
            copy.git("commit", "-q", "-m", "chore: versão 2026.12.15")

        def merge(copy):
            copy.git("merge", "-q", "--no-ff", "-m", "chore: versão 2026.12.15", "versao")

        for enter in (squash, merge):
            with self.subTest(how=enter.__name__):
                copy = self.copy()
                copy.close("SPEC-0002", "Modo novo", "skills/gluon-spec/**", files=["skills/gluon-spec/SKILL.md"])
                copy.git("checkout", "-q", "-b", "versao")
                self.released(copy)
                copy.commit("chore: versão 2026.12.15")
                copy.git("checkout", "-q", "main")
                copy.close("SPEC-0003", "Busca por contexto", "skills/photon-brain/**", files=["skills/photon-brain/SKILL.md"])
                enter(copy)
                self.released(copy)
                self.assertEqual((copy.plugin(), copy.constant("photon-brain"), copy.constant("gluon-spec")),
                                 ("2026.12.16", "2026.12.1", "2026.12.6"))
                self.assertIn("- Busca por contexto (SPEC-0003)\n", self.section(copy, "photon-brain", "2026.12.1"))

    def test_signed_commits_do_not_hide_the_last_version(self):
        """SPEC-0125:UT-07 (`log.showSignature=true` põe a conferência da assinatura na saída do `git log`)"""
        signer = self.tmp / "assina"
        signer.write_text('#!/bin/sh\ncase "$*" in *--verify*) echo "assinatura conferida" >&2;; *) cat > /dev/null; '
                          'echo "[GNUPG:] SIG_CREATED x" >&2; printf -- "-----BEGIN PGP SIGNATURE-----\\nx\\n'
                          '-----END PGP SIGNATURE-----\\n";; esac\n', encoding="utf-8")
        signer.chmod(0o755)
        copy = self.copy()
        for key, value in (("gpg.program", str(signer)), ("commit.gpgSign", "true"), ("log.showSignature", "true")):
            copy.git("config", key, value)
        copy.set_constant("photon-brain", "2026.12.1")
        copy.commit("chore: versão da photon-brain")
        copy.close("SPEC-0002", "Busca por contexto", "skills/photon-brain/**", files=["skills/photon-brain/SKILL.md"])
        self.released(copy)
        self.assertEqual(copy.constant("photon-brain"), "2026.12.2")

    def test_next_number(self):
        """SPEC-0125:UT-07 — N+1 no mesmo mês, 1 no mês novo, e nunca menor que a versão atual."""
        for current, day, expected in (("2026.12.9", "2026-12-23", (2026, 12, 10)), ("2026.9.30", "2026-10-02", (2026, 10, 1)),
                                       ("2026.12.14", "2027-01-05", (2027, 1, 1)), ("2027.1.3", "2026-12-31", (2027, 1, 4))):
            with self.subTest(current=current, day=day):
                copy = self.copy()
                copy.set_constant("photon-brain", current)
                copy.set_plugin(current)
                copy.commit(f"chore: versão {current}")
                copy.close("SPEC-0002", "Busca por contexto", "skills/photon-brain/**", files=["skills/photon-brain/SKILL.md"])
                self.released(copy, day)
                self.assertEqual((numbers(copy.plugin()), numbers(copy.constant("photon-brain"))), (expected, expected))
                self.section(copy, "photon-brain", copy.constant("photon-brain"), day)


# ---------------------------------------------------------------- UT-08: a checagem da versão

RELEASE = "base_branch: main\nindex_policy: release\n"
SPEC_GRAPH = script_of("gluon-spec")
FILES = {
    "README.md": "v1\n",
    INDEX: "índice\n",
    "docs/specs/SPEC-0001-x.md": "status: approved\n",
    "hooks/session_start.py": "HOOK = 1\n",
    "scripts/fermion_doctor.py": "DOCTOR = 1\n",
    TOOL_COPY: "cópia antiga\n",
    "tools/sdd/README.md": "cópia da ferramenta\n",
    "skills/gluon-spec/SKILL.md": "v1\n",
    **{changelog_of(skill): old_changelog(skill) for skill in SKILLS},
    **{script_of(skill): f'"""CLI."""\nimport sys\n\n{name} = "{version}"\nCATALOG_VERSION = "2026.09"\n\n\ndef main():\n    return 0\n'
       for skill, (_, name, version) in SKILLS.items()},
}
# Mensagens da regra de hoje (SPEC-0056), que valem sem a política e com `commit`.
TODAY_FINDING = (f"plugin-version: skills/** mudou, mas a versão de {PLUGIN_JSON} (2026.12.14) não é maior que a da base "
                 "(2026.12.14); suba para AAAA.MM.N maior, senão `claude plugin update` não traz a mudança\n")
TODAY_OK = "ok: versão do plugin 2026.12.14 -> 2026.12.15\n"


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.r = TempRepo(self.tmp)
        self.r.git("init", "-q", "-b", "main")
        for rel, text in FILES.items():
            self.r.write(rel, text)
        self.plugin(PLUGIN_VERSION)
        self.r.write(CONFIG, RELEASE)
        self.base = self.r.commit("base")

    def plugin(self, version: str, **fields):
        data = {"name": "fermion", "version": version, "description": "Skills", "mcpServers": {"fermion": {"command": "python3"}}}
        data.update(fields)
        self.r.write(PLUGIN_JSON, json.dumps({key: value for key, value in data.items() if value is not None}, indent=2) + "\n")

    def restart(self, base=None):
        self.r.git("reset", "-q", "--hard", base or self.base)

    def bump(self, skill: str, version="2026.12.30"):
        _, name, before = SKILLS[skill]
        self.r.write(script_of(skill), FILES[script_of(skill)].replace(f'{name} = "{before}"', f'{name} = "{version}"'))

    def version_pr(self, version="2026.12.15"):
        """Tudo o que o PR de versão pode mudar."""
        self.plugin(version)
        self.r.write(INDEX, "índice novo\n")
        for skill in SKILLS:
            self.bump(skill)
            self.r.append(changelog_of(skill), "- Entrada nova\n")
        self.r.write(TOOL_COPY, self.r.read(SPEC_GRAPH))

    def verdict(self, code: int, *words, base=None):
        out = self.r.python(CHECK_SCRIPT, "--base", base or self.base)
        output = out.stdout + out.stderr
        self.assertEqual(out.returncode, code, output or "(sem saída)")
        self.assertNotIn("Traceback", output)
        for word in words:
            self.assertIn(word, output)
        return output


class ReleasePolicyCheckTest(CheckTest):
    def test_common_pr_does_not_need_a_new_version(self):
        """SPEC-0125:UT-08"""
        for label, config in (("release", RELEASE), ("entre aspas", 'index_policy: "release"\n'),
                              ("com comentário", "# política\nindex_policy: release  # PR de versão\nrelease_marker: x\n")):
            with self.subTest(config=label):
                self.restart()
                self.r.write(CONFIG, config)
                for rel in ("skills/gluon-spec/SKILL.md", SPEC_GRAPH, "hooks/session_start.py", "scripts/fermion_doctor.py"):
                    self.r.append(rel, "# mudança\n")
                self.r.commit("feat: muda a skill")
                self.verdict(0)

    def test_common_pr_behind_a_newer_base(self):
        """SPEC-0125:UT-08 — a versão da base subiu depois que a branch saiu; o PR não mexeu nela e passa."""
        self.r.git("checkout", "-qb", "work")
        self.r.append("skills/gluon-spec/SKILL.md", "mudança\n")
        self.r.commit("feat: muda a skill")
        self.r.git("checkout", "-q", "main")
        self.version_pr()
        self.r.commit("chore: versão 2026.12.15")
        self.r.git("checkout", "-q", "work")
        self.verdict(0, base="main")
        self.plugin("2026.12.15")
        self.r.commit("chore: a mesma versão que já entrou na base")
        self.verdict(1, "2026.12.15", base="main")

    def test_version_pr_goes_up_and_only_changes_generated_files(self):
        """SPEC-0125:UT-08"""
        self.version_pr()
        self.r.commit("chore: versão")
        self.verdict(0)
        for version in ("2026.12.13", "2026.9.99", "2026.12"):
            with self.subTest(version=version):
                self.restart()
                self.version_pr(version)
                self.r.commit("chore: versão que não sobe")
                self.verdict(1, version)

    def test_version_pr_with_another_change_is_refused(self):
        """SPEC-0125:UT-08 — a mensagem diz qual arquivo não pode estar no PR de versão."""
        def other_line(rel, old, new):
            def change():
                text = self.r.read(rel)
                self.assertIn(old, text, "preparo do teste")
                self.r.write(rel, text.replace(old, new))
            return change

        def move_hook():
            self.r.git("mv", "hooks/session_start.py", "tools/sdd/session_start.py")

        cases = [(rel, lambda rel=rel: self.r.append(rel, "mudança\n")) for rel in (
            "README.md", CONFIG, "docs/specs/SPEC-0001-x.md", "hooks/session_start.py", "scripts/fermion_doctor.py",
            "skills/gluon-spec/SKILL.md")]
        cases += [
            ("skills/gluon-spec/references/novo.md", lambda: self.r.write("skills/gluon-spec/references/novo.md", "novo\n")),
            ("skills/gluon-spec/SKILL.md", lambda: (self.r.root / "skills/gluon-spec/SKILL.md").unlink()),
            ("hooks/session_start.py", move_hook),
            (SPEC_GRAPH, other_line(SPEC_GRAPH, "return 0", "return 1")),
            (SPEC_GRAPH, other_line(SPEC_GRAPH, 'CATALOG_VERSION = "2026.09"', 'CATALOG_VERSION = "2026.12"')),
            (SPEC_GRAPH, other_line(SPEC_GRAPH, "import sys\n", "")),
        ]
        for rel, change in cases:
            with self.subTest(file=rel, change=getattr(change, "__name__", "")):
                self.restart()
                self.version_pr()
                change()
                self.r.commit("chore: versão com outra mudança")
                self.verdict(1, rel)

    def test_version_pr_only_changes_the_version_in_the_plugin_json(self):
        """SPEC-0125:UT-08 — outro campo do plugin.json é mudança de comportamento; a mensagem diz o campo ou o arquivo."""
        for label, fields in (("valor de dentro", {"mcpServers": {"fermion": {"command": "node"}}}),
                              ("campo removido", {"mcpServers": None}), ("campo novo", {"hooks": "./hooks.json"}),
                              ("descrição", {"description": "Outra"})):
            with self.subTest(change=label):
                self.restart()
                self.version_pr()
                self.plugin("2026.12.15", **fields)
                self.r.commit("chore: versão com outro campo mudado")
                self.assertRegex(self.verdict(1), rf"plugin\.json|{next(iter(fields))}")

    def test_version_pr_needs_the_tool_copy_equal_to_the_script(self):
        """SPEC-0125:UT-08 — a cópia que julga os PRs em tools/sdd/ é o script da skill, byte a byte."""
        copy = self.r.root / TOOL_COPY
        for label, change in (("outro conteúdo", lambda: self.r.append(TOOL_COPY, "# a mais\n")),
                              ("fim de linha", lambda: self.r.write(TOOL_COPY, self.r.read(TOOL_COPY).replace("\n", "\r\n"))),
                              ("apagada", copy.unlink), ("esquecida", lambda: self.r.write(TOOL_COPY, FILES[TOOL_COPY]))):
            with self.subTest(copy=label):
                self.restart()
                self.version_pr()
                change()
                self.r.commit("chore: versão com a cópia diferente")
                self.verdict(1, TOOL_COPY)

    def test_unreadable_policy_is_refused(self):
        """SPEC-0125:UT-08 — sem saber a política, a checagem reprova, mesmo com a versão maior."""
        for label, config in (("valor desconhecido", b"index_policy: sempre\n"), ("lista", b"index_policy: [release]\n"),
                              ("recuada", b"base_branch: main\n  index_policy: release\n"),
                              ("repetida", b"index_policy: commit\nindex_policy: release\n"),
                              ("fora de UTF-8", b"index_policy: release\n# pol\xedtica\n")):
            with self.subTest(config=label):
                self.restart()
                (self.r.root / CONFIG).write_bytes(config)
                self.r.append("skills/gluon-spec/SKILL.md", "mudança\n")
                self.plugin("2026.12.15")
                self.r.commit("feat: política que não dá para ler")
                self.verdict(1, "index_policy" if label != "fora de UTF-8" else "sdd-config.yml")


class TodayRuleCheckTest(CheckTest):
    def test_without_the_release_policy_the_rule_is_the_same(self):
        """SPEC-0125:UT-08 — a política é a da HEAD, seja qual for a da base; as mensagens são as de hoje."""
        for label, config in (("sem a chave", "base_branch: main\n"), ("commit", "index_policy: commit\n"),
                              ("sem o arquivo", None)):
            for version, code, message in ((PLUGIN_VERSION, 1, TODAY_FINDING), ("2026.12.15", 0, TODAY_OK)):
                with self.subTest(config=label, version=version):
                    self.restart()
                    if config is None:
                        (self.r.root / CONFIG).unlink()
                    else:
                        self.r.write(CONFIG, config)
                    self.r.append("skills/gluon-spec/SKILL.md", "mudança\n")
                    self.plugin(version)
                    self.r.commit("feat: muda a skill")
                    self.assertEqual(self.verdict(code), message)

    def test_the_pr_that_adopts_the_policy_already_follows_it(self):
        """SPEC-0125:UT-08 — base sem a chave e HEAD com `release`: vale a regra nova."""
        self.r.write(CONFIG, "base_branch: main\n")
        base = self.r.commit("chore: base sem a política")
        self.r.write(CONFIG, RELEASE)
        self.r.append("skills/gluon-spec/SKILL.md", "mudança\n")
        self.r.commit("feat: adota a política")
        self.verdict(0, base=base)


if __name__ == "__main__":
    unittest.main()
