"""Checagem da versão do plugin fermion (SPEC-0056, SPEC-0125).

Com `index_policy: release` no docs/specs/sdd-config.yml da HEAD (ADR-0031), o PR comum passa sem subir a versão, e o PR
que muda a versão é um PR de versão: ela tem de ser maior que a da base, ele só leva o que o `release` gera e a cópia em
tools/sdd/ é igual ao script. PR comum que mexe em índice ou CHANGELOG não é apontado.

Sem essa política, um PR que muda `skills/**`, `hooks/**`, `commands/**`, `mcp/**` ou `scripts/**` (SPEC-0058) precisa subir a
`version` do `.claude-plugin/plugin.json` (`AAAA.MM.N`, comparada como tupla de inteiros), senão `claude plugin update` não traz a mudança: o Claude Code usa a versão como chave do cache.

Uso, na raiz do repositório: python3 tests/plugin/check_plugin_version.py --base origin/main
Sai com 1 e imprime os achados quando há achado; 0 quando não há. Só stdlib, Python 3.9+.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "skills/gluon-spec/scripts")]
from fermion_doctor import SKILL_SCRIPTS
from spec_graph import VENDORED_TOOL, release_config

PLUGIN_JSON = ".claude-plugin/plugin.json"
# Pastas que a cópia instalada do plugin usa: mudança nelas sem subir a versão não chega com `claude plugin update`.
VERSIONED_PREFIXES = ("skills/", "hooks/", "commands/", "mcp/", "scripts/")
VERSION_RE = re.compile(r"^(\d{4})\.(\d{1,2})\.(\d+)$")
CONFIG = "docs/specs/sdd-config.yml"
TOOL_SCRIPT = "skills/gluon-spec/scripts/spec_graph.py"
# O que o `release` gera: arquivos inteiros e, nos scripts das skills, só a linha da versão (script -> constante).
RELEASE_FILES = {"docs/specs/INDEX.md", VENDORED_TOOL, *(f"skills/{skill}/CHANGELOG.md" for skill in SKILL_SCRIPTS)}
RELEASE_SCRIPTS = {f"skills/{skill}/scripts/{script}": constant for skill, (script, constant) in SKILL_SCRIPTS.items()}


def parse_version(version):
    """`AAAA.MM.N` como tupla de inteiros, ou None fora do formato."""
    match = VERSION_RE.match(version) if isinstance(version, str) else None
    return tuple(int(part) for part in match.groups()) if match else None


def version_findings(changed_paths, base_version, head_version):
    """Achados da regra (lista vazia = ok): mudou uma pasta de VERSIONED_PREFIXES e a versão da HEAD não é maior
    que a da base."""
    folders = sorted({path.split("/")[0] for path in changed_paths if path.startswith(VERSIONED_PREFIXES)})
    if not folders:
        return []
    head = parse_version(head_version)
    if head is None:
        return [f"plugin-version: versão da HEAD {head_version!r} fora de AAAA.MM.N em {PLUGIN_JSON}"]
    base = parse_version(base_version)
    if base is not None and head <= base:
        changed = ", ".join(f"{folder}/**" for folder in folders)
        return [(f"plugin-version: {changed} mudou, mas a versão de {PLUGIN_JSON} ({head_version}) não é maior "
                 f"que a da base ({base_version}); suba para AAAA.MM.N maior, senão `claude plugin update` "
                 f"não traz a mudança")]
    return []


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


class PluginJsonError(Exception):
    """plugin.json ilegível: vira achado, não traceback."""


def read_plugin(text, where):
    """O objeto de um plugin.json; PluginJsonError se o JSON é inválido ou não é um objeto."""
    try:
        data = json.loads(text)
    except ValueError as error:
        raise PluginJsonError(f"plugin-json: {PLUGIN_JSON} {where} não é JSON válido: {error}") from None
    if not isinstance(data, dict):
        raise PluginJsonError(f"plugin-json: {PLUGIN_JSON} {where} não é um objeto JSON")
    return data


def read_version(text, where):
    return read_plugin(text, where).get("version")


def base_plugin_text(base):
    """Conteúdo do plugin.json na base, ou None se o arquivo não existe lá."""
    result = subprocess.run(["git", "show", f"{base}:{PLUGIN_JSON}"], check=False, capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else None


def content(ref, path):
    """Bytes do arquivo em `ref`, ou None se ele não existe lá."""
    result = subprocess.run(["git", "show", f"{ref}:{path}"], check=False, capture_output=True)
    return result.stdout if result.returncode == 0 else None


def only_version(path, start):
    """O arquivo é o script de uma skill e, desde `start`, só o número da versão mudou nele."""
    if path not in RELEASE_SCRIPTS:
        return False
    line = re.compile(rf'^({RELEASE_SCRIPTS[path]} = )"\d{{4}}\.\d{{1,2}}\.\d+"'.encode(), re.MULTILINE)
    old, new = (line.sub(rb"\1", content(ref, path) or b"") for ref in (start, "HEAD"))
    return old == new


def release_findings(base, base_version):
    """Achados com `index_policy: release` (lista vazia = ok). O que o PR muda é contado de onde a branch saiu: a base pode
    ter subido a versão depois."""
    start = git("merge-base", base, "HEAD").strip()
    old = read_plugin(content(start, PLUGIN_JSON) or "{}", f"onde a branch saiu da base ({start[:7]})")
    new = read_plugin(content("HEAD", PLUGIN_JSON) or "{}", "na HEAD")
    version = new.get("version")
    if old.get("version") == version:
        return []
    findings = []
    head, previous = parse_version(version), parse_version(base_version)
    if head is None or (previous is not None and head <= previous):
        findings.append(f"plugin-version: a versão de {PLUGIN_JSON} no PR de versão ({version}) precisa ser AAAA.MM.N maior "
                        f"que a da base ({base_version})")
    fields = sorted(key for key in {*old, *new} - {"version"} if key not in old or key not in new or old[key] != new[key])
    if fields:
        findings.append(f"plugin-version: o PR de versão só muda `version` em {PLUGIN_JSON}, e este muda {', '.join(fields)}")
    tool = content("HEAD", VENDORED_TOOL)
    if tool is None or tool != content("HEAD", TOOL_SCRIPT):
        findings.append(f"plugin-version: no PR de versão, {VENDORED_TOOL} precisa ser igual a {TOOL_SCRIPT}")
    changed = [path for path in git("diff", "--name-only", "--no-renames", "-z", start, "HEAD").split("\0") if path]
    others = [path for path in changed if path != PLUGIN_JSON and path not in RELEASE_FILES and not only_version(path, start)]
    if others:
        names = ", ".join(others[:10]) + (f" e mais {len(others) - 10}" if len(others) > 10 else "")
        findings.append(f"plugin-version: o PR de versão não leva outra mudança, e este muda {names}; "
                        "ponha essa mudança num PR comum, sem subir a versão")
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Confere se a versão do plugin subiu quando skills/, hooks/, commands/, mcp/ ou scripts/ mudou.")
    parser.add_argument("--base", required=True, help="ref da base do PR (ex.: origin/main)")
    args = parser.parse_args(argv)

    base_text = base_plugin_text(args.base)
    if base_text is None:
        print(f"ok: {PLUGIN_JSON} não existe em {args.base}; nada a exigir")
        return 0
    changed = git("diff", "--name-only", f"{args.base}...HEAD").splitlines()
    try:
        base_version = read_version(base_text, f"na base ({args.base})")
        head_version = read_version(Path(PLUGIN_JSON).read_text(encoding="utf-8"), "na HEAD")
    except PluginJsonError as error:
        print(error)
        return 1
    try:
        settings, problems = release_config((content("HEAD", CONFIG) or b"").decode("utf-8"))
    except UnicodeDecodeError as error:
        settings, problems = {}, [f"não é UTF-8: {error}"]
    if problems:  # sem saber a política, não dá para dizer qual regra vale
        print("\n".join(f"plugin-version: {CONFIG}: {problem}" for problem in problems))
        return 1
    policy = settings["index_policy"]

    if parse_version(base_version) is None:
        print(f"aviso: versão da base {base_version!r} em {PLUGIN_JSON} fora de AAAA.MM.N; "
              f"só a versão da HEAD é conferida")
    if policy == "release":
        try:
            findings = release_findings(args.base, base_version)
        except PluginJsonError as error:
            findings = [str(error)]
    else:
        findings = version_findings(changed, base_version, head_version)
    for finding in findings:
        print(finding)
    if not findings and policy == "release":
        print("ok: segue a regra do PR de versão (index_policy: release)")
    elif not findings:
        print(f"ok: versão do plugin {base_version} -> {head_version}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
