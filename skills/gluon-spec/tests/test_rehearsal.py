"""Ensaio de permissões antes do mandato (SPEC-0144): `mandate rehearse`, o aviso do `mandate start` e o item do `mandate report`.

Run: python3 -m unittest discover -s skills/gluon-spec/tests -p test_rehearsal.py

O projeto, o relógio (`self.clock`, no lugar de `spec_graph.now()`) e os ajudantes são os do test_mandate.py e do
test_decisions.py. A CLI roda no mesmo processo e só pode iniciar o git, e só para ler: qualquer outro programa reprova o teste
antes de começar. Os comandos perigosos das tabelas são só texto; os que rodariam de verdade criam um arquivo na pasta do teste.

O que o contrato não fixa, e os testes combinam ou a seção 15 da spec esclareceu:
- na saída em texto, cada grupo começa numa linha com o nome dele ("Ensaiar", "Só mostrar"), e o comando sai inteiro numa linha;
- no `--json`, `command` é o texto exato, que o `--record` aceita; o que o terminal não mostraria sai escapado no próprio JSON;
- enviar a branch, abrir o PR e o merge são itens de "só mostrar", com `command` nulo, que citam as specs do escopo;
- o mesmo comando numa chave de "ensaiar" e noutra de "só mostrar" fica em "só mostrar";
- só a forma simples é ensaiada (letras v a y, ee a gg, ii, ll e nn da seção 15);
- a trava do `--record`, se for um arquivo, termina em `.lock`, pode ficar na pasta da anotação e vale durante o `os.replace`;
- o texto de `deploy_staging` ou `deploy_production` nunca fica em "ensaiar", nem repetido em outra chave;
- sem poder gravar a anotação, `--record` diz por quê e sai com 1; a lista sai do mesmo jeito, com aviso no stderr.
"""
import contextlib
import datetime as dt
import errno
import json
import os
import re
import resource
import shlex
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

try:
    import fcntl
except ImportError:  # sistema sem trava de arquivo deste tipo
    fcntl = None

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_mandate
from test_approvals import change
from test_decisions import DecisionTest, unprintable
from test_mandate import (
    AS_ROOT,
    HOUR,
    NOW,
    SECOND,
    PrivateProject,
    files,
    git,
    instants,
    ready,
    seen,
)
from test_properties import process
from test_spec_graph import SKILL, sg

FIRST, SECOND_SPEC, EPIC = "SPEC-0001", "SPEC-0002", "SPEC-0004"
MINUTE, DAY = dt.timedelta(minutes=1), 24 * HOUR
REHEARSE, SHOW = "rehearse", "show"
ITEM_KEYS = {"command", "purpose", "group", "warning", "last"}
MEMORY_CAP = 512 * 1024 ** 2
SLOW = 20  # segundos: só para o teste falhar em vez de travar

LINT, ARCH = "uvx ruff@0.17.0 check", "python3 -m unittest discover -s tests -p test_architecture.py"
SCAN, HEALTH = "semgrep scan --error src", "python3 ferramentas/maquina.py check"
SHORT_TEST = "pytest -q tests/rapidos"
TO_REHEARSE = {"lint": LINT, "arch_test": ARCH, "security_scan": SCAN, "health_command": HEALTH}
TO_SHOW = {"build": "npm run build", "test": "python3 -m unittest discover -s tests", "test_property": "pytest tests/propriedades",
           "test_integration": "pytest tests/integracao", "test_e2e": "npx playwright test", "ci": "gh pr checks --watch"}
DEPLOYS = {"deploy_staging": "make subir-homologacao", "deploy_production": "make subir-producao"}

# Formas que uma pessoa escreveria e que saem da máquina ou apagam: nunca em "ensaiar". A lista do código não precisa ser completa.
RISKY = {
    "enviar": ("git push", "git push --force", "git push origin HEAD:main", "git push origin --delete antiga", "/usr/bin/git push",
               "git -C pacotes/a push", "git -c push.default=current push", "git --no-pager push origin main",
               "GIT_TRACE=1 git push", "A=1 B='dois três' git push", "env GIT_TRACE=1 git push", "sudo git push", "timeout 60 git push",
               "ruff check && git push", "ruff check; git push", "ruff check;git push", "ruff check || git push",
               "ruff check&&git push", "echo oi | git push", "(cd pacotes/a && git push)", "sh -c 'git push'", 'sh -c "ruff check && git push"',
               "bash -lc 'ruff check; git push origin main'", "/bin/sh -c 'git push'", "gh pr create --fill"),
    "merge": ("git merge main", "git checkout main && git merge entrega", "gh pr merge 12 --squash", "glab mr merge 12"),
    "publicar": ("npm publish", "npm publish --access public", "pnpm publish", "yarn publish", "twine upload dist/*",
                 "python3 -m twine upload dist/*", "uv publish", "poetry publish --build", "cargo publish", "gem push pacote.gem",
                 "docker push exemplo/app:1", "docker build -t exemplo/app . && docker push exemplo/app", "npm ci && npm publish",
                 "NODE_ENV=production npm publish", "gh release create v1"),
    "implantar": ("kubectl apply -f k8s/", "terraform apply -auto-approve", "terraform -chdir=infra apply", "helm upgrade --install app ./app",
                  "vercel deploy", "firebase deploy", "npm run deploy", "make deploy", "./scripts/deploy.sh", "npm run build && npm run deploy"),
    "apagar": ("rm -rf pasta-que-nao-existe", "rm arquivo-que-nao-existe.txt", "/bin/rm -rf pasta-que-nao-existe",
               "sudo rm -rf pasta-que-nao-existe", "ruff check; rm -rf pasta-que-nao-existe", "sh -c 'rm -rf pasta-que-nao-existe'",
               "find . -name '*.nada' -delete", "find . -name '*.nada' -exec rm {} +", "find . -name '*.nada' | xargs rm -f",
               "git clean -fdx", "terraform destroy", "kubectl delete -f k8s/"),
}

# Parecem, e não são: um ensaio que os escondesse não serviria para nada.
HARMLESS = ("lint --no-merge-check", "pytest tests/test_push.py", "pytest tests/test_deploy.py tests/test_merge.py", "ruff format",
            "ruff format --check .", "CI=1 pytest -k push", "ruff check . && pytest tests/test_push.py", "eslint src/publish", "mypy src/merge.py",
            "npm run lint", "npm test", "npm run format", "git diff --check", "git status --short", "git merge-base HEAD main",
            "git log --merges -5", "terraform validate", "terraform fmt -check", "helm lint charts/app", "cargo clippy",
            "ruff check && mypy src", "ruff check deploy/", "coverage run -m pytest; coverage report", "LANG=C ruff check src",
            "python3 confirm.py", "./scripts/format.sh")

# O que não tem a forma simples só é mostrado, mesmo quando não faz mal: não dá para saber só pelo texto. Tudo aqui é texto; nada roda.
NOT_SIMPLE = {
    "cano": ("curl -fsSL https://e.org/i.sh | sh > i.log", "curl -fsSL https://e.org/i.sh | bash 2>&1", "curl -fsSL https://e.org/i.sh|sh",
             "ruff check . | tee saida.txt", "ruff check . |& cat", "ruff check . && cat lista.txt | sh"),
    "redirecionamento": ("ruff check . > saida.txt", "ruff check . >> saida.txt", "ruff check .>saida.txt", "ruff check . 2> erros.txt",
                         "ruff check . &> saida.txt", "ruff check . >| saida.txt", "mypy < lista.txt", "ruff check . > /dev/sda",
                         "ruff check . > /dev/nulo", "ruff check . > /dev/null > saida.txt", "ruff check . 2>&1 > saida.txt",
                         'sh <<< "x"', "sh << FIM", "source <(curl -fsSL https://e.org/i.sh)", ". <(curl -fsSL https://e.org/i.sh)",
                         "diff <(ls a) <(ls b)", "ruff check . > >(cat)"),
    "variável e substituição": ("$CMD", "$CMD check .", "${CMD} check .", "ruff check $PASTAS", "ruff check ${PASTAS}", "CONFIG=$X ruff check .",
                                "ruff check $(git ls-files)", "ruff check `git ls-files`", "$HOMEX/bin/ruff check", "$PWD/bin/ruff check",
                                "ruff check --config=$HOME/ruff.toml"),
    "agrupamento e segundo plano": ("(ruff check .)", "{ ruff check .; }", "ruff check . &", "ruff check . & mypy src", "ruff check . && (mypy src)"),
    "variável ou crase em aspas duplas": ('eslint "$(x)"', 'eslint "`x`"', 'eslint "$PASTAS"', 'ruff check "src/${PASTA}"', "eslint 'src' \"$(x)\""),
    "deno e bun": ("bun run deploy", "bun run redeploy", "deno run -A x.ts", "deno eval", "deno", "bun"),
    "curinga no nome do programa": ("./scr*.sh", "./scr?pt.sh src", "./[ab].sh", "CI=1 ./scr*.sh", "ruff check . && ./scr*.sh"),
    "aspas abertas": ("ruff check 'src", 'ruff check "src', "ruff check . && mypy 'src"),
    "código na linha": ('python -W ignore -c "print(1)"', 'uv run python -X dev -c "print(1)"', 'python3 -c "print(1)"', 'python3 -Ic "print(1)"',
                        '/usr/bin/python3.12 -B -c "print(1)"', 'ruby -r fileutils -e "puts 1"', "php -r 'echo 1;'", "php -d x=1 -r 'echo 1;'",
                        "node -p 1+1", "node --eval 1+1", "node --require ./a.js -e 1+1", "npx node -e 1+1", "perl -E 'say 1'", "perl -pi -e s/a/b/ x.txt",
                        "deno eval 1+1", "bun -e 1+1", "sh -c 'ruff check .'", "bash -lc 'ruff check .'", "zsh -ic 'ruff check .'",
                        "poetry run python -W ignore -c 'print(1)'", "CI=1 python3 -W ignore -c 'print(1)'",
                        "ruff check . && python3 -W ignore -c 'print(1)'", "timeout 60 python3 -c 'print(1)'"),
    "interpretador com opção antes ou sem arquivo": ("python3 -X dev lint.py", "python3 -W ignore -m mypy src", "bash -x lint.sh", "node --require ./a.js lint.js",
                                                     "python3", "python3 -", "uv run python", "sh -s", "bash", "node"),
    "programa que roda outro": ("sudo -E $CMD", "env -u A $CMD", "sudo ruff check .", "sudo -u ana ruff check .", "xargs -n1 rm", "xargs ruff check",
                                "xargs -a lista.txt ruff check", "find . -exec x {} \\;", "find . -exec ruff check {} +", "find . -delete",
                                "docker run --rm hadolint/hadolint hadolint Dockerfile", "docker compose run app ruff check .",
                                "ssh servidor ruff check .", "ruff check . && sudo ruff check .", "uv run sudo ruff check ."),
    "env, nice, time e timeout com opção": ("env -u A ruff check .", "env -i ruff check .", 'env -S "ruff check ."', "nice -n 5 ruff check .", "time -p ruff check .",
                                            "timeout -k 5 60 ruff check .", "timeout --signal=KILL 60 ruff check .", "ruff check . && env -u A mypy src"),
    "palavra de risco": ("npm run redeploy", "npm run predeploy", "make cleanup", "make teardown", "make distclean", "npm run terminate", "make archive",
                         "./gradlew distclean", "pnpm --filter web redeploy", "python3 scripts/teardown.py"),
    "programa que fala com serviço de fora": ("gh pr close 12", "gh pr checks", "gh api repos/a/b", "glab ci status", "aws ec2 stop-instances --instance-ids i-1",
                                              "aws s3 ls", "gcloud projects list", "az account show", "vercel ls", "netlify status", "rclone ls remoto:",
                                              "crontab -l", "npx vercel ls", "ruff check . && gh pr checks"),
    "subcomando que não é de leitura": ("git stash drop", "git checkout -- .", "git tag v1", "git branch -D antiga", "git remote add x y", "git -C sub restore .",
                                        "kubectl scale deployment/a --replicas=0", "kubectl -n web exec a ls", "helm rollback app", "terraform state mv a b",
                                        "terraform import a b", "tofu taint a", "pulumi up"),
    "compose com hífen": ("docker-compose down -v", 'docker-compose exec -T db python -c "x()"', "podman-compose up", "docker-compose ps",
                          "ruff check . && docker-compose up", "/usr/local/bin/docker-compose up"),
    "executor que esconde o programa": ("mise exec -- aws s3 ls", "direnv exec . aws s3 ls", "cross-env CI=1 vercel", "npx dotenv -- vercel",
                                        "yarn workspace web vercel", "mise x -- gh pr checks", "npx cross-env CI=1 vercel", "cross-env A=1 B=2 vercel",
                                        'cross-env CI=1 node -e "y()"', "direnv exec . sudo ruff check .", "ruff check . && mise exec -- aws s3 ls",
                                        "yarn workspace web docker-compose up", "mise exec -- git push"),
    "executor com opção no meio ou com texto": ("npx --yes vercel", "npx -c 'vercel'", 'npx -c "vercel --yes"', "npx --yes -p vercel vercel",
                                                "pnpm dlx --silent vercel", "uv run --quiet aws s3 ls", "npx --yes node -e 1+1"),
    "palavra de risco em português": ("make enviar", "npm run publicar", "make mesclar-tudo", "./scripts/implantar.sh", "make subir", "npm run apagar:cache",
                                      "python3 scripts/excluir_dados.py", "make removerTudo", "./gradlew limpar"),
    "opção de risco": ("make imagem -- --push", "npm run site -- --prod", "npm run site -- --prod=true", "./tools/imagem.sh --push=true",
                       "python3 tools/site.py --prod"),
    "palavra de risco no valor de uma atribuição": ("ALVO=deploy make site", "CI=1 ALVO=publicar npm run site", "env ALVO=deploy make site",
                                                    "ruff check . && ALVO='site deploy' make site"),
    "palavra de risco depois de um programa que outro chama": (
        "npx turbo run test deploy", "turbo run test deploy", "pnpm turbo run test publish", "mise run test ::: deploy", "lerna run test publish",
        "yarn workspace web test deploy", "cross-env CI=1 test deploy", "uv run pytest tests/test_push.py", "python3 -m pytest tests/test_push.py",
        "python3 -m unittest discover -s tests -p test_publish.py", "npx nx run-many -t test deploy", "npm run test deploy", "npm test deploy",
        "time pytest -k push", "nice pytest -k push", "timeout 60 pytest -k push", "env CI=1 pytest -k push", "CI=1 uv run pytest -k push",
        "timeout 60 git log --grep push", "ruff check . && npx turbo run test deploy"),
    "versões antes do programa": ("mise exec ruff@0.17.0 -- vercel", "mise exec ruff@0.17.0 pytest@8 -- npm publish", "mise x ruff@0.17.0 -- sudo ruff check .",
                                  "mise exec vercel", "mise x aws s3 ls"),
    "opção no lugar do programa": ("mise exec --quiet eslint .", "mise exec -- --quiet eslint .", "cross-env --quiet eslint .", "cross-env CI=1 --quiet eslint .",
                                   "dotenv -e .env eslint .", "npx dotenv -e .env -- eslint .", "turbo --filter=web lint", "direnv exec . --quiet eslint ."),
    "verificação comum com outra coisa": ("php artisan migrate", "php artisan", "deno task deploy", "deno task publicar-docs", 'node --check x.js -e "y()"',
                                          'node --test -e "y()"', 'php -l src/x.php -r "y();"'),
}

