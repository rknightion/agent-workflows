# Tracker

A thin shim over `gh` for GitHub issues and labels. `tracker.py` is stdlib Python (3.15 or newer); every call it
makes is `gh api` as the ambient `gh` login. There is no GitHub App, no token minting and no Project: nothing here
reads or writes Project fields.

The model is labels on issues:

- A repository's queue is its open issues labelled `ready`.
- An open issue should carry one status: `needs-triage`, `ready`, `queued`, `in-progress`, `blocked`,
  `blocked-upstream` or `needs-owner`. `queued` means admitted but not started; `in-progress` means started.
  `blocked-upstream` is a third-party wait; link the upstream issue in a comment. `needs-owner` needs the owner's decision.
  Priority (`p1`, `p2` or `p3`), `follow-up`, area and repository labels are separate from status.
- A close carries a comment with the evidence: the merged pull request or commit, and any acceptance criterion
  left unmet. A pull request body still says `Closes #N` (GitHub closes the issue on merge) or `Task: none, <reason>`;
  the acceptance-evidence check in CI is separate from this tool and unchanged.

Anyone may make the same writes with plain `gh issue` commands; the tool only keeps the shapes consistent. Every
writing verb reads the issue first and refuses (exit 3) a number that is a pull request, before any write.
`tracker --help` and `tracker <command> --help` hold the flags. Output is one JSON object on stdout.

## Commands

- **queue**: the open issues labelled `ready` (pull requests skipped), every page. `--label X` (repeatable) also
  requires that label; `--status NAME` lists any of the seven status labels instead. `Needs input` remains an
  alias for `needs-owner`; other names are read as labels, lower-cased with spaces as hyphens.
  `--all-repos` searches every repository of the owner (`org:` or `user:` issue search); `--limit N` returns at most
  N rows and says `truncated` when more matched. Rows carry `repo`, `number`, `title`, `status`, `priority` (the
  `p` label) and `labels`; `lane` is always null.
- **view**: one issue, field-selected; `--comments N` adds the last N comments not written by a bot; `--edges` adds
  blockers and sub-issues.
- **create**: one issue with its title, body, labels, type and milestone in one call, then the `--parent` and
  `--blocked-by` links. Choose one non-claim status with `--status` (for example `--status needs-triage`), or
  pass one status through `--label`. An explicit status replaces any competing status passed through `--label`;
  otherwise multiple statuses are refused. For compatibility, omitting a status still creates without one.
  An explicit unknown status is now a usage error, not a request to omit the status.
  `--priority` adds `p1`, `p2` or `p3` (urgent and high are p1, medium p2, low p3). `--field Status=...` and
  `--field Priority=...` mean the same; any other `--field` is ignored with a note. A link that fails after the
  issue exists still prints the new issue's number and the step that failed (exit 4).
- **priority `<n> <value>`**: sets the one priority label and removes the other two.
- **claim `<n> --holder ID`**: starts a ready issue or advances your own queued issue to `in-progress`. See below.
- **status `<n> [STATE] [--text T | --file F]`**: sets one of `needs-triage`, `ready`, `blocked`,
  `blocked-upstream` or `needs-owner`, removing competing statuses but preserving unrelated labels. Text (or
  `--file -` for stdin) is posted as a comment. Text that is only a status name is read as the state.
- **handoff `<n> --scope --verified --blockers --next [--status S]`**: sets a non-claim status (default `needs-owner`)
  and posts one comment with the four parts. An unknown status is a usage error, not a request to drop `ready`.
- **tick `<n> ACn`**: flips one `- [ ] ACn` box in the issue's "Acceptance criteria" section (to the next heading of
  the same or a higher level; the whole body when there is no such heading), reads the body again just before the
  write and refuses (exit 3) if it changed, writes the body and fails unless the answer reads back ticked. An already-ticked box writes nothing.
- **close `<n> [--pr P] [--why TEXT | --evidence-file F] [--reason completed|not-planned|duplicate]`**: posts the
  evidence comment (the reason, the pull request when given, the evidence text and any acceptance criterion left
  unticked) and then closes the issue with that state reason. `--pr P` alone is enough: the comment says the issue
  was closed by that pull request. With neither `--pr` nor evidence text it is refused (exit 2) before any call.
  It does not require or read a pull request. An issue already closed is left alone.
- **legacy `<ID>`**: the issue a legacy Backlog id became, from the committed `.github/tracker/id-map.json`.
- **priority-check**: retired. It prints a one-line note on stderr, `{"retired": "priority-check"}` on stdout, and
  exits 0.

`--project` and the old settings (`TRACKER_PROJECT`, `TRACKER_PROJECT_OWNER`, `TRACKER_ISSUE_IDENTITY`,
`TRACKER_PROJECT_IDENTITY`, `TRACKER_APP_*`) are accepted and ignored, so existing recipes keep working.

## Claims

Use `run-drive queue --help` and `run-drive open --help` for managed runs, so the run also records the claim.
For standalone work, pass your actual session ID explicitly, not a lane name:

```sh
tracker claim 42 --holder session-123
tracker status 42 blocked-upstream --text 'Waiting on the fix in example-org/upstream#17.'
```

