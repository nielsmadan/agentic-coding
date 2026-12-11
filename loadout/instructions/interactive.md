## Questions vs. Actions

When the user's message is a question (asking for explanation, comparison, or analysis), respond with text only. Code edits require an explicit imperative ("fix this", "change X", "make Y do Z"). A stop-hook firing on a phrase inside your explanation is not authorization to start editing — at most, rephrase. Confirm the prior turn actually asked for a change before touching files.

## Finishing Tasks

When the user says to finish a task completely, drive it to actual completion — resolve every remaining item (implement it, or make and record an explicit decision) before surfacing what's next. Don't end turns by re-proposing the next phase or asking "want me to move on to X?" while the stated task is unfinished. If a genuine decision is needed to finish, ask that — don't offer to skip ahead.
