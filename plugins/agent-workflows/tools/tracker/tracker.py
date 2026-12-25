#!/usr/bin/env python3.15
"""The GitHub tracker: a thin shim over gh for issues and labels (README.md).

A repository's queue is its open issues labelled ready. Writes go out as the ambient gh login: there is no GitHub
App, no token minting and no Project. Verbs whose Project meaning is gone succeed with a one-line note.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path

import textsafe

READY, QUEUED, IN_PROGRESS = "ready", "queued", "in-progress"
# The status contract, not label creation metadata. Colours and descriptions come from the fleet standard.
STATUS_LABELS = (
    "needs-triage",
    READY,
    QUEUED,
    IN_PROGRESS,
    "blocked",
    "blocked-upstream",
    "needs-owner",
)
CLAIM_STATUSES = {QUEUED, IN_PROGRESS}
STANDALONE_STATUSES = ", ".join(label for label in STATUS_LABELS if label not in CLAIM_STATUSES)
CLAIM_HELP = "for queued, see run-drive queue --help; for in-progress, see tracker claim --help or run-drive open --help"
STATUS_NAMES = {label.replace("-", " "): label for label in STATUS_LABELS} | {
    "needs input": "needs-owner"
}
RUN_NAME = r"run-([0-9]{4})([0-9]{2})([0-9]{2})-[0-9]+"
RUN_HOLDER = re.compile(rf"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?/([a-z0-9_.-]+):{RUN_NAME}")
SESSION_HOLDER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
CLAIM_TIME = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|\+00:00)"
CLAIM_LINE = re.compile(rf"Claim: (queued|in-progress) by (\S+) at ({CLAIM_TIME})")
RELEASE_LINE = re.compile(rf"Released: \S+ by \S+ at ({CLAIM_TIME}): .+")
TRUSTED_AUTHORS = {"OWNER", "MEMBER", "COLLABORATOR"}
RELEASE_HELP = (
    "inspect the issue labels and timeline; if the old claim has ended and no newer claim exists, "
    "have a repository collaborator record its release using the format in tracker --help"
)
PRIORITY_LABELS = ("p1", "p2", "p3")
PRIORITY_NAMES = {
    "p1": "p1",
    "p2": "p2",
    "p3": "p3",
    "urgent": "p1",
    "high": "p1",
    "medium": "p2",
    "low": "p3",
}
STANDARD_ENV = "TRACKER_LABEL_STANDARD"
STANDARD_PATH = ".config/tracker/repo-settings-standard.json"
STATE_REASONS = {"completed": "completed", "not-planned": "not_planned", "duplicate": "duplicate"}
ID_MAP_PATH = ".github/tracker/id-map.json"  # written by a separate import tool (not part of this distribution) and committed
LEGACY_ID = re.compile(r"[A-Za-z][A-Za-z0-9]*-[0-9]+(?:\.[0-9]+)*")
REPO_SHAPE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
PR_SHAPE = re.compile(rf"(?:{REPO_SHAPE.pattern}#)?[1-9][0-9]*")
MAX_TEXT = 60000  # GitHub's comment and body limit is 65,536 characters
PAGES = 100  # the most pages of 100 read in one listing; a listing that fills them is an error, never the whole of it
USAGE, REFUSED, GITHUB = 2, 3, 4

# The acceptance-criteria section rules of the acceptance evidence checker (sectionOf, parseAcceptanceCriteria in
# ac-evidence-check.mjs), mirrored with offsets into the original body so a tick edits one character in place.
_AC_HEADING = re.compile(
    r"^#{1,6}[ \t]+Acceptance criteria[ \t]*#*[ \t]*$", re.IGNORECASE | re.ASCII
)
_AC_LINE = re.compile(r"^[ \t]*[-*][ \t]+\[([ xX])\][ \t]+AC([0-9]+)[ \t]+\S.*$")


class Fail(Exception):
    """A command that cannot go on; code is the process exit status."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class Partial(Exception):
    """A command that failed after its first write; the result so far must still reach the caller."""

    def __init__(self, result, cause):
        super().__init__(str(cause))
        self.result = result


PR_HELP = "a pull request is N or OWNER/REPO#N"
_OPTION_NAME = re.compile(r"--[A-Za-z0-9][A-Za-z0-9_-]{0,63}|-[A-Za-z]")
_ARG_NAME = (
    r"(?:--?[A-Za-z0-9][A-Za-z0-9_-]*(?:/--?[A-Za-z0-9][A-Za-z0-9_-]*)*|[A-Za-z][A-Za-z0-9_-]*)"
)
_ARG_STATIC_ERROR = re.compile(
    rf"argument {_ARG_NAME}: (?:"
    rf"{re.escape(PR_HELP)}"
    r"|expected (?:one|at most one|at least one|[0-9]+) arguments?"
    rf"|not allowed with argument {_ARG_NAME}"
    r")"
)
_REQUIRED_ERROR = re.compile(
    rf"the following arguments are required: {_ARG_NAME}(?:, {_ARG_NAME})*"
    rf"|one of the arguments {_ARG_NAME}(?: {_ARG_NAME})* is required"
)
_INVALID_VALUE_ERROR = re.compile(
    rf"(argument {_ARG_NAME}: invalid [A-Za-z0-9_]+ value): .*", re.DOTALL
)
_IGNORED_ARG_ERROR = re.compile(rf"(argument {_ARG_NAME}: ignored explicit argument) .*", re.DOTALL)
_INVALID_CHOICE_ERROR = re.compile(
    rf"(argument {_ARG_NAME}: invalid choice): .* \(choose from ('[a-z0-9-]+'(?:, '[a-z0-9-]+')*)\)",
    re.DOTALL,
)
_AMBIGUOUS_OPTION_ERROR = re.compile(
    r"ambiguous option: ([^\s=]+)(?:=.*)? (could match --?[A-Za-z0-9][A-Za-z0-9_-]*(?:, --?[A-Za-z0-9][A-Za-z0-9_-]*)*)",
    re.DOTALL,
)


def _pre_delimiter_extras(extras, argv):
    """Drop extras from at or after the first '--' delimiter in argv, failing closed."""
    if "--" in extras:
        extras = extras[: extras.index("--")]
    if "--" not in argv:
        return extras
    post = argv[argv.index("--") + 1 :]
    pos = len(post) - 1
    end = len(extras)
    while end > 0 and pos >= 0:
        if extras[end - 1] == post[pos]:
            end -= 1
        pos -= 1
    return extras[:end]


