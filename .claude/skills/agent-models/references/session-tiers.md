# Session tiers

`claude <tier>`, `codex <tier>`, and `pix <tier>` accept `low`, `mid`, `high`,
`xhigh`, or `max` as the first argument. The tier selects both model and effort
for that invocation. `mid` is the tier name; `medium` is an effort value.
This selection is part of every normal agent-models refresh, sharing its proposal,
approval, application and verification steps.

## Scope and targets

The single source of model/effort pairs is `.airc.d/07-model-tiers.zsh`:

| Table | Consumers | Native arguments |
|---|---|---|
| `anthropic` | `claude` | `--model <id> --effort <effort>` |
| `openai` | `codex`, `pix` | Codex: `--model <id> -c 'model_reasoning_effort="<effort>"'`; pix: `--provider openai --model <id>:<effort>` |

Only Anthropic and OpenAI are eligible here. This scope does not update plain `pi`, `picc`, OpenCode, advisor profiles,
extraction models, or global model defaults. Preserve no-tier invocation behavior,
authentication, sandbox routing and iTerm tracking. Codex and pix share a table;
report that shared binding when only one is named in a refresh request.

## Rank and select

Run the requested lab's ranking, or both for a full session refresh:

```sh
python3 .claude/skills/agent-models/scripts/rank_models.py --ladder anthropic
python3 .claude/skills/agent-models/scripts/rank_models.py --ladder openai
```

For the current picks' own numbers, and a new release beside them, run
`rank_models.py --compare "<model>"` (see SKILL.md): a pick whose release AA has
since deprecated is missing from the `--ladder` tables.

`--json` includes the scores, costs, frontier and marginal cost per index point.
`--no-cache` refreshes the source pages. These modes do not query OpenRouter or
apply the OpenRouter token-price cap or alternative-lab preference.

Treat each model/effort pair as a separate candidate. Compare Intelligence Index
against **cost per Intelligence Index task**, including reasoning costs. Token
prices alone do not decide these tiers. Read the frontier and cost cliffs within
each lab, and preserve the user's capability bands when choosing among alternatives.
Use the cheaper per-task candidate within a band unless the user asks to trade up.
Keep intelligence and cost increasing across the ladder; flag dominated selections.
When the user explicitly picks one anyway, retain it and record the exception.

`max` is the deliberate highest-capability option even beyond a cost cliff. Show
its premium rather than silently lowering it. For the other tiers, prefer points
before cliffs; repeating a model at different efforts is fine. AA's task cost is
a benchmark comparison, not a forecast of subscription usage or this user's bill.

Verify native model IDs and supported effort levels in the installed CLIs/catalogs
and current official documentation. AA release slugs are not necessarily native IDs
(`gpt-6-1-sol` versus `gpt-6.1-sol`), and OpenRouter IDs are not native Anthropic IDs.
Pi's `--offline --list-models` checks its catalog without refreshing it. Do not read
auth files or print credentials. An unavailable model or unsupported effort is a
blocker for that pick, not permission to silently substitute another effort.

Present the five picks per lab with score, task cost, effort, runners-up and cliffs.
If the user already specified the picks or authorized choosing the cheaper named
alternatives, apply within that authorization. Otherwise obtain approval of the
concrete table before changing the presets.

## Apply and verify

Update the relevant table in `.airc.d/07-model-tiers.zsh` and the current selection
below. Update README's shortcut table if mappings change. Sub-agent tiers are independent
user-selected bindings in `loadout/instructions/{openai,claude,antigravity}-subagent-models.md`.
Preserve them on session-tier refreshes. An explicit sub-agent tier change updates the relevant
instruction fragment and runs `loadout sync --global`. The wrappers only translate the pair into
native flags.

Run the Python formatter on edited Python files, then:

```sh
for file in .airc.d/{07-model-tiers,claude,codex,pi}.zsh; do zsh -n "$file" || exit; done
timeout 60 python3 -m unittest discover -s tests -p 'test_model_tiers.py'
timeout 60 python3 -m unittest discover -s .claude/skills/agent-models/scripts -p 'test_rank_models.py'
```

