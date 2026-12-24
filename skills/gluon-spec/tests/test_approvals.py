"""Aprovação em lote e à distância (SPEC-0128): `brief`, `approve`, a impressão digital do contrato e a espera no mandato.

Run: python3 -m unittest discover -s skills/gluon-spec/tests -p test_approvals.py

O projeto, o relógio (`self.clock`, no lugar de `spec_graph.now()`) e os ajudantes do mandato são os do test_mandate.py:
seis specs aprovadas à mão, sem `approved_contract`, das quais a SPEC-0004 é um épico com as filhas 0005 e 0006. Aqui,
`wait` devolve uma spec à espera do H1 (proposta, com G0 PASS) e `draft` a devolve a rascunho (proposta, sem G0).

O que o contrato não fixa e os testes combinam:
- o G0 de um épico, que não tem Registro de Gates, é o `validate` sem erros; com G0 PASS na tabela e erro no `validate`
  (uma questão reaberta, por exemplo), a spec também não é aprovada;
- spec repetida no mesmo lote é recusada, e aprovar uma emenda não muda o status da spec;
- só as specs do escopo do mandato contam como espera, e `check_approvals` e `write_spec` têm as chaves de um `continue`.
"""
import datetime as dt
import json
import os
import re
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_mandate
from test_mandate import (
    AS_ROOT,
    CONTINUE_KEYS,
    DEFAULT_SOURCES,
    HOUR,
    NOW,
    SECOND,
    MandateTest,
    PrivateProject,
    files,
    git,
    meta,
    ready,
    seen,
)
from test_properties import Repo, process
from test_security_scans import pass_until
from test_spec_graph import SKILL, sg

LINK = "https://github.com/acme/loja/pull/12#issuecomment-345"
APPROVERS = "approvers: [ana=github:ana-souza, bruno=github:bruno-lima]\n"
MINUTE = dt.timedelta(minutes=1)
SHA256_RE = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
FULL, EPIC = "SPEC-0001", "SPEC-0004"
LITE = "SPEC-0007"  # criada por `lite()`

# Trocas que mudam o que a pessoa aprovou: {tier: {o que muda: (de, para)}}.
CONTRACT_EDITS = {
    "full": {
        "o bloco do contrato": ("Especificação no formato idiomático", "Outra especificação, no formato idiomático"),
        "o recuo no bloco do contrato": ("\nEspecificação no formato", "\n    Especificação no formato"),
        "o Mapa de Comportamentos": ("| entrada inválida |", "| entrada vazia |"),
        "um caso de abuso": ("ex: 404 para B, sem nenhum dado", "ex: 200 para B"),
        "um teste do plano": ("Dado contexto inválido, quando ação", "Dado contexto inválido, quando nada"),
        "um teste a mais no plano": ("- **UT-02** — ", "- **UT-03** — Dado outro contexto.\n- **UT-02** — "),
    },
    "lite": {
        "a Mudança Proposta": ("O que muda e o que explicitamente NÃO muda.", "Muda tudo."),
        "o Plano de Testes": ("- **UT-01** — teste de regressão", "- **UT-01** — teste qualquer"),
    },
    "epic": {
        "o Escopo": ("- O que o épico entrega", "- O que o épico entrega, e mais um tanto"),
        "um critério de aceite": ("- [ ] critério", "- [ ] outro critério"),
    },
}

# "Aprovado por" que não é a aprovação de uma pessoa.
NOT_APPROVED = ("", "  ", "—", "pendente", "Pendente", "decidido pelo Architect", "DECIDIDO PELO ARCHITECT",
                "decidido pelo Architect no modo autônomo, para a ana conferir")

# "Aprovado por" que cita alguém de `approvers` (ana e bruno) sem ser a aprovação dessa pessoa: só vale o formato positivo.
NOT_BY_AN_APPROVER = ("recusada pela ana, 2026-03-10", "ana reprovou", "ana não aprovou", "ana, 2026-03-10 (recusou)", "perguntar à ana",
                      "a conferir com a ana", "falta a ana", "decisão do Architect, para a ana conferir", "Ana Paula Lima, 2026-03-10",
                      "ana, rejeitada", "ana, 2026-03-10 (cancelada)", "ana (aguardando)", "an\u200ba, 2026-03-10",
                      "ana\u200b, 2026-03-10", "ana, 2026-03-10\u200b")
# Sem `approvers`, qualquer nome vale, mas é preciso haver um.
NOT_A_PERSON = ("não aprovado", "não", "nenhum", "TBD", "a definir", "Architect", "decidido pelo arquiteto", "agente", "2026-03-10",
                "ana\u200b, 2026-03-10")
# Nomes de verdade que contêm uma palavra que não vale como aprovação ("sim", "ok", "cancel").
TRICKY_NAMES = ("kassim", "Minseok", "Ana Cassim", "Pierre Cancelier")
TRICKY_APPROVERS = f"approvers: [{', '.join(f'{name}=github:pessoa-{n}' for n, name in enumerate(TRICKY_NAMES))}]\n"
TRICKY_LINK = "https://github.com/acme/cancelamentos/pull/12#issuecomment-345"
APPROVED_CELLS = ("ana", "ana, 2026-03-10", "2026-03-10, bruno", "ana (2026-03-10, no chat)", "ana — 2026-03-10", "ana 2026-03-10",
                  "ana, 2026-03-10 (piloto automático com o recomendado)")

BAD_APPROVERS = {
    "sem o sinal de igual": "approvers: [ana]\n",
    "uma boa e uma sem o login": "approvers: [ana=github:ana-souza, bruno]\n",
    "sem nome": "approvers: [=github:ana-souza]\n",
    "sem login": "approvers: [ana=github:]\n",
    "sem plataforma": "approvers: [ana=ana-souza]\n",
    "texto no lugar da lista": "approvers: sim\n",
    "mapa no lugar da lista": "approvers:\n  ana: github:ana-souza\n",
    "sem espaço depois dos dois-pontos": "approvers:[ana=github:ana-souza]\n",
    "chave entre aspas": '"approvers": [ana=github:ana-souza]\n',
    "com recuo": "  approvers: [ana=github:ana-souza]\n",
    "repetida": "approvers: [ana=github:ana-souza]\napprovers: [bruno=github:bruno-lima]\n",
}

BAD_MINUTES = ("0", "-5", "1.5", "trinta", "30m", "[30]", "true")


def setUpModule():
    test_mandate.setUpModule()


def tearDownModule():
    test_mandate.tearDownModule()


# ---------------------------------------------------------------- apoio

def change(p: Repo, sid: str, function):
    """Reescreve a spec com `function(texto)`, que precisa mudar alguma coisa."""
    path = p.path(sid)
    text = path.read_text(encoding="utf-8")
    changed = function(text)
    assert changed != text, f"preparo do teste: nada mudou em {sid}"
    path.write_text(changed, encoding="utf-8")


def front(p: Repo, sid: str) -> dict:
    return meta(p.path(sid).read_text(encoding="utf-8"))


def body(p: Repo, sid: str) -> str:
    return sg.split_frontmatter(p.path(sid).read_text(encoding="utf-8"))[1]


def put_g0(p: Repo, sid: str, status: str):
    change(p, sid, lambda text: re.sub(r"(?m)^\| (G0 [^|]*)\|.*$", rf"| \1| {status} | preparado pelo teste | 2026-01-01 |", text))


def write_visible(p: Repo, sid: str, overview: str, contract: str):
    """Troca a Visão Geral e o bloco de código do contrato de uma spec full."""
    change(p, sid, lambda text: text.replace(
        "Descrição curta da funcionalidade e do seu impacto no sistema e no usuário.", overview, 1))
    change(p, sid, lambda text: re.sub(r"(?s)(\n```text\n).*?(\n```\n)", lambda m: m.group(1) + contract + m.group(2), text, count=1))


class ApprovalTest(MandateTest):
    def cli(self, p, *args):
        """Roda a CLI; comando ou opção que não existe e traceback reprovam o teste com essa explicação."""
        try:
            out = p.run(*args)
        except Exception as error:  # noqa: BLE001 — a pessoa veria um traceback, seja qual for a exceção
            self.fail(f"`{' '.join(args)}` terminou com traceback, e não com uma mensagem: {error!r}")
        missing = re.search(r"invalid choice: '(?:brief|approve)'|unrecognized arguments: --approvals-checked", out.stderr)
        self.assertIsNone(missing, f"ainda não existe em spec_graph.py: {missing and missing.group()}")
        self.assertNotIn("Traceback", out.stderr, seen(out))
        return out

    def approve(self, *ids, p=None, by="ana", via="chat"):
        """`approve` com as opções do teste; um `None` tira a opção."""
        options = [f"--{name}={value}" for name, value in (("by", by), ("via", via)) if value is not None]
        return self.cli(p or self.p, "approve", *ids, *options)

    def approved(self, *ids, p=None, **options):
        out = self.approve(*ids, p=p, **options)
        self.assertEqual(out.returncode, 0, f"um `approve` válido sai com 0{seen(out)}")
        return out

    def wait(self, *ids, p=None):
        """As specs voltam a esperar o H1: propostas, com G0 PASS."""
        for sid in ids:
            (p or self.p).set(sid, status="proposed", approved_by="", approved_at="")

    def draft(self, *ids):
        self.wait(*ids)
        for sid in ids:
            pass_until(self.p.path(sid), "G0")

    def lite(self) -> str:
        """Uma spec lite que espera o H1."""
        sid = self.p.new("lite", "Total errado")
        self.assertEqual(sid, LITE, "preparo do teste")
        ready(self.p, sid)
        self.wait(sid)
        return sid

    def amend(self, sid: str, by: str, p=None, version="2"):
        """Mais uma linha em Emendas, que é a última seção dos três modelos."""
        change(p or self.p, sid, lambda text: f"{text.rstrip()}\n| {version} | 2026-03-10 | muda | motivo | nenhuma | {by} |\n")

    def errors(self, p=None) -> list:
        return [line for line in self.cli(p or self.p, "validate").stdout.splitlines() if line.startswith("ERROR")]

    def assert_reproved(self, sid: str, msg="", p=None):
        """O `validate` do projeto reprova só esta spec e fala do contrato aprovado."""
        errors = self.errors(p)
        self.assertTrue(errors, f"{msg}: o `validate` acusa a mudança depois do H1")
        for line in errors:
            self.assertIn(sid, line, f"{msg}: o achado é só da spec que mudou\n{errors}")
            self.assertRegex(line, r"(?i)contrato|emenda|approved_contract", msg)
        self.assertEqual(self.cli(p or self.p, "validate").returncode, 1, msg)

    def assert_valid(self, msg="", p=None):
        self.assertEqual(self.errors(p), [], msg)

    # ------------------------------------------------------------ o mandato

    def checked(self, p=None) -> dict:
        """`mandate next --approvals-checked --json`, com o código de saída conferido contra a ação."""
        out = self.cli(p or self.p, "mandate", "next", "--approvals-checked", "--json")
        try:
            data = json.loads(out.stdout)
        except ValueError:
            self.fail(f"o stdout tem que ser só o JSON{seen(out)}")
        self.assertEqual(out.returncode, 0 if data["action"] == "continue" else 3, seen(out))
        return data

    def assert_checks(self, *ids, p=None, msg="") -> dict:
        data = self.next(p)
        self.assertEqual((data["action"], data.get("kind")), ("continue", "check_approvals"), f"{msg}\n{data}")
        for sid in ids:
            self.assertIn(sid, data["step"], f"{msg}: o passo diz quais specs esperam\n{data}")
        return data

    def assert_writes(self, sid: str, data: dict, msg="") -> dict:
        self.assertEqual((data["action"], data.get("kind"), data.get("spec")), ("continue", "write_spec", sid), f"{msg}\n{data}")
        return data

    def assert_no_work(self, data: dict, *waiting, msg="") -> dict:
        self.assertEqual((data["action"], data.get("reason")), ("stop", "no_work"), f"{msg}\n{data}")
        for sid in waiting:
            self.assertIn(sid, data["detail"], f"{msg}: `detail` diz quais specs esperam o H1\n{data}")
        return data


# ---------------------------------------------------------------- UT-01: brief

