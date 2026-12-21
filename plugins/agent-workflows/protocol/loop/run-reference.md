# Run reference

## Start

List lanes, files, checks and any migration reservations in `PLAN.md`. Keep `PARKED.md`, `FOLLOWUPS.md`
and `RESUME.md` in the run folder. Only `run-coordinator status` writes `status.json`.
Record the owner's ceiling or mark 15 as default. A run may have fewer runnable tasks at launch.
The CI budget is the 14-day p90 and sets priority only.

Follow global claim rules. Set the label before commenting `Claim:`. Use the root UUID on public issues,
otherwise lowercase `<owner/repo>:<run folder>`. Respect other claims even if no local lane is visible.
Skip public claims unless the tools recognise a unique session UUID for the active root.
If session variables overlap, set `AGENT_HARNESS` (`claude`, `claude-code`, `pi` or
`codex`). Other harnesses set `AGENT_HARNESS=other` so inherited IDs cannot claim or release public work.

## Refill

Read `run-coordinator ceiling --run <run folder>` on each pass. If unset, use the recorded launch cap.
The coordinator writes any override to `status.json`. A lower limit drains by attrition; never kill lanes, which loses their work.
Raising it takes effect next refill. The runaway backstop is 50 for Claude and pi. The agy root enforces its ceiling.

Fix a small finding in this run: known cause, a few lines, proved by a check already due, no decision and no
new guarded path or shared interface (`reference/issues.md`). The lane that met it fixes it. If one comes back
in a return, resume that lane before its PR arms or add it to the next lane on those files. A small fault in the
protocol or its tools gets its own small PR in that repository.
File each return's other findings with `run-drive followups --run DIR --repo OWNER/REPO --return FILE`
as they arrive. Catch up hourly or at refill, whichever comes first.
Run `run-drive next --run DIR --repo OWNER/REPO --ceiling N --json` on the tracker, adding
`--building ISSUE` per builder (`-` for no issue) and `--live ISSUE` for each other live issue
(`run-drive next --help` lists the rest). Select up to `free` runnable candidates. Before each
spawn repeat with updated builders and `--dispatch ISSUE` to recheck and claim it. Spawn only
issues returned in `dispatch`. Leave stale or disputed claims for the owner.
Qualify issues from other trackers and dispatch with that tracker as the sole `--repo`.
Use `--refresh` after external changes: discovery reuses a tracker for 30 seconds, dispatch and claims read live state.

Log UTC and `live / ceiling / runnable / held_tasks` in `LOG.md` on each pass, for example
`- 2030-01-01T12:30:00Z: refill live=3 / ceiling=6 / runnable=2 / held_tasks=1`. Explain holds (dependency, owner,
coordinator-owned, gate) or no runnable work. No dummy or duplicate lanes. Reuse the shortlist while it covers
free slots. As it thins, line up independent work from the same pass while open PRs land.
Above six lanes per merge, combine scouting, building and integration in a whole-issue lane.
Local load never limits dispatch (API-bound). Keep load figures out of run files. Under pressure pause heavy
local work such as `local-gate:` or code generation.

## Lanes

Use a `worker` to build or compose, a `scout` to map, a `senior` for shared interfaces, diagnosis, safety
or escalation and a fresh `reviewer` only for guarded paths. Use a replacement only if resume is impossible
(context exhausted or escalation). A missing base means `blocked` until the root fixes it.

Give goal, scope, barred commands, check, expected return, verbatim criteria and supported deployment from
`LOOP.md` and `AGENTS.md`. Ask about missing assumptions and flag any you tighten.
Return a fenced `lane-return` v3 block with `complete`, `candidate`, `partial`, `blocked` or `failed` and
`followups` (`title`, `finding`, `unmet`, `priority`, `refs`).

Name one owner for each generator's inputs and outputs in the brief. That lane commits the matching
generated files with the first change. Where [focused proof](#proof) applies, give the lane the
workflow and inputs to return. The root starts the runs at publication. Return `candidate` while CI is owed.

Reserve a migration number and its fragments before the lane starts:
`run-drive reserve --run <run folder> --lane L --issue N --migration NNN --fragment F --base <sha> --predecessor <digest> --json`
(repeat `--fragment`). It refuses a number or fragment another reservation holds and never reads the repository's
own migrations, so check those first. Log a reservation only from the command's output.

Format changed files in write mode and run light lint on changed files or packages only. Fix findings,
defer timeouts to CI. Bound generator batches. A lane may run the single narrowest test that proves its change.
Full suites, broad compiles and full-repo lint stay with hosted CI unless `local-gate:` requires them. Full `gate:`
once per head as required checks.

## Land

- Read main's required checks once, without waiting for its merge run or image. On red main fix it
  first. Land only the fix or with a listed flake and open fix. A merge that breaks main stops landing
  until fixed or reverted.
- `run-check land` needs review and root sign-off for wider allowlists, baselines, skipped or deleted tests
  and `guarded-paths:`. Honour `mutation-gate:` when set (`command`, `timeout`, `min_score`, `zero_mutant_diff: pass`).
  Fix what the gates report. No local pass replaces required CI.
- Root inspects FAILs, guarded/high-risk diffs and review findings. Log FAILs. Skip clean CI+reviewer-passed
  diffs. Auth, secrets, privacy, migrations, deploy, release, shared interfaces and logic where a wrong answer
  can pass all need Codex. A reviewer lane never replaces a required Codex or owner verdict. Flag a missing
  verdict 10m after the head's required checks went green. Keep the hold.
- Include `Evidence:` with command and result. Use `Closes #N` when the merge meets the issue's main intent (about
  80%, only non-blocking work left) and link follow-ups for the rest. For less use `Refs #N` and release with the blocker. Keep private issue numbers off public PRs.
