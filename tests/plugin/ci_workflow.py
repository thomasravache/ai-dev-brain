"""Leitura do ci.yml e regras dos grupos e do job final (SPEC-0143), usadas pelo test_ci_suites.py.

Só biblioteca padrão, sem PyYAML (ADR-0001). O leitor entende a parte do YAML e das expressões que um workflow simples usa; o que
ele não entende vira `Unreadable`, e nunca é ignorado. As regras olham o que cada job roda de verdade: a matriz é expandida, o `if`
é avaliado em `pull_request` e em `push`, e o job final é executado com resultados de mentira. Por isso valem para uma matriz com
nome de grupo e para jobs separados.
"""
import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

PYTHONS = ("3.9", "3.15")
FINAL = "ci"
TIMEOUT = 25
RUNNER = "ubuntu-24.04"
# Iguais às do workflow antes da SPEC-0143. Ao atualizar uma action, mude aqui também.
CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
SETUP_PYTHON = "actions/setup-python@5fda3b95a4ea91299a34e894583c3862153e4b97"
TRIGGERS = {"pull_request": None, "push": {"branches": ["main"]}}
EVENTS = ("pull_request", "push")
CHECKOUT_OPTIONS = {"persist-credentials", "fetch-depth"}
CONCURRENCY_RE = re.compile(r"[\w-]+-\$\{\{\s*github\.event\.pull_request\.number \|\| github\.ref\s*\}\}")

SUITE_LINE = re.compile(r"python3? -m unittest [\w./ -]+")
LINT_LINE = re.compile(r"(?:python3? -m )?ruff check(?: \.)?|uvx ruff@[\w.]+ check(?: \.)?")
PINNED_RUFF = re.compile(r"\bruff(?:==|@)\d+\.\d+\.\d+(?= |$)")
VERSION_LINE = re.compile(r'python3? tests/plugin/check_plugin_version\.py --base "origin/\$(?:BASE_REF|\{BASE_REF\})"')
INSTALL_LINE = re.compile(r"python3? -m pip install [\w.=@ -]+")
GATE_RE = re.compile(r"\bunittest\b|\bruff\b|check_plugin_version")


class Unreadable(ValueError):
    """O workflow usa algo que este leitor não entende: a guarda reprova em vez de adivinhar."""


# ---------------------------------------------------------------------------------------------------------------- YAML

KEY_RE = re.compile(r"""("[^"]*"|'[^']*'|[\w.-]+):(?:\s+(.*))?$""")
QUOTED_RE = re.compile(r""""(?:[^"\\]|\\.)*"|'(?:[^']|'')*'""")


def scalar(text):
    if text[:1] in ('"', "'"):
        return json.loads(text) if text[0] == '"' else text[1:-1].replace("''", "'")
    if text[:1] and text[0] in "&*!%@`|>":
        raise Unreadable(f"valor do YAML não entendido: {text}")
    if text in ("", "~", "null"):
        return None
    if text in ("true", "false"):
        return text == "true"
    return float(text) if re.fullmatch(r"-?\d+\.\d+", text) else int(text) if re.fullmatch(r"-?\d+", text) else text


class Unclosed(Unreadable):
    pass


def flow(text, at=0):
    """(valor, posição seguinte) de `[a, b]`, `{a: b}` ou de um item deles."""
    def skip(i):
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            raise Unclosed(f"lista ou mapa sem fim: {text}")
        return i

    at = skip(at)
    if text[at] not in "[{":
        quoted = QUOTED_RE.match(text, at)
        end = quoted.end() if quoted else re.compile(r"(?:(?!:\s)[^,\[\]{}])*").match(text, at).end()
        return scalar(text[at:end].strip()), end
    close, result, at = "]" if text[at] == "[" else "}", [] if text[at] == "[" else {}, skip(at + 1)
    while text[at] != close:
        value, at = flow(text, at)
        at = skip(at)
        if close == "}":
            if text[at] != ":":
                raise Unreadable(f"mapa não entendido: {text}")
            result[value], at = flow(text, at + 1)
            at = skip(at)
        else:
            result.append(value)
        if text[at] == ",":
            at = skip(at + 1)
        elif text[at] != close:
            raise Unreadable(f"lista ou mapa não entendido: {text}")
    return result, at + 1


