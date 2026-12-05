# Runs on Claude Code

Appendix to `run.md`.

- **Root.** Opus 5.5 at high. The plugin refuses `AskUserQuestion` in the session while a file `UNATTENDED` exists in
  the run folder; to remove it for the whole session, launch with
  `claude --model claude-opus-5-5 --effort high --disallowedTools AskUserQuestion`.
- **Hand over** at 250k tokens: update `RESUME.md`; the fresh session reads it.
- **Lanes** are the pinned role agents: `agent-workflows:worker`, `agent-workflows:senior`,
  `agent-workflows:reviewer` and `agent-workflows:scout`. The pin fixes model and effort: pass no `model`. Dispatch
  unnamed, in the background, with a `description` of `<lane> <task>`. A return arrives as a task notification;
  send a repair to the same agent with `SendMessage`. `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` caps every running
  subagent, read-only ones included.
- **Worktrees.** Make each lane's worktree yourself with `git worktree add` (`isolation: "worktree"` branches from the
  default branch, not your base). Keep your shell at the repository checkout; never `cd` into a worktree, use
  `git -C` and absolute paths.
- **Waits.** One background `run-drive wait` per run for PRs, else `wait-until --timeout <duration> --what
  "<what>" -- <test>` (0 met, 124 timed out, 3 cannot tell; no shell, so `sh -c '...'`; a probe that exits 2 on "not yet" stops it
  with 3). Run it as one `run_in_background` Bash command: its exit wakes you. Bash calls time out at 10 minutes.
- **Landing.** `<plugin root>/bin/run-drive`: exit 0 means the pass ran; act on `needs_you`.
  Inspect without GitHub writes: `run-drive status --run <run folder> --json`. Open once; sweep on wake:

      run-drive open --run <run folder> --lane <id> --worktree <lane worktree> --body <worktree>/PR.md --review "Review: codex" --reviewer codex [--base main] [--no-auto] --json
      run-drive arm --run <run folder> --lane <id> --json
      run-drive sweep --run <run folder> [--signed-off <lane>="<who and why>"]... --json
      run-drive wait --run <run folder> --timeout <dur> --json
      run-drive answer --run <run folder> --lane <id> --match '<regex>' --reply '<text>' --json
      run-drive repair-pushed --run <run folder> --lane <id> --json

  `wait` exits 0 on a change (checks, verdict, merge, finding): sweep; 124 is the deadline.
  `--no-auto` holds a ready PR until `arm`. `repair-start`, push, `answer`, `repair-pushed`, `sweep`. Old tool: pause and drain sweeps,
  disarm auto-merge, push, `repair-pushed`, resume sweeps. Omit `--reviewer` for "Review: none".
- **Code mode stays on.**