The shell tests stub launchers, so they check argument forwarding without starting
paid model sessions. If changing supported model/effort behavior, also verify the
native CLI's capabilities; do not claim a stub test proves server acceptance.

These sources are read directly through `.airc` and the project skill symlink;
no loadout sync is needed. Reload with `source ~/.airc` in the user's shell.

## Current selection — Anthropic 2026-12-22, OpenAI 2026-12-12

Measured from the [AA leaderboard](https://artificialanalysis.ai/leaderboards/models)
and [model details](https://artificialanalysis.ai/models) RSC records on those dates.
The script's `fetch()` caches those pages under `$TMPDIR/agent-models/`.

| Lab | Tier | Native model | Effort | Intelligence | USD/task |
|---|---|---|---|---:|---:|
| Anthropic | low | claude-sonnet-5-6 | low | 45.9 | 0.556 |
| Anthropic | mid | claude-sonnet-5-6 | medium | 49.1 | 0.741 |
| Anthropic | high | claude-opus-5-6 | low | 58.7 | 1.443 |
| Anthropic | xhigh | claude-opus-5-6 | high | 61.2 | 2.198 |
| Anthropic | max | claude-opus-5-6 | max | 64.8 | 11.558 |
| OpenAI | low | gpt-6.2-sol | low | 40.55 | 0.184 |
| OpenAI | mid | gpt-6.2-sol | medium | 52.43 | 0.406 |
| OpenAI | high | gpt-6.2-sol | max | 57.26 | 1.014 |
| OpenAI | xhigh | gpt-6.3-astra | high | 61.05 | 1.951 |
| OpenAI | max | gpt-6.3-astra | max | 64.03 | 6.131 |

On 2026-12-22 every Anthropic tier moved to Sonnet 5.6 or Opus 5.6, which dominate
the previous Haiku 5.5, Sonnet 5.5 and Fable 5.2 picks. Mid is Sonnet medium rather
than Sonnet high (54.2, $1.425), which costs $0.019 less than Opus low for 4.5 fewer
points. Opus max costs $8.08 more than Opus xhigh (62.0, $3.477) for 2.8 points, an
intentional premium.

AA scores shifted between the two dates: on 2026-12-22 GPT-6.2 Sol max measured 53.8
at $1.142 and GPT-6.3 Astra max 61.5 at $8.065. The OpenAI rows and the notes below
are from 2026-12-12 or earlier, so do not compare them with the Anthropic rows.

OpenAI low and mid are the cheapest Sol efforts in their bands: Sol low (40.59,
$0.184) is 2.4 points above Terra medium for $0.015 more; Sol medium (52.68,
$0.406) is 7.4 above Terra xhigh at nearly the same cost. High and xhigh are the
user's choices (2026-11-20): high is Sol max rather than Sol xhigh (55.7, $0.648),
1.6 points for $0.366 more, past the flagged cliff. xhigh is the user-requested
Astra tier; Astra high was chosen because Astra medium (57.0, $1.618) is dominated
by Sol max. Astra high costs $1.06 more than Sol max for 2.8 points. On 2026-11-26
the user moved max from Astra max to Astra xhigh (61.8, $2.521, measured that day):
Astra max (62.2, $3.998) bought 0.4 points for $1.48 more, $3.46 per point. These are
intentional premiums, not value-tier recommendations.

On 2026-12-12 both Astra tiers moved from GPT-6.2 Astra to GPT-6.3 Astra,
measured that day; AA deprecated 6.2 Astra when 6.3 shipped. 6.3 high
(61.05, $1.951) beats 6.2 high (60.0, $2.07) on both axes. The user moved max
to 6.3 max (64.03, $6.131) over 6.3 xhigh (62.17, $2.737): 1.86 points for $3.39
more, $1.82 per point, against 0.4 points at $3.46 per point on 6.2. 6.3 Astra
needed Codex 0.177.3; 0.174 rejected it on the ChatGPT login.
