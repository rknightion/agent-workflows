# Runs on Claude Code

Appendix to `run.md`.

- **Root.** Opus 5.5 at medium. Start with `claude --model claude-opus-5-5 --effort medium`.
  Dispatch read-only audits before asking the launch batch because `AskUserQuestion` blocks.
  The plugin refuses `AskUserQuestion` in the session while a file `UNATTENDED` exists in
  the run folder. For a wholly unattended session append `--disallowedTools AskUserQuestion`.
- **Unattended.** Pair a progress update with the next action in the same turn. End a turn only for
  completion, a real blocker or an armed wait with its event and deadline. Keep the hook and retry limit.
- **Hand over** near 250k tokens. Write the next `RESUME.md` revision with live lane IDs and outstanding
  waits. Yield ownership before the fresh Claude session reads it, checks the run state and takes over.
- **Lanes** are the pinned role agents: `agent-workflows:worker`, `agent-workflows:senior`,
  `agent-workflows:reviewer` and `agent-workflows:scout`. The pin fixes model and effort: pass no `model`. Dispatch
  unnamed, in the background, with a `description` of `<lane> <task>`. A return arrives as a task notification;
  once the agent has finished, send a repair to the same agent with `SendMessage`. `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` (50) is a backstop on
  Agent-tool spawns, read-only lanes included; a resume takes a slot unchecked. The run ceiling still governs.
- **Worktrees.** Make each lane's worktree yourself with `git worktree add` (`isolation: "worktree"` branches from the
  default branch, not your base). Keep your shell at the repository checkout; never `cd` into a worktree, use
  `git -C` and absolute paths.
- **Waits.** Start `run-drive drain` as one Bash task with `run_in_background`, outside the REPL.
  Fall back to `run-drive wait` if unavailable. Use `wait-until` for other checks (`run.md`).
  Its exit wakes you. The foreground ceiling defaults to 10 minutes. Use the
  wait command’s own deadline; unattended background Bash also has a harness limit.
- **Code mode stays on** (a Code Mode session resumes only with it on, and scripts batch waits instead of burning model
  turns; never unset it or enable native tracing).
