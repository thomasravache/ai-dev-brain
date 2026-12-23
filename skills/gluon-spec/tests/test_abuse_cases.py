"""Casos de abuso na spec, por tipo de mudança (SPEC-0132): `security`, a tabela Casos de Abuso, a cobrança e o catálogo.

Run: python3 -m unittest discover -s skills/gluon-spec/tests -p test_abuse_cases.py

As specs nascem uma vez do `new` (`setUpModule`), são preenchidas e ficam sem nenhum erro ou aviso; cada teste grava a
sua versão num repositório git copiado. Assim, qualquer linha do `validate` é a que o teste provocou. O código de saída
é visto pela CLI; as combinações de tier, status e política usam `sg.validate`, a função por trás do comando.

Convenção do catálogo, `references/security.md` (UT-11):
- cada gatilho tem uma seção `## ` cujo título traz o gatilho entre crases, como "## Acesso (`acesso`)";
- os casos ficam em tabelas dessa seção: a primeira coluna é o nome fixo do caso entre crases, e há uma coluna
  "Requisito" e uma que começa com "Teste", as duas preenchidas ("—" vale em Requisito);
- os gatilhos do script são lidos da coleção de módulo que contém todos os do contrato, seja qual for o nome dela.
"""
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
from test_spec_graph import SKILL, Project, sg

CATALOG = SKILL / "references" / "security.md"
CONFIG_TEMPLATE = SKILL / "references" / "sdd-config.template.yml"
COLUMNS = ["Caso", "Gatilho", "Tentativa", "Resultado que bloqueia", "Requisito", "Testes"]
TRIGGERS = {"acesso", "dinheiro", "dados-usuario", "upload", "integracao", "ia", "recurso-caro"}
# Lista de origem (seção 11 da SPEC-0132): os 14 ataques, sessão e cookies, e abuso de recurso.
NAMED_CASES = {
    "acesso": {"rota-admin-aberta", "trocar-id", "premium-sem-pagar", "admin-no-cadastro", "forca-bruta-codigo",
               "sessao-apos-logout", "cookie-de-sessao-exposto"},
    "dinheiro": {"preco-do-navegador", "quantidade-negativa", "pagamento-falso", "cupom-repetido"},
    "dados-usuario": {"banco-aberto", "script-no-texto"},
    "integracao": {"chave-no-navegador", "segredo-no-repositorio"},
    "ia": {"instrucao-injetada"},
    "recurso-caro": {"abuso-de-recurso"},
}

BASE_CONFIG = "base_branch: main\ntest_paths:\n  - \"tests/**\"\n"
POLICIES = {"fail": "security:\n  cases: fail\n", "warn": "security:\n  cases: warn\n", "sem a chave": ""}
CHARGE_LEVEL = {"fail": "ERROR", "warn": "WARN", "sem a chave": "WARN"}
OFF = "security:\n  cases: off\n"
TIERS = ("full", "lite")
PARENT_SECTION = {"full": "Contrato", "lite": "Mudança Proposta"}
SECTION_WORDS = ("security", "casos de abuso")

_BASE = {}


def setUpModule():
    tmp = Path(tempfile.mkdtemp()).resolve()
    _BASE.update(tmp=tmp, home=os.environ.get("SDD_CONFIG_HOME"))
    os.environ["SDD_CONFIG_HOME"] = str(tmp / "user")  # o registro da máquina de quem roda fica fora do teste
    root = tmp / "base"
    root.mkdir()
    p = Project(root)
    for tier in (*TIERS, "epic"):
        sid = p.new(tier, f"Spec {tier}")
        p.fill(sid, **({} if tier == "epic" else {"touches": "[src/a/**]"}))
        _BASE[tier] = (sid, p.path(sid).name, without_security(p.path(sid).read_text(encoding="utf-8")))
    for sid, _, _ in (_BASE[tier] for tier in (*TIERS, "epic")):
        p.path(sid).unlink()  # cada teste grava só as specs de que precisa


