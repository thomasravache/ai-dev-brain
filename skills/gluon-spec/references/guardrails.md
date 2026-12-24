# Guardrails — a serious or repeated finding becomes an automatic protection

A finding fixed only in its own spec comes back in the next one. Here, every **serious or repeated** finding (review, CI or production) ends in a destination: a protection the project's own tools run, with proof that it catches the error, or a reason accepted by a person. The process requires the destination, never a tool.

## Flow

1. **Record** — the Architect records each finding; the Reviewer only suggests the class:

   ```text
   spec_graph.py finding SPEC-0042 --from review --severity major --class preco-negativo --what "Preco aceita valor negativo"
   ```

   The command creates the `Registro de Achados` section when it is missing, assigns `ACH-NN`, and tells how many times the class has appeared, where and with which protection. `--from` is `review | ci | production`; `--severity` is `blocker | major | minor`. Never put a secret or customer data in `--what`.
2. **Class** — a short slug (lowercase, digits, hyphens) naming the **kind of error**, not the place: `preco-negativo`, not `bug-no-carrinho`. Run `guardrails` first and reuse the existing name: repetition is counted by class, over all the project's specs.
3. **Protect** — choose the destination (below), write the rule, then the fix, each in its own commit.
4. **Prove** — `guard` writes the destination, the proof and the review date:

   ```text
   spec_graph.py guard SPEC-0042 ACH-01 --with lint:preco-nao-negativo --run lint --red abc1234 --rule rules/preco.yml
   ```

A finding **asks for a destination** when its severity is in `guardrails.severities`, or from the `repeat_threshold`-th occurrence of its class on, whatever the severity (the order is the `Data` column: date and time in UTC, written by `finding`). Earlier occurrences don't change.

## Destinations, in order of preference

Take the first one that fits. The higher in the list, the less anyone has to remember.

| `--with` | Use when | Example |
|---|---|---|
| `api:<name>` | the wrong use can stop existing: a safer function, a constructor that validates, a default that is right | `api:Preco.positivo` |
| `tipo:<name>` | the compiler or type checker can refuse it | `tipo:PrecoPositivo` |
| `lint:<rule>` | the wrong pattern is visible in the text of the code | `lint:preco-nao-negativo` |
| `arquitetura:<rule>` | it is about who may depend on whom, or where something lives (G3) | `arquitetura:dominio-sem-http` |
| `teste:<path>` | it is behavior, visible only when the code runs | `teste:tests/preco_test` |
| `spec:SPEC-NNNN` | the protection is work of its own: create the spec first. Needs no proof; cites another, existing spec | `spec:SPEC-0050` |
| `--none "motivo" --accepted-by <person>` | no protection is worth it. **Only a person accepts this**: ask, never fill in the name yourself | |

An instruction in a document (`AGENTS.md`, a guide) is not a destination: it depends on someone reading it.

## Proof

- **`--run <key>`** (preferred): the tool runs the project's command for that key at `--red` and at the `HEAD` of the current checkout (or of `--cwd`), each in a clean temporary worktree, in the folder where the project lives in the repository, without the checkout hooks. It must fail in the first and pass in the second, and the `--rule` file must be the same in both: what changed was the code, not the rule. Accepted keys: `build`, `test`, `lint`, `coverage`, `arch_test`, `test_property`, `test_integration`, `test_e2e`, `security_scan`. A free command is never accepted.
- **Order of commits:** rule (the command fails) → fix (it passes). `--red` is the rule commit: an ancestor of the `HEAD`, never the `HEAD` itself. `--rule` is the path from the repository root, also when the project is in a subfolder.
- **The tool cannot tell whether `--rule` is really the file of the rule**: it only checks that the file exists and is the same in both commits. The Reviewer checks that this file defines the rule the destination names, and that the rule is what made the red run fail.
- **Commit before `guard --run`.** `finding` changes the spec, so in the same checkout the tree is dirty and the proof is refused: commit the record first. With the code in another worktree, use `--cwd <worktree>`: only that folder needs to be clean, and the record still goes to the spec of the current checkout. It must be a worktree of the same repository (its root or the project folder inside it), and only makes sense with `--run`.
- **Read the output of the red run**, which the command prints: it must fail because of the rule. A command that didn't run (exit 124, 126, 127) or was killed by a signal (128 or more) is refused.
- **Only versioned files enter the proof.** The temporary worktrees don't have what git ignores, such as installed dependencies or a local configuration, nor the contents of submodules, which are not initialized. If the command fails at `HEAD` for that reason, make it work from a clean checkout, as CI does, or use `--proof`.
- **`--proof "..."`** for what no command shows (e.g. "no longer compiles with a negative value") or can't show in a clean checkout. It is recorded with the mark `(manual)`.
- `guard` on a finding that already has a destination replaces it, with a new date. The previous one stays in git.

