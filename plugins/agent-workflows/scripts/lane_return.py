#!/usr/bin/env python3.15
"""Observe lane returns without blocking them.

PreToolUse on SubagentHandback sees the actual report in auto mode. For workers and seniors,
count missing v3 statuses and missing check evidence in handback-gaps.jsonl. Keep the report private.

SubagentStop reads the status from a leading fenced lane-return v3 block, or from a legacy `Status:` line. Branch and
commit come from the prose, not the block. Append them, one JSON line per stop, to
`<state>/lane-returns/<session>.jsonl` (state is `$AGENT_LOOPS_STATE_DIR`, else `~/.local/state/agent-loops`).
The root reads the return itself and repairs what it needs; the hook never sends a lane back over the
shape of its return. A return with no recognised status is recorded with a null status. It acts only on
the four agent-workflows roles; any fault, malformed input included, lets the stop through.
"""

import datetime
import json
import os
import re
import sys

ROLES = {"agent-workflows:" + role for role in ("worker", "senior", "reviewer", "scout")}
STATE_DIR_ENV = "AGENT_LOOPS_STATE_DIR"
SCAN_CHARS = 65536
RETURN_OPEN = re.compile(r"\A\s*```lane-return[ \t]*\r?\n")
RETURN_CLOSE = re.compile(r"^```[ \t]*\r?(?:\n|\Z)", re.MULTILINE)
V3_STATUSES = ("complete", "candidate", "partial", "blocked", "failed")
STATUS = re.compile(
    r"^[\s>*_`#-]*status[*_`]*\s*:[*_`\s]*(complete|partial|blocked|failed)\b",
    re.IGNORECASE | re.MULTILINE,
)
FULL_SHA = re.compile(r"(?<![0-9a-fA-F])([0-9a-f]{40})(?![0-9a-fA-F])")
SHORT_SHA = re.compile(
    r"\bcommit(?:ted)?\b[\s:`*]*(?:as\s+|at\s+)?([0-9a-f]{7,40})\b", re.IGNORECASE
)
SHORT_SHA_BEFORE = re.compile(r"\bcommit(?:ted)?\s+`?([0-9a-f]{7,40})\b", re.IGNORECASE)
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


def extract(message):
    block, text = parse_return(message)
    status, base = None, ""
    if block is not None:
        if block.get("status") in V3_STATUSES:
            status = block["status"]
        raw_base = block.get("base")
        if isinstance(raw_base, str) and re.fullmatch(r"[0-9a-fA-F]{40}", raw_base):
            base = raw_base.lower()
    if status is None:
        legacy_status = STATUS.search(text)
        status = legacy_status.group(1).lower() if legacy_status else None
    if block is not None:
        # Even when the prose names its base commit, that is not the lane's commit.
        commit = next(
            (m for m in NAMED_COMMIT.finditer(text) if not base.startswith(m.group(1).lower())),
            None,
        )
    else:
        # Legacy prose also used bare full SHAs, with precedence over named short commits.
        commit = FULL_SHA.search(text) or SHORT_SHA.search(text) or SHORT_SHA_BEFORE.search(text)
    branch = BRANCH.search(text)
    return {
        "status": status,
        "branch": branch.group(1) if branch else None,
        "commit": commit.group(1) if commit else None,
    }


def state_directory():
    return os.environ.get(STATE_DIR_ENV) or os.path.expanduser("~/.local/state/agent-loops")


def observe_handback(payload):
    role = payload.get("agent_type")
    if payload.get("tool_name") != "SubagentHandback":
        return
    if role not in ("agent-workflows:worker", "agent-workflows:senior"):
        return
    inputs = payload.get("tool_input")
    if not isinstance(inputs, dict) or not isinstance(inputs.get("message"), str):
        return
    block, _ = parse_return(inputs["message"])
    block = block or {}
    status = block.get("status")
    if status not in V3_STATUSES:
        reason = "missing_status"
        status = None
    elif status in ("complete", "candidate"):
        check = block.get("check")
        if isinstance(check, str) and check.strip() and type(block.get("exit")) is int:
            return
        reason = "missing_check"
    else:
        return
    entry = {
        "at": datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds"),
        "agent_type": role,
        "status": status,
        "reason": reason,
    }
    directory = state_directory()
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, "handback-gaps.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def record(payload):
    if payload.get("hook_event_name") == "PreToolUse":
        observe_handback(payload)
        return
    agent_id, agent_type = payload.get("agent_id"), payload.get("agent_type")
    if not isinstance(agent_id, str) or not agent_id.strip() or agent_type not in ROLES:
        return
    if payload.get("hook_event_name") not in (None, "SubagentStop"):
        return
    entry = {
        "at": datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds"),
        "agent_id": agent_id,
        "agent_type": agent_type,
        **extract(payload.get("last_assistant_message")),
    }
    session = (
        re.sub(r"[^\w.-]", "_", str(payload.get("session_id") or "unknown")).lstrip(".")
        or "unknown"
    )
    directory = os.path.join(state_directory(), "lane-returns")
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, session + ".jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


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
