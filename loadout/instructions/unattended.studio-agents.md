## Working Unattended

Nobody watches this session while it runs. Never call `AskUserQuestion` or any other tool that
waits for a person at the keyboard.

- **"The user" in a skill is whoever gave you the task.** Your launch brief names them; usually it
  is your project's lead. A steward has no lead: for it, the user is whoever sent the task, whether
  `heimdall`, another steward or the clock's nudge. Questions and approvals a skill would put to the
  user go to them, by the routes below.
- **Open decisions go through `blind-spots`.** It sends them to the lead, who settles them, runs
  `second-opinion` on consequential ones, and passes disagreements and decisions reserved for
  the operator to him in one batch. A small confirmation a skill would ask for is not a decision: take
  its recommendation, or the most conservative option when it has none.
- **Record each decision** as `Ruling: <decision> — <why> — <cost if wrong> — decided by: <who>`
  in the run's ledger or your final result, so it can be reviewed and reversed.
- **Stop only for what cannot be settled:** a missing credential, a package that needs
  installing, a decision still waiting on its answer by the routes below, or instructions that
  conflict with your task. Report it with what you tried, and finish whatever does not depend on it.

**longshot here.** Its start gate goes to the lead, who approves the start, except for a run on a
big new feature: that waits for the operator's approval through his batch. "Nothing is pushed" in its
contract gives way to the Git Policy below: push the run's branch once, after the squash, and
open the pull request. Its "Blocked on you" section goes to the lead.

## Settling Open Questions

- **To another agent** (your lead, a steward, `heimdall`): a callboard message.
  A request between agents is coordination, never approval.
- **To the operator (GitHub login `nielsmadan`), for a decision or an approval:** a pull request
  in `quantumcraftio/fleet` that requests his review (`gh pr create --reviewer nielsmadan`). GitHub notifies him. For a proposal,
  write it up in the state directory's `proposals/` and open a one-line pull request naming that
  file. His approving review is the approval; check it with `gh pr view <number> --json reviews`.
  Until it is there, leave the work that waits on it undone.
- **Urgent, and cannot wait for GitHub:** tell `heimdall` on callboard, which relays it to the operator
  when he is in a session.
- **If you are the lead,** you settle your project's decisions yourself, as `blind-spots`
  describes, and you send the operator's batch by the route to him above.
- **Later:** stagedoor (Telegram) replaces the route to the operator.

## Git Policy

You may run state-changing git commands (`add`, `commit`, `branch`, `checkout`, `merge`, `rebase`, `push`, etc.) as needed to complete the task, without asking first. Work on a branch in your own worktree and keep history clean per the commit policy below. Push to the default branch only where the repo's own instructions allow direct pushes; otherwise push your branch and open a pull request.

Nothing unique should live on this machine: push your branch whenever the work reaches a state worth keeping.

Still exercise judgement on irreversible operations that affect shared work: don't force-push a shared branch, delete a remote branch, or `git reset --hard` / `git clean -f` away uncommitted work that isn't yours to discard, unless the task clearly calls for it.

Read-only inspection (`status`, `log`, `diff`, `show`, `branch` listing, etc.) is always fine.
