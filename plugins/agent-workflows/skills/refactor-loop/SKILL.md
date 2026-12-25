---
name: refactor-loop
description: Run dzhng's refactor-codebase skill as a loop - hunt, rank at most ten fixes, let the owner decide, land each by its own pull request, search again. Only when the owner types /refactor-loop or asks for it by name.
argument-hint: "[area] [--dry-run]"
user-invocable: true
disable-model-invocation: true
---

# refactor-loop: refactor a codebase one decided fix at a time

Start only when the owner asks. `--dry-run` ends after step 3: a ranked list, and nothing edited, filed,
committed or pushed.

The method is the pinned `refactor-codebase` skill from dzhng/skills. **Read its `SKILL.md` in full now.**
Open the file, because the Skill tool refuses it. From this skill's own directory it is at the first of these
that exists:

- `../../../../dzhng/<version>/skills/refactor-codebase/` in an installed plugin (take the newest version)
- `../../../dzhng/skills/refactor-codebase/` in a source checkout
- `../refactor-codebase/`, or your user skills directory, where skills are installed flat
- `skills/review/refactor-codebase/` in a clone of dzhng/skills that the owner names

If none exists, say so and stop. Never rebuild the method from memory. Call the directory you found `$PINNED`.
The skills it links to sit beside it.

## What changes from the pinned skill

Follow the pinned workflow except here, where this skill wins:

- **It does not run to the end by itself.** The owner decides between the list and the first edit.
- **Hunting changes nothing.** `find-state-machines` and `find-overengineering` tell their reader to make small
  fixes right away, and `ratchet-files` can install a commit hook. Tell every hunting lane: report only.
- **One fix is one lane and one pull request**, not one commit on a shared branch.
- **The pull request's normal review replaces the pinned `code-review` pass.** Lanes run no review.

## 1. Scope

Read the repository's agent instructions and its `LOOP.md` where it has one: the check command, guarded paths,
published interfaces. Only read them: never write to either.

Keep one list in a file that git ignores: the run folder if there is one, else `codex/refactor-<area>.md` if
`codex/` is ignored, else a scratch directory. Only you write to it. Send tool output to `$OUT`, a scratch
directory outside the repository.

Run the repository's checks on the base commit, and put the commit and the result at the top of the list. A finished
hosted CI run on that exact commit counts instead. Red checks come first: report them and stop, because the tests are
the safety net. List the open pull requests and running lanes too: a fix in their files waits for them.

Take a repository of up to about 50,000 lines whole. In a larger one take one area at a time: the area the owner
named, else the one whose files change most and change together. From the repository root:

```sh
# files that change most
git log --since='12 months ago' --no-merges --no-renames --format= --name-only -- \
  src ':!*.md' ':!*_test.*' ':!*.test.*' | grep . | sort | uniq -c | sort -rn | head -30
# pairs that change together (commits of 2 to 20 files)
git log --since='12 months ago' --no-merges --no-renames --format='@%h' --name-only -- \
  src ':!*.md' ':!*_test.*' ':!*.test.*' |
  awk 'function pairs(i,j){if(n>1&&n<=20)for(i=1;i<n;i++)for(j=i+1;j<=n;j++)c[f[i]"\t"f[j]]++;n=0}
    /^@/{pairs();next} NF{f[++n]=$0} END{pairs();for(k in c)if(c[k]>=5)print c[k]"\t"k}' | sort -rn | head -30
```

Replace `src` with the source directories, here and below, and leave out test directories, lock files, generated and
vendored code: notes and tests hide the real pairs. A pair in different folders that keeps changing together is the
best lead there is.

## 2. Find

Send read-only lanes out in parallel: one for each pinned specialist hunt, one for hidden links, needless links,
surplus and special cases, one for the tools below, and one for open issues that already describe a structural
problem. Each returns `file:line`, the evidence and the cause it suspects, for you to add to the list. Allowed fewer
lanes, split the code by area and give each lane every hunt. Check a lane's counts, and each "there is no X", with your
own search before you use them.

In every language, list the functions declared in several files, then compare their bodies. Copy detectors miss short
copies that have drifted apart, and a difference between two copies is often a live bug. Skip names that an interface or a
base class requires. The search does not see JavaScript arrow functions or class methods.

```sh
# the number of files that declare each name
git grep -oE '^[[:space:]]*((export|default|async|const|unsafe|pub(\([^)]*\))?) )*(function|def|func|fn)( \([^)]*\))? [A-Za-z_][A-Za-z0-9_]*' \
  -- src ':!*_test.*' ':!*.test.*' | awk '{f=$0; sub(/:.*/,"",f); print f, $NF}' | sort -u |
  awk '{print $NF}' | sort | uniq -c | sort -rn | awk '$1>1' | head -100
```

**TypeScript, JavaScript and Rust**: the pinned structure check (Node 22.18 or newer), and `jscpd` for copies.

```sh
node "$PINNED/scripts/check-structure/check-structure.mjs" --json > "$OUT/structure.json"
npx --yes jscpd --min-lines 10 --min-tokens 80 --reporters json --output "$OUT/jscpd" --silent src
```

Exit 1 from the structure check means findings. **Exit 2 means it did not run**, which is never a clean result.
For dead code use the repository's own `knip` if it has one, with `--production`. Read its settings first: only entries
marked `!` count as shipped, and a test or an inner index file listed as an entry hides dead code.

**Python**: the structure check exits 2 on a Python repository. These replace it. Leave generated code out with
`--ignore` (pylint), `--extend-exclude` (ruff) or `--exclude` (vulture):