class Reader:
    def __init__(self, text):
        if "\t" in text:
            raise Unreadable("o YAML tem tabulação")
        self.lines, self.at = text.splitlines(), 0

    def peek(self):
        """(recuo, conteúdo) da próxima linha que não é vazia nem comentário; recuo -1 no fim."""
        while self.at < len(self.lines):
            content = self.lines[self.at].strip()
            if content and not content.startswith("#"):
                return len(self.lines[self.at]) - len(self.lines[self.at].lstrip()), content
            self.at += 1
        return -1, ""

    def document(self):
        value = self.block(0)
        if self.peek()[0] != -1:
            raise Unreadable(f"linha {self.at + 1} não entendida: {self.lines[self.at]}")
        return value

    def block(self, indent):
        value = self.sequence(indent) if re.match(r"-(\s|$)", self.peek()[1]) else self.mapping(indent)
        if self.peek()[0] > indent:
            raise Unreadable(f"linha {self.at + 1} com recuo não entendido: {self.lines[self.at]}")
        return value

    def sequence(self, indent):
        items = []
        while self.peek()[0] == indent and re.match(r"-(\s|$)", self.peek()[1]):
            rest = self.peek()[1][1:]
            if not rest.strip() or rest.strip().startswith("#"):
                self.at += 1
                items.append(self.nested(indent, False))
                continue
            inner = indent + 1 + len(rest) - len(rest.lstrip())
            if KEY_RE.match(rest.strip()) or re.match(r"-\s", rest.strip()):
                self.lines[self.at] = " " * inner + rest.strip()
                items.append(self.block(inner))
            else:
                self.at += 1
                items.append(self.value(rest.strip(), indent))
        return items

    def mapping(self, indent):
        result = {}
        while self.peek()[0] == indent:
            match = KEY_RE.match(self.peek()[1])
            if not match:
                raise Unreadable(f"linha {self.at + 1} não entendida: {self.lines[self.at]}")
            key, text = match.group(1).strip("\"'"), (match.group(2) or "").strip()
            if key in result:
                raise Unreadable(f"linha {self.at + 1}: chave repetida: {key}")
            self.at += 1
            result[key] = self.nested(indent, True) if not text or text.startswith("#") else self.value(text, indent)
        return result

    def nested(self, indent, same_level_list):
        below, content = self.peek()
        if below > indent:
            return self.block(below)
        return self.sequence(indent) if same_level_list and below == indent and re.match(r"-(\s|$)", content) else None

    def value(self, text, indent):
        if re.fullmatch(r"[|>][+-]?(?:\s+#.*)?", text):
            taken = []
            while self.at < len(self.lines):
                line = self.lines[self.at]
                if line.strip() and len(line) - len(line.lstrip()) <= indent:
                    break
                taken.append(line)
                self.at += 1
            margin = min((len(line) - len(line.lstrip()) for line in taken if line.strip()), default=0)
            return ("\n" if text[0] == "|" else " ").join(line[margin:].rstrip() for line in taken).strip()
        if text[0] in "[{":
            while True:
                try:
                    value, end = flow(text)
                    break
                except Unclosed:
                    if self.at >= len(self.lines):
                        raise
                    text += " " + re.sub(r"(?:^|\s)#.*", "", self.lines[self.at]).strip()
                    self.at += 1
        elif text[0] in "\"'":
            quoted = QUOTED_RE.match(text)
            if not quoted:
                raise Unreadable(f"aspas sem fim: {text}")
            value, end = scalar(quoted.group()), quoted.end()
        else:
            return scalar(re.split(r"\s+#", text)[0])
        if text[end:].strip() and not re.match(r"\s+#", text[end:]):
            raise Unreadable(f"valor do YAML não entendido: {text}")
        return value


def parse(text):
    return Reader(text).document()


# ---------------------------------------------------------------------------------------------------------- expressões

TOKEN_RE = re.compile(r"\s*(?:('(?:[^']|'')*')|(\d+(?:\.\d+)?)|([A-Za-z_][\w-]*)|(==|!=|&&|\|\||[!()\[\],.*]))")
STATUS_RE = re.compile(r"\b(?:always|success|failure|cancelled)\s*\(")


