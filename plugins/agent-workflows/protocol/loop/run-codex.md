# Runs on Codex

Appendix to `run.md`.

- **Opt in.** Start only on explicit owner request in this existing Codex session. The Codex root
  requires `gpt-6.3-astra`, at any effort. Check the active model first. If it differs or is
  unknown, ask the owner to select it with `/model` before starting. If unattended, park the
  launch instead. The owner sets the effort, so start at the active effort without
  asking about it or changing it. Leave global defaults and lane pins alone. Never launch a second root or use `/goal`: the run keeps one root and its own loop.
- **Preflight.** Before launch, inspect the tool schema. `collaboration.spawn_agent` must expose
  `agent_type` with all four roles (`worker`, `senior`, `scout`, `reviewer`).
  `collaboration.followup_task` must be available. Stop before launch if any are missing.
  Write `Root: Codex` in `AUTHORITY.md`. Use the patch tool to create it and later `CLOSEOUT.md`.
  Public claims use `CODEX_THREAD_ID`.
- **Lanes.** Check free slots. Use `collaboration.spawn_agent` with a unique
  `task_name`, explicit `agent_type` (`worker`, `senior`, `scout` or `reviewer`) and
  `fork_turns="none"`. Role definitions supply the model and effort. Pass no overrides.
  Pass only the absolute brief path in `message`.
  The root prepares the worktree and branch first. Name both in the brief. Agents share the
  filesystem, so writers must work only in their assigned tree. Root alone pushes, merges and
  writes issues. Record each agent ID. Send a repair brief path to the same finished lane with
  `collaboration.followup_task`.
- **Decisions.** Dispatch the read-only audits first. Check `UNATTENDED` before asking. While it
  exists, park decisions in `PARKED.md` with recommendations and continue independent work.
- **Waits.** Start one `run-drive drain` with `exec_command` and keep its session ID. Collect drain
  with one long wait: a code-mode cell looping empty `write_stdin` with `yield_time_ms` about
  `1140000` (under the 20 min watch limit). An intermediate tool yield is not a deadline, so only
  reconcile state after the process exits (124) or errors. Fall back to `run-drive wait` as in the
  reference. Use `wait-until` for other checks. For lane returns use `collaboration.wait_agent` with
  `timeout_ms`. Announce the event and deadline before waiting. Keep the turn open during bounded
  waits; nothing wakes you after the turn ends.
- **Continuity.** Stay in the session and compact in place rather than handing over for context size.
  Before compaction update `RESUME.md` with agent IDs, waits and next actions. After compaction, read
  `AUTHORITY.md`, `CHECKPOINT.md`, `RESUME.md` and `state.json`, and check live files, agents, processes
  and PRs before repeating any write. Hand over through Orca only when this root is stuck or the owner
  asks: account for live lanes and waits and yield ownership before a fresh session takes over; if no
  handover is available, leave the checkpoint and report the blocker.
