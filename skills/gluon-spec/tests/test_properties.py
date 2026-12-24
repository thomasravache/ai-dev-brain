"""Propriedades testadas com muitas entradas (SPEC-0135): a tabela Propriedades, a cobrança por risco e `test_property`.

Run: python3 -m unittest discover -s skills/gluon-spec/tests -p test_properties.py

As specs nascem uma vez do `new` (`setUpModule`), são preenchidas e perdem a seção Propriedades que o modelo traz; cada
teste grava a sua versão num repositório git copiado. Elas ficam sem nenhum erro nem aviso: qualquer linha do `validate`
é a que o teste provocou. A CLI roda pelo `main()` importado, no mesmo processo (o IT-01 usa processos de verdade); as
combinações de tier, status e política usam `sg.validate`, a função por trás do comando.

Nos comandos de mentira do G5, um arquivo de rastro, e não a evidência, diz o que rodou e em que ordem.
"""
import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
from test_abuse_cases import advance, before_plan, case, table, without_security
from test_private_mode import PrivateEnv, commit_file
from test_security_scans import FAKE, gate_row, pass_until
from test_spec_graph import SCRIPT, SKILL, Project, sg

REFERENCES = SKILL / "references"
CONFIG_TEMPLATE = REFERENCES / "sdd-config.template.yml"
COLUMNS = ["ID", "Para toda entrada…", "Origem", "Entradas e bordas", "Testes"]
TIERS = ("full", "lite")
HEADING = {"full": "### 6.3 Propriedades", "lite": "### Propriedades"}
PARENT_SECTION = {"full": "Contrato", "lite": "Mudança Proposta"}
REASON = "só muda o texto da página de ajuda"
MARK = "¶"  # no fim da linha que o leitor de YAML não entende; sai do arquivo e diz o número da linha

BASE_CONFIG = "base_branch: main\ntest_paths:\n  - \"tests/**\"\n"
FAIL, WARN, OFF = (f"properties:\n  policy: {policy}\n" for policy in ("fail", "warn", "off"))
CHARGED = {"fail": (FAIL, "ERROR"), "warn": (WARN, "WARN"), "sem policy": ("properties:\n  triggers: [dinheiro]\n", "WARN")}
SILENT = {"sem a chave": "", "off": OFF}
NO_ABUSE = "security:\n  cases: off\n"

_BASE = {}


def setUpModule():
    tmp = Path(tempfile.mkdtemp()).resolve()
    # O registro da máquina de quem roda fica fora do teste; sem GITHUB_ACTIONS, a saída não repete as linhas em anotações.
    env = {"SDD_CONFIG_HOME": str(tmp / "user"), "GITHUB_ACTIONS": ""}
    _BASE.update(tmp=tmp, env={name: os.environ.get(name) for name in env})
    os.environ.update(env)
    root = tmp / "base"
    root.mkdir()
    Project(root)
    p = Repo(root)
    for tier in (*TIERS, "epic"):
        sid = p.new(tier, f"Spec {tier}")
        p.fill(sid, **({} if tier == "epic" else {"touches": "[src/a/**]"}))
        path = p.path(sid)
        _BASE[tier] = (sid, path.name, without_properties(without_security(path.read_text(encoding="utf-8"))))
    for sid, _, _ in (_BASE[tier] for tier in (*TIERS, "epic")):
        p.path(sid).unlink()  # cada teste grava só as specs de que precisa


def tearDownModule():
    for name, value in _BASE["env"].items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    shutil.rmtree(_BASE["tmp"], ignore_errors=True)


class Repo(Project):
    """Projeto que já existe no disco, com a CLI no mesmo processo."""

    def __init__(self, root: Path):
        self.root = root

    def run(self, *args, env=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = sg.main(["--root", str(self.root), *args])
            except SystemExit as stop:
                code = stop.code
        return subprocess.CompletedProcess(args, code, out.getvalue(), err.getvalue())


def process(cwd, *args, env=None):
    """A CLI num processo de verdade, em UTF-8 seja qual for o idioma da máquina."""
    env = dict(env or os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, str(SCRIPT), *args], check=False, cwd=cwd, capture_output=True, encoding="utf-8",
                          env=env)


class PrivateRepo(PrivateEnv):
    def run(self, *args, cwd=None):
        return process(cwd or self.repo, *args, env=self.env)


# ---------------------------------------------------------------- texto da spec

def without_properties(text: str) -> str:
    """A spec sem a seção Propriedades (o título com ou sem número), até o próximo título."""
    return re.sub(r"^### (?:[\d.]+ )?Propriedades[ \t]*\n.*?(?=^##+ )", "", text, count=1, flags=re.MULTILINE | re.DOTALL)


def inv(pid, tests="UT-01", origin="regra de negócio", rule="o total nunca é negativo") -> str:
    return f"| {pid} | {rule} | {origin} | zero, repetidas e simultâneas | {tests} |"


def props(*rows) -> str:
    return "\n".join([f"| {' | '.join(COLUMNS)} |", "|" + "---|" * len(COLUMNS), *rows])


def bare(*rows) -> str:
    """Linhas de tabela sem a barra do fim, como `| Nome | Tipo`."""
    return "\n".join(row.rstrip(" |") for row in rows)


def says(msg: str, words) -> bool:
    """A mensagem tem todas as palavras, sem diferenciar maiúsculas; uma tupla vale por qualquer uma das dela."""
    msg = msg.lower()
    return all(any(w.lower() in msg for w in (word if isinstance(word, tuple) else (word,))) for word in words)


# ---------------------------------------------------------------- base dos testes

class PropertyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        shutil.copytree(_BASE["tmp"] / "base", self.tmp / "repo", symlinks=True)
        self.root = self.tmp / "repo"
        self.p = Repo(self.root)
        self.config = self.root / "docs/specs/sdd-config.yml"

    def configure(self, block="", **commands):
        self.config.write_text(BASE_CONFIG + "".join(f"{k}: {json.dumps(v)}\n" for k, v in commands.items()) + block,
                               encoding="utf-8")

    def put(self, tier, body=None, security="[dinheiro]", status="proposed", before="") -> str:
        """Grava a spec do tier, com um caso de abuso para cada gatilho de `security` (None = sem a chave no frontmatter).
        `body`: conteúdo da seção Propriedades (None = sem a seção). `before`: texto antes dela."""
        sid, name, text = _BASE[tier]
        blocks = []
        if security is not None:
            text = text.replace("\nstatus: ", f"\nsecurity: {security}\nstatus: ", 1)
            names = re.findall(r"[\w-]+", security)
            cases = f"N/A — {REASON}" if names == ["none"] else \
                table(*(case(f"AB-{n:02}", name) for n, name in enumerate(names, start=1)))
            blocks.append(("### 6.2 " if tier == "full" else "### ") + f"Casos de Abuso\n{cases}")
        blocks += [before] if before else []
        blocks += [f"{HEADING[tier]}\n{body}"] if body is not None else []
        if blocks and tier != "epic":
            text = before_plan(text, "\n\n".join(blocks))
        if status != "proposed":
            text = advance(text, status)
        (self.root / "docs/specs" / name).write_text(text, encoding="utf-8")
        return sid

    def issues(self, sid) -> list:
        """[(nível, mensagem)] do validate da spec."""
        return [(level, msg) for level, _, msg in sg.validate(sg.Project(self.root), {sid})]

    def assert_clean(self, sid, label, blocks=None):
        for policy, block in (blocks or {k: v[0] for k, v in CHARGED.items()}).items():
            self.configure(block)
            self.assertEqual(self.issues(sid), [], f"{label} ({policy}): não deveria haver erro nem aviso")

    def assert_charged(self, sid, label, *words, never=(), charged=None, silent=None):
        """A falta vira uma mensagem só, no nível da política, com o nome da seção e as palavras; some sem a cobrança."""
        for policy, (block, level) in (charged or CHARGED).items():
            self.configure(block)
            found = self.issues(sid)
            self.assertEqual([lv for lv, _ in found], [level], f"{label} ({policy}): deveria haver uma mensagem {level}, "
                                                               f"e só ela; saída: {found}")
            self.assertTrue(says(found[0][1], ("propriedade", *words)), f"{label} ({policy}): faltam {words} em {found}")
            for word in never:
                self.assertNotIn(word, found[0][1], f"{label} ({policy}): '{word}' não pede a seção")
        for policy, block in (SILENT if silent is None else silent).items():
            self.configure(block)
            self.assertEqual(self.issues(sid), [], f"{label} ({policy}): nada deveria ser cobrado")

    def assert_table_error(self, label, tier, body, *words, never=(), security="[dinheiro]"):
        """Defeito da tabela: ERROR numa mensagem com as palavras, em qualquer política (`off` e sem a chave) e status."""
        for status in ("proposed", "in-progress"):
            sid = self.put(tier, body, security, status)
            for policy, block in (("fail", FAIL), ("warn", WARN), *SILENT.items()):
                with self.subTest(label, tier=tier, status=status, policy=policy):
                    self.configure(block)
                    errors = [msg for level, msg in self.issues(sid) if level == "ERROR"]
                    self.assertTrue(any(says(msg, ("propriedade", *words)) for msg in errors),
                                    f"deveria haver um ERROR sobre a propriedade, com {words}; erros: {errors}")
                    for word in ("comportamento", *never):
                        self.assertNotIn(word, "\n".join(errors).lower())