| The check would report | Use instead |
|---|---|
| module cycles, copied code | `uvx pylint --rcfile=/dev/null --disable=all --enable=cyclic-import,duplicate-code --min-similarity-lines=8 --ignore-imports=y --recursive=y --score=n src` |
| tangles, needless links | `uvx ruff check --no-cache --isolated --ignore-noqa --select C901,PLR0911,PLR0912,PLR0913,PLR0915,PLC0415,FBT001 --output-format concise src`. An import inside a function (PLC0415) often hides a cycle, and a boolean parameter (FBT001) often serves one caller |
| surplus | `uvx vulture src --min-confidence 60`, then `uvx vulture src tests --min-confidence 60`. A name only the first reports is used by tests alone. Both are leads: frameworks call code it cannot see |
| swallowed exceptions | `uvx ruff check --no-cache --isolated --ignore-noqa --select BLE001,S110 --output-format concise src`. Without `--ignore-noqa` a repository that writes waivers looks clean |
| long files | the pinned `ratchet-files` script with `--all`, run from a scratch copy as that skill says |
| fields used outside their type, shallow modules, tests on the real clock | no tool: give a lane each question, and search the tests for `sleep(`, `time.time(` and `datetime.now(` |

**Go**: the structure check exits 2 here too, and the compiler already refuses import cycles. Use `jscpd` for copies
and the Python table's last two rows, searching `*_test.go` for `time.Sleep(` and `time.Now(`. Then:

| Look for | Use |
|---|---|
| surplus | `go run golang.org/x/tools/cmd/deadcode@latest ./...`, then again with `-test`. A function only the first reports is reached by tests alone: a test hook, surplus, or a test that skips the path that ships |
| tangles | `go run github.com/fzipp/gocyclo/cmd/gocyclo@latest -over 15 -ignore _test .` |
| stable packages importing volatile ones | `go list -f '{{.ImportPath}}: {{join .Imports " "}}' ./...`, read against the files that change most |
| swallowed errors | `git grep -nE -e '^[[:space:]]*_(, _)* = ' -e '//nolint' -- '*.go' ':!*_test.go'` |

Most of these exit non-zero when they find something, so read the output, not the exit code. Name each tool that
did not run. A tool's finding is a symptom: check it against the code before it joins the list.

Code that is wrong today goes under Faults, marked as proved (by a throwaway script outside the repository) or only
read. Done when every hunt has reported and every finding sits under a cause, Faults, Kept or Dropped, with its reason.
Findings of one kind may share one answer.

## 3. Rank

Group the problems under the one fix that removes several, as the pinned step 2 says. Ask of each module: **if it
were deleted, would the complexity vanish, or come back in every caller?** Vanish means surplus. Come back means
it earns its place.

Pick at most ten fixes for the whole list by what they remove, faults as well as lines, against what they cost. Move the
rest to Dropped. Small unrelated deletions may share one fix. Number the fixes in the order to land them: cheap, safe
ones and those that make others smaller come first.

The owner decides from a short table, so open the list with it:
`| Order | Fix | Do it? | Risk | Waits for | Shares files with |`. Fill the last column by comparing the files each fix
touches. **Low risk** means that no published name, setting, stored value, output or guarded path changes, and that
you can name a test that would fail if the fix went wrong. Then, for each fix:

```md
### 1. <the one mechanism, as an instruction>
In plain words: <what gets better for the owner, and what could go wrong>
Removes: <each problem, with file:line>
Cost: <files, tests included, and call sites, counted by a search you ran; net lines expected to go, an estimate>
Risk: <low, medium or high, and why>
Proof: <the tests that would catch a mistake, by name, and what they miss>
Before: <sketch>
After: <sketch>
```

A dry run ends here. Show the list, then `git status --porcelain` to prove the tree is as you found it.

## 4. Decide

- **Owner present**: show the list and ask which fixes to land, recommendation first, and which faults to fix now. A
  fault worth fixing does not wait for its refactor. Ask again just before a fix that is big, or high in risk and low
  in reward.
- **Unattended** (the owner said so, or the run folder holds `UNATTENDED`): file the list as one issue where the
  repository tracks its tasks, park the question and stop. An earlier "run it" does not approve a list nobody has read.

## 5. Land

The owner's choice is the explicit request that this plugin's `loop` skill needs. Start a run with it, or use the one
you are in. Its rules own lanes, worktrees, review and merging. On top of them:

- Land in the order of the table, not the largest first as the pinned skill says. Land fixes that share files one after
  another, each from fresh main. Rank again after each merge, because one fix often makes a smaller one moot.
- Each lane follows the pinned `refactor-change` skill, and leaves the tests alone unless they name or patch a moved
  symbol. Leave no alias behind: a test that patches it would pass and prove nothing.
- **Published names are contracts**: package exports, command flags, routes, configuration keys, metric and event
  names, stored fields, file formats. Keep them, or ask.
- Guarded paths and migrations get a design review before any code.
- Where a lint rule in a linter the repository already runs would stop the problem coming back, add it in the same
  pull request and show it fail on the old code.
- The pull request says which problems went, the lines removed, and any behaviour that changed. A fault that a
  landed fix caused comes before the next fix.

## 6. Search again

Send fresh lanes, not the ones that hunted before, and return to step 3 with what they find. New fixes need a new
decision. When a search finds nothing worth fixing, run the pinned `audit-tests` over the suites the fixes touched,
and land what it finds the same way. Then stop.

Report: fixes landed with their pull requests, lines removed, check results at the base and at the end, special cases
before and after, tokens used, every fault the refactor caused, and what is left under Kept. Say "unknown" for a
number you did not measure.