- Pass `--run <run folder> --json` to run-drive. Exit 0 means the command ran. Act on `needs_you` and
  `clock` entries marked `stalled`. Use `status`, `open` (title on line one of `PR.md`), `sweep` and `arm`.
  Set `--reviewer codex` explicitly where required. `--no-auto` holds until `arm`. Hold only for a real dependency
  or gate that needs a human decision. Target main, never merge into a stacked parent, so each change passes its own gates.
  Use `repair` for disarm, push, `--answers` and review request, or `repair-start`, `answer`, `repair-pushed`.
  `friction` logs to `FRICTION.jsonl` on request.

## Proof

For refactors and low-risk changes compare before and after. For red proof, take `base`, `comparator`,
`sha` (fix), `selector` (`package`, `run_pattern`) and `expected_failure` from the return.
Run the same selector on comparator and fix.
Follow the repository's dispatch line, for example
`gh workflow run red-proof.yml -f ref=<branch> -f package=<pkg> -f run_pattern=<re>`.
For focused workflows with matching selectors, dispatch by full SHA and pass
`--proof COMPARATOR_SHA RED_RUN_ID GREEN_RUN_ID "expected failure"` to `open` or `publish`.
Drain checks both checkouts and the literal failure in test output, then releases the proof hold
when the fix passes. Review waits clear on the exact-head verdict. A `sync-pr` base sync keeps the proof;
supply fresh runs after a repair. If drain cannot confirm the logs of finished runs, read both yourself, then
`run-drive arm --lane <lane> --signed-off "<what they prove>"` releases the hold. A pending run or a wrong conclusion still holds.
For other workflows check both job logs against the requested commits. Local runs are no proof where `LOOP.md` keeps tests in CI.

Draft only a scratch or red-proof PR that never merges. Use `<lane branch>-red-never-merge` titled
`[never merge]` when the check runs only on PRs. Open the real PR ready with `run-drive open --no-auto` for manual proof.
Clear the proof hold only when the comparator fails for the expected reason and the fix passes.
Then `run-drive arm` if clear, close the draft with job evidence and reap its branch.
Open other `<lane branch>-<kind>-never-merge` drafts through `run-drive` with the same title prefix and keep its ownership marker.
When sweep or drain observes the real merge it closes matching drafts at their recorded heads,
reaps the clean linked worktree and removes unchanged drain inputs. Check the reported exceptions.

## Repairs

- Resume the original lane in its existing worktree with the current PR head, failing job or thread
  and the relevant log excerpt. Preserve local changes and compare the local tip with that head.
  Keep the branch attached for the next repair. Reap after merge.
- Disable auto-merge before another push. Re-sync from main only for a conflict, a merged PR on the same
  files, a shared generated file or migration sequence, a `LOOP.md` hotspot or a ruleset needing up-to-date
  branches. A sweep carry hint only suggests eligibility. Check its
  kind and scope yourself. Required checks still apply on the exact new head.
- For a Codex finding start proof and fix lanes in parallel. Batch CI and review fixes into one repair push.
  Test the premise before round two. A mechanical fix must never change accepted behaviour or weaken
  or remove a test, assertion or guard. Log the head and why in `LOG.md`.
  After the second FAIL separate non-blocking scope into follow-ups. For safety issues keep the hold and allow
  one `senior` diagnosis to falsify shared premise, then repair until the six-request stop below.
- `run-drive` asks Codex once for each new head and records another writer's request instead of adding
  one. It asks once more on the same head after an error reply or no reply ten minutes after the request.
  That retry counts toward nothing. Repair rounds have no cap. `--kind` only labels the ledger: `review`
  (default), `mechanical` for a repair that answers no finding (CI-only, lint, format, fixture, generated-file
  or rebase) or `cut-scope`. After six counted requests on one PR, a quota reply or a second failure it asks
  no more and reports for the operator: cut scope or park.
- For a listed flake use `gh run rerun <id> --failed` once and cite the ID. Repeat is a failure.
  Try one fix, then slice and file a follow-up. If Renovate fails four times on one check, file an issue
  and set the stop-updating label. Never push by hand to `renovate/*`: Renovate then stops rebasing it.

## Waits

