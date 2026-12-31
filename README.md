# agent-workflows - Claude Code plugin for autonomous multi-agent loops

[![CI](https://github.com/rknightion/agent-workflows/actions/workflows/ci.yml/badge.svg)](https://github.com/rknightion/agent-workflows/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/docs-rob--knight.com%2Floop-003f40)](https://rob-knight.com/loop/)
[![Protocol](https://img.shields.io/badge/protocol-Loop%20v5.6-003f40)](https://rob-knight.com/loop/protocol/)
[![Licence: Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-blue)](LICENSE)

`agent-workflows` is a Claude Code plugin marketplace for long-running, autonomous coding loops
built on the Loop v5.6 protocol. One session, the root, owns a run: it does small tasks itself,
dispatches the rest to pinned subagent lanes in isolated git worktrees, reads every diff, lands
pull requests through automated review and CI checks, and writes a closeout.

The owner can request a run in any session that meets the requirements in
[`protocol/loop/run.md`](plugins/agent-workflows/protocol/loop/run.md). This marketplace packages
the skills, pinned lane agents, unattended hooks, PR landing tools and GitHub Issues tracker shim
for Claude Code.

Read the full write-up at [rob-knight.com/loop](https://rob-knight.com/loop/) and the rendered
protocol at [rob-knight.com/loop/protocol](https://rob-knight.com/loop/protocol/).

## How a run works

```mermaid
flowchart LR
    Issues["Goal or GitHub issues (ready)"] --> Root["Root session (/agent-workflows:loop)"]
    Coord["Optional coordinator (/agent-workflows:coordinate)"] <-->|"run-coordinator + Orca mail"| Root
    Hooks["Unattended hooks (run_gate.py, lane_return.py)"] -.->|"gate stops & record returns"| Root
    Root --> Lanes
    subgraph Lanes["Isolated git worktree subagents"]
        Worker["worker (Sonnet 5.6 / medium)"]
        Senior["senior (Opus 5.6 / medium)"]
        Escalation["senior-escalation (Opus 5.6 / high), third attempt only"]
        Reviewer["reviewer (Sonnet 5.6 / high)"]
        Scout["scout (Sonnet 5.6 / medium)"]
    end
    Lanes -->|"lane-return v3 + local commits"| Root
    Root -->|"run-check + run-drive"| PRs["GitHub PRs, reviews, CI & auto-merge"]
    PRs --> Closeout["CLOSEOUT.md & worktree reap"]
```

## Quick start

### 1. Install the plugin

Inside Claude Code:

```text
/plugin marketplace add rknightion/agent-workflows
/plugin install agent-workflows@rob-knight
```

Or from a shell:

```sh
claude plugin marketplace add rknightion/agent-workflows
claude plugin install agent-workflows@rob-knight
```

Start a new session (or run `/reload-plugins`). `claude plugin details agent-workflows` should list
three skills, five agents and the hooks.

### 2. Prepare a repository

1. Ignore the run directory: run files live in `codex/` and never get committed.

   ```sh
   mkdir -p codex && echo 'codex/' >> .gitignore
   ```

2. Write `LOOP.md` at the repository root: the facts every run and every lane needs, which the root
   reads before it starts. Keep it short and free of dates. A minimal one:

   ```markdown
   # Loop: my-repo
   gate: just check
   guarded-paths: migrations/**, .github/workflows/**

   ## Traps

   - Run `just check` in hosted CI. Lanes run format and cheap lint before handback.
   ```

   `gate` is the command that proves a change (name a remote runner here if builds should not run on
   your workstation) and `guarded-paths` lists the paths `run-check land` refuses until the root signs
   the diff off after a fresh-context review.

3. If you track work in GitHub issues, set up the [workflow labels](#github-workflow-labels) in the
   repository that holds the issues before your first run.

### 3. Start a run

1. From the repository, start `claude --model claude-opus-5-6 --effort medium`. Run
   `/agent-workflows:loop <what you want>`. The root starts read-only audits before asking for
   decisions in one batch. It records the standing rules in `codex/run-<YYYYMMDD>-<n>/` and checks
   that main is green before dispatching the first wave.
2. When you leave, say so: the root writes `UNATTENDED` in the run folder, and from then on parks its
   questions instead of asking. Tell it when you are back.
3. The run stops when the goal is met, the queue is empty or three hours pass without a merge.
   Remove the run's worktrees and write `CLOSEOUT.md` in the run folder.

## What the plugin contains

Everything lives in [`plugins/agent-workflows/`](plugins/agent-workflows/).

### Skills

- `skills/loop/`: the `loop` skill (`/agent-workflows:loop <what you want>`). It starts a run in the
  session you invoke it in: the root reads `protocol/loop/run.md` and its Claude appendix and begins.
- `skills/coordinate/`: the `coordinate` skill (`/agent-workflows:coordinate [run folder]`), which you
  type yourself in a second session to make it the optional coordinator of a run that is going. It reads
  `protocol/loop/run-coordinator.md` and attaches with `run-coordinator`. The coordinator can set
  a lane ceiling. There is no minimum. The launch rules cover routine decisions.
- `skills/refactor-loop/`: the `refactor-loop` skill (`/agent-workflows:refactor-loop [area] [--dry-run]`),
  which only you can start. It hunts for structural problems, ranks at most ten fixes, asks which to land and
  lands each by its own pull request. The method is the `refactor-codebase` skill from
  [dzhng/skills](https://github.com/dzhng/skills), which you install separately with the skills it links to.
  Start with `--dry-run`, which changes nothing.

### Pinned lane agents

`agents/` ships five lane roles, each with its model and effort pinned. A brief gives the goal, the
check that proves it, what is in and out of scope, and what to send back; the lane decides what the
goal implies and returns a fenced `lane-return` v3 block followed by prose.

| Agent | Model / effort | Use |
|---|---|---|
| `agent-workflows:worker` | Sonnet 5.6 / medium | build and commit locally, including composing or batching small disjoint changes |
| `agent-workflows:senior` | Opus 5.6 / medium | a shared interface, an unknown cause, a security or privacy call, a task where a wrong answer could pass, or an escalation retry |
| `agent-workflows:senior-escalation` | Opus 5.6 / high | the third attempt at a task that failed twice, the second time with a senior |
| `agent-workflows:reviewer` | Sonnet 5.6 / high | read-only review, PASS or FAIL with findings |
| `agent-workflows:scout` | Sonnet 5.6 / medium | read-only mapping, sweeps and log reduction |

The agents also preload optional skills that this plugin does not ship: `repo-conventions` with
`write-tests` for `worker`, `senior` and `senior-escalation`, and with `audit-tests` for `reviewer`
(`scout` preloads none). Claude Code skips a preloaded skill that is missing and notes it in the debug
log. To have them, copy each skill's folder into your project's `.claude/skills/` or your own
`~/.claude/skills/`:

- `repo-conventions` is published by [rknightion/.github](https://github.com/rknightion/.github) in
  `vended/skills/repo-conventions/`. It holds the conventions of that owner's repositories.
- `write-tests` and `audit-tests` come from [dzhng/skills](https://github.com/dzhng/skills), in
  `skills/implement/write-tests/` and `skills/review/audit-tests/`.

### Hooks and scripts

- `hooks/hooks.json` and `scripts/`: the run gate and the lane record. A run keeps its files in
  `codex/run-<YYYYMMDD>-<n>/`; the root writes an `UNATTENDED` file there when you leave and removes it
  when you are back. While it is there and the run has no `CLOSEOUT.md`, `scripts/run_gate.py` refuses
  the root's question prompt (the root parks the question in `PARKED.md` and carries on) and sends
  the root back to work when it ends a turn, at most three times in a row, unless its reply ends with
  a `WAITING:` line. Both act only on the main thread of a session whose transcript names that run
  folder, never on a subagent, a session listed under `sessions`
  in the run's `coordinator.json`, or any session of a run whose `AUTHORITY.md` names `Root: pi`,
  `Root: agy`, `Root: Codex` or `Root: other (<harness>)`. Both allow the call or stop on any fault of their own.
  `scripts/lane_return.py` (SubagentStop, the five roles only) records the status and structured `sha` from a fenced `lane-return` v3 block
  (falling back to a legacy `Status:` line and prose commit, and marking any `sha`/prose conflict), plus the branch from prose. It never sends a lane back over the shape of its return.
- `scripts/tmux_title_state.sh`: hooks that put the session's state (working, waiting, done,
  failed) in a tmux pane option, `@cc_state`, for a tmux title to show. Outside tmux they do
  nothing.

### Run tools, tracker and protocol

While the plugin is enabled, Claude Code puts `plugins/agent-workflows/bin/` on the Bash tool's
PATH, so the skill, the root and the lanes run these programs by name:

| Component | Purpose |
|---|---|
| `bin/run-check` | Enforces run brief checks: `land` verifies whether a pull request may land now and refuses guarded diffs until root sign-off; `reap` removes merged worktrees; `close` checks whether the run can close. Never merges or pushes. |
| `bin/run-drive` | Handles landing: `open` pushes a lane branch, opens its PR and asks named reviewers; `sweep` enables auto-merge on an exact head once reviews, threads, checks and `run-check land` are clear; `answer` and `repair-pushed` handle review threads and repairs; `drain` watches the queue and reads the root's Orca inbox (holds and questions wake the root; other mail goes to `scratch/drain/info.jsonl`; lanes leave the inbox alone). |
| `bin/run-coordinator` | Manages the coordinator's record in the run folder: lease, Orca Runs for mail, lane handover between root and coordinator, lane ceiling and published status snapshot. Loads `run-drive` from beside it. |
| `bin/run-status` | Read-only JSON summary of a checkout's newest run (`run-status --json <checkout>`): run files, what needs you, parked items, landing queue, coordinator record, and (on GitHub origins) last merge and default-branch checks. Never writes. Launcher uses Homebrew Python 3.15 (`/opt/homebrew/bin` or `/home/linuxbrew/.linuxbrew/bin`), or invoke `python3.15 <plugin root>/bin/run-status`. |
| `bin/wait-until` | Bounded wait: runs a test command until exit 0 or timeout (exits 124 on timeout), so a root or lane never waits without a deadline. |
| `tools/tracker/` | Thin `gh` shim (`tracker`) for GitHub issues and labels: `queue` lists open `ready` issues; `create`, `claim`, `status`, `handoff`, `tick` and `close` (posts evidence comment before closing) write as your `gh` login. See [`protocol/README.md`](plugins/agent-workflows/protocol/README.md) and [`tools/tracker/README.md`](plugins/agent-workflows/tools/tracker/README.md). |
| `protocol/` | The Loop v5.6 run brief (`loop/run.md`), reference (`loop/run-reference.md`), Claude Code, Codex and pi appendices, and the optional coordinator brief (`loop/run-coordinator.md`). See [`protocol/README.md`](plugins/agent-workflows/protocol/README.md). |

## Requirements

- Claude Code with plugin support (tested with 2.1.303). The skill relies on Claude Code
  substituting `${CLAUDE_PLUGIN_ROOT}` in skill text, and the protocol relies on the plugin `bin/`
  directory being on the Bash tool's PATH.
- git, and Python 3.15 or later for the hooks, the tools and the programs in `bin/`: `brew install python@3.15`,
  or `uv python install 3.15` if you use uv. The hooks start through `scripts/py3`, which finds it on PATH, in
  Homebrew or through uv. Without it each Python hook does nothing and shows a non-blocking hook error, so
  your sessions keep working but the unattended run gate is off.
- The GitHub CLI `gh`, signed in to the repository's host: `run-check` and `run-drive` read pull
  requests, checks and reviews through it, and the root opens issues and pull requests with it.
- Something to do: what you name when you start a run, or open GitHub issues labelled `ready`.
- Recommended: `just`, because the protocol's gate examples are `just` recipes (any gate command
  works).
- For mail between the root and an optional coordinator, install the Orca CLI (`orca`).

### GitHub workflow labels

`run-drive launch` requires the seven status labels in the issue repository, which may be different
from the code repository. Filing follow-up issues also uses `follow-up` and one of `p1`, `p2` or `p3`.

Replace `OWNER/REPO` with the issue repository. Run these commands with a `gh` login that can
manage its labels. If any labels already exist, skip their commands; leave their settings as they are.

```sh
repo=OWNER/REPO
gh label create needs-triage -R "$repo" -c d4c5f9 -d 'Incomplete, an idea, or needs a design'
gh label create ready -R "$repo" -c 0e8a16 -d 'Complete and unblocked: can be picked up'
gh label create queued -R "$repo" -c c2e0c6 -d 'Committed to by an agent, not started'
gh label create in-progress -R "$repo" -c 1d76db -d 'An agent is working on it now'
gh label create blocked -R "$repo" -c b60205 -d 'Waits on something named in a comment'
gh label create blocked-upstream -R "$repo" -c e99695 \
  -d 'Waits on a vendor, upstream project or third party, linked in a comment'
gh label create needs-owner -R "$repo" -c d93f0b -d 'Needs a decision only the owner can make'
gh label create follow-up -R "$repo" -c bfd4f2 -d 'Filed by an agent from a finding or unlanded work'
gh label create p1 -R "$repo" -c d73a4a -d 'Fix first'
gh label create p2 -R "$repo" -c fbca04 -d 'Fix soon'
gh label create p3 -R "$repo" -c c5def5 -d 'Fix when convenient'
```

After setup, label the open issues you want the run to pick up `ready`.

## What the hooks write outside the repository

- Under `~/.local/state/agent-loops/`: one line per lane return in `lane-returns/<session>.jsonl`
  (status, branch and commit), and the count of turn-end continuations in `run-stop/<session>.json`.
  Nothing in this repository reads the first; you can delete either at any time.
- Both the SubagentStop hook (`last_assistant_message`) and the PreToolUse hook on `SubagentHandback` observe
  worker and senior reports. If a report lacks
  a v3 status, or a `complete` or `candidate` report lacks a check command or integer exit code, the hook adds
  the UTC time, role, recognised status and reason to `handback-gaps.jsonl` in the same state directory.
  It always lets the stop or handback through.

## Not included

- pi and Codex runtimes, hooks and agents. Their appendices in `protocol/loop/` are for reference.
  A Codex root needs `gpt-6.3-astra`, at any effort, and its own named roles. It starts only on request
  in the existing session.
- Tools from the author's own setup: syncing `codex/` between machines, the session catalogue that reports a run's usage, the remote gate
  runner, the watchdog and scheduled verification. The protocol mentions some of them; skip those
  steps.

## Development

`just check` runs the syntax checks and the tests in `tests/`, which drive the hooks over
Claude-shaped input, check that `run-check`, `run-drive`, `run-coordinator` and `run-status` start, and run
`wait-until` to a pass and to a timeout. It also runs the tracker tests, which drive
the tracker against a stand-in `gh`.
`claude plugin validate .` checks the manifests.

## Where this comes from

This repository is build output. It is generated from private source repositories, which stay the
source of truth, so each export replaces the previous tree. Issues are welcome. Pull requests are
read, and an accepted change is re-applied upstream and arrives here in a later export rather than
being merged.

## Licence

Apache-2.0. See [`LICENSE`](LICENSE).
