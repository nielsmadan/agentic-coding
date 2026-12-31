# Write targets

OpenRouter coding and extraction write targets. Session shortcuts for Claude,
Codex and pix have a separate [target and selection workflow](session-tiers.md).
All OpenRouter coding targets must move together or the harnesses drift apart.

Ranking uses OpenRouter ids (`vendor/model`), and `rank_models.py` prints the
exact id — never hand-guess one. **OpenCode, the OpenCode prat profiles
(`advisor-opencode`, `cmdgen-opencode`) bill through the OpenCode
Go subscription instead** whenever Go carries the model: write those as
`opencode-go/<go id>`. Pi's default model and `advisor-pi` bill through Vercel
Token Pass (`vercel-ai-gateway/<id>`) and are user-selected, not tier bindings.
Go ids are bare (`kimi-k3`, `mimo-v2.6-pro`); `opencode models` lists them once
`OPENCODE_API_KEY` is set. A model Go lacks (GPT-6 Sol) stays on OpenRouter, and
so does any Go model sold as "Contributor", which trains on prompts. `deepseek/deepseek-v4-pro` is the **0423** build;
`deepseek/deepseek-v4-pro-0813` is the newer one. Names collide; ids do not.

## Default tier bindings

Proposed on each run, confirmed by the user before anything is written.

**The default binds to the cheapest tier that can carry everyday work.** Which
tier that is comes out of the ranking, not out of this table — the run decides it
and says so. An unattended default is what quietly drains the OpenRouter balance,
so it has to be the cheapest option that can actually do the job.

**"Cheapest" is not always the low tier.** `$/task` is a benchmark blend; a very
cheap model can win low on terseness while costing *more per input token* than the
tier above it. When low is also a real capability drop, mid is the correct default
and low keeps only the terse one-shot slot (`occli`). Whichever tier wins,
everything above it must be reached deliberately: pi's `/model` picker and `ocs`.

**This cycle (2026-12-12):** low = Tencent Hy4 Flash (24.3, $0.056/task,
$0.07/M in; `opencode-go/hy4-flash` for `occli`), mid = Muse Ember (max),
high-main = GPT-6.2 Sol, high-fallback = MiniMax-M4 (max, 46.7, $1.737/task,
$0.80/M in, `opencode-go/minimax-m4`) — and **mid holds the default**. Hy4 Flash
beats GPT-6 Luna at high on both axes. AA dropped Muse Ember from its leaderboard
once Muse Ember 1.1 shipped (free API, rounded: 36, $0.18/task); it stays because
GPT-6.1 Terra medium, the nearest frontier point, costs 10× per input token, and
Ember 1.1 (40.8, $0.077/task) is sold only as a free SKU on OpenRouter and Go.
MiniMax-M4 beats Kimi K3.1 Pro (46.6, $3.681/task, $2.00/M in) on both axes.

**User-selected advisors:** Pi uses DeepSeek V4.1 Flash 1214 through Token Pass
(`vercel-ai-gateway/deepseek/deepseek-v4.1-flash-1214`) at `max`; OpenCode uses Tencent Hy4
(`opencode-go/hy4`) at `high`, a lab no other advisor covers. Both override
their tier bindings.

**User-selected Pi default:** `pi.json` defaults to DeepSeek V4.1 Flash on Token
Pass, with Kimi K3.1 Pro as the Token Pass alternative. Token Pass covers only its
featured models (Kimi K3, Kimi K3.1 Pro, GLM 5.3, GLM 5.3 Flash, DeepSeek V4.1
Flash), so the OpenRouter tiers stay in `enabledModels` as extras.

