"""with-token: a retired name that runs the tracker with no credentials and mints nothing."""

import sys as _sys
from pathlib import Path as _Path

# The tracker's modules sit beside each other in tools/tracker, in this source tree or a published one.
_TOOL = next(
    p
    for p in (
        _Path(__file__).resolve().parent.parent / "tools" / "tracker",
        _Path(__file__).resolve().parent.parent
        / "plugins"
        / "agent-workflows"
        / "tools"
        / "tracker",
    )
    if p.is_dir()
)
if str(_TOOL) not in _sys.path:
    _sys.path.insert(0, str(_TOOL))

import json
import subprocess
import sys
import unittest
from pathlib import Path

from harness import HERE, REPO, FakeGh, issue


class WithTokenTests(unittest.TestCase):
    """with-token is a retired name: it runs the tracker as the ambient gh login and reads no credentials."""

    def setUp(self):
        self.gh = FakeGh()
        self.addCleanup(self.gh.cleanup)

    def run_with_token(self, *argv, **extra):
        env = self.gh.env(
            TRACKER_APP_CRED="absent-app",
            CREDENTIALS_DIR=str(Path(self.gh.root, "no-such-tree")),
            TRACKER_ISSUE_IDENTITY="app",
            TRACKER_PROJECT_IDENTITY="user",
            TRACKER_PROJECT="7",
            **extra,
        )
        return subprocess.run(
            [sys.executable, "-E", "-s", str(HERE / "with-token"), *argv],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    def test_it_runs_the_tracker_without_any_credential(self):
        self.gh.route(rf"GET /repos/{REPO}/issues/5", issue(5, "Five"))
        done = self.run_with_token("view", "5")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["title"], "Five")
        self.assertEqual([c["path"] for c in self.gh.calls()], [f"/repos/{REPO}/issues/5"])
        self.assertIsNone(self.gh.calls()[0]["gh_token"])

    def test_the_tracker_exit_status_is_passed_through(self):
        self.gh.route(rf"GET /repos/{REPO}/issues/5", {"status": 500, "body": {"message": "boom"}})
        self.assertEqual(self.run_with_token("view", "5").returncode, 4)
        self.assertEqual(self.run_with_token("close", "5").returncode, 2)

    def test_it_imports_no_minting(self):
        source = (HERE / "with-token").read_text(encoding="utf-8")
        self.assertNotIn("appmint", source)
        self.assertNotIn("CREDENTIALS_DIR", source)


if __name__ == "__main__":
    unittest.main()
