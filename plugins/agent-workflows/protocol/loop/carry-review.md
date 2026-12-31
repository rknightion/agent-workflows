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