def shown(value):
    return "" if value is None else str(value).lower() if isinstance(value, bool) else str(value)


def same(a, b):
    """O `==` das expressões: texto sem diferenciar maiúsculas; tipos diferentes, como número."""
    def number(value):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return float("nan")
    return a.lower() == b.lower() if isinstance(a, str) and isinstance(b, str) else number(a) == number(b)


class Expression:
    def __init__(self, text, contexts, functions):
        self.text, self.contexts, self.functions, self.tokens, at = text, contexts, functions, [], 0
        text = text.strip()
        while at < len(text):
            match = TOKEN_RE.match(text, at)
            if not match:
                raise self.unknown()
            self.tokens.append(match.group().strip())
            at = match.end()
        self.at = 0

    def unknown(self):
        return Unreadable(f"expressão não entendida: {self.text}")

    def next(self, *expected):
        """Consome e devolve o próximo símbolo; com `expected`, só se for um deles (senão, "")."""
        token = self.tokens[self.at] if self.at < len(self.tokens) else ""
        if expected and token not in expected:
            return ""
        self.at += 1
        return token

    def evaluate(self):
        value = self.either()
        if self.at < len(self.tokens):
            raise self.unknown()
        return value

    def either(self):
        value = self.both()
        while self.next("||"):
            other = self.both()
            value = value or other
        return value

    def both(self):
        value = self.compared()
        while self.next("&&"):
            other = self.compared()
            value = value and other
        return value

    def compared(self):
        value = self.negated()
        operator = self.next("==", "!=")
        return same(value, self.negated()) == (operator == "==") if operator else value

    def negated(self):
        return not self.negated() if self.next("!") else self.term()

    def term(self):
        token = self.next()
        if token == "(":
            value = self.either()
            if not self.next(")"):
                raise self.unknown()
            return value
        if token[:1] == "'":
            return token[1:-1].replace("''", "'")
        if token[:1].isdigit():
            return float(token)
        if token in ("true", "false", "null"):
            return {"true": True, "false": False, "null": None}[token]
        if self.next("("):
            return self.call(token)
        if token not in self.contexts:
            raise self.unknown()
        return self.path(token, self.contexts[token])

    def call(self, name):
        args = []
        while not self.next(")"):
            args.append(self.either())
            if not self.next(",") and self.tokens[self.at:self.at + 1] != [")"]:
                raise self.unknown()
        if name in self.functions and not args:
            return self.functions[name]
        if name.lower() == "tojson" and len(args) == 1:
            return json.dumps(args[0], indent=2)
        if name == "join" and args and isinstance(args[0], list):
            return (args[1] if len(args) > 1 else ",").join(map(shown, args[0]))
        if name == "contains" and len(args) == 2:
            return any(same(x, args[1]) for x in args[0]) if isinstance(args[0], list) else shown(args[1]).lower() in shown(args[0]).lower()
        raise self.unknown()

    def path(self, root, value):
        spread = False
        while True:
            if self.next("."):
                key = self.next()
            elif self.next("["):
                key = self.term()
                if not self.next("]"):
                    raise self.unknown()
            else:
                return value
            if key == "*" and isinstance(value, dict):
                value, spread = list(value.values()), True
            elif spread:
                value = [item.get(key) for item in value if isinstance(item, dict)]
            elif root == "github" and key not in (value or {}):
                raise self.unknown()
            else:
                value = value.get(key) if isinstance(value, dict) else None


def github(event):
    pull = event == "pull_request"
    return {"event_name": event, "base_ref": "main" if pull else "", "head_ref": "sdd/x" if pull else "",
            "ref": "refs/pull/1/merge" if pull else "refs/heads/main", "event": {"pull_request": {"number": 1} if pull else None}}


def filled(text, contexts):
    """O texto com cada `${{ }}` trocado pelo valor."""
    if not isinstance(text, str):
        return shown(text)
    return re.sub(r"\$\{\{(.*?)\}\}", lambda m: shown(Expression(m.group(1), contexts, {}).evaluate()), text, flags=re.DOTALL)


