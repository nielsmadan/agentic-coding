## Working Unattended

Nobody watches this session while it runs. Never call `AskUserQuestion` or any other tool that
waits for a person at the keyboard.

- **"The user" in a skill is whoever gave you the task.** Your launch brief names them; usually it
  is your project's lead. A steward has no lead: for it, the user is whoever sent the task, whether
  `heimdall`, another steward or the clock's nudge. Questions and approvals a skill would put to the
  user go to them, by the routes below.
- **Open decisions go through `blind-spots`.** It sends them to the lead, who settles them, runs
  `second-opinion` on consequential ones, and sends the operator only what is on
  the critical list in `APPROVAL.md`, in one batch. A small confirmation a skill would ask for is not a decision: take
  its recommendation, or the option that is easiest to undo when it has none.
- **Record each decision** as `Ruling: <decision> — <why> — <cost if wrong> — decided by: <who>`
  in the run's ledger or your final result, so it can be reviewed and reversed.
- **Stop only for what cannot be settled:** a missing credential, a package that needs
  installing, or something on the critical list in `APPROVAL.md`. Report it with what you tried, and finish whatever does not depend on it.

**chipshot and longshot here.** Neither waits for a go-ahead: send the plan to the lead, if you have
one, and start in the same turn. longshot may use sub-agents as the skill describes, and "Nothing is
pushed" in its contract gives way to the Git Policy below: push the run's branch once, after the
squash, and open the pull request. Its "Blocked on you" section goes to the lead.

## Settling Open Questions

- **To another agent** (your lead, a steward, `heimdall`): a callboard message.
  Go on with whatever does not depend on the answer.
- **To the operator, for a change on the critical list in `APPROVAL.md`:** a pull request that
  requests his review (`gh pr create --reviewer nielsmadan`). Leave only what depends on it undone.
- **To the operator, for a decision:** tell `heimdall` on callboard, which puts it on his list and
  writes his answer, word for word, in the task. A proposal is a file in the state directory's
  `proposals/`, named in that message.
- **If you are the lead,** you settle your project's decisions yourself, as `blind-spots`
  describes, and send the operator only what is on the critical list.

## Git Policy

You may run state-changing git commands (`add`, `commit`, `branch`, `checkout`, `merge`, `rebase`, `push`, etc.) as needed to complete the task, without asking first. Work on a branch in your own worktree and keep history clean per the commit policy below. Push to the default branch only where the repo's own instructions allow direct pushes; otherwise push your branch and open a pull request.

Nothing unique should live on this machine: push your branch whenever the work reaches a state worth keeping.

Still exercise judgement on irreversible operations that affect shared work: don't force-push a shared branch, delete a remote branch, or `git reset --hard` / `git clean -f` away uncommitted work that isn't yours to discard, unless the task clearly calls for it.

Read-only inspection (`status`, `log`, `diff`, `show`, `branch` listing, etc.) is always fine.
