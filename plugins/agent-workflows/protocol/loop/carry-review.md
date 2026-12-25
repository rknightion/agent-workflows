## Carrying a review verdict

A clear verdict may carry to a new head only when one of these holds:

- base: the base branch moved and left the reviewed change untouched.
- tests: the new head only changes tests, and weakens, skips or
  deletes none.
- fix: the new head is a small fix to a review finding, or changes about
  ten lines or fewer.

Never carry for:

- guarded work: guarded paths, authentication or permissions, secrets,
  privacy, migrations or destructive data changes, deployment or release.
- a large refactor, or a large change whose fix departs from the
  reviewer's suggestion.

Those need a fresh verdict on the new head. The one exception is a diff
that `run-drive` itself found identical to the reviewed one: it carries,
guarded paths included, because the reviewed change is the same.

When a new head follows a clear verdict, `run-drive` compares the two:

- Only main moved and the pull request's own diff is the same: it carries
  the verdict, logs it and does not ask.
- About ten lines or fewer changed, leaving out what came from main, and no
  guarded path: it does not ask, and does not arm. `needs_you` gives you two
  commands. Read the change, then carry the verdict or ask.
- Anything else, an unresolved thread, an earlier verdict that is not clear,
  or any doubt: it asks.

For a carry you attest yourself, compare both diffs before
attesting. If you cannot show that carry applies, ask for a new review.
A `run-drive sweep` carry hint is a suggestion, not attestation: check the carry kind and scope yourself first.
Record it with run-drive carry-review and a reason safe to publish.
Required checks must still pass on the exact new head.
