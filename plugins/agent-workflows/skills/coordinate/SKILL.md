---
name: coordinate
description: Make this session the side coordinator of a run that another session is working. The owner types /coordinate [run folder] in the run's folder or checkout; a planner can become the coordinator after /compact. It starts no run (that is the loop skill).
argument-hint: "[run folder]"
user-invocable: true
disable-model-invocation: true
---

# coordinate: join a run as its coordinator

Claude Code or OpenCode, or on a rare occasion Codex. In pi or agy, or in the session that is the run's root, say so and stop:
neither is ever a coordinator.

1. Find the run folder: the argument, else the current directory when it is one, else the
   `codex/run-<YYYYMMDD>-<n>/` folders of this checkout that hold `AUTHORITY.md` and no `CLOSEOUT.md`.
   With more than one, ask the owner which; with none, say so and stop.
2. Read `${CLAUDE_PLUGIN_ROOT}/protocol/loop/run-coordinator.md` in full. It is the whole protocol: never restate it
   here or in the run files. Claude Code writes this plugin's absolute install path into that
   path when it loads this skill; if it does not start with `/`, the path was not substituted: stop
   and say so. Then read the run's `COORDINATOR.md` when there is one, `AUTHORITY.md` and `RESUME.md`.
3. Attach as it says. If `attach` is refused because another session holds the lease, tell the owner which and stop.
4. Tell the owner in a few lines: the run, the root's state, what waits on him, and the backup alarm you set. Put what
   waits on him in the question prompt.

`attach` records this Claude session, and the `UNATTENDED` hook then leaves it alone: ask the owner when you need him.

In OpenCode the skill is loaded by name. Always pass `--as` with this session's own Orca terminal handle (`orca terminal list`),
as the protocol says; nothing records the session, so `UNATTENDED` does not apply to it. The backup alarm is a shell
call with `background` true.

After `/clear`, or in a new session, run `/coordinate` again. You are not the root: the run's work, its
`UNATTENDED` file and its closeout are the root's.
