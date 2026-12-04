"""Checadores das regras do ADR-0028, usados por test_architecture.py (SPEC-0115:UT-07).

Escritos aqui, no padrão de skills/photon-brain/tests/brain_architecture_rules.py, sem importar de outra skill
(ADR-0028, regra 6: nenhuma skill importa código de outra).
Cada checador recebe o código-fonte e devolve uma linha por violação: "<arquivo>:<linha> — <regra> — <o que foi
encontrado>", em ordem de linha.
"""
import ast
import importlib.util
import sys
import sysconfig
from pathlib import Path

RULE_STDLIB = "só biblioteca padrão"
RULE_SINGLE_FILE = "arquivo único"
RULE_CROSS_SKILL = "nenhum import entre skills nem de tools/"
RULE_NETWORK = "sem chamada de rede"
RULE_PROCESS = "processos externos só em run_adapter"
RULE_SHELL = "nunca shell=True"
RULE_FORBIDDEN_OPERATION = "nenhuma operação que mostra ou exporta valores na tabela do adaptador"
RULE_SECRET_INPUT = "o valor do segredo nunca é lido pelo script (stdin, input, getpass)"
RULE_SECRET_ARGUMENT = "nenhuma opção de linha de comando para valor de segredo"
RULE_ENVIRONMENT = "variável de ambiente só VAULT_CONFIG_HOME, HOME, USERPROFILE, PATH e PATHEXT"

ADAPTERS_NAME = "ADAPTERS"
FORBIDDEN_OPERATIONS = ("show", "export", "attachment-export")
ALLOWED_ENV = ("VAULT_CONFIG_HOME", "HOME", "USERPROFILE", "PATH", "PATHEXT")
# nomes das outras skills do plugin (e os antigos, montados por partes) e dos módulos delas
OTHER_SKILL_NAMES = ("gluon-spec", "photon-brain", "boson-atlas", "sdd" + "-management", "second" + "-brain",
                     "org" + "-atlas")
FORBIDDEN_MODULES = ("spec_graph", "brain", "atlas", "sdd_management", "gluon_spec", "photon_brain", "boson_atlas",
                     "tools", "architecture_rules", "brain_architecture_rules")
NETWORK_MODULES = ("socket", "ssl", "http", "urllib.request", "ftplib", "smtplib", "poplib", "imaplib",
                   "telnetlib", "xmlrpc", "socketserver", "asyncio")
PROCESS_CALLS = {
    "subprocess": {"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"},
    "os": {"system", "popen", "execv", "execve", "execvp", "execvpe", "execl", "execle", "execlp", "execlpe",
           "spawnv", "spawnve", "spawnvp", "spawnvpe", "spawnl", "spawnle", "posix_spawn", "posix_spawnp"},
    "asyncio": {"create_subprocess_exec", "create_subprocess_shell"},
}
STDIN_METHODS = {"read", "readline", "readlines", "buffer"}
# partes do nome de uma opção (--x-y, --x_y) que indicam valor de segredo
SECRET_OPTION_PARTS = {"password", "senha", "passwd", "token", "secret", "segredo", "master", "pin", "value",
                       "valor", "pass"}


def _sorted(findings):
    return [message for _, message in sorted(findings)]


# --------------------------------------------------------------------------- imports

def is_stdlib(name):
    if name in sys.builtin_module_names or name == "__future__":
        return True
    names = getattr(sys, "stdlib_module_names", None)  # Python 3.10+
    if names is not None:
        return name in names
    spec = importlib.util.find_spec(name)
    if spec is None or spec.origin is None:
        return False
    if spec.origin in ("built-in", "frozen"):
        return True
    origin = Path(spec.origin).resolve()
    stdlib = Path(sysconfig.get_paths()["stdlib"]).resolve()
    return stdlib in origin.parents and "site-packages" not in origin.parts