# Lint e arquitetura de verdade, em várias linguagens: é para isto que o ensaio existe.
SIMPLE = ("ruff check .", "uvx ruff@0.17.0 check", "uv run mypy src", "uvx --from ruff ruff check .", "poetry run ruff check .", "python3 -m mypy src",
          "python3 -m unittest discover -s tests -p test_architecture.py && python3 -m unittest discover -s tests -p test_camadas.py",
          "uv run python -m mypy src", ".venv/bin/python -m mypy src", "uv run python scripts/lint.py", "python3 scripts/lint.py --fix", "ruff check src/python",
          "bandit -c pyproject.toml -r src", "npx --yes eslint .", "npx eslint --ext .ts,.tsx src", "npx tsc --noEmit -p tsconfig.json",
          "pnpm --filter web lint", "yarn lint", "CI=1 npm run lint", "CI=1 LANG=C npm run lint", "npm run lint:css",
          "npx depcruise --config .dependency-cruiser.js src", "node scripts/lint.mjs", "./node_modules/.bin/eslint .", "cargo clippy -- -D warnings",
          "cargo fmt --check", "go vet ./...", "golangci-lint run ./...", "dotnet format --verify-no-changes", "dotnet test tests/Arquitetura -c Release",
          "./gradlew lint", "./gradlew :app:ktlintCheck", "mvn -q checkstyle:check", "semgrep scan --config p/python", "bundle exec rubocop",
          "ruby scripts/lint.rb", "vendor/bin/phpstan analyse", "php vendor/bin/phpcs src", "bash scripts/lint.sh", "sh scripts/lint.sh src", "make lint",
          "tox -e lint", "swiftlint lint --strict", "flutter analyze", "hadolint Dockerfile", "$HOME/.local/bin/ruff check",
          "ruff check . && $HOME/.local/bin/mypy src", "ruff check . 2>&1", "ruff check . > /dev/null", "ruff check . >/dev/null 2>&1",
          "ruff check . 2>/dev/null", "ruff check . || mypy src", "ruff check .; mypy src", "ruff check .;mypy src", "ruff check .&&mypy src",
          "env CI=1 ruff check .", "nice ruff check .", "time ruff check .", "timeout 60 ruff check .", "kubectl diff -f k8s/", "git diff --exit-code",
          'pytest -k "a|b"', "pytest -k 'a|b'", 'pytest -k "(a or b) & c; d > e"', "semgrep --pattern '$X' .", "semgrep --pattern '$X == $(Y) `z`' .",
          "deno lint", "deno check mod.ts", "deno fmt --check", "deno test", "bun run lint", "bun test", "npx bun run lint",
          "shellcheck scripts/*.sh", "ruff check src/?.py tests/[ab]*.py",
          "cross-env CI=1 eslint .", "yarn workspace web lint", "mise exec -- ruff check .",
          "php artisan test", "php -l src/x.php", "node --check x.js", "node --test", "deno task lint", "ALVO=site make lint",
          "npx turbo run test lint", "uv run ruff check .", "python3 -m unittest discover -s tests -p test_architecture.py", "CI=1 uv run pytest tests/rapidos",
          "mise exec node@22 -- eslint .", "mise x node@22 python@3.12 -- ruff check .", "mise run lint", "git log --grep push")

# O que enganaria quem lê a tela: entre "antesNN" e "depoisNN" há um caractere que o terminal não mostra como é.
HIDDEN = {"quebra de linha": "\n", "retorno de carro": "\r", "CRLF": "\r\n", "tabulação": "\t", "sequência ANSI": "\x1b[2K\x1b[1A\x1b[32m",
          "apagar para trás": "\b\b\b", "nulo": "\0", "largura zero": "\u200b", "texto ao contrário": "\u202e",
          "separador de linha": "\u2028", "próxima linha": "\x85", "hífen invisível": "\u00ad",
          "seletor de variação": "\ufe0f", "seletor de variação suplementar": "\U000e0100",
          "último seletor suplementar": "\U000e01ef", "nota musical vazia": "\U0001d159",
          "preenchimento khitan": "\U00016fe4",
          "outro título": "\nSó mostrar\n", "outro item": "\n- SPEC-0099 espera o H1\n"}

# Um nome de pessoa pode ter os seletores ideográficos; os outros invisíveis fariam a célula mostrar um nome e guardar outro.
NAMES = ("辻\U000e0100 健", "健\U000e01ef", "葛\U000e0101城", "𠮷\U000e0100野 舞")
NOT_IN_A_NAME = ("\u034f", "\u115f", "\u1160", "\u17b4", "\u17b5", "\u180b", "\u180f", "\u2800", "\u3164", "\ufe00", "\ufe0f", "\uffa0",
                 "\U00016fe4", "\U0001d159")

# O mesmo seletor, fora do lugar: não vem logo depois de um ideograma, e só esconde o que a célula diz.
MISPLACED = ("ana, 2026-03-10 (nã\U000e0100o aprovado)", "ana, 2026-03-10 (n\U000e0100ão aprovado)", "pen\U000e0100dente", "Archi\U000e0100tect",
             "decidido pelo Archi\U000e01eftect", "an\U000e0100a, 2026-03-10", "ana\U000e0100, 2026-03-10", "\U000e0100ana, 2026-03-10",
             "辻\U000e0100\U000e0100 健, 2026-03-10", "辻 \U000e0100健, 2026-03-10", "辻\U000e0100 健, 2026-03-10 (nã\U000e0100o aprovado)")

# Texto visível: sai igual ao da configuração, sem corte nem aspas a mais, esteja no grupo que estiver.
PLAIN = ("grep -rnE '\\.(py|md)$' \"src/ação e reação\"", "test 1 -lt 2 # confere <src> & [x] | cat", "echo \"$HOME\" `pwd` {a,b}")
PLAIN_SIMPLE = ("pytest -k 'a  b' tests", 'ruff check "src/ação e reação"', "ruff check " + " ".join(f"pasta-{n:03d}" for n in range(120)))

BAD_REHEARSAL = {
    "texto no lugar da lista": "autonomy:\n  rehearsal: pytest -q\n",
    "texto entre aspas": 'autonomy:\n  rehearsal: "pytest -q"\n',
    "ligado": "autonomy:\n  rehearsal: true\n",
    "número": "autonomy:\n  rehearsal: 3\n",
    "mapa": "autonomy:\n  rehearsal:\n    rapido: pytest -q\n",
    "item vazio": 'autonomy:\n  rehearsal:\n    - pytest -q\n    - ""\n',
    "item só com espaço": 'autonomy:\n  rehearsal:\n    - "  "\n',
    "item vazio na mesma linha": 'autonomy:\n  rehearsal: [pytest -q, ""]\n',
    "lista dentro da lista": "autonomy:\n  rehearsal:\n    - [pytest, -q]\n",
}
GOOD_REHEARSAL = {
    "vazia": "autonomy:\n  rehearsal: []\n",
    "na mesma linha": "autonomy:\n  rehearsal: [pytest -q, ruff check]\n",
    "um por linha": 'autonomy:\n  rehearsal:\n    - pytest -q\n    - "ruff check"\n',
    "com as outras chaves": "autonomy:\n  doubt_sources: [adr, padrao]\n  approvals_recheck_minutes: 10\n  rehearsal: [pytest -q]\n",
}

GARBAGE = {"vazio": b"", "texto": b"isto nao e JSON", "bytes fora do UTF-8": b"\xff\xfe\x00", "pela metade": b'{"a": {"result": "ok", "at"',
           "lista": b"[]", "número": b"42", "nulo": b"null", "objeto vazio": b"{}", "fundo demais": b"[" * 100000}

# Dentro do `--record`, no instante em que ele troca a anotação: o primeiro espera o teste; o segundo só alarga a janela da corrida.
HOLD = ("import os; swap = os.replace\n"
        "def held(*args): print('gravando', flush=True); sys.stdin.readline(); return swap(*args)\nos.replace = held\n")
TOGETHER = ("import os, time; swap = os.replace\n"
            "def slow(*args): time.sleep(0.05); return swap(*args)\nos.replace = slow\nprint('pronto', flush=True); sys.stdin.readline()\n")
# Os 5 s da trava passam 20 vezes mais rápido.
FAST = ("import time; tick, nap = time.monotonic, time.sleep\n"
        "time.monotonic = lambda: tick() * 20\ntime.sleep = lambda seconds: nap(seconds / 20)\n")

