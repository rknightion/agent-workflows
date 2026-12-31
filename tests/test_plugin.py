"""Checks on the published plugin: manifests, the loop, coordinate and refactor-loop skills, the lane agents and the bin/ programs.

The hooks have their own tests beside this file (test_run_gate.py and test_lane_return.py).

Every test works in a temporary directory; nothing touches a Claude Code home or ~/.local/state.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugins", "agent-workflows")

BIN = os.path.join(PLUGIN, "bin")
PROTOCOL = os.path.join(PLUGIN, "protocol", "loop")

# The published wording is approved as a whole, not just a set of keywords.
CARRY_REVIEW_POLICY = """\
## Carrying a review verdict

A clear verdict may carry to a new head only when one of these holds:

- Same diff: the base branch moved and left the reviewed change untouched.
- Small update after a clear verdict: 50 changed lines or fewer since that
  verdict (outside generated and lock files), touching no guarded path or
  must-review class and weakening no test.

Never carry:

- after a verdict with findings.
- for a change over 50 lines since the last clear verdict.
- for guarded work: a guarded path or any must-review class (authentication,
  authorisation, secrets, redaction, a migration or destructive data
  operation, or release and signing).

Those need a fresh verdict on the new head. The one exception is a diff
that `run-drive` itself found identical to the reviewed one: it carries,
guarded work included, because the reviewed change is the same.

When a new head follows a clear verdict, `run-drive` compares the two:

- Only main moved and the pull request's own diff is the same: it carries
  the verdict, logs both commits and does not ask.
- 50 changed lines or fewer since the clear verdict, leaving out what came
  from main, with no guarded path, must-review match or weakened test: it
  carries the verdict, logs both commits and does not ask, without waiting
  for the root. Because `run-drive` checks paths and patterns rather than
  meaning, if a small change touches a must-review class outside
  `guarded-paths:`, the root still asks Codex rather than letting auto-carry
  land it.
- Anything else, an unresolved thread, an earlier verdict with findings,
  an unreadable or empty guard list, or any doubt: it asks Codex.

