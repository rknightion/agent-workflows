# Run reference

## Start

`PLAN.md` lists lanes, files, checks and migration reservations; the run folder also holds `PARKED.md`,
`FOLLOWUPS.md` and `RESUME.md`. Only `run-coordinator status` writes `status.json`.
`ci-budget:` (14-day p90) is information only and supplies the default `run-drive wait` deadline; it never fails a lane, holds a landing or starts tuning work inside a run.

Follow global claim rules: set the label, then comment `Claim:`. Public issues take the root UUID,
others lowercase `<owner/repo>:<run folder>`. Respect others' claims, visible lane or not.
Skip public claims unless the tools see a unique session UUID for the root.
If session variables overlap, set `AGENT_HARNESS` (`claude`, `claude-code`, `pi`, `codex`, `agy`; other harnesses
`AGENT_HARNESS=other`, so inherited IDs cannot claim or release public work).

## Refill

Each pass, read `run-coordinator ceiling --run <run folder>`; if unset, use the recorded launch cap.
The coordinator writes any override to `status.json`. A lower limit drains by attrition (never kill lanes: work is lost).
Raising it takes effect next refill. The runaway backstop is 50 for Claude and pi. The agy root enforces its ceiling.

A small finding returned unfixed goes to its lane before arming, or the
next lane on those files; a small protocol or tool fault gets its own small PR in that repo.
File other findings as returns arrive (hourly or at refill):
`run-drive followups --run DIR --repo OWNER/REPO --return FILE`.
Run `run-drive next --run DIR --repo OWNER/REPO --ceiling N --json` (`--building ISSUE` per builder,
`-` for none; `--live ISSUE` per other live issue; see `--help`). Pick up to `free` runnable
candidates; before each spawn repeat with updated builders and `--dispatch ISSUE` to recheck and claim.
Spawn only issues in `dispatch`. Leave stale or disputed claims for the owner.
Qualify other trackers' issues; dispatch with that tracker as sole `--repo`.
After external changes use `--refresh` (discovery caches 30s; dispatch and claims read live).

`run-drive next` appends the UTC `live / ceiling / runnable / held_tasks` refill line to `LOG.md`
(checking `scratch/plan/queue.json` per-repo conflicts, `after` and live claims when present).
Log exceptions only by hand. Explain holds (dependency, owner, coordinator-owned, gate) or no runnable work. No dummy or duplicate lanes. Reuse the shortlist while it covers
free slots.
Above six lanes per merge, combine scouting, building and integration in a whole-issue lane.
Local load never limits dispatch (API-bound). Keep load figures out of run files; under pressure pause heavy
local work (`local-gate:`, code generation).

## Lanes

Roles: `worker` builds or composes, `scout` maps, `senior` takes shared interfaces, diagnosis, safety
or escalation, a fresh `reviewer` only guarded paths. Use a replacement only if resume is impossible (context exhausted or escalation). A missing base is `blocked` until the root fixes it.

Give goal, scope, barred commands, check, expected return, verbatim criteria and supported deployment
(`LOOP.md`, `AGENTS.md`). Ask about missing assumptions; flag tightened ones.
If a change alters something another part reads (API reply, event name, generated file, setting, stored value),
name its writer and every reader, and give a check that runs from one to the other.
When 3+ lanes share an area, first have a `scout` write a half-page map in the run folder (key files,
callers, tests), linked there only; delete untrue lines.
Name the skill files for the run's work in `Rules:`, else the brief.
For test rewrites, link the owner's test-rewrite guidance, if available.
Return fenced `lane-return` v3 (`complete`, `candidate`, `partial`, `blocked`, `failed`, `sha`,
`followups`: `title`, `finding`, `unmet`, `priority`, `refs`). For a reviewer, `status` says whether the review finished (`complete` for PASS/FAIL); `verdict` is separate.