def _imports(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name, 0
        elif isinstance(node, ast.ImportFrom):
            yield node.lineno, node.module or "", node.level


def _matches(module, names):
    return any(module == name or module.startswith(name + ".") for name in names)


def import_findings(source, filename, local_modules=()):
    """Imports relativos ou de módulo local (arquivo único), de outra skill ou de tools/, de terceiros e de rede."""
    local = set(local_modules)
    findings = []
    for line, module, level in _imports(ast.parse(source)):
        top = module.split(".")[0]
        where = f"{filename}:{line}"
        if level:
            findings.append((line, f"{where} — {RULE_SINGLE_FILE} — import relativo '{'.' * level}{module}'"))
        elif _matches(module, FORBIDDEN_MODULES) or "sdd" in top.lower():
            findings.append((line, f"{where} — {RULE_CROSS_SKILL} — import de '{module}'"))
        elif top in local:
            findings.append((line, f"{where} — {RULE_SINGLE_FILE} — import de módulo local '{top}'"))
        elif not is_stdlib(top):
            findings.append((line, f"{where} — {RULE_STDLIB} — import de '{top}'"))
        elif _matches(module, NETWORK_MODULES):
            findings.append((line, f"{where} — {RULE_NETWORK} — import de '{module}'"))
    return _sorted(findings)


def _docstring_ids(tree):
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    return ids


def cross_skill_path_findings(source, filename):
    """Textos (fora de docstrings) que apontam para outra skill ou para tools/ (ex.: sys.path com a photon-brain)."""
    tree = ast.parse(source)
    docstrings = _docstring_ids(tree)
    findings = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)) or id(node) in docstrings:
            continue
        text = node.value
        if any(name in text for name in OTHER_SKILL_NAMES) or "tools/" in text.replace("\\", "/"):
            findings.append((node.lineno, f"{filename}:{node.lineno} — {RULE_CROSS_SKILL} — '{text}'"))
    return _sorted(findings)


# --------------------------------------------------------------------------- processos

def _is_process_name(module, name):
    if module == "os" and name.startswith(("exec", "spawn")):
        return True
    return name in PROCESS_CALLS.get(module, ())


def _process_names(tree):
    modules = {module: module for module in PROCESS_CALLS}
    names = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in PROCESS_CALLS:
                    modules[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module in PROCESS_CALLS:
            for alias in node.names:
                if _is_process_name(node.module, alias.name):
                    names[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return modules, names


def _process_import(node):
    """Import que esconde a chamada de processo da checagem módulo.função, ou None."""
    if isinstance(node, ast.Import):
        hidden = [f"import {a.name} as {a.asname}" for a in node.names
                  if a.name == "subprocess" and a.asname and a.asname != a.name]
    elif isinstance(node, ast.ImportFrom) and not node.level and node.module in PROCESS_CALLS:
        if node.module == "subprocess":
            hidden = [f"from subprocess import {a.name}" for a in node.names]
        else:
            hidden = [f"from {node.module} import {a.name}" for a in node.names
                      if _is_process_name(node.module, a.name)]
    else:
        return None
    return ", ".join(hidden) or None


def _process_call(node, modules, names):
    func = node.func
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in modules:
        module = modules[func.value.id]
        if _is_process_name(module, func.attr):
            return f"{module}.{func.attr}"
    if isinstance(func, ast.Name) and func.id in names:
        return names[func.id]
    return None


def subprocess_findings(source, filename, allowed=("run_adapter",)):
    """Chamadas de processo externo fora das funções permitidas (padrão: só run_adapter), inclusive por import de
    nome ou com apelido, e os próprios imports que escondem a chamada."""
    allowed = set(allowed)
    tree = ast.parse(source)
    modules, names = _process_names(tree)
    findings = []

    def visit(node, function):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function = node.name
        found = None
        if isinstance(node, ast.Call):
            found = _process_call(node, modules, names)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            found = _process_import(node)
        if found and function not in allowed:
            where = f"{function}()" if function else "nível de módulo"
            findings.append((node.lineno, f"{filename}:{node.lineno} — {RULE_PROCESS} — {found} em {where}"))
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(tree, None)
    return _sorted(findings)


def shell_findings(source, filename):
    """Qualquer chamada com shell= diferente de False literal (shell=True, shell=x)."""
    findings = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        for keyword in node.keywords:
            if keyword.arg == "shell" and not (isinstance(keyword.value, ast.Constant)
                                               and keyword.value.value is False):
                findings.append((node.lineno, (f"{filename}:{node.lineno} — {RULE_SHELL} — "
                                               f"shell={ast.unparse(keyword.value)}")))
    return _sorted(findings)


def run_adapter_problems(source):
    """Problemas da função única de execução: ausente, ou sem nenhuma chamada a subprocess."""
    tree = ast.parse(source)
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "run_adapter"]
    if not functions:
        return ["run_adapter() não existe no nível do módulo"]
    modules, names = _process_names(tree)
    calls = [n for n in ast.walk(functions[0]) if isinstance(n, ast.Call) and _process_call(n, modules, names)]
    if not calls:
        return ["run_adapter() não roda nenhum processo"]
    return []


# --------------------------------------------------------------------------- tabela de adaptadores

def _adapter_tables(tree):
    """Nós dict atribuídos a ADAPTERS no nível do módulo (=, : anotado, |=, ADAPTERS[x] = {...})."""
    tables = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            targets, value = [node.target], node.value
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Name) and target.id == ADAPTERS_NAME:
                tables.append(("table", value))
            elif (isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name)
                  and target.value.id == ADAPTERS_NAME):
                tables.append(("adapter", value))
    return tables


