# Runs

Protocol v5: one root (Claude Code, pi or agy, never Codex). Read `run-claude.md`, `run-pi.md` or `run-agy.md`.
Optional, at any time: a coordinator (`run-coordinator.md`).

## Start

Start on owner ask. Read `AGENTS.md`, `LOOP.md`, named work or `label:ready`.
Ask one batch, recommendation first, for implied approvals (publishing, collectors, rollouts) and initial lane cap
(15 default; offer 6, 10, 15, 20, 25), including goal files for other harnesses.
Record in rulings: answer or 15 marked default, not an owner ruling.
In `codex/run-<YYYYMMDD>-<n>/`:
- `AUTHORITY.md`: `# Authority: <repo> run-<YYYYMMDD>-<n>`, `protocol: v5`, `Root: <harness>`, exact answers and limits.
- `PLAN.md`: lanes, frozen seams, migration numbers, checks (flag wrong-answer-can-pass), runnable depth at plan time
  (target = min(owner's number, depth)). `PARKED.md`, `FOLLOWUPS.md`, `RESUME.md` (under 12,000 bytes).
- From start, `status.json` only via `run-coordinator status`. Counts: `runnable`, `held_tasks`.

Over `ci-budget:` (14d p90)? Prove speed-up first (baseline/runs/spread). It sets priority only.

## Working

- `worker`: build; `senior`: seams/diagnosis/safety/wrong-answer-can-pass; fresh `reviewer`; `scout`: map.
  Writers: worktree, branch `run-<YYYYMMDD>-<n>/<lane>`; fetch base first (missing: `blocked`, root fixes).
- Default routing: whole-issue lanes. One lane carries a task through code, tests, self-check and pushed PR
  (root still pushes/opens PR; name blocked criteria, build rest) and is resumed for CI and review repairs instead of
  spawning a new repair lane. Fresh/small lanes: review, scout, compose, or fallback when unresumable (context
  exhausted, escalation). Overlap/order holds landing, not dispatch; stack if needed.
- Brief: goal, scope, check, return, barred cmds; read files/fixtures/issues. Design/review: verbatim
  criteria/exclusions/deployment (`LOOP.md`/`AGENTS.md`); ask if missing, never stricter.
  For pi, prepare a run-local `LANE.md` before dispatch; each brief gives its `Rules:` path.
- Return v3: `complete`, `candidate` (CI owed), `partial`, `blocked`, `failed`; `followups`: `title`, `finding`,
  `unmet`, `priority` (`p1`-`p3`), `refs`.
- Target is a ceiling, not a quota: dispatch every runnable task; refill on return. Ceiling lives in `status.json`
  (coordinator-only); hard cap is 50 (Claude/Codex/pi runaway backstop; none on OpenCode/agy). Each refill: read
  `run-coordinator ceiling --run <run folder>`; if unset before attachment, use the recorded launch cap;
  log `live / ceiling / runnable / held_tasks` (held: dependency, landing order, owner, coordinator-owned, gate).
  Lowering drains (finish live; no refill until under it; never kill); raising takes effect next refill
  (`--nudge`: idle root, `runnable > 0`, `live < ceiling`). Below ceiling: runnable > 0, dispatch; 0, record why.
  No dummy or duplicate lanes. Over ~6 lanes per landed PR: merge scout/worker/composer steps into a whole-issue lane.
  Local load never limits dispatch; write none into run files. Host trouble: pause heavy local work.
- Before push: format changed files in write mode and light lint changed files/packages only
  (no tests, compiles, full-repo lint or concurrency caps). Fix findings, defer timeouts to CI.
  Tests, builds and codegen stay in CI except `local-gate:` or files generated to commit (bounded batches), even if
  compiling. Full `gate:` once per head as required checks; no CI: narrowest test that proves it.
- Issue status (one): `needs-triage`, `ready`, `queued`, `in-progress`, `blocked`, `blocked-upstream`, `needs-owner`;
  extras `p1`-`p3`, `follow-up`. Re-read, back off if held. Label before
  `Claim: <queued|in-progress> by <holder> at <UTC ISO 8601>` (labels never gate). Public holder: bare root session
  UUID; else `<owner/repo>:<run folder>` (lowercase) or session id.

## Land

- Judge intent (80/20); keep simple. Block material gaps, missing/false proof, supported-version bugs,
  security/auth/privacy/secrets/migrations/data-loss; else follow up. Name criterion/class; no review scope creep.
- Root reads diffs, logs FAILs. Two substantive repair rounds, one push each (batch CI and review fixes into one
  repair push); before 2nd, test shared premise. Classify 2nd FAIL for owner/coordinator. Twice parked: narrow
  non-blocking scope, land with follow-ups. Safety/correctness: one senior retry, then `needs-owner`/follow-up.
- CI-only compatibility pushes do not count: never change accepted behaviour or weaken or remove a test,
  assertion or guard. Log the head and why in `LOG.md`; review or behaviour fixes count. Exact-head required checks.
  Record every skipped re-review with `run-drive carry-review`; [rules](carry-review.md). A sweep carry hint only
  suggests: check its kind and scope yourself.
- `run-check land`, `run-drive` (appendix). Review at open. Batch small related issues.
  Compose 3+ ready changes under ~50 lines on disjoint files; review together.
- Arm `gh pr merge <n> --auto --squash --match-head-commit <sha>` once the head is clear; GitHub waits for required
  checks. Clear: `Review: none` or verdict/carry on exact head, and no hold. `--disable-auto` before pushing again.
  No verdict 10m after the head's required checks went green: fresh `reviewer` counts (real verdict needed for
  auth/secrets/privacy/migrations/deploy/release).
- Intent met: `Closes #N`, `Evidence:`, follow-ups (incl. unavailable live checks); gates apply.
  Else `Refs #N`; release `ready` or name blocker.
- `gh run rerun <id> --failed`, once for listed flake (cite run id). Repeat is a failure. 1 fix try/flake, then slice
  + follow-up (never weaker gate). Renovate fails 4+ times on one check: issue, stop-updating label, no hand
  push to `renovate/*`.
- Pre-land: read main's required checks once, no waiting; never wait for its merge run or image. Main red:
  first fix it. Land only the fix or with a listed flake and open fix. A merge that breaks main stops landing until
  fixed or reverted.
- Re-sync from main only for a conflict, a merged PR on the same files, a shared generated file or migration sequence,
  a `LOOP.md` hotspot or a ruleset needing up-to-date branches; never for unrelated main advances.
- Draft only a scratch or red-proof PR that never merges. Landing PRs ready; hold one (order, red proof, open stacked
  base) with `run-drive open --no-auto`, then `run-drive arm`.
- Hosted red proof (root): `gh workflow run red-proof.yml -f ref=<branch> -f package=<pkg>
  [-f run_pattern=<re>]` if present; else draft `<lane branch>-red-never-merge` titled `[never merge]`.
  Real PR ready (`--no-auto`); `arm` it once the red run fails for the right reason; close scratch PR, reap branch.
  Local runs are no proof where `LOOP.md` keeps tests in CI.

## Checkpoints

- `run-check folder --run <run folder>`; update `RESUME.md`. `AUTHORITY.md` (32 KiB): live rulings/numbered decisions (spent -> `AUTHORITY-HISTORY.md`).
  `LOG.md` (256 KiB); `state.json`. Coordinator: `lanes --nudge` before Orca mail.
- `scratch/`: briefs/artefacts. One `sweep.json`; after each landing run `run-check reap --run <run folder> --apply`.

## Questions

Proceed on reversible recommendations; log them and note in closeout. Park irreversible or destructive steps,
spend, credentials or missing approval in `PARKED.md` with recs; batch asks, carry on.

## Stop

Stop, say why: goal met, empty queue or 3h without merge.
- `run-check reap --run <run folder>` is a dry run; with `--apply` it removes merged worktrees. Close other PRs;
  List (`close --help`) or save branches:
  `<run folder>/patches/<repository folder name>/<branch with % and / percent-encoded>.patch`.
  `run-drive followups` (dedupe, `follow-up`, finding/branch/PR/unmet/priority).
- `CLOSEOUT.md` (~300w): `# Closeout: <repo> run-<YYYYMMDD>-<n>`, `protocol: v5`, `## Landed` (id/title),
  `## Parked`, `## Decisions needed`, `## Spend by role`. Justify kept branches/worktrees (expire 14d).
  Close: report size, release claims. Delete scratch, archive `codex/`. Reopen: timestamp old, keep authority, rewrite at stop.
- Check `ci-required:` once on final main with all merges. Green main proves no issue. If `LOOP.md` has no `ci-budget:`
  or `run-check ci-budget` differs by over 20%, update it in the closeout PR.
  `run-check close --run <run folder>` passes (`--repo <checkout>`, `--tracker-repo OWNER/REPO` if split).

## Gates

`<plugin root>/bin/run-check`: fix what one reports.
- No local pass replaces required CI. CI reuses identical-tree evidence. Pin `--match-head-commit`; no admin
  bypass/force push. Stage explicit paths; bound waits, no sleep loops. Never wait for CI before the next dispatch, PR
  or independent landing; wait only for red proof, open stacked base, repair log, deploy or stage proof, final `ci-required:`.
  One background `run-drive wait` per run (deadline: longest `ci-budget:` + 5m, max 60m;
  124: read state once, re-arm if pending), no per-PR polling; foreground waits under 10m. `UNATTENDED` blocks prompts.
- Root only: push/merge/deploy/ssh/issues. Lanes hold no creds; no secrets in cmds/logs/issues/PRs.
- `run-check land`: fresh review + root sign-off on wider allowlists, baselines/snapshots, skipped/deleted tests, `guarded-paths:`.
