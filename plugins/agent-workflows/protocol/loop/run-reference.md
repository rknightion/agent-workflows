# Run reference

## Start

`PLAN.md` lists lanes, files, checks and migration reservations; the run folder also holds `PARKED.md`,
`FOLLOWUPS.md` and `RESUME.md`. Only `run-coordinator status` writes `status.json`.
The CI budget (14-day p90) sets priority only.

Follow global claim rules: set the label, then comment `Claim:`. Public issues take the root UUID,
others lowercase `<owner/repo>:<run folder>`. Respect others' claims, visible lane or not.
Skip public claims unless the tools see a unique session UUID for the root.
If session variables overlap, set `AGENT_HARNESS` (`claude`, `claude-code`, `pi`, `codex`, `agy`; other harnesses
`AGENT_HARNESS=other`, so inherited IDs cannot claim or release public work).

## Refill

Each pass, read `run-coordinator ceiling --run <run folder>`; if unset, use the recorded launch cap.
The coordinator writes any override to `status.json`. A lower limit drains by attrition (never kill lanes: work is lost).
Raising it takes effect next refill. The runaway backstop is 50 for Claude and pi. The agy root enforces its ceiling.

A small finding (`reference/issues.md`) returned unfixed goes to its lane before its PR arms, or to the
next lane on those files. A small protocol
or tool fault gets its own small PR in that repository.
File other findings as returns arrive (catch up hourly or at refill, whichever is first):
`run-drive followups --run DIR --repo OWNER/REPO --return FILE`.
Run `run-drive next --run DIR --repo OWNER/REPO --ceiling N --json` on the tracker, with
`--building ISSUE` per builder (`-` for no issue) and `--live ISSUE` per other live issue
(see `--help`). Pick up to `free` runnable candidates. Before each spawn repeat with updated
builders and `--dispatch ISSUE` to recheck and claim. Spawn only issues returned in `dispatch`. Leave stale or disputed claims for the owner.
Qualify other trackers' issues; dispatch with that tracker as sole `--repo`.
After external changes use `--refresh`: discovery caches a tracker 30s, while dispatch and claims read live.

Log UTC and `live / ceiling / runnable / held_tasks` in `LOG.md` each pass:
`- 2030-01-01T12:30:00Z: refill live=3 / ceiling=6 / runnable=2 / held_tasks=1`. Explain holds (dependency, owner,
coordinator-owned, gate) or no runnable work. No dummy or duplicate lanes. Reuse the shortlist while it covers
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
When three or more lanes will work in one area, first have a `scout` write half a page in the run folder: the files
that matter, what calls them and the tests that cover them. Link it in those briefs only. A lane that finds or makes
a line untrue deletes it. Nobody maintains the note, and it goes with the run folder.
Name the skill files for the run's kind of work in the shared `Rules:` file, else the brief.
When a lane rewrites tests, its brief links `reference/test-rewrite.md`.
Return a fenced `lane-return` v3 block with `complete`, `candidate`, `partial`, `blocked` or `failed` and
`followups` (`title`, `finding`, `unmet`, `priority`, `refs`).

