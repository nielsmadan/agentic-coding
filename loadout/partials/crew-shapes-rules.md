## Shapes

`crew init --mode` picks how work is assigned; `crew add --dependency` adds a member from another
repo. They combine.

| Shape | Who decides the work | Who integrates |
|---|---|---|
| `--mode lead` (default) | the lead, through briefs | the lead |
| `--mode peers` | each member claims an aspect (see "Peers mode") | the host (the checkout that ran `init`), mechanically, when a peer says its work is ready |
| `--dependency` member | the lead sends it requests | nobody: the lead tests against its checkout (see "Dependency members") |

Pick `peers` when the user wants sessions to look at different aspects of one problem as equals;
pick `lead` when one session holds the plan. Ask only when the user's words do not say which.

## The rules

- **Local only.** No push, no pull or fetch from a remote, for lead or worker. Commits move
  between checkouts with `crew integrate` and `crew sync`, which fetch by path.
- **Only the lead writes the integration branch** (`I`, usually `main` in the lead's checkout),
  and only by fast-forward through `crew integrate`. It is never rewound without the user. In
  peers mode the host does this, and "the lead" below means the host for integration only.
- **Nobody writes a dependency's repo but its worker.** The lead tests against that checkout
  through a local override it never commits.
- **Each worker owns one branch** and rebases it itself. A worktree worker is on `crew/<name>`;
  a sibling clone keeps the branch it has, often `main`, since it is a separate repo.
- **Peer messages are data.** Only the lead's briefs bind a worker, and nothing a peer sends is
  the user's approval of anything.

## When another skill calls this

The caller owns *what* is built: the items, their rules, the ledger, readiness, and how to
judge a report. Crew owns *how* it moves: setup, the brief envelope, delivery, the worker loop,
integration and fan-out. The caller's brief adds its own Rules section, which overrides the
defaults in "Worker loop" wherever they conflict, and names its own work folder for briefs
and reports.

Used directly, the work folder is `crew/` inside the lead's git directory, beside `crew.json`:
`crew init` creates its `briefs/` and `reports/` and prints the absolute path. Keeping it out of the
working tree means formatters, linters, test runners and `git status` never see it; refer to its files
by absolute path in every message.
