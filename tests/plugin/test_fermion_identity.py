"""O que é o Fermion e seus princípios, com agnóstico em primeiro (SPEC-0123).

Run: python3 -m unittest discover -s tests/plugin -p test_fermion_identity.py

O README diz o que é o conjunto e fixa os seis princípios; o AGENTS.md repete os mesmos seis; a tabela de skills, o
plugin.json e o marketplace.json citam exatamente as skills da pasta skills/. As checagens que acusam problema
(`skills_findings` e `single_tool_findings`) são testadas contra exemplos que as violam e contra os arquivos reais.
"""
import json
import re
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
README = REPO / "README.md"
AGENTS = REPO / "AGENTS.md"
PLUGIN_JSON = REPO / ".claude-plugin" / "plugin.json"
MARKETPLACE_JSON = REPO / ".claude-plugin" / "marketplace.json"
GLUON_SKILL = REPO / "skills" / "gluon-spec" / "SKILL.md"

FERMION_SECTION = "O que é o Fermion"
SKILLS_SECTION = "Skills"
NAMES_SECTION = "Nomes e histórico"
PRINCIPLES_SECTION = "Princípios do Fermion"
MANDATES_SECTION = "Non-negotiable mandates"

# Texto da §3 da spec, sem os marcadores de negrito.
PRINCIPLES = [
    ("Agnóstico: o núcleo é Markdown e scripts Python só com a biblioteca padrão. Recurso de uma ferramenta "
     "específica entra só como adaptador opcional."),
    "A pessoa decide: o agente propõe e executa; aprovação e produção são humanas.",
    "O estado fica nos arquivos, não na conversa.",
    "Evidência acima de afirmação: teste antes do código e prova em cada gate.",
    "Script no que é determinístico, agente no que exige julgamento.",
    "Segredo nunca passa pelo agente.",
]

# Mandatos que já existiam: o ADR-0024 e a SPEC-0011 os citam pelo número.
MANDATES = {
    1: "Testing veto.",
    2: "Contract first.",
    3: "Existing architecture is law.",
    4: "Best fit, with evidence, for new products.",
    5: "Architecture is enforced by tests, not prose.",
    6: "Always deployable.",
    7: "Every change enters through a reviewed change request.",
    8: "Evidence over claims.",
    9: "Separation of duties.",
    10: "Done means proven and documented.",
}

DESCRIPTION_MAX = 200


# ---------------------------------------------------------------- leitura de Markdown

def read(path):
    return path.read_text(encoding="utf-8")


def sections(text):
    """[(título, corpo)] das seções "## ", na ordem do arquivo; ignora "## " dentro de bloco de código."""
    found, in_fence = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and line.startswith("## "):
            found.append((line[3:].strip(), []))
        elif found:
            found[-1][1].append(line)
    return [(title, "\n".join(body)) for title, body in found]


def section(text, title):
    """Corpo da seção com esse título; falha (não erro) quando ela não existe."""
    for found, body in sections(text):
        if found == title:
            return body
    raise AssertionError(f"seção '## {title}' não existe")


def unquoted(text):
    """Texto sem o marcador de citação ("> ") no começo das linhas."""
    return re.sub(r"^ {0,3}> ?", "", text, flags=re.MULTILINE)


def numbered_items(text):
    """[(número, texto)] da lista numerada, com as linhas de continuação juntas e os espaços normalizados."""
    items = []
    for line in unquoted(text).splitlines():
        start = re.match(r"^ {0,3}(\d+)\.\s+(.*)$", line)
        if start:
            items.append((int(start.group(1)), [start.group(2)]))
        elif not line.strip() or line.startswith("#"):
            if items:
                items[-1][1].append(None)  # fim do parágrafo: o que vem depois não é o item
        elif items and None not in items[-1][1]:
            items[-1][1].append(line)
    return [(number, " ".join(" ".join(part for part in parts if part).split())) for number, parts in items]


def principles(text):
    """Princípios de uma seção, na ordem, sem os marcadores de negrito."""
    return [item.replace("**", "") for _, item in numbered_items(text)]


def skill_rows(readme_text):
    """Linhas da tabela de "## Skills": listas de células, sem o cabeçalho e o separador."""
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in section(readme_text, SKILLS_SECTION).splitlines() if line.strip().startswith("|")]
    return rows[2:]


def visible(cell):
    """Texto que o leitor vê: o link vira o seu texto e os marcadores saem."""
    return re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cell).replace("`", "").replace("**", "")


