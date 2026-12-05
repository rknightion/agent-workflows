# Runs

Protocol v5: one root (Claude Code, pi or agy, never Codex). Read `run-claude.md`, `run-pi.md` or `run-agy.md`.
Optional, at any time: a coordinator (`run-coordinator.md`).

## Start

Start on owner instruction while present. Read `AGENTS.md`, `LOOP.md`, named work or `label:ready`.
Ask one batch, recommendation first, for implied approvals (publishing, collectors, rollouts). Use `codex/run-<YYYYMMDD>-<n>/`:
- `AUTHORITY.md`: `# Authority: <repo> run-<YYYYMMDD>-<n>`, `protocol: v5`, `Root: <harness>`, exact answers and limits.
- `PLAN.md`: lanes, frozen seams, migration numbers, checks (flag wrong-answer-can-pass). `PARKED.md`, `FOLLOWUPS.md`,
  `RESUME.md` (under 12,000 bytes).

Over `ci-budget:` (`run-check ci-budget`, 14-day p90 of the required gate) first prove a CI speed-up. It sets priority only.

## Working

- `worker`: build; `senior`: seams/diagnosis/safety/wrong-answer-can-pass; fresh `reviewer`; `scout`: map.
  Give writers a worktree, branch `run-<YYYYMMDD>-<n>/<lane>`. Fetch base first; missing base returns `blocked`
  (root fixes base).
- Whole issues default: code, tests, self-check; name blocked criteria, build rest. Small briefs:
  repair, review, compose, scout. Overlap/order holds landing, not dispatch; stack if needed.
- Brief: goal, scope, check, return, barred cmds. Read files, fixtures, issues. Design/review: verbatim
  criteria, exclusions, deployment (`LOOP.md`/`AGENTS.md`: versions, data, restore, envs); ask if missing,
  never assume stricter. For pi, prepare a run-local `LANE.md` before dispatch; each brief gives its `Rules:` path.
- Return v3: `complete` (proved), `candidate` (CI owed), `partial`, `blocked`, `failed`.
  `followups`: `title`, `finding`, `unmet`, `priority` (`p1`-`p3`), `refs`.
- Fill to target; refill on return. <10m median build: small briefs. Local load never limits dispatch.
  pi: `run-pi.md`; others: no cap, write none into run files. Host trouble: pause heavy local work.
- Before push: format changed files in write mode and light lint changed files/packages only (e.g. `gofmt`,
  `prettier`, `oxlint`; no tests, compiles, full-repo lint or concurrency caps). Fix findings, defer timeouts to CI.
  Tests, builds and codegen stay in CI except `local-gate:` or files generated to commit (bounded batches), even if
  generation compiles. Full `gate:` once per head as required checks; without CI run the narrowest test that proves it.
- One status per open issue: `needs-triage`, `ready`, `queued`, `in-progress`, `blocked`, `blocked-upstream`,
  `needs-owner`; extras `p1`-`p3`, `follow-up`. Re-read; back off if held. Label before
  `Claim: <queued|in-progress> by <holder> at <UTC ISO 8601>` (labels never gate merges/evidence).
  Public holder: root's bare session UUID (save first, match on resume); else `<owner/repo>:<run folder name>`
  (lowercase GitHub origin) or session id.

## Land

- Judge intent/criteria in deployment (80/20); keep simple. Block material gaps, missing/false proof,
  supported-version bugs, security/auth, privacy, secrets, migrations, destructive/data-loss risks; else
  follow up. Name criterion/class; review cannot widen scope.
- Root reads diffs, logs FAILs. Two substantive repair rounds, one push each (batch CI and review fixes into
  one repair push); classify 2nd FAIL for owner/coordinator. Parked twice? Narrow non-blocking scope, land with
  follow-ups. Safety/correctness bugs: one senior retry, then `needs-owner`/follow-up.
- CI-only compatibility pushes do not count: never change accepted behaviour or weaken or remove a test,
  assertion or guard. Log the head and why in `LOG.md`; review or behaviour fixes count. Exact-head required checks.
  Record every skipped re-review with `run-drive carry-review`; [rules](carry-review.md). A sweep carry hint only
  suggests: check its kind and scope yourself.
- `run-check land`, `run-drive` (appendix). Review at open. Batch small related issues.
  Compose 3+ ready changes under ~50 lines on disjoint files; review together.
- Arm `gh pr merge <n> --auto --squash --match-head-commit <sha>` once the head is clear; GitHub waits for required
  checks. Clear: `Review: none`, or a clear verdict or carry on that exact head, and no hold. `--disable-auto` before
  pushing again. No verdict 10m after the head's required checks went green: a fresh `reviewer` on it counts (auth,
  secrets, privacy, migrations, deploy, release need a real verdict).
