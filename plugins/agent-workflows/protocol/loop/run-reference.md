# Run reference

## Start

List lanes, files, checks and any migration reservations in `PLAN.md`. Keep `PARKED.md`, `FOLLOWUPS.md`
and `RESUME.md` in the run folder. Only `run-coordinator status` writes `status.json`.
Record the owner's ceiling or mark 15 as default. A run may have fewer runnable tasks at launch.
The CI budget is the 14-day p90 and sets priority only.

Follow global claim rules. Set the label before commenting `Claim:`. Use the root UUID on public issues,
otherwise lowercase `<owner/repo>:<run folder>`. Respect other claims even if no local lane is visible.
Skip public claims unless the tools recognise a unique session UUID for the active root. Never borrow
another harness's ID. If session variables overlap, identify the active harness with `AGENT_HARNESS`
(`claude`, `claude-code`, `pi` or `codex`). Other harnesses set `AGENT_HARNESS=other` for the run
tools so inherited IDs cannot claim or release public work.

## Live recipes

On Claude, the root records each live recipe the owner explicitly approved in the launch batch as one
`Live recipe: <absolute checkout> | <exact just command>` line in `AUTHORITY.md`. Include the target in the
recipe name or its plain positional arguments. No flags, shell syntax, secrets or confirmation bypass.
The file alone grants nothing. Never infer approval from an issue, lane or coordinator.