def _unknown_options(extras, argv):
    """Extract only safe option names from unrecognized argv tokens before '--', cutting at '='."""
    names = []
    for token in _pre_delimiter_extras(extras, argv):
        if token.startswith("-"):
            name = token.partition("=")[0]
            if _OPTION_NAME.fullmatch(name):
                names.append(name)
    return list(dict.fromkeys(names))


def _sanitize_argparse_error(message):
    """Keep only option names and static diagnostics from an argparse error, never echoing values."""
    if _ARG_STATIC_ERROR.fullmatch(message):
        return message
    if _REQUIRED_ERROR.fullmatch(message):
        return f"{message}; see tracker --help"
    if match := _INVALID_VALUE_ERROR.fullmatch(message):
        return f"{match.group(1)}; see tracker --help"
    if match := _IGNORED_ARG_ERROR.fullmatch(message):
        return f"{match.group(1)}; see tracker --help"
    if match := _INVALID_CHOICE_ERROR.fullmatch(message):
        choices = match.group(2).replace("'", "")
        return f"{match.group(1)} (choose from {choices}); see tracker --help"
    if match := _AMBIGUOUS_OPTION_ERROR.fullmatch(message):
        option, rest = match.groups()
        if _OPTION_NAME.fullmatch(option):
            return f"ambiguous option: {option} {rest}; see tracker --help"
    return "bad command line; see tracker --help"


class Parser(argparse.ArgumentParser):
    def parse_args(self, args=None, namespace=None):
        raw = list(sys.argv[1:] if args is None else args)
        parsed, extras = self.parse_known_args(raw, namespace)
        if extras:
            options = _unknown_options(extras, raw)
            if options:
                raise Fail(USAGE, f"unrecognized option: {', '.join(options)}; see tracker --help")
            raise Fail(USAGE, "unexpected arguments; see tracker --help")
        return parsed

    def error(self, message):
        raise Fail(USAGE, _sanitize_argparse_error(message))


def pull_request_ref(value):
    """The reference --pr writes: a bare number gains "#"; OWNER/REPO#N is written as given."""
    if not PR_SHAPE.fullmatch(value):
        raise argparse.ArgumentTypeError(PR_HELP)
    return value if "#" in value else f"#{value}"


def criteria_lines(body):
    """Return (n, offset of its checkbox character, ticked) for each criterion line in the issue's criteria section.

    The section is the body under its one "Acceptance criteria" heading, down to the next heading of the same or a
    higher level; a body with no such heading is read whole. More than one such heading is refused, as the checker fails.
    """
    lines, position = [], 0
    for newline in re.finditer(r"\r\n|\r|\n", body):
        lines.append((position, body[position : newline.start()]))
        position = newline.end()
    lines.append((position, body[position:]))
    start = next((i for i, (_, text) in enumerate(lines) if _AC_HEADING.match(text)), None)
    scope = lines
    if start is not None:
        if sum(1 for _, text in lines[start:] if _AC_HEADING.match(text)) > 1:
            raise Fail(REFUSED, 'the issue has more than one "Acceptance criteria" section')
        heading = lines[start][1]
        level = len(heading) - len(heading.lstrip("#"))
        end = len(lines)
        for i in range(start + 1, len(lines)):
            nxt = re.match(r"(#{1,6})[ \t]", lines[i][1])
            if nxt and len(nxt.group(1)) <= level:
                end = i
                break
        scope = lines[start + 1 : end]
    found = []
    for offset, text in scope:
        match = _AC_LINE.match(text)
        if match:
            found.append((int(match.group(2)), offset + match.start(1), match.group(1) != " "))
    return found


def _status_label(name):
    """Resolve a canonical label or a compatible spelling, without mutating anything."""
    return STATUS_NAMES.get(" ".join(name.replace("-", " ").split()).casefold())


def _standalone_status(name):
    label = _status_label(name)
    if label in CLAIM_STATUSES:
        raise Fail(USAGE, f"{label} requires an audited claim; {CLAIM_HELP}")
    if label is None:
        raise Fail(USAGE, f"a standalone status is {STANDALONE_STATUSES}; {CLAIM_HELP}")
    return label


def _trusted_line(comment):
    if comment.get("author_association") not in TRUSTED_AUTHORS:
        return ""
    return ((comment.get("body") or "").splitlines() or [""])[0]


def _valid_utc_iso(value):
    if not re.fullmatch(CLAIM_TIME, value):
        return False
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return False
    offset = parsed.utcoffset()
    return offset is not None and offset.total_seconds() == 0


def parse_claim_line(line):
    """Return (status, holder, timestamp) for a valid Claim: line, else None."""
    match = CLAIM_LINE.fullmatch(line)
    if not match:
        return None
    status, holder, at = match.groups()
    if not _valid_holder(holder) or not _valid_utc_iso(at):
        return None
    return status, holder, at


def _latest_claim(comments):
    """Read the latest trusted audit, and retain the comment for correlation with the timeline."""
    for comment in reversed(comments):
        line = _trusted_line(comment)
        if (release := RELEASE_LINE.fullmatch(line)) and _valid_utc_iso(release.group(1)):
            break
        if parsed := parse_claim_line(line):
            return (parsed[0], parsed[1], comment)
    return None


def _valid_holder(holder):
    if run := RUN_HOLDER.fullmatch(holder):
        repo, y, m, d = run.groups()
        if repo in {".", ".."}:
            return False
        try:
            datetime(int(y), int(m), int(d))
        except ValueError:
            return False
        return True
    return bool(SESSION_HOLDER.fullmatch(holder)) and not re.fullmatch(
        RUN_NAME, holder, re.IGNORECASE
    )


def _utc_now():
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _statuses(labels):
    return {row["name"].casefold() for row in labels} & set(STATUS_LABELS)


def _event_time(row):
    at = row["created_at"]
    if not re.fullmatch(CLAIM_TIME, at):
        raise ValueError("not a UTC event timestamp")
    return datetime.fromisoformat(at)