- Intent met: `Closes #N`, `Evidence:`, linked follow-ups (incl. unavailable live acceptance); gates apply.
  Else `Refs #N`; release to `ready` or name blocker.
- `gh run rerun <id> --failed`, once for listed flake (cite run id on issue). Repeat is a failure. One fix try
  for proved flakes, then cut slice with follow-up, not weaker gate. Renovate fails 4+ times on one check:
  issue, stop-updating label, no hand push to `renovate/*`.
- Before each landing read main's required checks once, no waiting; never wait for its merge run or image. Main red:
  first fix it. Land only the fix or with a listed flake and open fix. A merge that breaks main stops landing until
  fixed or reverted.
- Re-sync from main only for a conflict, a merged PR on the same files, a shared generated file or migration sequence,
  a `LOOP.md` hotspot or a ruleset needing up-to-date branches; never for unrelated main advances.
- Draft only a scratch or red-proof PR that never merges. Open every PR meant to land ready; hold one (order, red proof,
  open stacked base) with `run-drive open --no-auto`, then `run-drive arm`.
- Red proof runs in hosted CI, started by the root: `gh workflow run red-proof.yml -f ref=<branch> -f package=<pkg>
  [-f run_pattern=<re>]` if the repo has it, else a scratch draft PR `<lane branch>-red-never-merge` titled
  `[never merge]`. Open the real PR ready with `--no-auto`; `arm` it once the red run fails for the right reason, then
  close the scratch PR and delete its branch. Local runs are no proof where `LOOP.md` keeps tests in CI.

## Checkpoints

- `run-check folder --run <run folder>`; update `RESUME.md`. `AUTHORITY.md` (32 KiB): live rulings, numbered
  decisions (archive spent in `AUTHORITY-HISTORY.md`). `LOG.md` (256 KiB); `state.json`; `status.json` derived
  except questions/stage. Park in `PARKED.md`. Coordinator: read `lanes.json`; `run-coordinator lanes --nudge`
  before Orca mail.
- `scratch/`: briefs/artefacts. One `sweep.json`; after each landing run `run-check reap --run <run folder> --apply`.

## Questions

Proceed on reversible recommendations; log them and note in closeout. Park irreversible or destructive steps,
spend, credentials or missing approval in `PARKED.md` with recs. Ask in a batch; carry on.

## Stop

Goal met, queue empty or three hours without a merge: stop; say why.
- `run-check reap --run <run folder>` is a dry run; with `--apply` it removes merged worktrees. Close other PRs;
  list branches (`run-check close --help`) or save
  `<run folder>/patches/<repository folder name>/<branch with % and / percent-encoded>.patch`.
  Use `run-drive followups`: dedupe titles, label `follow-up`, finding/branch/PR/unmet ACs/priority.
- `CLOSEOUT.md` (~300w): `# Closeout: <repo> run-<YYYYMMDD>-<n>`, `protocol: v5`, `## Landed` (id/title),
  `## Parked`, `## Decisions needed`, `## Spend by role`. Retained branches/worktrees need reasons (14d expiry).
  Close reports size, releases claims; delete scratch, archive old `codex/`. On reopen timestamp old closeout,
  keep authority, rewrite at stop.
- Check `ci-required:` once on final main with all merges. Green main proves no issue. If `LOOP.md` has no `ci-budget:`
  or `run-check ci-budget` differs by over 20%, update it in the closeout PR.
  `run-check close --run <run folder>` passes (`--repo <checkout>`; `--tracker-repo OWNER/REPO` if separate).

## Gates

`<plugin root>/bin/run-check`: fix what one reports.
- No local pass replaces required CI. CI can reuse identical-tree evidence. Pin merge with `--match-head-commit`;
  no admin bypass or force push. Stage explicit paths; bound waits, no sleep loops. Never wait for CI before the next dispatch, PR
  or independent landing; wait only when the next step needs it: red proof, open stacked base, repair log, deploy or
  stage proof, final `ci-required:`. One background `run-drive wait` per run (deadline: longest `ci-budget:` + 5m, max
  60m; 124: read state once, re-arm if pending), no per-PR polling; foreground waits under 10m. `UNATTENDED` blocks prompts.
- Only root pushes, merges, deploys, uses ssh or writes issues. Lanes hold no creds; no secrets in cmds,
  logs, issues, PRs.
- `run-check land`: fresh review and root sign-off on wider allowlists, changed baselines/snapshots, skipped/deleted
  tests, `guarded-paths:`. Close checks ledger, worktrees, preservation, size.
