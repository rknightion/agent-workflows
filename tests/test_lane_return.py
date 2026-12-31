"""Resolve the actual plugin manifest and hook registry, then invoke the lane-return hook over Claude JSON on stdin.

The hook never blocks a lane over the shape of its return. It records the v3 or legacy status,
prefers a valid non-base v3 `sha` (reporting conflicts with prose), and reads the branch from prose.
The same file runs from the public tree's tests/ directory; no provider or live session is used.
"""

import datetime
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = (
    HERE.parent if (HERE.parent / "agents").is_dir() else HERE.parent / "plugins/agent-workflows"
)
ROLES = ("worker", "senior", "senior-escalation", "reviewer", "scout")
SCRIPT = "scripts/lane_return.py"
SHA = "0123456789abcdef0123456789abcdef01234567"
COMP_SHA = "1111111111111111111111111111111111111111"
OTHER_SHA = "2222222222222222222222222222222222222222"

BASE_SHA = "a" * 40


def v3_return(status="candidate", prose="", **fields):
    block = {
        "v": 3,
        "lane": "example",
        "task": "parser",
        "status": status,
        "base": BASE_SHA,
        "worktree": "/tmp/parser",
        "patch": "/tmp/parser.patch",
        "patch_sha256": "b" * 64,
        "check": "just check",
        "exit": 0,
        "tail": "branch not a report; commit deadbee",
        "questions": [],
        "followups": [
            {
                "title": "Status: failed",
                "finding": "Later proof",
                "unmet": ["AC1 proof"],
                "priority": "p3",
                "refs": [],
            }
        ],
    }
    block.update(fields)
    return "```lane-return\n" + json.dumps(block) + "\n```\n\n" + prose


# A legacy prose return as a worker wrote it.
GOOD = (
    "Status: complete\n\n"
    "Outcome: the parser accepts empty input. Branch v5/parser-empty, commit " + SHA + ".\n"
    "Evidence: python3 -m unittest tests.test_parser: failed before (1 failure), OK after.\n"
    "Blockers and left out: none.\n"
    "Decisions: an empty file parses to an empty list, because the caller already handles one.\n"
)
# Returns that the v4 validator sent back. None of them may be blocked now.
OLD_REJECTS = {
    "no status line": "I fixed the parser on branch fix/parser and committed abc1234.",
    "v4 fenced block, bad hash": '```lane-return\n{"v":3,"status":"complete","patch_sha256":"zz"}\n```\n',
    "two status lines": "Status: partial\nStatus: complete\n",
    "relative paths everywhere": "Status: blocked\nSee ./return.md and ../x.patch.\n",
    "empty": "",
    "huge": "Status: complete\n" + "x" * 200000,
}


def registry():
    manifest = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text())
    return (PLUGIN / manifest.get("hooks", "./hooks/hooks.json")).resolve()