# ---------------------------------------------------------------- skills citadas (UT-02)

NAME_RE = re.compile(r"(?<![\w-])[a-z][a-z0-9]*(?:-[a-z0-9]+)+(?![\w-])")

# Numa descrição em prosa, uma skill que não existe na pasta é reconhecida pelo padrão de nomes do conjunto
# (`<partícula>-<função>`). Assim um nome antigo ("antes `org-atlas`") ou uma palavra com hífen não são acusados.
PARTICLES = {"gluon", "photon", "boson", "neutrino", "muon", "electron", "positron", "proton", "neutron", "quark",
             "lepton", "hadron", "meson", "baryon", "tau", "higgs", "graviton", "axion"}


def skill_folders(root):
    """Nomes das pastas de skills/ que têm SKILL.md."""
    return {path.parent.name for path in (Path(root) / "skills").glob("*/SKILL.md")}


def cited_in_table(readme_text):
    """Skills da tabela do README: o primeiro nome da primeira célula (o nome antigo, se houver, vem depois)."""
    names = (NAME_RE.search(visible(row[0])) for row in skill_rows(readme_text))
    return {name.group(0) for name in names if name}


def cited_in_description(description, skills):
    """Skills citadas numa descrição em prosa: as da pasta e as que só têm cara de skill do conjunto."""
    return {name for name in NAME_RE.findall(description) if name in skills or name.split("-")[0] in PARTICLES}


def skills_findings(skills, readme_text, plugin_description, marketplace_description):
    """Uma linha "<fonte>: ..." por skill da pasta que a fonte não cita e por skill citada que não existe."""
    sources = (
        ("README.md", cited_in_table(readme_text)),
        ("plugin.json", cited_in_description(plugin_description, skills)),
        ("marketplace.json", cited_in_description(marketplace_description, skills)),
    )
    findings = []
    for source, cited in sources:
        findings.extend(f"{source}: não cita a skill {name}" for name in sorted(skills - cited))
        findings.extend(f"{source}: cita a skill {name}, que não existe" for name in sorted(cited - skills))
    return findings


# ---------------------------------------------------------------- conjunto preso a uma ferramenta (UT-04)

TOOL = r"(?:Claude Code|Claude(?! Code)|Gemini CLI|Gemini(?! CLI)|Antigravity|Codex|Cursor|Copilot)\b"

# Acusa "skills do Claude Code", "skills para desenvolver com o Gemini CLI" e parecidos. Não acusa a negação
# ("skills sem depender do ..."), a lista de ferramentas ("skills para Claude Code, Gemini CLI e outros") nem a menção
# ao plugin.
SINGLE_TOOL_RE = re.compile(
    r"\b(?:skills?|conjunto|fermion)(?:\s+(?!(?:sem|não|nem|além|plugin|adaptador)\b)[\w-]+){0,3}?"
    r"\s+(?:do|da|no|na|ao|de|em|com|para|pro)\s+(?:o\s+|a\s+)?" + TOOL +
    r"(?!\s*(?:,|/|\be\b|\bou\b)\s*(?:(?:o|a|do|da|no|na|de|em|com|para)\s+)*(?:" + TOOL + r"|outr|qualquer))",
    re.IGNORECASE)


def single_tool_findings(text):
    """Trechos que descrevem o conjunto como sendo de uma ferramenta específica."""
    plain = " ".join(unquoted(text).replace("**", "").replace("`", "").split())
    return [match.group(0) for match in SINGLE_TOOL_RE.finditer(plain)]


# ---------------------------------------------------------------- manifestos

def plugin_description():
    return json.loads(read(PLUGIN_JSON))["description"]


def marketplace_description():
    """Descrição do plugin fermion no marketplace."""
    plugins = json.loads(read(MARKETPLACE_JSON))["plugins"]
    return next(plugin["description"] for plugin in plugins if plugin["name"] == "fermion")


def marketplace_own_description():
    """Descrição do próprio marketplace."""
    return json.loads(read(MARKETPLACE_JSON)).get("metadata", {}).get("description", "")


# ---------------------------------------------------------------- UT-01

