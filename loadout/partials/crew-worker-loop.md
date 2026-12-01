## Worker: the loop

On `brief <path>`:

1. **Catch up:** `crew sync`. Exit 3 means unintegrated commits are still on the branch:
   report that to the lead instead of resetting.
2. **Read the brief and follow it.** Its Rules win over these defaults. Ask the user nothing
   during a batch; a question that blocks one item is sent to the lead, and the other items
   carry on.
3. **Per item, in order:**
   - Re-read the cited code at the current `HEAD`. If the premise does not hold, stop that
     item. Never adapt it to fit.
   - Make the smallest change that does what the item asks, inside its Touches, and add or
     adjust tests through public behaviour. A bug fix gets a test that would have caught it.
   - Run the check command, read its exit code directly (not through a pipe), and confirm the
     new tests actually ran.
   - Commit once per item in the repo's convention.
4. **Review the batch** with `code-review --fix` over `<base>..HEAD` (`--quick` for one or two
   small items), so it fixes its findings without waiting on a prompt. Fold each fix into the
   commit of the item it belongs to, and put its `Not fixed` list in the report.
5. **Rebase and re-check:** `crew sync --rebase`, then the check command again. Exit 5 is a
   conflict: resolve it with `resolve-conflicts`, then `git rebase --continue`. If the
   conflict means another worker's change contradicts this batch, abort the rebase and
   report that.
6. **Report:** write `reports/B-<n>.md` next to the brief's folder (format in
   `references/brief.md`), then send the lead `report <path>`.
   If that folder is not writable, save the report in another location the lead can read and
   send its absolute path. Then wait.

**`Approach: plan` or `Approach: longshot`** in a brief means one bigger change: run that skill
with the brief as input instead of steps 3–4. Its go-ahead gate is the only point where a worker
asks the user anything; send the lead `waiting on the user`. Steps 5 and 6 still
apply.

Never push, never touch `I` in the lead's checkout, never touch a repo the brief does not name.

## Status and manual sync

These work with or without briefs, and cover the plain case of several clones of one repo:

- `crew status`: from the lead, every member's branch, unintegrated commits, how far behind,
  and whether it is dirty, joined, or on the wrong branch; from a worker, its own position.
- `crew sync --all [--skip NAME]` from the lead: fast-forward every clean member that has no
  unintegrated commits. Dirty or ahead members are skipped and named.
- `crew integrate NAME`: take a member's finished commits into the lead.

So committing in `dev3` and getting it everywhere is `crew integrate dev3` in the lead, which
fans out to the rest. Push from the lead whenever the user wants; the other clones' view of
`origin` catches up at their next fetch.

## Teardown

Leave checkouts and branches in place, and give the user the commands to remove them:

```
git worktree remove <path> && git branch -d crew/<name>    # worktree members
crew remove <name>                                         # unregister any member
```

`branch -d` refuses an unintegrated branch, so it doubles as a check. The crew state lives in
each checkout's git directory as `crew.json`, and the lead's briefs and reports in `crew/` beside it,
never in the tree.
