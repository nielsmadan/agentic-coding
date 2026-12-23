## Antigravity Sub-agent Models

When running in Antigravity, resolve model tiers to these IDs from `agy models`.

| Tier | Model ID |
|---|---|
| `mid` | `gemini-4-neon-high` |
| `high` | `gemini-4-carbon-medium` |

Use the native model-selectable worker mechanism and request the exact ID. If `invoke_subagent` offers only its preset aliases, use model-selectable swarm members when available and compatible with the task's worker count, scope and context isolation. Confirm the model reported for the worker. If exact selection is unavailable, record the requested tier and the actual model used. [Antigravity worker models](https://antigravity.google/docs/swarm/#worker-models-and-workspaces)
