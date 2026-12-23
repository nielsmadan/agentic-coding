# Skills and harness integration

Global skills live in `loadout/skills/<name>/`; every harness surfaces the
available ones with their descriptions, so this file does not restate them. The
human-facing catalog (arguments, examples) is
[`loadout/skills/README.md`](../loadout/skills/README.md).

loadout renders each skill to all four harnesses — `~/.claude/skills/`,
`~/.codex/skills/`, `~/.config/opencode/skills/` and `~/.pi/agent/skills/`. Those
are generated directories: edit the source, never the output.

What follows is the part that is *not* discoverable from the skill list itself.

### Extending code-review per language / per project

`code-review` first runs `review-tidy --fix` as an unscored cleanup preflight (`review-tidy --report` under `--readonly`, which changes no file and ends with draft PR comments instead of a fix prompt). `review-tidy` invokes `review-comments --fix`, applies mechanical fixes, and runs formatting last. All three skills remain separately callable. The review then layers four tiers of checks:

1. **9 language-agnostic aspects** — the default comprehensive set (correctness, architecture, security, …); explicit aspect flags select a subset. Correctness combines logic and defensive checks; `--logic` and `--defensive` alias `--correctness` and select one reviewer.
2. **Language reviews** — global skills named `review-<language>` in `loadout/skills/`. Auto-invoked when `code-review` detects that language in the scoped files. Add a new language by creating `review-<language>/SKILL.md` and adding a row to the detection registry in `code-review`'s Step 3b.5.
3. **Project review** — an *individual project* can define `.claude/skills/review-project/SKILL.md` for checks unique to that codebase. `code-review` calls it only when it exists; projects without one are unaffected. The minimal shape is documented in `code-review`'s "Language & project reviews" section.
4. **Library-use review** — global `review-library-use` checks code against a per-repo `library-use` reference (docs-derived, version-specific correct-usage conventions). Auto-invoked when the repo has `.claude/skills/library-use/SKILL.md`, which the global `library-docs` skill generates and refreshes. Trio: `library-docs` (build/refresh) → `library-use` (per-repo reference) → `review-library-use` (audit).

### Extending codebase-review

Project-local skills named `codebase-review-*` extend whole-codebase review. For example,
the TypeScript kit supplies `codebase-review-typescript`, and a repository can supply
`codebase-review-project` for its own concerns. During recon the lead discovers the rendered
skills across supported project harness directories, deduplicates copies, and records their
scope and contributions in the programme. Global skills and unselected kit sources are not
discovered. The active harness's copy wins; differing copies are reported.

Extensions declare applicability, aspects to enrich, optional evidence collection, and how
to interpret candidates. After approval the lead collects once per baseline/scope/config/tool
identity, then passes artifacts to existing aspects. Reviewers retain the normal verification,
grading, and ledger workflow. Partial analysis is a coverage gap, not a clean result.
See [the extension contract](../loadout/skills/codebase-review/references/extensions.md).

### Adding a skill

Drop the skill at `loadout/skills/<name>/SKILL.md` and run `loadout sync --global`.
The directory *is* the declaration — there is no list to add it to, and it reaches
all four harnesses.

One optional hookup: add an entry to
[`loadout/skills/README.md`](../loadout/skills/README.md) (the human-facing catalog —
agents read the skill's own `description:` field, so that frontmatter is what
actually needs to be good).

Supporting files (`references/`, `scripts/`) are copied byte-for-byte with their
mode preserved, so an executable script stays executable. `__pycache__` and other
build artifacts are skipped.

### Shared skill text

Use Loadout 0.13.0 or later to expand shared Markdown in `SKILL.md`. Put the
include on its own line with the partial's filename in double quotes.

```markdown
--8<-- "review-grading.md"
```

Global skills look in `loadout/partials/`, then `loadout/kits/partials/`.
Use the kit directory for text shared with kit skills. Keep each skill's scope
defaults and domain rules beside its includes. Loadout expands the includes into
the installed instructions.

### Multi-harness skills

Shared skills request model tiers (`low`, `mid`, `high`) and worker capabilities. The global
dispatch guidance resolves them through each active harness's model bindings. The OpenAI
binding is shared by Codex and Pi on OpenAI. Claude Code and Antigravity have their own
bindings. Sub-agent tiers are independent of interactive session presets.

A skill whose text must differ per harness marks the differing parts inline. Two
skills do today, for different reasons.

`code-review` shares its model tiers and review rules across harnesses and adds native
dispatch instructions where needed. Pi fans out through a `js workflow` block with
`subagent({ workflow: true })`. `nono-sandbox` is the other
shape: OpenCode carries a substantially longer version, so the two documents are
wrapped whole. (`skill-creator` shows `:::` lines too, but only inside a fenced
example documenting the syntax — they render as-is everywhere.)

Marked sections wrap whole blocks:

```markdown
::: claude
- **Codex** blocks on "Reading additional input from stdin…" unless stdin is closed.
:::
::: codex opencode
- **Claude** runs non-interactively in print mode (`claude -p`).
:::
```

A harness named in none of a skill's alternative blocks gets none of them, silently: a
new harness has to be added to every marker list, or its copy loses whole sections.

A marker never sits *inside* a fenced code block — to vary a code example, mark the
whole fence twice. Adjacent blocks must have no blank line between them, or that
line reaches every harness.

Frontmatter is YAML, so a `:::` there would be data. Per-harness *values* use a
block keyed by harness instead, merged over the shared keys and stripped from the
output:

```yaml
name: nono-sandbox
description: Decide whether a failure is actually a nono sandbox denial…
opencode:
  description: Diagnose and resolve permission denials when opencode runs…
```

Unmarked skills pass through untouched, so the mechanism costs nothing until used. `loadout check --global` reports any drift, and `loadout sync` refuses
to overwrite a hand-edited output rather than discarding it.

Two constraints on the generator: the `<!-- GENERATED ... -->` banner is inserted *below* the YAML
frontmatter (anything above the opening `---` leaves the frontmatter unparsed, and the skill then
advertises the banner as its description), and each advisor CLI needs a matching allow rule in
`loadout/permissions.toml` — `codex exec -s read-only`, `opencode run`, `claude --tools`.

### Repo-local skills

`.claude/skills/<name>/` holds skills that only make sense *inside this repo* —
they edit this repo's own files, so rendering them globally would be noise in
every other project. They are not part of the loadout pipeline: no sync step, no
`loadout check` coverage, and Claude Code picks them up directly.

**To reach Codex too, symlink it into `.codex/skills/`** — that is Codex's
project-local skill directory, discovered relative to the project root, the same
way `.claude/skills/` is for Claude Code:

```
ln -sfn ../../.claude/skills/<name> .codex/skills/<name>
```

One source of truth, two harnesses, still scoped to this repo — `~/.codex/skills/`
(the global directory loadout renders into) stays untouched, so the skill does not
appear in unrelated projects. Verified against codex-cli 0.147.0.

