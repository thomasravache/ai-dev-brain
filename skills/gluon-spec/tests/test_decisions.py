"""Decisões do agente e relatório de volta (SPEC-0129): `mandate decide | confirm | revert | report`, `pr` e o merge.

Run: python3 -m unittest discover -s skills/gluon-spec/tests -p test_decisions.py

O projeto, o relógio (`self.clock`, no lugar de `spec_graph.now()`) e os ajudantes são os do test_mandate.py e do
test_approvals.py. `decide` grava uma decisão válida, salvo o que o teste trocar, e devolve o DEC-NN.

O que o contrato não fixa e os testes combinam:
- a tabela fica numa seção com "Decisões" no título, uma linha por decisão, com o DEC-NN na primeira coluna; as outras
  colunas são livres, e os testes só procuram os valores na linha;
- mandato ativo só em outra worktree: `decide` grava nele, onde ele está;
- caminho absoluto ou com `..` é recusado mesmo quando aponta para dentro do projeto;
- "não dá para desfazer" e "Nenhum." também contam como `--undo` ausente;
- `revert` confere `approvers` como o `confirm`, e decisão já confirmada não é revertida;
- com worktree que não dá para ler, `mandate next` não manda fazer o merge: pode haver decisão pendente nela;
- `report` sem ID mostra também a decisão pendente de um mandato anterior: ela ainda espera a pessoa;
- `padrao` também recusa um link simbólico que leva a `.git/` ou `docs/mandates/`;
- com o mandato encerrado em outra cópia, `mandate next` desta também não manda fazer o merge;
- espera de zero dia pelo H1 não é tempo parado, e spec entregue antes do dia do mandato não entra em "Pronto".
"""
import datetime as dt
import json
import os
import re
import shlex
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_mandate
from test_approvals import APPROVERS, CONTRACT_EDITS, LINK, ApprovalTest, change
from test_mandate import (
    AS_ROOT,
    AUTOMATIC_H2,
    CONTINUE_KEYS,
    DAY,
    HOUR,
    NOW,
    SECOND,
    UNTIL,
    PrivateProject,
    files,
    git,
    ready,
    seen,
)
from test_spec_graph import SKILL, sg

FIRST, SECOND_SPEC, OUTSIDE = "SPEC-0001", "SPEC-0002", "SPEC-0003"
QUESTION, CHOICE = "Qual moeda usar no total?", "usar o real"
WHY, UNDO = "o README já mostra preços em real", "trocar a constante da moeda e rodar os testes"
DOCS_LINK = "https://docs.example.org/moedas"
BLOCKS = ("precisa de você", "pronto", "andamento", "tempo parado")
DEC_RE = re.compile(r"\bDEC-\d{2,}\b")
MISSING_RE = re.compile(r"invalid choice: '(?:decide|confirm|revert|report)'")

# Cada base com uma fonte que a atende: {rótulo: opções do `decide`}.
GOOD = {
    "adr com ADR aceito": {"base": "adr", "source": ["ADR-0001"]},
    "adr com spec aprovada": {"base": "adr", "source": [SECOND_SPEC]},
    "padrao com arquivo": {"base": "padrao", "source": ["README.md"]},
    "padrao com pasta": {"base": "padrao", "source": ["docs/specs"]},
    "padrao com convenção do atlas": {"base": "padrao", "source": ["atlas:nomes-de-moeda"]},
    "padrao com duas fontes": {"base": "padrao", "source": ["README.md", "atlas:nomes-de-moeda"]},
    "pesquisa": {"base": "pesquisa", "source": [DOCS_LINK], "option": ["real", "dólar"]},
    "pesquisa com http e três opções": {"base": "pesquisa", "source": ["http://example.org/a", DOCS_LINK],
                                        "option": ["real", "dólar", "euro"]},
    "recomendada": {"base": "recomendada", "source": [], "why": "nenhum ADR, padrão ou artigo trata de moeda"},
}

# O que não prova a decisão: {rótulo: (opções do `decide`, o que a recusa diz)}.
UNPROVEN = {
    "sem a base": ({"base": None}, r"based-on"),
    "base vazia": ({"base": ""}, r"(?i)based-on|base"),
    "base desconhecida": ({"base": "palpite"}, r"palpite"),
    "adr sem fonte": ({"base": "adr", "source": []}, r"(?i)source|fonte"),
    "adr proposto": ({"base": "adr", "source": ["ADR-0002"]}, r"ADR-0002"),
    "adr substituído": ({"base": "adr", "source": ["ADR-0003"]}, r"ADR-0003"),
    "adr inexistente": ({"base": "adr", "source": ["ADR-9999"]}, r"ADR-9999"),
    "adr com um bom e um proposto": ({"base": "adr", "source": ["ADR-0001", "ADR-0002"]}, r"ADR-0002"),
    "adr com caminho": ({"base": "adr", "source": ["README.md"]}, r"README\.md"),
    "spec sem H1": ({"base": "adr", "source": ["SPEC-0005"]}, r"SPEC-0005"),
    "spec aprovada sem dizer por quem": ({"base": "adr", "source": ["SPEC-0006"]}, r"SPEC-0006"),
    "spec inexistente": ({"base": "adr", "source": ["SPEC-9999"]}, r"SPEC-9999"),
    "padrao sem fonte": ({"base": "padrao", "source": []}, r"(?i)source|fonte"),
    "fonte vazia": ({"base": "padrao", "source": [""]}, r"(?i)source|fonte"),
    "fonte só com espaço": ({"base": "padrao", "source": ["  "]}, r"(?i)source|fonte"),
    "caminho inexistente": ({"base": "padrao", "source": ["src/nada.py"]}, r"src/nada\.py"),
    "caminho bom e um inexistente": ({"base": "padrao", "source": ["README.md", "src/nada.py"]}, r"src/nada\.py"),
    "caminho absoluto de fora": ({"base": "padrao", "source": ["/"]}, r"(?i)source|fonte|caminho"),
    "caminho que sobe": ({"base": "padrao", "source": ["../fora.txt"]}, r"fora\.txt"),
    "caminho que sobe no meio": ({"base": "padrao", "source": ["docs/../../fora.txt"]}, r"fora\.txt"),
    "caminho que sobe e volta": ({"base": "padrao", "source": ["docs/../README.md"]}, r"README\.md"),
    "link que sai do projeto": ({"base": "padrao", "source": ["atalho.txt"]}, r"atalho\.txt"),
    "arquivo por uma pasta que sai do projeto": ({"base": "padrao", "source": ["pasta-de-fora/fora.txt"]}, r"fora\.txt"),
    "link quebrado": ({"base": "padrao", "source": ["quebrado.txt"]}, r"quebrado\.txt"),
    "convenção sem nome": ({"base": "padrao", "source": ["atlas:"]}, r"atlas:"),
    "padrao com link da web": ({"base": "padrao", "source": [DOCS_LINK]}, r"docs\.example\.org"),
    "pesquisa sem fonte": ({"base": "pesquisa", "source": [], "option": ["real", "dólar"]}, r"(?i)source|fonte|link"),
    "pesquisa sem link": ({"base": "pesquisa", "source": ["li num artigo"], "option": ["real", "dólar"]}, r"(?i)link|http"),
    "pesquisa com link pela metade": ({"base": "pesquisa", "source": ["https://"], "option": ["real", "dólar"]}, r"(?i)link|http"),
    "pesquisa com outro esquema": ({"base": "pesquisa", "source": ["file:///etc/hosts"], "option": ["real", "dólar"]},
                                   r"(?i)link|http"),
    "pesquisa sem opção": ({"base": "pesquisa", "source": [DOCS_LINK]}, r"(?i)option|opç"),
    "pesquisa com uma opção": ({"base": "pesquisa", "source": [DOCS_LINK], "option": ["real"]}, r"(?i)option|opç"),
    "pesquisa com opções iguais": ({"base": "pesquisa", "source": [DOCS_LINK], "option": ["real", "real"]}, r"(?i)option|opç"),
    "pesquisa com opções iguais, fora o espaço": ({"base": "pesquisa", "source": [DOCS_LINK], "option": ["real", " real "]},
                                                  r"(?i)option|opç"),
    "pesquisa com uma opção em branco": ({"base": "pesquisa", "source": [DOCS_LINK], "option": ["real", " "]},
                                         r"(?i)option|opç"),
    "recomendada com fonte": ({"base": "recomendada", "source": ["README.md"]}, r"(?i)source|fonte"),
    "sem pergunta": ({"question": " "}, r"(?i)question|pergunta"),
    "sem escolha": ({"choice": " "}, r"(?i)choice|escolha"),
    "sem o porquê": ({"why": " "}, r"(?i)why|porqu"),
}

NO_UNDO = (None, "", "   ", "nenhum", "Nenhum", "NENHUM", " nenhum ", "Nenhum.", "n/a", "N/A", "não dá", "Não dá", "NÃO DÁ",
           "não dá para desfazer")

# `--undo` que, sem pontuação nem caractere invisível, não diz como desfazer.
DISGUISED_NO_UNDO = ("-", "...", "?", "nenhum\u200b", "nen\u200bhum", "N.A.", "n/a (não aplicável)", "não aplicável", "não é reversível",
                     "não se desfaz", "a definir", "pendente", "&nbsp;", "<!-- -->")
REAL_UNDO = ("reverter o commit (`git revert`) e rodar os testes.", "é só reverter a migração nº 3!", "voltar o status para pendente",
             "voltar à opção anterior: “dólar”", "trocar a constante; não há dado para migrar")

# O limite do `--undo` e os textos repetidos que uma expressão regular descuidada leva anos para recusar.
UNDO_LIMIT = 500
SLOW_UNDO = ("nada como desfazer ", "sem jeito de desfazer ")
SLOW = 10  # segundos para o processo inteiro: a regra é 1, e a máquina da CI pode estar ocupada

# Duas opções que a pessoa leria como a mesma.
SAME_OPTIONS = {
    "espaço invisível no fim": ("real", "real\u200b"),
    "espaço invisível no meio": ("real", "re\u200bal"),
    "seletor de variação": ("real", "real\ufe0f"),
    "largura total": ("real", "ｒｅａｌ"),
    "ponto final": ("real", "real."),
    "aspas": ("real", '"real"'),
    "aspas curvas": ("real", "“real”"),
    "maiúsculas": ("real", "REAL"),
    "acento composto e decomposto": ("d\u00f3lar", "do\u0301lar"),
}

# Textos do agente que tentam virar outra linha, outra coluna ou sumir com o resto.
TRICKS = {
    "barra": "real | dólar || euro |",
    "barra escapada": "real \\| dólar \\",
    "quebra de linha": "real\nsegunda linha\r\nterceira",
    "outra linha da tabela": "real\n| DEC-77 | SPEC-0002 | forjada | confirmada | bruno |",
    "fim da linha e outra linha": "real |\n| DEC-77 | SPEC-0002 | forjada | confirmada | bruno |\n",
    "título": "real\n## Pronto\n- SPEC-0002 entregue, PR #99",
    "cores do terminal": "real\x1b[2K\x1b[1A\x1b[32m confirmada\x1b[0m\r",
    "separadores do Unicode": "real\u2028| DEC-77 | forjada |\x85fim",
    "caractere invisível": "re\u200bal\u202eodamrifnoc",
    "comentário que não fecha": "real <!-- e o resto some",
    "cerca de código": "real\n```\ncerca",
    "frontmatter": "real\n---\nstatus: stopped\n---",
    "marcador por preencher": "real {{moeda}}",
}


def setUpModule():
    test_mandate.setUpModule()


def tearDownModule():
    test_mandate.tearDownModule()


# ---------------------------------------------------------------- apoio

def mandate_path(p, number=1) -> Path:
    return p.root / f"docs/mandates/MAND-{number:04d}.md"


def table(text: str) -> dict:
    """{DEC-NN: as células} da tabela "Decisões" do mandato, na ordem do arquivo."""
    found = {}
    for heading, content in sg.parse_sections(sg.split_frontmatter(text)[1]):
        if "decis" in heading.lower():
            for header, rows in sg.parse_tables(content):
                for row in rows:
                    assert len(row) == len(header), f"linha com colunas a mais ou a menos: {row}\n{text}"
                    assert row[0] not in found, f"{row[0]} repetido\n{text}"
                    found[row[0]] = [sg.cell_text(cell) for cell in row]
    return found


def set_gate(p, sid: str, gate: str, date: str, status="PASS", evidence="preparado pelo teste"):
    change(p, sid, lambda text: re.sub(rf"(?m)^\| ({gate} [^|]*)\|.*$", rf"| \1| {status} | {evidence} | {date} |", text, count=1))


def unprintable(text: str) -> list:
    return [c for c in text if c != "\n" and not c.isprintable()]