def tearDownModule():
    if _BASE["home"] is None:
        os.environ.pop("SDD_CONFIG_HOME", None)
    else:
        os.environ["SDD_CONFIG_HOME"] = _BASE["home"]
    shutil.rmtree(_BASE["tmp"], ignore_errors=True)


# ---------------------------------------------------------------- texto da spec

def abuse_section(text: str):
    """(início, fim) das linhas da seção Casos de Abuso, ignorando blocos de código; None se não existe."""
    lines, fence, start = text.split("\n"), False, None
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fence = not fence
        elif not fence and start is not None and re.match(r"##+ ", line):
            return start, i
        elif not fence and re.match(r"### .*Casos de Abuso\s*$", line):
            start = i
    return None if start is None else (start, len(lines))


def without_security(text: str) -> str:
    """A spec como era antes desta mudança: sem `security` e sem a seção."""
    found = abuse_section(text)
    if found:
        lines = text.split("\n")
        text = "\n".join(lines[:found[0]] + lines[found[1]:])
    head, sep, body = text[4:].partition("\n---\n")
    head = re.sub(r"^security:.*(?:\n[ \t]+.*|\n- .*)*\n?", "", head + "\n", flags=re.MULTILINE).rstrip("\n")
    return "---\n" + head + sep + body


def before_plan(text: str, block: str) -> str:
    """Põe o bloco no fim da seção de contrato (full) ou da Mudança Proposta (lite)."""
    new, n = re.subn(r"^## .*Plano de Testes", lambda m: f"{block}\n\n{m.group(0)}", text, count=1, flags=re.MULTILINE)
    assert n == 1, "preparo do teste: a spec não tem Plano de Testes"
    return new


def case(cid, trigger, tests="UT-01") -> str:
    return f"| {cid} | {trigger} | tentativa do teste | bloqueio do teste | — | {tests} |"


def table(*rows) -> str:
    return "\n".join([f"| {' | '.join(COLUMNS)} |", "|" + "---|" * len(COLUMNS), *rows])


def advance(text: str, status: str) -> str:
    """Leva a spec a `status` com tudo o que o validate já exige hoje, sem erro nem aviso."""
    text = text.replace("status: proposed", f"status: {status}", 1)
    text = re.sub(r"^approved_by:.*$", "approved_by: t", text, count=1, flags=re.MULTILINE)
    text = re.sub(r"^approved_at:.*$", "approved_at: 2026-01-01", text, count=1, flags=re.MULTILINE)
    text = re.sub(r"^(## .*Checklist de Implementação)$", r"\1\n- [x] preparado pelo teste", text, count=1,
                  flags=re.MULTILINE)
    text = text.replace("- [ ]", "- [x]").replace("| PENDING | | |", "| PASS | preparado pelo teste | 2026-01-01 |")
    for name in (*sg.DELIVERY_SUBSECTIONS, "Prova de Correção"):
        text = text.replace(f"### {name}\n", f"### {name}\nPreparado pelo teste.\n")
    plan = next(content for heading, content in sg.parse_sections(text) if "Plano de Testes" in heading)
    proof = "".join(f"| {tid} | ok | PASS | abc1234 |\n" for tid in sorted(set(sg.TEST_DEF_RE.findall(plan))))
    header = "| Teste | Comportamento | Resultado | Evidência |\n|---|---|---|---|\n"
    assert header in text, "preparo do teste: a spec não tem a tabela de Verificação"
    return text.replace(header, header + proof)


# ---------------------------------------------------------------- base dos testes

class AbuseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        shutil.copytree(_BASE["tmp"] / "base", self.tmp / "repo", symlinks=True)
        self.p = Project.__new__(Project)  # o projeto já existe no disco
        self.p.root = self.root = self.tmp / "repo"

    def configure(self, block=""):
        (self.root / "docs/specs/sdd-config.yml").write_text(BASE_CONFIG + block, encoding="utf-8")

    def put(self, tier, security=None, body=None, status="proposed", before="") -> str:
        """Grava a spec do tier. `security`: valor no frontmatter (None = sem a chave). `body`: conteúdo da seção
        (None = sem a seção). `before`: texto antes da seção."""
        sid, name, text = _BASE[tier]
        if security is not None:
            text = text.replace("\nstatus: ", f"\nsecurity: {security}\nstatus: ", 1)
        if body is not None:
            heading = "### 6.2 Casos de Abuso" if tier == "full" else "### Casos de Abuso"
            before = f"{before}\n\n{heading}\n{body}"
        if before:
            text = before_plan(text, before)
        if status != "proposed":
            text = advance(text, status)
        (self.root / "docs/specs" / name).write_text(text, encoding="utf-8")
        return sid

    def issues(self, sid) -> list:
        """[(nível, mensagem)] do validate da spec."""
        return [(level, msg) for level, _, msg in sg.validate(sg.Project(self.root), {sid})]

    def assert_clean(self, sid, label, policies=POLICIES):
        for policy in policies:
            self.configure(POLICIES[policy])
            self.assertEqual(self.issues(sid), [], f"{label} ({policy}): não deveria haver erro nem aviso")

    def assert_charged(self, sid, label, *words, one_of=(), never=()):
        """A falta é cobrada no nível da política, com as palavras do contrato, e some com `off`."""
        for policy, level in CHARGE_LEVEL.items():
            self.configure(POLICIES[policy])
            found = self.issues(sid)
            text = "\n".join(msg for _, msg in found).lower()
            self.assertTrue(found, f"{label} ({policy}): o validate deveria cobrar, e não disse nada")
            self.assertEqual({lv for lv, _ in found}, {level}, f"{label} ({policy}): nível errado em {found}")
            for word in words:
                self.assertIn(word, text, f"{label} ({policy}): a mensagem deveria citar '{word}'")
            if one_of:
                self.assertTrue(any(w in text for w in one_of), f"{label} ({policy}): deveria citar {one_of}: {found}")
            for word in never:
                self.assertNotIn(word, text, f"{label} ({policy}): '{word}' não está em falta")
        self.configure(OFF)
        self.assertEqual(self.issues(sid), [], f"{label} (off): nada deveria ser cobrado")

    def assert_table_error(self, label, tier, security, rows, *words):
        """Defeito da tabela: ERROR numa mensagem com todas as palavras, em qualquer política ligada e status."""
        for status in ("proposed", "in-progress"):
            sid = self.put(tier, security, table(*rows), status)
            for policy, block in POLICIES.items():
                with self.subTest(label, tier=tier, status=status, policy=policy):
                    self.configure(block)
                    found = self.issues(sid)
                    self.assertTrue(any(level == "ERROR" and all(w in msg for w in words) for level, msg in found),
                                    f"deveria haver um ERROR que cita {' e '.join(words)}; saída: {found}")


# ---------------------------------------------------------------- UT