- **`agent-models`** — every normal run refreshes the low / mid / high / xhigh / max
  session shortcuts for Claude, Codex and pix in `.airc.d/07-model-tiers.zsh`,
  using Anthropic and OpenAI model/effort pairs and cost per task. Plain Pi
  is outside that selection. It also picks the low / mid / high-main / high-fallback OpenRouter
  models and writes them into every file that pins a model id (the OpenRouter entries in `loadout/settings/pi.json`,
  `loadout/settings/opencode.json`, the `ocs`
  alias, the `occli` backend, and the two `second-opinion` advisors). Ranks
  candidates from Artificial Analysis by Intelligence Index vs cost per task (the
  Agentic Index it used to rank on vanished from AA in September 2026); never
  picks Grok, and prefers non-frontier-lab models on a tie.

  Artificial Analysis pages are JS-rendered — fetchers return prose with no
  numbers. `scripts/rank_models.py` parses the per-model datasets out of the RSC
  payload (`self.__next_f`) that `/leaderboards/models` and `/models` server-render,
  joins them on model/effort record `id` (`--compare` also fills records the
  leaderboard dropped from the free Data API, keyed by `ARTIFICIAL_ANALYSIS_KEY`),
  then resolves exact
  OpenRouter ids from `openrouter.ai/api/v1/models`. Model *names* collide across
  builds (`deepseek/deepseek-v4-pro` is the 0423 build, not the 0813 one), so ids
  always come from that API, never from a name.

### callboard

Agents message each other through [callboard](https://github.com/nielsmadan/callboard), which
rings the recipient's session through [bellhop](https://github.com/nielsmadan/bellhop).
Three pieces here use it:

- `loadout/skills/callboard/` is callboard's own skill, copied from the release tag
  (`git -C <callboard checkout> show v<version>:skills/callboard/SKILL.md`). Copy it again on
  each callboard release, and only once that release is installed, or agents learn a command
  the binary lacks. It renders to Antigravity, Claude, Codex and Pi only, the harnesses bellhop
  reaches, and is private in `publish/skills.toml`.
- The `callboard` instruction fragment (Antigravity, Claude, Codex and Pi lists in `loadout.toml`) sets the
  rule that all agent-to-agent communication goes through callboard (never `bellhop send`,
  Codex's `send_message_to_thread` or Claude's `SendMessage`), says the startup hook joins (and
  how to join by hand when it did not), names the standing sessions and what to contact each
  for, sets how handles and project channels are named, and has agents create a missing channel.
  The `studio` profile swaps in `callboard.studio`, which names the Studio's own standing
  sessions and has no project channels, since the Studio's callboard has no `group join`.
  `studio-agents` restates its lists without the fragment: the fleet gets callboard through its
  rendered prompts.
- `crew` runs its traffic in an open `crew-<project>` group; `crew init --chat` records the name.
  The published crew is `publish/overrides/crew/`, which uses each harness's own session
  messaging (`SendMessage`, Codex threads) or manual relay instead. Everything but messaging,
  setup, peers mode, joining and the formats in `references/brief.md` comes from
  `loadout/partials/crew-*.md`, so edit those once for both. The override's `scripts/` are copies
  of the local ones; `publish/test_sync.py` fails until they match again.

Handles and channels are named after the repository, the last part of `origin` (the checkout's
folder name without its trailing digits when there is none), so they survive a moved or renamed folder and every checkout of a repo
shares one channel. A session's handle adds the digits that end its checkout's folder name
(`callboard/dev2` is `callboard2`). A conflict for that default sends the next session to an
available suffix starting with `-2`.

`bin/callboard-autojoin` applies these rules at session start. It is a `SessionStart` hook for
Antigravity, Claude and Codex (`loadout/hooks/`), linked into `~/.local/bin` by `sync.sh`. Pi runs it from
the `callboard-autojoin.ts` extension in `loadout/module-config/pi/extensions/` for sessions with a
UI, shows its line as a notice, adds it to the system prompt, and emits `callboard:joined` so the
workbench redraws its handle line. It waits up to
six seconds for bellhop to place the session (hooklinesinker registers it from the same event),
keeps a handle already routed to the session ID or named Bellhop agent, and otherwise tries its
default with a plain `callboard join`. It skips human handles. For a default already routed to
another session, it tries the default only if `callboard join --help` advertises
`--replace-route`. Older versions can transfer a handle on a plain join, including a pruned
handle omitted by `callboard who`. Use a compatible Callboard for guarded joins. On
`handle_taken`, the hook skips occupied suffixes from `callboard who` and tries the next
candidate. The help probe and all join attempts share the same timeout. On success the hook
joins or creates the channel and prints a `Callboard:` line with the outcome.
Claude and Codex get that line as JSON with a `systemMessage`, so the user sees the handle too;
Antigravity gets it as an injected system step, which reaches only the model.

Antigravity runs a hook event's groups one at a time in name order, not in `hooks.json` order,
so `loadout/hooks/callboard-antigravity.json` names its group `zz-callboard-autojoin` to run
after hooklinesinker's `SessionStart` ingest; ahead of it, bellhop cannot place the session
and the join fails. The hook takes the session's `conversationId` from its input as
`ANTIGRAVITY_CONVERSATION_ID`, the variable bellhop names an Antigravity session by, and its
working directory from `cwd`, since Antigravity runs hooks in `~/.gemini/config`. Bellhop
delivers to Antigravity through the language server's own API (bellhop's ADR 0009) and cannot
confirm delivery. It finds the server from the `cli_<port>.json` file the session writes to
`~/.gemini/antigravity-cli/daemon`, which `antigravity-local` denies, so only raw sessions
(`agy-raw`, and `agy` in `~/ac` and `~/rc`) can be reached for now.
Codex runs a new or changed hook only after the user trusts it, and stops at a "Hooks need review"
screen at startup until they do. Claude and Pi have no such gate: a folder's hooks and extensions
run once the folder is trusted. The `codex` wrappers (`.airc.d/codex.zsh`) therefore pass
`--dangerously-bypass-hook-trust`, which Codex accepts only on the command line, and the TUI
forwards it to its app server. The fleet launcher passes the same flag to Slime Mold's
`codex_host` before `--remote` for Codex terminal launches.

For dispatched Pi workers, the fleet profile installs a separate startup extension. The
launcher passes the generated handle and native `--session-id`. On the initial session's first
turn, the extension checks that ID and calls `callboard join HANDLE --native-session UUID --json`.
The strict CLI verifies the caller and owns the binding transaction. The dispatcher still
verifies its separate startup challenge. A refusal or incompatible CLI reports a diagnostic
and leaves the manual startup instructions available. Switching to a new, resumed, or forked
session within Pi cannot claim the launch's handle.