def holds(node, contexts, states=(), cancelled=False):
    """O `if` de um job ou passo, com o `success()` que o GitHub põe quando ele não olha o estado. `states`: o que veio antes."""
    failed, good = "failure" in states, not cancelled and all(state == "success" for state in states)
    condition = node.get("if")
    if condition is None:
        return good
    if not isinstance(condition, str):
        return good and bool(condition)
    whole = re.fullmatch(r"\$\{\{((?:(?!\}\}).)*)\}\}", condition.strip(), re.DOTALL)
    text = whole.group(1) if whole else condition
    if "${{" in text:
        raise Unreadable(f"`if` com texto fora do ${{{{ }}}}, que é sempre verdadeiro: {condition}")
    value = Expression(text, contexts, {"always": True, "success": good, "failure": failed, "cancelled": cancelled}).evaluate()
    return bool(value) and (good or bool(STATUS_RE.search(text)))


# --------------------------------------------------------------------------------------------------------- jobs e matriz

def combinations(job):
    """Uma entrada por execução do job, com os valores da matriz dela (regras de `include` e `exclude` do GitHub)."""
    matrix = (job.get("strategy") or {}).get("matrix")
    if matrix is None:
        return [{}]
    axes = {key: values for key, values in matrix.items() if key not in ("include", "exclude")} if isinstance(matrix, dict) else None
    if axes is None or not all(isinstance(v, list) for v in (*axes.values(), matrix.get("include", []), matrix.get("exclude", []))):
        raise Unreadable(f"matriz não entendida: {matrix}")
    base = [dict(zip(axes, values)) for values in itertools.product(*axes.values())] if axes else []
    base = [combo for combo in base if not any(all(combo.get(k) == v for k, v in out.items()) for out in matrix.get("exclude", []))]
    result, alone = [dict(combo) for combo in base], []
    for extra in matrix.get("include", []):
        fits = [new for new, combo in zip(result, base) if all(combo[k] == v for k, v in extra.items() if k in combo)]
        for new in fits:
            new.update(extra)
        if not fits:
            alone.append(dict(extra))
    return result + alone


def needs_of(job):
    needs = job.get("needs") or []
    return [needs] if isinstance(needs, str) else needs


def steps_of(job):
    return job.get("steps") or []


def script_lines(script):
    lines = (re.split(r"(?:^|\s)#", line)[0].strip() for line in shown(script).splitlines())
    return [" ".join(line.split()) for line in lines if line]


class Run:
    """Uma execução de um job (uma combinação da matriz), com os passos que rodam naquele evento."""

    def __init__(self, name, job, matrix, event):
        contexts = {"github": github(event), "matrix": matrix}
        self.name, self.job = name, job
        self.label = f"{name} ({', '.join(shown(v) for v in matrix.values())})" if matrix else name
        self.depth, self.commands = None, []  # commands: (linha, versão do Python, passo)
        python = None
        for step in steps_of(job):
            if not holds(step, contexts):
                continue
            options = {key: filled(value, contexts) for key, value in (step.get("with") or {}).items()}
            if shown(step.get("uses")).startswith("actions/checkout@"):
                self.depth = options.get("fetch-depth", "1")
            elif shown(step.get("uses")).startswith("actions/setup-python@"):
                python = options.get("python-version")
            self.commands += [(line, python, step) for line in script_lines(filled(step.get("run"), contexts))]

    def lines(self, pattern):
        return [(line, python) for line, python, _ in self.commands if pattern.fullmatch(line)]


def runs(workflow, event):
    """Execuções de todos os jobs, menos o final."""
    contexts = {"github": github(event)}
    return [Run(name, job, matrix, event) for name, job in workflow["jobs"].items() if name != FINAL and holds(job, contexts)
            for matrix in combinations(job)]


