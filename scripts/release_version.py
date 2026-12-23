#!/usr/bin/env python3
"""Versão do plugin e das skills no PR de versão (SPEC-0125, ADR-0031).

É o `release_prepare` do docs/specs/sdd-config.yml: rode `spec_graph.py release`, não este arquivo. O `release` confere que
não há mudança sem commit e passa as specs da versão em SDD_RELEASE_SPECS. A partir delas:
- cada spec entra no CHANGELOG das skills que os `touches` dela tocam. O `release` põe todas no arquivo de `changelog`, que
  aqui é o de uma skill só: por isso cada CHANGELOG é refeito a partir do que está na HEAD;
- sobe a versão da skill com mudança fora de tests/ desde a última versão e fecha o `[Unreleased]` dela;
- sobe sempre a versão do plugin, para o marcador andar, e atualiza a cópia da ferramenta em tools/sdd/.

A versão é AAAA.MM.N. O dia é o de hoje, ou o de SOURCE_DATE_EPOCH (em UTC). Só biblioteca padrão, Python 3.9+.
"""
import datetime as dt
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True  # a importação não pode deixar __pycache__ no PR de versão
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "skills/gluon-spec/scripts")]
import spec_graph as sg
from fermion_doctor import SKILL_SCRIPTS

PLUGIN_JSON = ".claude-plugin/plugin.json"


def git(*args) -> str:
    return subprocess.run(["git", *args], check=True, cwd=ROOT, stdout=subprocess.PIPE).stdout.decode("utf-8")


def release_day() -> dt.date:
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    return dt.datetime.fromtimestamp(int(epoch), dt.timezone.utc).date() if epoch else dt.date.today()


def next_version(current: str, day: dt.date) -> str:
    """N+1 no mesmo mês, 1 no mês novo; nunca menor que a atual, mesmo com o relógio atrasado."""
    year, month, number = (int(part) for part in current.split("."))
    if (day.year, day.month) > (year, month):
        return f"{day.year}.{day.month}.1"
    return f"{year}.{month}.{number + 1}"


def bump(rel: str, prefix: str, day: dt.date) -> str:
    """Sobe a versão da linha `<prefix>"AAAA.MM.N"`, que aparece uma vez no arquivo; o resto fica igual."""
    path = ROOT / rel
    text = path.read_bytes().decode("utf-8")
    found = list(re.finditer(rf'^{prefix}"(\d+\.\d+\.\d+)"', text, re.MULTILINE))
    if len(found) != 1:
        sys.exit(f"erro: {rel} deveria ter a versão (AAAA.MM.N) em uma linha só; achei {len(found)}")
    version = next_version(found[0].group(1), day)
    path.write_bytes((text[:found[0].start(1)] + version + text[found[0].end(1):]).encode("utf-8"))
    return version


def changed_skills(marker: str) -> list:
    """Skills com mudança fora de tests/ entre a última versão e a HEAD."""
    files = git("diff", "--name-only", "--no-renames", "-z", marker, "HEAD", "--", "skills").split("\0")
    return [skill for skill in SKILL_SCRIPTS
            if any(f.startswith(f"skills/{skill}/") and not f.startswith(f"skills/{skill}/tests/") for f in files)]


def touches_skill(doc, skill: str) -> bool:
    return any(sg.patterns_overlap(touch, f"skills/{skill}/**") for touch in doc.list("touches"))


def write_changelog(skill: str, specs: list, version: str, day: dt.date):
    """O CHANGELOG da HEAD com as entradas das specs da skill; com `version`, o `[Unreleased]` vira a seção dela."""
    rel = f"skills/{skill}/CHANGELOG.md"
    text = git("show", f"HEAD:{rel}")
    cited = sg.cited_specs(text)
    mine = [doc for doc in specs if doc.id not in cited]
    if len(mine) < len(specs):
        print(f"sem entrada nova, já citadas em {rel}: {' '.join(doc.id for doc in specs if doc.id in cited)}")
    if mine or version:
        text = sg.add_unreleased(text, sg.changelog_entries(mine))
    if version:
        text = re.sub(r"^## \[Unreleased\][ \t]*$", f"## [Unreleased]\n\n## [{version}] - {day}", text, count=1, flags=re.MULTILINE)
    (ROOT / rel).write_bytes(text.encode("utf-8"))


def main() -> int:
    ids = os.environ.get("SDD_RELEASE_SPECS", "").split()
    if not ids:
        sys.exit("erro: SDD_RELEASE_SPECS vazia; rode `spec_graph.py release`, que chama este script")
    project = sg.Project(ROOT, mode=None)
    specs = [project.specs[sid] for sid in ids]
    day = release_day()
    changed = changed_skills(git("rev-list", "-1", "HEAD", "--", PLUGIN_JSON).strip())
    versions = {}
    for skill, (script, constant) in SKILL_SCRIPTS.items():
        if skill in changed:
            versions[skill] = bump(f"skills/{skill}/scripts/{script}", f"{constant} = ", day)
        write_changelog(skill, [doc for doc in specs if touches_skill(doc, skill)], versions.get(skill, ""), day)
    outside = [doc.id for doc in specs if not any(touches_skill(doc, skill) for skill in SKILL_SCRIPTS)]
    if outside:
        print(f"sem entrada, nenhuma skill nos touches: {' '.join(outside)}")
    plugin = bump(PLUGIN_JSON, r'  "version": ', day)
    (ROOT / sg.VENDORED_TOOL).write_bytes((ROOT / "skills/gluon-spec/scripts/spec_graph.py").read_bytes())
    print("; ".join([f"plugin {plugin}", *(f"{skill} {version}" for skill, version in versions.items())]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