class DeclarationTest(AbuseTest):
    def test_declared_triggers_with_tested_cases_pass(self):
        """SPEC-0132:UT-01 — dois gatilhos, um caso testado para cada: sem erro; sem os casos, a mesma spec é cobrada."""
        body = table(case("AB-01", "acesso"), case("AB-02", "dinheiro"))
        example = "```text\n### 6.2 Casos de Abuso\n| Caso | Gatilho | Testes |\n| AB-01 | upload | IT-09 |\n```"
        for tier in TIERS:
            with self.subTest(tier=tier):
                self.assert_clean(self.put(tier, "[acesso, dinheiro]", body), "spec completa")
                self.assert_clean(self.put(tier, "[acesso, dinheiro]", body, before=example),
                                  "o exemplo num bloco de código não é a seção")
                self.assert_charged(self.put(tier, "[acesso, dinheiro]", before=example), "sem os casos",
                                    "acesso", "dinheiro")
        self.put("full", "[acesso, dinheiro]", body)
        self.configure(POLICIES["fail"])
        out = self.p.validate(_BASE["full"][0])
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_missing_declaration_is_charged(self):
        """SPEC-0132:UT-02 — spec `proposed` sem `security`: erro com `fail`, aviso com `warn`; épico não é cobrado."""
        for tier in TIERS:
            for label, value in (("sem a chave security", None), ("security vazio", ""), ("lista vazia", "[]")):
                with self.subTest(label, tier=tier):
                    self.assert_charged(self.put(tier, value), label, "security")
        with self.subTest("épico"):
            sid = self.put("epic")
            self.configure(OFF)
            expected = self.issues(sid)
            for policy, block in POLICIES.items():
                self.configure(block)
                self.assertEqual(self.issues(sid), expected, f"épico sem security ({policy}): nada a cobrar")

    def test_trigger_without_case_is_named(self):
        """SPEC-0132:UT-03 — a cobrança diz qual gatilho está sem caso, e só ele."""
        for tier in TIERS:
            with self.subTest(tier=tier):
                sid = self.put(tier, "[acesso, dinheiro]", table(case("AB-01", "acesso")))
                self.assert_charged(sid, "dinheiro sem caso", "dinheiro", never=["acesso"])
                self.assert_charged(self.put(tier, "[upload, ia]"), "sem a seção", "upload", "ia")
                sid = self.put(tier, "[acesso, dinhero]", table(case("AB-01", "acesso")))
                self.assert_charged(sid, "gatilho escrito errado no frontmatter", "dinhero")

    def test_none_needs_a_reason(self):
        """SPEC-0132:UT-04 — `security: none` passa com "N/A — motivo" na seção; sem o motivo, é cobrado."""
        for tier in TIERS:
            with self.subTest(tier=tier):
                self.assert_clean(self.put(tier, "none", "N/A — só muda o texto da página de ajuda"), "none com motivo")
            for label, body in (("sem a seção", None), ("só N/A", "N/A"), ("N/A com traço e nada depois", "N/A — "),
                                ("motivo só no comentário do modelo", "<!-- N/A — motivo por extenso -->")):
                with self.subTest(label, tier=tier):
                    self.assert_charged(self.put(tier, "none", body), label, one_of=SECTION_WORDS)


class TableTest(AbuseTest):
    def test_case_without_planned_test_is_an_error(self):
        """SPEC-0132:UT-05 — caso sem teste ou com teste fora do plano: erro com o ID do caso, em `full` e `lite`."""
        good = case("AB-01", "acesso")
        for tier in TIERS:
            for label, tests, words in (("coluna vazia", "", ["AB-02"]), ("traço", "—", ["AB-02"]),
                                        ("fora do plano", "IT-09", ["AB-02", "IT-09"]),
                                        ("um dos dois fora do plano", "UT-01, IT-09", ["AB-02", "IT-09"])):
                self.assert_table_error(label, tier, "[acesso]", [good, case("AB-02", "acesso", tests)], *words)

    def test_malformed_row_is_an_error(self):
        """SPEC-0132:UT-06 — ID repetido, fora de AB-NN ou gatilho desconhecido: erro que diz a linha."""
        good = case("AB-01", "acesso")
        for tier in TIERS:
            for label, row, words in (("ID repetido", case("AB-01", "acesso"), ["AB-01"]),
                                      ("ID com um dígito", case("AB-2", "acesso"), ["AB-2"]),
                                      ("ID com outro prefixo", case("CASO-02", "acesso"), ["CASO-02"]),
                                      ("gatilho desconhecido", case("AB-02", "dinhero"), ["AB-02", "dinhero"])):
                self.assert_table_error(label, tier, "[acesso]", [good, row], *words)