def _operations_dicts(node):
    """Todos os dicts que aparecem como valor de uma chave "operations" dentro de `node`."""
    found = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Dict):
            for key, value in zip(sub.keys, sub.values):
                if isinstance(key, ast.Constant) and key.value == "operations":
                    found.append(value)
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id == "dict":
            for keyword in sub.keywords:
                if keyword.arg == "operations":
                    found.append(keyword.value)
    return found


def forbidden_operation_findings(source, filename):
    """`show`, `export` ou `attachment-export` como nome ou subcomando em `operations` de algum adaptador de
    ADAPTERS (também em lista de argumentos do subcomando)."""
    tree = ast.parse(source)
    findings = []
    for _, table in _adapter_tables(tree):
        for operations in _operations_dicts(table):
            for sub in ast.walk(operations):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    word = sub.value.strip().lower()
                    if word in FORBIDDEN_OPERATIONS:
                        findings.append((sub.lineno, (f"{filename}:{sub.lineno} — {RULE_FORBIDDEN_OPERATION} — "
                                                      f"'{sub.value}'")))
    return _sorted(findings)


def adapter_operations(source):
    """{adaptador: [operações]} lido da tabela literal ADAPTERS (para o teste do código real)."""
    tree = ast.parse(source)
    result = {}
    for kind, table in _adapter_tables(tree):
        if kind == "table" and isinstance(table, ast.Dict):
            for key, value in zip(table.keys, table.values):
                if isinstance(key, ast.Constant):
                    ops = _operations_dicts(value)
                    result[key.value] = [k.value for o in ops if isinstance(o, ast.Dict) for k in o.keys
                                         if isinstance(k, ast.Constant)]
    return result


# --------------------------------------------------------------------------- leitura de segredo

def _is_sys_stdin(node):
    return (isinstance(node, ast.Attribute) and node.attr == "stdin" and isinstance(node.value, ast.Name)
            and node.value.id == "sys")


