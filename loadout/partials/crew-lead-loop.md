## Lead: the loop

1. **Write a brief** (`references/brief.md`) to `<work folder>/briefs/B-<n>.md`. It must be
   executable by a session that never saw this conversation. One area per brief, so briefs in
   flight never touch the same files.
2. **Deliver it:** send the worker `brief <absolute path>`.
3. **Go back to the work.** Do not poll or watch the worker.
4. **On a report**, read `<work folder>/reports/B-<n>.md`, then:
   1. `crew integrate <name> --dry-run`. The commits listed must match the report. Read the
      diff of any commit that strays outside its item, or whose size is out of proportion to
      it. A commit that refactors beyond its item goes back to the worker.
   2. `crew integrate <name> --skip <each worker with a brief in flight>`. This fast-forwards
      `I`, then brings every other idle, clean, fully integrated member level with it. Announce
      `integrated B-<n> from <name>: <I> @ <sha>`.
   3. **Run the check command yourself** on `I`, into a log file, and read the exit code and
      summary line. The worker's green is not the verdict. A red result goes back as a new
      brief that carries the log path.
   4. Update the caller's ledger, or the list in the work folder.

| `crew integrate` exits | Meaning | Do |
|---|---|---|
| 3 | the branch is not on top of `I` (another batch landed) | send the worker `crew sync --rebase, re-check, re-report`. Never rebase for it. |
| 4 | git refused: the user has uncommitted edits to the same files | leave it unintegrated, tell the user the command it printed, carry on elsewhere |

## Dependency members

The lead builds a feature in its repo; a dependency worker changes the library, service or tool
the feature needs, in that project's own checkout.

1. **Request** a change with a brief whose `Approach` line says `dependency`: what the lead needs
   (an API, a fix, a flag), why, and how the lead will call it. Leave the design inside the
   dependency to its worker, which knows that codebase.
2. The worker implements, checks and commits in its repo, then reports the commits.
3. **Take it:** `crew integrate <name>` lists the commits since the last tested tip and records
   the new one; it changes nothing in either repo, and refuses while the dependency is dirty.
4. **Point the dependent at that checkout** the way its ecosystem allows, and keep that change out
   of every commit: a path dependency or `[patch]` (Cargo), `replace` (Go), an editable install
   (Python), a local package path (npm, Swift), or a config or `PATH` entry when the dependency is
   a CLI. Set it up once; later requests only need the next `crew integrate`.
5. **Run the check command** in the dependent. Red goes back as a new request with the log path.

Before anything is pushed, the dependency needs a release and the dependent a bump to it, with the
override removed. That is outside crew: list it under "For the user" in the final summary.