## The message teaches the fix

Whoever breaks the rule, person or agent, reads only the message. It says **what** is wrong, **why**, **what to use instead** with an example file, and **how to ask for an exception**:

```text
Preço criado com número direto (src/cart/total).
Por quê: valor negativo já chegou à cobrança (SPEC-0042/ACH-01).
Use: Preco.positivo(valor) — exemplo em src/catalog/price.
Exceção: suprima só esta linha, com o motivo, e peça a revisão de uma pessoa.
```

## When not to create a rule

- It happened once and is light: record it as `minor` and wait for the repetition.
- The code that allowed the error is going away.
- The rule would flag correct code often: a noisy rule gets ignored, along with the good ones. Prefer an API, a type or a test.
- It is a matter of taste, or an existing rule, formatter or type already covers it (turn that on instead).

In the first case nothing is owed. In the others, if the finding asks for a destination, use `--none` with the reason and the person who accepted it.

## Legacy code

The new rule usually finds old violations. Don't fix everything at once, and don't loosen the rule: use the **baseline (or suppression file) of the tool itself**, so that only new code fails, and reduce it over time. Without a baseline in the tool, limit the rule to the paths already clean. The proof needs the command to pass at `HEAD`, so the baseline is committed by then; it must not hide the case of the finding.

## Reviewing and retiring

Every protection gets a `Revisar em` date (`review_days` after the `guard`), except `spec:`. `guardrails --due` lists the overdue ones. With `--json`, `findings` has only those, while `count` is still the total of the class. For each one, a person decides:

- **Still useful** → run `guard` again; the proof and the date are renewed.
- **Noisy or replaced** → fix it or move up in the order of preference (a lint rule that became a type), and record the new destination.
- **No longer needed** (the code or the risk is gone) → remove the rule in a normal change and record `--none "motivo" --accepted-by <person>`.

The tool only warns. It never deletes or turns off a rule.

## Configuration

```yaml
guardrails:
  policy: fail                     # off | warn | fail
  severities: [blocker, major]     # always ask for a destination
  repeat_threshold: 2              # from this occurrence on, the class asks for one; 0 = off
  review_days: 180                 # 0 = no review date
```

| `policy` | Finding without the destination it needs |
|---|---|
| `fail` | G4 = FAIL, `pr-check` fails, and `validate` gives an ERROR when the spec is `implemented` (a warning before that) |
| `warn` | warning in the three; the default without the key |
| `off` | nothing is required or warned; the table is still validated |

`validate` rejects an unknown key or an invalid value in `guardrails`; until it is fixed, `gate G4 --run` and `pr-check` fail and `guard` refuses.

`validate` also warns when an open spec has a G4 FAIL in its history and no finding recorded. Specs without the section stay as they are.

## Tools by language (examples only)

The project chooses, installs and configures its tools; the skill never requires one. What matters is that they run in the commands already declared in `sdd-config.yml`.

| Language | Custom lint rule | Architecture |
|---|---|---|
| Any | ast-grep, Semgrep, or a script of the project's own | a script of the project's own |
| .NET | Roslyn analyzers, BannedApiAnalyzers | ArchUnitNET |
| Java / Kotlin | Error Prone, detekt | ArchUnit, Konsist |
| JS / TS | ESLint (`no-restricted-syntax`, local rules) | dependency-cruiser |
| Python | Ruff (`banned-api`), Pylint plugins | import-linter |
| Go | go/analysis, ruleguard | go-arch-lint, depguard |