class BriefTest(ApprovalTest):
    def brief(self, *ids) -> str:
        out = self.cli(self.p, "brief", *ids)
        self.assertEqual(out.returncode, 0, seen(out))
        return out.stdout

    def blocks(self, text: str, *ids) -> dict:
        """{spec: as linhas do bloco dela}; cada bloco começa na primeira linha que cita a spec."""
        lines = text.splitlines()
        starts = {}
        for sid in ids:
            found = [i for i, line in enumerate(lines) if sid in line]
            self.assertTrue(found, f"{sid} tem um bloco no resumo\n{text}")
            starts[sid] = found[0]
        ends = [*sorted(starts.values()), len(lines)]
        return {sid: lines[start:ends[ends.index(start) + 1]] for sid, start in starts.items()}

    def test_only_specs_that_wait_for_the_person(self):
        """SPEC-0128:UT-01 — três blocos, só das propostas com G0 PASS; rascunho, G0 FAIL e aprovada ficam de fora."""
        self.wait("SPEC-0001", "SPEC-0003")
        sid = self.lite()
        self.draft("SPEC-0002")
        self.wait("SPEC-0005")
        put_g0(self.p, "SPEC-0005", "FAIL")
        text = self.brief()
        blocks = self.blocks(text, "SPEC-0001", "SPEC-0003", sid)
        for spec, title in (("SPEC-0001", "Carrinho"), ("SPEC-0003", "Cupom"), (sid, "Total errado")):
            self.assertIn(title, "\n".join(blocks[spec]))
        for out in ("SPEC-0002", "SPEC-0004", "SPEC-0005", "SPEC-0006", "Frete", "Vitrine"):
            self.assertNotIn(out, text)

    def test_an_epic_that_waits_is_shown(self):
        """SPEC-0128:UT-01 — o épico não tem gates: com o `validate` limpo, ele também espera o H1."""
        self.wait(EPIC)
        self.p.edit(EPIC, "- risco — mitigação | N/A", "- a vitrine atrasar — entregar por onda")
        block = "\n".join(self.blocks(self.brief(), EPIC)[EPIC])
        self.assertIn("Loja", block)
        self.assertIn("a vitrine atrasar", block, "os riscos do épico estão no resumo")
        self.p.edit(EPIC, "- O que o épico entrega", "- {{O que o épico entrega}}")
        self.assertNotIn("Loja", self.brief(), "com marcador por preencher, o épico não passou do G0")

    def test_each_block_has_what_the_person_decides_on(self):
        """SPEC-0128:UT-01 — título, o que muda, contrato em até 5 linhas, nº de testes, riscos e ADRs novos."""
        for title in ("Usar fila", "Usar cache"):
            self.assertEqual(self.p.run("new-adr", "--title", title).returncode, 0, "preparo do teste")
        self.p.set("ADR-0002", status="accepted")
        self.p.set("SPEC-0001", adrs="[ADR-0001, ADR-0002]")
        self.wait("SPEC-0001")
        contract = [f"rota-{number:02d} do contrato" for number in range(12)]
        write_visible(self.p, "SPEC-0001", "O carrinho passa a somar o frete.", "\n".join(contract))
        sid = self.lite()
        self.p.edit(sid, "O que muda e o que explicitamente NÃO muda.", "O total passa a arredondar para cima.")
        blocks = {spec: "\n".join(lines) for spec, lines in self.blocks(self.brief(), "SPEC-0001", sid).items()}
        full = blocks["SPEC-0001"]
        self.assertIn("O carrinho passa a somar o frete.", full)
        shown = [line for line in contract if line in full]
        self.assertTrue(1 <= len(shown) <= 5, f"de 1 a 5 linhas do contrato: {shown}")
        self.assertEqual(shown, contract[:len(shown)], "as primeiras linhas, na ordem")
        self.assertRegex(full, r"(?im)^.*teste.*\b4\b|^.*\b4\b.*teste", "UT-01, UT-02, IT-01 e E2E-01")
        self.assertIn("ADR-0001", full, "o ADR ainda proposto entra na mesma aprovação")
        self.assertNotIn("ADR-0002", full, "o ADR já aceito não é novo")
        self.assertRegex(full, r"(?i)\brisco")
        self.assertIn("O total passa a arredondar para cima.", blocks[sid])

    def test_the_blocks_are_short(self):
        """SPEC-0128:UT-01 — texto enorme na spec não vira um resumo enorme: a pessoa lê no celular."""
        self.wait("SPEC-0001", "SPEC-0002")
        long = "palavra " * 2000
        write_visible(self.p, "SPEC-0001", "\n".join([long] * 5), "\n".join([long] * 30))
        block = self.blocks(self.brief(), "SPEC-0001", "SPEC-0002")["SPEC-0001"]
        self.assertLessEqual(len(block), 20, "\n".join(line[:80] for line in block))
        self.assertLessEqual(len("\n".join(block)), 4000)

    def test_only_the_specs_asked_for(self):
        """SPEC-0128:UT-01 — com IDs, só o bloco delas; a que não existe sai com 2; a que não espera o H1 é dita como tal."""
        self.wait("SPEC-0001", "SPEC-0002", "SPEC-0003")
        text = self.brief("SPEC-0003", "SPEC-0001")
        self.blocks(text, "SPEC-0001", "SPEC-0003")
        self.assertNotIn("SPEC-0002", text)
        out = self.cli(self.p, "brief", "SPEC-0001", "SPEC-9999")
        self.assertEqual(out.returncode, 2, seen(out))
        self.assertIn("SPEC-9999", out.stderr)
        write_visible(self.p, "SPEC-0005", "Resumo da vitrine.", "contrato da vitrine")
        out = self.cli(self.p, "brief", "SPEC-0005")
        self.assertIn("SPEC-0005", out.stdout + out.stderr, "a pessoa fica sabendo por que não há resumo")
        self.assertNotIn("contrato da vitrine", out.stdout, "não se pede aprovação de spec já aprovada")

    def test_with_nothing_to_approve_it_says_so(self):
        """SPEC-0128:UT-01 — sem spec à espera, sai com 0 e diz que não há; e o comando só lê."""
        self.assertTrue(self.brief().strip())
        self.wait("SPEC-0001")
        before = files(self.p.root)
        self.brief()
        self.assertEqual(files(self.p.root), before)

    def test_a_spec_that_approve_would_refuse_is_not_shown_as_ready(self):
        """SPEC-0128:UT-01 — com G0 PASS na tabela, mas recusada pelo `approve`: sem resumo, e o motivo aparece."""
        cases = {
            "impedimento aberto": (lambda: self.impede("SPEC-0001"), "IMP-01"),
            "touches vazio": (lambda: self.p.set("SPEC-0001", touches="[]"), "touches"),
        }
        for label, (prepare, reason) in cases.items():
            for ids in ((), ("SPEC-0001",)):
                with self.subTest(label, ids=ids):
                    self.p = self.project()
                    self.wait("SPEC-0001", "SPEC-0002")
                    write_visible(self.p, "SPEC-0001", "Resumo do carrinho.", "contrato do carrinho")
                    prepare()
                    self.assertEqual(self.approve("SPEC-0001").returncode, 2, "preparo do teste")
                    text = self.brief(*ids)
                    self.assertNotIn("contrato do carrinho", text)
                    lines = [line for line in text.splitlines() if "SPEC-0001" in line]
                    self.assertTrue(lines, f"a pessoa fica sabendo que ela não está pronta\n{text}")
                    self.assertIn(reason, "\n".join(lines), "e por quê")
                    self.assertEqual("SPEC-0002" in text, not ids, "as outras continuam no resumo")

    def test_a_damaged_spec_is_not_shown_as_ready(self):
        """SPEC-0128:UT-01 — (guarda) conflito de merge ou campo da aprovação repetido: sem resumo, com o motivo."""
        for label, old, new, reason in (
                ("conflito", "**Design:**", "<<<<<<< HEAD\n=======\n>>>>>>> outra\n**Design:**", "(?i)conflito"),
                ("campo repetido", "status: proposed\n", "status: approved\nstatus: proposed\n", "(?i)repetid")):
            with self.subTest(label):
                self.p = self.project()
                self.wait("SPEC-0001")
                write_visible(self.p, "SPEC-0001", "Resumo do carrinho.", "contrato do carrinho")
                self.p.edit("SPEC-0001", old, new)
                self.assertNotIn("contrato do carrinho", self.brief())
                text = self.brief("SPEC-0001")
                self.assertNotIn("contrato do carrinho", text)
                self.assertRegex(text, reason)

    def test_the_summary_says_when_lines_were_left_out(self):
        """SPEC-0128:UT-01 — (guarda) contrato com mais de 5 linhas: o resumo avisa que há mais; com menos, não avisa."""
        self.wait("SPEC-0001", "SPEC-0002")
        write_visible(self.p, "SPEC-0001", "Muda.", "\n".join(f"rota {chr(97 + number)}" for number in range(12)))
        write_visible(self.p, "SPEC-0002", "Muda.", "rota única")
        blocks = self.blocks(self.brief(), "SPEC-0001", "SPEC-0002")
        notice = r"(?i)\d+ de \d+|\d+ linhas|mais \d+"
        self.assertRegex("\n".join(blocks["SPEC-0001"]), notice)
        self.assertNotRegex("\n".join(blocks["SPEC-0002"]), notice)

    def test_the_text_of_a_spec_never_looks_like_the_summary(self):
        """SPEC-0128:UT-01 — título, visão e contrato não imitam o bloco de outra spec nem outro campo, nem saem com controle."""
        self.wait("SPEC-0001")
        lines = self.blocks(self.brief(), "SPEC-0001")["SPEC-0001"]
        header = lines[0].replace("SPEC-0001", "SPEC-0003").replace("Carrinho", "Cupom")
        tests = next(line for line in lines if re.search("teste", line, re.IGNORECASE) and re.search(r"\b4\b", line))
        fakes = [header, header.strip(), re.sub(r"\b4\b", "99", tests), re.sub(r"\b4\b", "99", tests).strip()]
        for label, before in (("linha própria", "\n"), ("retorno de carro", "x\r"), ("separador do Unicode", "x\u2028"),
                              ("quebra de linha do Latin-1", "x\x85"), ("cores do terminal", "x\x1b[2K\x1b[1A\r")):
            for where in ("título", "visão", "contrato"):
                with self.subTest(label, where=where):
                    self.p = self.project()
                    self.wait("SPEC-0001")
                    words = "".join(before + fake for fake in fakes)
                    if where == "título":
                        change(self.p, "SPEC-0001", lambda text, words=words: text.replace(
                            "title: Carrinho", f"title: {json.dumps('Carrinho' + words)}", 1))
                    else:
                        write_visible(self.p, "SPEC-0001", *(("Muda." + words, "x") if where == "visão" else ("Muda.", "x" + words)))
                    text = self.brief()
                    self.assertIn("SPEC-0001", text)
                    self.assertEqual([c for c in text if c != "\n" and not c.isprintable()], [], repr(text))
                    self.assertEqual([line for line in text.splitlines() if line in fakes], [], text)


# ---------------------------------------------------------------- UT-02 e UT-03: approve

