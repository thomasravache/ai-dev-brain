#!/usr/bin/env python3
"""Versão do plugin e das skills no PR de versão (SPEC-0125, ADR-0031).

É o `release_prepare` do docs/specs/sdd-config.yml: rode `spec_graph.py release`, não este arquivo. O `release` confere que
não há mudança sem commit e passa as specs da versão em SDD_RELEASE_SPECS. A partir delas:
- cada spec entra no CHANGELOG das skills que os `touches` dela tocam. O `release` põe todas no arquivo de `changelog`, que
  aqui é o de uma skill só: por isso cada CHANGELOG é refeito a partir do que está na HEAD;
- sobe a versão da skill que mudou, fora de tests/ e do CHANGELOG, desde a última versão dela, e fecha o `[Unreleased]`;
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


def skill_changed(skill: str, script: str, constant: str) -> bool:
    """A skill mudou, fora dos testes e do CHANGELOG, desde o último commit que mudou a versão dela."""
    folder = f"skills/{skill}"
    since = git("log", "-1", "--no-show-signature", "--format=%H", f"-G^{constant} = ", "--", f"{folder}/scripts/{script}").strip()
    return bool(git("diff", "--name-only", since, "HEAD", "--", folder, f":(exclude){folder}/tests",
                    f":(exclude){folder}/CHANGELOG.md"))


def touches_skill(doc, skill: str) -> bool:
    return any(sg.patterns_overlap(touch, f"skills/{skill}/**") for touch in doc.list("touches"))


def changelog(skill: str) -> str:
    return f"skills/{skill}/CHANGELOG.md"


def write_changelog(skill: str, specs: list, version: str, day: dt.date) -> set:
    """O CHANGELOG da HEAD com as entradas das specs da skill; com `version`, o `[Unreleased]` vira a seção dela. Devolve os
    IDs que ganharam entrada."""
    text = git("show", f"HEAD:{changelog(skill)}")
    cited = sg.cited_specs(text)
    mine = [doc for doc in specs if doc.id not in cited]
    if mine or version:
        text = sg.add_unreleased(text, sg.changelog_entries(mine))
    if version:
        text = re.sub(r"^## \[Unreleased\][ \t]*$", f"## [Unreleased]\n\n## [{version}] - {day}", text, count=1, flags=re.MULTILINE)
    (ROOT / changelog(skill)).write_bytes(text.encode("utf-8"))
    return {doc.id for doc in mine}


def main() -> int:
    ids = os.environ.get("SDD_RELEASE_SPECS", "").split()
    if not ids:
        sys.exit("erro: SDD_RELEASE_SPECS vazia; rode `spec_graph.py release`, que chama este script")
    project = sg.Project(ROOT, mode=None)
    specs = [project.specs[sid] for sid in ids]
    skills = {doc.id: [skill for skill in SKILL_SCRIPTS if touches_skill(doc, skill)] for doc in specs}
    day = release_day()
    versions, told = {}, sg.cited_specs(git("show", f"HEAD:{project.cfg('changelog')}"))  # essas o `release` já listou
    for skill, (script, constant) in SKILL_SCRIPTS.items():
        if skill_changed(skill, script, constant):
            versions[skill] = bump(f"skills/{skill}/scripts/{script}", f"{constant} = ", day)
        told |= write_changelog(skill, [doc for doc in specs if skill in skills[doc.id]], versions.get(skill, ""), day)
    for sid in ids:
        if sid not in told:
            where = ", ".join(changelog(skill) for skill in skills[sid])
            print(f"{sid} sem entrada nova: {f'já citada em {where}' if where else 'nenhuma skill nos touches'}")
    plugin = bump(PLUGIN_JSON, r'  "version": ', day)
    (ROOT / sg.VENDORED_TOOL).write_bytes((ROOT / "skills/gluon-spec/scripts/spec_graph.py").read_bytes())
    print("; ".join([f"plugin {plugin}", *(f"{skill} {version}" for skill, version in versions.items())]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
