"""The tracker shim's commands, run in-process against a fake gh."""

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

import io
import json
import re
import subprocess
import unittest
from pathlib import Path

import tracker
from harness import REPO, FakeGh, comment, issue

I = f"/repos/{REPO}/issues"
L = f"/repos/{REPO}/labels"
HOLDER = "session-123"
RUN_HOLDER = "example-org/code.repo:run-20260112-1"
STATUSES = (
    "needs-triage",
    "ready",
    "queued",
    "in-progress",
    "blocked",
    "blocked-upstream",
    "needs-owner",
)
SECRET = (
    "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
)  # a token shape the shipped identifier patterns refuse


class Base(unittest.TestCase):
    def setUp(self):
        self.gh = FakeGh()
        self.addCleanup(self.gh.cleanup)
        # Every working label already exists unless a test says otherwise.
        self.gh.route(rf"GET {L}/.*", {"name": "x"})

    def run_cmd(self, *argv, stdin="", env=None, cwd=None):
        out, err = io.StringIO(), io.StringIO()
        code = tracker.main(
            list(argv),
            env=env or self.gh.env(),
            stdin=io.StringIO(stdin),
            out=out,
            err=err,
            cwd=cwd or str(self.gh.root),
        )
        text = out.getvalue()
        try:
            data = json.loads(text) if text.strip() else None
        except ValueError:
            data = text
        return code, data, err.getvalue()

    def write_paths(self):
        return [(c["method"], c["path"]) for c in self.gh.writes()]


class NoAppNoProject(Base):
    def test_no_call_carries_an_app_token_or_reaches_a_project(self):
        self.gh.route(
            rf"GET {I}/5",
            issue(5, labels=["ready"]),
            issue(5, labels=["ready"]),
            issue(5, labels=["in-progress"]),
        )
        self.gh.route(rf"GET {I}/5/comments\?per_page=100&page=1", [])
        self.gh.route(rf"POST {I}/5/labels", [{"name": "ready"}, {"name": "in-progress"}])
        self.gh.route(rf"POST {I}/5/comments", {"html_url": "c"})
        self.gh.route(rf"DELETE {I}/5/labels/ready", [])
        env = self.gh.env(
            TRACKER_APP_TOKEN="app-token-fixture",
            TRACKER_PROJECT="7",
            TRACKER_PROJECT_OWNER="example-org",
            TRACKER_ISSUE_IDENTITY="app",
            TRACKER_PROJECT_IDENTITY="user",
        )
        code, _, err = self.run_cmd(
            "claim", "5", "--lane", "L1", "--holder", HOLDER, "--project", "7", env=env
        )
        self.assertEqual(code, 0, err)
        for call in self.gh.calls():
            self.assertNotIn("projectsV2", call["path"])
            self.assertNotEqual(call["gh_token"], "app-token-fixture")
            self.assertNotIn("app-token-fixture", json.dumps(call["argv"]))

    def test_the_app_and_project_modules_are_gone(self):
        self.assertFalse((_TOOL / "ghclient.py").exists())
        source = (_TOOL / "tracker.py").read_text(encoding="utf-8")
        for word in ("ghclient", "appmint", "projectsV2", "TRACKER_APP_TOKEN"):
            self.assertNotIn(word, source)


class Queue(Base):
    def test_queue_lists_open_issues_labelled_ready_and_skips_pull_requests(self):
        self.gh.route(
            rf"GET {I}\?state=open&labels=ready&per_page=100&page=1",
            [
                issue(3, "Three", labels=["ready", "p1"]),
                issue(4, "A PR", labels=["ready"], pull_request={}),
            ],
        )
        code, data, err = self.run_cmd("queue")
        self.assertEqual(code, 0, err)
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["truncated"], False)
        row = data["items"][0]
        self.assertEqual(
            (row["repo"], row["number"], row["title"], row["priority"]), (REPO, 3, "Three", "p1")
        )
        self.assertEqual(self.gh.writes(), [])

    def test_queue_adds_each_label_and_reads_every_page(self):
        first = [issue(n, labels=["ready", "docs"]) for n in range(1, 101)]
        self.gh.route(rf"GET {I}\?state=open&labels=ready%2Cdocs&per_page=100&page=1", first)
        self.gh.route(
            rf"GET {I}\?state=open&labels=ready%2Cdocs&per_page=100&page=2",
            [issue(101, labels=["ready"])],
        )
        code, data, err = self.run_cmd("queue", "--label", "docs")
        self.assertEqual(code, 0, err)
        self.assertEqual(data["count"], 101)

    def test_limit_marks_a_cut_short_listing(self):
        self.gh.route(
            rf"GET {I}\?state=open&labels=ready&per_page=100&page=1", [issue(1), issue(2), issue(3)]
        )
        code, data, _ = self.run_cmd("queue", "--limit", "2")
        self.assertEqual((code, data["count"], data["truncated"]), (0, 2, True))
        code, data, _ = self.run_cmd("queue", "--limit", "3")
        self.assertEqual((data["count"], data["truncated"]), (3, False))

    def test_status_names_map_to_their_label(self):
        self.gh.route(rf"GET {I}\?state=open&labels=needs-owner&per_page=100&page=1", [issue(8)])
        code, data, err = self.run_cmd("queue", "--status", "Needs input")
        self.assertEqual((code, data["count"]), (0, 1), err)

    def test_queue_reads_each_canonical_status(self):
        for label in STATUSES:
            with self.subTest(label=label):
                self.gh.route(
                    rf"GET {I}\?state=open&labels={label}&per_page=100&page=1",
                    [issue(8, labels=[label])],
                )
                code, data, err = self.run_cmd("queue", "--status", label)
                self.assertEqual(code, 0, err)
                self.assertEqual(data["items"][0]["labels"], [label])
        self.assertEqual(self.gh.writes(), [])

    def test_all_repos_searches_the_owner(self):
        self.gh.route(r"GET /users/example-org", {"type": "Organization"})
        found = issue(9)
        found["html_url"] = "https://github.com/example-org/other/issues/9"
        self.gh.route(
            r"GET /search/issues\?q=is%3Aissue%20is%3Aopen%20org%3Aexample-org%20label%3A%22ready%22&per_page=100&page=1",
            {"total_count": 1, "items": [found]},
        )
        code, data, err = self.run_cmd("queue", "--all-repos")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            (data["items"][0]["repo"], data["items"][0]["number"]), ("example-org/other", 9)
        )

    def test_a_listing_that_is_not_a_list_is_an_error(self):
        self.gh.route(rf"GET {I}\?.*", {"message": "odd"})
        code, _, err = self.run_cmd("queue")
        self.assertEqual(code, 4)
        self.assertIn("not a list", err)


class View(Base):
    def test_view_returns_the_issue_and_the_last_human_comments(self):
        self.gh.route(rf"GET {I}/5", issue(5, "Five", labels=["ready"], body="b"))
        self.gh.route(
            rf"GET {I}/5/comments\?per_page=100&page=1",
            [
                comment(1, "first"),
                comment(2, "bot", login="ci[bot]", kind="Bot"),
                comment(3, "second"),
            ],
        )
        code, data, err = self.run_cmd("view", "5", "--comments", "1")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            (data["number"], data["title"], data["labels"], data["body"]),
            (5, "Five", ["ready"], "b"),
        )
        self.assertEqual([c["body"] for c in data["comments"]], ["second"])

    def test_edges(self):
        self.gh.route(rf"GET {I}/5", issue(5))
        self.gh.route(rf"GET {I}/5/dependencies/blocked_by\?per_page=100", [issue(2)])
        self.gh.route(rf"GET {I}/5/sub_issues\?per_page=100", [])
        code, data, err = self.run_cmd("view", "5", "--edges")
        self.assertEqual(code, 0, err)
        self.assertEqual(([b["number"] for b in data["blocked_by"]], data["sub_issues"]), ([2], []))