class ApproveTest(ApprovalTest):
    def test_two_specs_get_the_five_fields(self):
        """SPEC-0128:UT-02 — as duas ficam aprovadas, com quem, quando, a origem e a impressão digital; o corpo não muda."""
        for via in ("chat", LINK):
            with self.subTest(via=via):
                self.p = self.project()
                self.wait("SPEC-0001", "SPEC-0002")
                bodies = [body(self.p, sid) for sid in ("SPEC-0001", "SPEC-0002")]
                days = {NOW.date().isoformat(), dt.date.today().isoformat()}
                out = self.approved("SPEC-0001", "SPEC-0002", via=via)
                days.add(dt.date.today().isoformat())
                for sid, text in zip(("SPEC-0001", "SPEC-0002"), bodies):
                    self.assertIn(sid, out.stdout)
                    fields = front(self.p, sid)
                    self.assertEqual((fields["status"], fields["approved_by"], fields.get("approved_via")), ("approved", "ana", via))
                    self.assertIn(fields["approved_at"], days)
                    self.assertRegex(str(fields.get("approved_contract")), SHA256_RE)
                    self.assertEqual(body(self.p, sid), text, "só o frontmatter muda")
                self.assertEqual(front(self.p, "SPEC-0003").get("approved_contract"), None, "a que não foi citada não muda")
                self.assert_valid("a aprovação registrada é válida")

    def test_every_tier_can_be_approved_together(self):
        """SPEC-0128:UT-02 — full, lite e épico no mesmo lote; o épico, que não tem gates, vale pelo `validate` limpo."""
        ids = (FULL, self.lite(), EPIC)
        self.wait(FULL, EPIC)
        self.approved(*ids)
        for sid in ids:
            with self.subTest(sid=sid):
                self.assertEqual(front(self.p, sid)["status"], "approved")
                self.assertRegex(str(front(self.p, sid).get("approved_contract")), SHA256_RE)

    def test_the_name_is_kept_as_it_is(self):
        """SPEC-0128:UT-02 — nome com aspas, dois-pontos e cerquilha volta igual, sem mudar outro campo."""
        self.wait(FULL)
        name = 'Ana "Lu": Souza #1'
        self.approved(FULL, by=name)
        self.assertEqual((front(self.p, FULL)["approved_by"], front(self.p, FULL)["status"]), (name, "approved"))

    def test_an_approval_that_would_be_saved_differently_is_refused(self):
        """SPEC-0128:UT-02 — (guarda) `--by` ou `--via` que voltaria do arquivo diferente do pedido: exit 2, nada muda."""
        self.wait(FULL, "SPEC-0002")
        before = files(self.p.root)
        for name in ("#ana", "null", "~"):  # o leitor de YAML não devolve um nome
            with self.subTest(by=name):
                self.assert_refused(self.approve("SPEC-0002", FULL, by=name), before)
        write = sg.set_meta
        for field in ("approved_by", "approved_via"):  # um valor que a gravação corta, sem sumir
            def cut(text, key, value, field=field):
                return write(text, key, value[:-1] if key == field else value)

            with self.subTest(field), mock.patch.object(sg, "set_meta", cut):
                self.assert_refused(self.approve("SPEC-0002", FULL, via=LINK), before)
        self.approved("SPEC-0002", FULL, via=LINK)

    def test_the_new_adrs_are_listed_and_not_accepted(self):
        """SPEC-0128:UT-02 — a saída lista os ADRs ainda propostos das specs aprovadas; o status deles não muda."""
        for title in ("Usar fila", "Usar cache", "Usar outra coisa"):
            self.assertEqual(self.p.run("new-adr", "--title", title).returncode, 0, "preparo do teste")
        self.p.set("ADR-0002", status="accepted")
        self.p.set(FULL, adrs="[ADR-0001, ADR-0002]")
        self.wait(FULL)
        adrs = {path.name: path.read_bytes() for path in (self.p.root / "docs/adr").glob("ADR-*.md")}
        self.assertEqual(len(adrs), 3, "preparo do teste")
        out = self.approved(FULL).stdout
        self.assertIn("ADR-0001", out)
        self.assertNotIn("ADR-0002", out, "já aceito")
        self.assertNotIn("ADR-0003", out, "não é das specs aprovadas")
        self.assertEqual({path.name: path.read_bytes() for path in (self.p.root / "docs/adr").glob("ADR-*.md")}, adrs)

    def test_an_approved_amendment_is_recorded(self):
        """SPEC-0128:UT-02 — em spec já aprovada, com linha nova aprovada em Emendas, atualiza a impressão digital e só."""
        for status in ("approved", "in-progress"):
            with self.subTest(status=status):
                self.p = self.project()
                self.wait(FULL, "SPEC-0002")
                self.approved(FULL)
                self.p.set(FULL, status=status)
                old = front(self.p, FULL)
                self.p.edit(FULL, *CONTRACT_EDITS["full"]["o bloco do contrato"])
                self.amend(FULL, "ana, 2026-03-10")
                text = body(self.p, FULL)
                self.approved(FULL, "SPEC-0002", via=LINK)
                new = front(self.p, FULL)
                self.assertNotEqual(new["approved_contract"], old["approved_contract"])
                self.assertEqual((new["status"], body(self.p, FULL)), (status, text), "o andamento da spec não volta atrás")
                self.assertEqual(front(self.p, "SPEC-0002")["status"], "approved", "H1 e emenda no mesmo lote")
                self.assert_valid()

    def test_a_spec_that_went_back_to_proposed_can_be_approved_again(self):
        """SPEC-0128:UT-02 — ajustada a pedido da pessoa, volta a proposta, muda e recebe um H1 novo, sem emenda."""
        self.wait(FULL)
        self.approved(FULL)
        old = front(self.p, FULL)["approved_contract"]
        self.wait(FULL)
        self.p.edit(FULL, *CONTRACT_EDITS["full"]["o bloco do contrato"])
        self.assert_valid("proposta ainda não tem contrato congelado")
        self.approved(FULL, via=LINK)
        new = front(self.p, FULL)
        self.assertEqual((new["status"], new["approved_via"]), ("approved", LINK))
        self.assertNotEqual(new["approved_contract"], old)
        self.assert_valid()

    def conflict(self, sid: str, old: str, new: str):
        self.p.edit(sid, old, f"<<<<<<< HEAD\n{old}=======\n{new}>>>>>>> outra\n")

    def bad_specs(self) -> dict:
        """{por que não pode: (preparo, o ID inválido)}; a SPEC-0001 está sempre pronta para o H1."""
        def on(function, *args):
            def prepare():
                self.wait("SPEC-0002")
                function("SPEC-0002", *args)
            return prepare, "SPEC-0002"

        def approved_with(by=None, status="approved"):
            def prepare():
                self.wait("SPEC-0002")
                self.approved("SPEC-0002")
                self.p.set("SPEC-0002", status=status)
                if by is not None:
                    self.p.edit("SPEC-0002", *CONTRACT_EDITS["full"]["o bloco do contrato"])
                    self.amend("SPEC-0002", by)
            return prepare, "SPEC-0002"

        def recorded():
            approved_with("ana, 2026-03-10")[0]()
            self.approved("SPEC-0002")

        def epic():
            self.wait(EPIC)
            self.p.edit(EPIC, "- O que o épico entrega", "- {{O que o épico entrega}}")

        def nothing():
            pass

        question = ("## 9. Questões em Aberto\n", "## 9. Questões em Aberto\n- [ ] Qual moeda? (ana)\n")
        return {
            "sem G0": on(self.draft),
            "G0 FAIL": on(lambda sid: put_g0(self.p, sid, "FAIL")),
            "G0 PASS e questão reaberta": on(self.p_edit, *question),
            "conflito de merge no frontmatter": on(self.conflict, "status: proposed\n", "status: approved\n"),
            "conflito de merge no contrato": on(self.conflict, "| Erro de validação | entrada inválida | ex: 400 + código CARD_INVALID; "
                                                "mensagem no formulário | UT-02 |\n", ""),
            "status repetido": on(self.p_edit, "status: proposed\n", "status: proposed\nstatus: proposed\n"),
            "G0 PASS e impedimento aberto": on(self.impede),
            "tier que não existe": on(self.p_edit, "tier: full\n", "tier: grande\n"),
            "aprovada à mão, sem emenda": (nothing, "SPEC-0003"),
            "aprovada, sem emenda": approved_with(),
            "em andamento, sem emenda": approved_with(status="in-progress"),
            "aprovada, emenda já registrada": (recorded, "SPEC-0002"),
            **{f"aprovada, emenda com {by!r}": approved_with(by) for by in NOT_APPROVED},
            "entregue": approved_with(status="implemented"),
            "cancelada": approved_with(status="deprecated"),
            "cancelada, com emenda": approved_with("ana, 2026-03-10", status="deprecated"),
            "épico com erro no validate": (epic, EPIC),
            "inexistente": (nothing, "SPEC-9999"),
            "ADR": (nothing, "ADR-0001"),
            "repetida no lote": (nothing, "SPEC-0001"),
        }

    def p_edit(self, sid: str, old: str, new: str):
        self.p.edit(sid, old, new)

    def test_one_invalid_spec_stops_the_whole_batch(self):
        """SPEC-0128:UT-03 — uma spec inválida, em qualquer posição do lote: exit 2, diz qual, e nenhuma muda."""
        for label in self.bad_specs():
            with self.subTest(label):
                self.p = self.project()
                prepare, bad = self.bad_specs()[label]
                prepare()
                self.wait("SPEC-0001")
                before = files(self.p.root)
                for ids in (("SPEC-0001", bad), (bad, "SPEC-0001")):
                    out = self.approve(*ids)
                    self.assert_refused(out, before, msg=f"{label}, {ids}")
                    self.assertIn(bad, out.stderr, "a recusa diz qual spec")
                self.approved("SPEC-0001")  # o que foi recusado era só a outra

    def test_without_who_or_where_nothing_is_approved(self):
        """SPEC-0128:UT-03 — `--by` ou `--via` ausente, vazio, com quebra de linha ou fora do formato: exit 2, nada muda."""
        self.wait("SPEC-0001", "SPEC-0002")
        before = files(self.p.root)
        cases = [("by", by) for by in (None, "", "  ", "ana\nstatus: x", "ana\u2028x", "ana\x1b[31m")]
        cases += [("via", via) for via in (None, "", "  ", "sim", "PR #12", "http://exemplo.test/1", "ftp://exemplo.test/1",
                                           "exemplo.test/pull/1", "https://", "https:// exemplo.test/1", "javascript:alert(1)",
                                           f"veja {LINK}", f"{LINK}\nstatus: x", f"{LINK}\u2028x", f"{LINK}\x1b[31m", "chat\nchat",
                                           "https://github.com@exemplo.test/1", "https://ana:segredo@exemplo.test/1")]
        for name, value in cases:
            with self.subTest(option=name, value=value):
                self.assert_refused(self.approve("SPEC-0001", "SPEC-0002", **{name: value}), before)
        self.assert_refused(self.approve(), before, msg="sem dizer quais specs")
        self.approved("SPEC-0001", "SPEC-0002", via="https://exemplo.test/@ana/loja/1#nota")  # o @ do caminho não é usuário

    def test_only_a_declared_approver(self):
        """SPEC-0128:UT-03 — com `approvers`, só o nome declarado aprova; sem a chave, vale qualquer nome."""
        self.wait("SPEC-0001", "SPEC-0002")
        for block in (APPROVERS, "approvers:\n  - ana=github:ana-souza\n  - bruno=github:bruno-lima\n"):
            self.config(self.p, block)
            before = files(self.p.root)
            for name in ("carla", "an", "anabela", "ana=github:ana-souza", "ana, bruno", "Architect"):
                with self.subTest(block=block, name=name):
                    out = self.approve("SPEC-0001", "SPEC-0002", by=name)
                    self.assert_refused(out, before)
                    self.assertIn("approvers", out.stderr, "a recusa diz por quê")
        self.approved("SPEC-0001", by="bruno")
        self.config(self.p, "")
        self.approved("SPEC-0002", by="carla")

    def test_malformed_approvers_approve_nothing(self):
        """SPEC-0128:UT-03 — `approvers` que o leitor não entende não vira "qualquer um": o `approve` recusa."""
        for label, block in BAD_APPROVERS.items():
            with self.subTest(label):
                self.p = self.project()
                self.wait("SPEC-0001")
                self.config(self.p, block)
                out = self.approve("SPEC-0001")
                self.assert_refused(out, files(self.p.root), msg=label)
                self.assertIn("approvers", out.stderr)
                self.assertEqual(front(self.p, "SPEC-0001")["status"], "proposed")

    @unittest.skipIf(AS_ROOT, "o root grava em qualquer arquivo")
    def test_a_file_that_cannot_be_written_does_not_leave_half_a_batch(self):
        """SPEC-0128:UT-03 — se uma spec do lote não pode ser gravada, ou todas são aprovadas ou nenhuma, sem traceback."""
        for index in (0, 1):
            with self.subTest(sem_escrita=index):
                self.p = self.project()
                ids = ("SPEC-0001", "SPEC-0002")
                self.wait(*ids)
                before = files(self.p.root)
                self.deny(self.p.path(ids[index]), 0o444)
                out = self.approve(*ids)
                if out.returncode == 0:
                    self.assertEqual([front(self.p, sid)["status"] for sid in ids], ["approved"] * 2, seen(out))
                else:
                    self.assertTrue(out.stderr.strip(), "a pessoa fica sabendo o que falhou")
                    self.assertEqual(files(self.p.root), before, seen(out))


    def test_a_failure_in_the_middle_of_the_batch_undoes_it(self):
        """SPEC-0128:UT-03 — (guarda) o disco enche na segunda ou na terceira spec: as já gravadas voltam ao que eram."""
        ids = ("SPEC-0001", "SPEC-0002", "SPEC-0003")
        write = Path.write_text
        for fails_at in (1, 2, 3):
            with self.subTest(fails_at=fails_at):
                self.p = self.project()
                self.wait(*ids)
                before, written = files(self.p.root), []

                def full_disk(path, data, *args, written=written, fails_at=fails_at, **options):
                    written.append(path)
                    if len(written) == fails_at:
                        write(path, data[:len(data) // 2], *args, **options)
                        raise OSError(28, "No space left on device")
                    return write(path, data, *args, **options)

                with mock.patch.object(Path, "write_text", full_disk):
                    out = self.approve(*ids)
                if out.returncode == 0:  # gravou de outro jeito, que não passa por aqui
                    self.assertEqual([front(self.p, sid)["status"] for sid in ids], ["approved"] * 3, seen(out))
                else:
                    self.assertTrue(out.stderr.strip(), "a pessoa fica sabendo o que falhou")
                    self.assertEqual(files(self.p.root), before, seen(out))

    def test_set_never_writes_the_fingerprint(self):
        """SPEC-0128:UT-03 — `set` com `approved_contract`, sozinho ou com outros campos e specs: exit 2, nada muda."""
        self.wait("SPEC-0001")
        self.approved("SPEC-0001")
        good = front(self.p, "SPEC-0001")["approved_contract"]
        self.p.edit("SPEC-0001", *CONTRACT_EDITS["full"]["o bloco do contrato"])
        before = files(self.p.root)
        for args in (("SPEC-0001", "approved_contract="), ("SPEC-0001", f"approved_contract={good}"),
                     ("SPEC-0002", f"approved_contract={good}"), ("SPEC-0001", "size=M", "approved_contract=x"),
                     ("SPEC-0002", "SPEC-0001", "approved_contract=x", "size=M")):
            with self.subTest(args=args):
                out = self.cli(self.p, "set", *args)
                self.assert_refused(out, before)
                self.assertIn("approved_contract", out.stderr)
        self.assert_reproved("SPEC-0001", "o achado continua lá")


# ---------------------------------------------------------------- UT-04 a UT-06: a impressão digital

class FingerprintTest(ApprovalTest):
    def all_tiers(self):
        """[(tier, spec)] com as três recém-aprovadas pelo `approve`."""
        self.wait(FULL, EPIC)
        tiers = [("full", FULL), ("lite", self.lite()), ("epic", EPIC)]
        self.approved(*(sid for _, sid in tiers))
        self.assert_valid("preparo do teste")
        return tiers

    def test_a_contract_changed_after_h1_is_an_error(self):
        """SPEC-0128:UT-04 — mudar o contrato ou o plano de testes depois do H1 reprova, em full, lite e épico."""
        for tier, sid in self.all_tiers():
            path = self.p.path(sid)
            text = path.read_text(encoding="utf-8")
            for label, (old, new) in CONTRACT_EDITS[tier].items():
                with self.subTest(label, tier=tier):
                    self.p.edit(sid, old, new)
                    self.assert_reproved(sid, label)
                path.write_text(text, encoding="utf-8")
        self.assert_valid("desfeita a mudança, o achado some")

    def test_it_holds_while_the_spec_moves(self):
        """SPEC-0128:UT-04 — o achado vale também em andamento e depois de entregue."""
        self.wait(FULL)
        self.approved(FULL)
        path = self.p.path(FULL)
        for status in ("in-progress", "implemented"):
            with self.subTest(status=status):
                self.p.set(FULL, status=status)
                text = path.read_text(encoding="utf-8")
                before = set(self.errors())
                self.p.edit(FULL, *CONTRACT_EDITS["full"]["o Mapa de Comportamentos"])
                new = [line for line in self.errors() if line not in before]
                self.assertEqual(len(new), 1, new)
                self.assertRegex(new[0], rf"{FULL}.*(?i:contrato|emenda)")
                path.write_text(text, encoding="utf-8")

    def test_what_is_not_the_contract_can_change(self):
        """SPEC-0128:UT-04 — checklist, gates, relatório, caixa marcada, fim de linha, espaço no fim e comentário não contam."""
        def report(text):
            return text.replace("### O que foi entregue\n", "### O que foi entregue\nO carrinho soma.\n", 1)

        def inline_comment(text):
            for line in ("## 6. Artefato A — Contrato\n", "## 7. Artefato B — Plano de Testes (TDD)\n"):
                text = text.replace(line, f"{line}<!-- nota\nem duas linhas -->\n", 1)
            return text.replace("**Interface:**", "**Interface:**<!-- nota -->", 1)

        def without_comments(text):
            return re.sub(r"(?s)<!--.*?-->\n?", "", text)

        edits = {
            "checklist": lambda text: text.replace("- [ ] Red\n", "- [x] Red\n- [ ] Green\n", 1),
            "relatório": report,
            "visão geral": lambda text: text.replace("Descrição curta da funcionalidade", "Descrição da funcionalidade", 1),
            "impedimento e emenda pendente": lambda text: f"{text.rstrip()}\n| 2 | 2026-03-10 | nada | — | — | pendente |\n",
            "espaço no fim da linha": lambda text: re.sub(r"(?m)$", "  ", text.split("## 6.", 1)[1]).join(
                [text.split("## 6.", 1)[0] + "## 6.", ""]),
            "comentário a mais": inline_comment,
            "sem os comentários do modelo": without_comments,
        }
        self.all_tiers()
        path = self.p.path(FULL)
        good = path.read_text(encoding="utf-8")
        for label, function in edits.items():
            with self.subTest(label):
                path.write_text(good, encoding="utf-8")
                change(self.p, FULL, function)
                self.assert_valid(label)
        with self.subTest("gates"):
            path.write_text(good, encoding="utf-8")
            pass_until(path, "G3")
            self.assert_valid()
        for sid in (FULL, LITE, EPIC):
            with self.subTest("fim de linha do Windows", sid=sid):
                path = self.p.path(sid)
                path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
                self.assert_valid()
        with self.subTest("critério de aceite marcado"):
            self.p.edit(EPIC, "- [ ] critério", "- [x] critério")
            self.assert_valid()

    def approved_with(self, extra: str, anchor="**Design:**"):
        """A SPEC-0001 aprovada com `extra` no contrato, antes de `anchor`."""
        self.p = self.project()
        self.wait(FULL)
        self.p.edit(FULL, anchor, f"{extra}\n{anchor}")
        self.approved(FULL)
        self.assert_valid("preparo do teste")

    def test_what_a_reader_sees_in_the_contract_counts(self):
        """SPEC-0128:UT-04 — texto em cerca com til e depois de um comentário fechado como no HTML: mudar reprova."""
        plan = "## 7. Artefato B — Plano de Testes (TDD)\n"  # no fim da seção 6, depois das tabelas
        for label, extra, anchor in (
                ("cerca com til", "~~~text\nlimite: 10\n~~~\n", plan),
                ("título dentro da cerca com til", "~~~text\n## GET /carrinho\nlimite: 10\n~~~\n", plan),
                ("comentário dentro da cerca com til", "~~~html\n<!-- limite: 10 -->\n~~~\n", plan),
                ("depois de <!-->", "<!-->\nlimite: 10\n<!-- fim -->\n", "**Design:**"),
                ("depois de <!--->", "<!--->\nlimite: 10\n<!-- fim -->\n", "**Design:**"),
                ("depois de --!>", "<!-- nota --!>\nlimite: 10\n<!-- fim -->\n", "**Design:**"),
                ("colchetes no meio da linha", "O campo [ ] começa vazio, limite: 10.\n", "**Design:**")):
            with self.subTest(label):
                self.approved_with(extra, anchor)
                self.p.edit(FULL, "limite: 10", "limite: 20")
                self.assert_reproved(FULL, label)
        with self.subTest("colchetes marcados no meio da linha"):
            self.p.edit(FULL, "limite: 20", "limite: 10")
            self.assert_valid("preparo do teste")
            self.p.edit(FULL, "O campo [ ] começa", "O campo [x] começa")
            self.assert_reproved(FULL)

    def test_a_box_can_be_ticked_in_any_list(self):
        """SPEC-0128:UT-04 — caixa marcada em qualquer tipo de lista, com recuo ou em citação, não muda o contrato."""
        for item in ("- ", "* ", "+ ", "1. ", "2) ", "  - ", "> - ", "> 1. ", "> > * "):
            for mark in "xX":
                with self.subTest(item=item, mark=mark):
                    self.approved_with(f"\n{item}[ ] somar o frete\n")
                    self.p.edit(FULL, f"{item}[ ] somar", f"{item}[{mark}] somar")
                    self.assert_valid()
                    self.p.edit(FULL, "somar o frete", "somar o imposto")
                    self.assert_reproved(FULL, "o texto do item continua contando")

    def test_the_titles_of_the_contract_count_without_the_number(self):
        """SPEC-0128:UT-04 — mudar o texto do título de uma seção do contrato reprova; só renumerar, não."""
        titles = {"full": ("6. Artefato A — Contrato", "7. Artefato B — Plano de Testes (TDD)"),
                  "lite": ("3. Mudança Proposta", "4. Plano de Testes (TDD)"),
                  "epic": ("2. Escopo", "7. Critérios de Aceite do Épico")}
        for tier, sid in self.all_tiers():
            path = self.p.path(sid)
            text = path.read_text(encoding="utf-8")
            for title in titles[tier]:
                with self.subTest("texto", title=title):
                    self.p.edit(sid, f"## {title}\n", f"## {title}, só para o piloto\n")
                    self.assert_reproved(sid, title)
                path.write_text(text, encoding="utf-8")
                for number in ("12. ", ""):
                    with self.subTest("número", title=title, number=number):
                        self.p.edit(sid, f"## {title}\n", f"## {number}{title.split(' ', 1)[1]}\n")
                        self.assert_valid(title)
                    path.write_text(text, encoding="utf-8")

    def test_the_contract_is_each_section_in_its_place(self):
        """SPEC-0128:UT-04 — (guarda) segunda seção com o mesmo nome, ou texto que passa de uma seção à outra, reprovam."""
        plan, rollout = "## 7. Artefato B — Plano de Testes (TDD)\n", "## 8. Plano de Rollout\n"
        for label, old, new in (
                ("segunda seção do contrato", rollout, f"## 7b. Contrato\nmais uma rota\n\n{rollout}"),
                ("segundo plano de testes", rollout, f"## 7b. Plano de Testes\n- **UT-01** — outro\n\n{rollout}"),
                ("texto que muda de seção", f"o frete é grátis\n{plan}", f"{plan}o frete é grátis\n")):
            with self.subTest(label):
                self.approved_with("o frete é grátis", plan)
                self.p.edit(FULL, old, new)
                self.assert_reproved(FULL, label)

    def test_a_line_belongs_to_its_section_in_every_tier(self):
        """SPEC-0128:UT-04 — (guarda) o texto do fim de uma seção do contrato, levado ao começo da seguinte, reprova."""
        titles = {"full": ("6. Artefato A — Contrato", "7. Artefato B — Plano de Testes (TDD)"),
                  "lite": ("3. Mudança Proposta", "4. Plano de Testes (TDD)"),
                  "epic": ("2. Escopo", "7. Critérios de Aceite do Épico")}
        for tier, sid in self.all_tiers():
            first, second = (f"## {title}\n" for title in titles[tier])
            with self.subTest(tier):
                path = self.p.path(sid)
                text = path.read_text(encoding="utf-8")
                head, rest = text.split(first)
                section, after = rest.split("\n## ", 1)
                lines = section.rstrip().split("\n")
                last = lines.pop()
                self.assertTrue(last.strip(), "preparo do teste")
                moved = f"{head}{first}" + "\n".join(lines) + f"\n\n## {after}".replace(second, f"{second}{last}\n")
                self.assertEqual(sorted(filter(None, moved.split("\n"))),
                                 sorted(filter(None, text.split("\n"))), "preparo do teste: as mesmas linhas")
                path.write_text(moved, encoding="utf-8")
                self.assert_reproved(sid, tier)
                path.write_text(text, encoding="utf-8")

    def test_an_approved_amendment_allows_the_change(self):
        """SPEC-0128:UT-05 — a mudança passa só com linha nova em Emendas aprovada por uma pessoa, em full, lite e épico."""
        for tier, sid in self.all_tiers():
            path = self.p.path(sid)
            old, new = next(iter(CONTRACT_EDITS[tier].values()))
            self.p.edit(sid, old, new)
            changed = path.read_text(encoding="utf-8")
            for by in NOT_APPROVED:
                with self.subTest(tier=tier, by=by):
                    self.amend(sid, by)
                    self.assert_reproved(sid, by)
                path.write_text(changed, encoding="utf-8")
            with self.subTest("dentro de um comentário", tier=tier):
                path.write_text(f"{changed.rstrip()}\n<!--\n| 2 | 2026-03-10 | muda | motivo | nenhuma | ana, 2026-03-10 |\n-->\n",
                                encoding="utf-8")
                self.assert_reproved(sid)
            path.write_text(changed, encoding="utf-8")
            with self.subTest("aprovada", tier=tier):
                self.amend(sid, "decidido pelo Architect")
                self.amend(sid, "ana, 2026-03-10")
                self.assert_valid("a linha pendente ao lado não atrapalha a aprovada")

    def test_with_approvers_the_amendment_names_one(self):
        """SPEC-0128:UT-05 — com `approvers`, "Aprovado por" precisa citar um deles, pelo nome inteiro."""
        self.config(self.p, APPROVERS)
        self.wait(FULL)
        self.approved(FULL)
        self.p.edit(FULL, *CONTRACT_EDITS["full"]["o bloco do contrato"])
        path = self.p.path(FULL)
        changed = path.read_text(encoding="utf-8")
        for by, valid in (("carla, 2026-03-10", False), ("anabela, 2026-03-10", False), ("mariana, 2026-03-10", False),
                          ("decidido pelo Architect no modo autônomo, para a ana conferir", False), ("pendente", False),
                          ("ana, 2026-03-10", True), ("2026-03-10, bruno", True)):
            with self.subTest(by=by):
                path.write_text(changed, encoding="utf-8")
                self.amend(FULL, by)
                if valid:
                    self.assert_valid(by)
                else:
                    self.assert_reproved(FULL, by)

    def assert_amendments(self, block: str, cells, valid: bool, who="ana"):
        """Cada célula "Aprovado por" vale, ou não, do mesmo jeito em `validate`, `mandate next` e `approve`."""
        self.config(self.p, block)
        self.wait(FULL)
        self.approved(FULL, by=who)
        self.p.edit(FULL, *CONTRACT_EDITS["full"]["o bloco do contrato"])
        self.started(scope=(FULL, "SPEC-0002"))
        path = self.p.path(FULL)
        changed = path.read_text(encoding="utf-8")
        for by in cells:
            with self.subTest(block=block, by=by):
                path.write_text(changed, encoding="utf-8")
                self.amend(FULL, by)
                before = files(self.p.root)
                if valid:
                    self.assert_valid(by)
                    self.assert_works_on(FULL, msg=by)
                    self.approved(FULL, by=who)
                    continue
                self.assert_reproved(FULL, by)
                self.assertRegex(self.why(self.assert_works_on("SPEC-0002", msg=by), FULL), r"(?i)contrato|emenda")
                out = self.approve(FULL, by=who)
                self.assert_refused(out, before, msg=by)
                self.assertRegex(out.stderr, r"Aprovado por|Emendas", "a recusa diz onde está o problema")

    def test_only_the_approval_of_an_approver_counts(self):
        """SPEC-0128:UT-05 — com `approvers`, recusa, pendência, outra pessoa e caractere invisível não são aprovação."""
        self.assert_amendments(APPROVERS, NOT_BY_AN_APPROVER, valid=False)

    def test_only_the_approval_of_a_person_counts(self):
        """SPEC-0128:UT-05 — sem `approvers`, recusa, pendência, agente e data sem nome também não são aprovação."""
        self.assert_amendments("", NOT_A_PERSON, valid=False)

    def test_the_usual_ways_to_write_an_approval_count(self):
        """SPEC-0128:UT-05 — (guarda) nome só, com a data antes ou depois, e com nota: valem com e sem `approvers`."""
        for block in (APPROVERS, ""):
            self.p = self.project()
            self.assert_amendments(block, APPROVED_CELLS, valid=True)

    def test_the_name_of_an_approver_is_never_a_refusal(self):
        """SPEC-0128:UT-05 — nome de `approvers` que contém "sim", "ok" ou "cancel" vale; a recusa depois dele, não."""
        self.assert_amendments(TRICKY_APPROVERS, [f"{name}, 2026-03-10" for name in TRICKY_NAMES], valid=True, who="kassim")
        self.p = self.project()
        refused = [f"{name}, 2026-03-10 (recusou)" for name in TRICKY_NAMES]
        self.assert_amendments(TRICKY_APPROVERS, (*refused, "Pierre Cancelier (cancelada)", "recusada por Pierre Cancelier"),
                               valid=False, who="kassim")

    def test_a_short_word_excludes_only_when_it_is_the_whole_word(self):
        """SPEC-0128:UT-05 — sem `approvers`, "kassim" e "Minseok" são nomes; "sim" e "ok" não são."""
        self.assert_amendments("", ("kassim, 2026-03-10", "Minseok, 2026-03-10", "Ana Cassim"), valid=True)
        self.p = self.project()
        self.assert_amendments("", ("sim", "ok", "Sim, 2026-03-10", "OK, 2026-03-10"), valid=False)

    def test_the_address_of_the_comment_is_not_read_as_a_refusal(self):
        """SPEC-0128:UT-05 — "cancelamentos" dentro do link não recusa; a recusa fora do link, sim, com e sem `approvers`."""
        for block in (APPROVERS, ""):
            self.p = self.project()
            self.assert_amendments(block, (f"ana, 2026-03-10, {TRICKY_LINK}", f"ana, 2026-03-10 ({TRICKY_LINK})"), valid=True)
            self.p = self.project()
            self.assert_amendments(block, (f"ana, 2026-03-10, {TRICKY_LINK} recusou", f"ana, 2026-03-10 (recusou), {TRICKY_LINK}",
                                           f"ana recusou, {TRICKY_LINK}"), valid=False)

    def test_a_refusal_next_to_the_address_is_still_a_refusal(self):
        """SPEC-0128:UT-05 — recusa colada no link por pontuação não some com ele; texto neutro no mesmo lugar conta."""
        for block in (APPROVERS, ""):
            self.p = self.project()
            self.assert_amendments(block, [f"ana, {link}{mark}recusou" for link in (LINK, TRICKY_LINK) for mark in ",;—–"], valid=False)
            self.p = self.project()
            self.assert_amendments(block, (f"ana, {LINK}, no PR", f"ana, {LINK},no PR", f"ana, {TRICKY_LINK}, no PR"), valid=True)

    def test_an_address_is_not_a_name(self):
        """SPEC-0128:UT-05 — sem `approvers`, link sozinho, http ou https, com parêntese ou com data, não diz quem aprovou."""
        http = LINK.replace("https:", "http:")
        self.assert_amendments("", (http, LINK, f"{LINK})", f"{http})", f"{http}, 2026-03-10", f"{LINK}, 2026-03-10",
                                    f"{LINK}), 2026-03-10", f"2026-03-10, {http}", f"2026-03-10, {LINK})"), valid=False)

    def test_an_empty_value_is_not_an_approval(self):
        """SPEC-0128:UT-05 — (guarda) "null" e "n/a", sozinhos ou com data, não contam, com e sem `approvers`."""
        for block in (APPROVERS, ""):
            self.p = self.project()
            self.assert_amendments(block, ("null", "n/a", "N/A", "NULL, 2026-03-10", "n/a, 2026-03-10", "2026-03-10, null"), valid=False)

    def test_a_row_that_is_not_in_the_table_does_not_count(self):
        """SPEC-0128:UT-05 — (guarda) linha com colunas a mais ou a menos, ou em bloco de código, não é emenda aprovada."""
        self.wait(FULL)
        self.approved(FULL)
        self.p.edit(FULL, *CONTRACT_EDITS["full"]["o bloco do contrato"])
        path = self.p.path(FULL)
        changed = path.read_text(encoding="utf-8").rstrip()
        table = "\n".join(line for line in changed.split("## 15. Emendas", 1)[1].splitlines() if line.startswith("|"))
        row = "| 2 | 2026-03-10 | muda | motivo | nenhuma | ana, 2026-03-10 |"
        for label, end in (("coluna a mais no fim", f"{row} pendente |"), ("coluna a mais no meio", row.replace("| muda |", "| muda | tudo |")),
                           ("coluna a menos", "| 2 | 2026-03-10 | muda | motivo | ana, 2026-03-10 |"),
                           ("em bloco de código", f"\n```text\n{table}\n{row}\n```"),
                           ("em bloco de código com til", f"\n~~~text\n{table}\n{row}\n~~~")):
            with self.subTest(label):
                path.write_text(f"{changed}\n{end}\n", encoding="utf-8")
                self.assert_reproved(FULL, label)
        path.write_text(f"{changed}\n{row}\n", encoding="utf-8")
        self.assert_valid("a mesma linha, na tabela, vale")

    def test_an_amendment_is_used_once(self):
        """SPEC-0128:UT-05 — registrada a emenda pelo `approve`, a mudança seguinte volta a reprovar até a próxima emenda."""
        self.wait(FULL)
        self.approved(FULL)
        for number, label in enumerate(("o bloco do contrato", "o Mapa de Comportamentos", "um teste do plano"), start=2):
            with self.subTest(number=number):
                self.p.edit(FULL, *CONTRACT_EDITS["full"][label])
                self.assert_reproved(FULL, "as emendas anteriores não cobrem a mudança nova")
                self.amend(FULL, "ana, 2026-03-10", version=str(number))
                self.assert_valid()
                self.approved(FULL)
                self.assert_valid()

    def test_amendments_from_before_the_approval_do_not_count(self):
        """SPEC-0128:UT-05 — linha aprovada que a spec já tinha no H1 não libera mudança feita depois dele."""
        self.amend(FULL, "ana, 2026-01-02")
        self.wait(FULL)
        self.approved(FULL)
        self.p.edit(FULL, *CONTRACT_EDITS["full"]["o bloco do contrato"])
        self.assert_reproved(FULL)
        self.amend(FULL, "ana, 2026-03-10", version="3")
        self.assert_valid()

    def test_a_spec_from_before_this_version_has_no_finding(self):
        """SPEC-0128:UT-06 — (guarda) sem `approved_contract`, mudar o contrato não gera achado, em full, lite e épico."""
        sid = self.lite()
        self.p.set(sid, status="approved", approved_by="ana", approved_at="2026-01-02")
        expected = self.p.run("validate").stdout
        self.assert_valid("preparo do teste")
        for tier, spec in (("full", FULL), ("lite", sid), ("epic", EPIC)):
            with self.subTest(tier=tier):
                self.p.edit(spec, *next(iter(CONTRACT_EDITS[tier].values())))
                self.assertEqual(self.p.run("validate").stdout.replace("outro critério", "critério"), expected)
        self.started()
        self.assert_works_on(FULL, msg="e o mandato segue como antes")

    def malformed(self, line: str) -> dict:
        """{o que houve: o que fica no lugar da linha `approved_contract:` que o `approve` gravou}."""
        digest = SHA256_RE.search(line).group()
        return {
            "vazio": "approved_contract:",
            "vazio entre aspas": 'approved_contract: ""',
            "nulo": "approved_contract: null",
            "texto": "approved_contract: sim",
            "cortado": f"approved_contract: {digest[:40]}",
            "lista": "approved_contract: [a, b]",
            "mapa": f"approved_contract:\n  sha256: {digest}",
            "sobra no fim": f"{line}zz",
            "de outro contrato": line.replace(digest, "0" * 64),
            "repetido": f"{line.replace(digest, '0' * 64)}\n{line}",
        }

    def test_a_malformed_fingerprint_is_an_error(self):
        """SPEC-0128:UT-06 — `approved_contract` que não dá para conferir é erro no `validate` e não anda no mandato."""
        self.wait(FULL)
        self.approved(FULL)
        path = self.p.path(FULL)
        good = path.read_text(encoding="utf-8")
        line = next(line for line in good.splitlines() if line.startswith("approved_contract:"))
        self.started(scope=(FULL, "SPEC-0002"))
        self.assert_works_on(FULL, msg="preparo do teste")
        for label, broken in self.malformed(line).items():
            with self.subTest(label):
                path.write_text(good.replace(line, broken, 1), encoding="utf-8")
                self.assert_reproved(FULL, label)
                self.why(self.assert_works_on("SPEC-0002", msg=label), FULL)


    def test_a_tier_that_does_not_exist_is_a_reason(self):
        """SPEC-0128:UT-06 — `tier` inválido em spec com `approved_contract`: vira motivo, e as outras do mandato seguem."""
        for status in ("approved", "in-progress", "proposed"):
            for tier in ("grande", "", "[full]"):
                with self.subTest(status=status, tier=tier):
                    self.p = self.project()
                    self.wait(FULL)
                    self.approved(FULL)
                    self.p.set(FULL, status=status)
                    self.started(scope=(FULL, "SPEC-0002"))
                    self.p.edit(FULL, "tier: full\n", f"tier: {tier}\n")
                    errors = self.errors()
                    self.assertTrue([line for line in errors if FULL in line and "tier" in line], errors)
                    self.assert_refused(self.approve(FULL), files(self.p.root))
                    self.why(self.assert_works_on("SPEC-0002"), FULL)
                    for args in (("brief",), ("brief", FULL), ("status",), ("status", FULL)):
                        self.cli(self.p, *args)
                    self.p.set("SPEC-0002", status="implemented")
                    data = self.next()
                    if status == "proposed":  # corrigir o próprio rascunho é trabalho do agente
                        self.assert_writes(FULL, data)
                    else:
                        self.why(self.assert_no_work(data), FULL)


# ---------------------------------------------------------------- UT-07, UT-09 e UT-10: o mandato

class QueueTest(ApprovalTest):
    def test_specs_that_wait_are_to_be_checked(self):
        """SPEC-0128:UT-07 — sem spec aprovada pronta e com specs à espera do H1, o passo é conferir as aprovações."""
        self.wait("SPEC-0001", "SPEC-0002")
        self.started(scope=("SPEC-0001", "SPEC-0002"))
        data = self.assert_checks("SPEC-0001", "SPEC-0002")
        self.assertEqual((set(data), data["mandate"]), (CONTINUE_KEYS, "MAND-0001"), "as chaves de um `continue`")
        self.assertIn("--approvals-checked", data["step"], "sem isso o agente não sabe como sair da espera")
        for sid in ("SPEC-0001", "SPEC-0002"):
            self.assertRegex(self.why(data, sid), "H1")
        out = self.cli(self.p, "mandate", "next")
        self.assertEqual(out.returncode, 0, seen(out))
        for words in ("SPEC-0001", "SPEC-0002", "--approvals-checked"):
            self.assertIn(words, out.stdout, "o texto para leitura diz o mesmo")

    def test_a_draft_of_the_scope_is_to_be_written(self):
        """SPEC-0128:UT-07 — sem spec à espera, o passo é escrever o rascunho do escopo até o G0, sem aprovar."""
        self.draft("SPEC-0001")
        self.started()
        data = self.assert_writes("SPEC-0001", self.next())
        self.assertEqual((set(data), data["mandate"]), (CONTINUE_KEYS, "MAND-0001"))
        self.assertIn("G0", data["step"])
        self.assertRegex(data["step"], r"(?i)\b(nunca|não)\b.*aprov", "o passo lembra que o agente não aprova")
        out = self.cli(self.p, "mandate", "next")
        self.assertEqual(out.returncode, 0, seen(out))
        self.assertIn("SPEC-0001", out.stdout)

    def test_a_draft_with_placeholders_is_to_be_written(self):
        """SPEC-0128:UT-07 — a spec recém-criada, ainda com os marcadores do modelo, é um rascunho como os outros."""
        sid = self.p.new("full", "Avaliações")
        change(self.p, sid, lambda text: text.replace("{{- [ ] dúvida que precisa de resposta e quem responde | Nenhuma}}", "Nenhuma"))
        self.started(scope=(sid,))
        self.assert_writes(sid, self.next())

    def test_who_waits_comes_before_the_draft(self):
        """SPEC-0128:UT-07 — com spec à espera e rascunho no escopo, primeiro conferir; conferido, escrever."""
        self.wait("SPEC-0002")
        self.draft("SPEC-0001")
        self.started(scope=("SPEC-0001", "SPEC-0002"))
        self.assert_checks("SPEC-0002")
        self.assert_writes("SPEC-0001", self.checked())
        self.assert_writes("SPEC-0001", self.next(), "também sem a opção")

    def test_approved_work_always_comes_first(self):
        """SPEC-0128:UT-07 — (guarda) com spec aprovada que pode andar, nem a espera nem o rascunho passam na frente."""
        self.wait("SPEC-0001")
        self.draft("SPEC-0002")
        self.started(scope=("SPEC-0001", "SPEC-0002", "SPEC-0003"))
        data = self.assert_works_on("SPEC-0003")
        self.assertEqual(data["kind"], "spec")
        self.assertRegex(self.why(data, "SPEC-0001"), "H1")

    def test_with_the_option_approved_work_still_comes_first(self):
        """SPEC-0128:UT-09 — `--approvals-checked` com spec aprovada que pode andar devolve essa spec."""
        self.wait("SPEC-0001")
        self.started(scope=("SPEC-0001", "SPEC-0003"))
        data = self.checked()
        self.assertEqual((data["action"], data["kind"], data["spec"]), ("continue", "spec", "SPEC-0003"), data)

    def test_specs_out_of_the_scope_are_not_the_mandate(self):
        """SPEC-0128:UT-07 — (guarda) espera e rascunho de fora do escopo não geram passo: escrever mais ampliaria o mandato."""
        self.p.set("SPEC-0001", status="implemented")
        self.wait("SPEC-0002")
        self.draft("SPEC-0003")
        self.started()
        self.assert_no_work(self.next())

    def test_an_epic_that_waits_is_to_be_checked(self):
        """SPEC-0128:UT-07 — épico proposto com o `validate` limpo também é espera; aprovado, o trabalho são as filhas."""
        self.wait(EPIC)
        self.p.set("SPEC-0005", status="implemented")
        self.started(scope=(EPIC,))
        self.assertRegex(self.why(self.assert_works_on("SPEC-0006", msg="a filha aprovada vem antes"), EPIC), "H1")
        self.p.set("SPEC-0006", status="implemented")
        self.assert_checks(EPIC)
        self.assert_no_work(self.checked(), EPIC)
        self.assert_no_work(self.next(), EPIC)
        self.approved(EPIC)
        self.assertEqual(self.assert_no_work(self.next())["skipped"], [])

    def test_what_depends_on_the_person_is_not_a_draft(self):
        """SPEC-0128:UT-07 — (guarda) rascunho com questão em aberto, impedimento ou conflito vai para `skipped`: `no_work`."""
        def question():
            self.p.edit("SPEC-0001", "## 9. Questões em Aberto\n", "## 9. Questões em Aberto\n- [ ] Qual moeda? (ana)\n")

        def conflict():
            self.p.edit("SPEC-0001", "status: proposed\n", "<<<<<<< HEAD\nstatus: proposed\n=======\nstatus: approved\n>>>>>>> outra\n")

        for label, prepare, reason in (("questão em aberto", question, r"(?i)quest|H1"),
                                       ("impedimento", lambda: self.impede("SPEC-0001"), r"IMP-01"),
                                       ("conflito de merge", conflict, r"(?i)conflito")):
            with self.subTest(label):
                self.p = self.project()
                self.draft("SPEC-0001")
                prepare()
                self.started()
                self.assertRegex(self.why(self.assert_no_work(self.next()), "SPEC-0001"), reason)

    def test_a_draft_that_fails_g0_three_times_waits(self):
        """SPEC-0128:UT-07 — rascunho com 3 reprovações seguidas no G0 é pulado, até a pessoa resolver a `falha`."""
        self.draft("SPEC-0001", "SPEC-0002")
        self.started(scope=("SPEC-0001", "SPEC-0002"))
        self.fail_gate("SPEC-0001", "G0", 2)
        self.assert_writes("SPEC-0001", self.next(), "duas falhas ainda não param")
        self.fail_gate("SPEC-0001", "G0", 1)
        reason = r"(?s)(?=.*\bG0\b)(?=.*3)"
        data = self.assert_writes("SPEC-0002", self.next(), "o outro rascunho segue")
        self.assertRegex(self.why(data, "SPEC-0001"), reason)
        self.p.set("SPEC-0002", status="implemented")
        self.assertRegex(self.why(self.assert_no_work(self.next()), "SPEC-0001"), reason)
        self.assert_no_work(self.checked(), msg="nem com a opção")
        self.impede("SPEC-0001", "falha")
        self.assertIn("IMP-01", self.why(self.assert_no_work(self.next()), "SPEC-0001"))
        self.resolve("SPEC-0001")
        self.assert_writes("SPEC-0001", self.next(), "a pessoa liberou nova tentativa")

    def test_the_drafts_follow_the_plan(self):
        """SPEC-0128:UT-07 — (guarda) entre rascunhos, a dependência vem antes; sem ela, o de menor ID, e não a ordem do escopo."""
        self.draft("SPEC-0001", "SPEC-0002")
        for sid in ("SPEC-0003", "SPEC-0005", "SPEC-0006"):  # sem elas, os dois rascunhos cabem na mesma onda
            self.p.set(sid, status="implemented")
        self.started(scope=("SPEC-0002", "SPEC-0001"))
        self.assert_writes("SPEC-0001", self.next())
        self.p.set("SPEC-0001", depends_on="[SPEC-0002]")
        self.assert_writes("SPEC-0002", self.next())

    def test_a_spec_that_approve_would_refuse_is_not_to_be_checked(self):
        """SPEC-0128:UT-07 — com G0 PASS, mas recusada pelo `approve`, não gera `check_approvals`, e o motivo aparece."""
        for label, prepare, reason in (("touches vazio", lambda: self.p.set("SPEC-0001", touches="[]"), "touches"),
                                       ("impedimento aberto", lambda: self.impede("SPEC-0001"), "IMP-01")):
            with self.subTest(label):
                self.p = self.project()
                self.wait("SPEC-0001")
                prepare()
                self.started()
                data = self.next()
                self.assertNotEqual(data.get("kind"), "check_approvals", data)
                self.assertIn(reason, json.dumps(data, ensure_ascii=False))
                self.wait("SPEC-0002")
                self.command(self.p, "stop", "--by", "ana")
                self.started(scope=("SPEC-0001", "SPEC-0002"))
                data = self.assert_checks("SPEC-0002")
                self.assertNotIn("SPEC-0001", data["step"], "só a que pode ser aprovada")

    def test_an_approval_in_the_middle_of_the_mandate_becomes_work(self):
        """SPEC-0128:UT-07 — spec do escopo que ganha o H1 vira trabalho, mesmo já conferida; a de fora continua de fora."""
        self.wait("SPEC-0001", "SPEC-0002", "SPEC-0003")
        self.started(scope=("SPEC-0001", "SPEC-0002"))
        self.assert_no_work(self.checked(), "SPEC-0001", "SPEC-0002")
        self.approved("SPEC-0003", via=LINK)
        self.assertNotEqual(self.next().get("spec"), "SPEC-0003")
        self.approved("SPEC-0002", via=LINK)
        data = self.assert_works_on("SPEC-0002")
        self.assertEqual((data["kind"], data["step"].strip()), ("spec", self.status_step("SPEC-0002")))

    # ------------------------------------------------------------ UT-09: a anotação

    def waiting(self, block="", scope=("SPEC-0001",)):
        """Mandato só com specs à espera, já conferidas sem aprovação nova."""
        self.config(self.p, block)
        self.wait(*scope)
        self.started(scope=scope)
        self.assert_checks(*scope)
        self.assert_no_work(self.checked(), *scope)

    def test_checked_approvals_are_not_checked_again(self):
        """SPEC-0128:UT-09 — depois de `--approvals-checked`, quem chama `next` sem a opção também recebe `no_work`."""
        self.waiting(scope=("SPEC-0001", "SPEC-0002"))
        data = self.assert_no_work(self.next(), "SPEC-0001", "SPEC-0002")
        self.assertEqual({item["spec"] for item in data["skipped"]}, {"SPEC-0001", "SPEC-0002"})
        self.clock = NOW + 30 * MINUTE - SECOND
        self.assert_no_work(self.next(), msg="ainda dentro dos 30 minutos")

    def test_the_note_expires(self):
        """SPEC-0128:UT-09 — vence em 30 minutos, ou no prazo configurado; daí em diante manda conferir de novo."""
        for block, minutes in (("", 30), ("autonomy:\n  doubt_sources: [adr]\n", 30),
                               ("autonomy:\n  approvals_recheck_minutes: 5\n", 5),
                               ("autonomy:\n  doubt_sources: [adr]\n  approvals_recheck_minutes: 90  # fim de semana\n", 90)):
            with self.subTest(block=block):
                self.p, self.clock = self.project(), NOW
                self.waiting(block)
                self.clock = NOW + minutes * MINUTE - SECOND
                self.assert_no_work(self.next(), msg="um segundo antes")
                for late in (SECOND, 0 * SECOND):  # por último, o instante exato em que o prazo se completa
                    self.clock = NOW + minutes * MINUTE + late
                    self.assert_checks("SPEC-0001", msg=f"{late} depois do prazo")
                self.assert_no_work(self.checked(), msg="conferido outra vez")
                self.clock += minutes * MINUTE - SECOND
                self.assert_no_work(self.next(), msg="o prazo recomeça na nova conferência")

    def test_a_change_in_who_waits_asks_for_a_new_check(self):
        """SPEC-0128:UT-09 — espera que cresce ou diminui não é a que foi conferida."""
        with self.subTest("uma a mais"):
            self.waiting()
            self.assertEqual(self.command(self.p, "stop", "--by", "ana").returncode, 0)
            self.p.set("SPEC-0002", status="implemented")
            self.started(scope=("SPEC-0001", "SPEC-0002"))
            self.assert_no_work(self.checked(), "SPEC-0001")
            self.wait("SPEC-0002")
            self.assert_checks("SPEC-0001", "SPEC-0002")
        with self.subTest("uma a menos"):
            self.p = self.project()
            self.waiting(scope=("SPEC-0001", "SPEC-0002"))
            self.approved("SPEC-0001")
            self.p.set("SPEC-0001", status="implemented")
            self.assert_checks("SPEC-0002")

    def test_the_note_belongs_to_one_mandate(self):
        """SPEC-0128:UT-09 — a conferência feita num mandato não vale para o seguinte, com as mesmas specs."""
        self.waiting()
        self.assertEqual(self.command(self.p, "stop", "--by", "ana").returncode, 0)
        self.assertEqual(self.checked()["reason"], "stopped", "sem mandato ativo, a opção não muda a resposta")
        self.started()
        self.assertEqual(self.assert_checks("SPEC-0001")["mandate"], "MAND-0002")

    def tree(self, p: Repo) -> str:
        return git(p.root, "status", "--porcelain", "--untracked-files=all")

    def notes(self, before=()) -> list:
        """Os arquivos novos na pasta do git, fora os que o próprio git atualiza ao ler o estado."""
        root = self.p.root / ".git"
        return sorted(path for path in root.rglob("*") if path.is_file() and path not in before and path.name != "index")

    def test_the_note_stays_out_of_the_tree(self):
        """SPEC-0128:UT-09 — a anotação fica em `sdd/`, na pasta do git: a árvore não muda, na principal e numa worktree."""
        self.wait("SPEC-0001")
        self.started()
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-qm", "docs(specs): mandato")
        for label, p in (("principal", self.p), ("worktree", self.worktree(self.p, "entrega"))):
            with self.subTest(label):
                before, known = files(p.root), self.notes()
                self.assert_checks("SPEC-0001", p=p)
                self.assertEqual(self.notes(known), [], "o `next` sem a opção só lê")
                self.assert_no_work(self.checked(p), "SPEC-0001")
                self.assert_no_work(self.next(p), "SPEC-0001")
                self.assertEqual((self.tree(p), files(p.root)), ("", before))
                new = self.notes(known)
                self.assertTrue(new, "a conferência ficou anotada na pasta do git")
                for path in new:
                    self.assertIn("sdd", path.relative_to(self.p.root / ".git").parts)
                for path in new:  # a worktree seguinte começa sem anotação, seja ela da worktree ou do repositório
                    path.unlink()

    def test_a_damaged_note_counts_as_not_checked(self):
        """SPEC-0128:UT-09 — anotação estragada: manda conferir de novo, sem traceback, e a próxima conferência vale."""
        known = self.notes()
        self.waiting()
        new = [path for path in self.notes(known) if "sdd" in path.parts]
        self.assertTrue(new, "preparo do teste: há uma anotação")
        good = {path: path.read_bytes() for path in new}
        contents = {"vazia": b"", "lixo": b"lixo\n", "não é texto": b"\xff\xfe\x00\x9d", "objeto vazio": b"{}", "lista": b"[]",
                    "nulo": b"null", "número": b"7", "campos de outro tipo": b'{"mandate": 1, "specs": 2, "at": [], "until": {}}'}
        for label, content in {**contents, "pela metade": None}.items():
            with self.subTest(label):
                for path, old in good.items():
                    path.write_bytes(old[:len(old) // 2] if content is None else content)
                self.assert_checks("SPEC-0001", msg=label)
                self.assert_no_work(self.checked(), "SPEC-0001", msg=label)
                self.assert_no_work(self.next(), "SPEC-0001", msg=label)

    def without_a_place(self) -> dict:
        """{por que a conferência não pode ser anotada: o preparo}, com a SPEC-0001 à espera e o mandato ativo."""
        folder = self.p.root / ".git/sdd"

        def note_as_folder():
            known = self.notes()
            self.checked()
            new = [path for path in self.notes(known) if "sdd" in path.parts]
            self.assertTrue(new, "preparo do teste: há uma anotação")
            for path in new:
                path.unlink()
                path.mkdir()

        def old_note_read_only():
            known = self.notes()
            self.checked()
            for path in self.notes(known):
                self.deny(path, 0o444)
            self.deny(folder, 0o555)
            self.clock += 31 * MINUTE

        cases = {"sem git": lambda: (self.p.root / ".git").rename(self.p.root.parent / "sem-git"),
                 "sdd é um arquivo": lambda: folder.write_text("não é uma pasta\n", encoding="utf-8"),
                 "sdd é um link quebrado": lambda: folder.symlink_to("nao-existe/sdd"),
                 "pasta no lugar do arquivo": note_as_folder}
        if not AS_ROOT:
            cases.update({"pasta do git sem escrita": lambda: self.deny(self.p.root / ".git", 0o555),
                          "anotação vencida que não pode ser trocada": old_note_read_only})
        return cases

    def test_without_a_place_for_the_note_it_never_asks_to_check(self):
        """SPEC-0128:UT-09 — sem poder anotar, com ou sem a opção, responde como já conferido e diz por quê; nada muda na árvore."""
        for label in self.without_a_place():
            for draft in (False, True):
                for option in (False, True):
                    with self.subTest(label, draft=draft, option=option):
                        self.p, self.clock = self.project(), NOW
                        self.wait("SPEC-0001")
                        if draft:
                            self.draft("SPEC-0002")
                        self.started(scope=("SPEC-0001", "SPEC-0002") if draft else ("SPEC-0001",))
                        self.without_a_place()[label]()
                        before = files(self.p.root)
                        for _ in range(2):
                            data = self.checked() if option else self.next()
                            if draft:
                                self.assert_writes("SPEC-0002", data, label)
                            else:
                                self.assert_no_work(data, "SPEC-0001", msg=label)
                            told = f"{data.get('detail', '')} {data.get('step', '')}"
                            self.assertIn("SPEC-0001", told, "diz quais specs esperam")
                            self.assertRegex(told, r"(?i)anota|gravar|gravad", "diz que a conferência não ficou anotada")
                        self.assertEqual(files(self.p.root), before)

    @contextmanager
    def another_process(self, race: str, times: int):
        """Outro `mandate next` mexe na pasta da anotação nas primeiras `times` vezes em que este a cria. Devolve quantas foram.
        "some": apaga a pasta vazia logo depois de criada. "já existia": a criação falha porque ela existe, e ela some em seguida."""
        folder, seen_races = self.p.root / ".git/sdd", []
        make = {Path: Path.mkdir, os: os.mkdir}

        def racing(owner):
            def mkdir(path, *args, **options):
                here = os.path.realpath(path) == os.path.realpath(folder)
                self.assertLess(len(seen_races), 1000, "tenta sem parar")
                if here and race == "já existia" and len(seen_races) < times:
                    seen_races.append(race)
                    raise FileExistsError(17, "File exists", str(path))
                make[owner](path, *args, **options)
                if here and race == "some" and len(seen_races) < times and folder.is_dir() and not any(folder.iterdir()):
                    seen_races.append(race)
                    folder.rmdir()
            return mkdir

        with mock.patch.object(Path, "mkdir", racing(Path)), mock.patch.object(os, "mkdir", racing(os)):
            yield seen_races

    def test_another_process_in_the_folder_does_not_change_the_answer(self):
        """SPEC-0128:UT-09 — a pasta que outro `mandate next` apagou some uma vez: a resposta é a de quando nada some."""
        for race in ("some", "já existia"):
            for draft in (False, True):
                for option in (False, True):
                    with self.subTest(race, draft=draft, option=option):
                        self.p = self.project()
                        self.wait("SPEC-0001")
                        if draft:
                            self.draft("SPEC-0002")
                        self.started(scope=("SPEC-0001", "SPEC-0002") if draft else ("SPEC-0001",))
                        folder = self.p.root / ".git/sdd"
                        self.assertFalse(folder.exists(), "preparo do teste")
                        with self.another_process(race, times=1) as races:
                            data = self.checked() if option else self.next()
                        self.assertEqual(len(races), 1, "preparo do teste: a pasta sumiu uma vez")
                        noted = [path for path in folder.rglob("*") if path.is_file()] if folder.exists() else []
                        self.assertEqual(len(noted), int(option), "a conferência ficou anotada, e nada além dela")
                        for path in noted:
                            path.unlink()
                        self.assertEqual(data, self.checked() if option else self.next())
                        if not option:
                            self.assert_checks("SPEC-0001")

    def test_a_folder_that_always_vanishes_does_not_loop(self):
        """SPEC-0128:UT-09 — (guarda) se nunca der para gravar, para e diz por quê, sem tentar para sempre."""
        for race in ("some", "já existia"):
            for option in (False, True):
                with self.subTest(race, option=option):
                    self.p = self.project()
                    self.wait("SPEC-0001")
                    self.started()
                    with self.another_process(race, times=1000) as races:
                        data = self.checked() if option else self.next()
                    self.assertTrue(races, "preparo do teste")
                    self.assert_no_work(data, "SPEC-0001")
                    self.assertRegex(data["detail"], r"(?i)anota|gravar|gravad")

    def test_the_note_is_of_the_mandate_and_not_of_its_number(self):
        """SPEC-0128:UT-09 — (guarda) apagado o último mandato, o seguinte tem o mesmo número, e a conferência não vale nele."""
        self.waiting()
        (self.p.root / test_mandate.MANDATE).unlink()
        self.clock = NOW + MINUTE
        self.assertEqual(self.started().name, "MAND-0001.md", "preparo do teste")
        self.assert_checks("SPEC-0001")

    def test_a_note_from_the_future_does_not_count(self):
        """SPEC-0128:UT-09 — (guarda) o relógio voltou: a conferência com hora à frente de agora não vale."""
        self.wait("SPEC-0001")
        self.started()
        self.clock = NOW + 2 * HOUR
        self.assert_no_work(self.checked())
        self.clock = NOW + 2 * HOUR - MINUTE
        self.assert_checks("SPEC-0001")

    def test_an_agent_that_follows_the_answers_always_stops(self):
        """SPEC-0128:UT-09 — com a pessoa em silêncio, quem segue `next` confere, escreve o rascunho, confere e para."""
        self.wait("SPEC-0001")
        self.draft("SPEC-0002")
        self.started(scope=("SPEC-0001", "SPEC-0002"))
        kinds = []
        while len(kinds) < 10:
            data = self.next()
            kinds.append(data.get("kind", data["action"]))
            if data["action"] == "stop":
                break
            if data["kind"] == "check_approvals":
                self.checked()
            elif data["kind"] == "write_spec":
                pass_until(self.p.path(data["spec"]), "G1")
        self.assertEqual(kinds, ["check_approvals", "write_spec", "check_approvals", "stop"])
        self.assertEqual([front(self.p, sid)["status"] for sid in ("SPEC-0001", "SPEC-0002")], ["proposed"] * 2)

    def test_the_time_can_be_configured(self):
        """SPEC-0128:UT-09 — `approvals_recheck_minutes` sozinho vale, e a ordem das dúvidas segue a padrão."""
        self.config(self.p, "autonomy:\n  approvals_recheck_minutes: 45\n")
        self.assert_valid()
        self.started()
        self.assertEqual(self.assert_works_on("SPEC-0001")["doubts"]["sources"], DEFAULT_SOURCES)

    def test_an_invalid_time_is_refused(self):
        """SPEC-0128:UT-09 — tempo que não é um número inteiro de minutos acima de zero: exit 2 no `start`, erro no `validate`."""
        for value in BAD_MINUTES:
            with self.subTest(value=value):
                self.p = self.project()
                self.config(self.p, f"autonomy:\n  approvals_recheck_minutes: {value}\n")
                out = self.start()
                self.assert_refused(out, files(self.p.root))
                self.assertIn("approvals_recheck_minutes", out.stderr)
                errors = self.errors()
                self.assertTrue(errors, "o `validate` reprova")
                for line in errors:
                    self.assertIn("approvals_recheck_minutes", line)
                    self.assertNotIn("desconhecida", line, "a chave existe; o valor é que não vale")

    # ------------------------------------------------------------ UT-10: contrato e mandato

    def test_a_contract_changed_without_amendment_is_skipped(self):
        """SPEC-0128:UT-10 — contrato diferente do aprovado vai para `skipped`; com a emenda aprovada, a spec volta."""
        for status in ("approved", "in-progress"):
            with self.subTest(status=status):
                self.p = self.project()
                self.wait("SPEC-0001")
                self.approved("SPEC-0001")
                self.p.set("SPEC-0001", status=status)
                self.started(scope=("SPEC-0001", "SPEC-0002"))
                self.assert_works_on("SPEC-0001", msg="contrato igual ao aprovado")
                self.p.edit("SPEC-0001", *CONTRACT_EDITS["full"]["o Mapa de Comportamentos"])
                self.assertRegex(self.why(self.assert_works_on("SPEC-0002"), "SPEC-0001"), r"(?i)contrato|emenda")
                self.amend("SPEC-0001", "decidido pelo Architect")
                self.assertRegex(self.why(self.assert_works_on("SPEC-0002"), "SPEC-0001"), r"(?i)contrato|emenda")
                self.amend("SPEC-0001", "ana, 2026-03-10")
                self.assertEqual(self.assert_works_on("SPEC-0001")["skipped"], [])

    def test_alone_in_the_scope_it_stops(self):
        """SPEC-0128:UT-10 — se só há a spec com contrato alterado, `no_work`: ela não é espera de H1 nem rascunho."""
        self.wait("SPEC-0001")
        self.approved("SPEC-0001")
        self.p.edit("SPEC-0001", *CONTRACT_EDITS["full"]["um teste do plano"])
        self.started()
        self.assertRegex(self.why(self.assert_no_work(self.next()), "SPEC-0001"), r"(?i)contrato|emenda")


# ---------------------------------------------------------------- UT-02 e UT-03: a configuração

class ConfigTest(ApprovalTest):
    def test_the_policies_of_today_do_not_change(self):
        """SPEC-0128:UT-03 — (guarda) `chat` é o padrão e `pr-approval` só avisa de quem falta `approved_via`; outra é erro."""
        expected = self.p.run("validate").stdout
        self.config(self.p, "h1_policy: chat\n")
        self.assertEqual(self.p.run("validate").stdout, expected)
        self.p.set("SPEC-0002", approved_via='PR #12')
        self.config(self.p, "h1_policy: pr-approval\n")
        out = self.p.run("validate").stdout
        self.assert_valid()
        warned = re.findall(r"(?m)^WARN +(SPEC-\d{4}): .*approved_via", out)
        self.assertEqual(warned, ["SPEC-0001", "SPEC-0003", "SPEC-0004", "SPEC-0005", "SPEC-0006"])
        self.config(self.p, "h1_policy: silencio\n")
        self.assertRegex("\n".join(self.errors()), "h1_policy.*silencio")

    def test_the_approval_by_comment_is_a_policy(self):
        """SPEC-0128:UT-02 — `pr-comment` com `approvers` é aceito pelo `validate`, e o link do comentário fica gravado."""
        self.config(self.p, f"h1_policy: pr-comment\n{APPROVERS}")
        self.assert_valid()
        self.wait("SPEC-0001")
        self.approved("SPEC-0001", via=LINK)
        self.assertEqual(front(self.p, "SPEC-0001")["approved_via"], LINK)
        self.assert_valid()

    def test_the_approval_by_comment_needs_approvers(self):
        """SPEC-0128:UT-03 — `pr-comment` sem `approvers`, ou com a lista vazia, é erro: nenhum comentário poderia valer."""
        for label, block in (("sem a chave", ""), ("lista vazia", "approvers: []\n"), ("chave sem valor", "approvers:\n")):
            with self.subTest(label):
                self.config(self.p, f"h1_policy: pr-comment\n{block}")
                errors = self.errors()
                self.assertTrue(errors, "o `validate` reprova")
                for line in errors:
                    self.assertRegex(line, r"sdd-config.*approvers", "o erro é a falta de `approvers`, e não a política")

    def test_an_empty_list_is_the_same_as_no_list(self):
        """SPEC-0128:UT-03 — nas outras políticas, `approvers: []` vale como não declarada: qualquer nome aprova."""
        for policy in ("", "h1_policy: chat\n", "h1_policy: pr-approval\n"):
            with self.subTest(policy=policy):
                self.p = self.project()
                self.config(self.p, f"{policy}approvers: []\n")
                self.assert_valid()
                self.wait("SPEC-0001")
                self.approved("SPEC-0001", by="carla", via=LINK)
                self.p.edit("SPEC-0001", *CONTRACT_EDITS["full"]["o bloco do contrato"])
                self.amend("SPEC-0001", "carla, 2026-03-10")
                self.assert_valid("na emenda também")

    def test_malformed_approvers_are_an_error(self):
        """SPEC-0128:UT-03 — `approvers` malformado é erro do sdd-config no `validate`, que diz a chave."""
        for label, block in BAD_APPROVERS.items():
            with self.subTest(label):
                self.config(self.p, block)
                errors = self.errors()
                self.assertTrue(errors, "o `validate` reprova")
                for line in errors:
                    self.assertRegex(line, r"sdd-config.*approvers")

    def test_malformed_approvers_fail_the_validate_of_one_spec(self):
        """SPEC-0128:UT-03 — (guarda) `validate SPEC-X`, que o G0 usa, também acusa `approvers` malformado."""
        for label, block in BAD_APPROVERS.items():
            with self.subTest(label):
                self.config(self.p, block)
                out = self.cli(self.p, "validate", "SPEC-0001")
                self.assertEqual(out.returncode, 1, seen(out))
                self.assertRegex(out.stdout, r"(?m)^ERROR.*sdd-config.*approvers")

    def test_the_template_shows_the_new_keys(self):
        """SPEC-0128:UT-09 — o modelo do sdd-config explica `pr-comment`, `approvers` e o tempo de 30 minutos."""
        template = (SKILL / "references/sdd-config.template.yml").read_text(encoding="utf-8")
        for words in (r"\bpr-comment\b", r"\bapprovers\b", r"\bapprovals_recheck_minutes: 30\b"):
            self.assertRegex(template, words)
        self.assertEqual(sg.parse_yaml_subset(template)["h1_policy"], "chat", "o padrão não muda")


# ---------------------------------------------------------------- UT-08: o guia

class GuideTest(unittest.TestCase):
    def assert_says(self, text: str, what: str, *words):
        """Todas as palavras num mesmo parágrafo ou item de lista."""
        blocks = re.split(r"\n\s*\n|\n(?=\s*(?:[-*]|\d+\.) )", text)
        self.assertTrue(any(all(re.search(word, block, re.IGNORECASE) for word in words) for block in blocks), f"falta: {what}")

    def test_the_github_guide_has_the_conditions(self):
        """SPEC-0128:UT-08 — o guia traz as três condições do comentário que vale, a proibição e o registro com o link."""
        path = SKILL / "references/approvals/github.md"
        self.assertTrue(path.is_file(), "o guia do GitHub existe")
        text = path.read_text(encoding="utf-8")
        never = r"\b(never|nunca|must not|não)\b"
        self.assert_says(text, "quem comenta está em `approvers`", r"\bapprovers\b", r"\b(author|autor|login|quem|who)")
        self.assert_says(text, "o texto exato, com a spec", r"\b(exact|exato|exatamente|exactly)", r"Aprovado SPEC-")
        self.assert_says(text, "só `Aprovado` quando o PR tem uma spec só", r"[`\"]Aprovado[`\"]", r"\b(one|single|uma|única)\b")
        self.assert_says(text, "posterior ao último commit da spec", r"\b(after|later|newer|posterior|depois)", r"\b(last|latest|último)\b",
                         r"\bcommit")
        self.assert_says(text, "o agente nunca escreve a aprovação", never, r"\b(write|post|comment|escrev|comenta|public)", r"\b(agente?|you|você)\b",
                         r"aprov|approv")
        self.assertRegex(text, r"approve SPEC-\S+.*--via", "o comando que registra a aprovação, com o link")

    def test_the_github_guide_closes_the_gaps(self):
        """SPEC-0128:UT-08 — IDs fora do título e do corpo do PR, comentário feito por app não vale, `approvers` desde o começo."""
        text = (SKILL / "references/approvals/github.md").read_text(encoding="utf-8")
        self.assert_says(text, "IDs fora do título e do corpo do PR", r"\b(title|título)\b", r"\b(body|corpo)\b", r"\bIDs?\b",
                         r"\b(out|never|don't|not|fora|não|nunca)\b")
        self.assert_says(text, "comentário feito por um app não vale", r"\b(apps?|bots?)\b", r"\b(comment|comentário)")
        self.assert_says(text, "declarar `approvers` desde o começo", r"\bapprovers\b",
                         r"from the (start|beginning)|from day one|before the first|up front|desde o (começo|início)")

    def test_the_skill_points_to_the_commands(self):
        """SPEC-0128:UT-08 — o SKILL.md apresenta `brief`, `approve`, o guia e a opção que encerra a espera."""
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for words in (r"\bbrief\b", r"\bapprove SPEC-", r"references/approvals/", r"--approvals-checked"):
            self.assertRegex(skill, words)

    def test_the_guide_belongs_to_the_approval_by_comment(self):
        """SPEC-0128:UT-08 — no SKILL.md, `references/approvals/` é da política `pr-comment`, e não de `pr-approval`."""
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        sentences = [text for text in re.split(r"(?<=[.;])\s+", skill) if "references/approvals/" in text]
        self.assertTrue(any("pr-comment" in text for text in sentences), sentences)
        self.assertEqual([text for text in sentences if "pr-approval" in text], [])


# ---------------------------------------------------------------- IT-01

class ApprovalCycleTest(ApprovalTest):
    def test_only_the_changed_contract_is_accused(self):
        """SPEC-0128:IT-01 — em processos de verdade: aprova duas, muda o contrato de uma, e o `validate` acusa só ela."""
        self.wait("SPEC-0001", "SPEC-0002")
        root = self.p.root
        out = process(root, "brief")
        self.assertEqual(out.returncode, 0, seen(out))
        for sid in ("SPEC-0001", "SPEC-0002"):
            self.assertIn(sid, out.stdout)
        out = process(root, "approve", "SPEC-0001", "SPEC-0002", "--by", "ana", "--via", LINK)
        self.assertEqual(out.returncode, 0, seen(out))
        out = process(root, "validate")
        self.assertEqual(out.returncode, 0, seen(out))
        self.p.edit("SPEC-0002", *CONTRACT_EDITS["full"]["o Mapa de Comportamentos"])
        out = process(root, "validate")
        self.assertEqual(out.returncode, 1, seen(out))
        errors = [line for line in out.stdout.splitlines() if line.startswith("ERROR")]
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("SPEC-0002", errors[0])
        self.assertEqual(process(root, "validate", "SPEC-0001").returncode, 0)
        self.assertEqual(process(root, "validate", "SPEC-0002").returncode, 1)

    def test_in_private_mode_nothing_reaches_the_team_repository(self):
        """SPEC-0128:IT-01 — no modo privado, a aprovação é versionada no spec_root e nada aparece no repositório do time."""
        p = PrivateProject(self.tmp / "privado")
        sid = p.new("full", "Carrinho")
        ready(p, sid)
        self.wait(sid, p=p)
        self.assertIn(sid, self.cli(p, "brief").stdout)
        until = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) + 2 * HOUR
        self.assertEqual(self.start(p, until=until).returncode, 0, "preparo do teste")

        def clean():
            self.assertEqual(git(p.e.spec_root, "status", "--porcelain"), "", "nada solto no spec_root")
            self.assertEqual((p.e.repo_status(), sorted(files(p.e.repo))), ("", ["README.md"]), "nada no repositório do time")

        self.assert_checks(sid, p=p)
        self.assert_no_work(self.checked(p), sid)
        self.assertEqual([path for path in (p.e.repo / ".git").rglob("*") if "sdd" in path.name], [], "nem na pasta do git do time")
        self.assert_no_work(self.next(p), sid)
        clean()
        self.approved(sid, p=p, via=LINK)
        clean()
        self.assertEqual((front(p, sid)["status"], front(p, sid)["approved_via"]), ("approved", LINK))
        self.assert_works_on(sid, p)
        p.edit(sid, *CONTRACT_EDITS["full"]["o Mapa de Comportamentos"])
        self.assertEqual(p.run("validate", sid).returncode, 1)
        self.assertRegex(self.why(self.next(p), sid), r"(?i)contrato|emenda")


if __name__ == "__main__":
    unittest.main()
