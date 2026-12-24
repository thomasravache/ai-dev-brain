#!/usr/bin/env python3
"""Deterministic tooling for the gluon-spec skill, formerly sdd-management (stdlib only). Run with --help."""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import errno
import hashlib
import heapq
import html
import json
import math
import os
import re
import shlex
import shutil
import signal
import stat
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from collections import Counter, defaultdict, deque
from contextlib import contextmanager, nullcontext, suppress
from pathlib import Path

SDD_TOOL_VERSION = "2026.12.8"
SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = SKILL_DIR / "references"
ASSETS_DIR = SKILL_DIR / "assets"
VENDORED_TOOL = "tools/sdd/spec_graph.py"

SPEC_ID_RE = re.compile(r"^SPEC-\d{4,}$")
ADR_ID_RE = re.compile(r"^ADR-\d{4,}$")
SPEC_REF_RE = re.compile(r"\bSPEC-\d{4,}\b")
CONTRACT_REF_RE = re.compile(r"^(SPEC-\d{4,})(?:@v?(\d+))?$")
TEST_ID_RE = re.compile(r"\b(?:CH|UT|IT|CT|E2E)-\d{2,}\b")
TEST_DEF_RE = re.compile(r"\*\*((?:CH|UT|IT|CT|E2E)-\d{2,})\*\*")
TEST_TAG_RE = re.compile(r"\b(SPEC-\d{4,}):((?:CH|UT|IT|CT|E2E)-\d{2,})\b")
PLACEHOLDER_RE = re.compile(r"\{\{[^{}]*\}\}")
COMMENT_RE = re.compile(r"<!--(?:-?>|.*?--!?>)", re.DOTALL)  # `<!-->`, `<!--->` e `--!>` também fecham, como no HTML
FENCE_RE = re.compile(r"^[ \t]*(?P<fence>```|~~~).*?(?:^[ \t]*(?P=fence)[^\n]*$|\Z)", re.DOTALL | re.MULTILINE)
CONVENTIONAL_RE = re.compile(r"^(\w+)(?:\([^)]*\))?!?:")
WILDCARD_RE = re.compile(r"[*?]")
CHECKBOX_RE = re.compile(r"^\s*[-*] \[( |x|X)\]", re.MULTILINE)
UNCHECKED_RE = re.compile(r"^\s*[-*] \[ \]", re.MULTILINE)

STATUSES = ("proposed", "approved", "in-progress", "implemented", "deprecated")
OPEN = {"proposed", "approved", "in-progress"}
APPROVED_PLUS = {"approved", "in-progress", "implemented"}
DONE = {"implemented", "deprecated"}
STATUS_RANK = {"in-progress": 0, "approved": 1, "proposed": 2}
TIERS = ("lite", "full", "epic")
TYPES = ("feature", "fix", "refactor", "migration", "foundation")
TYPES_BY_TIER = {
    "lite": {"feature", "fix", "refactor"},
    "full": set(TYPES),
    "epic": {"feature", "migration", "foundation"},
}
SIZES = ("S", "M", "L")
ADR_STATUSES = ("proposed", "accepted", "rejected", "deprecated", "superseded")
ADR_ORIGINS = ("decision", "user", "as-is")
H1_POLICIES = ("chat", "pr-approval", "pr-comment")
GATE_ROWS = ("G0", "G1", "G2", "G3", "G4", "G5", "H2", "G6", "G7")
DELIVERY_SUBSECTIONS = ("O que foi entregue", "Como foi feito", "Verificação", "Definição de Pronto", "Deploy", "Pendências")
IMPEDIMENT_TYPES = ("spec", "decisão", "trabalho", "externo", "falha")
IMPEDIMENT_COLUMNS = ("ID", "Aberto em", "Fase/Gate", "Tipo", "Descrição", "Tentativas", "Responsável", "Resolução", "Fechado em")
IMP_ID_RE = re.compile(r"^IMP-(\d{2,})$")
# Registro de Achados (SPEC-0131): o achado grave ou repetido precisa de um destino antes do G4.
FINDINGS_SECTION = "Registro de Achados"
FINDING_COLUMNS = ("ID", "Data", "Origem", "Severidade", "Classe", "Achado", "Destino", "Prova", "Revisar em")
FINDING_ORIGINS = ("review", "ci", "production")
FINDING_SEVERITIES = ("blocker", "major", "minor")
FINDING_CLASS_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
ACH_ID_RE = re.compile(r"^ACH-(\d{2,})$")
FINDING_DATE = "%Y-%m-%dT%H:%M:%SZ"  # UTC com segundos: dá a ordem das repetições no mesmo dia
GUARD_TYPES = ("api", "tipo", "lint", "arquitetura", "teste", "spec")
NO_GUARD = "nenhum:"            # Destino de `guard --none`: "nenhum: <motivo>", com quem aceitou na Prova
ACCEPTED_BY = "aceito por "
GUARDRAIL_POLICIES = ("off", "warn", "fail")
GUARDRAIL_DEFAULTS = {"policy": "warn", "severities": ["blocker", "major"], "repeat_threshold": 2, "review_days": 180}
# Casos de Abuso (SPEC-0132): o tipo da mudança pede os casos; as perguntas e os casos prontos estão em references/security.md.
ABUSE_SECTION = "Casos de Abuso"
NO_ABUSE_EXAMPLE = "por que nada sensível muda"  # nas mensagens; copiado, não vale como motivo
SECURITY_TRIGGERS = ("acesso", "dinheiro", "dados-usuario", "upload", "integracao", "ia", "recurso-caro")
SECURITY_POLICIES = ("off", "warn", "fail")
SECURITY_DEFAULTS = {"cases": "warn", "extra": {}, "waived": {}, "paths": {}, "scans": {}}
SCAN_LAYERS = {"G5": ("secrets", "dependencies", "code", "iac"), "G6": ("dynamic",)}  # gate → camadas de security.scans
SCAN_WAIVER_RE = re.compile(r"N/A\b(.*)", re.IGNORECASE | re.DOTALL)
SCAN_MISSING = "varredura não configurada"
PRODUCTION_ENVS = ("production", "prod", "prd", "producao")  # comparados depois do norm()
# Propriedades (SPEC-0135): regras provadas com muitas entradas geradas; a prática está em references/testing.md.
PROPERTIES_SECTION = "Propriedades"
NO_PROPERTY_EXAMPLE = "por que nenhuma regra vale para toda entrada"
PROPERTY_COLUMNS = ("ID", "Para toda entrada…", "Origem", "Entradas e bordas", "Testes")
PROPERTY_DEFAULTS = {"policy": "warn", "triggers": ["dinheiro"]}
DOUBT_SOURCES = ("adr", "padrao", "pesquisa")  # onde o agente procura antes de decidir; também a ordem padrão
RECHECK_MINUTES = 30  # autonomy.approvals_recheck_minutes: por quanto tempo vale "conferi, e não há aprovação nova"
# Máquina no modo autônomo (SPEC-0137): os limites que o `machine` do sdd-config troca; 0 desliga o item.
MACHINE_DEFAULTS = {"min_free_memory_mb": 1024, "max_swap_pct": 90, "min_free_disk_mb": 2048, "min_battery_pct": 30}
MACHINE_COMMANDS = ("health_command", "agent_command")
NOT_A_COMMAND_RE = re.compile(r"true|false|[+-]?[0-9]+(?:[.,][0-9]+)?", re.IGNORECASE)  # quem quis ligar ou desligar
PROPERTY_ID_RE = re.compile(r"\bINV-\d+(?!-?\d)")  # INV-2024-001 é número de fatura
NO_PROPERTY_RE = re.compile(r"^[ \t>*-]*Nenhuma[ \t*]*[:—–-](.*)", re.MULTILINE)
ADR_REF_RE = re.compile(r"\bADR-\d{4,}\b")
CELL_SPLIT_RE = re.compile(r"(?<!\\)\|")
EXTERNAL_RE = re.compile(r"^([a-z][a-z0-9-]*):(\S+)$")
APPROVER_RE = re.compile(r"(\s*[^\s=][^=]*)=\s*[a-z][a-z0-9-]*:\S+")
COMMIT_TYPES = ("build", "chore", "ci", "docs", "feat", "fix", "perf", "refactor", "revert", "style", "test")
CONVENTIONAL_BY_TYPE = {"feature": "feat", "fix": "fix", "refactor": "refactor", "migration": "refactor", "foundation": "build"}
CHANGELOG_BY_TYPE = {"feature": "Added", "fix": "Fixed", "refactor": "Changed", "migration": "Changed", "foundation": "Added"}
CHANGELOG_CATEGORIES = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")
# PR de versão (SPEC-0125, ADR-0031): com `release`, o índice, o CHANGELOG e a versão só mudam no comando `release`.
INDEX_POLICIES = ("commit", "release")
RELEASE_DEFAULTS = {"index_policy": "commit", "release_marker": "", "release_prepare": ""}
PR_TITLE_DEFAULT = "{conv}: {title} [{id}]"
PR_TITLE_FIELDS = {"conv", "type", "title", "id", "scope"}
MERGE_GATES = ("G0", "G1", "G2", "G3", "G4")
# Merge messages that change-request platforms generate (GitHub, GitLab, Azure DevOps, Bitbucket); override with pr_merge_pattern.
PR_MERGE_PATTERN_DEFAULT = r"Merge pull request #?\d+|See merge request|Merged PR \d+|Merge pull request .* from|\(#\d+\)$|\(!\d+\)$"
SQUASH_PATTERN = r"\(#\d+\)$|\(!\d+\)$"
CONTROL_PATHS = ["tools/sdd/", "docs/specs/sdd-config.yml", "docs/adr/", ".githooks/"]

# Pillars of an end-to-end delivery. Neutral: each is a question the project answers with an ADR (or a recorded waiver).
PILLAR_CATALOG_VERSION = "2026.09"
PROFILES = ("minimo", "padrao", "rigoroso")
PILLARS = {
    "arquitetura": ("Arquitetura e fronteiras", "Como o sistema é dividido e quais dependências são proibidas?", "minimo"),
    "testes": ("Estratégia de testes", "Quais níveis de teste, onde rodam e o que é obrigatório?", "minimo"),
    "qualidade-codigo": ("Qualidade de código", "Formatação, lint, tipos e análise estática rodam automaticamente?", "minimo"),
    "entrega": ("Entrega contínua e ambientes", "Como o código chega a produção, e como volta atrás?", "minimo"),
    "fluxo-mudanca": ("Fluxo de mudança", "Como mudanças entram na branch principal e quem revisa?", "minimo"),
    "segredos-dados": ("Segredos e dados sensíveis", "Onde ficam credenciais e como dados pessoais são protegidos?", "minimo"),
    "seguranca-acesso": ("Identidade e acesso", "Como usuários e serviços se autenticam e o que cada um pode fazer?", "padrao"),
    "dependencias": ("Dependências e ciclo de vida da stack", "Como vulnerabilidades, atualizações e fim de suporte são tratados?", "padrao"),
    "observabilidade": ("Observabilidade", "Como se sabe que o sistema está saudável ou quebrado?", "padrao"),
    "resiliencia": ("Resiliência e recuperação", "Backups, tempo de recuperação e tolerância a falhas?", "padrao"),
    "dados-migracoes": ("Dados e migrações", "Como o schema evolui sem quebrar versões em uso?", "padrao"),
    "custo": ("Custo", "Quanto custa operar, com que premissas, e como é acompanhado?", "padrao"),
    "desempenho-escala": ("Desempenho e escala", "Quais metas de carga e latência, e como são verificadas?", "rigoroso"),
    "acessibilidade-conformidade": ("Acessibilidade e conformidade", "Quais normas (acessibilidade, legais, do setor) se aplicam?", "rigoroso"),
}
NA_RECURRENT_THRESHOLD = 3
JOURNEY_TAG_RE = re.compile(r"\[jornada:\s*([\w-]+)\]", re.IGNORECASE)
PHASES = ("DISCOVER", "SPEC (G0)", "APPROVAL (H1)", "PLAN (waves)", "EXECUTE (G1–G4)",
          "INTEGRATE (G5 + H2)", "DEPLOY (G6)", "CLOSE (G7)")
H1_QUESTION = ("Os contratos e os cenários de teste estão adequados e seguem o padrão atual? "
               "Digite 'Aprovado' para prosseguir ou solicite ajustes.")
H2_QUESTION = ("Onda N integrada: build, testes (unitários, integração, contrato, E2E), arquitetura e CI passando (G5). "
               "Deseja revisar antes de prosseguir? Digite 'Aprovado' para seguir ou solicite ajustes.")
H2_STEP = f"H2: pergunte exatamente: \"{H2_QUESTION}\""
G6_STEP = "G6: Release publica em staging pelo pipeline (smoke + E2E); produção só após confirmação explícita do usuário"
MERGE_STEP = ("MERGE: o mandato libera o merge do PR desta spec. Antes, confira se ele já foi feito: os arquivos não dizem. Se não foi, "
              "faça o merge só com a CI verde no último commit do PR; sem a CI verde, registre um `impede`. Se já foi, siga para o "
              f"{G6_STEP}")
GATE_STATUSES = ("N/A", "FAIL", "PENDING", "PASS")
LEGACY_DIRS = ("proposed", "approved", "implemented", "deprecated")
RED_TYPES = {"test"}
GREEN_TYPES = {"feat", "fix", "refactor", "perf"}

DEFAULT_TEST_PATHS = [
    "**/test/**", "**/tests/**", "**/__tests__/**", "**/e2e/**", "**/playwright/**", "**/cypress/**",
    "**/*Tests/**", "**/*Test/**", "**/*.test.*", "**/*.spec.*", "**/*.e2e.*",
    "**/*Tests.*", "**/*Test.*", "**/test_*.py", "**/*_test.*",
]
DEFAULT_SCOPE_EXEMPT = ["docs/specs/**", "docs/adr/**"]
MANDATES_SCOPE = "docs/mandates/**"  # sempre isento: o scope_exempt do projeto troca o padrão acima
DEFAULT_ROOT_DOCS = ["README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md"]
DEFAULT_MANIFESTS = [
    "**/package.json", "**/*.csproj", "**/*.fsproj", "**/Directory.Packages.props", "**/packages.config",
    "**/requirements*.txt", "**/pyproject.toml", "**/Pipfile", "**/go.mod", "**/pom.xml",
    "**/build.gradle", "**/build.gradle.kts", "**/Gemfile", "**/Cargo.toml", "**/composer.json",
    "**/pubspec.yaml", "**/Package.swift", "**/Podfile",
]

# (heading keyword, must have content before approval)
REQUIRED_SECTIONS = {
    "full": [
        ("Visão Geral", True), ("Motivação", True), ("Dependências", True),
        ("Decisão Arquitetural", True), ("Requisitos Não-Funcionais", True),
        ("Contrato", True), ("Plano de Testes", True), ("Plano de Rollout", True),
        ("Questões em Aberto", True), ("Aprovação", False), ("Checklist", False),
        ("Registro de Gates", False), ("Registro de Impedimentos", False),
        ("Relatório de Entrega", False), ("Emendas", False),
    ],
    "lite": [
        ("Problema", True), ("Causa Raiz", True), ("Mudança Proposta", True),
        ("Plano de Testes", True), ("Questões em Aberto", True), ("Aprovação", False),
        ("Checklist", False), ("Registro de Gates", False), ("Registro de Impedimentos", False),
        ("Relatório de Entrega", False), ("Emendas", False),
    ],
    "epic": [
        ("Visão", True), ("Escopo", True), ("Arquitetura Alvo", True), ("Decomposição", True),
        ("Estratégia de Entrega", True), ("Riscos", True), ("Critérios de Aceite", True),
        ("Questões em Aberto", True), ("Aprovação", False), ("Registro de Impedimentos", False),
        ("Relatório de Entrega", False), ("Emendas", False),
    ],
}


# ---------------------------------------------------------------- text utils

def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def slugify(text: str, limit: int = 60) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:limit].rstrip("-") or "spec"


def today() -> str:
    return dt.date.today().isoformat()


def now() -> dt.datetime:
    """O relógio do mandato, em UTC; só os testes o trocam."""
    return dt.datetime.now(dt.timezone.utc)


def valid_date(value: str) -> bool:
    try:
        dt.date.fromisoformat(value)
        return True
    except (TypeError, ValueError):
        return False


def parse_scalar(value: str):
    value = value.strip()
    if not value:
        return ""
    if value[0] == '"':
        m = re.match(r'^"((?:[^"\\]|\\.)*)"', value)
        return json.loads('"' + m.group(1) + '"') if m else value[1:]
    if value[0] == "'":
        m = re.match(r"^'((?:[^']|'')*)'", value)
        return m.group(1).replace("''", "'") if m else value[1:]
    value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        return [parse_scalar(item) for item in inner.split(",") if item.strip()]
    return value


YAML_KEY_RE = re.compile(r"^([A-Za-z_][\w-]*)\s*:(?:\s+(.*))?$")


def parse_yaml_subset(text: str) -> dict:
    """YAML subset: `key: value`, inline `[a, b]`, `- item` block lists and indented nested mappings."""
    rows = [(len(raw) - len(raw.lstrip(" ")), raw.strip()) for raw in text.splitlines()
            if raw.strip() and not raw.lstrip().startswith("#")]
    if not rows:
        return {}
    value, _ = _parse_block(rows, 0, rows[0][0])
    return value if isinstance(value, dict) else {}


def _parse_block(rows, i: int, indent: int):
    if rows[i][1].startswith("- ") or rows[i][1] == "-":
        items = []
        while i < len(rows) and rows[i][0] == indent and rows[i][1].startswith("-"):
            items.append(parse_scalar(rows[i][1][1:]))
            i += 1
        return items, i
    data = {}
    while i < len(rows) and rows[i][0] >= indent:
        if rows[i][0] > indent:
            i += 1
            continue
        pair = YAML_KEY_RE.match(rows[i][1])
        i += 1
        if not pair:
            continue
        key, rest = pair.group(1), (pair.group(2) or "").strip()
        if rest and not rest.startswith("#"):
            data[key] = parse_scalar(rest)
        elif i < len(rows) and (rows[i][0] > indent or (rows[i][0] == indent and rows[i][1].startswith("-"))):
            data[key], i = _parse_block(rows, i, rows[i][0])
        else:
            data[key] = ""
    return data, i


def fmt_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "[" + ", ".join(fmt_value(v) for v in value) + "]"
    value = str(value)
    if value == "":
        return ""
    if (re.search(r":\s|\s#|^[\[\]{}&*!|>'\"%@`,-]|^\s|\s$", value)
            or value.lower() in ("true", "false", "null", "yes", "no", "~")):
        return json.dumps(value, ensure_ascii=False)
    return value


def split_frontmatter(text: str):
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return None, text
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return "\n".join(lines[1:i]), "\n".join(lines[i + 1:])
    return None, text


def set_meta(text: str, key: str, value) -> str:
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("arquivo sem frontmatter")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError("frontmatter sem '---' de fechamento")
    rendered = f"{key}: {fmt_value(value)}".rstrip()
    for i in range(1, end):
        if re.match(rf"^{re.escape(key)}\s*:", lines[i]):
            j = i + 1
            while j < end and re.match(r"^\s*-\s+", lines[j]):
                j += 1
            lines[i:j] = [rendered]
            return "\n".join(lines)
    lines.insert(end, rendered)
    return "\n".join(lines)


def fence_after(line: str, fence: str) -> str:
    """A cerca de código aberta depois desta linha, "```" ou "~~~"; "" = nenhuma. Uma não fecha a outra."""
    mark = line.lstrip()[:3]
    if mark not in ("```", "~~~") or fence not in ("", mark):
        return fence
    return "" if fence else mark


def parse_sections(body: str):
    sections, heading, buf, fence = [], None, [], ""
    for line in body.split("\n"):
        fence = fence_after(line, fence)
        if not fence and line.startswith("## "):
            if heading is not None:
                sections.append((heading, "\n".join(buf)))
            heading, buf = line[3:].strip(), []
        elif heading is not None:
            buf.append(line)
    if heading is not None:
        sections.append((heading, "\n".join(buf)))
    return sections


def parse_tables(content: str):
    raw_tables, cur = [], []
    for line in content.split("\n"):
        s = line.strip()
        if s.startswith("|") and s.endswith("|") and len(s) > 1:
            cur.append([c.strip() for c in CELL_SPLIT_RE.split(s[1:-1])])
        elif cur:
            raw_tables.append(cur)
            cur = []
    if cur:
        raw_tables.append(cur)
    tables = []
    for t in raw_tables:
        if len(t) >= 2 and all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in t[1] if c):
            tables.append((t[0], t[2:]))
    return tables


def test_sort_key(tid: str):
    prefix, num = tid.split("-")
    return (["CH", "UT", "IT", "CT", "E2E"].index(prefix), int(num))


def parse_subsections(content: str):
    subs, heading, buf = [], None, []
    for line in content.split("\n"):
        if line.startswith("### "):
            if heading is not None:
                subs.append((heading, "\n".join(buf)))
            heading, buf = line[4:].strip(), []
        elif heading is not None:
            buf.append(line)
    if heading is not None:
        subs.append((heading, "\n".join(buf)))
    return subs


def find_sub(subs, keyword: str):
    key = norm(keyword)
    return next((content for heading, content in subs if key in norm(heading)), None)


def md_cell(text: str) -> str:
    """Texto livre numa célula: `|` não abre coluna, quebra vira espaço e `{{` não vira marcador por preencher (G0)."""
    text = re.sub(r"\{(?=\{)", r"{\\", str(text).replace("|", "\\|"))
    return re.sub(r"\r\n?|\n", " ", text)


def cell_text(cell: str) -> str:
    """O texto original de uma célula escrita com md_cell."""
    return re.sub(r"\{\\(?=\{)", "{", cell.replace("\\|", "|"))


# ---------------------------------------------------------------- globs

def glob_regex(pattern: str):
    pattern = pattern.strip()
    pattern = pattern.removeprefix("./")
    if not WILDCARD_RE.search(pattern):
        return re.compile("^" + re.escape(pattern.rstrip("/")) + "(?:/.*)?$")
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("^" + "".join(out) + "$")


def matches_any(path: str, patterns) -> bool:
    return any(glob_regex(p).match(path) for p in patterns)


def literal_prefix(pattern: str) -> str:
    m = WILDCARD_RE.search(pattern)
    return pattern[:m.start()] if m else pattern


def patterns_overlap(a: str, b: str) -> bool:
    """Conservative: may report overlap that doesn't exist, never misses a real one."""
    wa, wb = bool(WILDCARD_RE.search(a)), bool(WILDCARD_RE.search(b))
    if not wa and not wb:
        a2, b2 = a.rstrip("/"), b.rstrip("/")
        return a2 == b2 or a2.startswith(b2 + "/") or b2.startswith(a2 + "/")
    if wa != wb:
        wild, lit = (a, b) if wa else (b, a)
        lit = lit.rstrip("/")
        prefix = literal_prefix(wild)
        return (bool(glob_regex(wild).match(lit))
                or prefix.startswith(lit + "/")
                or ("**" in wild and lit.startswith(prefix)))
    pa, pb = literal_prefix(a), literal_prefix(b)
    return pa.startswith(pb) or pb.startswith(pa)


# ---------------------------------------------------------------- model

class Doc:
    def __init__(self, path: Path, text: str):
        self.path = path
        self.text = text
        fm, self.body = split_frontmatter(text)
        self.has_frontmatter = fm is not None
        self.meta = parse_yaml_subset(fm) if fm is not None else {}
        self._sections = None

    def scalar(self, key: str) -> str:
        v = self.meta.get(key, "")
        return v.strip() if isinstance(v, str) else ""

    def list(self, key: str):
        v = self.meta.get(key)
        if isinstance(v, list):
            return [x.strip() for x in v if isinstance(x, str) and x.strip()]
        if isinstance(v, str) and v.strip():
            return [v.strip()]
        return []

    @property
    def id(self) -> str:
        return self.scalar("id")

    @property
    def title(self) -> str:
        return self.scalar("title")

    @property
    def status(self) -> str:
        return self.scalar("status").lower()

    @property
    def tier(self) -> str:
        return self.scalar("tier").lower()

    @property
    def type(self) -> str:
        return self.scalar("type").lower()

    @property
    def legacy(self) -> bool:
        return self.scalar("legacy").lower() in ("true", "yes", "1")

    def section(self, keyword: str):
        if self._sections is None:
            self._sections = parse_sections(self.body)
        key = norm(keyword)
        for heading, content in self._sections:
            if key in norm(heading):
                return content
        return None


def contract_refs(doc: Doc):
    refs = []
    for raw in doc.list("consumes_contract"):
        m = CONTRACT_REF_RE.match(raw)
        if m:
            refs.append((m.group(1), int(m.group(2)) if m.group(2) else None, raw))
        else:
            refs.append((None, None, raw))
    return refs


def contract_version(doc: Doc) -> int:
    try:
        return int(doc.scalar("contract_version") or 1)
    except ValueError:
        return 1


def plan_test_ids(doc: Doc):
    plan = COMMENT_RE.sub("", doc.section("Plano de Testes") or "")
    return sorted(set(TEST_ID_RE.findall(plan)), key=test_sort_key)


PRIVATE_BANNER = "MODO PRIVADO"
# Comandos que gravam registros: em modo privado, cada um termina com um commit no git do spec_root.
RECORD_COMMANDS = {"new", "new-adr", "set", "gate", "impede", "resolve", "finding", "guard", "index", "upgrade",
                   "living-docs", "whats-new", "approve"}


def normalize_remote(url: str) -> str:
    """Chave do registro do modo privado: host/caminho do remoto, sem protocolo, usuário, porta e .git."""
    url = url.strip()
    m = (re.match(r"^[\w+.-]+://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+)$", url)
         or re.match(r"^(?:[^@/]+@)?([^/:]+):(?!//)(.+)$", url))
    if not m:
        return url.rstrip("/")
    path = m.group(2).strip("/")
    path = path.removesuffix(".git")
    return f"{m.group(1).lower()}/{path}"


def registry_path() -> Path:
    if os.environ.get("SDD_CONFIG_HOME"):
        return Path(os.environ["SDD_CONFIG_HOME"]) / "projects.json"
    base = Path(os.environ["XDG_CONFIG_HOME"]) if os.environ.get("XDG_CONFIG_HOME") else Path.home() / ".config"
    return base / "sdd" / "projects.json"


def load_registry() -> dict:
    path = registry_path()
    if not path.exists():
        return {"projects": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as e:
        die(f"registro inválido: {path}: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("projects", {}), dict):
        die(f"registro inválido: {path}: esperado um objeto com \"projects\"")
    data.setdefault("projects", {})
    return data


def save_registry(data: dict):
    path = registry_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def repo_keys(root: Path):
    """Chaves possíveis do repositório no registro: remoto normalizado e caminho da worktree principal."""
    keys = []
    code, out, _ = run_git(root, "remote", "get-url", "origin")
    if code == 0 and out.strip():
        keys.append(normalize_remote(out))
    code, out, _ = run_git(root, "rev-parse", "--git-common-dir")
    main = (root / out.strip()).resolve().parent if code == 0 and out.strip() else root.resolve()
    keys.append(str(main))
    return keys


def resolve_mode(root: Path):
    """Entrada do registro do usuário para o repositório em root, ou None (modo completo)."""
    if not registry_path().exists():
        return None
    projects = load_registry()["projects"]
    for key in repo_keys(root):
        entry = projects.get(key)
        if isinstance(entry, dict) and entry.get("mode") == "private" and entry.get("spec_root"):
            return {"key": key, "mode": "private", "spec_root": Path(entry["spec_root"]).expanduser(),
                    "sync": entry.get("sync") or "none"}
    return None


class Project:
    def __init__(self, root: Path, mode="auto"):
        """mode "auto" resolve o modo pelo registro (via git); retro passa o modo pronto (dict ou None) sem git."""
        self.root = root
        mode = resolve_mode(root) if mode == "auto" else mode
        self.private = mode is not None
        self.mode_key = mode["key"] if mode else None
        self.spec_root = mode["spec_root"] if mode else None
        self.sync = mode["sync"] if mode else "none"
        base = self.spec_root if mode else root / "docs"
        self.specs_dir = base / "specs"
        self.adr_dir = base / "adr"
        self.mandates_dir = base / "mandates"
        self.config_path = (self.spec_root if mode else self.specs_dir) / "sdd-config.yml"
        self.config = self._load_config()
        self.specs = {}
        self.adrs = {}
        self.load_issues = []
        self._load()

    def _load_config(self) -> dict:
        path = self.config_path
        return parse_yaml_subset(path.read_text(encoding="utf-8")) if path.exists() else {}

    def cfg(self, key: str, default: str = "") -> str:
        v = self.config.get(key)
        return v.strip() if isinstance(v, str) and v.strip() else default

    def cfg_list(self, key: str, default):
        v = self.config.get(key)
        if isinstance(v, list) and v:
            return [x for x in v if x]
        if isinstance(v, str) and v.strip():
            return [v.strip()]
        return list(default)

    def cfg_map(self, key: str) -> dict:
        v = self.config.get(key)
        return v if isinstance(v, dict) else {}

    def tracker(self) -> dict:
        t = self.cfg_map("tracker")
        provider = (t.get("provider") or "none").strip().lower() if isinstance(t.get("provider"), str) else "none"
        labels = t.get("labels") if isinstance(t.get("labels"), list) else ["sdd"]
        return {
            "provider": provider or "none",
            "project": t.get("project", "") if isinstance(t.get("project"), str) else "",
            "mode": t.get("mode", "push") if isinstance(t.get("mode"), str) else "push",
            "statuses": t.get("statuses") if isinstance(t.get("statuses"), dict) else {},
            "issue_types": t.get("issue_types") if isinstance(t.get("issue_types"), dict) else {},
            "blocked_label": t.get("blocked_label") or "sdd-bloqueado",
            "labels": labels,
        }

    def external_ref(self, doc: Doc):
        provider = self.tracker()["provider"]
        if provider == "none":
            return ""
        return next((e for e in doc.list("external") if e.startswith(provider + ":")), "")

    def scope_exempt(self):
        """Paths never out of scope: configured exemptions plus root docs, changelog and living docs updated at G7."""
        docs = self.cfg_list("root_docs", DEFAULT_ROOT_DOCS) + [self.cfg("changelog", "CHANGELOG.md")]
        if not self.private:
            docs += [v.strip() for v in self.cfg_map("living_docs").values() if isinstance(v, str)]
        return self.cfg_list("scope_exempt", DEFAULT_SCOPE_EXEMPT) + [MANDATES_SCOPE] + [d for d in docs if d]

    def max_parallel(self) -> int:
        try:
            return max(0, int(self.cfg("max_parallel", "0")))
        except ValueError:
            return 0

    def _load_dir(self, folder: Path, prefix: str, store: dict):
        if not folder.is_dir():
            return
        for path in sorted(folder.glob("*.md")):
            if path.name in ("INDEX.md", "README.md"):
                continue
            doc = Doc(path, path.read_text(encoding="utf-8"))
            if not doc.has_frontmatter:
                self.load_issues.append(("ERROR", path.name, "arquivo sem frontmatter — use `new`/`new-adr` ou `migrate`"))
                continue
            key = doc.id or path.stem
            if not key.startswith(prefix + "-"):
                self.load_issues.append(("WARN", path.name, f"id '{key}' não segue o padrão {prefix}-NNNN"))
            if key in store:
                self.load_issues.append(("ERROR", key, f"ID duplicado em {path.name} e {store[key].path.name}"))
                continue
            store[key] = doc

    def _load(self):
        self._load_dir(self.specs_dir, "SPEC", self.specs)
        self._load_dir(self.adr_dir, "ADR", self.adrs)
        legacy = [d for d in LEGACY_DIRS if (self.specs_dir / d).is_dir() and any((self.specs_dir / d).glob("*.md"))]
        if legacy:
            self.load_issues.append(("WARN", "docs/specs", f"layout legado encontrado ({', '.join(d + '/' for d in legacy)}) — rode `migrate`"))

    def children(self, epic_id: str):
        return sorted((d for d in self.specs.values() if d.scalar("parent") == epic_id), key=lambda d: d.id)

    def consumers(self, spec_id: str):
        out = []
        for d in sorted(self.specs.values(), key=lambda d: d.id):
            for pid, ver, _ in contract_refs(d):
                if pid == spec_id:
                    out.append((d, ver))
        return out

    def next_number(self, prefix: str) -> int:
        pattern = re.compile(rf"^{prefix}-(\d+)")
        folder, store = (self.specs_dir, self.specs) if prefix == "SPEC" else (self.adr_dir, self.adrs)
        nums = [0]
        if folder.is_dir():
            nums += [int(m.group(1)) for p in folder.rglob("*.md") for m in [pattern.match(p.name)] if m]
        nums += [int(m.group(1)) for k in store for m in [pattern.match(k)] if m]
        return max(nums) + 1

    def rel(self, path: Path) -> str:
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return str(path)


def find_root(start: Path) -> Path:
    start = start.resolve()
    for p in [start, *start.parents]:
        if (p / "docs" / "specs").is_dir() or (p / ".git").exists():
            return p
    return start


def commit_spec_root(spec_root: Path, sync: str, message: str):
    """Commit de tudo o que mudou no spec_root; push quando sync = push e há remoto. Falhas viram aviso."""
    run_git(spec_root, "add", "-A")
    if run_git(spec_root, "diff", "--cached", "--quiet")[0] == 0:
        return
    code, _, err = run_git(spec_root, "commit", "-q", "-m", message)
    if code != 0:
        print(f"aviso: commit no spec_root falhou ({spec_root}): {err.strip()}", file=sys.stderr)
        return
    remote = run_git(spec_root, "remote")[1].split()
    if sync == "push" and remote:
        code, _, err = run_git(spec_root, "push", "-q", remote[0], "HEAD")
        if code != 0:
            print(f"aviso: push do spec_root falhou ({remote[0]}): {err.strip()}", file=sys.stderr)


def commit_records(project: Project, message: str):
    """Modo privado: commit dos registros no git do spec_root (e push com sync: push)."""
    if project.private:
        commit_spec_root(project.spec_root, project.sync, message)


def spec_root_pending(spec_root: Path, sync: str):
    """Avisos sobre o spec_root: mudanças sem commit e commits sem push."""
    out = []
    changed = run_git(spec_root, "status", "--porcelain")[1].splitlines()
    if changed:
        out.append(f"spec_root com {len(changed)} mudança(s) sem commit em {spec_root}")
    if sync == "push":
        code, ahead, _ = run_git(spec_root, "rev-list", "--count", "@{u}..HEAD")
        if code == 0 and ahead.strip() not in ("", "0"):
            out.append(f"spec_root com {ahead.strip()} commit(s) sem push")
    return out


def cmd_private(project: Project, action: str, spec_root, sync):
    root = project.root
    registry = load_registry()
    projects = registry["projects"]
    if action == "status":
        if not project.private:
            print(f"modo completo: nenhuma entrada para este repositório em {registry_path()}")
            return 0
        print(f"modo privado: {project.mode_key}\n  spec_root: {project.spec_root}\n  sync: {project.sync}")
        for warning in spec_root_pending(project.spec_root, project.sync):
            print(f"⚠ {warning}")
        hook_warning = leak_hook_warning(root)
        if hook_warning:
            print(f"⚠ {hook_warning}")
        return 0
    if action == "detect":
        if not project.private:
            die("private detect: este repositório não está em modo privado (rode `private init`)")
        conv = team_conventions(project)
        write_team_block(project.config_path, conv)
        commit_records(project, "sdd: private detect")
        print(describe_team(conv))
        return 0
    if action == "off":
        key = next((k for k in repo_keys(root) if k in projects), None)
        if key is None:
            print("nada a desligar: este repositório não está no registro")
            return 0
        entry = projects.pop(key)
        save_registry(registry)
        print(f"modo privado desligado para {key}; o spec_root continua em {entry.get('spec_root')}")
        return 0
    if run_git(root, "rev-parse", "--is-inside-work-tree")[0] != 0:
        die("private init roda dentro de um repositório git")
    problem = leak_hook_problem()
    if problem and not team_hook_manager(root) and not leak_hook_path(root).exists():
        die(f"private init: {problem}")
    if run_git(root, "ls-files", "docs/specs")[1].strip():
        die("este repositório usa o SDD versionado (modo completo) em docs/specs; o modo privado é para "
            "repositórios onde o SDD não está no repositório")
    keys = repo_keys(root)
    key = keys[0]
    current = next((projects[k] for k in keys if isinstance(projects.get(k), dict)), {})
    if spec_root:
        target = Path(spec_root).expanduser()
    elif current.get("spec_root"):
        target = Path(current["spec_root"]).expanduser()
    else:
        data_home = Path(os.environ["XDG_DATA_HOME"]) if os.environ.get("XDG_DATA_HOME") else Path.home() / ".local/share"
        default_root = Path(registry["default_root"]).expanduser() if registry.get("default_root") else data_home / "sdd"
        target = default_root.joinpath(*key.split("/")[-2:])
    target = target.resolve()
    repo = Path(keys[-1])
    if target == repo or repo in target.parents:
        die(f"spec_root {target} fica dentro do repositório {repo}: as specs ficariam no clone do time; "
            "use uma pasta fora dele (padrão: <default_root>/<org>/<repo>)")
    sync = sync or current.get("sync") or "none"
    for k in keys:
        projects.pop(k, None)
    projects[key] = {"mode": "private", "spec_root": str(target), "sync": sync}
    save_registry(registry)
    (target / "specs").mkdir(parents=True, exist_ok=True)
    (target / "adr").mkdir(exist_ok=True)
    config = target / "sdd-config.yml"
    if not config.exists():
        config.write_text((TEMPLATES_DIR / "sdd-config.template.yml").read_text(encoding="utf-8"), encoding="utf-8")
        write_config_key(config, "sdd_version", SDD_TOOL_VERSION)  # SPEC-0078: só no config que o init cria
    if not (target / ".git").exists():
        run_git(target, "init", "-q")
    conv = team_conventions(Project(root))
    write_team_block(config, conv)
    commit_spec_root(target, sync, "sdd: private init")
    print(f"modo privado ativado para {key}\n  spec_root: {target}\n  sync: {sync}")
    print(describe_team(conv))
    print(install_leak_hook(root))
    return 0


LEAK_SECTION_TITLES = ("Mapa de Comportamentos", "Registro de Gates", "Relatório de Entrega",
                       "Registro de Impedimentos", FINDINGS_SECTION, "Questões em Aberto", "Definição de Pronto")
TEAM_HOOK_MARKERS = ((".husky", "husky"), ("lefthook.yml", "lefthook"), (".lefthook.yml", "lefthook"),
                     (".pre-commit-config.yaml", "pre-commit"))


def spec_root_forms(spec_root):
    """Formas conhecidas do mesmo spec_root, sem repetição: o caminho resolvido, a forma sob o HOME literal e
    sob o resolvido (absoluta e ~/) e, no macOS, o caminho sem o prefixo /private quando aponta para a mesma pasta."""
    root = Path(spec_root)
    forms = [str(root)]
    homes = []
    for home in (Path.home(), Path.home().resolve()):
        if home not in homes:
            homes.append(home)
    for base in homes:
        try:
            rel = root.relative_to(base)
        except ValueError:
            continue
        for home in homes:
            forms.append(str(home / rel))
        forms.append("~/" + rel.as_posix())
    if root.as_posix().startswith("/private/"):
        bare = Path(root.as_posix()[len("/private"):])
        if bare.resolve() == root.resolve():
            forms.append(str(bare))
    return list(dict.fromkeys(forms))


def build_leak_patterns(spec_root, extra, adr_ids=()):
    """Padrões do leak-check: [(rótulo, regex compilada)] — padrões padrão, caminho do spec_root e extras do usuário.

    ADR-NNNN só é achado quando o ADR é do spec_root (adr_ids): ADRs do próprio time não são vazamento.
    """
    patterns = [("tag de teste", re.compile(r"\bSPEC-\d{4,}:[A-Z0-9]+-\d+\b")),
                ("ID de spec", re.compile(r"\bSPEC-\d{4,}\b")),
                ("sdd-config", re.compile(r"\bsdd-config\b"))]
    if adr_ids:
        patterns.append(("ID de ADR", re.compile(r"\b(?:" + "|".join(re.escape(a) for a in sorted(adr_ids)) + r")\b")))
    patterns += [("seção do SDD", re.compile(re.escape(title))) for title in LEAK_SECTION_TITLES]
    if spec_root:
        patterns += [("caminho do spec_root", re.compile(re.escape(form))) for form in spec_root_forms(spec_root)]
    for pattern in extra or []:
        try:
            patterns.append(("leak_patterns", re.compile(pattern)))
        except re.error as e:
            raise ValueError(f"leak_patterns: regex inválida '{pattern}': {e}") from e
    return patterns


def leak_findings(text: str, origin: str, patterns, allow, first_line: int = 1):
    """Achados de vazamento em text: [(origem, linha, rótulo, trecho)]. leak_allow é testado contra o trecho."""
    try:
        allowed = [re.compile(a) for a in allow or []]
    except re.error as e:
        raise ValueError(f"leak_allow: regex inválida '{e.pattern}': {e}") from e
    found = []
    for number, line in enumerate(text.splitlines(), first_line):
        snippet = line.strip()[:80]
        labels = []
        for label, rx in patterns:
            if rx.search(line) and label not in labels:
                labels.append(label)
        if labels and not any(a.search(snippet) for a in allowed):
            found.append((origin, number, ", ".join(labels), snippet))
    return found


def added_lines(diff: str):
    """Linhas adicionadas num diff -U0: [(arquivo, linha, texto)]."""
    out, path, number = [], None, 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            m = re.match(r"@@ -\S+ \+(\d+)", line)
            number = int(m.group(1)) if m else 0
        elif line.startswith("+") and path:
            out.append((path, number, line[1:]))
            number += 1
    return out


def leak_rules(project: Project):
    try:
        patterns = build_leak_patterns(project.spec_root, project.cfg_list("leak_patterns", []), project.adrs)
        allow = [re.compile(a) for a in project.cfg_list("leak_allow", [])]
    except ValueError as e:
        die(str(e))
    except re.error as e:
        die(f"leak_allow: regex inválida '{e.pattern}': {e}")
    return patterns, allow


def leak_scan(project: Project, root: Path, staged=False, rng=None, message=None, branch=None):
    """Coleta as fontes (diff staged, commits do intervalo, mensagem, branch) e devolve os achados."""
    patterns, allow = leak_rules(project)
    found = []
    if staged:
        for path, number, text in added_lines(run_git(root, "diff", "--cached", "-U0", "--no-color")[1]):
            found += leak_findings(text, path, patterns, allow, number)
    if rng:
        start, _, end = rng.partition("..")
        if start.strip("0") == "":
            code, out, err = run_git(root, "rev-list", end or "HEAD", "--not", "--remotes")
        else:
            code, out, err = run_git(root, "rev-list", rng)
        if code != 0:
            die(f"intervalo inválido '{rng}': {err.strip()}")
        for sha in out.split():
            found += leak_findings(run_git(root, "log", "-1", "--format=%B", sha)[1], f"commit {sha[:7]}", patterns, allow)
            for path, number, text in added_lines(run_git(root, "show", "-U0", "--format=", "--no-color", sha)[1]):
                found += leak_findings(text, f"{path} ({sha[:7]})", patterns, allow, number)
    if message:
        found += leak_findings(Path(message).read_text(encoding="utf-8"), "mensagem", patterns, allow)
    if branch:
        found += leak_findings(branch, "branch", patterns, allow)
    return found


def cmd_leak_check(project: Project, staged: bool, rng, message, branch):
    if not project.private:
        print("modo completo: nada a checar (o leak-check vale para repositórios em modo privado)")
        return 0
    root = project.root
    if not (staged or rng or message or branch):
        staged = True
        branch = run_git(root, "rev-parse", "--abbrev-ref", "HEAD")[1].strip()
        code, base, _ = run_git(root, "merge-base", project.cfg("base_branch", "main"), "HEAD")
        rng = f"{base.strip()}..HEAD" if code == 0 else None
    found = leak_scan(project, root, staged, rng, message, branch)
    for origin, number, label, snippet in found:
        where = "branch" if origin == "branch" else f"{origin}:{number}"
        print(f"[LEAK] FAIL {where} — {label} — \"{snippet}\"")
    print(f"Resultado: {'FAIL' if found else 'PASS'} — {len(found)} achado(s)")
    return 1 if found else 0


def team_hook_manager(root: Path):
    code, out, _ = run_git(root, "config", "--get", "core.hooksPath")
    if code == 0 and out.strip():
        return "core.hooksPath"
    return next((label for name, label in TEAM_HOOK_MARKERS if (root / name).exists()), None)


LEAK_HOOK_SIGNATURE = "# SDD modo privado: recusa o push"  # 2ª linha do hook do leak-check (SPEC-0068)
LEAK_TOOL_SKILLS = ("gluon-spec", "sdd-" + "management")  # cópias de skill do usuário: nome novo, depois o antigo
SCAN_MAX_DEPTH = 5
SCAN_SKIP_DIRS = {"node_modules", ".git"}


UNSAFE_HOOK_CHARS = ('"', "$", "`")  # quebrariam as aspas duplas do hook (Emenda v3 da SPEC-0068)


def leak_hook_problem():
    """Motivo para não gravar o hook com este Python e esta ferramenta (caminho com aspas, $ ou crase); None se ok."""
    for label, value in (("ferramenta", str(Path(__file__).resolve())), ("Python", sys.executable)):
        bad = [c for c in UNSAFE_HOOK_CHARS if c in value]
        if bad:
            return (f"o caminho do {label} ({value}) tem {' '.join(bad)}, que o hook pre-push não grava com "
                    "segurança — use a gluon-spec de uma pasta sem aspas, $ ou crase")
    return None


def render_leak_hook() -> str:
    """Texto do pre-push do leak-check: template atual com este Python e esta ferramenta gravados.

    Recusa (ValueError) caminho com aspas, $ ou crase."""
    problem = leak_hook_problem()
    if problem:
        raise ValueError(problem)
    text = (ASSETS_DIR / "hooks" / "pre-push-leak").read_text(encoding="utf-8")
    return text.replace("__PYTHON__", sys.executable).replace("__SDD_TOOL__", str(Path(__file__).resolve()))


def write_leak_hook(hook: Path):
    text = render_leak_hook()
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(text, encoding="utf-8")
    hook.chmod(0o755)


def leak_hook_path(root: Path) -> Path:
    hooks = Path(run_git(root, "rev-parse", "--git-path", "hooks")[1].strip())
    return (hooks if hooks.is_absolute() else root / hooks) / "pre-push"


def is_sdd_leak_hook(text: str) -> bool:
    """Hook instalado pelo SDD: a 2ª linha é o cabeçalho do leak-check (vale para o template antigo e o atual)."""
    lines = text.splitlines()
    return len(lines) > 1 and lines[1].startswith(LEAK_HOOK_SIGNATURE)


def recorded_leak_tool(text: str):
    """Caminho gravado no hook: `recorded="..."` (template atual) ou o 2º trecho entre aspas da linha do leak-check."""
    m = re.search(r'^recorded="([^"]*)"', text, re.MULTILINE)
    if m:
        return m.group(1)
    for line in text.splitlines():
        if "leak-check" in line and not line.lstrip().startswith("#"):
            parts = re.findall(r'"([^"]*)"', line)
            if len(parts) >= 2:
                return parts[1]
    return None


def claude_config_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def plugin_leak_tools(config: Path):
    """gluon-spec dos plugins fermion@* do installed_plugins.json (lista de objetos ou um objeto)."""
    try:
        plugins = json.loads((config / "plugins" / "installed_plugins.json").read_text(encoding="utf-8")).get("plugins")
    except (OSError, ValueError, AttributeError):
        return []
    found = []
    for key, value in (plugins.items() if isinstance(plugins, dict) else []):
        if not str(key).startswith("fermion@"):
            continue
        for entry in value if isinstance(value, list) else [value]:
            if isinstance(entry, dict) and isinstance(entry.get("installPath"), str):
                found.append(Path(entry["installPath"]) / "skills" / "gluon-spec" / "scripts" / "spec_graph.py")
    return found


def find_leak_tool(text: str, root: Path):
    """A ferramenta que o hook do SDD usaria agora, na mesma ordem do template; None quando nenhuma existe."""
    recorded = recorded_leak_tool(text)
    if recorded and Path(recorded).is_file():
        return Path(recorded)
    config = claude_config_dir()
    candidates = plugin_leak_tools(config)
    candidates += [config / "skills" / skill / "scripts" / "spec_graph.py" for skill in LEAK_TOOL_SKILLS]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    code, top, _ = run_git(root, "rev-parse", "--show-toplevel")
    if code == 0 and top.strip():
        vendored = Path(top.strip()) / "tools" / "sdd" / "spec_graph.py"
        if vendored.is_file() and run_git(Path(top.strip()), "ls-files", "--error-unmatch", "--",
                                          "tools/sdd/spec_graph.py")[0] != 0:
            return vendored
    return None


def leak_hook_warning(root: Path):
    """Aviso do `private status` quando o hook do SDD não acha nenhuma ferramenta; None quando está tudo bem."""
    hook = leak_hook_path(root)
    try:
        text = hook.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    if not is_sdd_leak_hook(text) or find_leak_tool(text, root) is not None:
        return None
    return (f"pre-push do leak-check sem ferramenta ({recorded_leak_tool(text)} não existe e nenhuma alternativa "
            f"foi achada): todo push será recusado — rode `spec_graph.py private hooks --refresh`")


def install_leak_hook(root: Path) -> str:
    """Instala o pre-push do leak-check em .git/hooks quando é seguro; devolve a mensagem para o usuário."""
    manager = team_hook_manager(root)
    if manager:
        return (f"⚠ hooks do time detectados ({manager}): o hook local não foi instalado; o leak-check roda dentro de "
                "worktree/gate/pr — rode `leak-check` antes de cada push")
    hook = leak_hook_path(root)
    if hook.exists():
        return f"⚠ {hook} já existe: o hook do leak-check não foi instalado — rode `leak-check` antes de cada push"
    write_leak_hook(hook)
    return f"hook pre-push do leak-check instalado em {hook} (local, não versionado)"


def refresh_leak_hook(root: Path) -> str:
    """Regrava o pre-push do leak-check com o template atual, só quando foi o SDD que o instalou (SPEC-0068).

    Vale também fora do modo privado (hook órfão de `private off`) e com marcador de gerenciador de hooks do time:
    só um hook de outra origem bloqueia (Emenda v3). Caminho inseguro para o hook: ValueError, nada gravado."""
    hook = leak_hook_path(root)
    try:
        text = hook.read_text(encoding="utf-8")
    except FileNotFoundError:
        manager = team_hook_manager(root)
        if manager:
            return (f"⚠ hooks do time detectados ({manager}) e sem pre-push do SDD em {hook}: nada a regravar — o "
                    "leak-check roda dentro de worktree/gate/pr")
        return f"sem pre-push em {hook}: nada a regravar (rode `private init` para instalar o hook do leak-check)"
    except (OSError, UnicodeDecodeError):
        return f"⚠ {hook}: pre-push ilegível, não regravado"
    if not is_sdd_leak_hook(text):
        return f"⚠ {hook}: pre-push de outra origem, não regravado — rode `leak-check` antes de cada push"
    new = render_leak_hook()
    if text == new:
        return f"pre-push já atualizado: {hook}"
    before = recorded_leak_tool(text)
    write_leak_hook(hook)
    after = str(Path(__file__).resolve())
    change = f"ferramenta {before} → {after}" if before != after else "template atual"
    return f"pre-push regravado: {hook} ({change})"


def git_repositories(folder: Path, depth: int = SCAN_MAX_DEPTH):
    """Repositórios git sob folder (pasta com .git), sem seguir links simbólicos nem entrar em node_modules."""
    try:
        if (folder / ".git").exists():
            yield folder
            return
        entries = sorted(os.scandir(folder), key=lambda e: e.name)
    except OSError:
        return
    if depth <= 0:
        return
    for entry in entries:
        try:
            if entry.name in SCAN_SKIP_DIRS or not entry.is_dir(follow_symlinks=False):
                continue
        except OSError:
            continue
        yield from git_repositories(Path(entry.path), depth - 1)


def cmd_private_hooks_scan(folder: Path):
    folder = folder.expanduser().resolve()
    if not folder.is_dir():
        die(f"private hooks --scan: {folder} não é uma pasta")
    problem = leak_hook_problem()
    if problem:
        die(f"private hooks --scan: {problem}")
    seen, total, private = set(), 0, 0
    for repo in git_repositories(folder):
        total += 1
        if resolve_mode(repo) is None:
            continue
        private += 1
        hook = leak_hook_path(repo)
        if hook.resolve() in seen:
            print(f"{repo}: pre-push compartilhado com outra worktree, já conferido ({hook})")
            continue
        seen.add(hook.resolve())
        print(f"{repo}: {refresh_leak_hook(repo)}")
    print(f"{private} repositório(s) em modo privado entre {total} repositório(s) git sob {folder}")
    return 0


def cmd_private_hooks(project: Project, refresh: bool):
    """Hook do leak-check do repositório atual; com --refresh, regrava o do SDD mesmo fora do modo privado (hook
    órfão de `private off`, Emenda v3)."""
    root = project.root
    if run_git(root, "rev-parse", "--git-dir")[0] != 0:
        die("private hooks roda dentro de um repositório git (ou use --refresh --scan PASTA)")
    if refresh:
        try:
            print(refresh_leak_hook(root))
        except ValueError as e:
            die(f"private hooks --refresh: {e}")
        return 0
    hook = leak_hook_path(root)
    try:
        text = hook.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        print(f"sem pre-push legível em {hook}")
        return 0
    if not is_sdd_leak_hook(text):
        print(f"pre-push de outra origem: {hook}")
        return 0
    tool = find_leak_tool(text, root)
    print(f"pre-push do leak-check: {hook}\n  gravado: {recorded_leak_tool(text)}\n  em uso: {tool or 'nenhuma'}")
    if tool is None or text != render_leak_hook():
        print("  rode `spec_graph.py private hooks --refresh` para regravar com o template atual")
    return 0


def die(msg: str, code: int = 2):
    print(f"erro: {msg}", file=sys.stderr)
    sys.exit(code)


# ---------------------------------------------------------------- validation (G0)

def validate(project: Project, only=None):
    issues = []

    def add(level, subject, msg):
        issues.append((level, subject, msg))

    for level, subject, msg in project.load_issues:
        if only is None or subject in only:
            add(level, subject, msg)
    pending = defaultdict(list)  # uma vez por execução: a repetição olha os achados do projeto inteiro
    for sid, item in pending_findings(project):
        pending[sid].append((sid, item))
    for sid in sorted(project.specs):
        if only is None or sid in only:
            validate_spec(project, project.specs[sid], add, pending[sid])
    for cycle in find_cycles(project):
        if only is None or any(n in only for n in cycle):
            add("ERROR", cycle[0], "ciclo em depends_on: " + " → ".join(cycle))
    for aid in sorted(project.adrs):
        if only is None or aid in only:
            validate_adr(project, project.adrs[aid], add)
    if only and not only.isdisjoint(project.specs):  # sem `only`, o validate_config já confere
        for problem in security_settings(project)[1] + property_settings(project)[1] + approver_settings(project)[1]:
            add("ERROR", "sdd-config", problem)
    if only is None:
        validate_config(project, add)
        validate_change_flow(project, add)
        validate_pillars(project, add)
        validate_journeys(project, add)
        validate_living_docs(project, add)
        validate_worktrees(project, add)
        validate_test_tooling(project, add)
        seen = defaultdict(list)
        for sid, doc in sorted(project.specs.items()):
            evidence = ((gate_table(doc) or {}).get("G2") or {}).get("evidence", "")
            if evidence and not doc.legacy:
                seen[evidence].append(sid)
        for evidence, sids in seen.items():
            if len(sids) > 1:
                add("WARN", sids[0], f"evidência de G2 idêntica em {', '.join(sids)} ('{evidence[:50]}') — cada spec precisa da própria execução")
    return issues


def pillar_settings(project: Project):
    cfg = project.cfg_map("pillars")
    profile = cfg.get("profile") if isinstance(cfg.get("profile"), str) else ""
    extra = cfg.get("extra") if isinstance(cfg.get("extra"), dict) else {}
    return profile.strip(), pillar_waivers(project), extra


def required_pillars(project: Project):
    profile, _, extra = pillar_settings(project)
    if profile not in PROFILES:
        return []
    level = PROFILES.index(profile)
    ids = [pid for pid, (_, _, lvl) in PILLARS.items() if PROFILES.index(lvl) <= level]
    return ids + [pid for pid in extra if pid not in ids]


def pillar_coverage(project: Project):
    _, waived, extra = pillar_settings(project)
    rows = []
    for pid in required_pillars(project):
        title = PILLARS[pid][0] if pid in PILLARS else str(extra.get(pid, pid))
        adrs = [a for a in sorted(project.adrs.values(), key=lambda d: d.id) if pid in a.list("pillars")]
        accepted = [a.id for a in adrs if a.status == "accepted"]
        proposed = [a.id for a in adrs if a.status == "proposed"]
        if accepted:
            state, detail = "coberto", ", ".join(accepted)
        elif proposed:
            state, detail = "proposto", ", ".join(proposed) + " (aguarda aprovação)"
        elif pid in waived:
            state, detail = "dispensado", str(waived[pid])
        else:
            state, detail = "sem decisão", f"`new-adr --baseline {pid}`" if pid in PILLARS else "crie um ADR com pillars: [" + pid + "]"
        rows.append((pid, title, state, detail))
    return rows


def recurrent_na(project: Project):
    """Gates repeatedly N/A for a pillar that isn't waived: the gap is permanent, not temporary."""
    _, waived, _ = pillar_settings(project)
    out = []
    for gate, pid in GATE_PILLAR.items():
        sids = [sid for sid, d in sorted(project.specs.items())
                if not d.legacy and ((gate_table(d) or {}).get(gate) or {}).get("status") == "N/A"]
        if len(sids) >= NA_RECURRENT_THRESHOLD and pid not in waived:
            out.append((gate, pid, sids))
    return out


def validate_pillars(project: Project, add):
    profile, waived, extra = pillar_settings(project)
    known = set(PILLARS) | set(extra)
    for pid in waived:
        if pid not in known:
            add("ERROR", "sdd-config", f"pillars.waived: pilar desconhecido '{pid}' ({', '.join(sorted(known))})")
        elif len(str(waived[pid]).strip()) < 15:
            add("ERROR", "sdd-config", f"pillars.waived.{pid}: motivo com pelo menos 15 caracteres")
    for adr in project.adrs.values():
        unknown = [p for p in adr.list("pillars") if p not in known]
        if unknown:
            add("ERROR", adr.id, f"pillars desconhecido(s): {', '.join(unknown)} — veja `pillars` (ou declare em pillars.extra)")
    foundations = [d for d in project.specs.values() if d.tier == "epic" and d.type == "foundation"]
    if profile and profile not in PROFILES:
        add("ERROR", "sdd-config", f"pillars.profile '{profile}' inválido ({' | '.join(PROFILES)})")
        return
    if not profile:
        if foundations:
            add("WARN", "sdd-config", "projeto com épico de fundação sem pillars.profile (minimo | padrao | rigoroso) — rode `pillars`")
        return
    missing = [pid for pid, _, state, _ in pillar_coverage(project) if state == "sem decisão"]
    if missing:
        add("WARN", "pilares", f"sem decisão no perfil {profile}: {', '.join(missing)} — `pillars` mostra como resolver")
        for epic in foundations:
            if epic.status == "proposed":
                add("ERROR", epic.id, f"épico de fundação não passa do G0 com pilares sem decisão: {', '.join(missing)} "
                                      "(crie o ADR de base ou registre a dispensa com motivo)")
    covered = {pid for pid, _, state, _ in pillar_coverage(project) if state == "coberto"}
    for gate, pid, sids in recurrent_na(project):
        if pid in covered:
            add("WARN", "pilares", f"{gate} N/A em {len(sids)} specs — o pilar '{pid}' tem ADR mas nada o verifica: "
                                   "crie a spec do teste/pipeline que o garante")
        else:
            add("WARN", "pilares", f"{gate} N/A em {len(sids)} specs — o pilar '{pid}' está em aberto de forma permanente: "
                                   f"crie a spec que resolve ou registre pillars.waived.{pid} com motivo")


def cmd_pillars(project: Project):
    profile, _waived, _ = pillar_settings(project)
    if profile not in PROFILES:
        print("pillars.profile não definido no sdd-config.yml (minimo | padrao | rigoroso). Catálogo:")
        for pid, (title, question, lvl) in PILLARS.items():
            print(f"  {pid:<28} [{lvl}] {title} — {question}")
        return 0
    print(f"Pilares — perfil {profile} (catálogo {PILLAR_CATALOG_VERSION})\n")
    icons = {"coberto": "✅", "proposto": "📝", "dispensado": "➖", "sem decisão": "⚠"}
    for pid, title, state, detail in pillar_coverage(project):
        print(f"{icons[state]} {title} [{pid}] — {state}: {detail}")
        if state == "sem decisão" and pid in PILLARS:
            print(f"     pergunta a responder: {PILLARS[pid][1]}")
    covered = {pid for pid, _, state, _ in pillar_coverage(project) if state == "coberto"}
    for gate, pid, sids in recurrent_na(project):
        listed = f"{', '.join(sids[:5])}{' …' if len(sids) > 5 else ''}"
        if pid in covered:
            print(f"\n⚠ {gate} N/A em {len(sids)} specs ({listed}): o pilar '{pid}' tem ADR, mas nada o verifica — "
                  "crie a spec do teste/pipeline que o garante (enforced_by)")
        else:
            print(f"\n⚠ {gate} N/A em {len(sids)} specs ({listed}): pilar '{pid}' sem solução — crie a spec que resolve "
                  "ou registre a dispensa")
    return 0


def journey_coverage(project: Project):
    journeys = project.cfg_map("critical_journeys")
    proven, planned = defaultdict(list), defaultdict(list)
    unknown = []
    for sid, doc in sorted(project.specs.items()):
        plan = COMMENT_RE.sub("", doc.section("Plano de Testes") or "")
        for line in plan.split("\n"):
            if "E2E-" not in line:
                continue
            for jid in JOURNEY_TAG_RE.findall(line):
                if jid not in journeys:
                    unknown.append((sid, jid))
                elif doc.status == "implemented":
                    proven[jid].append(sid)
                elif doc.status in OPEN:
                    planned[jid].append(sid)
    rows = []
    for jid, title in journeys.items():
        state = "provada" if proven[jid] else "planejada" if planned[jid] else "descoberta"
        rows.append((jid, str(title), state, proven[jid] or planned[jid]))
    return rows, unknown


def validate_journeys(project: Project, add):
    rows, unknown = journey_coverage(project)
    for sid, jid in unknown:
        add("ERROR", sid, f"E2E marca [jornada: {jid}], que não está em critical_journeys do sdd-config")
    uncovered = [jid for jid, _, state, _ in rows if state == "descoberta"]
    if uncovered:
        add("WARN", "jornadas", f"jornadas críticas sem E2E em nenhuma spec: {', '.join(uncovered)} — "
                                "marque o E2E que as prova com [jornada: <id>] ou crie a spec")


def cmd_journeys(project: Project):
    rows, unknown = journey_coverage(project)
    if not rows:
        print("Nenhuma jornada em critical_journeys no sdd-config.yml.")
        return 0
    icons = {"provada": "✅", "planejada": "📝", "descoberta": "⚠"}
    for jid, title, state, sids in rows:
        print(f"{icons[state]} {title} [{jid}] — {state}" + (f": {', '.join(sids)}" if sids else ""))
    for sid, jid in unknown:
        print(f"✖ {sid} marca jornada desconhecida '{jid}'")
    return 0


LIVING_DOCS = {"journeys": ("guia de jornadas", "template-journeys.md"),
               "system_map": ("mapa do sistema", "template-system-map.md")}
JOURNEY_BLOCK_RE = re.compile(r"<!-- jornada:inicio -->\n(.*?)<!-- jornada:fim -->\n", re.DOTALL)


def living_docs_base(project: Project) -> Path:
    """Base dos documentos vivos: spec_root no modo privado (SPEC-0003@1), raiz do repositório no completo."""
    return project.spec_root if project.private else project.root


def living_docs_paths(project: Project):
    """{chave: caminho absoluto} dos documentos vivos ligados; caminho fora da base → ValueError."""
    base = living_docs_base(project)
    out = {}
    for key, value in project.cfg_map("living_docs").items():
        if key not in LIVING_DOCS or not isinstance(value, str) or not value.strip():
            continue
        rel = Path(value.strip())
        norm_rel = os.path.normpath(rel.as_posix())
        path = Path(os.path.normpath(base / rel))
        outside = rel.is_absolute() or norm_rel.split("/")[0] == ".."
        if not outside:
            try:
                path.resolve().relative_to(base.resolve())
            except ValueError:
                outside = True
        if outside:
            raise ValueError(f"living_docs.{key}: '{value.strip()}' sai da base ({base}) — use um caminho relativo dentro dela")
        if norm_rel == "." or path.is_dir():
            raise ValueError(f"living_docs.{key}: '{value.strip()}' é uma pasta — informe o arquivo Markdown do documento")
        out[key] = path
    return out


def living_docs_findings(journeys, guide_text: str, adrs, map_text: str):
    """Cobertura dos documentos vivos: jornadas críticas no guia e ADRs accepted no mapa."""
    cited = set(JOURNEY_TAG_RE.findall(guide_text))
    out = [("journey_missing", jid) for jid in journeys if jid not in cited]
    out += [("journey_unknown", jid) for jid in sorted(cited) if jid not in journeys]
    out += [("adr_uncited", aid) for aid, status in sorted(adrs.items())
            if status == "accepted" and not re.search(rf"\b{re.escape(aid)}\b", map_text)]
    return out


def living_docs_inputs(project: Project, paths):
    """Entradas de living_docs_findings só para os documentos que existem."""
    guide, mapa = paths.get("journeys"), paths.get("system_map")
    has_guide, has_map = bool(guide and guide.is_file()), bool(mapa and mapa.is_file())
    journeys = project.cfg_map("critical_journeys") if has_guide else {}
    adrs = {aid: doc.status for aid, doc in project.adrs.items()} if has_map else {}
    return (journeys, guide.read_text(encoding="utf-8") if has_guide else "",
            adrs, mapa.read_text(encoding="utf-8") if has_map else "")


def validate_living_docs(project: Project, add):
    try:
        paths = living_docs_paths(project)
    except ValueError as e:
        add("ERROR", "sdd-config", str(e))
        return
    base = living_docs_base(project)
    for key, path in paths.items():
        if not path.is_file():
            add("WARN", f"living_docs.{key}", f"{path.relative_to(base).as_posix()} não existe — rode living-docs --init")
    messages = {
        "journey_missing": ("journeys", "guia de jornadas sem a jornada crítica {0} — adicione a seção com [jornada: {0}]"),
        "journey_unknown": ("journeys", "guia de jornadas cita [jornada: {0}], que não está em critical_journeys"),
        "adr_uncited": ("system_map", "mapa do sistema não cita {0} (accepted) — diga onde a decisão aparece no sistema"),
    }
    for kind, value in living_docs_findings(*living_docs_inputs(project, paths)):
        key, msg = messages[kind]
        add("WARN", f"living_docs.{key}", msg.format(value))


def journey_proof(project: Project, jid: str, sids) -> str:
    """'SPEC-NNNN (E2E-xx)' da primeira spec implementada que prova a jornada."""
    for sid in sids:
        plan = COMMENT_RE.sub("", project.specs[sid].section("Plano de Testes") or "")
        for line in plan.split("\n"):
            if jid in JOURNEY_TAG_RE.findall(line):
                e2e = next((t for t in TEST_ID_RE.findall(line) if t.startswith("E2E-")), "")
                if e2e:
                    return f"{sid} ({e2e})"
    return "— (sem E2E)"


def fill_block(block: str, values) -> str:
    """Substitui {{chave}} numa passada só: o texto inserido nunca é expandido de novo."""
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values.get(m.group(1), m.group(0)), block)


def render_journeys(project: Project, template: str) -> str:
    m = JOURNEY_BLOCK_RE.search(template)
    block = m.group(1) if m else ""
    rows, _ = journey_coverage(project)
    if rows:
        sections = [fill_block(block, {"title": title, "id": jid,
                                        "proof": journey_proof(project, jid, sids) if state == "provada" else "— (sem E2E)"})
                    for jid, title, state, sids in rows]
    else:
        sections = ["<!-- Nenhuma jornada em critical_journeys: declare-as no sdd-config.yml e troque o exemplo abaixo "
                    "por uma seção por jornada, com [jornada: <id>] no título. -->\n"
                    + fill_block(block, {"title": "Nome da jornada", "id": "<id>", "proof": "— (sem E2E)"})]
    return template[:m.start()] + "".join(sections) + template[m.end():] if m else template


def render_system_map(project: Project, template: str) -> str:
    accepted = [f"- {aid} — {doc.title}" for aid, doc in sorted(project.adrs.items()) if doc.status == "accepted"]
    return template.replace("{{decisions}}", "\n".join(accepted) or "- Nenhum ADR aceito ainda.")


def cmd_living_docs(project: Project, init: bool):
    try:
        paths = living_docs_paths(project)
    except ValueError as e:
        die(str(e))
    if not paths:
        print("Nenhum documento vivo em living_docs no sdd-config.yml.")
        return 0
    base = living_docs_base(project)
    if init:
        renders = {"journeys": render_journeys, "system_map": render_system_map}
        for key, path in paths.items():
            rel = path.relative_to(base).as_posix()
            if path.exists():
                print(f"mantido: {rel}")
                continue
            template = (TEMPLATES_DIR / LIVING_DOCS[key][1]).read_text(encoding="utf-8")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(renders[key](project, template), encoding="utf-8")
            print(f"criado: {rel}")
        return 0
    journeys = project.cfg_map("critical_journeys")
    adrs = {aid: doc.status for aid, doc in project.adrs.items()}
    guide, mapa = (paths[k].read_text(encoding="utf-8") if k in paths and paths[k].is_file() else ""
                   for k in ("journeys", "system_map"))
    findings = set(living_docs_findings(journeys, guide, adrs, mapa))
    for key, path in paths.items():
        print(f"{LIVING_DOCS[key][0]}: {path.relative_to(base).as_posix()} — {'existe' if path.is_file() else 'ausente'}")
        if key == "journeys":
            for jid, title in journeys.items():
                print(f"  {'⚠' if ('journey_missing', jid) in findings else '✅'} {jid} — {title}")
            for kind, jid in sorted(findings):
                if kind == "journey_unknown":
                    print(f"  ✖ {jid} — fora de critical_journeys")
        else:
            for aid, status in sorted(adrs.items()):
                if status == "accepted":
                    mark = "⚠" if ("adr_uncited", aid) in findings else "✅"
                    print(f"  {mark} {aid} — {project.adrs[aid].title}")
    return 0


WORKTREE_DIR_DEFAULT = "../{repo}.worktrees"


def main_checkout(root: Path) -> Path:
    """Raiz do projeto no checkout principal. Só difere de root numa worktree ligada (--git-dir diferente de
    --git-common-dir): aí é a árvore de core.worktree do common-dir, senão o pai do common-dir, mantendo a
    subpasta do projeto (monorepo). Fora de worktree ligada (inclusive submódulo e --separate-git-dir), root."""
    here = root.resolve()
    code, out, _ = run_git(root, "rev-parse", "--absolute-git-dir", "--git-common-dir", "--show-toplevel")
    lines = out.splitlines()
    if code != 0 or len(lines) < 3:
        return here
    git_dir = Path(lines[0]).resolve()
    common = (root / lines[1]).resolve()
    if git_dir == common:
        return here
    code, tree, _ = run_git(root, "--git-dir", str(common), "config", "--get", "core.worktree")
    main = (common / tree.strip()).resolve() if code == 0 and tree.strip() else common.parent
    try:
        rel = here.relative_to(Path(lines[2]).resolve())
    except ValueError:
        rel = Path()
    return (main / rel).resolve()


def worktree_base(project: Project) -> Path:
    main = main_checkout(project.root)
    pattern = project.cfg("worktree_dir", WORKTREE_DIR_DEFAULT).replace("{repo}", main.name)
    base = Path(pattern)
    return (base if base.is_absolute() else main / base).resolve()


def spec_slug(doc: Doc) -> str:
    stem = doc.path.stem
    return stem[len(doc.id) + 1:] if stem.startswith(doc.id + "-") else slugify(doc.title)


def worktree_for(project: Project, doc: Doc):
    slug = spec_slug(doc)
    if project.private:
        return worktree_base(project) / slug, f"{CONVENTIONAL_BY_TYPE.get(doc.type, 'feat')}/{slug}"
    return worktree_base(project) / f"{doc.id}-{slug}", f"sdd/{doc.id}-{slug}"


def list_worktrees(project: Project):
    code, out, _ = run_git(project.root, "worktree", "list", "--porcelain")
    if code != 0:
        return []
    entries, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line.strip():
            if cur:
                entries.append(cur)
            cur = {}
        elif line.startswith("worktree "):
            cur["path"] = line[9:]
        elif line.startswith("branch "):
            cur["branch"] = line[7:].replace("refs/heads/", "")
        elif line.startswith("prunable"):
            cur["prunable"] = True
    return entries[1:]  # the first entry is the main checkout


def stale_worktrees(project: Project):
    stale = []
    for entry in list_worktrees(project):
        m = re.search(r"\bsdd/(SPEC-\d{4,})", entry.get("branch", ""))
        doc = project.specs.get(m.group(1)) if m else None
        if entry.get("prunable") or not Path(entry.get("path", "")).exists():
            stale.append((entry.get("path", "?"), "pasta não existe mais — rode `git worktree prune`"))
        elif doc is not None and doc.status in DONE:
            stale.append((entry["path"], f"{doc.id} está {doc.status} — `git worktree remove {entry['path']}`"))
    return stale


def misplaced_worktrees(project: Project):
    """Worktrees outside worktree_dir (e.g. old sibling folders, or a folder inside the repo)."""
    base = worktree_base(project)
    root = main_checkout(project.root)
    allow = project.cfg_list("worktree_allow", [])
    out = []
    for entry in list_worktrees(project):
        path = Path(entry.get("path", "")).resolve()
        if not path.exists() or path == base or base in path.parents:
            continue
        inside = root in path.parents
        rel = path.relative_to(root).as_posix() if inside else str(path)
        if allow and matches_any(rel, allow):
            continue
        branch = entry.get("branch", "")
        m = re.search(r"\bsdd/(SPEC-\d{4,}[\w-]*)", branch)
        target = base / (m.group(1) if m else path.name)
        why = ""
        if inside and run_git(root, "check-ignore", "-q", rel + "/")[0] != 0:
            why = " — está DENTRO do repositório e fora do .gitignore (ferramentas podem ver o código em dobro)"
        out.append((str(path), (f"fora do worktree_dir{why}; quando ninguém estiver trabalhando nela: "
                                f"`git worktree move {path} {target}`")))
    return out


def validate_worktrees(project: Project, add):
    if run_git(project.root, "rev-parse", "--is-inside-work-tree")[0] != 0:
        return
    base = worktree_base(project)
    root = main_checkout(project.root)
    try:
        inside = base.relative_to(root)
    except ValueError:
        inside = None
    if inside is not None and run_git(root, "check-ignore", "-q", str(inside) + "/")[0] != 0:
        add("WARN", "worktrees", f"worktree_dir '{inside}' fica dentro do repositório e não está no .gitignore — "
                                 "adicione-o (e exclua a pasta de builds de container, IDE e descoberta de testes) ou use "
                                 f"o padrão {WORKTREE_DIR_DEFAULT}")
    for path, why in stale_worktrees(project):
        add("WARN", "worktrees", f"worktree esquecida {path}: {why}")
    for path, why in misplaced_worktrees(project):
        add("WARN", "worktrees", f"worktree {path} {why}")


def cmd_worktree(project: Project, spec_id: str, create: bool, base):
    doc = project.specs.get(spec_id)
    if doc is None or doc.tier == "epic":
        die(f"{spec_id} não encontrada ou é épico")
    path, branch = worktree_for(project, doc)
    if not create:
        print(f"{path}\n{branch}")
        return 0
    if project.private:
        n, first_path, first_branch = 2, path, branch
        while path.exists():
            path, branch = first_path.with_name(f"{first_path.name}-{n}"), f"{first_branch}-{n}"
            n += 1
    if path.exists():
        die(f"{path} já existe")
    start = base or (f"sdd/{doc.scalar('parent')}" if doc.scalar("parent") else project.cfg("base_branch", "main"))
    exists = run_git(project.root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")[0] == 0
    args = ["worktree", "add", str(path), branch] if exists else ["worktree", "add", str(path), "-b", branch, start]
    path.parent.mkdir(parents=True, exist_ok=True)
    code, _out, err = run_git(project.root, *args)
    if code != 0:
        die(f"git worktree add falhou: {err.strip()}")
    print(f"worktree criada: {path}\nbranch: {branch}" + ("" if exists else f" (a partir de {start})"))
    return 0


REQUIRED_TEST_LEVELS = (("unitario", "Unitário"), ("integracao", "Integração"), ("e2e", "E2E"))


def validate_test_tooling(project: Project, add):
    """The `testes` pillar decides a tool (or a reasoned N/A) per test level; may be spread over several ADRs."""
    adrs = [a for a in sorted(project.adrs.values(), key=lambda d: d.id)
            if "testes" in a.list("pillars") and a.status in ("proposed", "accepted")]
    if not adrs or any(PLACEHOLDER_RE.search(COMMENT_RE.sub("", a.text)) for a in adrs):
        return
    levels = {}
    for adr in adrs:
        for header, rows in parse_tables(COMMENT_RE.sub("", adr.body)):
            if not header or norm(header[0]) not in ("nivel", "nível"):
                continue
            for row in rows:
                if len(row) > 1 and row[0]:
                    levels.setdefault(norm(row[0]), (row[1].strip(), adr.id))
    level = "WARN" if any(a.status == "accepted" for a in adrs) else "ERROR"
    subject = adrs[0].id
    for key, label in REQUIRED_TEST_LEVELS:
        tool, where = levels.get(key, ("", subject))
        if not tool:
            add(level, where, f"pilar testes sem decisão para o nível {label}: tabela 'Ferramenta por nível' "
                              "(ferramenta, por quê, onde roda) ou 'N/A — motivo'")
        elif re.match(r"^N/A", tool, re.IGNORECASE) and len(re.sub(r"^N/A\s*[—–:-]?\s*", "", tool, flags=re.IGNORECASE)) < 10:
            add(level, where, f"pilar testes: N/A no nível {label} sem motivo")


def validate_change_flow(project: Project, add):
    flow = project.cfg("change_flow", "pr")
    if flow not in ("pr", "direct"):
        add("ERROR", "sdd-config", f"change_flow '{flow}' inválido (pr | direct)")
        return
    if flow == "direct":
        if not project.cfg("change_flow_reason"):
            add("ERROR", "sdd-config", "change_flow: direct exige change_flow_reason (ex: repositório pessoal sem plataforma)")
        return
    if run_git(project.root, "rev-parse", "--is-inside-work-tree")[0] != 0:
        return
    base = project.cfg("base_branch", "main")
    first = run_git(project.root, "log", "--format=%H", "--diff-filter=A", "--reverse", base, "--", "docs/specs")[1].split()
    if not first:
        return
    log = run_git(project.root, "log", "--first-parent", "--format=%h%x1f%P%x1f%s", f"{first[0]}..{base}", "-n", "300")[1]
    pattern = re.compile(project.cfg("pr_merge_pattern", PR_MERGE_PATTERN_DEFAULT))
    direct, records, local_merges, squashed = [], [], [], []
    for line in log.splitlines():
        sha, parents, subject = (line.split("\x1f") + ["", ""])[:3]
        is_merge = len(parents.split()) > 1
        if is_merge and not pattern.search(subject):
            local_merges.append(f"{sha} {subject[:50]}")
        elif not is_merge and re.search(SQUASH_PATTERN, subject):
            squashed.append(sha)
        elif not is_merge:
            files = run_git(project.root, "show", "--name-only", "--format=", sha)[1].split()
            if files and all(f.startswith(("docs/specs/", "docs/adr/")) for f in files):
                records.append(sha)
            else:
                direct.append(f"{sha} {subject[:50]}")
    if direct:
        add("WARN", "fluxo", f"{len(direct)} commit(s) de código direto(s) na {base} sem solicitação de mudança (change_flow: pr): "
                             + "; ".join(direct[:3]) + " — proteja a branch e passe tudo por PR/MR")
    if records:
        add("WARN", "fluxo", f"{len(records)} commit(s) de registros SDD direto(s) na {base} — registre gates na branch de "
                             "integração (vão no PR da onda) e o fechamento (G6/G7) num PR de fechamento")
    if local_merges:
        add("WARN", "fluxo", f"{len(local_merges)} merge(s) na {base} sem PR/MR (feitos localmente?): "
                             + "; ".join(local_merges[:3]) + " — ajuste pr_merge_pattern se a plataforma usa outra mensagem")
    if squashed:
        add("WARN", "fluxo", f"{len(squashed)} merge(s) por squash: os commits citados nas evidências dos gates somem do histórico "
                             "— prefira merge commit (ADR de fluxo de mudança) ou registre o commit final no G5")


def h2_automatic(project: Project) -> bool:
    """A política auto-on-green está ligada e tem a aprovação de uma pessoa registrada."""
    return (project.cfg("h2_policy") == "auto-on-green" and bool(project.cfg("h2_policy_approved_by"))
            and valid_date(project.cfg("h2_policy_approved_at")))


def validate_config(project: Project, add):
    t = project.tracker()
    if t["provider"] != "none":
        if not t["project"]:
            add("ERROR", "sdd-config", f"tracker.provider = {t['provider']} exige tracker.project")
        missing = [s for s in STATUSES if not t["statuses"].get(s)]
        if missing:
            add("WARN", "sdd-config", f"tracker.statuses sem mapeamento para: {', '.join(missing)}")
        kinds = ["epic"] + list(TYPES)
        missing = [k for k in kinds if not t["issue_types"].get(k)]
        if missing:
            add("WARN", "sdd-config", f"tracker.issue_types sem mapeamento para: {', '.join(missing)}")
    h1 = project.cfg("h1_policy", "chat")
    if h1 not in H1_POLICIES:
        add("ERROR", "sdd-config", f"h1_policy '{h1}' inválida ({' | '.join(H1_POLICIES)})")
    elif h1 == "pr-approval":
        for sid, doc in sorted(project.specs.items()):
            if doc.status in APPROVED_PLUS and not doc.legacy and not doc.scalar("approved_via"):
                add("WARN", sid, "h1_policy pr-approval: registre approved_via (o link https:// do PR) com o revisor em approved_by")
    policy = project.cfg("h2_policy", "per-wave")
    automatic = h2_automatic(project)
    if policy not in ("per-wave", "auto-on-green"):
        add("ERROR", "sdd-config", f"h2_policy '{policy}' inválida (per-wave | auto-on-green)")
    elif policy == "auto-on-green" and not automatic:
        add("ERROR", "sdd-config", "h2_policy auto-on-green exige h2_policy_approved_by e h2_policy_approved_at (decisão humana registrada)")
    h2_texts = defaultdict(list)
    for sid, doc in sorted(project.specs.items()):
        evidence = ((gate_table(doc) or {}).get("H2") or {}).get("evidence", "")
        if evidence and not evidence.startswith("política auto-on-green") and not doc.legacy:
            h2_texts[re.sub(r"\s+", " ", evidence.lower())].append(sid)
    for evidence, sids in h2_texts.items():
        if len(sids) >= 3 and not automatic:
            add("WARN", "sdd-config", f"H2 com o mesmo texto em {len(sids)} specs ('{evidence[:50]}') — se é uma autorização "
                                      "permanente, declare h2_policy: auto-on-green no sdd-config.yml em vez de repeti-la")
    for problem in (suite_config_problems(project) + guardrail_settings(project)[1] + security_settings(project)[1]
                    + property_settings(project)[1] + release_settings(project)[1] + autonomy_settings(project)[1]
                    + approver_settings(project)[1] + command_problems(project) + machine_settings(project)[1]):
        add("ERROR", "sdd-config", problem)
    fields = set(re.findall(r"\{(\w+)\}", project.cfg("pr_title", PR_TITLE_DEFAULT)))
    if fields - PR_TITLE_FIELDS:
        add("ERROR", "sdd-config", f"pr_title com campos desconhecidos: {', '.join(sorted(fields - PR_TITLE_FIELDS))} "
                                   f"(use {', '.join(sorted(PR_TITLE_FIELDS))})")
    vendored = project.root / VENDORED_TOOL
    if vendored.exists():
        m = re.search(r'SDD_TOOL_VERSION = "([^"]+)"', vendored.read_text(encoding="utf-8"))
        if not m or m.group(1) != SDD_TOOL_VERSION:
            add("WARN", "sdd-config", f"{VENDORED_TOOL} ({m.group(1) if m else '?'}) difere da skill ({SDD_TOOL_VERSION}) "
                                      "— rode `vendor --force` para atualizar")


def validate_spec(project: Project, doc: Doc, add, pending=()):
    sid = doc.id
    if not SPEC_ID_RE.match(sid):
        add("ERROR", sid or doc.path.name, "id inválido (esperado SPEC-NNNN)")
        return
    if doc.path.stem != sid and not doc.path.name.startswith(sid + "-"):
        add("ERROR", sid, f"nome do arquivo deve começar com '{sid}-' (atual: {doc.path.name})")
    if not doc.title:
        add("ERROR", sid, "title vazio")
    if doc.tier not in TIERS:
        add("ERROR", sid, f"tier inválido '{doc.tier}' (lite | full | epic)")
        return
    if doc.status not in STATUSES:
        add("ERROR", sid, f"status inválido '{doc.status}' ({' | '.join(STATUSES)})")
        return
    if not valid_date(doc.scalar("created")):
        add("ERROR", sid, "created deve ser uma data YYYY-MM-DD")
    placeholders = sorted(set(PLACEHOLDER_RE.findall(COMMENT_RE.sub("", doc.text))))
    if placeholders:
        shown = ", ".join(p[:40] for p in placeholders[:4]) + (" …" if len(placeholders) > 4 else "")
        add("ERROR", sid, f"{len(placeholders)} marcador(es) {{{{...}}}} não preenchido(s): {shown}")
    validate_refs(project, doc, add)
    changed = contract_problem(project, doc)
    if changed:
        add("ERROR", sid, changed)
    if doc.legacy:
        if doc.status in OPEN:
            add("WARN", sid, "spec legada aberta — reescreva no template atual (depends_on, touches, seções) e remova `legacy`")
        return
    allowed_types = TYPES_BY_TIER[doc.tier]
    if not doc.type:
        add("ERROR", sid, f"type obrigatório ({' | '.join(t for t in TYPES if t in allowed_types)})")
    elif doc.type not in TYPES:
        add("ERROR", sid, f"type inválido '{doc.type}' ({' | '.join(TYPES)})")
    elif doc.type not in allowed_types:
        add("ERROR", sid, f"type {doc.type} não é permitido no tier {doc.tier} "
                          f"({' | '.join(t for t in TYPES if t in allowed_types)})")
    if doc.status in APPROVED_PLUS and not (doc.scalar("approved_by") and valid_date(doc.scalar("approved_at"))):
        add("ERROR", sid, "status exige aprovação humana registrada (approved_by + approved_at) — H1")
    for keyword, must_fill in REQUIRED_SECTIONS[doc.tier]:
        content = doc.section(keyword)
        if content is None:
            add("ERROR", sid, f"seção obrigatória ausente: '{keyword}'")
        elif must_fill and not COMMENT_RE.sub("", content).strip():
            add("ERROR", sid, f"seção vazia: '{keyword}'")
    validate_questions(doc, add)
    validate_impediments(project, doc, add)
    validate_findings(project, doc, add, pending)
    if doc.tier == "epic":
        validate_epic(project, doc, add)
    else:
        validate_executable(project, doc, add)


def validate_refs(project: Project, doc: Doc, add):
    sid, specs = doc.id, project.specs
    parent = doc.scalar("parent")
    if parent:
        if doc.tier == "epic":
            add("ERROR", sid, "épico não pode ter parent (use depends_on entre épicos)")
        elif parent not in specs:
            add("ERROR", sid, f"parent {parent} não existe")
        elif specs[parent].tier != "epic":
            add("ERROR", sid, f"parent {parent} não é um épico")
    for dep in doc.list("depends_on"):
        if dep == sid:
            add("ERROR", sid, "depends_on referencia a própria spec")
        elif dep not in specs:
            add("ERROR", sid, f"depends_on: {dep} não existe")
        elif specs[dep].status == "deprecated" and doc.status in OPEN:
            add("ERROR", sid, f"depende de {dep}, que está deprecated — reavalie a dependência")
    version = contract_version(doc)
    if doc.tier != "epic" and version > 1 and not doc.legacy:
        amendments = sum(len(rows) for _, rows in parse_tables(COMMENT_RE.sub("", doc.section("Emendas") or "")))
        if amendments < version - 1:
            add("ERROR", sid, f"contract_version v{version} exige {version - 1} emenda(s) registrada(s) na seção Emendas "
                              f"(encontrada(s): {amendments})")
    for pid, ver, raw in contract_refs(doc):
        if pid is None:
            add("ERROR", sid, f"consumes_contract inválido '{raw}' (formato SPEC-NNNN@versão)")
            continue
        if pid == sid:
            add("ERROR", sid, "consumes_contract referencia a própria spec")
            continue
        provider = specs.get(pid)
        if provider is None:
            add("ERROR", sid, f"consumes_contract: {pid} não existe")
            continue
        if provider.tier == "epic":
            add("ERROR", sid, f"{pid} é um épico e não tem contrato — aponte para a spec filha que define o contrato")
        current = contract_version(provider)
        if ver is None:
            add("ERROR", sid, f"fixe a versão do contrato consumido: {pid}@{current}")
        elif ver > current:
            add("ERROR", sid, f"{pid}@{ver} não existe (versão atual do contrato: v{current})")
        elif ver < current and doc.status in OPEN:
            add("WARN", sid, f"contrato de {pid} mudou (v{ver} → v{current}): revise esta spec e atualize o pin")
        if provider.status == "deprecated" and doc.status in OPEN:
            add("ERROR", sid, f"consome contrato de {pid}, que está deprecated")
    for ext in doc.list("external"):
        if not EXTERNAL_RE.match(ext):
            add("ERROR", sid, f"external inválido '{ext}' (formato provedor:referência, ex: jira:PAY-123, github:org/repo#12)")
    provider = project.tracker()["provider"]
    if provider != "none" and doc.status in OPEN and not project.external_ref(doc):
        add("WARN", sid, f"sem item no board ({provider}) — rode `sync` e execute as operações do adaptador")
    for adr in doc.list("adrs"):
        if adr not in project.adrs:
            add("ERROR", sid, f"adrs: {adr} não existe em docs/adr/")
        elif project.adrs[adr].status in ("superseded", "rejected") and doc.status in OPEN:
            add("WARN", sid, f"{adr} está {project.adrs[adr].status} — confirme se a decisão ainda vale")


def validate_executable(project: Project, doc: Doc, add):
    sid, status, tier = doc.id, doc.status, doc.tier
    size = doc.scalar("size").upper()
    if size not in SIZES:
        add("ERROR", sid, "size deve ser S ou M (L não é permitido)")
    elif size == "L":
        add("ERROR", sid, "size L é grande demais para um agente — quebre em um épico com specs S/M")
    elif tier == "lite" and size != "S":
        add("WARN", sid, "spec lite deveria ser S — se for maior, promova para full")
    touches = doc.list("touches")
    if not touches:
        add("ERROR" if status in APPROVED_PLUS else "WARN", sid,
            "touches vazio — declare os globs que a spec pode alterar (paralelismo e G4 dependem disso)")
    for pattern in touches:
        if pattern.startswith("**"):
            add("WARN", sid, f"touches '{pattern}' começa com ** e conflita com qualquer spec — seja específico")

    plan = COMMENT_RE.sub("", doc.section("Plano de Testes") or "")
    defined = set(TEST_ID_RE.findall(plan))
    dups = sorted(t for t, n in Counter(TEST_DEF_RE.findall(plan)).items() if n > 1)
    if dups:
        add("WARN", sid, f"IDs de teste definidos mais de uma vez: {', '.join(dups)}")
    if not defined:
        add("ERROR", sid, "plano de testes sem IDs (UT-01, IT-01, CT-01…) — No Test = No Handoff")
    kinds = {t.split("-")[0] for t in defined}
    user_facing = doc.scalar("user_facing").lower()
    if tier == "full":
        if "UT" not in kinds:
            add("ERROR", sid, "tier full exige ao menos um teste unitário (UT-xx)")
        if "IT" not in kinds:
            add("ERROR", sid, "tier full exige ao menos um teste de integração (IT-xx)")
        if (contract_refs(doc) or project.consumers(sid)) and "CT" not in kinds:
            add("ERROR", sid, "spec consome ou fornece contrato para outra spec: exige teste de contrato (CT-xx)")
        if user_facing not in ("true", "false"):
            add("ERROR", sid, "user_facing deve ser true ou false (true = altera jornada do usuário em UI ou API pública)")
        elif user_facing == "true" and "E2E" not in kinds:
            add("ERROR", sid, "user_facing: true exige ao menos um teste E2E (E2E-xx) da jornada afetada")
        elif user_facing == "false" and "E2E" not in kinds:
            e2e = find_sub(parse_subsections(plan), "E2E") or ""
            m = re.search(r"N/A\s*[—–:-]?\s*(.*)", e2e)
            reason = re.sub(r"user_facing\s*:\s*false", "", m.group(1) if m else "", flags=re.IGNORECASE).strip(" .;—–-")
            if len(reason) < 15:
                add("ERROR" if status == "proposed" else "WARN", sid,
                    "user_facing: false sem justificativa: na seção Testes E2E escreva \"N/A — <por que nenhuma jornada "
                    "de usuário (UI ou API pública) é afetada>\"")
        if doc.type == "migration" and not doc.list("adrs"):
            add("ERROR", sid, "type migration exige o ADR da nova arquitetura/padrão em adrs")
        validate_contract_map(doc, defined, add)
    else:
        if project.consumers(sid):
            add("WARN", sid, "outra spec consome o contrato desta spec lite — contrato público pede tier full")
        if user_facing == "true" and "E2E" not in kinds:
            add("WARN", sid, "defeito em jornada de usuário: o teste de regressão deveria ser E2E (E2E-xx)")
    validate_abuse_cases(project, doc, defined, add)
    validate_properties(project, doc, defined, add)

    checklist = doc.section("Checklist")
    if checklist is not None:
        boxes = CHECKBOX_RE.findall(COMMENT_RE.sub("", checklist))
        if status in ("in-progress", "implemented") and not boxes:
            add("ERROR", sid, "checklist de implementação vazio — deve ser preenchido na fase PLAN")
        elif status == "approved" and not boxes:
            add("WARN", sid, "checklist de implementação ainda não preenchido (fase PLAN)")
        unchecked = sum(1 for b in boxes if b == " ")
        if status == "implemented" and unchecked:
            add("ERROR", sid, f"{unchecked} item(ns) do checklist não marcado(s)")

    gates = gate_table(doc)
    if gates is not None:
        missing = [g for g in GATE_ROWS if g not in gates]
        if missing:
            add("ERROR", sid, f"registro de gates sem as linhas: {', '.join(missing)}")
        for g, info in gates.items():
            if info["status"] not in GATE_STATUSES:
                add("ERROR", sid, f"gate {g}: status '{info['status']}' inválido (PENDING | PASS | FAIL | N/A)")
            elif info["status"] in ("PASS", "N/A") and not info["evidence"]:
                add("ERROR", sid, f"gate {g} marcado {info['status']} sem evidência")
        manual = [g for g in ("G1", "G2", "G3", "G5", "G6") if gates.get(g, {}).get("evidence", "").startswith(MANUAL_PREFIX)]
        if manual:
            add("WARN", sid, f"evidência manual (não gerada pela ferramenta) em {', '.join(manual)} — prefira `gate {sid} <G> --run`")
        if status in APPROVED_PLUS and gates.get("G0", {}).get("status") != "PASS":
            add("WARN", sid, "G0 não registrado como PASS no registro de gates")
        if status == "implemented":
            pending = [g for g in GATE_ROWS if gates.get(g, {}).get("status") not in ("PASS", "N/A")]
            if pending:
                add("ERROR", sid, f"implemented exige todos os gates PASS/N/A — pendentes: {', '.join(pending)}")

    if status == "implemented":
        validate_delivery(doc, defined, add)


def validate_delivery(doc: Doc, defined, add):
    """Relatório de Entrega: what was done, how, and proof that every planned test passed (Definition of Done)."""
    sid = doc.id
    content = doc.section("Relatório de Entrega")
    if content is None:
        return
    subs = parse_subsections(COMMENT_RE.sub("", content))
    required = list(DELIVERY_SUBSECTIONS) + (["Prova de Correção"] if doc.type == "fix" else [])
    for name in required:
        body = find_sub(subs, name)
        if body is None:
            add("ERROR", sid, f"Relatório de Entrega sem a subseção '{name}'")
        elif not body.strip():
            add("ERROR", sid, f"Relatório de Entrega: '{name}' vazio")
    rows = {}
    for header, trs in parse_tables(find_sub(subs, "Verificação") or ""):
        cols = [norm(c) for c in header]
        if "resultado" not in cols:
            continue
        ri = cols.index("resultado")
        ei = cols.index("evidencia") if "evidencia" in cols else None
        for r in trs:
            for tid in TEST_ID_RE.findall(r[0] if r else ""):
                result = r[ri] if ri < len(r) else ""
                evidence = r[ei] if ei is not None and ei < len(r) else ""
                rows[tid] = (result.upper(), evidence.strip())
    missing = [t for t in sorted(defined, key=test_sort_key) if t not in rows]
    if missing:
        add("ERROR", sid, f"Verificação não comprova os testes do plano: {', '.join(missing)}")
    failing = sorted((t for t, (res, _) in rows.items() if "PASS" not in res), key=test_sort_key)
    if failing:
        add("ERROR", sid, f"Verificação com testes sem PASS: {', '.join(failing)}")
    no_evidence = sorted((t for t, (res, ev) in rows.items() if "PASS" in res and not ev), key=test_sort_key)
    if no_evidence:
        add("ERROR", sid, f"Verificação sem evidência (CI, commit ou relatório): {', '.join(no_evidence)}")
    dod = find_sub(subs, "Definição de Pronto") or ""
    if not CHECKBOX_RE.search(dod):
        add("ERROR", sid, "Definição de Pronto sem itens")
    elif UNCHECKED_RE.search(dod):
        add("ERROR", sid, "Definição de Pronto com itens não marcados — não está pronto")


def validate_contract_map(doc: Doc, defined, add):
    sid = doc.id
    content = COMMENT_RE.sub("", doc.section("Contrato") or "")
    others = abuse_cases(doc)[1] + properties(doc)[1]  # conferidos em validate_abuse_cases e validate_properties
    tables = [(h, rows) for h, rows in parse_tables(content)
              if any(norm(c) == "testes" for c in h) and (h, rows) not in others]
    if not tables:
        add("ERROR", sid, "contrato sem 'Mapa de Comportamentos' (tabela com coluna 'Testes')")
        return
    for header, rows in tables:
        col = next(i for i, c in enumerate(header) if norm(c) == "testes")
        if not rows:
            add("ERROR", sid, "Mapa de Comportamentos sem linhas")
        for row in rows:
            label = row[0] if row and row[0] else "?"
            refs = TEST_ID_RE.findall(row[col] if col < len(row) else "")
            if not refs:
                add("ERROR", sid, f"comportamento '{label}' sem teste associado")
                continue
            missing = [r for r in refs if r not in defined]
            if missing:
                add("ERROR", sid, f"comportamento '{label}' referencia teste ausente do plano: {', '.join(missing)}")


def security_settings(project: Project):
    """(valores de `security`, problemas): valor ausente ou inválido fica com o padrão, e o inválido vira problema."""
    path = project.config_path
    settings = dict(SECURITY_DEFAULTS)
    problems = block_problems(path.read_text(encoding="utf-8"), "security") if path.exists() else []
    config = project.config.get("security")
    if config in (None, "", "{}"):
        return settings, problems
    if not isinstance(config, dict):
        return settings, [*problems, f"security precisa ser um mapa com {', '.join(SECURITY_DEFAULTS)}"]
    problems += [f"security.{key}: chave desconhecida (use {', '.join(SECURITY_DEFAULTS)})"
                 for key in config if key not in SECURITY_DEFAULTS]
    cases = config.get("cases", "")
    if cases in SECURITY_POLICIES:
        settings["cases"] = cases
    elif cases != "":
        problems.append(f"security.cases '{cases}' inválido ({' | '.join(SECURITY_POLICIES)})")
    for key in ("extra", "waived"):
        value = config.get(key, "")
        if isinstance(value, dict):
            settings[key] = value
        elif value not in ("", "{}"):
            problems.append(f"security.{key} precisa ser um mapa, com um gatilho por linha (gatilho: \"texto\")")
    known = [*SECURITY_TRIGGERS, *settings["extra"]]
    unexplained = [t for t, reason in settings["waived"].items() if not isinstance(reason, str) or not reason.strip()]
    problems += [f"security.waived.{t}: dispensa sem motivo" for t in unexplained]
    problems += [f"security.waived.{t}: gatilho desconhecido (use {', '.join(known)})"
                 for t in settings["waived"] if t not in known]
    settings["waived"] = {t: reason for t, reason in settings["waived"].items() if t not in unexplained}
    paths = config.get("paths", "")
    if isinstance(paths, dict):
        settings["paths"] = {t: patterns for t, patterns in paths.items() if t in known and is_path_list(patterns)}
        problems += [f"security.paths.{t}: " + ("precisa de uma lista de caminhos, sem item vazio (ex: [\"src/pasta/**\"])"
                                                if t in known else f"gatilho desconhecido (use {', '.join(known)})")
                     for t in paths if t not in settings["paths"]]
    elif paths not in ("", "{}"):
        problems.append("security.paths precisa ser um mapa, com um gatilho por linha (gatilho: [\"caminho\"])")
    scans = config.get("scans", "")
    if isinstance(scans, dict) and scans:
        settings["scans"] = scans
        problems += scan_problems(scans)
    elif scans not in ("", "{}", {}):  # {}: nenhuma linha lida, e block_problems já apontou cada uma
        problems.append("security.scans precisa ser um mapa, com uma camada por linha (camada: \"comando\")")
    return settings, problems


def is_path_list(value) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(p, str) and p.strip() for p in value)


def security_path_results(project: Project, doc: Doc, files) -> list:
    """Linhas do G4 de `security.paths` (SPEC-0134): a configuração inválida e, por gatilho, os arquivos alterados que casam
    com ele sem a declaração ou sem o caso de abuso na spec. O arquivo e o gatilho vêm primeiro: a evidência corta o fim."""
    settings, problems = security_settings(project)
    results = [("FAIL", "G4", problem) for problem in problems]
    if settings["cases"] == "off":
        return results
    old_spec = "security" not in doc.meta and doc.status in APPROVED_PLUS  # aprovada antes de o campo existir: só avisa
    level = "FAIL" if settings["cases"] == "fail" and not old_spec else "WARN"
    declared = doc.list("security")
    covered = {dict(zip([norm(c) for c in header], row)).get("gatilho") for header, rows in abuse_cases(doc)[1] for row in rows}
    for trigger, patterns in settings["paths"].items():
        # Com a barra: submódulo ou link no lugar da pasta aparece no git só com o nome dela.
        found = [f for f in files if matches_any(f, patterns) or matches_any(f + "/", patterns)]
        if not found or trigger in settings["waived"] or (trigger in declared and trigger in covered):
            continue
        more = f" (e mais {len(found) - 1})" if len(found) > 1 else ""
        missing = "não tem caso de abuso para ele" if trigger in declared else "não declara esse gatilho"
        results.append((level, "G4", f"{found[0]}{more} é '{trigger}', e a spec {missing}"))
    return results


def property_settings(project: Project):
    """(valores de `properties`, problemas). Sem a chave, a política é `off`; no bloco, valor ausente ou inválido fica com o
    padrão, e o inválido vira problema."""
    path = project.config_path
    settings = dict(PROPERTY_DEFAULTS)
    problems = block_problems(path.read_text(encoding="utf-8"), "properties") if path.exists() else []
    if "properties" not in project.config:
        return {**settings, "policy": "off"}, problems
    config = project.config["properties"]
    if config in (None, "", "{}"):
        return settings, problems
    if not isinstance(config, dict):
        return settings, [*problems, f"properties precisa ser um mapa com {', '.join(PROPERTY_DEFAULTS)}"]
    problems += [f"properties.{key}: chave desconhecida (use {', '.join(PROPERTY_DEFAULTS)})"
                 for key in config if key not in PROPERTY_DEFAULTS]
    policy = config.get("policy", "")
    if policy in SECURITY_POLICIES:
        settings["policy"] = policy
    elif policy != "":
        problems.append(f"properties.policy '{policy}' inválido ({' | '.join(SECURITY_POLICIES)})")
    known = [*SECURITY_TRIGGERS, *security_settings(project)[0]["extra"]]
    triggers = config.get("triggers", "")
    if isinstance(triggers, list):
        settings["triggers"] = [t for t in triggers if t in known]
        problems += [f"properties.triggers: gatilho '{t}' desconhecido (use {', '.join(known)}, ou declare em security.extra)"
                     for t in triggers if t not in known]
    elif triggers != "":
        problems.append("properties.triggers precisa ser uma lista de gatilhos (ex: [dinheiro])")
    return settings, problems


def doubt_sources_problem(sources) -> str:
    """Por que a ordem de consulta das dúvidas não vale; "" = vale."""
    if not isinstance(sources, list) or not sources:
        return f"precisa ser uma lista numa ordem de consulta (ex: [{', '.join(DOUBT_SOURCES)}])"
    unknown = [str(s) for s in sources if s not in DOUBT_SOURCES]
    if unknown:
        return f"fonte desconhecida: {', '.join(unknown)} (use {', '.join(DOUBT_SOURCES)})"
    if len(set(sources)) < len(sources):
        return "fonte repetida"
    return "" if sources[0] == "adr" else "adr é sempre a primeira fonte e não pode sair"


def approver_settings(project: Project):
    """(nomes de quem pode aprovar, problemas) de `approvers`. Sem a chave, ou com a lista vazia, qualquer nome vale."""
    path = project.config_path
    problems = block_problems(path.read_text(encoding="utf-8"), "approvers") if path.exists() else []
    items = project.config.get("approvers", "") or []
    if not isinstance(items, list):
        return [], problems or ["approvers precisa ser uma lista (ex: [ana=plataforma:login])"]
    matches = [APPROVER_RE.fullmatch(item) if isinstance(item, str) else None for item in items]
    problems += [f"approvers: '{printable(str(item))}' inválido (use nome=plataforma:login)"
                 for item, match in zip(items, matches) if not match]
    if not items and not problems and project.cfg("h1_policy") == "pr-comment":
        problems.append("approvers vazio: h1_policy pr-comment precisa dizer de quem é o comentário que vale "
                        "(ex: [ana=plataforma:login])")
    return [match.group(1).strip() for match in matches if match], problems


def recheck_minutes(project: Project):
    """(minutos, problema) de autonomy.approvals_recheck_minutes. Sem a chave, ou com valor inválido, o padrão."""
    value = project.cfg_map("autonomy").get("approvals_recheck_minutes", "")
    if value == "":
        return RECHECK_MINUTES, ""
    if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,5}", value):
        return int(value), ""
    return RECHECK_MINUTES, "autonomy.approvals_recheck_minutes precisa ser um número inteiro de minutos acima de zero (ex: 30)"


def extra_rehearsal(project: Project):
    """(comandos de autonomy.rehearsal, problema). Os itens que valem vêm mesmo com problema: o relatório não pode perder uma recusa."""
    value = project.cfg_map("autonomy").get("rehearsal", "") or []
    items = value if isinstance(value, list) else []
    commands = [item.strip() for item in items if isinstance(item, str) and item.strip()]
    if isinstance(value, list) and len(commands) == len(value):
        return commands, ""
    return commands, "autonomy.rehearsal precisa ser uma lista de comandos em texto, sem item vazio (ex: [\"pytest -q tests/rapidos\"])"


def autonomy_settings(project: Project):
    """(ordem de consulta das dúvidas, problemas) de `autonomy`. Sem a chave, a ordem padrão."""
    path = project.config_path
    problems = block_problems(path.read_text(encoding="utf-8"), "autonomy") if path.exists() else []
    config = project.config.get("autonomy", "")
    if config in ("", "{}"):
        return list(DOUBT_SOURCES), problems
    if not isinstance(config, dict):
        return list(DOUBT_SOURCES), [*problems, "autonomy precisa ser um mapa com doubt_sources"]
    known = ("doubt_sources", "approvals_recheck_minutes", "rehearsal")
    problems += [f"autonomy.{key}: chave desconhecida (use {', '.join(known)})" for key in config if key not in known]
    problems += filter(None, [recheck_minutes(project)[1], extra_rehearsal(project)[1]])
    sources = config.get("doubt_sources", "")
    problem = doubt_sources_problem(sources) if sources != "" else ""
    if problem:
        problems.append(f"autonomy.doubt_sources: {problem}")
    return list(DOUBT_SOURCES) if sources == "" or problem else sources, problems


def command_problems(project: Project, keys=MACHINE_COMMANDS) -> list:
    """Por que estes comandos não valem: não são um comando, ou o leitor de YAML os leria pela metade e rodaria outro."""
    path = project.config_path
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    problems = [problem for key in keys for problem in block_problems(text, key)]
    for key in keys:
        if not isinstance(project.config.get(key, ""), str):
            problems.append(f"{key} precisa ser um texto")
        elif NOT_A_COMMAND_RE.fullmatch(project.cfg(key)):
            problems.append(f"{key}: '{project.cfg(key)}' não é um comando (para desligar, deixe vazio)")
    return problems


def machine_settings(project: Project):
    """(limites de MACHINE_DEFAULTS, problemas) de `machine`. O item que falta ou não vale fica com o padrão."""
    path, limits = project.config_path, dict(MACHINE_DEFAULTS)
    problems = block_problems(path.read_text(encoding="utf-8"), "machine") if path.exists() else []
    config = project.config.get("machine", "")
    if config in ("", "{}"):
        return limits, problems
    if not isinstance(config, dict):
        return limits, [*problems, f"machine precisa ser um mapa com {', '.join(MACHINE_DEFAULTS)}"]
    for key, value in config.items():
        if key not in MACHINE_DEFAULTS:
            problems.append(f"machine.{key}: chave desconhecida (use {', '.join(MACHINE_DEFAULTS)})")
        elif not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,9}", value) or (key.endswith("_pct") and int(value) > 100):
            what = "de 0 a 100" if key.endswith("_pct") else "a partir de 0"
            problems.append(f"machine.{key}: '{short(str(value), 40)}' inválido (use um número inteiro {what}; 0 desliga)")
        else:
            limits[key] = int(value)
    return limits, problems


def release_config(text: str):
    """(valores de RELEASE_DEFAULTS, problemas) de um sdd-config. Valor inválido fica com o padrão e vira problema."""
    config, settings = parse_yaml_subset(text), dict(RELEASE_DEFAULTS)
    problems = [problem for key in RELEASE_DEFAULTS for problem in block_problems(text, key)]
    for key in RELEASE_DEFAULTS:
        value = config.get(key, "")
        if not isinstance(value, str):
            problems.append(f"{key} precisa ser um texto")
        elif key == "index_policy" and value and value not in INDEX_POLICIES:
            problems.append(f"index_policy '{value}' inválida ({' | '.join(INDEX_POLICIES)})")
        elif value.strip():
            settings[key] = value.strip()
    return settings, problems


def release_settings(project: Project):
    """O release_config do projeto. No modo privado a política não vale: o índice não está no repositório do time."""
    path = project.config_path
    return release_config("" if project.private or not path.exists() else path.read_text(encoding="utf-8"))


def block_problems(text: str, key: str) -> list:
    """Linhas da chave `key` do sdd-config que o leitor de YAML perderia sem aviso: a cobrança sumiria e o gate passaria."""
    key_re = re.compile(rf"""([\s\ufeff]*)(["']?{key}["']?)(?=\s*:)""")
    probe = f"{key}-em-teste"
    lines, starts, problems = text.splitlines(), [], []
    for i, line in enumerate(lines):
        match = key_re.match(line)
        if not match:
            continue
        # Onde o leitor põe esta linha? Troca o nome da chave por um que não existe e procura no resultado.
        probed = match.group(1) + probe + line[match.end():]
        config = parse_yaml_subset("\n".join([*lines[:i], probed, *lines[i + 1:]]))
        if probe in config and match.group(2) == key:
            starts.append(i)
        elif probe in config or probe not in str(config):  # senão, é de outro bloco (ex: pillars.extra)
            problems.append(f"{key}, linha {i + 1}: chave não lida (escreva {key}: sem aspas nem recuo, com espaço "
                            "antes do valor)")
    if len(starts) > 1:
        problems.append(f"{key} repetido na linha {starts[1] + 1}: só um bloco é lido")
    elif starts:
        problems += [f"{key}, linha {number}{f' ({name})' if name else ''}: {problem}"
                     for number, name, problem in unread_block_lines(lines, starts[0])]
    return problems


def unread_block_lines(lines: list, start: int) -> list:
    """[(linha, chave, problema)] do bloco que começa em lines[start], com mapas e listas em qualquer nível: o que o leitor de
    YAML ignoraria ou leria pela metade. As linhas abaixo de uma com problema não são conferidas."""
    problems, opened, skip = [], False, None
    base = len(lines[start]) - len(lines[start].lstrip(" "))
    levels = [(base, False, set())]  # (recuo, é lista, chaves já vistas)
    for number, raw in enumerate(lines[start:], start + 1):
        line, indent = raw.strip(), len(raw) - len(raw.lstrip(" "))
        if not line or line.startswith("#"):
            continue
        tab = raw[indent].isspace()  # o leitor só conta espaços: a linha mudaria de nível
        if number > start + 1 and indent <= base and not tab:
            break  # próxima chave de fora do bloco
        if skip is not None and (tab or indent > skip):
            continue
        item = line == "-" or line.startswith("- ")
        if opened and (indent > levels[-1][0] or (item and indent == levels[-1][0])):
            levels.append((indent, item, set()))
        while len(levels) > 1 and (indent < levels[-1][0] or (levels[-1][1] and indent == levels[-1][0] and not item)):
            levels.pop()
        level, in_list, names = levels[-1]
        key = None if in_list else YAML_KEY_RE.match(line)
        name = key.group(1) if key else ""
        value = line[1:].strip() if in_list else (key.group(2) or "").strip() if key else ""
        opened = bool(key) and (not value or value.startswith("#"))  # só uma chave vazia tem linhas abaixo dela
        if tab:
            problem = "recuo com tabulação (use espaços)"
        elif indent != level:
            problem = "recuo diferente do das linhas irmãs, ou valor em mais de uma linha"
        elif not in_list and not key:
            problem = "chave não reconhecida (sem aspas, com espaço depois dos dois-pontos)"
        elif key and name in names:
            problem = "chave repetida"
        else:
            problem = text_problem(value) or (flow_list_problem(value) if value.startswith("[") else "")
        names.add(name)
        skip = indent if problem else None
        if problem:
            problems.append((number, name, problem))
    return problems


def scan_problems(scans: dict) -> list:
    known, problems = [layer for layers in SCAN_LAYERS.values() for layer in layers], []
    for layer, value in scans.items():
        where = f"security.scans.{layer}"
        if layer not in known:
            problems.append(f"{where}: camada desconhecida (use {', '.join(known)})")
        elif not isinstance(value, str):
            problems.append(f"{where} precisa ser um comando em texto, numa linha")
        elif scan_waiver(value) == "":
            problems.append(f"{where}: dispensa sem motivo (escreva \"N/A — motivo\")")
    return problems


def scan_waiver(value: str):
    """Motivo da dispensa ("" quando falta), ou None se o valor não é uma dispensa."""
    match = SCAN_WAIVER_RE.match(value.strip())
    return match.group(1).strip(" \t.:;*—–-") if match else None


def contract_subsections(doc: Doc) -> list:
    """Subseções do contrato (`full`) ou da mudança proposta (`lite`), sem comentários nem blocos de código."""
    parent = doc.section("Contrato" if doc.tier == "full" else "Mudança Proposta") or ""
    return parse_subsections(FENCE_RE.sub("", COMMENT_RE.sub("", parent)))


def abuse_cases(doc: Doc):
    """(texto, tabelas) da seção Casos de Abuso; ("", []) sem a seção."""
    text = find_sub(contract_subsections(doc), ABUSE_SECTION) or ""
    return text, [(h, rows) for h, rows in parse_tables(text) if {"caso", "gatilho"} & {norm(c) for c in h}]


def written_reason(text: str) -> bool:
    """O texto depois de "N/A" ou "Nenhuma" diz um motivo? Vazio, "motivo", "N/A" e o exemplo das mensagens não dizem."""
    text = text.strip(" \t.…:;*—–-\"'`“”‘’()<>")
    return norm(text) not in ("", "motivo", "n/a", norm(NO_ABUSE_EXAMPLE), norm(NO_PROPERTY_EXAMPLE))


def line_cells(line: str) -> list:
    return [c.strip() for c in CELL_SPLIT_RE.split(line.strip())]


def is_property_table(rows) -> bool:
    """Ao menos duas colunas do contrato numa linha, ou alguma célula INV-N: senão, a tabela é de outro assunto."""
    columns = {norm(c) for c in PROPERTY_COLUMNS}
    return any(len(columns & {norm(c) for c in row}) >= 2 or any(PROPERTY_ID_RE.search(c) for c in row) for row in rows)


def properties(doc: Doc):
    """(texto, tabelas, linhas não lidas) das seções Propriedades. O título é exato, com ou sem número: `find_sub` acharia
    "Propriedades do evento". Da seção de outro assunto só vem o texto."""
    sections = [content for heading, content in contract_subsections(doc)
                if norm(re.sub(r"^[\d.]+\s+", "", heading)) == norm(PROPERTIES_SECTION)]
    tables, unread = [], []
    for text in sections:
        lines = [line.strip() for line in text.split("\n") if CELL_SPLIT_RE.search(line)]
        if not is_property_table(map(line_cells, lines)):
            continue
        found = [(h, rows) for h, rows in parse_tables(text) if is_property_table([h, *rows])]
        read = [["", *row, ""] for _, rows in found for row in rows]
        lost = unread_rows(text)
        tables += found
        unread += [line for line in lines
                   if line in lost or (PROPERTY_ID_RE.search(line) and line_cells(line) not in read)]
    return "\n".join(sections), tables, unread


def unread_rows(text: str) -> list:
    """Linhas de tabela que o parse_tables não lê: sem a barra do começo ou do fim, ou em bloco sem cabeçalho e separadora.
    A linha sem barra corta a tabela; só ela é apontada, porque as de baixo voltam a ser lidas com a correção."""
    unread = []
    for paragraph in re.split(r"\n\s*\n", text):
        lines = [line.strip() for line in paragraph.split("\n")]
        if not any(line.startswith("|") for line in lines):
            continue  # texto comum com `|` no meio
        broken, blocks = [], [[]]
        for line in lines:
            if line.startswith("|") and line.endswith("|") and len(line) > 1:
                blocks[-1].append(line)
                continue
            blocks.append([])
            if CELL_SPLIT_RE.search(line) and re.search(r"\w", line):
                broken.append(line)
        unread += broken or [line for block in blocks if not parse_tables("\n".join(block))
                             for line in block if re.search(r"\w", line)]
    return unread


def check_rows(doc: Doc, section: str, prefix: str, id_column: str, tables, unread, defined, row_problem, add) -> list:
    """Confere as tabelas de uma seção (linhas não lidas, IDs `prefix`-NN e testes do plano) e devolve as linhas preenchidas, cada
    uma como {coluna: célula}. `row_problem(linha)` diz o problema das colunas próprias da seção, ou ""."""
    sid, id_re = doc.id, re.compile(rf"{prefix}-\d{{2,}}")
    seen, filled = set(), []
    for line in unread:
        rid = id_re.search(line)
        add("ERROR", sid, f"{section}: linha fora da tabela ({rid.group() if rid else line[:60]}) — confira as barras "
                          "do começo e do fim, a linha separadora e linhas em branco no meio")
    for header, rows in tables:
        cols = [norm(c) for c in header]
        for number, row in enumerate(rows, start=1):
            if not any(row):
                continue
            item = dict(zip(cols, row))
            rid = item.get(id_column, "")
            where = f"{section}, linha {number} ({rid or 'sem ID'})"
            if not id_re.fullmatch(rid):
                add("ERROR", sid, f"{where}: ID inválido (esperado {prefix}-NN)")
            elif rid in seen:
                add("ERROR", sid, f"{where}: ID repetido")
            problem = row_problem(item)
            if problem:
                add("ERROR", sid, f"{where}: {problem}")
            refs = TEST_ID_RE.findall(item.get("testes", ""))
            missing = [r for r in refs if r not in defined]
            if not refs:
                add("ERROR", sid, f"{where}: sem teste associado")
            elif missing:
                add("ERROR", sid, f"{where}: teste ausente do plano: {', '.join(missing)}")
            seen.add(rid)
            filled.append(item)
    return filled


def validate_abuse_cases(project: Project, doc: Doc, defined, add):
    """A tabela é conferida sempre que existe; a falta de declaração ou de caso, só em spec `proposed` (security.cases)."""
    sid, settings = doc.id, security_settings(project)[0]
    known = [*SECURITY_TRIGGERS, *settings["extra"]]
    unknown = f"desconhecido (use {', '.join(known)}, ou declare em security.extra)"

    def trigger_problem(item):
        trigger = item.get("gatilho", "")
        return "" if trigger in known else f"gatilho '{trigger}' {unknown}"

    text, tables = abuse_cases(doc)
    cases = check_rows(doc, ABUSE_SECTION, "AB", "caso", tables, unread_rows(text), defined, trigger_problem, add)
    covered = {item.get("gatilho", "") for item in cases}

    if doc.status != "proposed" or settings["cases"] == "off":
        return
    level = "ERROR" if settings["cases"] == "fail" else "WARN"
    declared = doc.list("security")
    if not declared:
        add(level, sid, f"security não declarado: liste os gatilhos da mudança ({', '.join(known)}) ou use none")
    elif declared == ["none"]:
        reasons = re.findall(r"^[ \t>*-]*N/A\b(.*)", text, re.MULTILINE)
        if cases:
            add(level, sid, f"security: none junto de casos em {ABUSE_SECTION}: declare os gatilhos deles ou tire os casos")
        elif not any(map(written_reason, reasons)):
            add(level, sid, f"security: none sem motivo: na seção {ABUSE_SECTION} escreva \"N/A — <{NO_ABUSE_EXAMPLE}>\"")
    else:
        for trigger in declared:
            if trigger not in covered and trigger not in settings["waived"]:
                add(level, sid, f"security: gatilho '{trigger}' "
                                + (f"sem caso em {ABUSE_SECTION}" if trigger in known else unknown))


def validate_properties(project: Project, doc: Doc, defined, add):
    """A tabela é conferida sempre que existe; a falta da seção, só em spec `proposed` com um gatilho de properties.triggers."""
    def origin_problem(item):
        return "" if item.get("origem", "").strip(" —–-") else "sem origem (de onde vem a regra)"

    text, tables, unread = properties(doc)
    rows = check_rows(doc, PROPERTIES_SECTION, "INV", "id", tables, unread, defined, origin_problem, add)
    declared = bool(rows or unread)  # linha não lida já é erro: não falta a seção, falta corrigir
    reasons = NO_PROPERTY_RE.findall(text)
    if declared and reasons:
        add("ERROR", doc.id, f"{PROPERTIES_SECTION}: \"Nenhuma\" junto de propriedade declarada: deixe só uma das duas")
    settings = property_settings(project)[0]
    if doc.status != "proposed" or settings["policy"] == "off" or declared or any(map(written_reason, reasons)):
        return
    waived = security_settings(project)[0]["waived"]
    asking = [t for t in doc.list("security") if t in settings["triggers"] and t not in waived]
    if asking:
        add("ERROR" if settings["policy"] == "fail" else "WARN", doc.id,
            f"{PROPERTIES_SECTION}: seção ausente ou vazia, pedida por {', '.join(asking)}: declare ao menos uma propriedade "
            f"com teste ou escreva \"Nenhuma — <{NO_PROPERTY_EXAMPLE}>\"")


def gate_status(cell: str) -> str:
    """Status de uma célula do Registro de Gates (PASS, FAIL, N/A, PENDING; o texto em maiúsculas se nenhum)."""
    cell = (cell or "").strip().upper()
    return next((s for s in GATE_STATUSES if s in cell), cell)


def gate_table(doc: Doc):
    content = doc.section("Registro de Gates")
    if content is None:
        return None
    gates = {}
    for _, rows in parse_tables(COMMENT_RE.sub("", content)):
        for row in rows:
            words = row[0].split() if row else []
            key = words[0].upper() if words else ""
            if key in GATE_ROWS:
                gates[key] = {"status": gate_status(row[1] if len(row) > 1 else ""),
                              "evidence": (row[2] if len(row) > 2 else "").strip(),
                              "date": (row[3] if len(row) > 3 else "").strip()}
    return gates


def normalize_imp_type(value: str):
    key = norm(value or "").strip()
    return next((t for t in IMPEDIMENT_TYPES if norm(t) == key), None)


def record_rows(content: str, columns) -> list:
    """Linhas de um registro da spec (impedimentos, achados) como dicts com todas as `columns`."""
    items = []
    for header, rows in parse_tables(content):
        cols = [norm(c) for c in header]
        if "id" not in cols:
            continue
        idx = {name: cols.index(norm(name)) for name in columns if norm(name) in cols}
        for row in rows:
            item = {name: (cell_text(row[i].strip()) if i < len(row) else "") for name, i in idx.items()}
            for name in columns:
                item.setdefault(name, "")
            if item["ID"]:
                items.append(item)
    return items


def impediments(doc: Doc):
    return record_rows(COMMENT_RE.sub("", doc.section("Registro de Impedimentos") or ""), IMPEDIMENT_COLUMNS)


def open_impediments(doc: Doc):
    return [i for i in impediments(doc) if not i["Fechado em"]]


def age_days(date: str) -> str:
    try:
        return f"{(dt.date.today() - dt.date.fromisoformat(date)).days}d"
    except ValueError:
        return "?"


def impediment_label(item) -> str:
    kind = normalize_imp_type(item["Tipo"]) or item["Tipo"]
    return f"{item['ID']} ({kind} → {item['Responsável'] or '?'}, {age_days(item['Aberto em'])})"


def question_lines(doc: Doc) -> list:
    return COMMENT_RE.sub("", doc.section("Questões em Aberto") or "").split("\n")


def open_questions(doc: Doc) -> list:
    return [line for line in question_lines(doc) if re.match(r"^\s*[-*] \[ \]", line)]


def validate_questions(doc: Doc, add):
    pending = open_questions(doc)
    if pending:
        add("ERROR", doc.id, f"{len(pending)} questão(ões) em aberto sem resposta — responda e registre antes do H1")
    for line in question_lines(doc):
        if re.match(r"^\s*[-*] \[[xX]\]", line) and not re.search(r"\s[—–-]\s", line.split("]", 1)[1]):
            add("WARN", doc.id, f"questão marcada sem resposta registrada ('pergunta — resposta'): '{line.strip()[6:60]}'")


def validate_impediments(project: Project, doc: Doc, add):
    sid = doc.id
    emendas = COMMENT_RE.sub("", doc.section("Emendas") or "")
    amendment_rows = sum(len(rows) for _, rows in parse_tables(emendas))
    seen = set()
    for item in impediments(doc):
        iid = item["ID"]
        if not IMP_ID_RE.match(iid):
            add("ERROR", sid, f"impedimento com ID inválido '{iid}' (esperado IMP-NN)")
        if iid in seen:
            add("ERROR", sid, f"impedimento {iid} duplicado")
        seen.add(iid)
        kind = normalize_imp_type(item["Tipo"])
        if kind is None:
            add("ERROR", sid, f"{iid}: tipo '{item['Tipo']}' inválido ({' | '.join(IMPEDIMENT_TYPES)})")
        if not valid_date(item["Aberto em"]):
            add("ERROR", sid, f"{iid}: 'Aberto em' deve ser uma data YYYY-MM-DD")
        if not item["Descrição"]:
            add("ERROR", sid, f"{iid}: sem descrição do que falta")
        if not item["Responsável"]:
            add("ERROR", sid, f"{iid}: sem responsável — quem precisa agir?")
        closed, resolution = item["Fechado em"], item["Resolução"]
        if not closed:
            if doc.status == "implemented":
                add("ERROR", sid, f"{iid} aberto — spec não pode estar implemented com impedimento aberto")
            elif doc.status == "deprecated":
                add("WARN", sid, f"{iid} aberto em spec deprecated — feche registrando o cancelamento como resolução")
            continue
        if not valid_date(closed):
            add("ERROR", sid, f"{iid}: 'Fechado em' deve ser uma data YYYY-MM-DD")
        if not resolution:
            add("ERROR", sid, f"{iid}: fechado sem resolução")
        elif kind == "spec" and ("emenda" not in norm(resolution) or not amendment_rows):
            add("ERROR", sid, f"{iid}: impedimento de spec se resolve por emenda — cite-a (ex: 'Emenda v2') e registre-a na seção Emendas")
        elif kind == "trabalho":
            refs = SPEC_REF_RE.findall(resolution)
            if not refs:
                add("ERROR", sid, f"{iid}: impedimento de trabalho se resolve com uma spec — cite o SPEC-NNNN criado")
            for ref in refs:
                if ref not in project.specs:
                    add("ERROR", sid, f"{iid}: resolução cita {ref}, que não existe")
        elif kind == "decisão":
            for ref in ADR_REF_RE.findall(resolution):
                if ref not in project.adrs:
                    add("ERROR", sid, f"{iid}: resolução cita {ref}, que não existe em docs/adr/")


def guardrail_settings(project: Project):
    """(valores de `guardrails`, problemas): valor ausente ou inválido fica com o padrão, e o inválido vira problema."""
    settings, problems = dict(GUARDRAIL_DEFAULTS), []
    config = project.config.get("guardrails")
    if config in (None, "", "{}"):
        return settings, problems
    if not isinstance(config, dict):
        return settings, [f"guardrails precisa ser um mapa com {', '.join(GUARDRAIL_DEFAULTS)}"]
    problems += [f"guardrails.{key}: chave desconhecida (use {', '.join(GUARDRAIL_DEFAULTS)})"
                 for key in config if key not in GUARDRAIL_DEFAULTS]
    for key in GUARDRAIL_DEFAULTS:
        value = config.get(key, "")
        if value == "":
            continue
        if key == "policy":
            valid, expected = value in GUARDRAIL_POLICIES, " | ".join(GUARDRAIL_POLICIES)
        elif key == "severities":
            value = value if isinstance(value, list) else [value]
            valid, expected = all(s in FINDING_SEVERITIES for s in value), f"lista com {', '.join(FINDING_SEVERITIES)}"
        else:
            valid, expected = bool(re.fullmatch(r"[0-9]{1,6}", str(value))), "número inteiro de 0 a 999999; 0 desliga"
            value = int(value) if valid else value
        if valid:
            settings[key] = value
        else:
            problems.append(f"guardrails.{key} '{value}' inválido ({expected})")
    return settings, problems


def findings(doc: Doc) -> list:
    """Linhas do Registro de Achados. Sem tirar comentários: o texto de um achado pode citar `<!--`."""
    return record_rows(doc.section(FINDINGS_SECTION) or "", FINDING_COLUMNS)


def findings_by_class(project: Project) -> dict:
    """classe → [(spec, achado)] do projeto inteiro, do mais antigo ao mais novo (no mesmo segundo: por spec e por ID)."""
    classes = defaultdict(list)
    for sid, doc in project.specs.items():
        for item in findings(doc):
            classes[item["Classe"]].append((sid, item))

    def order(entry):
        sid, item = entry
        return item["Data"], len(sid), sid, len(item["ID"]), item["ID"]
    return {name: sorted(entries, key=order) for name, entries in classes.items()}


def pending_findings(project: Project, spec_id=None) -> list:
    """[(spec, achado)] que pedem destino e não têm; só os da spec, quando informada. Vazio com `policy: off`.
    A repetição cobra da ocorrência `repeat_threshold` em diante: as anteriores não mudam."""
    settings, _ = guardrail_settings(project)
    if settings["policy"] == "off" or (spec_id and not findings(project.specs[spec_id])):
        return []
    return [(sid, item) for entries in findings_by_class(project).values()
            for position, (sid, item) in enumerate(entries, start=1)
            if spec_id in (None, sid) and not item["Destino"]
            and (item["Severidade"] in settings["severities"] or 0 < settings["repeat_threshold"] <= position)]


def pending_text(pending) -> str:
    shown = sorted(pending, key=lambda entry: entry[1]["ID"])
    return "achado sem destino: " + ", ".join(f"{i['ID']} ({i['Severidade']}, {i['Classe']})" for _, i in shown)


def guard_problem(project: Project, spec_id: str, target: str) -> str:
    """Por que `target` não serve de destino (`<tipo>:<referência>`); "" quando serve."""
    kind, _, ref = target.partition(":")
    if kind not in GUARD_TYPES or not ref:
        return f"'{target}' fora do formato <tipo>:<referência> (tipos: {' | '.join(GUARD_TYPES)})"
    if kind == "spec" and ref == spec_id:
        return f"{ref} é a própria spec do achado — cite a spec que vai criar a proteção"
    if kind == "spec" and ref not in project.specs:
        return f"{ref} não existe em docs/specs"
    return ""


def validate_findings(project: Project, doc: Doc, add, pending):
    """`pending` = achados desta spec que pedem destino (pending_findings)."""
    sid, items, seen = doc.id, findings(doc), set()
    for item in items:
        iid, target = item["ID"], item["Destino"]
        if not ACH_ID_RE.match(iid):
            add("ERROR", sid, f"achado com ID inválido '{iid}' (esperado ACH-NN)")
        if iid in seen:
            add("ERROR", sid, f"achado {iid} duplicado")
        seen.add(iid)
        try:  # ida e volta: o strptime sozinho aceita mês e hora sem o zero à esquerda, o que quebraria a ordem
            dated = dt.datetime.strptime(item["Data"], FINDING_DATE).strftime(FINDING_DATE) == item["Data"]
        except ValueError:
            dated = False
        if not dated:
            add("ERROR", sid, f"{iid}: 'Data' deve ser data e hora em UTC, como 2026-12-23T14:05:31Z")
        for column, accepted in (("Origem", FINDING_ORIGINS), ("Severidade", FINDING_SEVERITIES)):
            if item[column] not in accepted:
                add("ERROR", sid, f"{iid}: {column} '{item[column]}' inválida ({' | '.join(accepted)})")
        if not FINDING_CLASS_RE.fullmatch(item["Classe"]):
            add("ERROR", sid, f"{iid}: Classe '{item['Classe']}' inválida (minúsculas, números e hífens)")
        if not item["Achado"]:
            add("ERROR", sid, f"{iid}: sem descrição do achado")
        if not target:
            continue
        problem = guard_problem(project, sid, target)
        if target.startswith(NO_GUARD):
            if not item["Prova"].startswith(ACCEPTED_BY):
                add("ERROR", sid, f"{iid}: sem proteção e sem quem aceitou — use `guard --none ... --accepted-by`")
        elif problem:
            add("ERROR", sid, f"{iid}: Destino {problem}")
        elif not item["Prova"]:
            add("ERROR", sid, f"{iid}: Destino sem prova")
        if item["Revisar em"] not in ("", "—") and not valid_date(item["Revisar em"]):
            add("ERROR", sid, f"{iid}: 'Revisar em' deve ser uma data YYYY-MM-DD ou —")
    policy = guardrail_settings(project)[0]["policy"]
    if pending:
        add("ERROR" if policy == "fail" and doc.status == "implemented" else "WARN", sid,
            f"{pending_text(pending)} — rode `guard {sid} ACH-NN`")
    if (not items and policy != "off" and doc.status in ("approved", "in-progress")
            and any(h["gate"] == "G4" and h["status"] == "FAIL" for h in gate_history(doc))):
        add("WARN", sid, f"G4 reprovado no histórico sem nenhum achado registrado — registre com `finding {sid}`")


def validate_epic(project: Project, doc: Doc, add):
    sid = doc.id
    kids = project.children(sid)
    if doc.list("touches") or doc.list("consumes_contract"):
        add("WARN", sid, "épico não executa código: mova touches/consumes_contract para as specs filhas")
    if doc.status in APPROVED_PLUS and not kids:
        add("ERROR", sid, f"épico aprovado sem specs filhas (nenhuma spec com parent: {sid})")
    decomposition = COMMENT_RE.sub("", doc.section("Decomposição") or "")
    # Only the first column lists children; other columns (e.g. "Depende de") may cite specs of other epics.
    listed = {ref for _, rows in parse_tables(decomposition) for row in rows if row
              for ref in SPEC_REF_RE.findall(row[0])}
    for kid in kids:
        if kid.id not in decomposition:
            add("WARN", sid, f"filha {kid.id} não aparece na seção Decomposição")
    for ref in sorted(set(SPEC_REF_RE.findall(decomposition))):
        if ref not in project.specs:
            add("WARN", sid, f"Decomposição cita {ref}, que ainda não existe")
        elif ref in listed and project.specs[ref].scalar("parent") != sid:
            add("WARN", sid, f"Decomposição lista {ref} como filha, mas ela não tem parent: {sid}")
    criteria = COMMENT_RE.sub("", doc.section("Critérios de Aceite") or "")
    level = "ERROR" if doc.status == "implemented" else "WARN"
    for line in (l for l in criteria.split("\n") if CHECKBOX_RE.match(l)):
        label = re.sub(r"^\s*[-*] \[.\]\s*", "", line)[:60]
        refs = TEST_TAG_RE.findall(line)
        if not refs:
            add(level, sid, f"critério de aceite sem teste que o prove (SPEC-NNNN:E2E-xx): '{label}'")
        for spec_ref, tid in refs:
            child = project.specs.get(spec_ref)
            if child is None:
                add(level, sid, f"critério cita {spec_ref}:{tid}, mas {spec_ref} não existe")
            elif tid not in plan_test_ids(child):
                add(level, sid, f"critério cita {spec_ref}:{tid}, que não está no plano de testes de {spec_ref}")
    open_kids = [k.id for k in kids if k.status not in DONE]
    if doc.status == "implemented":
        if open_kids:
            add("ERROR", sid, f"épico implemented com filhas abertas: {', '.join(open_kids)}")
        if UNCHECKED_RE.search(criteria):
            add("ERROR", sid, "critérios de aceite do épico não marcados")
        if not COMMENT_RE.sub("", doc.section("Relatório de Entrega") or "").strip():
            add("ERROR", sid, "Relatório de Entrega do épico vazio")
    elif kids and not open_kids and doc.status != "deprecated":
        add("WARN", sid, "todas as filhas concluídas — valide os critérios de aceite e feche o épico")
    if doc.status == "proposed":
        early = [k.id for k in kids if k.status in APPROVED_PLUS]
        if early:
            add("WARN", sid, f"filhas aprovadas antes do épico: {', '.join(early)}")


def validate_adr(project: Project, adr: Doc, add):
    aid = adr.id
    if not ADR_ID_RE.match(aid):
        add("ERROR", aid or adr.path.name, "id inválido (esperado ADR-NNNN)")
        return
    if adr.path.stem != aid and not adr.path.name.startswith(aid + "-"):
        add("ERROR", aid, f"nome do arquivo deve começar com '{aid}-'")
    if adr.status not in ADR_STATUSES:
        add("ERROR", aid, f"status inválido '{adr.status}' ({' | '.join(ADR_STATUSES)})")
    origin = adr.scalar("origin").lower()
    if origin and origin not in ADR_ORIGINS:
        add("ERROR", aid, f"origin inválido '{origin}' ({' | '.join(ADR_ORIGINS)})")
    if not PLACEHOLDER_RE.search(COMMENT_RE.sub("", adr.text)) and adr.status in ("proposed", "accepted"):
        validate_adr_content(adr, origin, add)
    if PLACEHOLDER_RE.search(COMMENT_RE.sub("", adr.text)):
        add("ERROR", aid, "marcadores {{...}} não preenchidos")
    if adr.status == "accepted" and not adr.scalar("enforced_by"):
        add("WARN", aid, "ADR aceito sem enforced_by — informe o teste de arquitetura que o garante (G3) ou 'N/A — motivo'")
    if adr.status == "superseded":
        by = adr.scalar("superseded_by")
        if not by:
            add("ERROR", aid, "superseded exige superseded_by")
        elif by not in project.adrs:
            add("ERROR", aid, f"superseded_by: {by} não existe")
    sup = adr.scalar("supersedes")
    if sup and sup not in project.adrs:
        add("ERROR", aid, f"supersedes: {sup} não existe")


def validate_adr_content(adr: Doc, origin: str, add):
    """Decision quality: options and sources for recommended decisions; risks recorded for user-chosen ones."""
    aid = adr.id
    options = COMMENT_RE.sub("", adr.section("Opções") or "")
    bullets = [l for l in options.split("\n") if re.match(r"^\s*[-*]\s+\S", l) and not re.match(r"^\s*[-*]\s+N/A", l, re.IGNORECASE)]
    sources = COMMENT_RE.sub("", (adr.section("Mais Informações") or "") + (adr.section("Fontes") or ""))
    consequences = COMMENT_RE.sub("", adr.section("Consequências") or adr.section("Resultado da Decisão") or "")
    if origin in ("", "decision"):
        if len(bullets) < 2:
            add("WARN", aid, "decisão recomendada com menos de 2 opções consideradas — compare alternativas reais "
                             "(ou use origin: user se a escolha veio do usuário, ou as-is se já existia)")
        if not re.search(r"https?://", sources) and not re.search(r"n[aã]o verificad", norm(sources)):
            add("WARN", aid, "sem fontes (links oficiais com data) nem declaração explícita de 'não verificado' em Mais Informações")
    elif origin == "user":
        if not re.search(r"ruim|risco|trade-?off|limita", norm(consequences)):
            add("WARN", aid, "escolha do usuário sem riscos registrados — respeite a escolha, mas registre riscos e custos em Consequências")


def find_cycles(project: Project):
    graph = {sid: [d for d in doc.list("depends_on") if d in project.specs] for sid, doc in project.specs.items()}
    color, stack, cycles = {}, [], []

    def visit(node):
        color[node] = 1
        stack.append(node)
        for nxt in graph[node]:
            if color.get(nxt) == 1:
                cycles.append(stack[stack.index(nxt):] + [nxt])
            elif nxt not in color:
                visit(nxt)
        stack.pop()
        color[node] = 2

    for node in sorted(graph):
        if node not in color:
            visit(node)
    return cycles


# ---------------------------------------------------------------- planning

def touches_overlap(a: Doc, b: Doc) -> bool:
    ta, tb = a.list("touches"), b.list("touches")
    if not ta or not tb:
        return True
    return any(patterns_overlap(x, y) for x in ta for y in tb)


def readiness(project: Project, doc: Doc):
    stops = "; ".join(impediment_label(i) for i in open_impediments(doc))
    if doc.status == "in-progress":
        if stops:
            return "stalled", f"🚧 parada por impedimento: {stops}"
        return "running", "🔄 em andamento"
    if doc.status == "proposed":
        return "blocked", "⏳ aguardando aprovação (H1)" + (f"; 🚧 impedimento: {stops}" if stops else "")
    blockers = [f"impedimento {stops}"] if stops else []
    for dep in doc.list("depends_on"):
        d = project.specs.get(dep)
        if d is None or d.status != "implemented":
            blockers.append(f"aguarda implementação de {dep}")
    for pid, ver, _ in contract_refs(doc):
        provider = project.specs.get(pid) if pid else None
        if provider is None:
            continue
        if provider.status not in APPROVED_PLUS:
            blockers.append(f"aguarda aprovação do contrato de {pid}")
        elif ver is None or ver < contract_version(provider):
            blockers.append(f"contrato de {pid} mudou (v{ver} → v{contract_version(provider)}): revisar spec")
    if not doc.list("touches"):
        blockers.append("touches vazio")
    if blockers:
        return "blocked", "⛔ " + "; ".join(blockers)
    return "ready", "✅ pronta"


def compute_waves(project: Project):
    specs = project.specs
    nodes = {sid for sid, d in specs.items() if d.status in OPEN and d.tier != "epic" and SPEC_ID_RE.match(sid)}
    deps = {sid: [d for d in specs[sid].list("depends_on") if d in nodes] for sid in nodes}
    indegree = {sid: len(deps[sid]) for sid in nodes}
    dependents = defaultdict(list)
    for sid, ds in deps.items():
        for d in ds:
            dependents[d].append(sid)
    heap = [(STATUS_RANK[specs[s].status], s) for s in nodes if indegree[s] == 0]
    heapq.heapify(heap)
    order = []
    while heap:
        _, sid = heapq.heappop(heap)
        order.append(sid)
        for t in dependents[sid]:
            indegree[t] -= 1
            if indegree[t] == 0:
                heapq.heappush(heap, (STATUS_RANK[specs[t].status], t))
    if len(order) < len(nodes):
        return None
    max_parallel = project.max_parallel()
    wave, members, notes = {}, defaultdict(list), defaultdict(list)
    for sid in order:
        w = 1 + max((wave[d] for d in deps[sid]), default=0)
        while True:
            clash = [o for o in members[w] if touches_overlap(specs[sid], specs[o])]
            if clash:
                reason = ("touches vazio, não roda em paralelo" if not specs[sid].list("touches")
                          else f"arquivos em comum com {', '.join(clash)}")
                notes[sid].append(f"saiu da onda {w}: {reason}")
                w += 1
                continue
            if max_parallel and len(members[w]) >= max_parallel:
                notes[sid].append(f"saiu da onda {w}: max_parallel={max_parallel}")
                w += 1
                continue
            break
        wave[sid] = w
        members[w].append(sid)
    return wave, dict(members), notes


def next_batch(project: Project, plan):
    wave = plan[0]
    specs = project.specs
    running = sorted(s for s in wave if specs[s].status == "in-progress")
    ready = sorted((s for s in wave if readiness(project, specs[s])[0] == "ready"), key=lambda s: (wave[s], s))
    max_parallel = project.max_parallel()
    batch, held = [], []
    for sid in ready:
        clash = [o for o in running + batch if touches_overlap(specs[sid], specs[o])]
        if clash:
            held.append((sid, f"arquivos em comum com {', '.join(clash)}"))
        elif max_parallel and len(running) + len(batch) >= max_parallel:
            held.append((sid, f"limite max_parallel={max_parallel}"))
        else:
            batch.append(sid)
    return running, batch, held


def require_plan(project: Project):
    plan = compute_waves(project)
    if plan is None:
        cycles = find_cycles(project)
        die("ciclo em depends_on impede o planejamento: " + "; ".join(" → ".join(c) for c in cycles), 1)
    return plan


# ---------------------------------------------------------------- commands

def cmd_validate(project: Project, ids, staged: bool = False, exclude_drafts: bool = False):
    only = None
    if staged:
        files = run_git(project.root, "diff", "--cached", "--name-only")[1].splitlines()
        ids = sorted({m.group(0) for f in files for m in [re.search(r"(SPEC|ADR)-\d{4,}", Path(f).name)]
                      if m and f.startswith(("docs/specs/", "docs/adr/"))})
        ids = [i for i in ids if not (i in project.specs and project.specs[i].status == "proposed")]
        if not ids:
            print("validate --staged: nenhuma spec/ADR não-rascunho no stage")
            return 0
    if exclude_drafts and not ids:
        drafts = {sid for sid, d in project.specs.items() if d.status == "proposed"}
        issues = [i for i in validate(project) if i[1] not in drafts]
        return report_issues(issues, f"projeto inteiro, exceto {len(drafts)} rascunho(s)")
    if ids:
        unknown = [i for i in ids if i not in project.specs and i not in project.adrs]
        if unknown:
            die(f"não encontrado(s): {', '.join(unknown)}")
        only = set(ids)
        for i in ids:
            if i in project.specs and project.specs[i].tier == "epic":
                only |= {k.id for k in project.children(i)}
    return report_issues(validate(project, only), ", ".join(sorted(only)) if only else "projeto inteiro")


def ci_annotate(level: str, message: str):
    """When running in GitHub Actions, surface findings as annotations on the PR (plain text elsewhere)."""
    if os.environ.get("GITHUB_ACTIONS") != "true" or level not in ("ERROR", "FAIL", "WARN"):
        return
    kind = "warning" if level == "WARN" else "error"
    text = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::{kind} title=SDD::{text}")


def report_issues(issues, scope: str) -> int:
    errors = [i for i in issues if i[0] == "ERROR"]
    warns = [i for i in issues if i[0] == "WARN"]
    for level, subject, msg in sorted(issues, key=lambda x: (x[1], x[0] != "ERROR")):
        print(f"{level:<5} {subject}: {msg}")
        ci_annotate(level, f"{subject}: {msg}")
    print(f"\nG0 [{scope}]: {'PASS' if not errors else 'FAIL'} — {len(errors)} erro(s), {len(warns)} aviso(s)")
    return 1 if errors else 0


def cmd_waves(project: Project):
    plan = require_plan(project)
    wave, members, notes = plan
    if not wave:
        print("Nenhuma spec aberta para planejar.")
        return 0
    specs = project.specs
    for w in sorted(members):
        print(f"\nOnda {w}")
        for sid in members[w]:
            d = specs[sid]
            print(f"  {sid}  {d.status:<11} {d.tier}/{d.scalar('size') or '?'}  {d.title}")
            print(f"             {readiness(project, d)[1]}")
            for note in notes.get(sid, []):
                print(f"             ↳ {note}")
    print()
    print_next(project, plan)
    return 0


def print_next(project: Project, plan, today=None):
    running, batch, held = next_batch(project, plan)
    specs = project.specs
    active = [s for s in running if readiness(project, specs[s])[0] == "running"]
    if active:
        print("Em andamento: " + ", ".join(active))
    for sid in running:
        state, label = readiness(project, specs[sid])
        if state == "stalled":
            print(f"Parada {sid}: {label}")
    for epic in sorted((d for d in specs.values() if d.tier == "epic" and d.status in OPEN), key=lambda d: d.id):
        for item in open_impediments(epic):
            print(f"Impedimento no épico {epic.id}: {impediment_label(item)} — {item['Descrição']}")
    if batch:
        print("Próximo lote (despachar em paralelo): " + ", ".join(batch))
        for sid in batch:
            d = specs[sid]
            print(f"  {sid}  {d.title}  → {', '.join(d.list('touches'))}")
    else:
        print("Nenhuma spec pronta para despachar agora.")
    for sid, why in held:
        print(f"  aguardando {sid}: {why}")
    blocked = [s for s in plan[0] if readiness(project, specs[s])[0] == "blocked"]
    for sid in sorted(blocked):
        print(f"  bloqueada {sid}: {readiness(project, specs[sid])[1]}")
    unclosed = unclosed_specs(project, today or dt.date.today())
    if unclosed:
        print("A fechar (G5 PASS, G7 pendente — Relatório de Entrega):")
        for sid, days in unclosed:
            print(f"  {sid} — G5 há {'?' if days is None else days} dia(s)")


def cmd_next(project: Project):
    print_next(project, require_plan(project))
    return 0


def mermaid_label(doc: Doc) -> str:
    title = doc.title.replace('"', "'")
    if len(title) > 40:
        title = title[:39] + "…"
    return f'{doc.id}<br/>{title}'


def build_index(project: Project) -> str:
    specs = project.specs
    plan = compute_waves(project)
    issues = validate(project)
    errors = sum(1 for i in issues if i[0] == "ERROR")
    warns = sum(1 for i in issues if i[0] == "WARN")
    out = [
        "# Índice de Specs",
        "",
        f"> Gerado por `spec_graph.py index` em {today()} — não edite manualmente.",
        "",
        "## Saúde",
        "",
        f"- Validação (G0): **{errors} erro(s), {warns} aviso(s)**" + (" — rode `spec_graph.py validate`" if issues else ""),
    ]
    counts = Counter(d.status for d in specs.values() if d.tier != "epic")
    out.append("- Specs: " + (", ".join(f"{s} {counts[s]}" for s in STATUSES if counts[s]) or "nenhuma"))
    all_imps = [(d, i) for d in sorted(specs.values(), key=lambda d: d.id) for i in impediments(d)]
    open_imps = [(d, i) for d, i in all_imps if not i["Fechado em"]]
    out.append(f"- Impedimentos: **{len(open_imps)} aberto(s)**, {len(all_imps) - len(open_imps)} resolvido(s)")
    out.append("")
    if open_imps:
        out += ["## Impedimentos Abertos", "",
                "| Spec | ID | Tipo | Fase/Gate | Responsável | Aberto em | Idade | Descrição |",
                "|---|---|---|---|---|---|---|---|"]
        for d, i in open_imps:
            out.append(f"| {d.id} | {i['ID']} | {normalize_imp_type(i['Tipo']) or md_cell(i['Tipo'])} | {md_cell(i['Fase/Gate'])} "
                       f"| {md_cell(i['Responsável'])} | {i['Aberto em']} | {age_days(i['Aberto em'])} | {md_cell(i['Descrição'])} |")
        out.append("")

    coverage = pillar_coverage(project)
    if coverage:
        out += ["## Cobertura de Pilares", "", f"Perfil: **{pillar_settings(project)[0]}**", "",
                "| Pilar | Situação | Detalhe |", "|---|---|---|"]
        out += [f"| {md_cell(title)} | {state} | {md_cell(detail)} |" for _, title, state, detail in coverage]
        out.append("")
    journeys, _ = journey_coverage(project)
    if journeys:
        out += ["## Jornadas Críticas", "", "| Jornada | Situação | Specs |", "|---|---|---|"]
        out += [f"| {md_cell(title)} | {state} | {', '.join(sids) or '—'} |" for _, title, state, sids in journeys]
        out.append("")
    out += ["## Plano de Execução", ""]
    if plan is None:
        out.append("⛔ Ciclo em `depends_on` — planejamento impossível até ser resolvido.")
    elif not plan[0]:
        out.append("Nenhuma spec aberta.")
    else:
        _wave, members, notes = plan
        running, batch, _held = next_batch(project, plan)
        stalled = [s for s in running if readiness(project, specs[s])[0] == "stalled"]
        out.append(f"**Em andamento:** {', '.join(s for s in running if s not in stalled) or '—'}  ")
        out.append(f"**Paradas por impedimento:** {', '.join(stalled) or '—'}  ")
        out.append(f"**Próximo lote:** {', '.join(batch) or '—'}")
        out += ["", "| Onda | Spec | Título | Tier/Tam. | Status | Prontidão | Observação |", "|---|---|---|---|---|---|---|"]
        for w in sorted(members):
            for sid in members[w]:
                d = specs[sid]
                note = "; ".join(notes.get(sid, [])) or ""
                out.append(f"| {w} | {sid} | {md_cell(d.title)} | {d.tier}/{d.scalar('size') or '?'} | {d.status} "
                           f"| {md_cell(readiness(project, d)[1])} | {md_cell(note)} |")
    out.append("")

    epics = sorted((d for d in specs.values() if d.tier == "epic"), key=lambda d: d.id)
    if epics:
        out += ["## Épicos", "", "| Épico | Título | Status | Progresso |", "|---|---|---|---|"]
        for e in epics:
            kids = project.children(e.id)
            done = sum(1 for k in kids if k.status == "implemented")
            active = [k for k in kids if k.status != "deprecated"]
            out.append(f"| {e.id} | {md_cell(e.title)} | {e.status} | {done}/{len(active)} implementadas |")
        out.append("")

    open_ids = {sid for sid, d in specs.items() if d.status in OPEN and d.tier != "epic"}
    referenced = set()
    for sid in open_ids:
        referenced |= set(specs[sid].list("depends_on"))
        referenced |= {pid for pid, _, _ in contract_refs(specs[sid]) if pid}
    graph_ids = sorted(i for i in open_ids | referenced if i in specs and specs[i].tier != "epic")
    if graph_ids:
        out += ["## Grafo de Dependências", "",
                "Seta contínua: depende da implementação. Seta tracejada: consome contrato.", "", "```mermaid", "flowchart LR"]
        grouped = defaultdict(list)
        for sid in graph_ids:
            grouped[specs[sid].scalar("parent")].append(sid)
        node = lambda sid: "S" + sid.split("-")[1]
        klass = lambda sid: specs[sid].status.replace("-", "")
        for parent in sorted(grouped):
            indent = "  "
            if parent and parent in specs:
                out.append(f'  subgraph E{parent.split("-")[1]}["{parent} · {specs[parent].title.replace(chr(34), chr(39))}"]')
                indent = "    "
            for sid in grouped[parent]:
                out.append(f'{indent}{node(sid)}["{mermaid_label(specs[sid])}"]:::{klass(sid)}')
            if parent and parent in specs:
                out.append("  end")
        for sid in graph_ids:
            d = specs[sid]
            for dep in d.list("depends_on"):
                if dep in graph_ids:
                    out.append(f"  {node(dep)} --> {node(sid)}")
            for pid, ver, _ in contract_refs(d):
                if pid in graph_ids:
                    out.append(f"  {node(pid)} -. contrato v{ver or '?'} .-> {node(sid)}")
        out += [
            "  classDef proposed fill:#fef3c7,stroke:#d97706,color:#111",
            "  classDef approved fill:#dbeafe,stroke:#2563eb,color:#111",
            "  classDef inprogress fill:#ede9fe,stroke:#7c3aed,color:#111",
            "  classDef implemented fill:#dcfce7,stroke:#16a34a,color:#111",
            "  classDef deprecated fill:#f3f4f6,stroke:#9ca3af,color:#6b7280",
            "```", "",
        ]

    out += ["## Todas as Specs", "",
            "| ID | Título | Tier | Tipo | Status | Criada | Épico | Depende de | Consome contrato |",
            "|---|---|---|---|---|---|---|---|---|"]
    for sid in sorted(specs):
        d = specs[sid]
        out.append(f"| [{sid}]({d.path.name}) | {md_cell(d.title)} | {d.tier} | {d.type or '—'} | {d.status} | {d.scalar('created')} "
                   f"| {d.scalar('parent') or '—'} | {', '.join(d.list('depends_on')) or '—'} "
                   f"| {', '.join(d.list('consumes_contract')) or '—'} |")
    out.append("")

    if project.adrs:
        out += ["## ADRs", "", "| ID | Título | Status | Garantido por (G3) |", "|---|---|---|---|"]
        for aid in sorted(project.adrs):
            a = project.adrs[aid]
            out.append(f"| [{aid}](../adr/{a.path.name}) | {md_cell(a.title)} | {a.status} | {md_cell(a.scalar('enforced_by') or '—')} |")
        out.append("")
    return "\n".join(out)


def cmd_index(project: Project, stdout: bool):
    text = build_index(project)
    if stdout:
        print(text)
        return 0
    settings, problems = release_settings(project)
    if problems:
        die(f"sdd-config: {problems[0]}")
    if settings["index_policy"] == "release":
        print("index_policy: release — o INDEX.md só muda no comando `release`; `index --stdout` mostra o atual")
        return 0
    project.specs_dir.mkdir(parents=True, exist_ok=True)
    dest = project.specs_dir / "INDEX.md"
    dest.write_text(text, encoding="utf-8")
    print(f"escrito: {project.rel(dest)}")
    return 0


GIT_PATHS = {"encoding": "utf-8", "errors": "surrogateescape"}  # caminho fora do UTF-8 volta igual para o sistema


def run_git(root: Path, *args, input=None, env=None, encoding=None, errors=None):
    """env: variáveis somadas ao ambiente atual (ex.: GIT_OPTIONAL_LOCKS=0 nas leituras do retro).
    encoding: codificação da saída (padrão: a da máquina); errors: o que fazer com bytes fora dela (padrão: exceção)."""
    full_env = dict(os.environ, **env) if env else None
    result = subprocess.run(["git", *args], check=False, cwd=root, capture_output=True, text=True, input=input,
                            env=full_env, encoding=encoding, errors=errors)
    return result.returncode, result.stdout, result.stderr


TEST_TARGET_RE = re.compile(r"(?:→|->)\s*`?(\S+?)::(\S+?)`?\s*$")
LEDGER_SECTION = "Commits"


def role_by_files(files, test_paths) -> str:
    """Modo privado: papel do commit pelos arquivos — red (só test_paths) ou green (algum arquivo fora)."""
    return "red" if files and all(matches_any(f, test_paths) for f in files) else "green"


def parse_test_target(line: str):
    """Linha do plano com `→ caminho::nome` (ou `->`): (caminho, nome), ou None sem mapeamento."""
    m = TEST_TARGET_RE.search(line.strip())
    return (m.group(1), m.group(2)) if m else None


def plan_test_targets(doc: Doc) -> dict:
    """ID do teste → (caminho, nome), para as linhas do plano que apontam `→ caminho::nome`."""
    targets = {}
    for line in COMMENT_RE.sub("", doc.section("Plano de Testes") or "").splitlines():
        ids = TEST_ID_RE.findall(line)
        target = parse_test_target(line)
        if ids and target:
            targets.setdefault(ids[0], target)
    return targets


def patch_id(root: Path, diff: str) -> str:
    out = run_git(root, "patch-id", "--stable", input=diff)[1].split()
    return out[0] if out else ""


def spec_commits(project: Project, spec_id: str, root: Path, base: str):
    """Commits da spec em merge-base..HEAD: por mensagem (modo completo) ou pela branch inteira (modo privado)."""
    code, merge_base, err = run_git(root, "merge-base", base, "HEAD")
    if code != 0:
        die(f"não foi possível achar merge-base com '{base}': {err.strip()}")
    merge_base = merge_base.strip()
    _, log, _ = run_git(root, "log", "--reverse", "--no-merges", "--format=%H%x1f%s%x1f%b%x1e", f"{merge_base}..HEAD")
    test_paths = project.cfg_list("test_paths", DEFAULT_TEST_PATHS)
    commits = []
    for chunk in log.split("\x1e"):
        if not chunk.strip():
            continue
        parts = chunk.strip("\n").split("\x1f")
        sha, subject = parts[0].strip(), parts[1] if len(parts) > 1 else ""
        body = parts[2] if len(parts) > 2 else ""
        files = diff_files(root, "--no-commit-id", "--root", sha)
        if files is None:
            die(f"não foi possível ler os arquivos do commit {sha[:7]}")
        if "scaffold" in subject.lower() and (project.private or subject.lower().startswith("chore")):
            kind = "scaffold"
        elif project.private:
            kind = role_by_files(files, test_paths)
        else:
            m = CONVENTIONAL_RE.match(subject)
            ctype = m.group(1).lower() if m else ""
            kind = "red" if ctype in RED_TYPES else "green" if ctype in GREEN_TYPES else "other"
        commits.append({"sha": sha, "subject": subject, "body": body, "kind": kind, "files": files})
    if project.private:
        return merge_base, commits, commits
    return merge_base, commits, [c for c in commits if spec_id in commit_spec_refs(c["subject"], c["body"])]


REFS_TRAILER_RE = re.compile(r"^Refs:\s*(.+)$", re.MULTILINE | re.IGNORECASE)


def commit_spec_refs(subject: str, body: str) -> set:
    """Specs a que o commit pertence. Com rodapé `Refs:`, só ele conta (o corpo pode citar outras specs como
    contexto, ex.: "consome SPEC-0005@2"); sem rodapé, vale qualquer menção no assunto ou no corpo."""
    from_trailer = set(SPEC_REF_RE.findall("\n".join(REFS_TRAILER_RE.findall(body))))
    if from_trailer:  # um `Refs: #12` sem spec não esconde o commit: cai na regra das menções
        return from_trailer
    return set(SPEC_REF_RE.findall(subject + "\n" + body))


def write_commit_ledger(project: Project, doc: Doc, root: Path):
    """Modo privado: grava na spec (spec_root) os commits da branch com papel, SHA, patch-id e arquivos."""
    merge_base, _, mine = spec_commits(project, doc.id, root, project.cfg("base_branch", "main"))
    if not mine:
        return
    rows = []
    for c in mine:
        pid = patch_id(root, run_git(root, "show", "--format=", c["sha"])[1])
        rows.append(f"| {c['kind']} | {c['sha']} | {pid} | {md_cell(', '.join(c['files']))} |")
    head = run_git(root, "rev-parse", "HEAD")[1].strip()
    rows.append(f"| branch | {head} | {patch_id(root, run_git(root, 'diff', merge_base, 'HEAD')[1])} | — |")
    block = [f"## {LEDGER_SECTION}",
             "<!-- Modo privado: gravado pelo gate --run. Liga a spec aos commits da branch sem marcas no repositório. -->",
             "| Papel | SHA | patch-id | Arquivos |", "|---|---|---|---|", *rows, ""]
    lines = doc.path.read_text(encoding="utf-8").split("\n")
    bounds = section_bounds(lines, LEDGER_SECTION)
    if bounds:
        lines[bounds[0]:bounds[1]] = block
    else:
        lines = lines + ([""] if lines and lines[-1].strip() else []) + block
    doc.path.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")


def ledger_rows(doc_path: Path):
    lines = doc_path.read_text(encoding="utf-8").split("\n")
    bounds = section_bounds(lines, LEDGER_SECTION)
    rows = []
    for line in lines[bounds[0] + 1:bounds[1]] if bounds else []:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[0] in ("red", "green", "scaffold", "branch"):
            rows.append({"role": cells[0], "sha": cells[1], "pid": cells[2]})
    return rows


def find_spec_merge(project: Project, doc: Doc, root: Path):
    """Modo privado: onde a spec entrou na base — merge commit, squash (patch-id da branch) ou rebase (patch-ids)."""
    rows = ledger_rows(doc.path)
    if not rows:
        return False, "registro de commits vazio — rode o gate G1 ou G2 na branch da spec antes"
    base = project.cfg("base_branch", "main")
    branch = next((r for r in rows if r["role"] == "branch"), None)
    commits = [r for r in rows if r["role"] != "branch"]
    head = branch["sha"] if branch else commits[-1]["sha"]
    if run_git(root, "merge-base", "--is-ancestor", head, base)[0] == 0:
        for merge in run_git(root, "rev-list", "--first-parent", "--merges", base)[1].split():
            if (run_git(root, "merge-base", "--is-ancestor", head, merge)[0] == 0
                    and run_git(root, "merge-base", "--is-ancestor", head, f"{merge}^1")[0] != 0):
                return True, f"merge {merge[:7]}"
        return True, f"merge (fast-forward) {head[:7]}"
    pids = {}
    for sha in run_git(root, "rev-list", "--first-parent", "--no-merges", "-n", "200", base)[1].split():
        pids.setdefault(patch_id(root, run_git(root, "show", "--format=", sha)[1]), sha)
    if branch and branch["pid"] in pids:
        return True, f"squash {pids[branch['pid']][:7]}"
    found = [pids.get(r["pid"]) for r in commits]
    if found and all(found):
        return True, f"rebase {found[0][:7]}..{found[-1][:7]}"
    return False, f"merge da spec não encontrado em {base}"


def verify_spec(project: Project, spec_id: str, base, git_root=None):
    doc = project.specs.get(spec_id)
    if doc is None:
        die(f"{spec_id} não encontrada")
    if doc.tier == "epic":
        die("verify roda por spec executável (lite/full), não por épico")
    root = Path(git_root) if git_root else project.root
    if run_git(root, "rev-parse", "--is-inside-work-tree")[0] != 0:
        die("não é um repositório git")
    base = base or project.cfg("base_branch", "main")
    merge_base, commits, mine = spec_commits(project, spec_id, root, base)
    test_paths = project.cfg_list("test_paths", DEFAULT_TEST_PATHS)
    exempt = project.scope_exempt()
    untraced = [] if project.private else [c for c in commits if not SPEC_REF_RE.search(c["subject"] + "\n" + c["body"])]
    short = lambda c: f"{c['sha'][:7]} {c['subject'][:72]}"
    is_test = lambda f: matches_any(f, test_paths)
    is_exempt = lambda f: matches_any(f, exempt)
    results = []

    reds = [i for i, c in enumerate(mine) if c["kind"] == "red"]
    greens = [i for i, c in enumerate(mine) if c["kind"] == "green"]
    if not mine:
        results.append(("FAIL", "G1", f"nenhum commit da spec em {base}..HEAD" if project.private
                        else f"nenhum commit referencia {spec_id} em {base}..HEAD"))
    elif not reds:
        results.append(("FAIL", "G1", "nenhum commit só de testes — a fase Red não foi registrada" if project.private
                        else "nenhum commit test(...) — a fase Red não foi registrada"))
    else:
        early = [mine[i] for i in greens if i < reds[0]]
        if early:
            results.append(("FAIL", "G1", "implementação antes dos testes: " + "; ".join(short(c) for c in early)))
        else:
            results.append(("PASS", "G1", f"Red antes do Green — primeiro red: {short(mine[reds[0]])}"))
        bad = sorted({f for i in reds for f in mine[i]["files"] if not is_test(f) and not is_exempt(f)})
        if bad:
            results.append(("FAIL", "G1", "commits test(...) alteram arquivos fora de test_paths: " + ", ".join(bad)
                            + " — scaffolding de contrato vai em commit chore(...): scaffold"))
        else:
            results.append(("PASS", "G1", "commits red só alteram testes"))

    plan_ids = plan_test_ids(doc)
    if not plan_ids:
        results.append(("FAIL", "G1", "plano de testes sem IDs"))
    elif project.private:
        targets, missing = plan_test_targets(doc), []
        for tid in plan_ids:
            target = targets.get(tid)
            if target is None:
                missing.append(f"{tid} (sem → caminho::nome no plano)")
                continue
            code, content, _ = run_git(root, "show", f"HEAD:{target[0]}")
            if code != 0 or target[1] not in content:
                missing.append(f"{tid} ({target[0]}::{target[1]})")
        if missing:
            results.append(("FAIL", "G1", "teste do plano sem caminho::nome no HEAD: " + ", ".join(missing)))
        else:
            results.append(("PASS", "G1", f"rastreabilidade: {len(plan_ids)}/{len(plan_ids)} testes do plano no código ({', '.join(plan_ids)})"))
    else:
        missing, outside = [], []
        for tid in plan_ids:
            tag = f"{spec_id}:{tid}"
            out = run_git(root, "grep", "-l", "-F", "-e", tag, "--", ".", ":(exclude)docs/specs")[1]
            found = [line for line in out.splitlines() if line.strip()]
            if not found:
                missing.append(tag)
            elif not any(is_test(f) for f in found):
                outside.append(tag)
        if missing:
            results.append(("FAIL", "G1", "testes do plano sem tag no código versionado: " + ", ".join(missing)))
        else:
            results.append(("PASS", "G1", f"rastreabilidade: {len(plan_ids)}/{len(plan_ids)} testes do plano no código ({', '.join(plan_ids)})"))
        if outside:
            results.append(("WARN", "G1", "tags encontradas só fora de test_paths: " + ", ".join(outside)))

    touches = doc.list("touches")
    changed = sorted({f for c in mine for f in c["files"]})
    out_of_scope = [f for f in changed if not is_exempt(f) and not matches_any(f, touches)]
    if not touches:
        results.append(("FAIL", "G4", "touches vazio — escopo não verificável"))
    elif out_of_scope:
        results.append(("FAIL", "G4", "arquivos alterados fora de touches: " + ", ".join(out_of_scope)))
    else:
        results.append(("PASS", "G4", f"escopo: {len(changed)} arquivo(s) dentro de touches"))

    results += security_path_results(project, doc, [f for f in changed if not is_exempt(f)])

    if reds:
        edited = sorted({f"{f} ({c['sha'][:7]})" for i, c in enumerate(mine)
                         if i > reds[0] and c["kind"] != "red" for f in c["files"] if is_test(f)})
        if edited:
            results.append(("WARN", "G4", "testes alterados fora de commits red (reviewer deve justificar): " + ", ".join(edited)))
    manifests = project.cfg_list("dependency_manifests", DEFAULT_MANIFESTS)
    changed_manifests = [f for f in changed if matches_any(f, manifests)]
    if changed_manifests:
        if doc.type in ("migration", "foundation") or doc.list("adrs"):
            results.append(("INFO", "G4", "manifestos de dependência alterados — reviewer confirma que estão cobertos pelos ADRs: "
                            + ", ".join(changed_manifests)))
        else:
            results.append(("WARN", "G4", "manifestos de dependência alterados sem ADR na spec — lib/framework nova em projeto "
                            "existente exige ADR aprovado ou type migration; bump de versão precisa de justificativa: "
                            + ", ".join(changed_manifests)))
    scaffolds = [c for c in mine if c["kind"] == "scaffold"]
    if scaffolds:
        results.append(("INFO", "G4", "reviewer confirma que scaffold não tem lógica: " + "; ".join(short(c) for c in scaffolds)))
    if untraced:
        results.append(("WARN", "G4", f"{len(untraced)} commit(s) sem referência a spec: " + "; ".join(short(c) for c in untraced[:5])))
    if run_git(root, "status", "--porcelain")[1].strip():
        results.append(("WARN", "--", "há alterações não commitadas — não entram na verificação"))

    return f"verify {spec_id} — base {base} @ {merge_base[:7]}, {len(mine)} commit(s) da spec", results


def print_results(header: str, results) -> int:
    print(header + "\n")
    for level, gate, msg in results:
        print(f"[{gate}] {level:<4}  {msg}")
        ci_annotate(level, f"[{gate}] {msg}")
    fails = sum(1 for r in results if r[0] == "FAIL")
    warns = sum(1 for r in results if r[0] == "WARN")
    print(f"\nResultado: {'FAIL' if fails else 'PASS'} — {fails} falha(s), {warns} aviso(s)")
    return 1 if fails else 0


def cmd_verify(project: Project, spec_id: str, base):
    return print_results(*verify_spec(project, spec_id, base))


def cmd_impacted(project: Project, spec_id: str):
    doc = project.specs.get(spec_id)
    if doc is None:
        die(f"{spec_id} não encontrada")
    specs = project.specs
    current = contract_version(doc)
    print(f"{spec_id} — {doc.title} (contrato v{current})\n")
    consumers = project.consumers(spec_id)
    print("Consomem o contrato:")
    for d, ver in consumers:
        state = "em dia" if ver == current else f"DESATUALIZADO (pin @{ver})"
        print(f"  {d.id}  [{d.status}]  {d.title} — {state}")
    if not consumers:
        print("  —")
    direct = [d for d in sorted(specs.values(), key=lambda d: d.id) if spec_id in d.list("depends_on")]
    print("Dependem da implementação:")
    for d in direct:
        print(f"  {d.id}  [{d.status}]  {d.title}")
    if not direct:
        print("  —")
    reverse = defaultdict(set)
    for d in specs.values():
        for dep in d.list("depends_on"):
            reverse[dep].add(d.id)
    seen = {spec_id} | {d.id for d, _ in consumers} | {d.id for d in direct}
    queue = deque(sorted(seen - {spec_id}))
    transitive = []
    while queue:
        cur = queue.popleft()
        for nxt in sorted(reverse[cur]):
            if nxt not in seen:
                seen.add(nxt)
                transitive.append(nxt)
                queue.append(nxt)
    print("Impacto transitivo:")
    for sid in transitive:
        print(f"  {sid}  [{specs[sid].status}]  {specs[sid].title}")
    if not transitive:
        print("  —")
    return 0


def changelog_entries(docs) -> dict:
    """{categoria do Keep a Changelog: linhas}, na ordem das categorias e das specs."""
    groups = defaultdict(list)
    for d in docs:
        groups[CHANGELOG_BY_TYPE.get(d.type, "Changed")].append(f"- {d.title} ({d.id})")
    return {category: groups[category] for category in CHANGELOG_CATEGORIES if groups[category]}


def print_changelog(entries: dict):
    for category, lines in entries.items():
        print(f"### {category}\n" + "\n".join(lines) + "\n")


def cmd_report(project: Project, spec_id: str, changelog: bool = False):
    doc = project.specs.get(spec_id)
    if doc is None:
        die(f"{spec_id} não encontrada")
    if changelog:
        docs = project.children(spec_id) if doc.tier == "epic" else [doc]
        print_changelog(changelog_entries(d for d in docs if d.status != "deprecated"))
        return 0
    meta = [f"**Tipo:** {doc.type or '?'}", f"**Tier:** {doc.tier}", f"**Status:** {doc.status}"]
    if doc.scalar("parent"):
        meta.append(f"**Épico:** {doc.scalar('parent')}")
    out = [f"## {doc.id} — {doc.title}", "", " · ".join(meta), ""]
    delivery = COMMENT_RE.sub("", doc.section("Relatório de Entrega") or "").strip()
    out += [delivery or "_Relatório de Entrega ainda não preenchido._", ""]
    if doc.tier == "epic":
        out += ["### Specs do épico", "", "| Spec | Título | Tipo | Status |", "|---|---|---|---|"]
        for kid in project.children(spec_id):
            out.append(f"| {kid.id} | {md_cell(kid.title)} | {kid.type} | {kid.status} |")
        out.append("")
    else:
        gates = COMMENT_RE.sub("", doc.section("Registro de Gates") or "").strip()
        if gates:
            out += ["### Registro de Gates", "", gates, ""]
    if impediments(doc):
        out += ["### Impedimentos", "", COMMENT_RE.sub("", doc.section("Registro de Impedimentos") or "").strip(), ""]
    out.append(f"Spec completa: `{project.rel(doc.path)}`")
    print("\n".join(out))
    return 0


# ---------------------------------------------------------------- gate (evidence generated by the tool)

GATE_COMMANDS = {
    "G2": ("build", "test", "lint", "coverage"),
    "G3": ("arch_test",),
    "G5": ("build", "test", "test_property", "test_integration", "test_e2e", "arch_test", "security_scan"),
    "G6": ("smoke_test",),
}
RUNNABLE_GATES = {"G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7"}
HUMAN_GATES = {"H2"}
GATE_PILLAR = {"G3": "arquitetura", "G6": "entrega"}
MANUAL_PREFIX = "MANUAL:"


def run_shell(command: str, cwd: Path, own_group=False, env=None, show=False, probe=None, started=None):
    """(exit, última linha da saída). own_group: o comando roda num grupo próprio, para uma interrupção encerrar também
    os filhos dele. env: variáveis somadas ao ambiente atual. show: imprime a saída inteira.
    probe: conferência curta, com o prazo em segundos. Roda em grupo próprio, sem entrada e sem stderr, e devolve o que diz o
    read_probe. started: função que recebe o número do grupo assim que ele começa."""
    full_env, own_group = dict(os.environ, **env) if env else None, own_group or probe is not None
    with subprocess.Popen(command, shell=True, cwd=cwd, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE if probe is None else subprocess.DEVNULL,
                          stdin=None if probe is None else subprocess.DEVNULL,
                          encoding="utf-8", errors="replace", start_new_session=own_group, env=full_env) as process:
        try:
            if started:
                started(process.pid)
            if probe is not None:
                return read_probe(process, probe)
            out, err = process.communicate(timeout=1800)
        except subprocess.TimeoutExpired as expired:
            stop_process(process, own_group)
            if show:
                for text, stream in ((expired.stdout, sys.stdout), (expired.stderr, sys.stderr)):
                    print((text or b"").decode("utf-8", "replace"), end="", file=stream)
            return 124, "timeout (30 min)"
        except BaseException:  # inclusive SystemExit (exit_on_signals) e Ctrl-C
            stop_process(process, own_group)
            raise
    if show:
        print(out, end="")
        print(err, end="", file=sys.stderr)
    lines = [l.strip() for l in (out + "\n" + err).splitlines() if l.strip()]
    summary = next((l for l in reversed(lines) if not l.startswith("---")), "")
    return process.returncode, summary[:90]


PROBE_LIMIT = 64 * 1024  # bytes do stdout


def read_probe(process, seconds: float):
    """(exit, stdout) do processo principal, sem esperar o filho que segura a saída; (None, motivo) se passou do prazo ou de
    PROBE_LIMIT. Nada do grupo sobra."""
    data, fd = bytearray(), os.dup(process.stdout.fileno())  # cópia só da leitura: ela pode acabar depois do Popen

    def read():
        with suppress(OSError), os.fdopen(fd, "rb", buffering=0) as pipe:
            while len(data) <= PROBE_LIMIT:
                chunk = pipe.read(PROBE_LIMIT + 1 - len(data))
                if not chunk:
                    break
                data.extend(chunk)

    reader, end = threading.Thread(target=read, daemon=True), time.monotonic() + seconds
    reader.start()
    while process.poll() is None and len(data) <= PROBE_LIMIT and time.monotonic() < end:
        time.sleep(0.02)
    code = process.poll()
    stop_process(process, True, PROBE_GRACE_SECONDS)
    reader.join(PROBE_GRACE_SECONDS)  # sem o grupo a saída fecha; só um filho que saiu dele ainda a seguraria
    if len(data) > PROBE_LIMIT:
        return None, f"escreveu mais de {PROBE_LIMIT // 1024} KB"
    return (None, f"passou de {seconds} s") if code is None else (code, bytes(data).decode("utf-8", "replace"))


def plan_scans(project: Project, gate: str, env):
    """(comandos das camadas que rodam no gate, na ordem do contrato; trechos da evidência sobre as que não rodam)."""
    scans = security_settings(project)[0]["scans"]
    if not scans:
        uncovered = gate == "G5" and not project.cfg("security_scan")
        return {}, [f"{SCAN_MISSING} (security.scans e security_scan vazios)"] if uncovered else []
    commands, missing, waived, notes = {}, [], [], []
    for layer in SCAN_LAYERS.get(gate, ()):
        command = scans.get(layer, "").strip()
        reason = scan_waiver(command)
        if not command:
            missing.append(layer)
        elif reason is not None:
            waived.append(f"{layer} ({reason})")
        elif layer == "dynamic" and norm((env or "").strip()) in PRODUCTION_ENVS:
            notes.append(f"{layer} não roda em produção (--env {env})")
        else:
            commands[layer] = command
    if missing:
        notes.append(f"{SCAN_MISSING}: {', '.join(missing)}")
    if waived:
        notes.append(f"dispensada: {', '.join(waived)}")
    return commands, notes


def scan_text(layer: str, code: int, summary: str) -> str:
    """Único ponto que monta o texto de uma camada que rodou: vai para a evidência, o histórico e a saída do gate.
    `secrets` leva só o código: a saída dela pode ter o próprio segredo, passe ou falhe."""
    return f"{layer} exit {code}" + ("" if layer == "secrets" else f" ({summary})")


STOP_GRACE_SECONDS = 5
PROBE_GRACE_SECONDS = 1


def stop_process(process, own_group: bool, grace=STOP_GRACE_SECONDS):
    """Encerra o comando. Com grupo próprio, pede a todos os processos dele que saiam e, depois do prazo, força."""
    if own_group and hasattr(os, "killpg"):
        try:
            os.killpg(process.pid, signal.SIGTERM)
            end = time.monotonic() + grace
            while time.monotonic() < end:
                process.poll()  # recolhe o shell: sem isso o grupo nunca fica vazio
                os.killpg(process.pid, 0)
                time.sleep(0.05)
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass  # o grupo já terminou
    else:
        process.kill()
    process.wait()


@contextmanager
def exit_on_signals():
    """Enquanto o bloco roda, SIGTERM e SIGHUP viram SystemExit, e os `finally` limpam o que foi criado. Sinal que não
    existe no sistema ou que a pessoa mandou ignorar (nohup) fica como está."""
    handled = []

    def leave(number, _frame):
        for sig in handled:
            signal.signal(sig, signal.SIG_IGN)  # um segundo sinal não interrompe a limpeza
        raise SystemExit(128 + number)

    try:
        for sig in (getattr(signal, name, None) for name in ("SIGTERM", "SIGHUP")):
            if sig is None or signal.getsignal(sig) != signal.SIG_DFL:
                continue
            try:
                signal.signal(sig, leave)
            except ValueError:  # fora da thread principal não há como tratar sinais
                continue
            handled.append(sig)
        yield
    finally:
        for sig in handled:
            signal.signal(sig, signal.SIG_DFL)


@contextmanager
def hold_signals():
    """Segura SIGINT, SIGTERM e SIGHUP até o fim do bloco, aqui e nos processos que ele abrir: a limpeza termina e só
    depois o sinal vale. Sem efeito em sistema sem máscara de sinais."""
    if not hasattr(signal, "pthread_sigmask"):
        yield
        return
    before = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGTERM, signal.SIGHUP})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)


# Gates que aceitam a seleção de suítes; o G5 e o CI rodam sempre a suíte completa.
SUITE_GATES = ("G1", "G2")


def affected_gates(project: Project) -> list:
    """Gates com seleção de suítes. Lista vazia desliga (o cfg_list trocaria pelo padrão); sem valor = padrão."""
    value = project.config.get("affected_gates")
    if isinstance(value, list):
        return value
    return [value.strip()] if isinstance(value, str) and value.strip() else list(SUITE_GATES)


def suite_paths(suite) -> list:
    """Padrões de caminho de uma suíte de `test_suites`; [] quando faltam ou não são texto."""
    paths = suite.get("paths") if isinstance(suite, dict) else None
    paths = paths if isinstance(paths, list) else [paths]
    return [p.strip() for p in paths if isinstance(p, str) and p.strip()]


FLOW_ITEM = r"""(?:"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s,"'](?:[^,"']*[^\s,"'])?)"""
FLOW_LIST_RE = re.compile(rf"\s*(?:{FLOW_ITEM}\s*(?:,\s*{FLOW_ITEM}\s*)*,?\s*)?")
QUOTED_VALUE_RE = re.compile(r"""(?:"(?:[^"\\]|\\.)*"|'(?:[^']|'')*')\s*(?:#.*)?""")
YAML_EXTRA_RE = re.compile(r"[&|>]|\*[\w-]+(?:\s+#.*)?$")  # âncora, bloco de texto, apelido


def text_problem(value: str) -> str:
    """Por que o leitor de YAML perderia parte de um texto; "" = lido inteiro."""
    if not value or value.startswith("#"):
        return ""
    if value[0] in "\"'":
        if not QUOTED_VALUE_RE.fullmatch(value):
            return "aspas não fechadas ou texto depois delas"
    elif YAML_EXTRA_RE.match(value):
        return "âncora, apelido e bloco de texto não são aceitos (texto literal vai entre aspas)"
    return ""


def flow_list_problem(value: str) -> str:
    """Por que o leitor de YAML perderia parte de uma lista numa linha só, `[a, b]`; "" = lida inteira."""
    parsed = parse_scalar(value)
    if not isinstance(parsed, list):
        return "lista não fechada na mesma linha (em várias linhas, use um `- item` por linha)"
    inner = re.split(r"\s+#", value, maxsplit=1)[0].strip()[1:-1]
    whole = [parse_scalar(i) for i in re.findall(FLOW_ITEM, inner)] if FLOW_LIST_RE.fullmatch(inner) else None
    return "" if parsed == whole else "item com vírgula ou aspas que não fecham (use um item por caminho)"


def suite_value_problem(value: str, field: str, item: bool = False) -> str:
    """Por que o leitor de YAML perderia parte do valor de um campo de suíte; "" = lido inteiro."""
    problem = text_problem(value)
    if problem or field != "paths" or not value or value.startswith("#"):
        return problem
    if value.startswith("[") and not item:
        return flow_list_problem(value)
    parsed = parse_scalar(value)
    if isinstance(parsed, list):
        return "lista dentro de lista"
    return "vírgula no caminho (use um item por caminho)" if "," in parsed else ""


def suite_block_problems(text: str) -> list:
    """Linhas do bloco `test_suites` que o leitor de YAML ignoraria ou leria pela metade: a suíte sumiria sem aviso.
    Um problema por suíte, com a linha; o que não é reconhecido é erro."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if re.match(r"test_suites\s*:", line)]
    if not starts:
        return []
    if len(starts) > 1:
        return [f"test_suites repetido na linha {starts[1] + 1}: só um bloco é lido"]
    header = YAML_KEY_RE.match(lines[starts[0]].strip())
    valued = bool(header and header.group(2) and not header.group(2).startswith("#"))
    problems, names = [], set()
    level = field_level = item_level = None  # recuos: nome da suíte, campos dela e itens de paths
    name, field, fields, skip = "", "", set(), False
    for number, raw in enumerate(lines[starts[0] + 1:], starts[0] + 2):
        line, indent = raw.strip(), len(raw) - len(raw.lstrip(" "))
        if not line or line.startswith("#"):
            continue
        if re.match(r"[\w\"'][^:]*:", raw) or raw.rstrip() in ("---", "..."):
            break  # próxima chave de topo
        level = indent if level is None else level
        key = YAML_KEY_RE.match(line)
        value = (key.group(2) or "").strip() if key else ""
        problem = ""
        if valued:
            problem = "test_suites já tem valor na própria linha, e as suítes abaixo não são lidas"
        elif raw[indent] == "\t":
            problem = "recuo com tabulação (use espaços)"
        elif indent == level:
            name, field, fields, skip = key.group(1) if key else line, "", set(), False
            field_level = item_level = None
            if not key:
                problem = "nome de suíte não reconhecido (letras, números, _ e -, começando por letra ou _)"
            elif name in names:
                problem = "nome de suíte repetido"
            names.add(name)
        elif skip:
            continue
        else:
            field_level = indent if field_level is None else field_level
            if field == "paths" and line.startswith("- ") and indent >= field_level and item_level in (None, indent):
                item_level = indent
                problem = suite_value_problem(line[1:].strip(), field, item=True)
            elif key and indent == field_level and indent > level:
                name_of_field, field = key.group(1), ""
                problem = (f"campo {name_of_field} repetido" if name_of_field in fields
                           else suite_value_problem(value, name_of_field))
                fields.add(name_of_field)
                if not value or value.startswith("#"):
                    field, item_level = name_of_field, None  # só um campo vazio pode ter itens abaixo
            else:
                problem = "linha não reconhecida (recuo ou formato)"
        if problem:
            problems.append(f"test_suites, linha {number}{f' ({name})' if name else ''}: {problem}")
            if valued:
                break
            skip = True
    return problems


def suite_config_problems(project: Project) -> list:
    """Erros de `test_suites` e `affected_gates`, com a suíte e o campo; lista vazia = válida ou ausente."""
    path = project.config_path
    problems = suite_block_problems(path.read_text(encoding="utf-8")) if path.exists() else []
    suites = project.config.get("test_suites")
    if problems:
        pass  # o que o leitor devolveu está incompleto: conferir os campos só repetiria o erro
    elif isinstance(suites, dict):
        for name, suite in suites.items():
            if not suite_paths(suite):
                problems.append(f"test_suites.{name} sem paths (lista de caminhos da suíte)")
            if not isinstance(suite, dict) or not isinstance(suite.get("run"), str):
                problems.append(f"test_suites.{name} sem a chave run (comando da suíte; \"\" = nada a rodar)")
        if suites and not project.cfg("test"):
            problems.append("test_suites exige o comando test (a suíte completa, usada no G5 e na dúvida)")
    elif suites and suites != "{}":
        problems.append("test_suites precisa ser um mapa: nome da suíte → paths e run")
    invalid = [str(g) for g in affected_gates(project) if g not in SUITE_GATES]
    if invalid:
        problems.append(f"affected_gates com gate não aceito: {', '.join(invalid)} (aceita só {' e '.join(SUITE_GATES)})")
    return problems


def diff_files(root: Path, *args):
    """Caminhos de um `git diff-tree`, como estão no disco (sem as aspas e os escapes do git); None se o git falhar.
    Arquivo movido conta nos dois caminhos. Byte fora da codificação e caractere de controle (ex.: quebra de linha) no nome
    viram o caractere de substituição: os padrões de pasta continuam casando, e o nome cabe numa linha da saída."""
    code, out, _ = run_git(root, "diff-tree", "-r", "-z", "--name-only", "--no-renames", "--ignore-submodules=none", *args,
                           encoding="utf-8", errors="replace")
    return [re.sub(r"[\x01-\x1f\x7f]", "\ufffd", f) for f in out.split("\0") if f] if code == 0 else None


def changed_files(root: Path, base: str):
    """Arquivos alterados do merge-base com `base` até o HEAD de `root`; None sem merge-base ou se o git falhar.
    O arquivo movido conta também no caminho de onde saiu: a suíte de lá foi afetada."""
    code, merge_base, _ = run_git(root, "merge-base", base, "HEAD")
    return diff_files(root, merge_base.strip(), "HEAD") if code == 0 else None


def select_suites(project: Project, gate: str, root: Path, full: bool):
    """([(suíte, comando)], motivo): as suítes afetadas, ou [] para rodar o `test` completo. Motivo "" = sem seleção
    configurada para o gate. Na dúvida, sempre a suíte completa."""
    suites = project.cfg_map("test_suites")
    if not suites or gate not in affected_gates(project):
        return [], ""
    if full:
        return [], "suíte completa (--full)"
    if suite_config_problems(project):
        return [], "suíte completa (configuração de test_suites inválida: rode validate)"
    base = project.cfg("base_branch", "main")
    files = changed_files(root, base)
    if files is None:
        return [], f"suíte completa (sem merge-base com {base})"
    unmapped = [f for f in files if not any(matches_any(f, suite_paths(s)) for s in suites.values())]
    if unmapped:
        more = f" e mais {len(unmapped) - 1}" if len(unmapped) > 1 else ""
        return [], f"suíte completa ({unmapped[0]}{more} sem suíte)"
    runnable = [(name, suite) for name, suite in suites.items() if suite["run"].strip()]
    chosen = [(name, suite["run"]) for name, suite in runnable if any(matches_any(f, suite_paths(suite)) for f in files)]
    if not chosen:
        return [], "suíte completa (nenhuma suíte afetada tem comando)"
    return chosen, f"suítes afetadas {len(chosen)}/{len(runnable)}"


def run_tests(project: Project, gate: str, workdir: Path, full: bool):
    """Roda as suítes afetadas, todas até o fim, ou o `test` completo: (motivo, [(nome, exit, resumo)])."""
    chosen, reason = select_suites(project, gate, workdir, full)
    commands = chosen or [("test", project.cfg("test"))]
    return reason, [(name, *run_shell(command, workdir)) for name, command in commands]


def head_ref(cwd: Path):
    code, sha, _ = run_git(cwd, "rev-parse", "--short", "HEAD")
    dirty = bool(run_git(cwd, "status", "--porcelain", "--untracked-files=no")[1].strip())
    return (sha.strip() if code == 0 else "?"), dirty


def set_gate_row(doc: Doc, gate: str, status: str, evidence: str):
    lines = doc.text.split("\n")
    put_gate_row(doc, lines, gate, status, evidence)
    rewrite_doc(doc, "\n".join(lines))


def put_gate_row(doc: Doc, lines, gate: str, status: str, evidence: str):
    """Troca, em `lines` (em memória), a linha do gate no Registro de Gates."""
    bounds = section_bounds(lines, "Registro de Gates")
    if bounds is None:
        die(f"{doc.id} não tem 'Registro de Gates' — rode `upgrade {doc.id} --apply`")
    for i in range(bounds[0] + 1, bounds[1]):
        cells = [c.strip() for c in CELL_SPLIT_RE.split(lines[i].strip()[1:-1])] if lines[i].strip().startswith("|") else []
        if cells and cells[0].split() and cells[0].split()[0].upper() == gate:
            lines[i] = f"| {cells[0]} | {status} | {md_cell(evidence)} | {today()} |"
            return
    die(f"{doc.id}: linha do gate {gate} não encontrada no Registro de Gates — rode `upgrade {doc.id} --apply`")


def rewrite_doc(doc: Doc, text: str):
    """Grava a spec e atualiza o Doc em memória (o histórico lê o texto depois da linha da tabela)."""
    doc.path.write_text(text, encoding="utf-8")
    doc.__init__(doc.path, text)


# Histórico de reprovações (SPEC-0078): subseção abaixo da tabela do Registro de Gates, escrita só pelo `gate` e
# pelo `resolve` de um impedimento `falha` (a linha RETOMADA, SPEC-0127).
HISTORY_TITLE = "### Histórico de reprovações"
HISTORY_LINE_RE = re.compile(r"^- (\S+) (\S+) (\S+) — (.+)$")
HISTORY_SHA_RE = re.compile(r"^([0-9a-f]{7,40}|\?)(?: \(árvore suja\))?$")
HISTORY_PASS_RE = re.compile(r"^depois de (\d+) reprovação\(ões\)$")
HISTORY_RESUME_RE = re.compile(r"^IMP-\d{2,} resolvido$")
FAIL_STREAK_LIMIT = 3


def history_bounds(lines):
    """(início, fim) das linhas da subseção do histórico dentro do Registro de Gates; None sem a subseção."""
    bounds = section_bounds(lines, "Registro de Gates")
    if bounds is None:
        return None
    title = norm(HISTORY_TITLE)
    start = next((i for i in range(bounds[0] + 1, bounds[1]) if norm(lines[i].strip()) == title), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, bounds[1]) if lines[i].startswith("#")), bounds[1])
    return start, end


def parse_history_line(line: str):
    """Uma linha do histórico como dict, ou None quando está fora do formato (ignorada, sem erro)."""
    m = HISTORY_LINE_RE.match(line.rstrip())
    if not m:
        return None
    gate, status, date, rest = m.groups()
    if gate not in GATE_ROWS or not valid_date(date):
        return None
    if status == "PASS":
        after = HISTORY_PASS_RE.match(rest.strip())
        return {"gate": gate, "status": "PASS", "date": date, "after": int(after.group(1))} if after else None
    if status == "RETOMADA":
        return {"gate": gate, "status": status, "date": date} if HISTORY_RESUME_RE.match(rest.strip()) else None
    if status != "FAIL" or " — " not in rest:
        return None
    evidence, tail = rest.rsplit(" — ", 1)
    sha = HISTORY_SHA_RE.match(tail.strip())
    if not sha:
        return None
    return {"gate": gate, "status": "FAIL", "date": date, "evidence": evidence.strip(), "sha": sha.group(1)}


def gate_history(doc: Doc):
    """Linhas válidas do histórico de reprovações, na ordem do arquivo ([] sem a subseção)."""
    lines = doc.text.split("\n")
    bounds = history_bounds(lines)
    if bounds is None:
        return []
    return [h for h in (parse_history_line(line) for line in lines[bounds[0] + 1:bounds[1]]) if h]


def consecutive_fails(doc: Doc, gate: str) -> int:
    """Reprovações do gate depois da última linha PASS dele no histórico."""
    return streak_in(gate_history(doc), gate)


def streak_in(history, gate: str, resets=("PASS",)) -> int:
    count = 0
    for h in history:
        if h["gate"] == gate:
            count = count + 1 if h["status"] == "FAIL" else 0 if h["status"] in resets else count
    return count


def attempts_since_resume(history, gate: str) -> int:
    """Como streak_in, mas recomeça também na RETOMADA. Só o mandato conta assim: os avisos de `gate` e `status` não mudam."""
    return streak_in(history, gate, ("PASS", "RETOMADA"))


def put_resume_lines(doc: Doc, item) -> list:
    """`falha` resolvido: grava a RETOMADA nos gates que pararam a spec (entre eles, os citados em --phase) e os devolve.
    A linha guarda a ordem: falhar, resolver e falhar de novo cabem no mesmo dia."""
    history = gate_history(doc)
    counts = {gate: attempts_since_resume(history, gate) for gate in GATE_ROWS}
    gates = [g for g, n in counts.items() if n >= FAIL_STREAK_LIMIT] or [g for g, n in counts.items() if n]
    gates = [g for g in gates if re.search(rf"\b{g}\b", item["Fase/Gate"])] or gates
    lines = doc.text.split("\n")
    for gate in gates:
        put_history_line(lines, f"- {gate} RETOMADA {today()} — {item['ID']} resolvido")
    if gates:
        rewrite_doc(doc, "\n".join(lines))
    return gates


def put_history_line(lines, line: str):
    """Acrescenta, em `lines` (em memória), uma linha ao histórico; cria a subseção no fim do Registro de Gates na
    primeira vez."""
    bounds = history_bounds(lines)
    if bounds is not None:
        at = bounds[1]
        while at > bounds[0] + 1 and not lines[at - 1].strip():
            at -= 1
        lines[at:at] = [line]
    else:
        section = section_bounds(lines, "Registro de Gates")
        if section is None:
            return
        at = section[1]
        while at > section[0] + 1 and not lines[at - 1].strip():
            at -= 1
        block = ["", HISTORY_TITLE, line]
        if at == section[1] and at < len(lines):
            block.append("")
        lines[at:at] = block


def streak_warning(spec_id: str, gate: str, count: int) -> str:
    return (f"⚠ {count} reprovações seguidas em {gate} — registre `impede {spec_id} --type falha` "
            f"e escale ao humano")


def record_gate(doc: Doc, gate: str, status: str, evidence: str, history_evidence=None):
    """Linha da tabela + histórico: FAIL acrescenta a reprovação; PASS/N/A depois de reprovações acrescenta o PASS.
    Devolve o aviso das reprovações seguidas ("" quando não há)."""
    before = consecutive_fails(doc, gate)
    lines = doc.text.split("\n")
    put_gate_row(doc, lines, gate, status, evidence)
    warning = ""
    if status == "FAIL":
        text = md_cell(history_evidence if history_evidence is not None else evidence)
        put_history_line(lines, f"- {gate} FAIL {today()} — {text}")
    elif before > 0:
        put_history_line(lines, f"- {gate} PASS {today()} — depois de {before} reprovação(ões)")
    rewrite_doc(doc, "\n".join(lines))  # tabela e histórico numa gravação só
    if status == "FAIL":
        count = consecutive_fails(doc, gate)
        warning = streak_warning(doc.id, gate, count) if count >= FAIL_STREAK_LIMIT else ""
    return warning


def pillar_waivers(project: Project) -> dict:
    waived = project.cfg_map("pillars").get("waived")
    return waived if isinstance(waived, dict) else {}


def cmd_gate(project: Project, spec_id, gate, run, cwd, na, fail, by, evidence, manual, allow_dirty, expect_green=False,
             at=None, full=False, env=None):
    doc = project.specs.get(spec_id)
    if doc is None or doc.tier == "epic":
        die(f"{spec_id} não encontrada ou é épico (gates são por spec executável)")
    gate = gate.upper()
    if gate not in GATE_ROWS:
        die(f"gate inválido {gate} ({' | '.join(GATE_ROWS)})")
    if env is not None and (gate != "G6" or not run or not env.strip()):
        die("--env diz o ambiente do deploy: vale só no G6, com --run e um nome (ex: --env production)")
    gates = gate_table(doc) or {}
    order = list(GATE_ROWS)
    workdir = Path(cwd).resolve() if cwd else project.root

    if fail:
        warning = record_gate(doc, gate, "FAIL", fail, history_evidence=f"{fail} — {head_ref(workdir)[0]}")
        print(f"{spec_id} {gate} = FAIL — {fail}")
        if warning:
            print(warning)
        return 0
    pending = [g for g in order[:order.index(gate)] if not gate_ok(gates, g)]
    if pending:
        die(f"{gate} só depois de {', '.join(pending)} (PASS ou N/A)")
    if gate == "G4" and not run and pending_findings(project, spec_id):  # com --run, quem cobra é o gate_run
        text = f"{pending_text(pending_findings(project, spec_id))} — rode `guard {spec_id} ACH-NN`"
        if guardrail_settings(project)[0]["policy"] == "fail":
            die(f"G4 não passa com {text}")
        print(f"aviso: {text}")

    if na:
        if len(na.strip()) < 15:
            die("N/A exige motivo com pelo menos 15 caracteres")
        pillar = GATE_PILLAR.get(gate)
        if pillar:
            refs = [r for r in SPEC_REF_RE.findall(na) if r in project.specs and r != spec_id]
            if not refs and pillar not in pillar_waivers(project):
                die(f"N/A em {gate} precisa apontar a spec que vai resolver (SPEC-NNNN existente) "
                    f"ou a dispensa do pilar '{pillar}' em sdd-config.yml (pillars.waived)")
        record_gate(doc, gate, "N/A", na)
        print(f"{spec_id} {gate} = N/A — {na}")
        return 0

    if gate in HUMAN_GATES:
        policy = project.cfg("h2_policy", "per-wave")
        if gate == "H2" and policy == "auto-on-green" and not by:
            if not gate_ok(gates, "G5") or gates.get("G5", {}).get("status") != "PASS":
                die("h2_policy auto-on-green exige G5 = PASS")
            approver = project.cfg("h2_policy_approved_by", "?")
            text = f"política auto-on-green (aprovada por {approver} em {project.cfg('h2_policy_approved_at', '?')}); G5 PASS"
        elif by:
            text = f"aprovado por {by}" + (f" — {evidence}" if evidence else "")
        else:
            die(f"{gate} é humano: informe --by <quem aprovou> (ou configure h2_policy: auto-on-green)")
        record_gate(doc, gate, "PASS", text)
        print(f"{spec_id} {gate} = PASS — {text}")
        return 0

    if not run:
        if not manual or not evidence:
            die(f"{gate} registra PASS com --run (evidência gerada) ou, excepcionalmente, --manual --evidence \"...\"")
        record_gate(doc, gate, "PASS", f"{MANUAL_PREFIX} {evidence}")
        print(f"{spec_id} {gate} = PASS (manual) — {evidence}")
        return 0

    if gate == "G1" and not at and project.private:
        reds = [c for c in spec_commits(project, spec_id, workdir, project.cfg("base_branch", "main"))[2]
                if c["kind"] == "red"]
        at = reds[-1]["sha"] if reds else None
    if gate == "G1" and at:
        if run_git(workdir, "rev-parse", "--verify", "--quiet", f"{at}^{{commit}}")[0] != 0:
            die(f"--at {at}: commit não encontrado")
        with temp_worktree(project, workdir, at, "sdd-g1-") as folder:
            return gate_run(project, doc, spec_id, gate, folder, workdir, by, allow_dirty, expect_green, True, evidence, full)
    return gate_run(project, doc, spec_id, gate, workdir, workdir, by, allow_dirty, expect_green, bool(at), evidence, full,
                    env)


@contextmanager
def temp_worktree(project: Project, repo: Path, commit: str, prefix: str, hooks=True):
    """Pasta do projeto numa worktree temporária de `repo` no commit indicado (a raiz dela, ou a subpasta em que o projeto
    fica no repositório). Removida na saída, mesmo com falha ou interrupção. hooks=False: sem os hooks de checkout."""
    same_repo = common_git_dir(repo) == common_git_dir(project.root)
    subfolder = run_git(project.root, "rev-parse", "--show-prefix")[1].strip() if same_repo else ""
    with exit_on_signals():
        temp_dir = Path(tempfile.mkdtemp(prefix=prefix))
        folder = temp_dir / "wt"
        options = () if hooks else ("-c", f"core.hooksPath={temp_dir / 'sem-hooks'}")  # pasta que não existe
        try:
            code, _, err = run_git(repo, *options, "worktree", "add", "--detach", str(folder), commit)
            if code != 0:
                die(f"git worktree add falhou: {err.strip()}")
            if not (folder / subfolder).is_dir():
                die(f"a pasta do projeto ({subfolder}) não existe no commit {commit}")
            yield folder / subfolder
        finally:
            with hold_signals():
                # --force duas vezes: um `worktree add` interrompido deixa a worktree trancada.
                code = run_git(repo, "worktree", "remove", "--force", "--force", str(folder))[0]
                shutil.rmtree(temp_dir, ignore_errors=True)
                if code != 0 and temp_dir.name in run_git(repo, "worktree", "list", "--porcelain")[1]:
                    print(f"aviso: remova a worktree temporária com `git worktree remove --force {folder}`", file=sys.stderr)


def gate_run(project: Project, doc: Doc, spec_id, gate, workdir: Path, branch_dir: Path, by, allow_dirty, expect_green,
             at_red: bool, note=None, full=False, env=None):
    sha, dirty = head_ref(workdir)
    if dirty and not allow_dirty and gate != "G0":
        die(f"há alterações não commitadas em {workdir}: a evidência precisa apontar um commit (commite ou use --allow-dirty)")
    parts, notices, ok = [], [], True
    if gate == "G0":
        errors = [m for lvl, s, m in validate(project, {spec_id}) if lvl == "ERROR" and s in (spec_id, "sdd-config")]
        ok = not errors
        parts.append(f"validate: {len(errors)} erro(s)")
        parts += security_settings(project)[1][:1] + property_settings(project)[1][:1]
    elif gate in ("G1", "G4"):
        # No checkout temporário o verify olha o repositório inteiro: os testes podem ficar fora da pasta do projeto.
        top = run_git(workdir, "rev-parse", "--show-toplevel")[1].strip() if workdir != branch_dir else workdir
        _, results = verify_spec(project, spec_id, None, git_root=top)
        wanted = {"G1"} if gate == "G1" else {"G1", "G4"}
        fails = [m for lvl, g, m in results if lvl == "FAIL" and g in wanted]
        ok = not fails
        parts.append(f"verify {'+'.join(sorted(wanted))}: {'PASS' if ok else 'FAIL — ' + fails[0][:70]}")
        if gate == "G1" and ok and project.cfg("test"):
            reason, runs = run_tests(project, gate, workdir, full)
            red = any(code != 0 for _, code, _ in runs)
            ok = red or expect_green
            if not reason:
                runs = [(f"`{project.cfg('test')}`", *runs[0][1:])]
            parts.append((f"{reason}: " if reason else "") + "; ".join(
                f"{name} exit {code} ({'red' if code else 'verde'}: {summary})" for name, code, summary in runs))
            if not red and not expect_green and not at_red:
                reds = [c for c in spec_commits(project, spec_id, workdir, project.cfg("base_branch", "main"))[2]
                        if c["kind"] == "red"]
                if reds:
                    parts.append(f"HEAD já verde: rode com --at {reds[-1]['sha'][:7]} (último commit red)")
        if gate == "G4":
            if not by:
                die("G4 exige o veredito do Reviewer: --by \"<revisor>: APPROVED ...\"")
            if "APPROVED" not in by.upper():
                ok = False
            parts.append(f"revisão: {by}")
            settings, problems = guardrail_settings(project)
            pending = pending_findings(project, spec_id)
            if pending and settings["policy"] == "fail":
                ok = False
                parts.append(pending_text(pending))
            elif pending:
                notices.append(f"aviso: {pending_text(pending)} — rode `guard {spec_id} ACH-NN`")
            if problems:
                ok = False
                parts.append(problems[0])
    elif gate == "G7":
        issues = []
        plan = set(plan_test_ids(doc))
        validate_delivery(doc, plan, lambda lvl, s, m: issues.append(m) if lvl == "ERROR" else None)
        ok = not issues
        parts.append("Relatório de Entrega e Definição de Pronto: " + ("ok" if ok else issues[0][:80]))
        if project.private:
            merged, text = find_spec_merge(project, doc, workdir)
            ok = ok and merged
            parts.append(text)
    else:
        keys = GATE_COMMANDS[gate] + (("ci",) if gate == "G5" and project.private else ())
        configured = [key for key in keys if project.cfg(key)]
        problems = security_settings(project)[1] if gate in SCAN_LAYERS else []
        if problems:
            die(f"{gate} não roda com a configuração inválida no sdd-config: {'; '.join(problems)}")
        scans, scan_notes = plan_scans(project, gate, env)
        if not configured and not scans:
            die(f"nenhum comando configurado para {gate} ({', '.join(GATE_COMMANDS[gate])}) — configure no sdd-config "
                f"ou registre N/A com --na apontando a spec que vai criá-lo")
        for key in configured:
            reason, runs = run_tests(project, gate, workdir, full) if key == "test" else \
                ("", [(key, *run_shell(project.cfg(key), workdir))])
            parts.append((f"{reason}: " if reason else "")
                         + "; ".join(f"{name} exit {code} ({summary})" for name, code, summary in runs))
            ok = ok and all(code == 0 for _, code, _ in runs)
        for layer, command in scans.items():  # todas até o fim, mesmo depois de uma falha
            code, summary = run_shell(command, workdir)
            parts.append(scan_text(layer, code, summary))
            ok = ok and code == 0
        parts += scan_notes
    if project.private and gate in ("G4", "G5"):
        code, merge_base, _ = run_git(workdir, "merge-base", project.cfg("base_branch", "main"), "HEAD")
        branch = run_git(workdir, "rev-parse", "--abbrev-ref", "HEAD")[1].strip()
        leaks = leak_scan(project, workdir, rng=f"{merge_base.strip()}..HEAD" if code == 0 else None, branch=branch)
        if leaks:
            ok = False
            origin, number, label, _ = leaks[0]
            parts.append(f"vazamento: {len(leaks)} achado(s) (1º: {origin}:{number} — {label})")
        else:
            parts.append("leak-check: limpo")
    if note:
        parts.append(f"nota: {note}")
    evidence_text = "; ".join(parts) + f" — {sha}" + (" (árvore suja)" if dirty else "")
    warning = record_gate(doc, gate, "PASS" if ok else "FAIL", evidence_text)
    if project.private and gate in ("G1", "G2", "G3", "G4", "G5"):
        write_commit_ledger(project, doc, branch_dir)
    print(f"{spec_id} {gate} = {'PASS' if ok else 'FAIL'} — {evidence_text}")
    for notice in notices + ([warning] if warning else []):
        print(notice)
    return 0 if ok else 1


def section_bounds(lines, keyword: str):
    key, start, fence = norm(keyword), None, ""
    for i, line in enumerate(lines):
        fence = fence_after(line, fence)
        if fence or not line.startswith("## "):
            continue
        if start is not None:
            return start, i
        if key in norm(line[3:]):
            start = i
    return (start, len(lines)) if start is not None else None


def record_table_lines(doc: Doc, section: str, needed=()):
    """(linhas da spec, índices das linhas da tabela, cabeçalho normalizado). Para se faltar uma coluna de `needed`."""
    lines = doc.text.split("\n")
    bounds = section_bounds(lines, section)
    if bounds is None:
        die(f"{doc.id} não tem a seção '{section}' — atualize a spec para o template atual")
    table = [i for i in range(bounds[0] + 1, bounds[1]) if lines[i].strip().startswith("|")]
    if len(table) < 2:
        die(f"{doc.id}: tabela do {section} não encontrada")
    header = [norm(c.strip()) for c in CELL_SPLIT_RE.split(lines[table[0]].strip()[1:-1])]
    missing = [name for name in needed if norm(name) not in header]
    if missing:
        die(f"{doc.id}: tabela do {section} sem a coluna {', '.join(missing)} — restaure o cabeçalho (o git tem a versão anterior)")
    return lines, table, header


def check_findings_table(doc: Doc):
    """Para, dizendo a coluna, se a tabela de achados foi editada à mão e perdeu uma. Sem a seção, nada a conferir."""
    if section_bounds(doc.text.split("\n"), FINDINGS_SECTION) is not None:
        record_table_lines(doc, FINDINGS_SECTION, FINDING_COLUMNS)


def with_record_row(doc: Doc, section: str, values: dict) -> str:
    """O texto da spec com mais uma linha no fim da tabela do registro; coluna sem valor fica vazia."""
    lines, table, header = record_table_lines(doc, section)
    by_column = {norm(name): value for name, value in values.items()}
    lines.insert(table[-1] + 1, "| " + " | ".join(md_cell(by_column.get(col, "")) for col in header) + " |")
    return "\n".join(lines)


def add_record_row(doc: Doc, section: str, values: dict):
    rewrite_doc(doc, with_record_row(doc, section, values))


def update_record_row(doc: Doc, section: str, row_id: str, values: dict):
    """Troca as colunas de `values` na linha `row_id` do registro; o resto do arquivo não muda."""
    lines, table, header = record_table_lines(doc, section, values)
    for idx in table[2:]:
        cells = [c.strip() for c in CELL_SPLIT_RE.split(lines[idx].strip()[1:-1])]
        if cells and cells[0] == row_id:
            cells += [""] * (len(header) - len(cells))
            for name, value in values.items():
                cells[header.index(norm(name))] = md_cell(value)
            lines[idx] = "| " + " | ".join(cells) + " |"
            break
    rewrite_doc(doc, "\n".join(lines))


def cmd_impede(project: Project, spec_id: str, kind: str, reason: str, owner: str, phase, tried):
    doc = project.specs.get(spec_id)
    if doc is None:
        die(f"{spec_id} não encontrada")
    normalized = normalize_imp_type(kind)
    if normalized is None:
        die(f"tipo '{kind}' inválido ({' | '.join(IMPEDIMENT_TYPES)})")
    iid, text = with_impediment(doc, normalized, reason, owner, phase, tried)
    rewrite_doc(doc, text)
    print(f"{spec_id}/{iid} aberto: {normalized} → {owner} — {reason}")
    return 0


def with_impediment(doc: Doc, kind: str, reason: str, owner: str, phase=None, tried=None) -> tuple:
    """(IMP-NN, o texto da spec com ele aberto), ainda só em memória."""
    numbers = [int(m.group(1)) for item in impediments(doc) for m in [IMP_ID_RE.match(item["ID"])] if m]
    iid = f"IMP-{max(numbers, default=0) + 1:02d}"
    return iid, with_record_row(doc, "Registro de Impedimentos",
                                {"ID": iid, "Aberto em": today(), "Fase/Gate": phase or "—", "Tipo": kind,
                                 "Descrição": reason, "Tentativas": tried or "—", "Responsável": owner})


def cmd_resolve(project: Project, spec_id: str, iid: str, resolution: str):
    doc = project.specs.get(spec_id)
    if doc is None:
        die(f"{spec_id} não encontrada")
    item = next((i for i in impediments(doc) if i["ID"] == iid), None)
    if item is None:
        die(f"{spec_id}: impedimento {iid} não encontrado")
    if item["Fechado em"]:
        die(f"{spec_id}/{iid} já foi fechado em {item['Fechado em']}")
    kind = normalize_imp_type(item["Tipo"])
    amendment_rows = sum(len(rows) for _, rows in parse_tables(COMMENT_RE.sub("", doc.section("Emendas") or "")))
    if kind == "spec" and ("emenda" not in norm(resolution) or not amendment_rows):
        die("impedimento de spec se resolve por emenda: registre-a na seção Emendas e cite-a (ex: 'Emenda v2 — ...')")
    if kind == "trabalho":
        refs = SPEC_REF_RE.findall(resolution)
        if not refs or any(r not in project.specs for r in refs):
            die("impedimento de trabalho se resolve com uma spec existente: cite o SPEC-NNNN criado (use `new` antes)")
    update_record_row(doc, "Registro de Impedimentos", iid, {"Resolução": resolution, "Fechado em": today()})
    print(f"{spec_id}/{iid} resolvido em {today()}: {resolution}")
    resumed = put_resume_lines(doc, item) if kind == "falha" else []
    if resumed:
        print(f"No mandato, a contagem de reprovações recomeça em: {', '.join(resumed)}")
    return 0


# ---------------------------------------------------------------- achados (SPEC-0131)

# Comandos que `guard --run` aceita: os dos gates que verificam código, nunca os de deploy nem um texto livre.
GUARD_COMMANDS = tuple(dict.fromkeys(key for gate in ("G2", "G3", "G5") for key in GATE_COMMANDS[gate]))
NOT_RUN_EXITS = (124, 126, 127)  # timeout do run_shell e comando que o shell não conseguiu rodar


def cmd_finding(project: Project, spec_id: str, origin: str, severity: str, name: str, what: str):
    doc = project.specs.get(spec_id)
    if doc is None:
        die(f"{spec_id} não encontrada")
    if not FINDING_CLASS_RE.fullmatch(name):
        die(f"--class '{name}' inválida: use minúsculas, números e hífens (ex: preco-negativo)")
    if not what.strip():
        die("--what vazio: diga o que está errado")
    check_findings_table(doc)
    if section_bounds(doc.text.split("\n"), FINDINGS_SECTION) is None:
        create_findings_section(doc)
    numbers = [int(m.group(1)) for item in findings(doc) for m in [ACH_ID_RE.match(item["ID"])] if m]
    iid = f"ACH-{max(numbers, default=0) + 1:02d}"
    dates = {item["Data"] for _, item in findings_by_class(project).get(name, [])}
    date = dt.datetime.now(dt.timezone.utc).strftime(FINDING_DATE)
    while date in dates:  # mesmo segundo de outro achado da classe: espera virar, para a ordem ser a do registro
        time.sleep(0.05)
        date = dt.datetime.now(dt.timezone.utc).strftime(FINDING_DATE)
    add_record_row(doc, FINDINGS_SECTION, {"ID": iid, "Data": date, "Origem": origin, "Severidade": severity,
                                           "Classe": name, "Achado": what.strip()})
    print(f"{spec_id}/{iid} registrado: {severity}, {name} — {what.strip()}")
    entries = findings_by_class(project)[name]
    if len(entries) > 1:
        print(f"classe {name}: {len(entries)} vezes, contando esta; antes em " + ", ".join(
            f"{sid}/{item['ID']} ({item['Destino'] or 'sem destino'})" for sid, item in entries
            if (sid, item["ID"]) != (spec_id, iid)))
    for sid, item in pending_findings(project):
        if item["Classe"] == name:
            print(f"pede destino: `guard {sid} {item['ID']} --with <tipo>:<referência>` ou `--none \"motivo\" --accepted-by <pessoa>`")
    warn_guardrail_problems(project)
    return 0


def create_findings_section(doc: Doc):
    """Seção vazia antes do Relatório de Entrega (no fim do arquivo, se a spec não tiver o relatório)."""
    lines = doc.text.split("\n")
    bounds = section_bounds(lines, "Relatório de Entrega")
    block = [f"## {FINDINGS_SECTION}",
             "<!-- Escrito só pela ferramenta: `finding` registra o achado e `guard` dá o destino — não edite à mão. -->",
             "| " + " | ".join(FINDING_COLUMNS) + " |", "|" + "---|" * len(FINDING_COLUMNS), ""]
    if bounds is None:
        lines += ([""] if lines[-1].strip() else []) + block
    else:
        lines[bounds[0]:bounds[0]] = block
    rewrite_doc(doc, "\n".join(lines))


def warn_guardrail_problems(project: Project):
    for problem in guardrail_settings(project)[1]:
        print(f"aviso: {problem} — usando o padrão", file=sys.stderr)


def cmd_guard(project: Project, spec_id: str, iid: str, target, run, red, rule, cwd, proof, none_reason, accepted_by):
    doc = project.specs.get(spec_id)
    if doc is None:
        die(f"{spec_id} não encontrada")
    check_findings_table(doc)
    if not any(item["ID"] == iid for item in findings(doc)):
        die(f"{spec_id}: achado {iid} não encontrado")
    settings, problems = guardrail_settings(project)
    if problems:
        die(f"{problems[0]} — corrija o sdd-config")
    if run is None and any(option is not None for option in (red, rule, cwd)):
        die("--red, --rule e --cwd só valem com --run <chave>")
    if none_reason is not None:
        if run is not None or proof is not None:
            die("--none é a falta de proteção: não leva --run nem --proof")
        if not none_reason.strip() or not (accepted_by or "").strip():
            die("--none exige o motivo e --accepted-by <pessoa>: só uma pessoa aceita ficar sem proteção")
        target, evidence = f"{NO_GUARD} {none_reason.strip()}", f"{ACCEPTED_BY}{accepted_by.strip()}"
    else:
        if accepted_by is not None:
            die("--accepted-by só vale com --none")
        target = ":".join(part.strip() for part in target.split(":", 1))
        problem = guard_problem(project, spec_id, target)
        if problem:
            die(f"--with {problem}")
        if run is not None and proof is not None:
            die("use --run ou --proof, não os dois")
        if run is not None:
            evidence = prove_guard(project, run, red, rule, Path(cwd).resolve() if cwd else project.root)
        elif proof is not None and proof.strip():
            evidence = f"{proof.strip()} (manual)"
        elif target.startswith("spec:"):
            evidence = "—"
        else:
            die(f"{target} exige prova: --run <chave> --red <commit> --rule <arquivo>, ou --proof \"...\"")
    dated = settings["review_days"] and not target.startswith("spec:")
    review = (dt.date.today() + dt.timedelta(days=settings["review_days"])).isoformat() if dated else "—"
    update_record_row(doc, FINDINGS_SECTION, iid, {"Destino": target, "Prova": evidence, "Revisar em": review})
    print(f"{spec_id}/{iid} → {target} — {evidence} (revisar em: {review})")
    return 0


def rule_blob(root: Path, commit: str, rule: str) -> str:
    """Conteúdo (hash do git) do arquivo da regra no commit; "" quando ele não existe ou não é um arquivo."""
    for entry in run_git(root, "ls-tree", "-z", "--full-tree", commit, "--", rule, errors="replace")[1].split("\0"):
        info, _, name = entry.partition("\t")
        if name == rule and info.split()[1] == "blob":
            return info.split()[2]
    return ""


def common_git_dir(folder: Path):
    """Pasta do git que as worktrees de um repositório compartilham; None fora de um repositório."""
    return git_path(folder, "--git-common-dir")


def git_path(folder: Path, option: str):
    """Um caminho do `git rev-parse`, inteiro mesmo com quebra de linha no nome; None se o git falhar."""
    code, out, _ = run_git(folder, "rev-parse", option, **GIT_PATHS)
    return Path(os.path.realpath(folder / out.removesuffix("\n"))) if code == 0 else None


def relative_rule(rule: str, folders) -> str:
    """Caminho da regra a partir da raiz do repositório; "" quando `rule` não é absoluto dentro de uma das `folders`."""
    for folder in folders if Path(rule).is_absolute() else ():
        top = run_git(folder, "rev-parse", "--show-toplevel")[1].strip()
        try:
            return Path(rule).resolve().relative_to(Path(top).resolve()).as_posix()
        except ValueError:
            continue
    return ""


def prove_guard(project: Project, key: str, red, rule, workdir: Path) -> str:
    """Prova de que a proteção pega o erro: o comando falha no --red, passa no HEAD, e a regra é a mesma nos dois.
    Os dois rodam num checkout temporário limpo: arquivo fora do git, na pasta da pessoa, não entra na prova."""
    if key not in GUARD_COMMANDS:
        die(f"--run aceita uma chave de comando do sdd-config ({', '.join(GUARD_COMMANDS)}), não um comando livre")
    if not project.cfg(key):
        die(f"--run {key}: chave sem comando no sdd-config")
    if not red:
        die("--run exige --red <commit>: o commit que tem a regra e ainda não tem a correção")
    if not rule:
        die("--run exige --rule <arquivo>: o arquivo da regra, igual nos dois commits")
    if not workdir.is_dir():
        die(f"--cwd {workdir}: pasta não encontrada")
    if common_git_dir(workdir) != common_git_dir(project.root):
        die(f"--cwd {workdir}: é de outro repositório — a prova roda no repositório da spec ou numa worktree dele")
    if relative_rule(rule, (workdir, project.root)):
        die(f"--rule é o caminho a partir da raiz do repositório: use --rule {relative_rule(rule, (workdir, project.root))}")
    code, red_sha, _ = run_git(workdir, "rev-parse", "--verify", "--quiet", "--short", f"{red}^{{commit}}")
    if code != 0:
        die(f"--red {red}: commit não encontrado")
    red_sha, rule = red_sha.strip(), Path(rule).as_posix()
    head_sha, dirty = head_ref(workdir)
    if dirty:
        die(f"há alterações não commitadas em {workdir}: a prova precisa apontar um commit (commite antes, inclusive a spec)")
    if red_sha == head_sha:
        die(f"--red {red} é o próprio HEAD: a prova compara o commit da regra com o da correção")
    if run_git(workdir, "merge-base", "--is-ancestor", red_sha, head_sha)[0] != 0:
        die(f"--red {red} não é ancestral do HEAD {head_sha}: aponte um commit da mesma linha, anterior à correção")
    before, after = (rule_blob(workdir, commit, rule) for commit in (red_sha, head_sha))
    for commit, blob in ((f"--red {red_sha}", before), (f"HEAD {head_sha}", after)):
        if not blob:
            die(f"--rule {rule}: arquivo não existe no {commit} (caminho a partir da raiz do repositório)")
    if before != after:
        die(f"--rule {rule}: a regra mudou entre {red_sha} e {head_sha} — aponte em --red um commit com a regra atual")
    command = project.cfg(key)
    with temp_worktree(project, workdir, red_sha, "sdd-guard-", hooks=False) as folder:
        red_exit, summary = run_shell(command, folder, own_group=True)
    if red_exit == 0:
        die(f"{key} passa no --red {red_sha} ({summary}): a regra não pega o erro")
    if red_exit in NOT_RUN_EXITS or red_exit >= 128 or red_exit < 0:  # negativo: o sinal chegou direto ao processo
        die(f"{key} não rodou até o fim no --red {red_sha} (exit {red_exit}: {summary}): comando que não rodou ou foi morto "
            "por sinal não prova a regra")
    print(f"{key} no --red {red_sha}: exit {red_exit} ({summary})")
    with temp_worktree(project, workdir, head_sha, "sdd-guard-", hooks=False) as folder:
        head_exit, summary = run_shell(command, folder, own_group=True)
    if head_exit != 0:
        die(f"{key} falha no HEAD {head_sha}, num checkout limpo (exit {head_exit}: {summary}): a correção precisa passar na "
            "regra. Se o comando depende de algo que o git ignora, use --proof \"...\"")
    return f"{key}: {red_sha} exit {red_exit} → {head_sha} exit 0 (regra: {rule})"


def cmd_guardrails(project: Project, due_only: bool, as_json: bool):
    warn_guardrail_problems(project)
    pending = {(sid, item["ID"]) for sid, item in pending_findings(project)}
    classes = []
    for name, entries in sorted(findings_by_class(project).items(), key=lambda c: (-len(c[1]), c[0])):
        rows = []
        for sid, item in entries:
            review = item["Revisar em"] if valid_date(item["Revisar em"]) else None
            rows.append({"spec": sid, "id": item["ID"], "severity": item["Severidade"], "guard": item["Destino"] or None,
                         "review_at": review, "due": review is not None and review <= today()})
        rows = [r for r in rows if r["due"]] if due_only else rows
        if rows:
            classes.append({"class": name, "count": len(entries), "findings": rows})
    if as_json:
        print(json.dumps({"classes": classes}, ensure_ascii=False, indent=2))
        return 0
    if not classes:
        print("Nenhuma revisão vencida." if due_only else "Nenhum achado registrado.")
    for c in classes:
        print(f"{c['class']}: {c['count']} {'vez' if c['count'] == 1 else 'vezes'}")
        for r in c["findings"]:
            asks = " — pede destino" if (r["spec"], r["id"]) in pending else ""
            review = f" — revisar em {r['review_at']}{' (vencida)' if r['due'] else ''}" if r["review_at"] else ""
            print(f"  {r['spec']}/{r['id']} {r['severity']} → {r['guard'] or 'sem destino'}{asks}{review}")
    return 0


# ---------------------------------------------------------------- status (process state machine)

def gate_ok(gates: dict, gate: str) -> bool:
    return gates.get(gate, {}).get("status") in ("PASS", "N/A")


def pending_gate(doc: Doc):
    """O primeiro gate depois do G0 que ainda não está PASS nem N/A; None se todos passaram."""
    gates = gate_table(doc) or {}
    return next((g for g in ("G1", "G2", "G3", "G4", "G5", "H2", "G6", "G7") if not gate_ok(gates, g)), None)


def has_checklist(doc: Doc) -> bool:
    return bool(CHECKBOX_RE.search(COMMENT_RE.sub("", doc.section("Checklist") or "")))


def spec_errors(project: Project, doc: Doc) -> list:
    """Os erros que o `validate` aponta nesta spec."""
    only = {doc.id} | ({k.id for k in project.children(doc.id)} if doc.tier == "epic" else set())
    return [m for lvl, s, m in validate(project, only) if lvl == "ERROR" and s == doc.id]


def spec_state(project: Project, doc: Doc):
    """Phases done (8 booleans) and the next mandatory step, derived only from the files."""
    errors = spec_errors(project, doc)
    stops = open_impediments(doc)
    approved = doc.status in APPROVED_PLUS

    if doc.tier == "epic":
        kids = [k for k in project.children(doc.id) if k.status != "deprecated"]
        kid_states = [spec_state(project, k)[0] for k in kids]
        rolled = [bool(kid_states) and all(s[i] for s in kid_states) for i in range(8)]
        done = [True, not errors or approved, approved, approved and rolled[3], rolled[4], rolled[5], rolled[6],
                doc.status == "implemented" and not errors]
    else:
        gates = gate_table(doc) or {}
        done = [True, not errors and gate_ok(gates, "G0") or approved, approved, approved and has_checklist(doc),
                all(gate_ok(gates, g) for g in ("G1", "G2", "G3", "G4")),
                gate_ok(gates, "G5") and gate_ok(gates, "H2"), gate_ok(gates, "G6"),
                doc.status == "implemented" and gate_ok(gates, "G7") and not errors]

    def with_errors(text):
        return text + "".join(f"\n    - {e}" for e in errors[:6]) + ("\n    - …" if len(errors) > 6 else "")

    if doc.status == "deprecated":
        step = "spec cancelada (deprecated) — nada a fazer"
    elif stops:
        step = ("PARADA — resolva antes de qualquer outro passo: "
                + "; ".join(f"{impediment_label(i)}: {i['Descrição']}" for i in stops)
                + f". Depois: `resolve {doc.id} IMP-NN --resolution \"...\"`")
    elif doc.status == "implemented":
        step = with_errors("inconsistente: corrija e rode validate") if errors else "concluída"
    elif doc.status == "proposed":
        if errors:
            step = with_errors(f"SPEC (G0): corrija {len(errors)} erro(s) e rode `validate {doc.id}`")
        elif doc.tier != "epic" and not done[1]:
            step = "SPEC (G0): validate está limpo — registre G0 = PASS com evidência no Registro de Gates"
        else:
            step = f"APPROVAL (H1): apresente o resumo e pergunte exatamente: \"{H1_QUESTION}\""
    elif errors:
        step = with_errors("corrija as inconsistências antes de seguir")
    elif doc.tier == "epic":
        open_kids = [k.id for k in project.children(doc.id) if k.status not in DONE]
        if not open_kids:
            step = "CLOSE: marque os critérios de aceite (cada um provado por teste), escreva o Relatório de Entrega e `set status=implemented`"
        else:
            step = f"acompanhe as filhas ({', '.join(open_kids)}) com `status` e `next`"
    elif not has_checklist(doc):
        step = "PLAN: preencha o Checklist de Implementação (fases começando por testes, + dod_extra) e rode `waves`/`next`/`index`"
    elif doc.status == "approved":
        state, label = readiness(project, doc)
        step = (f"EXECUTE: `set {doc.id} status=in-progress` e despache o Test-writer (references/multi-agent.md)"
                if state == "ready" else f"aguardando: {label}")
    else:
        steps = {
            "G1": f"G1: Test-writer escreve os testes do plano; depois `verify {doc.id}` + resumo das falhas → registre G1",
            "G2": "G2: Implementer faz os testes passarem seguindo o padrão de referência → registre G2 (build + testes: suíte completa ou suítes afetadas)",
            "G3": "G3: rode arch_test → registre G3",
            "G4": f"G4: Reviewer independente (`verify {doc.id}` + veredito) → registre G4",
            "G5": "G5: aguarde a onda; Integrator faz merge, roda todas as suítes e o CI (`pr-check`) → registre G5",
            "H2": H2_STEP,
            "G6": G6_STEP,
            "G7": "CLOSE (G7): Relatório de Entrega com Verificação por teste, docs raiz, CHANGELOG, `set status=implemented`",
        }
        pending = pending_gate(doc)
        step = steps[pending] if pending else f"todos os gates ok — `set {doc.id} status=implemented` e `validate`"
    t = project.tracker()
    if t["provider"] != "none" and doc.status != "deprecated" and not project.external_ref(doc):
        step += f"\n  Board ({t['provider']}): item não vinculado — rode `sync` e execute as operações."
    return done, step


def progress_panel(doc: Doc, done) -> str:
    lines = [f"> **SDD Progress — {doc.id} ({doc.tier} · {doc.type or '?'})**"]
    lines += [f"> [{'x' if ok else ' '}] {i}. {name}" for i, (ok, name) in enumerate(zip(done, PHASES), start=1)]
    return "\n".join(lines)


def cmd_status(project: Project, ids):
    code = status_body(project, ids)
    news = status_news_line(project)  # também quando não há spec aberta (status_body retorna cedo)
    if news:
        print(news)
    return code


def unclosed_specs(project: Project, today: dt.date):
    """(ID, dias desde o G5) das specs não épicas em approved/in-progress com G5 PASS e G7 não PASS."""
    out = []
    for doc in sorted(project.specs.values(), key=lambda d: d.id):
        if doc.tier == "epic" or doc.status not in ("approved", "in-progress"):
            continue
        gates = gate_table(doc) or {}
        g5 = gates.get("G5") or {}
        if g5.get("status") != "PASS" or (gates.get("G7") or {}).get("status") == "PASS":
            continue
        out.append((doc.id, (today - dt.date.fromisoformat(g5["date"])).days if valid_date(g5["date"]) else None))
    return out


def fail_streaks(project: Project):
    """(ID, gate, reprovações seguidas) das specs in-progress com >= 3 reprovações seguidas num gate que não está
    PASS nem N/A na tabela, e sem impedimento `falha` aberto."""
    out = []
    for doc in sorted(project.specs.values(), key=lambda d: d.id):
        if doc.tier == "epic" or doc.status != "in-progress":
            continue
        if any(normalize_imp_type(i["Tipo"]) == "falha" for i in open_impediments(doc)):
            continue
        history = gate_history(doc)
        if not history:
            continue
        gates = gate_table(doc) or {}
        for gate in GATE_ROWS:
            if gate_ok(gates, gate):
                continue  # PASS gravado por versão antiga ou à mão: sem aviso preso
            count = streak_in(history, gate)
            if count >= FAIL_STREAK_LIMIT:
                out.append((doc.id, gate, count))
    return out


def status_body(project: Project, ids, today=None):
    if project.private:
        for warning in spec_root_pending(project.spec_root, project.sync):
            print(f"⚠ {warning}")
    if ids:
        for sid in ids:
            doc = project.specs.get(sid)
            if doc is None:
                die(f"{sid} não encontrada")
            done, step = spec_state(project, doc)
            print(f"{doc.id} — {doc.title} ({doc.tier} · {doc.type or '?'}) — status: {doc.status}\n")
            print(progress_panel(doc, done))
            print(f"\nPróximo passo: {step}\n")
        return 0
    reminder = mandate_reminder(project)
    if reminder:
        print(reminder)
    for path, why in stale_worktrees(project):
        print(f"⚠ worktree esquecida {path}: {why}")
    for path, why in misplaced_worktrees(project):
        print(f"⚠ worktree {path} {why}")
    for sid, days in unclosed_specs(project, today or dt.date.today()):
        print(f"⚠ entregue sem fechar: {sid} — G5 há {'?' if days is None else days} dia(s); "
              f"feche o G7 (Relatório de Entrega)")
    for sid, gate, count in fail_streaks(project):
        print(f"⚠ {sid}: {count} reprovações seguidas em {gate} — `impede {sid} --type falha`")
    gaps = [pid for pid, _, state, _ in pillar_coverage(project) if state == "sem decisão"]
    if gaps:
        print(f"⚠ Pilares sem decisão: {', '.join(gaps)} — rode `pillars`\n")
    open_docs = [d for d in sorted(project.specs.values(), key=lambda d: d.id) if d.status in OPEN]
    if not open_docs:
        print("Nenhuma spec aberta. Novo trabalho: DISCOVER → `new`.")
        return 0
    for doc in open_docs:
        done, step = spec_state(project, doc)
        phase = next((PHASES[i] for i, ok in enumerate(done) if not ok), "—")
        print(f"{doc.id}  {doc.status:<11} {phase:<20} {doc.title}")
        print(f"             → {step.splitlines()[0]}")
    return 0


# ---------------------------------------------------------------- aprovação (H1): resumo, lote e contrato aprovado (SPEC-0128)

# O que a pessoa aprova em cada tier, e por isso entra na impressão digital.
CONTRACT_SECTIONS = {"full": ("Contrato", "Plano de Testes"), "lite": ("Mudança Proposta", "Plano de Testes"),
                     "epic": ("Escopo", "Critérios de Aceite")}
APPROVED_CONTRACT_RE = re.compile(r"sha256:([0-9a-f]{64});emendas=([0-9]{1,6})")
# Código fica inteiro: um `<!--` dentro dele aparece para quem lê.
VISIBLE_RE = re.compile(rf"(?P<code>{FENCE_RE.pattern}|`[^`\n]+`)|{COMMENT_RE.pattern}"
                        r"|(?P<box>^[ \t>]*(?:(?:[-*+]|[0-9]{1,9}[.)])[ \t>]+)+\[)[xX](?=\](?:\s|\Z))", re.DOTALL | re.MULTILINE)
SECTION_NUMBER_RE = re.compile(r"^\d+(?:\.\d+)*[.)]\s+")
APPROVAL_LINK_RE = re.compile(r"https://[^\s/?#@]*\w[^\s/?#@]*(?:[/?#]\S*)?")  # sem usuário nem senha antes do host
# "Aprovado por", já sem acento e em minúsculas: data opcional, o nome e, depois dele, só fim, vírgula, parêntese, travessão ou data.
DATE_PATTERN = r"(?:[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}/[0-9]{1,2}/[0-9]{4})"
APPROVED_CELL = rf"(?:{DATE_PATTERN}\s*(?:[,—–-]\s*)?)?(?P<name>%s)(?:\s*[,(—–].*|\s+(?:-\s+)?{DATE_PATTERN}.*)?"
ANY_NAME = r"[^\W\d_][^,(—–]*?"  # sem `approvers`, qualquer nome vale
AGENT_ROLE = r"(?:architect|arquitet[oa]|agente?)"
NOT_A_NAME_RE = re.compile(rf"\b{AGENT_ROLE}\b|\b(?:sim|ok|aprovad[oa]|n/a|null|nenhum[a]?)\Z|\A\W*\Z")
CELL_LINK_RE = re.compile(r"https?://[^\s,;—–()]*")
NOT_APPROVED_RE = re.compile(r"\?|\b(?:nao\b|recus|reprov|desaprov|rejeit|negad|negou|vetad|vetou|cancel|sem aprov|pendent|pendencia"
                             r"|aguard|falta|conferir|confirmar|em analise|talvez|a definir|tbd\b|not\b|reject|pending"
                             rf"|decidid[oa] pel[oa] {AGENT_ROLE})")
# Invisíveis que o isprintable() deixa passar: a célula mostraria um nome e guardaria outro.
INVISIBLE_RE = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0"
                          "\U00016fe4\U0001d159]"
                          # O seletor ideográfico faz parte de nomes, mas só logo depois de um ideograma.
                          "|(?<![\u3006\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003ffff])[\U000e0100-\U000e01ef]")
# (seção resumida numa linha, seção mostrada em até BRIEF_LINES linhas, título dela no resumo). No lite, o contrato é a mudança.
BRIEF_SECTIONS = {"full": ("Visão Geral", "Contrato", "Contrato"), "lite": ("", "Mudança Proposta", "O que muda"),
                  "epic": ("Visão", "Escopo", "Escopo")}
BRIEF_LINES = 5


def visible(text: str) -> str:
    """O texto sem comentários HTML e com toda caixa desmarcada: nada disso muda o que a pessoa aprovou."""
    return VISIBLE_RE.sub(lambda m: m.group("code") or (f"{m.group('box')} " if m.group("box") else ""), text)


def visible_sections(doc: Doc, keyword: str) -> list:
    """[(título, conteúdo)] das seções com `keyword` no título, como a pessoa as lê."""
    return [(heading, content) for heading, content in parse_sections(visible(doc.body)) if norm(keyword) in norm(heading)]


def visible_section(doc: Doc, keyword: str) -> str:
    return next((content for _, content in visible_sections(doc, keyword)), "")


def contract_digest(doc: Doc) -> str:
    """SHA-256 das seções aprovadas, com o título sem o número. Uma segunda seção com o mesmo nome também conta. Espaço no fim
    e linha vazia, não."""
    parts = []
    for keyword in CONTRACT_SECTIONS[doc.tier]:
        for heading, content in visible_sections(doc, keyword):
            title = SECTION_NUMBER_RE.sub("", heading)
            parts += [f"\0{keyword}\0{title}", *filter(None, (line.rstrip() for line in content.split("\n")))]
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def approved_by_person(cell: str, names: list) -> bool:
    """A célula "Aprovado por" diz que uma pessoa aprovou, no formato de APPROVED_CELL? Com `approvers`, o nome é um deles, inteiro.
    Na dúvida, não: recusa, pendência, agente e caractere invisível não contam."""
    def plain(text):
        return " ".join(re.sub(r"[*`]", " ", norm(text)).split())

    text = plain(cell)
    match = re.fullmatch(APPROVED_CELL % ("|".join(re.escape(plain(name)) for name in names) or ANY_NAME), text)
    if not match or not cell.isprintable() or INVISIBLE_RE.search(cell):
        return False
    # O nome declarado pode conter uma dessas palavras ("Pierre Cancelier"), e o endereço do comentário também.
    note = CELL_LINK_RE.sub(" ", text[match.end("name"):] if names else text)
    return not NOT_APPROVED_RE.search(note) and not NOT_A_NAME_RE.search(CELL_LINK_RE.sub(" ", match.group("name")).rstrip())


def approved_amendments(project: Project, doc: Doc) -> int:
    """Quantas linhas de Emendas uma pessoa aprovou. Linha com colunas a mais ou a menos não conta: a célula seria outra."""
    names, problems = approver_settings(project)
    count = 0
    for header, rows in parse_tables(FENCE_RE.sub("", visible_section(doc, "Emendas"))):
        cols = [norm(c) for c in header]
        if not problems and "aprovado por" in cols:
            count += sum(len(row) == len(cols) and approved_by_person(row[cols.index("aprovado por")], names) for row in rows)
    return count


def contract_record(project: Project, doc: Doc) -> str:
    """O valor de `approved_contract`: a impressão digital e quantas emendas aprovadas já estão nela."""
    return f"sha256:{contract_digest(doc)};emendas={approved_amendments(project, doc)}"


APPROVED_FORMAT = "\"Aprovado por\" no formato `nome, data` (recusa, pendência e agente não contam)"


def contract_problem(project: Project, doc: Doc) -> str:
    """Por que o contrato não é o que a pessoa aprovou; "" = é, ou a spec não tem `approved_contract`."""
    written = approval_fields(doc)["approved_contract"]
    if doc.status not in APPROVED_PLUS or not written:
        return ""
    record = APPROVED_CONTRACT_RE.fullmatch(doc.scalar("approved_contract"))
    if doc.tier not in TIERS:
        return f"tier inválido '{doc.tier}': não dá para conferir o contrato aprovado"
    if written > 1 or not record:
        return "approved_contract malformado: é gravado só pelo `approve`; recupere o valor no histórico do git"
    if contract_digest(doc) == record.group(1) or approved_amendments(project, doc) > int(record.group(2)):
        return ""
    return ("contrato ou plano de testes mudou depois do H1, sem emenda aprovada: desfaça a mudança, ou registre a linha em "
            f"Emendas, com {APPROVED_FORMAT}, e rode `approve {doc.id}`")


def h1_problem(project: Project, doc: Doc) -> str:
    """Por que o `approve` recusaria dar o H1 a esta spec; "" = ela só espera a pessoa."""
    return g0_problem(project, doc) or record_problem(project, doc, approved_doc(project, doc, "pessoa", "chat"), "pessoa", "chat")


def g0_problem(project: Project, doc: Doc) -> str:
    """Por que a spec não espera o H1; "" = proposta, sem impedimento e com G0 PASS. O G0 do épico é o `validate`."""
    damage = damaged_approval(doc)
    if damage:
        return damage
    if doc.status != "proposed":
        return f"não espera o H1 (status: {doc.status or 'vazio'})"
    stops = open_impediments(doc)
    if stops:
        return f"impedimento aberto: {', '.join(i['ID'] for i in stops)}"
    errors = spec_errors(project, doc)
    if errors:
        return f"sem G0: o `validate` aponta {len(errors)} erro(s), como: {errors[0]}"
    if not passed_g0(project, doc):
        return "sem G0 = PASS no Registro de Gates"
    return ""


def approval_problem(project: Project, doc: Doc) -> str:
    """Por que o `approve` não pode registrar esta spec; "" = pode: espera o H1, ou tem emenda aprovada ainda não registrada."""
    if damaged_approval(doc) or doc.status not in APPROVED_PLUS:
        return g0_problem(project, doc)
    if doc.tier not in TIERS:
        return f"tier inválido '{doc.tier}'"
    if not approval_fields(doc)["approved_contract"]:
        return "já aprovada, sem approved_contract: não dá para saber o que mudou desde o H1"
    record = APPROVED_CONTRACT_RE.fullmatch(doc.scalar("approved_contract"))
    if not record:
        return contract_problem(project, doc)
    if approved_amendments(project, doc) <= int(record.group(2)):
        return f"já aprovada, e nenhuma linha nova de Emendas tem {APPROVED_FORMAT}"
    return ""


def approver_name(project: Project, by: str) -> str:
    """O nome de quem respondeu; com `approvers`, só um deles."""
    name = person_name(by)
    names, problems = approver_settings(project)
    if problems:
        die("configuração inválida: " + "; ".join(problems))
    if names and name not in names:
        die(f"{quoted(name)} não está em approvers, no sdd-config ({', '.join(map(quoted, names))})")
    return name


def check_via(via: str):
    if via != "chat" and not (via.isprintable() and APPROVAL_LINK_RE.fullmatch(via)):
        die("--via precisa dizer onde a pessoa aprovou: chat, ou o link https:// do comentário")


def cmd_approve(project: Project, ids, by: str, via: str) -> int:
    """Registra o H1, ou a emenda aprovada, que uma pessoa já deu. Uma spec que não pode impede o lote inteiro."""
    name = approver_name(project, by)
    check_via(via)
    refused = [f"{sid}: repetida no lote" for sid, count in Counter(ids).items() if count > 1]
    for sid in dict.fromkeys(ids):
        doc = project.specs.get(sid) if SPEC_ID_RE.match(sid) else None
        problem = approval_problem(project, doc) if doc else "spec não encontrada"
        refused += [f"{sid}: {problem}"] if problem else []
    approved = {}
    for sid in () if refused else ids:  # em memória, para conferir o lote já aprovado antes de gravar
        approved[sid] = approved_doc(project, project.specs[sid], name, via)
        problem = record_problem(project, project.specs[sid], approved[sid], name, via)
        refused += [f"{sid}: {problem}"] if problem else []
    if refused:
        die("nada foi aprovado. " + "; ".join(map(printable, refused)))
    write_all(project, {doc.path: doc.text for doc in approved.values()})
    for sid, doc in ((sid, project.specs[sid]) for sid in ids):
        print(f"{sid}: aprovada por {name} em {today()}, via {via}" if doc.status == "proposed" else
              f"{sid}: emenda registrada; o contrato aprovado agora é o atual")
    adrs = list(dict.fromkeys(adr.id for sid in ids for adr in new_adrs(project, project.specs[sid])))
    if adrs:
        print(f"ADRs ainda propostos: {', '.join(adrs)}. Se a pessoa os aprovou junto: `set {' '.join(adrs)} status=accepted`")
    return 0


def approved_doc(project: Project, doc: Doc, name: str, via: str) -> Doc:
    """A spec com a aprovação registrada, ainda só em memória. A emenda não muda o status nem quem deu o H1."""
    fields = {"approved_contract": contract_record(project, doc)}
    if doc.status == "proposed":
        fields = {"status": "approved", "approved_by": name, "approved_at": today(), "approved_via": via, **fields}
    text = doc.text
    for key, value in fields.items():
        text = set_meta(text, key, value)
    return Doc(doc.path, text)


def record_problem(project: Project, old: Doc, doc: Doc, name: str, via: str) -> str:
    """O que há de errado em `doc`, que é a spec `old` já com a aprovação registrada; "" = nada."""
    if damaged_approval(doc) or not has_h1(doc) or old.status == "proposed" and (
            (doc.scalar("approved_by"), doc.scalar("approved_via")) != (name, via)):
        return "o frontmatter não guarda essa aprovação como foi dada (confira --by, --via e os campos approved_*)"
    project.specs[old.id] = doc
    try:
        errors = spec_errors(project, doc)
    finally:
        project.specs[old.id] = old
    return f"aprovada, o `validate` a reprovaria: {errors[0]}" if errors else ""


def with_line_endings(text: str, before) -> str:
    """O texto com o fim de linha que o arquivo já usava: a leitura troca CRLF por LF. Onde o sistema já grava CRLF, nada a fazer."""
    crlf = (before or b"").count(b"\r\n")
    return text.replace("\n", "\r\n") if os.linesep == "\n" and crlf * 2 > (before or b"").count(b"\n") else text


def write_all(project: Project, texts: dict, unchanged="nada foi aprovado"):
    """Grava {arquivo: texto}: ou todos, ou nenhum. `unchanged`: o que a pessoa lê quando não deu."""
    for path in texts:
        check_writable(project, path)
    before, reason, written = {path: file_bytes(path) for path in texts}, "", False
    try:
        with exit_on_signals():
            for path, text in texts.items():
                path.write_text(with_line_endings(text, before[path]), encoding="utf-8")
            written = True
    except OSError as error:
        reason = error.strerror
    finally:
        if not written:
            with hold_signals():
                for path, content in before.items():
                    try:
                        path.write_bytes(content)
                    except OSError as error:
                        print(f"erro: {project.rel(path)} não voltou ao que era ({error.strerror}): confira com `git diff`",
                              file=sys.stderr)
    if not written:
        die(f"não deu para gravar, e {unchanged}: {reason}")


def new_adrs(project: Project, doc: Doc) -> list:
    """Os ADRs da spec que ainda esperam a decisão da pessoa."""
    return [project.adrs[aid] for aid in doc.list("adrs") if aid in project.adrs and project.adrs[aid].status == "proposed"]


def cmd_brief(project: Project, ids) -> int:
    """O que a pessoa precisa para decidir o H1, curto o bastante para o celular. Só lê."""
    unknown = [sid for sid in ids if sid not in project.specs]
    if unknown:
        die(f"spec não encontrada: {printable(', '.join(unknown))}")
    blocked = approver_settings(project)[1]  # com `approvers` malformado, o `approve` recusaria todas
    problems = {sid: h1_problem(project, project.specs[sid]) or "; ".join(blocked) for sid in ids or sorted(project.specs)
                if ids or project.specs[sid].status == "proposed"}
    waiting = [sid for sid, problem in problems.items() if not problem]
    print(f"{len(waiting)} spec(s) à espera do H1" if waiting else "Nenhuma spec à espera do H1.")
    for sid in waiting:
        print("\n" + "\n".join(brief_block(project, project.specs[sid])))
    for sid, problem in problems.items():
        if problem and (ids or passed_g0(project, project.specs[sid])):  # rascunho só aparece quando a pessoa pergunta por ele
            print(f"\n{sid}, sem resumo: {short(problem)}")
    return 0


def passed_g0(project: Project, doc: Doc) -> bool:
    if doc.tier == "epic":
        return not spec_errors(project, doc)
    return (gate_table(doc) or {}).get("G0", {}).get("status") == "PASS"


def short(text: str, limit: int = 200) -> str:
    """Texto da spec numa linha só, sem caractere de controle e cortado em `limit`."""
    text = printable(" ".join(text.split()))
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def opening_lines(doc: Doc, keyword: str) -> list:
    """As linhas da seção até a primeira subseção, sem as vazias e sem as cercas dos blocos de código."""
    lines, fence = [], ""
    for line in visible_section(doc, keyword).split("\n"):
        before, fence = fence, fence_after(line, fence)
        if before != fence:
            continue
        if line.startswith("### ") and not fence:
            break
        if line.strip():
            lines.append(line.rstrip())
    return lines


def brief_block(project: Project, doc: Doc) -> list:
    """O resumo de uma spec. Toda linha tirada dela leva um prefixo: não imita o título de outra nem outro campo."""
    what, contract, label = BRIEF_SECTIONS[doc.tier]
    kind = " · ".join(filter(None, (doc.tier, doc.type, doc.scalar("size"))))
    out = [f"{doc.id} — {short(doc.title)} ({short(kind)})"]
    if what:
        out.append(f"  O que muda: {short(' '.join(opening_lines(doc, what)), 400)}")
    lines = opening_lines(doc, contract)
    shown = [printable(line.expandtabs(4)) for line in lines[:BRIEF_LINES]]
    out.append(f"  {label}{f' ({len(shown)} de {len(lines)} linhas)' if len(lines) > len(shown) else ''}:")
    out += [f"    | {line if len(line) <= 300 else line[:299] + '…'}" for line in shown]
    if doc.tier == "epic":
        out.append(f"  Testes: no plano de cada filha ({len(project.children(doc.id))})")
    else:
        tests = plan_test_ids(doc)
        levels = Counter(tid.split("-")[0] for tid in tests)
        out.append(f"  Testes: {len(tests)} ({', '.join(f'{count} {level}' for level, count in levels.items())})")
    adrs = "; ".join(f"{adr.id} {short(adr.title, 80)}" for adr in new_adrs(project, doc))
    return [*out, f"  Riscos: {short(brief_risks(doc), 400)}", f"  ADRs novos: {adrs or 'nenhum'}"]


def brief_risks(doc: Doc) -> str:
    """A seção Riscos; sem ela, o que a spec declara de sensível, a quebra de contrato e como desfazer."""
    written = [re.sub(r"^\s*[-*] ", "", line) for line in opening_lines(doc, "Riscos")]
    if written:
        return "; ".join(written)
    sensitive = ", ".join(item for item in doc.list("security") if item != "none")
    rollback = labeled_line(doc, "Plano de Rollout" if doc.tier == "full" else "Mudança Proposta", "Rollback")
    parts = (("mexe com ", sensitive), ("quebra: ", doc.scalar("breaking")), ("para desfazer: ", rollback))
    return "; ".join(label + value for label, value in parts if value) or "nenhum declarado"


# ---------------------------------------------------------------- mandato: trabalho sem a pessoa por perto (SPEC-0127)

MANDATE_ID_RE = re.compile(r"MAND-(\d{4,})")
MANDATE_LIMIT = dt.timedelta(hours=24)
MANDATE_ALLOW = ("merge",)
MANDATE_NEVER = "H1, produção, gastos, apagar dados e credenciais"
MANDATE_FIELDS = ("id", "granted_by", "granted_at", "until", "scope", "objective", "rule", "allow", "doubt_sources", "status")
MANDATE_END_FIELDS = ("stopped_by", "stopped_at")
MANDATE_BODY = f"""
Autorização para o agente trabalhar sem a pessoa por perto, gravada por `mandate start`. Não edite: um campo fora do formato
torna o mandato ilegível, e o trabalho para. Nunca libera: {MANDATE_NEVER}.
Para encerrar antes do prazo: `mandate stop --by <nome>`.
"""
NO_MANDATE = "nenhum mandato: só uma pessoa autoriza, com `mandate start`"
NO_H1 = "sem H1: falta a aprovação de uma pessoa"
NO_MERGE_GATES = "o merge é da pessoa, porque o G5 ou o H2 está em N/A; feito o merge, falta registrar o G6"
NO_H2 = "espera o H2: a integração precisa da aprovação de uma pessoa"
MANDATE_STOP_EXIT = 3
CONFLICT_RE = re.compile(r"^(?:<{7}|>{7})", re.MULTILINE)
# Uma worktree na saída sem -z. Fora deste formato, o caminho tem quebra de linha e não dá para saber onde ele termina.
WORKTREE_BLOCK_RE = re.compile(r"worktree .+\n(?:bare|HEAD [0-9a-f]+(?:\n(?:branch .+|detached))?)"
                               r"(?:\nlocked(?: .*)?)?(?:\nprunable(?: .*)?)?\n?")
APPROVAL_FIELD_RE = re.compile(r"^\s*[\"']?(status|approved_(?:by|at|via|contract))[\"']?\s*:")


def printable(text: str) -> str:
    """Quebra de linha, cor de terminal e caractere invisível viram escapes, como no JSON."""
    return "".join(c if c.isprintable() else json.dumps(c)[1:-1] for c in text)


def quoted(text: str) -> str:
    """Texto da pessoa entre aspas e numa linha só, no arquivo e na tela: não vira outro campo nem imita outra linha."""
    return printable(json.dumps(text, ensure_ascii=False))


def parse_instant(value):
    """Data e hora com fuso, em UTC; None se faltar o fuso ou se não for uma data."""
    try:
        instant = dt.datetime.fromisoformat(re.sub(r"[zZ]$", "+00:00", value.strip()))
        return instant.astimezone(dt.timezone.utc) if instant.tzinfo else None
    except (AttributeError, ValueError, OverflowError):  # não é texto, não é data, sai do calendário ao mudar de fuso
        return None


def instant_text(instant: dt.datetime) -> str:
    """No fuso da máquina, que é o de quem lê."""
    return instant.astimezone().isoformat(sep=" ", timespec="seconds")


def read_mandate(path: Path, clock: dt.datetime) -> dict:
    """Os campos do mandato, com as datas já convertidas. ValueError diz por que o arquivo não vale: na dúvida, não vale."""
    text = path.read_text(encoding="utf-8")
    front, body = split_frontmatter(text)
    if front is None:
        raise ValueError("sem frontmatter completo")
    if CONFLICT_RE.search(text):
        raise ValueError("conflito de merge")
    lines = [line for line in front.splitlines() if line.strip()]
    keys = [YAML_KEY_RE.match(line) for line in lines]
    unread = next((line for line, key in zip(lines, keys) if not key or unread_block_lines([line], 0)), None)
    if unread is not None:
        raise ValueError(f"linha não reconhecida: {quoted(unread[:60])}")
    names = [key.group(1) for key in keys]
    fields = parse_yaml_subset(front)
    known = MANDATE_FIELDS + (MANDATE_END_FIELDS if fields.get("status") == "stopped" else ())
    wrong = [n for n in MANDATE_FIELDS if n not in names] + [n for n in names if n not in known or names.count(n) > 1]
    if wrong:
        raise ValueError(f"campo faltando, repetido ou desconhecido: {', '.join(dict.fromkeys(wrong))}")
    fields.update(granted_at=parse_instant(fields["granted_at"]), until=parse_instant(fields["until"]))
    problem = mandate_problem(path, fields, clock)
    if problem:
        raise ValueError(problem)
    return {**fields, "path": path, "decisions": read_decisions(body)}


def mandate_problem(path: Path, fields: dict, clock: dt.datetime) -> str:
    """O primeiro valor que não vale num mandato com todos os campos; "" = todos valem."""
    if fields["id"] != path.stem or not MANDATE_ID_RE.fullmatch(path.stem):
        return "id diferente do nome do arquivo"
    if any(not isinstance(fields[name], str) or not fields[name].strip() for name in ("granted_by", "objective")):
        return "granted_by ou objective vazio"
    if not isinstance(fields["rule"], str):
        return "rule precisa ser um texto"
    if fields["granted_at"] is None or fields["until"] is None:
        return "granted_at ou until não é data e hora com fuso"
    if fields["granted_at"] > clock:
        return "granted_at no futuro"
    if not dt.timedelta(0) < fields["until"] - fields["granted_at"] <= MANDATE_LIMIT:
        return "o prazo passa de 24 h ou vem antes do início"
    scope = fields["scope"]
    if not isinstance(scope, list) or not scope or not all(isinstance(s, str) and SPEC_ID_RE.match(s) for s in scope):
        return "scope precisa ser uma lista de SPEC-NNNN"
    if not isinstance(fields["allow"], list) or any(item not in MANDATE_ALLOW for item in fields["allow"]):
        return f"allow só aceita {', '.join(MANDATE_ALLOW)}"
    if doubt_sources_problem(fields["doubt_sources"]):
        return f"doubt_sources: {doubt_sources_problem(fields['doubt_sources'])}"
    return "" if fields["status"] in ("active", "stopped") else f"status '{fields['status']}' desconhecido"


def mandate_number(name: str) -> int:
    match = MANDATE_ID_RE.match(name)
    return int(match.group(1)) if match else 0


def mandate_files(folder: Path) -> list:
    """Os arquivos da pasta de mandatos, do mais antigo para o mais novo. OSError se ela existe e não pode ser lida."""
    try:
        names = os.listdir(folder)  # o glob esconderia a falta de permissão
    except FileNotFoundError:
        return []
    names = [name for name in names if name.endswith(".md") and name not in ("INDEX.md", "README.md")]
    return [folder / name for name in sorted(names, key=lambda name: (mandate_number(name), name))]


def load_mandates(folder: Path, clock: dt.datetime) -> dict:
    """mandates: os lidos; active: os ativos entre eles; problems: com qualquer um, nenhum mandato da pasta vale;
    unread: os problemas de acesso, em que não dá para saber se há mandato ativo."""
    found = {"mandates": [], "problems": [], "unread": []}
    try:
        paths = mandate_files(folder)
    except OSError as error:
        paths = []
        found["unread"].append(printable(f"pasta de mandatos ilegível, {folder}: {error.strerror}"))
    for path in paths:
        try:
            found["mandates"].append(read_mandate(path, clock))
        except OSError as error:
            found["unread"].append(printable(f"mandato ilegível, {path}: {error.strerror}"))
        except ValueError as error:
            found["problems"].append(printable(f"mandato ilegível, {path}: {error}"))
    active = found["active"] = [m for m in found["mandates"] if m["status"] == "active" and clock < m["until"]]
    if len(active) > 1:
        found["problems"].append(f"mais de um mandato ativo: {', '.join(m['id'] for m in active)}")
    found["problems"] += found["unread"]
    return found


def listed_worktrees(root: Path):
    """([linhas do git sobre cada worktree], problemas), a principal primeiro. O caminho vem inteiro, sem aparar."""
    code, out, _ = run_git(root, "worktree", "list", "--porcelain", "-z", **GIT_PATHS)
    if code == 0:
        return [block.split("\0") for block in out.split("\0\0") if block], []
    code, out, error = run_git(root, "worktree", "list", "--porcelain", **GIT_PATHS)  # git anterior ao 2.36, sem o -z
    if code != 0:
        return [], [f"outras worktrees não conferidas, `git worktree list` falhou: {error.strip()}"]
    blocks = [block for block in out.split("\n\n") if block]
    unsafe = [block for block in blocks if not WORKTREE_BLOCK_RE.fullmatch(block)]
    return ([block.split("\n") for block in blocks if block not in unsafe],
            [f"worktree não conferida, caminho com quebra de linha: {block}" for block in unsafe])


def is_worktree(path: Path, repository: Path) -> bool:
    """A pasta existe, e o git a reconhece como a raiz de uma worktree deste repositório?"""
    try:
        return git_path(path, "--git-common-dir") == repository and git_path(path, "--show-toplevel") == Path(os.path.realpath(path))
    except OSError:
        return False


def is_missing(path: Path) -> bool:
    try:
        path.lstat()
        return False
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False


def main_worktree(root: Path, listed: Path, repository: Path) -> Path:
    """O checkout principal. Com a pasta do git separada, o git lista essa pasta no lugar dele."""
    if is_worktree(listed, repository):
        return listed
    try:
        return main_checkout(git_path(root, "--show-toplevel") or root)
    except (OSError, RuntimeError, ValueError):  # RuntimeError: laço de links no resolve(), até o Python 3.12
        return listed


def worktree_roots(root: Path):
    """(raízes das worktrees do repositório, o que não deu para conferir). Só fica de fora, sem aviso, a que não existe mais
    e o git marca para limpeza, e o repositório principal sem arquivos (bare)."""
    repository = common_git_dir(root)
    if repository is None:
        broken = any(os.path.lexists(folder / ".git") for folder in (root, *root.parents))
        return [], [f"outras worktrees não conferidas: o git não reconhece {root}"] if broken else []
    entries, problems = listed_worktrees(root)
    roots = []
    for number, (first, *marks) in enumerate(entries):
        listed = path = Path(first[len("worktree "):])
        if "bare" in marks:
            continue
        if number == 0:
            path = main_worktree(root, listed, repository)
        if is_worktree(path, repository):
            roots.append(path)
        elif not (is_missing(path) and any(mark.startswith("prunable") for mark in marks)):
            what = "checkout principal não conferido" if number == 0 else "worktree não conferida"
            problems.append(f"{what}, {listed}: a pasta não pode ser lida ou o git não a reconhece; se existe, rode "
                            "`mandate stop` nela")
    return roots, problems


def mandate_folders(project: Project):
    """(pastas de mandatos deste projeto em todas as worktrees, a atual primeiro; o que não deu para conferir). No modo
    privado, só há uma pasta."""
    if project.private:
        return [project.mandates_dir], []
    roots, problems = worktree_roots(project.root)
    subfolder = run_git(project.root, "rev-parse", "--show-prefix", **GIT_PATHS)[1].removesuffix("\n")
    folders = {}
    for folder in [project.mandates_dir, *(root / subfolder / "docs" / "mandates" for root in roots)]:
        folders.setdefault(os.path.realpath(folder), folder)
    return list(folders.values()), [printable(problem) for problem in problems]


def load_everywhere(project: Project, clock: dt.datetime) -> dict:
    """O load_mandates somado de todas as worktrees; a que não deu para conferir conta como problema de acesso."""
    try:
        folders, unchecked = mandate_folders(project)
    except OSError as error:  # sem o programa git
        folders, unchecked = [project.mandates_dir], [f"outras worktrees não conferidas: {error.strerror}"]
    found = [load_mandates(folder, clock) for folder in folders]
    found.append({"mandates": [], "active": [], "problems": unchecked, "unread": unchecked})
    return {key: [item for one in found for item in one[key]] for key in found[0]}


def current_mandate(project: Project, clock: dt.datetime):
    """(mandato ativo, "", "") ou (None, motivo, explicação). Só a worktree atual conta."""
    found = load_mandates(project.mandates_dir, clock)
    if found["problems"]:
        return None, "none", "; ".join(found["problems"])
    if found["active"]:
        return found["active"][0], "", ""
    if not found["mandates"]:
        return None, "none", NO_MANDATE
    last = found["mandates"][-1]
    if last["status"] == "stopped":
        by = f" por {quoted(last['stopped_by'])}" if last.get("stopped_by") else ""
        return None, "stopped", f"mandato {last['id']} encerrado{by}"
    return None, "expired", f"mandato {last['id']} venceu em {instant_text(last['until'])}"


def time_left(mandate: dict, clock: dt.datetime) -> str:
    minutes = int((mandate["until"] - clock).total_seconds() // 60)
    return f"faltam {minutes // 60}h{minutes % 60:02d}"


def mandate_reminder(project: Project) -> str:
    """A linha do mandato no `status` geral; "" sem mandato ou com o último encerrado por uma pessoa."""
    clock = now()
    mandate, reason, detail = current_mandate(project, clock)
    if mandate:
        return (f"Mandato {mandate['id']} ativo até {instant_text(mandate['until'])} ({time_left(mandate, clock)}): rode "
                "`mandate next` antes de cada passo")
    return "" if reason == "stopped" or detail == NO_MANDATE else f"⚠ {detail}: sem autorização para trabalhar sozinho"


def has_h1(doc: Doc) -> bool:
    by = doc.scalar("approved_by").lower()
    return doc.status in APPROVED_PLUS and by not in ("", "null", "~") and valid_date(doc.scalar("approved_at"))


def approval_fields(doc: Doc) -> Counter:
    """Quantas vezes cada campo da aprovação está escrito no frontmatter, mesmo onde o leitor de YAML não o leria."""
    lines = (split_frontmatter(doc.text)[0] or "").splitlines()
    return Counter(m.group(1) for m in map(APPROVAL_FIELD_RE.match, lines) if m)


def damaged_approval(doc: Doc) -> str:
    """Por que não dá para confiar no status e no H1 da spec; "" = dá. O leitor ficaria com o último valor, sem aviso."""
    if CONFLICT_RE.search(doc.text):
        return f"conflito de merge em {doc.path.name}"
    repeated = [name for name, count in approval_fields(doc).items() if count > 1]
    return f"campo repetido em {doc.path.name}: {', '.join(repeated)}" if repeated else ""


def sharing_files(project: Project, doc: Doc, scope) -> list:
    """Specs em andamento, com arquivos em comum, que vêm antes desta. Entre duas em andamento no escopo, a de menor ID."""
    return [o.id for o in sorted(project.specs.values(), key=lambda d: d.id)
            if o.status == "in-progress" and o.tier != "epic" and o.id != doc.id
            and not (doc.status == "in-progress" and o.id in scope and doc.id < o.id) and touches_overlap(doc, o)]


def failed_gate(doc: Doc) -> str:
    """O gate com reprovações seguidas demais desde a última retomada, e o que fazer; "" = nenhum."""
    history, gates = gate_history(doc), gate_table(doc) or {}
    for gate in GATE_ROWS:
        fails = attempts_since_resume(history, gate)
        if fails >= FAIL_STREAK_LIMIT and not gate_ok(gates, gate):
            return f"{fails} reprovações seguidas em {gate}: registre `impede {doc.id} --type falha` e aguarde a resolução"
    return ""


def skip_reason(project: Project, doc: Doc, scope, plan) -> str:
    """Por que uma spec do escopo não pode andar sem a pessoa; "" = pode, ou já foi entregue. Na dúvida, não pode."""
    damage = damaged_approval(doc)
    if damage or doc.status in DONE:
        return damage
    epic = project.specs.get(doc.scalar("parent"))
    stops = [(item, "") for item in open_impediments(doc)]
    stops += [(item, f" no épico {epic.id}") for item in (open_impediments(epic) if epic else [])]
    if stops:
        return "; ".join(f"{i['ID']} aberto{where} ({i['Tipo']} → {i['Responsável'] or '?'}): {i['Descrição']}" for i, where in stops)
    if open_questions(doc):
        return f"{len(open_questions(doc))} questão(ões) em aberto: a resposta é de uma pessoa"
    if not has_h1(doc):
        return failed_gate(doc) or NO_H1
    changed = contract_problem(project, doc)
    if changed:
        return changed
    if doc.tier == "epic":
        return ""
    if failed_gate(doc):
        return failed_gate(doc)
    if doc.status == "approved":
        damaged = [dep for dep in doc.list("depends_on") if dep in project.specs and damaged_approval(project.specs[dep])]
        if damaged:
            return f"depende de spec com conflito de merge ou campo repetido: {', '.join(damaged)}"
        state, label = readiness(project, doc)
        if state != "ready":
            return label
    elif pending_gate(doc) == "H2" and not (
            h2_automatic(project) and gate_table(doc)["G5"]["status"] == "PASS"):
        return NO_H2
    if plan is None:
        return "ciclo em depends_on impede o planejamento: " + "; ".join(" → ".join(c) for c in find_cycles(project))
    others = sharing_files(project, doc, scope)
    return f"arquivos em comum com {', '.join(others)}, em andamento" if others else ""


def check_note(project: Project):
    """Onde fica a anotação de "conferi as aprovações": na pasta do git desta worktree, fora da árvore; None sem git."""
    try:
        folder = git_path(project.spec_root if project.private else project.root, "--git-dir")
    except OSError:  # sem o programa git
        return None
    return folder / "sdd" / "approvals-checked.json" if folder else None


def checked_wait(mandate: dict, waiting: list) -> dict:
    """O que a conferência cobre: este mandato (o número pode ser reusado, o horário não) e exatamente estas specs."""
    return {"mandate": os.path.realpath(mandate["path"]), "granted_at": mandate["granted_at"].isoformat(), "specs": waiting}


def already_checked(project: Project, mandate: dict, waiting: list, clock: dt.datetime) -> bool:
    """As aprovações desta espera já foram conferidas dentro do prazo? Na dúvida, não: conferir de novo é barato."""
    path = check_note(project)
    try:
        note = json.loads(path.read_text(encoding="utf-8")) if path else None
    except (OSError, ValueError, RecursionError):
        return False
    if not isinstance(note, dict):
        return False
    at = parse_instant(note.pop("at", None))
    return (note == checked_wait(mandate, waiting) and at is not None
            and at <= clock < at + dt.timedelta(minutes=recheck_minutes(project)[0]))


def note_check(project: Project, mandate: dict, waiting: list, clock: dt.datetime, keep: bool) -> str:
    """Anota a conferência; ver save_note."""
    return save_note(check_note(project), json.dumps({**checked_wait(mandate, waiting), "at": clock.isoformat()}), keep)


def save_note(path, note: str, keep: bool) -> str:
    """Grava a anotação e devolve por que não deu; "" = deu. Com `keep` falso, só descobre se daria, gravando de verdade (disco
    cheio e ambiente restrito não aparecem nas permissões) e sem deixar nada."""
    if path is None:
        return "sem repositório git"
    if os.path.isdir(path):  # o is_dir() do Path levanta exceção numa pasta sem acesso
        return f"{path.name} é uma pasta"
    problem = ""
    for _ in range(NOTE_ATTEMPTS):
        try:
            write_note(path, note, keep)
            return ""
        except (FileNotFoundError, FileExistsError) as error:  # outro comando criou ou apagou a pasta neste instante
            problem = error.strerror or str(error)
        except OSError as error:
            return error.strerror or str(error)
    return problem


NOTE_ATTEMPTS = 20  # com limite: `sdd` como arquivo ou link quebrado falha sempre do mesmo jeito


def write_note(path: Path, note: str, keep: bool):
    """Grava a anotação de uma vez só. Com `keep` falso, desfaz o que gravou."""
    temp, new_folder = None, not path.parent.exists()
    try:
        path.parent.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as file:
            temp = Path(file.name)
            file.write(note)
        if keep:
            os.replace(temp, path)
    finally:
        with suppress(OSError):
            if temp:
                temp.unlink(missing_ok=True)
            if new_folder:
                path.parent.rmdir()  # com a anotação dentro, não sai


def mandate_wait(project: Project, mandate: dict, plan, skipped: list, clock: dt.datetime, checked: bool) -> dict:
    """Sem spec aprovada pronta: conferir as aprovações, escrever um rascunho do escopo ou, sem nada disso, parar."""
    pending = [doc for doc in (project.specs.get(i["spec"]) for i in skipped if i["why"] == NO_H1) if doc.status == "proposed"]
    problems = {doc.id: h1_problem(project, doc) for doc in pending}
    waiting = sorted(sid for sid, problem in problems.items() if not problem)
    drafts = [doc for doc in pending if problems[doc.id]]
    ids, wait = ", ".join(waiting), ""
    blocked = "; ".join(approver_settings(project)[1])
    if waiting and blocked:
        wait = f"; esperam o H1: {ids}, mas o `approve` recusaria todas: {blocked}"
    elif waiting:
        wait = f"; esperam o H1: {ids}"
        if checked or not already_checked(project, mandate, waiting, clock):
            unsaved = note_check(project, mandate, waiting, clock, keep=checked)
            if not unsaved and not checked:
                return {"kind": "check_approvals", "spec": waiting[0], "step": (
                    f"APPROVAL (H1): {ids} — confira se a pessoa já aprovou, onde a h1_policy manda (references/approvals/). Aprovou: "
                    "`approve <specs> --by <nome> --via <chat ou link>`. Não há aprovação nova: `mandate next --approvals-checked`. "
                    "Nunca aprove por ela")}
            if unsaved:  # pedir a conferência aqui a repetiria para sempre
                wait += f". A conferência das aprovações não pôde ser anotada ({printable(unsaved)}): confira uma vez, antes de parar"
    if drafts:
        doc = min(drafts, key=lambda d: (plan[0].get(d.id, 0) if plan else 0, d.id))
        record = "" if doc.tier == "epic" else " e registre o G0 = PASS"
        return {"kind": "write_spec", "spec": doc.id, "step": (
            f"SPEC (G0): escreva {doc.id} até o `validate {doc.id}` sair limpo{record}. Pare aí e nunca a aprove: o H1 é de uma "
            f"pessoa. Dúvida que só ela responde vai para Questões em Aberto. Falta agora: {short(problems[doc.id], 400)}{wait}")}
    return {"action": "stop", "reason": "no_work",
            "detail": f"{mandate['id']}: nenhuma spec do escopo pode andar sem a pessoa{wait}"}


def scope_work(project: Project, mandate: dict, plan, found) -> tuple:
    """(specs do escopo que podem andar, [{spec, why}] das puladas). `found`: os mandatos de todas as worktrees, quando o merge está
    liberado (merge_allowed); None = o merge é da pessoa."""
    scope, ready, skipped = list(dict.fromkeys(mandate["scope"])), [], []
    decisions = known_decisions(found) if found else []
    for sid in scope:
        doc = project.specs.get(sid)
        why = skip_reason(project, doc, scope, plan) if doc is not None else "spec não encontrada"
        if found and not why and at_merge(project, doc):
            why = merge_problem(project, doc, decisions, found["problems"])
        if why:
            skipped.append({"spec": sid, "why": why})
        elif doc.tier != "epic" and doc.status not in DONE:  # o trabalho do épico são as filhas; fechar o épico fica com a pessoa
            ready.append(doc)
    return ready, skipped


def work_step(project: Project, doc: Doc, merge: bool) -> str:
    """O passo do `status` para uma spec que pode andar. O skip_reason só deixa passar o H2 automático: em vez da pergunta, o comando
    que o registra. Com o merge liberado, ele vem antes do G6."""
    step = spec_state(project, doc)[1].replace(H2_STEP, f"H2: política auto-on-green, com G5 PASS → rode `gate {doc.id} H2 --run`")
    return MERGE_STEP + step[len(G6_STEP):] if merge and step.startswith(G6_STEP) else step


def merge_allowed(mandate: dict, found: dict, clock: dt.datetime) -> bool:
    """`--allow merge` só vale enquanto o mandato está ativo, e em todas as cópias."""
    return ("merge" in mandate["allow"] and mandate["status"] == "active" and clock < mandate["until"]
            and mandate_key(mandate) not in ended_mandates(found))


def at_merge(project: Project, doc: Doc) -> bool:
    """O próximo passo é o que vem depois do H2? Com erro no `validate`, ainda não: o passo é corrigi-lo."""
    return doc.tier != "epic" and pending_gate(doc) == "G6" and spec_state(project, doc)[1].startswith(G6_STEP)


def merge_problem(project: Project, doc: Doc, decisions: list, unread: list) -> str:
    """Por que o agente não pode fazer o merge desta spec; "" = pode. Na dúvida, não pode."""
    gates, mine = gate_table(doc), decisions_of(decisions, [doc])
    lost = lost_reverts(project, mine)  # vem antes dos gates: nem a pessoa deve fazer este merge
    if not lost and any(gates[gate]["status"] != "PASS" for gate in ("G5", "H2")):
        return NO_MERGE_GATES
    pending = ", ".join(dict.fromkeys(d["ID"] for d in mine if is_pending(d)))
    return "; ".join(filter(None, (
        f"merge parado, pode haver decisão pendente que não deu para ler: {'; '.join(unread)}" if unread else "",
        f"o merge espera a pessoa confirmar ou reverter {pending}: veja no `mandate report`" if pending else "", lost)))


def lost_reverts(project: Project, decisions: list) -> str:
    """As revertidas cujo impedimento não está aqui: a spec não sabe que precisa desfazê-las. "" = nenhuma."""
    lost = [d["ID"] for d in decisions if not is_pending(d) and d["Estado"] == REVERTED and not is_impeded(project, d)]
    return f"{', '.join(lost)} revertida, mas o impedimento dela não está na spec desta worktree: traga o commit do `revert`" if lost else ""


def mandate_answer(project: Project, clock: dt.datetime, checked: bool = False) -> dict:
    """A resposta de `mandate next`: continue com uma spec do escopo, ou pare. `checked`: o agente já conferiu as aprovações."""
    mandate, reason, detail = current_mandate(project, clock)
    if mandate is None:
        return {"action": "stop", "reason": reason, "detail": detail, "skipped": []}
    plan = compute_waves(project)
    found = load_everywhere(project, clock) if "merge" in mandate["allow"] else None
    if found:
        warn_unread(found)
        found = found if merge_allowed(mandate, found, clock) else None
    ready, skipped = scope_work(project, mandate, plan, found)
    going = {"action": "continue", "kind": "spec", "mandate": mandate["id"],
             "doubts": {"sources": mandate["doubt_sources"], "rule": mandate["rule"]}}
    if not ready:
        answer = mandate_wait(project, mandate, plan, skipped, clock, checked)
        if answer.get("kind") == "write_spec":
            skipped = [item for item in skipped if item["spec"] != answer["spec"]]
        return {**({} if "action" in answer else going), **answer, "skipped": skipped}
    # Primeiro a que já está em andamento; depois a ordem do `next` geral (onda e ID).
    doc = min(ready, key=lambda d: (0 if d.status == "in-progress" else plan[0].get(d.id, 0), d.id))
    return {**going, "spec": doc.id, "step": work_step(project, doc, merge=bool(found)), "skipped": skipped}


HEALTH_SECONDS = 5
HEALTH_WAIT_MINUTES = 5
STOP_EVENTS = {"wait": "espera", "agent_ended": "agente", "no_progress": "sem progresso", "next_failed": "erro",
               "may_sleep": "suspensão liberada", "mandate_ended": "fim do mandato"}  # os eventos do registro, com o nome deles no relatório
MACHINE_LOG_FIELDS = ("at", "mandate", "event", "reason")


def with_health(project: Project, answer: dict, clock: dt.datetime, started=None) -> dict:
    """A resposta depois do `health_command`: a mesma, a mesma em ritmo reduzido, ou uma espera. Comando com defeito não para o
    trabalho. O que ele escreve é dado: vai numa linha, escapado e cortado. started: ver run_shell."""
    command = project.cfg("health_command")
    if answer["action"] != "continue" or not command:
        return answer
    problem = "; ".join(command_problems(project, ["health_command"]))
    if not problem:
        try:
            with exit_on_signals():
                code, out = run_shell(command, project.root, probe=HEALTH_SECONDS, started=started)
        except OSError as error:
            code, out = None, error.strerror or str(error)
        reason = short(out)
        if code == 0:
            return answer
        if code == 1:
            return {**answer, "parallel": 1, "health": reason or "o health_command pediu atenção e não disse o motivo"}
        if code == 2 and reason:
            log_stop(project, clock, answer["mandate"], "wait", reason)
            step = ("Guarde em commit o que está pronto, não comece trabalho pesado e rode `mandate next` de novo em "
                    f"{HEALTH_WAIT_MINUTES} minutos")
            return {**{key: value for key, value in answer.items() if key != "spec"}, "kind": "wait", "step": step, "health": reason}
        problem = out if code is None else f"saiu com {code}" + (" sem dizer o motivo no stdout" if code == 2 else "")
    print(f"aviso: health_command não conferiu a máquina ({printable(problem)}); o trabalho segue normal", file=sys.stderr)
    return answer


def shared_file(project: Project, name: str):
    """Um arquivo fora da árvore, na pasta do git que as worktrees compartilham; None sem git."""
    try:
        folder = common_git_dir(project.spec_root if project.private else project.root)
    except OSError:  # sem o programa git
        return None
    return folder / "sdd" / name if folder else None


def machine_log(project: Project):
    """O registro das paradas."""
    return shared_file(project, "machine.log")


def log_stop(project: Project, clock: dt.datetime, mid: str, event: str, reason: str):
    """Acrescenta uma linha ao registro. Se não der, só avisa: o registro nunca para o trabalho."""
    path, problem = machine_log(project), "sem repositório git"
    values = (clock.isoformat(), mid, event, short(reason))
    line = json.dumps(dict(zip(MACHINE_LOG_FIELDS, values)), ensure_ascii=False).encode("utf-8", "replace") + b"\n"
    for _ in range(NOTE_ATTEMPTS if path else 0):
        try:
            path.parent.mkdir(exist_ok=True)
            if path.exists() and not path.is_file():  # abrir um pipe ficaria esperando
                problem = "não é um arquivo comum"
                break
            with path.open("ab+") as file:
                file.seek(max(0, file.tell() - 1))
                broken = file.read(1) not in (b"", b"\n")  # a última gravação parou no meio: esta linha não se junta a ela
                file.write(b"\n" * broken + line)
            return
        except (FileNotFoundError, FileExistsError) as error:  # outro `mandate next` criou ou apagou a pasta neste instante
            problem = error.strerror or str(error)
        except OSError as error:
            problem = error.strerror or str(error)
            break
    print(f"aviso: a parada não foi para o registro machine.log ({printable(problem)})", file=sys.stderr)


def read_log_line(raw: bytes):
    """(instante, mandato, evento, motivo) de uma linha do registro; None se ela não dá para ler."""
    try:
        entry = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    values = [entry.get(name) for name in MACHINE_LOG_FIELDS] if isinstance(entry, dict) else [None]
    if not all(isinstance(value, str) and value.strip() for value in values):
        return None
    at = parse_instant(values[0])
    return (at, *values[1:]) if at and MANDATE_ID_RE.fullmatch(values[1]) else None


MACHINE_LOG_LIMIT = 1024 ** 2


def end_of_file(path: Path):
    """(o último 1 MB do arquivo, se ficou alguma parte de fora). OSError se ele não é um arquivo comum."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))  # sem esperar, se for um pipe
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise OSError("não é um arquivo comum")
        start = max(0, info.st_size - MACHINE_LOG_LIMIT)
        file.seek(start)
        return file.read(MACHINE_LOG_LIMIT), start > 0


def end_of_log(path: Path):
    """(as linhas do último 1 MB do registro, se ficou alguma parte de fora). OSError se ele não é um arquivo comum."""
    text, cut = end_of_file(path)
    return (text.partition(b"\n")[2] if cut else text).split(b"\n"), cut  # a primeira linha veio cortada


def machine_lines(project: Project, mandate: dict) -> list:
    """As paradas deste mandato, na ordem do registro. Repetições seguidas em que só os números mudam viram uma linha, com o primeiro e
    o último horário e o último motivo. No fim do agente só a espera pode mudar: outro código ou sinal é outra queda."""
    path = machine_log(project)
    try:
        rows, cut = end_of_log(path) if path else ([], False)
    except OSError as error:
        if isinstance(error, FileNotFoundError) and not path.is_symlink():  # um link quebrado não é "sem registro"
            return []
        return [f"- o registro machine.log não pôde ser lido ({printable(error.strerror or str(error))})"]
    entries, groups = [read_log_line(row) for row in rows if row.strip()], []
    for at, mid, event, reason in filter(None, entries):
        if mid != mandate["id"] or at < mandate["granted_at"]:  # o número pode ser reusado, o horário não
            continue
        changing = r"(?<=nova chamada em )[0-9]+" if event == "agent_ended" else r"[0-9]+(?:[.,][0-9]+)*"
        kind = (event, re.sub(changing, "0", reason))
        if groups and groups[-1][0] == kind:
            groups[-1][1:] = [reason, groups[-1][2], at, groups[-1][4] + 1]
        else:
            groups.append([kind, reason, at, at, 1])
    lines = ["- o registro passou de 1 MB, e só o fim dele foi lido: pode haver paradas mais antigas"] if cut else []
    for (event, _), reason, first, last, count in groups:
        when = instant_text(first) + (f" a {instant_text(last)}, {count} vezes" if count > 1 else "")
        lines.append(f"- {when}: {short(one_line(STOP_EVENTS.get(event, event)), 40)} — {short(one_line(reason))}")
    unread = entries.count(None)
    return lines + ([f"- {unread} linha{'s' if unread > 1 else ''} do registro que não dá para ler"] if unread else [])


def cmd_mandate_next(project: Project, as_json: bool, checked: bool) -> int:
    clock = now()
    answer = with_health(project, mandate_answer(project, clock, checked), clock)
    going = answer["action"] == "continue"
    if as_json:
        print(json.dumps(answer, ensure_ascii=False, indent=2))
    else:
        if answer.get("kind") == "wait":
            print(f"Espere ({answer['mandate']}): {answer['health']}")
            print(answer["step"])
        elif going:
            print(f"Continue com {answer['spec']} ({answer['mandate']}): {answer['step']}")
            print(f"Dúvidas: {doubts_text(answer['doubts']['sources'], answer['doubts']['rule'])}")
            if "parallel" in answer:
                print(f"Ritmo reduzido, uma tarefa pesada por vez: {answer['health']}")
        else:
            print(f"Pare ({answer['reason']}): {answer['detail']}")
        for item in answer["skipped"]:
            print(f"  pulada {item['spec']}: {printable(item['why'])}")
    return 0 if going else MANDATE_STOP_EXIT


def doubts_text(sources: list, rule: str) -> str:
    return " → ".join(sources) + (f"; regra da pessoa: {quoted(rule)}" if rule else "")


def person_name(by: str) -> str:
    if not by.strip() or not by.isprintable():
        die("--by precisa do nome da pessoa, numa linha só")
    return by.strip()


def mandate_scope(project: Project, ids) -> list:
    """As specs do escopo. As filhas do épico entram aqui, uma vez: filha criada ou ligada depois não amplia o mandato."""
    unknown = [sid for sid in ids if sid not in project.specs or not SPEC_ID_RE.match(sid)]
    if unknown:
        die(f"--scope: spec não encontrada: {', '.join(unknown)}")
    children = {sid: [k.id for k in project.children(sid)] for sid in ids if project.specs[sid].tier == "epic"}
    return list(dict.fromkeys(s for sid in ids for s in (sid, *children.get(sid, ()))))


def cmd_mandate_start(project: Project, by: str, until: str, objective: str, ids, rule: str, allow) -> int:
    clock, name = now(), person_name(by)
    if not objective.strip():
        die("--objective precisa das palavras da pessoa")
    try:
        (objective + rule).encode("utf-8")
    except UnicodeEncodeError:
        die("--objective e --rule precisam ser texto em UTF-8")
    deadline = parse_instant(until)
    if deadline is None:
        die(f"--until {quoted(until)} precisa ser data e hora ISO 8601 com fuso (ex: 2026-01-31T18:00:00-03:00)")
    if not dt.timedelta(0) < deadline - clock <= MANDATE_LIMIT:
        die(f"--until precisa ficar no futuro, a no máximo 24 h de agora ({instant_text(clock)})")
    scope = mandate_scope(project, ids)
    sources, problems = autonomy_settings(project)
    if problems:
        die("configuração inválida: " + "; ".join(problems))
    found = load_everywhere(project, clock)
    if found["problems"]:
        die("; ".join(found["problems"]) + " — corrija antes de criar outro")
    if found["active"]:
        other = found["active"][0]
        die(f"{other['id']} está ativo até {instant_text(other['until'])} em {printable(str(other['path'].parent))}: encerre com "
            "`mandate stop --by <nome>`")
    mid = f"MAND-{max((mandate_number(m['id']) for m in found['mandates']), default=0) + 1:04d}"
    values = (mid, quoted(name), clock.isoformat(), deadline.isoformat(), fmt_value(scope), quoted(objective), quoted(rule),
              fmt_value(list(dict.fromkeys(allow))), fmt_value(sources), "active")
    front = "\n".join(f"{key}: {value}" for key, value in zip(MANDATE_FIELDS, values))
    path = project.mandates_dir / f"{mid}.md"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as file:  # "x": nunca grava por cima de outro mandato
            file.write(f"---\n{front}\n---\n\n# {mid}\n{MANDATE_BODY}")
    except OSError as error:
        die(f"não foi possível gravar {path}: {error.strerror}")
    print(f"{mid} criado em {project.rel(path)}: vale até {instant_text(deadline)}, para {', '.join(scope)}")
    warn_rehearsal(project, clock)
    return 0


def cmd_mandate_status(project: Project) -> int:
    clock = now()
    mandate, _, detail = current_mandate(project, clock)
    if mandate is None:
        print(f"Sem mandato ativo — {detail}")
        return 0
    merge = "liberado, com H1, G5 e CI verdes" if "merge" in mandate["allow"] else "não liberado"
    print(f"{mandate['id']} — ativo, autorizado por {quoted(mandate['granted_by'])} em {instant_text(mandate['granted_at'])}")
    print(f"  Prazo: {instant_text(mandate['until'])} ({time_left(mandate, clock)})")
    print(f"  Objetivo: {quoted(mandate['objective'])}")
    print(f"  Escopo: {', '.join(mandate['scope'])}")
    print(f"  Merge: {merge}")
    print(f"  Nunca liberado: {MANDATE_NEVER}")
    print(f"  Dúvidas: {doubts_text(mandate['doubt_sources'], mandate['rule'])}")
    return 0


def end_mandate(mandate: dict, name: str, clock: dt.datetime):
    text = mandate["path"].read_text(encoding="utf-8")
    for key, value in (("status", "stopped"), ("stopped_by", name), ("stopped_at", clock.isoformat())):
        text = set_meta(text, key, value)
    mandate["path"].write_text(text, encoding="utf-8")


def cmd_mandate_stop(project: Project, by: str) -> int:
    """Encerra os ativos de todas as worktrees, com o mesmo horário: as cópias seguem iguais e não conflitam no merge."""
    clock, name = now(), person_name(by)
    found = load_everywhere(project, clock)
    if not found["active"] and not found["unread"]:
        die("nada a encerrar: " + ("; ".join(found["problems"]) or current_mandate(project, clock)[2]))
    failures, changed = found["unread"], []
    for mandate in found["active"]:
        folder = printable(str(mandate["path"].parent))
        try:
            end_mandate(mandate, name, clock)
            print(f"{mandate['id']} encerrado por {name} em {instant_text(clock)} — {folder}")
            changed.append(folder)
        except (OSError, ValueError) as error:
            failures.append(f"{mandate['id']} segue ativo em {folder}: {error}")
    if changed and not project.private:  # no modo privado, o commit sai no fim do comando
        print("Faça o commit em cada pasta que mudou; sem ele, uma worktree nova traz o mandato ainda ativo:")
        print("\n".join(f"  {folder}" for folder in dict.fromkeys(changed)))
    for failure in failures:
        print(f"erro: {failure}", file=sys.stderr)
    return 1 if failures else 0


# ---------------------------------------------------------------- ensaio de permissões antes do mandato (SPEC-0144)

REHEARSAL_VALID = dt.timedelta(hours=24)
REHEARSAL_RESULTS = {"ok": "rodou", "refused": "recusado", "failed": "rodou e falhou"}
# Chave do sdd-config → para que serve. As primeiras são rápidas; as outras podem demorar ou esperar por algo de fora.
REHEARSAL_KEYS = {"lint": "estilo e erros simples do código", "arch_test": "regras de arquitetura", "security_scan": "varredura de segurança",
                  "health_command": "conferência da máquina antes de cada passo"}
SHOWN_KEYS = {"build": "montagem do projeto", "test": "suíte completa de testes", "test_property": "testes de propriedade",
              "test_integration": "testes de integração", "test_e2e": "testes de ponta a ponta", "coverage": "cobertura dos testes",
              "mutation": "teste de mutação", "ci": "espera da CI"}
DEPLOY_KEYS = ("deploy_staging", "deploy_production")


def word_set(text: str) -> frozenset:
    return frozenset(text.split())


# Só a forma simples de um comando é ensaiada: programas e argumentos por extenso, ligados por `&&`, `||` ou `;`. O resto só é mostrado,
# porque o texto não diz o que rodaria. Depois dela, os nomes e as palavras abaixo são uma rede de proteção, e NÃO uma lista completa: um
# script faz qualquer coisa por dentro, e por isso o SKILL.md manda ler cada comando antes de rodar. Na dúvida, "só mostrar".
SHELL_TOKEN_RE = re.compile(r"""\s+|(?P<operator>&&|\|\||;)
    |(?:2>&1|(?:&|[12])?>>?\s*/dev/null)(?=[\s;&|<>]|$)
    |(?P<word>(?!\#)(?:\$HOME(?=/))?(?:[^\s'"\\$`|&;<>(){}]|'[^']*'|"(?:[^"\\$`]|\\[^$`])*")+)(?=[\s;&|<>]|$)""", re.VERBOSE)
ASSIGNMENT_RE = re.compile(r"[A-Za-z_]\w*=")
PLAIN_NAME_RE = re.compile(r"(?:\$HOME/)?[\w.,@%+:~/-]+")  # sem curinga nem espaço: um programa ou um arquivo de script
DURATION_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?[smhd]?")
FIND_ACTION_RE = re.compile(r"-(?:exec|ok|delete|fprint|fls)")

# Rodam outro programa, que só dá para achar conhecendo as opções de cada um; e palavras do shell que abrem um bloco.
RUNS_ANOTHER = word_set(
    "sudo doas su runuser xargs parallel watch nohup setsid stdbuf ionice taskset chroot unshare flock strace busybox script expect entr fd "
    "docker docker-compose podman podman-compose nerdctl nix nix-shell devbox nvm env-cmd cross-env-shell concurrently sops workspaces ssh eval exec command builtin trap awk gawk mawk sed timeit pdb if for while until case select function coproc")
# Falam com serviços de fora, ou encerram e movem coisas nesta máquina.
TALKS_OUTSIDE = word_set(
    "gh glab hub tea aws gcloud gsutil bq az doctl oci heroku fly flyctl vercel netlify wrangler firebase supabase rclone s3cmd crontab at "
    "ansible ansible-playbook scp sftp rsync ftp telnet nc curl wget http https xh aws-vault chamber doppler infisical vault op mail sendmail psql mysql mongosh redis-cli mv dd kill shutdown "
    "reboot")
PREFIXES = word_set("env nice time timeout")
RUNNERS = word_set("uv uvx npx npm pnpm pnpx yarn bunx poetry pipenv pipx pdm hatch rye bundle conda mamba")  # `uv run x`, `npx x`
RUNNER_WORDS = word_set("run exec x dlx tool")
# Só preparam o ambiente e chamam o programa que vem depois: `cross-env CI=1 x`, `direnv exec . x`, `mise exec node@22 -- x`.
EXECUTORS = word_set("mise rtx asdf direnv cross-env dotenv dotenvx pyenv rbenv nodenv corepack lerna turbo nx")
CALLS_LIMIT = 10  # programas que chamam programas, num comando só
INTERPRETERS = word_set("python pypy py ipython node nodejs ts-node tsx deno bun ruby perl php lua pwsh rscript julia groovy "
                        "tclsh sh bash zsh dash ksh fish csh tcsh")
RUNTIME_CHECKS = word_set("lint check test fmt")  # `deno lint`, `bun test`
# Programas em que só estes subcomandos são de leitura.
READING_SUBCOMMANDS = {
    "git": word_set("blame cat-file check-ignore describe diff diff-index diff-tree grep help log ls-files ls-tree merge-base rev-list "
                    "rev-parse shortlog show status version"),
    "kubectl": word_set("describe diff explain get logs top version"),
    "helm": word_set("dependency env get history lint list search show status template version"),
    "terraform": word_set("fmt graph init output plan providers show validate version"),
    "tofu": word_set("fmt graph init output plan providers show validate version"),
    "pulumi": word_set("about preview version")}
VALUE_OPTIONS = word_set("-C --git-dir --work-tree -n --namespace --context --kube-context --cluster --kubeconfig -s --stack")  # e o valor
# Programas que leem, conferem ou formatam: o que vem depois é nome de arquivo ou de teste (`pytest -k push`), não uma ação. Só vale para
# o primeiro programa do comando: chamado por outro, o mesmo nome pode ser uma tarefa (`turbo run test deploy`).
READERS = word_set(
    "actionlint bandit black cat cd diff echo egrep eslint fgrep flake8 gitleaks golangci-lint grep hadolint head isort jest ls mocha mypy "
    "phpunit prettier printf pylint pyright pytest rg rspec rubocop ruff shellcheck tail test tsc vitest wc which yamllint")
# Palavras que contam em qualquer pedaço de um nome (`deploy-prod`, `publishToMaven`, `scripts/deploy.sh`).
RISKY_WORDS = word_set(
    "push publish unpublish republish merge deploy redeploy predeploy postdeploy undeploy release upload send sendmail email promote "
    "rollout rollback apply submit enviar publicar mesclar implantar subir "
    "delete destroy remove uninstall rm rmi rmdir unlink del erase purge prune drop dropdb wipe clean cleanup distclean teardown terminate "
    "archive reset flush flushall truncate shred mkfs apagar excluir remover limpar")
RISKY_OPTIONS = word_set("delete push publish deploy upload prune prod")  # `docker buildx build --push`
NAME_PIECE_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")


def simple_commands(text: str) -> list:
    """As palavras de cada comando, com as aspas; [] se o texto não tem a forma simples."""
    commands, at = [[]], 0
    while at < len(text):
        token = SHELL_TOKEN_RE.match(text, at)
        if not token or (token["operator"] and not commands[-1]):
            return []
        at = token.end()
        if token["operator"]:
            commands.append([])
        elif token["word"]:
            commands[-1].append(token["word"])
    if text.rstrip().endswith(";") and not commands[-1]:  # um `;` no fim é aceito
        commands.pop()
    return commands if all(commands) else []


def program_name(word: str) -> str:
    """`/usr/bin/python3.12` → python; `ruff@0.17.0` → ruff."""
    return word.rpartition("/")[2].lower().partition("@")[0].removesuffix(".exe").rstrip("0123456789.")


def subcommand(words: list, i: int) -> int:
    """A posição da primeira palavra a partir de `i` que não é opção nem valor de opção."""
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in VALUE_OPTIONS else 1
    return min(i, len(words))


def is_script(word: str) -> bool:
    return bool(PLAIN_NAME_RE.fullmatch(word)) and not word.startswith("-") and ("/" in word or "." in word)


def program_doubt(words: list, i: int) -> str:
    """Por que o programa words[i], com o que vem logo depois dele, não pode ser ensaiado; "" = pode."""
    name, after = program_name(words[i]), words[i + 1:i + 3]
    first, second = (*after, "", "")[:2]
    if name in RUNS_ANOTHER:
        return f"`{name}` roda outro comando"
    if name in TALKS_OUTSIDE:
        return f"`{name}` age fora do projeto"
    if name in PREFIXES and (first.startswith("-") or (name == "timeout" and not DURATION_RE.fullmatch(first))):
        return f"`{name}` com opções"
    if name in INTERPRETERS:
        module = name == "python" and first == "-m"
        check = (name in ("deno", "bun") and first in RUNTIME_CHECKS) or (name == "php" and after == ["artisan", "test"])
        named = (name, first) in (("bun", "run"), ("deno", "task")) and second and not second.startswith("-")
        # `php -l x.php`, `node --check x.js` e `node --test`, sem outra opção depois, que poderia trazer código escrito na linha.
        flag = (name, first) == ("node", "--test") or ((name, first) in (("php", "-l"), ("node", "--check")) and is_script(second))
        flag = flag and not any(words[k].startswith("-") for k in range(i + 2, len(words)))
        known = module or check or named or flag or is_script(first)
        return "" if known else f"`{name}` sem um arquivo de script logo depois do nome"
    at = subcommand(words, i + 1) if name in READING_SUBCOMMANDS else len(words)
    return f"`{name} {short(words[at], 40)}` não é só leitura" if at < len(words) and words[at] not in READING_SUBCOMMANDS[name] else ""


def next_program(words: list, i: int) -> int:
    """A posição do programa que words[i] chama; `i` se ele não chama outro, ou se há opções no meio e não dá para saber qual é."""
    name, start = program_name(words[i]), i + 1
    if name == "python" and words[start:start + 1] == ["-m"]:
        return start + 1
    if name in PREFIXES:
        start += name == "timeout"
        while name == "env" and start < len(words) and ASSIGNMENT_RE.match(words[start]):
            start += 1
        return start
    if name == "yarn" and words[start:start + 1] == ["workspace"]:
        start += 2
    while name in RUNNERS | EXECUTORS and start < len(words) and words[start] in RUNNER_WORDS:
        start += 1
    if name in EXECUTORS:  # uma opção antes do programa fica no lugar dele, e o comando só é mostrado
        start += name == "direnv"  # a pasta
        if name in ("mise", "rtx") and "--" in words[start:]:  # antes do `--` vêm as versões das ferramentas
            start = words.index("--", start)
        while start < len(words) and (words[start] == "--" or ASSIGNMENT_RE.match(words[start])):
            start += 1
        return start if start < len(words) else i
    return start if name in RUNNERS and start < len(words) and not words[start].startswith("-") else i


def risky_word(text: str) -> str:
    """A palavra de risco no texto de um argumento; "" = nenhuma."""
    option, _, value = text.partition("=") if text.startswith("-") else ("", "", text)
    if option.lstrip("-").lower() in RISKY_OPTIONS:
        return option
    names = [word.rpartition("/")[2] for word in value.split() if word != "Release"]  # `-c Release` é o modo de compilação
    return next((piece for name in names for piece in NAME_PIECE_RE.findall(name) if piece.lower() in RISKY_WORDS), "")


def command_doubt(raw: list) -> str:
    """Por que um comando da forma simples não pode ser ensaiado; "" = pode."""
    first = start = next((i for i, word in enumerate(raw) if not ASSIGNMENT_RE.match(word)), len(raw))
    words = ["".join(shlex.split(word)) for word in raw]
    for _ in range(CALLS_LIMIT):
        if start >= len(words) or words[start].startswith("-") or not PLAIN_NAME_RE.fullmatch(words[start]):
            return "o nome do programa não está por extenso"
        doubt, called = program_doubt(words, start), next_program(words, start)
        if doubt:
            return doubt
        if called == start:
            break
        start = called
    else:
        return "tem programas demais, um chamando o outro"
    name, end = program_name(words[start]), len(words)
    if any(map(FIND_ACTION_RE.match, words)) and "find" in map(program_name, words):
        return "`find` com uma ação sobre o que encontra"
    if name in RUNNERS:  # com opções no meio: qualquer palavra pode ser o programa, fora o caminho que não é de um executável
        if any(" " in word for word in words[start:]):
            return f"`{name}` com opções e um texto que pode ser outro comando"
        named = (i for i in range(start + 1, end) if "/" not in words[i] or words[i].rpartition("/")[0].endswith("bin"))
        doubt = next(filter(None, (program_doubt(words, i) for i in named)), "")
        if doubt:
            return doubt
    elif start == first and (name in READERS or name in READING_SUBCOMMANDS):
        end = start if name in READERS else subcommand(words, start + 1)
    values = [ASSIGNMENT_RE.sub("", word, count=1) if i < start else word for i, word in enumerate(words[:end])]
    risky = next(filter(None, map(risky_word, values)), "")
    return f"tem `{short(risky, 40)}`" if risky else ""


def outside_effect(command: str) -> str:
    """Por que o comando não pode ser ensaiado; "" = tem a forma simples, e nada nele parece enviar, publicar, implantar ou apagar."""
    commands = simple_commands(command)
    if not commands:
        return "não tem a forma simples (programa e argumentos por extenso, sem `|`, redirecionamento, variável nem parênteses)"
    return next(filter(None, map(command_doubt, commands)), "")


# Num comando, o seletor ideográfico conta como invisível em qualquer lugar.
HIDDEN_IN_COMMAND_RE = re.compile(f"{INVISIBLE_RE.pattern}|[\U000e0100-\U000e01ef]")


def shown_command(command: str) -> str:
    """O comando como está na configuração, numa linha só, com o que o terminal não mostraria em escapes."""
    return HIDDEN_IN_COMMAND_RE.sub(lambda match: json.dumps(match.group())[1:-1], printable(command))


def has_deploy(project: Project, command: str) -> bool:
    """O comando de uma chave de deploy está inteiro neste?"""
    def plain(text):
        return f" {' '.join(re.sub(r'[;&|()]', ' ', text).split())} "
    return any(project.cfg(key) and plain(project.cfg(key)) in plain(command) for key in DEPLOY_KEYS)


def rehearsal_warning(project: Project, command: str) -> str:
    """Por que o comando não pode ser ensaiado; "" = pode."""
    if has_deploy(project, command):
        return "tem o comando de uma chave de implantação do sdd-config, que um mandato nunca libera"
    hidden = "tem caractere que não aparece na tela, e o texto mostrado não é igual ao que rodaria"
    reason = hidden if shown_command(command) != command else outside_effect(command)
    return f"{reason}. Se ele só confere, ponha uma versão simples dele em `autonomy.rehearsal`" if reason else ""


def read_rehearsal(project: Project) -> dict:
    """{comando: (resultado, instante)} da anotação. O que não dá para ler, ou não tem a forma certa, conta como ausente."""
    path = shared_file(project, "rehearsal.json")
    try:
        text, cut = end_of_file(path) if path else (b"{}", False)
        note = {} if cut else json.loads(text.decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    found = {}
    for command, entry in note.items() if isinstance(note, dict) else ():
        result, at = (entry.get("result"), parse_instant(entry.get("at"))) if isinstance(entry, dict) else (None, None)
        if at and isinstance(result, str) and result in REHEARSAL_RESULTS:
            with suppress(OverflowError, ValueError, OSError):  # no limite do calendário, o fuso da máquina não deixa mostrar
                instant_text(at)
                found[command] = (result, at)
    return found


def rehearsal_items(project: Project, clock: dt.datetime) -> list:
    """Os comandos do sdd-config que um mandato pode pedir, um item por comando, com o último resultado anotado."""
    suites = {name: suite.get("run") for name, suite in project.cfg_map("test_suites").items() if isinstance(suite, dict)}
    scans = security_settings(project)[0]["scans"]
    rehearse = [(project.cfg(key), purpose) for key, purpose in REHEARSAL_KEYS.items()]
    rehearse += [(command, "ensaio a mais (autonomy.rehearsal)") for command in extra_rehearsal(project)[0]]
    show = [(project.cfg(key), purpose) for key, purpose in SHOWN_KEYS.items()]
    show += [(run.strip(), f"suíte de testes {name}") for name, run in suites.items() if isinstance(run, str)]
    show += [(scans[layer].strip(), f"varredura {layer}") for layers in SCAN_LAYERS.values() for layer in layers
             if isinstance(scans.get(layer), str) and scan_waiver(scans[layer]) is None]
    notes, items = read_rehearsal(project), {}
    for group, commands in (("rehearse", rehearse), ("show", show)):
        for command, purpose in commands:
            if not command:
                continue
            if command not in items:
                result, at = notes.get(command, ("", clock))
                last = {"result": result, "at": at.isoformat()} if result and at <= clock else None
                warning = rehearsal_warning(project, command) if group == "rehearse" else ""
                items[command] = {"command": command, "purpose": purpose, "group": "show" if warning else group, "warning": warning,
                                  "last": last}
                continue
            item = items[command]
            item["purpose"] += "" if purpose in item["purpose"].split("; ") else f"; {purpose}"
            item["group"] = "show" if group == "show" else item["group"]
    return list(items.values())


def described_items(project: Project, scope: list, allow: list) -> list:
    """O que o mandato faz fora da máquina, para as specs do escopo, sem o comando: o núcleo não conhece a plataforma."""
    ids = ", ".join([sid for sid in scope if project.specs[sid].tier != "epic"] or scope)
    purposes = [f"enviar a branch de cada spec: {ids}", f"abrir o PR de cada spec: {ids}"]
    purposes += [f"fazer o merge do PR, com H1, G5 e CI verdes: {ids}"] if "merge" in allow else []
    return [{"command": None, "purpose": purpose, "group": "show", "warning": "", "last": None} for purpose in purposes]


def result_text(last: dict) -> str:
    return f"{REHEARSAL_RESULTS[last['result']]} em {instant_text(parse_instant(last['at']))}"


def cmd_mandate_rehearse(project: Project, args) -> int:
    """Lista os comandos ou anota o resultado de um. Quem roda é o agente, pela ferramenta dele: só assim o pedido de permissão aparece."""
    if args.record is None and args.result:
        die("--result só vale com --record")
    if args.record is not None and (args.scope or args.allow or args.json):
        die("--record anota um resultado e só aceita --result")
    if args.record is not None and not args.result:
        die(f"--record precisa de --result {'|'.join(REHEARSAL_RESULTS)}")
    if args.record is None and not args.scope:
        die("diga as specs do mandato, com --scope, ou anote um resultado, com --record")
    scope = mandate_scope(project, args.scope or [])
    problems = autonomy_settings(project)[1]
    if problems:
        die("configuração inválida: " + "; ".join(problems))
    clock = now()
    items = rehearsal_items(project, clock)
    if args.record is not None:
        return record_rehearsal(project, args.record, args.result, items, clock)
    items += described_items(project, scope, args.allow)
    path = shared_file(project, "rehearsal.json")
    problem = save_note(path, "{}", keep=False) or lock_problem(path.with_suffix(".lock"))
    if problem:
        print(f"aviso: não vai dar para anotar os resultados do ensaio ({printable(problem)})", file=sys.stderr)
    if args.json:
        text = json.dumps({"items": items}, ensure_ascii=False, indent=2)
        print("\n".join(shown_command(line) for line in text.split("\n")))  # os mesmos escapes do JSON: quem lê recebe o texto exato
        return 0
    for group, title in (("rehearse", "Ensaiar, um por vez, com a pessoa presente (leia cada comando antes de rodar):"),
                         ("show", "Só mostrar, para a pessoa saber o que vem depois (não rode no ensaio):")):
        print(title)
        found = [item for item in items if item["group"] == group]
        for item in found:
            purpose = shown_command(item["purpose"])
            print(f"  - {purpose if item['command'] is None else shown_command(item['command'])}")
            print(f"      para: {purpose}" if item["command"] is not None else "      sem comando: depende da plataforma do projeto")
            if item["warning"]:
                print(f"      aviso: {shown_command(item['warning'])}")
            if item["last"]:
                print(f"      último resultado: {result_text(item['last'])}")
        if not found:
            print("  nada")
        print()
    print(f"Anote cada resultado: mandate rehearse --record '<comando>' --result {'|'.join(REHEARSAL_RESULTS)}")
    print("Use aspas simples: dentro das duplas, o shell troca `$` e crase antes de anotar. Uma aspa simples do comando vira '\\''.")
    return 0


LOCK_SECONDS = 5


@contextmanager
def file_lock(path: Path):
    """Uma gravação por vez, com espera curta. A trava é do sistema, sobre um arquivo vazio que fica: ela some com o processo, mesmo se ele
    morrer no meio. OSError diz por que não deu."""
    for attempt in range(1, NOTE_ATTEMPTS + 1):
        try:
            path.parent.mkdir(exist_ok=True)
            file = path.open("ab+")
            break
        except (FileNotFoundError, FileExistsError):  # outro comando criou ou apagou a pasta neste instante
            if attempt == NOTE_ATTEMPTS:
                raise
    with file:
        end = time.monotonic() + LOCK_SECONDS
        while not try_lock(file):
            if time.monotonic() >= end:
                raise TimeoutError(f"outro `mandate rehearse --record` está gravando há mais de {LOCK_SECONDS} s; tente de novo")
            time.sleep(0.05)
        yield


def try_lock(file) -> bool:
    """Trava o arquivo sem esperar; falso se outro processo está com a trava. Fechar o arquivo a solta."""
    try:
        import fcntl
    except ImportError:
        try:
            import msvcrt
        except ImportError:  # sistema sem nenhuma das duas: grava sem a trava
            return True
        file.seek(0)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True
    try:
        fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    except OSError as error:
        if error.errno in (errno.ENOLCK, errno.EOPNOTSUPP, errno.ENOTSUP, errno.ENOSYS):  # o sistema de arquivos não aceita trava
            return True
        raise
    return True


def lock_problem(path: Path) -> str:
    """Por que a trava que já existe não abre; "" = abre, ou ainda não existe. Não trava nem cria nada."""
    try:
        if os.path.lexists(path):
            path.open("rb+").close()
    except OSError as error:
        return f"{path.name}: {error.strerror or error}"
    return ""


def record_rehearsal(project: Project, command: str, result: str, items: list, clock: dt.datetime) -> int:
    if command not in [item["command"] for item in items]:
        die(f"{quoted(command)} não está na lista de `mandate rehearse`: use o texto exato de um comando dela")
    path = shared_file(project, "rehearsal.json")
    try:
        with file_lock(path.with_suffix(".lock")) if path else nullcontext():  # ler e gravar sem outro no meio
            notes = {**read_rehearsal(project), command: (result, clock)}
            note = json.dumps({name: {"result": value, "at": at.isoformat()} for name, (value, at) in notes.items()}, indent=2)
            problem = save_note(path, note, keep=True) if len(note) <= MACHINE_LOG_LIMIT else f"passaria de 1 MB; apague {path}"
    except OSError as error:
        problem = error.strerror or str(error)
    if problem:
        die(f"o resultado não foi anotado: {printable(problem)}", 1)
    print(f"Anotado: {shown_command(command)} — {REHEARSAL_RESULTS[result]} em {instant_text(clock)}")
    if result == "refused":
        print("Quem libera é a pessoa, na própria ferramenta. Não tente outro caminho; se ela liberar, rode de novo e anote.")
    return 0


def warn_rehearsal(project: Project, clock: dt.datetime):
    """Diz no stderr o que ficou recusado e o que falta ensaiar. Nunca impede o mandato."""
    items = rehearsal_items(project, clock)
    refused = [item for item in items if item["last"] and item["last"]["result"] == "refused"]
    missing = [item for item in items if item["group"] == "rehearse" and item not in refused
               and not (item["last"] and clock - parse_instant(item["last"]["at"]) <= REHEARSAL_VALID)]
    for title, found in (("recusados no último ensaio; o trabalho para neles se a pessoa não liberar", refused),
                         ("sem ensaio nas últimas 24 h; com a pessoa ainda presente, use `mandate rehearse`", missing)):
        if found:
            print(f"aviso: comandos {title}:", file=sys.stderr)
        for item in found:
            print(f"  - {shown_command(item['command'])}", file=sys.stderr)


def refused_lines(project: Project, clock: dt.datetime) -> list:
    """O que a pessoa precisa liberar: os recusados que ainda estão na configuração, sem prazo, até um resultado novo."""
    return [f"- Permissão: {result_text(item['last'])}; libere na sua ferramenta e peça outro ensaio: {no_tags(shown_command(item['command']))}"
            for item in rehearsal_items(project, clock) if item["last"] and item["last"]["result"] == "refused"]


# ---------------------------------------------------------------- decisões do agente e relatório de volta (SPEC-0129)

DECISIONS_TITLE = "## Decisões"
DECISIONS_NOTE = ("Tomadas pelo agente na ausência da pessoa. Só `mandate decide`, `mandate confirm` e `mandate revert` escrevem aqui. "
                  "Não edite: uma linha fora do formato torna o mandato ilegível.")
DECISION_CONTENT = ("ID", "Spec", "Pergunta", "Escolha", "Por quê", "Base", "Fonte", "Opções", "Como desfazer", "Decidida em")
DECISION_CLOSING = ("Fechada por", "Fechada em", "Origem ou motivo")
DECISION_COLUMNS = (*DECISION_CONTENT, "Estado", *DECISION_CLOSING)
DECISION_BASES = (*DOUBT_SOURCES, "recomendada")
PENDING, CONFIRMED, REVERTED = "pendente", "confirmada", "revertida"
NO_VALUE = "—"
REVERTED_BY = "%s revertida por "  # o começo da descrição do impedimento que o `revert` abre
DEC_ID_RE = re.compile(r"DEC-(0[1-9]|[1-9][0-9]+)")  # sem DEC-001: cada número tem uma escrita só
# `--undo` que diz que não há jeito, do começo ao fim da frase, já sem acento, maiúscula, invisível nem pontuação.
NO_WAY_RE = re.compile(
    r"(?:(?:e|pois|porque) )?(?:n ?a|nenhuma?|nada|nao|none|null|tbd|sem|a definir|indefinido|pendente|(?:e )?(?:irreversivel|impossivel)"
    r"|nao (?:da|ha|tem|existe|sei|definido|(?:se |e )?(?:aplica|aplicavel|possivel|reversivel|desfaz|reverte)))"
    r"(?: (?:como|jeito|forma|maneira|volta|retorno))?(?:(?: \w+){0,3} (?:desfazer|reverter|voltar)(?: atras)?)?")
NO_WAY_WORDS = 10  # o maior trecho que a expressão acima aceita
UNDO_LIMIT = 500
OPTION_EDGES = " .,;:!?…\"'`´“”‘’«»()[]{}*_-–—"  # não separa opções; `#` e `+` ficam: C, C# e C++ são diferentes
# Onde o Deploy diz qual foi o PR: "PR #12", "PRs #12 e #13", "pull request 12" ou o endereço dele.
PR_REF_RE = re.compile(r"\b(?:[PM]R|(?:pull|merge) request)s? ?[#!]?\d+\b(?!\.\d)(?:(?:,| e| and) [#!]\d+)*"
                       r"|https?://[^\s|)>\]]+/(?:pull|merge_requests|pull-requests|pullrequest)/\d+", re.IGNORECASE)


def one_line(text: str) -> str:
    """Texto livre numa linha só, visível, sem abrir comentário nem tag: assim ele não some, nem esconde o que vem depois, no mandato,
    na spec, no relatório e no PR."""
    return no_tags(printable(" ".join(text.split())))


def no_tags(text: str) -> str:
    return re.sub(r"<(?=[a-zA-Z/!?])", "&lt;", text)


def seen_text(text: str) -> str:
    """O que a pessoa vê: sem caractere invisível ou de controle, e com `&nbsp;` e parecidos como aparecem no Markdown."""
    text = INVISIBLE_RE.sub("", unicodedata.normalize("NFKC", html.unescape(text)))
    return " ".join("".join(c for c in text if c.isprintable() or c.isspace()).split())


def is_blank(text: str) -> bool:
    """Nada que se veja, ou só o traço que marca a célula sem valor."""
    return seen_text(text) in ("", NO_VALUE)


def no_undo(text: str) -> bool:
    """Não diz como desfazer: não sobra letra, ou a frase inteira é uma forma de "não há"."""
    words = re.sub(r"[\W_]", " ", norm(seen_text(text))).split()
    if all(word.isdigit() for word in words):
        return True
    # Um "não há" depois do outro, até o fim. Trecho a trecho: uma expressão só, com a repetição dentro, levaria anos num texto longo.
    ends = {0}
    for start in range(len(words)):
        if start in ends:
            ends |= {end for end in range(start + 1, min(start + NO_WAY_WORDS, len(words)) + 1)
                     if NO_WAY_RE.fullmatch(" ".join(words[start:end]))}
    return len(words) in ends


def option_key(option: str) -> str:
    """Duas opções com a mesma chave são a mesma para quem lê."""
    text = seen_text(option).casefold()
    return text.strip(OPTION_EDGES) or text


def decision_row(decision: dict) -> str:
    return "| " + " | ".join(md_cell(decision[name]) for name in DECISION_COLUMNS) + " |"


def read_decisions(body: str) -> list:
    """As linhas da tabela "Decisões" do mandato, que nasce com a primeira. ValueError diz o que está fora do formato: nenhuma decisão
    some calada."""
    lines = [line.strip() for line in body.split("\n") if line.strip()]
    title = lines.index(DECISIONS_TITLE) if DECISIONS_TITLE in lines else len(lines)
    table = next((i for i in range(title, len(lines)) if lines[i].startswith("|")), len(lines))
    stray = next((line for line in lines[:table] if CELL_SPLIT_RE.search(line) or "DEC-" in line), None)
    if stray is not None:
        raise ValueError(f"decisão fora da tabela: {quoted(stray[:60])}")
    if title == len(lines):
        return []
    rows = [[cell_text(cell) for cell in line_cells(line)] for line in lines[table:]]
    if len(rows) < 3 or rows[0] != ["", *DECISION_COLUMNS, ""] or not all(re.fullmatch(r":?-{2,}:?", c) for c in rows[1][1:-1]):
        raise ValueError("tabela de decisões sem linhas, ou com o cabeçalho fora do formato")
    decisions = []
    for line, cells in zip(lines[table + 2:], rows[2:]):
        if len(cells) != len(DECISION_COLUMNS) + 2 or cells[0] or cells[-1]:
            raise ValueError(f"decisão com colunas a mais ou a menos: {quoted(line[:60])}")
        decision = dict(zip(DECISION_COLUMNS, cells[1:-1]))
        problem = decision_problem(decision) or ("número repetido" if decision["ID"] in (d["ID"] for d in decisions) else "")
        if problem:
            raise ValueError(f"decisão {quoted(decision['ID'][:20])}: {problem}")
        decisions.append(decision)
    return decisions


def decision_problem(decision: dict) -> str:
    """O que está fora do formato numa linha com todas as colunas; "" = nada."""
    if not DEC_ID_RE.fullmatch(decision["ID"]) or not SPEC_ID_RE.match(decision["Spec"]):
        return "ID ou Spec fora do formato"
    if any(one_line(cell) != cell for cell in decision.values()):
        return "texto que o comando não gravaria assim"
    base = decision["Base"]
    if base not in DECISION_BASES:
        return f"base {quoted(base)} desconhecida"
    needed = ["Pergunta", "Escolha", "Por quê"] + ["Fonte"] * (base != "recomendada") + ["Opções"] * (base == "pesquisa")
    empty = [name for name in needed if is_blank(decision[name])] + ["Como desfazer"] * no_undo(decision["Como desfazer"])
    if empty:
        return f"sem {', '.join(empty)}"
    if parse_instant(decision["Decidida em"]) is None:
        return "Decidida em não é data e hora com fuso"
    by, at, origin = (decision[name] for name in DECISION_CLOSING)
    if decision["Estado"] == PENDING:
        return "" if by == at == origin == NO_VALUE else "pendente, mas com quem, quando ou onde preenchido"
    if decision["Estado"] not in (CONFIRMED, REVERTED):
        return f"estado {quoted(decision['Estado'])} desconhecido"
    return "" if not is_blank(by) and not is_blank(origin) and parse_instant(at) else "fechada sem quem, quando ou onde"


def with_decision(text: str, decision: dict) -> str:
    """O texto do mandato com mais uma decisão, no fim da tabela, que é a última coisa do arquivo."""
    row = decision_row(decision)
    if read_decisions(split_frontmatter(text)[1]):
        return f"{text.rstrip()}\n{row}\n"
    header = f"| {' | '.join(DECISION_COLUMNS)} |\n|{'---|' * len(DECISION_COLUMNS)}"
    return f"{text.rstrip()}\n\n{DECISIONS_TITLE}\n\n{DECISIONS_NOTE}\n\n{header}\n{row}\n"


def check_decision(text: str, decision: dict):
    """Sai com 2 se o mandato, relido, não tiver a decisão como ela foi pedida."""
    try:
        written = decision_row(decision) in map(decision_row, read_decisions(split_frontmatter(text)[1]))
    except ValueError as error:
        die(f"{decision['ID']} não caberia no mandato, e nada foi gravado: {error}")
    if not written:
        die(f"{decision['ID']} não caberia no mandato como foi escrita, e nada foi gravado")


def known_decisions(found: dict) -> list:
    """As decisões de todos os mandatos lidos, uma vez cada, na ordem do número. Fechada em uma cópia, está fechada em todas.
    `path`: a cópia onde ela está assim. `clash`: os arquivos que não dizem o mesmo sobre o número; com ele, nada a fecha."""
    versions, numbers = {}, defaultdict(list)
    for mandate in found["mandates"]:
        for row in mandate["decisions"]:
            key = (mandate["id"], *(row[name] for name in DECISION_CONTENT))
            versions.setdefault(key, []).append({**row, "mandate": mandate["id"], "path": mandate["path"]})
    for copies in versions.values():
        closed = [copy for copy in copies if copy["Estado"] != PENDING]
        both = len({copy["Estado"] for copy in closed}) > 1
        numbers[copies[0]["ID"]].append((dict((closed or copies)[0]), [copy["path"] for copy in copies], both))
    decisions = []
    for same in numbers.values():
        clash = [path for _, paths, _ in same for path in paths] if len(same) > 1 or same[0][2] else []
        decisions += [{**decision, "clash": clash} for decision, _, _ in same]
    return sorted(decisions, key=lambda d: int(d["ID"][len("DEC-"):]))


def is_pending(decision: dict) -> bool:
    return bool(decision["clash"]) or decision["Estado"] == PENDING


def decisions_of(decisions: list, docs) -> list:
    """As decisões destas specs e as do épico delas: o épico não tem PR próprio."""
    ids = {d.id for d in docs} | {d.scalar("parent") for d in docs}
    return [decision for decision in decisions if decision["Spec"] in ids]


def is_impeded(project: Project, decision: dict) -> bool:
    """A spec, nesta worktree, tem o impedimento que o `revert` desta decisão abriu, ainda aberto ou já resolvido? Outro que só cita
    o número não conta."""
    doc = project.specs.get(decision["Spec"])
    return doc is not None and any(normalize_imp_type(item["Tipo"]) == "spec" and item["Descrição"].startswith(
        REVERTED_BY % decision["ID"]) for item in impediments(doc))


def warn_unread(found: dict):
    for problem in found["problems"]:
        print(f"aviso: pode faltar decisão do agente aqui: {problem}", file=sys.stderr)


def unconfirmed_decisions(project: Project, docs) -> list:
    """As decisões que o PR destas specs precisa mostrar; o que não deu para ler sai no stderr."""
    found = load_everywhere(project, now())
    warn_unread(found)
    return [decision for decision in decisions_of(known_decisions(found), docs) if is_pending(decision)]


def decision_lines(decision: dict) -> list:
    """A decisão em Markdown, igual no relatório e no PR. Nenhuma linha começa com o texto do agente."""
    lines = [f"- **{decision['ID']}** ({decision['Spec']}): {decision['Pergunta']}"]
    if decision["clash"]:
        lines.append("  - ⚠ As cópias do mandato não dizem o mesmo sobre esta decisão: acerte os arquivos antes de fechá-la")
    source = "" if decision["Fonte"] == NO_VALUE else f" — {decision['Fonte']}"
    consulted = f" (consulta em {decision['Decidida em'][:10]})" if decision["Base"] == "pesquisa" else ""
    lines += [f"  - Escolha: {decision['Escolha']}", f"  - Por quê: {decision['Por quê']}",
              f"  - Base: {decision['Base']}{source}{consulted}"]
    if decision["Opções"] != NO_VALUE:
        lines.append(f"  - Opções: {decision['Opções']}")
    return [*lines, f"  - Como desfazer: {decision['Como desfazer']}"]


def readable_mandates(project: Project, clock: dt.datetime) -> dict:
    """Os mandatos de todas as worktrees. Sai com 2 se algum não dá para ler: o número ou a resposta da pessoa pode estar nele."""
    found = load_everywhere(project, clock)
    if found["problems"]:
        die("; ".join(found["problems"]) + " — corrija antes; nada foi gravado")
    return found


def mandate_key(mandate: dict) -> tuple:
    """O que faz de duas cópias o mesmo mandato: o número pode ser reusado, o horário não."""
    return mandate["id"], mandate["granted_at"]


def ended_mandates(found: dict) -> set:
    """Encerrado em uma cópia, o mandato está encerrado, mesmo que outra worktree ainda o traga ativo."""
    return {mandate_key(m) for m in found["mandates"] if m["status"] == "stopped"}


def deciding_mandate(project: Project, found: dict, clock: dt.datetime) -> dict:
    """O mandato ativo que recebe a decisão: o desta worktree ou, sem ele, o de outra."""
    active, ended = {}, ended_mandates(found)
    for mandate in found["active"]:
        if mandate_key(mandate) not in ended:
            active.setdefault(mandate_key(mandate), mandate)  # a worktree atual vem primeiro
    if not active:
        die("só há decisão do agente com um mandato ativo: "
            + (current_mandate(project, clock)[2] or "ele foi encerrado em outra worktree"))
    if len(active) > 1:
        die(f"mais de um mandato ativo: {', '.join(printable(str(m['path'])) for m in active.values())}")
    return next(iter(active.values()))


def approved_source_problem(project: Project, source: str) -> str:
    adr, spec = project.adrs.get(source), project.specs.get(source)
    if adr is not None:
        return damaged_approval(adr) or ("" if adr.status == "accepted" else f"ADR não aceito (status: {adr.status or 'vazio'})")
    if spec is not None:
        return damaged_approval(spec) or ("" if has_h1(spec) else NO_H1) or contract_problem(project, spec)
    return "não é um ADR nem uma spec deste projeto"


def pattern_source_problem(project: Project, source: str) -> str:
    if source.startswith("atlas:"):
        return "falta o nome da convenção" if is_blank(source[len("atlas:"):]) else ""
    path = Path(source)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        return "o caminho precisa ser relativo à raiz do projeto, sem `..`"
    try:
        real = (project.root / path).resolve(strict=True)
        inside = real.relative_to(project.root.resolve())
    except (OSError, RuntimeError):  # RuntimeError: laço de links, até o Python 3.12
        return "o caminho não existe no projeto (ou use atlas:<convenção>)"
    except ValueError:
        return "o caminho sai do projeto"
    mandates = project.mandates_dir.resolve()
    if ".git" in map(str.casefold, (*path.parts, *inside.parts)) or mandates in (real, *real.parents):
        return "a pasta do git e os mandatos são registros, e não um padrão do projeto"
    return ""


def is_link(source: str) -> bool:
    return source.isprintable() and bool(APPROVAL_LINK_RE.fullmatch(re.sub(r"^http:", "https:", source)))


def proof_problems(project: Project, base: str, sources: list, options: list, allowed: list) -> list:
    """Por que as fontes não provam a base da decisão; [] = provam."""
    if base not in DECISION_BASES:
        return [f"--based-on {quoted(base)} desconhecida (use {', '.join(DECISION_BASES)})"]
    if base not in ("adr", "recomendada", *allowed):
        return [f"--based-on {base} está fora das doubt_sources do mandato ({', '.join(allowed)})"]
    problems = ["--option vazia"] if any(map(is_blank, options)) else []
    if base == "recomendada":
        return problems + (["recomendada não leva --source: se uma fonte respondeu, a base é a dela"] if sources else [])
    if not sources or any(map(is_blank, sources)):
        return [*problems, f"--based-on {base} precisa de --source, sem nenhuma vazia"]
    if base == "pesquisa":
        problems += [] if any(map(is_link, sources)) else ["pesquisa precisa de ao menos um --source com link http(s)"]
        different = {option_key(option) for option in options if not is_blank(option)}
        return problems + (["pesquisa precisa de ao menos dois --option diferentes"] if len(different) < 2 else [])
    check = approved_source_problem if base == "adr" else pattern_source_problem
    return problems + [f"--source {printable(source)}: {problem}" for source in sources for problem in [check(project, source)] if problem]


def cmd_mandate_decide(project: Project, args) -> int:
    """Grava a decisão que o agente tomou, por confirmar. Sem prova ou sem jeito de desfazer, recusa."""
    clock = now()
    if len(args.undo.strip()) > UNDO_LIMIT:
        die(f"--undo tem {len(args.undo.strip())} caracteres, e o limite é {UNDO_LIMIT}: resuma os passos")
    if no_undo(args.undo):
        die(f"--undo {quoted(args.undo)} não diz como desfazer. Sem um jeito, a decisão é da pessoa: registre com `impede <SPEC> --type "
            "decisão --reason \"...\" --owner \"...\"` e siga com `mandate next`. Se há um jeito, descreva os passos")
    found = readable_mandates(project, clock)
    mandate = deciding_mandate(project, found, clock)
    problems = [f"--{name} vazio" for name, value in (("question", args.question), ("choice", args.choice)) if is_blank(value)]
    problems += [] if written_reason(args.why) else ["--why precisa dizer o porquê"]
    if args.id not in project.specs or args.id not in mandate["scope"]:
        problems.append(f"--spec {quoted(args.id)} não é uma spec do escopo do {mandate['id']} ({', '.join(mandate['scope'])})")
    sources = [source.strip() for source in args.source]
    problems += proof_problems(project, args.based_on, sources, args.option, mandate["doubt_sources"])
    if problems:
        die("nada foi gravado. " + "; ".join(problems))
    last = max((int(d["ID"][len("DEC-"):]) for d in known_decisions(found)), default=0)
    decision = {"ID": f"DEC-{last + 1:02d}", "Spec": args.id, "Pergunta": args.question, "Escolha": args.choice, "Por quê": args.why,
                "Base": args.based_on, "Fonte": "; ".join(sources) or NO_VALUE, "Opções": "; ".join(args.option) or NO_VALUE,
                "Como desfazer": args.undo, "Decidida em": instant_text(clock), "Estado": PENDING,
                **dict.fromkeys(DECISION_CLOSING, NO_VALUE)}
    decision = {name: one_line(value) for name, value in decision.items()}
    text = with_decision(mandate["path"].read_text(encoding="utf-8"), decision)
    check_decision(text, decision)
    write_all(project, {mandate["path"]: text}, "a decisão não foi registrada")
    print(f"{decision['ID']} registrada para {args.id}, à espera da pessoa — {printable(project.rel(mandate['path']))}")
    return 0


def closing_person(project: Project, by: str) -> str:
    """Quem fecha a decisão é uma pessoa: sem `approvers` para conferir, ao menos não é um agente nem uma palavra solta."""
    name = approver_name(project, by)
    if not approver_settings(project)[0] and (NOT_A_NAME_RE.search(norm(name)) or is_blank(name)):
        die(f"--by {quoted(name)} não é o nome de uma pessoa: só ela confirma ou reverte")
    return one_line(name)


def pending_by_id(project: Project, ids, clock: dt.datetime) -> list:
    """As decisões pedidas, todas ainda pendentes; sai com 2 se uma delas não pode ser fechada."""
    known = known_decisions(readable_mandates(project, clock))
    refused, chosen = [f"{dec}: repetida no lote" for dec, count in Counter(ids).items() if count > 1], []
    for dec in dict.fromkeys(ids):
        decision = next((d for d in known if d["ID"] == dec), None)
        if decision is None:
            refused.append(f"{dec or '(vazio)'}: decisão não encontrada (use DEC-NN, como no `mandate report`)")
        elif decision["clash"]:
            refused.append(f"{dec}: as cópias não dizem o mesmo, acerte antes: {', '.join(map(str, decision['clash']))}")
        elif decision["Estado"] != PENDING:
            refused.append(f"{dec}: já {decision['Estado']} por {decision['Fechada por']} em {decision['Fechada em']}")
        else:
            chosen.append(decision)
    if refused:
        die("nenhuma decisão mudou. " + "; ".join(map(printable, refused)))
    return chosen


def closed_texts(decisions: list, state: str, name: str, clock: dt.datetime, origin: str) -> dict:
    """{mandato: o texto dele com as decisões fechadas}, ainda só em memória."""
    texts = {}
    for decision in decisions:
        path = decision["path"]
        closed = {**decision, "Estado": state, **dict(zip(DECISION_CLOSING, (name, instant_text(clock), origin)))}
        text = texts.get(path) or path.read_text(encoding="utf-8")
        row = re.search(rf"(?m)^[ \t]*\|[ \t]*{decision['ID']}[ \t]*\|.*$", text)
        texts[path] = text[:row.start()] + decision_row(closed) + text[row.end():]
        check_decision(texts[path], closed)
    return texts


def cmd_mandate_confirm(project: Project, ids, by: str, via) -> int:
    """Grava a confirmação que a pessoa já deu: de todas as decisões do lote, ou de nenhuma."""
    clock, name = now(), closing_person(project, by)
    if via is not None:
        check_via(via)
    decisions = pending_by_id(project, ids, clock)
    write_all(project, closed_texts(decisions, CONFIRMED, name, clock, one_line(via or "não informado")), "nenhuma decisão mudou")
    for decision in decisions:
        print(f"{decision['ID']} confirmada por {name} em {instant_text(clock)}, via {via or 'não informado'} — "
              f"{printable(project.rel(decision['path']))}")
    return 0


def cmd_mandate_revert(project: Project, dec: str, by: str, reason: str) -> int:
    """Grava que a pessoa recusou a decisão. Spec aberta ganha, na mesma gravação, o impedimento que a segura até a emenda."""
    clock, name = now(), closing_person(project, by)
    if is_blank(reason):
        die("--reason precisa do motivo da pessoa")
    decision, reason = pending_by_id(project, [dec], clock)[0], one_line(reason)
    sid = decision["Spec"]
    doc = project.specs.get(sid)
    if doc is None or damaged_approval(doc):
        die(f"nada foi gravado: {damaged_approval(doc) if doc else f'{sid} não está nesta worktree; rode o `revert` onde ela está'}")
    texts, iid = {}, ""
    if doc.status not in DONE:
        iid, text = with_impediment(doc, "spec", f"{REVERTED_BY % dec}{name}: {reason}. A decisão era: {decision['Escolha']} "
                                    f"({decision['Pergunta']}). Como desfazer: {decision['Como desfazer']}", "Architect")
        item = next((i for i in open_impediments(Doc(doc.path, text)) if i["ID"] == iid), None)
        if item is None or item["Tipo"] != "spec" or not item["Descrição"].startswith(REVERTED_BY % dec):
            die(f"nada foi gravado: a tabela do Registro de Impedimentos de {sid} está fora do formato e perderia o {iid}")
        texts[doc.path] = text  # antes do mandato: parada no meio, a spec já está segura
    texts.update(closed_texts([decision], REVERTED, name, clock, reason))
    write_all(project, texts, f"{dec} segue pendente")
    print(f"{dec} revertida por {name} em {instant_text(clock)}: {reason} — {printable(project.rel(decision['path']))}")
    if iid:
        print(f"{sid}/{iid} aberto: spec → Architect. A spec para até a emenda que desfaz a decisão")
        return 0
    title = f"Desfazer {dec} da {sid}: {short(decision['Escolha'], 80)}"
    print(f"{sid} já foi fechada e não muda. Crie a spec que desfaz a decisão ({decision['Como desfazer']}):")
    print(f"  spec_graph.py new --tier lite --title {shlex.quote(title)}")
    return 0


def cmd_mandate_report(project: Project, mid) -> int:
    """O relatório de volta, montado só dos arquivos. Só lê: nem a anotação das aprovações muda."""
    clock = now()
    if mid is not None and not MANDATE_ID_RE.fullmatch(mid):
        die(f"{quoted(mid)} não é um mandato (use MAND-NNNN)")
    problems = load_mandates(project.mandates_dir, clock)["problems"]
    if problems:
        die("; ".join(problems) + " — sem relatório: ele sairia pela metade", 1)
    found = load_everywhere(project, clock)
    ended = ended_mandates(found)
    mandates = [m for m in found["mandates"] if mid in (None, m["id"])]
    if not mandates:
        if mid is not None or found["problems"]:
            die("; ".join([f"{mid} não encontrado" if mid else "nenhum mandato que dê para ler", *found["problems"]]), 1)
        print("Nenhum mandato: nada a relatar.")
        return 0
    warn_unread(found)
    # O ativo ou, sem ele, o mais recente. Entre cópias, a encerrada; depois, a desta worktree.
    mandate = max(mandates, key=lambda m: (m["status"] == "active" and clock < m["until"] and mandate_key(m) not in ended,
                                           m["granted_at"], mandate_number(m["id"]), m["status"] == "stopped"))
    if mandate["status"] == "stopped":
        by = mandate.get("stopped_by")
        state = "encerrado" + (f" por {by}" if by else "")
    else:
        until = instant_text(mandate["until"])
        state = f"ativo até {until} ({time_left(mandate, clock)})" if clock < mandate["until"] else f"vencido em {until}"
    print(f"# Relatório do {mandate['id']}: {one_line(state)}\n")
    print(f"Pedido de {one_line(mandate['granted_by'])}: {one_line(quoted(mandate['objective']))}")
    print(f"Escopo: {', '.join(mandate['scope'])}")
    for number, (title, lines) in enumerate(report_blocks(project, mandate, found, clock), start=1):
        print("\n".join(["", f"## {number}. {title}", "", *(lines or ["- nada"])]))
    return 0


def report_blocks(project: Project, mandate: dict, found: dict, clock: dt.datetime) -> list:
    """[(título, linhas)], primeiro o que a pessoa precisa fazer."""
    scope = list(dict.fromkeys(mandate["scope"]))
    docs = [project.specs[sid] for sid in scope if sid in project.specs]
    merge, decisions = merge_allowed(mandate, found, clock), known_decisions(found)
    skipped = scope_work(project, mandate, compute_waves(project), found if merge else None)[1]
    why = {item["spec"]: item["why"] for item in skipped}
    merges = [doc.id for doc in docs if why.get(doc.id) == NO_MERGE_GATES]
    for doc in () if merge else docs:  # o merge que falta é da pessoa, salvo se ela desfez uma decisão e a spec não sabe
        if doc.id not in why and doc.status not in DONE and at_merge(project, doc):
            lost = lost_reverts(project, decisions_of(decisions, [doc]))
            merges += [] if lost else [doc.id]
            why[doc.id] = lost or "espera o merge do PR, que é da pessoa; depois dele, falta registrar o G6"
    drafts = {doc.id: h1_problem(project, doc) for doc in docs if doc.status == "proposed"}
    waiting = [doc for doc in docs if drafts.get(doc.id) == ""]
    why.update({sid: f"rascunho: {problem}" for sid, problem in drafts.items() if problem and why.get(sid) == NO_H1})
    return [("Precisa de você", needs_person(project, docs, waiting, why, merges, decisions) + refused_lines(project, clock)),
            ("Pronto", ready_lines(docs, mandate["granted_at"].astimezone().date())),
            ("Andamento e o que foi pulado", progress_lines(project, scope, why, merge)),
            ("Tempo parado por falta de H1 (a espera inteira das specs do escopo, inclusive antes do mandato)",
             waiting_lines(docs, waiting, clock.astimezone().date())),
            ("Paradas da máquina ou do agente", machine_lines(project, mandate))]


def needs_person(project: Project, docs: list, waiting: list, why: dict, merges: list, decisions: list) -> list:
    """H1, H2, perguntas e merges do escopo, as decisões por confirmar de todos os mandatos e os impedimentos abertos."""
    lines = [f"- {doc.id} espera o H1: {one_line(doc.title)} (resumo: `brief {doc.id}`)" for doc in waiting]
    for doc in docs:
        if doc.status not in DONE and doc not in waiting and (open_questions(doc) or why.get(doc.id) == NO_H2):
            lines.append(f"- {doc.id}: {one_line(why.get(doc.id) or 'questão em aberto')}")
    lines += [f"- {sid}: faça o merge do PR, se ele ainda não entrou; os arquivos não dizem. Depois, falta registrar o G6" for sid in merges]
    pending = [decision for decision in decisions if is_pending(decision)]
    for decision in pending:
        lines += decision_lines(decision)
        lines += [f"  - Arquivos: {printable(', '.join(map(str, decision['clash'])))}"] if decision["clash"] else []
    if pending:
        lines.append("- Para fechar as decisões: `mandate confirm DEC-NN [DEC-MM ...] --by <nome>`, ou "
                     "`mandate revert DEC-NN --by <nome> --reason \"...\"`")
    epics = [project.specs[sid] for sid in dict.fromkeys(doc.scalar("parent") for doc in docs) if sid in project.specs]
    for doc in {doc.id: doc for doc in [*docs, *epics] if doc.status not in DONE}.values():
        lines += [one_line(f"- {doc.id}, {item['ID']} aberto em {item['Aberto em']} ({item['Tipo']} → {item['Responsável'] or '?'}): "
                           f"{item['Descrição']}") for item in open_impediments(doc)]
    return lines


def ready_lines(docs: list, since: dt.date) -> list:
    """As specs com G5 PASS e as entregues desde o dia do mandato. Entrega sem data não vira entrega deste mandato."""
    ready, undated = [], []
    for doc in docs:
        gates = gate_table(doc) or {}
        g5, g7 = gates.get("G5", {}), gates.get("G7", {})
        if doc.status == "implemented" and not (gate_ok(gates, "G7") and valid_date(g7["date"])):
            undated.append(f"- {doc.id} consta como entregue, sem a data no G7: nada diz se foi neste mandato")
        elif doc.status == "implemented" and dt.date.fromisoformat(g7["date"]) >= since:
            ready.append(f"- {doc.id}, {one_line(doc.title)}: entregue em {g7['date']}; {pr_of(doc)}")
        elif doc.status in ("approved", "in-progress") and g5.get("status") == "PASS":
            at, pending = f" em {g5['date']}" if valid_date(g5["date"]) else "", pending_gate(doc)
            ready.append(f"- {doc.id}, {one_line(doc.title)}: G5 PASS{at}, {'falta o ' + pending if pending else 'falta fechar'}; "
                         f"{pr_of(doc)}")
    return (ready or ["- nada"]) + undated


def pr_of(doc: Doc) -> str:
    """O PR que o Deploy do Relatório de Entrega registra. Com mais de um, não dá para saber qual é o da spec, e a linha diz isso."""
    found = list(dict.fromkeys(PR_REF_RE.findall(sub_text(doc, "Relatório de Entrega", "Deploy"))))
    numbers = {number for ref in found for number in re.findall(r"\d+", ref.rpartition("/")[2])}
    if len(numbers) > 1:
        return f"PRs citados no Deploy: {one_line(', '.join(found))}"
    return one_line(found[0]) if found else "PR não registrado"


def progress_lines(project: Project, scope: list, why: dict, merge: bool) -> list:
    lines = []
    for sid in scope:
        doc = project.specs.get(sid)
        if sid in why:
            lines.append(f"- {sid} pulada: {one_line(why[sid])}")
        elif doc.status == "deprecated":
            lines.append(f"- {sid} cancelada")
        elif doc.status != "implemented":
            lines.append(f"- {sid} ({doc.status}): {one_line(work_step(project, doc, merge).splitlines()[0])}")
    return lines


def waiting_lines(docs: list, waiting: list, day: dt.date) -> list:
    """Dias entre o G0 PASS e o H1, ou até hoje. Os arquivos só guardam o dia: sem data, sem número."""
    lines = []
    for doc in docs:
        if doc not in waiting and not has_h1(doc):
            continue
        g0 = (gate_table(doc) or {}).get("G0", {})
        start = dt.date.fromisoformat(g0["date"]) if g0.get("status") == "PASS" and valid_date(g0["date"]) else None
        end = day if doc in waiting else dt.date.fromisoformat(doc.scalar("approved_at"))
        if start is None and doc in waiting:
            lines.append(f"- {doc.id}: ainda espera, e a spec não tem a data do G0")
        elif start and end > start:
            days = (end - start).days
            lines.append(f"- {doc.id}: {days} dia{'s' if days > 1 else ''} (G0 em {start}, "
                         f"{'ainda espera' if doc in waiting else f'H1 em {end}'})")
    return lines


def cmd_mandate(project: Project, args) -> int:
    if args.action == "start":
        return cmd_mandate_start(project, args.by, args.until, args.objective, args.scope, args.rule, args.allow)
    if args.action == "next":
        return cmd_mandate_next(project, args.json, args.approvals_checked)
    if args.action == "decide":
        return cmd_mandate_decide(project, args)
    if args.action == "confirm":
        return cmd_mandate_confirm(project, args.ids, args.by, args.via)
    if args.action == "revert":
        return cmd_mandate_revert(project, args.id, args.by, args.reason)
    if args.action == "report":
        return cmd_mandate_report(project, args.id)
    if args.action == "rehearse":
        return cmd_mandate_rehearse(project, args)
    return cmd_mandate_status(project) if args.action == "status" else cmd_mandate_stop(project, args.by)


# ---------------------------------------------------------------- novidades da skill (whats-new)

VERSION_RE = re.compile(r"^\d+(?:\.\d+)+$")
CHANGELOG_SECTION_RE = re.compile(r"^## \[([^\]]+)\]")
# Banner de seção ou chave comentada (só quando o valor parece YAML; "# pr: toda mudança…" é prosa e fica).
TEMPLATE_NOISE_RE = re.compile(r"^#\s*(?:---|[a-z_][a-z0-9_]*:\s*(?:$|[\"'\[{]|-?\d|true\b|false\b))")


def version_key(version: str) -> tuple:
    """"2026.10.10" -> (2026, 10, 10): versões comparadas numericamente, não como texto."""
    return tuple(int(part) for part in version.strip().split("."))


def changelog_since(text: str, since, until: str) -> list:
    """Seções de versão do CHANGELOG com since < versão <= until, na ordem do arquivo ([Unreleased] nunca entra)."""
    if not since or not VERSION_RE.match(since) or not VERSION_RE.match(until):
        return []
    low, high = version_key(since), version_key(until)
    sections, current = [], None
    for line in text.splitlines():
        if line.startswith("## "):
            if current is not None:
                sections.append("\n".join(current).rstrip("\n"))
            m = CHANGELOG_SECTION_RE.match(line)
            version = m.group(1).strip() if m else ""
            keep = bool(VERSION_RE.match(version)) and low < version_key(version) <= high
            current = [line] if keep else None
        elif current is not None:
            current.append(line)
    if current is not None:
        sections.append("\n".join(current).rstrip("\n"))
    return sections


def missing_config_keys(template_text: str, config: dict) -> list:
    """(chave, comentário) das chaves de topo do template ausentes no config, na ordem do template."""
    out, comments = [], []
    for line in template_text.splitlines():
        if line.startswith("#"):
            if not TEMPLATE_NOISE_RE.match(line):  # banner de seção e chave comentada não descrevem a chave
                comments.append(line.lstrip("#").strip())
            continue
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:", line)
        if m and m.group(1) not in config:
            out.append((m.group(1), " ".join(c for c in comments if c)))
        comments = []
    return out


def project_tool_version(project: Project):
    """Versão do projeto: tools/sdd (se existir), senão sdd_version do sdd-config; None = desconhecida."""
    vendored = project.root / VENDORED_TOOL
    if vendored.exists():
        m = re.search(r'SDD_TOOL_VERSION = "([^"]+)"', vendored.read_text(encoding="utf-8"))
        version = m.group(1) if m else ""
        return (version if VERSION_RE.match(version) else None), "tools/sdd"
    version = project.config.get("sdd_version")
    version = version.strip() if isinstance(version, str) else ""
    return (version if VERSION_RE.match(version) else None), "sdd_version"


def skill_news(project: Project):
    """(versão do projeto, origem, seções novas do CHANGELOG ou None sem CHANGELOG, chaves novas do template)."""
    version, source = project_tool_version(project)
    changelog = SKILL_DIR / "CHANGELOG.md"
    sections = changelog_since(changelog.read_text(encoding="utf-8"), version, SDD_TOOL_VERSION) \
        if changelog.exists() else None
    template = TEMPLATES_DIR / "sdd-config.template.yml"
    keys = [(k, c) for k, c in missing_config_keys(template.read_text(encoding="utf-8"), project.config)
            if k != "sdd_version"] if template.exists() else []
    return version, source, sections, keys


def is_older(version) -> bool:
    return bool(version) and version_key(version) < version_key(SDD_TOOL_VERSION)


def status_news_line(project: Project) -> str:
    """Linha do `status` quando a skill tem novidade para o projeto; "" quando em dia."""
    if not project.config_path.exists():
        return ""
    version, _, sections, keys = skill_news(project)
    older = is_older(version)
    if not older and not keys:
        return ""
    parts = []
    if older and sections:
        parts.append(f"{len(sections)} versão(ões)")
    elif older:
        parts.append(f"projeto na {version}")  # sem CHANGELOG (ou sem seções) não há como contar versões
    if keys:
        parts.append(f"{len(keys)} configuração(ões) nova(s)")
    return f"Novidades da skill: {' e '.join(parts)} — rode whats-new"


def write_config_key(path: Path, key: str, value: str):
    """Cria ou troca a linha `key: "value"` de topo no sdd-config; o resto do arquivo fica igual, byte a byte."""
    with path.open(encoding="utf-8", newline="") as fh:
        text = fh.read()
    rendered = f'{key}: "{value}"'
    m = re.search(rf"^{re.escape(key)}\s*:[^\r\n]*", text, re.MULTILINE)
    if m:
        text = text[:m.start()] + rendered + text[m.end():]
    else:
        eol = "\r\n" if "\r\n" in text else "\n"
        if text and not text.endswith(("\n", "\r")):
            text += eol
        text += rendered + eol
    with path.open("w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def cmd_whats_new(project: Project, ack: bool):
    if ack:
        if not project.config_path.exists():
            print(f"aviso: {project.rel(project.config_path)} não existe — nada gravado; crie o sdd-config a partir de "
                  "references/sdd-config.template.yml")
            return 0
        write_config_key(project.config_path, "sdd_version", SDD_TOOL_VERSION)
        print(f"sdd_version = {SDD_TOOL_VERSION}")
        return 0
    version, source, sections, keys = skill_news(project)
    print(f"Projeto: {version or 'desconhecida'} · skill: {SDD_TOOL_VERSION}\n")
    older = is_older(version)
    if sections is None:
        print(f"CHANGELOG da skill não encontrado ({SKILL_DIR / 'CHANGELOG.md'})\n")
    newer = bool(version) and version_key(version) > version_key(SDD_TOOL_VERSION)
    if version is None and source == "tools/sdd":
        print(f"{VENDORED_TOOL} sem versão legível — rode vendor --force\n")
    elif version is None:
        print("Versão do projeto desconhecida — rode whats-new --ack depois de revisar\n")
    elif older:
        print(f"Novidades desde {version}:\n")
        if sections:
            print("\n\n".join(sections) + "\n")
        elif sections is not None:
            print("(nenhuma entrada no CHANGELOG da skill para essas versões)\n")
    elif newer:
        print(f"A skill instalada ({SDD_TOOL_VERSION}) é mais antiga que o projeto ({version}) — atualize a cópia da skill.\n")
    if keys:
        print("Configurações novas (ausentes no seu sdd-config):")
        for key, comment in keys:
            print(f"- {key}: {comment}" if comment else f"- {key}:")
        print()
    steps = []
    if source == "tools/sdd" and (older or version is None):
        steps.append(f"- `spec_graph.py vendor --force` — atualiza {VENDORED_TOOL} para a {SDD_TOOL_VERSION}")
    if older:
        steps.append("- `spec_graph.py upgrade` (simulação) e `upgrade --apply` — leva as specs aos templates atuais")
    if keys:
        steps.append(f"- copie a chave do template references/sdd-config.template.yml para {project.rel(project.config_path)} "
                     "(ou deixe de fora para manter o comportamento atual)")
    if source == "sdd_version" and (older or version is None):
        steps.append(f"- `spec_graph.py whats-new --ack` — registra sdd_version = {SDD_TOOL_VERSION} depois de revisar")
    if newer:
        steps.append(f"- atualize a cópia instalada da skill ({SKILL_DIR}) para a {version} ou mais nova")
    if steps:
        print("Para se atualizar:\n" + "\n".join(steps))
    else:
        print(f"Projeto em dia com a skill ({SDD_TOOL_VERSION}).")
    return 0


# ---------------------------------------------------------------- release (PR de versão, SPEC-0125)

UNRELEASED_RE = re.compile(r"^## \[?unreleased\b", re.IGNORECASE)
CHANGELOG_END_RE = re.compile(r"^## |^\[[^\]]+\]: ")  # próxima versão, ou os links do fim do arquivo


CHANGELOG_ITEM_RE = re.compile(r"^[ \t]*[-*+] .*(?:\n[ \t]+\S.*)*", re.MULTILINE)
CITED_RE = re.compile(r"\(\s*SPEC-\d{4,}(?:\s*(?:[,;]|\be\b)\s*SPEC-\d{4,})*\s*\)")


def cited_specs(text: str) -> set:
    """Specs que já têm entrada no CHANGELOG: as de parênteses só com IDs, num item da lista. Citação de passagem não conta."""
    return {sid for item in CHANGELOG_ITEM_RE.findall(text) for group in CITED_RE.findall(item)
            for sid in SPEC_REF_RE.findall(group)}


def add_unreleased(text: str, entries: dict) -> str:
    """O CHANGELOG com `entries` no fim de cada categoria do `[Unreleased]`, criado se faltar; o resto fica igual."""
    eol = "\r" if "\r\n" in text else ""
    lines = text.split("\n")

    def find(start: int, end: int, pattern) -> int:
        return next((i for i in range(start, end) if re.match(pattern, lines[i])), end)

    start = find(0, len(lines), UNRELEASED_RE)
    if start == len(lines):
        start = find(0, len(lines), CHANGELOG_END_RE)
        lines[start:start] = ["## [Unreleased]" + eol, eol]
    for category, new in entries.items():
        new = [line + eol for line in new]
        end = find(start + 1, len(lines), CHANGELOG_END_RE)
        title = find(start + 1, end, rf"### {category}\s*$")
        if title < end:
            at = find(title + 1, end, "### ")
            while not lines[at - 1].strip():
                at -= 1
        else:
            later = CHANGELOG_CATEGORIES[CHANGELOG_CATEGORIES.index(category) + 1:]
            at = find(start + 1, end, rf"### (?:{'|'.join(later)})\s*$") if later else end
            new = [*([eol] if lines[at - 1].strip() else []), f"### {category}" + eol, *new, eol]
        lines[at:at] = new
    return "\n".join(lines)


def release_marker_commit(project: Project, marker: str) -> str:
    """O último commit que mudou o arquivo de `release_marker`: é ele que marca a última versão."""
    if not marker:
        die("release_marker ausente no sdd-config: diga o arquivo que muda a cada versão (ex: o que guarda o número dela)")
    if Path(marker).is_absolute() or ".." in Path(marker).parts:
        die(f"release_marker '{marker}' precisa ser um caminho dentro do projeto, relativo à raiz dele")
    if run_git(project.root, "cat-file", "-t", f"HEAD:./{marker}")[1].strip() != "blob":
        die(f"release_marker '{marker}' não é um arquivo commitado no git")
    if run_git(project.root, "rev-parse", "--is-shallow-repository")[1].strip() == "true":
        die("clone raso: sem o histórico completo não dá para achar a última versão; rode `git fetch --unshallow` antes")
    return run_git(project.root, "rev-list", "-1", "HEAD", "--", marker, env={"GIT_LITERAL_PATHSPECS": "1"})[1].strip()


def implemented_at(project: Project, commit: str) -> set:
    """IDs das specs que já estavam `implemented` em `commit`, pelo ID do frontmatter: o arquivo pode mudar de nome."""
    folder = project.specs_dir.relative_to(project.root).as_posix()
    out = run_git(project.root, "ls-tree", "-z", "--full-tree", f"{commit}:./{folder}", encoding="utf-8", errors="replace")[1]
    found = set()
    for item in out.split("\0"):
        info, _, name = item.partition("\t")
        if name.endswith(".md") and name not in ("INDEX.md", "README.md"):
            text = run_git(project.root, "cat-file", "blob", info.split()[2], encoding="utf-8", errors="replace")[1]
            doc = Doc(Path(name), text)
            if doc.status == "implemented":
                found.add(doc.id or doc.path.stem)
    return found


def index_implemented(project: Project):
    """IDs que o INDEX.md da HEAD mostra como `implemented`; None se ele não está no git."""
    index = (project.specs_dir / "INDEX.md").relative_to(project.root).as_posix()
    code, text, _ = run_git(project.root, "cat-file", "blob", f"HEAD:./{index}", encoding="utf-8", errors="replace")
    if code != 0:
        return None
    rows = [dict(zip(header, row)) for header, table in parse_tables(text) if "ID" in header for row in table]
    return {sid for row in rows if row.get("Status") == "implemented" for sid in SPEC_REF_RE.findall(row["ID"])[:1]}


def release_specs(project: Project, marker: str, policy: str) -> list:
    """Specs fechadas que ainda não saíram numa versão. Com a política `release`, o INDEX.md só muda na versão: a spec que ele
    não mostra fechada também entra, mesmo que o commit do marcador já a tenha (squash, rebase, marcador mudado à toa)."""
    before = implemented_at(project, marker)
    shown = index_implemented(project) if policy == "release" else None
    if shown is not None:
        before &= shown
    return sorted((d for sid, d in project.specs.items() if d.status == "implemented" and d.tier != "epic" and sid not in before),
                  key=lambda d: (len(d.id), d.id))


def cmd_release(project: Project, dry_run: bool):
    """Monta o PR de versão com as specs fechadas desde a última: índice, CHANGELOG e `release_prepare`. Não commita."""
    settings, problems = release_settings(project)
    if problems:
        die(f"sdd-config: {problems[0]}")
    marker = release_marker_commit(project, settings["release_marker"])
    code, dirty, err = run_git(project.root, "status", "--porcelain", "--untracked-files=all", "--", ".")
    if code != 0:
        die(f"o `git status` falhou, e sem ele não dá para saber se há mudança sem commit: {err.strip()}")
    if dirty.strip():
        die("árvore suja: há mudança sem commit no projeto; faça commit ou guarde antes do `release`")
    docs = release_specs(project, marker, settings["index_policy"])
    if not docs:
        print(f"nenhuma spec fechada desde a última versão ({marker[:7]})")
        return 3
    changelog = project.root / project.cfg("changelog", "CHANGELOG.md")
    name = project.rel(changelog)
    if changelog.is_symlink() and not changelog.exists():
        die(f"{name} é um link simbólico para arquivo que não existe")
    try:
        old = changelog.read_bytes().decode("utf-8") if changelog.is_file() else None
    except (OSError, UnicodeDecodeError) as error:
        die(f"não dá para ler {name} em UTF-8: {error}")

    ids = " ".join(d.id for d in docs)
    print(f"Specs da versão (desde {marker[:7]}): {ids}\n")
    cited = cited_specs(old or "")
    entries = changelog_entries(d for d in docs if d.id not in cited)
    if dry_run or old is None:
        print_changelog(entries)
    if old is None:
        print(f"{name} não existe: as entradas só são impressas")
    elif not cited.isdisjoint(ids.split()):
        print(f"Sem entrada nova, já citadas em {name}: {' '.join(sid for sid in ids.split() if sid in cited)}")
    command = settings["release_prepare"]
    if dry_run:
        print(f"release_prepare: {command or '(vazio)'}\n--dry-run: nada foi gravado")
        return 0
    changes = {project.specs_dir / "INDEX.md": build_index(project).encode("utf-8")}
    if old is not None and entries:
        changes[changelog] = add_unreleased(old, entries).encode("utf-8")
    return run_release(project, changes, command, ids)


def run_release(project: Project, changes: dict, command: str, ids: str) -> int:
    """Grava `changes` ({arquivo: bytes}) e roda o `release_prepare`. Se ele falha, estoura o tempo ou é interrompido, desfaz só
    essa gravação; se mexe no HEAD, só avisa."""
    for path in changes:
        check_writable(project, path)
    before = {path: (os.path.realpath(path), file_bytes(path)) for path in changes}
    head, code, moved = head_state(project.root), None, False
    try:
        with exit_on_signals():
            for path, content in changes.items():
                path.write_bytes(content)
            code, summary = (run_shell(command, project.root, own_group=True, env={"SDD_RELEASE_SPECS": ids}, show=True) if command
                             else (0, ""))
    finally:
        with hold_signals():
            moved = head_state(project.root) != head
            if code is None:
                print("erro: o `release` foi interrompido", file=sys.stderr)
            elif code != 0:
                print(f"erro: release_prepare falhou: exit {code}{f', {summary}' if code == 124 else ''}", file=sys.stderr)
            if moved:
                warn_moved_head(project.root, head)
            elif code != 0:
                undo_release(project, before, changes)
    if code != 0 or moved:
        return 1
    for path, (_, content) in before.items():
        if file_bytes(path) != content:  # o release_prepare pode ter mudado o que o `release` gravou
            print(f"escrito: {project.rel(path)}")
    print("Nada foi commitado: confira o diff e abra o PR de versão.")
    return 0


def check_writable(project: Project, path: Path):
    """Sai com 2 se não vai dar para gravar em `path`; abrir com r+b não muda o arquivo."""
    try:
        with path.open("r+b"):
            return
    except FileNotFoundError:
        if path.is_symlink():
            die(f"{project.rel(path)} é um link simbólico para arquivo que não existe")
        if not os.access(path.parent, os.W_OK):
            die(f"não dá para criar {project.rel(path)}: a pasta está sem permissão de escrita")
    except OSError as error:
        die(f"não dá para gravar em {project.rel(path)}: {error.strerror}")


def file_bytes(path: Path):
    return path.read_bytes() if path.is_file() else None


def head_state(root: Path) -> tuple:
    """(SHA do HEAD, ref da branch); a ref é "" com o HEAD solto."""
    return tuple(run_git(root, *args)[1].strip() for args in (("rev-parse", "HEAD"), ("symbolic-ref", "-q", "HEAD")))


def warn_moved_head(root: Path, before: tuple):
    """O conselho muda só o HEAD, a branch e o stage: nenhum arquivo no disco."""
    (old, old_ref), (new, new_ref) = before, head_state(root)
    back = f"git symbolic-ref HEAD {shlex.quote(old_ref)}" if old_ref else "git checkout --detach"
    print(f"erro: o commit ou a branch mudou durante o release_prepare: era {old[:12]} ({old_ref or 'HEAD solto'}), agora é "
          f"{new[:12]} ({new_ref or 'HEAD solto'}). Os arquivos ficam como estão.\n"
          f"Para desfazer sem mexer nos arquivos: `{back} && git reset {old}`", file=sys.stderr)


def undo_release(project: Project, before: dict, changes: dict):
    """Volta os arquivos de `changes` que ainda estão como o `release` deixou e lista o resto: pode ser trabalho da pessoa."""
    names = {path: project.rel(path) for path in before}
    back, touched = [], []
    for path, (place, content) in before.items():
        try:
            same_place = os.path.realpath(path) == place  # trocado por link, a escrita iria para o destino dele
            now = file_bytes(path)
            if same_place and now == content:
                continue
            if not same_place or now != changes[path]:
                touched.append(names[path])
                continue
            if content is None:
                path.unlink()
            else:
                path.write_bytes(content)
            back.append(names[path])
        except OSError:  # o comando tirou a permissão do arquivo ou da pasta
            touched.append(names[path])
    code, out, err = run_git(project.root, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all",
                             "--ignore-submodules=none", "--", ".", encoding="utf-8", errors="replace")
    prefix = run_git(project.root, "rev-parse", "--show-prefix")[1].rstrip("\n")
    status = {item[3 + len(prefix):]: item[:2] for item in out.split("\0") if item}
    touched += [name for name in names.values() if name in status and name not in touched]  # o comando pôs no stage
    back = [name for name in back if name not in touched]
    left = {name: state for name, state in status.items() if name not in touched}
    new = [name for name, state in left.items() if "?" in state or "A" in state]
    edited = [name for name in left if name not in new]
    for title, found in (("voltaram ao que eram", back),
                         ("mexidos depois do `release` ou no stage, ficam como estão", touched),
                         ("mudados no projeto, ficam como estão", edited), ("novos no projeto, ficam como estão", new)):
        if found:
            print(f"{title}: {', '.join(found)}", file=sys.stderr)
    if code != 0:
        print(f"o `git status` falhou, e a lista do que mudou pode estar incompleta: {err.strip()}", file=sys.stderr)
    if touched or edited:
        print("Para desfazer a mudança num arquivo que já existia: "
              "`git restore --no-recurse-submodules --source=HEAD --staged --worktree -- <arquivo>`\n"
              "Antes, confira com `git status` e `git diff HEAD`: a lista pode ter mudança sua, e o comando descarta o que "
              "estiver no lugar do arquivo, até uma pasta com arquivos novos.", file=sys.stderr)


# ---------------------------------------------------------------- retro (retrospectiva entre projetos, SPEC-0074)

RETRO_VERSION = 1
RETRO_STALE_DAYS = 30
RETRO_ACTIVE = ("approved", "in-progress")
RETRO_HAND_PCT = 30          # R4: (manual + à mão) acima disso, em %
RETRO_HAND_MIN = 10          # R4: mínimo de G0–G5 PASS
RETRO_NO_FAIL_MIN = 20       # R5: mínimo de PASS de G1–G5
RETRO_RIGOR_GATES = ("G1", "G2", "G3", "G4", "G5")
RETRO_EVIDENCE_GATES = ("G0", "G1", "G2", "G3", "G4", "G5")
RETRO_NA_MIN = 5             # R6: mínimo de specs que registram o gate
RETRO_ORIGINS = ("gerada", "manual", "humana", "a_mao")
RETRO_GIT_ENV = {"GIT_OPTIONAL_LOCKS": "0"}
RETRO_RULES = {
    "R1": "ferramenta atrasada", "R2": "spec parada", "R3": "entregue sem fechar", "R4": "evidência à mão",
    "R5": "nenhuma reprovação", "R6": "N/A recorrente", "R7": "impedimento velho",
}
# Tabela fixa de sugestões de spec para a própria skill (espelha references/retro.md; nunca vira arquivo).
RETRO_SUGGESTIONS = {
    "R1": "gluon-spec: registrar a versão desconhecida (`whats-new --ack`, `private init`) e atualizar a atrasada no fluxo de atualização do projeto",
    "R2": "gluon-spec: revisão periódica das specs paradas (retomar, fechar ou deprecated)",
    "R3": "gluon-spec: fechar o G7 no fluxo do merge, já que o aviso de entregue sem fechar não bastou",
    "R4": "gluon-spec: reduzir a evidência à mão (comandos do sdd-config prontos e `gate --run` como caminho padrão)",
    "R5": "gluon-spec: fazer o processo registrar as reprovações (`gate --run`/`--fail` e ferramenta vendorizada atualizada)",
    "R6": "gluon-spec: tratar o N/A recorrente (dispensa de pilar sugerida ou spec da capacidade que falta)",
    "R7": "gluon-spec: aviso de impedimento aberto há muito tempo no status",
}
GENERATED_SHA_RE = re.compile(r" — (?:[0-9a-f]{7,40}|\?)(?: \(árvore suja\))?$")
GENERATED_START = ("validate: ", "verify G", "Relatório de Entrega")
GENERATED_EXIT_RE = re.compile(r"\S exit -?\d+ \(")
GIT_REMOTE_RE = re.compile(r'^\s*\[remote\s+"origin"\]\s*$')
RETRO_IMP_ID_RE = re.compile(r"^IMP-\d+$")  # mais largo que IMP_ID_RE: IMP-3, escrito à mão, fica como está


def evidence_origin(evidence: str) -> str:
    """Origem da evidência de um gate PASS: gerada (formato do `gate --run`), manual, humana ou a_mao."""
    text = (evidence or "").strip()
    if text.startswith(MANUAL_PREFIX):
        return "manual"
    if norm(text).startswith("aprovado por"):
        return "humana"
    if GENERATED_SHA_RE.search(text) and (text.startswith(GENERATED_START) or GENERATED_EXIT_RE.search(text)):
        return "gerada"
    return "a_mao"


def retro_id(key: str) -> str:
    """ID que o retro mostra: só o prefixo SPEC-NNNN (a chave pode vir do nome do arquivo, com o slug do título)."""
    m = re.match(r"SPEC-\d{4,}", key or "")
    return m.group(0) if m else "SPEC-?"


def _date(value: str):
    return dt.date.fromisoformat(value) if valid_date(value) else None


def retro_fail_history(specs_dir: Path):
    """Linhas FAIL removidas do Registro de Gates no `git log -p` da pasta de specs; None fora de repositório git."""
    if not Path(specs_dir).is_dir():
        return None
    try:
        code, out, _ = run_git(Path(specs_dir), "log", "-p", "-U0", "--no-color", "--no-ext-diff", "--no-textconv",
                               "--format=", "--", ".", env=RETRO_GIT_ENV)
    except (OSError, UnicodeDecodeError):  # git fora do PATH; histórico não UTF-8 anula só esta métrica
        return None
    if code != 0:
        return None
    count = 0
    for line in out.splitlines():
        if not line.startswith("-") or line.startswith("---"):
            continue
        row = line[1:].strip()
        if not (row.startswith("|") and row.endswith("|") and len(row) > 1):
            continue
        cells = [c.strip() for c in CELL_SPLIT_RE.split(row[1:-1])]
        words = cells[0].split() if cells else []
        if not words or words[0].upper() not in GATE_ROWS or len(cells) < 2:
            continue
        if gate_status(cells[1]) == "FAIL":
            count += 1
    return count


def _p90(values: list) -> int:
    ordered = sorted(values)
    return ordered[math.ceil(0.9 * len(ordered)) - 1]


def retro_metrics(project: Project, today: dt.date, stale_days: int, name=None) -> dict:
    """Métricas de um projeto já carregado (só IDs e números: nada de títulos, evidências ou descrições)."""
    by_status, by_tier = Counter(), Counter()
    gates = {g: {"PASS": 0, "FAIL": 0, "N/A": 0} for g in GATE_ROWS}
    evidence = {o: 0 for o in RETRO_ORIGINS}
    stale, unclosed, leads, activity = [], [], [], []
    amendments, imp_total, imp_open, imp_old, fail_recorded = {}, 0, 0, [], 0
    for key in sorted(project.specs):
        doc, sid = project.specs[key], retro_id(key)
        by_status[doc.status or "?"] += 1
        by_tier[doc.tier or "?"] += 1
        table = gate_table(doc) or {}
        dates = {g: row["date"] for g, row in table.items() if valid_date(row["date"])}
        for g, row in table.items():
            if row["status"] in gates[g]:
                gates[g][row["status"]] += 1
            if g in RETRO_EVIDENCE_GATES and row["status"] == "PASS":
                evidence[evidence_origin(row["evidence"])] += 1
        own = [d for d in [_date(doc.scalar("created")), _date(doc.scalar("approved_at"))]
               + [_date(v) for v in dates.values()] if d]
        activity += own
        fail_recorded += sum(1 for h in gate_history(doc) if h["status"] == "FAIL")
        g5, g7 = ((table.get(g) or {}).get("status") for g in ("G5", "G7"))
        if doc.status in RETRO_ACTIVE:
            if own and (today - max(own)).days > stale_days:
                stale.append(sid)
            if g5 == "PASS" and g7 != "PASS":
                unclosed.append(sid)
        approved, closed = _date(doc.scalar("approved_at")), _date(dates.get("G7", ""))
        if doc.status == "implemented" and g7 == "PASS" and approved and closed and closed >= approved:
            leads.append((closed - approved).days)
        content = doc.section("Emendas")
        rows = [r for _, rs in parse_tables(COMMENT_RE.sub("", content or "")) for r in rs if any(c.strip() for c in r)]
        if rows:
            amendments[sid] = amendments.get(sid, 0) + len(rows)
        for item in impediments(doc):
            imp_total += 1
            if item["Fechado em"]:
                continue
            imp_open += 1
            opened = _date(item["Aberto em"])
            if opened and (today - opened).days > stale_days:
                imp_old.append(f"{sid}/{retro_imp_id(item['ID'])}")
    version = None
    try:
        version = project_tool_version(project)[0]
    except (OSError, UnicodeDecodeError):
        pass
    return {
        "name": name or project.root.name,
        "private": bool(project.private),
        "specs": {"total": len(project.specs), "by_status": {k: v for k, v in sorted(by_status.items()) if v},
                  "by_tier": {k: v for k, v in sorted(by_tier.items()) if v}},
        "tool": {"project": version or "desconhecida", "installed": SDD_TOOL_VERSION,
                 "state": tool_state(version)},
        "last_activity": max(activity).isoformat() if activity else None,
        "stale": sorted(set(stale)),
        "unclosed": sorted(set(unclosed)),
        "lead_time_days": {"median": statistics.median(leads) if leads else None,
                           "p90": _p90(leads) if leads else None},
        "gates": gates,
        "fail_history": retro_fail_history(project.specs_dir),
        "fail_recorded": fail_recorded,
        "evidence": evidence,
        "na_by_gate": {g: {"na": c["N/A"], "total": c["PASS"] + c["FAIL"] + c["N/A"]} for g, c in gates.items()},
        "amendments": {"total": sum(amendments.values()), "by_spec": amendments},
        "impediments": {"total": imp_total, "open": imp_open, "old": sorted(set(imp_old))},
    }


def retro_imp_id(value: str) -> str:
    """ID de impedimento que o retro mostra: IMP-<dígitos> como está; qualquer outro texto vira IMP-?."""
    value = (value or "").strip()
    return value if RETRO_IMP_ID_RE.match(value) else "IMP-?"


def tool_state(version) -> str:
    """atual | atrasada | desconhecida (versão ausente ou fora do formato)."""
    if not version or not VERSION_RE.match(version):
        return "desconhecida"
    return "atrasada" if is_older(version) else "atual"


def _tool_state(tool: dict) -> str:
    project = tool.get("project") or ""
    return tool.get("state") or tool_state(project)


def _finding(m: dict, rule: str, value, action: str) -> dict:
    return {"rule": rule, "project": m["name"], "value": value, "action": action}


def retro_findings(projects: list) -> list:
    """Achados das regras fixas R1–R7 (references/retro.md), um por regra e projeto (R6: um por gate)."""
    out = []
    for m in projects:
        state = _tool_state(m["tool"])
        if state == "desconhecida":
            out.append(_finding(m, "R1", f"versão desconhecida (instalada {m['tool']['installed']})",
                                "rode `whats-new --ack` (registra a versão do projeto)"))
        elif state == "atrasada":
            update = ("`whats-new` e, depois de atualizar, `whats-new --ack`" if m["private"]
                      else "`whats-new` e `vendor --force` (sem tools/sdd: `whats-new --ack` depois de atualizar)")
            out.append(_finding(m, "R1", f"{m['tool']['project']} < {m['tool']['installed']}", f"rode {update}"))
        if m["stale"]:
            out.append(_finding(m, "R2", ", ".join(m["stale"]),
                                "retome, feche ou marque `deprecated` (`set <ID> status=deprecated`)"))
        if m["unclosed"]:
            out.append(_finding(m, "R3", ", ".join(m["unclosed"]),
                                "feche o G7 (Relatório de Entrega): `gate <ID> G7 --run`"))
        total = sum(m["evidence"].values())
        hand = m["evidence"].get("manual", 0) + m["evidence"].get("a_mao", 0)
        if total >= RETRO_HAND_MIN and hand * 100 > RETRO_HAND_PCT * total:
            out.append(_finding(m, "R4", f"{round(100 * hand / total)}% ({hand}/{total})",
                                "registre os gates com `gate <ID> <G> --run`; revise os comandos do sdd-config"))
        passes = sum(m["gates"][g]["PASS"] for g in RETRO_RIGOR_GATES)
        current_fails = sum(c["FAIL"] for c in m["gates"].values())
        if (passes >= RETRO_NO_FAIL_MIN and m["fail_history"] == 0 and not m.get("fail_recorded")
                and current_fails == 0):
            out.append(_finding(m, "R5", f"{passes} PASS, 0 FAIL no histórico",
                                "confira se os gates rodam com `--run` e se reprovações são registradas com "
                                "`gate --fail`"))
        for g in GATE_ROWS:
            na, gate_total = m["na_by_gate"][g]["na"], m["na_by_gate"][g]["total"]
            if gate_total >= RETRO_NA_MIN and na * 2 >= gate_total:
                out.append(_finding(m, "R6", f"{g}: {na}/{gate_total} N/A",
                                    "registre a dispensa em `pillars.waived` ou crie a spec da capacidade que falta"))
        if m["impediments"]["old"]:
            out.append(_finding(m, "R7", ", ".join(m["impediments"]["old"]),
                                "resolva o impedimento e feche com `resolve`"))
    return out


def retro_skill_suggestions(findings: list, project_count: int) -> list:
    """Regra em >= 50% dos projetos (mín. 2) vira sugestão de spec para a skill, em texto (nunca cria arquivo)."""
    by_rule = defaultdict(set)
    for f in findings:
        by_rule[f["rule"]].add(f["project"])
    out = []
    for rule in sorted(by_rule):
        count = len(by_rule[rule])
        if count >= 2 and count * 2 >= project_count:
            out.append({"rule": rule, "projects": count, "suggestion": RETRO_SUGGESTIONS.get(rule, rule)})
    return out


def _git_common_dir(folder: Path):
    """Pasta comum do git de `folder` lida dos arquivos (.git ou gitdir/commondir), sem rodar git."""
    marker = folder / ".git"
    if marker.is_dir():
        return marker
    if marker.is_file():
        m = re.match(r"gitdir:\s*(.+)", marker.read_text(encoding="utf-8", errors="replace").strip())
        if m:
            gitdir = (folder / m.group(1).strip()).resolve()
            common = gitdir / "commondir"
            if common.is_file():
                return (gitdir / common.read_text(encoding="utf-8").strip()).resolve()
            return gitdir
    return None


def retro_repo_keys(folder: Path) -> list:
    """Mesmas chaves de repo_keys (remoto normalizado e worktree principal), lidas dos arquivos do git."""
    keys = []
    common = _git_common_dir(folder)
    config = common / "config" if common else None
    if config and config.is_file():
        inside = False
        for line in config.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.strip().startswith("["):
                inside = bool(GIT_REMOTE_RE.match(line))
                continue
            m = re.match(r"^\s*url\s*=\s*(.+?)\s*$", line, re.IGNORECASE)
            if inside and m:
                keys.append(normalize_remote(m.group(1)))
                break
    keys.append(str((common.parent if common else folder).resolve()))
    return keys


def _private_mode(key: str, spec_root: Path) -> dict:
    return {"key": key, "mode": "private", "spec_root": spec_root, "sync": "none"}


def _registry_private(entry) -> bool:
    return (isinstance(entry, dict) and entry.get("mode") == "private" and isinstance(entry.get("spec_root"), str)
            and bool(entry.get("spec_root")))


def _registry_invalid(entry) -> bool:
    """Entrada privada com spec_root que não é texto (editada à mão): vai para Ignorados, sem traceback."""
    return (isinstance(entry, dict) and entry.get("mode") == "private" and entry.get("spec_root") is not None
            and not isinstance(entry.get("spec_root"), str))


def _retro_folder_project(path: Path, privates: dict, by_root: dict):
    """(nome, Project | None, motivo) de uma pasta informada; lê os arquivos do git, não roda git."""
    key = by_root.get(str(path))
    if (path / "specs").is_dir() and (path / "sdd-config.yml").is_file():
        return key or path.name, Project(path, _private_mode(key or path.name, path)), ""
    key = next((k for k in retro_repo_keys(path) if k in privates), None)
    if key:
        return key, Project(path, _private_mode(key, Path(privates[key]["spec_root"]).expanduser())), ""
    if (path / "docs" / "specs").is_dir():
        return path.name, Project(path, None), ""
    return path.name, None, "sem docs/specs nem modo privado registrado"


def _retro_registry_project(key: str, entry: dict):
    spec_root = Path(entry["spec_root"]).expanduser()
    if not spec_root.is_dir():
        return key, None, "spec_root do registro não encontrado"
    return key, Project(spec_root, _private_mode(key, spec_root)), ""


def retro_candidates(folders, use_registry: bool):
    """(caminho, construtor) de cada pasta e do registro; o construtor devolve (nome, Project | None, motivo) e só
    roda dentro do try de retro_collect, para que um projeto ilegível vá para Ignorados."""
    registry = load_registry()["projects"] if registry_path().exists() else {}
    privates = {k: v for k, v in registry.items() if _registry_private(v)}
    by_root = {str(Path(v["spec_root"]).expanduser().resolve()): k for k, v in privates.items()}
    out = []
    for folder in folders:
        path = folder.resolve()
        out.append((path, lambda path=path: _retro_folder_project(path, privates, by_root)))
    if use_registry:
        for key in sorted(privates):
            out.append((Path(privates[key]["spec_root"]).expanduser(),
                        lambda key=key: _retro_registry_project(key, privates[key])))
        for key in sorted(k for k, v in registry.items() if _registry_invalid(v)):
            out.append((Path(str(key)), lambda key=key: (key, None, "registro inválido (spec_root não é texto)")))
    return out


def retro_collect(folders, use_registry: bool, today_date: dt.date, stale_days: int):
    """Métricas dos projetos analisáveis e ignorados (pasta e motivo); a mesma pasta de specs conta uma vez.
    Projeto ilegível (arquivo ou pasta sem permissão, spec não UTF-8) vai para Ignorados, sem derrubar o relatório."""
    projects, ignored, seen = [], [], set()
    for path, build in retro_candidates(folders, use_registry):
        try:
            name, project, reason = build()
            if project is None:
                ignored.append({"path": str(path), "reason": reason})
                continue
            specs_dir = project.specs_dir.resolve()
            if specs_dir in seen:
                continue
            seen.add(specs_dir)
            if specs_dir.is_dir():
                list(specs_dir.iterdir())  # pasta sem permissão de leitura: PermissionError, não "sem specs"
            if not project.specs:
                legacy = [d for d in LEGACY_DIRS if (specs_dir / d).is_dir() and any((specs_dir / d).glob("*.md"))]
                reason = ("layout legado (pastas de status) — rode `migrate`" if legacy
                          else "nenhuma spec na pasta de specs")
                ignored.append({"path": str(path), "reason": reason})
                continue
            projects.append(retro_metrics(project, today_date, stale_days, name=name))
        except (OSError, UnicodeDecodeError, ValueError, KeyError, TypeError) as e:
            ignored.append({"path": str(path), "reason": f"ilegível ({type(e).__name__})"})
    return projects, ignored


def retro_report(projects, ignored, stale_days: int) -> dict:
    findings = retro_findings(projects)
    return {
        "retro_version": RETRO_VERSION,
        "generated_at": dt.datetime.now().replace(microsecond=0).isoformat(),
        "installed_tool": SDD_TOOL_VERSION,
        "stale_days": stale_days,
        "projects": projects,
        "findings": findings,
        "skill_suggestions": retro_skill_suggestions(findings, len(projects)),
        "ignored": ignored,
    }


def _counts(mapping: dict) -> str:
    return ", ".join(f"{k} {v}" for k, v in mapping.items()) or "—"


def _tool_cell(tool: dict) -> str:
    state = _tool_state(tool)
    return tool["project"] if state == "desconhecida" else f"{tool['project']} ({state})"


def render_retro_md(report: dict) -> str:
    projects, findings = report["projects"], report["findings"]
    lines = ["# Retrospectiva SDD", "", "## Resumo", "",
             (f"- Gerado em {report['generated_at']} · ferramenta instalada {report['installed_tool']} · "
              f"parada = mais de {report['stale_days']} dias sem atividade"),
             (f"- Projetos analisados: {len(projects)} ({sum(1 for p in projects if p['private'])} em modo privado); "
              f"ignorados: {len(report['ignored'])}"),
             f"- Specs: {sum(p['specs']['total'] for p in projects)}; achados: {len(findings)}"]
    by_rule = Counter(f["rule"] for f in findings)
    if by_rule:
        lines.append("- Achados por regra: " + ", ".join(
            f"{r} {RETRO_RULES.get(r, r)} {by_rule[r]}" for r in sorted(by_rule)))
    lines += ["", "## Projetos", "",
              ("| Projeto | Privado | Specs | Por status | Ferramenta | Última atividade | Paradas | Sem G7 | "
               "Lead time (mediana/p90) | FAIL atual | FAIL no histórico | FAIL na spec | "
               "Evidência G0–G5 (gerada/manual/humana/à mão) | Emendas | Impedimentos (abertos/velhos) |"),
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in projects:
        lead = p["lead_time_days"]
        lead_text = "—" if lead["median"] is None else f"{lead['median']:g}/{lead['p90']} dias"
        history = "sem histórico" if p["fail_history"] is None else str(p["fail_history"])
        ev = p["evidence"]
        imp = p["impediments"]
        lines.append(" | ".join([
            f"| {md_cell(p['name'])}", "sim" if p["private"] else "não", str(p["specs"]["total"]),
            md_cell(_counts(p["specs"]["by_status"])), _tool_cell(p["tool"]), p["last_activity"] or "—",
            str(len(p["stale"])), str(len(p["unclosed"])), lead_text,
            str(sum(c["FAIL"] for c in p["gates"].values())), history, str(p.get("fail_recorded", 0)),
            "/".join(str(ev[o]) for o in RETRO_ORIGINS), str(p["amendments"]["total"]),
            f"{imp['total']} ({imp['open']}/{len(imp['old'])})"]) + " |")
    lines += ["", "## N/A por gate", "", "N/A / linhas registradas (PASS, FAIL ou N/A).", "",
              "| Projeto | " + " | ".join(GATE_ROWS) + " |", "|---|" + "---|" * len(GATE_ROWS)]
    for p in projects:
        cells = [f"{p['na_by_gate'][g]['na']}/{p['na_by_gate'][g]['total']}" for g in GATE_ROWS]
        lines.append(f"| {md_cell(p['name'])} | " + " | ".join(cells) + " |")
    lines += ["", "## Achados", ""]
    if findings:
        lines += ["| Regra | Projeto | Valor | Ação |", "|---|---|---|---|"]
        lines += [f"| {f['rule']} {RETRO_RULES.get(f['rule'], '')} | {md_cell(f['project'])} | {md_cell(f['value'])} "
                  f"| {md_cell(f['action'])} |" for f in findings]
    else:
        lines.append("Nenhum achado.")
    lines += ["", "## O que ajustar na skill", ""]
    if report["skill_suggestions"]:
        lines += ["Regras que disparam em metade dos projetos ou mais (mínimo 2). Só sugestão: nenhuma spec é criada.",
                  "", "| Regra | Projetos | Sugestão de spec |", "|---|---|---|"]
        lines += [f"| {s['rule']} {RETRO_RULES.get(s['rule'], '')} | {s['projects']} de {len(projects)} "
                  f"| {md_cell(s['suggestion'])} |" for s in report["skill_suggestions"]]
    else:
        lines.append("Nenhuma regra disparou em metade dos projetos ou mais.")
    lines += ["", "## Ignorados", ""]
    if report["ignored"]:
        lines += ["| Pasta | Motivo |", "|---|---|"]
        lines += [f"| {md_cell(i['path'])} | {md_cell(i['reason'])} |" for i in report["ignored"]]
    else:
        lines.append("Nenhum.")
    return "\n".join(lines) + "\n"


def stale_days_arg(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError(f"--stale-days precisa ser inteiro >= 1 (recebido: {value!r})")
    return number


def cmd_retro(folders, use_registry: bool, stale_days: int, as_json: bool, out, root=None):
    """Retrospectiva só de leitura: nada é gravado além de --out; o git roda só com `log`."""
    paths = [Path(f).expanduser() for f in folders]
    for folder, path in zip(folders, paths):
        if not path.is_dir():
            die(f"pasta não encontrada: {folder}")
    if not paths and not use_registry:
        paths = [Path(root).resolve() if root else find_root(Path.cwd())]
    projects, ignored = retro_collect(paths, use_registry, dt.date.today(), stale_days)
    if not projects:
        listed = "".join(f"\n  {i['path']}: {i['reason']}" for i in ignored)
        die("nenhum projeto SDD encontrado" + (f" — ignorados:{listed}" if listed else ""))
    report = retro_report(projects, ignored, stale_days)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n" if as_json else render_retro_md(report)
    if out:
        Path(out).write_text(text, encoding="utf-8")
        print(f"escrito: {out}")
    else:
        sys.stdout.write(text)
    return 0


# ---------------------------------------------------------------- export / board sync (agnostic)

def spec_record(project: Project, doc: Doc, plan) -> dict:
    wave = plan[0] if plan else {}
    state, label = (readiness(project, doc) if doc.tier != "epic" and doc.status in OPEN else (None, None))
    gates = gate_table(doc) or {}
    return {
        "id": doc.id, "title": doc.title, "tier": doc.tier, "type": doc.type, "status": doc.status,
        "created": doc.scalar("created"), "parent": doc.scalar("parent") or None,
        "depends_on": doc.list("depends_on"), "consumes_contract": doc.list("consumes_contract"),
        "contract_version": contract_version(doc), "touches": doc.list("touches"), "adrs": doc.list("adrs"),
        "external": doc.list("external"), "approved_by": doc.scalar("approved_by") or None,
        "approved_at": doc.scalar("approved_at") or None, "path": project.rel(doc.path),
        "wave": wave.get(doc.id), "readiness": {"state": state, "label": label} if state else None,
        "tests": plan_test_ids(doc) if doc.tier != "epic" else [],
        "gates": {g: {"status": gates[g]["status"], "evidence": gates[g]["evidence"]} for g in GATE_ROWS if g in gates},
        "impediments": impediments(doc),
        "next_step": spec_state(project, doc)[1],
    }


def build_export(project: Project) -> dict:
    plan = compute_waves(project)
    running, batch, held = next_batch(project, plan) if plan else ([], [], [])
    return {
        "sdd_tool_version": SDD_TOOL_VERSION,
        "generated_at": today(),
        "tracker": project.tracker(),
        "specs": [spec_record(project, project.specs[s], plan) for s in sorted(project.specs)],
        "adrs": [{"id": a.id, "title": a.title, "status": a.status, "origin": a.scalar("origin") or None,
                  "enforced_by": a.scalar("enforced_by") or None, "path": project.rel(a.path)}
                 for a in sorted(project.adrs.values(), key=lambda d: d.id)],
        "plan": {"cycle": plan is None, "running": running, "next_batch": batch,
                 "held": [{"id": s, "reason": r} for s, r in held]},
        "validation": [{"level": l, "subject": s, "message": m} for l, s, m in validate(project)],
    }


def cmd_export(project: Project, out):
    text = json.dumps(build_export(project), ensure_ascii=False, indent=2)
    if out:
        Path(out).write_text(text + "\n", encoding="utf-8")
        print(f"escrito: {out}")
    else:
        print(text)
    return 0


def required_structure(project: Project) -> dict:
    t = project.tracker()
    return {
        "statuses": sorted({v for v in t["statuses"].values() if v}),
        "issue_types": sorted({v for v in t["issue_types"].values() if v}),
        "labels": sorted(set(t["labels"]) | {t["blocked_label"]}),
        "relations": ["parent (épico → spec)", "blocks (dependência → dependente)"],
    }


def structure_operations(project: Project, structure: dict):
    ops = []
    need = required_structure(project)
    for key, op in (("statuses", "create_status"), ("issue_types", "create_issue_type"), ("labels", "create_label")):
        have = {norm(str(x)) for x in (structure.get(key) or [])}
        for value in need[key]:
            if norm(value) not in have:
                ops.append({"op": op, "name": value})
    return ops


def sync_operations(project: Project, board):
    t = project.tracker()
    provider, statuses = t["provider"], t["statuses"]
    ops = []
    for doc in sorted(project.specs.values(), key=lambda d: d.id):
        ref = project.external_ref(doc)
        if not ref:
            if doc.status == "deprecated":
                continue
            parent = project.specs.get(doc.scalar("parent"))
            ops.append({
                "op": "create_item", "spec": doc.id, "title": f"[{doc.id}] {doc.title}",
                "issue_type": t["issue_types"].get("epic" if doc.tier == "epic" else doc.type, ""),
                "parent": (project.external_ref(parent) or f"{parent.id} (crie o épico primeiro e rode sync de novo)")
                          if parent else "",
                "labels": list(t["labels"]) + [doc.id], "status": statuses.get(doc.status, ""),
                "spec_path": project.rel(doc.path),
                "then": f"set {doc.id} external=[{provider}:<chave-criada>]",
            })
            continue
        if board is None:
            continue
        item = board.get(ref)
        if item is None:
            ops.append({"op": "missing_on_board", "spec": doc.id, "ref": ref})
            continue
        want_status = statuses.get(doc.status, "")
        if want_status and norm(str(item.get("status", ""))) != norm(want_status):
            ops.append({"op": "transition", "spec": doc.id, "ref": ref, "from": item.get("status"), "to": want_status})
        stops = open_impediments(doc)
        if bool(item.get("blocked")) != bool(stops):
            ops.append({"op": "set_blocked" if stops else "clear_blocked", "spec": doc.id, "ref": ref,
                        "label": t["blocked_label"],
                        "comment": "; ".join(f"{doc.id}/{impediment_label(i)}: {i['Descrição']}" for i in stops)})
        for dep in doc.list("depends_on"):
            dep_ref = project.external_ref(project.specs[dep]) if dep in project.specs else ""
            if dep_ref and ref not in (board.get(dep_ref, {}).get("blocks") or []):
                ops.append({"op": "link", "type": "blocks", "from": dep_ref, "to": ref, "spec": doc.id})
    if board is not None:
        known = {project.external_ref(d) for d in project.specs.values()}
        for ref in sorted(set(board) - known):
            ops.append({"op": "orphan", "ref": ref, "note": "item com label SDD no board sem spec correspondente"})
    return ops


def cmd_sync(project: Project, board_file, as_json: bool, check: bool, structure: bool = False):
    t = project.tracker()
    if structure:
        print(json.dumps({"provider": t["provider"], "project": t["project"], "structure": required_structure(project)},
                         ensure_ascii=False, indent=2))
        return 0
    if t["provider"] == "none":
        print("tracker.provider = none — o repositório é o único board. Nada a sincronizar.")
        return 0
    board, structure_ops = None, []
    if board_file:
        raw = json.loads(Path(board_file).read_text(encoding="utf-8"))
        board = {i["ref"]: i for i in raw.get("items", []) if isinstance(i, dict) and i.get("ref")}
        if isinstance(raw.get("structure"), dict):
            structure_ops = structure_operations(project, raw["structure"])
    ops = structure_ops + sync_operations(project, board)
    if as_json:
        print(json.dumps({"provider": t["provider"], "project": t["project"], "operations": ops}, ensure_ascii=False, indent=2))
    else:
        print(f"Board: {t['provider']} · {t['project']} — {len(ops)} operação(ões)")
        if board is None:
            print("(sem --board: só itens faltantes; gere o snapshot pelo adaptador para conferir status, bloqueios e vínculos)")
        for op in ops:
            details = ", ".join(f"{k}={v}" for k, v in op.items() if k != "op" and v not in ("", [], None))
            print(f"  {op['op']:<16} {details}")
    return 1 if check and ops else 0


# ---------------------------------------------------------------- pull requests (agnostic)

class _Blank(dict):
    def __missing__(self, key):
        return ""


def sub_text(doc: Doc, section: str, sub: str) -> str:
    content = COMMENT_RE.sub("", doc.section(section) or "")
    return (find_sub(parse_subsections(content), sub) or "").strip()


def labeled_line(doc: Doc, section: str, label: str) -> str:
    content = COMMENT_RE.sub("", doc.section(section) or "")
    m = re.search(rf"\*\*{re.escape(label)}:\*\*\s*(.+)", content)
    return m.group(1).strip() if m else ""


PR_TEMPLATE_CANDIDATES = (".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md",
                          "docs/pull_request_template.md", ".gitlab/merge_request_templates/Default.md",
                          ".azuredevops/pull_request_template.md")
PR_SECTION_KEYWORDS = (("risk", ("risco", "risk", "rollback", "rollout")),
                       ("test", ("teste", "test", "como testar", "how to test")),
                       ("summary", ("resumo", "summary", "descricao", "description", "o que", "what")))


def detect_team_conventions(first_parent_parents, subjects, files, hooks_path="") -> dict:
    """Convenções do time: forma de merge, padrão de mensagens, gerenciador de hooks e template de PR."""
    if not first_parent_parents:
        merge = "desconhecida"
    else:
        merges = sum(1 for n in first_parent_parents if n > 1)
        merge = "merge" if merges / len(first_parent_parents) >= 0.2 else "linear"
    recent = list(subjects)[:50]
    if not recent:
        commits = "desconhecida"
    else:
        conventional = sum(1 for s in recent if CONVENTIONAL_RE.match(s))
        commits = "conventional" if conventional / len(recent) >= 0.8 else "livre"
    hooks = "core.hooksPath" if hooks_path else next((label for name, label in TEAM_HOOK_MARKERS if name in files), "nenhum")
    template = next((c for c in PR_TEMPLATE_CANDIDATES if c in files), "")
    return {"merge": merge, "commits": commits, "hooks": hooks, "pr_template": template}


def team_conventions(project: Project) -> dict:
    root = project.root
    base = project.cfg("base_branch", "main")
    if run_git(root, "rev-parse", "--verify", "--quiet", base)[0] != 0:
        base = "HEAD"
    parents = [len(line.split()) for line in
               run_git(root, "log", "--first-parent", "-n", "200", "--format=%P", base)[1].splitlines()]
    subjects = run_git(root, "log", "--no-merges", "-n", "50", "--format=%s", base)[1].splitlines()
    files = {name for name in PR_TEMPLATE_CANDIDATES + tuple(n for n, _ in TEAM_HOOK_MARKERS) if (root / name).exists()}
    hooks_path = run_git(root, "config", "--get", "core.hooksPath")[1].strip()
    return detect_team_conventions(parents, subjects, files, hooks_path)


def write_team_block(config_path: Path, conv: dict):
    """Grava (ou troca) o bloco `team:` no sdd-config do spec_root."""
    lines = config_path.read_text(encoding="utf-8").split("\n") if config_path.exists() else []
    out, skipping = [], False
    for line in lines:
        if line.startswith(("team:", "# Convenções do time")):
            skipping = True
            continue
        if skipping and (line.startswith((" ", "\t")) or not line.strip()):
            continue
        skipping = False
        out.append(line)
    block = ["# Convenções do time (detectadas por `private init`/`private detect`; corrija se preciso)", "team:"]
    block += [f'  {key}: "{value}"' if key == "pr_template" else f"  {key}: {value}" for key, value in conv.items()]
    text = "\n".join(out).rstrip("\n") + "\n\n" + "\n".join(block) + "\n"
    config_path.write_text(text, encoding="utf-8")


def describe_team(conv: dict) -> str:
    return (f"Detectado: merge {conv['merge']} · commits {conv['commits']} · hooks {conv['hooks']} · "
            f"template {conv['pr_template'] or 'nenhum'}")


def plan_sentences(doc: Doc):
    """Testes do plano em linguagem natural, sem IDs nem `→ caminho::nome`."""
    out = []
    for line in COMMENT_RE.sub("", doc.section("Plano de Testes") or "").splitlines():
        if not TEST_ID_RE.search(line):
            continue
        text = re.sub(r"^\s*-\s*\*\*[A-Z0-9]+-\d+\*\*\s*[—–-]\s*", "", line)
        text = TEST_TARGET_RE.sub("", text)
        text = re.sub(r"\(guarda[^)]*\)\s*", "", text).strip()
        if text:
            out.append(f"- {text}")
    return out


def private_pr_parts(docs) -> dict:
    summary, tests, risk = [], [], []
    for d in docs:
        overview = COMMENT_RE.sub("", d.section("Visão Geral") or d.section("Problema") or "").strip()
        motivation = labeled_line(d, "Motivação", "Motivação")
        summary += [p for p in (overview, motivation) if p]
        tests += plan_sentences(d)
        rollout = COMMENT_RE.sub("", d.section("Plano de Rollout") or "").strip()
        rollback = labeled_line(d, "Mudança Proposta", "Rollback")
        risk += [rollout] if rollout else ([f"Rollback: {rollback}"] if rollback else [])
    return {"summary": "\n\n".join(summary) or "—", "test": "\n".join(tests) or "—", "risk": "\n\n".join(risk) or "—"}


def fill_team_template(template: str, parts: dict) -> str:
    """Preenche as seções do template do time por título; as demais ficam como estão."""
    out, filling = [], False
    for line in template.split("\n"):
        if line.startswith("#"):
            heading = norm(line.lstrip("#"))
            kind = next((k for k, words in PR_SECTION_KEYWORDS if any(w in heading for w in words)), None)
            if filling:
                out.append("")
            out.append(line)
            filling = kind is not None
            if filling:
                out += [parts[kind]]
            continue
        if filling:
            if line.strip().startswith("<!--"):
                out.insert(len(out) - 1, line)
            continue
        out.append(line)
    return "\n".join(out).rstrip("\n") + "\n"


def private_pr(project: Project, docs):
    team = project.cfg_map("team")
    if len(docs) == 1:
        title, conv = docs[0].title, CONVENTIONAL_BY_TYPE.get(docs[0].type, "feat")
    else:
        parents = {d.scalar("parent") for d in docs}
        epic = project.specs.get(parents.pop()) if len(parents) == 1 else None
        title = epic.title if epic else "; ".join(d.title for d in docs)
        convs = {CONVENTIONAL_BY_TYPE.get(d.type, "feat") for d in docs}
        conv = "feat" if "feat" in convs else min(convs)
    if team.get("commits") == "conventional":
        lowered = title[0].lower() + title[1:] if len(title) > 1 and title[0].isupper() and title[1].islower() else title
        title = f"{conv}: {lowered}"
    parts = private_pr_parts(docs)
    template_path = project.root / team["pr_template"] if team.get("pr_template") else None
    if template_path and template_path.exists():
        body = fill_team_template(template_path.read_text(encoding="utf-8"), parts)
    else:
        body = (f"## O que muda\n\n{parts['summary']}\n\n## Como testar\n\n{parts['test']}\n\n"
                f"## Riscos e rollback\n\n{parts['risk']}\n")
    return title, body


def pr_title(project: Project, docs) -> str:
    fmt = project.cfg("pr_title", PR_TITLE_DEFAULT)
    if len(docs) == 1:
        d = docs[0]
        values = {"conv": CONVENTIONAL_BY_TYPE.get(d.type, "feat"), "type": d.type, "title": d.title,
                  "id": d.id, "scope": d.scalar("scope")}
    else:
        parents = {d.scalar("parent") for d in docs}
        epic = project.specs.get(parents.pop()) if len(parents) == 1 else None
        convs = {CONVENTIONAL_BY_TYPE.get(d.type, "feat") for d in docs}
        values = {"conv": "feat" if "feat" in convs else min(convs), "type": "wave",
                  "title": epic.title if epic else "; ".join(d.title for d in docs),
                  "id": ", ".join(d.id for d in docs), "scope": ""}
    title = values["title"]
    if len(title) > 1 and title[0].isupper() and title[1].islower():
        values["title"] = title[0].lower() + title[1:]
    return re.sub(r"\(\)", "", fmt.format_map(_Blank(values))).strip()


def pr_body(project: Project, docs, decisions=()) -> str:
    many = len(docs) > 1
    out = [f"<!-- sdd: {' '.join(d.id for d in docs)} — gerado por spec_graph.py pr -->", "", "## Resumo", ""]
    for d in docs:
        summary = (sub_text(d, "Relatório de Entrega", "O que foi entregue")
                   or COMMENT_RE.sub("", d.section("Visão Geral") or d.section("Problema") or "").strip())
        why = labeled_line(d, "Motivação", "Motivação") or COMMENT_RE.sub("", d.section("Causa Raiz") or "").strip()
        prefix = f"**{d.id}** — " if many else ""
        out.append(f"{prefix}{summary}".strip())
        if why:
            out += ["", f"**Por quê:** {why}"]
        out.append("")
    out += ["## Specs", "", "| Spec | Título | Tier · Tipo | Status | Board |", "|---|---|---|---|---|"]
    for d in docs:
        out.append(f"| [{d.id}]({project.rel(d.path)}) | {md_cell(d.title)} | {d.tier} · {d.type} | {d.status} "
                   f"| {md_cell(', '.join(d.list('external')) or '—')} |")
    out.append("")
    for heading, render in (("Como foi feito", pr_how), ("Arquitetura", pr_architecture),
                            ("Como foi testado", pr_tests), ("Risco, rollout e rollback", pr_rollout),
                            ("Breaking changes", pr_breaking), ("Gates", pr_gates)):
        out += [f"## {heading}", ""]
        for d in docs:
            if many:
                out += [f"### {d.id} — {d.title}", ""]
            out += [render(project, d), ""]
    extras = [d for d in docs if impediments(d) or parse_tables(COMMENT_RE.sub("", d.section("Emendas") or "")) and
              any(rows for _, rows in parse_tables(COMMENT_RE.sub("", d.section("Emendas") or "")))]
    if extras:
        out += ["## Impedimentos e emendas", ""]
        for d in extras:
            if many:
                out += [f"### {d.id}", ""]
            for name in ("Registro de Impedimentos", "Emendas"):
                content = COMMENT_RE.sub("", d.section(name) or "").strip()
                if any(rows for _, rows in parse_tables(content)):
                    out += [f"**{name}**", "", content, ""]
    if decisions:
        out += ["## Decisões a confirmar", "",
                ("O agente decidiu na ausência da pessoa. O merge feito por ela confirma as decisões abaixo; para recusar uma, "
                 "responda antes do merge."), "", *(line for d in decisions for line in decision_lines(d)), ""]
    out += ["## Checklist", "",
            "- [ ] Spec(s) aprovada(s) (H1) e gates G0–G4 com evidência",
            "- [ ] Testes do plano (unitários, integração, contrato, E2E) passando no CI",
            "- [ ] Padrão arquitetural existente mantido, ou desvio coberto por ADR aprovado",
            "- [ ] Nenhuma alteração fora do escopo (`touches`) da spec",
            "- [ ] Documentação e CHANGELOG (Keep a Changelog) atualizados quando aplicável",
            "- [ ] Sem segredos ou dados sensíveis no código ou nos logs", ""]
    refs = [d.id for d in docs] + [e.split(":", 1)[1] for d in docs for e in d.list("external")]
    out.append("Refs: " + ", ".join(refs))
    return "\n".join(out) + "\n"


def capitalized(text: str) -> str:
    return text[:1].upper() + text[1:]


def pr_how(project, d):
    return capitalized(sub_text(d, "Relatório de Entrega", "Como foi feito") or
                       labeled_line(d, "Decisão Arquitetural", "Decisão") or
                       COMMENT_RE.sub("", d.section("Mudança Proposta") or "").strip() or "—")


def pr_architecture(project, d):
    lines = []
    ref = labeled_line(d, "Decisão Arquitetural", "Contexto") or labeled_line(d, "Mudança Proposta", "Padrão seguido")
    if ref:
        lines.append(f"- **Padrão seguido:** {ref}")
    deviation = labeled_line(d, "Decisão Arquitetural", "Desvio do padrão existente")
    lines.append(f"- **Desvio do padrão existente:** {deviation or 'Nenhum'}")
    for aid in d.list("adrs"):
        a = project.adrs.get(aid)
        lines.append(f"- {aid} — {a.title} ({a.status})" if a else f"- {aid}")
    return "\n".join(lines)


def pr_tests(project, d):
    verification = sub_text(d, "Relatório de Entrega", "Verificação")
    if any(rows for _, rows in parse_tables(verification)):
        return verification
    return "Testes do plano (ainda sem Relatório de Entrega): " + (", ".join(f"`{d.id}:{t}`" for t in plan_test_ids(d)) or "—")


def pr_rollout(project, d):
    rollout = COMMENT_RE.sub("", d.section("Plano de Rollout") or "").strip()
    return rollout or (f"- **Rollback:** {labeled_line(d, 'Mudança Proposta', 'Rollback')}"
                       if labeled_line(d, "Mudança Proposta", "Rollback") else "—")


def pr_breaking(project, d):
    """O que quebra vem da chave `breaking` da spec; uma emenda (contract_version > 1) não é quebra por si só."""
    if d.scalar("breaking"):
        return d.scalar("breaking")
    v = contract_version(d)
    return f"Nenhuma (contrato em v{v}; emendas compatíveis — ver Emendas)" if v > 1 else "Nenhuma"


def pr_gates(project, d):
    return COMMENT_RE.sub("", d.section("Registro de Gates") or "").strip() or "—"


def cmd_pr(project: Project, ids, title_only: bool, out):
    docs = []
    for sid in ids:
        d = project.specs.get(sid)
        if d is None:
            die(f"{sid} não encontrada")
        docs += [k for k in project.children(sid) if k.status in APPROVED_PLUS] if d.tier == "epic" else [d]
    if not docs:
        die("nenhuma spec executável aprovada para o PR")
    decisions = [] if title_only else unconfirmed_decisions(project, docs)
    if project.private:
        if decisions:
            print("Decisões a confirmar com a pessoa, fora do corpo do PR, que é do time:", file=sys.stderr)
            print("\n".join(line for d in decisions for line in decision_lines(d)), file=sys.stderr)
        title, body = private_pr(project, docs)
        patterns, allow = leak_rules(project)
        found = leak_findings(title, "título", patterns, allow)
        found += leak_findings("" if title_only else body, "corpo do PR", patterns, allow)
        if found:
            for origin, number, label, snippet in found:
                print(f"[LEAK] FAIL {origin}:{number} — {label} — \"{snippet}\"")
            print("pr: o PR teria marcas do SDD — ajuste a spec e gere de novo (nada foi gravado)")
            return 1
        if title_only:
            print(title)
        elif out:
            Path(out).write_text(body, encoding="utf-8")
            print(title)
        else:
            print(title + "\n\n" + body)
        return 0
    title = pr_title(project, docs)
    if title_only:
        print(title)
        return 0
    body = pr_body(project, docs, decisions)
    if out:
        Path(out).write_text(body, encoding="utf-8")
        print(title)
    else:
        print(title + "\n\n" + body)
    return 0


def cmd_pr_check(project: Project, title, body, body_file, base):
    title = title if title is not None else os.environ.get("PR_TITLE", "")
    if body_file:
        body = Path(body_file).read_text(encoding="utf-8")
    body = body if body is not None else os.environ.get("PR_BODY", "")
    results = []
    # Only declared specs count (title, "Refs:" line, sdd marker); narrative mentions in the body don't.
    declared = set(SPEC_REF_RE.findall(title))
    for line in body.splitlines():
        if re.match(r"^\s*(refs\s*:|<!--\s*sdd:)", line, re.IGNORECASE):
            declared |= set(SPEC_REF_RE.findall(line))
    refs = sorted(declared) if declared else sorted(set(SPEC_REF_RE.findall(body)))
    title_level = "WARN" if project.cfg("pr_title_policy", "fail") == "warn" else "FAIL"
    bare = re.sub(r"\s*\[no-spec\]\s*", " ", title, flags=re.IGNORECASE).replace(" :", ":").strip()
    m = CONVENTIONAL_RE.match(bare)
    if not m or m.group(1).lower() not in COMMIT_TYPES:
        results.append((title_level, "PR", (f"título fora do Conventional Commits: '{title[:60]}' — use "
                                            f"<tipo>(escopo)?: descrição [SPEC-NNNN] (tipos: {', '.join(COMMIT_TYPES)}); "
                                            "gere com `pr SPEC-X --title`")))
    try:
        max_len = int(project.cfg("pr_title_max", "100"))
    except ValueError:
        max_len = 100
    if len(title) > max_len:
        results.append((title_level, "PR", f"título com {len(title)} caracteres (máximo {max_len})"))
    docs = []
    if not refs:
        if "[no-spec]" in title.lower():
            results.append(("WARN", "PR", "PR marcado [no-spec] — reviewer confirma que não há mudança de comportamento"))
            base_ref = base or project.cfg("base_branch", "main")
            changed = changed_files(project.root, base_ref)
            if changed is None:
                results.append(("WARN", "PR", f"[no-spec] sem a lista de arquivos: o git não comparou a branch com '{base_ref}'"))
            else:
                code_files = [f for f in changed if not (f.endswith(".md") or f.startswith("docs/"))]
                if code_files:
                    results.append(("WARN", "PR", "[no-spec] altera arquivos que não são documentação: " + ", ".join(code_files[:8])
                                    + " — se muda comportamento, precisa de spec (mesmo lite, criada na hora)"))
        else:
            results.append(("FAIL", "PR", ("PR não referencia nenhuma spec (SPEC-NNNN no título ou corpo); "
                                           "mudança sem comportamento: marque [no-spec] no título")))
    for ref in refs:
        d = project.specs.get(ref)
        if d is None:
            results.append(("FAIL", "PR", f"{ref} não existe em docs/specs"))
        elif d.tier == "epic":
            results.append(("INFO", "PR", f"{ref} é épico — verificando só as specs executáveis citadas"))
        elif d.status not in APPROVED_PLUS:
            results.append(("FAIL", "H1", f"{ref} está '{d.status}' — só entra com spec aprovada pelo humano"))
        else:
            docs.append(d)
    if docs:
        ids = {d.id for d in docs}
        guardrails, problems = guardrail_settings(project)
        results += [("FAIL", "ACH", problem) for problem in problems]
        results += [("FAIL", "G0", problem) for problem in property_settings(project)[1]]
        for level, subject, msg in validate(project, ids):
            if level == "ERROR" and subject in ids:
                results.append(("FAIL", "G0", f"{subject}: {msg}"))
        for d in docs:
            gates = gate_table(d) or {}
            missing = [g for g in MERGE_GATES if not gate_ok(gates, g)]
            if missing:
                results.append(("FAIL", "gates", f"{d.id}: sem PASS/N/A com evidência em {', '.join(missing)} antes do merge"))
            for item in open_impediments(d):
                results.append(("FAIL", "IMP", f"{d.id}: impedimento aberto {impediment_label(item)} — {item['Descrição']}"))
            pending = pending_findings(project, d.id)
            if pending:
                results.append(("FAIL" if guardrails["policy"] == "fail" else "WARN", "ACH", f"{d.id}: {pending_text(pending)}"))
            _, spec_results = verify_spec(project, d.id, base)
            results += [(lvl, gate, f"{d.id}: {msg}") for lvl, gate, msg in spec_results if lvl in ("FAIL", "WARN")]
        base_ref = base or project.cfg("base_branch", "main")
        changed = changed_files(project.root, base_ref)
        if changed is None:
            results.append(("FAIL", "G4", f"escopo não verificado: o git não comparou a branch com '{base_ref}'"))
        else:
            allowed = [p for d in docs for p in d.list("touches")] + project.scope_exempt()
            outside = [f for f in changed if not matches_any(f, allowed)]
            if outside:
                results.append(("FAIL", "G4", "arquivos do PR fora do `touches` das specs citadas: " + ", ".join(outside[:10])
                                + (" …" if len(outside) > 10 else "")))
    if refs and "## Como foi testado" not in body:
        results.append(("WARN", "PR", "corpo fora do padrão — gere com `spec_graph.py pr <SPEC-ID>`"))
    header = f"pr-check — specs: {', '.join(refs) or 'nenhuma'}"
    return print_results(header, results)


# ---------------------------------------------------------------- vendor (enforcement outside the model)

PR_TEMPLATE_PATHS = {
    "github": ".github/pull_request_template.md",
    "gitlab": ".gitlab/merge_request_templates/Default.md",
    "azure": ".azuredevops/pull_request_template.md",
}
CI_TARGETS = {
    "github": ("ci/github-actions.yml", ".github/workflows/sdd.yml"),
    "gitlab": ("ci/gitlab-ci.yml", "ci/sdd.gitlab-ci.yml"),
    "generic": ("ci/sdd-check.sh", "tools/sdd/ci-check.sh"),
}
AGENT_FILES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md")
AGENT_BLOCK_RE = re.compile(r"<!-- sdd:start -->.*?<!-- sdd:end -->\n?", re.DOTALL)


CODEOWNERS_PATHS = {"github": ".github/CODEOWNERS", "gitlab": ".gitlab/CODEOWNERS"}


def cmd_vendor(project: Project, ci, pr_template, hooks: bool, agents: bool, changelog: bool, force: bool,
               codeowners=None, owner=None, overwrite=False):
    notes = []

    def put(rel: str, content: str, executable: bool = False, always: bool = False):
        dest = project.root / rel
        if dest.exists():
            current = dest.read_text(encoding="utf-8")
            if current == content:
                print(f"inalterado: {rel}")
                return
            if not (always or overwrite):
                changed = sum(1 for l in difflib.unified_diff(current.splitlines(), content.splitlines(), lineterm="")
                              if l[:1] in "+-" and l[:3] not in ("+++", "---"))
                print(f"mantido (customizado no projeto, {changed} linha(s) diferem do modelo da skill): {rel} — "
                      "revise e, se quiser o modelo, use --overwrite")
                return
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        if executable:
            dest.chmod(0o755)
        print(f"escrito: {rel}")

    def asset(name: str) -> str:
        path = ASSETS_DIR / name
        if not path.exists():
            die(f"asset não encontrado: {path}")
        return path.read_text(encoding="utf-8")

    put(VENDORED_TOOL, Path(__file__).read_text(encoding="utf-8"), executable=True, always=True)
    if ci:
        src, dest = CI_TARGETS[ci]
        put(dest, asset(src), executable=dest.endswith(".sh"))
        if ci == "gitlab":
            notes.append(f"inclua no .gitlab-ci.yml: `include: {{ local: '{dest}' }}`")
        if ci == "generic":
            notes.append(f"no seu CI, exporte PR_TITLE, PR_BODY e BASE_REF e rode `{dest}` com histórico completo do git")
    if pr_template:
        put(PR_TEMPLATE_PATHS[pr_template], asset("pull_request_template.md"))
    if hooks:
        put(".githooks/commit-msg", asset("hooks/commit-msg"), executable=True)
        put(".githooks/pre-commit", asset("hooks/pre-commit"), executable=True)
        notes.append("ative os hooks (decisão do time): `git config core.hooksPath .githooks` "
                     "— ou chame os mesmos scripts pelo husky/lefthook/pre-commit que o projeto já usa")
    if codeowners:
        if not owner:
            die("--codeowners exige --owner (ex: @usuario ou @org/time)")
        extra = [CI_TARGETS[ci][1]] if ci else []
        lines = ["# SDD: arquivos de controle exigem revisão de quem responde pelo processo"] + \
                [f"/{path} {owner}" for path in CONTROL_PATHS + extra]
        if codeowners in CODEOWNERS_PATHS:
            put(CODEOWNERS_PATHS[codeowners], "\n".join(lines) + "\n")
            notes.append("ative 'exigir revisão de code owners' na proteção da branch para o arquivo ter efeito")
        else:
            notes.append("plataforma sem CODEOWNERS: configure revisores obrigatórios por caminho para: "
                         + ", ".join(CONTROL_PATHS + extra))
    if changelog and not (project.root / "CHANGELOG.md").exists():
        put("CHANGELOG.md", asset("CHANGELOG.template.md"))
    if agents:
        block = asset("agents-snippet.md")
        existing = [f for f in AGENT_FILES if (project.root / f).exists()] or ["AGENTS.md"]
        for name in existing:
            path = project.root / name
            text = path.read_text(encoding="utf-8") if path.exists() else ""
            new = AGENT_BLOCK_RE.sub(block, text) if AGENT_BLOCK_RE.search(text) else (text.rstrip() + "\n\n" + block if text else block)
            if new != text:
                path.write_text(new, encoding="utf-8")
                print(f"atualizado: {name} (bloco SDD)")
        if existing == ["AGENTS.md"] and not any((project.root / f).exists() for f in ("CLAUDE.md", "GEMINI.md")):
            notes.append("criado AGENTS.md; Claude Code lê CLAUDE.md e Gemini lê GEMINI.md — crie-os com `@AGENTS.md` se usar essas ferramentas")
    for note in notes:
        print(f"→ {note}")
    return 0


def create_from_template(project: Project, template: str, folder: Path, prefix: str, title: str, slug):
    path = TEMPLATES_DIR / template
    if not path.exists():
        die(f"template não encontrado: {path}")
    number = project.next_number(prefix)
    new_id = f"{prefix}-{number:04d}"
    text = path.read_text(encoding="utf-8")
    text = text.replace("{{id}}", new_id).replace("{{created}}", today()).replace("{{title}}", title)
    text = set_meta(text, "title", title)
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{new_id}-{slugify(slug or title)}.md"
    return new_id, dest, text


def cmd_new(project: Project, tier: str, title: str, slug, parent):
    if parent:
        p = project.specs.get(parent)
        if p is None or p.tier != "epic":
            die(f"--parent {parent} não existe ou não é um épico")
        if tier == "epic":
            die("épico não pode ter parent")
    new_id, dest, text = create_from_template(project, f"template-{tier}.md", project.specs_dir, "SPEC", title, slug)
    if parent:
        text = set_meta(text, "parent", parent)
    dest.write_text(text, encoding="utf-8")
    print(f"{new_id}  {project.rel(dest)}")
    return 0


def cmd_new_adr(project: Project, title, slug, baseline=None):
    template = "template-adr.md"
    if baseline:
        if baseline not in PILLARS:
            die(f"pilar desconhecido '{baseline}' ({', '.join(PILLARS)})")
        template = f"adr-baseline/{baseline}.md"
        title = title or PILLARS[baseline][0]
    if not title:
        die("informe --title (ou --baseline <pilar>)")
    new_id, dest, text = create_from_template(project, template, project.adr_dir, "ADR", title, slug)
    dest.write_text(text, encoding="utf-8")
    print(f"{new_id}  {project.rel(dest)}")
    return 0


def cmd_set(project: Project, args):
    ids = [a for a in args if "=" not in a]
    pairs = [a.split("=", 1) for a in args if "=" in a]
    if not ids or not pairs:
        die("uso: set ID [ID ...] chave=valor [chave=valor ...]")
    if any("approved_contract" in key for key, _ in pairs):
        die("approved_contract é a prova do que a pessoa aprovou: só o `approve` a grava")
    docs = []
    for i in ids:
        doc = project.specs.get(i) or project.adrs.get(i)
        if doc is None:
            die(f"{i} não encontrado")
        docs.append(doc)
    for doc in docs:
        text = doc.text
        for key, raw in pairs:
            if raw == "today":
                value = today()
            elif raw.strip().startswith("["):
                value = parse_scalar(raw)
            else:
                value = raw
            if key == "status":
                allowed = ADR_STATUSES if doc.id.startswith("ADR-") else STATUSES
                if value not in allowed:
                    die(f"status '{value}' inválido para {doc.id} ({' | '.join(allowed)})")
            if key == "tier" and value not in TIERS:
                die(f"tier '{value}' inválido ({' | '.join(TIERS)})")
            text = set_meta(text, key, value)
            print(f"{doc.id}: {key} = {fmt_value(value)}")
        doc.path.write_text(text, encoding="utf-8")
    return 0


def cmd_next_id(project: Project, kind: str):
    prefix = "SPEC" if kind == "spec" else "ADR"
    print(f"{prefix}-{project.next_number(prefix):04d}")
    return 0


# ---------------------------------------------------------------- upgrade (bring old specs to the current templates)

def template_parts(tier: str):
    text = (TEMPLATES_DIR / f"template-{tier}.md").read_text(encoding="utf-8")
    fm, body = split_frontmatter(text)
    keys = [line.split(":", 1)[0].strip() for line in (fm or "").splitlines() if re.match(r"^[A-Za-z_][\w-]*\s*:", line)]
    meta = parse_yaml_subset(fm or "")
    return keys, meta, parse_sections(body)


def strip_number(heading: str) -> str:
    return re.sub(r"^\d+(\.\d+)*\.?\s*", "", heading).strip()


def upgrade_doc(doc: Doc):
    keys, tmeta, tsections = template_parts(doc.tier)
    text, changes = doc.text, []
    for key in keys:
        if key in doc.meta:
            continue
        default = tmeta.get(key, "")
        if isinstance(default, str) and "{{" in default:
            continue
        text = set_meta(text, key, default)
        changes.append(f"frontmatter +{key}: {fmt_value(default) or '(vazio)'}")
    lines = text.split("\n")
    required = [kw for kw, _ in REQUIRED_SECTIONS[doc.tier]]
    tnames = [strip_number(h) for h, _ in tsections]
    for keyword in required:
        if section_bounds(lines, keyword) is not None:
            continue
        idx = next((i for i, name in enumerate(tnames) if norm(keyword) in norm(name)), None)
        if idx is None:
            continue
        content = tsections[idx][1].replace("{{id}}", doc.id)
        if doc.status != "proposed":
            content = PLACEHOLDER_RE.sub("", content.replace(
                "{{- [ ] dúvida que precisa de resposta e quem responde | Nenhuma}}", "Nenhuma (seção adicionada por upgrade)"))
        block = [f"## {tnames[idx]}"] + content.rstrip("\n").split("\n") + [""]
        insert_at = None
        for later in tnames[idx + 1:]:
            bounds = section_bounds(lines, later)
            if bounds is not None:
                insert_at = bounds[0]
                break
        if insert_at is None:
            if lines and lines[-1].strip():
                lines.append("")
            lines += block
        else:
            lines[insert_at:insert_at] = block
        changes.append(f"seção +{tnames[idx]}")
    text = "\n".join(lines)
    gate_rows = [row for h, c in tsections if norm("Registro de Gates") in norm(h)
                 for _, rows in parse_tables(c) for row in rows]
    probe = Doc(doc.path, text)
    existing = gate_table(probe)
    if existing is not None:
        missing = [row for row in gate_rows if row[0].split()[0].upper() not in existing]
        if missing:
            lines = text.split("\n")
            start, end = section_bounds(lines, "Registro de Gates")
            last = max(i for i in range(start + 1, end) if lines[i].strip().startswith("|"))
            lines[last + 1:last + 1] = [f"| {row[0]} | PENDING | | |" for row in missing]
            text = "\n".join(lines)
            changes.append("gates +" + ", ".join(row[0].split()[0] for row in missing))
    return text, changes


def cmd_upgrade(project: Project, ids, apply: bool):
    targets = [project.specs[i] for i in ids] if ids else [d for _, d in sorted(project.specs.items())]
    total = 0
    for doc in targets:
        if doc.legacy or doc.tier not in TIERS:
            continue
        text, changes = upgrade_doc(doc)
        if not changes:
            continue
        total += 1
        print(f"{doc.id} [{doc.status}]")
        for change in changes:
            print(f"  {change}")
        if doc.status == "implemented" and doc.section("Relatório de Entrega") is None:
            print("  ⚠ implemented sem Relatório de Entrega: preencha a seção adicionada ou marque `legacy: true`")
        if apply:
            doc.path.write_text(text, encoding="utf-8")
    if not total:
        print("Todas as specs já estão no formato atual.")
    elif not apply:
        print(f"\nSimulação: {total} spec(s) seriam atualizadas. Rode com --apply para gravar.")
    else:
        print(f"\nAtualizadas {total} spec(s). Rode `validate` para ver o que ainda precisa ser preenchido.")
    return 0


def legacy_title(body: str, fallback: str) -> str:
    for line in body.split("\n"):
        if line.startswith("# "):
            title = re.sub(r"^(especifica[cç][aã]o t[eé]cnica|technical spec(ification)?|spec)\s*[:—-]\s*", "",
                           line[2:].strip(), flags=re.IGNORECASE)
            return title or fallback
    return fallback


def cmd_migrate(project: Project, apply: bool):
    items = []
    for folder in LEGACY_DIRS:
        d = project.specs_dir / folder
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.md")):
            m = re.match(r"^(\d{4}-\d{2}-\d{2})-(.+)$", p.stem)
            if m:
                created, slug = m.group(1), m.group(2)
            else:
                created, slug = dt.date.fromtimestamp(p.stat().st_mtime).isoformat(), p.stem
            items.append((created, p.name, folder, p, slug))
    if not items:
        print("Nada a migrar: nenhum .md em docs/specs/{proposed,approved,implemented,deprecated}/.")
        return 0
    items.sort()
    number = project.next_number("SPEC")
    plan = []
    for created, _, folder, src, slug in items:
        sid = f"SPEC-{number:04d}"
        number += 1
        plan.append((sid, created, folder, src, project.specs_dir / f"{sid}-{slugify(slug)}.md"))
    for sid, created, folder, src, dst in plan:
        print(f"{sid}  [{folder}]  {project.rel(src)}  →  {project.rel(dst)}")
    if not apply:
        print("\nSimulação. Rode novamente com --apply para executar.")
        return 0

    in_git = run_git(project.root, "rev-parse", "--is-inside-work-tree")[0] == 0
    for sid, created, folder, src, dst in plan:
        text = src.read_text(encoding="utf-8")
        fm, body = split_frontmatter(text)
        existing = parse_yaml_subset(fm) if fm is not None else {}
        meta = {
            "id": sid, "title": existing.get("title") or legacy_title(body, src.stem), "tier": "full",
            "type": "feature", "user_facing": "", "status": folder, "created": created, "legacy": True, "parent": "", "depends_on": [],
            "consumes_contract": [], "contract_version": "1", "touches": [], "adrs": [], "size": "M",
            "approved_by": "legacy" if folder in APPROVED_PLUS else "",
            "approved_at": created if folder in APPROVED_PLUS else "",
        }
        for k, v in existing.items():
            if k not in ("id", "status", "legacy"):
                meta[k] = v
        header = "\n".join(f"{k}: {fmt_value(v)}".rstrip() for k, v in meta.items())
        new_text = f"---\n{header}\n---\n{body.lstrip(chr(10))}"
        tracked = in_git and run_git(project.root, "ls-files", "--error-unmatch", str(src))[0] == 0
        if tracked:
            code, _, err = run_git(project.root, "mv", str(src), str(dst))
            if code != 0:
                die(f"git mv falhou para {src.name}: {err.strip()}")
        else:
            src.rename(dst)
        dst.write_text(new_text, encoding="utf-8")
    for folder in LEGACY_DIRS:
        d = project.specs_dir / folder
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()
    print(f"\nMigradas {len(plan)} spec(s) com `legacy: true` (validate checa só o frontmatter delas).")
    print("Specs abertas: reescreva no template atual, preencha depends_on/touches e remova `legacy` antes de planejar.")
    print("Links antigos por caminho (proposed/…/arquivo.md) precisam ser trocados por referências de ID.")
    if (project.specs_dir / "references").is_dir():
        print("docs/specs/references/ (template antigo) pode ser removida: os templates vivem na skill.")
    return 0


# ---------------------------------------------------------------- cli

def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="spec_graph.py",
        description="Ferramentas determinísticas do SDD: G0, ondas de execução, índice e G1/G4 via git.")
    parser.add_argument("--root", help="raiz do projeto (padrão: detectada a partir do diretório atual)")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("validate", help="G0: valida specs/ADRs (todos ou os IDs informados; épico inclui filhas)")
    p.add_argument("ids", nargs="*")
    p.add_argument("--staged", action="store_true", help="só specs/ADRs no stage do git, exceto rascunhos (pre-commit)")
    p.add_argument("--exclude-drafts", action="store_true", help="ignora erros de specs 'proposed' (CI)")
    p = sub.add_parser("status", help="fase atual e próximo passo obrigatório (todas as abertas ou os IDs)")
    p.add_argument("ids", nargs="*")
    p = sub.add_parser("export", help="estado completo em JSON neutro (para adaptadores de board e automações)")
    p.add_argument("--out")
    p = sub.add_parser("sync", help="operações para alinhar o board ao repositório (repo → board)")
    p.add_argument("--board", help="snapshot neutro do board em JSON (gerado pelo adaptador)")
    p.add_argument("--json", action="store_true")
    p.add_argument("--check", action="store_true", help="exit 1 se houver divergência")
    p.add_argument("--structure", action="store_true", help="imprime a estrutura que o board precisa ter (preparação)")
    p = sub.add_parser("pr", help="título e corpo padronizados de PR para uma ou mais specs (épico = filhas aprovadas)")
    p.add_argument("ids", nargs="+")
    p.add_argument("--title", action="store_true", help="imprime só o título")
    p.add_argument("--out", help="escreve o corpo nesse arquivo e imprime o título")
    p = sub.add_parser("pr-check", help="CI: PR cita specs aprovadas, gates G0–G4, TDD, escopo (usa PR_TITLE/PR_BODY)")
    p.add_argument("--title")
    p.add_argument("--body")
    p.add_argument("--body-file")
    p.add_argument("--base", help="ref da branch alvo (ex: origin/main)")
    p = sub.add_parser("vendor", help="instala no projeto o controle fora do modelo: script, CI, template de PR, hooks, bloco em AGENTS.md")
    p.add_argument("--ci", choices=tuple(CI_TARGETS))
    p.add_argument("--pr-template", choices=tuple(PR_TEMPLATE_PATHS))
    p.add_argument("--hooks", action="store_true")
    p.add_argument("--agents", action="store_true")
    p.add_argument("--changelog", action="store_true", help="cria CHANGELOG.md (Keep a Changelog) se não existir")
    p.add_argument("--codeowners", help="github | gitlab | outra (lista caminhos para revisores obrigatórios)")
    p.add_argument("--owner", help="dono dos arquivos de controle (ex: @usuario)")
    p.add_argument("--force", action="store_true", help="(compatibilidade) a ferramenta em tools/sdd é sempre atualizada")
    p.add_argument("--overwrite", action="store_true", help="substitui também arquivos customizados (workflow, template, hooks)")
    sub.add_parser("waves", help="plano de execução em ondas + próximo lote")
    sub.add_parser("next", help="próximo lote pronto para despachar")
    p = sub.add_parser("brief", help="resumo curto das specs que esperam o H1 (todas ou os IDs); só leitura")
    p.add_argument("ids", nargs="*")
    p = sub.add_parser("approve", help="registra o H1, ou a emenda, que uma pessoa já aprovou; uma spec inválida impede todas")
    p.add_argument("ids", nargs="+")
    p.add_argument("--by", required=True, help="quem aprovou; com `approvers` no sdd-config, um dos nomes de lá")
    p.add_argument("--via", required=True, help="onde a pessoa aprovou: chat, ou o link https:// do comentário")
    p = sub.add_parser("mandate", help="autorização de uma pessoa para o agente trabalhar sozinho, com prazo e escopo")
    actions = p.add_subparsers(dest="action", required=True)
    p = actions.add_parser("start", help="grava o mandato com as palavras da pessoa; só quando ela pedir")
    p.add_argument("--by", required=True, help="quem autoriza")
    p.add_argument("--until", required=True, help="prazo ISO 8601 com fuso, até 24 h à frente (ex: 2026-01-31T18:00:00-03:00)")
    p.add_argument("--objective", required=True, help="o que a pessoa pediu, palavra por palavra")
    p.add_argument("--scope", nargs="+", action="extend", required=True, metavar="SPEC-X", help="specs; um épico inclui as filhas de agora")
    p.add_argument("--rule", default="", help="regra da pessoa para dúvidas; completa a ordem de autonomy.doubt_sources")
    p.add_argument("--allow", action="append", choices=MANDATE_ALLOW, default=[], help="limite que a pessoa liberou")
    p = actions.add_parser("rehearse", help="os comandos que o mandato vai pedir, para ensaiar com a pessoa presente; não roda nenhum")
    p.add_argument("--scope", nargs="+", action="extend", metavar="SPEC-X", help="as specs do mandato; obrigatório para listar")
    p.add_argument("--allow", action="append", choices=MANDATE_ALLOW, default=[], help="limite que a pessoa vai liberar no mandato")
    p.add_argument("--json", action="store_true")
    p.add_argument("--record", metavar="COMANDO", help="anota o resultado de um comando da lista, com o texto exato; só com --result")
    p.add_argument("--result", choices=tuple(REHEARSAL_RESULTS), help="ok (rodou), refused (sem permissão) ou failed (rodou e falhou)")
    p = actions.add_parser("next", help="o que fazer agora (exit 0) ou por que parar (exit 3); só leitura")
    p.add_argument("--json", action="store_true")
    p.add_argument("--approvals-checked", action="store_true",
                   help="já conferi, e não há aprovação nova: anota na pasta do git e segue para o próximo passo")
    actions.add_parser("status", help="mandato ativo, tempo restante, limites e regra para dúvidas")
    p = actions.add_parser("stop", help="encerra os mandatos ativos de todas as worktrees; exit 1 se algum ficar ativo")
    p.add_argument("--by", required=True, help="quem encerra")
    p = actions.add_parser("decide", help="registra uma decisão que o agente tomou pela pessoa, com a prova e o jeito de desfazer")
    p.add_argument("--spec", dest="id", required=True, metavar="SPEC-X", help="spec do escopo do mandato")
    p.add_argument("--question", required=True, help="a dúvida")
    p.add_argument("--choice", required=True, help="o que foi decidido")
    p.add_argument("--why", required=True, help="por quê; em `recomendada`, por que as outras fontes não responderam")
    p.add_argument("--undo", default="", help="como desfazer; sem um jeito, a decisão é da pessoa: `impede --type decisão`")
    p.add_argument("--based-on", required=True, metavar="|".join(DECISION_BASES), help="de onde veio a resposta")
    p.add_argument("--source", action="append", default=[], help="a prova: ADR ou spec aprovada (adr), caminho do projeto ou "
                                                                 "atlas:<convenção> (padrao), link (pesquisa); repita para mais de uma")
    p.add_argument("--option", action="append", default=[], help="uma opção considerada; `pesquisa` pede ao menos duas")
    p = actions.add_parser("confirm", help="grava que a pessoa confirmou as decisões; uma inválida impede todas")
    p.add_argument("ids", nargs="+", metavar="DEC-NN")
    p.add_argument("--by", required=True, help="quem confirmou; com `approvers` no sdd-config, um dos nomes de lá")
    p.add_argument("--via", help="onde a pessoa respondeu: chat, ou o link https:// (o do PR, se foi o merge dela)")
    p = actions.add_parser("revert", help="grava que a pessoa recusou a decisão e abre o trabalho de desfazer")
    p.add_argument("id", metavar="DEC-NN")
    p.add_argument("--by", required=True, help="quem recusou; com `approvers` no sdd-config, um dos nomes de lá")
    p.add_argument("--reason", required=True, help="o motivo, nas palavras da pessoa")
    p = actions.add_parser("report", help="relatório de volta: o que precisa da pessoa, o que ficou pronto e o que parou; só leitura")
    p.add_argument("id", nargs="?", metavar="MAND-NNNN", help="padrão: o mandato ativo ou, sem ele, o mais recente")
    p = sub.add_parser("index", help="gera docs/specs/INDEX.md")
    p.add_argument("--stdout", action="store_true")
    p = sub.add_parser("release", help="PR de versão: índice, CHANGELOG e release_prepare com as specs fechadas desde a última")
    p.add_argument("--dry-run", action="store_true", help="só mostra as specs, as entradas e o comando")
    p = sub.add_parser("verify", help="G1/G4 via git: red antes do green, tags de teste, escopo")
    p.add_argument("id")
    p.add_argument("--base", help="branch base (padrão: base_branch do sdd-config.yml ou main)")
    p = sub.add_parser("impacted", help="specs afetadas por mudança no contrato/implementação de uma spec")
    p.add_argument("id")
    p = sub.add_parser("report", help="resumo de entrega (o que, como, verificação, gates) para PR/changelog")
    p.add_argument("id")
    p.add_argument("--changelog", action="store_true", help="entrada no formato Keep a Changelog")
    p = sub.add_parser("gate", help="registra um gate: --run gera a evidência executando os comandos do sdd-config")
    p.add_argument("id")
    p.add_argument("gate")
    p.add_argument("--run", action="store_true", help="executa validate/verify/comandos e grava PASS ou FAIL com a evidência")
    p.add_argument("--cwd", help="diretório onde rodar comandos e git (ex: worktree da spec); o registro vai para a spec do projeto atual")
    p.add_argument("--na", help="registra N/A com motivo (G3/G6: aponte SPEC-NNNN ou dispensa de pilar)")
    p.add_argument("--fail", help="registra FAIL com motivo")
    p.add_argument("--by", help="gates humanos: quem aprovou; G4: veredito do Reviewer")
    p.add_argument("--evidence", help="texto de evidência (com --manual) ou complemento")
    p.add_argument("--manual", action="store_true", help="PASS sem execução (marcado MANUAL:, gera aviso)")
    p.add_argument("--allow-dirty", action="store_true")
    p.add_argument("--expect-green", action="store_true", help="G1: todos os testes novos são de guarda/caracterização")
    p.add_argument("--at", help="G1: roda no commit red indicado, numa worktree temporária")
    p.add_argument("--full", action="store_true",
                   help="G1/G2: roda a suíte completa, sem escolher pelas suítes afetadas (test_suites)")
    p.add_argument("--env", help="G6 com --run: ambiente do deploy; em production a camada dynamic de security.scans não roda")
    p = sub.add_parser("impede", help="registra impedimento (spec | decisão | trabalho | externo | falha)")
    p.add_argument("id")
    p.add_argument("--type", required=True)
    p.add_argument("--reason", required=True, help="o que falta para prosseguir")
    p.add_argument("--owner", required=True, help="quem precisa agir")
    p.add_argument("--phase", help="fase ou gate em que parou (ex: G2, EXECUTE)")
    p.add_argument("--tried", help="o que já foi tentado")
    p = sub.add_parser("resolve", help="fecha impedimento apontando a resolução (emenda, ADR, SPEC-NNNN ou ação)")
    p.add_argument("id")
    p.add_argument("imp_id")
    p.add_argument("--resolution", required=True)
    p = sub.add_parser("finding", help="registra um achado de revisão, CI ou produção na spec")
    p.add_argument("id")
    p.add_argument("--from", dest="origin", choices=FINDING_ORIGINS, required=True, help="de onde veio o achado")
    p.add_argument("--severity", choices=FINDING_SEVERITIES, required=True)
    p.add_argument("--class", dest="name", required=True, help="tipo do erro, igual em todas as specs (ex: preco-negativo)")
    p.add_argument("--what", required=True, help="o que está errado, sem segredo nem dado pessoal")
    p = sub.add_parser("guard", help="dá o destino do achado: proteção com prova, spec nova ou motivo aceito por uma pessoa")
    p.add_argument("id")
    p.add_argument("ach_id")
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--with", dest="target", metavar="TIPO:REFERÊNCIA", help=" | ".join(GUARD_TYPES))
    target.add_argument("--none", dest="none_reason", metavar="MOTIVO", help="sem proteção; exige --accepted-by")
    p.add_argument("--accepted-by", help="pessoa que aceitou ficar sem proteção")
    p.add_argument("--run", metavar="CHAVE", help=f"gera a prova com um comando do sdd-config: {', '.join(GUARD_COMMANDS)}")
    p.add_argument("--red", metavar="COMMIT", help="commit, ancestral do HEAD, que tem a regra e ainda não tem a correção (o comando precisa falhar)")
    p.add_argument("--rule", metavar="ARQUIVO", help="arquivo da regra, igual no --red e no HEAD")
    p.add_argument("--cwd", help="worktree de onde sai o HEAD da prova (padrão: a atual); o registro vai para a spec daqui")
    p.add_argument("--proof", help="prova em texto livre, gravada com a marca (manual)")
    p = sub.add_parser("guardrails", help="classes de achados, repetições, destinos e revisões vencidas (só leitura)")
    p.add_argument("--due", action="store_true", help="só as proteções com a revisão vencida")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("new", help="cria spec a partir do template com o próximo ID")
    p.add_argument("--tier", choices=TIERS, required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--slug")
    p.add_argument("--parent")
    p = sub.add_parser("new-adr", help="cria ADR a partir do template (ou do ADR de base de um pilar com --baseline)")
    p.add_argument("--title")
    p.add_argument("--baseline", help="pilar do catálogo (veja `pillars`)")
    p.add_argument("--slug")
    p = sub.add_parser("set", help="atualiza frontmatter: set ID [ID ...] chave=valor (valor 'today' = data de hoje)")
    p.add_argument("args", nargs="+")
    p = sub.add_parser("next-id", help="próximo ID livre")
    p.add_argument("kind", choices=("spec", "adr"))
    p = sub.add_parser("worktree", help="caminho e branch padronizados da worktree de uma spec (--create cria)")
    p.add_argument("id")
    p.add_argument("--create", action="store_true")
    p.add_argument("--base", help="branch de partida (padrão: integração do épico ou base_branch)")
    sub.add_parser("journeys", help="cobertura das jornadas críticas (critical_journeys) por testes E2E")
    p = sub.add_parser("living-docs", help="cobertura do guia de jornadas e do mapa do sistema (living_docs); --init cria os ausentes")
    p.add_argument("--init", action="store_true")
    p = sub.add_parser("whats-new", help="novidades da skill desde a versão do projeto e chaves novas do sdd-config; "
                                         "--ack grava sdd_version")
    p.add_argument("--ack", action="store_true", help="grava sdd_version = versão da skill no sdd-config (depois de revisar)")
    sub.add_parser("pillars", help="cobertura dos pilares de entrega (perfil do sdd-config) e N/A recorrente")
    p = sub.add_parser("retro", help="retrospectiva só de leitura entre projetos: métricas, achados (R1–R7) e "
                                      "sugestões para a skill")
    p.add_argument("folders", nargs="*", metavar="PASTA",
                   help="raiz de projeto ou spec_root (sem PASTA e sem --registry: o projeto atual)")
    p.add_argument("--registry", action="store_true", help="inclui os spec_root do registro do modo privado")
    p.add_argument("--stale-days", type=stale_days_arg, default=RETRO_STALE_DAYS, metavar="N",
                   help=f"dias sem atividade para spec parada e impedimento velho (padrão: {RETRO_STALE_DAYS})")
    p.add_argument("--json", action="store_true")
    p.add_argument("--out", metavar="ARQUIVO", help="grava a saída nesse arquivo (o único que o comando escreve)")
    p = sub.add_parser("upgrade", help="atualiza specs antigas para os templates atuais (seções, chaves, gates); simulação por padrão")
    p.add_argument("ids", nargs="*")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("leak-check", help="modo privado: marcas do SDD no diff, mensagens e branch (sem fonte: tudo)")
    p.add_argument("--staged", action="store_true")
    p.add_argument("--range", dest="rng", help="intervalo de commits A..B (A = 000… → commits fora dos remotos)")
    p.add_argument("--message", help="arquivo com a mensagem de commit")
    p.add_argument("--branch", help="nome de branch")
    p = sub.add_parser("private", help="modo privado: SDD fora do repositório do time (init | status | off | detect | "
                                        "hooks [--refresh] [--scan PASTA])")
    p.add_argument("action", choices=["init", "status", "off", "detect", "hooks"])
    p.add_argument("--refresh", action="store_true",
                   help="hooks: regrava o pre-push do leak-check instalado pelo SDD com o template atual")
    p.add_argument("--scan", metavar="PASTA",
                   help="hooks --refresh: em todo repositório git sob PASTA registrado como privado")
    p.add_argument("--spec-root", help="pasta das specs (padrão: <default_root>/<org>/<repo>)")
    p.add_argument("--sync", choices=["none", "push"], help="push do spec_root após cada commit (padrão: none)")
    p = sub.add_parser("migrate", help="converte o layout legado (pastas de status + nomes com data)")
    p.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "private" and (args.refresh or args.scan) and args.action != "hooks":
        parser.error("--refresh e --scan valem só para `private hooks`")
    if args.command == "private" and args.scan:
        if not args.refresh:
            parser.error("--scan exige --refresh")
        return cmd_private_hooks_scan(Path(args.scan))  # roda fora de repositório: não depende do root
    if args.command == "retro":  # lê vários projetos: não depende do root nem do modo do diretório atual
        return cmd_retro(args.folders, args.registry, args.stale_days, args.json, args.out, args.root)
    root = Path(args.root).resolve() if args.root else find_root(Path.cwd())
    project = Project(root)
    if project.private:
        print(f"{PRIVATE_BANNER} — nada de SDD no repositório (specs em {project.spec_root})", file=sys.stderr)
        if args.command in ("vendor", "pr-check", "release"):
            die(f"{args.command} não se aplica em modo privado: o repositório é do time e o SDD fica no spec_root")
    try:
        return dispatch(args, project)
    finally:
        if project.private and writes_records(args):
            ids = getattr(args, "ids", None) or [getattr(args, "id", None) or ""]
            commit_records(project, f"sdd: {args.command} {' '.join(i for i in ids if i)}".strip())


def writes_records(args) -> bool:
    """Comando que grava registros: `living-docs` só com --init e `whats-new` só com --ack (sem eles, só leem).
    `mandate next`, `mandate status`, `mandate report` e `mandate rehearse` não mudam registros."""
    if args.command == "living-docs":
        return args.init
    if args.command == "whats-new":
        return args.ack
    if args.command == "mandate":
        return args.action in ("start", "stop", "decide", "confirm", "revert")
    return args.command in RECORD_COMMANDS


def dispatch(args, project: Project):
    if args.command == "validate":
        return cmd_validate(project, args.ids, args.staged, args.exclude_drafts)
    if args.command == "status":
        return cmd_status(project, args.ids)
    if args.command == "export":
        return cmd_export(project, args.out)
    if args.command == "sync":
        return cmd_sync(project, args.board, args.json, args.check, args.structure)
    if args.command == "pr":
        return cmd_pr(project, args.ids, args.title, args.out)
    if args.command == "pr-check":
        return cmd_pr_check(project, args.title, args.body, args.body_file, args.base)
    if args.command == "vendor":
        return cmd_vendor(project, args.ci, args.pr_template, args.hooks, args.agents, args.changelog, args.force,
                          args.codeowners, args.owner, args.overwrite)
    if args.command == "waves":
        return cmd_waves(project)
    if args.command == "next":
        return cmd_next(project)
    if args.command == "brief":
        return cmd_brief(project, args.ids)
    if args.command == "approve":
        return cmd_approve(project, args.ids, args.by, args.via)
    if args.command == "mandate":
        return cmd_mandate(project, args)
    if args.command == "index":
        return cmd_index(project, args.stdout)
    if args.command == "release":
        return cmd_release(project, args.dry_run)
    if args.command == "verify":
        return cmd_verify(project, args.id, args.base)
    if args.command == "impacted":
        return cmd_impacted(project, args.id)
    if args.command == "report":
        return cmd_report(project, args.id, args.changelog)
    if args.command == "gate":
        return cmd_gate(project, args.id, args.gate, args.run, args.cwd, args.na, args.fail, args.by, args.evidence,
                        args.manual, args.allow_dirty, args.expect_green, args.at, args.full, args.env)
    if args.command == "impede":
        return cmd_impede(project, args.id, args.type, args.reason, args.owner, args.phase, args.tried)
    if args.command == "resolve":
        return cmd_resolve(project, args.id, args.imp_id, args.resolution)
    if args.command == "finding":
        return cmd_finding(project, args.id, args.origin, args.severity, args.name, args.what)
    if args.command == "guard":
        return cmd_guard(project, args.id, args.ach_id, args.target, args.run, args.red, args.rule, args.cwd, args.proof,
                         args.none_reason, args.accepted_by)
    if args.command == "guardrails":
        return cmd_guardrails(project, args.due, args.json)
    if args.command == "new":
        return cmd_new(project, args.tier, args.title, args.slug, args.parent)
    if args.command == "new-adr":
        return cmd_new_adr(project, args.title, args.slug, args.baseline)
    if args.command == "set":
        return cmd_set(project, args.args)
    if args.command == "next-id":
        return cmd_next_id(project, args.kind)
    if args.command == "worktree":
        return cmd_worktree(project, args.id, args.create, args.base)
    if args.command == "journeys":
        return cmd_journeys(project)
    if args.command == "living-docs":
        return cmd_living_docs(project, args.init)
    if args.command == "whats-new":
        return cmd_whats_new(project, args.ack)
    if args.command == "pillars":
        return cmd_pillars(project)
    if args.command == "upgrade":
        return cmd_upgrade(project, args.ids, args.apply)
    if args.command == "leak-check":
        return cmd_leak_check(project, args.staged, args.rng, args.message, args.branch)
    if args.command == "private" and args.action == "hooks":
        return cmd_private_hooks(project, args.refresh)
    if args.command == "private":
        return cmd_private(project, args.action, args.spec_root, args.sync)
    if args.command == "migrate":
        return cmd_migrate(project, args.apply)
    return 2


if __name__ == "__main__":
    sys.exit(main())