The claim holder can also be the run's own lowercase GitHub `owner/repo:run-YYYYMMDD-n`, even when the issue
is in another repository. Bare run folder names are not accepted. Session IDs are case-sensitive and use letters,
digits, dots, underscores or hyphens, starting with a letter or digit. Legacy `--lane` is optional and only echoed
in JSON; `--force` is accepted but cannot override another claim. `Needs owner` and `Needs input` still map to
`needs-owner`.

`create`, `status` and `handoff` cannot set `queued` or `in-progress`. They point to the claim tools instead.
Use `status` on its own for any non-claim state or an ordinary comment. Labels do not gate merges.

`claim` promotes `queued` or reports `already-in-progress` only when the latest trusted audit names the exact
holder and the issue timeline links that comment to the current label assignment. A missing, unreadable or
ambiguous timeline, an edited claim comment, or a later removal and re-add is not proof. It also holds a ready
issue if the transition could reactivate an old `in-progress` audit. A no-op returns a `skipped` reason; exit 0
alone does not mean you own the issue.

`claim` adds `in-progress` and requires the add response to still show `ready` or `queued`. It stops if the
predecessor is missing or its removal fails (including 404). It posts `Claim: in-progress by <holder> at <UTC ISO
8601>` only after confirming that `in-progress` is the one status. On a partial write it returns exit 4 with the
`failed` step and confirmed changes. Inspect the labels and audit before retrying. GitHub does not make the read,
label writes and comment atomic.

When `status` or `handoff` leaves a verified active claim, it checks that the claim audit has not changed and the
requested non-claim status is the only one. It then posts `Released: <status> by tracker at <UTC ISO 8601>:`
followed by the reason, naming the former holder without speaking as them. Any status or handoff text follows in
the same comment. The JSON gives its URL as `release` (and `comment` when text was supplied). Use a repository
collaborator's login so the release is read as trusted. If the tool cannot verify an active audit before writing,
it refuses. If a write or verification fails, it reports a partial result and does not retry or roll back.

To recover from an old or partial release, check the issue's labels and timeline with the previous holder or a
repository maintainer. Confirm the old claim ended and that no newer claim exists. If needed, have the maintainer
restore one non-claim status before posting any release. If the comment is missing, have a collaborator post
`Released: <current-status> by <your-id> at <UTC ISO 8601>: <reason naming the ended claim>` as the first line.
Do not post a release to clear a guard while a claim is still current. See also `tracker --help`.

## Settings

| Setting | Meaning | Default |
|---|---|---|
| `TRACKER_REPO` | `owner/name` the issues live in (`--repo` overrides it) | the `github.com` `origin` remote of the current checkout |
| `TRACKER_IDENTIFIER_PATTERNS` | path of the identifier pattern file (replaces the shipped one) | `identifier-patterns.txt` beside the tool |
| `TRACKER_LABEL_STANDARD` | path to the fleet JSON standard (relative paths resolve from the caller's directory) | `~/.config/tracker/repo-settings-standard.json` |

When creating issue labels, tracker uses only `labels.managed` from the fleet standard, including each label's
colour and description. It does not update, rename or delete repository labels. The installer does not ship the
standard. Install a local copy at the default path or set `TRACKER_LABEL_STANDARD` to the current JSON file from
`fleet/repo-settings-standard.json` in `rknightion/.github`.

Without a readable, valid standard, commands that add only existing labels still work. If a requested label is
missing, tracker cannot tell whether it is managed and refuses (exit 3) before any write. Commands that do not
add labels do not need the standard.

## Text sweep

Titles, bodies, comments and close evidence are swept before anything is sent: the lines of
`identifier-patterns.txt` (secret and token shapes, personal-data shapes) and dotted-quad addresses outside the
documentation ranges (`textsafe.py`). A hit refuses the write (exit 3) and names only the kind of finding. A missing
or unusable pattern file refuses every write. Text is otherwise sent as written: mentions and `#N` references stay
live, as they would with plain `gh`.

## with-token

`with-token` is a retired name kept so recipes that run `tracker-with-token` keep working. It reads no credentials
and mints nothing: it runs the tracker with the same arguments and passes its exit status through.

`appmint.py` (GitHub App token minting) stays in this directory only because the Backlog importer
(`tools/tracker-import`) imports it; the tracker does not.

## Guard

`guard.py` refuses a shell command that writes a GitHub Project: any `gh project` subcommand except the reads
(list, view, item-list, field-list), `gh api` with a write method or fields on a `projects` or `projectsV2` path,
and a `gh api graphql` mutation of a Project (or one whose query it cannot read). Issue and pull request writes
with plain `gh` are allowed. It reads shell structure (wrappers, `bash -c`, `$(...)`, heredocs fed to a shell),
not run-time values; it is defence in depth, not a boundary. Wire it as a Claude Code `PreToolUse` hook on `Bash`:

```json
{"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "python3.15 /path/to/tracker/guard.py"}]}]}}
```

## Exit codes

0 done (a retired verb included), 2 usage (including a close with neither --pr nor evidence), 3 refused (sweep hit, a pull request
where an issue was meant, a missing label without a usable standard, a body edited during a tick, a criterion missing or repeated,
a legacy id the map cannot answer), 4 `gh` failed or answered in a shape the tool does not know.

## Tests

`python3 -m unittest discover -s plugins/agent-workflows/tests -p 'test_tracker*.py'` runs the tracker's tests against
`fake_gh.py`, a stand-in `gh` on PATH that answers `gh api` from recorded routes and logs every call. No test
reaches GitHub.
