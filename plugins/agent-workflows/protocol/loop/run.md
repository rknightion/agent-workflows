# Runs

Protocol v5: one root (Claude Code, pi or agy, never Codex). Read `run-claude.md`, `run-pi.md` or `run-agy.md`.
Optional, at any time: a coordinator (`run-coordinator.md`).

## Start

Start on the owner's instruction while they are present. Read `AGENTS.md`, `LOOP.md` and named work or `label:ready`.
Ask one batch, recommendation first, for implied approvals (publishing, collectors, rollouts). Create or use `codex/run-<YYYYMMDD>-<n>/`:
- `AUTHORITY.md`: `# Authority: <repo> run-<YYYYMMDD>-<n>`, `protocol: v5`, `Root: <harness>`, exact answers and limits.
- `PLAN.md`: lanes, frozen seams, migration numbers, checks (flag wrong-answer-can-pass). `PARKED.md`, `FOLLOWUPS.md`,
  `RESUME.md` (under 12,000 bytes).

Over `ci-budget:` first prove a CI speed-up (7-day PR CI median, SQL in the private tracker procedure document). It sets priority only.

## Working

- `worker`: build; `senior`: seams, diagnosis, safety or wrong-answer-can-pass; fresh `reviewer`; `scout`: map.
  Give writers a worktree and branch `run-<YYYYMMDD>-<n>/<lane>`. Fetch base before dispatch. Missing base:
  return `blocked`; root fixes the base, not the brief.
- Default to whole issues: code, tests, self-check. Name blocked criteria; build the rest. Smaller briefs:
  repair, review, compose, scout. Overlap or order holds landing, not dispatch; stack if needed.
- Brief: goal, scope, check, return, barred commands. Read files, fixtures and issues. Design/review: verbatim
  criteria, exclusions, deployment (`LOOP.md` or `AGENTS.md`: versions, data, restore, environments). Ask if missing;
  do not assume stricter conditions. For pi, prepare a run-local `LANE.md` before dispatch; each brief gives its `Rules:` path.
- Return v3 evidence and decisions: `complete` (proved), `candidate` (CI proof owed), `partial` (work left),
  `blocked` (needs root), `failed`. `followups`: `title`, `finding`, `unmet` (AC list), `priority` (`p1`-`p3`), `refs` (issues).
- Fill to target; refill on return. Median build <10m suggests small briefs. Local load never limits dispatch.
  pi: `run-pi.md`; others: no cap, write none into run files. Host trouble: pause heavy local work only.
- Before push: format changed files in write mode and light lint changed files/packages (`LOOP.md` or `just`).
  Use available language servers. Brief these timed checks; fix own findings, defer timeouts to CI.
  Tests, builds and codegen stay in CI except `local-gate:` or files generated to commit (bounded batches).
  Full `gate:` once per head as required checks. Without CI run the narrowest test that proves it.
- One status per open GitHub issue: `needs-triage`, `ready`, `queued`, `in-progress`, `blocked` (named wait),
  `blocked-upstream` (linked wait), `needs-owner` (decision). Extras: `p1`-`p3`, `follow-up`. Re-read; back off if held.
  Label before `Claim: <queued|in-progress> by <holder> at <UTC ISO 8601>`. Labels do not gate merges or evidence.
  Public run holder: root's bare catalogue session UUID; save first, match prior IDs on resume.
  Else `<owner/repo>:<run folder name>` (lowercase run GitHub origin) or session id.

## Land

- Judge intent and criteria in the deployment (80/20, not a quota). Keep the design simple.
  Block material gaps, false or missing proof, supported-version defects, security (authentication and authorisation),
  privacy, secrets, migrations, destructive actions and data loss. Doubt here holds; otherwise follow up.
  Name the criterion or class; review cannot widen scope.
- Root reads diffs, triages and logs each FAIL. Two substantive repair rounds, one push each. Classify second FAIL
  for owner/coordinator. Parked twice? Check intent; narrow non-blocking scope or criteria, land with follow-ups.
  Real in-scope safety/correctness defects get one different senior attempt, then `needs-owner` or follow-up.