| # | File | Key | Binding |
|---|------|-----|------|
| 1 | `loadout/settings/pi.json` | `enabledModels` `openrouter/*` entries | low, mid, high-main |
| 2 | `loadout/settings/opencode.json` | `model` | **default** |
| 2 | `loadout/settings/opencode.json` | `provider.openrouter.models` | all four |
| 3 | `.airc.d/opencode.zsh` | `ocs` alias | high-fallback |
| 4 | `pratfall/config.toml` | `cmdgen-opencode` → `model` | low |
| 5 | `pratfall/config.toml` | `advisor-pi` → `model`, `effort` | DeepSeek V4.1 Flash 1214 on Token Pass, `max` (user override) |
| 5 | `pratfall/config.toml` | `advisor-opencode` → `model`, `effort` | Tencent Hy4 on OpenCode Go, `high` (user override) |

Subagents without a tier request take the **default**. Tiered skills resolve the requested tier
through the active harness's sub-agent model guidance and available models. Preserve user-selected
sub-agent bindings on OpenRouter coding refreshes.

### Not targets

- `loadout/settings/claude.json` — its `model` / `effortLevel` drive real
  Anthropic models on the subscription. The trio is OpenRouter-only.
### Extraction targets

`bin/extraction.py` owns `DEFAULT_MODEL` and `FALLBACK_MODEL`, as exact OpenRouter
IDs without an extra provider prefix. Both `bin/jina-fetch` and `bin/distill`
import this module. `jina-fetch --model` and `JINA_FETCH_MODEL`, and `distill
--model`, remain per-run overrides. No loadout sync is needed for these constants.

`mods/workbench/pi/checklist.ts` pins the same pair in `MODELS`, as `['openrouter', '<id>']`
tuples in the same order, for the pi workbench checklist classifier. Its test
`mods/workbench/tests/pi-checklist.test.ts` names the default id in the missing-credentials
notice. A `./sync.sh` copies the change to pi.

Use `benchmark/bench-models.py --small` and the procedure in
`docs/tests/extraction-models/README.md`. Update that document's current selection and link
the supporting run after the user approves the extraction picks. Do not select
these models from the coding Intelligence Index.

The light-tier advisors are pinned to `sonnet`, effort `medium` (`advisor-claude-light`)
and Codex's default model at effort `high` (`advisor-codex-light`). The Droid advisor is
separately pinned to `kimi-k3.1-pro`, effort `max`, and the Antigravity advisor to
`gemini-4-neon`, effort `high`, in `pratfall/config.toml`; the public second-opinion
override repeats all of these bindings, and also pins the full Claude (`opus`, `high`) and
Codex (`max`) settings that the local profiles inherit. Its Pi command uses
`opencode-go/deepseek-v4.1-flash`, since OpenCode Go does not carry the 1214 build.
Preserve them unless the user explicitly requests a different advisor model.

---

## 1. `loadout/settings/pi.json`

This is the loadout **base document** — an input, never generated. The generated
file is `~/.pi/agent/settings.json`, composed from this base plus the `plugins`
slice (which supplies `packages`).

```json
"defaultProvider": "vercel-ai-gateway",
"defaultModel": "deepseek/deepseek-v4.1-flash",
"defaultThinkingLevel": "max",
"enabledModels": [
  "openai/gpt-6.3-astra",
  "openai/gpt-6-luna",
  "openai/gpt-5.6-terra",
  "openai/gpt-6.2-sol",
  "openrouter/<low id>",
  "openrouter/<mid id>",
  "openrouter/<high-main id>",
  "vercel-ai-gateway/deepseek/deepseek-v4.1-flash",
  "vercel-ai-gateway/moonshotai/kimi-k3.1-pro"
]
```

