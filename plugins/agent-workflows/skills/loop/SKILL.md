---
name: loop
description: Start a run in this session. Only on explicit request.
---

# loop: run mode

`/loop <goal>` starts a run in this session, now, and you are its root.
There is no separate preparation session, charter, launch file or lint.
Read `${CLAUDE_PLUGIN_ROOT}/protocol/loop/run.md` and your appendix in full. Never restate
   them here or in the run files. Claude Code writes this plugin's absolute install path into all three paths
   when it loads this skill; if one does not start with `/`, the path was not substituted: stop and
   say so.

Require run files, shared tools, isolated lanes in worktrees, returns, repairs, deadlines
and safe handover. Only the root writes remotely.

Ask for the initial lane cap in the Start question batch, also when preparing a launch for another harness.
Use the choices and recording rules in the shared brief. No floor. Only the owner attaches a coordinator.
Give only `run-drive drain` the root's Orca inbox. Read `scratch/drain/info.jsonl` next pass.
Holds and questions wake you with the full body.
At plan time stage work proportional to the `ready` queue. Use `scout` for `needs-triage`
only when the queue runs short and no candidates await landing.

## Claude Code

`claude --model claude-opus-5-5 --effort medium`
Read `${CLAUDE_PLUGIN_ROOT}/protocol/loop/run-claude.md` and Live recipes in
`${CLAUDE_PLUGIN_ROOT}/protocol/loop/run-reference.md`.
Start read-only audit lanes before `AskUserQuestion`. Ask in one batch, recommendation first.
Can documented practice decide? Ask for live `just` commands and checkouts.
In Claude, use four options: 15 (default), 10, 20 and 25; name 6 in the question as free text under Other.
Verify green main.

- `codex/run-<YYYYMMDD>-<n>/` (first free)
  New `AUTHORITY.md` - `# Authority: <repo> run-<YYYYMMDD>-<n>`, `protocol: v5.5`, `Root: Claude Code`.
  `CLOSEOUT.md` - `# Closeout: <repo> run-<YYYYMMDD>-<n>`, `protocol: v5.5` (v5 runs keep `protocol: v5`),
  `## Landed` (`- #<n> <title>`), `## Parked`, `## Decisions needed`, `## Spend by role`.
- Set `UNATTENDED` while the owner is away. Until closeout, hooks refuse questions (use `PARKED.md`) and
  resume up to three times in a row unless you end with `WAITING:`. Lanes are never affected.
  Report progress alongside the next action. After `WAITING:` name a live lane or bounded wake and deadline.
- `agent-workflows:worker`, `senior`, `reviewer`, `scout` (falsify-shared-premise on senior retries).
  A return starts with a fenced `lane-return` v3 block then prose (legacy `Status:` recorded),
  nothing rejects a return over its format.
