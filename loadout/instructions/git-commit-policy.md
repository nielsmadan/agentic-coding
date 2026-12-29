### Commit Granularity

When the user asks you to commit, aim for a clean final history rather than maximum granularity:

- **Small checkpoint commits while working are fine** — they're useful for recovery and incremental review.
- **Multiple commits are fine** when each represents a logical, self-contained change (e.g. "refactor X" + "add feature Y on top").
- **Avoid leaving "half a feature" in history.** A commit that only makes sense in conjunction with the next one (WIP, "part 1 of N", broken intermediate state) is a checkpoint, not a history entry.
- **Look back as soon as a sub-feature is done** — don't wait for the whole task to wrap up. The moment a sub-feature is complete, combine its initial development, the fixes that went on top, its tests, and its docs into one commit. Workflows that emit many small commits (e.g. superhuman, gsd) make this especially important; most of those commits are checkpoints, not history entries.
- When a task wraps up, proactively suggest squashing checkpoint commits into the smallest set that each stand on their own. An explicit request to squash authorizes the `squash-commits` workflow over the unpushed range; ask only when materially different groupings or scopes are genuinely a toss-up, or the user requested a plan for review. A proactive suggestion alone does not authorize rewriting history.

### Commit Message Format

Check the repository's `AGENTS.md` and `CLAUDE.md` for a commit format and follow it when present. Use the same subject format for pull request titles.

If the repository specifies no format, use the rules below for repos whose `origin` is on GitHub under `nielsmadan` or `quantumcraftio`, and for repos with no remote. In other repos, follow the convention in recent commit history.

Use only these three types — no others, no scopes:

- **`feat`** — something was added that is noticeable by the user
- **`fix`** — something was not working correctly and was fixed
- **`chore`** — everything else (refactoring, fixing tests, internal changes, etc.)

Do **not** use parentheses/scopes: write `feat: add login button`, not `feat(ui): add login button`.

Keep the subject short — a single clause, no trailing "instead of X, Y, or Z" enumerations.

**Body**: default to **no body at all**. The subject alone is the whole commit message unless the user explicitly asks for more. When they do, the body identifies *what* was done, not *why* or *how* — no essays, no implications, no test counts, no rationale, max 4 sentences.

**Changelogs**: in a repo whose `scripts/release.json` sets `changelog`, never edit `CHANGELOG.md`. curtains writes each release's section from the commit subjects, and refuses to release while the file starts with a hand-written `## Unreleased` section. The subject is the changelog entry, so write it the way a user of the project should read it.