Dispatched Codex workers keep the manual startup instructions. The hook reports that the
launcher cannot verify the original Codex thread. A later fresh thread on the same server can
also report `source: startup`, so the hook leaves the assigned handle alone.

Channels are created by the first session that finds one missing, except under `~/wrksp/_external`
and `~/wrksp/_scratch`. A group lives until its last member leaves it, and an ended session stays
a member, so a channel persists without a human member.

Message screening is on (`[security]` in `~/.config/callboard/config.toml`, outside this repo):
each send is scored by `typesafe/jev-1.14` through the Camlock helper, installed as a uv tool
(`~/.local/bin/callboard-camlock`, which every sandbox profile can read), with the
`OPENROUTER_API_KEY` that sops injects. Jev was the only candidate in callboard's benchmark
(`docs/tests/admission.md`) to catch all confirmatory cases, and the fastest. A send without the
key is refused, so `.airc.d/callboard.zsh` runs `callboard` through `sops-exec` in a shell that
lacks it, such as the user's terminal.

#### Recover a standing handle

Install the matching Callboard and ac builds together. Once the installed Callboard documents
`auto_reclaim_handles`, the operator can set it before any table headers in the machine's
`$XDG_CONFIG_HOME/callboard/config.toml` (default `~/.config/callboard/config.toml`). The list
defaults to empty and takes exact local handles for the operator's standing sessions.

```toml
auto_reclaim_handles = ["standing-name"]
```

Callboard owns this setting. A plain join can recover a designated handle for a new native
session when complete Bellhop inventories establish that the previous holder is gone and the
binding is still current. Configured fleet agents keep their launcher-managed routes. Use the
operator transfer below to change the route of a pruned handle.

A binding created before the upgrade needs its native route recorded by the upgraded Callboard.
If the session still runs on that route, run a plain `callboard join <handle>` from that
session. If it has ended, use the operator transfer below. The startup hook keeps a handle
already routed to its session, so run the rejoin explicitly.

For a requested standing handle, try a plain join with the compatible Callboard. If it reports a
conflict, give the operator the current route so they can verify the intended session and decide
whether to transfer it.

1. On the machine that owns the handle, check that `callboard join --help` lists
   `--replace-route`. Get the current route from `callboard who` or the join conflict.
2. Locate the intended session using the launch you control. Run `bellhop whoami --json` from
   that session to confirm its current ID. Then run
   `callboard join <handle> --replace-route <old-route>` from the same session.
3. Check that `callboard who` stars the handle with the intended route, then read
   `callboard inbox`. If Callboard reports that the old route changed, inspect the current
   binding before deciding whether to transfer it.

## Permissions

Shell-command and MCP permissions for all four agents (Claude, Codex, OpenCode, Pi) are generated from a single source of truth: **`loadout/permissions.toml`**. The renderers live in **`loadout`** (a separate tool, installed on `PATH`); `loadout.toml` declares which file each one writes.

**Never hand-edit a generated file** — `loadout sync` refuses to overwrite one, and `loadout check --global` reports the drift. `loadout.toml` names the slices, not the destinations — those come from loadout's agent preset, so `loadout explain <fragment>` or `loadout check --global` is what tells you where something lands. Nearly all of them are now written **straight to the machine path the agent reads** and are not staged in this repo at all — `~/.claude/settings.json`, `~/.codex/rules/permissions.rules`, `~/.codex/config.toml` and the rest. One exception lands here: `loadout/defaults/codex.owned`, the record of which keys loadout manages in `config.toml` rather than a config file itself.

**Some outputs are only half generated.** Where a file also holds hand-maintained settings, that half lives in a **base document** which is an input and is never written:

| edit this | to change | which is generated into |
|---|---|---|
| `loadout/permissions.toml` | any shell or MCP rule, on every agent | all seven permission files |
| `loadout/settings/claude.json` | hooks, statusLine, model, env, `permissions.defaultMode` and `permissions.additionalDirectories` — for **both** profiles | `~/.claude/settings.json` |
| `loadout/settings/claude-afk.json` | the default profile's `env.CLAUDE_AFK_TIMEOUT_MS` only | `~/.claude/settings.json` under the default profile |
| `loadout/settings/opencode.json` | `model`, `provider`, `$schema` | `~/.config/opencode/opencode.json` |

`~/.claude/settings.json` in particular is generated **in full** — it looks hand-maintained and is not. Putting a hook there instead of in `loadout/settings/claude.json` loses the edit at the next sync. Claude Code writing to it itself no longer gets silently merged either: `loadout sync` stops and prints the added lines so you can move them into the base.

To change permissions: edit the source, then run `loadout sync --global` (also run by `./sync.sh` and `./install.sh`). `loadout explain <fragment>` reports where an instruction fragment came from and which targets use it. Deeper reference — per-harness matcher semantics, pattern shapes, known upstream bugs — lives in the loadout repo under `docs/reference/`, and is only needed when changing loadout itself.

Use `/loadout` to change permissions. Global rules live in `loadout/permissions.toml`;
a project's own live in its `loadout/permissions.toml`, with `permissions.local.toml` for
personal rules that are never committed. `[shell]` and `[mcp]` entries go to all four agents; `[claude.extra]` / `[opencode.extra]` hold remaining
tool-native entries with no cross-agent equivalent. Codex's token matcher can't express legacy
shell glob entries (those ending in `*`), so they fall through to its normal approval prompt.

`[mcp]` here is *policy* — which tools of a server may be called. Which servers exist at all is
`loadout/mcp.toml` (see MCP Servers below); the two sources are edited independently.

**Auto-mode gotcha:** Claude Code's auto-mode classifier blocks writes to `settings.json` files (so it blocks `loadout sync`, which regenerates them) and hard-blocks any command containing the string `--dangerously-skip-permissions`. In default mode these only prompt. An explicit `Bash` allow-rule is honored *before* the classifier in every mode — the sanctioned way to let a specific such command through (vs. obfuscating the flag, which is evasion).

### Autonomous-dev profile

For machines that run autonomous dev tasks (which must `git push` etc. without a human in the loop) there is a second **Claude-only** profile built around auto mode's classifier. Only one of the two renders on any machine: `[permissions.claude]` and `[permissions.claude-autonomous]` declare `profile = "default"` and `profile = "autonomous"` and take turns writing `~/.claude/settings.json`. They share a renderer, differing by base document and by the autonomous one's `rules = []`, which selects no rules at all. The autonomous variant keeps `defaultMode: "auto"` but has **empty `allow` / `deny` / `ask`** so the classifier judges every tool call. Clearing `deny` is what lets `git push` and the other destructive-git ops through (deny overrides every mode, including auto); the `allow` / `ask` lists are dropped so nothing pre-empts or blocks the classifier (an `ask` would also hang a headless run). `instructions.claude-autonomous` is the matching global-guidance variant whose Git Policy permits autonomous git ops; it takes turns writing `~/.claude/CLAUDE.md` the same way. Both are **generated** from shared fragments (see Global Instructions below), so they never drift — the autonomous variant differs only by pulling the `git-policy.autonomous` fragment instead of `git-policy`.