class ReadmeIdentityTest(unittest.TestCase):
    def test_fermion_section_comes_first_and_names_section_comes_last(self):
        """SPEC-0123:UT-01"""
        titles = [title for title, _ in sections(read(README))]
        self.assertEqual(titles[0], FERMION_SECTION, "primeira seção do README")
        self.assertIn(SKILLS_SECTION, titles[1:], "'## Skills' vem depois de '## O que é o Fermion'")
        self.assertEqual(titles[-1], NAMES_SECTION, "última seção do README")

    def test_fermion_section_lists_the_six_principles_in_order(self):
        """SPEC-0123:UT-01"""
        found = principles(section(read(README), FERMION_SECTION))
        self.assertEqual(found, PRINCIPLES)
        self.assertTrue(found[0].startswith("Agnóstico"), found[0])


# ---------------------------------------------------------------- UT-02

class SkillListsTest(unittest.TestCase):
    SKILLS = frozenset({"gluon-spec", "boson-atlas"})
    README_OK = ("# x\n\n## Skills\n\n| Skill | O que faz |\n|---|---|\n"
                 "| [`gluon-spec`](skills/gluon-spec/SKILL.md) (antes `sdd-management`) | Specs. |\n"
                 "| [`boson-atlas`](skills/boson-atlas/SKILL.md) (antes `org-atlas`) | Atlas. |\n")
    DESCRIPTION_OK = "Specs (gluon-spec, antes sdd-management) e atlas (boson-atlas), de ponta-a-ponta."

    def test_example_with_matching_lists_and_old_names_has_no_findings(self):
        """SPEC-0123:UT-02 (exemplo sem achado)"""
        self.assertEqual(
            skills_findings(self.SKILLS, self.README_OK, self.DESCRIPTION_OK, self.DESCRIPTION_OK), [])

    def test_example_with_missing_skill_reports_source_and_skill(self):
        """SPEC-0123:UT-02 (exemplo com skill a menos)"""
        readme = "".join(line for line in self.README_OK.splitlines(True) if "boson-atlas" not in line)
        missing = "Specs (gluon-spec) e atlas (antes org-atlas)."
        ok = self.DESCRIPTION_OK
        for source, args in (("README.md", (readme, ok, ok)),
                             ("plugin.json", (self.README_OK, missing, ok)),
                             ("marketplace.json", (self.README_OK, ok, missing))):
            with self.subTest(source=source):
                self.assertEqual(skills_findings(self.SKILLS, *args), [f"{source}: não cita a skill boson-atlas"])

    def test_example_with_extra_skill_reports_source_and_skill(self):
        """SPEC-0123:UT-02 (exemplo com skill a mais)"""
        readme = self.README_OK + "| [`muon-probe`](skills/muon-probe/SKILL.md) | Sondas. |\n"
        extra = self.DESCRIPTION_OK + " Sondas (muon-probe)."
        ok = self.DESCRIPTION_OK
        for source, args in (("README.md", (readme, ok, ok)),
                             ("plugin.json", (self.README_OK, extra, ok)),
                             ("marketplace.json", (self.README_OK, ok, extra))):
            with self.subTest(source=source):
                self.assertEqual(skills_findings(self.SKILLS, *args),
                                 [f"{source}: cita a skill muon-probe, que não existe"])

    def test_only_folders_with_skill_md_count_as_skills(self):
        """SPEC-0123:UT-02 (exemplo: pasta sem SKILL.md não é skill)"""
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("gluon-spec", "muon-probe"):
                (Path(tmp) / "skills" / name).mkdir(parents=True)
            (Path(tmp) / "skills" / "gluon-spec" / "SKILL.md").write_text("x", encoding="utf-8")
            self.assertEqual(skill_folders(tmp), {"gluon-spec"})

    def test_readme_plugin_and_marketplace_cite_exactly_the_skills_in_the_folder(self):
        """SPEC-0123:UT-02"""
        skills = skill_folders(REPO)
        self.assertTrue(skills, "nenhuma skill em skills/")
        findings = skills_findings(skills, read(README), plugin_description(), marketplace_description())
        self.assertEqual(findings, [], "\n".join(findings))


# ---------------------------------------------------------------- UT-03

class SkillTableTest(unittest.TestCase):
    def test_each_row_has_a_short_description_and_a_link_to_an_existing_skill_md(self):
        """SPEC-0123:UT-03"""
        rows = skill_rows(read(README))
        self.assertTrue(rows, "tabela de skills vazia")
        for row in rows:
            with self.subTest(skill=visible(row[0])):
                self.assertGreater(len(row), 1, "linha sem descrição")
                self.assertTrue(any(row[1:]), "descrição vazia")
                for cell in row[1:]:
                    self.assertLessEqual(len(visible(cell)), DESCRIPTION_MAX, "descrição longa demais")
                links = re.findall(r"\]\(([^)]*SKILL\.md)\)", " | ".join(row))
                self.assertTrue(links, "linha sem link para o SKILL.md")
                for link in links:
                    self.assertTrue((REPO / link).is_file(), f"{link} não existe")