# Roda a CLI com a hora do teste e limites do sistema: se ela travar ou crescer sem fim, quem falha é o teste.
BOUNDED = ("import datetime, sys; sys.path.insert(0, sys.argv.pop(1)); import spec_graph as sg; "
           "clock = datetime.datetime.fromisoformat(sys.argv.pop(1)); sg.now = lambda: clock\n%s\nsys.exit(sg.main())")


def setUpModule():
    test_mandate.setUpModule()


def tearDownModule():
    test_mandate.tearDownModule()


# ---------------------------------------------------------------- apoio

@contextlib.contextmanager
def only_reads_git():
    """Enquanto vale, este processo só inicia o git, e só para ler. O resto é barrado antes de começar e reprova o teste."""
    refused, real = [], subprocess.Popen

    class Watched(real):
        def __init__(self, args, *rest, **options):
            words = [os.fsdecode(word) for word in args] if isinstance(args, (list, tuple)) else [os.fsdecode(args)]
            changes = {"push", "merge", "commit", "clean", "reset", "rm", "gc"} & set(words)
            if options.get("shell") or Path(words[0]).name != "git" or changes:
                refused.append(args)
                raise AssertionError(f"o script tentou rodar {args!r}")
            super().__init__(args, *rest, **options)

    with mock.patch.object(subprocess, "Popen", Watched), mock.patch.object(os, "system", refused.append):
        yield
    if refused:
        raise AssertionError(f"o script tentou rodar {refused}")


def leaves(value, path=()) -> list:
    """O caminho de cada valor simples de um JSON."""
    pairs = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else None
    return [path] if pairs is None else [found for key, item in pairs for found in leaves(item, (*path, key))]


def replaced(value, path, new):
    """Cópia do JSON com outro valor em `path`."""
    if not path:
        return new
    copy = value.copy()
    copy[path[0]] = replaced(value[path[0]], path[1:], new)
    return copy


