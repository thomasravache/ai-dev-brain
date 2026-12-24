"""Checadores das regras estruturais do ADR-0001, usados por test_architecture.py.

Cada checador recebe o código-fonte como texto e devolve uma linha por violação:
"<arquivo>:<linha> — <regra do ADR-0001> — <o que foi encontrado>".
"""
from __future__ import annotations

import ast
import importlib.util
import re
import sys
import sysconfig
from collections.abc import Iterable
from pathlib import Path

RULE_STDLIB = "só biblioteca padrão"
RULE_SINGLE_FILE = "arquivo único"
RULE_PROCESS = "processos só git ou comando do sdd-config"
RULE_VENDOR_COPY = "skills/ não carrega a cópia do vendor"
RULE_AGNOSTIC = "o núcleo não cita sistema operacional nem o adaptador (ADR-0029)"
RULE_OWN_PROCESSES = "só encerra processo que iniciou"
# Sistema operacional, programa ou arquivo de sistema, e o jeito de perguntar em qual deles o script roda.
SYSTEM_RE = re.compile(
    r"\b(?:linux|macos|mac os|os x|darwin|windows|win32|systemd(?:-inhibit)?|caffeinate|SetThreadExecutionState|powershell|vm_stat|"
    r"pmset|sysctl|upower|meminfo|ctypes|winreg)\b|/proc/|/sys/class|\bsys\.platform\b|\bplatform\.system\b|\bos\.uname\b", re.IGNORECASE)
ADAPTER_RE = re.compile(r"\bmachine\.py\b|^\s*(?:import|from)\s+machine\b", re.MULTILINE)
# O hook de parada, o comando e os nomes que só existem no Claude Code. Arquivos de instrução e a pasta de configuração, que o
# `vendor` e o modo privado conhecem, ficam de fora.
AGENT_RE = re.compile(
    r"\bstop\.py\b|\bhooks\.json\b|\bSubagentStop\b|\bstop_hook_active\b|/fermion:|\bautopilot\b|\bCLAUDE_(?:PLUGIN|CODE|PROJECT)_\w+|"
    r"\bclaude (?:-p|--print|code)\b", re.IGNORECASE)
KNOWN_AGENT_CITATIONS = ("Claude Code lê CLAUDE.md e Gemini lê GEMINI.md",)  # a nota do `vendor`
# A única citação que já existia: a docstring que explica dois nomes para a mesma pasta (modo privado).
KNOWN_CITATIONS = ("no macOS, o caminho sem o prefixo /private",)
KILL_BY_NAME_RE = re.compile(r"\b(?:pkill|killall|taskkill|pgrep|pidof)\b")
PROCESS_CALLS = {
    "subprocess": {"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"},
    "os": {"system", "popen", "execv", "execve", "execvp", "execvpe", "spawnv", "spawnve", "spawnvp", "spawnvpe"},
}
# Módulos padrão que só existem em um sistema. Sem `sys.stdlib_module_names` (Python 3.9), o `find_spec` só acha os do sistema em que o
# teste roda, e o import protegido por try/except para o outro sistema pareceria um pacote de terceiro.
SYSTEM_ONLY_STDLIB = {"msvcrt", "winreg", "winsound", "_winapi",  # Windows
                      "fcntl", "termios", "pwd", "grp", "resource", "syslog"}  # Linux e macOS


def is_stdlib(name: str) -> bool:
    if name in sys.builtin_module_names or name == "__future__":
        return True
    names = getattr(sys, "stdlib_module_names", None)  # Python 3.10+
    if names is not None:
        return name in names
    if name in SYSTEM_ONLY_STDLIB:
        return True
    spec = importlib.util.find_spec(name)
    if spec is None or spec.origin is None:
        return False
    if spec.origin in ("built-in", "frozen"):
        return True
    origin = Path(spec.origin).resolve()
    stdlib = Path(sysconfig.get_paths()["stdlib"]).resolve()
    return stdlib in origin.parents and "site-packages" not in origin.parts