- Only the `openrouter/*` entries are tier targets; they carry the `openrouter/` prefix.
- Leave `defaultProvider`, `defaultModel`, `defaultThinkingLevel`, the bare `openai/*`
  entries (Pi's ChatGPT subscription login) and the `vercel-ai-gateway/*` entries
  (Token Pass) alone — none of them is part of the trio.
- **Run `loadout sync --global` after editing** or the change never reaches Pi.
- Pi writes `/model` and `/settings` picks into the *generated* file, where the
  next sync discards them. A pick worth keeping has to be copied into this base.
- Pi caches its resolved model list in `~/.pi/agent/mcp-cache.json`-style state
  and its catalog in `~/.pi/agent/models-store.json`. A model too new for the
  catalog still works but warns `Model "…" not found for provider "openrouter".
  Using custom model id.` Run `pi update` to refresh the catalog; never hand-edit
  `models-store.json`.

## 2. `loadout/settings/opencode.json`

This is the loadout **base document** — an input, never generated. The generated
file is `~/.config/opencode/opencode.json`.

```json
"model": "openrouter/<low id>",
"provider": { "openrouter": { "models": {
  "<low id>": {}, "<mid id>": {},
  "<high-main id>": {}, "<high-fallback id>": {}
} } }
```

- `model` takes the `openrouter/` prefix; the `models` map keys do not.
- **Run `loadout sync --global` after editing** or the change never reaches
  OpenCode. Use `claude-raw`/an unsandboxed shell — sync writes outside `~/wrksp`.
- `mcp/sync.py` co-owns the destination's `mcp` key. Run `mcp/sync.py` before
  `loadout` if both need syncing; loadout preserves `mcp` but only reads what is
  currently on disk.
- Per-model reasoning effort: the schema exposes a free-form `options` object per
  model (provider passthrough, so `{"reasoning": {"effort": "high"}}` is the
  shape OpenRouter takes) and a `variants` key. Neither is verified here — leave
  the maps as `{}` unless you have tested the behaviour, and say so rather than
  claiming effort is configured.

## 3. `.airc.d/opencode.zsh` — the `ocs` alias

```zsh
alias ocs='OPENCODE_CONFIG_CONTENT='\''{"model":"opencode-go/<high-fallback go id>"}'\'' opencode'
```

`ocs` exists to reach *past* the configured default, so it has to stay strictly
above whichever tier holds it. It tracks high-fallback however the default moves,
which is why it is pinned to a named tier rather than to "one above the default".

## 4. `pratfall/config.toml` — the `cmdgen-opencode` profile

One-shot shell-command generation, behind the `occli` alias in
`.airc.d/llmcli.zsh`:

```toml
[profiles.cmdgen-opencode]
model = "opencode-go/<low go id>"
```

Cheap and latency-sensitive — this slot wants the low tier regardless of what
the interactive defaults do.

Its two siblings are **not** targets. `cmdgen-claude` pins `haiku` on the
subscription, and `cmdgen-codex` pins a Codex-ladder model; neither is
OpenRouter, which is all this ranking covers. `cmdgen-codex` additionally cannot
take a `-mini`: Codex on a ChatGPT account rejects those with a 400.

## 5. `pratfall/config.toml` — the `advisor-pi` and `advisor-opencode` profiles

The `/second-opinion` advisors. Default bindings follow high-main for Pi and
high-fallback for OpenCode. Preserve the user-selected advisor overrides above
when proposing tier updates; include both advisor models and reasoning levels in
the proposal for approval.

Pi takes prat's normalized `effort`, which renders as `--thinking`. OpenCode
carries its effort on the model id as `#<variant>` instead, because prat renders
`effort` as `--variant`, which OpenCode 2 rejects. Verify the selected OpenCode
model exposes a `max` variant with `opencode models openrouter --verbose`. These settings apply to
every consultation, including `--quick`.

`loadout/skills/second-opinion/SKILL.md` no longer names a model — it invokes
these profiles — so it needs no edit and no `loadout sync`. The file is
symlinked to `~/.config/pratfall/config.toml`, so a change takes effect at once.

`publish/overrides/second-opinion/SKILL.md` is the public variant and **is** a
target: it calls the CLIs directly and carries its own copies of both model ids
and reasoning flags. Update it in the same pass, or the published skill drifts.

## After writing

1. `loadout sync --global` — required for targets 1, 2 and 5. Needs an
   unsandboxed shell (`claude-raw`), since it writes outside `~/wrksp`.
2. `source ~/.airc` — reloads `ocs` (target 3) in the current shell. Idempotent.
3. `loadout check --global` — must be clean.
