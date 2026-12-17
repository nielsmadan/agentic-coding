---
name: green
description: Diagnose a red default branch or failing dependency update in a repository named in a spore brief. Use when the lead asks to get CI green, repair a Dependabot PR, or find why a dependency bump fails.
---

# Green

## Instructions

1. Get current facts for the repository and the branch or PR named in the brief. Use `gh pr view` or `gh pr checks` for a PR, `gh run list --commit SHA` for the relevant head, and `gh run view RUN --log-failed` for failed jobs. Record the head, run URL, failing step, and first relevant error. If a PR is red, also check its base so you can identify a failure it inherits.
2. Reproduce the failing check in your worktree with the project's documented command and a deadline. Use the exact versions in the update. For a grouped update, isolate the package that triggers the failure. If the check depends on the runner or infrastructure, cite the run evidence and say which part you could verify locally.
3. Address the cause within the brief's scope. Fix a shared failure against the default branch when the brief covers it. For a failure introduced by the bump, confirm the compatible versions and make the smallest fix that passes. Report an upstream regression or infrastructure blocker to the lead with the failing version or run and the evidence needed to decide what to do.
4. Run the failing check again, then the project's required checks. Follow its review and PR rules. Report the cause, check results, and what still needs to happen for CI to pass. When the result is a diagnosis, return the requested evidence and the next action it supports.

## Examples

A dependency PR fails in the same step as the default branch with the same compiler error. Reproduce on the default branch in your worktree, fix the shared cause, and report which PR inherits it. Check the dependency separately if it still fails after the base fix.

## Troubleshooting

- If a run's logs are unavailable, record the run URL and check whether the job ever started. Report the missing evidence to the lead.
- If the same commit passed on a later run, compare the affected step and environment before calling the failure intermittent.