# ---------------------------------------------------------------- UT: a seção

class DeclarationTest(PropertyTest):
    def test_declared_property_with_planned_tests_passes(self):
        """SPEC-0135:UT-01 — (guarda) propriedade com origem e testes do plano: sem erro nem aviso, em `full` e `lite`."""
        moved = "| Testes | Origem | ID | Para toda entrada… |\n|---|---|---|---|\n| UT-01 | contrato | INV-01 | vale |"
        for tier in TIERS:
            for label, body in (("uma", props(inv("INV-01"))),
                                ("duas, com texto em volta",
                                 f"Regras:\n\n{props(inv('INV-01'), inv('INV-02'))}\n\nAceita aberto | fechado."),
                                ("barra dentro da célula", props(inv("INV-01", rule="a \\| b é igual a b \\| a"))),
                                ("colunas fora de ordem", moved)):
                with self.subTest(label, tier=tier):
                    sid = self.put(tier, body)
                    self.assert_clean(sid, label)
                    self.assert_clean(sid, label, SILENT)
        with self.subTest("mais de um teste por propriedade"):
            self.assert_clean(self.put("full", props(inv("INV-01", "UT-01, UT-02 e IT-01"))), "três testes")
        with self.subTest("pela CLI"):
            self.configure(FAIL)
            out = self.p.validate(self.put("full", props(inv("INV-01"))))
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_new_spec_brings_the_section_and_passes_when_filled(self):
        """SPEC-0135:UT-01 — os dois modelos trazem a seção com as colunas do contrato; preenchida, a spec nova passa no
        G0 com as duas políticas em `fail`."""
        for tier in TIERS:
            with self.subTest(tier=tier):
                self.configure("security:\n  cases: fail\n" + FAIL)
                sid = self.p.new(tier, f"Nova {tier}")
                doc = sg.Doc(self.p.path(sid), self.p.path(sid).read_text(encoding="utf-8"))
                subs = sg.parse_subsections(doc.section(PARENT_SECTION[tier]))
                found = [content for heading, content in subs if f"### {heading}" == HEADING[tier]]
                self.assertEqual(len(found), 1, f"`new` deveria criar '{HEADING[tier]}' em {PARENT_SECTION[tier]}")
                self.assertIn(COLUMNS, [header for header, _ in sg.parse_tables(found[0])], "colunas fora do contrato")
                self.p.fill(sid, touches="[src/a/**]", security="[dinheiro]")
                self.p.edit(sid, "| acesso |", "| dinheiro |")
                out = self.p.run("gate", sid, "G0", "--run")
                self.assertEqual((out.returncode, gate_row(self.p.path(sid), "G0")[0]), (0, "PASS"), out.stdout + out.stderr)
                self.assertEqual([msg for _, msg in self.issues(sid) if "propriedade" in msg.lower()], [])

    def test_guides_explain_the_practice(self):
        """SPEC-0135:UT-01 — o testing.md ensina a prática, e o ADR de base `testes` lista as opções por linguagem."""
        sections = re.split(r"^## ", (REFERENCES / "testing.md").read_text(encoding="utf-8"), flags=re.MULTILINE)
        practice = "\n".join(s for s in sections if re.match(r"(?i).*propert|.*propriedade", s.split("\n")[0]))
        with self.subTest("testing.md tem a seção"):
            self.assertTrue(practice, "testing.md deveria ter uma seção `## ` sobre propriedades")
        for label, pattern in (("semente", r"\bseed|semente"), ("tamanho no PR", r"\b100\b"),
                               ("contraexemplo que vira teste fixo", r"(counter-?example|contraexemplo)[^\n]*\btest"),
                               ("uso simultâneo", r"concurren|simultaneous|simultâne"),
                               ("não copiar a implementação", r"implementation|implementação"),
                               ("rodada maior", r"`test_property`"), ("o ID", r"\bINV-")):
            with self.subTest(label):
                self.assertTrue(re.search(pattern, practice, re.IGNORECASE), f"a seção não fala de {label}")
        adr = (REFERENCES / "adr-baseline" / "testes.md").read_text(encoding="utf-8")
        for name in ("Hypothesis", "fast-check", "Kotest", "FsCheck", "CsCheck", "rapid", "proptest", "Schemathesis"):
            with self.subTest(biblioteca=name):
                self.assertTrue(re.search(rf"\b{name}\b", adr), f"testes.md não cita {name}")
        for word in ("licença", "manuten"):
            with self.subTest(word=word):
                self.assertTrue(word in adr.lower(), f"testes.md não informa '{word}'")
        with self.subTest("limite da semente no CsCheck"):  # ACH-03: ela só repete a primeira entrada
            pieces = [*adr.splitlines(), *re.split(r"(?<=[.;])\s+", adr)]
            self.assertTrue([piece for piece in pieces if says(piece, ("CsCheck", "semente", "primeira"))],
                            "uma linha ou frase deveria avisar que, no CsCheck, a semente só repete a primeira entrada")
        with self.subTest("jqwik só para dizer que fica fora"):
            for line in adr.splitlines():
                if "jqwik" in line.lower():
                    self.assertRegex(line.lower(), r"fora|não|evit")

    def test_missing_section_is_charged_by_policy(self):
        """SPEC-0135:UT-02 — `dinheiro` sem a seção, ou com ela vazia: erro com `fail`, aviso com `warn` ou sem `policy`."""
        for tier in TIERS:
            for label, body in (("sem a seção", None), ("só o título", ""), ("só comentário", "<!-- a preencher -->"),
                                ("só o cabeçalho da tabela", props()), ("linha em branco", props("|  |  |  |  |  |")),
                                ("texto comum", "O total depende do carrinho."),
                                ("exemplo em comentário", f"<!--\n{props(inv('INV-01'))}\n-->"),
                                ("exemplo em bloco de código", f"```text\n{props(inv('INV-01'))}\n```")):
                with self.subTest(label, tier=tier):
                    self.assert_charged(self.put(tier, body), label, "dinheiro")
            with self.subTest("tabela vazia numa spec aprovada", tier=tier):
                self.assert_clean(self.put(tier, props(), status="approved"), "a cobrança é só de spec proposed")
            with self.subTest("a seção inteira num bloco de código", tier=tier):
                example = f"```text\n{HEADING[tier]}\n{props(inv('INV-01'))}\n```"
                self.assert_charged(self.put(tier, before=example), "exemplo", "dinheiro")
        for policy, code, prefix in (("fail", 1, "ERROR"), ("warn", 0, "WARN")):
            with self.subTest("pela CLI", policy=policy):
                sid = self.put("full")
                self.configure(f"properties:\n  policy: {policy}\n")
                out = self.p.validate(sid)
                charged = [line.split()[0] for line in out.stdout.splitlines() if "propriedade" in line.lower()]
                self.assertEqual((out.returncode, charged), (code, [prefix]), out.stdout + out.stderr)

    def test_defaults_of_the_block(self):
        """SPEC-0135:UT-02 — bloco presente sem `policy` vale `warn`, e sem `triggers` vale `[dinheiro]`."""
        blocks = {"properties: {}": "properties: {}\n", "properties sem valor": "properties:\n",
                  "policy vazio": "properties:\n  policy: \"\"\n"}
        self.assert_charged(self.put("full"), "bloco vazio", "dinheiro", charged={k: (v, "WARN") for k, v in blocks.items()})
        self.assert_clean(self.put("full", security="[acesso]"), "fora da lista padrão", {**blocks, "fail": FAIL})

    def test_one_message_for_all_the_triggers(self):
        """SPEC-0135:UT-02 — vários gatilhos pedidos: uma seção basta; a falta é uma mensagem só, que diz quais são."""
        block = "properties:\n  policy: {}\n  triggers: [dinheiro, acesso, ia]\n"
        charged = {"fail": (block.format("fail"), "ERROR"), "warn": (block.format("warn"), "WARN")}
        for tier in TIERS:
            with self.subTest(tier=tier):
                sid = self.put(tier, security="[acesso, upload, dinheiro]")
                self.assert_charged(sid, "dois da lista", "acesso", "dinheiro", never=["upload"], charged=charged)
                sid = self.put(tier, props(inv("INV-01")), security="[acesso, upload, dinheiro]")
                self.assert_clean(sid, "uma seção para os dois", {k: v[0] for k, v in charged.items()})

    def test_none_needs_a_reason(self):
        """SPEC-0135:UT-03 — "Nenhuma — motivo" é aceita; só "Nenhuma", ou o texto literal do modelo, é cobrada."""
        formats = ("Nenhuma", "- Nenhuma", "* Nenhuma", "> Nenhuma", "**Nenhuma**", "- **Nenhuma**")
        for tier in TIERS:
            for text in (*(f"{start}{sep}{REASON}" for start in formats for sep in (" — ", " - ", ": ")),
                         f"**Nenhuma:** {REASON}", f"**Nenhuma — {REASON}**",
                         f"Nenhuma — {REASON}\n\n{props()}", f"Nenhuma — {REASON}\n\n{props('|  |  |  |  |  |')}"):
                with self.subTest("com motivo", tier=tier, text=text):
                    self.assert_clean(self.put(tier, text), text)
            for text in (f"{start}{end}" for start in formats for end in ("", ".", " —", " — motivo")):
                with self.subTest("sem motivo", tier=tier, text=text):
                    self.assert_charged(self.put(tier, text), text)
            for label, body, before in (("literal com dois-pontos", "Nenhuma: motivo", ""),
                                        ("literal todo em negrito", "**Nenhuma — motivo**", ""),
                                        ("motivo só num comentário", f"<!-- Nenhuma — {REASON} -->", ""),
                                        ("motivo só num bloco de código", f"```text\nNenhuma — {REASON}\n```", ""),
                                        ("motivo fora da seção", None, f"Nenhuma — {REASON}")):
                with self.subTest(label, tier=tier):
                    self.assert_charged(self.put(tier, body, before=before), label)

    def test_placeholder_is_not_a_reason(self):
        """SPEC-0135:UT-03 — (ACH-04, ACH-07) texto de modelo não é motivo, em "Nenhuma — …" nem no "N/A — …" de Casos de
        Abuso, com ou sem `<` e `>`; um motivo de verdade é aceito, também entre parênteses, aspas, crases ou esses sinais."""
        placeholders = ("<motivo>", "(motivo)", "`motivo`", "\"motivo\"", "'motivo'", "…", "...", "N/A", "<N/A>", "<>")
        real = (f"({REASON})", f"\"Ajuda\": {REASON}", f"`ajuda.md`: {REASON}", f"o motivo é que {REASON}",
                "<só muda texto da ajuda>", "<Botao> muda de cor")

        def copied(word, sid):
            """O exemplo que a própria mensagem de erro mostra entre aspas, sem o começo."""
            example = re.search(rf"\"{word} — ([^\"]+)\"", " ".join(msg for _, msg in self.issues(sid)))
            self.assertIsNotNone(example, f"a mensagem deveria mostrar como escrever \"{word} — …\"")
            return example.group(1)

        def abuse_reason(reason):
            sid = self.put(tier, security="none")
            path = self.p.path(sid)
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count(f"N/A — {REASON}"), 1, "preparo do teste: motivo em Casos de Abuso")
            path.write_text(text.replace(f"N/A — {REASON}", f"N/A — {reason}"), encoding="utf-8")
            return sid

        policies = {policy: (f"security:\n  cases: {policy}\n", level) for policy, level in (("fail", "ERROR"), ("warn", "WARN"))}
        for tier in TIERS:
            self.configure(FAIL)
            example = copied("Nenhuma", self.put(tier))
            for reason in (*placeholders, example, example.strip("<>")):
                for text in (f"Nenhuma — {reason}", f"- **Nenhuma**: {reason}", f"**Nenhuma — {reason}**"):
                    with self.subTest("Nenhuma, texto de modelo", tier=tier, text=text):
                        self.assert_charged(self.put(tier, text), text, "dinheiro")
            for reason in real:
                with self.subTest("Nenhuma, motivo de verdade", tier=tier, reason=reason):
                    self.assert_clean(self.put(tier, f"Nenhuma — {reason}"), reason)
            self.configure(policies["fail"][0])
            example = copied("N/A", abuse_reason("motivo"))
            for reason in (*placeholders, example, example.strip("<>")):
                with self.subTest("N/A, texto de modelo", tier=tier, reason=reason):
                    sid = abuse_reason(reason)
                    for block, level in policies.values():
                        self.configure(block)
                        found = self.issues(sid)
                        self.assertEqual([lv for lv, _ in found], [level], f"deveria cobrar o motivo; saída: {found}")
                        self.assertIn("casos de abuso", found[0][1].lower())
            for reason in real:
                with self.subTest("N/A, motivo de verdade", tier=tier, reason=reason):
                    self.assert_clean(abuse_reason(reason), reason, {k: v[0] for k, v in policies.items()})

    def test_none_beside_a_filled_table_is_an_error(self):
        """SPEC-0135:UT-03 — "Nenhuma" junto de uma propriedade declarada se contradiz: erro."""
        for tier in TIERS:
            for label, body in (("antes", f"Nenhuma — {REASON}\n\n{props(inv('INV-01'))}"),
                                ("depois", f"{props(inv('INV-01'))}\n\n- **Nenhuma** — {REASON}")):
                self.assert_table_error(label, tier, body, "nenhuma")

    def test_out_of_risk_nothing_is_asked(self):
        """SPEC-0135:UT-04 — sem gatilho da lista, ou com ele dispensado, nada é pedido."""
        def block(triggers, policy="fail"):
            return f"properties:\n  policy: {policy}\n  triggers: {triggers}\n"

        waived = "security:\n  waived:\n    dinheiro: \"o produto não recebe pagamento\"\n"
        for tier in TIERS:
            for label, security, config in (("outro gatilho", "[acesso, upload]", FAIL), ("security: none", "none", FAIL),
                                            ("sem security", None, NO_ABUSE + FAIL),
                                            ("lista vazia", "[dinheiro]", block("[]")),
                                            ("lista sem o gatilho da spec", "[dinheiro]", block("[acesso]")),
                                            ("gatilho dispensado", "[dinheiro]", waived + FAIL)):
                with self.subTest(label, tier=tier):
                    self.assert_clean(self.put(tier, security=security), label, {"fail": config})
            with self.subTest("dispensado junto de outro pedido", tier=tier):
                config = waived + block("[dinheiro, acesso]")
                self.assert_charged(self.put(tier, security="[dinheiro, acesso]"), "sobra acesso", "acesso",
                                    never=["dinheiro"], charged={"fail": (config, "ERROR")}, silent={})
        with self.subTest("security.cases: off não desliga a cobrança das propriedades"):
            self.assert_charged(self.put("full"), "cases: off", "dinheiro", charged={"fail": (NO_ABUSE + FAIL, "ERROR")})
        with self.subTest("épico"):
            sid = self.put("epic")
            self.configure()
            expected = self.issues(sid)
            self.put("epic", security="[dinheiro]")
            self.configure(FAIL)
            self.assertEqual(self.issues(sid), expected, "épico não tem contrato: nada a cobrar")

    def test_custom_trigger_asks_for_the_section(self):
        """SPEC-0135:UT-04 — gatilho de `security.extra` vale em `triggers`; dispensado em `security.waived`, não."""
        extra = "security:\n  extra:\n    agenda: \"reserva de horário\"\n"
        asked = "properties:\n  policy: fail\n  triggers: [agenda]\n"
        for tier in TIERS:
            with self.subTest(tier=tier):
                self.assert_charged(self.put(tier, security="[agenda]"), "gatilho próprio", "agenda",
                                    charged={"fail": (extra + asked, "ERROR")}, silent={"off": extra + OFF})
                self.assert_clean(self.put(tier, props(inv("INV-01")), security="[agenda]"), "com a seção",
                                  {"fail": extra + asked})
                self.assert_clean(self.put(tier, security="[agenda]"), "gatilho próprio dispensado",
                                  {"fail": f"{extra}  waived:\n    agenda: \"fora desta fase\"\n{asked}"})