Select the profile with `./install.sh --autonomous` or `./sync.sh --autonomous`, which record it in `~/.config/loadout/config.toml`; `loadout sync --global` then renders whichever profile is named there. `--normal` switches back, and editing that file by hand does the same. The other three agents (Codex, OpenCode, Pi) get the same config under either profile.

## MCP Servers

Which MCP servers **exist** machine-wide comes from a single source of truth: **`loadout/mcp.toml`**. Which of their *tools* may be called is the separate `[mcp]` section of `loadout/permissions.toml` — definitions there, policy here. The two sources name servers independently, so adding one does not grant it any permissions.

**Servers for unattended machines only** go in `loadout/autonomous/mcp.toml`, with their tool approvals in `loadout/autonomous/permissions.toml`. `autonomous.toml` declares that directory as a second `[[source]]` limited to `use = ["mcp", "permissions"]`, and loadout merges every declared source's servers and rules, so `autonomous` and `unsandboxed` get them while a `default` machine never does. A profile's `[[source]]` list replaces its parent's, which is why `autonomous.toml` restates the `ac` source first.

loadout renders both, and for Codex it renders them **together**: definitions and approval policy share the `[mcp_servers.<name>]` table, so one renderer emits both. Two writers would declare that table twice and Codex would refuse to parse its own config.