Name one owner per generator's inputs/outputs to commit generated files with the first change.
Where [focused proof](#proof) applies, give workflow and inputs; root dispatches at publication.
Return `candidate` while CI is owed.

Before a lane starts, reserve its migration number and fragments:
`run-drive reserve --run <run folder> --lane L --issue N --migration NNN --fragment F --base <sha> --predecessor <digest> --json`
(repeat `--fragment`). It refuses reserved ones but never reads the repository's migrations, so check those first. Log a reservation only from the command's output.

Format changed files in write mode and run light lint on changed files or packages only. Fix findings,
defer timeouts to CI. Bound generator batches. Run the narrowest test for the change, never a full suite,
unless `LOOP.md` says hosted only. Full suites, broad compiles and full-repo lint stay with hosted CI unless
`local-gate:` requires them. Full `gate:` once per head as required checks.

## Land

- Read main's required checks once, without waiting for its merge run or image (ignore optional checks and dispatched proof runs). On red main fix it first. Land only the fix or with a listed flake and open fix. A merge that breaks main stops landing
  until fixed or reverted: mark one owned repair PR with `--main-repair` (`open`/`publish`/`arm` or `publish.json`); it still passes its own required checks and required verdict while ordinary PRs stay held and proof comparisons run.
- `run-check land` needs review and root sign-off for wider allowlists, baselines, skipped or deleted tests
  and `guarded-paths:`. Honour any `mutation-gate:` (`command`, `timeout`, `min_score`, `zero_mutant_diff: pass`).
  Fix what the gates report. No local pass replaces required CI.
- Root inspects FAILs, guarded/high-risk diffs and review findings. Log FAILs. Skip clean CI+reviewer-passed
  diffs. Guarded paths, authentication, authorisation, secrets, redaction, migrations/destructive data, and
  release and signing always need Codex. A reviewer lane never replaces a required Codex or owner verdict. Flag a
  missing verdict 10m after the head's required checks went green. Keep the hold.
- Include `Evidence:` with command and result. Use `Closes #N` when the merge meets the issue's main intent and
  link follow-ups for the rest; for less, `Refs #N` and release with the blocker. Keep private
  issue numbers off public PRs.
- Give run-drive `--run <run folder> --json` (exit 0 ran; act on `needs_you` and `stalled` `clock`).
  Verbs: `status`, `open`, `publish`, `sweep`, `arm`, `repair` (`--answers` or `repair-start`, `repair-cancel`,
  `answer`, `repair-pushed`). `Review: auto` is default (`--reviewer codex`
  forces Codex); `publish` takes `--signed-off` and arms once review allows. `--hold REASON` (`proof`,
  `stack`, `deploy`, `live-check`, `owner`, optional `: <clears>`) holds until `arm`; bare `--no-auto` is
  refused. Target main, never merge into a stacked parent. `run-drive`, `run-check`, `run-coordinator`
  write `FRICTION.jsonl` automatically on refusals, waits and usage errors (cause codes, no secrets/raw args);
  lanes and root write nothing by hand (skip `friction`).

## Proof

For refactors and low-risk changes compare before and after. For red proof, take `base`, `comparator`,
`sha` (fix), `selector` (`package`, `run_pattern`), `expected_failure` from the return.
Run one selector on both comparator and fix, following the repository's dispatch line, e.g.
`gh workflow run red-proof.yml -f ref=<branch> -f package=<pkg> -f run_pattern=<re>`.
Focused workflows with matching selectors: dispatch by full SHA, passing
`--proof COMPARATOR_SHA RED_RUN_ID GREEN_RUN_ID "expected failure"` to `open` or `publish`.
Drain checks both checkouts and the literal failure output, releasing the proof hold when the fix
passes; review waits clear on the exact-head verdict. A `sync-pr` base sync keeps the proof; a repair needs fresh runs. If drain cannot confirm finished runs' logs, read both, then release with
`run-drive arm --lane <lane> --signed-off "<what they prove>"`. A pending run or wrong conclusion still holds.
Other workflows: check both job logs against the requested commits. Local runs are no proof where `LOOP.md` keeps tests in CI.

Draft only a scratch or red-proof PR that never merges. Use `<lane branch>-red-never-merge` titled
`[never merge]` when the check runs only on PRs. Open the real PR ready with `run-drive open --hold proof` for manual proof.
Clear the proof hold only when the comparator fails for the expected reason and the fix passes.
Then `run-drive arm` if clear, close the draft with job evidence and reap its branch.
Open other never-merge drafts through `run-drive`, titled the same way, and keep its ownership marker.
At the real merge, sweep or drain closes matching drafts at recorded heads, reaps the clean linked
worktree and removes unchanged drain inputs; check reported exceptions.

## Repairs

- Resume with the current PR head, failing job or thread and log excerpt. Preserve local changes;
  compare the local tip with that head.
- Disarm with `repair-start` before pushing by hand. A merge queue lands the head it took and loses a later push:
  sweep and drain then report the merged head, or that it is unverified.
  Repair a PR the queue dropped, or `arm` it to retry that head. Re-sync from main only for a conflict, a merged PR on the same
  files, a shared generated file or migration sequence, a `LOOP.md` hotspot or a ruleset needing up-to-date
  branches. A sweep carry hint only suggests eligibility. Check its kind and scope yourself. Required checks still apply on the exact new head.
- Run proof and fix lanes for a Codex finding in parallel. Batch CI and review fixes into one repair push.
  Test the premise before round two. A mechanical fix must never change accepted behaviour or weaken
  or remove a test, assertion or guard. Log the head and why in `LOG.md`.
  After the second FAIL move non-blocking scope to follow-ups. For safety issues keep the hold and allow
  one `senior` diagnosis to falsify shared premise, then repair until the six-request stop below.
- `run-drive` asks Codex once per head and records another writer's request instead of adding one.
  After a clear verdict it auto-carries an identical diff or <=50 safe lines; after findings it asks
  ([rules](carry-review.md)). Notes from request 3 prompt stepping back.
  It retries once on the same head after an error reply or no reply ten minutes after the request.
  That retry counts toward nothing. Repair rounds have no cap. `--kind` only labels the ledger: `review`
  (default), `mechanical` (CI, lint, format, fixture, generated-file or rebase) or `cut-scope`.
  After six counted requests on one PR, a quota reply or a second failure it asks no more: cut scope or park.
- Listed flake: `gh run rerun <id> --failed` once, citing the ID. Repeat is a failure:
  try one fix, then slice and file a follow-up. If Renovate fails four times on one check, file an issue
  and set the stop-updating label. Never push by hand to `renovate/*`: Renovate stops rebasing it.

## Waits

Dispatch, open PRs and land independent work without waiting for CI. Wait only for red proof, a real
dependency, repair log, deploy or stage proof, or final `ci-required:`. No sleep loops.
Start one background `run-drive drain --run <run folder> --timeout 4h --json` (or the harness appendix's
shorter timeout) for open root PRs and queued returns; held, comparator and repair PRs stay with the root. Never queue work awaiting
red proof, integration, root inspection or a dependency: drain would publish and arm it.

- Before dispatch create `scratch/drain/<lane>/` with `PR.md` (Conventional Commit title on line one,
  then body) and `publish.json`: `{"worktree":"/absolute/lane"}` (`review` defaults to `Review: auto`;
  override `"Review: codex"` or `"Review: none, <reason>"`). Root only. Optional: `proof` (four
  `--proof` strings), `"hold": "<reason>"` (until `arm`), `"signed_off": "<reason>"` (guarded paths;
  exact-head verdict still required), `"main_repair": true`.
- The lane atomically renames its v3 return to `return.json` there (`lane`, `worktree`, full `sha`
  or trailing `Commit: <SHA>`, `status` `candidate` or `complete` with `check` and `exit: 0`).
  Questions and failures go to the root.
- Drain polls local returns ~5s (publishes new work only; GitHub reads stay on schedule),
  publishing repos in parallel (one per repo) and deduplicating restarts. Scheduled passes check
  review/CI, sync bases (`sync-pr`), rerun a cancelled required check once, arm via the landing gate,
  watch main's required checks after each merge (naming the first bad PR and one owned repair on
  failure, not one per lane) and write dated `sweep.json`. Errors back off (`scratch/drain/errors.jsonl`);
  a second copy is refused; busy lanes defer (10m). On `refused: rate-limited` retry the command, never `gh`.
