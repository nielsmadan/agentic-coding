## OpenAI Sub-agent Models

These are the sub-agent tiers for Codex and Pi on its `openai` or `openai-codex` provider.

| Tier | Model ID | Reasoning effort |
|---|---|---|
| `low` | `gpt-6.2-sol` | `low` |
| `mid` | `gpt-6.2-sol` | `max` |
| `high` | `gpt-6.3-astra` | `medium` |

In Codex, pass both `model` and `reasoning_effort` on every `spawn_agent` call using the table. In Pi, pass the active OpenAI provider's fully qualified `provider/model:effort` in the subagent `model` field. On other Pi providers, follow the shared tier guidance using the active provider's available models.
