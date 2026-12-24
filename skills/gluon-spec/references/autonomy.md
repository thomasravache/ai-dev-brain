# Autonomy: keep an agent working until the mandate ends

A mandate (*Modo autônomo* in `SKILL.md`) works in any agent with a shell: the authorization is in a file, and `mandate next` says what to do now or why to stop. What changes from one agent to another is only who asks again when the agent ends its turn. None of the ways below grants a permission or creates, renews or widens a mandate.

| Way | Who asks again | Use it when |
|---|---|---|
| Hook (Claude Code, `fermion` plugin) | the plugin, at the end of each turn | the session is open in Claude Code |
| `machine.py supervise` | the script, when the agent's process ends | the agent can be called by a command |
| Shell loop | the loop, when the agent's process ends | the same, without `machine.py` |
| None of them | the agent itself, following the skill | the agent only runs in an app; it may stop at the end of a turn |

## Before leaving

The same in every agent (in Claude Code, `/fermion:autopilot "<objective>" até <hora>` walks through it):

1. Show the person the scope, the deadline (up to 24 h) and the limits, and wait for a "yes" to exactly that.
2. Check what could stop the work: commands that will ask for permission, the git account, a clean tree and `machine.py check` (`references/machine.md`). Show what was found and how to solve it.
3. `mandate start`, with the person's words, and commit the file.
4. Keep the machine awake: `machine.py keep-awake --until <deadline> --mandate MAND-NNNN` in the background. `supervise` already does it.
5. Follow `mandate next`. The person ends it at any time with `mandate stop --by <person>`.

## Without a hook

**With `supervise`** (recommended). The person writes `agent_command` in the `sdd-config` and runs:

```text
python3 <skill-dir>/scripts/machine.py supervise --mandate MAND-NNNN
```

It waits between calls, doesn't call the agent while the machine is short of something, and stops after 5 calls without a new commit. Details: `references/machine.md`.

**With a shell loop**, in the worktree of the mandate:

```sh
while python3 <skill-dir>/scripts/spec_graph.py mandate next; do
  <command that calls the agent, without a terminal>
  sleep 60
done
```

`mandate next` exits with 0 only for `continue`, so the loop ends on `stop` and on any error. It is simpler than `supervise`: it calls the agent also when the answer is to wait, and it doesn't notice that there is no progress, so it can call the agent every minute until the deadline.

In both, the instruction given to the agent can be: "Load the gluon-spec skill, run `mandate next` and follow *Modo autônomo* until it answers `stop`."

## With the hook of Claude Code

The `fermion` plugin registers `hooks/stop.py` for the end of the turn of the main session. It asks `mandate next` once: on `continue`, the agent goes on with the spec and the step of the answer; otherwise it stops as usual. It never reads the conversation. When in doubt, it lets the agent stop.

What to know before relying on it:

- **Any main session open in the worktree of the mandate continues**, not only the one that started it: the hook can't tell them apart. The text it sends says to answer the person first. To talk without the agent going back to work, end the mandate or open the session in a worktree that does not have its file.
- **A slow `health_command` turns the continuation off.** The hook waits up to 4 seconds for `mandate next`, which runs that command. Past that, it asks for the end of both, and the agent stops, with a line on stderr.
- **A `health_command` that ignores the request to end may be left running**, because `mandate next` waits for it longer than the hook can wait.
- **Work that calls the session back lets the agent stop:** a subagent, a teammate, a workflow, a cloud session, an MCP task or a scheduled wake-up. The session returns by itself when it finishes.
- **A recurring schedule in the session, even a distant one, turns the continuation off** for as long as it exists. Remove it before leaving.
- **A shell command or a monitor in the background doesn't stop the work**, because it may never end, like a server or `keep-awake`. An agent that depends on it waits with a tool.
- **After 8 continuations in a row without using a tool, Claude Code ends the turn.** It is a protection against endless loops, and nothing here changes it. That is why waiting is done with a tool.
- **It doesn't run when the person interrupts or when the API fails.** The work goes on when the person comes back, or with `supervise`.