Dispatch, open PRs and land independent work without waiting for CI. Wait only for red proof, a real
dependency, repair log, deploy or stage proof, or final `ci-required:`. No sleep loops.
Start one background `run-drive drain --run <run folder> --timeout 4h --json`. It watches open root PRs
and queued returns. Leave held, comparator and repair PRs to the root. Never queue work still awaiting
red proof, integration, root inspection or a dependency: drain would publish and arm it.

- Before dispatch make `scratch/drain/<lane>/` inside the run. Write `PR.md` (Conventional Commit title
  on line one, then the publish body) and `publish.json`, e.g.
  `{"worktree":"/absolute/lane","review":"Review: codex"}`. Only the root sets these. Review defaults to
  Codex. For dispatched proof put the four `--proof` strings in a `proof` array. Use
  `Review: none, <reason>` only where the review table allows. Optional `"no_auto": true`
  holds after publish until `run-drive arm`; optional `"signed_off": "<reason>"` signs off guarded paths
  on the published head only (never unseen findings or non-guarded refusals) and still requires an
  exact-head review verdict.
- Have the lane atomically rename its v3 return to `return.json` there as its last local step. Include
  `lane`, `worktree`, full `sha` (or a separate `Commit: <SHA>` line after the fenced block), and
  `status` of `candidate` (CI proof due) or `complete` (include `check` and `exit: 0`). A question or
  failure goes to the root.
- The drain checks HEAD, runs `publish`, watches review and checks, refreshes a behind base with
  `sync-pr`, retries a cancelled required Actions run once and arms through the normal landing gate.
  It backs off on errors (`scratch/drain/errors.jsonl`) and refuses a second copy. A lane another call
  holds (your own publish, repair or status) waits for the next pass; drain reports it after 5 minutes.
  It reports a focused proof log it cannot confirm: see Proof for `arm --signed-off`.
- To receive Orca mail pass the root's `--orca-run <id>` or `--terminal <handle>`. Read
  `scratch/drain/info.jsonl` next pass. Questions and subjects starting with `HOLD` wake with full bodies.
  Other wakes are failure, review finding and empty queue. Act on the result, then restart if work remains.
  On deadline (124) re-arm if still pending.

If drain is unavailable, use one background `run-drive wait` per run. Deadline is longest `ci-budget:`
plus 5m, maximum 60m. On 0 sweep, on 124 read state once and re-arm if pending.
For other checks use `wait-until --timeout <duration> --what "<what>" -- <test>` (0 met, 124 timeout,
3 unknown). In `sh -c '...'` a test that exits 2 on "not yet" gives 3. Keep foreground waits under 10m.

## Records

Read a PR's `lifecycle` in `state.json` (history in `lifecycle.jsonl`): each head records its hold reason and
time, proof, verdict and release. `armed.jsonl` includes `arm_requested_at` and `arm_ack_at`. Use the actual merge
time for delivery.

Keep `RESUME.md` under 12,000 bytes. `AUTHORITY.md` holds 32 KiB, superseded rules go to
`AUTHORITY-HISTORY.md`. Roll `LOG.md` at 256 KiB. Keep `state.json` and one `sweep.json` at the top level.
Put working files in `scratch/`. Check `run-check folder --run <run folder>`.

Append one JSON object per line to `published.jsonl`, `armed.jsonl`, `closed.jsonl` and `carry-log.jsonl`.
Include `repo`, `pr`, `lane` and `at` in UTC, plus `returned_at` on publication and `reason` on closure.
Use `issue` in place of `pr` for a closed or released issue. Where lane history is absent or capped, save
`sessions.json` as an array of intervals with `lane`, `started` and `ended` in UTC.

## Stop

- `run-check reap --run <run folder>` is a dry run. With `--apply` it removes clean merged worktrees and deletes
  this run's closed scratch branches (and PR-less `*-never-merge` branches whose parent lane PR is merged or
  closed) from origin with a lease on each checked tip.
  Leave locked, dirty or unmerged work in place and report it. Close other PRs. Closeout blocks an
  open scratch PR for a landed lane. Rerun close after the UTC expiry date to reap expired evidence.
  List retained work per `close --help` or save
  `<run folder>/patches/<repository folder name>/<branch with % and / percent-encoded>.patch`.
- Before closeout go through the follow-ups this run filed. Land the small ones and close them.
- In about 300 words cover `## Landed`, `## Parked`, `## Decisions needed`, `## Spend by role`.
  Justify holds (3d max), link CI, report size and clear the run's scratch files.
- Check `ci-required:` once on final main with all merges. Green main proves no issue.
  If `LOOP.md` has no `ci-budget:` or `run-check ci-budget` differs by over 20%, update it in the closeout PR.
  Pass `--repo` and `--tracker-repo OWNER/REPO` to close if split.
- After close run `run-check census --run <run folder>` for the CSV and summary. Record causes of missed
  targets in the closeout per `census --help`, then rerun until reconciled. Archive `codex/`. On reopening timestamp the old closeout
  and keep authority.