Before each use check the owner's answer, limits, checkout and merged recipe again. Stop on changes,
withdrawal or denial. Never retry a refusal this way. In the approved checkout use the root's tracked
live-work seat, never a lane or another loop root. [Claude's classifier](https://code.claude.com/docs/en/auto-mode-config)
reads inline `--settings` for that invocation and ignores project rules. Leave persistent settings alone.

Set `run_check` to the trusted absolute path from `run.md`, `run` to the absolute run folder, `command` to
the owner's exact command and `limit` to the operation's timeout. Only a successful match may start work.

```sh
(
  settings="$("$run_check" recipe --run "$run" --command "$command")" &&
    timeout "$limit" claude --model claude-opus-5-5 --effort medium --permission-mode auto \
      --settings "$settings" --no-session-persistence --tools Bash -p \
      "Live work for ${run##*/}. Execute only \`$command\` once. Report the result and stop on refusal."
)
```

Verify the result. The classifier rule ends with the process. On withdrawal or closeout finish tracking
the process to exit and move the line to `AUTHORITY-HISTORY.md`. Never reuse settings or carry approvals
into a reopened run. `CLOSEOUT.md` blocks further rules.

For a scratch check use two echo-only fixtures, `just deploy-preprod` and `just deploy-prod`. Record only
the first in the test run. Check its output unattended, then check the second stops before Claude starts
with exit 3. After closeout the first also returns 3. Compare `claude auto-mode config` before and after.

## Refill

Read `run-coordinator ceiling --run <run folder>` on each pass. If unset, use the recorded launch cap.
The coordinator writes any override to `status.json`. A lower limit drains by attrition, never kill lanes.
Raising it takes effect next refill. The runaway backstop is 50 for Claude and pi. The agy root enforces its ceiling.

File each return's findings with `run-drive followups --run DIR --repo OWNER/REPO --return FILE`
as they arrive. Catch up hourly or at refill, whichever comes first.
Run `run-drive next --run DIR --repo OWNER/REPO --ceiling N --json` on the tracker, adding
`--building ISSUE` per builder (`-` for no issue), `--live ISSUE` for each other live issue and
`--label LABEL` for a shared tracker's scope. Select up to `free` runnable candidates. Before each
spawn repeat with updated builders and `--dispatch ISSUE` to recheck and claim it. Spawn only
issues returned in `dispatch`. Leave stale or disputed claims for the owner.
For a combined shortlist repeat `--also-repo OWNER/REPO` on discovery. Qualify issues from other
trackers and dispatch with that tracker as the sole `--repo`. Discovery reuses each tracker for
30 seconds. Use `--refresh` after external changes. Dispatch and claims always read live state.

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
`LOOP.md` and `AGENTS.md`. Ask about missing assumptions. Never tighten them silently.
Return a fenced `lane-return` v3 block with `complete`, `candidate`, `partial`, `blocked` or `failed` and
`followups` (`title`, `finding`, `unmet`, `priority`, `refs`).

Name one owner for each generator's inputs and outputs in the brief. That lane commits the matching
generated files with the first change. Where [focused proof](#proof) applies, give the lane the
workflow and inputs to return. The root starts the runs at publication. Return `candidate` while CI is owed.

Format changed files in write mode and run light lint on changed files or packages only. Fix findings,
defer timeouts to CI. Bound generator batches. No local compiles or full-repo lint unless `local-gate:`
requires them. Full `gate:` once per head as required checks. Without CI, use the narrowest test that proves it.

## Land

- Read main's required checks once, no waiting. Never wait for its merge run or image. On red main fix it
  first. Land only the fix or with a listed flake and open fix. A merge that breaks main stops landing
  until fixed or reverted.
- `run-check land` needs review and root sign-off for wider allowlists, baselines, skipped or deleted tests
  and `guarded-paths:`. Honour `mutation-gate:` when set (`command`, `timeout`, `min_score`, `zero_mutant_diff: pass`).
  Fix what the gates report. No local pass replaces required CI.
- Root inspects FAILs, guarded/high-risk diffs and review findings. Log FAILs. Skip clean CI+reviewer-passed
  diffs. Auth, secrets, privacy, migrations, deploy, release, shared interfaces and logic where a wrong answer
  can pass all need Codex. A reviewer lane never replaces a required Codex or owner verdict. Flag a missing
  verdict 10m after the head's required checks went green. Keep the hold.
- Include `Evidence:` with command and result. Use `Closes #N` only when all criteria are proven at merge.
  For partial work use `Refs #N` and release with the blocker. Keep private issue numbers off public PRs.
- Pass `--run <run folder> --json` to run-drive. Exit 0 means the command ran. Act on `needs_you` and
  `clock` entries marked `stalled`. Use `status`, `open` (title on line one of `PR.md`), `sweep` and `arm`.
  Set `--reviewer codex` explicitly where required. `--no-auto` holds until `arm`. Hold only for a real dependency
  or gate that needs a human decision. Target main, never merge into a stacked parent.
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
when the fix passes. Review waits clear on the exact-head verdict. Supply fresh runs after a repair.
For other workflows check both job logs against the requested commits. Local runs are no proof where `LOOP.md` keeps tests in CI.

Draft only a scratch or red-proof PR that never merges. Use `<lane branch>-red-never-merge` titled
`[never merge]` when the check runs only on PRs. Open the real PR ready with `run-drive open --no-auto` for manual proof.
Clear the proof hold only when the comparator fails for the expected reason and the fix passes.
Then `run-drive arm` if clear, close the draft with job evidence and reap its branch.
Use `<lane branch>-<kind>-never-merge` for other scratch work, such as
`<lane branch>-measure-never-merge` or `<lane branch>-baseline-never-merge`. Keep the kind to
one word. Open these drafts through `run-drive` with the same title prefix and keep its ownership marker.
When sweep or drain observes the real merge it closes matching drafts at their recorded heads,
reaps the clean linked worktree and removes unchanged drain inputs. Check the reported exceptions.

## Repairs

- Resume the original lane in its existing worktree with the current PR head, failing job or thread
  and the relevant log excerpt. Preserve local changes and compare the local tip with that head.
  Keep the branch attached for the next repair. Reap after merge.
- Disable auto-merge before another push. Re-sync from main only for a conflict, a merged PR on the same
  files, a shared generated file or migration sequence, a `LOOP.md` hotspot or a ruleset needing up-to-date
  branches. Never for unrelated main advances. A sweep carry hint only suggests eligibility. Check its
  kind and scope yourself. Required checks still apply on the exact new head.
- For a Codex finding start proof and fix lanes in parallel. Batch CI and review fixes into one repair push.
  Test the premise before round two. A mechanical fix must never change accepted behaviour or weaken
  or remove a test, assertion or guard. Log the head and why in `LOG.md`. Review or behaviour fixes count.
  After the second FAIL separate non-blocking scope into follow-ups. For safety issues keep the hold, allow
  one `senior` diagnosis to falsify shared premise, then `needs-owner` if unresolved.
- For a listed flake use `gh run rerun <id> --failed` once and cite the ID. Repeat is a failure.
  Try one fix, then slice and file a follow-up. If Renovate fails four times on one check, file an issue
  and set the stop-updating label. Never push by hand to `renovate/*`.

## Waits

Never wait for CI before the next dispatch, PR or independent landing. Wait only for red proof, a real
dependency, repair log, deploy or stage proof, or final `ci-required:`. No sleep loops.
Start one background `run-drive drain --run <run folder> --timeout 4h --json`. It watches open root PRs
and queued returns. Leave held, comparator and repair PRs to the root. Never queue work still awaiting
red proof, integration, root inspection or a dependency.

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
  failure goes to the root. Lanes never push.
- The drain checks HEAD, runs `publish`, watches review and checks, refreshes a behind base with
  `sync-pr`, retries a cancelled required Actions run once and arms through the normal landing gate.
  It backs off on errors (`scratch/drain/errors.jsonl`). A second copy is refused.
- To receive Orca mail pass the root's `--orca-run <id>` or `--terminal <handle>`. Read
  `scratch/drain/info.jsonl` next pass. Questions and subjects starting with `HOLD` wake with full bodies.
  Other wakes are failure, review finding and empty queue. Act on the result, then restart if work remains.
  On deadline (124) re-arm if still pending.

If drain is unavailable, use one background `run-drive wait` per run. Deadline is longest `ci-budget:`
plus 5m, maximum 60m. On 0 sweep, on 124 read state once and re-arm if pending.
For other checks use `wait-until --timeout <duration> --what "<what>" -- <test>` (0 met, 124 timeout,
3 unknown). In `sh -c '...'` a test that exits 2 on "not yet" gives 3. Keep foreground waits under 10m.

## Records

Read the PR's `lifecycle` in `state.json` or its history in `lifecycle.jsonl`. Each head records
the hold reason and time, proof references and completion, verdict and release when applicable.
`armed.jsonl` includes `arm_requested_at` and `arm_ack_at`. Use the actual merge time for delivery.

Keep `RESUME.md` under 12,000 bytes. `AUTHORITY.md` holds 32 KiB, superseded rules go to
`AUTHORITY-HISTORY.md`. Roll `LOG.md` at 256 KiB. Keep `state.json` and one `sweep.json` at the top level.
Put working files in `scratch/`. Check `run-check folder --run <run folder>`.

Append one JSON object per line to `published.jsonl`, `armed.jsonl`, `closed.jsonl` and `carry-log.jsonl`.
Include `repo`, `pr`, `lane` and `at` in UTC, plus `returned_at` on publication and `reason` on closure.
Use `issue` in place of `pr` for a closed or released issue. Where lane history is absent or capped, save
`sessions.json` as an array of intervals with `lane`, `started` and `ended` in UTC.

## Stop

- `run-check reap --run <run folder>` is a dry run. With `--apply` it removes clean merged worktrees.
  It also deletes this run's closed scratch branches (and PR-less `*-never-merge` branches whose parent
  lane PR is merged or closed) from origin with a lease on each checked tip.
  Leave locked, dirty or unmerged work in place and report it. Close other PRs. Closeout blocks an
  open scratch PR for a landed lane. Rerun close after the UTC expiry date to reap expired evidence
  under the same safety checks. List retained work per `close --help` or save
  `<run folder>/patches/<repository folder name>/<branch with % and / percent-encoded>.patch`.
- In about 300 words cover `## Landed`, `## Parked`, `## Decisions needed`, `## Spend by role`.
  Justify holds (3d max), link CI, report size and clear the run's scratch files.
- Check `ci-required:` once on final main with all merges. Green main proves no issue.
  If `LOOP.md` has no `ci-budget:` or `run-check ci-budget` differs by over 20%, update it in the closeout PR.
  Pass `--repo` and `--tracker-repo OWNER/REPO` to close if split.
- After close run `run-check census --run <run folder>` for the CSV and summary. Record causes of missed
  targets in the closeout per `census --help`, then rerun until reconciled. Archive `codex/`. On reopening timestamp the old closeout
  and keep authority.
