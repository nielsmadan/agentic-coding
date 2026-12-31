# Models and providers

Which model each entry point runs, and which account pays for it. The files named
in the last column are the sources of truth; this page is a map of them. The
`agent-models` skill refreshes the OpenRouter ladders, the session tiers and the
extraction pair (see `.claude/skills/agent-models/references/`).

## Billing accounts

| Account | Credential | Pays for |
|---|---|---|
| Claude Max subscription | Claude Code login | `claude`, its tiers, `advisor-claude`, `advisor-claude-light`, `cmdgen-claude` |
| Claude API credit from the Max plan | `ANTHROPIC_COUNT_TOKENS_KEY`, mapped to `ANTHROPIC_API_KEY` inside pi only | `picc` |
| ChatGPT subscription | Codex login, pi's `openai` login | `codex`, its tiers, `pix`, `advisor-codex`, `advisor-codex-light`, `cmdgen-codex` |
| Google AI Ultra subscription | Pi's `google-ai-ultra` login | `pig`, its tiers, Pi's Gemini models under `/model`, `agy`, `advisor-antigravity` |
| OpenRouter balance | `OPENROUTER_API_KEY` | pi's OpenRouter extras, OpenCode, hosted public extraction in `jina-fetch` and `distill`, Pi workbench session naming and message summaries, Callboard message screening, extraction benchmarks |
| OpenCode Go subscription | `OPENCODE_API_KEY` | `ocs`, `advisor-opencode`, `cmdgen-opencode` |
| Factory | `FACTORY_API_KEY` | `droid`, `advisor-droid` |
| Cursor subscription | Cursor login | `cursor-agent` / `agent` |
| Vercel Token Pass ($150/month, featured open-weight models only) | `AI_GATEWAY_API_KEY` (Token Pass–restricted) | plain `pi`, pi's Token Pass model picker entries, `advisor-pi` |

## Interactive sessions

| Entry point | Provider | Model (effort) | Source |
|---|---|---|---|
| `claude` | Anthropic subscription | `opus` (Opus 5.6 high, Fable xhigh) | `loadout/settings/claude-model.json` |
| `claude <tier>` | Anthropic subscription | low/mid Sonnet 5.6 (low/medium), high/xhigh/max Opus 5.6 (low/high/max) | `.airc.d/07-model-tiers.zsh` |
| `codex` | ChatGPT subscription | GPT-6.2 Sol (max) | `loadout/defaults/codex.json` |
| `codex <tier>`, `pix <tier>` | ChatGPT subscription | low/mid/high GPT-6.2 Sol (low/medium/max), xhigh/max GPT-6.3 Astra (high/max) | `.airc.d/07-model-tiers.zsh` |
| Codex and Pi (OpenAI) sub-agents | ChatGPT subscription | low = GPT-6.2 Sol (low), mid = GPT-6.2 Sol (max), high = GPT-6.3 Astra (medium) | `loadout/instructions/openai-subagent-models.md` |
| Claude Code sub-agents | Anthropic subscription | low = Haiku, mid = Sonnet, high = Opus | `loadout/instructions/claude-subagent-models.md` |
| Antigravity sub-agents | Google AI Ultra subscription | mid = Gemini 4 Neon (high), high = Gemini 4 Carbon (medium) | `loadout/instructions/antigravity-subagent-models.md` |
| `pix` | ChatGPT subscription | GPT-6.2 Sol (max) | `.airc.d/pi.zsh` |
| `pig` | Google AI Ultra subscription | Gemini 4 Neon (medium) | `.airc.d/pi.zsh`, `.airc.d/07-model-tiers.zsh` |
| `pig <tier>` | Google AI Ultra subscription | Flash-Lite, Hydrogen, Neon, or Carbon by tier | `.airc.d/07-model-tiers.zsh` |
| `pi` | Token Pass | DeepSeek V4.1 Flash (max) | `loadout/settings/pi-model.json` |
| `pi` `/model` | Token Pass | DeepSeek V4.1 Flash, Kimi K3.1 Pro | `loadout/settings/pi.json` `enabledModels` |
| `pi` `/model` | OpenRouter | Tencent Hy4 Flash, Muse Ember, GPT-6.2 Sol | `loadout/settings/pi.json` `enabledModels` |
| `pi` `/model` | ChatGPT subscription | GPT-6.3 Astra, GPT-6 Luna, GPT-5.6 Terra, GPT-6.2 Sol | `loadout/settings/pi.json` `enabledModels` |
| `pi` `/model` | Google AI Ultra subscription | Gemini 4 Carbon, Gemini 4 Neon, Gemini 4 Hydrogen, Gemini 3.5 Flash-Lite | `loadout/settings/pi.json` `enabledModels` |
| `picc` | Anthropic API credit | Sonnet 5.6 (high) | `.airc.d/pi.zsh` |
| `pi10` | the GX10, through the llm router (`LLM_ROUTER_KEY`) | Qwen3.8-Flash-Next, never hosted | `.airc.d/pi.zsh`, `loadout/module-config/pi/models.json` |
| `opencode`, `oc` | OpenRouter | Muse Ember; GPT-6.2 Sol selectable | `loadout/settings/opencode.json` |
| `ocs` | OpenCode Go | MiniMax-M4 | `.airc.d/opencode.zsh` |
| `droid` | Factory | Gemini 4 Neon, with Opus 5.6 and GPT-6.2 Sol as favourites | `loadout/settings/droid.json` |