class ConfigTest(AbuseTest):
    def settings(self, extra="", waived="", cases="fail"):
        block = f"security:\n  cases: {cases}\n"
        block += f"  extra:\n    {extra}\n" if extra else ""
        self.configure(block + (f"  waived:\n    {waived}\n" if waived else ""))

    def test_extra_and_waived_triggers(self):
        """SPEC-0132:UT-07 — o gatilho de `extra` vale como os outros; o de `waived` não é cobrado."""
        agenda, waiver = 'agenda: "reserva de horário"', 'dinheiro: "o produto não recebe pagamento"'
        for tier in TIERS:
            with self.subTest("gatilho próprio com caso", tier=tier):
                sid = self.put(tier, "[agenda]", table(case("AB-01", "agenda")))
                self.settings(extra=agenda)
                self.assertEqual(self.issues(sid), [], "gatilho de security.extra deveria ser aceito")
                self.settings()
                self.assertTrue([m for lv, m in self.issues(sid) if lv == "ERROR" and "agenda" in m],
                                "sem security.extra, o mesmo gatilho é desconhecido")
            with self.subTest("gatilho próprio sem caso", tier=tier):
                sid = self.put(tier, "[agenda]")
                self.settings(extra=agenda)
                self.assertTrue([m for lv, m in self.issues(sid) if lv == "ERROR" and "agenda" in m],
                                "gatilho de security.extra declarado sem caso deveria ser cobrado")
            with self.subTest("gatilho dispensado", tier=tier):
                self.settings(waived=waiver)
                rows = [case("AB-01", "acesso")]
                self.assertEqual(self.issues(self.put(tier, "[acesso, dinheiro]", table(*rows))), [],
                                 "gatilho dispensado não deveria ser cobrado")
                rows.append(case("AB-02", "dinheiro"))
                self.assertEqual(self.issues(self.put(tier, "[acesso, dinheiro]", table(*rows))), [],
                                 "dispensado continua conhecido: um caso dele é aceito")
                errors = [m for lv, m in self.issues(self.put(tier, "[acesso, dinheiro]")) if lv == "ERROR"]
                self.assertTrue([m for m in errors if "acesso" in m], "a dispensa de um gatilho não vale para os outros")

    def test_without_the_key_warns_and_off_is_silent(self):
        """SPEC-0132:UT-08 — a mesma spec incompleta: aviso e saída 0 sem a chave; nada com `off`; erro com `fail`."""
        sid = self.put("full", "[acesso, dinheiro]", table(case("AB-01", "acesso")))
        for label, block, code, prefix in (("sem a chave", "", 0, "WARN"),
                                           ("security sem cases", "security:\n  extra: {}\n", 0, "WARN"),
                                           ("off", OFF, 0, None), ("fail", POLICIES["fail"], 1, "ERROR")):
            with self.subTest(label):
                self.configure(block)
                out = self.p.validate(sid)
                charged = [line for line in out.stdout.splitlines() if "dinheiro" in line]
                self.assertEqual(out.returncode, code, out.stdout + out.stderr)
                self.assertEqual([line.split()[0] for line in charged], [prefix] if prefix else [], out.stdout)

    def test_approved_specs_keep_the_same_output(self):
        """SPEC-0132:UT-09 — (guarda) de `approved` em diante, a falta não é cobrada: saída igual à de antes da mudança."""
        quoted = f"```text\n### Casos de Abuso\n{table(case('AB-1', 'dinhero', ''))}\n```"
        for tier in TIERS:
            for status in ("approved", "in-progress", "implemented"):
                with self.subTest(tier=tier, status=status):
                    sid = self.put(tier, status=status)
                    self.configure(POLICIES["fail"])
                    out = self.p.validate(sid)
                    self.assertEqual((out.returncode, out.stdout.strip(), out.stderr),
                                     (0, f"G0 [{sid}]: PASS — 0 erro(s), 0 aviso(s)", ""))
            with self.subTest("declaração incompleta", tier=tier):
                self.assert_clean(self.put(tier, "[dinheiro]", status="approved"), "gatilho sem caso")
                self.assert_clean(self.put(tier, "none", status="approved"), "none sem motivo")
        with self.subTest("formato citado num bloco de código"):
            self.assert_clean(self.put("lite", status="approved", before=quoted), "exemplo não é a tabela da spec")
        with self.subTest("projeto inteiro"):
            for tier in TIERS:
                self.put(tier, status="in-progress")
            self.configure()
            before = self.p.validate().stdout
            self.configure(POLICIES["fail"])
            self.assertEqual(self.p.validate().stdout, before, "a chave não muda a saída de specs já aprovadas")

    def test_invalid_settings_name_the_key(self):
        """SPEC-0132:UT-10 — `cases` fora do aceito ou dispensa sem motivo: o validate reprova e diz a chave."""
        for label, block, key in (("cases fora do aceito", "security:\n  cases: sim\n", "security.cases"),
                                  ("cases em lista", "security:\n  cases: [fail]\n", "security.cases"),
                                  ("security sem mapa", "security: fail\n", "security"),
                                  ("dispensa sem motivo", 'security:\n  waived:\n    upload: ""\n', "security.waived"),
                                  ("dispensa em lista", "security:\n  waived: [upload]\n", "security.waived")):
            with self.subTest(label):
                self.configure(block)
                out = self.p.validate()
                self.assertEqual(out.returncode, 1, f"{block}deveria reprovar\n{out.stdout}{out.stderr}")
                self.assertTrue([line for line in out.stdout.splitlines() if line.startswith("ERROR") and key in line],
                                f"o erro deveria dizer a chave {key}\n{out.stdout}")
        for policy in ("fail", "warn", "off"):
            with self.subTest("valores vazios do modelo", policy=policy):
                self.configure(f"security:\n  cases: {policy}\n  extra: {{}}\n  waived: {{}}\n")
                out = self.p.validate()
                self.assertEqual((out.returncode, "security" in out.stdout), (0, False), out.stdout + out.stderr)