- CI-only compatibility pushes do not count: never change accepted behaviour or weaken or remove a test,
  assertion or guard. Log the head and why in `LOG.md`; review or behaviour fixes count. Exact-head required checks.
  Record every skipped re-review with `run-drive carry-review`; see `reference/review.md`.
- `run-check land`, `run-drive` (appendix), `reference/review.md`. Review at open. Batch small related issues.
  Compose 3+ ready changes under ~50 lines on disjoint files; review together.
- Intent met: `Closes #N`, `Evidence:` and linked follow-ups (including unavailable live acceptance). Gates still
  apply. Otherwise `Refs #N`; release to `ready` or name the blocker.
- `gh run rerun <id> --failed`, once for a listed flake; cite run id on issue. Repeat is a failure. One fix try
  for proved flakes, then cut the slice with a follow-up, not a weaker gate. Renovate fails 4+ times on one check:
  issue, stop-updating label, no hand push to `renovate/*`.
- Main red: first fix it. Land only the fix or with a listed flake and open fix. A merge that breaks main stops
  landing until fixed or reverted.
- Red-proof drafts (test-only on old code) and scratch drafts (one hosted experiment): no secrets. Close unmerged
  after lane return. Delete branches with scratch.

## Checkpoints

- `run-check folder --run <run folder>`; update `RESUME.md`. `AUTHORITY.md` (32 KiB): live rulings, numbered
  coordinator decisions; archive spent ones in `AUTHORITY-HISTORY.md`. `LOG.md` (256 KiB): reasons and links.
  PR/CI: `state.json`; derived: `status.json` except questions/stage. Park only in `PARKED.md`.
  Coordinator: read `lanes.json` on wake; use `run-coordinator lanes --nudge` before Orca mail.
- `scratch/`: briefs and artefacts. One `sweep.json`; after each landing run `run-check reap --run <run folder> --apply`.

## Questions

Proceed on reversible recommendations; log them and note in closeout. Park irreversible or destructive steps,
spend, credentials or missing approval in `PARKED.md` with recommendations. Ask in a batch; carry on.

## Stop

Goal met, queue empty or three hours without a merge: stop; say why.
- `run-check reap --run <run folder>` is a dry run; with `--apply` it removes merged worktrees. Close other PRs.
  List branches (`run-check close --help`) or save
  `<run folder>/patches/<repository folder name>/<branch with % and / percent-encoded>.patch`.
  Root uses `run-drive followups`: dedupe titles, label `follow-up`, include finding, branch, PR, unmet ACs, priority.
- `CLOSEOUT.md` (~300 words): `# Closeout: <repo> run-<YYYYMMDD>-<n>`, `protocol: v5`, `## Landed` (id/title),
  `## Parked`, `## Decisions needed`, `## Spend by role`. Retained branches/worktrees need reasons; expire at 14 days
  unless renewed. Close reports size and releases claims. Delete scratch, archive non-live `codex/` material.
  On reopen timestamp old closeout; keep authority, rewrite closeout at stop.
- Check `ci-required:` once on final main with all merges. Green main proves no issue.
  `run-check close --run <run folder>` passes (`--repo <checkout>`; `--tracker-repo OWNER/REPO` if separate).

## Gates

`<plugin root>/bin/run-check`: fix what one reports.
- No local pass replaces required CI. CI can reuse identical-tree evidence. Pin merge with `--match-head-commit`;
  no admin bypass or force push. Stage explicit paths; bound waits, no sleep loops. `UNATTENDED` blocks prompts.
- Only root pushes, merges, deploys, uses ssh or writes issues. Lanes hold no credentials. No secrets in commands,
  logs, issues or PRs.
- `run-check land`: fresh review and root sign-off on wider allowlists, changed baselines/snapshots, skipped/deleted
  tests and `guarded-paths:`. Close checks ledger, worktrees, preservation and folder size.
