### Example: called from codebase-review --fix

codebase-review's Phase 3 runs "Lead: setup" with two worktrees. Its briefs live in
`.codebase-review/briefs/`, carry its risk-flag tripwire as Rules, and its findings as the items.
Workers follow "Worker: the loop"; the lead integrates with `crew integrate` and then updates
`findings.md`.

### Example: just syncing checkouts

User: *"I committed in dev2, get it into dev1, dev3 and dev4."*

Actions: in dev1, `crew init`, then `crew add` dev2, dev3 and dev4, then `crew integrate dev2`.
The output shows dev3 fast-forwarded and dev4 skipped as dirty.

Result: report that dev4 has uncommitted edits, and give `crew sync --all` to run once it is
clean.

## Troubleshooting

### `crew integrate` exits 3: not on top of the integration branch
**Cause:** another batch landed after the worker rebased, or the worker started from a stale
tip.
**Solution:** send the worker a request to run `crew sync --rebase`, re-run its check and
re-report.
Never merge with a merge commit, and never rebase on its behalf.

### `crew sync` exits 3 at the start of a brief
**Cause:** the branch carries commits the lead never integrated: an unreported batch, or work
left from before the crew.
**Solution:** report the commits to the lead. The lead integrates them or tells the worker what
to do. Never reset them away.

### A worker reports green, but the lead's check is red
**Cause:** tests deselected, an exit code swallowed by a pipe, or the check run before the
rebase.
**Solution:** the lead's run is the verdict. Send the log path back as a new brief; `I` is not
rewound.

### The fan-out skipped a member
**Cause:** it was dirty, had unintegrated commits, was on another branch, or was named in
`--skip`. The output names the reason.
**Solution:** nothing is lost: that member catches up with `crew sync` at its next brief.

### `crew add` or `crew join` says the checkout shares no history
**Cause:** it is a checkout of another repo, such as a dependency.
**Solution:** pass `--dependency`, and work with it as "Dependency members" describes.

### `crew join` finds no invitation, or refuses the lead's name
**Cause:** the lead has not run `crew add` for this checkout, registered a different path (a
symlink), or the checkout was added by another lead.
**Solution:** `crew join <lead checkout path>` registers the checkout itself; `--name` picks
another member name when its directory name is taken. A checkout already in another crew is freed
by that lead's `crew remove <name>`.