# ---------------------------------------------------------------- UT: a tabela

class TableTest(PropertyTest):
    def test_malformed_row_is_an_error(self):
        """SPEC-0135:UT-05 — ID, origem ou teste com problema: erro que diz a linha, e só ela."""
        good = inv("INV-01")
        no_id = ("linha 2", "regra sem id")  # sem ID, a mensagem diz o número da linha ou a regra
        for tier in TIERS:
            for label, row, words in (
                    ("ID com um dígito", inv("INV-2"), ["INV-2"]), ("ID com letra no fim", inv("INV-02x"), ["INV-02x"]),
                    ("ID com outro prefixo", inv("PROP-02"), ["PROP-02"]), ("ID de teste", inv("UT-02"), ["UT-02"]),
                    ("número de fatura no lugar do ID", inv("INV-2024-001"), ["INV-2024-001"]),
                    ("sem ID", inv("", rule="regra sem ID"), [no_id]),
                    ("sem origem", inv("INV-02", origin=""), ["INV-02", "origem"]),
                    ("origem com traço", inv("INV-02", origin="—"), ["INV-02", "origem"]),
                    ("sem teste", inv("INV-02", ""), ["INV-02", "teste"]),
                    ("teste com traço", inv("INV-02", "—"), ["INV-02", "teste"]),
                    ("teste fora do plano", inv("INV-02", "IT-09"), ["INV-02", "IT-09"]),
                    ("um dos dois fora do plano", inv("INV-02", "UT-01, IT-09"), ["INV-02", "IT-09"])):
                self.assert_table_error(label, tier, props(good, row), *words, never=["inv-01"])
            self.assert_table_error("ID repetido", tier, props(good, inv("INV-02"), good), "INV-01", never=["inv-02"])
            two = props(good, inv("INV-02", origin=""), inv("INV-03", "IT-09"))
            for words in (("INV-02", "origem"), ("INV-03", "IT-09")):
                self.assert_table_error("cada linha com o seu erro", tier, two, *words)

    def test_row_or_column_that_is_not_read_is_an_error(self):
        """SPEC-0135:UT-05 — linha escrita pela metade ou tabela sem uma coluna do contrato não some: erro."""
        good, lost = inv("INV-01"), inv("INV-02")
        header = f"| {' | '.join(COLUMNS)} |"
        for tier in TIERS:
            for label, body in (("sem a barra final", props(good, lost.rstrip(" |"))),
                                ("sem a barra inicial", props(good, lost.lstrip("| "))),
                                ("no meio, sem a barra inicial", props(good, lost.lstrip("| "), inv("INV-03"))),
                                ("sem nenhuma das duas", props(good, lost.strip("| "))),
                                ("depois de uma linha em branco", props(good, "", lost)),
                                ("tabela sem a linha separadora", f"{header}\n{lost}")):
                self.assert_table_error(label, tier, body, "INV-02")
            for gone, words in (("ID", []), ("Origem", ["origem"]), ("Testes", ["teste"])):
                cells = dict(zip(COLUMNS, [c.strip() for c in good.strip("|").split("|")]))
                del cells[gone]
                body = f"| {' | '.join(cells)} |\n|{'---|' * len(cells)}\n| {' | '.join(cells.values())} |"
                self.assert_table_error(f"sem a coluna {gone}", tier, body, *words)

    def test_examples_and_blank_rows_are_ignored(self):
        """SPEC-0135:UT-05 — exemplo em comentário ou bloco de código, linha vazia e texto comum não são linhas."""
        good, bad = props(inv("INV-01")), props(inv("INV-1", origin=""))
        prose = "O filtro aceita aberto | fechado, e o resto é recusado."
        for tier in TIERS:
            for label, body in (("linha vazia", props(inv("INV-01"), "|  |  |  |  |  |")),
                                ("comentário", f"<!--\n{bad}\n-->\n{good}"),
                                ("bloco de código", f"{good}\n\n```text\n{bad}\n```"),
                                ("texto com barra no meio", f"{prose}\n\n{good}\n\n{prose}")):
                with self.subTest(label, tier=tier):
                    self.assert_clean(self.put(tier, body), label)
                    self.assert_clean(self.put(tier, body), label, SILENT)

    def test_other_section_with_a_similar_title_is_not_the_table(self):
        """SPEC-0135:UT-05 — "Propriedades do evento" é outra seção: não é conferida, não vale no lugar e não esconde a
        verdadeira."""
        other = "### 6.0 Propriedades do evento\n| Nome | Tipo |\n|---|---|\n| total | decimal |"
        for tier in TIERS:
            with self.subTest("projeto sem a chave", tier=tier):
                self.assert_clean(self.put(tier, before=other), "seção de outro assunto", SILENT)
            with self.subTest("não vale no lugar", tier=tier):
                self.assert_charged(self.put(tier, before=other), "só a outra seção", "dinheiro")
            with self.subTest("não esconde a verdadeira", tier=tier):
                self.assert_clean(self.put(tier, props(inv("INV-01")), before=other), "as duas")
                sid = self.put(tier, props(inv("INV-01", "IT-09")), before=other)
                self.configure(FAIL)
                self.assertTrue([m for lv, m in self.issues(sid) if lv == "ERROR" and says(m, ("INV-01", "IT-09"))],
                                "a tabela verdadeira continua conferida")

    def test_section_of_another_subject_is_not_checked(self):
        """SPEC-0135:UT-07 — (ACH-01) seção com o título exato, mas de outro assunto: a spec aprovada continua sem erro, com
        ou sem a chave; na `proposed` com o gatilho, a seção conta como ausente."""
        rule = "|---|---|---|"
        for tier in TIERS:
            for label, body in (("coluna Origem", f"| Nome | Tipo | Origem |\n{rule}\n| total | decimal | API |"),
                                ("coluna Testes", f"| Nome | Tipo | Testes |\n{rule}\n| total | decimal | UT-01 |"),
                                ("sem barra final", bare("| Nome | Tipo |", "|---|---|", "| total | decimal |")),
                                ("uma linha sem barra final", "| Nome | Tipo |\n|---|---|\n| total | decimal"),
                                ("sem linha separadora", "| Nome | Tipo |\n| total | decimal |")):
                for status in ("approved", "in-progress", "implemented"):
                    with self.subTest(label, tier=tier, status=status):
                        self.assert_clean(self.put(tier, body, status=status), label, {**SILENT, "fail": FAIL, "warn": WARN})
                with self.subTest(label, tier=tier, status="proposed"):
                    self.assert_charged(self.put(tier, body), label, "dinheiro")
                    self.assert_clean(self.put(tier, body, security="[acesso]"), "fora de risco")

    def test_invoice_number_is_not_a_property_id(self):
        """SPEC-0135:UT-07 — (ACH-06) `INV-2024-001`, número de fatura numa célula, não faz da seção de outro assunto uma
        seção de propriedades, nem sozinha nem ao lado de uma tabela de propriedades."""
        everywhere = {**SILENT, "fail": FAIL, "warn": WARN}
        invoices = "| Campo | Exemplo |\n|---|---|\n| fatura | {} |"
        for tier in TIERS:
            for label, body in (("a célula toda", invoices.format("INV-2024-001")),
                                ("no meio da célula", invoices.format("ex.: INV-2024-001, INV-2024-002")),
                                ("sem barra final", bare(*invoices.format("INV-2024-001").split("\n")))):
                for status in ("approved", "in-progress", "implemented"):
                    with self.subTest(label, tier=tier, status=status):
                        self.assert_clean(self.put(tier, body, status=status), label, everywhere)
                with self.subTest(label, tier=tier, status="proposed"):
                    self.assert_charged(self.put(tier, body), label, "dinheiro")
            with self.subTest("ao lado da tabela de propriedades", tier=tier):
                body = f"{props(inv('INV-01'))}\n\n{invoices.format('INV-2024-001')}"
                self.assert_clean(self.put(tier, body), "tabela vizinha", everywhere)

    def test_two_contract_columns_make_a_property_table(self):
        """SPEC-0135:UT-05 — (guarda, ACH-08) duas colunas do contrato bastam para a tabela ser conferida, e `ID` é uma."""
        no_id = ("linha 1", "sem id")
        for tier in TIERS:
            for columns, row, word in (("ID | Origem", "A1 | contrato", "A1"), ("ID | Testes", "A1 | UT-01", "A1"),
                                       ("Nome | ID | Entradas e bordas", "total | A1 | zero", "A1"),
                                       ("Origem | Testes", "contrato | UT-01", no_id),
                                       ("Para toda entrada… | Nome | Origem", "vale | total | contrato", no_id)):
                rule = "|".join("---" for _ in columns.split("|"))
                self.assert_table_error(columns, tier, f"| {columns} |\n|{rule}|\n| {row} |", word, security="[acesso]")

    def test_neighbor_table_of_another_subject_is_not_checked(self):
        """SPEC-0135:UT-05 — (guarda, ACH-08) na mesma seção, a tabela bem formada de outro assunto não é conferida."""
        good = props(inv("INV-01"))
        for tier in TIERS:
            for other in ("| Nome | Tipo |\n|---|---|\n| total | decimal |", "| Nome | Origem |\n|---|---|\n| total | API |"):
                for body in (f"{good}\n\n{other}", f"{other}\n\n{good}"):
                    for status in ("proposed", "in-progress"):
                        with self.subTest(tier=tier, status=status, body=body):
                            self.assert_clean(self.put(tier, body, status=status), "tabela vizinha",
                                              {**SILENT, "fail": FAIL, "warn": WARN})

    def test_broken_row_without_id_is_an_error(self):
        """SPEC-0135:UT-05 — (guarda, ACH-08) linha quebrada sem ID, numa seção com tabela de propriedades, é acusada."""
        good, lost = inv("INV-01"), inv("", rule="regra solta")
        for tier in TIERS:
            for label, body in (("sem a barra final", props(good, bare(lost))),
                                ("sem a barra inicial", props(good, "regra solta | contrato | zero | UT-01 |")),
                                ("depois de uma linha em branco", props(good, "", lost))):
                self.assert_table_error(label, tier, body, "regra solta")

    def test_reason_counts_in_any_of_the_sections(self):
        """SPEC-0135:UT-03 — (guarda, ACH-08) "Nenhuma — motivo" vale em qualquer uma das seções Propriedades."""
        none, other = f"Nenhuma — {REASON}", "| Nome | Tipo |\n|---|---|\n| total | decimal |"
        for tier in TIERS:
            again = HEADING[tier].replace("6.3", "6.4")
            for label, first, second in (("na primeira", none, other), ("na última", other, none),
                                         ("na primeira, com a última vazia", none, "")):
                with self.subTest(label, tier=tier):
                    self.assert_clean(self.put(tier, f"{first}\n\n{again}\n{second}"), label)

    def test_property_row_never_disappears(self):
        """SPEC-0135:UT-05 — (ACH-02) linha INV-NN em segunda tabela, sem barras, em segunda seção ou numa tabela com outras
        colunas é lida ou acusada; nunca some."""
        good = props(inv("INV-01"))
        for tier in TIERS:
            again = HEADING[tier].replace("6.3", "6.4")
            second = f"{good}\n\n| ID | Regra |\n|---|---|\n| INV-01 | outra |\n| INV-02 | mais uma |"
            for label, body, words in (
                    ("segunda tabela, ID repetido", second, ["INV-01"]), ("segunda tabela, sem teste", second, ["INV-02"]),
                    ("segunda tabela sem a barra inicial", f"{good}\n\nID | Regra |\n---|---|\nINV-02 | outra |", ["INV-02"]),
                    ("segunda tabela sem nenhuma barra de fora", f"{good}\n\nID | Regra\n---|---\nINV-02 | outra", ["INV-02"]),
                    ("segunda seção, sem teste", f"{good}\n\n{again}\n{props(inv('INV-02', ''))}", ["INV-02"]),
                    ("segunda seção, ID repetido", f"{good}\n\n{again}\n{good}", ["INV-01"]),
                    ("segunda seção, depois de uma de outro assunto",
                     f"| Nome | Tipo |\n|---|---|\n| total | decimal |\n\n{again}\n{props(inv('INV-02', ''))}", ["INV-02"])):
                self.assert_table_error(label, tier, body, *words)
            for pid in ("INV-01", "INV-1"):
                self.assert_table_error("tabela única com outras colunas, fora de risco", tier,
                                        f"| ID | Regra | Fonte |\n|---|---|---|\n| {pid} | uma | contrato |", pid,
                                        security="[acesso]")

    def test_text_that_cites_a_property_is_not_a_row(self):
        """SPEC-0135:UT-05 — (guarda) frase que cita INV-01, sem `|`, não é linha de tabela."""
        text = "A regra INV-01 também vale para o frete.\n\n- INV-02 saiu desta entrega."
        for tier in TIERS:
            for label, body in (("com a tabela", f"{text}\n\n{props(inv('INV-01'))}\n\n{text}"), ("aprovada", text)):
                with self.subTest(label, tier=tier):
                    sid = self.put(tier, body, status="in-progress" if body == text else "proposed")
                    self.assert_clean(sid, label, {**SILENT, "fail": FAIL, "warn": WARN})
            with self.subTest("só a frase não declara a propriedade", tier=tier):
                self.assert_charged(self.put(tier, text), "só a frase", "dinheiro")

    def test_unread_row_is_not_also_a_missing_section(self):
        """SPEC-0135:UT-05 — (guarda, ACH-05) seção só com linhas não lidas: aparece o erro da linha, e não também a cobrança
        da seção ausente ou vazia."""
        header, row = props().split("\n")[0], inv("INV-02")
        for tier in TIERS:
            for label, body in (("só a linha, sem a barra final", bare(row)), ("tabela sem a linha separadora", f"{header}\n{row}"),
                                ("tabela toda sem a barra final", bare(*props(row).split("\n")))):
                sid = self.put(tier, body)
                for policy, block in (("fail", FAIL), ("warn", WARN)):
                    with self.subTest(label, tier=tier, policy=policy):
                        self.configure(block)
                        found = self.issues(sid)
                        self.assertTrue([m for lv, m in found if lv == "ERROR" and "INV-02" in m], f"falta o erro da linha: {found}")
                        self.assertEqual([m for _, m in found if "ausente" in m or "dinheiro" in m], [],
                                         "a seção existe: falta corrigir a linha, não criar a seção")

    def test_the_table_is_not_another_table(self):
        """SPEC-0135:UT-05 — a tabela tem a coluna Testes, mas não vale como Mapa de Comportamentos nem como Casos
        de Abuso."""
        with self.subTest("Mapa de Comportamentos"):
            sid = self.put("full", props(inv("INV-01")))
            path = self.p.path(sid)
            text, n = re.subn(r"^### 6\.1 .*?(?=^### )", "", path.read_text(encoding="utf-8"), flags=re.DOTALL | re.MULTILINE)
            self.assertEqual(n, 1, "preparo do teste: a spec não tem a seção 6.1")
            path.write_text(text, encoding="utf-8")
            for policy, block in (("fail", FAIL), *SILENT.items()):
                self.configure(block)
                self.assertTrue([m for lv, m in self.issues(sid) if lv == "ERROR" and "Mapa de Comportamentos" in m],
                                f"sem o mapa, o validate deveria reprovar ({policy})")
        for tier in TIERS:
            with self.subTest("Casos de Abuso", tier=tier):
                sid = self.put(tier, props(inv("INV-01")))
                path = self.p.path(sid)
                text = path.read_text(encoding="utf-8")
                path.write_text(text.replace(case("AB-01", "dinheiro") + "\n", ""), encoding="utf-8")
                self.configure("security:\n  cases: fail\n" + FAIL)
                self.assertTrue([m for lv, m in self.issues(sid) if lv == "ERROR" and says(m, ("dinheiro", "casos de abuso"))],
                                "o gatilho continua sem caso de abuso")