- Pass `--orca-run <id>` or `--terminal <handle>` for Orca mail (`scratch/drain/info.jsonl`).
  Questions and `HOLD` wake with full bodies; failure/review wakes list all `actionable` lanes
  (reason, head, next condition) beside primary fields. Batch ready releases and independent repairs.
  Held-only PRs report `held` (not `empty`), and with a mailbox keep listening until deadline (124).

Without drain use one background `run-drive wait` per run. Deadline is longest `ci-budget:`
plus 5m, maximum 60m. On 0 sweep, on 124 read state once and re-arm if pending.
Other checks: `wait-until --timeout <duration> --what "<what>" -- <test>` (0 met, 124 timeout,
3 unknown). In `sh -c '...'` a test that exits 2 on "not yet" gives 3. Keep foreground waits under 10m.

## Records

`state.json` `lifecycle` (`lifecycle.jsonl`) records per-head hold, proof, verdict, release;
`armed.jsonl` logs `arm_requested_at`, `arm_ack_at`; `published.jsonl` and `state.json` log
`arrived_at`, `ready_at`, `opening_started_at`, `opened_at`. Delivery is merge time.

Keep `RESUME.md` and `CHECKPOINT.md` under 12,000 bytes, `AUTHORITY.md` within 32 KiB (superseded rules in
`AUTHORITY-HISTORY.md`), and roll `LOG.md` at 256 KiB. Top level holds `state.json`, `CHECKPOINT.md` and one
`sweep.json`; working files go in `scratch/`. Check with `run-check folder --run <run folder>`.