The fleet Pi profile renders the whole `models.json` from the fleet repository's
`loadout/studio-agents/module-config/pi/models.json`. When the shared
`loadout/module-config/pi/models.json` changes here, update the corresponding
fleet entries and compare the shared providers in a fleet render with the
candidate ac source. The fleet parity test in `tests/test_profiles.py` reads
deployed ac. For a paired Studio rollout, install ac, run that test, then
install fleet.

## Headless calls

| Caller | Provider | Model (effort) | Source |
|---|---|---|---|
| `advisor-claude` (`/second-opinion`) | Anthropic subscription | Claude Code default (`opus`, high) | `pratfall/config.toml` |
| `advisor-claude-light` (light tier) | Anthropic subscription | `sonnet` (medium) | `pratfall/config.toml` |
| `advisor-codex` | ChatGPT subscription | Codex default (GPT-6.2 Sol, max) | `pratfall/config.toml` |
| `advisor-codex-light` (light tier) | ChatGPT subscription | Codex default (GPT-6.2 Sol, high) | `pratfall/config.toml` |
| `advisor-antigravity` | Google AI Ultra subscription | Gemini 4 Neon (high) | `pratfall/config.toml` |
| `advisor-pi` (both tiers) | Token Pass | DeepSeek V4.1 Flash 1214 (max) | `pratfall/config.toml` |
| `advisor-opencode` | OpenCode Go | Tencent Hy4 (high) | `pratfall/config.toml` |
| `advisor-droid` | Factory (Droid Core) | Kimi K3.1 Pro (max) | `pratfall/config.toml` |
| `ccli` | Anthropic subscription | `haiku` | `pratfall/config.toml` |
| `cxcli` | ChatGPT subscription | GPT-5.6 Luna (low) | `pratfall/config.toml` |
| `occli` | OpenCode Go | Tencent Hy4 Flash | `pratfall/config.toml` |
| `jina-fetch`, `distill` | the GX10's LiteLLM router, then OpenRouter | Qwen3.8-Flash-Next on the GX10 (`LLM_ROUTER_URL`, `LLM_ROUTER_KEY`) for public pages up to 85K chars and for all private input; otherwise DeepSeek V4.1 Flash 1017, fallback Gemini 3.1 Flash Lite. `distill` input is private unless `--public` | `bin/extraction.py` |
| workbench session and message summaries, pi | OpenRouter | same pair as extraction | `mods/workbench/pi/checklist.ts`, `mods/workbench/pi/peer.ts` |
| Callboard message screening | OpenRouter | `typesafe/jev-1.14` | `~/.config/callboard/config.toml` |
| workbench checklist classifier, Claude Code | the session's own account | a fork of the session; `haiku` (low) for transcript-log classification | `mods/workbench/hooks/checklist.tsx` |
