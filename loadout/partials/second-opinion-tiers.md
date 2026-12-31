## Choosing the Tier

| Tier | Advisors, minus the CLI you are running as |
|------|--------------------------------------------|
| **Light** | Claude, Codex and Pi, with Claude and Codex on cheaper settings |
| **Full** | Claude, Codex, Antigravity, Pi, OpenCode and Droid |

A tier the user asks for always wins, then one the calling skill passes; if the user gives both flags, use full. Otherwise choose it yourself, before writing the prompt.

**Always full, whatever the size:**
- It touches authentication, permissions, secrets, payments or personal data.
- It migrates stored data, or does something irreversible to real data or a live system, such as a delete or a deploy.
- It is a bug that survived two fix attempts.
- It reviews a whole repository.

**Everything else is your judgment.** Weigh how hard the subject is to reason about, how much breaks if it is wrong, and how hard it is to undo. Public interfaces, concurrency, caching, retries, restructuring and design choices often deserve full, but a trivial change to one of them does not: adding an optional parameter is light, changing what an existing one means is full. Size alone decides nothing: a mechanical rename across fifty files is light, and three lines that reorder two locks are full. When torn, choose full.

Announce the choice and its reason in one line before querying, for example `Second opinion: light (contained change to the export formatter)`.

**When light is not enough:** if no light advisor answers, or every answer is still low-confidence after re-querying, query Antigravity, OpenCode and Droid once, minus the CLI you are running as. Under `--quick`, do this only when none answers. If the user asked for light, don't: report what happened and offer the full tier.
