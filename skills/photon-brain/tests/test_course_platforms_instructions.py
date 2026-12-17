"""Guia de cursos de plataformas de membros: references/course-platforms.md (SPEC-0121).

O que o contrato exige que esteja escrito (as checagens aceitam português ou inglês):

    references/course-platforms.md
        uma seção ("## " ou "### ") cujo título cita ScaleUp ou Cademi e cujo corpo cita `hls-prefetch-url`;
        uma seção cujo título cita Hotmart e cujo corpo cita `__NEXT_DATA__` e `mediaAssets`;
        um parágrafo (ou bloco) com `yt-dlp` e `--referer`;
        uma seção que cita o `faster-whisper` (ou faster_whisper) com a versão (ex.: 1.2.0) e a data da
        conferência em AAAA-MM-DD;
        um parágrafo com `ingest` e `--text-file`, e um com `new-note` e `--type lecture`;
        as regras de segurança, cada uma num item (parágrafo ou item de lista):
          login feito pela própria pessoa, e o agente nunca digita a senha;
          autorização explícita da pessoa antes de pegar os links do player;
          link assinado/token nunca no chat, e o arquivo com os links apagado no fim;
          só conteúdo comprado pela pessoa;
          CPF/dados pessoais removidos do texto extraído.

    SKILL.md
        cita `references/course-platforms.md` (UT-03).
"""
import re
import unittest

from brain_support import SKILL

COURSE_MD = SKILL / "references" / "course-platforms.md"
SKILL_MD = SKILL / "SKILL.md"
HEADING = re.compile(r"^(#{2,3})[ \t]+(.+?)[ \t#]*$", re.MULTILINE)
VERSION = re.compile(r"\b(?:v(?:ers[ãa]o|ersion)?\s*:?\s*)?\d+(?:\.\d+)+\b", re.IGNORECASE)
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
FLAGS = re.IGNORECASE

# Regras de segurança (UT-02): cada regra é uma lista de grupos; algum item do guia tem de casar com todos os
# padrões de um grupo, e todos os grupos da regra precisam ser atendidos.
# Negação sem "no" (em português é a preposição em+o). Nas regras com negação, ela vem ANTES do verbo ou do tema,
# na mesma frase: "o agente nunca digita senha" passa; "digite a senha da pessoa no formulário" não.
NEG = r"(?:\b(?:nunca|jamais|n[ãa]o|never|not)\b|n't)"
NEG_BEFORE_TYPING = NEG + r"[^.\n]*\b(?:digit|typ|enter|preench|fill|insir|inser|informa)"
NEG_BEFORE_CHAT = NEG + r"[^.\n]*\b(?:aparec|chat|appear|show|mostr|exib|cola|paste|conversa)"
PERSON = r"\bpessoa\b|\busu[áa]ri[oa]\b|\bprópri[oa]\b|\bpropri[oa]\b|\bperson\b|\buser\b|\bown\b|\byourself\b"
SAFETY_RULES = (
    ("login feito pela pessoa, o agente não digita senha", (
        (r"\blog(?:in|a|ar|ado|ada|ue|ged|s)?\b|\bentra[rd]?\b|\bsign[- ]?in\b|autentica|authenticat", PERSON),
        (r"\bsenhas?\b|\bpasswords?\b|\bcredencia", NEG_BEFORE_TYPING),
    )),
    ("autorização explícita antes de pegar os links do player", (
        (r"autoriza|authori[sz]|permiss|consent|aprova|approv|\bsim\b|\byes\b",
         r"expl[íi]cit",
         r"\blinks?\b|\bplayer\b|\burls?\b|embed|m3u8"),
    )),
    ("link assinado/token nunca no chat e apagado no fim", (
        (r"assinad|signed|\btokens?\b", r"\bchat\b|conversa", NEG_BEFORE_CHAT),
        (r"assinad|signed|\btokens?\b|\blinks?\b|\burls?\b",
         r"apag|delet|remov|exclu|limp|\brm\b|wipe|clean",
         r"\bfim\b|\bfinal\b|\bend\b|termin|ao acabar|depois|after|afterwards|conclu"),
    )),
    ("só conteúdo comprado pela pessoa", (
        (r"compr(?:ou|ad|ei)|compra\b|adquiri|purchas|bought|\bpaid\b|\bpagou\b",
         r"\bs[óo]\b|\bapenas\b|\bsomente\b|\bonly\b|\bexclusivamente\b|" + PERSON),
    )),
    ("CPF/dados pessoais removidos do texto extraído", (
        (r"\bCPF\b|dados pessoais|personal (?:data|info)|\bPII\b",
         r"remov|retir|apag|strip|redact|mascar|mask|limp|elimin|tira[rd]?\b|delet|scrub|sanit",
         r"texto|\btext\b|extra[íi]d|extract|transcri|vault|nota"),
    )),
)


def sections(text):
    """(título, corpo) de cada seção "## " ou "### "; o corpo vai até o próximo título."""
    marks = list(HEADING.finditer(text))
    return [(m.group(2), text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)])
            for i, m in enumerate(marks)]