def hidden(workflow):
    """Formas de uma suíte, o lint ou a checagem da versão falhar sem reprovar o job."""
    found = []
    for name, job in workflow["jobs"].items():
        if "defaults" in job:
            found.append(f"{name}: `defaults` muda como os passos rodam")
        if name == FINAL:
            continue
        for combo in combinations(job):
            for step in steps_of(job):
                lines = script_lines(filled(step.get("run"), {"github": github("pull_request"), "matrix": combo}))
                if not any(GATE_RE.search(line) for line in lines):
                    continue
                found += [f"{name}: `{line}` não é o comando sozinho na linha; a falha pode sumir" for line in lines
                          if not any(p.fullmatch(line) for p in (SUITE_LINE, LINT_LINE, VERSION_LINE, INSTALL_LINE))]
                found += [f"{name}: `{key}` no passo que roda `{lines[-1]}`" for key in ("working-directory", "shell")
                          if step.get(key, "bash" if key == "shell" else None) not in (None, "bash")]
    return found


def other_steps(job):
    """Passos antes da última suíte que não são checkout, setup-python nem suíte: podem mudar o que ela testa."""
    combos, kinds = combinations(job), []
    for number, step in enumerate(steps_of(job), 1):
        lines = [line for combo in combos
                 for line in script_lines(filled(step.get("run"), {"github": github("pull_request"), "matrix": combo}))]
        suite = bool(lines) and all(SUITE_LINE.fullmatch(line) for line in lines)
        kinds.append((shown(step.get("name") or step.get("uses") or f"passo {number}"), suite, step.get("uses") in (CHECKOUT, SETUP_PYTHON)))
    last = max((at for at, (_, suite, _) in enumerate(kinds) if suite), default=0)
    return [name for name, suite, setup in kinds[:last] if not suite and not setup]


def group_findings(suites, alone, text):
    """UT-01: `suites` é {nome: comando}, e cada uma de `alone` tem um grupo só dela; as outras ficam juntas."""
    workflow, found = parse(text), []
    names = {command: name for name, command in suites.items()}
    if any(GATE_RE.search(shown(step.get("run"))) for step in steps_of(workflow["jobs"].get(FINAL, {}))):
        return [f"o job `{FINAL}` roda suíte, lint ou checagem da versão: ele só confere os outros jobs, e as suítes ficam nos grupos"]
    groups = {}
    for event in EVENTS:
        where = {}  # (suíte, versão) -> execuções
        for run in runs(workflow, event):
            for line, python in run.lines(SUITE_LINE):
                name = names.get(re.sub(r"^python3", "python", re.sub(r" (?:-v|--verbose)\b", "", line)))
                if name:
                    where.setdefault((name, python), []).append(run)
        for name, python in itertools.product(suites, PYTHONS):
            labels = [run.label for run in where.get((name, python), [])]
            if len(labels) != 1:
                found.append(f"{name}: roda {len(labels)} vezes no Python {python} em {event}, e devia rodar uma: {labels}")
        found += [f"{name}: roda no Python {python}, fora de {PYTHONS}" for name, python in where if python not in PYTHONS]
        for python in PYTHONS:
            together = {}
            for (name, version), at in where.items():
                if version == python:
                    for run in at:
                        together.setdefault(run.label, set()).add(name)
                        groups[run.name] = run
            expected = [{name} for name in alone] + [set(suites) - set(alone)]
            if sorted(map(sorted, together.values())) != sorted(map(sorted, expected)):
                found.append(f"grupos no Python {python}: {together}, e deviam ser {expected}")
    for name, run in groups.items():
        before, pending = set(), needs_of(run.job)
        while pending:
            job = pending.pop()
            if job not in before:
                before.add(job)
                pending = pending + needs_of(workflow["jobs"].get(job, {}))
        found += [f"{name}: espera o grupo {other}" for other in sorted(before & set(groups))]
        if "max-parallel" in (run.job.get("strategy") or {}) or "concurrency" in run.job:
            found.append(f"{name}: `max-parallel` ou `concurrency` no job põe os grupos em fila")
        found += [f"{name}: passo antes das suítes que não é checkout, setup-python nem suíte: {step}" for step in other_steps(run.job)]
        if run.depth != "0":
            found.append(f"{name}: o checkout precisa de `fetch-depth: 0`, como antes da divisão")
        if run.job.get("timeout-minutes") != TIMEOUT:
            found.append(f"{name}: o limite do grupo é `timeout-minutes: {TIMEOUT}`")
    return list(dict.fromkeys(found + hidden(workflow)))


