"""The run gate hooks: the unattended root's question prompt and its turn end.

Each case drives the command the plugin registers, over Claude-shaped JSON on stdin, against a
throwaway repository holding a run folder and a transcript written the way Claude Code writes one
(the main thread's assistant tool calls and their results, one JSON object per line). A main-thread
payload carries no agent_id; a subagent's carries agent_id and agent_type. The same file runs from the
public tree's tests/ directory.
"""

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

HERE = Path(__file__).resolve().parent
PLUGIN = (
    HERE.parent if (HERE.parent / "agents").is_dir() else HERE.parent / "plugins/agent-workflows"
)
SCRIPT = "scripts/run_gate.py"
RUN = "run-20261123-1"


def registry():
    manifest = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text())
    return json.loads((PLUGIN / manifest.get("hooks", "./hooks/hooks.json")).read_text())["hooks"]


def registered(event, matcher=None):
    commands = [
        h["command"]
        for group in registry().get(event, [])
        for h in group["hooks"]
        if SCRIPT in h["command"] and (matcher is None or group.get("matcher") == matcher)
    ]
    return commands


def assistant_tool_use(name, tool_input, ts="2026-11-23T18:00:00.000Z"):
    return {
        "type": "assistant",
        "isSidechain": False,
        "timestamp": ts,
        "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": "toolu_1", "name": name, "input": tool_input}],
        },
    }


def tool_result(text):
    return {
        "type": "user",
        "isSidechain": False,
        "message": {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": text}],
        },
    }


def human(text):
    return {"type": "user", "isSidechain": False, "message": {"role": "user", "content": text}}


class GateCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = self.tmp / "repo"
        (self.repo / ".git").mkdir(parents=True)
        self.run_dir = self.repo / "codex" / RUN
        self.run_dir.mkdir(parents=True)
        (self.run_dir / "AUTHORITY.md").write_text("# Authority: repo " + RUN + "\nprotocol: v5\n")
        self.state = self.tmp / "state"
        self.transcript = self.tmp / "root.jsonl"
        # The root wrote its run files from code mode, then carried on.
        self.say(
            human("/loop clear the parser issues"),
            assistant_tool_use(
                "REPL", {"code": "await write('" + str(self.run_dir) + "/AUTHORITY.md', text)"}
            ),
            tool_result("wrote 412 bytes"),
        )

    def say(self, *entries):
        with open(self.transcript, "a") as fh:
            fh.writelines(json.dumps(entry) + "\n" for entry in entries)

    def leave(self):
        (self.run_dir / "UNATTENDED").write_text("")

    def close(self):
        (self.run_dir / "CLOSEOUT.md").write_text("# Closeout: repo " + RUN + "\nprotocol: v5\n")

    def invoke(self, command, payload, env=None, raw=None, *, expect_quiet=False):
        result = subprocess.run(
            command,
            shell=True,
            input=raw if raw is not None else json.dumps(payload),
            text=True,
            capture_output=True,
            timeout=20,
            check=False,
            env={
                **{k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"},
                "CLAUDE_PLUGIN_ROOT": str(PLUGIN),
                "AGENT_LOOPS_STATE_DIR": str(self.state),
                **(env or {}),
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        if expect_quiet:
            self.assertEqual(result.stderr, "", "WAITING tried to open the transcript")
        return json.loads(result.stdout) if result.stdout.strip() else None

    def base(self, **extra):
        payload = {
            "session_id": "root-1",
            "transcript_path": str(self.transcript),
            "cwd": str(self.repo),
            "permission_mode": "default",
        }
        payload.update(extra)
        return payload

    def coordinator(self, sessions):
        (self.run_dir / "coordinator.json").write_text(
            json.dumps({"version": 1, "sessions": sessions})
        )

    def authority(self, text):
        (self.run_dir / "AUTHORITY.md").write_text(
            "# Authority: repo " + RUN + "\nprotocol: v5\n" + text
        )


class AskGate(GateCase):
    QUESTIONS: ClassVar[dict[str, object]] = {
        "questions": [
            {
                "question": "Merge the parser change?",
                "header": "Merge",
                "options": [{"label": "Yes"}, {"label": "No"}],
                "multiSelect": False,
            }
        ]
    }

    def command(self):
        (command,) = registered("PreToolUse", "AskUserQuestion")
        return command

    def ask(self, env=None, **extra):
        payload = self.base(
            hook_event_name="PreToolUse",
            tool_name="AskUserQuestion",
            tool_input=self.QUESTIONS,
            tool_use_id="toolu_9",
        )
        payload.update(extra)
        return self.invoke(self.command(), payload, env=env)

    def assertDenied(self, out):
        self.assertIsNotNone(out, "the question prompt was let through")
        decision = out["hookSpecificOutput"]
        self.assertEqual(
            (decision["hookEventName"], decision["permissionDecision"]), ("PreToolUse", "deny")
        )
        reason = decision["permissionDecisionReason"]
        self.assertIn(str(self.run_dir / "PARKED.md"), reason)
        self.assertIn("UNATTENDED", reason)
        return reason

    def test_attended_the_prompt_is_untouched(self):
        self.assertIsNone(self.ask())

    def test_unattended_the_root_is_refused_and_told_to_park(self):
        self.leave()
        self.assertDenied(self.ask())

    def test_a_session_told_to_leave_the_run_files_puts_the_question_in_its_reply(self):
        self.leave()
        reason = self.assertDenied(self.ask())
        self.assertIn(
            "If you neither started nor took over this run, do not touch its UNATTENDED, PARKED.md "
            "or CLOSEOUT.md and put the question in your reply.",
            reason,
        )

    def test_back_again_the_prompt_works(self):
        self.leave()
        self.assertDenied(self.ask())
        (self.run_dir / "UNATTENDED").unlink()
        self.assertIsNone(self.ask())

    def test_a_closed_run_no_longer_switches_it_off(self):
        self.leave()
        self.close()
        self.assertIsNone(self.ask())

    def test_a_subagent_is_never_affected(self):
        self.leave()
        self.assertIsNone(self.ask(agent_id="a1b2", agent_type="agent-workflows:worker"))
        self.assertIsNone(self.ask(agent_id="a1b2", agent_type="general-purpose"))

    def test_another_session_in_the_repository_is_not_the_root(self):
        self.leave()
        other = self.tmp / "other.jsonl"
        other.write_text(json.dumps(human("tidy the README")) + "\n")
        self.assertIsNone(self.ask(session_id="other", transcript_path=str(other)))

    def test_a_handover_session_that_read_the_run_files_is_the_root(self):
        self.leave()
        fresh = self.tmp / "fresh.jsonl"
        fresh.write_text(
            json.dumps(assistant_tool_use("Read", {"file_path": str(self.run_dir / "RESUME.md")}))
            + "\n"
        )
        self.assertDenied(self.ask(session_id="fresh", transcript_path=str(fresh)))

    def test_a_longer_run_number_is_a_different_run(self):
        self.leave()
        other = self.tmp / "other.jsonl"
        other.write_text(
            json.dumps(
                assistant_tool_use(
                    "Read", {"file_path": str(self.repo / "codex" / (RUN + "2") / "PLAN.md")}
                )
            )
            + "\n"
        )
        self.assertIsNone(self.ask(session_id="other", transcript_path=str(other)))

    def test_from_a_subdirectory_or_through_the_project_dir(self):
        self.leave()
        sub = self.repo / "src" / "pkg"
        sub.mkdir(parents=True)
        self.assertDenied(self.ask(cwd=str(sub)))
        self.assertDenied(self.ask(cwd=str(self.tmp), env={"CLAUDE_PROJECT_DIR": str(self.repo)}))

    def test_a_lane_worktree_outside_the_checkout_finds_no_run(self):
        self.leave()
        worktree = self.tmp / "wt" / "L1"
        (worktree).mkdir(parents=True)
        (worktree / ".git").write_text(
            "gitdir: " + str(self.repo / ".git" / "worktrees" / "L1") + "\n"
        )
        self.assertIsNone(self.ask(cwd=str(worktree)))

    def test_a_nested_checkout_stops_the_search(self):
        self.leave()
        nested = self.repo / "vendor" / "lib"
        (nested / ".git").mkdir(parents=True)
        self.assertIsNone(self.ask(cwd=str(nested)))

    def test_the_coordinator_may_ask_and_the_root_still_may_not(self):
        self.leave()
        self.coordinator(["coord-0", "coord-1"])
        self.assertDenied(self.ask())
        self.assertIsNone(self.ask(session_id="coord-1"))

    def test_a_compacted_planner_that_attached_may_ask(self):
        # Same transcript and session id after a compaction; only attach changes what it is.
        self.leave()
        self.say({"type": "system", "subtype": "compact_boundary"})
        self.assertDenied(self.ask(session_id="planner"))
        self.coordinator(["planner"])
        self.assertIsNone(self.ask(session_id="planner"))

    def test_a_coordinator_of_one_run_is_still_the_root_of_another(self):
        self.leave()
        self.coordinator(["root-1"])
        other = self.repo / "codex" / "run-20261124-1"
        other.mkdir()
        (other / "UNATTENDED").write_text("")
        self.say(assistant_tool_use("Read", {"file_path": str(other / "PLAN.md")}))
        self.assertIn(other.name, json.dumps(self.ask()))

    def test_an_unreadable_coordinator_record_keeps_the_gate(self):
        self.leave()
        for text in (
            "{",
            "[]",
            '{"sessions": "root-1"}',
            '{"sessions": null}',
            "{}",
            "[" * 60000,
            "[" * 200000,
        ):
            with self.subTest(text=text):
                (self.run_dir / "coordinator.json").write_text(text)
                self.assertDenied(self.ask())
        self.coordinator([None, "", True])
        self.assertDenied(self.ask(session_id=""))
        self.assertDenied(self.ask(session_id=1))
        (self.run_dir / "coordinator.json").write_bytes(b"\xff\xfe")
        self.assertDenied(self.ask())

    def test_an_unreadable_authority_file_keeps_the_gate(self):
        self.leave()
        (self.run_dir / "AUTHORITY.md").write_bytes(b"\xff\xfe")
        self.assertDenied(self.ask())

    def test_a_fifo_never_blocks_the_gate(self):
        self.leave()
        for name in ("coordinator.json", "AUTHORITY.md"):
            (self.run_dir / name).unlink(missing_ok=True)
            os.mkfifo(self.run_dir / name)
        self.assertDenied(self.ask())

    def test_a_pi_or_agy_root_leaves_claude_sessions_alone(self):
        self.leave()
        for line in (
            "Root: pi",
            "Root: pi, launched by Rob.",
            "Root: pi (`model`, launcher)",
            "Root: pi, launched by Rob. Prepared by the closing Claude root.",
            "\nRoot: agy",
        ):
            with self.subTest(line=line):
                self.authority(line + "\n\n## Goal\n")
                self.assertIsNone(self.ask())

    def test_codex_and_explicit_other_roots_leave_claude_sessions_alone(self):
        self.leave()
        for line in ("Root: Codex", "Root: codex (active session)", "Root: other (Example CLI)"):
            with self.subTest(line=line):
                self.authority(line + "\n\n## Goal\n")
                self.assertIsNone(self.ask())

    def test_any_other_root_line_keeps_the_gate(self):
        self.leave()
        for text in (
            "",
            "Root: Claude Code (Opus)\n",
            "Root: pipeline\n",
            "Root: pi-like\n",
            "Root: codex-like",
            "Root: codex/Claude Code",
            "Root: codexhelper",
            "Root: other",
            "Root: other ()",
            "Root: other (   )",
            "Root: other (a) extra",
            "Root: other ((nested))",
            "Root: other (a\nb)",
            "Root: Claude Code\nRoot: Codex",
            "## Goal\nRoot: Codex",
            "Root: Claude Code\n\n## Answers\nRoot: pi\n",
            "The old Root: pi closed.\n",
            "Root:\npi lanes do the reading.\n",
            "Root:\n\nagy is off limits.\n",
            "Root: pi/Claude Code\n",
            "Root: Claude Code\n\nOwner answers:\nRoot: pi is fine next time\n",
            "### Notes\nRoot: pi\n",
        ):
            with self.subTest(text=text):
                self.authority(text)
                self.assertDenied(self.ask())

    def test_faults_let_the_prompt_through(self):
        self.leave()
        self.assertIsNone(self.ask(transcript_path=str(self.tmp / "missing.jsonl")))
        self.assertIsNone(self.ask(transcript_path=None))
        for raw in ("", "not json", "[]"):
            with self.subTest(raw=raw):
                self.assertIsNone(self.invoke(self.command(), None, raw=raw))


class StopGate(GateCase):
    def command(self):
        (command,) = registered("Stop")
        return command

    def stop(self, active=False, last="Lanes are running.", *, expect_quiet=False, **extra):
        payload = self.base(
            hook_event_name="Stop", stop_hook_active=active, last_assistant_message=last
        )
        payload.update(extra)
        return self.invoke(self.command(), payload, expect_quiet=expect_quiet)

    def assertHeld(self, out, n):
        self.assertIsNotNone(out, "the turn was let end")
        self.assertEqual(out["decision"], "block")
        self.assertIn("CLOSEOUT.md", out["reason"])
        self.assertIn("WAITING:", out["reason"])
        self.assertIn(f"continuation {n} of 3", out["reason"])
        self.assertIn(
            "If the owner is back, remove " + str(self.run_dir / "UNATTENDED"), out["reason"]
        )

    def test_attended_the_turn_ends(self):
        self.assertIsNone(self.stop())

    def reach_cap(self):
        self.leave()
        self.assertHeld(self.stop(), 1)
        self.assertHeld(self.stop(active=True), 2)
        self.assertHeld(self.stop(active=True), 3)

    def test_unattended_with_no_closeout_the_root_is_sent_back_at_most_three_times(self):
        self.reach_cap()
        parked = self.run_dir / "PARKED.md"
        self.assertFalse(parked.exists())
        self.assertIsNone(self.stop(active=True))
        self.assertTrue(parked.is_file(), "the fourth stop did not park an owner note")
        note = parked.read_text()
        self.assertRegex(note, r"\A## .*stop limit.*\d{4}-\d{2}-\d{2}.*\n\Z")
        self.assertIsNone(self.stop(active=True))
        self.assertEqual(parked.read_text(), note)
        # A new turn starts a new chain, but does not park another note for the same run.
        self.reach_cap()
        self.assertIsNone(self.stop(active=True))
        self.assertEqual(parked.read_text(), note)

    def test_waiting_at_the_cap_does_not_park(self):
        self.reach_cap()
        self.assertIsNone(self.stop(active=True, last="WAITING: lanes"))
        self.assertFalse((self.run_dir / "PARKED.md").exists())

    def test_the_cap_allows_a_stop_when_parking_fails(self):
        self.reach_cap()
        parked = self.run_dir / "PARKED.md"
        parked.mkdir()
        self.assertIsNone(self.stop(active=True))
        self.assertTrue(parked.is_dir())
        parked.rmdir()
        os.mkfifo(parked)
        self.assertIsNone(self.stop(active=True))

    def test_a_session_told_to_leave_the_run_files_can_end_its_turn(self):
        self.leave()
        out = self.stop()
        self.assertHeld(out, 1)
        self.assertIn(
            "If you neither started nor took over this run, do not touch its UNATTENDED, PARKED.md "
            "or CLOSEOUT.md and end your reply with the line `",
            out["reason"],
        )
        suggested = re.search(r"`(WAITING: [^`]+)`", out["reason"])
        if suggested is None:
            self.fail("the stop message suggests no WAITING line")
        self.assertEqual(suggested[1], "WAITING: not this run's root")
        self.assertIsNone(self.stop(active=True, last=suggested[1]))

    def test_a_waiting_line_ends_the_turn(self):
        self.leave()
        self.assertIsNone(
            self.stop(last="Three lanes are building.\n\nWAITING: lanes L1 to L3 and PR 12 checks")
        )
        self.assertIsNone(self.stop(last="**WAITING:** the gate run"))
        self.assertHeld(self.stop(last="WAITING: for nothing\nmore text after it"), 1)

    def test_waiting_does_not_open_the_transcript(self):
        self.leave()
        self.transcript.unlink()
        self.assertIsNone(self.stop(last="WAITING: lanes", expect_quiet=True))

    def test_a_closeout_ends_the_run(self):
        self.leave()
        self.close()
        self.assertIsNone(self.stop())

    def test_a_subagent_is_never_held(self):
        self.leave()
        self.assertIsNone(
            self.stop(
                agent_id="a1b2", agent_type="agent-workflows:worker", hook_event_name="SubagentStop"
            )
        )

    def test_another_session_is_never_held(self):
        self.leave()
        other = self.tmp / "other.jsonl"
        other.write_text(json.dumps(human("what time is it")) + "\n")
        self.assertIsNone(self.stop(session_id="other", transcript_path=str(other)))

    def test_the_coordinator_is_never_held_and_the_root_still_is(self):
        self.leave()
        self.coordinator(["coord-1"])
        self.assertIsNone(self.stop(session_id="coord-1"))
        self.assertHeld(self.stop(), 1)

    def test_a_pi_root_holds_no_claude_session(self):
        self.leave()
        self.authority("Root: pi\n")
        self.assertIsNone(self.stop())

    def test_codex_and_explicit_other_roots_hold_no_claude_session(self):
        self.leave()
        for line in ("Root: Codex", "Root: other (Example CLI)"):
            with self.subTest(line=line):
                self.authority(line + "\n")
                self.assertIsNone(self.stop())

    def test_with_no_place_to_count_the_turn_ends(self):
        self.leave()
        self.state.write_text("a file where the state directory should be")
        self.assertIsNone(self.stop())

    def test_faults_let_the_turn_end(self):
        self.leave()
        self.assertIsNone(self.stop(transcript_path=str(self.tmp / "missing.jsonl")))
        for raw in ("", "not json", "[]"):
            with self.subTest(raw=raw):
                self.assertIsNone(self.invoke(self.command(), None, raw=raw))


class Registration(unittest.TestCase):
    def test_the_gate_is_registered_once_per_event_and_only_for_the_question_prompt(self):
        self.assertEqual(len(registered("PreToolUse")), 1)
        self.assertEqual(len(registered("PreToolUse", "AskUserQuestion")), 1)
        self.assertEqual(len(registered("Stop")), 1)
        for event in ("SubagentStop", "PostToolUse", "UserPromptSubmit", "SessionStart"):
            self.assertEqual(registered(event), [], event)


if __name__ == "__main__":
    unittest.main()
