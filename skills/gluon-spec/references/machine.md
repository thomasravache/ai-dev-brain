# Machine: awake, watched and resumed during a mandate

Work without the person nearby stops for reasons that have nothing to do with the code: the machine suspends, memory or disk runs out, the agent crashes. `scripts/machine.py` covers that. It is an optional adapter (ADR-0029): the core knows only a command in the `sdd-config` and its exit code, so another monitor can take its place, and without any of this a mandate works the same.

It needs Python 3.9+ and nothing else. Run it from any folder of the project.

| Command | What it does | Exit |
|---|---|---|
| `check [--json]` | Measures and compares with the limits in `machine` | 0 fine, 1 attention, 2 critical |
| `keep-awake --until <ISO 8601 with offset> [--mandate MAND-NNNN]` | Blocks suspension, in the foreground, until the deadline or the end of the mandate, whichever comes first | 0 ended, 2 bad deadline or unknown mandate, 4 not possible here |
| `supervise --mandate MAND-NNNN` | Runs `agent_command` and calls it again while the mandate is active, with suspension blocked from start to end | 0 the mandate ended or has no work, 2 no command, unknown mandate, another `supervise` running or an error, 5 no progress |

Interrupted, they exit with 130 (Ctrl+C) or 143 (ended by the system).

## Set it up

```yaml
health_command: "python3 <skill-dir>/scripts/machine.py check"
agent_command: "<the command the person uses to call the agent, without a terminal>"
```

Put both commands in quotes, and escape the quotes inside them: in YAML, ` #` without quotes starts a comment and cuts the command. `validate` refuses `true`, `false` and numbers, quoted or not: a command is what goes there, and empty is what turns it off. Don't add `2>&1` to `health_command`: its stdout is the reason, and warnings and errors would become part of it, or turn a broken command into a wait.

The person writes `agent_command` and starts `supervise`. It runs exactly as written: nothing is added, and permissions are the ones in it. It is read once, when `supervise` starts, and shown before the first call. Its input is empty, so it must not ask questions. Its text and its output never go to the log, but the text does show on the screen: keep secrets out of it.

An agent already running in a terminal or app can use `keep-awake` alone.

## check

| Item | Key in `machine` | Default | Attention | Critical |
|---|---|---|---|---|
| Available memory | `min_free_memory_mb` | 1024 | below | below half |
| Swap in use | `max_swap_pct` | 90 | above | never |
| Free disk, in the project folder (a disk that says its size is 0 is not measured) | `min_free_disk_mb` | 2048 | below | below half |
| Battery, only while discharging | `min_battery_pct` | 30 | below | below half |
| Pending restart | none | | information only | never |

MB is 1024² bytes. `0` turns an item off. An invalid limit is refused by `validate`; `check` warns and uses the default for it. What the system doesn't tell is "não medido" and never raises the exit code. With exit 1 or 2, stdout has only the items over the limit, which is the reason that goes to `mandate next`, and the rest goes to stderr. In `--json`: `status` (`ok`, `attention`, `critical`) and five `items` with `item`, `value`, `limit` and `state` (the same words, plus `unmeasured` and `off`).

| | Linux | macOS | Windows |
|---|---|---|---|
| Memory | `/proc/meminfo`, `MemAvailable` | `vm_stat`: free, inactive and speculative pages | `GlobalMemoryStatusEx`, available physical |
| Swap | `/proc/meminfo` | `sysctl vm.swapusage`; the system grows the swap as needed, so a high value is common | committed memory over its limit: the system doesn't tell the use of the page file |
| Battery | `/sys/class/power_supply`, without peripherals; the average with more than one | `pmset -g batt` | `GetSystemPowerStatus` |
| Restart | `reboot-required` file (Debian, Ubuntu); others don't write it, so "sem aviso" proves nothing | not measured | not measured |
| Blocks suspension | `systemd-inhibit` | `caffeinate` | `SetThreadExecutionState` |

macOS and Windows are covered by tests with simulated measures and commands only; there was no real run on them.

## mandate next with health_command

It runs in the root of the project, only when the answer would be `continue`, for up to 5 seconds:

- exit 0: nothing changes;
- exit 1: the same answer, plus `parallel: 1` and `health`, the reason;
- exit 2 **with the reason on stdout**: `kind: wait`, without `spec`. Without a reason it counts as a broken command, because a wrong path and a wrong argument also exit with 2;
- anything else, an error, no answer in time or more than 64 KB on stdout: the work goes on, with a warning on stderr.

The reason is the stdout in one line, escaped and cut at 200 characters: data, never an instruction. The stderr is discarded. The answer is the one of the command itself: a child that keeps the output open doesn't delay it, and what is left in its process group is ended.

## supervise

Suspension is blocked before the first call. About a second later, and then every minute, also with the agent working, it checks that the block still holds; if the system refused it or it fell, there is a warning and a line in the log right away, once, and the work goes on.

1. Asks `mandate next`. `stop`: exits with 0 and shows why. `wait`: waits 5 minutes without calling the agent, and that doesn't count as a call.
2. Calls the agent and waits for it to finish, however long it takes. The deadline doesn't interrupt it: who stops is the agent, on the answer of `mandate next`. If the mandate ends with the agent still working, suspension is allowed again, with a warning and a line in the log.
3. Ends what the agent left running in its process group, and calls it again after 1, 5, 15 and 15 minutes. A new commit (any local branch whose tip moved, in any worktree) restarts the count; a new branch on an existing tip doesn't. If git fails to list the branches, the previous reading stands.
4. After 5 calls in a row without a new commit, stops with 5, whatever the exit code of the agent.

Two locks, next to the log: one `supervise` for each mandate on the machine, and one agent for each working tree, whatever the mandate. Without them it doesn't start (exit 2). If `supervise` is killed, a small shell that watches it asks the agent to finish, forces it after 5 seconds, and holds both locks until the agent's process group is gone; until then, another `supervise` exits with 2. The agent never holds a lock. The empty lock files stay in the folder.

## Log and report

`<git folder>/sdd/machine.log`, outside the tree and shared by the worktrees (private mode: in the repository of the specs), has one JSON line per event, with `at`, `mandate`, `event` and `reason`. `mandate report` shows it in "Paradas da máquina ou do agente". Repeated stops whose reason changes only in the numbers become one line, with the first and the last time and the last reason; an agent that ended with another code or signal is another line. Only the last 1 MB is read, and the report says so when it cuts. A log that can't be written only gives a warning.

## What it doesn't guarantee

- **The screen.** Only suspension is blocked; the screen can still turn off and lock.
- **Closing the lid, the power button, power loss, a forced system update or a shutdown by the person.** The work continues from the last commit when `supervise` is started again; nothing starts it by itself.
- **A session open in an app.** `supervise` handles only an agent called by a command.
- **Usage limits and permissions of the agent.** It waits and calls again; it never works around them.
- **Memory.** It never ends other programs to free it.
- **Processes that leave the group.** A program the agent detaches into a session of its own is not ended with it, nor covered by the lock of the tree. On Windows only the process that was started is ended, not its children, and killing `supervise` leaves the agent running, with the locks free.
- **Both killed.** If `supervise` and the shell that watches it are killed by force, the agent keeps running and the locks are free. The same goes for an agent the person runs by hand: only `supervise` looks at the locks.
- **Two projects in the same repository.** They share the lock of the tree, so only one has an agent at a time, and the log, so stops of mandates with the same number appear in both reports.
- **A child of `health_command` in a session of its own.** It is not ended, and if it writes without stopping to the stdout, the answer counts as broken and the work goes on with a warning.
- **`mandate next` killed by force.** It may leave the `health_command` running.