Ledgers (`published.jsonl`, `armed.jsonl`, `closed.jsonl`, `carry-log.jsonl`; JSONL):
`repo`, `pr` (`issue` for closed/released), `lane`, `at` (UTC), `returned_at` on publication, `reason` on closure.
Without full lane history save `sessions.json`: intervals of `lane`, `started`, `ended` (UTC).

## Stop

- `run-check reap --run <run folder>` is a dry run. With `--apply` it removes clean merged worktrees and deletes
  from origin, leased on each checked tip, this run's closed scratch branches and PR-less `*-never-merge`
  branches whose parent lane PR is merged or closed. It finds branches named after the run folder. For a pi root's
  allocated prefixes, also after a resume, run it once with `--prefix` for each.
  Leave and report locked, dirty or unmerged work. Close other PRs; an open scratch PR for a landed lane
  blocks closeout. Rerun close after the UTC expiry date to reap expired evidence.
  List retained work per `close --help` or save `<run folder>/patches/<repository folder name>/<branch with % and / percent-encoded>.patch`.
- Before closeout land and close the small follow-ups this run filed.
- Closeout, about 300 words: `## Landed`, `## Parked`, `## Decisions needed`, `## Spend by role`.
  Justify holds (3d max), link CI, report size; clear run scratch.
- Check `ci-required:` once on final main with all merges. Green main proves no issue.
  If `LOOP.md` has no `ci-budget:` or `run-check ci-budget` differs by over 20%, update it in the closeout PR.
  With a separate tracker repository give close `--repo` and `--tracker-repo OWNER/REPO`.
- After close run `run-check census --run <run folder>` (CSV and summary). Record missed-target causes
  in the closeout (`census --help`), rerunning until reconciled. Archive `codex/`. On reopening timestamp the old closeout
  and keep authority.
