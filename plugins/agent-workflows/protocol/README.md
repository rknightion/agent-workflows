# Loop protocol

Start with [the run brief](loop/run.md). Use [the reference](loop/run-reference.md) for edge cases
and command details. The `loop` skill points the root at the brief and the Claude Code appendix
(`loop/run-claude.md`) by absolute path. The Codex and pi appendices (`loop/run-codex.md` and
`loop/run-pi.md`) are for reference. This plugin installs agents and hooks only for Claude Code.
`loop/run-coordinator.md` is the optional coordinator's brief: the `coordinate` skill points a second
session at it by absolute path, and that session joins the run with `run-coordinator`. The brief and
`run-drive carry-review --help` point to [the carry-review rules](loop/carry-review.md).

New runs write `protocol: v5.6` on line two of `AUTHORITY.md`. Keep the marker when resuming
and copy it to line two of `CLOSEOUT.md`. Existing v5 and v5.5 runs keep their starting marker throughout.

## Programs

The programs the documents tell the root and the lanes to run ship in this plugin's `bin/`, which
Claude Code puts on the Bash tool's PATH while the plugin is enabled: `run-check`, `run-drive`,
`run-coordinator`, `run-status` and `wait-until`. By absolute path they are in `<plugin root>/bin/`.

## Tracker recipe

The run brief reads open GitHub issues labelled `ready`. To write them through the shipped tracker
tool instead of raw `gh`, add a `tracker` recipe to your repository's own `justfile` that runs
`<plugin root>/tools/tracker/tracker.py`. It is a thin shim over `gh` and runs as your ambient `gh` login:

```just
export TRACKER_REPO := "OWNER/REPO"

# Absolute path of this plugin's installed version, the directory that holds `protocol/`.
plugin_root := "/absolute/path/to/agent-workflows"

# The arguments reach the tool as given: free text is neither split on spaces nor read by the shell.
# The loop's tracker command: queue, view, create, claim, status, handoff, tick, close.
[positional-arguments]
tracker *args:
    @sh {{plugin_root}}/scripts/py3 {{plugin_root}}/tools/tracker/tracker.py "$@"
```

The tool needs Python 3.15 or later; `scripts/py3` finds it and says how to get it if it is missing.

Before your first run, [create the workflow labels](../../../README.md#github-workflow-labels) in
the issue repository. The queue is its open issues labelled `ready`. Tracker can add existing
labels without a label standard. It creates only missing managed labels from a valid local label
standard, which the plugin does not ship. Without that standard, it refuses a write that needs to
add a missing label.

`close` posts an evidence comment (`--pr`, `--why` or `--evidence-file`; at least one is required)
and closes the issue. The [tracker reference](../tools/tracker/README.md) lists every command and
the optional guard that refuses raw `gh` writes to a GitHub Project.

## Placeholders

- `<plugin root>` is the absolute path of this plugin's installed version, the directory that
  holds `protocol/`. Claude Code writes the real path into the `loop` and `coordinate` skills when it
  loads them; never type the placeholder into a run file.
- Names from the author's setup (an operator, a review table in the agent home, a remote gate) are
  kept generic. Adapt or skip those steps.

The same documents are rendered at https://rob-knight.com/loop/protocol/.