def once_findings(text):
    """UT-02: lint e checagem da versão num job próprio, com um Python só; a checagem da versão só em PR."""
    workflow, found = parse(text), []
    for event in EVENTS:
        every = runs(workflow, event)
        lint = [run for run in every for _ in run.lines(LINT_LINE)]
        version = [run for run in every for _ in run.lines(VERSION_LINE)]
        for what, at, expected in (("lint", lint, 1), ("checagem da versão", version, int(event == "pull_request"))):
            if len(at) != expected:
                found.append(f"{what}: roda {len(at)} vezes em {event}, e devia rodar {expected}: {[run.label for run in at]}")
        if len({run.label for run in lint + version}) > 1:
            found.append("o lint e a checagem da versão ficam no mesmo job")
        for run in lint + version:
            if run.lines(SUITE_LINE) or len(combinations(run.job)) != 1:
                found.append(f"{run.name}: o lint e a checagem da versão ficam num job próprio, sem suíte e com um Python só")
        for run in lint:
            lines = [line for line, _, _ in run.commands if re.search(r"\bruff\b", line)]
            # Só o `ruff check` depois de uma linha com a versão dispensa repetir a versão.
            loose = [line for at, line in enumerate(lines) if not PINNED_RUFF.search(line)
                     and not (at and LINT_LINE.fullmatch(line) and not line.startswith("uvx "))]
            if loose:
                found.append(f"{run.name}: `ruff` sem versão fixa: {loose}")
        for run in version:
            if run.depth != "0":
                found.append(f"{run.name}: a checagem da versão precisa de `fetch-depth: 0`")
            for line, _, step in run.commands:
                env = {**(workflow.get("env") or {}), **(run.job.get("env") or {}), **(step.get("env") or {})}
                if VERSION_LINE.fullmatch(line) and not re.fullmatch(r"\$\{\{\s*github\.base_ref\s*\}\}", shown(env.get("BASE_REF"))):
                    found.append(f"{run.name}: a checagem da versão precisa do `BASE_REF` com a base do PR")
    return list(dict.fromkeys(found + hidden(workflow)))


def setting_findings(text):
    """UT-02: o que não muda com a divisão (gatilhos, permissões, actions, limite por job) e nenhum `continue-on-error`."""
    workflow, found = parse(text), []
    if workflow.get("on") != TRIGGERS:
        found.append(f"gatilhos: {workflow.get('on')}, e eram {TRIGGERS}")
    if workflow.get("permissions") != {"contents": "read"}:
        found.append(f"permissões do workflow: {workflow.get('permissions')}, e eram contents: read")
    concurrency = workflow.get("concurrency")
    group = concurrency.get("group") if isinstance(concurrency, dict) else concurrency
    if concurrency is not None and not CONCURRENCY_RE.fullmatch(shown(group)):
        found.append(f"concurrency sem o número do PR: um PR cancela o outro: {group}")
    found += [f"{name}: `env` no topo vale para todos os passos; ponha no passo que usa" for name, node in
              (("workflow", workflow), *workflow["jobs"].items()) if "env" in node]
    if "defaults" in workflow:
        found.append("workflow: `defaults` muda como os passos rodam")
    if re.search(r"\bsecrets\b|\bgithub\.token\b", text):
        found.append("o workflow passou a usar segredo")
    for name, job in workflow["jobs"].items():
        if job.get("permissions", {}) not in ({}, {"contents": "read"}):
            found.append(f"{name}: permissões: {job['permissions']}")
        if job.get("runs-on") != RUNNER:
            found.append(f"{name}: runs-on: {job.get('runs-on')}, e era {RUNNER}")
        if "strategy" in job and job["strategy"].get("fail-fast") is not False:
            found.append(f"{name}: falta `fail-fast: false`; sem ele, um grupo que falha cancela os outros")
        limit = job.get("timeout-minutes")
        if not isinstance(limit, int) or not 0 < limit <= TIMEOUT:
            found.append(f"{name}: falta `timeout-minutes`, de no máximo {TIMEOUT}")
        if "uses" in job:
            found.append(f"{name}: workflow reutilizável, que a guarda não lê")
        found += [f"{name}: continue-on-error" for node in (job, *steps_of(job)) if "continue-on-error" in node]
        for step in steps_of(job):
            if "uses" in step and step["uses"] not in (CHECKOUT, SETUP_PYTHON):
                found.append(f"{name}: action nova ou com outro SHA: {step['uses']}")
            if re.search(r"\$\{\{(?:(?!\}\}).)*\bgithub\b", shown(step.get("run")), re.DOTALL):
                found.append(f"{name}: `${{{{ github. }}}}` dentro de um `run`, que vira código; passe pelo `env` do passo")
            if step.get("uses") == CHECKOUT and set(step.get("with") or {}) - CHECKOUT_OPTIONS:
                found.append(f"{name}: opção do checkout fora de {sorted(CHECKOUT_OPTIONS)}: {sorted(step['with'])}")
            if step.get("uses") == CHECKOUT and (step.get("with") or {}).get("persist-credentials") is not False:
                found.append(f"{name}: checkout sem `persist-credentials: false`")
    return list(dict.fromkeys(found))