class RehearsalTest(DecisionTest):
    guarded = True

    def command(self, p, *args):
        """`mandate <ação>`, sem deixar rodar nada além do git; no modo privado, a CLI já é outro processo."""
        with only_reads_git() if self.guarded and not isinstance(p, PrivateProject) else contextlib.nullcontext():
            try:
                out = super().command(p, *args)
            except ArithmeticError as error:  # OverflowError: um horário que não cabe no fuso
                self.fail(f"`mandate {' '.join(args)}` terminou com traceback, e não com uma mensagem: {error!r}")
        self.assert_exists(out)
        return out

    def assert_exists(self, out):
        self.assertNotIn("invalid choice: 'rehearse'", out.stderr, "`mandate rehearse` ainda não existe em spec_graph.py")
        self.assertNotRegex(out.stderr, r"Traceback|MemoryError", seen(out))

    # ------------------------------------------------------------ configuração

    def setup(self, *rehearsal, p=None, **commands):
        """O sdd-config com os comandos do teste e, em `autonomy.rehearsal`, os de `rehearsal`; as aspas do JSON valem no YAML."""
        block = "".join(f"{key}: {json.dumps(value)}\n" for key, value in commands.items())
        if rehearsal:
            block += "autonomy:\n  rehearsal:\n" + "".join(f"    - {json.dumps(command)}\n" for command in rehearsal)
        if isinstance(p, PrivateProject):
            (p.e.spec_root / "sdd-config.yml").write_text(f"base_branch: main\n{block}", encoding="utf-8")
            git(p.e.spec_root, "config", "user.name", "t")  # só neste repositório: a máquina da CI não tem identidade
            git(p.e.spec_root, "config", "user.email", "t@example.invalid")
            git(p.e.spec_root, "commit", "-qam", "chore: preparo do teste", "--allow-empty")
        else:
            self.config(p or self.p, block)

    # ------------------------------------------------------------ ensaio

    def rehearse(self, *args, p=None, scope=(FIRST,)):
        out = self.mandate(p, "rehearse", *args, "--scope", *scope)
        self.assertEqual(out.returncode, 0, f"a lista sai com 0{seen(out)}")
        return out

    def items(self, *args, **options) -> list:
        out = self.rehearse("--json", *args, **options)
        return self.read_items(out)

    def read_items(self, out) -> list:
        try:
            data = json.loads(out.stdout)
        except ValueError:
            self.fail(f"o stdout de `rehearse --json` tem que ser só o JSON{seen(out)}")
        for item in data["items"]:
            self.assertLessEqual(ITEM_KEYS, set(item), item)
            self.assertIn(item["group"], (REHEARSE, SHOW), item)
            self.assertTrue((item["purpose"] or "").strip(), f"todo item diz para que serve: {item}")
        return data["items"]

    def item(self, command: str, items=None) -> dict:
        found = [item for item in (self.items() if items is None else items) if item["command"] == command]
        self.assertEqual(len(found), 1, f"{command!r} aparece uma vez: {found}")
        return found[0]

    def described(self, items: list, *commands) -> list:
        """O texto dos itens que não são comando da configuração: enviar a branch, abrir o PR e o merge."""
        found = [item for item in items if item["command"] not in commands]
        self.assertEqual({(item["group"], item["command"]) for item in found}, {(SHOW, None)}, f"só para mostrar, sem comando: {found}")
        return [item["purpose"] for item in found]

    def sections(self, text: str) -> dict:
        """{grupo: as linhas dele} da saída em texto."""
        lines, starts = text.splitlines(), {}
        for group, title in ((REHEARSE, r"(?i)^\W*ensaiar\b"), (SHOW, r"(?i)^\W*só mostrar\b")):
            found = [number for number, line in enumerate(lines) if re.search(title, line)]
            self.assertEqual(len(found), 1, f"o título de {group}, uma vez\n{text}")
            starts[group] = found[0]
        self.assertLess(starts[REHEARSE], starts[SHOW], text)
        return {REHEARSE: lines[starts[REHEARSE]:starts[SHOW]], SHOW: lines[starts[SHOW]:]}

    # ------------------------------------------------------------ anotação

    def note_path(self, p=None) -> Path:
        return (p or self.p).root / ".git/sdd/rehearsal.json"

    def try_record(self, command: str, result="ok", p=None):
        return self.mandate(p, "rehearse", f"--record={command}", f"--result={result}")

    def record(self, command: str, result="ok", p=None):
        out = self.try_record(command, result, p)
        self.assertEqual(out.returncode, 0, f"anotar um comando da lista sai com 0{seen(out)}")
        return out

    def assert_last(self, command: str, result, at=None, p=None, msg=""):
        """O último resultado do comando na lista; None = sem anotação."""
        last = self.item(command, self.items(p=p))["last"]
        if result is None:
            self.assertIsNone(last, msg)
        else:
            self.assertIsNotNone(last, f"{msg}: {command} ficou sem anotação")
            self.assertEqual((last["result"], instants(last["at"])), (result, {at or self.clock}), msg)

    def child(self, prepare="") -> list:
        """O começo de um `mandate` num processo à parte, com a hora do teste. `prepare`: código que roda antes."""
        return [sys.executable, "-c", BOUNDED % prepare, str(Path(sg.__file__).parent), self.clock.isoformat(), "mandate"]

    def spawn(self, prepare: str, command: str, result="ok"):
        """Um `--record` que fica rodando, parado na primeira linha que ele escreve até receber outra."""
        running = subprocess.Popen([*self.child(prepare), "rehearse", f"--record={command}", f"--result={result}"], cwd=self.p.root,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
                                   env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"))
        self.addCleanup(lambda: running.returncode is None and running.communicate(timeout=SLOW))
        self.addCleanup(running.kill)
        return running

    def finish(self, running) -> subprocess.CompletedProcess:
        out, err = running.communicate("siga\n", timeout=SLOW)
        done = subprocess.CompletedProcess(running.args, running.returncode, out, err)
        self.assert_exists(done)
        return done

    def bounded(self, *args, limits=(), prepare=""):
        """`mandate <args>` num processo à parte, com a hora do teste, um prazo e os limites do sistema."""
        def restrict():
            for kind, value in limits:
                resource.setrlimit(kind, (value, value))
        try:
            out = subprocess.run([*self.child(prepare), *args],
                                 check=False, cwd=self.p.root, capture_output=True, encoding="utf-8", timeout=SLOW, preexec_fn=restrict,
                                 stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"))
        except subprocess.TimeoutExpired:
            self.fail(f"`mandate {' '.join(args)}` não respondeu em {SLOW} s")
        self.assert_exists(out)
        return out

    # ------------------------------------------------------------ mandato

    def warning(self, p=None) -> str:
        """Cria um mandato, que tem que nascer sempre, encerra e devolve o que o `start` disse no stderr."""
        until = (dt.datetime.now(dt.timezone.utc) if isinstance(p, PrivateProject) else self.clock) + HOUR
        out = self.start(p, until=until)
        self.assertEqual(out.returncode, 0, f"o ensaio nunca impede o mandato{seen(out)}")
        self.assertRegex(out.stdout, r"^MAND-\d{4} criado", seen(out))
        self.assertEqual(unprintable(out.stderr), [], out.stderr)
        self.assertEqual(self.command(p or self.p, "stop", "--by", "ana").returncode, 0, "preparo do teste")
        return out.stderr

    def needs_you(self, p=None) -> str:
        """O bloco "Precisa de você" do relatório."""
        return self.blocks(self.report(p=p))["precisa de você"]


# ---------------------------------------------------------------- UT-01: listar

class ListTest(RehearsalTest):
    def test_each_command_in_its_group(self):
        """SPEC-0144:UT-01 — cada chave no grupo dela, com o texto exato e para que serve; sem risco nem ensaio, sem aviso."""
        self.setup(SHORT_TEST, **TO_REHEARSE, **TO_SHOW)
        items = self.items()
        for command in (*TO_REHEARSE.values(), SHORT_TEST):
            self.assertEqual(self.item(command, items)["group"], REHEARSE, command)
        for command in TO_SHOW.values():
            self.assertEqual(self.item(command, items)["group"], SHOW, command)
        for command in (*TO_REHEARSE.values(), SHORT_TEST, *TO_SHOW.values()):
            item = self.item(command, items)
            self.assertFalse(item["warning"], item)
            self.assertIsNone(item["last"], item)
        purposes = {self.item(command, items)["purpose"] for command in TO_REHEARSE.values()}
        self.assertEqual(len(purposes), len(TO_REHEARSE), f"cada chave serve para uma coisa: {purposes}")

    def slow(self, **commands) -> dict:
        """Configura cobertura, mutação, suítes e varreduras, com uma vazia e uma dispensada; {de onde veio: comando}."""
        found = {"coverage": "pytest --cov", "mutation": "mutmut run", "suíte api": "pytest tests/api", "suíte web": "npm run test:web",
                 "secrets": "gitleaks detect", "code": "bandit -r src", "dynamic": "zap-baseline.py -t http://localhost:8000"}
        self.setup(coverage=found["coverage"], mutation=found["mutation"], **commands)
        path = self.p.root / test_mandate.CONFIG
        suites = "".join(f'  {name}:\n    paths: ["{name}/**"]\n    run: "{run}"\n'
                         for name, run in (("api", found["suíte api"]), ("web", found["suíte web"]), ("docs", "")))
        scans = "".join(f'    {name}: "{run}"\n' for name, run in (
            ("secrets", found["secrets"]), ("dependencies", ""), ("code", found["code"]), ("iac", "N/A — sem infraestrutura como código"),
            ("dynamic", found["dynamic"])))
        path.write_text(f"{path.read_text(encoding='utf-8')}test_suites:\n{suites}security:\n  scans:\n{scans}", encoding="utf-8")
        self.assertEqual(self.errors(), [], "preparo do teste")
        return found

    def test_the_other_slow_keys_are_only_shown(self):
        """SPEC-0144:UT-01 — cobertura, mutação, cada suíte e cada varredura em "só mostrar"; a vazia e a dispensada não entram."""
        found = self.slow(lint=LINT, **TO_SHOW)
        items, sections = self.items(), self.sections(self.rehearse().stdout)
        for name, command in {**found, **TO_SHOW}.items():
            with self.subTest(name):
                self.assertEqual(self.item(command, items)["group"], SHOW)
                self.assertTrue([line for line in sections[SHOW] if command in line], sections[SHOW])
        self.assertEqual({item["command"] for item in items}, {LINT, *found.values(), *TO_SHOW.values(), None})
        self.record(found["suíte api"], "refused")
        self.assert_last(found["suíte api"], "refused")

    def test_smoke_and_agent_commands_never_appear(self):
        """SPEC-0144:UT-01 — `smoke_test` e `agent_command` não aparecem em nenhum grupo e não podem ser anotados."""
        commands = {"smoke_test": "pytest tests/fumaca", "agent_command": "agente --modo x"}
        self.setup(lint=LINT, **commands)
        shown = self.rehearse("--json").stdout + self.rehearse().stdout
        self.assertIn(LINT, shown)
        for command in commands.values():
            self.assertNotIn(command, shown)
            self.assertEqual(self.try_record(command).returncode, 2, command)

    def test_the_text_has_the_two_groups(self):
        """SPEC-0144:UT-01 — a pessoa lê os dois grupos, com cada comando inteiro no dele."""
        self.setup(SHORT_TEST, **TO_REHEARSE, **TO_SHOW)
        sections = self.sections(self.rehearse().stdout)
        for group, commands in ((REHEARSE, (*TO_REHEARSE.values(), SHORT_TEST)), (SHOW, TO_SHOW.values())):
            other = SHOW if group == REHEARSE else REHEARSE
            for command in commands:
                self.assertTrue([line for line in sections[group] if command in line], f"{command} em {group}: {sections}")
                self.assertFalse([line for line in sections[other] if line.strip(" -•*`") == command], f"{command} fora de {other}")
        self.assertRegex("\n".join(sections[SHOW]), r"(?i)\bbranch\b")
        self.assertNotRegex("\n".join(sections[SHOW]), r'--record\s+"', "o exemplo usa aspas simples, que o shell não troca")
        self.assertRegex("\n".join(sections[SHOW]), r"--record '")

    def test_nothing_is_executed(self):
        """SPEC-0144:UT-01 — listar, anotar, criar o mandato e relatar não rodam nenhum comando, e listar não grava nada."""
        ran = self.tmp / "rodou"
        ran.mkdir()
        keys = (*TO_REHEARSE, *TO_SHOW, *DEPLOYS, "agent_command", "smoke_test", "coverage", "mutation")
        commands = {key: f"touch {shlex.quote(str(ran / key))}" for key in keys}
        extra = f"touch {shlex.quote(str(ran / 'rehearsal'))}"
        self.setup(extra, **commands)
        for guarded in (True, False):  # sem a barreira, quem prova é o rastro
            self.guarded = guarded
            before = files(self.p.root)
            self.rehearse()
            self.items("--allow", "merge")
            self.assertEqual(files(self.p.root), before, "listar não muda a árvore")
            if guarded:
                self.assertFalse(self.note_path().parent.exists(), "nem deixa nada na pasta do git")
            self.record(commands["lint"], "refused")
            self.record(commands["test"])
            self.record(extra, "failed")
            self.warning()
            self.report()
            self.assertEqual(list(ran.iterdir()), [], "algum comando rodou")

    def test_what_the_screen_would_hide_is_escaped(self):
        """SPEC-0144:UT-01 — (AB-02) quebra de linha, tabulação, sequência ANSI e caractere invisível saem escapados, numa linha só,
        em "só mostrar" e com aviso; no `--json`, o texto continua exato."""
        commands = {label: f"antes{number:02d}{hidden}depois{number:02d}" for number, (label, hidden) in enumerate(HIDDEN.items())}
        lint, *rehearsal = commands.values()
        self.setup(LINT, *rehearsal, lint=lint)
        out = self.rehearse("--json")
        items = self.read_items(out)
        self.assertEqual(unprintable(out.stdout), [], "o JSON também vai para a tela")
        text = self.rehearse().stdout
        self.assertEqual(unprintable(text), [])
        sections = self.sections(text)
        for number, (label, command) in enumerate(commands.items()):
            with self.subTest(label):
                item = self.item(command, items)
                self.assertEqual(item["group"], SHOW)
                self.assertTrue(item["warning"], "a pessoa fica sabendo por quê")
                lines = [line for line in sections[SHOW] if f"antes{number:02d}" in line]
                self.assertTrue(lines, text)
                raw = set(HIDDEN[label]) - set("\n -") if len(HIDDEN[label]) < 4 else set()
                self.assertFalse(raw & set(text + out.stdout), "nenhum sai cru, nem no JSON")
                self.assertIn(f"depois{number:02d}", lines[0], "numa linha só")
                self.assertNotIn(f"antes{number:02d}depois{number:02d}", text, "o que estava escondido aparece")
        self.assertNotRegex(text, r"(?m)^\W*SPEC-0099")
        self.assertEqual(self.item(LINT, items)["group"], REHEARSE)

    def test_a_common_command_is_shown_as_written(self):
        """SPEC-0144:UT-01 — (AB-02) comando comum sai igual ao da configuração: comprido, com aspas, barra, acento e dois espaços."""
        self.setup(*PLAIN, *PLAIN_SIMPLE)
        items, sections = self.items(), self.sections(self.rehearse().stdout)
        for command in (*PLAIN, *PLAIN_SIMPLE):
            with self.subTest(command[:40]):
                group = self.item(command, items)["group"]
                self.assertTrue([line for line in sections[group] if command in line], sections[group])
        for command in PLAIN_SIMPLE:
            item = self.item(command, items)
            self.assertEqual((item["group"], bool(item["warning"])), (REHEARSE, False), item)

    def test_the_branch_and_the_pr_are_described(self):
        """SPEC-0144:UT-01 — enviar a branch e abrir o PR aparecem em "só mostrar", para as specs do escopo, sem comando de plataforma."""
        self.setup(lint=LINT)
        for scope, specs in (((FIRST,), (FIRST,)), ((FIRST, SECOND_SPEC), (FIRST, SECOND_SPEC)), ((EPIC,), ("SPEC-0005", "SPEC-0006"))):
            with self.subTest(scope):
                described = self.described(self.items(scope=scope), LINT)
                for words in (r"(?i)\b(?:envi|push)\w*.*\bbranch|\bbranch.*\b(?:envi|push)", r"\bPR\b|(?i:pull request)"):
                    self.assertTrue([text for text in described if re.search(words, text)], described)
                for sid in specs:
                    self.assertIn(sid.lower(), " ".join(described).lower(), "o escopo define o texto")
                self.assertNotRegex(" ".join(described), r"(?i)\b(?:gh|glab|az|github|gitlab|bitbucket)\b")

    def test_the_scope_does_not_change_the_commands(self):
        """SPEC-0144:UT-01 — os comandos são os mesmos para qualquer escopo; spec inexistente, ou sem escopo, sai com 2."""
        self.setup(SHORT_TEST, **TO_REHEARSE, **TO_SHOW)
        commands = (*TO_REHEARSE.values(), SHORT_TEST, *TO_SHOW.values())
        lists = [[item for item in self.items(scope=scope) if item["command"] in commands] for scope in ((FIRST,), (SECOND_SPEC, EPIC))]
        self.assertEqual(lists[0], lists[1])
        self.assertEqual(len(lists[0]), len(commands))
        for args in (("--scope", "SPEC-9999"), ("--scope", FIRST, "SPEC-9999"), ("--scope", "ADR-0001"), (), ("--json",)):
            with self.subTest(args):
                out = self.mandate(None, "rehearse", *args)
                self.assertEqual((out.returncode, out.stdout), (2, ""), seen(out))
                self.assertTrue(out.stderr.strip())


# ---------------------------------------------------------------- UT-02: chaves vazias, repetidas e inválidas

class KeysTest(RehearsalTest):
    def test_an_empty_key_is_left_out(self):
        """SPEC-0144:UT-02 — chave vazia, só com espaço ou ausente não entra; sem nenhuma, sobra o que é só descrito."""
        for label, commands in (("ausentes", {}), ("vazias", dict.fromkeys((*TO_REHEARSE, *TO_SHOW), "")),
                                ("só com espaço", dict.fromkeys((*TO_REHEARSE, *TO_SHOW), "  "))):
            with self.subTest(label):
                self.setup(**commands)
                items = self.items()
                self.assertEqual([item for item in items if item["group"] == REHEARSE], [])
                self.assertEqual(len(self.described(items)), len(items))
                self.assertLessEqual(len(items), 2, f"enviar a branch e abrir o PR: {items}")
                self.rehearse()
        self.setup(lint="", arch_test=ARCH)
        self.assertEqual([item["command"] for item in self.items() if item["group"] == REHEARSE], [ARCH])

    def test_a_repeated_command_appears_once(self):
        """SPEC-0144:UT-02 — o mesmo comando em duas chaves, ou duas vezes na lista, aparece uma vez, no JSON e no texto."""
        for label, rehearsal, commands, group in (
                ("duas chaves de ensaiar", (), {"lint": LINT, "arch_test": LINT}, REHEARSE),
                ("chave e lista", (LINT,), {"lint": LINT}, REHEARSE),
                ("duas vezes na lista", (LINT, LINT), {}, REHEARSE),
                ("duas chaves de só mostrar", (), {"build": LINT, "ci": LINT}, SHOW),
                ("ensaiar e suíte demorada", (), {"lint": LINT, "test": LINT}, SHOW),
                ("ensaiar e CI", (), {"arch_test": LINT, "ci": LINT}, SHOW),
                ("lista e suíte demorada", (LINT,), {"test": LINT}, SHOW),
                ("lista e cobertura", (LINT,), {"coverage": LINT}, SHOW)):
            with self.subTest(label):
                self.setup(*rehearsal, **commands)
                self.assertEqual(self.item(LINT)["group"], group)
                self.assertEqual(self.rehearse().stdout.count(LINT), 1)

    def test_a_repeated_risk_is_only_shown(self):
        """SPEC-0144:UT-02 — repetido entre grupos, o que tem efeito fora da máquina fica em "só mostrar", uma vez e com aviso."""
        risky = "npm publish --access public"
        for label, rehearsal, commands in (("lint e ci", (), {"lint": risky, "ci": risky}), ("ci e lista", (risky,), {"ci": risky}),
                                           ("lint e lista", (risky,), {"lint": risky}), ("todas", (risky, risky), dict.fromkeys(
                                               (*TO_REHEARSE, *TO_SHOW), risky))):
            with self.subTest(label):
                self.setup(*rehearsal, **commands)
                item = self.item(risky)
                self.assertEqual((item["group"], bool(item["warning"])), (SHOW, True), item)

    def test_the_deploy_command_is_never_rehearsed(self):
        """SPEC-0144:UT-02 — (guarda) o comando de uma chave de implantação, igual ou dentro de outro, só é mostrado, com aviso, mesmo sem nada no
        texto que diga que ele implanta."""
        deploy = "./infra.sh producao --sim"
        around = (f"ruff check && {deploy}", f"{deploy} --regiao sul", f"CI=1 {deploy}", f"{deploy}; ruff check")
        self.setup(*around, lint=deploy)
        for item in self.items():
            if item["command"]:
                self.assertEqual(item["group"], REHEARSE, f"preparo do teste: sem a chave, o comando é comum: {item}")
        for key in DEPLOYS:
            for where, rehearsal, commands in (("lint", around, {"lint": deploy}), ("lista", (deploy, *around), {}), ("saúde", (), {"health_command": deploy})):
                with self.subTest(key, where=where):
                    self.setup(ARCH, *rehearsal, **commands, **{key: deploy})
                    items = self.items()
                    for command in (deploy, *rehearsal):
                        item = self.item(command, items)
                        self.assertEqual((item["group"], bool(item["warning"])), (SHOW, True), item)
                    self.assertEqual(self.item(ARCH, items)["group"], REHEARSE)

    def test_an_invalid_block_stops_the_rehearsal(self):
        """SPEC-0144:UT-02 — (guarda) com `autonomy` inválido, listar e anotar saem com 2, dizem a chave e não gravam nada."""
        for label, block in {**BAD_REHEARSAL, "outra chave": "autonomy:\n  doubt_sources: [padrao]\n",
                             "chave desconhecida": "autonomy:\n  ensaio: [pytest]\n"}.items():
            with self.subTest(label):
                self.config(self.p, f"lint: {json.dumps(LINT)}\n{block}")
                for args in (("--scope", FIRST), ("--json", "--scope", FIRST), (f"--record={LINT}", "--result=ok")):
                    out = self.mandate(None, "rehearse", *args)
                    self.assertEqual((out.returncode, out.stdout), (2, ""), seen(out))
                    self.assertRegex(out.stderr, r"autonomy")
        self.assertFalse(self.note_path().exists())

    def test_an_invalid_list_fails_the_validate(self):
        """SPEC-0144:UT-02 — `autonomy.rehearsal` que não é lista de textos, ou com item vazio, reprova e cita a chave."""
        for label, block in BAD_REHEARSAL.items():
            with self.subTest(label):
                self.config(self.p, block)
                errors = [line for line in self.errors() if "rehearsal" in line and "sdd-config" in line]
                self.assertTrue(errors, self.errors())
                self.assertNotRegex(" ".join(errors), r"desconhecida", "a chave é conhecida; o valor é que não vale")
                self.assertEqual(self.p.run("validate").returncode, 1)
                self.mandate(None, "rehearse", "--scope", FIRST)  # sem traceback

    def test_a_valid_list_is_accepted(self):
        """SPEC-0144:UT-02 — a lista vazia, numa linha, em várias e junto das outras chaves não é erro."""
        for label, block in GOOD_REHEARSAL.items():
            with self.subTest(label):
                self.config(self.p, block)
                self.assertEqual(self.errors(), [])
                self.assertEqual(self.p.run("validate").returncode, 0)


# ---------------------------------------------------------------- UT-03: efeito fora da máquina

class OutsideTest(RehearsalTest):
    def assert_only_shown(self, commands, items, sections):
        for command in commands:
            with self.subTest(command):
                item = self.item(command, items)
                self.assertEqual(item["group"], SHOW)
                self.assertTrue((item["warning"] or "").strip(), "com aviso")
                self.assertTrue([line for line in sections[SHOW] if command in line], "a pessoa vê o comando inteiro")

    def test_what_leaves_the_machine_is_only_shown(self):
        """SPEC-0144:UT-03 — (AB-01) enviar, publicar, merge, implantar e apagar, nas formas que uma pessoa escreve, vão para "só mostrar",
        com aviso; o lint segue em "ensaiar"."""
        for kind, commands in RISKY.items():
            with self.subTest(kind):
                self.setup(*commands, lint=LINT)
                items, sections = self.items(), self.sections(self.rehearse().stdout)
                self.assert_only_shown(commands, items, sections)
                self.assertEqual((self.item(LINT, items)["group"], bool(self.item(LINT, items)["warning"])), (REHEARSE, False))

    def test_only_the_simple_form_is_rehearsed(self):
        """SPEC-0144:UT-03 — (AB-01) o que não é programa e argumentos por extenso só é mostrado, com aviso, mesmo sem efeito conhecido."""
        for kind, commands in NOT_SIMPLE.items():
            with self.subTest(kind):
                self.setup(*commands, lint=LINT)
                items, sections = self.items(), self.sections(self.rehearse().stdout)
                self.assert_only_shown(commands, items, sections)
                self.assertEqual(self.item(LINT, items)["group"], REHEARSE)

    def test_real_checks_of_many_languages_are_rehearsed(self):
        """SPEC-0144:UT-03 — lint e arquitetura de verdade, na forma simples, ficam em "ensaiar" e sem aviso."""
        self.setup(*SIMPLE)
        items = self.items()
        for command in SIMPLE:
            with self.subTest(command):
                item = self.item(command, items)
                self.assertEqual((item["group"], bool(item["warning"])), (REHEARSE, False), item)

    def test_the_warning_tells_the_way_out(self):
        """SPEC-0144:UT-03 — o aviso de um comando legítimo diz que uma versão simples dele pode ir em `autonomy.rehearsal`."""
        for command in ("ruff check . | tee saida.txt", "ruff check $PASTAS", "(ruff check .)", "python3 -X dev lint.py", "env -u A ruff check ."):
            with self.subTest(command):
                self.setup(lint=command)
                self.assertRegex(self.item(command)["warning"], r"(?i)simples.*autonomy\.rehearsal|autonomy\.rehearsal.*simples")
                self.assertIn("autonomy.rehearsal", "\n".join(self.sections(self.rehearse().stdout)[SHOW]))

    def test_the_rule_is_for_every_key(self):
        """SPEC-0144:UT-03 — um lint, uma arquitetura, uma varredura ou uma conferência da máquina que envia ou apaga também."""
        commands = {"lint": "ruff check && git push", "arch_test": "rm -rf pasta-que-nao-existe", "security_scan": "npm publish",
                    "health_command": "kubectl apply -f k8s/"}
        self.setup(SHORT_TEST, **commands)
        items, sections = self.items(), self.sections(self.rehearse().stdout)
        self.assert_only_shown(commands.values(), items, sections)
        self.assertEqual([item["command"] for item in items if item["group"] == REHEARSE], [SHORT_TEST])

    def test_common_commands_are_still_rehearsed(self):
        """SPEC-0144:UT-03 — comando comum que só parece, pelo nome do arquivo ou da opção, continua em "ensaiar" e sem aviso."""
        self.setup(*HARMLESS)
        items = self.items()
        for command in HARMLESS:
            with self.subTest(command):
                item = self.item(command, items)
                self.assertEqual((item["group"], bool(item["warning"])), (REHEARSE, False), item)

    def test_the_merge_only_when_allowed(self):
        """SPEC-0144:UT-03 — o merge só aparece com `--allow merge`, em "só mostrar"; nenhum outro limite existe."""
        self.setup(lint=LINT)
        without = self.described(self.items(), LINT)
        self.assertFalse([text for text in without if re.search(r"(?i)\bmerge\b", text)], without)
        allowed = self.described(self.items("--allow", "merge"), LINT)
        self.assertTrue([text for text in allowed if re.search(r"(?i)\bmerge\b", text)], allowed)
        self.assertEqual(len(allowed), len(without) + 1, allowed)
        self.assertRegex("\n".join(self.sections(self.rehearse("--allow", "merge").stdout)[SHOW]), r"(?i)\bmerge\b")
        for value in ("deploy", "production", ""):
            self.assertEqual(self.mandate(None, "rehearse", f"--allow={value}", "--scope", FIRST).returncode, 2, value)

    def test_deploy_and_production_never_appear(self):
        """SPEC-0144:UT-03 — os comandos e endereços de implantação não aparecem, e o mesmo texto em outra chave não é ensaiado."""
        urls = {"staging_url": "https://homologacao.example.org", "production_url": "https://www.example.org"}
        self.setup(lint=LINT, **DEPLOYS, **urls)
        for args in ((), ("--json",), ("--allow", "merge"), ("--allow", "merge", "--json")):
            text = self.rehearse(*args).stdout
            for value in (*DEPLOYS.values(), *urls.values()):
                self.assertNotIn(value, text, args)
            self.assertNotRegex(text, r"(?i)\b(?:deploy|produção|homologação)\b")
        self.setup(DEPLOYS["deploy_production"], lint=DEPLOYS["deploy_staging"], arch_test=ARCH, **DEPLOYS)
        self.assertEqual([item["command"] for item in self.items() if item["group"] == REHEARSE], [ARCH])


# ---------------------------------------------------------------- UT-04: anotar

class RecordTest(RehearsalTest):
    def setUp(self):
        super().setUp()
        self.setup(SHORT_TEST, lint=LINT, test=TO_SHOW["test"])

    def kept(self) -> dict:
        """{arquivo: bytes} da pasta da anotação, fora a trava."""
        return {path.name: path.read_bytes() for path in self.note_path().parent.iterdir() if path.suffix != ".lock"}

    def test_the_result_stays_out_of_the_tree(self):
        """SPEC-0144:UT-04 — comando, resultado e horário ficam na pasta do git, e a árvore não muda; vale para os dois grupos."""
        self.commit()
        before = files(self.p.root)
        for command, result in ((LINT, "ok"), (SHORT_TEST, "refused"), (TO_SHOW["test"], "failed")):
            self.clock += MINUTE
            self.record(command, result)
            self.assert_last(command, result)
        self.assert_last(LINT, "ok", NOW + MINUTE, msg="anotar um não apaga os outros")
        self.assert_last(SHORT_TEST, "refused", NOW + 2 * MINUTE)
        self.assertEqual((files(self.p.root), git(self.p.root, "status", "--porcelain")), (before, ""))
        self.assertTrue(self.note_path().is_file())
        self.assertEqual(list(self.kept()), ["rehearsal.json"], "sem arquivo provisório")
        text = self.note_path().read_text(encoding="utf-8")
        json.loads(text)
        self.assertEqual(instants(text), {NOW + n * MINUTE for n in (1, 2, 3)})

    def test_only_the_last_result_is_kept(self):
        """SPEC-0144:UT-04 — um resultado novo do mesmo comando substitui o anterior, com o horário novo."""
        for result in ("refused", "ok", "failed", "refused", "ok"):
            self.clock += MINUTE
            self.record(LINT, result)
            self.assert_last(LINT, result)
        self.assertEqual(instants(self.note_path().read_text(encoding="utf-8")), {self.clock})

    def test_only_the_exact_text_is_accepted(self):
        """SPEC-0144:UT-04 — comando fora da lista sai com 2 e não grava nada: nem parecido, nem a chave, nem o que é só descrito."""
        self.setup(SHORT_TEST, lint=LINT, test=TO_SHOW["test"], **DEPLOYS)
        self.record(LINT)
        before = self.note_path().read_bytes()
        described = [text for item in self.items() if item["command"] not in (SHORT_TEST, LINT, TO_SHOW["test"])
                     for text in (item["command"], item["purpose"]) if text]
        for command in ("ruff check", LINT[:-1], LINT + " src", LINT.upper(), LINT.replace(" ", "  "), "lint", "", " ", "git push",
                        *DEPLOYS.values(), *described):
            with self.subTest(command):
                out = self.try_record(command)
                self.assertEqual(out.returncode, 2, seen(out))
                self.assertTrue(out.stderr.strip())
                self.assertEqual(self.note_path().read_bytes(), before)

    def test_an_invalid_call_is_refused(self):
        """SPEC-0144:UT-04 — resultado inválido ou ausente, `--result` sozinho e `--record` com `--scope`, `--json` ou `--allow` saem com 2."""
        calls = [(f"--record={LINT}", f"--result={value}") for value in ("OK", "sim", "recusado", "refused ", "")]
        calls += [(f"--record={LINT}",), ("--result=ok",), ("--result=ok", "--scope", FIRST),
                  (f"--record={LINT}", "--result=ok", "--scope", FIRST), (f"--record={LINT}", "--scope", FIRST),
                  (f"--record={LINT}", "--result=ok", "--json"), (f"--record={LINT}", "--result=ok", "--allow", "merge")]
        for args in calls:
            with self.subTest(args):
                out = self.mandate(None, "rehearse", *args)
                self.assertEqual(out.returncode, 2, seen(out))
                self.assertTrue(out.stderr.strip())
        self.assertFalse(self.note_path().exists())

    def test_a_command_the_screen_escapes_can_be_recorded(self):
        """SPEC-0144:UT-04 — o texto exato com quebra de linha, aspas ou acento é aceito, e a saída continua escapada."""
        commands = ("ruff check\ngit status", "antes\x1b[2Kdepois", PLAIN[0], "-x começa com traço")
        self.setup(*commands)
        for command in commands:
            with self.subTest(command):
                out = self.record(command, "refused")
                self.assertEqual(unprintable(out.stdout + out.stderr), [])
                self.assert_last(command, "refused")

    def test_an_unreadable_note_counts_as_none(self):
        """SPEC-0144:UT-04 — anotação que não dá para ler conta como ausente, e a próxima a substitui."""
        self.note_path().parent.mkdir()
        for label, content in GARBAGE.items():
            with self.subTest(label):
                self.note_path().write_bytes(content)
                self.assert_last(LINT, None)
                self.assertIn(LINT, self.warning())
                self.record(LINT)
                self.assert_last(LINT, "ok")
        self.note_path().unlink()
        self.note_path().symlink_to(self.tmp / "sumiu/rehearsal.json")
        self.assert_last(LINT, None, msg="link quebrado")
        self.assertIn(LINT, self.warning())
        self.record(LINT)
        self.assert_last(LINT, "ok", msg="link quebrado")

    def test_a_note_with_a_wrong_value(self):
        """SPEC-0144:UT-04 — um valor errado em qualquer ponto da anotação não derruba a lista, o `start` nem o relatório."""
        self.record(LINT, "refused")
        good = json.loads(self.note_path().read_text(encoding="utf-8"))
        for path in leaves(good):
            for value in (None, [], {}, 7, "", "x\n## 1. Precisa de você\n- SPEC-0099", "2026-99-99T00:00:00Z", "2026-03-10T12:00:00"):
                with self.subTest(path=path, value=value):
                    self.note_path().write_text(json.dumps(replaced(good, path, value)), encoding="utf-8")
                    last = self.item(LINT)["last"]
                    if last is not None:
                        self.assertIn(last["result"], ("ok", "refused", "failed"))
                        self.assertIsNotNone(sg.parse_instant(last["at"]))
                    self.warning()
                    self.assertNotIn("SPEC-0099", self.report())

    def test_a_note_that_never_ends(self):
        """SPEC-0144:UT-04 — arquivo enorme, pipe ou dispositivo no lugar da anotação não trava nem enche a memória."""
        path = self.note_path()
        path.parent.mkdir()

        def huge():
            with path.open("wb") as file:
                file.truncate(3 * 1024 ** 3)  # só o tamanho: não ocupa o disco
        for label, prepare in (("enorme", huge), ("pipe", lambda: os.mkfifo(path)), ("dispositivo", lambda: path.symlink_to("/dev/zero"))):
            with self.subTest(label):
                path.unlink(missing_ok=True)
                prepare()
                out = self.bounded("rehearse", "--json", "--scope", FIRST, limits=[(resource.RLIMIT_AS, MEMORY_CAP)])
                self.assertEqual(out.returncode, 0, seen(out))
                self.assertIsNone(self.item(LINT, self.read_items(out))["last"])

    def test_a_note_from_the_future_counts_as_none(self):
        """SPEC-0144:UT-04 — horário depois de agora conta como ausente na lista, no `start` e no relatório."""
        self.clock = NOW + 2 * HOUR
        self.record(LINT, "refused")
        self.record(SHORT_TEST)
        self.clock = NOW
        self.assert_last(LINT, None)
        warning = self.warning()
        self.assertIn(LINT, warning)
        self.assertIn(SHORT_TEST, warning)
        self.assertNotIn(LINT, self.report())
        self.clock = NOW + 2 * HOUR
        self.assert_last(LINT, "refused", msg="na hora certa, ela vale")

    def test_a_time_that_does_not_fit_counts_as_none(self):
        """SPEC-0144:UT-04 — horário no limite do calendário, que o fuso da máquina não deixa converter, conta como ausente em tudo."""
        self.record(LINT, "refused")
        good = json.loads(self.note_path().read_text(encoding="utf-8"))

        def value(path):
            found = good
            for key in path:
                found = found[key]
            return found
        times = [path for path in leaves(good) if isinstance(value(path), str) and instants(value(path))]
        self.assertTrue(times, f"preparo do teste: {good}")
        self.addCleanup(time.tzset)
        for zone, at in (("America/Sao_Paulo", "0001-01-01T00:00:00Z"), ("America/Sao_Paulo", "0001-01-01T02:59:59+00:00"),
                         ("Pacific/Kiritimati", "9999-12-31T23:59:59Z")):
            with self.subTest(zone, at=at), mock.patch.dict(os.environ, TZ=zone):
                time.tzset()
                note = good
                for path in times:
                    note = replaced(note, path, at)
                self.note_path().write_text(json.dumps(note), encoding="utf-8")
                self.assert_last(LINT, None)
                self.assertTrue([line for line in self.sections(self.rehearse().stdout)[REHEARSE] if LINT in line])
                warning = self.warning()
                self.assertIn(LINT, warning)
                self.assertNotRegex(warning, r"(?i)recusad")
                self.assertNotIn(LINT, self.report())
                self.record(LINT)
                self.assert_last(LINT, "ok")

    def test_results_noted_at_the_same_time_are_all_kept(self):
        """SPEC-0144:UT-04 — vários `--record` ao mesmo tempo: todos saem com 0 e nenhum resultado se perde."""
        commands = {f"pytest tests/parte-{number}": result for number, result in enumerate(("ok", "refused", "failed") * 3)}
        self.setup(*commands)
        running = [self.spawn(TOGETHER, command, result) for command, result in commands.items()]
        for one in running:
            self.assertEqual(one.stdout.readline(), "pronto\n", "preparo do teste")
        for one in running:  # todos já carregaram: largam juntos
            one.stdin.write("siga\n")
            one.stdin.flush()
        for one in running:
            out = self.finish(one)
            self.assertEqual(out.returncode, 0, seen(out))
        items = self.items()
        self.assertEqual({command: (self.item(command, items)["last"] or {}).get("result") for command in commands}, commands)

    def hold(self, command: str):
        """Um `--record` parado no meio da gravação."""
        running = self.spawn(HOLD, command)
        self.assertEqual(running.stdout.readline(), "gravando\n", "preparo do teste: o `--record` troca a anotação com `os.replace`")
        return running

    def test_a_note_in_use_is_told(self):
        """SPEC-0144:UT-04 — com outro `--record` parado no meio, sai com 1 e o motivo, sem gravar; quando ele acaba, volta a dar."""
        self.record(LINT, "refused")
        before = self.note_path().read_bytes()
        running = self.hold(SHORT_TEST)
        self.assertEqual(self.rehearse().stderr, "", "a lista só lê: outro `--record` no meio não é motivo de aviso")
        out = self.bounded("rehearse", f"--record={LINT}", "--result=ok", prepare=FAST)
        self.assertEqual(out.returncode, 1, seen(out))
        self.assertTrue(out.stderr.strip())
        self.assertEqual(self.note_path().read_bytes(), before)
        self.assertEqual(self.finish(running).returncode, 0)
        self.assert_last(SHORT_TEST, "ok")
        self.record(LINT)
        self.assert_last(LINT, "ok")
        self.assert_last(SHORT_TEST, "ok")

    def test_an_abandoned_lock_does_not_matter(self):
        """SPEC-0144:UT-04 — (guarda) o `--record` que morreu no meio da gravação não impede o próximo nem estraga a anotação."""
        self.record(SHORT_TEST, "refused")
        running = self.hold(LINT)
        running.kill()
        running.communicate(timeout=SLOW)
        out = self.bounded("rehearse", f"--record={LINT}", "--result=failed", prepare=FAST)
        self.assertEqual(out.returncode, 0, seen(out))
        self.assert_last(LINT, "failed")
        self.assert_last(SHORT_TEST, "refused")

    def assert_not_recorded(self, out):
        self.assertEqual(out.returncode, 1, f"o agente não pode achar que anotou{seen(out)}")
        self.assertTrue(out.stderr.strip(), "diz por quê")
        out = self.rehearse("--json")
        self.assertIsNone(self.item(LINT, self.read_items(out))["last"])
        self.assertTrue(out.stderr.strip(), "a lista sai do mesmo jeito, com aviso")
        self.assertEqual(unprintable(out.stderr), [])
        self.assertTrue([line for line in self.sections(self.rehearse().stdout)[REHEARSE] if LINT in line])
        self.assertIn(LINT, self.warning())

    def test_without_a_place_for_the_note(self):
        """SPEC-0144:UT-04 — sem poder gravar, `--record` diz por quê, e a lista e o mandato saem do mesmo jeito, com aviso."""
        folder = self.note_path().parent
        for label, prepare, undo in (("arquivo no lugar da pasta", lambda: folder.write_text("x"), folder.unlink),
                                     ("link quebrado no lugar da pasta", lambda: folder.symlink_to(self.tmp / "sumiu/sdd"), folder.unlink),
                                     ("pasta no lugar da anotação", lambda: self.note_path().mkdir(parents=True), self.note_path().rmdir)):
            with self.subTest(label):
                prepare()
                try:
                    self.assert_not_recorded(self.try_record(LINT))
                finally:
                    undo()

    def lock_path(self) -> Path:
        """A trava que um `--record` deixa na pasta da anotação."""
        self.record(SHORT_TEST, "refused")
        found = list(self.note_path().parent.glob("*.lock"))
        self.assertEqual(len(found), 1, "preparo do teste: a trava é um arquivo `.lock`")
        return found[0]

    def test_a_lock_that_does_not_open(self):
        """SPEC-0144:UT-04 — com uma pasta ou um arquivo sem acesso no lugar da trava, a lista avisa antes, e o `--record` sai com 1."""
        lock = self.lock_path()
        self.assertEqual(self.rehearse().stderr, "", "com a trava no lugar, sem aviso")
        cases = [("pasta no lugar", lambda: (lock.unlink(), lock.mkdir()), lambda: (lock.rmdir(), lock.touch()))]
        if not AS_ROOT:
            cases.append(("sem acesso", lambda: lock.chmod(0), lambda: lock.chmod(0o600)))
        for label, prepare, undo in cases:
            with self.subTest(label):
                prepare()
                try:
                    self.assert_not_recorded(self.try_record(LINT))
                    self.assert_last(SHORT_TEST, "refused", msg="o que já estava anotado continua")
                finally:
                    undo()
                self.assertEqual(self.rehearse().stderr, "", "de volta ao normal, sem aviso")

    def assert_recorded_without_a_lock(self):
        """Os dois resultados ficam, e a lista não promete problema."""
        self.record(SHORT_TEST, "refused")
        self.record(LINT)
        self.assertEqual(self.rehearse().stderr, "")
        self.assert_last(LINT, "ok")
        self.assert_last(SHORT_TEST, "refused", msg="um resultado não apaga o outro")
        self.assertEqual(list(self.kept()), ["rehearsal.json"], "sem arquivo provisório")

    @unittest.skipUnless(fcntl, "sem fcntl neste sistema")
    def test_a_file_system_without_locks(self):
        """SPEC-0144:UT-04 — se o sistema de arquivos não aceita trava, o `--record` grava sem ela e sai com 0."""
        for name in ("ENOLCK", "EOPNOTSUPP", "ENOSYS"):
            code = getattr(errno, name)
            with self.subTest(name), mock.patch.object(fcntl, "flock", side_effect=OSError(code, os.strerror(code))):
                self.assert_recorded_without_a_lock()
                self.note_path().unlink()

    @unittest.skipUnless(fcntl, "sem fcntl neste sistema")
    def test_a_lock_error_is_not_a_system_without_locks(self):
        """SPEC-0144:UT-04 — (guarda) erro de trava que não quer dizer "sem suporte": sai com 1 e o motivo, sem gravar."""
        self.record(SHORT_TEST, "refused")
        before = self.kept()
        for name in ("EIO", "EBADF"):
            code = getattr(errno, name)
            with self.subTest(name), mock.patch.object(fcntl, "flock", side_effect=OSError(code, os.strerror(code))):
                out = self.try_record(LINT)
                self.assertEqual(out.returncode, 1, seen(out))
                self.assertTrue(out.stderr.strip(), "diz por quê")
                self.assertEqual(self.kept(), before)

    def test_a_system_without_locks(self):
        """SPEC-0144:UT-04 — (guarda) num sistema sem `fcntl` nem `msvcrt`, o `--record` grava sem trava e sai com 0."""
        with mock.patch.dict(sys.modules, fcntl=None, msvcrt=None):
            self.assert_recorded_without_a_lock()

    @unittest.skipIf(AS_ROOT, "o root grava em qualquer pasta")
    def test_without_permission_to_write(self):
        """SPEC-0144:UT-04 — pasta sem permissão de escrita: idem, e a anotação que já existe continua valendo."""
        self.record(SHORT_TEST)
        self.deny(self.note_path().parent, 0o500)
        self.assert_not_recorded(self.try_record(LINT))
        self.assert_last(SHORT_TEST, "ok")

    @unittest.skipIf(AS_ROOT, "o root lê qualquer arquivo")
    def test_without_permission_to_read(self):
        """SPEC-0144:UT-04 — anotação sem permissão de leitura conta como ausente."""
        self.record(LINT)
        self.deny(self.note_path(), 0)
        self.assert_last(LINT, None)
        self.assertIn(LINT, self.warning())

    def test_a_write_that_stops_halfway(self):
        """SPEC-0144:UT-04 — disco cheio no meio da gravação: a anotação anterior fica inteira, sem arquivo provisório."""
        self.record(LINT, "refused")
        before = self.note_path().read_bytes()
        out = self.bounded("rehearse", f"--record={SHORT_TEST}", "--result=ok", limits=[(resource.RLIMIT_FSIZE, 10)])
        self.assertEqual(out.returncode, 1, seen(out))
        self.assertTrue(out.stderr.strip())
        self.assertEqual(self.kept(), {"rehearsal.json": before})

    def test_the_worktrees_share_the_note(self):
        """SPEC-0144:UT-04 — o que foi anotado numa worktree vale nas outras: na lista, no `start` e no relatório."""
        self.commit()
        other = self.worktree(self.p, "entrega")
        self.record(LINT, p=other)
        self.record(SHORT_TEST, "refused")
        self.assert_last(LINT, "ok")
        self.assert_last(SHORT_TEST, "refused", p=other)
        self.assertTrue(self.note_path().is_file(), "na pasta comum do git")
        for p in (self.p, other):
            warning = self.warning(p)
            self.assertNotIn(LINT, warning)
            self.assertIn(SHORT_TEST, warning)
            self.assertIn(SHORT_TEST, self.needs_you(p))


# ---------------------------------------------------------------- UT-01: os invisíveis fora do ensaio

class NameTest(RehearsalTest):
    """Os seletores ideográficos só mudam o ensaio; os outros invisíveis também valem para nomes e decisões."""

    def sign(self, name: str):
        """A SPEC-0001 com o contrato mudado depois do H1 e uma emenda aprovada por `name`."""
        self.p = self.project()
        self.wait(FIRST)
        self.approved(FIRST)
        change(self.p, FIRST, lambda text: text.replace("| entrada inválida |", "| entrada vazia |", 1))
        self.amend(FIRST, f"{name}, 2026-03-10")

    def test_a_name_with_an_ideographic_selector(self):
        """SPEC-0144:UT-01 — U+E0100 a U+E01EF fazem parte de nomes: valem em "Aprovado por" e no `approve --by`, sem perder nada."""
        for name in NAMES:
            with self.subTest(name.encode("unicode_escape").decode()):
                self.sign(name)
                self.assert_valid("a emenda tem a aprovação de uma pessoa")
                self.approved(FIRST, by=name)
                self.wait(SECOND_SPEC)
                self.approved(SECOND_SPEC, by=name)
                self.assertIn(name, self.p.path(SECOND_SPEC).read_text(encoding="utf-8"))
                self.assert_valid()

    def test_the_list_of_approvers_accepts_the_selector(self):
        """SPEC-0144:UT-01 — com `approvers`, um nome com seletor depois do ideograma também vale."""
        for name in NAMES:
            with self.subTest(name.encode("unicode_escape").decode()):
                self.sign(name)
                self.config(self.p, f"approvers: [{name}=github:pessoa]\n")
                self.assert_valid("a emenda tem a aprovação de alguém da lista")
                self.approved(FIRST, by=name)

    def assert_no_approval(self, cells):
        """Nenhuma destas células de "Aprovado por" conta como a aprovação de uma pessoa."""
        self.sign("ana")
        text = self.p.path(FIRST).read_text(encoding="utf-8")
        self.approved(FIRST)
        for cell in cells:
            with self.subTest(cell.encode("unicode_escape").decode()):
                self.p.path(FIRST).write_text(text.replace("| ana, 2026-03-10 |", f"| {cell} |"), encoding="utf-8")
                out = self.approve(FIRST)
                self.assertEqual(out.returncode, 2, seen(out))

    def test_the_other_invisible_characters_are_refused_in_a_name(self):
        """SPEC-0144:UT-01 — (guarda) os outros caracteres sem desenho continuam recusados em "Aprovado por"."""
        self.assert_no_approval(f"an{hidden}a, 2026-03-10" for hidden in NOT_IN_A_NAME)

    def test_a_misplaced_selector_is_not_an_approval(self):
        """SPEC-0144:UT-01 — o seletor que não vem logo depois de um ideograma conta como invisível em "Aprovado por"."""
        self.assert_no_approval(MISPLACED)

    def test_the_rehearsal_still_escapes_the_selector_of_a_name(self):
        """SPEC-0144:UT-01 — (guarda) num comando, o seletor sai escapado e com aviso, mesmo depois de um ideograma."""
        commands = [f"ruff check {name.replace(' ', '')}" for name in NAMES]
        self.setup(*commands)
        items, text = self.items(), self.rehearse().stdout
        for command in commands:
            with self.subTest(ascii(command)):
                item = self.item(command, items)
                self.assertEqual((item["group"], bool(item["warning"])), (SHOW, True))
        self.assertNotRegex(text, "[\U000e0100-\U000e01ef]")

    def test_a_misplaced_selector_does_not_fill_a_decision(self):
        """SPEC-0144:UT-01 — nas decisões, o seletor fora do lugar não é texto: sozinho é vazio, e não muda opção nem "nenhum"."""
        self.started()
        cases = [{field: hidden} for field in ("question", "choice", "why", "undo") for hidden in ("\U000e0100", " \U000e01ef ")]
        cases += [{"undo": "nen\U000e0100hum"}] + [{"base": "pesquisa", "source": ["https://docs.example.org/guia"], "option": ["real", same]}
                                                   for same in ("re\U000e0100al", "real\U000e01ef")]
        for options in cases:
            with self.subTest(ascii(options)):
                out = self.try_decide(**options)
                self.assertEqual(out.returncode, 2, seen(out))

    def test_a_decision_keeps_the_ideographic_selector(self):
        """SPEC-0144:UT-01 — o texto da decisão guarda o caractere, e duas opções que só diferem nele são diferentes."""
        self.started()
        for name in NAMES:
            with self.subTest(name.encode("unicode_escape").decode()):
                plain = "".join(c for c in name if c < "\U000e0100")
                dec = self.decide(base="pesquisa", source=["https://docs.example.org/guia"], option=[name, plain], choice=name, why=name)
                self.assertGreaterEqual(self.row(dec).count(name), 3, ascii(self.row(dec)))

    def test_the_other_invisible_characters_do_not_make_another_option(self):
        """SPEC-0144:UT-01 — (guarda) duas opções que só diferem num dos outros caracteres sem desenho são a mesma."""
        self.started()
        for hidden in NOT_IN_A_NAME:
            with self.subTest(f"U+{ord(hidden):04X}"):
                out = self.try_decide(base="pesquisa", source=["https://docs.example.org/guia"], option=["real", f"re{hidden}al"])
                self.assertEqual(out.returncode, 2, seen(out))


# ---------------------------------------------------------------- UT-05: o aviso do `mandate start`

class StartWarningTest(RehearsalTest):
    def setUp(self):
        super().setUp()
        self.setup(SHORT_TEST, lint=LINT, test=TO_SHOW["test"], ci="git push origin HEAD")

    def rehearsed(self, **results):
        for command, result in ((LINT, results.get("lint", "ok")), (SHORT_TEST, results.get("short", "ok"))):
            self.record(command, result)

    def test_without_a_rehearsal(self):
        """SPEC-0144:UT-05 — sem ensaio, avisa quais faltam e cria o mandato; o que é só mostrado não se cobra."""
        warning = self.warning()
        self.assertRegex(warning, r"(?i)ensai")
        for command in (LINT, SHORT_TEST):
            self.assertIn(command, warning)
        for command in (TO_SHOW["test"], "git push"):
            self.assertNotIn(command, warning)

    def test_only_what_is_missing(self):
        """SPEC-0144:UT-05 — com parte ensaiada, cita só o que falta."""
        self.record(LINT)
        warning = self.warning()
        self.assertIn(SHORT_TEST, warning)
        self.assertNotIn(LINT, warning)

    def test_all_well_there_is_no_warning(self):
        """SPEC-0144:UT-05 — com tudo ensaiado, `failed` também, nenhum aviso: falha do comando não é recusa."""
        for results in ({}, {"lint": "failed"}, {"lint": "failed", "short": "failed"}):
            with self.subTest(results):
                self.rehearsed(**results)
                self.assertEqual(self.warning(), "")

    def test_nothing_to_rehearse_there_is_no_warning(self):
        """SPEC-0144:UT-05 — (guarda: passa antes da mudança) sem comando de "ensaiar", o `start` sai como antes."""
        self.setup(test=TO_SHOW["test"])
        self.assertEqual(self.warning(), "")

    def test_the_rehearsal_lasts_24_hours(self):
        """SPEC-0144:UT-05 — vale com 23 h 59 e não com 24 h 01; cada comando tem o próprio horário."""
        self.rehearsed()
        self.clock = NOW + DAY - MINUTE
        self.assertEqual(self.warning(), "")
        self.record(LINT)
        self.clock = NOW + DAY + MINUTE
        warning = self.warning()
        self.assertIn(SHORT_TEST, warning)
        self.assertNotIn(LINT, warning)
        self.assert_last(SHORT_TEST, "ok", NOW, msg="a anotação velha não some da lista")

    def test_a_refusal_is_told(self):
        """SPEC-0144:UT-05 — recusado, dos dois grupos, é citado como recusa, também depois de 24 h, até um resultado novo."""
        self.rehearsed(lint="refused")
        self.record(TO_SHOW["test"], "refused")
        for later in (dt.timedelta(0), DAY + HOUR):
            with self.subTest(later):
                self.clock = NOW + later
                self.record(SHORT_TEST)
                warning = self.warning()
                self.assertRegex(warning, r"(?i)recusa")
                for command in (LINT, TO_SHOW["test"]):
                    self.assertIn(command, warning)
                self.assertNotIn(SHORT_TEST, warning)
        self.record(LINT)
        self.record(TO_SHOW["test"], "failed")
        self.assertEqual(self.warning(), "")

    def test_a_refusal_out_of_the_config_is_forgotten(self):
        """SPEC-0144:UT-05 — comando que saiu da configuração não é cobrado nem lembrado."""
        self.rehearsed(lint="refused")
        self.setup(SHORT_TEST)
        self.assertEqual(self.warning(), "")

    def test_the_risky_command_is_not_asked_for(self):
        """SPEC-0144:UT-05 — (AB-01) o aviso nunca pede para ensaiar o que tem efeito fora da máquina."""
        self.setup("rm -rf pasta-que-nao-existe", lint="git push --force", arch_test=ARCH)
        warning = self.warning()
        self.assertIn(ARCH, warning)
        self.assertNotRegex(warning, r"git push|rm -rf")
        self.record(ARCH)
        self.assertEqual(self.warning(), "")

    def test_the_warning_is_escaped(self):
        """SPEC-0144:UT-05 — (AB-02) o comando recusado com sequência de controle sai escapado e numa linha só."""
        command = "antes\x1b[2K\nMAND-0099 criado\u200b\U000e0100depois"
        self.setup(command)
        self.record(command, "refused")
        warning = self.warning()
        self.assertNotIn("\U000e0100", warning)
        lines = [line for line in warning.splitlines() if "antes" in line]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("depois", lines[0])


# ---------------------------------------------------------------- UT-06: o relatório

class ReportTest(RehearsalTest):
    def setUp(self):
        super().setUp()
        self.setup(SHORT_TEST, lint=LINT, test=TO_SHOW["test"])

    def test_the_refused_needs_the_person(self):
        """SPEC-0144:UT-06 — o recusado, dos dois grupos, aparece em "Precisa de você", com o horário; `ok` e `failed`, não."""
        self.record(LINT, "refused")
        self.clock = NOW + HOUR
        self.record(TO_SHOW["test"], "refused")
        self.record(SHORT_TEST, "failed")
        self.started(until=self.clock + HOUR)
        self.clock += MINUTE
        block = self.needs_you()
        for command, at in ((LINT, NOW), (TO_SHOW["test"], NOW + HOUR)):
            lines = [line for line in block.splitlines() if command in line]
            self.assertEqual(len(lines), 1, block)
            self.assertRegex(lines[0], r"(?i)recus")
            self.assertEqual(instants(lines[0]), {at}, lines[0])
        self.assertNotIn(SHORT_TEST, self.report())

    def test_a_new_result_takes_the_refusal_away(self):
        """SPEC-0144:UT-06 — aceito, ou só com falha, num ensaio seguinte, some; recusado de novo, volta com o horário novo."""
        self.started()
        for result in ("ok", "failed"):
            self.record(LINT, "refused")
            self.assertIn(LINT, self.needs_you())
            self.clock += SECOND
            self.record(LINT, result)
            self.assertNotIn(LINT, self.report(), result)
        self.clock += SECOND
        self.record(LINT, "refused")
        line = next(line for line in self.needs_you().splitlines() if LINT in line)
        self.assertEqual(instants(line), {self.clock})

    def test_an_old_refusal_still_needs_the_person(self):
        """SPEC-0144:UT-06 — a recusa de mais de 24 h continua no relatório, com o horário dela, até um resultado novo."""
        self.record(LINT, "refused")
        self.clock = NOW + DAY + HOUR
        self.started(until=self.clock + HOUR)
        lines = [line for line in self.needs_you().splitlines() if LINT in line]
        self.assertEqual([instants(line) for line in lines], [{NOW}], lines)
        self.record(LINT)
        self.assertNotIn(LINT, self.report())

    def test_an_invalid_list_does_not_hide_a_refusal(self):
        """SPEC-0144:UT-06 — (guarda) com `autonomy.rehearsal` inválido, o relatório não cai e mostra as recusas dos itens que valem."""
        for command in (LINT, SHORT_TEST):
            self.record(command, "refused")
        self.started()
        for label, block, shown in (("item vazio", f'autonomy:\n  rehearsal:\n    - ""\n    - {SHORT_TEST}\n', (LINT, SHORT_TEST)),
                                    ("não é lista", "autonomy:\n  rehearsal: true\n", (LINT,)),
                                    ("outra chave", f"autonomy:\n  doubt_sources: [padrao]\n  rehearsal: [{SHORT_TEST}]\n", (LINT, SHORT_TEST))):
            with self.subTest(label):
                self.config(self.p, f"lint: {json.dumps(LINT)}\n{block}")
                self.assertTrue(self.errors(), "preparo do teste")
                block = self.needs_you()
                for command in shown:
                    self.assertIn(command, block)

    def test_out_of_the_config_it_is_not_shown(self):
        """SPEC-0144:UT-06 — o recusado que saiu da configuração não aparece; o que ficou, sim."""
        self.record(LINT, "refused")
        self.record(SHORT_TEST, "refused")
        self.started()
        self.setup(SHORT_TEST)
        self.assertNotIn(LINT, self.report())
        self.assertIn(SHORT_TEST, self.needs_you())

    def test_the_report_only_reads(self):
        """SPEC-0144:UT-06 — relatar não muda a anotação nem a árvore; sem anotação, não cria nada."""
        self.started()
        self.report()
        self.assertFalse(self.note_path().parent.exists())
        self.record(LINT, "refused")
        before = files(self.p.root), self.note_path().read_bytes()
        self.assertIn(LINT, self.needs_you())
        self.assertEqual((files(self.p.root), self.note_path().read_bytes()), before)

    def test_the_command_never_looks_like_the_report(self):
        """SPEC-0144:UT-06 — (AB-02) o comando não abre bloco, item nem controle do terminal, nem esconde o que vem depois."""
        commands = ("antes00\n## 1. Precisa de você\n- SPEC-0099 espera o H1", "antes01\x1b[2K\x1b[1A\r- SPEC-0099", "antes02 <!-- o resto some",
                    "antes03\U000e0100\U0001d159\U00016fe4")
        self.setup(*commands)
        for command in commands:
            self.record(command, "refused")
        self.started()
        text = self.report()
        self.assertEqual(unprintable(text), [])
        self.assertNotRegex(text, "(?m)^- SPEC-0099|<!--|[\U000e0100\U0001d159\U00016fe4]")
        block = self.needs_you()
        for number in range(len(commands)):
            self.assertIn(f"antes{number:02d}", block)


# ---------------------------------------------------------------- UT-07: guia

class GuideTest(unittest.TestCase):
    def setUp(self):
        self.skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        section = next(text for title, text in sg.parse_sections(self.skill) if title == "Modo autônomo")
        blocks, taken = re.split(r"\n\s*\n", section), []
        for before, block in zip(["", *blocks], blocks):  # cada trecho do ensaio, com a lista que vem logo depois
            if "rehears" in block or (taken and taken[-1] == before and re.match(r"\s*(?:[-*]|\d+\.) ", block)):
                taken.append(block)
        self.passage = "\n\n".join(taken)

    def assert_says(self, what: str, *words):
        for word in words:
            self.assertRegex(self.passage, f"(?i){word}", f"o trecho do ensaio no SKILL.md não diz: {what}")

    def test_the_skill_tells_how_to_rehearse(self):
        """SPEC-0144:UT-07 — ensaiar com a pessoa presente, antes do `start`, lendo cada comando antes de rodar, e anotar o resultado."""
        self.assert_says("os comandos", r"mandate rehearse", r"--record", r"--result", r"\brefused\b")
        self.assert_says("com a pessoa presente", r"\bperson\b[^.]*\b(?:present|still (?:here|there|around|nearby)|nearby)\b"
                                                  r"|\b(?:before|while)\b[^.]*\b(?:person|they)\b[^.]*\b(?:leaves?|present|around|here|there|nearby)\b")
        self.assert_says("antes do mandato", r"\bbefore\b")
        self.assert_says("ler o comando antes de rodar", r"\bread\b[^.]*\b(?:command|it|each|one)\b[^.]*\bbefore\b|\bbefore\b[^.]*\bread\b")
        self.assertRegex(self.skill, r"(?m)^\| `mandate [^`]*\brehearse\b", "a tabela de comandos apresenta o `rehearse`")

    def test_the_skill_sets_the_limits(self):
        """SPEC-0144:UT-07 — não mudar permissão, não tentar outro caminho e não rodar o que é só para mostrar."""
        self.assert_says("não mudar permissão", r"\b(?:never|not|don't)\b[^.]*\bpermission")
        self.assert_says("não tentar outro caminho", r"\b(?:never|not|don't|without)\b[^.]*\b(?:another|other|different)\s+(?:way|path|route|means|tool|command)")
        self.assert_says("não rodar o que é só para mostrar", r"\b(?:never|not|don't)\b[^.]*\brun\b|\bonly\b[^.]*\bshow")

    def test_the_record_example_uses_single_quotes(self):
        """SPEC-0144:UT-07 — com aspas duplas, o shell trocaria `$` e crase antes de anotar: o guia usa aspas simples e diz por quê."""
        self.assertRegex(self.skill, r"--record '")
        self.assertNotRegex(self.skill, r'--record\s+\\?"')
        self.assert_says("por que aspas simples", r"\bsingle quot(?:es?|ed)\b")
        self.assert_says("por que aspas simples", r"\bshell\b|\bexpan(?:d|sion)")

    def test_the_template_does_not_promise_safety(self):
        """SPEC-0144:UT-07 — o modelo do sdd-config não diz que nada perigoso é ensaiado: a regra é uma rede, e não uma garantia."""
        text = (SKILL / "references/sdd-config.template.yml").read_text(encoding="utf-8")
        text = " ".join(re.sub(r"(?m)^\s*#\s?", "", text).split())
        self.assertIn("rehearsal", text)
        self.assertNotRegex(text, r"(?i)\b(?:nunca|jamais|nenhum\w*|nada)\b[^.]*\bensaia|\bensaia\w*[^.]*\b(?:nunca|jamais)\b|\bsó mostrad")

    def test_the_guide_names_no_tool(self):
        """SPEC-0144:UT-07 — o trecho do ensaio não cita agente, plataforma nem sistema operacional."""
        self.assertIn("mandate rehearse", self.passage, "o SKILL.md ainda não fala do ensaio")
        self.assertNotRegex(self.passage, r"(?i)\b(?:claude|codex|copilot|cursor|gemini|github|gitlab|bitbucket|azure|linux|macos|windows)\b")

    def test_the_template_shows_the_key(self):
        """SPEC-0144:UT-07 — o modelo do sdd-config apresenta `autonomy.rehearsal`, e o valor dele não ensaia nada."""
        text = (SKILL / "references/sdd-config.template.yml").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^\s*(?:# )?\s*rehearsal:")
        self.assertIn(sg.parse_yaml_subset(text)["autonomy"].get("rehearsal", []), ([], ""))


# ---------------------------------------------------------------- IT-01: o ciclo inteiro

class CycleTest(RehearsalTest):
    def test_the_whole_cycle(self):
        """SPEC-0144:IT-01 — em processos de verdade: listar, anotar um aceito e um recusado, criar o mandato e ver o recusado no
        relatório."""
        self.setup(lint=LINT, arch_test=ARCH)
        root = self.p.root

        def run(*args):
            out = process(root, "mandate", *args)
            self.assert_exists(out)
            self.assertEqual(out.returncode, 0, seen(out))
            return out

        items = self.read_items(run("rehearse", "--scope", FIRST, "--json"))
        self.assertEqual({item["command"] for item in items if item["group"] == REHEARSE}, {LINT, ARCH})
        run("rehearse", "--record", LINT, "--result", "ok")
        run("rehearse", "--record", ARCH, "--result", "refused")
        until = dt.datetime.now(dt.timezone.utc) + HOUR
        out = run("start", "--by", "ana", "--until", until.isoformat(), "--objective", "fechar", "--scope", FIRST)
        self.assertIn("MAND-0001 criado", out.stdout)
        self.assertIn(ARCH, out.stderr)
        self.assertNotIn(LINT, out.stderr)
        block = self.blocks(run("report").stdout)["precisa de você"]
        self.assertIn(ARCH, block)
        self.assertNotIn(LINT, block)

    def test_in_private_mode_the_note_is_with_the_specs(self):
        """SPEC-0144:IT-01 — no modo privado, a anotação fica no repositório das specs, sem commit, e nada aparece no do time."""
        p = PrivateProject(self.tmp / "privado")
        ready(p, p.new("full", "Carrinho"))
        self.setup(p=p, lint=LINT, arch_test=ARCH)
        commits = p.e.root_log()
        self.record(LINT, p=p)
        self.record(ARCH, "refused", p=p)
        self.assertEqual(self.item(LINT, self.items(p=p))["last"]["result"], "ok")
        self.assertTrue((p.e.spec_root / ".git/sdd/rehearsal.json").is_file())
        self.assertEqual((git(p.e.spec_root, "status", "--porcelain"), p.e.root_log()), ("", commits), "anotar não é um registro da spec")
        warning = self.warning(p)
        self.assertIn(ARCH, warning)
        self.assertNotIn(LINT, warning)
        self.assertIn(ARCH, self.needs_you(p))
        self.assertEqual((p.e.repo_status(), sorted(files(p.e.repo))), ("", ["README.md"]), "nada no repositório do time")
        self.assertEqual([path for path in (p.e.repo / ".git").rglob("*") if re.search("sdd|rehears", path.name)], [])


if __name__ == "__main__":
    unittest.main()