def _git(args, cwd):
    """One line of git output run in cwd, or None when git cannot answer (not a checkout, no such remote)."""
    try:
        done = subprocess.run(
            ["git", "-C", cwd, *args], capture_output=True, text=True, timeout=30, check=False
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    line = done.stdout.strip()
    return line if done.returncode == 0 and line else None


_REMOTE = re.compile(
    r"(?:https://(?:[^@/]+@)?github\.com/|ssh://git@github\.com/|git@github\.com:)(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?"
)


def repo_from_origin(cwd):
    """owner/name of a github.com origin remote of the checkout at cwd, or None."""
    url = _git(["remote", "get-url", "origin"], cwd)
    found = _REMOTE.fullmatch(url) if url else None
    return found.group("repo") if found else None


def _managed_labels(env, cwd):
    """Read the fleet's creation metadata, without fetching anything or reconciling existing labels."""
    override = env.get(STANDARD_ENV)
    home = Path(env.get("HOME") or Path.home())
    path = Path(cwd) / override if override else home / STANDARD_PATH
    source = STANDARD_ENV if override else f"~/{STANDARD_PATH}"
    hint = f"; set {STANDARD_ENV} to the current fleet JSON" if not override else ""
    try:
        standard = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError, RecursionError:
        raise Fail(REFUSED, f"cannot read the label standard from {source}{hint}") from None
    labels = standard.get("labels") if isinstance(standard, dict) else None
    managed = labels.get("managed") if isinstance(labels, dict) else None
    error = f"the label standard from {source} needs valid, unique labels.managed entries{hint}"
    if not isinstance(managed, list) or not managed:
        raise Fail(REFUSED, error)
    result = {}
    for row in managed:
        if not isinstance(row, dict):
            raise Fail(REFUSED, error)
        name, color, description = (row.get(key) for key in ("name", "color", "description"))
        if (
            not isinstance(name, str)
            or not name.strip()
            or name.casefold() in result
            or not isinstance(color, str)
            or not re.fullmatch(r"[0-9a-fA-F]{6}", color)
            or not isinstance(description, str)
        ):
            raise Fail(REFUSED, error)
        result[name.casefold()] = {"name": name, "color": color, "description": description}
    return result


class Tracker:
    def __init__(self, repo, env, stdin, err, cwd):
        self.repo, self.env, self.stdin, self.err, self.cwd = repo, env, stdin, err, cwd
        self.gh = shutil.which("gh", path=env.get("PATH")) or "gh"
        self.notes = []

    # -- gh ----------------------------------------------------------------------------------------------

    def api(self, method, path, body=None, missing_ok=False):
        """One gh api call as the ambient login; the parsed JSON answer, or None for no body (or a tolerated 404)."""
        command = [self.gh, "api", "-X", method, path]
        if body is not None:
            command += ["--input", "-"]
        try:
            done = subprocess.run(
                command,
                input=json.dumps(body) if body is not None else None,
                capture_output=True,
                text=True,
                timeout=120,
                env=self.env,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise Fail(
                GITHUB, f"gh api {method} {path} did not run: {type(error).__name__}"
            ) from None
        if done.returncode != 0:
            said = (done.stderr.strip() or done.stdout.strip()).splitlines()
            if missing_ok and any("HTTP 404" in line for line in said):
                return None
            raise Fail(
                GITHUB,
                f"gh api {method} {path} failed: {(said[-1] if said else 'exit ' + str(done.returncode))[:300]}",
            )
        if not done.stdout.strip():
            return None
        try:
            return json.loads(done.stdout)
        except ValueError:
            raise Fail(
                GITHUB, f"gh api {method} {path} answered with something that is not JSON"
            ) from None

    def _issue(self, number):
        return f"/repos/{self.repo}/issues/{number}"

    def note(self, text):
        self.notes.append(text)
        print(f"tracker: {text}", file=self.err)

    # -- text and labels ------------------------------------------------------------------------------------

    def _checked(self, label, text):
        """Refuse empty, oversized or swept text; a refusal names the kind of finding, never the matched text."""
        if len(text) > MAX_TEXT:
            raise Fail(REFUSED, f"the {label} is over {MAX_TEXT} characters; nothing was sent")
        try:
            hits = textsafe.sweep(text)
        except textsafe.SweepUnavailable as unavailable:
            raise Fail(
                REFUSED, f"the {label} cannot be checked: {unavailable}; nothing was sent"
            ) from None
        if hits:
            kinds = ", ".join(sorted({h.kind for h in hits}))
            raise Fail(
                REFUSED, f"the {label} holds {len(hits)} sweep hit(s) ({kinds}); nothing was sent"
            )
        return text

    @cached_property
    def managed_labels(self):
        return _managed_labels(self.env, self.cwd)

    def _label_exists(self, name):
        path = f"/repos/{self.repo}/labels/{urllib.parse.quote(name, safe='')}"
        return self.api("GET", path, missing_ok=True) is not None

    def _ensure_labels(self, names):
        """Create missing managed labels only; the aligner owns updates, renames and deletion."""
        if not names:
            return
        try:
            managed = self.managed_labels
        except Fail:
            # Existing labels need no creation metadata. For a missing one we cannot tell whether it is
            # managed without the standard, so refuse before any repository or issue write.
            if any(not self._label_exists(name) for name in names):
                raise
            return
        for name in names:
            label = managed.get(name.casefold())
            if label and not self._label_exists(label["name"]):
                self.api("POST", f"/repos/{self.repo}/labels", label)

    def _target(self, number):
        """The issue a writing verb is about to change; a pull request (same number space) is refused before any write."""
        issue = self.api("GET", self._issue(number))
        if not isinstance(issue, dict):
            raise Fail(GITHUB, f"#{number} came back in a shape that is not an issue")
        if "pull_request" in issue:
            raise Fail(REFUSED, f"#{number} is a pull request, not an issue; nothing was sent")
        return issue

    def _labels(self, number):
        issue = self._target(number)
        return [x["name"] for x in issue.get("labels", [])]

    def _relabel(self, number, add=(), remove=(), *, current=None):
        """Add labels first, then drop the others, so an issue is never left without a status or priority it had."""
        add_statuses = {n.casefold() for n in add} & set(STATUS_LABELS)
        if len(add_statuses) > 1:
            raise Fail(USAGE, "cannot set more than one status label simultaneously")
        if current is None:
            current = {n.casefold() for n in self._labels(number)}
        if add_statuses:
            competing = (current & set(STATUS_LABELS)) - add_statuses
            remove_folded = {n.casefold() for n in remove}
            if not competing <= remove_folded:
                raise Fail(REFUSED, "cannot add a status label without removing competing statuses")
        adding = [n for n in add if n.casefold() not in current]
        dropping = [n for n in remove if n.casefold() in current and n not in add]
        if adding:
            self._ensure_labels(adding)
            written = self.api("POST", f"{self._issue(number)}/labels", {"labels": adding})
            if add_statuses and isinstance(written, list) and written:
                unexpected = (_statuses(written) - current) - add_statuses
                if unexpected:
                    raise Fail(GITHUB, "a conflicting status appeared while updating labels")
        for name in dropping:
            self.api(
                "DELETE",
                f"{self._issue(number)}/labels/{urllib.parse.quote(name, safe='')}",
                missing_ok=True,
            )
        return {"added": adding, "removed": dropping}

    def _current_claim(self, path, claim):
        """Match the trusted comment to the current label assignment in the paginated issue timeline."""
        label, _, audit = claim
        try:
            audit_at = _event_time(audit)
            if type(audit["id"]) is not int or audit["updated_at"] != audit["created_at"]:
                return False  # creation time does not date an edited audit line
            assignment = None
            last_time = None
            same_second_labels = 0
            saw_audit = False
            for event in self._all(f"{path}/timeline"):
                kind = event["event"]
                if not isinstance(kind, str):
                    return False
                if kind in {"labeled", "unlabeled"} and event["label"]["name"].casefold() == label:
                    if saw_audit:
                        return False  # even an otherwise identical re-add starts a new assignment
                    at = _event_time(event)
                    same_second_labels += at == audit_at
                    assignment = kind
                elif kind == "commented" and event["id"] == audit["id"]:
                    # A single assignment and its comment can share a second; use their timeline order.
                    # Multiple changes to that label in the audit's second are not safe to disambiguate.
                    if (
                        saw_audit
                        or assignment != "labeled"
                        or same_second_labels > 1
                        or any(
                            event[key] != audit[key]
                            for key in ("created_at", "updated_at", "body", "author_association")
                        )
                    ):
                        return False
                    at, saw_audit = audit_at, True
                else:
                    if kind == "commented" and saw_audit:
                        line = _trusted_line(event)
                        if CLAIM_LINE.fullmatch(line) or RELEASE_LINE.fullmatch(line):
                            return False  # a newer audit is already visible in this read
                    continue
                if last_time is not None and at < last_time:
                    return False
                last_time = at
            return saw_audit
        except Fail, ValueError, KeyError, TypeError, AttributeError, UnicodeError:
            return False  # never read an unreadable or incomplete timeline as proof of ownership

    def _set_status(self, number, label, text, verb, result):
        """Set a non-claim status, closing a verified active audit in the same operation."""
        issue = self._target(number)
        current = {row["name"].casefold() for row in issue["labels"]}
        dropping = [x for x in STATUS_LABELS if x != label]
        statuses = current.intersection(STATUS_LABELS)
        active = statuses & CLAIM_STATUSES
        path = self._issue(number)
        claim = _latest_claim(self._all(f"{path}/comments")) if active else None
        if not claim:
            result.update(self._relabel(number, add=[label], remove=dropping, current=current))
            if text:
                result["comment"] = self._comment(number, text)
            return result

        previous, holder, _ = claim
        if (
            active != {previous}
            or issue["state"] != "open"
            or not _valid_holder(holder)
            or not self._current_claim(path, claim)
        ):
            raise Fail(REFUSED, f"cannot verify the current claim for #{number}; {RELEASE_HELP}")

        def release_text(at):
            line = f"Released: {label} by tracker at {at}: {verb} ended the {previous} claim held by {holder}."
            return f"{line}\n\n{text}" if text else line

        self._checked(
            "release comment", release_text(_utc_now())
        )  # sweep the full text before any write
        fresh = self._target(number)
        if (
            fresh["state"] != "open"
            or _statuses(fresh["labels"]) != statuses
            or fresh.get("updated_at") != issue.get("updated_at")
        ):
            raise Fail(REFUSED, f"issue #{number} changed before release; {RELEASE_HELP}")
        if label not in current:
            self._ensure_labels([label])
        result.update(added=[], removed=[])
        step = "add-status"
        try:
            if label not in current:
                written = _statuses(self.api("POST", f"{path}/labels", {"labels": [label]}))
                if label not in written:
                    raise Fail(GITHUB, f"GitHub did not confirm {label}")
                if written != statuses | {label}:
                    raise Fail(GITHUB, "the issue statuses changed while releasing the claim")
                result["added"].append(label)
            step = "remove-status"
            for name in dropping:
                if name in current:
                    self.api("DELETE", f"{path}/labels/{name}")
                    result["removed"].append(name)
            step = "verify-status"
            if _latest_claim(self._all(f"{path}/comments")) != claim:
                raise Fail(GITHUB, "the claim audit changed during the release")
            verified = self._target(number)
            if verified["state"] != "open" or _statuses(verified["labels"]) != {label}:
                raise Fail(GITHUB, f"GitHub did not confirm one current {label} status")
            step = "release-audit"
            body = self._checked("release comment", release_text(_utc_now()))
            posted = self.api("POST", f"{path}/comments", {"body": body}) or {}
            url = posted.get("html_url")
            if not url:
                raise Fail(GITHUB, "GitHub did not confirm the release comment")
            if posted.get("author_association") not in TRUSTED_AUTHORS:
                result["untrusted_release"] = url
                raise Fail(GITHUB, "the posted release is not from a trusted author")
            result["release"] = url
            if text:
                result["comment"] = url
        except (Fail, KeyError, TypeError, AttributeError, UnicodeError) as error:
            message = f"{verb} stopped at {step}: {error}; {RELEASE_HELP}"
            raise Partial({**result, "failed": step, "error": message}, message) from None
        return result

    def _comment(self, number, text):
        made = self.api("POST", f"{self._issue(number)}/comments", {"body": text})
        return (made or {}).get("html_url")

    def _read_text(self, text, path, label):
        if text is not None and path is not None:
            raise Fail(USAGE, f"give the {label} once: --text or --file, not both")
        if path is not None:
            return self.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
        return text

    # -- commands -----------------------------------------------------------------------------------------

    def view(self, args):
        if not 0 <= args.comments <= 100:
            raise Fail(USAGE, "--comments is 0 to 100")
        issue = self.api("GET", self._issue(args.number))
        out = {
            "number": issue["number"],
            "title": issue["title"],
            "state": issue["state"],
            "state_reason": issue.get("state_reason"),
            "labels": [x["name"] for x in issue.get("labels", [])],
            "milestone": (issue.get("milestone") or {}).get("title"),
            "type": (issue.get("type") or {}).get("name"),
            "assignees": [x["login"] for x in issue.get("assignees", [])],
            "parent": issue.get("parent_issue_url"),
            "sub_issue_summary": issue.get("sub_issues_summary"),
            "dependencies": issue.get("issue_dependencies_summary"),
            "url": issue.get("html_url"),
            "updated_at": issue.get("updated_at"),
            "body": issue.get("body"),
        }
        if args.comments:
            human = [c for c in self._all(f"{self._issue(args.number)}/comments") if not _is_bot(c)]
            out["comments"] = [
                {
                    "id": c["id"],
                    "author": c["user"]["login"],
                    "at": c.get("created_at"),
                    "body": c["body"],
                }
                for c in human[-args.comments :]
            ]
        if args.edges:

            def brief(rows):
                return [
                    {"number": r["number"], "title": r["title"], "state": r["state"]}
                    for r in rows or []
                ]

            out["blocked_by"] = brief(
                self.api("GET", f"{self._issue(args.number)}/dependencies/blocked_by?per_page=100")
            )
            out["sub_issues"] = brief(
                self.api("GET", f"{self._issue(args.number)}/sub_issues?per_page=100")
            )
        return out

    def _all(self, path, key=None):
        """Every row of a listing, 100 a page; a page that is not a list, or one past PAGES pages, is an error."""
        rows = []
        for page in range(1, PAGES + 1):
            sep = "&" if "?" in path else "?"
            data = self.api("GET", f"{path}{sep}per_page=100&page={page}")
            data = data.get(key) if key and isinstance(data, dict) else data
            if not isinstance(data, list):
                raise Fail(
                    GITHUB,
                    "a listing came back in a shape that is not a list; not reading that as empty",
                )
            rows += data
            if len(data) < 100:
                return rows
        raise Fail(
            GITHUB,
            f"the listing runs past {PAGES} pages; not reading a cut-short listing as the whole of it",
        )

    def queue(self, args):
        if args.limit is not None and args.limit < 1:
            raise Fail(USAGE, "--limit is 1 or more")
        for value in [args.status, *(args.label or [])]:
            if '"' in value or "," in value or "\n" in value or not value.strip():
                raise Fail(
                    USAGE,
                    "a status or label name is not empty and carries no quotes, commas or line breaks",
                )
        status = _status_label(args.status) or "-".join(args.status.split()).casefold()
        labels = [status, *(args.label or [])]
        if args.all_repos:
            owner = self.repo.split("/")[0]
            kind = (self.api("GET", f"/users/{owner}") or {}).get("type")
            scope = "org" if kind == "Organization" else "user"
            terms = " ".join(
                ["is:issue", "is:open", f"{scope}:{owner}", *(f'label:"{name}"' for name in labels)]
            )
            found = self._all(f"/search/issues?q={urllib.parse.quote(terms)}", key="items")
        else:
            found = self._all(
                f"/repos/{self.repo}/issues?state=open&labels={urllib.parse.quote(','.join(labels))}"
            )
        rows = []
        for issue in found:
            if "pull_request" in issue:
                continue
            names = [x["name"] for x in issue.get("labels", [])]
            hit = re.search(r"github\.com/([^/]+/[^/]+)/issues/", issue.get("html_url", ""))
            rows.append(
                {
                    "repo": hit.group(1) if hit else self.repo,
                    "number": issue["number"],
                    "title": issue.get("title"),
                    "status": args.status,
                    "lane": None,
                    "priority": next((n for n in names if n.casefold() in PRIORITY_LABELS), None),
                    "labels": names,
                }
            )
        truncated = args.limit is not None and len(rows) > args.limit
        rows = rows[: args.limit] if args.limit is not None else rows
        return {"items": rows, "count": len(rows), "truncated": truncated}

    def create(self, args):
        if bool(args.body_file) == bool(args.body_stdin):
            raise Fail(USAGE, "create needs exactly one of --body-file or --body-stdin")
        body = (
            self.stdin.read()
            if args.body_stdin
            else Path(args.body_file).read_text(encoding="utf-8")
        )
        if not body.strip():
            raise Fail(USAGE, "the issue body is empty")
        title = args.title
        if not title.strip() or "\n" in title or len(title) > 256:
            raise Fail(USAGE, "the title must be one line of 1 to 256 characters")
        labels = list(args.label or [])
        raw_statuses = list(
            dict.fromkeys(n.casefold() for n in labels if n.casefold() in STATUS_LABELS)
        )
        for label in raw_statuses:
            _standalone_status(label)  # --label must never bypass the claim route
        status = _standalone_status(args.status) if args.status is not None else None
        priority = args.priority
        for pair in args.field or []:
            name, sep, value = pair.partition("=")
            if not sep:
                raise Fail(USAGE, "--field wants NAME=VALUE")
            if name.casefold() == "status":
                field_status = _standalone_status(value)
                if status is not None and field_status != status:
                    raise Fail(USAGE, "give at most one status across --status and --field Status")
                status = field_status
            elif name.casefold() == "priority":
                priority = value
            else:
                self.note(f"--field {name} is ignored: there is no Project any more")
        if status is None and len(raw_statuses) > 1:
            raise Fail(
                USAGE, "give at most one status through --label, or choose one with --status"
            )
        if status is not None or raw_statuses:
            labels = [n for n in labels if n.casefold() not in STATUS_LABELS]
            labels.append(status if status is not None else raw_statuses[0])
        if priority is not None:
            if priority.casefold() not in PRIORITY_NAMES:
                raise Fail(
                    USAGE, "a priority is p1, p2 or p3 (urgent and high are p1, medium p2, low p3)"
                )
            labels.append(PRIORITY_NAMES[priority.casefold()])
        labels = list(dict.fromkeys(labels))
        if len({n.casefold() for n in labels} & set(STATUS_LABELS)) > 1:
            raise Fail(USAGE, "cannot set more than one status label simultaneously")
        payload = {"title": self._checked("title", title), "body": self._checked("body", body)}
        for key, value in (("labels", labels), ("type", args.type), ("milestone", args.milestone)):
            if value:
                payload[key] = value
        self._ensure_labels(labels)
        made = self.api("POST", f"/repos/{self.repo}/issues", payload) or {}
        if not made.get("number"):
            raise Partial(
                {"url": made.get("html_url"), "failed": "create-response"},
                Fail(
                    GITHUB,
                    "the issue was created but the answer carries no number; find it before retrying",
                ),
            )
        number = made["number"]
        result = {"number": number, "url": made.get("html_url"), "labels": labels}
        step = "create"
        try:
            if args.parent:
                step = "parent"
                self.api(
                    "POST", f"{self._issue(args.parent)}/sub_issues", {"sub_issue_id": made["id"]}
                )
            for blocker in args.blocked_by or []:
                step = "blocked-by"
                blocking = self.api("GET", self._issue(blocker))
                self.api(
                    "POST",
                    f"{self._issue(number)}/dependencies/blocked_by",
                    {"issue_id": blocking["id"]},
                )
        except (Fail, KeyError, TypeError) as error:
            result.update(failed=step, error=str(error))
            raise Partial(result, error) from None
        return result

    def priority(self, args):
        value = PRIORITY_NAMES.get(args.value.casefold())
        if value is None:
            raise Fail(
                USAGE, "a priority is p1, p2 or p3 (urgent and high are p1, medium p2, low p3)"
            )
        changed = self._relabel(
            args.number, add=[value], remove=[x for x in PRIORITY_LABELS if x != value]
        )
        return {
            "number": args.number,
            "priority": value,
            "changed": bool(changed["added"] or changed["removed"]),
            **changed,
        }

    def priority_check(self, args):
        return self.retired(
            "priority-check",
            "priority is one p1, p2 or p3 label, so there is no field to drift from",
        )

    def claim(self, args):
        """Start a ready issue or promote the holder's queued issue; audit only a verified status."""
        holder = args.holder
        if not holder:
            raise Fail(USAGE, "claim requires --holder; see tracker claim --help")
        if not _valid_holder(holder):
            raise Fail(
                USAGE, "--holder must be a session ID or lowercase owner/repo:run-YYYYMMDD-n"
            )

        def audit_text(at):
            return f"Claim: {IN_PROGRESS} by {holder} at {at}"

        self._checked("claim comment", audit_text(_utc_now()))
        number = args.number
        result = {"number": number, "lane": args.lane, "added": [], "removed": []}

        def skip(reason):
            self.note(f"claim skipped for #{number}: {reason}")
            return {**result, "skipped": reason}

        issue = self._target(number)
        labels = _statuses(issue["labels"])
        if issue["state"] != "open" or len(labels) != 1 or not labels & (CLAIM_STATUSES | {READY}):
            return skip("not-ready-or-conflicting-statuses")
        previous = next(iter(labels))
        path = self._issue(number)
        latest = _latest_claim(self._all(f"{path}/comments"))
        if previous in CLAIM_STATUSES:
            if (
                latest is None
                or latest[:2] != (previous, holder)
                or not self._current_claim(path, latest)
            ):
                return skip("claim-held-by-another-or-unverified")
        elif latest and latest[0] == IN_PROGRESS:
            # Switching the label without a fresh audit must not revive an old claim.
            self.note(RELEASE_HELP)
            return skip("stale-in-progress-audit")

        fresh = self._target(number)
        if (
            fresh["state"] != "open"
            or _statuses(fresh["labels"]) != labels
            or fresh.get("updated_at") != issue.get("updated_at")
        ):
            return skip("issue-changed-before-claim")
        if previous == IN_PROGRESS:
            return skip("already-in-progress")
        self._ensure_labels([IN_PROGRESS])

        # An add response confirms the transition began. If any step fails, do not roll back or
        # assume nothing happened: a timed-out write might have reached GitHub.
        step = "add-status"
        try:
            written = self.api("POST", f"{path}/labels", {"labels": [IN_PROGRESS]})
            written_statuses = _statuses(written) if isinstance(written, list) else set()
            if IN_PROGRESS not in written_statuses:
                raise Fail(GITHUB, "GitHub did not confirm the in-progress label")
            if previous not in written_statuses:
                raise Fail(GITHUB, f"the add response no longer includes {previous}")
            if written_statuses != {previous, IN_PROGRESS}:
                raise Fail(GITHUB, "a conflicting status appeared while claiming")
            result["added"].append(IN_PROGRESS)
            step = "remove-status"
            self.api("DELETE", f"{path}/labels/{previous}")
            result["removed"].append(previous)
            step = "verify-status"
            verified = self._target(number)
            if verified["state"] != "open" or _statuses(verified["labels"]) != {IN_PROGRESS}:
                raise Fail(GITHUB, "GitHub did not confirm one current in-progress status")
            step = "audit"
            audit_body = audit_text(_utc_now())
            if parse_claim_line(audit_body) is None:
                raise Fail(USAGE, "malformed Claim: audit line")
            result["comment"] = self._comment(number, audit_body)
            if not result["comment"]:
                raise Fail(GITHUB, "GitHub did not confirm the claim comment")
        except (Fail, KeyError, TypeError, AttributeError, UnicodeError) as error:
            message = f"claim stopped at {step}: {error}; inspect the issue labels and audit before retrying"
            raise Partial({**result, "failed": step, "error": message}, message) from None
        return result

    def status(self, args):
        text = self._read_text(args.text, args.file, "status text")
        if (
            args.state is None
            and text is not None
            and _status_label(text.strip())
            and "\n" not in text.strip()
        ):
            args.state, text = text.strip(), None
        if args.state is None and not (text and text.strip()):
            raise Fail(USAGE, "status needs a state, --text or --file; see tracker status --help")
        label = _standalone_status(args.state) if args.state is not None else None
        if text is not None and text.strip():
            first_line = (text.splitlines() or [""])[0].strip()
            if re.match(r"Claim:(?:\s|$)", first_line) and parse_claim_line(first_line) is None:
                raise Fail(
                    USAGE,
                    "malformed Claim: line; expected Claim: <queued|in-progress> by <holder> at <UTC ISO 8601>",
                )
            self._checked("status text", text)
        result = {"number": args.number}
        if label is not None:
            return self._set_status(
                args.number, label, text if text and text.strip() else None, "status", result
            )
        self._target(args.number)
        result["comment"] = self._comment(args.number, text)
        return result

    def handoff(self, args):
        label = _standalone_status(args.status)
        parts = {name: getattr(args, name) for name in ("scope", "verified", "blockers", "next")}
        text = "\n\n".join(f"**{name.capitalize()}:** {value}" for name, value in parts.items())
        text = self._checked("handoff text", "Handoff\n\n" + text)
        result = {"number": args.number, "status": args.status}
        return self._set_status(args.number, label, text, "handoff", result)

    def tick(self, args):
        found = re.fullmatch(r"(?:AC)?([0-9]+)", args.criterion, re.IGNORECASE)
        if not found:
            raise Fail(USAGE, "a criterion is AC2 or 2")
        wanted = int(found.group(1))
        issue = self._target(args.number)
        body = issue.get("body") or ""
        lines = [(offset, ticked) for n, offset, ticked in criteria_lines(body) if n == wanted]
        if len(lines) != 1:
            raise Fail(
                REFUSED,
                f"the issue has {len(lines)} AC{wanted} lines in its acceptance criteria; ticking needs exactly one",
            )
        offset, ticked = lines[0]
        if ticked:
            return {"number": args.number, "criterion": f"AC{wanted}", "changed": False}
        edited = body[:offset] + "x" + body[offset + 1 :]
        if (self._target(args.number).get("body") or "") != body:
            raise Fail(
                REFUSED, "the issue body changed while ticking; nothing was sent, run tick again"
            )
        answer = self.api("PATCH", self._issue(args.number), {"body": edited}) or {}
        if (answer.get("body") or "") != edited:
            raise Fail(GITHUB, f"the body did not read back with AC{wanted} ticked")
        return {"number": args.number, "criterion": f"AC{wanted}", "changed": True}

    def close(self, args):
        evidence = self._read_text(args.why, args.evidence_file, "evidence")
        if (evidence is None or not evidence.strip()) and args.pr:
            evidence = (
                f"Closed by pull request {args.pr}."  # the merged pull request is the evidence
            )
        if evidence is None or not evidence.strip():
            raise Fail(
                USAGE,
                "close needs evidence: --pr REF, --why TEXT or --evidence-file PATH (the merged pull request "
                "or commit, and any acceptance criterion left unmet); nothing was sent",
            )
        issue = self._target(args.number)
        if issue.get("state") == "closed":
            return {"number": args.number, "state": "closed", "changed": False}
        lines = [f"Closed as {args.reason}."]
        if args.pr:
            lines.append(f"Pull request: {args.pr}")
        lines += ["", evidence.strip()]
        try:
            open_criteria = [
                f"AC{n}" for n, _, ticked in criteria_lines(issue.get("body") or "") if not ticked
            ]
        except Fail:
            open_criteria = []
        if open_criteria:
            lines += ["", "Acceptance criteria left unticked: " + ", ".join(open_criteria)]
        text = self._checked("evidence", "\n".join(lines))
        comment = self._comment(args.number, text)
        try:
            self.api(
                "PATCH",
                self._issue(args.number),
                {"state": "closed", "state_reason": STATE_REASONS[args.reason]},
            )
        except Fail as error:
            raise Partial(
                {"number": args.number, "comment": comment, "failed": "close", "error": str(error)},
                error,
            ) from None
        return {
            "number": args.number,
            "state": "closed",
            "reason": args.reason,
            "comment": comment,
            "unticked": open_criteria,
        }

    def retired(self, verb, why):
        self.note(f"{verb} no longer does anything ({why}); nothing was sent")
        return {"retired": verb}

    def legacy(self, args):
        """The issue a legacy Backlog id became, from the repository's committed id map; no GitHub call."""
        if not LEGACY_ID.fullmatch(args.id):
            raise Fail(USAGE, "a legacy id looks like ABC-0560 or ABC-0560.01")
        root = _git(["rev-parse", "--show-toplevel"], self.cwd)
        if root is None:
            raise Fail(REFUSED, f"not inside a git checkout, so there is no {ID_MAP_PATH} to read")
        try:
            data = json.loads((Path(root) / ID_MAP_PATH).read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise Fail(REFUSED, f"{ID_MAP_PATH} is missing; the import writes it") from None
        except OSError, UnicodeDecodeError, ValueError:
            raise Fail(REFUSED, f"{ID_MAP_PATH} is unreadable or not valid JSON") from None
        if (
            not isinstance(data, dict)
            or data.get("schema") != 1
            or not isinstance(data.get("repo"), str)
            or data["repo"].lower() != self.repo.lower()
            or not isinstance(data.get("issues"), dict)
        ):
            raise Fail(REFUSED, f"{ID_MAP_PATH} is not a schema 1 map for {self.repo}")
        wanted = args.id.upper()
        held = data.get("held") if isinstance(data.get("held"), dict) else {}
        reason = next((v for k, v in held.items() if str(k).upper() == wanted), None)
        if reason is not None:
            label = (
                reason
                if isinstance(reason, str) and re.fullmatch(r"[A-Za-z0-9 _.-]{1,64}", reason)
                else "unstated"
            )
            raise Fail(
                REFUSED,
                f"{wanted} was held back from the import (reason: {label}); it has no issue",
            )
        entry = next((v for k, v in data["issues"].items() if str(k).upper() == wanted), None)
        if entry is None:
            raise Fail(REFUSED, f"{wanted} is not in {ID_MAP_PATH}")
        number = entry.get("number") if isinstance(entry, dict) else None
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            raise Fail(REFUSED, f"{ID_MAP_PATH} has no issue number for {wanted}")
        return {
            "legacy": wanted,
            "repo": self.repo,
            "number": number,
            "url": f"https://github.com/{self.repo}/issues/{number}",
        }


def _is_bot(comment):
    user = comment.get("user") or {}
    return user.get("type") == "Bot" or str(user.get("login", "")).endswith("[bot]")


def build_parser():
    shared = Parser(add_help=False)
    shared.add_argument(
        "--repo",
        default=argparse.SUPPRESS,
        help="owner/name; default TRACKER_REPO, else the github.com origin remote of the current checkout",
    )
    shared.add_argument(
        "--project", default=argparse.SUPPRESS, help="ignored: there is no Project any more"
    )
    parser = Parser(
        prog="tracker",
        description=__doc__.splitlines()[0],
        parents=[shared],
        epilog="After a partial release, first verify the old claim ended, the issue has one non-claim "
        "status and no newer audit exists. If the release comment is missing, a repository "
        "collaborator can post: Released: <current-status> by <your-id> at <UTC ISO 8601>: "
        "<reason naming the ended claim>. Do not post a release for a current claim.",
    )
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)

    def add(name, helptext):
        return sub.add_parser(name, help=helptext, parents=[shared])

    p = add("view", "read one issue, field-selected")
    p.add_argument("number", type=int)
    p.add_argument(
        "--comments",
        type=int,
        default=0,
        metavar="N",
        help="also the last N comments not written by a bot",
    )
    p.add_argument("--edges", action="store_true", help="also blockers and sub-issues")
    p = add("queue", "list the open issues labelled ready (or another status)")
    p.add_argument(
        "--status",
        default="Ready",
        help=f"{', '.join(STATUS_LABELS)}; another name is read as a label",
    )
    p.add_argument(
        "--limit",
        type=int,
        default=None,
        help="at most this many rows (default: every one); the result says truncated when it stopped short",
    )
    p.add_argument(
        "--all-repos",
        action="store_true",
        help="every repository of this repository's owner, through issue search",
    )
    p.add_argument(
        "--label",
        action="append",
        help="only issues carrying this label too; repeat to require several",
    )
    p = add("create", "create an issue, optionally labelled ready")
    p.add_argument("--title", required=True)
    p.add_argument("--body-file")
    p.add_argument("--body-stdin", action="store_true")
    p.add_argument("--label", action="append")
    p.add_argument("--type")
    p.add_argument("--milestone", type=int)
    p.add_argument("--parent", type=int)
    p.add_argument("--blocked-by", type=int, action="append")
    p.add_argument("--status", help=f"choose one of {STANDALONE_STATUSES}; {CLAIM_HELP}")
    p.add_argument(
        "--field",
        action="append",
        metavar="NAME=VALUE",
        help="Status and Priority become labels; any other field is ignored",
    )
    p.add_argument(
        "--priority",
        metavar="VALUE",
        help="p1, p2 or p3 (urgent and high are p1, medium p2, low p3): adds that label",
    )
    p = add("priority", "set an issue's one priority label (p1, p2 or p3)")
    p.add_argument("number", type=int)
    p.add_argument("value", help="p1, p2 or p3 (urgent and high are p1, medium p2, low p3)")
    add("priority-check", "retired: does nothing")
    p = add("claim", "start a ready issue with an audited in-progress claim; see claim --help")
    p.description = (
        "Start a ready issue or your own queued issue, with a Claim audit comment. "
        "For managed runs use run-drive queue and run-drive open (see their --help)."
    )
    p.add_argument("number", type=int)
    p.usage = "tracker claim [-h] [--repo REPO] [--project PROJECT] --holder ID [--lane LANE] [--force] number"
    p.add_argument(
        "--holder", metavar="ID", help="required: session ID or lowercase owner/repo:run-YYYYMMDD-n"
    )
    p.add_argument("--lane", help="legacy; echoed in JSON but not used as the holder")
    p.add_argument(
        "--force", action="store_true", help="legacy; cannot override a skip or conflict"
    )
    p = add("status", "set a standalone status label and/or post a comment")
    p.add_argument("number", type=int)
    p.add_argument("state", nargs="?", help=f"{STANDALONE_STATUSES}; {CLAIM_HELP}")
    p.add_argument("--text")
    p.add_argument("--file", help="read the text from a file, or - for stdin")
    p = add("tick", "tick one acceptance criterion in the issue body")
    p.add_argument("number", type=int)
    p.add_argument("criterion", help="AC2 or 2")
    p = add(
        "handoff",
        "hand an issue to a human: set a status label (default needs-owner) and post a handoff comment",
    )
    p.add_argument("number", type=int)
    for part in ("scope", "verified", "blockers", "next"):
        p.add_argument(f"--{part}", required=True)
    p.add_argument(
        "--status",
        default="Needs owner",
        help=f"{STANDALONE_STATUSES} (default: needs-owner); {CLAIM_HELP}",
    )
    p = add("close", "close an issue with an evidence comment")
    p.add_argument("number", type=int)
    p.add_argument(
        "--pr",
        type=pull_request_ref,
        help="the pull request that did the work, N or OWNER/REPO#N, named in the comment",
    )
    p.add_argument("--reason", choices=sorted(STATE_REASONS), default="completed")
    p.add_argument(
        "--why", help="the evidence text (required unless --pr is given; or --evidence-file)"
    )
    p.add_argument("--evidence-file", help="read the evidence text from a file, or - for stdin")
    p = add(
        "legacy",
        "print the issue a legacy Backlog id became, from the committed .github/tracker/id-map.json",
    )
    p.add_argument("id", help="a legacy id such as ABC-0560 or ABC-0560.01")
    return parser


def resolve_repo(args_repo, env, cwd):
    """--repo, else TRACKER_REPO, else the checkout's github.com origin; refuse when none gives owner/name."""
    repo = args_repo if args_repo is not None else (env.get("TRACKER_REPO") or None)
    if repo is None:
        repo = repo_from_origin(cwd)
        if repo is None:
            raise Fail(
                USAGE,
                "no repository: set TRACKER_REPO (owner/name) or run inside a checkout whose origin is on github.com",
            )
    if not REPO_SHAPE.fullmatch(repo):
        raise Fail(USAGE, "the repository must be owner/name")
    return repo


def main(argv=None, env=None, stdin=None, out=None, err=None, cwd=None):
    env = dict(os.environ if env is None else env)
    out, err, stdin = out or sys.stdout, err or sys.stderr, stdin or sys.stdin
    cwd = cwd or os.getcwd()
    try:
        args = build_parser().parse_args(argv)
        textsafe.configure(env.get("TRACKER_IDENTIFIER_PATTERNS") or None)
        if args.command == "legacy" or args.command == "priority-check":
            repo = (
                resolve_repo(getattr(args, "repo", None), env, cwd)
                if args.command == "legacy"
                else None
            )
        else:
            repo = resolve_repo(getattr(args, "repo", None), env, cwd)
        tracker = Tracker(repo, env, stdin, err, cwd)
        result = getattr(tracker, args.command.replace("-", "_"))(args)
    except Partial as partial:
        print(json.dumps(partial.result, separators=(",", ":")), file=out)
        print(f"tracker: {partial}", file=err)
        return GITHUB
    except Fail as failure:
        print(f"tracker: {failure}", file=err)
        return failure.code
    except UnicodeDecodeError:
        print("tracker: an input file is not UTF-8 text", file=err)
        return USAGE
    except OSError as unreadable:
        print(f"tracker: cannot read {unreadable.filename}: {unreadable.strerror}", file=err)
        return USAGE
    except (KeyError, TypeError, IndexError, AttributeError) as shape:
        print(
            f"tracker: GitHub answered in a shape this tool does not know ({type(shape).__name__}: {shape})",
            file=err,
        )
        return GITHUB
    print(json.dumps(result, separators=(",", ":"), ensure_ascii=False), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