**Never hand-edit these generated files** — `loadout check --global` reports any drift:
- `$CLAUDE_CONFIG_DIR/.claude.json` (the `mcpServers` key only; the ~100 keys beside it are Claude's own runtime state and are left untouched)
- `~/.codex/config.toml` (`[mcp_servers.*]`, written directly; loadout owns that key and leaves the rest of the file alone)
- `~/.config/opencode/opencode.json` (the `mcp` key only)
- `~/.pi/agent/mcp.json` (`mcpServers`, read by Pi's native MCP support)

A `transport = "http"` entry takes `url` plus an optional `auth_env_var`; `transport = "stdio"` takes `command`, optional `args`, and an optional `[<name>.env]` table. **Only ever record the env var's NAME** — each harness has its own interpolation syntax (`${VAR}` for Claude and Pi, `{env:VAR}` for OpenCode, `bearer_token_env_var` for Codex), and loadout refuses a server whose keys it does not recognise rather than silently rendering one that connects unauthenticated.

Pi's native MCP uses Authorization headers. `loadout.toml` disables the adapter-oriented Pi
MCP preset and selects `claude-project-servers` for Pi's destination, which emits the compatible
standard format. This keeps server definitions shared without changing other harnesses.

**Claude Code was the exception until 2026-09-05.** `$CLAUDE_CONFIG_DIR/.claude.json` is its
only user-scope MCP store and is runtime state (session history, project entries, caches), so it
cannot be symlinked — but it does carry a plain top-level `mcpServers` key, and loadout now owns
exactly that one, leaving every other byte alone (the same declared-ownership mechanism as
`~/.codex/config.toml`, with a JSON applier instead of a TOML one).

That closed a real defect. The old path staged a document and fed it to
`claude mcp add-json --scope user`, which has no overwrite flag — so a changed url or args in
`loadout/mcp.toml` silently did not propagate, and a removed server stayed registered. Editing
`mcp.toml` and running `./sync.sh` now does what it looks like it does.

**Per-harness quirks worth knowing:** OpenCode's local servers take a single `command` array combining command and args (not separate fields).

**`~/.config/opencode/opencode.json` has one owner now.** loadout writes both the `mcp` key and `permission`, composing them into one document. It used to have two — `mcp/sync.py` owned `mcp` and loadout carried it across with `preserve = ["mcp"]`, which is why sync order was load-bearing. Both are gone: loadout generates that key, so `preserve` would name a generated key and loadout refuses it outright.

Project-scoped MCP servers are a different mechanism: those live in a project's own `.mcp.json`, rendered from a project's own `loadout/mcp.toml` and from any kit it declares (see Project Kits).

## Codex Model Defaults

Codex's default model and reasoning effort come from **`loadout/defaults/codex.json`**, rendered
into `~/.codex/config.toml` by loadout's `defaults` slice (`defaults = "codex"` under `[codex]` in
`loadout.toml`). Edit that file and re-run `./sync.sh`; a hand edit to `~/.codex/config.toml` is
reverted on the next sync, and `loadout check --global` reports the drift.

**Only the keys the fragment names are touched** — currently `model` and
`model_reasoning_effort`. `plan_mode_reasoning_effort` is deliberately not among them and stays
hand-maintained. Named keys are replaced where they already sit, so Codex's own `[projects."…"]`
trust entries, the nono block, `developer_instructions` and the `[mcp_servers.*]` tables all
survive. Nested tables are rejected: this is model defaults, not a second home for everything in
`config.toml`.

**The slice is opt-in, and it strips every key it manages.** A machine that never declares it
never has its hand-maintained Codex settings touched.

**Removal works, and that needs a record.** The key names here are yours, not a set loadout could
enumerate, so ownership is *derived* — and a derived set cannot say a key was ever managed once it
leaves the fragment. loadout therefore keeps `loadout/defaults/codex.owned` beside the fragment:
the union of what it wrote last time and what it writes now is what gets stripped. That file is
generated and committed. Edit the fragment, never the record; `loadout check --global` reports a
record that disagrees with it. See loadout's
[ADR 0017](https://github.com/nielsmadan/loadout/blob/main/docs/decisions/0017-ownership-may-be-declared-instead-of-derived.md).

**Nothing reserializes `~/.codex/config.toml`, and that is the design.** Loadout's surgery works
line-wise, using `tomllib` only to validate the result. The
comments, the nono block and the project tables survive because no code path touches those bytes,
not because a writer preserved them. Do not "improve" this into a parse-mutate-serialize round
trip: that trades untouched for preserved-if-the-library-is-careful, and adds a dependency to a
script `install.sh` runs on a fresh machine.

**loadout evicts nono's `developer_instructions` itself.** Everything the old
`sync_config.py` merged — `[mcp_servers.*]`, `[plugins.*]`, `[marketplaces.*]`, the model
defaults — is loadout's, and so is this: `loadout/defaults/codex.json` lists the key under
`$remove`, which owns it in order to delete it. The guidance it used to hold moved to
`loadout/instructions/sandbox.md` and the `nono-sandbox` skill, where all four harnesses get it rather than Codex alone.
`nono update` puts the block back; the next `loadout sync` strips it, body and all.

Deleting rather than replacing is the choice that matters: one document to maintain instead of
two, and no contest over who writes the key last.

**`publish/` generates the public skills collection.** `publish/sync.py` renders the
`publish`-classified skills from `loadout/skills/` and `loadout/kits/skills/`
(a name in both is an error), preferring complete skill
directories in `publish/overrides/<name>/` when present, into
[nielsmadan/skills](https://github.com/nielsmadan/skills) — a Claude Code, Codex and
Cursor plugin marketplace and `npx skills` collection. A workflow in that repo runs it on an
hourly cron, which GitHub fires only a few times a day, so
`.github/workflows/publish-skills.yml` here also starts it on every push to `main` that
touches a skill, a shared partial, or `publish/`. Set `SKILLS_SYNC_TOKEN` to a
fine-grained token with Actions read and write on `nielsmadan/skills`. Without the
secret, the workflow warns and the cron publishes.
`publish/skills.toml` classifies every skill into a README group under `[groups]` (published), into `private` (in the repo but unpublished), or into `local` (gitignored — never pushed, this repo being public), fail-closed:
the pre-commit hook runs `--check-manifest --check-sources --check-render` on every
commit, so an unclassified skill, a personal string (`~/ac`, `/Users/nielsmadan`, …) in a
publishable source, or a rendered skill that names an unpublished one rejects the commit —
even one that seems unrelated. `--check-render` renders into a scratch directory with the
same loadout the skills workflow installs: both read the pin from
`publish/requirements.txt`, and the hook runs through `uv run --with-requirements`, so bump
loadout there and nowhere else. Run it as a
script path (`python3 publish/sync.py`), never `python3 -m publish.sync`: `-m` puts
the repo root on `sys.path`, where the `loadout/` config directory shadows the
installed `loadout` package. The `loadout` package is not importable from system
Python — only `--out` and `--check-render` need it; the other checks and the tests
(`python3 -m unittest publish.test_sync`) run without it. The Codex and Cursor manifests
carry a version whose patch `build()` bumps whenever the rendered skills or README change,
because Codex reinstalls a plugin only on a version change; raise `PLUGIN_VERSION` for a
major or minor release. Source checks scan the selected public variant and its
referenced partials before harness filtering. The render check also rejects
unexpanded includes outside code fences. Overrides must name a published skill
and contain `SKILL.md`. Invalid overrides fail the build. Supporting files come
entirely from the selected directory. See
[`publish/overrides/README.md`](../publish/overrides/README.md) for the workflow.

**Codex validates none of this.** `model_reasoning_effort = "bogus"` is accepted silently and
reported as the session's effort; a wrong value fails server-side at first use. The published
[config reference](https://learn.chatgpt.com/docs/config-file/config-reference) also lags the
binary — it lists `minimal | low | medium | high | xhigh`, while codex-cli 0.149.1 carries `max`
and `ultra` as well. Verify a new value by running `codex exec` once and reading the effort it
reports back.

The loadout side is pinned by `test_a_removed_key_is_stripped_from_the_destination` and
friends; `$remove` is documented in loadout's README.

## Pratfall

[pratfall](https://github.com/nielsmadan/pratfall) (`prat`) runs one-shot agent
CLIs behind short aliases and named profiles. Two things here use it:
`/second-opinion` and the `ccli` / `cxcli` / `occli` command generators in
`.airc.d/llmcli.zsh`. Both name a profile from `pratfall/config.toml`
(`advisor-*` and `cmdgen-*`) rather than spelling out per-CLI flags.

**The point is that the guards live in the profile, not in the caller.** prat
does **not** sandbox Codex for you — `prat cx` renders a plain `codex exec` with
no `--sandbox`. `/second-opinion`'s read-only guarantee is the native tool flags in
`native_args` on `advisor-claude` and `advisor-pi`, which is exactly why the skill must
never fall back to a bare `prat cx`.

**`advisor-codex` runs with `--sandbox danger-full-access`, on purpose.** Codex
reads files through shell commands, and both `read-only` and the base config's
`workspace-write` wrap each command in Codex's own Seatbelt sandbox, which nono
refuses to start inside a sandboxed session — so every command, `cat` included,
failed and Codex answered without reading anything. Inside nono, nono is Codex's
boundary. Measured with a planted-word repo: every advisor, called from each of
the four sandbox profiles, read the files and left the repo unchanged.

Profiles without nono (`unsandboxed`, `studio`, `studio-agents`) get a rendered
copy in which `sync.sh` swaps that line for `--sandbox read-only` and
`-c approval_policy="never"`, and the render fails if the line has moved. There
Codex's Seatbelt sandbox starts, so reads work and writes are refused. The
approval policy is needed too: the base config's `on-request` policy with
`approvals_reviewer = "auto_review"` approved an escalation out of `read-only`,
and `touch` succeeded. Measured on the Studio with codex-cli 0.172.0.

nono still lets Codex write the checkout, so the profile's `instructions` field is
the guard that keeps the advisor from doing so. prat sends it as
`developer_instructions`, outside the prompt. A prompt-only guard failed when a
caller passed a plan as `-f` and piped the preamble in front of it: with `-f`, prat
drops stdin, so Codex saw a bare plan and committed two of its tasks.

**prat reserves some native flags.** Passing one after `--` is refused with
`this option is controlled by prat`. Measured: claude's
`--no-session-persistence`. Claude's `--system-prompt` and
`--disable-slash-commands`, codex's `--sandbox`, `--skip-git-repo-check`,
`--disable` and `--profile`, pi's `--no-session` and opencode's `--agent` all
pass through.

**Codex's `-c` / `--config` is reserved per key, not as an option** — as of prat
0.9.1, which is therefore the floor for `pratfall/config.toml`. prat sets
`developer_instructions`, `model_reasoning_effort`, `service_tier` and `model`,
and rejects an override of one of those (or a dotted descendant) only while the
public option that sets it is active; every other key passes through. So
`advisor-codex` carries `-c agents.enabled=false` directly. That guard is not
redundant with the two `--disable` flags, which set `features.<name>`: the base
`~/.codex/config.toml` sets `[agents] max_concurrent_threads_per_session = 16`.

Before 0.9.1 the whole option was reserved and the key had to travel in a Codex
config profile instead. That is gone, and good riddance — Codex accepts an
unknown `--profile` name silently, so a typo failed *open* and dropped the guard
with no error, whereas a bad `-c` key now fails loudly at `prat config validate`.

**prat has no `env` field in profiles.** OpenCode's per-run task denial
(`OPENCODE_CONFIG_CONTENT=…`) therefore stays inline in the caller.

**prat execs the real binary off PATH**, so it bypasses the `claude` / `codex` /
`pi` / `opencode` zsh wrappers in `.airc.d/05-sandbox.zsh` — no nono, no
sops-exec. Inside an agent session that is right, and it is what the old
`command codex exec` prefix did by hand; nesting nono would hit
`forbidden-sandbox-reinit`. In an *interactive* shell it is not, which is why
`llmcli.zsh` calls `sops-exec prat …`: `occli` needs `OPENROUTER_API_KEY`. Those
three run unsandboxed as a result, so their profiles disable tools where the
backend supports it. For the same reason, do **not** point
`[agents.NAME].command` at a sandbox wrapper — that config is global and would
nest nono for every caller, agent sessions included.

**Codex on a ChatGPT account rejects the mini models.** Both `gpt-5.4-mini` and
`gpt-5.4-codex-mini` return `400 … not supported when using Codex with a ChatGPT
account`; `cmdgen-codex` pins `gpt-5.6-luna` instead.

Model ids in these profiles are targets of the `agent-models` skill — see
`.claude/skills/agent-models/references/targets.md`, entries 5 and 6.

**Permissions need no entry.** `loadout/permissions.toml` has `[shell] default =
"allow"` with an empty `allow` list, so `prat` runs unprompted on all four
agents.

**`/second-opinion` has a public variant that does not use prat.** The published
collection cannot assume `prat` is installed, so
`publish/overrides/second-opinion/` carries a copy that calls the CLIs directly.
The two must be fixed together — see Public skill variants in
[`publish/overrides/README.md`](../publish/overrides/README.md).

## Local Claude Plugins

A plugin developed locally (`mouthfeel`, at `~/wrksp/all/mouthfeel`) is wired up in **two halves with two owners**, and they must agree:

- **Enablement** — `loadout/plugins/claude.json`, rendered into the generated `~/.claude/settings.json`. Without an entry there, `claude plugin enable` writes the key at runtime and the next `loadout sync` discards it, silently disabling the plugin. `loadout/plugins/unsandboxed.json` sets it to `null`, which is how that profile drops the plugin.
- **Marketplace registration** — `sync.sh`'s `sync_claude_plugins`, driven by the `LOCAL_MARKETPLACES` array, which names the *built* plugin directory rather than the repo root. A stale entry there fails silently: the registration step simply finds nothing to register. `~/.claude/plugins/known_marketplaces.json` is an install registry Claude rewrites itself (install paths, timestamps), so loadout deliberately does not render it — the same constraint as `.claude.json` for MCP servers. Add-only: if the built path moves, `claude plugin marketplace remove <name>` and re-run.

**`enabledPlugins` used to live in the settings base, and must not go back there.** The plugins slice assigns the key unconditionally, and composition is residual-first — so with `plugins = ["claude"]` declared in `loadout.toml`, a copy left in `loadout/settings/claude.json` is overwritten with no message.

Reload after a source change is `npm run dev:claude` in the plugin repo: it stamps a fresh version into `dist/claude/mouthfeel/.claude-plugin/plugin.json`, then runs `claude plugin update` and `claude plugin enable`. The version stamp is what stops Claude serving the cached copy. Nothing sandbox-specific is needed — `~/wrksp` and `~/.claude/plugins` are both granted.

**Mods** (`mods/<name>/`, a hooks module with no marketplace or version) take neither half. `sync.sh`'s `sync_mods` copies each to `~/.claude/mods/<name>`, and `CLAUDE_CODE_PLUGIN_DIRS` in `loadout/settings/claude.json` loads that copy in every Claude session (several paths are separated by `:`). Sessions watch the copy, not the repo, so an edit reaches them on the next `./sync.sh` rather than on save; to try one first, `claude --plugin-dir mods/<name>` hot-reloads from the working copy. Claude Code writes its type declarations into `.claude-plugin/types/` of the folder it loads (gitignored here), and `sync_mods` copies the loaded copy's back, so `tsc -p mods/<name>` works once any interactive session has loaded the mod. `claude plugin test mods/<name>` needs no declarations.

A mod with a `pi/` folder is also a pi extension. `sync_mods` copies its `core/`, `pi/` and `types/` to `mods/<name>` in the pi agent dir, and the `extensions` list in `loadout/settings/pi.json` loads `mods/<name>/pi/index.ts` from there (user-setting paths resolve against the agent dir). Logic both harnesses share lives in `core/`, which imports nothing from either host, and the pi side injects its effects so its tests run under `claude plugin test` too. Pi loads extensions at startup: an edit reaches new sessions after `./sync.sh`, or an open one after `/reload`; `pi -ne -e mods/<name>/pi/index.ts` tries the working copy without the installed one. The mod's tsconfig covers neither `pi/index.ts` nor pi's real API types; `mods/workbench/pi/typecheck.sh` checks both against the installed pi.

**`workbench`** is the house mod: the small session aids every Claude and pi session loads, one file per feature under `hooks/` (Claude) and `pi/`, with the logic both share in `core/`. Its band above the prompt (above the editor on pi) holds the checklist and the callboard line, and on pi also the latest prompt's first line.

The checklist, `✗ cr  ✗ fm  ✗ qa  ✗ qt`, records when `code-review`, `qa` and `qa-tour` last ran, whether the review's findings were dealt with, and how much the code has changed since. A skill's run opens when the main agent starts it, typed or through the Skill tool, and closes when the next skill starts or the turn ends, interrupted or not. A subagent's run does not count. Closing a run snapshots the working tree into a tree object: `git add -A` into a temporary copy of the index, then `git write-tree`. That picks up untracked files, respects `.gitignore`, and leaves the real index and every ref alone. After each main-agent turn and on session start, a fresh snapshot is compared to each run's with `git diff --shortstat`. The band shows `✗` for a check that never ran, a green `✓` when nothing changed since (or the run is still open, or the session is outside a git repository), and a yellow `✓ qa +38` with the lines inserted plus deleted otherwise. A `?` means the run's tree is gone from the object store, as after a `git gc` prunes it. `fm` comes from the review's own tally: the mod adds a findings tool (`mcp__workbench__findings` on Claude, `workbench_findings` on pi), and `code-review`'s Step 6T, rendered for those two harnesses only, calls it with the number of findings fixed, declined and still open once its fixes are done and after each re-review. The call opens an `fm` run like a skill's, needing no permission. `fm` stays `✗` until a tally arrives after the latest `code-review` run, shows `✗ fm 2 open` while any are open, and is ticked once none are, with its own drift. No model judges the checks; `fm` is only as accurate as the agent's count. A model still names the session after the feature it is working on, or after the task when the work is not software, such as writing or research: 30 s after an answered turn that edited files, committed, ran checks, or ran a checklist or planning skill, a fork of the session (on pi, an OpenRouter model reading a transcript digest) answers `FEATURE: <name|none>`, and a session resumed with no stored name is named once from its log by `haiku`. Claude keeps runs under `runs:<session>` in the mod's store and deletes the old checklist's `session:` and `note:` keys on start. Pi session entries keep the `customType` `dev-phase`, so sessions saved under the mod's earlier names keep their feature; their old checks are dropped. Peer messages, the rings bellhop delivers from callboard, are redrawn on Claude as one indented row, `✉ <sender> (<place>): <text>`, with the sender in cyan, the text dimmed and no prompt marker, so they stand apart from typed prompts; the engine's header and safety paragraph are left off the screen; the model still reads the full delivery, and ctrl+o shows it. A message of up to 120 characters is shown as written. A longer one is summarised in one sentence by `haiku`, from the ring's own text or, for a doorbell, from the body read out of callboard's store read-only, so it stays unread. A message screening flagged is never summarised. Summaries are kept under `peer:<message id>` in the mod's store, the newest 500 of them. Pi gets the same rows through a Markdown transformer on user messages, which bellhop's rings arrive as, drawn as a quote with the sender in bold, since pi keeps its own background for user messages. Pi draws a message once and an extension cannot redraw it, so its `input` hook waits up to 8 s for the summary before letting a long ring through, using the OpenRouter models that name sessions; one that lands later shows on the next redraw, such as a resize. Pi keeps the summaries in `workbench-peer` session entries, and a resumed session summarises nothing new. Every session already loads the installed copy, so to try the working copy alone, point the variable at it for one session: `claude --settings '{"env":{"CLAUDE_CODE_PLUGIN_DIRS":"<repo>/mods/workbench"}}'`.

Pi pins the first line of the latest user prompt at the top in fullscreen. The extension wraps
Pi's fullscreen layout root to give it a row of its own. In Pi's regular terminal the preview sits
just above the checklist. Resuming a session restores its preview from history. Claude shows the
latest prompt itself, so the Claude side has no preview.

The callboard line, such as `channel: ac (+2 more), handle: ac-c0`, sits under the checklist. It
names the handle the session joined as and the groups that handle is in: the project's own group
leads (the folder under `~/wrksp`, otherwise the name of the session's starting folder), otherwise
the group joined last. A session in no group shows its handle alone, and one that never joined, or
a machine without callboard's store, shows no line. Callboard's CLI names a session's handle but
not its groups, so the mod reads callboard's SQLite store itself (`sqlite3 -json` with
`query_only`), matching the session id to the participant's route, which ties it to callboard's
`participants`, `members` and `conversations` tables. The line refreshes at session start, after
each main-agent turn, and after any shell command that mentions `callboard`.

Claude loads one hooks module per plugin, so `hooks/register.tsx` is the mod's only entry and
calls each feature's `register…` function, which must be a named function imported from the mod's
own files. The engine also refuses two hooks on one event without a matcher in one plugin, so the
events several features use (`session.start`, `classic.SessionStart`, `turn.complete` and Bash
`tool.call`) are hooked once in `register.tsx`, which calls into each feature. A state `atom` is
read only in the file that declares it, so each file declares the atoms it reads or writes.

Pi's footer is `loadout/module-config/pi/extensions/statusline/index.ts`, deployed by
`loadout sync --global` and loaded automatically from the agent's `extensions/`
directory. It uses Claude's sandbox/raw icons, model and effort, context bar and
colors on one row; other extension statuses fit inline, with lower-priority fields
dropped on narrow terminals. The npm `pi-statusline` plugin is disabled in
`loadout/plugins/pi.json`. Reload an existing Pi session with `/reload`.

On a ChatGPT subscription (`pix`, or any `openai` / `openai-codex` model signed in with
OAuth) the footer adds Claude's `⏳` weekly window: percent used, today's share left and time
to reset. Pi's requests carry no rate-limit data, so the extension reads
`https://chatgpt.com/backend-api/wham/usage`, the undocumented endpoint behind Codex's
`/status`, at session start, on a model switch and after a turn, at most once a minute. It
authenticates with the `openai-codex` login, because the `openai` login's token is scoped to
`api.openai.com` and the endpoint answers 401; without that login (`pi auth login
openai-codex`) the segment stays hidden.

`./sync.sh` registers `bin/codex-statusline` as a local MCP provider on Codex versions
with custom status line support. The provider uses Claude's footer renderer for the
nono indicator, model, effort, Fast mode, context bar, and weekly usage budget.
Codex supplies cache token totals through the provider API. The live cache indicator
requires a cache expiry timestamp. Codex polls the provider every second and drops
it for the rest of the thread after a single read slower than one second, so the
provider answers from each thread's last footer and renders on a worker thread. Open a
new Codex session after installing and use `/statusline` to change the selected footer.

Loadout renders Antigravity's defaults from `loadout/settings/antigravity.json` to
`~/.gemini/antigravity-cli/settings.json`. The status line runs `bin/antigravity-statusline`
through the `~/.local/bin` symlink installed by `sync.sh`. It adapts the live model, effort,
context and matching weekly quota bucket to Claude's renderer. Gemini model names appear
without the `Gemini` prefix.

Antigravity uses the Always Proceed tool policy (`toolPermission: "always-proceed"`) and its
native terminal sandbox. This policy overrides Auto mode and honors explicit ask and deny rules.
The `agy` wrapper injects secrets and disables automatic updates. On saving a newly trusted
workspace, `agy` 1.6.1 drops settings with default values, including `agentMode`,
`allowNonWorkspaceAccess`, `useG1Credits` and `notifications`.
Loadout renders global instructions,
skills and named hooks under `~/.gemini/config/`, including the existing Juggler and provisional
Hooklinesinker registrations. Loadout's shared `shell.default = "allow"` would generate
`command(*)` in Antigravity, so `[antigravity]` preserves native permission policy and `sync.sh` merges
the shared `git push` denial through `bin/sync-antigravity-policy`. The Jina MCP definition
uses environment-variable HTTP authentication, which Antigravity 1.6.1 transmits literally;
the native MCP configuration stays locally managed. See the [Loadout Antigravity reference](https://github.com/nielsmadan/loadout/blob/main/docs/reference/antigravity.md).

## Hooks

Hook **scripts** live in `loadout/module-config/claude/hooks/`; their **wiring** is a separate slice, `loadout/hooks/claude.json`. Neither belongs in `~/.claude/settings.json`, which is generated in full and will discard the edit at the next `loadout sync`. When adding one:

- **Make it executable (`chmod 755`).** A non-executable hook is silently skipped — the event fires as if no hook existed. Git preserves mode `100755` once set.
- **Both profiles get it automatically.** `loadout.toml` gives Claude `hooks = ["claude", "hooklinesinker-claude"]` under either profile, so a hook added to the wiring reaches both. The settings overlay that does differ is `claude-afk`, and it carries only `env.CLAUDE_AFK_TIMEOUT_MS`. Run `loadout sync` afterwards.
- **To auto-approve an MCP tool's permission prompt, use a `PermissionRequest` hook returning `decision.behavior: "allow"`** — a `PreToolUse` hook returning `permissionDecision: "allow"` does NOT suppress the prompt. `PermissionRequest` is the only event that fires in every mode, including plan mode and subagents. Since Claude Code's plan-mode rework (~v2.1.198) classifies each call read-only per-call, opaque third-party MCP tools prompt in plan mode regardless of their `mcp__*` allow rule. `auto-approve-mcp.sh` handles this generically from the generated global and project-local MCP policy while preserving deny → ask → allow precedence.

## Phone access through tmux

Agents run inside tmux so a phone can attach over SSH on the tailnet; it works for every agent and leaves Claude's setup-token auth alone, which Remote Control cannot.

- **`bin/tmx`** starts and finds those sessions. `tmx` picks a running session (or starts one for the current directory); `tmx new [-C dir] [cmd…]` attaches to or creates the session named after a directory and its parent (`~/wrksp/lightbooth/dev1` is `lightbooth-dev1`), running `cmd` through an interactive zsh so the agent wrappers apply and a shell remains when it exits; `tmx resume [rl args]` and `tmx last` run `rl resume` in a new session, named after the session's directory when `rl resume --dry-run` can tell without a picker.

The managed Pi checkpoint entry point is `tmx resume-checkpoint --socket PATH --launch-state DIR`.
Pass the successful v1 JSON from `rl session fork-checkpoint` on standard input. Give it the absolute
socket path of the existing tmux server and a private directory for launch records. Reuse both for
the same operation. The launcher checks the exact provider and model in Pi 1.11.0's available model
inventory before reserving a launch. It resumes the receipt's native session path under the
receipt's agent directory and working directory through the normal Pi wrapper.
The inventory and pane use the same wrapper configuration, including the caller's sandbox
and secret-injection requirements. The pane also receives the tmux context for its own launch.
Before reporting success, the launcher waits for Pi to confirm the loaded session and its
actual selected model against the receipt.
Pi records that confirmation beside the native session. The controller keeps its intent in
the private launch-state directory. A retry can recover a confirmation that arrived after
the initial wait, provided the original pane is still live.

The command returns a JSON `launched` or `already_launched` result with an exact `tmux_target` for
attachment and a `tmux_pane` for the launched pane.
An unavailable pair returns `refused` with `error.code` set to `model_unavailable` and creates no
pane. A retry finds the operation's marked pane on the original server. If it cannot verify that
pane after reserving the operation, it returns `launch_ambiguous` and leaves the launch record for
reconciliation.
- **`tmx stewards`**, aliased `stewards` in `.airc.d/tmx.zsh`, opens the picker on just the tmux sessions named after an agent `bellhop agents` lists as configured; Esc leaves a plain shell. Nothing opens a picker on SSH login. `.airc.d/tmx.zsh` also defines `ta NAME`, which attaches to that session (the fleet's stewards run as `enki`, `brigid` and `lu-ban`), with session names as completions; a bare `ta` opens the `tmx` picker.
- **`notify-phone.sh`** is a `Notification` hook. It posts to `PHONE_NOTIFY_URL` (an ntfy topic URL, held in the sops store) only for sessions inside tmux and only once the Mac has been idle for `PHONE_NOTIFY_IDLE` seconds (default 120), measured from `ioreg`'s `HIDIdleTime`, which the sandbox can read.
- The tmux settings that make agent TUIs usable from a phone (`extended-keys` for Shift+Enter, a short `escape-time`, `window-size latest`) live in `~/rc/tmux/tmux.conf`.

## GitHub tokens

`gh` authenticates with read-only fine-grained PATs from the sops store — there is no
write-capable GitHub credential on this machine, and `gh auth logout` removed the keyring one.
Writes fail with `403 Resource not accessible by personal access token`.

Fine-grained PATs are scoped to **one resource owner**, so a single token cannot cover both a
personal account and an organisation. `GH_TOKEN` holds the `nielsmadan` token;
`GH_TOKEN_<OWNER>` holds one per organisation (`GH_TOKEN_QUANTUMCRAFTIO` today). `bin/gh` picks
the right one from the repo owner — read off `-R owner/repo`, a positional `owner/repo`, a
`repos/owner/…` API path, or the origin remote of the working directory — and execs the real
`gh`.

It is wired in twice because neither mechanism covers both contexts:

- **Inside the sandbox**, `_agent_sandboxed` puts `~/ac/bin` first on `PATH`, so the shim wins.
  A shell function would not exist there at all: shell configs are in nono's permanent deny
  group, so `~/.zshrc` never loads.
- **In an interactive shell**, PATH order cannot win — mise re-prepends its own bin directories
  on every prompt, leaving `~/ac/bin` far down the list. The `gh()` function in
  `.airc.d/gh.zsh` outranks PATH entirely.

Adding an organisation means adding `GH_TOKEN_<OWNER>` to sops; no code change. Note the
`quantumcraftio` org caps fine-grained PAT lifetime at 366 days, so that token needs annual
rotation.

## iTerm2 arrangement launch recipes

`.airc.d/06-iterm-agent.zsh` wraps interactive `claude`, `claude-raw`, `codex`, and `codex-raw` launches. It calls `bin/iterm-agent-register` to write a private version 1 launch record: recipe name, working directory, launching-shell PID/start time, and `forceSandbox`. Records are mode 0600 under `~/.local/state/iterm-agent-resume/launches/`, within a mode-0700 directory outside the agent sandbox profiles. The PID is captured before command substitution; a subshell PID cannot establish ancestry of the agent process. A per-invocation token and shared per-pane lock serialize registration and completion. Completion writes a token-specific record under `~/.local/state/iterm-agent-resume/outcomes/` and marks the pane registration finished only if its token still matches. Status 0 or 130 is an intentional-exit heuristic; the saver clears only a binding captured from that token. Other statuses retain recovery. A help/version invocation therefore cannot erase an older binding. Registration records existing descendant process identities so stale session observations cannot acquire a newer launch recipe. Outcomes are retained across subsequent registrations; they are observation records, not revocations of older saved arrangements. `AGENT_ITERM_LAUNCH_ACTIVE` is scoped to the invocation and prevents nested agents from replacing the outer pane's recipe. Redirected/non-terminal launches skip registration.

The arrangement saver in `~/rc` combines this recipe with HooklineSinker's exact conversation ID and verifies process ancestry and start time. It signs saved records with a private machine key and binds live records to their pane; terminal escape sequences cannot choose a trusted launch recipe. On restore it changes to the recorded directory, starts an interactive login zsh, and invokes the named wrapper, preserving normal/raw/OpenRouter routing. It uses current wrapper configuration and defaults, not arbitrary historical CLI arguments or credentials. Existing shells need `source ~/.airc`; already-running agents need one manual exit/resume through an updated wrapper before their launch mode is known. The wrapper files are hand-maintained shell configuration, so no loadout sync is needed.

Run `python3 bin/test_iterm_agent.py` for PTY recipe, ancestry-PID, nested-call, non-terminal, and exit-status checks. User controls and restoration details are in `~/rc/docs/iterm2.md` under “Agent sessions in arrangements”.
