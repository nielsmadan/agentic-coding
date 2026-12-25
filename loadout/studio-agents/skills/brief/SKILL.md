---
name: brief
description: Prepare and supervise spore work for a fleet project. Use when a lead or steward needs to split work, write a spore brief, follow a running spore, or accept a spore's result.
---

# Brief

## Instructions

1. Establish the outcome. Split the work into independently verifiable tasks, each sized for one spore. Queue dependent work until its prerequisites are ready.
2. Go through the `placement` skill for each task before you write its brief. Its answers go under "Where the change belongs".
   Write one brief per task using the form below. Leave the implementation design to the spore. Say in which repository and part the change belongs, and which of our tools the spore may extend to get there. Choose its tier from `spores/profiles.toml` and name the flow. Use `chipshot` for a bounded change and `longshot` for a multi-hour build.
   Give the spore a readable path or attachment for the evidence it needs. For a private Callboard
   message, relay the needed passage you can share in the brief or a direct message to the spore.
   Keep the original message ID so you can verify the findings against the source.
3. Use the project's dispatch instructions when dispatch is enabled. The spore posts its plan on Callboard and starts building without waiting. Read the plan while it works, answer its questions, and write to it only when the plan misses the outcome. Start the next spore as soon as this one is ready.
   Run `slimemold spore start --wait <receipt>` as a direct tool call and wait for its result.
   As soon as it says `ready`, DM the worker that startup is done and that it should send its plan and
   start building in the same turn. An Antigravity worker always waits for that message, and a Claude
   worker sometimes does. A minute later, check in `slimemold sessions` that it is working. (A stopgap
   until Slime Mold sends this message itself, FLEET-405.)
   An Antigravity worker cannot claim its PR or finish by itself, so say in its brief that it
   opens the PR, tells you, ends its turn, and merges only when you say so.
   Retry with the same receipt after an interruption or service error. If the start policy
   blocks the launch, retry with that receipt once the reported condition clears. An admitted
   start keeps its original five-minute deadline.
4. Before signing off on the result, ask for the summary the spore will submit at finish. Verify
   its reported harness, provider, exact model ID and reasoning effort against its native session
   metadata. Match the record to the native session ID confirmed at startup. If evidence is
   missing or a value differs, ask for the relevant metadata or a corrected summary.
5. Require evidence for every done criterion. For a change, read the QA scenarios, results, and
   gaps, the review findings and their resolution, and the task PRs. Verify that each PR's
   `Reviewed` section names a review by an agent that did not write it. The spore merges without
   waiting for you, except on Antigravity (below) and for the code `APPROVAL.md` gives to a
   steward or lead. Once all task PRs have merged, record acceptance with `slimemold spore accept`
   and `--merged` for each PR. For a diagnosis, check the requested findings against their sources, command output, or
   saved artifacts before recording acceptance.
   For Antigravity, you run these yourself, as direct tool calls while the worker is idle.
   `spore start` prints the attempt. Before the merge: `slimemold spore claim --attempt <attempt>`,
   repeated until its state is `claimed`; a merged PR can no longer be claimed, and the attempt can
   then only be dropped. After `spore accept`: `slimemold spore finish --attempt <attempt>`,
   repeated until `finished`, then `slimemold spore close <finish receipt>`. If a claim or finish
   says `failed`, fix the cause and add `--retry <challenge>` with the challenge it printed.

## Brief form

```markdown
## Outcome

## Why

## Where the change belongs, and which tools may be extended

## Constraints the repo does not tell you

## Done

- In your final summary, report the harness, provider, exact model ID and reasoning effort from
  your native session metadata.

## Out of scope

## Tier and flow
```

## Examples

For a CSV import bug, ask for a row-specific error when an uploaded file has an invalid date. The support team needs the row number to help users correct their files. Use redacted fixtures because customer files contain personal data. Require CLI output for an invalid row and a passing import of a valid file. Leave export behaviour out of scope. Pick the lowest suitable tier in `spores/profiles.toml` and use `chipshot`.

## Troubleshooting

- If a plan exceeds the brief, tell the spore at once what to leave out; it goes on with the rest.
- If a required result lacks evidence, keep the task open and ask for the specific check or artifact that would establish it.
