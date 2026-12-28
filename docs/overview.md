# Docs Overview

Use [`README.md`](../README.md) to get started and [`AGENTS.md`](../AGENTS.md)
for repository layout, shell configuration, and contributor instructions.
Open work is tracked in the `ac` Cadet project.

## What's here

| Doc | Purpose |
|-----|---------|
| [`global-agent-configuration.md`](global-agent-configuration.md) | How Loadout assembles global instructions and renders them for each harness. |
| [`models.md`](models.md) | Which model and provider each agent, shortcut and headless caller uses, and which account pays for it. |
| [`nono-grants.md`](nono-grants.md) | Sandbox profiles, measured grants, and diagnostics for denied operations. |
| [`project-kits.md`](project-kits.md) | How to select and compose kits and choose linked or vendored sources. |
| [`review-grading.md`](review-grading.md) | The shared review rubric and how the review skills apply it. |
| [`security-model.md`](security-model.md) | What the sandbox guards against and what it does not, git and `gh` authentication, why `git push` behaves differently in sandboxed, raw, and interactive contexts, and the known gaps. |
| [`skill-best-practices.md`](skill-best-practices.md) | Reference extract of Anthropic's skill-building guide — planning, structure, testing, distribution. A static external reference, not code-derived. |
| [`skills-and-integration.md`](skills-and-integration.md) | How to add skills, configure permissions and MCP servers, and render harness configuration. |
| [Extraction model benchmark](tests/extraction-models/README.md) | Procedure and dated results for comparing extraction models. |

The [skill catalog](../loadout/skills/README.md) lists arguments and examples.

> Note: `docs/tmp/` is gitignored scratch space and is not part of the repo.