# ---------------------------------------------------------------- UT: o comando do G5

class GateTest(PropertyTest):
    """Os comandos configurados são scripts de mentira que anotam o próprio nome no rastro."""

    def setUp(self):
        super().setUp()
        self.trace, self.script = self.tmp / "rastro.txt", self.tmp / "comando.py"
        self.script.write_text(FAKE, encoding="utf-8")
        self.sha = sg.head_ref(self.root)[0]

    def cmd(self, name, code=0, *lines) -> str:
        return shlex.join([sys.executable, "-I", "-S", str(self.script), str(self.trace), name, str(code), *lines])

    def cmds(self, *names) -> dict:
        return {name: self.cmd(name) for name in names}

    def ran(self) -> list:
        """Nomes do que rodou desde a última leitura, na ordem."""
        text = self.trace.read_text(encoding="utf-8") if self.trace.exists() else ""
        self.trace.unlink(missing_ok=True)
        return [line.split("\t")[0] for line in text.splitlines()]


class CommandTest(GateTest):
    def gate(self, gate, tier="full"):
        """Roda o gate com os anteriores em PASS. Devolve (saída, código, status, evidência gravada)."""
        path = self.p.path(self.put(tier, props(inv("INV-01"))))
        pass_until(path, gate)
        # As specs do teste ficam fora do commit: a evidência diz o commit, e a configuração muda a cada caso.
        out = self.p.run("gate", _BASE[tier][0], gate, "--run", "--allow-dirty")
        return (out.stdout + out.stderr, out.returncode, *gate_row(path, gate))

    def test_larger_run_enters_the_integration_gate(self):
        """SPEC-0135:UT-06 — `test_property` roda no G5 logo depois de `test`, com a evidência dos outros comandos."""
        order = ("build", "test", "test_property", "test_integration", "test_e2e", "arch_test", "security_scan")
        with self.subTest("ordem"):
            self.configure(**self.cmds(*reversed(order)))
            out, code, status, evidence = self.gate("G5")
            self.assertEqual((self.ran(), code, status), (list(order), 0, "PASS"), out)
            self.assertIn("; test_property exit 0 (ok test_property); ", evidence)
        with self.subTest("falha reprova, com a última linha, e os outros rodam"):
            self.configure(**{**self.cmds("test", "test_e2e"), "test_property": self.cmd("p", 3, "entrada 7", "1 falhou")})
            out, code, status, evidence = self.gate("G5")
            self.assertEqual((self.ran(), code, status), (["test", "p", "test_e2e"], 1, "FAIL"), out)
            self.assertIn("test_property exit 3 (1 falhou)", evidence)
        for tier in TIERS:
            for policy, block in (("fail", FAIL), *SILENT.items()):
                with self.subTest("só ele configurado", tier=tier, policy=policy):
                    self.configure(block, **self.cmds("test_property"))
                    out, code, status, evidence = self.gate("G5", tier)
                    self.assertEqual((self.ran(), code, status), (["test_property"], 0, "PASS"), out)
                    self.assertIn("test_property exit 0 (ok test_property)", evidence)

    def test_larger_run_stays_out_of_the_green_gate(self):
        """SPEC-0135:UT-06 — (guarda) a rodada maior não roda no G2, nem quando é o único comando."""
        self.configure(**self.cmds("test", "test_property"))
        out, code, status, evidence = self.gate("G2")
        self.assertEqual((self.ran(), code, status), (["test"], 0, "PASS"), out)
        self.assertNotIn("test_property", evidence)
        self.configure(**self.cmds("test_property"))
        out, code, status, _ = self.gate("G2")
        self.assertEqual((self.ran(), code, status), ([], 2, "PENDING"), out)

    def test_empty_command_changes_nothing(self):
        """SPEC-0135:UT-06 — (guarda) vazio ou ausente: a evidência e a saída do G5 são as de hoje."""
        for label, extra in (("ausente", {}), ("vazio", {"test_property": ""})):
            with self.subTest(label):
                self.configure(**self.cmds("test", "security_scan"), **extra)
                out, code, status, evidence = self.gate("G5")
                expected = f"test exit 0 (ok test); security_scan exit 0 (ok security_scan) — {self.sha}"
                self.assertEqual((self.ran(), code, status), (["test", "security_scan"], 0, "PASS"), out)
                self.assertEqual(evidence.replace(" (árvore suja)", ""), expected)
            with self.subTest(label, comandos="nenhum"):
                self.configure(**extra)
                out, code, status, _ = self.gate("G5")
                self.assertEqual((code, status), (2, "PENDING"), out)
                self.assertIn("nenhum comando configurado para G5", out)

    def test_private_mode_runs_it_too(self):
        """SPEC-0135:UT-06 — no modo privado, `test_property` também roda depois de `test`, e antes do `ci`."""
        e = PrivateRepo(self.tmp / "privado")
        e.init()
        self.assertEqual(e.run("new", "--tier", "lite", "--title", "Corrige soma").returncode, 0)
        path = next((e.spec_root / "specs").glob("SPEC-0001-*.md"))
        commands = "".join(f"{k}: {json.dumps(v)}\n" for k, v in self.cmds("test", "ci", "test_property").items())
        (e.spec_root / "sdd-config.yml").write_text(BASE_CONFIG + commands, encoding="utf-8")
        subprocess.run(["git", "switch", "-q", "-c", "fix/soma"], cwd=e.repo, env=e.env, check=True)
        commit_file(e, "src/a.py", "x = 1\n", "corrige soma")
        pass_until(path, "G5")
        out = e.run("gate", "SPEC-0001", "G5", "--run")
        status, evidence = gate_row(path, "G5")
        self.assertEqual((self.ran(), out.returncode, status), (["test", "test_property", "ci"], 0, "PASS"), out.stderr)
        self.assertIn("test_property exit 0 (ok test_property)", evidence)
        self.assertEqual(e.repo_status(), "")