def import_findings(source: str, filename: str, local_modules: Iterable[str] = (), allowed: Iterable[str] = ()) -> list[str]:
    """Imports fora da biblioteca padrão ou de módulos locais (o script é arquivo único), salvo os `allowed`."""
    local, allowed = set(local_modules), set(allowed)
    findings = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                message = (f"{filename}:{node.lineno} — {RULE_SINGLE_FILE} — import relativo "
                           f"'{'.' * node.level}{node.module or ''}'")
                findings.append((node.lineno, message))
                continue
            names = [node.module]
        else:
            continue
        for name in names:
            top = name.split(".")[0]
            if name in allowed:
                continue
            if top in local:
                message = f"{filename}:{node.lineno} — {RULE_SINGLE_FILE} — import de módulo local '{top}'"
                findings.append((node.lineno, message))
            elif not is_stdlib(top):
                findings.append((node.lineno, f"{filename}:{node.lineno} — {RULE_STDLIB} — import de '{top}'"))
    return [message for _, message in sorted(findings)]


def _process_call(node: ast.Call) -> str | None:
    func = node.func
    if (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)
            and func.attr in PROCESS_CALLS.get(func.value.id, ())):
        return f"{func.value.id}.{func.attr}"
    return None


def subprocess_findings(source: str, filename: str, allowed: Iterable[str]) -> list[str]:
    """Chamadas de subprocess fora das funções permitidas."""
    allowed = set(allowed)
    findings = []

    def visit(node: ast.AST, function: str | None):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function = node.name
        if isinstance(node, ast.Call):
            call = _process_call(node)
            if call and function not in allowed:
                where = f"{function}()" if function else "nível de módulo"
                findings.append((node.lineno, f"{filename}:{node.lineno} — {RULE_PROCESS} — {call} em {where}"))
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(ast.parse(source), None)
    return [message for _, message in sorted(findings)]


def _mentions_vendor_copy(node: ast.AST) -> bool:
    """O nó monta o caminho da cópia: "tools/sdd" num texto, ou "tools" e "sdd" em partes (root / "tools" / "sdd")."""
    texts = [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    return any("tools/sdd" in text for text in texts) or {"tools", "sdd"} <= set(texts)


def _loads_code(node: ast.Call) -> bool:
    """sys.path.insert/append/extend, ou carregamento de arquivo (importlib, runpy)."""
    func = node.func
    if isinstance(func, ast.Attribute) and func.attr in ("insert", "append", "extend"):
        target = func.value
        return (isinstance(target, ast.Attribute) and target.attr == "path"
                and isinstance(target.value, ast.Name) and target.value.id == "sys")
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    return name in ("spec_from_file_location", "run_path", "SourceFileLoader")


def vendor_copy_findings(source: str, filename: str) -> list[str]:
    """Código que carrega a cópia do vendor (import de tools/sdd ou tools/sdd no sys.path)."""
    findings = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
        elif isinstance(node, ast.Call) and _loads_code(node) and _mentions_vendor_copy(node):
            findings.append((node.lineno, f"{filename}:{node.lineno} — {RULE_VENDOR_COPY} — carrega código de tools/sdd"))
            continue
        else:
            continue
        for module in modules:
            if module == "tools.sdd" or module.startswith("tools.sdd."):
                findings.append((node.lineno, f"{filename}:{node.lineno} — {RULE_VENDOR_COPY} — import de '{module}'"))
    return [message for _, message in sorted(findings)]


def _text_findings(pattern: re.Pattern, rule: str, text: str, filename: str) -> list[str]:
    return [f"{filename}:{text.count(chr(10), 0, match.start()) + 1} — {rule} — '{match.group().strip()}'"
            for match in pattern.finditer(text)]


def system_findings(text: str, filename: str) -> list[str]:
    """Citações de sistema operacional ou de programa de sistema no núcleo, fora as que já existiam."""
    for known in KNOWN_CITATIONS:
        text = text.replace(known, "")
    return _text_findings(SYSTEM_RE, RULE_AGNOSTIC, text, filename)


def adapter_findings(text: str, filename: str) -> list[str]:
    """Citação ou import do machine.py."""
    return _text_findings(ADAPTER_RE, RULE_AGNOSTIC, text, filename)


def agent_findings(text: str, filename: str) -> list[str]:
    """Citação do adaptador do Claude Code (hook de parada, comando) ou do próprio agente, fora as que já existiam."""
    for known in KNOWN_AGENT_CITATIONS:
        text = text.replace(known, "")
    return _text_findings(AGENT_RE, RULE_AGNOSTIC, text, filename)


def kill_by_name_findings(text: str, filename: str) -> list[str]:
    return _text_findings(KILL_BY_NAME_RE, RULE_OWN_PROCESSES, text, filename)
