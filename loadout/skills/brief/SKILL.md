---
name: brief
description: Prepare and supervise spore work for a fleet project. Use when a lead or steward needs to split work, write a spore brief, give a plan the go-ahead, or accept a spore's result.
---

# Brief

## Instructions

1. Establish the outcome. For a large change, take decisions that need the operator through the fleet's proposal process. Split the work into independently verifiable tasks, each sized for one spore. Queue dependent work until its prerequisites are ready.
2. Write one brief per task using the form below. Leave the implementation design to the spore. Choose its tier from `spores/profiles.toml` and name the flow. Use `chipshot` for a bounded change and `longshot` for a multi-hour build.
   Give the spore a readable path or attachment for the evidence it needs. For a private Callboard
   message, relay the needed passage you can share in the brief or a direct message to the spore.
   Keep the original message ID so you can verify the findings against the source.
3. Use the project's dispatch instructions when dispatch is enabled. Start one spore, answer its questions over Callboard, and check its plan and readiness against the brief. Give an explicit go-ahead on the plan through Callboard before starting the next spore.
   Run `slimemold spore start --wait <receipt>` as a direct tool call and wait for its result.
   For Antigravity, DM the worker as soon as the command confirms readiness and ask it to send its plan.
   Retry with the same receipt after an interruption or service error. If the start policy
   blocks the launch, retry with that receipt once the reported condition clears. An admitted
   start keeps its original five-minute deadline.
4. Before signing off on the result, ask for the summary the spore will submit at finish. Verify
   its reported harness, provider, exact model ID and reasoning effort against its native session
   metadata. Match the record to the native session ID confirmed at startup. If evidence is
   missing or a value differs, ask for the relevant metadata or a corrected summary.
5. Require evidence for every done criterion. For a change, read the QA scenarios, results, and
   gaps, the review findings and their resolution, and the task PRs. Verify that each PR's
   `Reviewed` section covers its current head and sign off on that head before merge. Once all
   task PRs have merged, record acceptance with `slimemold spore accept` and `--merged` for each
   PR. For a diagnosis, check the requested findings against their sources, command output, or
   saved artifacts before recording acceptance.

## Brief form

```markdown
## Outcome

## Why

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

- If a plan exceeds the brief, explain the mismatch to the spore and review the revised plan before giving the go-ahead.
- If a required result lacks evidence, keep the task open and ask for the specific check or artifact that would establish it.