# ---------------------------------------------------------------- UT: a configuração

class ConfigTest(PropertyTest):
    def test_without_the_key_or_off_the_output_is_the_same(self):
        """SPEC-0135:UT-07 — (guarda) sem a chave ou com `off`, a saída do `validate` é, inteira, a da versão anterior."""
        for tier in TIERS:
            sid = self.put(tier)
            passed = "\nG0 [{}]: PASS — 0 erro(s), 0 aviso(s)\n"
            for label, block in {**SILENT, "off com a lista": OFF + "  triggers: [dinheiro, acesso]\n"}.items():
                with self.subTest(label, tier=tier):
                    self.configure(block)
                    for args, scope in (((sid,), sid), ((), "projeto inteiro")):
                        out = self.p.validate(*args)
                        self.assertEqual((out.returncode, out.stdout, out.stderr), (0, passed.format(scope), ""))
            self.p.path(sid).unlink()
        sid = self.put("full")
        self.p.edit(sid, "| UT-02 |", "| UT-09 |")
        for label, block in SILENT.items():
            with self.subTest("com um erro de hoje", config=label):
                self.configure(block)
                out = self.p.validate(sid)
                self.assertEqual(out.returncode, 1)
                self.assertRegex(out.stdout, rf"\AERROR {sid}: comportamento '[^'\n]+' referencia teste ausente do plano: UT-09\n\n"
                                             rf"G0 \[{sid}\]: FAIL — 1 erro\(s\), 0 aviso\(s\)\n\Z")

    def test_approved_specs_are_not_charged(self):
        """SPEC-0135:UT-07 — (guarda) de `approved` em diante, a falta da seção, ou do motivo, não é cobrada."""
        for tier in TIERS:
            for status in ("approved", "in-progress", "implemented"):
                for body in (None, "", "Nenhuma"):
                    with self.subTest(tier=tier, status=status, body=body):
                        self.assert_clean(self.put(tier, body, status=status), "spec aprovada", {"fail": FAIL})

    def test_new_projects_and_this_repository_start_with_warn(self):
        """SPEC-0135:UT-07 — o modelo do sdd-config e o deste repositório trazem `warn`, `[dinheiro]` e o comando vazio."""
        own = SKILL.parent.parent / "docs/specs/sdd-config.yml"
        for path in (CONFIG_TEMPLATE, own):
            with self.subTest(path.name):
                if path == own and not own.exists():
                    self.skipTest("a skill está fora do repositório dela")
                text = path.read_text(encoding="utf-8")
                config = sg.parse_yaml_subset(text)
                self.assertEqual(config.get("properties"), {"policy": "warn", "triggers": ["dinheiro"]})
                self.assertEqual(config.get("test_property"), "")
                self.config.write_text(text, encoding="utf-8")
                errors = [line for line in self.p.validate().stdout.splitlines() if line.startswith("ERROR sdd-config")]
                self.assertEqual([line for line in errors if "propert" in line], [])

    def config_errors(self, *ids) -> list:
        """Erros do sdd-config no `validate` do projeto ou da spec."""
        found = sg.validate(sg.Project(self.root), set(ids) or None)
        return [msg for level, subject, msg in found if level == "ERROR" and subject == "sdd-config"]

    def invalid(self) -> dict:
        """rótulo → (bloco, palavras que uma mensagem precisa ter)."""
        def block(line, first="  policy: fail\n"):
            return f"properties:\n{first}  {line}\n"

        return {
            "policy fora do aceito": (block("policy: sim", ""), ["properties.policy", "sim"]),
            "policy com maiúscula": (block("policy: Fail", ""), ["properties.policy"]),
            "policy em lista": (block("policy: [fail]", ""), ["properties.policy"]),
            "policy em mapa": (block("policy:\n    valor: fail", ""), ["properties.policy"]),
            "triggers em texto": (block("triggers: dinheiro"), ["properties.triggers"]),
            "triggers em mapa": (block("triggers:\n    dinheiro: sim"), ["properties.triggers"]),
            "gatilho desconhecido": (block("triggers: [dinheiro, dinhero]"), ["properties.triggers", "dinhero"]),
            "gatilho desconhecido com off": (block("triggers: [dinhero]", "  policy: off\n"), ["properties.triggers", "dinhero"]),
            "none não é gatilho": (block("triggers: [none]"), ["properties.triggers", "none"]),
            "chave desconhecida": (block("polcy: fail", ""), ["properties.polcy"]),
            "properties em texto": ("properties: fail\n", ["properties"]),
            "properties em lista": ("properties: [dinheiro]\n", ["properties"]),
            "mapa numa linha só": ("properties: {policy: fail}\n", ["properties"]),
        }

    def unread(self) -> dict:
        """rótulo → (bloco com as linhas que o leitor não entende marcadas, chave que o erro pode citar no lugar da linha)."""
        head = "properties:\n  policy: fail\n"
        return {
            **{f"policy em bloco {mark}": (f"properties:\n  policy: {mark}{MARK}\n    fail{MARK}\n", "policy")
               for mark in (">-", "|")},
            "policy continuado": (f"properties:\n  policy: warn{MARK}\n    fail{MARK}\n", "policy"),
            "lista em várias linhas": (f"{head}  triggers: [dinheiro,{MARK}\n    acesso]{MARK}\n", "triggers"),
            "aspas que não fecham na lista": (f"{head}  triggers: [\"dinheiro, acesso]{MARK}\n", "triggers"),
            "texto depois das aspas": (f"properties:\n  policy: \"fail\" sempre{MARK}\n", "policy"),
            "chave entre aspas": (f"properties:\n  \"policy\": fail{MARK}\n", "policy"),
            "triggers entre aspas": (f"{head}  'triggers': [acesso]{MARK}\n", "triggers"),
            "bloco entre aspas": (f"\"properties\":{MARK}\n  policy: fail\n", None),
            "sem espaço depois dos dois-pontos": (f"properties:\n  policy:fail{MARK}\n", "policy"),
            "bloco sem espaço depois dos dois-pontos": (f"properties:fail{MARK}\n", None),
            "tabulação": (f"properties:\n\tpolicy: fail{MARK}\n", "policy"),
            "mais funda que a irmã": (f"{head}    triggers: [acesso]{MARK}\n", "triggers"),
            "mais rasa que a irmã": (f"properties:\n    policy: fail\n  triggers: [acesso]{MARK}\n", "triggers"),
            "item com outro recuo": (f"{head}  triggers:\n    - dinheiro\n      - acesso{MARK}\n", "triggers"),
            "bloco com recuo": (f" properties:{MARK}\n   policy: fail\n", None),
            "policy repetido": (f"properties:\n  policy: fail{MARK}\n  policy: off{MARK}\n", "policy"),
            "bloco repetido": (f"properties:{MARK}\n  policy: fail\nproperties:{MARK}\n  policy: off\n", None),
        }

    def write_marked(self, block, key):
        """Grava a configuração sem as marcas e devolve o padrão da mensagem: `properties` e a linha marcada, ou a chave."""
        self.configure(block)
        text = self.config.read_text(encoding="utf-8")
        lines = [str(n) for n, line in enumerate(text.split("\n"), start=1) if line.endswith(MARK)]
        assert lines, "preparo do teste: nenhuma linha marcada"
        self.config.write_text(text.replace(MARK, ""), encoding="utf-8")
        return rf"\bproperties\b[^\n]*?(?<!\w)(?:{'|'.join([*lines, *([key] if key else [])])})(?!\w)"

    def test_invalid_settings_name_the_key(self):
        """SPEC-0135:UT-08 — valor ou chave fora do aceito é erro no `validate` do projeto e no da spec, e diz a chave."""
        sid = self.put("full", props(inv("INV-01")))
        for label, (block, words) in self.invalid().items():
            self.configure(block)
            for ids in ((), (sid,)):
                with self.subTest(label, ids=ids):
                    found = self.config_errors(*ids)
                    self.assertTrue(any(says(msg, words) for msg in found), f"faltam {words}; erros: {found}")

    def test_line_the_reader_does_not_understand_names_the_line(self):
        """SPEC-0135:UT-08 — a linha que o nosso leitor de YAML descartaria é erro que diz a linha ou a chave."""
        sid = self.put("full", props(inv("INV-01")))
        for label, (block, key) in self.unread().items():
            pattern = self.write_marked(block, key)
            for ids in ((), (sid,)):
                with self.subTest(label, ids=ids):
                    self.assertRegex("\n".join(self.config_errors(*ids)), pattern)
        with self.subTest("BOM antes do bloco, no começo do arquivo"):
            self.config.write_text("\ufeff" + FAIL + BASE_CONFIG, encoding="utf-8")
            self.assertRegex("\n".join(self.config_errors()), r"\bproperties\b")

    def test_invalid_settings_block_every_command(self):
        """SPEC-0135:UT-08 — com a spec em ordem, `validate`, o gate G0 e o pr-check reprovam e dizem onde está o erro."""
        invalid, unread = self.invalid(), self.unread()
        body = props(inv("INV-01"))
        cases = [(label, *invalid[label]) for label in ("policy com maiúscula", "gatilho desconhecido", "chave desconhecida",
                                                        "triggers em texto", "properties em texto")]
        cases += [(label, *unread[label]) for label in ("policy em bloco >-", "tabulação", "chave entre aspas",
                                                       "policy repetido", "bloco entre aspas")]
        pr = ["pr-check", "--base", "main", "--title", "feat: x [{sid}]", "--body", "## Como foi testado\n\nRefs: {sid}"]
        for label, block, expected in cases:
            if isinstance(expected, list):
                self.configure(block)
                pattern = ".*".join(re.escape(word) for word in expected)
            else:
                pattern = self.write_marked(block, expected)
            for status, command in (("proposed", ["validate"]), ("proposed", ["validate", "{sid}"]),
                                    ("proposed", ["gate", "{sid}", "G0", "--run"]), ("in-progress", pr)):
                with self.subTest(label, command=command[:2]):
                    sid = self.put("full", body, status=status)
                    out = self.p.run(*(arg.replace("{sid}", sid) for arg in command))
                    text = out.stdout + out.stderr
                    self.assertNotEqual(out.returncode, 0, f"deveria reprovar\n{text}")
                    lines = [line for line in text.splitlines() if re.search(r"ERROR|FAIL", line)]
                    self.assertTrue([line for line in lines if re.search(pattern, line)],
                                    f"a saída deveria dizer o erro da configuração ({pattern})\n{text}")
                    if command[0] == "gate":
                        self.assertEqual(gate_row(self.p.path(sid), "G0")[0], "FAIL")

    def test_formats_that_stay_valid(self):
        """SPEC-0135:UT-08 — o que o leitor entende não vira erro e vale: comentário, linha em branco, recuos, aspas, lista
        em linhas e CRLF."""
        inline = ("# properties: comentário antes\nproperties:   # comentário\n\n  # recuo do bloco\n  policy: \"fail\"  # off | warn\n"
                  "# sem recuo\n  triggers: ['dinheiro', acesso]  # gatilhos\n")
        listed = "properties:\n  policy: fail\n  triggers:  # um por linha\n    - dinheiro\n\n    - \"acesso\"  # fim\n"
        flat = "properties:\n  policy: 'fail'\n  triggers:\n  - dinheiro\n  - acesso\n"
        wide = re.sub(r"^ +(?=\S)", lambda m: m.group() * 2, inline, flags=re.MULTILINE)
        sid = self.put("full", security="[acesso]")
        for label, block, newline in (("numa linha", inline, "\n"), ("em linhas", listed, "\n"), ("sem recuo extra", flat, "\n"),
                                      ("recuo de 4", wide, "\n"), ("CRLF", inline, "\r\n"), ("sem quebra no fim", flat.rstrip(), "\n")):
            with self.subTest(label):
                self.config.write_bytes((BASE_CONFIG + block).replace("\n", newline).encode("utf-8"))
                self.assertEqual(self.config_errors(), [])
                found = self.issues(sid)
                self.assertEqual([level for level, _ in found], ["ERROR"], f"`fail` e `acesso` deveriam valer; saída: {found}")
                self.assertIn("acesso", found[0][1])

    def test_nothing_new_is_an_error_outside_the_blocks(self):
        """SPEC-0135:UT-08 — (guarda) fora de `security` e `properties`, o que hoje é aceito continua aceito."""
        around = ("notas: >-\n  policy: fora do bloco\n\"outra\":1\ntriggers: solto\ntest_property: |\n  python3 -m propriedades\n"
                  "pillars:\n  extra:\n    properties: \"Propriedades\"\n    policy: \"Política\"\nmy-properties:\n\tpolicy: x\n")
        sid = self.put("full", props(inv("INV-01")))
        for label, block in (("sem a chave", around), ("depois do bloco", FAIL + around), ("antes do bloco", around + FAIL)):
            with self.subTest(label):
                self.configure(block)
                self.assertEqual((self.config_errors(), self.config_errors(sid), self.issues(sid)), ([], [], []))


