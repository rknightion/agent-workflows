# Runs

Protocol v5.6. Start only on owner request. One root in any capable harness owns the run. It must
read and write run files, use the shared run tools, dispatch isolated lanes on prepared worktrees,
collect returns, resume repairs, enforce one remote writer, wait with deadlines and hand over safely.

Read the repository's `AGENTS.md` and `LOOP.md`. Follow the matching appendix where available
(`run-claude.md`, `run-pi.md` or `run-codex.md`). On another harness, map these duties
to its native tools and record the mapping in `PLAN.md`. Stop before launch if a capability is missing.
Use the exact line `Root: other (<harness>)` for such a root. Give a non-empty name on one line
without parentheses or trailing text. Never start another harness to run the loop: it would be a second root.

Run without a coordinator unless the owner attaches one to watch (`run-coordinator.md`).
A coordinator sets no floor, and routine work needs no approval from it.

**Open a ready PR within a minute of each candidate return.** Arm as soon as clear. GitHub orders merges.
Priority and phases order dispatch only. Land each change as it clears rather than holding it to batch landings, share a base or wait for exact-main CI.

## Start

Start read-only audits of the named work or `label:ready` in the same turn, before asking a blocking question.
Where the owner keeps a separate private security tracker (your agent home's `reference/issues.md`), also list its open
issues for this repository. Put the `ready` ones that fit the run's scope in `PLAN.md` and name the rest to the owner.
Discover and dispatch them with their own `run-drive next --repo <tracker> --label repo:<name>` call.
Record that tracker in `AUTHORITY.md`.
Ask one batch, recommendation first, for deploys or releases outside the scope of the named work, destructive or
irreversible steps and initial lane cap (15 default, offer 6, 10, 15, 20, 25), including goal files for other
harnesses. A deploy inside that scope needs no approval. Include every foreseeable decision. May documented practice from named comparable products settle product questions? If authorised,
lanes decide and cite it, asking only where it leaves a gap. Batch remaining questions before the owner leaves.
Include each in-scope live `just` command, target and checkout. On Claude use [live recipes](run-claude.md#live-recipes)
only on the owner's exact words in that batch: the permission check needs them, so the batch names the recipes
and is not a second ask.

When resuming a run, keep the protocol marker in `AUTHORITY.md` unchanged.
For a new run, create `codex/run-<YYYYMMDD>-<n>/AUTHORITY.md` with first lines `# Authority: <repo> run-<YYYYMMDD>-<n>`,
`protocol: v5.6`, `Root: <harness>`, exact answers and limits. Create it with a file or patch tool, never shell text: the run catalogue
records no launch from a heredoc. Keep standing rules only. Mark a default as such.
Record seams, checks and runnable depth in `PLAN.md`. Use the [run files and claims](run-reference.md#start).

Aim for enough independent `ready` issues to fill the cap with a spare wave in scope. Count issues
sharing a migration sequence or generated output as one runnable lane until the dependency clears.
Start with what is ready and prepare the next wave while builders work.

Before wave 1 confirm latest main is green. Pause Renovate automerge or land its changes through the run
while it owns the queue. Going over `ci-budget:` is information only: it never fails a lane, holds a landing
or starts tuning work inside a run. Two failures of a required job on unchanged inputs call for runner triage.

## Working

- Publish returns first. Each pass, fill free slots (ceiling minus building lanes) from one live query for
  `ready` and `in-progress` issues without a live lane. Recheck state and claim at dispatch. Fix small
  findings in the work that met them and file the rest as they arise. File a security finding by hand in the private
  security tracker with its `repo:<name>` label. Briefs tell lanes to report one outside `followups`, because
  `run-drive followups` files to the run's tracker, which may be public. No lane floor. Dispatch only work
  leading to a merge. Leave slots empty when nothing is ready.
  Use the launch cap unless `run-coordinator ceiling` sets one. See [refill](run-reference.md#refill).
- One lane owns a feature through PR and repairs. One design pass and one review, then build or park.
  Root creates the worktree and branch `run-<YYYYMMDD>-<n>/<lane>` from fresh `origin/main` before spawning.
  Keep that branch and worktree through repairs until merge.
  Write [briefs](run-reference.md#lanes) to files and pass only paths.
  For pi, prepare a run-local `LANE.md` before dispatch. Each brief gives its `Rules:` path.
- Lanes run format, diff check, privacy sweep, cheap lint and generators for touched packages.
  Run the narrowest test for the change, never a full suite, unless `LOOP.md` says hosted only.
  Full suites and broad compiles stay with hosted CI.
  Run each check once. Repeat it only after you change something it covers, or after a failure.
  No benchmarks unless the acceptance asks for them.
  Resume the finished lane for CI, review or rebase repairs. Never message a running lane: that starts a duplicate. After one failed
  repair the root diagnoses and re-plans before retrying.
- Root alone pushes, merges and writes issues. No lane credentials or live changes. Move authorised deploys and
  device or browser proof to a second seat when available, otherwise a background script.
  Track rollout pins and deploy receipts separately from feature proof. Only dependent work waits.
- Budget every command's output. Batch 4-10 commands per call. Use one compact status call, no per-PR polls
  or status-only turns. One background waiter per decisive check wakes the root on change. Default to one
  `run-drive drain` per run. See [waits and fallback](run-reference.md#waits).

## Land

Use `<plugin root>/bin/run-check` and `run-check land`. `<plugin root>/bin/run-drive` prints JSON.
See `run-drive --help`, `run-check --help` and [landing details](run-reference.md#land).

1. Root integrates. Compose lane commits into one PR per issue. Regenerate only outputs affected by
   integration. Fix mechanical test, format, lint or generated-file failures of about ten lines or fewer
   and format your edits. Log old and new SHAs and why. Send behaviour changes back to the lane.
2. For bug fixes, regressions and protected changes, get a test-only comparator commit, fix commit,
   hosted selector and expected base failure from the lane. Dispatch [red and green](run-reference.md#proof)
   together on pushed refs. Use a draft never-merge PR only for PR-only checks. New features need no red
   proof unless protected. Prove behaviour at a real entry point beyond unit tests alone.
3. Use the review table (`run-drive` defaults to `Review: auto` and
   classifies the diff). Review at open. **Never arm a PR touching `guarded-paths:` without a verdict for that exact
   head, or one `run-drive` carried to an identical diff or an unguarded small update since a clear verdict.**
   `run-drive` auto-carries eligible updates after a clear verdict; record any manual carry with `run-drive carry-review`
   under the [carry rules](carry-review.md), and never carry after findings. Ask for every other new head without
   approval. `run-drive` stops at six requests.
4. Arm `gh pr merge <n> --auto --squash --match-head-commit <sha>` immediately with no hold and either
   `Review: none` or a clear verdict (`run-drive publish` arms by default once review allows and takes `--signed-off`).
   Hold only with `--hold REASON` (`proof`, `stack`, `deploy`, `live-check` or `owner`, stating what clears it).
   GitHub waits for required checks. Never bypass checks or force push, which skips the gate or rewrites shared history.
   On red `main` (required checks only; optional checks and dispatched proof runs never hold landings),
   mark one owned repair PR with `--main-repair`: only that repair lands while `main` is red (still
   passing its own required checks and any required verdict), while ordinary PRs stay held and proof
   comparisons still run.
5. Routine retries, re-anchors, lint, format, generator fixes and base-only syncs with an exact merge tree
   need no new approval. Repair rounds have no cap. At six Codex requests on one PR cut scope or park.
   [Repair limits](run-reference.md#repairs) still protect tests, behaviour and guards.
6. Name scratch branches `<lane branch>-<kind>-never-merge` with a one-word kind, including
   `<lane branch>-baseline-never-merge` for a pinned base. Title their drafts `[never merge]`.
   After each landing confirm it was tidied and deal with exceptions at once. Run
   `run-check reap --run <run folder> --apply` (adding `--repo <checkout>` for other repositories) once per refill
   for changed repositories and once as a complete sweep before close. For multi-criterion issues use
   `Refs #N` until a read-only explorer maps every criterion to merged code and job IDs. Turn blocking gaps into lanes.
   Close with an evidence comment once the main intent is met (about 80%, only non-blocking work left) and file
   follow-ups for the rest. Otherwise release to `ready` naming gaps.

## Checkpoints

`run-drive` keeps a short `CHECKPOINT.md` with open PRs, live lanes, holds and next steps.
Rewrite one numbered `RESUME.md` about every 10 minutes with standing rules, open PRs and next steps.
Keep append-only published, armed, closed and carry-log [ledgers](run-reference.md#records) beside it.
Stay in the session and compact in place rather than handing over for context size.
After compaction, read `AUTHORITY.md`, `CHECKPOINT.md`, `RESUME.md` and `state.json`, and check live
state before repeating a write. Only when this root is stuck or the owner asks, hand over through Orca
to one fresh root.

## Questions

Proceed on reversible recommendations, log them and note in closeout. While the owner is present (no `UNATTENDED`),
ask about irreversible or destructive steps, credentials, and deploys or releases outside the scope of the named work
now, in one batch. When `UNATTENDED` exists, park them in `PARKED.md` with recommendations; it blocks prompts.
Keep going on whatever the answer does not block.

On each wake read `~/.local/state/agents/presence` on your own host. No file changes nothing.
A line `away <UTC time>` under 24 hours old, with no message from the owner since, means they are not there:
park in `PARKED.md` rather than prompt, `UNATTENDED` or not, apart from the one batch an away message asks for.
It is advisory and grants no approval or authority.

## Stop

Say why you stopped (goal met, empty queue or 3h without merge). Follow [closeout](run-reference.md#stop).
Finish live invocations and retire their approvals before writing the closeout.
Write `CLOSEOUT.md` with first lines `# Closeout: <repo> run-<YYYYMMDD>-<n>`, `protocol: v5.6`.
For an existing v5 or v5.5 run, copy its marker from `AUTHORITY.md` as the second line instead.
Check final main once, release claims, restore Renovate and verify `run-check close --run <run folder>`.