def secret_input_findings(source, filename):
    """input(), getpass (import ou chamada) e leitura de sys.stdin: read, readline, readlines, buffer,
    iteração (for ... in sys.stdin, list(sys.stdin), next(sys.stdin)) e `from sys import stdin`."""
    tree = ast.parse(source)
    findings = []

    def add(node, what):
        findings.append((node.lineno, f"{filename}:{node.lineno} — {RULE_SECRET_INPUT} — {what}"))

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "input":
            add(node, "input(")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] == "getpass":
                    add(node, "import getpass")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] == "getpass":
                add(node, "from getpass import")
            elif node.module == "sys" and any(a.name == "stdin" for a in node.names):
                add(node, "from sys import stdin")
        elif isinstance(node, ast.Attribute) and node.attr == "getpass":
            add(node, "getpass")
        elif isinstance(node, ast.Attribute) and _is_sys_stdin(node.value) and node.attr in STDIN_METHODS:
            add(node, f"sys.stdin.{node.attr}")
        elif isinstance(node, (ast.For, ast.comprehension)) and _is_sys_stdin(node.iter):
            add(node if isinstance(node, ast.For) else node.iter, "iteração de sys.stdin")
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
              and node.func.id in ("list", "tuple", "next", "iter", "sorted", "set")
              and any(_is_sys_stdin(arg) for arg in node.args)):
            add(node, f"{node.func.id}(sys.stdin)")
    return _sorted(findings)


def secret_argument_findings(source, filename):
    """add_argument com opção cujo nome tem parte de valor de segredo (--password, --secret-value, --token...)."""
    findings = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "add_argument"):
            continue
        names = [arg.value for arg in node.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str)]
        names += [kw.value.value for kw in node.keywords if kw.arg == "dest" and isinstance(kw.value, ast.Constant)
                  and isinstance(kw.value.value, str)]
        for name in names:
            parts = set(name.lstrip("-").lower().replace("_", "-").split("-"))
            if parts & SECRET_OPTION_PARTS:
                findings.append((node.lineno, f"{filename}:{node.lineno} — {RULE_SECRET_ARGUMENT} — '{name}'"))
    return _sorted(findings)


def _is_os_environ(node):
    return (isinstance(node, ast.Attribute) and node.attr == "environ" and isinstance(node.value, ast.Name)
            and node.value.id == "os")


def environment_findings(source, filename, allowed=ALLOWED_ENV):
    """Leitura de variável de ambiente fora da lista: os.environ[...], os.environ.get(...), os.getenv(...),
    `"X" in os.environ`, nome não literal, e qualquer outro uso de os.environ inteiro (items, copy, dict(...),
    env=os.environ) ou de os.environb / `from os import environ, getenv`."""
    allowed = set(allowed)
    tree = ast.parse(source)
    findings = []
    seen = set()

    def add(node, what):
        findings.append((node.lineno, f"{filename}:{node.lineno} — {RULE_ENVIRONMENT} — {what}"))

    def check_key(node, key):
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            if key.value not in allowed:
                add(node, f"'{key.value}'")
        else:
            add(node, "nome de variável não literal")

    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and _is_os_environ(node.value):
            seen.add(id(node.value))
            check_key(node, node.slice)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            func = node.func
            if _is_os_environ(func.value) and func.attr in ("get", "setdefault", "pop"):
                seen.add(id(func.value))
                check_key(node, node.args[0] if node.args else None)
            elif isinstance(func.value, ast.Name) and func.value.id == "os" and func.attr in ("getenv", "getenvb"):
                check_key(node, node.args[0] if node.args else None)
        elif isinstance(node, ast.Compare) and any(_is_os_environ(c) for c in node.comparators):
            for comparator in node.comparators:
                if _is_os_environ(comparator):
                    seen.add(id(comparator))
            check_key(node, node.left)
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            for alias in node.names:
                if alias.name in ("environ", "environb", "getenv", "getenvb"):
                    add(node, f"from os import {alias.name}")
        elif (isinstance(node, ast.Attribute) and node.attr == "environb" and isinstance(node.value, ast.Name)
              and node.value.id == "os"):
            add(node, "os.environb")
    for node in ast.walk(tree):
        if _is_os_environ(node) and id(node) not in seen:
            add(node, "os.environ inteiro")
    return _sorted(findings)