class LaneReturnHook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "state"

    def registered_command(self, event):
        path = registry()
        self.assertTrue(path.is_relative_to(PLUGIN.resolve()))
        entries = json.loads(path.read_text())["hooks"].get(event, [])
        commands = [h for entry in entries for h in entry["hooks"] if SCRIPT in h["command"]]
        self.assertEqual(len(commands), 1)
        hook = commands[0]
        self.assertEqual(hook["type"], "command")
        return hook["command"]

    def run_raw(self, stdin, event="SubagentStop"):
        return subprocess.run(
            self.registered_command(event),
            shell=True,
            input=stdin,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
            env={
                **os.environ,
                "CLAUDE_PLUGIN_ROOT": str(PLUGIN),
                "AGENT_LOOPS_STATE_DIR": str(self.state),
            },
        )

    def run_hook(self, payload, event="SubagentStop"):
        result = self.run_raw(json.dumps(payload), event)
        self.assertEqual(result.returncode, 0, result.stderr)
        # Nothing on stdout: no decision, so the lane's stop always goes through.
        self.assertEqual(result.stdout.strip(), "", result.stdout)
        return result

    def lane(self, message, role="worker", **extra):
        payload = {
            "hook_event_name": "SubagentStop",
            "session_id": "root-1",
            "agent_id": "lane-1",
            "agent_type": "agent-workflows:" + role,
            "stop_hook_active": False,
            "transcript_path": os.path.join(self.tmp.name, "root.jsonl"),
            "agent_transcript_path": os.path.join(self.tmp.name, "lane.jsonl"),
            "last_assistant_message": message,
        }
        payload.update(extra)
        return self.run_hook(payload)

    def records(self, session="root-1"):
        path = self.state / "lane-returns" / (session + ".jsonl")
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

    def test_registered_for_exactly_the_five_roles(self):
        entries = json.loads(registry().read_text())["hooks"]["SubagentStop"]
        (entry,) = [e for e in entries if any(SCRIPT in h["command"] for h in e["hooks"])]
        self.assertEqual(entry["matcher"], "^agent-workflows:(" + "|".join(ROLES) + ")$")

    def handback(self, message, role="worker", tool="SubagentHandback"):
        return self.run_hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": tool,
                "agent_type": "agent-workflows:" + role,
                "agent_id": "lane-1",
                "tool_input": {"message": message},
            },
            event="PreToolUse",
        )

    def test_observer_registration_fails_open_on_timeout(self):
        entries = json.loads(registry().read_text())["hooks"]["PreToolUse"]
        (entry,) = [e for e in entries if any(SCRIPT in h["command"] for h in e["hooks"])]
        self.assertEqual(entry["matcher"], "^SubagentHandback$")
        (hook,) = entry["hooks"]
        self.assertEqual((hook["timeout"], hook["onFailure"]), (5, "continue"))

    def test_observer_ignores_good_handbacks_other_roles_and_other_tools(self):
        self.handback(v3_return())
        self.handback(v3_return("complete"), role="senior")
        self.handback(v3_return("blocked", check="", exit=None))
        self.handback("no status", role="reviewer")
        self.handback("no status", tool="SendMessage")
        self.assertFalse(self.state.exists())

    def test_missing_status_logs_one_gap_without_report_text(self):
        self.handback("a private report")
        (line,) = (self.state / "handback-gaps.jsonl").read_text().splitlines()
        row = json.loads(line)
        self.assertEqual(datetime.datetime.fromisoformat(row.pop("at")).tzinfo, datetime.UTC)
        self.assertEqual(
            row,
            {"agent_type": "agent-workflows:worker", "status": None, "reason": "missing_status"},
        )

    def test_legacy_prose_is_not_a_v3_status(self):
        self.handback(GOOD)
        self.assertEqual(
            json.loads((self.state / "handback-gaps.jsonl").read_text())["reason"], "missing_status"
        )

    def test_passive_gap_retries_and_dual_events_count_once_per_turn(self):
        self.run_hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "SubagentHandback",
                "agent_type": "agent-workflows:worker",
                "agent_id": "lane-1",
                "session_id": "root-1",
                "tool_input": {"message": "missing"},
            },
            event="PreToolUse",
        )
        self.lane("different stop text")
        self.lane("different stop text")
        self.lane("missing", turn_id="next")
        self.lane("missing", session_id="root-2")
        self.lane("missing", agent_id="lane-2")
        self.assertEqual(len(self.records()), 4)
        self.assertEqual(len((self.state / "handback-gaps.jsonl").read_text().splitlines()), 4)

    def test_passive_gap_pending_ci_requires_a_string_check(self):
        for i, check in enumerate([False, {}, 42, None]):
            self.lane(v3_return("candidate", check=check, exit=None), agent_id=f"invalid-{i}")
        rows = (self.state / "handback-gaps.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(row)["reason"] for row in rows], ["missing_check"] * 4)

    def test_passive_gap_pending_ci_is_a_candidate_only(self):
        self.handback(v3_return("candidate", check="", exit=None))
        self.lane(v3_return("candidate", exit=None))
        self.assertEqual(self.records()[0]["status"], "candidate")
        self.assertFalse((self.state / "handback-gaps.jsonl").exists())
        self.lane(v3_return("complete", exit=None), agent_id="lane-2")
        self.lane(v3_return("complete", exit=1), agent_id="lane-3")
        rows = (self.state / "handback-gaps.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(r)["reason"] for r in rows], ["missing_check", "failed_check"])

    def test_completed_work_needs_both_command_and_result(self):
        self.handback(v3_return("complete", check=" "), role="senior")
        self.handback(v3_return("candidate", exit=False))
        rows = [
            json.loads(line)
            for line in (self.state / "handback-gaps.jsonl").read_text().splitlines()
        ]
        self.assertEqual(
            [(r["agent_type"], r["status"], r["reason"]) for r in rows],
            [
                ("agent-workflows:senior", "complete", "missing_check"),
                ("agent-workflows:worker", "candidate", "missing_check"),
            ],
        )

    def test_unwritable_log_allows_handback(self):
        self.state.write_text("a file where the state directory should be")
        result = self.handback("private report")
        self.assertNotIn("private report", result.stderr)

    def test_subagent_stop_gap_ignores_good_returns_and_read_only_roles(self):
        self.lane(v3_return())
        self.lane(v3_return("complete"), role="senior")
        self.lane(v3_return("blocked", check="", exit=None))
        self.lane("no status", role="reviewer")
        self.lane("no status", role="scout")
        self.lane(None)
        self.assertFalse((self.state / "handback-gaps.jsonl").exists())

    def test_subagent_stop_gap_logs_missing_status_without_report_text(self):
        self.lane("a private stop report")
        self.lane(GOOD, role="senior")
        gap_log = self.state / "handback-gaps.jsonl"
        text = gap_log.read_text()
        self.assertNotIn("a private stop report", text)
        rows = [json.loads(line) for line in text.splitlines()]
        for row in rows:
            self.assertEqual(datetime.datetime.fromisoformat(row.pop("at")).tzinfo, datetime.UTC)
        self.assertEqual(
            rows,
            [
                {
                    "agent_type": "agent-workflows:worker",
                    "status": None,
                    "reason": "missing_status",
                },
                {
                    "agent_type": "agent-workflows:senior",
                    "status": None,
                    "reason": "missing_status",
                },
            ],
        )

    def test_subagent_stop_gap_logs_missing_check_for_worker_and_senior(self):
        self.lane(v3_return("complete", check=" "), role="senior")
        self.lane(v3_return("candidate", exit=False))
        rows = [
            json.loads(line)
            for line in (self.state / "handback-gaps.jsonl").read_text().splitlines()
        ]
        self.assertEqual(
            [(r["agent_type"], r["status"], r["reason"]) for r in rows],
            [
                ("agent-workflows:senior", "complete", "missing_check"),
                ("agent-workflows:worker", "candidate", "missing_check"),
            ],
        )

    def test_subagent_stop_gap_allows_stop_on_unwritable_state(self):
        self.state.write_text("a file where the state directory should be")
        result = self.lane("private stop report")
        self.assertNotIn("private stop report", result.stderr)

    def test_subagent_stop_gap_allows_stop_and_keeps_record_on_unwritable_gap_log(self):
        (self.state / "handback-gaps.jsonl").mkdir(parents=True)
        result = self.lane("private stop report")
        self.assertNotIn("private stop report", result.stderr)
        self.assertEqual(len(self.records()), 1)

    def test_a_v5_return_is_recorded_with_status_branch_and_commit(self):
        self.lane(GOOD)
        (record,) = self.records()
        self.assertEqual(
            (record["status"], record["branch"], record["commit"]),
            ("complete", "v5/parser-empty", SHA),
        )
        self.assertEqual(
            (record["agent_id"], record["agent_type"]), ("lane-1", "agent-workflows:worker")
        )
        self.assertIn("at", record)

    def test_v3_statuses_do_not_treat_metadata_as_branch_or_commit(self):
        for status in ("candidate", "complete", "partial", "blocked", "failed"):
            with self.subTest(status=status):
                self.lane(
                    v3_return(
                        status, f"Outcome: prepared a patch against base commit `{BASE_SHA}`."
                    )
                )
                record = self.records()[-1]
                self.assertEqual(
                    (record["status"], record["branch"], record["commit"]), (status, None, None)
                )

    def test_v3_uses_the_prose_branch_and_commit_not_the_base(self):
        for commit in (SHA, "abc1234"):
            with self.subTest(commit=commit):
                self.lane(
                    v3_return(
                        prose=f"Status: partial\nBase commit `{BASE_SHA}`.\n"
                        f"Branch `fix/parser`\nCommit: `{commit}`"
                    )
                )
                record = self.records()[-1]
                self.assertEqual(
                    (record["status"], record["branch"], record["commit"]),
                    ("candidate", "fix/parser", commit),
                )

    def test_v3_sha_returns_fix_commit_when_comparator_is_named_first(self):
        self.lane(
            v3_return(
                sha=SHA,
                comparator=COMP_SHA,
                prose=f"Branch `fix/parser`\nComparator commit `{COMP_SHA}`.\nCommit: `{SHA}`",
            )
        )
        record = self.records()[-1]
        self.assertEqual((record["branch"], record["commit"]), ("fix/parser", SHA))
        self.assertNotIn("commit_conflict", record)
        self.assertFalse((self.state / "handback-gaps.jsonl").exists())

        # Without comparator in the block, structured sha still beats a comparator mentioned first.
        self.lane(
            v3_return(
                sha=SHA,
                prose=f"Comparator commit `{COMP_SHA}`.\nBranch `fix/parser`\nCommit: `{SHA}`",
            ),
            agent_id="lane-2",
        )
        record2 = self.records()[-1]
        self.assertEqual((record2["branch"], record2["commit"]), ("fix/parser", SHA))
        self.assertNotIn("commit_conflict", record2)

        # Structured sha works even when prose omits a commit line.
        self.lane(v3_return(sha=SHA, prose="Branch `fix/parser`."), agent_id="lane-3")
        record3 = self.records()[-1]
        self.assertEqual((record3["branch"], record3["commit"]), ("fix/parser", SHA))
        self.assertNotIn("commit_conflict", record3)

    def test_v3_sha_reports_conflict_when_prose_names_different_commit(self):
        self.lane(
            v3_return(
                sha=SHA,
                prose=f"Branch `fix/parser`\nCommit: `{OTHER_SHA}`",
            )
        )
        record = self.records()[-1]
        self.assertEqual(record["commit"], SHA)
        self.assertTrue(record.get("commit_conflict"))
        self.assertEqual(record.get("prose_commit"), OTHER_SHA)
        (gap_line,) = (self.state / "handback-gaps.jsonl").read_text().splitlines()
        self.assertEqual(json.loads(gap_line)["reason"], "commit_conflict")

    def test_v3_sha_falls_back_to_prose_when_sha_is_absent_malformed_or_base(self):
        for bad_sha in ("", "not-a-sha", BASE_SHA):
            with self.subTest(sha=bad_sha):
                self.lane(
                    v3_return(
                        sha=bad_sha,
                        comparator=COMP_SHA,
                        prose=f"Comparator commit `{COMP_SHA}`.\nBranch `fix/parser`\nCommit: `{SHA}`",
                    )
                )
                record = self.records()[-1]
                self.assertEqual((record["branch"], record["commit"]), ("fix/parser", SHA))
                self.assertNotIn("commit_conflict", record)

    def test_malformed_leading_block_falls_back_to_prose_not_metadata(self):
        self.lane(
            f'```lane-return\n{{"base":"{BASE_SHA}",\n```\nStatus: blocked\nBranch fix/parser.'
        )
        record = self.records()[-1]
        self.assertEqual(
            (record["status"], record["branch"], record["commit"]), ("blocked", "fix/parser", None)
        )

    def test_legacy_prose_still_accepts_an_unmarked_full_sha(self):
        self.lane(f"Status: complete\nOutcome: {SHA} on branch fix/parser.")
        record = self.records()[-1]
        self.assertEqual(
            (record["status"], record["branch"], record["commit"]), ("complete", "fix/parser", SHA)
        )

    def test_status_line_forms(self):
        for message, status in (
            ("**Status:** partial\nrest", "partial"),
            ("status: BLOCKED on creds", "blocked"),
            ("Outcome first\nStatus: failed\n", "failed"),
            ("  Status:   complete  ", "complete"),
        ):
            with self.subTest(message=message):
                self.lane(message)
                self.assertEqual(self.records()[-1]["status"], status)

    def test_short_commit_and_branch_forms(self):
        self.lane("Status: complete\nCommitted abc1234 on branch `fix/one`.")
        record = self.records()[-1]
        self.assertEqual((record["branch"], record["commit"]), ("fix/one", "abc1234"))

    def test_no_status_line_goes_through_and_records_none(self):
        self.lane("I could not finish; the gate needs credentials.")
        self.assertIsNone(self.records()[-1]["status"])

    def test_returns_the_v4_validator_rejected_are_never_blocked(self):
        for role in ROLES:
            for name, message in OLD_REJECTS.items():
                with self.subTest(role=role, case=name):
                    self.lane(message, role=role)
        self.assertEqual(len(self.records()), len(ROLES) * len(OLD_REJECTS))

    def test_a_repeated_stop_is_never_blocked(self):
        self.lane("no status", stop_hook_active=True)

    def test_a_root_or_an_unrelated_agent_is_a_no_op(self):
        self.run_hook(
            {"hook_event_name": "Stop", "session_id": "root-1", "last_assistant_message": GOOD}
        )
        self.run_hook(
            {
                "hook_event_name": "SubagentStop",
                "session_id": "root-1",
                "agent_id": "x",
                "agent_type": "general-purpose",
                "last_assistant_message": GOOD,
            }
        )
        self.run_hook(
            {
                "hook_event_name": "SubagentStop",
                "session_id": "root-1",
                "agent_id": "",
                "agent_type": "agent-workflows:worker",
                "last_assistant_message": GOOD,
            }
        )
        self.assertEqual(self.records(), [])

    def test_malformed_input_never_blocks(self):
        for stdin in (
            "",
            "not json",
            "[]",
            '{"agent_type": 5}',
            '{"last_assistant_message": null}',
        ):
            with self.subTest(stdin=stdin):
                result = self.run_raw(stdin)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), "")

    def test_an_unwritable_record_never_blocks(self):
        self.state.parent.mkdir(parents=True, exist_ok=True)
        self.state.write_text("a file where the state directory should be")
        self.lane(GOOD)

    def test_the_session_id_cannot_escape_the_record_directory(self):
        self.lane(GOOD, session_id="../../escape")
        self.assertFalse((Path(self.tmp.name) / "escape.jsonl").exists())
        self.assertEqual(len(list((self.state / "lane-returns").iterdir())), 1)


if __name__ == "__main__":
    unittest.main()
