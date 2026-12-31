#!/usr/bin/env python3.15
"""Observe lane returns without blocking them.

For workers, seniors and senior escalations, both SubagentStop (`last_assistant_message`) and PreToolUse on SubagentHandback
count missing v3 statuses, missing check evidence and sha/prose commit conflicts in handback-gaps.jsonl. Keep the report private.

SubagentStop reads the status and structured `sha` from a leading fenced lane-return v3 block, falling back to
a legacy `Status:` line and prose commit when absent or invalid. When a valid non-base v3 `sha` disagrees with
the prose commit, the v3 `sha` wins and the conflict is recorded. Branch comes from prose. Append one JSON line
per stop to `<state>/lane-returns/<session>.jsonl` (state is `$AGENT_LOOPS_STATE_DIR`, else
`~/.local/state/agent-loops`). The root reads the return itself and repairs what it needs; the hook never sends
a lane back over the shape of its return. A return with no recognised status is recorded with a null status. It
acts only on the five agent-workflows roles; any fault, malformed input included, lets the stop through.
"""

import datetime
import hashlib
import json
import os
import re
import sys

ROLES = {
    "agent-workflows:" + role
    for role in ("worker", "senior", "senior-escalation", "reviewer", "scout")
}
WRITER_ROLES = (
    "agent-workflows:worker",
    "agent-workflows:senior",
    "agent-workflows:senior-escalation",
)
STATE_DIR_ENV = "AGENT_LOOPS_STATE_DIR"
SCAN_CHARS = 65536
RETURN_OPEN = re.compile(r"\A\s*```lane-return[ \t]*\r?\n")
RETURN_CLOSE = re.compile(r"^```[ \t]*\r?(?:\n|\Z)", re.MULTILINE)
V3_STATUSES = ("complete", "candidate", "partial", "blocked", "failed")
STATUS = re.compile(
    r"^[\s>*_`#-]*status[*_`]*\s*:[*_`\s]*(complete|partial|blocked|failed)\b",
    re.IGNORECASE | re.MULTILINE,
)
HEX40 = re.compile(r"[0-9a-fA-F]{40}")
FULL_SHA = re.compile(r"(?<![0-9a-fA-F])([0-9a-f]{40})(?![0-9a-fA-F])")
SHORT_SHA = re.compile(
    r"\bcommit(?:ted)?\b[\s:`*]*(?:as\s+|at\s+)?([0-9a-f]{7,40})\b", re.IGNORECASE
)
SHORT_SHA_BEFORE = re.compile(r"\bcommit(?:ted)?\s+`?([0-9a-f]{7,40})\b", re.IGNORECASE)
COMMIT_LINE = re.compile(
    r"^[\s>*_`#-]*commit[*_`]*\s*:[*_`\s]*`?([0-9a-f]{7,40})\b",
    re.IGNORECASE | re.MULTILINE,
)
COMPARATOR_PREFIX = re.compile(r"\bcomparator\s+$", re.IGNORECASE)
NAMED_COMMIT = re.compile(
    r"\bcommit(?:ted)?\b[\s:`*]*(?:as\s+|at\s+)?`?([0-9a-f]{7,40})\b", re.IGNORECASE
)
BRANCH = re.compile(
    r"\bbranch\b[\s:`*]*(?:is\s+|named\s+)?`?([A-Za-z0-9][\w./-]*[\w-])", re.IGNORECASE
)


def parse_return(message):
    """Return the v3 fields and trailing prose. None indicates unfenced legacy prose."""
    text = message[:SCAN_CHARS] if isinstance(message, str) else ""
    opening = RETURN_OPEN.match(text)
    if not opening:
        return None, text
    # Never scan a fence's base, patch digest or free-text fields as prose, even if the fence is broken.
    closing = RETURN_CLOSE.search(text, opening.end())
    if not closing:
        return {}, ""
    try:
        block = json.loads(text[opening.end() : closing.start()])
    except ValueError, RecursionError:
        block = None
    if not isinstance(block, dict) or block.get("v") != 3:
        block = {}
    return block, text[closing.end() :]


def _hex40(value):
    return value.lower() if isinstance(value, str) and HEX40.fullmatch(value) else ""


def _prose_commits(text, base, comparator):
    def excluded(sha):
        low = sha.lower()
        return (bool(base) and base.startswith(low)) or (
            bool(comparator) and comparator.startswith(low)
        )

    explicit = [m.group(1) for m in COMMIT_LINE.finditer(text) if not excluded(m.group(1))]
    if explicit:
        return explicit
    return [
        m.group(1)
        for m in NAMED_COMMIT.finditer(text)
        if not excluded(m.group(1))
        and not COMPARATOR_PREFIX.search(text, max(0, m.start() - 32), m.start())
    ]