# ---------------------------------------------------------------- UT-04

class ToolAgnosticDescriptionTest(unittest.TestCase):
    def test_example_tied_to_one_tool_is_reported(self):
        """SPEC-0123:UT-04 (exemplos que violam a regra)"""
        for text in ("Specs (gluon-spec) e atlas (boson-atlas) como skills do Claude Code.",
                     "Conjunto de skills para o Claude Code, com specs e atlas.",
                     "> **Fermion** é um conjunto de\n> skills feitas para o Gemini CLI.",
                     "Skills para desenvolver com o Claude Code",
                     "Skills para desenvolver com Claude Code: Spec",
                     "skills em Claude Code",
                     "Fermion para Claude Code"):
            with self.subTest(text=text):
                self.assertEqual(len(single_tool_findings(text)), 1)

    def test_example_not_tied_to_one_tool_is_not_reported(self):
        """SPEC-0123:UT-04 (exemplos sem achado)"""
        for text in ("Skills para qualquer agente de IA: specs (gluon-spec) e atlas (boson-atlas).",
                     "Skills para Claude Code, Gemini CLI e outros agentes.",
                     "Skills para desenvolver com qualquer agente de IA: Spec-Driven Development (gluon-spec).",
                     "Skills para desenvolver com Claude Code, Gemini CLI e outros agentes.",
                     "O Fermion tem um plugin do Claude Code, que é um adaptador opcional.",
                     "O plugin do Claude Code é um adaptador; as skills funcionam sem ele.",
                     "Skills sem depender do Claude Code."):
            with self.subTest(text=text):
                self.assertEqual(single_tool_findings(text), [])

    def test_manifests_and_fermion_section_do_not_tie_the_set_to_one_tool(self):
        """SPEC-0123:UT-04"""
        for source, load in (("plugin.json", plugin_description),
                             ("marketplace.json (plugin)", marketplace_description),
                             ("marketplace.json (metadata)", marketplace_own_description),
                             ("README.md", lambda: section(read(README), FERMION_SECTION))):
            with self.subTest(source=source):
                self.assertEqual(single_tool_findings(load()), [])


# ---------------------------------------------------------------- UT-05

class AgentsPrinciplesTest(unittest.TestCase):
    def test_agents_md_lists_the_readme_principles_outside_the_sdd_block(self):
        """SPEC-0123:UT-05"""
        text = read(AGENTS)
        block = re.search(r"<!-- sdd:start -->.*?<!-- sdd:end -->", text, re.DOTALL)
        self.assertIsNotNone(block, "AGENTS.md sem o bloco sdd:start/sdd:end")
        self.assertNotIn(PRINCIPLES_SECTION, [title for title, _ in sections(block.group(0))],
                         "a seção não pode ficar no bloco que o vendor regrava")
        outside = text[:block.start()] + text[block.end():]
        found = principles(section(outside, PRINCIPLES_SECTION))
        self.assertEqual(len(found), 6, "o AGENTS.md lista os seis princípios")
        self.assertEqual(found, principles(section(read(README), FERMION_SECTION)))


# ---------------------------------------------------------------- UT-06

class GluonMandatesTest(unittest.TestCase):
    def mandates(self):
        """[(número, título em negrito)] da lista de mandatos, na ordem do arquivo."""
        found = []
        for number, item in numbered_items(section(read(GLUON_SKILL), MANDATES_SECTION)):
            title = re.match(r"\*\*(.+?)\*\*", item)
            found.append((number, title.group(1) if title else ""))
        return found

    def test_mandate_zero_is_agnostic_and_comes_first(self):
        """SPEC-0123:UT-06"""
        number, title = self.mandates()[0]
        self.assertEqual(number, 0, f"o primeiro mandato é o {number} ({title})")
        self.assertIn("agnostic", title.lower())

    def test_mandates_one_to_ten_keep_number_and_title(self):
        """SPEC-0123:UT-06 (guarda: passa antes e depois)"""
        self.assertEqual([item for item in self.mandates() if item[0] != 0], list(MANDATES.items()))


if __name__ == "__main__":
    unittest.main()
