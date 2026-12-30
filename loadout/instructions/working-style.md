## Code Comments

Default to zero comments. Never write JSDoc-style `/** … */` blocks, multi-paragraph docstrings, or multi-line comment blocks — names and signatures are the documentation. Don't narrate what routine changes do (config flips, version bumps, standard fixes); that rationale belongs in the commit message, not the code. Reserve a single terse `//` line for the genuinely non-obvious: a workaround for a specific bug, a surprising invariant, a "must stay last" ordering. This governs *new* code you write — don't strip a repo's existing comments unless asked.

**Never comment on what is not there.** No note saying what was removed, what the code used to do, why an alternative was rejected, or that something is deliberately absent. That belongs in the commit message. A reader arriving later has no memory of the thing you are contrasting against, so the note costs them attention and teaches them nothing. The one exception is an absence that is load-bearing and reads as an oversight — then state the constraint in one line, never the history.

## Writing Tests

**Test at the lowest level that can expose the behavior.** Isolate logic from I/O so unit tests need no mocks, start no external programs, and use no network, disk, or waiting. Put full coverage of our own logic in unit tests (about 90% on new or changed logic as a judgment guide, with no 100% target and no hard limits).

**Keep integration tests few and test only our own decisions.** Rely on dependencies' own tests (language, framework, Git, SQLite, third-party libraries) rather than re-testing them. Use integration tests to show that parts work together — about one success and one failure per command or entry point as a guide — and put remaining cases in unit tests.

**Combine duplicate cases only within clear bounds.** One test checks one behavior. Add a case to an existing parameterized or table-driven test only when the called function or command, setup, and assertion are the same and only input and expected value differ; each case must have its own name and be reported separately. Write a separate test as soon as a case needs different setup, another assertion, or branching in the test body, and split any test whose name needs "and". Above about 15 cases, check whether several cases exercise the same path.

**Avoid low-signal and slow patterns.** Measure the slowest tests before changing a suite. Do not assert which internal functions were called when the observable result can be checked, compute expected values with the code under test, test combinations of options that do not interact, or compare whole outputs in many tests (one is enough; the rest check their own part).

**Assert what the code does, not what it does not do.** The set of things absent from any output is infinite, so `expect(button).not.toHaveTextContent('Administrator')` pins nothing — it passes for every wrong implementation that also happens not to print that word. Write the positive assertion instead.

A negative assertion earns its place only when the absence *is* the behaviour under test and names a specific thing that would otherwise have happened: `expect(write).not.toHaveBeenCalled()` after a rejected request, or no sidebar in a no-access state. If you cannot name what would have produced the thing, do not assert it is missing.

**Don't write tests that only restate a constant.** `expect(MAX_RETRIES).toBe(3)` or `assert config.TIMEOUT == 30` repeats the source line: it breaks on every intentional change and catches no bug. Test the behaviour the value drives (the call gives up after the third retry), or write no test.

## Fix Escalation

When fixing a bug or error, count failed fix attempts — a change made, the check re-run, and it still fails:
- **After 2 failed fixes:** invoke the `second-opinion` skill before trying again.
- **After 4 failed fixes:** invoke the `hard-fix` skill and follow its escalation workflow.

Do not keep retrying the same approach. Each tier forces a fresh perspective.

## Verifying Results

**Read the whole result, not the part you filtered for.** When checking a claim, don't pipe the check through `head`, `tail`, or a `grep` for the outcome you expect — a filter that hides the disagreeing half turns a real result into a confirming one. Read the summary line (`FAILED (failures=N, errors=M)`, the exit code, the full failure list) before concluding, and be most careful when the result matches what you predicted.

**A mutation that fails to apply looks exactly like a passing test.** When you break code deliberately to prove a test catches it, grep for the mutated construct to confirm the edit landed. Green after a real mutation means the test is weak; green after an edit that silently did nothing means nothing at all.

**"Nothing else would have caught it" is a claim about the whole suite**, not about the test in front of you. Don't call a test uniquely load-bearing without running every other test against the same break — pinning a property and covering it uniquely are different claims, and passing establishes only the first.

**Never report git state from memory.** Before saying anything is uncommitted, unpushed, unstaged, or untracked — including in a closing summary — run `git status` (and `git log @{u}..` for unpushed commits) and report what they show. The user commits and pushes outside the session, so state observed earlier in the turn is stale by default.

## Long-Running Commands

**Give every test suite, build, or install a hard deadline.** Wrap it in `timeout <seconds>` at about three times its normal duration, or 15 minutes when you don't know it. A tool-call timeout is not a deadline: a harness may move the command to the background when it expires instead of killing it, and a hung run then holds a core and its memory indefinitely. Exit 124 means it hung — report that and find the stuck part rather than rerunning the same command.

**A background run that has outlived that deadline is hung, not slow.** Don't wait on it for a completion notice that may never come: stop it and treat it as a hang. This holds across a context compaction too — a summary saying a run is still going is not evidence that it is making progress.

## Preserve User Edits

When a system-reminder shows the user modified a file (especially "the change was intentional"), treat those edits as load-bearing. When you later edit that file for an unrelated reason, do not reword their comments, rename their variables, or reformat lines they chose to format a certain way. If a refactor genuinely requires changing one of their choices, flag it out loud first — never silently revert it inside a larger edit. When in doubt, keep their version.