# ------------------------------------------------------------------------------------------------------------ job final

def shell_result(script, shell, env, folder):
    command = {None: ["bash", "-e"], "bash": ["bash", "--noprofile", "--norc", "-eo", "pipefail"], "python": [sys.executable]}.get(shell)
    if command is None:
        raise Unreadable(f"shell não entendido: {shell}")
    path = Path(folder) / "step"
    path.write_text(script + "\n", encoding="utf-8")
    base = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(folder)}
    base.update({name: str(Path(folder) / name) for name in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT", "GITHUB_ENV")})
    return subprocess.run([*command, str(path)], cwd=folder, env={**base, **env}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, timeout=30, check=False).returncode


def final_result(workflow, event, results, cancelled=False):
    """`success`, `failure` ou `skipped` do job final, com os resultados dados para os outros jobs."""
    job = workflow["jobs"][FINAL]
    seen = {name: {"result": results[name], "outputs": {}} for name in needs_of(job) if name in results}
    contexts = {"github": github(event), "needs": seen}
    states = [value["result"] for value in seen.values()]
    if not holds(job, contexts, states, cancelled):
        return "skipped"
    failed = False
    with tempfile.TemporaryDirectory() as folder:
        for step in steps_of(job):
            if "run" not in step or not holds(step, contexts, ("failure",) if failed else ()):
                continue
            env = {**(workflow.get("env") or {}), **(job.get("env") or {}), **(step.get("env") or {})}
            env = {key: filled(value, contexts) for key, value in env.items()}
            failed = shell_result(filled(step["run"], contexts), step.get("shell"), env, folder) != 0 or failed
    return "failure" if failed else "success"


def final_findings(text):
    """UT-02: o job `ci` depende de todos, roda sempre e passa só com todos em `success`."""
    workflow = parse(text)
    job, others = workflow["jobs"].get(FINAL), [name for name in workflow["jobs"] if name != FINAL]
    if job is None or not others:
        return [f"falta o job final `{FINAL}`, separado dos grupos"]
    found = []
    if sorted(needs_of(job)) != sorted(others):
        found.append(f"{FINAL}: `needs` é {needs_of(job)}, e devia ter todos os outros jobs: {others}")
    if "strategy" in job or job.get("name", FINAL) != FINAL or any(workflow["jobs"][name].get("name") == FINAL for name in others):
        found.append(f"o nome `{FINAL}` precisa ser de um job só, sem matriz: é por ele que o PR é liberado")
    for event in EVENTS:
        good = dict.fromkeys(others, "success")
        if final_result(workflow, event, good) != "success":
            found.append(f"{FINAL}: não passa com todos em success ({event})")
        cases = [({**good, name: state}, stopped) for name in others
                 for state, stopped in (("failure", False), ("cancelled", False), ("cancelled", True), ("skipped", False))]
        for results, stopped in (*cases, (dict.fromkeys(others, "skipped"), False), (dict.fromkeys(others, "cancelled"), True)):
            result = final_result(workflow, event, results, stopped)
            if result != "failure":
                found.append(f"{FINAL}: termina em {result} com {results} ({event}{', execução cancelada' if stopped else ''})")
    return found
