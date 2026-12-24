# Private mode: SDD outside the team's repository

Use private mode when you work with SDD in a repository shared with a team that has **not** adopted it. The full process stays the same on your side (specs, H1, TDD verified in git, gates with evidence, delivery report), but nothing of SDD reaches the repository. For the team, the result is ordinary code, commits and PRs. In repositories where SDD is part of the repository, nothing changes (full mode).

`status` prints **MODO PRIVADO** on stderr in every command when the mode is on. When you see it, follow this file before any step.

## Activation

```bash
python3 <skill-dir>/scripts/spec_graph.py private init [--spec-root PATH] [--sync none|push]
python3 <skill-dir>/scripts/spec_graph.py private status     # mode, spec_root, sync, pending commits/pushes
python3 <skill-dir>/scripts/spec_graph.py private detect     # re-detect the team's conventions
python3 <skill-dir>/scripts/spec_graph.py private off        # back to full mode; the spec_root is kept
python3 <skill-dir>/scripts/spec_graph.py private hooks [--refresh]                # leak-check hook: state, or rewrite it
python3 <skill-dir>/scripts/spec_graph.py private hooks --refresh --scan FOLDER    # every private repository under FOLDER
```

- The mode is recorded per repository in the **user registry** `projects.json` (`$SDD_CONFIG_HOME`, else `$XDG_CONFIG_HOME/sdd`, else `~/.config/sdd`), keyed by the normalized `origin` remote (`host/path`) or, without a remote, by the repository path. A new clone of the same remote is found again.
- Default `spec_root`: `<default_root>/<org>/<repo>`; `default_root` comes from the registry, else `$XDG_DATA_HOME/sdd`.
- `init` refuses a repository that already versions `docs/specs` (that one uses full mode) and stops on an unreadable registry instead of falling back to full mode.
- `init` also detects the team's conventions and installs the local leak-check hook when it is safe (see below).
- When `init` creates `<spec_root>/sdd-config.yml`, it records `sdd_version` with the skill version, so `status`, `whats-new` and `retro` know which version the project follows. An existing `sdd-config.yml` is left as it is (update it with `whats-new --ack`).

## Where things live

| What | Full mode | Private mode |
|---|---|---|
| Specs, INDEX | `docs/specs/` | `<spec_root>/specs/` |
| ADRs | `docs/adr/` | `<spec_root>/adr/` |
| Mandates | `docs/mandates/` | `<spec_root>/mandates/` |
| Note of `mandate next --approvals-checked` | `sdd/` in the repository's git folder | `sdd/` in the `spec_root`'s git folder |
| sdd-config | `docs/specs/sdd-config.yml` | `<spec_root>/sdd-config.yml` |
| Documentos vivos (`living_docs`) | `<caminho>` in the repository | `<spec_root>/<caminho>` — `living-docs --init` writes and commits there |
| History of the records | the repository's git | the `spec_root`'s own git: every command that writes records commits there |
| Sync between machines | the repository's remote | `sync: push` in the registry (default `none`); add a remote to the `spec_root` yourself |

H1 comes in chat: never put a spec in a change request of the team's repository to get a comment. `h1_policy: pr-comment` only fits when the `spec_root` has a remote of its own.

The `spec_root` describes the team's domain. Where it is pushed (if anywhere) is a decision for you and the team: only local is the default.

