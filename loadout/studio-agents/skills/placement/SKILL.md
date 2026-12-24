---
name: placement
description: Six questions on what goes where. Use before writing a worker brief, before suggesting anything to the operator, and in the one review of a change, whenever something is to be built, installed, configured or moved.
---

# What goes where

Answer all six for the thing itself, not for the text about it, and know for each what you looked at. An answer you cannot support means: look first, then go on.

1. **Does something we have already do this?** Run the tool's `--help` and read its commands. Its description is not enough.
2. **Would every user of the tool need it, or is it one setup's choice?** A choice goes into that setup's configuration, not into the tool. Is it needed only once? Then say it in a message or a task, not in a standing instruction.
3. **Who owns this kind of change?** Check it against the list under Projects in the root `AGENTS.md`, above all: GitHub settings and access belong to infra; installed software to `rc`; the operator's own agent setup to agentic-coding; the fleet's rules and roles to the fleet repository. That something is already in a place does not show that it belongs there: if it does not, say so before adding to it.
4. **Who else does it affect?** The operator's MacBook, his own sessions, anything published. If it goes into an open source repository: does it make sense to a stranger who uses only that tool, with nothing about our fleet, this machine or its people in the code, docs, tests or pull request? If it is, or serves, a feature of one of our open source tools: does it work for a user who has none of our own setup, only the tool and what its README says it needs?
5. **Did I look at it myself,** or am I repeating somebody's report? Open the file, run the command, read his words in the task.
6. **Does it solve the whole problem in his words?** If not, say what is left out. A step he has to do by hand is something left out, unless it is on the critical list in `APPROVAL.md`.

If an answer moves the work, change the brief or the suggestion before you go on, and ask whoever the Projects list names. In a review, report it as a finding.

Where the answers go: into the brief under "Where the change belongs", into part 3 of a proposal, or into the review as findings. Any other suggestion shows only what the answers changed. If all six are fine, one line is enough: "What goes where: checked, <repository> is right because …".
