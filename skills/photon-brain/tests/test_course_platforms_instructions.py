"""Guia de cursos de plataformas de membros: references/course-platforms.md (SPEC-0121, SPEC-0122).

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

    Acrescentado pela SPEC-0122 (o corpo de uma seção inclui as subseções dela):
        uma seção cujo título cita Mediastream e cujo corpo cita `mdstrm` e `--referer` (UT-04);
        numa seção que cita API e JSON, um item sobre chamar a API da plataforma de dentro da página logada
        (sessão/cookies da pessoa) e um item que proíbe, com a negação antes do verbo, copiar ou exportar o
        cookie/token para fora da página (UT-04; texto que manda exportar o cookie reprova);
        `condition_on_previous_text=False` (UT-05);
        uma seção que trata de saída degenerada da transcrição e de transcrever de novo (UT-05);
        uma seção cujo título cita curso grande e cujo corpo cita `setsid`, `flock` e, num item, o limite de
        tamanho da pasta temporária (UT-06);
        `html.escape` (UT-07);
        um item (ou bloco) com `rclone copy` antes de `rclone check`, para quando `files/` fica fora do sync
        automático do vault (UT-07);
        uma seção cujo título cita liberação (curso liberado aos poucos) e cujo corpo cita lembrete e, num item,
        guardar só os ids que ainda faltam (UT-08).

    SKILL.md
        cita `references/course-platforms.md` (UT-03), e a frase desse ponteiro cita a Platos (UT-09).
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


def nested_sections(text):
    """(título, corpo) de cada seção "## " ou "### "; o corpo vai até o próximo título de nível igual ou maior,
    e por isso inclui as subseções (SPEC-0122)."""
    marks = list(HEADING.finditer(text))
    out = []
    for i, m in enumerate(marks):
        level = len(m.group(1))
        end = next((n.start() for n in marks[i + 1:] if len(n.group(1)) <= level), len(text))
        out.append((m.group(2), text[m.end():end]))
    return out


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


# SPEC-0122: termos que as seções novas do guia precisam citar (português ou inglês).
MEDIASTREAM = r"media\s?stream"
API_JSON = r"\bAPI\b[\s\S]*\bJSON\b|\bJSON\b[\s\S]*\bAPI\b"
LOGGED_IN = r"logad|logged[- ]?in|\bsess[ãa]o\b|\bsession\b|\bcookies?\b"
IN_PAGE = r"p[áa]gina|\bpage\b|\bfetch\b|navegador|browser"
# UT-04: o cookie/token não sai da página. A negação vem ANTES do verbo, na mesma frase, como nas regras de
# segurança da SPEC-0121 ("nunca copie nem exporte o cookie" passa; "exporte os cookies" não); "sem copiar" vale.
EXPORT_VERB = r"\b(?:cop|export|lev|envi|tir|extra|send|tak|leak|vaz)"
NEG_BEFORE_EXPORT = NEG + r"[^.\n]*" + EXPORT_VERB + r"|\b(?:sem|without)\s+" + EXPORT_VERB.replace(r"\b", "", 1)
API_IN_PAGE_RULE = (
    (r"\bAPI\b", LOGGED_IN, IN_PAGE),
    (r"\bcookies?\b|\btokens?\b", NEG_BEFORE_EXPORT),
)
# Textos que mandam levar o cookie para fora da página (UT-04, negativo): o verificador não pode aceitá-los.
INVERTED_API = (
    "- Exporte os cookies da sessão do navegador e chame a API com curl fora da página.\n",
    "- Copie o cookie da página e use a API no terminal.\n",
)
DEGENERATE = r"degenera"
RETRANSCRIBE = (r"re-?transcr|transcr\w*[^.\n]{0,60}(?:de novo|novamente|outra vez|again)|"
                r"(?:de novo|novamente|again)[^.\n]{0,60}transcr")
LARGE_COURSE = r"cursos? grandes?|large courses?|big courses?|grande volume|large volume"
TEMP_DIR = r"pasta tempor[áa]ria|tempor[áa]ri|\btmp\b|\btemp\b|temporary|staging"
LIMIT = r"limit|\bteto\b|\bcap\b|m[áa]xim|\bmax\b|\bquota\b|cota"
RCLONE_COPY_THEN_CHECK = r"rclone\s+copy\b[\s\S]*?\brclone\s+check\b"
OUT_OF_SYNC = r"\bsync|bisync|sincroni|filtr|filter|exclu"
RELEASE = r"libera[çc][ãa]o|liberad|aos poucos|\breleas|\bdrip"
REMINDER = r"lembrete|reminder"
ONLY = r"\bs[óo]\b|\bapenas\b|\bsomente\b|\bonly\b"
MISSING = r"\bfalta|ainda n[ãa]o|\bmissing\b|not yet|\bnovos?\b|\bnew\b"
# Frases do SKILL.md: o ponto final que separa os ponteiros vem seguido de espaço e maiúscula.
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý])")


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

    def test_mediastream_player_and_platform_api(self):
        """SPEC-0122:UT-04"""
        found = nested_sections(self.text)
        with self.subTest("Mediastream com mdstrm e --referer"):
            self.assertTrue(any(re.search(MEDIASTREAM, t, FLAGS) and re.search(r"mdstrm", body, FLAGS)
                                and re.search(r"--referer\b", body) for t, body in found),
                            "sem seção cujo título cite Mediastream e cujo corpo cite mdstrm e --referer")
        with self.subTest("API JSON chamada de dentro da página logada"):
            api = [body for t, body in found if re.search(API_JSON, t + "\n" + body, FLAGS)]
            self.assertTrue(api, "nenhuma seção cita a API JSON da plataforma")
            self.assertTrue(any(any_unit(items(body), *API_IN_PAGE_RULE[0]) for body in api),
                            ("nenhum item diz para chamar a API da plataforma de dentro da página logada "
                             "(sessão/cookies da pessoa)"))
            self.assertTrue(any(any_unit(items(body), *API_IN_PAGE_RULE[1]) for body in api),
                            ("nenhum item da seção da API proíbe (negação antes do verbo) copiar ou exportar o "
                             "cookie/token para fora da página"))

    def test_transcription_without_previous_text_and_degenerate_output(self):
        """SPEC-0122:UT-05"""
        with self.subTest("condition_on_previous_text=False"):
            self.assertTrue(re.search(r"condition_on_previous_text\s*=\s*False", self.text),
                            "o guia não manda usar condition_on_previous_text=False")
        with self.subTest("saída degenerada e transcrever de novo"):
            found = nested_sections(self.text)
            self.assertTrue(any(any_unit(items(body), DEGENERATE) and re.search(RETRANSCRIBE, body, FLAGS)
                                for _, body in found),
                            ("sem seção que trate de detectar saída degenerada da transcrição e de transcrever "
                             "de novo"))

    def test_large_course_section(self):
        """SPEC-0122:UT-06"""
        large = [body for t, body in nested_sections(self.text) if re.search(LARGE_COURSE, t, FLAGS)]
        self.assertTrue(large, "sem seção cujo título cite curso grande")
        for term, pattern in (("setsid", r"\bsetsid\b"), ("flock", r"\bflock\b")):
            with self.subTest(term):
                self.assertTrue(any(re.search(pattern, b) for b in large),
                                f"a seção de curso grande não cita {term}")
        with self.subTest("limite da pasta temporária"):
            self.assertTrue(any(any_unit(items(b), TEMP_DIR, LIMIT) for b in large),
                            "a seção de curso grande não traz, num item, o limite de tamanho da pasta temporária")

    def test_anki_escape_and_upload_outside_sync(self):
        """SPEC-0122:UT-07"""
        with self.subTest("html.escape"):
            self.assertTrue("html.escape" in self.text, "o guia não manda escapar os campos do Anki com html.escape")
        with self.subTest("rclone copy antes de rclone check com files/ fora do sync"):
            units = items(self.text) + paragraphs(self.text)
            self.assertTrue(any_unit(units, RCLONE_COPY_THEN_CHECK, r"files/", OUT_OF_SYNC),
                            ("sem item com rclone copy antes de rclone check para quando files/ fica fora do "
                             "sync automático do vault"))

    def test_gradual_release_section(self):
        """SPEC-0122:UT-08"""
        release = [body for t, body in nested_sections(self.text) if re.search(RELEASE, t, FLAGS)]
        self.assertTrue(release, "sem seção cujo título cite liberação (curso liberado aos poucos)")
        with self.subTest("lembrete"):
            self.assertTrue(any(re.search(REMINDER, b, FLAGS) for b in release),
                            "a seção de liberação aos poucos não cita lembrete")
        with self.subTest("só os ids que faltam"):
            self.assertTrue(any(any_unit(items(b), r"\bids?\b", ONLY, MISSING) for b in release),
                            "a seção de liberação aos poucos não diz, num item, para guardar só os ids que faltam")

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


    def test_api_rule_rejects_exported_cookie(self):
        """SPEC-0122:UT-04"""
        for i, text in enumerate(INVERTED_API):
            with self.subTest(f"cookie levado para fora da página (invertido #{i})"):
                self.assertFalse(rule_ok(text, API_IN_PAGE_RULE),
                                 f"o verificador aceitou um texto que leva o cookie para fora da página: {text!r}")


class SkillPointsToCoursePlatformsTest(unittest.TestCase):
    def test_skill_md_cites_course_platforms_reference(self):
        """SPEC-0121:UT-03"""
        self.assertTrue("references/course-platforms.md" in SKILL_MD.read_text(encoding="utf-8"),
                        "SKILL.md não aponta references/course-platforms.md")

    def test_skill_md_pointer_cites_platos(self):
        """SPEC-0122:UT-09"""
        text = SKILL_MD.read_text(encoding="utf-8")
        pointer = [s for line in text.splitlines() for s in SENTENCE_SPLIT.split(line)
                   if "references/course-platforms.md" in s]
        self.assertTrue(pointer, "SKILL.md não aponta references/course-platforms.md")
        self.assertTrue(any(re.search(r"\bPlatos\b", s) for s in pointer),
                        f"o ponteiro do guia no SKILL.md não cita a Platos: {pointer!r}")


if __name__ == "__main__":
    unittest.main()