Commands that only make sense inside the repository refuse to run: `vendor` (no `tools/sdd`, CI job, hooks or AGENTS.md block in the team's repository) and `pr-check`. The board integration stays off.

## Commits and branches

- Write commits in the **team's style** (`team.commits` in the spec_root config: `conventional` or `livre`). No `Refs: SPEC-NNNN`, no spec IDs anywhere in messages.
- Keep red and green apart: a commit touching **only** `test_paths` is red; a commit touching anything else is green. The first green must come after the first red. A commit whose subject contains "scaffold" is contract scaffolding.
- No tags in the code. In the test plan, end each test line with its location: `- **UT-01** — Dado …, quando …, então … → tests/test_soma.py::test_soma`. G1 checks the file at that path contains that name.
- `worktree SPEC-X --create` creates a neutral branch `<type>/<slug>` (e.g. `fix/corrige-soma`) in `<worktree_dir>/<slug>`.
- Code comments, test names, PR text and branch names never mention specs, ADRs, gates or the spec_root.

## Gates in private mode

| Gate | What changes |
|---|---|
| G0, G3 | Same as full mode, reading the spec_root config. |
| G1 | `gate G1 --run` runs the test command **at the last red commit** of the branch (a temporary worktree), so it can be recorded even after green. `--at <sha>` picks the commit explicitly. Traceability uses `→ caminho::nome`. |
| G2 | Same commands as full mode. |
| G1–G5 | Each `gate --run` records the branch's commits in the spec's **Commits** section (role, SHA, `patch-id`, files). |
| G4, G5 | Also run the leak-check over the branch; any finding fails the gate. |
| G5 | Also runs the `ci` command (e.g. the platform CLI that reads the PR checks) — the team's CI is the evidence. |
| G6 | The team's deploy: usually N/A with the `entrega` pillar waived in the spec_root config. |
| G7 | Besides the delivery report, finds where the spec landed on `base_branch`: merge commit, **squash** (branch `patch-id`) or **rebase** (each commit's `patch-id`). |

H1, H2 and production releases still come only from you, in the chat.

## Leak-check

```bash
spec_graph.py leak-check                     # staged diff + current branch + base..HEAD
spec_graph.py leak-check --range A..B        # commits (messages and added lines); A = 000… → commits not on any remote
spec_graph.py leak-check --message FILE      # a commit message or PR body
spec_graph.py leak-check --branch NAME
```

It finds spec IDs (`SPEC-NNNN`), test tags (`SPEC-NNNN:UT-01`), IDs of **your** ADRs (ADRs of the team are not leaks), SDD section titles, `sdd-config` and the spec_root path. Add your own patterns (e.g. internal code names) with `leak_patterns`, and silence legitimate matches with `leak_allow` (tested against the line) in the spec_root config.

- `private init` installs a local, unversioned `pre-push` hook that runs it on every push — only when the team has no hook manager (`core.hooksPath`, husky, lefthook, pre-commit) and no `pre-push` of its own. Otherwise it says so, and the leak-check still runs inside `worktree`, `gate` G4/G5 and `pr`.
- The hook picks the tool when it runs, for the first ref that sends commits (a push that only deletes branches passes without it), in this order:
  1. the path recorded when the hook was written, if that file still exists;
  2. the `gluon-spec` of the installed `fermion` plugin: for every key starting with `fermion@` in `$CLAUDE_CONFIG_DIR/plugins/installed_plugins.json` (else `~/.claude/plugins/installed_plugins.json`), `<installPath>/skills/gluon-spec/scripts/spec_graph.py` — read by a short, defensive Python snippet run with the recorded interpreter, so a `claude plugin update` that moves the versioned cache folder does not break the hook; other plugins are never run;
  3. the user's skill copy `$CLAUDE_CONFIG_DIR/skills/gluon-spec/` (else `~/.claude/skills/gluon-spec/`), then the copy with the old name (`sdd-management`);
  4. `tools/sdd/spec_graph.py` at the worktree root (`git rev-parse --show-toplevel`), but only when that file is **not** tracked by git (`git ls-files --error-unmatch`): a tracked `tools/sdd` comes from the team's history and is never run.

  When an alternative (2 to 4) is used, the hook says on stderr "pre-push: leak-check com <path>". With none, it refuses the push (non-zero exit) with "pre-push: ferramenta do leak-check não encontrada" and the places it looked at. The interpreter is the one recorded by `private init`, or `python3` from the `PATH` when that one is no longer executable. "marcas do SDD encontradas" only appears when the leak-check ran and exited with 1; any other exit code refuses the push with "pre-push: falha ao rodar o leak-check (exit N)".
- The hook is never written with a tool or interpreter path containing `"`, `$` or a backtick: `private init` and `private hooks --refresh` stop with an error and leave the hook as it was. Run the tool from a folder without those characters.
- `private init` never overwrites an existing `pre-push`. To update a hook the SDD installed — older hooks only call the recorded path, and break when that copy is deleted — run `private hooks --refresh` in the repository: it rewrites `.git/hooks/pre-push` with the current template and this tool's path, but only when the hook's second line is the SDD header ("# SDD modo privado: recusa o push"), and says what changed. It also fixes the orphan hook left behind by `private off` (the repository is no longer private, but the SDD hook is still there), and it rewrites the SDD hook even when the repository now has a team hook manager marker (husky, lefthook, pre-commit). Only a `pre-push` from another origin blocks it: that one is never touched (it warns with "⚠"). `private hooks` without `--refresh` only shows the hook and the tool it would use now.
- `private hooks --refresh --scan FOLDER` walks the git repositories under `FOLDER` (a few levels deep, without following symbolic links, skipping `node_modules`) and does the same in those whose `origin` remote or path is registered as private; the others (including orphan hooks of repositories already turned off) are not touched — run `--refresh` inside them. It works from any folder, inside a repository or not. It stops at each repository it finds, so it does not visit submodules or repositories nested inside another one: run `private hooks --refresh` inside those.
- `private status` warns ("⚠ … private hooks --refresh") when the SDD hook finds no tool at all — every push would be refused. The `fermion_doctor` of the plugin reports the same as `broken-leak-hook`.
- **Migrating to the plugin.** Before deleting an old skill copy (`~/.claude/skills/sdd-management/` or `~/.claude/skills/gluon-spec/`), or right after if you already did, refresh the hooks that recorded it, with the plugin's tool: `python3 <plugin>/skills/gluon-spec/scripts/spec_graph.py private hooks --refresh --scan ~/dev` (the folder where your clones live). Hooks written from now on also fall back to the plugin, so a later copy removal or plugin update does not break them. Never use `git push --no-verify` to get around a broken hook: it skips the leak-check.
- `pr` never puts the unconfirmed decisions of a mandate in the body: they go to stderr, for you to show the person in the chat. `mandate decide`, `confirm` and `revert` commit in the `spec_root`.
- `pr` in private mode builds the title in the team's style and fills the team's PR template by section title (summary, how to test, risks); without a template, a neutral body ("O que muda", "Como testar", "Riscos e rollback"). It refuses to write a title or body with marks.

## Limits

- No SDD control outside the model: there is no required `sdd` job in the team's CI. Private mode is discipline with evidence, protected by the leak-check and the local hook — not a merge block.
- The leak-check knows only the patterns above; anything else is on you (`leak_patterns`).
- A `spec_root` without a remote is lost with the machine; `status` warns about uncommitted and unpushed records.
- Attribution of AI in commits (`Co-Authored-By` and similar) is not touched: follow the agent's configuration and the team's policy.
