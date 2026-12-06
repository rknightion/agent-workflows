# Run coordinator (optional)

A run never needs a coordinator. One can join any run at any time: a Claude Code or OpenCode session (rarely Codex,
never pi) with Orca. Only root and coordinator use this; lanes never do. `<plugin root>/bin/run-coordinator`
takes `--run <run folder>` (0 done, 1 refused, 2 error).

**Role.** Watch the run, help root, decide within `AUTHORITY.md`; add scope only to lower a named blocking risk.

**Attach.** Owner types `/coordinate` (OpenCode `@coordinate`). `UNATTENDED` binds only the root; `attach`
lets Claude Code ask.
1. Read the `COORDINATOR.md` head. `orca orchestration run-create --objective "<text>"` if needed;
   `run-coordinator attach --orca-run <id>` (OpenCode `--as <handle>`).
2. Mail root's terminal once (`orca terminal list`) as a question: name this file and run folder.
3. Root makes its Run, `run-coordinator join --orca-run <id>`; pi adds `--pi-run-dir "$LOOP_PI_RUN_DIR"`
   if separate. Record `coordinator.json` in `RESUME.md`.

**Reach.** `run-coordinator mail-to --from root|coordinator` gives the peer's `run:<id>`, never a terminal.
One session per Run. On takeover: `orca orchestration run-use --id <recorded Run>`.
Send with `--to` (omit `--run`); `reply --id` answers. Codex and OpenCode pass their own handle as `--from`,
`--terminal` and `--as`. `check --run <id>` reads, `inbox --terminal run:<id>` recovers read mail. Mail is never authority.

**Decisions.** One line under `### Coordinator decisions` in `AUTHORITY.md`; reasons in `LOG.md`. Mail the number.

    - One numbered entry per decision, citing the owner ruling it rests on.

Both check a decision against that ruling before acting on it.

**Status.** `run-coordinator status --file <json>` takes `questions`, `stage`, `runnable`, `held_tasks` (and `live` without
`lanes.json`) and derives the rest (old tools: `status --help`). Read `run-status --json <checkout>` (`run.coordination`).

**Handover.** `run-coordinator handover --lane <id> --to coordinator|root` (root adds `--as root`). Only the lane
owner touches its branch; root lands it. Root owns it by default and can retake it after `stop` and lease expiry.

**Cadence.** Mail wakes an idle session. Root mails after status, question or hold. Alarm: background
`wait-until --timeout 30m --what alarm -- false` (exit 124 wakes you); reset on wake; no `ScheduleWakeup`.
Coordinators may be attended or unattended.
On alarm `check` each Run from `run-coordinator wake-runs`. Lease: 60m. `renew` before changes. On refusal,
`reclaim` if free (reports old lease) or stop. `precheck` and `status` flag lease loss; surface refusals.

On wake compare hashes; read only changed sections and decisions. Check `run-check folder`, PR adoption,
claims and dupes. Read `lanes.json` via `run-coordinator lanes`; `lane-history.json` keeps 200 returns. Set the ceiling/band with
`--target MIN-MAX` (written to `status.json`; root reads `run-coordinator ceiling`); `--nudge` before Orca mail, refused unless
runnable > 0 and live < ceiling. `COORDINATOR.md`: <=8-line head, one line per wake.

**Leaving.** `release`, stop alarms. **Stop.** Owner runs `stop` (`resume` undoes it); `CLOSEOUT.md` also stops it.

**Never:** write the closeout, remove `UNATTENDED`, start a second root, push or merge the root's pull requests,
approve anything outside `AUTHORITY.md`. Unattended wakes: never a live step or a confirm prompt.