class CatalogTest(AbuseTest):
    def script_triggers(self) -> set:
        """A menor coleção de módulo do script com todos os gatilhos do contrato (o nome dela não importa)."""
        found = []
        for value in vars(sg).values():
            names = value if isinstance(value, (tuple, list, set, frozenset, dict)) else ()
            if all(isinstance(name, str) for name in names) and TRIGGERS <= set(names):
                found.append(set(names))
        self.assertTrue(found, f"o spec_graph.py deveria ter uma coleção de módulo com os gatilhos {sorted(TRIGGERS)}")
        return min(found, key=len)

    def catalog(self) -> dict:
        """gatilho → {caso: (requisito, teste)}, pela convenção do topo do arquivo."""
        self.assertTrue(CATALOG.is_file(), "falta o catálogo references/security.md")
        sections = {}
        for heading, content in sg.parse_sections(CATALOG.read_text(encoding="utf-8")):
            cases = {}
            for header, rows in sg.parse_tables(content):
                names = [re.fullmatch(r"`([a-z0-9]+(?:-[a-z0-9]+)*)`", row[0]) for row in rows]
                if not any(names):
                    continue  # outra tabela da seção
                cols = [sg.norm(c) for c in header]
                req = next((i for i, c in enumerate(cols) if c == "requisito"), None)
                test = next((i for i, c in enumerate(cols) if c.startswith("teste")), None)
                self.assertNotIn(None, (req, test), f"'{heading}': a tabela de casos precisa de Requisito e Teste")
                for name, row in zip(names, rows):
                    self.assertIsNotNone(name, f"'{heading}': o nome do caso vai entre crases: {row[0]}")
                    self.assertNotIn(name.group(1), cases, f"'{heading}': caso repetido")
                    self.assertEqual(len(row), len(header), f"'{heading}': linha fora da tabela: {row}")
                    cases[name.group(1)] = (row[req], row[test])
            for trigger in re.findall(r"`([^`]+)`", heading):
                self.assertNotIn(trigger, sections, f"gatilho '{trigger}' em duas seções")
                sections[trigger] = cases
        return sections

    def test_catalog_covers_every_trigger_and_the_source_list(self):
        """SPEC-0132:UT-11 — todo gatilho do script tem seção com caso, e os itens da lista de origem estão lá."""
        catalog, script = self.catalog(), self.script_triggers()
        with self.subTest("gatilhos do script e do catálogo"):
            self.assertEqual(set(catalog), script, "o catálogo e o script deveriam ter os mesmos gatilhos")
        for trigger in sorted(script):
            with self.subTest(trigger=trigger):
                cases = catalog.get(trigger, {})
                self.assertTrue(cases, "a seção deveria ter ao menos um caso")
                self.assertLessEqual(NAMED_CASES.get(trigger, set()), set(cases), "faltam casos da lista de origem")
                for name, (requirement, test) in cases.items():
                    self.assertTrue(requirement and test, f"{name}: Requisito e Teste não podem ficar vazios")
                    unversioned = re.sub(r"v\d+(?:\.\d+)+-[A-Z]?\d+(?:\.\d+)*", "", requirement)
                    self.assertNotRegex(unversioned, r"\d+\.\d+\.\d+", f"{name}: cite o ID com a versão (ADR-0030)")
                self.assert_clean(self.put("full", f"[{trigger}]", table(case("AB-01", trigger))),
                                  "gatilho do catálogo deveria ser aceito na spec", ["fail"])
        with self.subTest("requisito citado por versão"):
            self.assertRegex(CATALOG.read_text(encoding="utf-8"), r"\bv5\.0\.0-\d+\.\d+\.\d+\b")


