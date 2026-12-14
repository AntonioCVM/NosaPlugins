---
name: rebar-phase-loop
description: One iteration of the RebarAutomate improvement loop - take the next open item of replica/LOOP.md, build it, verify it in Revit, review it with a separate agent, open the PR.
---

# RebarAutomate phase loop

State lives in `replica/LOOP.md` (backlog, done, blocked). Read it first; write it last.

## One iteration

1. **Find the work.** First `open` item of `replica/LOOP.md`. Branch `claude/phase-<id>-<slug>` from `origin/refactor/claude-optimization`, never from `develop` or `main`.
2. **Do it.** Smallest slice that is real. CLAUDE.md rules apply (IronPython 2.7, British English UI, `from Autodesk.Revit import DB`, named NOSA transactions, Revit 2024-2027 through the wrappers).
3. **Check it.** Tests `<python> -B -m unittest discover -s tests`, lint `tools/nosa_lint.py --fail-on critical`, then the Revit harness (`tools/revit_harness`) on the test model "Rebar test 2024" inside a rolled-back TransactionGroup, old code against new. A change that cannot be shown to work in Revit is reported as unverified, never as done.
4. **Review with another agent.** The writer never reviews its own change: `revit-auditor` (risks), `syntax-checker` (structure, py_compile, lint), `/code-review` on the diff. Fix what is real.
5. **Ship.** Commit, push, open the PR against `refactor/claude-optimization`. Merge only when the owner has said so.
6. **Remember.** Move the item to `done` with the PR number, what was verified and what was not; add anything found to `open` or `blocked`.

## Stop rules

- `blocked` items (need a file or a decision from the owner) are skipped, not guessed.
- A measurement that shows nothing to gain closes the item with "no change", not with a speculative edit.
- Never hide the unverified: Revit versions not tested, dialogs not clicked.