# ---------------------------------------------------------------- IT

class FlowTest(GateTest):
    def test_risky_spec_is_blocked_until_the_property_has_a_test(self):
        """SPEC-0135:IT-01 — a spec de `dinheiro` reprova no G0 até declarar a propriedade com teste; o G5 roda a rodada
        maior e guarda a evidência."""
        self.configure("security:\n  cases: fail\n" + FAIL, **self.cmds("test", "test_property"))
        for tier in TIERS:
            with self.subTest(tier=tier):
                sid = self.p.new(tier, f"Cupom {tier}")
                self.p.fill(sid, touches="[src/a/**]", security="[dinheiro]")
                self.p.edit(sid, "| acesso |", "| dinheiro |")
                path = self.p.path(sid)
                base = without_properties(path.read_text(encoding="utf-8"))
                for label, body, word in (("sem a seção", None, "dinheiro"), ("só Nenhuma", "Nenhuma", "Propriedades"),
                                          ("sem teste", props(inv("INV-01", "")), "INV-01"),
                                          ("teste fora do plano", props(inv("INV-01", "IT-09")), "IT-09")):
                    path.write_text(base if body is None else before_plan(base, f"{HEADING[tier]}\n{body}"), encoding="utf-8")
                    out = process(self.root, "gate", sid, "G0", "--run")
                    self.assertEqual((out.returncode, gate_row(path, "G0")[0]), (1, "FAIL"), f"{label}\n{out.stdout}{out.stderr}")
                    out = process(self.root, "validate", sid)
                    self.assertTrue([line for line in out.stdout.splitlines() if line.startswith("ERROR") and word in line],
                                    f"{label}: deveria haver um ERROR que cita {word}\n{out.stdout}")
                path.write_text(before_plan(base, f"{HEADING[tier]}\n{props(inv('INV-01'))}"), encoding="utf-8")
                out = process(self.root, "gate", sid, "G0", "--run")
                self.assertEqual((out.returncode, gate_row(path, "G0")[0]), (0, "PASS"), out.stdout + out.stderr)

                self.p.set(sid, status="in-progress", approved_by="t", approved_at="today")
                pass_until(path, "G5")
                out = process(self.root, "gate", sid, "G5", "--run", "--allow-dirty")
                status, evidence = gate_row(path, "G5")
                self.assertEqual((out.returncode, status), (0, "PASS"), out.stdout + out.stderr)
                self.assertEqual(self.ran(), ["test", "test_property"])
                self.assertIn("test_property exit 0 (ok test_property)", evidence)


if __name__ == "__main__":
    unittest.main()