# ---------------------------------------------------------------- IT

class NewSpecTest(AbuseTest):
    def set_rows(self, sid, *rows):
        """Troca só as linhas da tabela que o modelo trouxe; título, cabeçalho e comentários ficam como nasceram."""
        path = self.p.path(sid)
        lines = path.read_text(encoding="utf-8").split("\n")
        start, end = abuse_section("\n".join(lines))
        first = next(i for i in range(start, end) if re.fullmatch(r"\|(?:\s*:?-+:?\s*\|)+", lines[i].strip())) + 1
        last = next(i for i in range(first, end + 1) if i == end or not lines[i].startswith("|"))
        path.write_text("\n".join([*lines[:first], *rows, *lines[last:]]), encoding="utf-8")

    def test_new_spec_is_blocked_until_the_cases_have_tests(self):
        """SPEC-0132:IT-01 — com o modelo de config, `new` traz a seção; o G0 reprova até os casos terem teste."""
        (self.root / "docs/specs/sdd-config.yml").write_text(CONFIG_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
        for tier in TIERS:
            with self.subTest(tier=tier):
                sid = self.p.new(tier, f"Nova {tier}")
                doc = sg.Doc(self.p.path(sid), self.p.path(sid).read_text(encoding="utf-8"))
                self.assertIn("security", doc.meta, f"template-{tier}.md deveria trazer `security` no frontmatter")
                section = sg.find_sub(sg.parse_subsections(doc.section(PARENT_SECTION[tier])), "Casos de Abuso")
                self.assertIsNotNone(section, f"`new` deveria criar a seção Casos de Abuso em {PARENT_SECTION[tier]}")
                self.assertIn(COLUMNS, [header for header, _ in sg.parse_tables(section)], "colunas fora do contrato")

                self.p.fill(sid, touches="[src/a/**]", security="[acesso, dinheiro]")
                self.set_rows(sid, case("AB-01", "acesso", ""))
                out = self.p.validate(sid)
                self.assertEqual(out.returncode, 1, f"caso sem teste e gatilho sem caso deveriam reprovar\n{out.stdout}")
                for word in ("AB-01", "dinheiro"):
                    self.assertTrue([line for line in out.stdout.splitlines() if line.startswith("ERROR") and word in line],
                                    f"deveria haver um ERROR que cita {word}\n{out.stdout}")

                self.set_rows(sid, case("AB-01", "acesso"), case("AB-02", "dinheiro"))
                out = self.p.validate(sid)
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_config_template_starts_with_fail(self):
        """SPEC-0132:IT-01 — projeto novo nasce com `security.cases: fail`, sem gatilho próprio nem dispensa."""
        config = sg.parse_yaml_subset(CONFIG_TEMPLATE.read_text(encoding="utf-8")).get("security")
        self.assertIsInstance(config, dict, "sdd-config.template.yml deveria trazer o mapa `security`")
        self.assertEqual({k: v or "{}" for k, v in config.items()}, {"cases": "fail", "extra": "{}", "waived": "{}"})


if __name__ == "__main__":
    unittest.main()