The brief names one owner per generator's inputs and outputs, who commits the generated files with the
first change. Where [focused proof](#proof) applies, give the lane the workflow and inputs to
return; the root starts the runs at publication. Return `candidate` while CI is owed.

Before a lane starts, reserve its migration number and fragments:
`run-drive reserve --run <run folder> --lane L --issue N --migration NNN --fragment F --base <sha> --predecessor <digest> --json`
(repeat `--fragment`). It refuses reserved ones but never reads the repository's migrations, so check those first. Log a reservation only from the command's output.

Format changed files in write mode and run light lint on changed files or packages only. Fix findings,
defer timeouts to CI. Bound generator batches. A lane may run the single narrowest test that proves its change.
Full suites, broad compiles and full-repo lint stay with hosted CI unless `local-gate:` requires them. Full `gate:`
once per head as required checks.

## Land

- Read main's required checks once, without waiting for its merge run or image. On red main fix it first. Land only the fix or with a listed flake and open fix. A merge that breaks main stops landing
  until fixed or reverted.
- `run-check land` needs review and root sign-off for wider allowlists, baselines, skipped or deleted tests
  and `guarded-paths:`. Honour any `mutation-gate:` (`command`, `timeout`, `min_score`, `zero_mutant_diff: pass`).
  Fix what the gates report. No local pass replaces required CI.
- Root inspects FAILs, guarded/high-risk diffs and review findings. Log FAILs. Skip clean CI+reviewer-passed
  diffs. Auth, secrets, privacy, migrations, deploy, release, shared interfaces and logic where a wrong answer
  can pass all need Codex. A reviewer lane never replaces a required Codex or owner verdict. Flag a missing
  verdict 10m after the head's required checks went green. Keep the hold.
- Include `Evidence:` with command and result. Use `Closes #N` when the merge meets the issue's main intent and
  link follow-ups for the rest; for less, `Refs #N` and release with the blocker. Keep private
  issue numbers off public PRs.
- Give run-drive `--run <run folder> --json`. Exit 0 means the command ran. Act on `needs_you` and `stalled`
  `clock` entries. Verbs: `status`, `open`, `sweep`, `arm`.
  Set `--reviewer codex` where required. `--no-auto` holds until `arm`. Hold only for a real dependency
  or human-decision gate. Target main, never merge into a stacked parent, so each change passes its own gates.
  `repair` disarms, pushes, answers (`--answers`) and requests review (or `repair-start`, `answer`,
  `repair-pushed`). `friction` logs to `FRICTION.jsonl` on request.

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
`[never merge]` when the check runs only on PRs. Open the real PR ready with `run-drive open --no-auto` for manual proof.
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
- `run-drive` asks Codex once for each new head with a meaningful change and records another writer's
  request instead of adding one. After a clear verdict it carries to the same diff itself. A small unguarded
  change waits in `needs_you` for you to run `carry-review` or `repair-pushed --ask`; drain lands the other
  lanes meanwhile ([rules](carry-review.md)). From the third request its notes prompt you to step back.
  It asks once more on the same head after an error reply or no reply ten minutes after the request.
  That retry counts toward nothing. Repair rounds have no cap. `--kind` only labels the ledger: `review`
  (default), `mechanical` for a repair that answers no finding (CI-only, lint, format, fixture, generated-file
  or rebase) or `cut-scope`. After six counted requests on one PR, a quota reply or a second failure it asks
  no more and reports for the operator: cut scope or park.
- Listed flake: `gh run rerun <id> --failed` once, citing the ID. Repeat is a failure:
  try one fix, then slice and file a follow-up. If Renovate fails four times on one check, file an issue
  and set the stop-updating label. Never push by hand to `renovate/*`: Renovate stops rebasing it.

## Waits

Dispatch, open PRs and land independent work without waiting for CI. Wait only for red proof, a real
dependency, repair log, deploy or stage proof, or final `ci-required:`. No sleep loops.
Start one background `run-drive drain --run <run folder> --timeout 4h --json` for open root PRs
and queued returns; held, comparator and repair PRs stay with the root. Never queue work awaiting
red proof, integration, root inspection or a dependency: drain would publish and arm it.

- Before dispatch make `scratch/drain/<lane>/` in the run folder with `PR.md` (Conventional Commit title
  on line one, then body) and `publish.json`:
  `{"worktree":"/absolute/lane","review":"Review: codex"}` (the default; `Review: none, <reason>` only where
  the review table allows). Only the root sets these. Dispatched proof adds a `proof` array of the four
  `--proof` strings. Optional: `"no_auto": true`
  (hold after publish until `run-drive arm`) and `"signed_off": "<reason>"` (signs off guarded paths on the
  published head only, never unseen findings or non-guarded refusals; an exact-head verdict is still required).
- The lane's last local step atomically renames its v3 return to `return.json` there, with
  `lane`, `worktree`, full `sha` (or a separate `Commit: <SHA>` line after the fenced block), and
  `status` of `candidate` (CI proof due) or `complete` (include `check` and `exit: 0`). Questions and
  failures go to the root.
- Drain checks HEAD, runs `publish`, watches review and checks, syncs a behind base (`sync-pr`),
  retries a cancelled required Actions run once and arms through the normal landing gate.
  It backs off on errors (`scratch/drain/errors.jsonl`), refusing a second copy. A lane your publish, repair or status
  holds waits a pass (reported after 10 minutes).
  Runs share GitHub's limits: these tools wait and retry for you. On `refused: rate-limited` run the same command again, never `gh`.
- For Orca mail pass the root's `--orca-run <id>` or `--terminal <handle>`; read
  `scratch/drain/info.jsonl` next pass. Questions and `HOLD` subjects wake with full bodies;
  failure, review finding and empty queue also wake. Act, then restart if work remains or, on deadline
  (124), if still pending.

Without drain use one background `run-drive wait` per run. Deadline is longest `ci-budget:`
plus 5m, maximum 60m. On 0 sweep, on 124 read state once and re-arm if pending.
Other checks: `wait-until --timeout <duration> --what "<what>" -- <test>` (0 met, 124 timeout,
3 unknown). In `sh -c '...'` a test that exits 2 on "not yet" gives 3. Keep foreground waits under 10m.

## Records

`state.json` `lifecycle` (history: `lifecycle.jsonl`) records per head hold reason and time, proof,
verdict, release; `armed.jsonl` has `arm_requested_at`, `arm_ack_at`. Delivery is merge time.

Keep `RESUME.md` under 12,000 bytes and `AUTHORITY.md` within 32 KiB, moving superseded rules to
`AUTHORITY-HISTORY.md`. Roll `LOG.md` at 256 KiB. Top level holds `state.json` and one `sweep.json`; working files go in `scratch/`. Check with `run-check folder --run <run folder>`.

The four ledgers are `published.jsonl`, `armed.jsonl`, `closed.jsonl`, `carry-log.jsonl` (one JSON object
per line): `repo`, `pr` (`issue` for a closed or released issue), `lane`, `at` (UTC), `returned_at` on publication,
`reason` on closure. Without full lane history save `sessions.json`: intervals of `lane`,
`started`, `ended` (UTC).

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