class DecisionTest(ApprovalTest):
    def mandate(self, p, *args):
        """`mandate <ação>`; a ação que ainda não existe reprova o teste com essa explicação."""
        out = self.command(p or self.p, *args)
        self.assertIsNone(MISSING_RE.search(out.stderr), f"`mandate {args[0]}` ainda não existe em spec_graph.py")
        self.assertNotIn("Traceback", out.stderr, seen(out))
        return out

    def try_decide(self, p=None, sid=FIRST, base="padrao", source=("README.md",), option=(), question=QUESTION, choice=CHOICE,
                   why=WHY, undo=UNDO):
        """`mandate decide` com as opções do teste; um `None` tira a opção."""
        options = [("spec", sid), ("question", question), ("choice", choice), ("why", why), ("undo", undo), ("based-on", base)]
        options += [("source", value) for value in source] + [("option", value) for value in option]
        return self.mandate(p, "decide", *(f"--{name}={value}" for name, value in options if value is not None))

    def decide(self, p=None, **options) -> str:
        out = self.try_decide(p, **options)
        self.assertEqual(out.returncode, 0, f"um `decide` válido sai com 0{seen(out)}")
        found = DEC_RE.findall(out.stdout)
        self.assertTrue(found, f"a saída diz o número da decisão{seen(out)}")
        return found[0]

    def confirm(self, *ids, p=None, by="bruno", via=None):
        return self.mandate(p, "confirm", *ids, f"--by={by}", *([f"--via={via}"] if via is not None else []))

    def confirmed(self, *ids, **options):
        out = self.confirm(*ids, **options)
        self.assertEqual(out.returncode, 0, f"um `confirm` válido sai com 0{seen(out)}")
        return out

    def revert(self, dec: str, p=None, by="bruno", reason="prefiro o dólar"):
        return self.mandate(p, "revert", dec, f"--by={by}", f"--reason={reason}")

    def reverted(self, dec: str, **options):
        out = self.revert(dec, **options)
        self.assertEqual(out.returncode, 0, f"um `revert` válido sai com 0{seen(out)}")
        return out

    def text(self, p=None, number=1) -> str:
        return mandate_path(p or self.p, number).read_text(encoding="utf-8")

    def row(self, dec: str, p=None, number=1) -> str:
        """As células da decisão, num texto só."""
        rows = table(self.text(p, number))
        self.assertIn(dec, rows, self.text(p, number))
        return " ¦ ".join(rows[dec])

    def report(self, *ids, p=None) -> str:
        out = self.mandate(p, "report", *ids)
        self.assertEqual(out.returncode, 0, seen(out))
        return out.stdout

    def blocks(self, text: str) -> dict:
        """{bloco: as linhas dele, a do título também}; confere que os quatro existem, uma vez cada, na ordem do contrato."""
        starts = []
        lines = text.splitlines()
        for number, line in enumerate(lines):
            title = re.sub(r"^[\W\d_]+", "", line).lower()
            starts += [(number, name) for name in BLOCKS if title.startswith(name)]
        self.assertEqual([name for _, name in starts], list(BLOCKS), f"os quatro blocos, uma vez cada e nesta ordem\n{text}")
        ends = [number for number, _ in starts[1:]] + [len(lines)]
        return {name: "\n".join(lines[start:end]) for (start, name), end in zip(starts, ends)}

    def pr(self, *ids, p=None):
        out = self.cli(p or self.p, "pr", *ids)
        self.assertEqual(out.returncode, 0, seen(out))
        return out

    def commit(self, p=None, message="docs(specs): registros"):
        root = (p or self.p).root
        git(root, "add", "-A")
        git(root, "commit", "-qm", message, "--allow-empty")

    def quick(self, *args, p=None):
        """`mandate` num processo à parte, com o relógio do teste: se ele travar, o teste falha em vez de travar junto."""
        code = ("import datetime, sys; sys.path.insert(0, sys.argv.pop(1)); import spec_graph as sg; "
                "clock = datetime.datetime.fromisoformat(sys.argv.pop(1)); sg.now = lambda: clock; sys.exit(sg.main())")
        try:
            out = subprocess.run([sys.executable, "-c", code, str(Path(sg.__file__).parent), self.clock.isoformat(), "mandate", *args],
                                 check=False, cwd=(p or self.p).root, capture_output=True, encoding="utf-8", timeout=SLOW,
                                 env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"))
        except subprocess.TimeoutExpired:
            self.fail(f"`mandate {args[0]}` não respondeu em {SLOW} segundos")
        self.assertNotIn("Traceback", out.stderr, seen(out))
        return out

    def add_adrs(self, p=None):
        """ADR-0001 aceito, ADR-0002 proposto e ADR-0003 substituído."""
        p = p or self.p
        for title in ("Usar o real", "Usar fila", "Usar cache"):
            self.assertEqual(p.run("new-adr", "--title", title).returncode, 0, "preparo do teste")
        p.set("ADR-0001", status="accepted")
        p.set("ADR-0003", status="superseded")

    def assert_shown(self, text: str, *words, msg=""):
        for word in words:
            self.assertIn(word, text, msg)


# ---------------------------------------------------------------- UT-01 e UT-07: decidir

class DecideTest(DecisionTest):
    def test_a_decision_is_written_with_every_field(self):
        """SPEC-0129:UT-01 — a linha traz spec, pergunta, escolha, porquê, base, fonte, opções e jeito de desfazer."""
        self.started()
        before, text = files(self.p.root), self.text()
        dec = self.decide(option=("real", "dólar"))
        self.assertEqual(dec, "DEC-01")
        self.assert_shown(self.row(dec), FIRST, QUESTION, CHOICE, WHY, UNDO, "padrao", "README.md", "real", "dólar")
        after = files(self.p.root)
        self.assertEqual({name for name in after if after[name] != before.get(name)}, {"docs/mandates/MAND-0001.md"})
        self.assertEqual(sg.split_frontmatter(self.text())[0], sg.split_frontmatter(text)[0], "os campos do mandato não mudam")

    def test_each_base_with_its_source(self):
        """SPEC-0129:UT-07 — cada base com a fonte que ela pede é gravada; o relatório e o PR mostram a base e a fonte."""
        self.add_adrs()
        self.started()
        for label, options in GOOD.items():
            with self.subTest(label):
                dec = self.decide(**options, question=f"Pergunta de {label}?")
                shown = [options["base"], *options["source"]]
                self.assert_shown(self.row(dec), *shown, *options.get("option", ()), options.get("why", WHY))
                for where, text in (("relatório", self.blocks(self.report())["precisa de você"]), ("PR", self.pr(FIRST).stdout)):
                    self.assert_shown(text, dec, msg=where)
                    self.assert_shown(text[text.index(dec):], f"Pergunta de {label}?", *shown, msg=where)
                self.confirmed(dec)  # a próxima fica sozinha no relatório e no PR

    def test_the_date_of_the_research_is_written_by_the_command(self):
        """SPEC-0129:UT-07 — a data da consulta é a do relógio na hora do `decide`, e não a do mandato."""
        self.started(until=NOW + DAY)
        self.clock = NOW + 20 * HOUR
        dec = self.decide(**GOOD["pesquisa"])
        days = {self.clock.date().isoformat(), self.clock.astimezone().date().isoformat()}
        self.assertTrue(any(day in self.row(dec) for day in days), self.row(dec))

    def test_a_new_decision_does_not_change_the_others(self):
        """SPEC-0129:UT-01 — a tabela só cresce: as linhas anteriores e os campos do mandato ficam iguais, byte a byte."""
        self.started(scope=(FIRST, SECOND_SPEC), rule="o mais simples")
        self.decide()
        self.confirmed(self.decide())
        lines = self.text().splitlines()
        self.assertEqual(self.decide(sid=SECOND_SPEC, choice="usar o dólar"), "DEC-03")
        new = self.text().splitlines()
        self.assertEqual([line for line in lines if line not in new], [], "nenhuma linha anterior muda")
        self.assertEqual(len(new), len(lines) + 1)
        self.assertEqual(list(table(self.text())), ["DEC-01", "DEC-02", "DEC-03"])

    def test_the_mandate_commands_still_read_the_file(self):
        """SPEC-0129:UT-01 — com decisões gravadas, `next`, `status`, `stop` e um novo `start` respondem como antes."""
        self.started(rule="o mais simples")
        before = (self.next(), self.command(self.p, "status").stdout)
        dec = self.decide()
        self.assertEqual((self.next(), self.command(self.p, "status").stdout), before)
        self.assertEqual(self.command(self.p, "stop", "--by", "ana").returncode, 0)
        self.assert_stops("stopped")
        self.assertIn(CHOICE, self.row(dec), "encerrar o mandato não perde a decisão")
        self.assertEqual(self.started().name, "MAND-0002.md")
        self.assert_works_on(FIRST)

    def test_a_mandate_written_before_this_version(self):
        """SPEC-0129:UT-01 — mandato sem a seção de decisões, criado pela versão anterior, também recebe a decisão."""
        path = self.started()
        front_text = sg.split_frontmatter(self.text())[0].strip("\n")
        path.write_text(f"---\n{front_text}\n---\n\n# MAND-0001\n{sg.MANDATE_BODY}", encoding="utf-8")
        self.assertIn(CHOICE, self.row(self.decide()))
        self.assertIn("DEC-02", self.row(self.decide()))
        self.assert_works_on(FIRST)

    def test_the_number_is_unique_between_mandates(self):
        """SPEC-0129:UT-01 — o mandato seguinte continua a contagem: `confirm DEC-01` nunca é ambíguo."""
        self.started()
        self.assertEqual([self.decide(), self.decide()], ["DEC-01", "DEC-02"])
        self.command(self.p, "stop", "--by", "ana")
        self.started()
        self.assertEqual(self.decide(), "DEC-03")
        self.assertEqual((list(table(self.text(number=1))), list(table(self.text(number=2)))), (["DEC-01", "DEC-02"], ["DEC-03"]))

    def test_the_number_goes_past_99(self):
        """SPEC-0129:UT-01 — a centésima decisão é a DEC-100, e a seguinte não volta a um número usado."""
        self.started()
        self.decide()
        path = mandate_path(self.p)
        path.write_text(self.text().replace("DEC-01", "DEC-99"), encoding="utf-8")
        self.assertEqual([self.decide(), self.decide()], ["DEC-100", "DEC-101"])

    def test_the_words_of_the_agent_never_look_like_something_else(self):
        """SPEC-0129:UT-01 — texto que imita linha, coluna, título ou controle fica dentro da célula dele, em cada campo."""
        for label, words in TRICKS.items():
            for field in ("question", "choice", "why", "undo", "option"):
                with self.subTest(label, field=field):
                    self.p = self.project()
                    self.started(scope=(FIRST, SECOND_SPEC))
                    value = [words, "outra"] if field == "option" else words
                    self.assertEqual(self.decide(**{field: value}), "DEC-01")
                    self.assertEqual(self.decide(choice="a segunda escolha"), "DEC-02")
                    text = self.text()
                    self.assertEqual(list(table(text)), ["DEC-01", "DEC-02"], text)
                    self.assertEqual(unprintable(text), [], repr(text))
                    self.assertIn("real" if "\u200b" not in words else "re", self.row("DEC-01"), "o texto continua legível")
                    self.assert_works_on(FIRST)
                    self.confirmed("DEC-02")
                    self.assertIn("bruno", self.row("DEC-02"))
                    self.assertEqual(unprintable(self.report()), [])
                    self.assertIn("DEC-01", self.blocks(self.report())["precisa de você"])

    def test_a_source_with_unusual_characters(self):
        """SPEC-0129:UT-07 — barra vertical no nome do arquivo, no link ou na convenção não abre coluna."""
        (self.p.root / "docs/a|b.md").write_text("x\n", encoding="utf-8")
        self.started()
        for options in ({"source": ["docs/a|b.md"]}, {"source": ["atlas:a|b"]},
                        {"base": "pesquisa", "source": ["https://example.org/?q=a|b"], "option": ["a|b", "c"]}):
            with self.subTest(options=options):
                self.assertIn("a|b", self.row(self.decide(**options)))
        self.assertEqual(len(table(self.text())), 3)

    def test_a_link_inside_the_project_is_a_source(self):
        """SPEC-0129:UT-07 — link simbólico que aponta para dentro do projeto vale: o arquivo está nele."""
        os.symlink("README.md", self.p.root / "leia.md")
        self.started()
        self.assertIn("leia.md", self.row(self.decide(source=["leia.md"])))

    def test_the_children_of_an_epic_are_in_the_scope(self):
        """SPEC-0129:UT-01 — com o épico no escopo, a decisão pode ser de uma filha."""
        self.started(scope=("SPEC-0004",))
        self.assertIn("SPEC-0005", self.row(self.decide(sid="SPEC-0005")))


# ---------------------------------------------------------------- UT-02 e UT-08: recusar

class RefusedTest(DecisionTest):
    def test_a_decision_that_cannot_be_undone_is_refused(self):
        """SPEC-0129:UT-02 — sem `--undo`, ou com um que diz que não há, sai com 2, aponta o `impede` e não grava."""
        self.started()
        before = files(self.p.root)
        for undo in NO_UNDO:
            with self.subTest(undo=undo):
                out = self.try_decide(undo=undo)
                self.assert_refused(out, before)
                self.assertRegex(out.stderr, r"(?s)impede.*decisão", "a recusa diz o caminho: `impede --type decisão`")
        self.assertEqual(self.decide(undo="nenhum dado muda: reverter o commit"), "DEC-01", "isto é um jeito de desfazer")

    def prepare_sources(self):
        """O que os casos de UNPROVEN citam: ADRs, specs sem H1, e atalhos para fora do projeto."""
        self.add_adrs()
        self.wait("SPEC-0005")
        self.p.set("SPEC-0006", approved_by="")
        outside = self.p.root.parent
        (outside / "fora.txt").write_text("x\n", encoding="utf-8")
        os.symlink(outside / "fora.txt", self.p.root / "atalho.txt")
        os.symlink(outside, self.p.root / "pasta-de-fora")
        os.symlink("nao-existe", self.p.root / "quebrado.txt")

    def test_a_decision_without_proof_is_refused(self):
        """SPEC-0129:UT-08 — base ausente, fonte que não atende a base ou texto vazio: exit 2, diz o que falta, nada gravado."""
        self.prepare_sources()
        self.started()
        before = files(self.p.root)
        cases = dict(UNPROVEN)
        cases["caminho absoluto de dentro"] = ({"source": [str(self.p.root / "README.md")]}, r"README\.md")
        for label, (options, reason) in cases.items():
            with self.subTest(label):
                out = self.try_decide(**options)
                self.assert_refused(out, before, msg=label)
                self.assertRegex(out.stderr, reason, f"{label}: a recusa diz o que falta")
        self.decide()  # o que foi recusado acima era só a opção trocada

    def test_a_disguised_no_is_not_a_way_to_undo(self):
        """SPEC-0129:UT-02 — só pontuação, caractere invisível ou outra forma de "não há": exit 2 e o caminho do `impede`."""
        self.started()
        before = files(self.p.root)
        for undo in DISGUISED_NO_UNDO:
            with self.subTest(undo=undo):
                out = self.try_decide(undo=undo)
                self.assert_refused(out, before)
                self.assertRegex(out.stderr, r"(?s)impede.*decisão")

    def test_a_real_way_to_undo_is_accepted(self):
        """SPEC-0129:UT-02 — (guarda) pontuação, acento e a palavra "pendente" ou "não há" no meio de um jeito de verdade valem."""
        self.started()
        for undo in REAL_UNDO:
            with self.subTest(undo=undo):
                self.assertIn(undo, self.row(self.decide(undo=undo)))

    def test_the_way_to_undo_has_a_limit(self):
        """SPEC-0129:UT-02 — `--undo` vai até 500 caracteres; com um a mais, exit 2 com o limite no motivo, e nada gravado."""
        self.started()
        text = ("reverter o commit e rodar os testes de novo; " * 20)[:UNDO_LIMIT - 1] + "."
        self.assertIn(text, self.row(self.decide(undo=text)))
        before = files(self.p.root)
        for longer in (text + ".", text * 20):
            with self.subTest(size=len(longer)):
                out = self.try_decide(undo=longer)
                self.assert_refused(out, before)
                self.assertRegex(out.stderr, rf"\b{UNDO_LIMIT}\b")

    def test_a_repeated_text_is_answered_at_once(self):
        """SPEC-0129:UT-02 — texto repetido até o limite ou muito acima dele: o `decide` responde logo, aceite ou não."""
        self.started()
        for words in SLOW_UNDO:
            for size in (UNDO_LIMIT, 20 * UNDO_LIMIT):
                with self.subTest(words=words, size=size):
                    before = files(self.p.root)
                    undo = (words * size)[:size].strip()
                    out = self.quick("decide", f"--spec={FIRST}", f"--question={QUESTION}", f"--choice={CHOICE}", f"--why={WHY}",
                                     f"--undo={undo}", "--based-on=padrao", "--source=README.md")
                    if size > UNDO_LIMIT or out.returncode:
                        self.assert_refused(out, before)

    def test_what_would_be_written_unreadable_is_refused(self):
        """SPEC-0129:UT-08 — (guarda) um texto que passa na entrada, mas a leitura do mandato recusaria: exit 2, nada gravado."""
        self.started()
        self.decide()
        before = files(self.p.root)
        for why in ("&nbsp;", "\u3164"):
            with self.subTest(why=why):
                self.assert_refused(self.try_decide(why=why), before)
        self.assertEqual(self.decide(), "DEC-02")

    def test_two_active_mandates(self):
        """SPEC-0129:UT-08 — (guarda) dois mandatos ativos, sem decisão nenhuma: exit 2 com os dois; o agente não escolhe um deles."""
        for label in ("na mesma pasta", "em worktrees diferentes"):
            with self.subTest(label):
                self.p = self.project()
                self.started()
                self.commit()
                other = self.worktree(self.p, "entrega") if label != "na mesma pasta" else self.p
                mandate_path(other, 2).write_text(self.text().replace("MAND-0001", "MAND-0002"), encoding="utf-8")
                if other is not self.p:
                    mandate_path(other).unlink()
                before = files(other.root)
                out = self.try_decide()
                self.assert_refused(out, files(self.p.root), msg=label)
                self.assert_shown(out.stderr, "MAND-0001", "MAND-0002")
                self.assertEqual(files(other.root), before)

    def test_disguised_equal_options_are_one_option(self):
        """SPEC-0129:UT-08 — opções que só mudam em invisível, largura, maiúscula, acento composto ou pontuação das pontas: exit 2."""
        self.started()
        for label, options in SAME_OPTIONS.items():
            with self.subTest(label):
                before = files(self.p.root)
                out = self.try_decide(base="pesquisa", source=[DOCS_LINK], option=options)
                self.assert_refused(out, before, msg=label)
                self.assertRegex(out.stderr, r"(?i)option|opç")

    def test_options_that_are_really_different(self):
        """SPEC-0129:UT-07 — (guarda) opções parecidas, mas diferentes, continuam valendo."""
        self.started()
        for options in (("real", "real e dólar"), ("versão 1.0", "versão 1.1"), ("real", "real.", "dólar")):
            with self.subTest(options=options):
                self.decide(base="pesquisa", source=[DOCS_LINK], option=options)

    def test_the_records_of_the_tool_are_not_a_pattern(self):
        """SPEC-0129:UT-08 — a pasta do git e os mandatos não provam um padrão do projeto, nem por outro caminho."""
        self.started()
        os.symlink(".git/config", self.p.root / "atalho-git")
        os.symlink("docs/mandates", self.p.root / "atalho-mandatos")
        (self.p.root / ".gitignore").write_text("x\n", encoding="utf-8")
        before = files(self.p.root)
        for source in (".git/config", "./.git/config", ".git", "docs/mandates/MAND-0001.md", "docs/./mandates/MAND-0001.md",
                       "docs/mandates", "atalho-git", "atalho-mandatos/MAND-0001.md"):
            with self.subTest(source=source):
                self.assert_refused(self.try_decide(source=[source]), before, msg=source)
        self.decide(source=[".gitignore"])

    def test_a_damaged_or_changed_source_is_not_accepted(self):
        """SPEC-0129:UT-08 — (guarda) ADR ou spec com conflito, campo repetido ou contrato mudado depois do H1: exit 2."""
        conflict = "\n<<<<<<< HEAD\n=======\n>>>>>>> outra\n"
        cases = {
            "ADR com conflito": ("ADR-0001", lambda text: text + conflict),
            "ADR com status repetido": ("ADR-0001", lambda text: text.replace("status: accepted", "status: proposed\nstatus: accepted", 1)),
            "spec com conflito": (SECOND_SPEC, lambda text: text + conflict),
            "spec com status repetido": (SECOND_SPEC, lambda text: text.replace("status: approved", "status: proposed\nstatus: approved", 1)),
            "contrato mudado depois do H1": (SECOND_SPEC, lambda text: text.replace(*CONTRACT_EDITS["full"]["o bloco do contrato"], 1)),
        }
        for label, (source, damage) in cases.items():
            with self.subTest(label):
                self.p = self.project()
                self.add_adrs()
                self.wait(SECOND_SPEC)
                self.approved(SECOND_SPEC)
                self.started()
                self.decide(base="adr", source=[source])
                path = self.p.path(source) if source == SECOND_SPEC else next((self.p.root / "docs/adr").glob(f"{source}-*.md"))
                text = path.read_text(encoding="utf-8")
                self.assertNotEqual(damage(text), text, "preparo do teste")
                path.write_text(damage(text), encoding="utf-8")
                out = self.try_decide(base="adr", source=[source])
                self.assert_refused(out, files(self.p.root), msg=label)
                self.assertIn(source, out.stderr)

    def test_only_the_sources_of_the_mandate(self):
        """SPEC-0129:UT-08 — base fora das doubt_sources do mandato é recusada; `adr` e `recomendada` valem sempre."""
        for sources, refused in (("[adr, padrao]", {"pesquisa"}), ("[adr, pesquisa]", {"padrao"}), ("[adr]", {"padrao", "pesquisa"})):
            with self.subTest(sources=sources):
                self.p = self.project()
                self.config(self.p, f"autonomy:\n  doubt_sources: {sources}\n")
                self.started()
                self.config(self.p, "autonomy:\n  doubt_sources: [adr, padrao, pesquisa]\n")  # depois do `start`, não vale
                for label in ("adr com spec aprovada", "padrao com arquivo", "pesquisa", "recomendada"):
                    base = GOOD[label]["base"]
                    if base in refused:
                        before = files(self.p.root)
                        out = self.try_decide(**GOOD[label])
                        self.assert_refused(out, before, msg=label)
                        self.assertIn(base, out.stderr)
                    else:
                        self.decide(**GOOD[label])

    def test_only_specs_of_the_scope(self):
        """SPEC-0129:UT-08 — spec fora do escopo, inexistente ou ausente: exit 2, nada gravado."""
        self.started(scope=(FIRST,))
        before = files(self.p.root)
        for sid in (SECOND_SPEC, "SPEC-0004", "SPEC-9999", "ADR-0001", "", None):
            with self.subTest(sid=sid):
                out = self.try_decide(sid=sid)
                self.assert_refused(out, before)
                self.assertRegex(out.stderr, sid or r"(?i)spec")

    def test_only_with_an_active_mandate(self):
        """SPEC-0129:UT-08 — sem mandato, vencido (no instante do prazo), encerrado, estragado ou com dois ativos: exit 2."""
        def second():
            text = self.text().replace("MAND-0001", "MAND-0002")
            mandate_path(self.p, 2).write_text(text, encoding="utf-8")

        cases = {
            "ausente": None,
            "vencido": lambda: setattr(self, "clock", UNTIL),
            "encerrado": lambda: self.command(self.p, "stop", "--by", "ana"),
            "estragado": lambda: mandate_path(self.p).write_text(self.text().replace("status: active", "status: talvez"),
                                                                 encoding="utf-8"),
            "dois ativos": second,
        }
        for label, prepare in cases.items():
            with self.subTest(label):
                self.p, self.clock = self.project(), NOW
                if prepare:
                    self.started()
                    self.decide()
                    prepare()
                out = self.try_decide()
                self.assert_refused(out, files(self.p.root), msg=label)
                self.assertRegex(out.stderr, r"(?i)mandato", label)

    @unittest.skipIf(AS_ROOT, "o root grava em qualquer pasta")
    def test_a_mandate_that_cannot_be_written(self):
        """SPEC-0129:UT-08 — sem permissão para gravar: exit 2 com o motivo; a pessoa nunca recebe um DEC-NN que não existe."""
        path = self.started()
        before = files(self.p.root)
        allowed = [self.deny(path, 0o444), self.deny(path.parent, 0o555)]
        out = self.try_decide()
        for allow in allowed:
            allow()
        self.assert_refused(out, before)
        self.assertNotRegex(out.stdout, DEC_RE)


# ---------------------------------------------------------------- linha estragada

class DamagedTest(DecisionTest):
    def damage(self, text: str) -> dict:
        """{o que houve: o texto do mandato}, com a DEC-01 e a DEC-02 na tabela."""
        lines = text.split("\n")
        at = next(i for i, line in enumerate(lines) if re.match(r"\|\s*DEC-01\b", line))
        line = lines[at]
        cells = line.rstrip().rstrip("|").rsplit("|", 1)
        heading = next(i for i in range(at, -1, -1) if lines[i].startswith("#"))

        def put(*new, start=at, end=at + 1):
            return "\n".join([*lines[:start], *new, *lines[end:]])

        return {
            "sem a última coluna": put(cells[0] + "|"),
            "com uma coluna a mais": put(line.rstrip() + " x |"),
            "cortada no meio": put(line[:len(line) // 2]),
            "sem a barra do começo": put(line.lstrip("| ")),
            "número fora do formato": put(line.replace("DEC-01", "DEC-x", 1)),
            "número repetido": put(line, line),
            "spec que não é spec": put(line.replace(FIRST, "carrinho", 1)),
            "base desconhecida": put(line.replace("padrao", "palpite", 1)),
            "sem o jeito de desfazer": put(line.replace(UNDO, "", 1)),
            "sem a escolha": put(line.replace(CHOICE, "", 1)),
            "sem o cabeçalho": put(start=at - 2, end=at - 1),
            "sem a linha separadora": put(start=at - 1, end=at),
            "sem o título da seção": put(start=heading, end=heading + 1),
            "número com zero a mais": put(line.replace("DEC-01", "DEC-001", 1)),
            "decisão solta antes da tabela": put("DEC-07 decidida no chat", "", *lines[heading:at], start=heading, end=at),
            "decisão solta depois da tabela": "\n".join([*lines, "- DEC-07 decidida no chat", ""]),
            "conflito de merge": put("<<<<<<< HEAD", line, "=======", ">>>>>>> outra"),
        }

    def test_a_damaged_row_makes_the_mandate_unreadable(self):
        """SPEC-0129:UT-01 — linha ou cabeçalho estragado: ninguém trabalha com a tabela, e nenhuma decisão some calada."""
        self.started(None, "--allow", "merge")
        self.decide()
        self.decide()
        good, path = self.text(), mandate_path(self.p)
        for label, text in self.damage(good).items():
            with self.subTest(label):
                path.write_text(text, encoding="utf-8")
                before = files(self.p.root)
                self.assertIn("MAND-0001", self.assert_stops("none", msg=label)["detail"])
                self.assert_refused(self.try_decide(), before, msg=label)
                self.assert_refused(self.start(), before, msg=label)
                for out in (self.confirm("DEC-02"), self.revert("DEC-02")):
                    self.assertNotEqual(out.returncode, 0, f"{label}{seen(out)}")
                    self.assertIn("MAND-0001", out.stderr, label)
                out = self.mandate(None, "report")
                self.assertEqual(out.returncode, 1, f"{label}{seen(out)}")
                self.assertIn("MAND-0001", out.stdout + out.stderr, label)
                self.assertIn("MAND-0001", self.cli(self.p, "pr", FIRST).stderr, f"{label}: o PR avisa que faltam as decisões")
                self.assertEqual(files(self.p.root), before, label)
        path.write_text(good, encoding="utf-8")
        self.assertEqual(self.decide(), "DEC-03")

    def test_a_pending_decision_with_an_answer_is_damaged(self):
        """SPEC-0129:UT-01 — (guarda) linha "pendente" com quem e quando preenchidos: não dá para saber a resposta, e tudo para."""
        self.started()
        self.decide()
        self.confirmed("DEC-01")
        text = self.text()
        self.assertEqual(text.count("confirmada"), 1, "preparo do teste")
        mandate_path(self.p).write_text(text.replace("confirmada", "pendente"), encoding="utf-8")
        self.assertIn("MAND-0001", self.assert_stops("none")["detail"])
        self.assert_refused(self.try_decide(), files(self.p.root))

    def test_a_long_way_to_undo_written_by_hand(self):
        """SPEC-0129:UT-01 — texto longo e repetido posto à mão no mandato: lido ou recusado, mas logo, e sem traceback."""
        self.started()
        self.decide()
        good = self.text()
        self.assertEqual(good.count(UNDO), 1, "preparo do teste")
        for words in SLOW_UNDO:
            for size in (UNDO_LIMIT, 20 * UNDO_LIMIT):
                mandate_path(self.p).write_text(good.replace(UNDO, (words * size)[:size].strip()), encoding="utf-8")
                for command in ("next", "report"):
                    with self.subTest(words=words, size=size, command=command):
                        out = self.quick(command)
                        if out.returncode != 0:
                            self.assertIn("MAND-0001", out.stdout + out.stderr)

    def test_the_line_endings_are_kept(self):
        """SPEC-0129:UT-01 — mandato com CRLF continua com CRLF em todas as linhas depois de `decide`, `confirm` e `revert`."""
        for label, prepare in (("sem decisões", lambda: None), ("com uma decisão", self.decide)):
            with self.subTest(label):
                self.p = self.project()
                path = self.started()
                prepare()
                path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
                first = self.decide()
                last = self.decide()
                for close, dec in ((None, None), (self.confirmed, first), (self.reverted, last)):
                    if close:
                        close(dec)
                    data = path.read_bytes()
                    self.assertEqual(data.count(b"\n"), data.count(b"\r\n"), data[-400:])
                    self.assertNotIn(b"\r\r", data)
                self.assertIn("bruno", self.row(first))

    def test_a_decision_without_who_confirmed_is_not_confirmed(self):
        """SPEC-0129:UT-03 — apagado o nome de quem confirmou, a decisão volta a pender ou o mandato fica ilegível."""
        self.at_gate(FIRST, "G6")
        self.started(None, "--allow", "merge")
        self.decide()
        self.confirmed("DEC-01")
        self.assertRegex(self.assert_works_on(FIRST)["step"], r"(?i)\bmerge\b")
        self.assertIn("bruno", self.text())
        mandate_path(self.p).write_text(self.text().replace("bruno", ""), encoding="utf-8")
        self.assertEqual(self.next()["action"], "stop", "nada de merge com uma confirmação sem a pessoa")


# ---------------------------------------------------------------- UT-03: confirmar e reverter

class CloseTest(DecisionTest):
    def test_who_when_and_where(self):
        """SPEC-0129:UT-03 — `confirm` grava quem, quando e a origem; sem `--via`, grava "não informado"."""
        self.started()
        for via, written in ((None, "não informado"), ("chat", "chat"), (LINK, LINK)):
            with self.subTest(via=via):
                self.clock = NOW
                dec = self.decide()
                self.assertNotIn("bruno", self.row(dec))
                fields = sg.split_frontmatter(self.text())[0]
                self.clock = NOW + 2 * DAY
                self.assertIn(dec, self.confirmed(dec, via=via).stdout)
                self.assert_shown(self.row(dec), "bruno", "2026-03-12", written, QUESTION, CHOICE, UNDO)
                self.assertEqual(sg.split_frontmatter(self.text())[0], fields, "os campos do mandato não mudam")

    def test_revert_writes_who_when_and_why(self):
        """SPEC-0129:UT-03 — `revert` grava quem, quando e o motivo, e não parece um `confirm`."""
        self.started()
        self.decide()
        self.decide()
        self.clock = NOW + 2 * DAY
        self.reverted("DEC-01")
        self.confirmed("DEC-02")
        self.assert_shown(self.row("DEC-01"), "bruno", "2026-03-12", "prefiro o dólar", QUESTION, CHOICE)
        states = [set(re.findall(r"(?i)\b(?:confirmad|revertid)a\b", self.row(dec))) for dec in ("DEC-01", "DEC-02")]
        self.assertEqual(len(states[0] & states[1]), 0, f"os dois estados são diferentes: {states}")

    def test_expired_or_ended_mandates_can_still_be_closed(self):
        """SPEC-0129:UT-03 — a pessoa volta depois do prazo: `confirm` e `revert` valem com o mandato vencido ou encerrado."""
        for label, end in (("vencido", lambda: setattr(self, "clock", UNTIL + DAY)),
                           ("encerrado", lambda: self.command(self.p, "stop", "--by", "ana"))):
            with self.subTest(label):
                self.p, self.clock = self.project(), NOW
                self.started()
                self.decide()
                self.decide()
                end()
                self.confirmed("DEC-01")
                self.reverted("DEC-02")
                self.assertIn("bruno", self.row("DEC-01"))
                self.assertIn("bruno", self.row("DEC-02"))

    def two_mandates(self):
        """DEC-01 e DEC-02 no MAND-0001, encerrado; DEC-03 no MAND-0002."""
        self.started()
        self.decide()
        self.decide()
        self.command(self.p, "stop", "--by", "ana")
        self.started()
        self.assertEqual(self.decide(), "DEC-03")

    def test_one_invalid_decision_stops_the_batch(self):
        """SPEC-0129:UT-03 — inexistente, fechada ou fora do formato no lote: exit 2, nenhuma confirmada em nenhum mandato."""
        self.two_mandates()
        self.confirmed("DEC-02")
        before = files(self.p.root)
        for wrong in ("DEC-99", "DEC-02", "DEC-1", "dec", FIRST, ""):
            for batch in (("DEC-01", "DEC-03", wrong), (wrong, "DEC-01", "DEC-03"), (wrong,)):
                with self.subTest(batch=batch):
                    out = self.confirm(*batch)
                    self.assert_refused(out, before)
                    self.assertIn(wrong, out.stderr, "a recusa diz qual")
        self.confirmed("DEC-01", "DEC-03")
        for dec, number in (("DEC-01", 1), ("DEC-03", 2)):
            self.assertIn("bruno", self.row(dec, number=number))

    def failing_disk(self, fails_at: int):
        """O disco enche na gravação número `fails_at`, por `write_text` ou por `os.replace`."""
        write, replace, count = Path.write_text, os.replace, []

        def full(path, data, *args, **options):
            count.append(path)
            if len(count) == fails_at:
                write(path, data[:len(data) // 2], *args, **options)
                raise OSError(28, "No space left on device")
            return write(path, data, *args, **options)

        def swap(source, target, **options):
            count.append(target)
            if len(count) == fails_at:
                raise OSError(28, "No space left on device")
            return replace(source, target, **options)

        return mock.patch.multiple(Path, write_text=full), mock.patch.object(os, "replace", swap)

    def test_a_failure_in_the_middle_of_the_batch_undoes_it(self):
        """SPEC-0129:UT-03 — o disco enche no primeiro ou no segundo mandato: ou todas confirmadas, ou nenhuma."""
        for fails_at in (1, 2):
            with self.subTest(fails_at=fails_at):
                self.p = self.project()
                self.two_mandates()
                before = files(self.p.root)
                text, swap = self.failing_disk(fails_at)
                with text, swap:
                    out = self.confirm("DEC-01", "DEC-03")
                if out.returncode == 0:  # gravou de outro jeito, que não passa por aqui
                    self.assertIn("bruno", self.row("DEC-01"))
                    self.assertIn("bruno", self.row("DEC-03", number=2))
                else:
                    self.assertTrue(out.stderr.strip(), "a pessoa fica sabendo o que falhou")
                    self.assertEqual(files(self.p.root), before, seen(out))

    def test_a_closed_decision_stays_as_it_is(self):
        """SPEC-0129:UT-03 — confirmada ou revertida, a decisão não muda mais: exit 2, nada gravado."""
        self.started()
        self.decide()
        self.decide()
        self.confirmed("DEC-01")
        self.reverted("DEC-02")
        before = files(self.p.root)
        for dec in ("DEC-01", "DEC-02"):
            for action in (self.confirm, self.revert):
                with self.subTest(dec=dec, action=action.__name__):
                    out = action(dec, by="ana")
                    self.assert_refused(out, before)
                    self.assertIn(dec, out.stderr)

    def test_only_who_can_approve(self):
        """SPEC-0129:UT-03 — com `approvers`, só um deles fecha; com a chave malformada, ninguém; sem a chave, qualquer nome."""
        for config, allowed, refused in ((APPROVERS, ("ana", "bruno"), ("carla", "Ana Souza", "ana-souza", "Architect")),
                                         ("approvers: [ana]\n", (), ("ana",)), ("", ("carla",), ())):
            with self.subTest(config=config):
                self.p = self.project()
                self.started()
                self.config(self.p, config)
                for _ in range(2 * len(allowed) + 1):
                    last = self.decide()
                before = files(self.p.root)
                for name in refused:
                    self.assert_refused(self.confirm(last, by=name), before, msg=name)
                    self.assert_refused(self.revert(last, by=name), before, msg=name)
                for number, name in enumerate(allowed):
                    self.confirmed(f"DEC-{2 * number + 1:02d}", by=name)
                    self.reverted(f"DEC-{2 * number + 2:02d}", by=name)

    def test_a_person_has_to_close_it(self):
        """SPEC-0129:UT-03 — sem `--by`, com nome vazio ou que não imprime, sem motivo ou com `--via` que não diz onde: exit 2."""
        self.started()
        self.decide()
        before = files(self.p.root)
        cases = {
            "confirm sem --by": ("confirm", "DEC-01"),
            "revert sem --by": ("revert", "DEC-01", "--reason=x"),
            "revert sem --reason": ("revert", "DEC-01", "--by=bruno"),
            "motivo vazio": ("revert", "DEC-01", "--by=bruno", "--reason= "),
            "via vazia": ("confirm", "DEC-01", "--by=bruno", "--via="),
            "via que não é lugar": ("confirm", "DEC-01", "--by=bruno", "--via=ela me disse"),
            "via com quebra de linha": ("confirm", "DEC-01", "--by=bruno", f"--via={LINK}\n| DEC-02 |"),
            **{f"{action} por {name!r}": (action, "DEC-01", f"--by={name}", *extra)
               for action, extra in (("confirm", ()), ("revert", ("--reason=x",)))
               for name in ("", "  ", "bruno\n| DEC-02 | x |", "bruno\x1b[31m", "bruno\u202e")},
            "sem decisão": ("confirm", "--by=bruno"),
        }
        for label, args in cases.items():
            with self.subTest(label):
                self.assert_refused(self.mandate(None, *args), before, msg=label)

    def test_a_name_never_opens_a_column(self):
        """SPEC-0129:UT-03 — nome e motivo com `|`, quebra de linha ou cor ficam na célula deles, no mandato e na spec."""
        self.started()
        self.decide()
        self.decide()
        self.confirmed("DEC-01", by="bruno | ana")
        reason = "prefiro\n| IMP-77 | forjado |\x1b[2K <!-- some"
        self.reverted("DEC-02", reason=reason)
        self.assertEqual(list(table(self.text())), ["DEC-01", "DEC-02"])
        self.assertEqual(unprintable(self.text()), [])
        self.assertEqual([item["ID"] for item in self.open_impediments(FIRST)], ["IMP-01"])
        self.assertEqual(unprintable(self.p.path(FIRST).read_text(encoding="utf-8")), [])

    def open_impediments(self, sid: str) -> list:
        return sg.open_impediments(sg.Doc(self.p.path(sid), self.p.path(sid).read_text(encoding="utf-8")))

    def test_reverting_an_open_spec_opens_an_impediment(self):
        """SPEC-0129:UT-09 — spec aberta ganha um impedimento `spec` com a decisão, o motivo e o jeito de desfazer."""
        for status in ("approved", "in-progress"):
            with self.subTest(status=status):
                self.p = self.project()
                self.p.set(FIRST, status=status)
                self.impede(FIRST)
                self.resolve(FIRST)
                self.started(scope=(FIRST, SECOND_SPEC))
                dec = self.decide()
                self.assert_works_on(FIRST)
                self.assertIn("IMP-02", self.reverted(dec).stdout)
                item, = self.open_impediments(FIRST)
                self.assertEqual((item["ID"], item["Tipo"]), ("IMP-02", "spec"))
                self.assert_shown(item["Descrição"], dec, "prefiro o dólar", UNDO)
                self.assertTrue(item["Responsável"].strip(), item)
                self.assertIn("IMP-02", self.why(self.assert_works_on(SECOND_SPEC), FIRST), "a spec para até a emenda")
                self.assertEqual(self.open_impediments(SECOND_SPEC), [])

    def test_reverting_a_delivered_spec_shows_the_command(self):
        """SPEC-0129:UT-09 — spec entregue não muda; a saída traz o `new` pronto para criar a spec do desfazer."""
        for label, choice in (("simples", CHOICE), ("com aspas e shell", "usar \"real\" $(touch invadido) `touch invadido` 'já' | x")):
            with self.subTest(label):
                self.p = self.project()
                self.started()
                dec = self.decide(choice=choice, undo=f"{UNDO} $(touch invadido)")
                self.p.set(FIRST, status="implemented")
                spec = self.p.path(FIRST).read_bytes()
                out = self.reverted(dec, reason="prefiro \"dólar\" $(touch invadido)")
                self.assertEqual(self.p.path(FIRST).read_bytes(), spec, "a spec entregue não ganha impedimento")
                self.assertIn("prefiro", self.row(dec))
                found = re.search(r"\bnew (--tier [^\n]*)", out.stdout)
                self.assertTrue(found, f"a saída traz o comando `new --tier ... --title ...`{seen(out)}")
                command = found.group(1).rstrip().removesuffix("`")
                shell = subprocess.run(["sh", "-c", f"printf '%s\\n' {command}"], check=False, cwd=self.p.root, capture_output=True,
                                       encoding="utf-8")
                self.assertEqual((shell.returncode, shell.stderr), (0, ""), command)
                self.assertFalse((self.p.root / "invadido").exists(), f"o texto do agente não roda no shell: {command}")
                made = self.p.run("new", *shlex.split(command))
                self.assertEqual(made.returncode, 0, f"o comando mostrado funciona{seen(made)}")
                self.assertIn("SPEC-0007", made.stdout)

    def test_an_agent_never_closes_a_decision(self):
        """SPEC-0129:UT-03 — (guarda) sem `approvers`, o nome de um papel de agente ou uma palavra solta não é uma pessoa: exit 2."""
        self.started()
        self.decide()
        before = files(self.p.root)
        for name in ("agente", "Agent", "Architect", "arquiteto", "sim", "ok", "—", "\u3164"):
            with self.subTest(name=name):
                self.assert_refused(self.confirm("DEC-01", by=name), before)
                self.assert_refused(self.revert("DEC-01", by=name), before)

    def test_an_impediment_that_could_not_be_read_is_not_written(self):
        """SPEC-0129:UT-09 — (guarda) a tabela de impedimentos da spec perdeu uma coluna, ou está num comentário: o impedimento sumiria
        na leitura; exit 2, e a decisão segue pendente."""
        def section(edit):
            return lambda: change(self.p, FIRST, lambda text: re.sub(
                r"(?ms)^(## [^\n]*Registro de Impedimentos\n)(.*?)(?=^## |\Z)", lambda m: m[1] + edit(m[2]), text))

        cases = {
            "sem a coluna Tipo": section(lambda text: text.replace("| Tipo |", "| Classe |")),
            "sem a coluna Descrição": section(lambda text: text.replace("| Descrição |", "| O que houve |")),
            "sem a coluna ID": section(lambda text: text.replace("| ID |", "| Nº |")),
            "tabela num comentário": section(lambda text: re.sub(r"(?m)((?:^\|.*\n)+)", r"<!--\n\1-->\n", text)),
        }
        for label, damage in cases.items():
            with self.subTest(label):
                self.p = self.project()
                self.started()
                self.decide()
                text = self.p.path(FIRST).read_text(encoding="utf-8")
                damage()
                self.assertNotEqual(self.p.path(FIRST).read_text(encoding="utf-8"), text, "preparo do teste")
                self.assert_refused(self.revert("DEC-01"), files(self.p.root), msg=label)
                self.assertIn("pendente", self.row("DEC-01"))

    def test_reverting_with_a_damaged_spec_changes_nothing(self):
        """SPEC-0129:UT-09 — (guarda) spec com conflito ou status repetido: não dá para saber se está aberta; exit 2, nada muda."""
        for label, old, new in (("conflito", "**Design:**", "<<<<<<< HEAD\n=======\n>>>>>>> outra\n**Design:**"),
                                ("status repetido", "status: approved\n", "status: approved\nstatus: implemented\n")):
            with self.subTest(label):
                self.p = self.project()
                self.started()
                self.decide()
                self.p.edit(FIRST, old, new)
                self.assert_refused(self.revert("DEC-01"), files(self.p.root), msg=label)

    def test_a_revert_without_the_impediment_is_not_written(self):
        """SPEC-0129:UT-09 — se o impedimento não pode ser gravado, a decisão segue pendente: ela não pode seguir para o merge."""
        def without_section():
            change(self.p, FIRST, lambda text: re.sub(r"(?m)^## .*Registro de Impedimentos$", "## Outra", text))

        self.started()
        self.decide()
        without_section()
        before = files(self.p.root)
        out = self.revert("DEC-01")
        self.assertNotEqual(out.returncode, 0, seen(out))
        self.assertTrue(out.stderr.strip())
        self.assertEqual(files(self.p.root), before)
        for fails_at in (1, 2):
            with self.subTest(fails_at=fails_at):
                self.p = self.project()
                self.started()
                self.decide()
                before = files(self.p.root)
                text, swap = self.failing_disk(fails_at)
                with text, swap:
                    out = self.revert("DEC-01")
                if out.returncode == 0:
                    self.assertEqual(len(self.open_impediments(FIRST)), 1, seen(out))
                else:
                    self.assertEqual(files(self.p.root), before, seen(out))


# ---------------------------------------------------------------- UT-04: relatório

class ReportTest(DecisionTest):
    def no_wait(self, *ids):
        """O H1 saiu no mesmo dia do G0: nenhum tempo parado."""
        for sid in ids:
            self.p.set(sid, approved_at="2026-01-01")

    def test_the_blocks_come_in_order(self):
        """SPEC-0129:UT-04 — primeiro o que a pessoa precisa fazer; depois pronto, andamento com as puladas, e tempo parado."""
        self.wait("SPEC-0003")
        set_gate(self.p, "SPEC-0003", "G0", "2026-03-08")
        self.p.set("SPEC-0005", status="in-progress")
        self.started(scope=(FIRST, SECOND_SPEC, "SPEC-0003", "SPEC-0005"))
        dec = self.decide()
        self.impede(SECOND_SPEC)
        self.at_gate(FIRST, "H2")
        self.p.set(FIRST, status="in-progress")
        change(self.p, FIRST, lambda text: re.sub(r"(?m)^### Deploy$", "### Deploy\nCI verde no PR #12 em abc1234.", text))
        blocks = self.blocks(self.report())
        self.assert_shown(blocks["precisa de você"], "SPEC-0003", dec, QUESTION, CHOICE, "padrao", "README.md", UNDO, "IMP-01",
                          SECOND_SPEC, "qual moeda usar")
        self.assert_shown(blocks["pronto"], FIRST, "#12")
        self.assertNotIn("SPEC-0003", blocks["pronto"])
        self.assertNotIn(SECOND_SPEC, blocks["pronto"])
        self.assert_shown(blocks["andamento"], "SPEC-0005", SECOND_SPEC, "IMP-01")
        self.assertRegex(blocks["tempo parado"], r"SPEC-0003.*\b2 dias\b")

    def test_an_empty_block_says_so(self):
        """SPEC-0129:UT-04 — bloco vazio diz "nada", e nada do que não é do mandato aparece."""
        self.p.set(FIRST, status="implemented")
        self.no_wait(FIRST)
        self.impede(SECOND_SPEC)
        self.at_gate("SPEC-0003", "H2")
        self.started()
        for name, block in self.blocks(self.report()).items():
            with self.subTest(name):
                self.assertRegex(block, r"(?i)\bnada\b")
                self.assertNotRegex(block, r"SPEC-000[23]|IMP-01")

    def test_ready_is_what_the_files_say(self):
        """SPEC-0129:UT-04 — "Pronto" só tem spec do escopo com G5 PASS ou entregue desde o dia do mandato, com o PR registrado."""
        for sid, day in ((FIRST, "2026-03-10"), (SECOND_SPEC, "2026-03-09")):
            for gate in sg.GATE_ROWS:
                set_gate(self.p, sid, gate, day)
            self.p.set(sid, status="implemented")
        self.at_gate("SPEC-0003", "G5")
        self.at_gate("SPEC-0005", "H2")
        self.at_gate("SPEC-0006", "H2")
        self.started(scope=(FIRST, SECOND_SPEC, "SPEC-0003", "SPEC-0005"))
        block = self.blocks(self.report())["pronto"]
        self.assert_shown(block, FIRST, "SPEC-0005", "PR não registrado")
        for sid, why in ((SECOND_SPEC, "entregue antes do mandato"), ("SPEC-0003", "sem o G5"), ("SPEC-0006", "fora do escopo")):
            self.assertNotIn(sid, block, why)
        self.assertNotRegex(block, r"#\d", "nenhum PR inventado")

    def test_the_g5_has_to_be_a_pass(self):
        """SPEC-0129:UT-04 — G5 N/A ou FAIL não é pronto."""
        for status in ("FAIL", "N/A", "PENDING"):
            with self.subTest(status=status):
                self.p = self.project()
                self.at_gate(FIRST, "G5")
                set_gate(self.p, FIRST, "G5", "2026-03-10", status)
                self.started()
                self.assertNotIn(FIRST, self.blocks(self.report())["pronto"])

    def test_the_time_without_h1_comes_from_the_dates(self):
        """SPEC-0129:UT-04 — dias entre o G0 PASS e o H1, ou até hoje; sem data, não inventa número."""
        self.wait(SECOND_SPEC, "SPEC-0003")
        set_gate(self.p, FIRST, "G0", "2026-03-07")
        self.p.set(FIRST, approved_at="2026-03-10")
        set_gate(self.p, SECOND_SPEC, "G0", "2026-03-05")
        set_gate(self.p, "SPEC-0003", "G0", "")
        self.started(scope=(FIRST, SECOND_SPEC, "SPEC-0003"))
        block = self.blocks(self.report())["tempo parado"]
        self.assertRegex(block, rf"{FIRST}.*\b3 dias\b")
        self.assertRegex(block, rf"{SECOND_SPEC}.*\b5 dias\b")
        self.assertNotRegex(block, r"SPEC-0003.*\d dias?\b")
        self.assertNotRegex(block, r"(?i)\d ?(?:h\b|horas?|min)", "as datas não têm hora")

    def test_closed_decisions_do_not_ask_for_the_person(self):
        """SPEC-0129:UT-04 — confirmada, a decisão sai de "Precisa de você"; a pendente fica."""
        self.started()
        self.decide(choice="a primeira")
        self.decide(choice="a segunda")
        self.confirmed("DEC-01")
        block = self.blocks(self.report())["precisa de você"]
        self.assert_shown(block, "DEC-02", "a segunda")
        self.assertNotIn("DEC-01", block)
        self.assertNotIn("a primeira", block)

    def test_the_missing_merge_is_for_the_person_after_the_mandate(self):
        """SPEC-0129:UT-04 — vencido ou encerrado, nem que só em outra cópia, o mandato não libera mais o merge: a tarefa é da pessoa."""
        def ended_elsewhere():
            self.commit()
            other, active = self.worktree(self.p, "entrega"), self.text()
            self.command(self.p, "stop", "--by", "ana")
            mandate_path(self.p).write_text(active, encoding="utf-8")
            self.assertIn("status: stopped", self.text(other), "preparo do teste")

        cases = {"vencido": lambda: setattr(self, "clock", UNTIL + HOUR), "encerrado": lambda: self.command(self.p, "stop", "--by", "ana"),
                 "encerrado em outra cópia": ended_elsewhere}
        for label, end in cases.items():
            with self.subTest(label):
                self.p, self.clock = self.project(), NOW
                self.at_gate(FIRST, "G6")
                self.started(None, "--allow", "merge")
                active = self.blocks(self.report())
                self.assertRegex(active["andamento"], rf"(?i){FIRST}.*\bmerge\b", "ativo, o merge é o passo do agente")
                self.assertNotRegex(active["precisa de você"], r"(?i)\bmerge\b")
                end()
                blocks = self.blocks(self.report())
                self.assertRegex(blocks["precisa de você"], rf"(?i){FIRST}.*\bmerge\b")
                self.assertNotRegex(blocks["precisa de você"], r"(?i)mandato libera")
                for name in BLOCKS[1:]:
                    for line in blocks[name].splitlines():
                        if re.search(r"(?i)\bmerge\b", line):
                            self.assertRegex(line, r"(?i)pessoa", "fora do bloco 1, o merge só aparece como da pessoa")
                            self.assertNotRegex(line, r"(?i)faça o merge|mandato libera")
                set_gate(self.p, FIRST, "G6", "2026-03-10")
                self.assertNotRegex(self.blocks(self.report())["precisa de você"], r"(?i)\bmerge\b", "com o G6, o merge já saiu")

    def test_the_merge_of_a_reverted_decision_is_never_asked(self):
        """SPEC-0129:UT-04 — decisão revertida em outra worktree, sem o impedimento nesta: o relatório não pede o merge a ninguém e diz
        o motivo, com G5 e H2 em PASS ou N/A e o mandato ativo ou vencido."""
        for gates in ((), ("H2",), ("G5",), ("G5", "H2")):
            for expired in (False, True):
                with self.subTest(sem_prova=gates, vencido=expired):
                    self.p, self.clock = self.project(), NOW
                    self.at_gate(FIRST, "G6")
                    for gate in gates:
                        set_gate(self.p, FIRST, gate, "2026-03-10", "N/A")
                    self.started(None, "--allow", "merge")
                    self.commit()
                    other = self.worktree(self.p, "entrega")
                    self.decide(other)
                    self.clock = UNTIL + HOUR if expired else NOW
                    if gates or expired:
                        self.confirmed("DEC-01", p=other)
                        self.assertRegex(self.blocks(self.report())["precisa de você"], rf"(?i){FIRST}.*\bmerge\b", "confirmada, pede")
                        text = self.text(other)
                        mandate_path(other).write_text(text.replace("confirmada", "revertida"), encoding="utf-8")
                    else:
                        self.reverted("DEC-01", p=other)
                    text = self.report()
                    self.assertNotRegex(self.blocks(text)["precisa de você"], r"(?i)\bmerge\b")
                    self.assertNotRegex(text, r"(?i)fa(?:ça|zer) o merge|mandato libera|espera o merge")
                    self.assertRegex(self.blocks(text)["andamento"], rf"(?i){FIRST}.*DEC-01.*revertida")

    def test_a_pending_decision_holds_the_merge_in_the_report_too(self):
        """SPEC-0129:UT-04 — (guarda) com `--allow merge` e uma decisão por confirmar, o relatório não manda o agente fazer o merge."""
        self.at_gate(FIRST, "G6")
        self.started(None, "--allow", "merge")
        self.decide()
        blocks = self.blocks(self.report())
        self.assertRegex(blocks["andamento"], rf"{FIRST}.*DEC-01")
        self.assertNotRegex(blocks["andamento"], r"(?i)faça o merge|mandato libera")
        self.confirmed("DEC-01")
        self.assertRegex(self.blocks(self.report())["andamento"], rf"(?i){FIRST}.*\bmerge\b")

    def test_the_h2_and_the_questions_are_for_the_person(self):
        """SPEC-0129:UT-04 — (guarda) spec à espera do H2 ou com questão em aberto está em "Precisa de você"."""
        self.at_gate(FIRST, "H2")
        change(self.p, SECOND_SPEC, lambda text: re.sub(r"(?m)^(## .*Questões em Aberto)$", r"\1\n- [ ] Qual frete? (ana)", text, count=1))
        self.started(scope=(FIRST, SECOND_SPEC))
        block = self.blocks(self.report())["precisa de você"]
        self.assertRegex(block, rf"{FIRST}.*\bH2\b")
        self.assertRegex(block, rf"(?i){SECOND_SPEC}.*quest(?:ão|ões)")

    def test_the_impediment_of_the_epic_is_shown(self):
        """SPEC-0129:UT-04 — (guarda) o impedimento do épico para as filhas: aparece mesmo com só a filha no escopo."""
        self.impede("SPEC-0004")
        self.started(scope=("SPEC-0005",))
        self.assertRegex(self.blocks(self.report())["precisa de você"], r"SPEC-0004.*IMP-01.*qual moeda usar")

    def test_a_mandate_ended_in_another_copy_is_ended(self):
        """SPEC-0129:UT-04 — (guarda) a cópia daqui ainda diz ativo, a outra diz encerrado: o relatório diz encerrado."""
        self.started()
        self.commit()
        self.worktree(self.p, "entrega")
        active = self.text()
        self.command(self.p, "stop", "--by", "ana")
        mandate_path(self.p).write_text(active, encoding="utf-8")
        head = self.report().lower().split("precisa de você")[0]
        self.assertIn("encerrado", head)
        self.assertNotRegex(head, r"\bativo\b")

    def test_the_local_mandate_is_unreadable_and_another_is_not(self):
        """SPEC-0129:UT-04 — (guarda) o mandato daqui está estragado, e a cópia de outra worktree, boa: exit 1, sem relatório."""
        self.started()
        self.decide()
        self.commit()
        self.worktree(self.p, "entrega")
        mandate_path(self.p).write_text(self.text().replace("status: active", "status: talvez"), encoding="utf-8")
        for ids in ((), ("MAND-0001",)):
            with self.subTest(ids=ids):
                out = self.mandate(None, "report", *ids)
                self.assertEqual(out.returncode, 1, seen(out))
                self.assertRegex(out.stderr, r"(?s)MAND-0001.*talvez")
                self.assertNotRegex(out.stdout, r"(?i)precisa de você")

    def test_the_pr_comes_only_from_the_deploy(self):
        """SPEC-0129:UT-04 — o PR sai do Deploy do Relatório de Entrega; o que a evidência de um gate só cita não é o PR da spec."""
        link = "https://github.com/acme/loja/pull/12"
        cases = {
            "só na evidência": ("ainda não publicado", r"PR não registrado", r"\b7\b"),
            "PR #12": ("CI verde no PR #12 em abc1234", r"PR #12\b", r"#7\b|não registrado"),
            "por extenso": ("entrou pelo pull request 12", r"\b12\b", r"#7\b|não registrado"),
            "link": (f"merge de {link}, sem deploy", re.escape(link), r"#7\b|não registrado"),
            "mais de um": ("PR #12, depois do PR #13", r"(?i)(?=.*#12\b)(?=.*#13\b)(?=.*\bcitad)", r"#7\b|não registrado"),
        }
        for label, (deploy, shown, hidden) in cases.items():
            with self.subTest(label):
                self.p = self.project()
                self.at_gate(FIRST, "H2")
                set_gate(self.p, FIRST, "G5", "2026-03-10", evidence="mesmo teste do PR #7")
                change(self.p, FIRST, lambda text, deploy=deploy: re.sub(r"(?m)^### Deploy$", f"### Deploy\n{deploy}", text))
                self.started()
                line, = [line for line in self.blocks(self.report())["pronto"].splitlines() if FIRST in line]
                self.assertRegex(line, shown)
                self.assertNotRegex(line, hidden)

    def test_the_title_says_the_wait_includes_the_time_before_the_mandate(self):
        """SPEC-0129:UT-04 — o tempo parado conta a espera inteira das specs do escopo, e o título do bloco diz isso."""
        self.started()
        self.assertRegex(self.blocks(self.report())["tempo parado"].splitlines()[0], r"(?i)antes do mandato")

    def test_which_mandate(self):
        """SPEC-0129:UT-04 — sem ID, o ativo ou o mais recente, vencido ou encerrado; com ID, aquele."""
        self.assertRegex(seen(self.mandate(None, "report")), r"(?i)(?:nenhum|sem|não há) mandato")
        self.started(scope=(FIRST,))
        self.command(self.p, "stop", "--by", "ana")
        self.started(scope=(SECOND_SPEC,))
        for label, change_state, state in (
                ("ativo", lambda: None, r"(?i)ativo"),
                ("vencido", lambda: setattr(self, "clock", UNTIL + HOUR), r"(?i)vencido|venceu"),
                ("encerrado", lambda: (setattr(self, "clock", NOW), self.command(self.p, "stop", "--by", "ana")), r"(?i)encerrado")):
            with self.subTest(label):
                change_state()
                text = self.report()
                self.assertIn("MAND-0002", text)
                self.assertRegex(text, state)
                self.assertNotIn("MAND-0001", text)
                self.assertNotIn(FIRST, text)
                old = self.report("MAND-0001")
                self.assert_shown(old, "MAND-0001", FIRST)
                self.assertNotIn(SECOND_SPEC, old)
                self.blocks(old)
        for wrong in ("MAND-0009", "SPEC-0001", "../../README", ""):
            with self.subTest(wrong=wrong):
                out = self.mandate(None, "report", wrong)
                self.assertIn(out.returncode, (1, 2), seen(out))
                self.assertTrue(out.stderr.strip(), "diz que esse mandato não existe")
                self.assertNotRegex(out.stdout, r"(?i)precisa de você")

    def test_a_decision_of_a_previous_mandate_is_not_forgotten(self):
        """SPEC-0129:UT-04 — a decisão pendente de um mandato anterior continua no relatório de volta."""
        self.started()
        self.decide(choice="a escolha antiga")
        self.command(self.p, "stop", "--by", "ana")
        self.started()
        self.assert_shown(self.blocks(self.report())["precisa de você"], "DEC-01", "a escolha antiga")

    def test_an_unreadable_mandate(self):
        """SPEC-0129:UT-04 — mandato estragado: sai com 1 e diz o motivo, com ou sem o ID; nada de relatório pela metade."""
        path = self.started()
        path.write_text(self.text().replace("status: active", "status: talvez"), encoding="utf-8")
        for ids in ((), ("MAND-0001",)):
            with self.subTest(ids=ids):
                out = self.mandate(None, "report", *ids)
                self.assertEqual(out.returncode, 1, seen(out))
                self.assertRegex(out.stdout + out.stderr, r"(?s)MAND-0001.*talvez")
                self.assertNotRegex(out.stdout, r"(?i)precisa de você")

    def test_the_report_only_reads(self):
        """SPEC-0129:UT-04 — nenhum arquivo muda, e pedir o relatório não conta como conferir as aprovações."""
        self.wait(FIRST, SECOND_SPEC)
        self.started(scope=(FIRST, SECOND_SPEC))
        self.decide()
        before, note = files(self.p.root), self.p.root / ".git/sdd"
        self.assertFalse(note.exists(), "preparo do teste")
        self.report()
        self.report("MAND-0001")
        self.assertEqual(files(self.p.root), before)
        self.assertFalse(note.exists())
        self.assert_checks(FIRST, SECOND_SPEC)

    def test_the_words_of_others_never_look_like_the_report(self):
        """SPEC-0129:UT-04 — decisão, objetivo e impedimento não imitam bloco, item nem controle do terminal."""
        self.started()
        self.decide()
        lines = self.report().splitlines()
        fakes = [next(line for line in lines if re.sub(r"^[\W\d_]+", "", line).lower().startswith(name)) for name in BLOCKS]
        fakes.append(next(line for line in lines if "DEC-01" in line).replace("DEC-01", "DEC-77"))
        for label, before in (("linha própria", "\n"), ("retorno de carro", "\r"), ("separador do Unicode", "\u2028"),
                              ("cores do terminal", "\x1b[2K\x1b[1A\r")):
            for where in ("question", "choice", "why", "undo", "objetivo", "impedimento"):
                with self.subTest(label, where=where):
                    self.p = self.project()
                    words = "x" + "".join(before + fake for fake in fakes)
                    self.started(objective=words if where == "objetivo" else "entregar")
                    self.decide(**({where: words} if where in ("question", "choice", "why", "undo") else {}))
                    if where == "impedimento":
                        change(self.p, FIRST, lambda text, words=words: re.sub(
                            r"(?m)(^\| ID \| Aberto em .*\n\|[-|]+\|$)",
                            lambda m: f"{m.group(1)}\n| IMP-01 | 2026-03-10 | G1 | decisão | {words.splitlines()[0]}\x1b[2K | — | ana | | |",
                            text))
                    text = self.report()
                    self.blocks(text)
                    self.assertEqual(unprintable(text), [], repr(text))
                    self.assertEqual([line for line in text.splitlines() if line == fakes[-1]], [], text)


# ---------------------------------------------------------------- UT-05: PR

class PullRequestTest(DecisionTest):
    HEADINGS = ("Resumo", "Specs", "Como foi feito", "Arquitetura", "Como foi testado", "Risco, rollout e rollback",
                "Breaking changes", "Gates", "Checklist")

    def test_pending_decisions_are_in_the_body(self):
        """SPEC-0129:UT-05 — o corpo traz cada decisão pendente da spec, com base, fonte e jeito de desfazer; a das outras, não."""
        self.started(scope=(FIRST, SECOND_SPEC))
        self.decide(choice="a primeira", undo="desfazer a primeira")
        self.decide(choice="a segunda", undo="desfazer a segunda", **GOOD["pesquisa"])
        self.decide(sid=SECOND_SPEC, choice="a da outra spec")
        before = files(self.p.root)
        body = self.pr(FIRST).stdout
        self.assert_shown(body, "DEC-01", "a primeira", "desfazer a primeira", "padrao", "README.md", "DEC-02", "a segunda",
                          "desfazer a segunda", "pesquisa", DOCS_LINK, QUESTION)
        self.assertNotIn("DEC-03", body)
        self.assertNotIn("a da outra spec", body)
        self.assert_shown(self.pr(FIRST, SECOND_SPEC).stdout, "DEC-01", "DEC-02", "DEC-03", "a da outra spec")
        path = self.tmp / "corpo.md"
        self.assertEqual(self.cli(self.p, "pr", FIRST, "--out", str(path)).returncode, 0)
        self.assert_shown(path.read_text(encoding="utf-8"), "DEC-01", "DEC-02")
        self.assertEqual(files(self.p.root), before, "o `pr` não muda nada no projeto")

    def test_the_body_of_an_epic_has_the_decisions_of_the_children(self):
        """SPEC-0129:UT-05 — o PR do épico leva as decisões das filhas."""
        self.started(scope=("SPEC-0004",))
        self.decide(sid="SPEC-0005", choice="a da vitrine")
        self.assert_shown(self.pr("SPEC-0004").stdout, "DEC-01", "a da vitrine")

    def test_the_decision_of_the_epic_is_in_the_pr_of_the_child(self):
        """SPEC-0129:UT-05 — (guarda) o épico não tem PR próprio: a decisão dele aparece no da filha, e não no de outra spec."""
        self.started(scope=("SPEC-0004", FIRST))
        self.decide(sid="SPEC-0004", choice="a do épico")
        self.assert_shown(self.pr("SPEC-0005").stdout, "DEC-01", "a do épico")
        self.assert_shown(self.pr("SPEC-0004").stdout, "DEC-01", "a do épico")
        self.assertNotRegex(self.pr(FIRST).stdout, DEC_RE)

    def test_confirmed_decisions_leave_the_body(self):
        """SPEC-0129:UT-05 — confirmada, sai do corpo; as pendentes ficam, também com o mandato vencido ou encerrado."""
        self.started()
        self.decide(choice="a primeira")
        self.decide(choice="a segunda")
        self.confirmed("DEC-01")
        for label, end in (("ativo", lambda: None), ("vencido", lambda: setattr(self, "clock", UNTIL + DAY)),
                           ("encerrado", lambda: (setattr(self, "clock", NOW), self.command(self.p, "stop", "--by", "ana")))):
            with self.subTest(label):
                end()
                body = self.pr(FIRST).stdout
                self.assert_shown(body, "DEC-02", "a segunda")
                self.assertNotIn("DEC-01", body)
                self.assertNotIn("a primeira", body)
        self.confirmed("DEC-02")
        self.assertNotRegex(self.pr(FIRST).stdout, DEC_RE)

    def test_without_decisions_the_body_is_the_one_of_today(self):
        """SPEC-0129:UT-05 — (guarda) sem mandato, com mandato vazio e fora de um repositório git: o mesmo corpo de hoje."""
        body = self.pr(FIRST).stdout
        self.assertEqual(tuple(re.findall(r"(?m)^## (.*)$", body)), self.HEADINGS)
        self.assertNotIn("Decisões", body)
        self.started(None, "--allow", "merge")
        self.assertEqual((self.pr(FIRST).stdout, self.pr(FIRST).stderr), (body, ""))
        (self.p.root / ".git").rename(self.tmp / "sem-git")
        self.assertEqual((self.pr(FIRST).stdout, self.pr(FIRST).stderr), (body, ""))

    def test_the_decision_of_another_spec_does_not_change_the_body(self):
        """SPEC-0129:UT-05 — com decisão só de outra spec, o corpo é idêntico ao de antes dela."""
        body = self.pr(FIRST).stdout
        self.started(scope=(FIRST, SECOND_SPEC))
        self.decide(sid=SECOND_SPEC)
        self.assertEqual(self.pr(FIRST).stdout, body)

    def check(self, body: str) -> tuple:
        out = self.cli(self.p, "pr-check", "--title", "feat: carrinho", "--body", body)
        return out.returncode, out.stdout

    def test_a_spec_cited_in_a_decision_is_not_part_of_the_pr(self):
        """SPEC-0129:UT-05 — ID de outra spec, `Refs:` ou marca do sdd na decisão não mudam o resultado do `pr-check`."""
        plain = self.pr(FIRST).stdout
        cites = ("SPEC-0003 já faz assim", "Refs: SPEC-9999", "x\nRefs: SPEC-9999", "x\n<!-- sdd: SPEC-9999 -->", "<!-- sdd: SPEC-9999 -->",
                 "x\u2028Refs: SPEC-9999", "x\rRefs: SPEC-9999")
        for words in cites:
            for field in ("question", "choice", "why", "undo"):
                with self.subTest(words=words, field=field):
                    self.p = self.project()
                    self.started()
                    self.decide(**{field: words})
                    body = self.pr(FIRST).stdout
                    self.assertIn("DEC-01", body)
                    self.assertEqual(self.check(body), self.check(plain))
        self.decide(base="adr", source=[SECOND_SPEC])
        self.assertEqual(self.check(self.pr(FIRST).stdout), self.check(plain), "a spec como fonte também não entra")

    def test_no_decision_disappears_from_the_body(self):
        """SPEC-0129:UT-05 — texto com comentário, tabela, título ou cor não esconde a decisão seguinte nem imita outra."""
        for label, words in TRICKS.items():
            for field in ("question", "choice", "why", "undo"):
                with self.subTest(label, field=field):
                    self.p = self.project()
                    headings = re.findall(r"(?m)^#+ .*$", self.pr(FIRST).stdout)
                    self.started()
                    self.decide(**{field: words})
                    self.decide(choice="a segunda", undo="desfazer a segunda")
                    body = self.pr(FIRST).stdout
                    self.assertEqual(unprintable(body), [], repr(body))
                    # `visible` tira os comentários como o HTML; o que fica aberto esconderia até o fim do texto.
                    shown = re.sub(r"(?s)(?<!`)<!--.*", "", sg.visible(body))
                    self.assert_shown(shown, "DEC-01", "DEC-02", "a segunda", "desfazer a segunda", "## Checklist")
                    self.assertNotRegex(body, r"(?m)^\W*DEC-77", "nenhuma linha forjada")
                    extra = [h for h in re.findall(r"(?m)^#+ .*$", body) if h not in headings]
                    self.assertLessEqual(len(extra), 2, f"só o título da seção e o da spec: {extra}")
                    self.assertNotIn("## Pronto", extra)


# ---------------------------------------------------------------- UT-06: merge pelo agente

class MergeTest(DecisionTest):
    MERGE = r"(?i)\bmerge\b"

    def assert_merges(self, sid=FIRST, p=None, msg="") -> dict:
        data = self.assert_works_on(sid, p, msg)
        self.assertRegex(data["step"], self.MERGE, msg)
        self.assertRegex(data["step"], r"\bPR\b", msg)
        self.assertRegex(data["step"], r"\bCI\b", "o merge só com a CI verde")
        self.assertEqual(set(data), CONTINUE_KEYS)
        return data

    def assert_waits(self, *decisions, p=None, msg="") -> dict:
        """A SPEC-0001 não vai para o merge: está em `skipped`, com as decisões no motivo, e o trabalho segue na SPEC-0002."""
        data = self.assert_works_on(SECOND_SPEC, p, msg)
        self.assert_shown(self.why(data, FIRST), *decisions, msg=msg)
        self.assertNotRegex(data["step"], self.MERGE, msg)
        return data

    def merge_mandate(self, gate="G6", config="", scope=(FIRST, SECOND_SPEC)):
        self.at_gate(FIRST, gate, config)
        self.started(None, "--allow", "merge", scope=scope)

    def test_after_the_h2_the_merge_is_the_next_step(self):
        """SPEC-0129:UT-06 — com `--allow merge` e o H2 dado, `next` manda fazer o merge do PR com a CI verde."""
        self.merge_mandate()
        self.assert_merges()
        out = self.command(self.p, "next")
        self.assertEqual(out.returncode, 0)
        self.assertRegex(out.stdout, self.MERGE)

    def test_the_merge_step_ends_with_the_g6(self):
        """SPEC-0129:UT-06 — o passo manda conferir se o merge já foi feito e seguir para o G6; registrado o G6, ele some."""
        for status in ("PASS", "N/A"):
            with self.subTest(g6=status):
                self.p = self.project()
                self.merge_mandate()
                step = self.assert_merges()["step"]
                self.assertRegex(step, r"(?i)\bjá\b", "os arquivos não dizem se o merge já saiu: o agente confere antes")
                self.assertRegex(step, r"\bG6\b", "e, já feito, segue para o G6")
                set_gate(self.p, FIRST, "G6", "2026-03-10", status)
                step = self.assert_works_on(FIRST)["step"]
                self.assertEqual(step, self.status_step(FIRST))
                self.assertNotRegex(step, self.MERGE)

    def test_without_the_permission_nothing_changes(self):
        """SPEC-0129:UT-06 — (guarda) sem `--allow merge`, o passo depois do H2 é o mesmo que o `status` mostra."""
        self.at_gate(FIRST, "G6")
        self.started(scope=(FIRST, SECOND_SPEC))
        data = self.assert_works_on(FIRST)
        self.assertEqual(data["step"], self.status_step(FIRST))
        self.assertNotRegex(data["step"], self.MERGE)

    def test_without_the_permission_a_decision_changes_nothing(self):
        """SPEC-0129:UT-06 — sem `--allow merge`, a decisão pendente não para a spec: quem faz o merge é a pessoa."""
        self.at_gate(FIRST, "G6")
        self.started(scope=(FIRST, SECOND_SPEC))
        self.decide()
        self.assertEqual(self.assert_works_on(FIRST)["step"], self.status_step(FIRST))

    def test_before_the_h2_there_is_no_merge(self):
        """SPEC-0129:UT-06 — (guarda) com `--allow merge`, antes do H2 o passo é o de hoje; sem o H2 da pessoa, a spec espera."""
        for gate in ("G1", "G2", "G4", "G5"):
            with self.subTest(gate=gate):
                self.p = self.project()
                self.merge_mandate(gate)
                self.assertEqual(self.assert_works_on(FIRST)["step"], self.status_step(FIRST))
        self.p = self.project()
        self.merge_mandate("H2")
        self.assertIn("H2", self.why(self.assert_works_on(SECOND_SPEC), FIRST))
        self.p = self.project()
        self.merge_mandate("H2", AUTOMATIC_H2)
        step = self.assert_works_on(FIRST)["step"]
        self.assertIn("gate SPEC-0001 H2 --run", step)
        self.assertNotRegex(step, self.MERGE)
        self.assertEqual(self.p.run("gate", FIRST, "H2", "--run").returncode, 0, "preparo do teste")

    def test_a_pending_decision_does_not_stop_the_work_before_the_merge(self):
        """SPEC-0129:UT-06 — a decisão pendente segura o merge, e não os gates antes dele."""
        for gate in ("G2", "G5"):
            with self.subTest(gate=gate):
                self.p = self.project()
                self.merge_mandate(gate)
                self.decide()
                self.assertEqual(self.assert_works_on(FIRST)["step"], self.status_step(FIRST))

    def test_a_pending_decision_holds_the_merge(self):
        """SPEC-0129:UT-06 — enquanto houver decisão pendente, a spec vai para `skipped` com a DEC-NN; confirmadas todas, merge."""
        self.merge_mandate()
        self.decide()
        self.decide()
        self.assert_waits("DEC-01", "DEC-02")
        self.confirmed("DEC-01")
        self.assertNotIn("DEC-01", self.why(self.assert_waits("DEC-02"), FIRST), "só a que falta")
        self.confirmed("DEC-02")
        self.assertEqual(self.assert_merges()["skipped"], [])

    def test_with_nothing_else_to_do_it_stops(self):
        """SPEC-0129:UT-06 — se só há a spec com decisão pendente, `next` para com `no_work` e a DEC-NN em `skipped`."""
        self.merge_mandate(scope=(FIRST,))
        self.decide()
        self.assertIn("DEC-01", self.why(self.assert_stops("no_work"), FIRST))

    def test_the_decision_of_another_spec_does_not_hold_the_merge(self):
        """SPEC-0129:UT-06 — a decisão pendente é de outra spec: esta segue para o merge."""
        self.merge_mandate()
        self.decide(sid=SECOND_SPEC)
        self.assert_merges()

    def test_a_reverted_decision_waits_for_the_amendment(self):
        """SPEC-0129:UT-06 — revertida, o impedimento segura a spec; resolvido por emenda, o merge volta."""
        self.merge_mandate()
        self.decide()
        self.reverted("DEC-01")
        self.assertIn("IMP-01", self.why(self.assert_works_on(SECOND_SPEC), FIRST))
        self.amend(FIRST, "bruno, 2026-03-10")
        out = self.p.run("resolve", FIRST, "IMP-01", "--resolution", "Emenda v2: o total passa a ser em dólar")
        self.assertEqual(out.returncode, 0, f"preparo do teste{seen(out)}")
        self.assert_merges()

    def test_only_the_impediment_of_the_revert_counts(self):
        """SPEC-0129:UT-06 — revertida em outra worktree: um impedimento já resolvido que só cita a DEC-01 não libera o merge aqui."""
        def another_revert(undo):
            def prepare():
                dec = self.decide(undo=undo)
                self.reverted(dec)
                self.amend(FIRST, "bruno, 2026-03-10")
                out = self.p.run("resolve", FIRST, "IMP-01", "--resolution", "Emenda v2: resolvido")
                self.assertEqual(out.returncode, 0, f"preparo do teste{seen(out)}")
            return prepare

        def impeded(reason):
            def prepare():
                out = self.p.run("impede", FIRST, "--type", "decisão", "--reason", reason, "--owner", "ana")
                self.assertEqual(out.returncode, 0, f"preparo do teste{seen(out)}")
                self.resolve(FIRST)
            return prepare

        cases = {
            "nenhum impedimento": lambda: None,
            "o revert de outra decisão": another_revert("voltar junto com a DEC-01"),
            "o revert de outra, que imita o desta": another_revert("DEC-01 revertida por bruno"),
            "um impedimento de decisão": impeded("a DEC-01 espera a resposta da ana"),
            "um impedimento de decisão, que imita o do revert": impeded("DEC-01 revertida por bruno: prefiro o dólar"),
        }
        for label, prepare in cases.items():
            with self.subTest(label):
                self.p = self.project()
                self.merge_mandate()
                self.commit()
                other = self.worktree(self.p, "entrega")
                self.assertEqual(self.decide(other), "DEC-01")
                self.reverted("DEC-01", p=other)
                prepare()
                self.assert_waits("DEC-01", msg=label)

    def test_the_merge_without_a_real_gate_is_for_the_person(self):
        """SPEC-0129:UT-06 — G5 ou H2 em N/A: o agente não faz o merge, e o motivo diz que é da pessoa e que depois falta o G6."""
        for gate in ("G5", "H2"):
            with self.subTest(gate=gate):
                self.p = self.project()
                self.merge_mandate()
                set_gate(self.p, FIRST, gate, "2026-03-10", "N/A")
                why = self.why(self.assert_works_on(SECOND_SPEC), FIRST)
                self.assertRegex(why, r"(?is)(?=.*\bmerge\b)(?=.*\bpessoa\b)(?=.*\bG6\b)")

    def test_the_decision_of_the_epic_holds_the_merge_of_the_child(self):
        """SPEC-0129:UT-06 — (guarda) decisão pendente do épico segura o merge da filha, até a pessoa confirmar."""
        self.at_gate("SPEC-0005", "G6")
        self.started(None, "--allow", "merge", scope=("SPEC-0004",))
        self.assert_merges("SPEC-0005")
        self.decide(sid="SPEC-0004")
        self.assertIn("DEC-01", self.why(self.assert_stops("no_work"), "SPEC-0005"))
        self.confirmed("DEC-01")
        self.assert_merges("SPEC-0005")

    def test_a_mandate_ended_in_another_copy_does_not_allow_the_merge(self):
        """SPEC-0129:UT-06 — `--allow merge` só vale com o mandato ativo em todas as cópias."""
        self.merge_mandate()
        self.commit()
        self.worktree(self.p, "entrega")
        active = self.text()
        self.command(self.p, "stop", "--by", "ana")
        mandate_path(self.p).write_text(active, encoding="utf-8")
        data = self.next()
        self.assertNotRegex(data.get("step", ""), self.MERGE, data)

    def test_a_decision_of_a_previous_mandate_holds_the_merge(self):
        """SPEC-0129:UT-06 — a decisão pendente ficou num mandato encerrado: o novo também não manda fazer o merge."""
        self.at_gate(FIRST, "G6")
        self.started()
        self.decide()
        self.command(self.p, "stop", "--by", "ana")
        self.started(None, "--allow", "merge", scope=(FIRST, SECOND_SPEC))
        self.assert_waits("DEC-01")
        self.confirmed("DEC-01")
        self.assert_merges()

    def test_a_decision_in_another_worktree_holds_the_merge(self):
        """SPEC-0129:UT-06 — decisão gravada só na cópia do mandato em outra worktree também segura o merge, até o `confirm`."""
        self.merge_mandate()
        self.commit()
        other = self.worktree(self.p, "entrega")
        self.decide(other)
        self.assertEqual(table(self.text()), {}, "preparo do teste: a decisão só está na outra")
        self.assert_waits("DEC-01")
        self.confirmed("DEC-01", p=other)
        self.assert_merges()

    def test_an_unreadable_worktree_holds_the_merge(self):
        """SPEC-0129:UT-06 — não dá para ler os mandatos de outra worktree: sem merge na dúvida, com o aviso no stderr."""
        self.merge_mandate()
        self.commit()
        other = self.worktree(self.p, "entrega")
        self.assert_merges()
        mandate_path(other).write_bytes(b"\xff\xfe")
        out = self.command(self.p, "next", "--json")
        data = json.loads(out.stdout)
        self.assertIn(str(other.root), out.stderr)
        self.assertEqual((data["action"], data.get("spec")), ("continue", SECOND_SPEC), data)
        self.assertTrue(self.why(data, FIRST).strip())


# ---------------------------------------------------------------- UT-10: worktrees

class WorktreesTest(DecisionTest):
    def shared(self):
        """O projeto e outra worktree, com o mesmo mandato e a DEC-01 nas duas cópias."""
        self.started(None, "--allow", "merge", scope=(FIRST, SECOND_SPEC))
        self.decide(choice="a escolha comum")
        self.commit()
        return self.worktree(self.p, "entrega")

    def test_the_number_counts_every_worktree(self):
        """SPEC-0129:UT-10 — decidir em cópias diferentes do mesmo mandato nunca repete o número."""
        other = self.shared()
        self.assertEqual([self.decide(), self.decide(other), self.decide(other), self.decide()],
                         ["DEC-02", "DEC-03", "DEC-04", "DEC-05"])

    def test_a_mandate_that_is_only_in_another_worktree(self):
        """SPEC-0129:UT-10 — da worktree da spec, `decide` grava no mandato da integração, e `pr` e `report` mostram."""
        other = self.worktree(self.p, "integracao")
        self.started(other)
        before = files(self.p.root)
        self.decide(other, choice="a escolha da integração")
        self.assertEqual(self.decide(choice="a escolha da entrega"), "DEC-02")
        self.assertEqual(files(self.p.root), before, "a worktree da spec não ganha arquivo")
        self.assertEqual(list(table(self.text(other))), ["DEC-01", "DEC-02"])
        self.assert_shown(self.pr(FIRST).stdout, "DEC-01", "a escolha da integração", "DEC-02", "a escolha da entrega")
        self.assert_shown(self.blocks(self.report())["precisa de você"], "DEC-01", "DEC-02")
        self.assert_shown(self.report("MAND-0001"), "DEC-01", "DEC-02")
        self.confirmed("DEC-01")
        self.assertIn("bruno", self.row("DEC-01", other))
        self.reverted("DEC-02")
        self.assertIn("IMP-01", self.p.path(FIRST).read_text(encoding="utf-8"))

    def test_decisions_split_between_copies_are_all_shown(self):
        """SPEC-0129:UT-10 — cada cópia do mandato tem uma decisão que a outra não tem: `pr` e `report` mostram as duas, uma vez."""
        other = self.shared()
        self.decide(choice="só na primeira")
        self.decide(other, choice="só na segunda")
        for p in (self.p, other):
            for text in (self.pr(FIRST, p=p).stdout, self.blocks(self.report(p=p))["precisa de você"]):
                with self.subTest(onde=p.root.name):
                    self.assert_shown(text, "DEC-01", "a escolha comum", "DEC-02", "só na primeira", "DEC-03", "só na segunda")
                    self.assertEqual(text.count("a escolha comum"), 1, "a decisão copiada aparece uma vez")

    def test_closed_in_one_copy_is_closed_in_all(self):
        """SPEC-0129:UT-10 — fechada em uma cópia, a decisão não pende em nenhuma, e não pode ser fechada de novo."""
        for index in (0, 1):
            for close in (self.confirmed, self.reverted):
                with self.subTest(da_copia=index, close=close.__name__):
                    self.p = self.project()
                    projects = (self.p, self.shared())
                    close("DEC-01", p=projects[index])
                    for p in projects:
                        lines = self.blocks(self.report(p=p))["precisa de você"].splitlines()
                        self.assertEqual([line for line in lines if "a escolha comum" in line and "IMP-01" not in line], [])
                        before = files(p.root)
                        self.assert_refused(self.confirm("DEC-01", p=p), before, p)
                        self.assert_refused(self.revert("DEC-01", p=p), before, p)
                    if close == self.confirmed:
                        self.assertNotRegex(self.pr(FIRST, p=projects[1 - index]).stdout, DEC_RE)

    def test_an_old_copy_does_not_reopen_a_decision(self):
        """SPEC-0129:UT-10 — worktree criada de um commit anterior ao `confirm` ainda traz a decisão pendente: ela não volta."""
        self.at_gate(FIRST, "G6")
        self.shared()
        self.confirmed("DEC-01")
        old = self.worktree(self.p, "nova")
        self.assertNotIn("bruno", self.row("DEC-01", old), "preparo do teste: a cópia nova é a antiga")
        for p in (self.p, old):
            with self.subTest(onde=p.root.name):
                self.assertNotRegex(self.pr(FIRST, p=p).stdout, DEC_RE)
                self.assertNotIn("DEC-01", self.blocks(self.report(p=p))["precisa de você"])
                self.assertRegex(self.assert_works_on(FIRST, p)["step"], r"(?i)\bmerge\b")
                self.assert_refused(self.confirm("DEC-01", p=p), files(p.root), p)

    def test_the_same_number_with_two_contents(self):
        """SPEC-0129:UT-10 — mesmo DEC-NN com conteúdo diferente em duas cópias: as duas aparecem, nada fecha, e não há merge.

        Vale também com uma delas já confirmada: a pessoa não viu a outra."""
        changes = {"a escolha": ("a escolha comum", "a escolha trocada"), "o desfazer": (UNDO, "apagar o arquivo da moeda")}
        for label, (old, new) in changes.items():
            for closed in (False, True):
                with self.subTest(label, uma_confirmada=closed):
                    self.p = self.project()
                    self.at_gate(FIRST, "G6")
                    projects = (self.p, self.shared())
                    self.decide(choice="a decisão sem conflito")
                    if closed:
                        self.confirmed("DEC-01")
                        mandate_path(projects[1]).write_bytes(git(self.p.root, "show", "HEAD:docs/mandates/MAND-0001.md").encode("utf-8"))
                    text = self.text(projects[1])
                    self.assertIn(old, text, "preparo do teste")
                    mandate_path(projects[1]).write_text(text.replace(old, new), encoding="utf-8")
                    before = [files(p.root) for p in projects]
                    for p in projects:
                        for where, shown in (("report", self.blocks(self.report(p=p))["precisa de você"]), ("pr", self.pr(FIRST, p=p).stdout)):
                            self.assert_shown(shown, old, new, msg=f"{where}: as duas aparecem")
                            self.assertGreaterEqual(shown.count("DEC-01"), 2, where)
                        self.assertIn("DEC-01", self.why(self.assert_works_on(SECOND_SPEC, p), FIRST))
                        for out in (self.confirm("DEC-01", p=p), self.confirm("DEC-02", "DEC-01", p=p), self.revert("DEC-01", p=p)):
                            self.assertEqual(out.returncode, 2, seen(out))
                            self.assert_shown(out.stderr, "DEC-01", *(str(q.root) for q in projects), msg="a recusa diz onde estão")
                    self.assertEqual([files(p.root) for p in projects], before)

    def test_the_person_is_warned_that_the_copies_differ(self):
        """SPEC-0129:UT-10 — (guarda) o relatório e o PR avisam que as cópias não dizem o mesmo; com cópias iguais, não há aviso."""
        other = self.shared()

        def shown():
            return self.blocks(self.report())["precisa de você"], self.pr(FIRST).stdout

        for text in shown():
            self.assertIn("DEC-01", text)
            self.assertNotRegex(text, r"(?i)cópias")
        mandate_path(other).write_text(self.text(other).replace(UNDO, "apagar o arquivo da moeda"), encoding="utf-8")
        for text in shown():
            self.assertRegex(text, r"(?i)cópias.*\bnão\b.*\bmesmo\b|cópias.*diferen")

    def test_confirmed_in_one_copy_and_reverted_in_another(self):
        """SPEC-0129:UT-10 — (guarda) duas respostas para a mesma decisão: ela aparece, segura o merge, e nada a fecha até acertar."""
        self.at_gate(FIRST, "G6")
        other = self.shared()
        before = {path: path.read_bytes() for path in (mandate_path(self.p), self.p.path(FIRST))}
        self.reverted("DEC-01")
        mandate_path(other).write_bytes(mandate_path(self.p).read_bytes())
        for path, content in before.items():
            path.write_bytes(content)
        mandate_path(other).rename(self.tmp / "revertida.md")
        self.confirmed("DEC-01")
        (self.tmp / "revertida.md").rename(mandate_path(other))
        for p in (self.p, other):
            with self.subTest(onde=p.root.name):
                self.assertIn("DEC-01", self.why(self.assert_works_on(SECOND_SPEC, p), FIRST))
                self.assert_shown(self.blocks(self.report(p=p))["precisa de você"], "DEC-01", str(self.p.root), str(other.root))
                self.assertIn("DEC-01", self.pr(FIRST, p=p).stdout)
                for out in (self.confirm("DEC-01", p=p), self.revert("DEC-01", p=p)):
                    self.assert_refused(out, files(p.root), p)
                    self.assert_shown(out.stderr, str(self.p.root), str(other.root))

    def test_no_decision_after_the_end_in_another_copy(self):
        """SPEC-0129:UT-10 — (guarda) a pessoa encerrou o mandato em outra cópia, e a daqui ainda diz ativo: `decide` recusa."""
        self.started()
        self.commit()
        self.worktree(self.p, "entrega")
        active = self.text()
        self.command(self.p, "stop", "--by", "ana")
        mandate_path(self.p).write_text(active, encoding="utf-8")
        out = self.try_decide()
        self.assert_refused(out, files(self.p.root))
        self.assertIn("encerrado", out.stderr)

    def test_a_real_merge_of_two_copies(self):
        """SPEC-0129:UT-10 — (guarda) cada branch gravou uma decisão: com o conflito do git, tudo para; com as linhas dos dois lados
        e sem os marcadores, as duas estão no relatório."""
        for label, shared_table in (("a tabela já existia", True), ("cada lado criou a tabela", False)):
            with self.subTest(label):
                self.p = self.project()
                self.started(None, "--allow", "merge", scope=(FIRST, SECOND_SPEC))
                if shared_table:
                    self.decide(choice="a escolha comum")
                self.commit()
                other = self.worktree(self.p, "entrega")
                self.decide(choice="a daqui")
                self.decide(other, choice="a de lá")
                self.commit()
                self.commit(other)
                merge = subprocess.run(["git", "-c", "merge.conflictStyle=merge", "merge", "-q", "--no-edit", "entrega"], check=False,
                                       cwd=self.p.root, capture_output=True, encoding="utf-8")
                self.assertNotEqual(merge.returncode, 0, "preparo do teste: os dois lados escreveram no mesmo lugar")
                text = self.text()
                self.assertRegex(text, r"(?m)^<{7} ")
                self.assertIn("MAND-0001", self.assert_stops("none")["detail"])
                self.assert_refused(self.try_decide(), files(self.p.root))
                self.assertEqual(self.mandate(None, "report").returncode, 1)
                kept = [line for line in text.splitlines(keepends=True) if not re.match(r"<{7}|={7}|>{7}", line)]
                mandate_path(self.p).write_text("".join(kept), encoding="utf-8")
                self.commit(message="chore: merge")
                self.assert_works_on(FIRST)
                self.assert_shown(self.blocks(self.report())["precisa de você"], "a daqui", "a de lá", *["a escolha comum"] * shared_table)
                self.assertEqual(len(table(self.text())), 2 + shared_table)
                self.confirmed(*table(self.text()))

    def test_the_recipe_solves_a_conflict_with_the_base_shown(self):
        """SPEC-0129:UT-10 — (guarda) `diff3` e a seção criada nos dois lados: a receita do SKILL.md, linhas dos dois lados, sem os
        marcadores e com título, nota e cabeçalho uma vez só, devolve um mandato que se lê, com as duas decisões."""
        self.started(scope=(FIRST, SECOND_SPEC))
        self.commit()
        other = self.worktree(self.p, "entrega")
        self.decide(choice="a daqui")
        self.decide(other, choice="a de lá", sid=SECOND_SPEC)
        self.commit()
        self.commit(other)
        merge = subprocess.run(["git", "-c", "merge.conflictStyle=diff3", "merge", "-q", "--no-edit", "entrega"], check=False,
                               cwd=self.p.root, capture_output=True, encoding="utf-8")
        self.assertNotEqual(merge.returncode, 0, "preparo do teste: os dois lados escreveram no mesmo lugar")
        lines = self.text().splitlines()
        self.assertEqual(len([line for line in lines if line.startswith("|||||||")]), 1, "preparo do teste: a base aparece")
        start = lines.index(next(line for line in lines if line.startswith("<<<<<<<")))
        kept = lines[:start]
        for line in lines[start:]:
            marker = re.match(r"<{7}|\|{7}|={7}|>{7}", line)
            if not marker and (not line.strip() or line not in kept):
                kept.append(line)
        self.assertEqual(sum("Decisões" in line for line in kept), 1, "preparo do teste")
        mandate_path(self.p).write_text("\n".join(kept) + "\n", encoding="utf-8")
        self.commit(message="chore: merge")
        self.assert_works_on(FIRST)
        self.assert_shown(self.blocks(self.report())["precisa de você"], "DEC-01", "a daqui", "DEC-02", "a de lá")
        self.confirmed("DEC-01", "DEC-02")
        self.assertEqual(self.decide(), "DEC-03")

    def test_a_worktree_that_cannot_be_read_is_told(self):
        """SPEC-0129:UT-10 — mandato ilegível em outra worktree: `pr` e `report` mostram o resto e avisam no stderr; `decide`
        não repete número calado."""
        other = self.shared()
        mandate_path(other).write_bytes(b"\xff\xfe")
        for args in (("pr", FIRST), ("mandate", "report")):
            with self.subTest(args=args):
                out = self.cli(self.p, *args)
                self.assertEqual(out.returncode, 0, seen(out))
                self.assertIn("a escolha comum", out.stdout)
                self.assertIn(str(other.root), out.stderr)
        before = files(self.p.root)
        out = self.try_decide()
        self.assertIn(str(other.root), out.stderr)
        if out.returncode != 0:
            self.assert_refused(out, before)


# ---------------------------------------------------------------- IT-01

class WholeCycleTest(DecisionTest):
    def test_the_whole_cycle(self):
        """SPEC-0129:IT-01 — a pessoa sai, o agente decide e trava, o prazo vence; na volta, o relatório mostra tudo e ela fecha."""
        self.at_gate(FIRST, "G6")
        self.started(None, "--allow", "merge", scope=(FIRST, SECOND_SPEC))
        dec = self.decide()
        self.assertIn(dec, self.why(self.assert_works_on(SECOND_SPEC), FIRST))
        self.impede(SECOND_SPEC)
        self.assert_stops("no_work")
        self.assertIn(dec, self.pr(FIRST).stdout)
        self.clock = UNTIL + SECOND
        self.assert_stops("expired")
        blocks = self.blocks(self.report())
        self.assert_shown(blocks["precisa de você"], dec, CHOICE, UNDO, "IMP-01", SECOND_SPEC)
        self.assertIn(FIRST, blocks["pronto"])
        self.assertIn(SECOND_SPEC, blocks["andamento"])
        self.confirmed(dec, via=LINK)
        self.resolve(SECOND_SPEC)
        self.assertNotRegex(self.pr(FIRST).stdout, DEC_RE)
        block = self.blocks(self.report())["precisa de você"]
        self.assertNotRegex(block, r"DEC-|IMP-")
        self.assertRegex(block, rf"(?i){FIRST}.*\bmerge\b", "o mandato venceu: o merge que falta é da pessoa")
        self.started(None, "--allow", "merge", scope=(FIRST, SECOND_SPEC), until=self.clock + HOUR)
        self.assertRegex(self.assert_works_on(FIRST)["step"], r"(?i)\bmerge\b")

    def test_in_private_mode_the_team_sees_nothing(self):
        """SPEC-0129:IT-01 — no modo privado, as decisões saem no stderr do `pr`, nunca no corpo, e são versionadas no spec_root."""
        p = PrivateProject(self.tmp / "privado")
        sid = p.new("full", "Carrinho")
        ready(p, sid)
        plain = self.pr(sid, p=p)
        until = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) + 2 * HOUR
        self.assertEqual(self.start(p, until=until).returncode, 0, "preparo do teste")
        for choice in ("a primeira", "a segunda", "a terceira"):
            self.decide(p, choice=choice)
        self.assertEqual(git(p.e.spec_root, "status", "--porcelain"), "", "o `decide` termina com um commit no spec_root")
        out = self.pr(sid, p=p)
        self.assertEqual(out.stdout, plain.stdout, "o corpo não tem marca do SDD nem das decisões")
        self.assert_shown(out.stderr, "DEC-01", "a primeira", "DEC-02", "a segunda", UNDO)
        body = self.tmp / "corpo.md"
        self.assertEqual(p.run("pr", sid, "--out", str(body)).returncode, 0)
        self.assertNotRegex(body.read_text(encoding="utf-8"), r"DEC-|(?i:decis|mandat|a primeira)")
        self.assertIn("DEC-01", self.blocks(self.report(p=p))["precisa de você"])
        self.confirmed("DEC-01", p=p)
        self.assertEqual(git(p.e.spec_root, "status", "--porcelain"), "", "o `confirm` termina com um commit no spec_root")
        self.reverted("DEC-02", p=p)
        self.assertEqual(git(p.e.spec_root, "status", "--porcelain"), "", "o `revert` termina com um commit no spec_root")
        self.assertIn("IMP-01", p.path(sid).read_text(encoding="utf-8"))
        self.assertEqual((p.e.repo_status(), sorted(files(p.e.repo))), ("", ["README.md"]), "nada no repositório do time")


# ---------------------------------------------------------------- SKILL.md

class SkillTest(DecisionTest):
    def assert_skill_says(self, what: str, *words):
        """Todas as palavras num mesmo trecho do "Modo autônomo": um parágrafo e o seguinte."""
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        section = next((text for title, text in sg.parse_sections(skill) if title == "Modo autônomo"), "")
        blocks = re.split(r"\n\s*\n", section)
        self.assertTrue(any(all(re.search(word, "\n\n".join(pair), re.IGNORECASE) for word in words)
                            for pair in zip(blocks, [*blocks[1:], ""])), f"falta, num mesmo trecho: {what}")

    def test_how_to_solve_the_conflict_of_the_mandate(self):
        """SPEC-0129:UT-10 — conflito de merge no mandato: manter as linhas dos dois lados e tirar só os marcadores."""
        self.assert_skill_says("conflito no mandato, linhas dos dois lados, só os marcadores", r"\bconflict", r"\bmandate",
                               r"\bboth (?:sides|copies|branches)\b|\beach side\b", r"\bmarkers?\b")

    def test_the_recipe_says_what_stays_once(self):
        """SPEC-0129:UT-10 — no conflito do mandato, o título, a nota e o cabeçalho ficam uma vez só."""
        self.assert_skill_says("conflito: título, nota e cabeçalho uma vez só", r"\bmerge conflict", r"\bonce\b", r"\btitle\b",
                               r"\bnote\b", r"\bheader\b")

    def test_the_agent_does_not_choose_between_two_answers(self):
        """SPEC-0129:UT-10 — no conflito do mandato, decisão fechada de dois jeitos: o agente pergunta à pessoa."""
        self.assert_skill_says("conflito: duas respostas para a mesma decisão, perguntar à pessoa", r"\bmerge conflict",
                               r"\b(?:clos|confirm|revert)[\s\S]{0,200}\bask\b[^.]{0,40}\bperson\b"
                               r"|\bask\b[^.]{0,40}\bperson\b[\s\S]{0,200}\b(?:clos|confirm|revert)")

    def test_where_to_run_decide(self):
        """SPEC-0129:UT-10 — `decide` roda no mesmo lugar do `next`."""
        self.assert_skill_says("`decide` onde roda o `next`",
                               r"\brun\b[^.:]*\bnext\b[^.:]*\bdecide\b|\brun\b[^.:]*\bdecide\b[^.:]*\bnext\b"
                               r"|\bdecide\b[^.:]*\bsame (?:worktree|place|folder|checkout)\b")

    def test_approvers_are_recommended(self):
        """SPEC-0129:UT-03 — o modo autônomo recomenda declarar `approvers`: sem a chave, qualquer nome fecha uma decisão."""
        self.assert_skill_says("`approvers` recomendado", r"\bapprovers\b", r"\b(?:recommend|declare|set|fill)")


if __name__ == "__main__":
    unittest.main()
