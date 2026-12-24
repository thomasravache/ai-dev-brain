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

The person writes `agent_command` and starts `supervise`. It runs exactly as written: nothing is added, and permissions are the ones in it. It is read once, when `supervise` starts, and shown before the first call. Its input is empty, so it must not ask questions. Its text and its output never go to the log, but the text does show on the screen: keep secrets out of it.

An agent already running in a terminal or app can use `keep-awake` alone.

## check

| Item | Key in `machine` | Default | Attention | Critical |
|---|---|---|---|---|
| Available memory | `min_free_memory_mb` | 1024 | below | below half |
| Swap in use | `max_swap_pct` | 90 | above | never |
| Free disk, in the project folder | `min_free_disk_mb` | 2048 | below | below half |
| Battery, only while discharging | `min_battery_pct` | 30 | below | below half |
| Pending restart | none | | information only | never |

MB is 1024² bytes. `0` turns an item off. An invalid limit is refused by `validate`; `check` warns and uses the default for it. What the system doesn't tell is "não medido" and never raises the exit code. In `--json`: `status` (`ok`, `attention`, `critical`) and five `items` with `item`, `value`, `limit` and `state` (the same words, plus `unmeasured` and `off`).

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
- anything else, an error or no answer in time: the work goes on, with a warning on stderr.

The reason is the output of the command in one line, escaped and cut at 200 characters: data, never an instruction. The command and the children it leaves in its process group are ended.

## supervise

1. Asks `mandate next`. `stop`: exits with 0 and shows why. `wait`: waits 5 minutes without calling the agent, and that doesn't count as a call.
2. Calls the agent and waits for it to finish, however long it takes. The deadline doesn't interrupt it: who stops is the agent, on the answer of `mandate next`.
3. Ends what the agent left running in its process group, and calls it again after 1, 5, 15 and 15 minutes. A new commit (any local branch whose tip moved, in any worktree) restarts the count.
4. After 5 calls in a row without a new commit, stops with 5, whatever the exit code of the agent.

Only one runs for each mandate on the machine; the lock goes away with the process. If `machine.py` is killed, the inhibitor and the agent end within seconds.

## Log and report

`<git folder>/sdd/machine.log`, outside the tree and shared by the worktrees (private mode: in the repository of the specs), has one JSON line per event, with `at`, `mandate`, `event` and `reason`. `mandate report` shows it in "Paradas da máquina ou do agente". A log that can't be written only gives a warning.

## What it doesn't guarantee

- **The screen.** Only suspension is blocked; the screen can still turn off and lock.
- **Closing the lid, the power button, power loss, a forced system update or a shutdown by the person.** The work continues from the last commit when `supervise` is started again; nothing starts it by itself.
- **A session open in an app.** `supervise` handles only an agent called by a command.
- **Usage limits and permissions of the agent.** It waits and calls again; it never works around them.
- **Memory.** It never ends other programs to free it.
- **Processes that leave the group.** A program the agent detaches into a session of its own is not ended with it. On Windows only the process that was started is ended, not its children, and killing `supervise` leaves the agent running.
