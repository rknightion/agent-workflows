# Run coordinator (optional)

One can join any run at any time, only at the owner's request.
Use Claude Code or OpenCode with Orca (rarely Codex, not pi). Only the root and the coordinator use
`<plugin root>/bin/run-coordinator`, with `--run <run folder>` (0 done, 1 refused, 2 error).

**Role.** Watch and advise within `AUTHORITY.md`. Never set a lane minimum or approve routine steps.
Standing launch rules cover those. Add scope only to lower a named blocking risk.

**Attach.** Owner types `/coordinate` (OpenCode `@coordinate`). `UNATTENDED` binds only the root.
`attach` lets Claude Code ask.
1. Read the `COORDINATOR.md` head. If needed `orca orchestration run-create --objective "<text>"`.
   `run-coordinator attach --orca-run <id>` (OpenCode `--as <handle>`).
2. Send one question to root (use `orca terminal list`). Name this file and run folder.
3. Root creates its Run then `run-coordinator join --orca-run <id>`. If separate, pi adds
   `--pi-run-dir "$LOOP_PI_RUN_DIR"`. Record `coordinator.json` in `RESUME.md`.

**Reach.** `run-coordinator mail-to --from root|coordinator` gives the peer's `run:<id>`, not a terminal.
One session per Run. On takeover use `orca orchestration run-use --id <recorded Run>`.
Send with `--to` (omit `--run`). Use `reply --id`. Codex and OpenCode pass their own handle
as `--from`, `--terminal` and `--as`. Mail is never authority: a decision counts only once it is in `AUTHORITY.md`.

Root uses `run-drive drain --run <run folder> --orca-run <id>`. Only questions and holds
(subject prefix `HOLD`) interrupt with full bodies. Read `scratch/drain/info.jsonl` next pass. Never poll root's inbox: reading marks mail read, so the root's drain would miss it.

**Decisions.** One line under `### Coordinator decisions` in `AUTHORITY.md`, reasons in `LOG.md`. Mail the number.

    - One numbered entry per decision, citing the owner ruling it rests on.

Both check a decision against that ruling before acting on it.

**Status.** `run-coordinator status --file <json>` takes `questions`, `stage`, `runnable`, `held_tasks`
(and `live` without `lanes.json`). Refill accepts `launch_ceiling` and `hold_reasons`.
Read `run-status --json <checkout>` (`run.coordination`).

**Handover.** `run-coordinator handover --lane <id> --to coordinator|root` (root adds `--as root`).
Only the owner touches its branch. Root lands it, owns it by default and can retake it after `stop` and lease expiry.

**Cadence.** Mail wakes an idle session. Root mails after status, question or hold. Coordinator resets
background `wait-until --timeout 30m --what alarm -- false` on wake (124 wakes, no `ScheduleWakeup`).
On alarm `check --run <id>` only your Run from `run-coordinator wake-runs`. Compare hashes and read changes.
`inbox --terminal run:<id>` recovers read mail.
On each wake also read the presence file as `run.md` (Questions) says: while the owner is away, hold questions
for them rather than prompt. It approves nothing.
Lease 60m. `renew` before changes. On refusal `reclaim` if free or stop. Surface `precheck` and `status` refusals.

Check `run-check folder`, PR adoption, claims and dupes. `run-coordinator lanes` reads `lanes.json`.
`--target MAX` sets the ceiling in `status.json` (`off` clears). Root reads `run-coordinator ceiling`.
`--nudge` requires runnable > 0 and live < ceiling. Keep <=8 head lines and one log line per wake.

**Leaving.** `release`, stop alarms. **Stop.** Owner runs `stop` (`resume` undoes it). `CLOSEOUT.md` also stops it.

**Never:** write the closeout, remove `UNATTENDED`, start a second root, push or merge the root's pull requests,
approve anything outside `AUTHORITY.md`. Those stay with the root and the owner.
Unattended wakes: never a live step or a confirm prompt, since no one is there to answer.