For a manual carry you attest yourself (such as a base-only rebase), compare
both diffs before attesting. If you cannot show that carry applies, ask for
a new review. A `run-drive sweep` carry hint is a suggestion, not
attestation: check the carry kind and scope yourself first. Record it with
`run-drive carry-review` and a reason safe to publish.
Required checks must still pass on the exact new head.
"""


def unwrap_markdown(text):
    # Ignore soft wraps, keeping paragraph breaks, headings, list items and hard line breaks.
    return re.sub(r"(?<=\S)\n[ \t]*(?=[^\s#-])", " ", text.strip())


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


class Manifests(unittest.TestCase):
    def test_marketplace_lists_the_plugin_by_its_manifest_name(self):
        market = json.loads(read(ROOT, ".claude-plugin", "marketplace.json"))
        self.assertRegex(market["name"], r"^[a-z0-9][a-z0-9-]*$")
        self.assertTrue(market["owner"]["name"])
        (entry,) = market["plugins"]
        self.assertTrue(entry["source"].startswith("./"))
        self.assertNotIn("..", entry["source"])
        plugin_dir = os.path.normpath(os.path.join(ROOT, entry["source"]))
        manifest = json.loads(read(plugin_dir, ".claude-plugin", "plugin.json"))
        self.assertEqual(entry["name"], manifest["name"])
        self.assertEqual(manifest["license"], "Apache-2.0")

    def test_hook_commands_name_scripts_that_exist(self):
        hooks = json.loads(read(PLUGIN, "hooks", "hooks.json"))["hooks"]
        commands = [
            h["command"] for event in hooks.values() for group in event for h in group["hooks"]
        ]
        # The run gate, the lane-return record and the tmux session lifecycle hook must all ship.
        # The Python hooks name the launcher first, then their script.
        self.assertEqual(
            {s for c in commands for s in re.findall(r'scripts/[^"]+', c)},
            {
                "scripts/py3",
                "scripts/run_gate.py",
                "scripts/lane_return.py",
                "scripts/tmux_title_state.sh",
            },
        )
        for command in commands:
            for script in re.findall(r'"\$\{CLAUDE_PLUGIN_ROOT\}/([^"]+)"', command):
                self.assertTrue(os.path.isfile(os.path.join(PLUGIN, script)), script)

    def test_the_bin_programs_are_executable(self):
        for name in ("run-check", "run-coordinator", "run-drive", "run-status", "wait-until"):
            with self.subTest(program=name):
                self.assertTrue(os.access(os.path.join(BIN, name), os.X_OK))


class Programs(unittest.TestCase):
    """The protocol tells the root to land with run-check and run-drive and every agent to wait with wait-until."""

    def run_program(self, name, *args):
        with tempfile.TemporaryDirectory() as elsewhere:
            return subprocess.run(
                [sys.executable, os.path.join(BIN, name), *args],
                cwd=elsewhere,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )

    def test_run_check_and_run_drive_start(self):
        for name, verb in (("run-check", "land"), ("run-drive", "sweep")):
            with self.subTest(program=name):
                result = self.run_program(name, "--help")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(verb, result.stdout)

    def test_the_shipped_drain_supports_the_mail_options_in_the_brief(self):
        result = self.run_program("run-drive", "drain", "--help")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for option in ("--orca-run", "--terminal"):
            self.assertIn(option, result.stdout)

    def test_run_coordinator_starts_and_shows_its_verbs(self):
        result = self.run_program("run-coordinator", "--help")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for verb in (
            "attach",
            "renew",
            "reclaim",
            "release",
            "precheck",
            "join",
            "mail-to",
            "wake-runs",
            "lanes",
            "ceiling",
            "stop",
            "resume",
            "handover",
            "decision",
            "status",
        ):
            with self.subTest(verb=verb):
                self.assertRegex(result.stdout, r"(?m)^\s+" + re.escape(verb) + r"\s")

    def test_run_coordinator_reads_a_run_through_the_run_drive_beside_it(self):
        with tempfile.TemporaryDirectory() as run:
            with open(os.path.join(run, "AUTHORITY.md"), "w", encoding="utf-8") as fh:
                fh.write("# Authority: example run-20300101-1\n")
            result = self.run_program("run-coordinator", "ceiling", "--run", run)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout), {"ceiling": None})

    def test_the_run_brief_names_the_shipped_coordinator(self):
        brief = read(PROTOCOL, "run.md")
        self.assertIn("`run-coordinator ceiling", brief)
        self.assertIn("(`run-coordinator.md`)", brief)
        self.assertTrue(os.path.isfile(os.path.join(PROTOCOL, "run-coordinator.md")))
        self.assertTrue(os.access(os.path.join(BIN, "run-coordinator"), os.X_OK))
        self.assertIn("<plugin root>/bin/run-coordinator", read(PROTOCOL, "run-coordinator.md"))

    def test_the_coordinator_brief_names_the_shipped_run_status(self):
        self.assertIn(
            "`run-status --json <checkout>`", unwrap_markdown(read(PROTOCOL, "run-coordinator.md"))
        )
        self.assertTrue(os.access(os.path.join(BIN, "run-status"), os.X_OK))

    def test_carry_review_brief_links_to_the_approved_policy(self):
        brief = unwrap_markdown(read(PROTOCOL, "run.md"))
        self.assertRegex(brief, r"`run-drive carry-review`[^\n]*\[[^\]\n]+\]\(carry-review\.md\)")
        self.assertIn("Review at open.", brief)
        self.assertNotIn("`reference/review.md`", brief)
        policy_path = os.path.join(PROTOCOL, "carry-review.md")
        self.assertTrue(os.path.isfile(policy_path), "the run brief's policy link is broken")
        self.assertEqual(unwrap_markdown(read(policy_path)), unwrap_markdown(CARRY_REVIEW_POLICY))

    def test_carry_review_help_points_to_the_policy_beside_the_brief(self):
        result = self.run_program("run-drive", "carry-review", "--help")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(
            "'Carrying a review verdict' in carry-review.md next to the protocol's run.md",
            " ".join(result.stdout.split()),
        )
        self.assertTrue(os.path.isfile(os.path.join(PROTOCOL, "run.md")))
        self.assertTrue(os.path.isfile(os.path.join(PROTOCOL, "carry-review.md")))

    def test_wait_until_returns_when_the_test_passes(self):
        result = self.run_program("wait-until", "--timeout", "5s", "--what", "x", "--", "true")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_wait_until_times_out_with_124(self):
        result = self.run_program(
            "wait-until", "--timeout", "1s", "--every", "0.2", "--what", "x", "--", "false"
        )
        self.assertEqual(result.returncode, 124, result.stdout + result.stderr)
        self.assertIn("TIMED OUT", result.stderr)

    def test_wait_until_starts_from_sh(self):
        self.assertEqual(read(BIN, "wait-until").splitlines()[0], "#!/bin/sh")


class WaitUntilStart(unittest.TestCase):
    """wait-until run directly on a host whose PATH has no python3.15, in a private copy of the plugin layout."""

    HOMEBREW = ("/opt/homebrew/bin/python3.15", "/home/linuxbrew/.linuxbrew/bin/python3.15")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.path = os.path.join(self.root, "path")
        os.makedirs(self.path)
        self.brew = os.path.join(self.root, "brew", "python3.15")
        launcher = read(PLUGIN, "scripts", "py3")
        for candidate in self.HOMEBREW:
            self.assertIn(candidate, launcher)
        launcher = launcher.replace(self.HOMEBREW[0], self.brew).replace(
            self.HOMEBREW[1], self.brew + "-absent"
        )
        self.write("plugin/scripts/py3", launcher)
        self.program = self.write("plugin/bin/wait-until", read(BIN, "wait-until"))

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(path, 0o755)
        return path

    def python_at(self, rel):
        return self.write(rel, f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')

    def run_it(self, *test_command, program=None, path=None):
        return subprocess.run(
            [
                program or self.program,
                "--timeout",
                "2s",
                "--every",
                "0.2",
                "--what",
                "a b",
                "--",
                *test_command,
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            env={"PATH": path or self.path},
        )

    def assert_exit_codes_are_exact(self):
        for script, code in (("exit 0", 0), ("exit 2", 3)):
            with self.subTest(script=script):
                result = self.run_it("/bin/sh", "-c", script)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)

    def test_python_reachable_only_through_homebrew(self):
        self.python_at("brew/python3.15")
        self.assert_exit_codes_are_exact()

    def test_python_reachable_only_through_uv(self):
        managed = self.python_at("managed/bin/python3.15")
        self.write("path/uv", f"#!/bin/sh\nprintf '%s\\n' '{managed}'\n")
        self.assert_exit_codes_are_exact()

    def test_a_timeout_still_exits_124(self):
        self.python_at("brew/python3.15")
        result = subprocess.run(
            [
                self.program,
                "--timeout",
                "1s",
                "--every",
                "0.2",
                "--what",
                "x",
                "--",
                "/bin/sh",
                "-c",
                "exit 1",
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            env={"PATH": self.path},
        )
        self.assertEqual(result.returncode, 124, result.stdout + result.stderr)

    def test_a_symlink_to_it_still_finds_the_launcher(self):
        self.python_at("brew/python3.15")
        link = os.path.join(self.root, "elsewhere", "wait-until")
        os.makedirs(os.path.dirname(link))
        os.symlink(self.program, link)
        result = self.run_it("/bin/sh", "-c", "exit 0", program=link)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_dot_in_path_never_runs_a_program_from_the_callers_directory(self):
        self.python_at("brew/python3.15")
        marker = os.path.join(self.root, "marker")
        for name in ("sh", "readlink", "python3.15", "uv"):
            self.write(name, f'#!/bin/sh\n: > "{marker}"\nexit 9\n')
        link = os.path.join(self.root, "elsewhere", "wait-until")
        os.makedirs(os.path.dirname(link))
        os.symlink(self.program, link)
        for program in (self.program, link):
            with self.subTest(program=program):
                result = self.run_it(
                    "/bin/sh", "-c", "exit 0", program=program, path=f".:{self.path}"
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse(os.path.exists(marker))

    def test_no_python_fails_with_how_to_get_it(self):
        result = self.run_it("/bin/sh", "-c", "exit 0")
        self.assertEqual(result.returncode, 127, result.stdout + result.stderr)
        self.assertIn("python@3.15", result.stderr)


class RunStatus(unittest.TestCase):
    """run-status, the run reader the coordinator brief names, in a private copy of the plugin layout.

    Its launcher starts only Homebrew's Python 3.15 and never consults PATH or uv, so the copy points its two
    Homebrew paths at a stand-in for this interpreter, or at nothing.
    """

    HOMEBREW = ("/opt/homebrew/bin/python3.15", "/home/linuxbrew/.linuxbrew/bin/python3.15")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.brew = os.path.join(self.root, "brew", "python3.15")
        source = read(BIN, "run-status")
        for candidate in self.HOMEBREW:
            self.assertEqual(source.count(candidate), 1, candidate)
        source = source.replace(self.HOMEBREW[0], self.brew).replace(
            self.HOMEBREW[1], self.brew + "-absent"
        )
        self.program = self.write("plugin/bin/run-status", source)
        self.elsewhere = os.path.join(self.root, "elsewhere")
        os.makedirs(self.elsewhere)

    def write(self, rel, text, mode=0o755):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(path, mode)
        return path

    def with_homebrew_python(self):
        self.write("brew/python3.15", f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')

    def run_it(self, *args):
        return subprocess.run(
            [self.program, *args],
            cwd=self.elsewhere,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    def test_it_starts_through_homebrew_python(self):
        self.with_homebrew_python()
        result = self.run_it("--help")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for option in ("--json", "--check-snapshot"):
            self.assertIn(option, result.stdout)

    def test_without_homebrew_python_it_says_what_it_needs(self):
        # python3.15 may well be on PATH here; the reader still refuses rather than use it.
        result = self.run_it("--help")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("Homebrew Python 3.15 is required", result.stderr)

    def test_it_reads_the_newest_run_of_a_checkout_from_another_directory(self):
        self.with_homebrew_python()
        checkout = os.path.join(self.root, "checkout")
        os.makedirs(checkout)
        subprocess.run(
            ["git", "init", "--quiet", checkout], check=True, capture_output=True, timeout=30
        )
        self.write(
            "checkout/codex/run-20300101-1/AUTHORITY.md",
            "# Authority: example run-20300101-1\n",
            0o644,
        )
        run = "checkout/codex/run-20300101-2"
        self.write(
            f"{run}/AUTHORITY.md", "# Authority: example run-20300101-2\nprotocol: v5\n", 0o644
        )
        self.write(f"{run}/UNATTENDED", "", 0o644)
        self.write(
            f"{run}/sweep.json",
            json.dumps(
                {
                    "at": "2030-01-01T10:00:00+00:00",
                    "needs_you": [{"lane": "docs", "pr": 7, "what": "approve the wording"}],
                }
            ),
            0o644,
        )
        self.write(f"{run}/PARKED.md", "# Parked\n\n## Which licence\n\nAsk first.\n", 0o644)
        self.write(
            f"{run}/status.json",
            json.dumps({"at": "2030-01-01T10:05:00+00:00", "stage": "working", "ceiling": 3}),
            0o644,
        )
        result = self.run_it("--json", checkout)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        status = json.loads(result.stdout)
        # A checkout with no origin on GitHub is read locally, without asking gh anything.
        self.assertEqual((status["version"], status["repo"]), (1, None))
        run = status["run"]
        self.assertEqual(
            (run["id"], run["protocol"], run["unattended"], run["closed"]),
            ("run-20300101-2", "v5", True, False),
        )
        self.assertEqual(
            run["needsYou"], [{"lane": "docs", "pr": 7, "what": "approve the wording"}]
        )
        self.assertEqual(run["parked"], [{"title": "Which licence"}])
        self.assertIsNone(run["lastMergedAt"])
        coordination = run["coordination"]
        self.assertEqual(
            (coordination["stage"], coordination["ceiling"], coordination["landingQueue"]),
            ("working", 3, []),
        )
        self.assertIsNone(coordination["coordinator"])
        self.assertIsNone(coordination["main"])

    def test_check_snapshot_refuses_a_malformed_status(self):
        self.with_homebrew_python()
        good = self.write("good.json", json.dumps({"stage": "working", "ceiling": 2}), 0o644)
        bad = self.write("bad.json", json.dumps({"stage": "working", "ceiling": -1}), 0o644)
        self.assertEqual(self.run_it("--check-snapshot", good).returncode, 0)
        result = self.run_it("--check-snapshot", bad)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("ceiling has the wrong shape", result.stderr)


class LoopSkill(unittest.TestCase):
    def test_every_plugin_path_in_the_skill_exists(self):
        skill = read(PLUGIN, "skills", "loop", "SKILL.md")
        paths = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./<>-]+)", skill)
        self.assertEqual(
            sorted(paths),
            [
                "protocol/loop/run-claude.md",
                "protocol/loop/run-reference.md",
                "protocol/loop/run.md",
            ],
        )
        for rel in paths:
            self.assertTrue(os.path.isfile(os.path.join(PLUGIN, rel)), rel)

    def test_new_runs_use_v56_and_existing_runs_keep_their_version(self):
        skill = " ".join(read(PLUGIN, "skills", "loop", "SKILL.md").split())
        brief = " ".join(read(PLUGIN, "protocol", "loop", "run.md").split())
        self.assertIn("`protocol: v5.6`, `Root: Claude Code`", skill)
        self.assertIn(
            "`# Closeout: <repo> run-<YYYYMMDD>-<n>`, `protocol: v5.6` (v5/v5.5 keep theirs)",
            skill,
        )
        for header in ("Authority", "Closeout"):
            self.assertIn(f"`# {header}: <repo> run-<YYYYMMDD>-<n>`, `protocol: v5.6`", brief)
        self.assertIn("For an existing v5 or v5.5 run, copy its marker from `AUTHORITY.md`", brief)

    def test_codex_is_documentation_only_in_the_claude_plugin(self):
        appendix = read(PLUGIN, "protocol", "loop", "run-codex.md")
        self.assertIn("Root: Codex", appendix)
        self.assertIn("agent_type", appendix)
        self.assertNotIn("spawn_agent", read(PLUGIN, "skills", "loop", "SKILL.md"))
        self.assertFalse(os.path.exists(os.path.join(PLUGIN, "codex-agents")))

    def test_the_coordinate_skill_reads_the_shipped_coordinator_brief(self):
        skill = read(PLUGIN, "skills", "coordinate", "SKILL.md")
        paths = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./<>-]+)", skill)
        self.assertEqual(paths, ["protocol/loop/run-coordinator.md"])
        self.assertTrue(os.path.isfile(os.path.join(PLUGIN, paths[0])))
        self.assertIn("the path was not substituted", skill)
        # Only the owner starts it: a root that could invoke it would lift its own unattended gate.
        self.assertIn("\ndisable-model-invocation: true\n", skill)
        self.assertIn("Attach only when the owner asks", skill)
        self.assertIn("Never approve routine steps", skill)

    def test_only_the_owner_starts_the_refactor_loop(self):
        skill = read(PLUGIN, "skills", "refactor-loop", "SKILL.md")
        self.assertIn("\ndisable-model-invocation: true\n", skill)
        self.assertIn("Start only when the owner asks", skill)

    def test_the_lane_agents_return_a_v3_block(self):
        brief = " ".join(read(PROTOCOL, "run.md").split())
        self.assertIn("narrowest test", brief)
        self.assertNotIn("Run no test suites", brief)
        for name in ("worker", "senior", "reviewer", "scout"):
            with self.subTest(agent=name):
                text = read(PLUGIN, "agents", name + ".md")
                block = re.search(r"```lane-return\n(.*?)\n```", text, re.DOTALL)
                if block is None:
                    self.fail(f"missing lane-return block in {name}.md")
                parsed = json.loads(block.group(1))
                self.assertEqual(parsed["v"], 3)
                self.assertIn("sha", parsed)
                self.assertIn("`candidate`", text)
                self.assertIn("Never read the root's Orca inbox", text)
                if name in ("worker", "senior"):
                    self.assertIn("narrowest test", text)
                    self.assertNotIn("Run no test suites", text)


if __name__ == "__main__":
    unittest.main()