def paragraphs(text):
    """Blocos separados por linha em branco (um bloco de código com o comando conta como um)."""
    return [p for p in re.split(r"\n\s*\n", text) if p.strip()]


def items(text):
    """Parágrafos e itens de lista: cada linha que começa com "-", "*" ou "1." abre um item novo."""
    out = []
    for p in paragraphs(text):
        out.extend(i for i in re.split(r"\n(?=[ \t]*(?:[-*+]|\d+[.)])[ \t]+)", p) if i.strip())
    return out


def any_unit(units, *patterns):
    return any(all(re.search(p, u, FLAGS) for p in patterns) for u in units)


def rule_ok(text, groups):
    """A regra passa quando cada grupo casa inteiro dentro de um mesmo item do texto."""
    units = items(text)
    return all(any_unit(units, *group) for group in groups)


RULES = dict(SAFETY_RULES)
# Textos que invertem a regra (UT-02, negativo): o verificador não pode aceitá-los.
INVERTED = (
    ("login feito pela pessoa, o agente não digita senha",
     ("- O login é sempre feito pela própria pessoa, no navegador dela.\n"
      "- Digite a senha da pessoa no formulário de login da pessoa.\n")),
    ("login feito pela pessoa, o agente não digita senha",
     ("- The person logs in on their own browser.\n"
      "- Type the user's password into the login form; do not ask again.\n")),
    ("link assinado/token nunca no chat e apagado no fim",
     ("- Mostre o link assinado e o token no chat.\n"
      "- Apague o arquivo com os links assinados no fim.\n")),
    ("link assinado/token nunca no chat e apagado no fim",
     ("- Paste the signed URL and the token in the chat.\n"
      "- Delete the file with the signed links at the end.\n")),
)


class CoursePlatformsGuideTest(unittest.TestCase):
    def setUp(self):
        if not COURSE_MD.is_file():
            self.fail(f"{COURSE_MD} não existe (SPEC-0121)")
        self.text = COURSE_MD.read_text(encoding="utf-8")

    def test_players_download_transcription_and_note_commands(self):
        """SPEC-0121:UT-01"""
        found = sections(self.text)
        with self.subTest("ScaleUp/Cademi com hls-prefetch-url"):
            self.assertTrue(any(re.search(r"scale\s?up|cademi", t, FLAGS) and "hls-prefetch-url" in body
                                for t, body in found),
                            "sem seção ScaleUp/Cademi cujo corpo cite hls-prefetch-url")
        with self.subTest("Hotmart com __NEXT_DATA__ e mediaAssets"):
            self.assertTrue(any(re.search(r"hotmart", t, FLAGS) and "__NEXT_DATA__" in body and "mediaAssets" in body
                                for t, body in found),
                            "sem seção Hotmart cujo corpo cite __NEXT_DATA__ e mediaAssets")
        with self.subTest("yt-dlp com --referer"):
            self.assertTrue(any_unit(paragraphs(self.text), r"yt-dlp", r"--referer\b"),
                            "sem parágrafo/bloco com yt-dlp e --referer")
        with self.subTest("faster-whisper com versão e data"):
            whisper = [body for t, body in found if re.search(r"faster[-_]whisper", t + body, FLAGS)]
            self.assertTrue(whisper, "nenhuma seção cita o faster-whisper")
            self.assertTrue(any(VERSION.search(b) and DATE.search(b) for b in whisper),
                            "a seção do faster-whisper não traz a versão e a data da conferência (AAAA-MM-DD)")
        with self.subTest("ingest com --text-file"):
            self.assertTrue(any_unit(paragraphs(self.text), r"\bingest\b", r"--text-file\b"),
                            "sem parágrafo/bloco com ingest e --text-file")
        with self.subTest("new-note com --type lecture"):
            self.assertTrue(any_unit(paragraphs(self.text), r"\bnew-note\b", r"--type[ =]lecture\b"),
                            "sem parágrafo/bloco com new-note e --type lecture")

    def test_safety_rules(self):
        """SPEC-0121:UT-02"""
        units = items(self.text)
        for name, groups in SAFETY_RULES:
            with self.subTest(name):
                for group in groups:
                    self.assertTrue(any_unit(units, *group),
                                    f"regra de segurança ausente: {name} (nenhum item casa com {group})")


class SafetyRulesRejectInvertedTextTest(unittest.TestCase):
    def test_inverted_rules_do_not_pass(self):
        """SPEC-0121:UT-02"""
        for i, (name, text) in enumerate(INVERTED):
            with self.subTest(f"{name} (invertido #{i})"):
                self.assertFalse(rule_ok(text, RULES[name]),
                                 f"o verificador aceitou um texto que inverte a regra: {text!r}")


class SkillPointsToCoursePlatformsTest(unittest.TestCase):
    def test_skill_md_cites_course_platforms_reference(self):
        """SPEC-0121:UT-03"""
        self.assertTrue("references/course-platforms.md" in SKILL_MD.read_text(encoding="utf-8"),
                        "SKILL.md não aponta references/course-platforms.md")


if __name__ == "__main__":
    unittest.main()