class Create(Base):
    def setUp(self):
        super().setUp()
        self.body = Path(self.gh.root, "body.md")
        self.body.write_text("## Acceptance criteria\n\n- [ ] AC1 works\n", encoding="utf-8")

    def test_create_posts_one_issue_with_its_labels_and_no_project(self):
        self.gh.route(rf"POST {I}", {"status": 201, "body": issue(12)})
        code, data, err = self.run_cmd(
            "create",
            "--title",
            "New",
            "--body-file",
            str(self.body),
            "--label",
            "docs",
            "--status",
            "Ready",
            "--priority",
            "high",
            "--project",
            "7",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(data["number"], 12)
        (post,) = [c for c in self.gh.writes() if c["path"] == I]
        self.assertEqual(post["body"]["labels"], ["docs", "ready", "p1"])
        self.assertEqual(post["body"]["title"], "New")
        self.assertEqual(self.write_paths(), [("POST", I)])

    def test_field_status_and_priority_become_labels_and_other_fields_are_noted(self):
        self.gh.route(rf"POST {I}", {"status": 201, "body": issue(12)})
        code, _, err = self.run_cmd(
            "create",
            "--title",
            "New",
            "--body-stdin",
            "--field",
            "Status=Ready",
            "--field",
            "Priority=p2",
            "--field",
            "Lane=x",
            stdin="body",
        )
        self.assertEqual(code, 0, err)
        self.assertIn("--field Lane is ignored", err)
        (post,) = self.gh.writes()
        self.assertEqual(post["body"]["labels"], ["ready", "p2"])

    def test_explicit_create_status_replaces_competing_labels(self):
        self.gh.route(rf"POST {I}", issue(12))
        code, data, err = self.run_cmd(
            "create",
            "--title",
            "New",
            "--body-stdin",
            "--label",
            "Ready",
            "--label",
            "blocked",
            "--label",
            "area:dx",
            "--status",
            "blocked-upstream",
            stdin="body",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(data["labels"], ["area:dx", "blocked-upstream"])
        self.assertEqual(self.gh.writes()[0]["body"]["labels"], data["labels"])

    def test_create_refuses_competing_status_labels_without_an_explicit_choice(self):
        code, _, _ = self.run_cmd(
            "create",
            "--title",
            "New",
            "--body-stdin",
            "--label",
            "ready",
            "--label",
            "needs-triage",
            stdin="body",
        )
        self.assertEqual(code, 2)
        self.assertEqual(self.gh.calls(), [])

    def test_create_refuses_unaudited_claims_through_all_inputs(self):
        for flags in (
            ["--status", "Queued"],
            ["--label", "IN-PROGRESS"],
            ["--field", "Status=In progress"],
            ["--status", "queued", "--field", "Status=ready"],
        ):
            with self.subTest(flags=flags):
                code, _, err = self.run_cmd(
                    "create", "--title", "New", "--body-stdin", *flags, stdin="body"
                )
                self.assertEqual(code, 2, err)
                self.assertIn("tracker claim", err)
                self.assertIn("run-drive queue", err)
        self.assertEqual(self.gh.calls(), [])

    def test_a_missing_working_label_is_created_first(self):
        self.default_standard(
            {
                "labels": {
                    "managed": [
                        {"name": "ready", "color": "0e8a16", "description": "Ready to start"},
                    ]
                }
            }
        )
        self.missing_labels("ready")
        code, _, err = self.run_cmd(
            "create", "--title", "New", "--body-stdin", "--status", "ready", stdin="body"
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.write_paths(), [("POST", L), ("POST", I)])

    def test_create_uses_only_managed_labels_from_the_explicit_standard(self):
        default = self.default_standard(
            {"labels": {"managed": [{"name": "p1", "color": "000000", "description": "Other"}]}}
        )
        standard = default.parent / "explicit.json"
        standard.write_text(
            json.dumps(
                {
                    "labels": {
                        "managed": [
                            {"name": "p1", "color": "d73a4a", "description": "Highest priority"},
                            {
                                "name": "area:dx",
                                "color": "0e7490",
                                "description": "Developer experience",
                            },
                        ],
                        "keep": ["dependencies"],
                        "renames": {"priority:high": "p1"},
                        "repo_local": {REPO: ["product"]},
                    }
                }
            ),
            encoding="utf-8",
        )
        self.missing_labels("p1", "area%3Adx")
        code, data, err = self.run_cmd(
            "create",
            "--title",
            "New",
            "--body-stdin",
            "--priority",
            "high",
            "--label",
            "area:dx",
            "--label",
            "dependencies",
            "--label",
            "priority:high",
            "--label",
            "product",
            stdin="body",
            env=self.gh.env(TRACKER_LABEL_STANDARD=str(standard)),
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(
            data["labels"], ["area:dx", "dependencies", "priority:high", "product", "p1"]
        )
        self.assertEqual(
            [c["body"] for c in self.gh.writes()[:-1]],
            [
                {"name": "area:dx", "color": "0e7490", "description": "Developer experience"},
                {"name": "p1", "color": "d73a4a", "description": "Highest priority"},
            ],
        )
        self.assertEqual(
            [c["path"] for c in self.gh.calls() if c["method"] == "GET"],
            [f"{L}/area%3Adx", f"{L}/p1"],
        )

    def test_missing_priority_uses_the_standard_checkout(self):
        self.default_standard(
            {
                "labels": {
                    "managed": [
                        {"name": "p1", "color": "d73a4a", "description": "Highest priority"},
                    ]
                }
            }
        )
        self.gh.routes.clear()
        self.gh.route(rf"GET {I}/5", issue(5, labels=["p2"]))
        self.gh.route(rf"GET {L}/p1", {"status": 404, "body": {}})
        self.gh.route(rf"POST {L}", {})
        self.gh.route(rf"POST {I}/5/labels", [])
        self.gh.route(rf"DELETE {I}/5/labels/p2", [])
        code, _, err = self.run_cmd("priority", "5", "high")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            self.gh.writes()[0]["body"],
            {"name": "p1", "color": "d73a4a", "description": "Highest priority"},
        )

    def test_missing_default_standard_refuses_to_create_a_missing_label(self):
        self.missing_labels("ready")
        code, _, err = self.run_cmd(
            "create", "--title", "New", "--body-stdin", "--status", "ready", stdin="body"
        )
        self.assertEqual(code, 3, err)
        self.assertIn("TRACKER_LABEL_STANDARD", err)
        self.assertEqual(self.gh.writes(), [])

    def test_checkout_without_a_labels_block_refuses_to_create_a_missing_label(self):
        self.default_standard({"rulesets": {}})
        self.missing_labels("ready")
        code, _, err = self.run_cmd(
            "create", "--title", "New", "--body-stdin", "--status", "ready", stdin="body"
        )
        self.assertEqual(code, 3, err)
        self.assertIn("labels.managed", err)
        self.assertEqual(self.gh.writes(), [])

    def test_existing_labels_do_not_need_a_readable_standard(self):
        self.gh.route(rf"POST {I}", {"status": 201, "body": issue(12)})
        path = self.gh.root / "missing.json"
        code, data, err = self.run_cmd(
            "create",
            "--title",
            "New",
            "--body-stdin",
            "--status",
            "ready",
            "--label",
            "project-local",
            stdin="body",
            env=self.gh.env(TRACKER_LABEL_STANDARD=str(path)),
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(data["labels"], ["project-local", "ready"])
        self.assertEqual(self.write_paths(), [("POST", I)])

    def test_invalid_explicit_standard_refuses_before_label_writes(self):
        self.missing_labels("ready")
        path = self.gh.root / "invalid.json"
        for content in (
            None,
            "not JSON",
            "{}",
            '{"labels":{"managed":[{"name":"ready","color":"bad"}]}}',
        ):
            with self.subTest(content=content):
                if content is not None:
                    path.write_text(content, encoding="utf-8")
                code, _, err = self.run_cmd(
                    "create",
                    "--title",
                    "New",
                    "--body-stdin",
                    "--status",
                    "ready",
                    stdin="body",
                    env=self.gh.env(TRACKER_LABEL_STANDARD=str(path)),
                )
                self.assertEqual(code, 3, err)
                self.assertIn("TRACKER_LABEL_STANDARD", err)
                self.assertEqual(self.gh.calls()[-1]["path"], f"{L}/ready")
                self.assertEqual(self.gh.writes(), [])

    def default_standard(self, data):
        path = self.gh.root / ".config" / "tracker" / "repo-settings-standard.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def missing_labels(self, *names):
        self.gh.routes.clear()
        for name in names:
            self.gh.route(rf"GET {L}/{name}", {"status": 404, "body": {}})
        self.gh.route(rf"POST {L}", {})
        self.gh.route(rf"POST {I}", {"status": 201, "body": issue(12)})

    def test_parent_and_blockers_are_linked(self):
        self.gh.route(rf"POST {I}", {"status": 201, "body": issue(12)})
        self.gh.route(rf"POST {I}/3/sub_issues", {"status": 201, "body": {}})
        self.gh.route(rf"GET {I}/4", issue(4))
        self.gh.route(rf"POST {I}/12/dependencies/blocked_by", {"status": 201, "body": {}})
        code, _, err = self.run_cmd(
            "create",
            "--title",
            "New",
            "--body-stdin",
            "--parent",
            "3",
            "--blocked-by",
            "4",
            stdin="b",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(
            [c["body"] for c in self.gh.writes()[1:]], [{"sub_issue_id": 1012}, {"issue_id": 1004}]
        )

    def test_a_failed_link_still_names_the_new_issue(self):
        self.gh.route(rf"POST {I}", {"status": 201, "body": issue(12)})
        self.gh.route(rf"POST {I}/3/sub_issues", {"status": 422, "body": {"message": "nope"}})
        code, data, _ = self.run_cmd(
            "create", "--title", "New", "--body-stdin", "--parent", "3", stdin="b"
        )
        self.assertEqual((code, data["number"], data["failed"]), (4, 12, "parent"))

    def test_a_secret_in_the_body_is_refused_before_any_write(self):
        code, _, err = self.run_cmd(
            "create", "--title", "New", "--body-stdin", stdin=f"token {SECRET}"
        )
        self.assertEqual(code, 3)
        self.assertNotIn(SECRET, err)
        self.assertEqual(self.gh.writes(), [])

    def test_a_bad_priority_is_a_usage_error(self):
        code, _, _ = self.run_cmd(
            "create", "--title", "New", "--body-stdin", "--priority", "whenever", stdin="b"
        )
        self.assertEqual(code, 2)
        self.assertEqual(self.gh.calls(), [])

    def test_create_refuses_conflicting_explicit_status_sources(self):
        for flags in (
            ["--status", "ready", "--field", "Status=blocked"],
            ["--field", "Status=ready", "--field", "Status=blocked"],
        ):
            with self.subTest(flags=flags):
                code, _, _ = self.run_cmd(
                    "create", "--title", "New", "--body-stdin", *flags, stdin="body"
                )
                self.assertEqual(code, 2)
        self.assertEqual(self.gh.calls(), [])
        self.gh.route(rf"POST {I}", {"status": 201, "body": issue(12)})
        code, data, err = self.run_cmd(
            "create",
            "--title",
            "New",
            "--body-stdin",
            "--status",
            "ready",
            "--field",
            "Status=Ready",
            stdin="body",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(data["labels"], ["ready"])


class Claim(Base):
    def routes(
        self,
        labels=("ready", "p2"),
        comments=(),
        *,
        add=None,
        audit=None,
        drop=None,
        reread=None,
        verified=None,
        timeline=None,
    ):
        self.gh.route(rf"GET {L}/in-progress", {"name": "in-progress"})
        row = issue(5, labels=labels)
        after = issue(
            5, labels=["in-progress", *(label for label in labels if label not in STATUSES)]
        )
        self.gh.route(
            rf"GET {I}/5",
            row,
            row if reread is None else reread,
            after if verified is None else verified,
        )
        self.gh.route(rf"GET {I}/5/comments\?per_page=100&page=1", list(comments))
        if timeline is None and labels:
            timeline = [label_event(labels[0]), *({**c, "event": "commented"} for c in comments)]
        self.gh.route(rf"GET {I}/5/timeline\?per_page=100&page=1", timeline)
        written = [{"name": label} for label in dict.fromkeys((*labels, "in-progress"))]
        self.gh.route(rf"POST {I}/5/labels", written if add is None else add)
        self.gh.route(rf"POST {I}/5/comments", {"html_url": "c"} if audit is None else audit)
        self.gh.route(rf"DELETE {I}/5/labels/.*", [] if drop is None else drop)

    def event(self, label, holder, association="MEMBER"):
        return claim_comment(label, holder, association)

    def claim(self, holder=HOLDER, *flags):
        return self.run_cmd("claim", "5", "--holder", holder, *flags)

    def test_claim_confirms_one_status_before_posting_exact_audit(self):
        self.routes()
        code, data, err = self.claim(HOLDER, "--lane", "L1", "--force")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            (data["lane"], data["added"], data["removed"]), ("L1", ["in-progress"], ["ready"])
        )
        self.assertEqual(
            self.write_paths(),
            [
                ("POST", f"{I}/5/labels"),
                ("DELETE", f"{I}/5/labels/ready"),
                ("POST", f"{I}/5/comments"),
            ],
        )
        self.assertEqual(
            [(c["method"], c["path"]) for c in self.gh.calls()[-2:]],
            [("GET", f"{I}/5"), ("POST", f"{I}/5/comments")],
        )
        add, _, audit = self.gh.writes()
        self.assertEqual(add["body"], {"labels": ["in-progress"]})
        self.assertIsNotNone(
            re.fullmatch(
                rf"Claim: in-progress by {HOLDER} at \d{{4}}-\d\d-\d\dT\d\d:\d\d:\d\dZ",
                audit["body"]["body"],
            )
        )

    def test_claim_promotes_same_run_queued_even_if_an_outsider_comments(self):
        self.routes(
            ["queued", "follow-up"],
            [self.event("queued", RUN_HOLDER), {**self.event("queued", "other", "NONE"), "id": 2}],
        )
        code, data, err = self.claim(RUN_HOLDER)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["removed"], ["queued"])
        self.assertIn(f" by {RUN_HOLDER} at ", self.gh.writes()[-1]["body"]["body"])

    def test_claim_leaves_a_confirmed_current_self_claim_alone(self):
        self.routes(["in-progress"], [self.event("in-progress", HOLDER)])
        code, data, err = self.claim()
        self.assertEqual(code, 0, err)
        self.assertEqual(data["skipped"], "already-in-progress")
        self.assertEqual(self.gh.writes(), [])

    def test_claim_does_not_reuse_an_audit_after_the_status_is_readded(self):
        for label in ("queued", "in-progress"):
            with self.subTest(label=label):
                self.gh.routes.clear()
                audit = self.event(label, HOLDER)
                self.routes(
                    [label],
                    [audit],
                    timeline=[
                        label_event(label),
                        {**audit, "event": "commented"},
                        label_event(label, "unlabeled", 2, 11),
                        label_event(label, "labeled", 3, 12),
                    ],
                )
                code, data, err = self.claim()
                self.assertEqual(code, 0, err)
                self.assertEqual(data.get("skipped"), "claim-held-by-another-or-unverified")
                self.assertEqual(self.gh.writes(), [])

    def test_claim_holds_if_the_timeline_is_unreadable_or_ambiguous(self):
        label = "in-progress"
        audit = self.event(label, HOLDER)
        audit_event = {**audit, "event": "commented"}
        for timeline in (
            {"status": 500, "body": {}},
            [],
            [label_event(label), None],
            [audit_event, label_event(label, second=1)],
            [
                label_event(label),
                label_event(label, "unlabeled", 1, 11),
                label_event(label, "labeled", 1, 12),
                audit_event,
            ],
            [label_event(label), {**audit_event, "updated_at": "2026-01-12T04:00:02Z"}],
            [
                label_event(label),
                audit_event,
                {**self.event(label, "another-session"), "id": 2, "event": "commented"},
            ],
        ):
            with self.subTest(timeline=timeline):
                self.gh.routes.clear()
                self.routes([label], [audit], timeline=timeline)
                code, data, err = self.claim()
                self.assertEqual(code, 0, err)
                self.assertEqual(data.get("skipped"), "claim-held-by-another-or-unverified")
                self.assertEqual(self.gh.writes(), [])

    def test_claim_uses_timeline_order_for_one_assignment_and_audit_in_the_same_second(self):
        label = "in-progress"
        audit = self.event(label, HOLDER)
        self.routes(
            [label],
            [audit],
            timeline=[label_event(label, second=1), {**audit, "event": "commented"}],
        )
        code, data, err = self.claim()
        self.assertEqual((code, data.get("skipped")), (0, "already-in-progress"), err)
        self.assertEqual(self.gh.writes(), [])

    def test_claim_skips_alien_unrecorded_conflicting_and_non_ready_statuses(self):
        for labels, comments in (
            (["in-progress"], [self.event("in-progress", "another-session")]),
            (["queued"], []),
            (["ready", "in-progress"], [self.event("in-progress", HOLDER)]),
            (["ready", "blocked-upstream"], []),
            ([], []),
        ):
            with self.subTest(labels=labels):
                self.gh.routes.clear()
                self.routes(labels, comments)
                code, data, err = self.claim(HOLDER, "--force")
                self.assertEqual(code, 0, err)
                self.assertIn("skipped", data)
                self.assertEqual(self.gh.writes(), [])

    def test_claim_does_not_reactivate_a_stale_target_audit(self):
        self.routes(comments=[self.event("in-progress", HOLDER)])
        code, data, err = self.claim()
        self.assertEqual(code, 0, err)
        self.assertEqual(data["skipped"], "stale-in-progress-audit")
        self.assertEqual(self.gh.writes(), [])

    def test_claim_skips_if_status_changes_during_preflight(self):
        self.routes(reread=issue(5, labels=["queued"]))
        code, data, err = self.claim()
        self.assertEqual(code, 0, err)
        self.assertIn("skipped", data)
        self.assertEqual(self.gh.writes(), [])

    def test_claim_requires_a_safe_explicit_holder(self):
        code, _, err = self.run_cmd("claim", "5", "--lane", "L1")
        self.assertEqual(code, 2)
        self.assertIn("--holder", err)
        for holder in (
            "",
            "two words",
            "session-123\n",
            "run-20260112-1",
            RUN_HOLDER.upper(),
            "bad-/repo:run-20260112-1",
            SECRET,
        ):
            with self.subTest(holder=holder):
                code, _, err = self.claim(holder, "--lane", "L1")
                self.assertIn(code, (2, 3), err)
                self.assertNotIn(SECRET, err)
        self.assertEqual(self.gh.calls(), [])

    def test_claim_does_not_comment_or_drop_ready_if_add_failed_or_lacks_confirmation(self):
        for response in ({"status": 422, "body": {"message": "no label"}}, [{"name": "ready"}]):
            with self.subTest(response=response):
                self.gh.routes.clear()
                self.routes(add=response)
                code, data, err = self.claim()
                self.assertEqual(code, 4, err)
                self.assertEqual(data["failed"], "add-status")
        self.assertEqual(self.write_paths(), [("POST", f"{I}/5/labels")] * 2)

    def test_claim_surfaces_audit_failure_and_will_not_retry_a_partial_claim(self):
        self.routes(audit={"status": 500, "body": {"message": "audit unavailable"}})
        code, data, err = self.claim()
        self.assertEqual(
            (code, data.get("failed"), data.get("added"), data.get("removed")),
            (4, "audit", ["in-progress"], ["ready"]),
            err,
        )
        self.assertIn("before retrying", err)
        self.gh.routes.clear()
        self.routes(["in-progress"])
        code, data, err = self.claim()
        self.assertEqual(code, 0, err)
        self.assertIn("skipped", data)
        self.assertEqual(
            self.write_paths(),
            [
                ("POST", f"{I}/5/labels"),
                ("DELETE", f"{I}/5/labels/ready"),
                ("POST", f"{I}/5/comments"),
            ],
        )

    def test_claim_surfaces_cleanup_failure_without_posting_an_audit(self):
        self.routes(drop={"status": 500, "body": {"message": "cleanup unavailable"}})
        code, data, err = self.claim()
        self.assertEqual(
            (code, data.get("failed"), data.get("comment"), data.get("removed")),
            (4, "remove-status", None, []),
            err,
        )
        self.assertEqual(
            self.write_paths(), [("POST", f"{I}/5/labels"), ("DELETE", f"{I}/5/labels/ready")]
        )

    def test_claim_stops_if_add_lacks_predecessor(self):
        self.routes(add=[{"name": "in-progress"}])
        code, data, err = self.claim()
        self.assertEqual(
            (code, data.get("failed"), data.get("added"), data.get("removed")),
            (4, "add-status", [], []),
            err,
        )
        self.assertEqual(self.write_paths(), [("POST", f"{I}/5/labels")])

    def test_claim_stops_if_predecessor_is_missing_at_delete(self):
        self.routes(
            add=[{"name": "in-progress"}, {"name": "ready"}],
            drop={"status": 404, "body": {"message": "ready already removed"}},
        )
        code, data, err = self.claim()
        self.assertEqual(
            (code, data.get("failed"), data.get("removed")), (4, "remove-status", []), err
        )
        self.assertEqual(
            self.write_paths(), [("POST", f"{I}/5/labels"), ("DELETE", f"{I}/5/labels/ready")]
        )

    def test_claim_does_not_audit_when_single_status_cannot_be_verified(self):
        self.routes(verified=issue(5, labels=["ready", "in-progress"]))
        code, data, err = self.claim()
        self.assertEqual((code, data.get("failed")), (4, "verify-status"), err)
        self.assertEqual(
            self.write_paths(), [("POST", f"{I}/5/labels"), ("DELETE", f"{I}/5/labels/ready")]
        )

    def test_claim_rejects_invalid_run_date_in_holder(self):
        for bad in ("example-org/repo:run-20269999-1", "example-org/repo:run-20260230-1"):
            with self.subTest(bad=bad):
                code, _, err = self.claim(bad)
                self.assertEqual(code, 2, err)
        self.assertEqual(self.gh.calls(), [])

    def test_latest_claim_rejects_invalid_holder_or_invalid_utc_timestamp(self):
        for bad_line in (
            "Claim: queued by bad/holder at 2026-01-12T04:00:01Z",
            "Claim: queued by session-123 at 2026-02-30T04:00:01Z",
            "Claim: queued by session-123 at 2026-01-12T04:00:01+02:00",
        ):
            with self.subTest(line=bad_line):
                self.gh.routes.clear()
                comment_row = dict(
                    comment(1, bad_line),
                    author_association="MEMBER",
                    created_at="2026-01-12T04:00:01Z",
                    updated_at="2026-01-12T04:00:01Z",
                )
                self.routes(["queued"], [comment_row])
                code, data, err = self.claim("session-123")
                self.assertEqual(code, 0, err)
                self.assertEqual(data.get("skipped"), "claim-held-by-another-or-unverified")
                self.assertEqual(self.gh.writes(), [])
        # Invalid timestamp on an old Claim comment must not block a ready issue as stale-in-progress-audit.
        self.gh.routes.clear()
        bad_stale = dict(
            comment(1, "Claim: in-progress by session-123 at 2026-99-99T00:00:00Z"),
            author_association="MEMBER",
            created_at="2026-01-12T04:00:01Z",
            updated_at="2026-01-12T04:00:01Z",
        )
        self.routes(["ready"], [bad_stale])
        code, data, err = self.claim("session-123")
        self.assertEqual(code, 0, err)
        self.assertEqual(data.get("added"), ["in-progress"])
        # Valid +00:00 UTC ISO 8601 is accepted.
        self.gh.routes.clear()
        utc_plus = dict(
            comment(1, f"Claim: queued by {HOLDER} at 2026-01-12T04:00:01+00:00"),
            author_association="MEMBER",
            created_at="2026-01-12T04:00:01Z",
            updated_at="2026-01-12T04:00:01Z",
        )
        self.routes(["queued"], [utc_plus])
        code, data, err = self.claim(HOLDER)
        self.assertEqual((code, data.get("removed")), (0, ["queued"]), err)


def claim_comment(label, holder, association="MEMBER"):
    at = "2026-01-12T04:00:01Z"
    return dict(
        comment(1, f"Claim: {label} by {holder} at {at}"),
        author_association=association,
        created_at=at,
        updated_at=at,
    )


def label_event(label, event="labeled", second=0, ident=10):
    return {
        "id": ident,
        "event": event,
        "label": {"name": label},
        "created_at": f"2026-01-12T04:00:{second:02}Z",
    }


class Labels(Base):
    def release_routes(
        self,
        target,
        *,
        previous="in-progress",
        verified=None,
        posted=None,
        timeline=None,
        latest=None,
    ):
        before = issue(5, labels=[previous, "area:dx"])
        after = issue(5, labels=[target, "area:dx"])
        audit = claim_comment(previous, HOLDER)
        self.gh.route(rf"GET {I}/5", before, before, after if verified is None else verified)
        self.gh.route(
            rf"GET {I}/5/comments\?per_page=100&page=1",
            [audit],
            [audit] if latest is None else latest,
        )
        if timeline is None:
            timeline = [label_event(previous), {**audit, "event": "commented"}]
        self.gh.route(rf"GET {I}/5/timeline\?per_page=100&page=1", timeline)
        self.gh.route(rf"POST {I}/5/labels", [{"name": n} for n in (previous, target, "area:dx")])
        self.gh.route(rf"DELETE {I}/5/labels/{previous}", [])
        self.gh.route(
            rf"POST {I}/5/comments",
            {"html_url": "release-url", "author_association": "MEMBER"}
            if posted is None
            else posted,
        )

    def test_status_releases_the_verified_claim_so_ready_can_be_claimed_again(self):
        self.release_routes("ready")
        code, data, err = self.run_cmd("status", "5", "ready")
        self.assertEqual((code, data.get("release")), (0, "release-url"), err)
        self.assertEqual(
            self.write_paths(),
            [
                ("POST", f"{I}/5/labels"),
                ("DELETE", f"{I}/5/labels/in-progress"),
                ("POST", f"{I}/5/comments"),
            ],
        )
        self.assertEqual(
            [(c["method"], c["path"]) for c in self.gh.calls()[-2:]],
            [("GET", f"{I}/5"), ("POST", f"{I}/5/comments")],
        )
        release = self.gh.writes()[-1]["body"]["body"]
        self.assertRegex(
            release,
            rf"^Released: ready by tracker at \d{{4}}-\d\d-\d\dT\d\d:\d\d:\d\dZ: .+{HOLDER}",
        )
        self.gh.routes.clear()
        self.gh.route(rf"GET {L}/in-progress", {"name": "in-progress"})
        self.gh.route(
            rf"GET {I}/5",
            issue(5, labels=["ready"]),
            issue(5, labels=["ready"]),
            issue(5, labels=["in-progress"]),
        )
        self.gh.route(
            rf"GET {I}/5/comments\?per_page=100&page=1",
            [
                claim_comment("in-progress", HOLDER),
                dict(comment(2, release), author_association="MEMBER"),
            ],
        )
        self.gh.route(rf"POST {I}/5/labels", [{"name": "ready"}, {"name": "in-progress"}])
        self.gh.route(rf"DELETE {I}/5/labels/ready", [])
        self.gh.route(rf"POST {I}/5/comments", {"html_url": "claim-url"})
        code, data, err = self.run_cmd("claim", "5", "--holder", "another-session")
        self.assertEqual((code, data.get("comment")), (0, "claim-url"), err)

    def test_handoff_keeps_its_text_in_the_verified_release_comment(self):
        self.release_routes("needs-owner", previous="queued")
        code, data, err = self.run_cmd(
            "handoff", "5", "--scope", "s", "--verified", "v", "--blockers", "b", "--next", "n"
        )
        self.assertEqual(
            (code, data.get("release"), data.get("comment")), (0, "release-url", "release-url"), err
        )
        (audit,) = [c for c in self.gh.writes() if c["path"].endswith("/comments")]
        self.assertTrue(audit["body"]["body"].startswith("Released: needs-owner by tracker at "))
        self.assertIn(f"ended the queued claim held by {HOLDER}", audit["body"]["body"])
        self.assertIn("\n\nHandoff\n\n**Scope:** s", audit["body"]["body"])

    def test_status_does_not_report_release_if_it_cannot_verify_the_new_status(self):
        self.release_routes("ready", verified=issue(5, labels=["ready", "in-progress"]))
        code, data, err = self.run_cmd("status", "5", "ready")
        self.assertEqual((code, data.get("failed")), (4, "verify-status"), err)
        self.assertNotIn("release", data)
        self.assertEqual(
            self.write_paths(), [("POST", f"{I}/5/labels"), ("DELETE", f"{I}/5/labels/in-progress")]
        )

    def test_status_reports_partial_release_if_the_audit_cannot_be_posted(self):
        self.release_routes("ready", posted={"status": 500, "body": {}})
        code, data, err = self.run_cmd("status", "5", "ready")
        self.assertEqual(
            (code, data.get("failed"), data.get("added"), data.get("removed")),
            (4, "release-audit", ["ready"], ["in-progress"]),
            err,
        )
        self.assertNotIn("release", data)
        self.assertIn("tracker --help", err)
        self.assertEqual(len(self.gh.writes()), 3)

    def test_status_refuses_to_release_an_unverified_claim(self):
        self.release_routes("ready", timeline=[])
        code, _, err = self.run_cmd("status", "5", "ready")
        self.assertEqual(code, 3, err)
        self.assertIn("tracker --help", err)
        self.assertEqual(self.gh.writes(), [])

    def test_status_does_not_release_a_newer_audit(self):
        newer = {**claim_comment("in-progress", "another-session"), "id": 2}
        self.release_routes("ready", latest=[newer])
        code, data, err = self.run_cmd("status", "5", "ready")
        self.assertEqual((code, data.get("failed")), (4, "verify-status"), err)
        self.assertEqual(
            self.write_paths(), [("POST", f"{I}/5/labels"), ("DELETE", f"{I}/5/labels/in-progress")]
        )

    def test_status_does_not_report_an_untrusted_release_as_success(self):
        self.release_routes(
            "ready", posted={"html_url": "untrusted-url", "author_association": "NONE"}
        )
        code, data, err = self.run_cmd("status", "5", "ready")
        self.assertEqual(
            (code, data.get("failed"), data.get("untrusted_release")),
            (4, "release-audit", "untrusted-url"),
            err,
        )
        self.assertNotIn("release", data)
        self.assertEqual(len(self.gh.writes()), 3)

    def test_status_sets_that_label_and_removes_all_competing_statuses(self):
        current = [label for label in STATUSES if label != "needs-triage"] + [
            "P2",
            "area:dx",
            "follow-up",
            "custom",
        ]
        self.gh.route(rf"GET {I}/5", issue(5, labels=current))
        self.gh.route(rf"GET {I}/5/comments\?per_page=100&page=1", [])
        self.gh.route(rf"POST {I}/5/labels", [])
        self.gh.route(rf"DELETE {I}/5/labels/.*", [])
        code, data, err = self.run_cmd("status", "5", "needs-triage")
        self.assertEqual(code, 0, err)
        self.assertEqual(data["removed"], current[:6])
        self.assertEqual(
            self.write_paths(),
            [("POST", f"{I}/5/labels"), *[("DELETE", f"{I}/5/labels/{n}") for n in current[:6]]],
        )
        self.assertEqual(self.gh.writes()[0]["body"], {"labels": ["needs-triage"]})

    def test_status_and_handoff_refuse_unaudited_claims(self):
        handoff = (
            "handoff",
            "5",
            "--scope",
            "s",
            "--verified",
            "v",
            "--blockers",
            "b",
            "--next",
            "n",
        )
        for argv in (
            ("status", "5", "queued"),
            ("status", "5", "--text", "In progress"),
            (*handoff, "--status", "in-progress"),
        ):
            with self.subTest(argv=argv):
                code, _, err = self.run_cmd(*argv)
                self.assertEqual(code, 2, err)
                self.assertIn("tracker claim", err)
                self.assertIn("run-drive queue", err)
        self.assertEqual(self.gh.calls(), [])

    def test_status_text_that_is_a_state_word_sets_the_label(self):
        self.gh.route(rf"GET {I}/5", issue(5, labels=[]))
        self.gh.route(rf"POST {I}/5/labels", [])
        code, _, err = self.run_cmd("status", "5", "--text", "Blocked")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.gh.writes()[0]["body"], {"labels": ["blocked"]})

    def test_status_text_is_posted_as_a_comment(self):
        self.gh.route(rf"GET {I}/5", issue(5))
        self.gh.route(rf"POST {I}/5/comments", {"status": 201, "body": {"html_url": "u"}})
        note = Path(self.gh.root, "note.md")
        note.write_text("halfway there", encoding="utf-8")
        code, data, err = self.run_cmd("status", "5", "--file", str(note))
        self.assertEqual(code, 0, err)
        self.assertEqual(data["comment"], "u")
        self.assertEqual(self.gh.writes()[0]["body"], {"body": "halfway there"})

    def test_status_needs_something_to_do_and_a_known_state(self):
        self.assertEqual(self.run_cmd("status", "5")[0], 2)
        self.assertEqual(self.run_cmd("status", "5", "someday")[0], 2)
        self.assertEqual(self.gh.calls(), [])

    def test_handoff_sets_needs_owner_and_posts_the_four_parts(self):
        self.gh.route(rf"GET {I}/5", issue(5, labels=["ready"]))
        self.gh.route(rf"POST {I}/5/labels", [])
        self.gh.route(rf"DELETE {I}/5/labels/ready", [])
        self.gh.route(rf"POST {I}/5/comments", {"status": 201, "body": {"html_url": "c"}})
        code, data, err = self.run_cmd(
            "handoff",
            "5",
            "--scope",
            "s",
            "--verified",
            "v",
            "--blockers",
            "b",
            "--next",
            "n",
            "--status",
            "Needs input",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(data["added"], ["needs-owner"])
        text = self.gh.writes()[-1]["body"]["body"]
        for part in ("**Scope:** s", "**Verified:** v", "**Blockers:** b", "**Next:** n"):
            self.assertIn(part, text)

    def test_handoff_sets_blocked_upstream_without_touching_unrelated_labels(self):
        self.gh.route(rf"GET {I}/5", issue(5, labels=["in-progress", "needs-triage", "area:dx"]))
        self.gh.route(rf"GET {I}/5/comments\?per_page=100&page=1", [])
        self.gh.route(rf"POST {I}/5/labels", [])
        self.gh.route(rf"DELETE {I}/5/labels/.*", [])
        self.gh.route(rf"POST {I}/5/comments", {"html_url": "c"})
        code, data, err = self.run_cmd(
            "handoff",
            "5",
            "--scope",
            "s",
            "--verified",
            "v",
            "--blockers",
            "b",
            "--next",
            "n",
            "--status",
            "blocked-upstream",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(data["added"], ["blocked-upstream"])
        self.assertEqual(set(data["removed"]), {"in-progress", "needs-triage"})
        self.assertEqual(data["comment"], "c")

    def test_priority_sets_one_p_label(self):
        self.gh.route(rf"GET {I}/5", issue(5, labels=["p3", "priority:low"]))
        self.gh.route(rf"POST {I}/5/labels", [])
        self.gh.route(rf"DELETE {I}/5/labels/p3", [])
        code, data, err = self.run_cmd("priority", "5", "high")
        self.assertEqual(code, 0, err)
        self.assertEqual((data["priority"], data["added"], data["removed"]), ("p1", ["p1"], ["p3"]))

    def test_status_rejects_malformed_claim_comment_text(self):
        self.gh.route(rf"GET {I}/5", issue(5))
        for bad in (
            "Claim: in-progress by bad/holder at 2026-01-12T00:00:00Z",
            "Claim: in-progress by session-1 at 2026-02-30T00:00:00Z",
            "Claim: done by session-1 at 2026-01-12T00:00:00Z",
        ):
            with self.subTest(bad=bad):
                code, _, err = self.run_cmd("status", "5", "--text", bad)
                self.assertEqual(code, 2, err)
        self.assertEqual(self.gh.writes(), [])

    def test_relabel_prevents_setting_multiple_status_labels(self):
        t = tracker.Tracker(REPO, self.gh.env(), io.StringIO(""), io.StringIO(), str(self.gh.root))
        with self.assertRaises(tracker.Fail) as ctx:
            t._relabel(5, add=["ready", "blocked"], remove=[], current=set())
        self.assertEqual(ctx.exception.code, tracker.USAGE)
        with self.assertRaises(tracker.Fail) as ctx:
            t._relabel(5, add=["ready"], remove=[], current={"blocked"})
        self.assertEqual(ctx.exception.code, tracker.REFUSED)
        self.gh.route(rf"POST {I}/5/labels", [{"name": "ready"}, {"name": "blocked"}])
        with self.assertRaises(tracker.Fail) as ctx:
            t._relabel(5, add=["ready"], remove=[], current=set())
        self.assertEqual(ctx.exception.code, tracker.GITHUB)


class Tick(Base):
    BODY = "Intro\n\n## Acceptance criteria\n\n- [ ] AC1 first\n- [ ] AC2 second\n\n## Notes\n- [ ] AC2 not in the section\n"

    def test_tick_edits_one_box_in_the_criteria_section(self):
        ticked = self.BODY.replace("- [ ] AC2 second", "- [x] AC2 second")
        self.gh.route(rf"GET {I}/5", issue(5, body=self.BODY))
        self.gh.route(rf"PATCH {I}/5", issue(5, body=ticked))
        code, data, err = self.run_cmd("tick", "5", "AC2")
        self.assertEqual(code, 0, err)
        self.assertEqual(data["changed"], True)
        self.assertEqual(self.gh.writes()[0]["body"], {"body": ticked})

    def test_an_already_ticked_box_writes_nothing(self):
        self.gh.route(rf"GET {I}/5", issue(5, body=self.BODY.replace("[ ] AC1", "[x] AC1")))
        code, data, _ = self.run_cmd("tick", "5", "1")
        self.assertEqual((code, data["changed"], self.gh.writes()), (0, False, []))

    def test_a_missing_criterion_is_refused(self):
        self.gh.route(rf"GET {I}/5", issue(5, body=self.BODY))
        self.assertEqual(self.run_cmd("tick", "5", "AC9")[0], 3)

    def test_a_body_edited_since_it_was_read_is_not_overwritten(self):
        self.gh.route(
            rf"GET {I}/5",
            issue(5, body=self.BODY),
            issue(5, body=self.BODY + "\nedited meanwhile\n"),
        )
        self.gh.route(rf"PATCH {I}/5", issue(5, body=self.BODY))
        code, _, err = self.run_cmd("tick", "5", "AC1")
        self.assertEqual(code, 3, err)
        self.assertIn("changed while ticking", err)
        self.assertEqual(self.gh.writes(), [])

    def test_a_body_that_does_not_read_back_ticked_fails(self):
        self.gh.route(rf"GET {I}/5", issue(5, body=self.BODY))
        self.gh.route(rf"PATCH {I}/5", issue(5, body=self.BODY))
        self.assertEqual(self.run_cmd("tick", "5", "AC1")[0], 4)


class Close(Base):
    BODY = "## Acceptance criteria\n\n- [x] AC1 done\n- [ ] AC2 not done\n"

    def routes(self):
        self.gh.route(rf"GET {I}/5", issue(5, body=self.BODY))
        self.gh.route(rf"POST {I}/5/comments", {"status": 201, "body": {"html_url": "c"}})
        self.gh.route(rf"PATCH {I}/5", issue(5, state="closed"))

    def test_close_posts_the_evidence_then_closes(self):
        self.routes()
        code, data, err = self.run_cmd(
            "close", "5", "--pr", "12", "--why", "Merged in PR 12; the gate passed."
        )
        self.assertEqual(code, 0, err)
        comment_call, close_call = self.gh.writes()
        text = comment_call["body"]["body"]
        self.assertIn("Pull request: #12", text)
        self.assertIn("Merged in PR 12; the gate passed.", text)
        self.assertIn("Acceptance criteria left unticked: AC2", text)
        self.assertEqual(close_call["body"], {"state": "closed", "state_reason": "completed"})
        self.assertEqual((data["state"], data["unticked"]), ("closed", ["AC2"]))

    def test_close_needs_no_merged_pull_request_and_reads_no_pull_request(self):
        self.routes()
        code, _, err = self.run_cmd(
            "close", "5", "--reason", "not-planned", "--why", "Superseded by the label model."
        )
        self.assertEqual(code, 0, err)
        self.assertFalse(
            [c for c in self.gh.calls() if "/pulls" in c["path"] or "check-runs" in c["path"]]
        )
        self.assertEqual(self.gh.writes()[-1]["body"]["state_reason"], "not_planned")

    def test_close_reads_the_evidence_from_a_file(self):
        self.routes()
        evidence = Path(self.gh.root, "evidence.md")
        evidence.write_text("commit abc1234 on main", encoding="utf-8")
        code, _, err = self.run_cmd("close", "5", "--evidence-file", str(evidence))
        self.assertEqual(code, 0, err)
        self.assertIn("commit abc1234 on main", self.gh.writes()[0]["body"]["body"])

    def test_close_with_only_a_pull_request_names_it_as_the_evidence(self):
        self.routes()
        code, data, err = self.run_cmd("close", "5", "--pr", "12")
        self.assertEqual(code, 0, err)
        text = self.gh.writes()[0]["body"]["body"]
        self.assertIn("Closed by pull request #12.", text)
        self.assertEqual(
            (data["state"], self.gh.writes()[1]["body"]["state"]), ("closed", "closed")
        )

    def test_close_names_a_pull_request_in_another_repository_as_given(self):
        self.routes()
        code, _, err = self.run_cmd("close", "5", "--pr", "acme/other-repo.x#12")
        self.assertEqual(code, 0, err)
        text = self.gh.writes()[0]["body"]["body"]
        self.assertIn("Pull request: acme/other-repo.x#12\n", text)
        self.assertIn("Closed by pull request acme/other-repo.x#12.", text)

    def test_close_refuses_a_malformed_pull_request_before_any_call(self):
        bad = ("", "0", "-1", "#12", "abc", "other#12", "acme/other#", "acme/other#0",
               "a/b/c#1", "acme/other#12 x", "https://github.com/acme/other/pull/12")  # fmt: skip
        for value in bad:
            with self.subTest(value=value):
                code, data, err = self.run_cmd("close", "5", f"--pr={value}", "--why", "done")
                self.assertEqual((code, data), (2, None))
                self.assertIn("a pull request is N or OWNER/REPO#N", err)
                if value:
                    self.assertNotIn(value, err)
        self.assertEqual(self.gh.calls(), [])

    def test_close_refuses_empty_evidence_before_any_call(self):
        for argv in (["close", "5"], ["close", "5", "--why", "   "]):
            with self.subTest(argv=argv):
                code, data, err = self.run_cmd(*argv)
                self.assertEqual((code, data), (2, None))
                self.assertIn("evidence", err)
        self.assertEqual(self.gh.calls(), [])

    def test_a_closed_issue_is_left_alone(self):
        self.gh.route(rf"GET {I}/5", issue(5, state="closed"))
        code, data, _ = self.run_cmd("close", "5", "--why", "done")
        self.assertEqual((code, data["changed"], self.gh.writes()), (0, False, []))

    def test_a_secret_in_the_evidence_is_refused(self):
        self.gh.route(rf"GET {I}/5", issue(5))
        code, _, err = self.run_cmd("close", "5", "--why", f"see {SECRET}")
        self.assertEqual(code, 3)
        self.assertNotIn(SECRET, err)
        self.assertEqual(self.gh.writes(), [])


class PullRequests(Base):
    """Issues and pull requests share numbers: a writing verb aimed at a pull request writes nothing."""

    def test_every_writing_verb_refuses_a_pull_request_before_any_write(self):
        self.gh.route(
            rf"GET {I}/7",
            issue(
                7,
                labels=["ready"],
                body="## Acceptance criteria\n\n- [ ] AC1 x\n",
                pull_request={"url": "u"},
            ),
        )
        self.gh.route(r"(POST|PATCH|DELETE|PUT) .*", {"status": 201, "body": {}})
        for argv in (
            ["close", "7", "--pr", "12"],
            ["close", "7", "--why", "done"],
            ["tick", "7", "AC1"],
            ["status", "7", "blocked"],
            ["status", "7", "--text", "a note"],
            ["claim", "7", "--lane", "L1", "--holder", HOLDER],
            ["handoff", "7", "--scope", "s", "--verified", "v", "--blockers", "b", "--next", "n"],
            ["priority", "7", "p1"],
        ):
            with self.subTest(argv=argv):
                code, _, err = self.run_cmd(*argv)
                self.assertEqual(code, 3, err)
                self.assertIn("#7 is a pull request", err)
        self.assertEqual(self.gh.writes(), [])


class OldCommandLines(Base):
    """The command lines the vended recipes and the loop protocol already use keep parsing and working."""

    def test_close_with_a_reason_and_why(self):
        self.gh.route(rf"GET {I}/5", issue(5))
        self.gh.route(rf"POST {I}/5/comments", {"status": 201, "body": {"html_url": "c"}})
        self.gh.route(rf"PATCH {I}/5", issue(5, state="closed"))
        code, _, err = self.run_cmd("close", "5", "--reason", "not-planned", "--why", "Superseded.")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            self.gh.writes()[-1]["body"], {"state": "closed", "state_reason": "not_planned"}
        )

    def test_handoff_with_needs_input(self):
        self.gh.route(rf"GET {I}/5", issue(5, labels=["ready"]))
        self.gh.route(rf"POST {I}/5/labels", [])
        self.gh.route(rf"DELETE {I}/5/labels/ready", [])
        self.gh.route(rf"POST {I}/5/comments", {"status": 201, "body": {"html_url": "c"}})
        code, data, err = self.run_cmd(
            "handoff",
            "5",
            "--scope",
            "s",
            "--verified",
            "v",
            "--blockers",
            "b",
            "--next",
            "n",
            "--status",
            "Needs input",
        )
        self.assertEqual(
            (code, data["added"], data["removed"]), (0, ["needs-owner"], ["ready"]), err
        )

    def test_a_leading_project_option_and_claim_force(self):
        self.gh.route(
            rf"GET {I}/5",
            issue(5, labels=["ready"]),
            issue(5, labels=["ready"]),
            issue(5, labels=["in-progress"]),
        )
        self.gh.route(rf"GET {I}/5/comments\?per_page=100&page=1", [])
        self.gh.route(rf"POST {I}/5/labels", [{"name": "ready"}, {"name": "in-progress"}])
        self.gh.route(rf"POST {I}/5/comments", {"html_url": "c"})
        self.gh.route(rf"DELETE {I}/5/labels/ready", [])
        code, data, err = self.run_cmd(
            "--project", "2", "claim", "5", "--lane", "L1", "--force", "--holder", HOLDER
        )
        self.assertEqual((code, data["removed"]), (0, ["ready"]), err)

    def test_status_with_text_alone(self):
        self.gh.route(rf"GET {I}/5", issue(5))
        self.gh.route(rf"POST {I}/5/comments", {"status": 201, "body": {"html_url": "u"}})
        code, data, err = self.run_cmd(
            "status", "5", "--text", "Lane L1 is on it; gate green locally."
        )
        self.assertEqual((code, data["comment"]), (0, "u"), err)
        self.assertEqual(self.write_paths(), [("POST", f"{I}/5/comments")])


class Retired(Base):
    def test_priority_check_succeeds_with_a_note_and_no_call(self):
        code, data, err = self.run_cmd("priority-check")
        self.assertEqual((code, data), (0, {"retired": "priority-check"}))
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn("no longer does anything", err)
        self.assertEqual(self.gh.calls(), [])


class UsageErrors(Base):
    """Usage errors name the offending option or static message without echoing argument values."""

    def test_unknown_option_names_flag_without_echoing_value(self):
        cases = (
            (["queue", "--bogus=abc123"], "--bogus", ("abc123",)),
            (["queue", "--bogus", "abc123"], "--bogus", ("abc123",)),
            (["queue", "--bogus=abc123 --injected"], "--bogus", ("abc123", "--injected")),
            (["queue", "-S", "abc123"], "-S", ("abc123",)),
        )
        for argv, expected, forbidden in cases:
            with self.subTest(argv=argv):
                code, data, err = self.run_cmd(*argv)
                self.assertEqual((code, data), (2, None))
                self.assertIn(expected, err)
                for secret in forbidden:
                    self.assertNotIn(secret, err)
        self.assertEqual(self.gh.calls(), [])

    def test_argument_errors_name_option_or_message_without_echoing_values(self):
        cases = (
            (
                ["close", "5", "--pr=abc123", "--why", "done"],
                "a pull request is N or OWNER/REPO#N",
                ("abc123",),
            ),
            (
                ["close", "5", "--pr", "abc123", "--why", "done"],
                "a pull request is N or OWNER/REPO#N",
                ("abc123",),
            ),
            (["queue", "--limit=abc123"], "--limit", ("abc123",)),
            (["close", "5", "--reason=abc123", "--why", "done"], "--reason", ("abc123",)),
            (
                ["close", "5", "--reason", "abc123' (choose from 'leaked')", "--why", "done"],
                "--reason",
                ("abc123", "leaked"),
            ),
            (["queue", "--all-repos=abc123"], "--all-repos", ("abc123",)),
            (["create", "--b=abc123"], "--b", ("abc123",)),
            (["create"], "--title", ()),
            (["queue", "abc123"], "", ("abc123",)),
            (["create", "--title", "t", "--", "--abc123"], "", ("abc123",)),
        )
        for argv, expected, forbidden in cases:
            with self.subTest(argv=argv):
                code, data, err = self.run_cmd(*argv)
                self.assertEqual((code, data), (2, None))
                if expected:
                    self.assertIn(expected, err)
                for secret in forbidden:
                    self.assertNotIn(secret, err)
        self.assertEqual(self.gh.calls(), [])

    def test_delimiter_boundary_never_echoes_post_delimiter_values(self):
        cases = (
            (["view", "5", "--", "--ghp_PRIVATE123"], "", ("--ghp_PRIVATE123", "PRIVATE123")),
            (["view", "--", "5", "--ghp_PRIVATE123"], "", ("--ghp_PRIVATE123", "PRIVATE123")),
            (
                ["status", "5", "--bogus=abc123", "--", "--ghp_PRIVATE123", "--also-secret"],
                "--bogus",
                ("abc123", "--ghp_PRIVATE123", "PRIVATE123", "--also-secret"),
            ),
            (["view", "5", "--", "--", "--ghp_PRIVATE123"], "", ("--ghp_PRIVATE123", "PRIVATE123")),
            (["--", "view", "5", "--ghp_PRIVATE123"], "", ("--ghp_PRIVATE123", "PRIVATE123")),
            (["view", "5", "--edges", "--", "--edges"], "", ("--edges",)),
        )
        for argv, expected, forbidden in cases:
            with self.subTest(argv=argv):
                code, data, err = self.run_cmd(*argv)
                self.assertEqual((code, data), (2, None))
                if expected:
                    self.assertIn(expected, err)
                for secret in forbidden:
                    self.assertNotIn(secret, err)
        self.assertEqual(self.gh.calls(), [])


class Settings(Base):
    def test_the_repository_comes_from_the_origin_remote_when_unset(self):
        checkout = Path(self.gh.root, "checkout")
        checkout.mkdir()
        subprocess.run(["git", "init", "-q", str(checkout)], check=True)
        subprocess.run(
            [
                "git",
                "-C",
                str(checkout),
                "remote",
                "add",
                "origin",
                "git@github.com:other-owner/other-repo.git",
            ],
            check=True,
        )
        self.gh.route(r"GET /repos/other-owner/other-repo/issues/5", issue(5))
        env = self.gh.env()
        env.pop("TRACKER_REPO")
        code, _, err = self.run_cmd("view", "5", env=env, cwd=str(checkout))
        self.assertEqual(code, 0, err)

    def test_a_bad_command_line_is_exit_2(self):
        self.assertEqual(self.run_cmd("nonsense")[0], 2)
        self.assertEqual(self.run_cmd("view", "5", "--repo", "not-a-repo")[0], 2)

    def test_a_gh_failure_is_exit_4_with_its_message(self):
        self.gh.route(rf"GET {I}/5", {"status": 500, "body": {"message": "boom"}})
        code, _, err = self.run_cmd("view", "5")
        self.assertEqual(code, 4)
        self.assertIn("boom", err)


class Legacy(Base):
    def test_legacy_reads_the_committed_map_without_calling_github(self):
        checkout = Path(self.gh.root, "checkout")
        (checkout / ".github/tracker").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(checkout)], check=True)
        (checkout / ".github/tracker/id-map.json").write_text(
            json.dumps({"schema": 1, "repo": REPO, "issues": {"ABC-0001": {"number": 7}}})
        )
        code, data, err = self.run_cmd("legacy", "abc-0001", cwd=str(checkout))
        self.assertEqual(code, 0, err)
        self.assertEqual(data["number"], 7)
        self.assertEqual(self.gh.calls(), [])


if __name__ == "__main__":
    unittest.main()