def extract(message):
    block, text = parse_return(message)
    status, base, comparator, block_sha = None, "", "", None
    if block is not None:
        if block.get("status") in V3_STATUSES:
            status = block["status"]
        base = _hex40(block.get("base"))
        comparator = _hex40(block.get("comparator"))
        raw_sha = _hex40(block.get("sha"))
        if raw_sha and raw_sha != base:
            block_sha = raw_sha
    if status is None:
        legacy_status = STATUS.search(text)
        status = legacy_status.group(1).lower() if legacy_status else None
    conflict_prose = None
    if block is not None:
        prose_commits = _prose_commits(text, base, comparator)
        if block_sha is not None:
            commit_value = block_sha
            conflict_prose = next(
                (c for c in prose_commits if not block_sha.startswith(c.lower())), None
            )
        else:
            commit_value = prose_commits[0] if prose_commits else None
    else:
        # Legacy prose also used bare full SHAs, with precedence over named short commits.
        commit = FULL_SHA.search(text) or SHORT_SHA.search(text) or SHORT_SHA_BEFORE.search(text)
        commit_value = commit.group(1) if commit else None
    branch = BRANCH.search(text)
    result = {
        "status": status,
        "branch": branch.group(1) if branch else None,
        "commit": commit_value,
    }
    if conflict_prose is not None:
        result["commit_conflict"] = True
        result["prose_commit"] = conflict_prose
    return result


def state_directory():
    return os.environ.get(STATE_DIR_ENV) or os.path.expanduser("~/.local/state/agent-loops")


def claim_gap(directory, payload):
    """Atomically claim one gap across both hooks, without reading the log or waiting on a lock."""
    agent = payload.get("agent_id")
    if not isinstance(agent, str) or not agent.strip():
        return True
    # Older payloads have no turn id. Use the agent run as the unit in that case.
    key = [payload.get(field) for field in ("session_id", "agent_type", "agent_id", "turn_id")]
    digest = hashlib.sha256(json.dumps(key).encode()).hexdigest()
    markers = os.path.join(directory, "handback-seen")
    os.makedirs(markers, exist_ok=True)
    try:
        with open(os.path.join(markers, digest), "x", encoding="utf-8"):
            return True
    except FileExistsError:
        return False


def observe_gap(payload, message):
    """Observe writer gaps without persisting report text or touching disk on valid handbacks."""
    role = payload.get("agent_type")
    if role not in WRITER_ROLES or not isinstance(message, str):
        return
    block, _ = parse_return(message)
    block = block or {}
    status = block.get("status")
    reason = None
    if status not in V3_STATUSES:
        reason = "missing_status"
        status = None
    elif status in ("complete", "candidate"):
        check = block.get("check")
        # v3 uses null for an unrun check. Candidates still owe hosted proof.
        if (
            status == "candidate"
            and isinstance(check, str)
            and "exit" in block
            and block["exit"] is None
        ):
            pass
        else:
            result = block.get("exit")
            if isinstance(check, str) and check.strip() and type(result) is int:
                if result != 0 and status != "candidate":
                    reason = "failed_check"
            else:
                reason = "missing_check"
    if reason is None and extract(message).get("commit_conflict"):
        reason = "commit_conflict"
    if reason is None:
        return
    entry = {
        "at": datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds"),
        "agent_type": role,
        "status": status,
        "reason": reason,
    }
    directory = state_directory()
    os.makedirs(directory, exist_ok=True)
    if not claim_gap(directory, payload):
        return
    with open(os.path.join(directory, "handback-gaps.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def observe_handback(payload):
    if payload.get("tool_name") != "SubagentHandback":
        return
    inputs = payload.get("tool_input")
    if not isinstance(inputs, dict):
        return
    observe_gap(payload, inputs.get("message"))


def record(payload):
    if payload.get("hook_event_name") == "PreToolUse":
        observe_handback(payload)
        return
    agent_id, agent_type = payload.get("agent_id"), payload.get("agent_type")
    if not isinstance(agent_id, str) or not agent_id.strip() or agent_type not in ROLES:
        return
    if payload.get("hook_event_name") not in (None, "SubagentStop"):
        return
    message = payload.get("last_assistant_message")
    entry = {
        "at": datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds"),
        "agent_id": agent_id,
        "agent_type": agent_type,
        **extract(message),
    }
    session = (
        re.sub(r"[^\w.-]", "_", str(payload.get("session_id") or "unknown")).lstrip(".")
        or "unknown"
    )
    directory = os.path.join(state_directory(), "lane-returns")
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, session + ".jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    observe_gap(payload, message)


def main():
    try:
        payload = json.load(sys.stdin)
        if isinstance(payload, dict):
            record(payload)
    except Exception as exc:  # noqa: BLE001 — a record is never worth a blocked lane
        print("lane return: " + str(exc), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
