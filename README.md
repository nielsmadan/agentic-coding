# Agentic Coding Config

Version-controlled configuration shared across the AI coding tools I run:
**Claude Code**, **OpenAI Codex**, **OpenCode**, and **Pi**.
One repo holds the skills, hooks, permissions, project kits, and shell glue
for all of them.

Most harness config is rendered in place by **loadout** from the fragments under
`loadout/`. A smaller set of static assets still uses symlinks, including the
nono profiles, `.airc`, and launchd-facing helper binaries.
Treat `loadout.toml` as the ownership manifest: edit the declared source
fragment, never the generated file in a harness's config directory.

## Quick start

```sh
git clone <this-repo> ~/ac
cd ~/ac
./install.sh
```

`install.sh` bootstraps a machine and delegates repeatable reconciliation to
`sync.sh`. Together they:

- render instructions, permissions, MCP definitions, settings, hooks, plugins,
  skills, defaults, and module config into each harness's live paths
- install the remaining static symlinks
- install this repository's own Git hooks
- register missing Claude MCP servers and local plugin marketplaces
- optionally add `source ~/.airc` to your `~/.zshrc`

Use `./install.sh --autonomous` to install the broader **autonomous-dev profile**
(permits `git push` and other unattended ops — for machines running headless
agent tasks). Plain `./install.sh` installs the normal profile.

On personal Macs, `sync.sh` installs a LaunchAgent that starts `agent-chromium`
at login. Use `agent-browser --cdp 9222` to attach to that browser.

Use `./sync.sh --profile unsandboxed` on a machine that should inherit the
autonomous profile without nono or Mouthfeel plugins. Agent launchers read the
selected profile and skip nono; Codex uses its native sandbox
and approval settings. `AGENT_FORCE_SANDBOX` or `AGENT_REQUIRE_SANDBOX` still
requests nono. Run `source ~/.airc` once after pulling the launcher changes.
Switch back with `./sync.sh --autonomous` or `./sync.sh --normal`.

The Mac Studio has two profiles for one shared macOS user, both raw and without
agent-chromium. There this repo is a read-only checkout at `/opt/ac`, which
`studio-deploy` in `~/rc` updates; nothing here assumes `~/ac`. `/opt/ac/sync.sh
--profile studio` renders Niels's own sessions into the default directories.
`/opt/ac/bin/fleet-sync` renders `studio-agents` into `~/fleet/harness` with its
own loadout machine config, since a second profile in the same directories would
overwrite or retire the first; the agent launcher runs what `bin/fleet-sync
--env` prints, which also drops a forwarded SSH agent and points git at
`fleet/gitconfig`: commits as the factory's dev account, signed with its key in
`~/fleet/keys/signing`, pushed over HTTPS with the token for each repo's owner
(`bin/git-credential-fleet`).

On a fresh fleet setup, `fleet-sync` uses the ac checkout as the Loadout root.
Later runs use the root in `~/fleet/harness/config/loadout/config.toml`, with
`studio-agents` as the profile. The installer can select a different root with
`/opt/ac/bin/fleet-sync --source ROOT`. The selection persists when the Loadout
command succeeds. If a later Pratfall, Codex trust or Pi export step fails,
rerun `fleet-sync` to reconcile from the selected root.

Deploy ac's source-selection support first. Select the fleet-owned root only
after its complete `studio-agents` profile and pinned shared ac source have been
reviewed and staged. Verify that both roots render the same fleet outputs and
own the same destinations before switching. Loadout tracks generated files by
source root and can refuse a switch if the outputs have diverged.

Keep the two sources equivalent during the rollback window. While ac ships its
legacy profile, the installer can select it with
`/opt/ac/bin/fleet-sync --source /opt/ac`. Retire the legacy profile separately
after verifying the cutover and closing the rollback window.

The stewards start through `bin/fleet-claude`, `bin/fleet-codex` and
`bin/fleet-pi`, which `slimemold sync` writes into bellhop's agent entries as
`fleet-<harness> MODEL EFFORT PROMPT_FILE` followed by bellhop's arguments. All
three run `fleet/launch`: it injects the separate fleet SOPS file named in
`~/fleet/launcher.toml` (never the Studio's own store) into a clean
environment, then starts the harness with all three fleet homes (so a
`/second-opinion` advisor never falls back to Niels's login), `SOPS_SECRETS`
naming the fleet file (so a nested `sops-exec` re-injects it, not the Studio's),
`fleet/gitconfig`, `AC_DIR`, this checkout's `bin/` first on `PATH`, the dev
account's GitHub tokens, and the fleet's own `CLAUDE_CODE_OAUTH_TOKEN`, required
for Claude. `JINA_API_KEY` and the advisor keys (`OPENROUTER_API_KEY`,
`AI_GATEWAY_API_KEY`, `FACTORY_API_KEY`, and the Claude token for Codex and Pi)
are passed when the file has them; a missing one leaves only its advisor
unavailable. The Codex UI gets no credentials.

Before injecting anything, every fleet start (scheduled, woken by Callboard or
started by hand, Codex server and UI alike) asks Slime Mold's
`slimemold policy start-check --json` from the version `slimemold_env` names
whether it may start. Only exit 0 with `decision: "allowed"` proceeds. A pause
holds the start with exit 75; any other answer, or none within 5 seconds, holds
it with exit 69. Each hold appends a JSON line with its decision and reason to
`~/Library/Logs/fleet/launch-holds.log`. There is no override: lift a pause
with the watchdog's `resume` (see Slime Mold's `watchdog/README.md`), then wake
the stewards that need it, since held starts are not replayed. Deploy a Slime
Mold that has `start-check` before this launcher. While no `pause_marker` is
configured, roll this launcher back before rolling Slime Mold back past it, or
every fleet start holds. Once the key is set, removing the guard could let starts
through during a pause: roll back only to a Slime Mold that reads the key, or by
a separately approved recovery that keeps starts held.

Machine prerequisites (`python3`, the agent CLIs, `npx`/`uvx`/`dart` for some
MCP servers) are **not** auto-installed — set those up separately.

## Repository layout

| Path | What it holds |
|------|---------------|
| `loadout/` | Source fragments for generated instructions, permissions, MCP servers, settings, hooks, plugins, skills, defaults, kits, and module config |
| `loadout.toml` | Manifest selecting and composing those fragments for each harness |
| `codex/` | Removes stale nono configuration blocks |
| `nono/` | Shared and per-harness nono sandbox profiles installed by symlink |
| `pratfall/` | [pratfall](https://github.com/nielsmadan/pratfall) profiles for the `/second-opinion` advisors and the `ccli`/`cxcli`/`occli` command generators, installed by symlink |
| `publish/` | Generator and fail-closed manifest for the public skills collection ([nielsmadan/skills](https://github.com/nielsmadan/skills)) |
| `loadout/kits/` | Kit manifests (`mobile.toml`, `flutter.toml`, `react-base.toml`, `react-native.toml`, `react-web.toml`, `web.toml`, `swift.toml`, `swiftui.toml`, `macos.toml`) and shared catalog parts |
| `.airc` / `.airc.d/` | Shell entry point and per-topic zsh files (PATH, env vars, aliases/functions per tool) |
| `bin/` | Standalone CLI scripts on PATH (`ccmove`, `tmx`) |
| `docs/` | Repo notes |

## The four agents

A single manifest feeds all four tools. Shared shell-command and MCP permissions
are defined once in `loadout/permissions.toml`, while harness-native concerns are
kept in separate slices and composed only at render time:

| Concern | Source | Example generated destination |
|---------|--------|-------------------------------|
| Residual harness settings | `loadout/settings/<name>.json` | `~/.pi/agent/settings.json` |
| Claude and Codex hook registrations | `loadout/hooks/*.json` | `~/.claude/settings.json`, `~/.codex/hooks.json` |
| Enabled plugins / packages | `loadout/plugins/<name>.json` | Claude or Pi settings |
| Scalar model defaults | `loadout/defaults/*.json` | the owned keys in a harness config |
| Extra harness files | `loadout/module-config/<harness>/...` | the matching path below that harness's config directory |

For example, Pi's ordinary settings and package list come from
`loadout/settings/pi.json` and `loadout/plugins/pi.json`; its statusline and
subagent files mirror `loadout/module-config/pi/` beneath `~/.pi/agent/`. These
destinations are generated real files, not repository symlinks. Keeping hooks,
plugins, and settings in distinct slices prevents a residual settings document
from becoming a second owner of generated keys.

Juggler's status hooks call the shared Hooklinesinker binary. They are a source
of their own, `loadout/juggler/`, which every profile lists except the Studio's
fleet profile, since Juggler shows only Niels's sessions. Claude and Codex
registrations live in `loadout/juggler/hooks/hooklinesinker-*.json`; the
installed Pi and OpenCode adapters are copied verbatim from
`loadout/juggler/module-config/pi/extensions/hooklinesinker-pi.ts` and
`loadout/juggler/module-config/opencode/plugins/hooklinesinker-opencode.ts`.
The commands retain Hooklinesinker's canonical installed path so its health checks
recognize them. Juggler manages the binary and its consumer registration. After a
Hooklinesinker upgrade changes the hooks, copy the installed registrations and
adapters back into these sources, then run `bin/juggler-studio`, before syncing.
The Studio's `studio` profile lists `loadout/juggler-studio/` instead, which that
script generates from `loadout/juggler/` with `/opt/bin/hooklinesinker` in place
of the home path, since the agents there can write to `~/.local/share`; the
pre-commit hook and `tests/test_juggler_studio.py` fail while it is stale. On the
Studio, `studio-deploy hooklinesinker <version>` (in `~/rc`) installs that binary
and registers Juggler's consumer.

Codex keeps mutable state in `~/.codex/config.toml`, so that file is not
symlinked. loadout writes it in place instead, owning only the keys it declares
— `mcp_servers`, `plugins`, `marketplaces` and the model defaults — and leaving
every other user and Codex-managed setting untouched.

## Skills

Skills are reusable `/<name>` workflows — code review, research, debugging,
documentation, security audits, and more. They live under `loadout/skills/`;
invoke one with `/<skill-name>` plus any arguments. loadout renders them to
Claude, Codex, OpenCode, and Pi.

- **Full catalog:** [`loadout/skills/README.md`](loadout/skills/README.md) — every
  skill with arguments and examples. There's also a summary table in
  [`AGENTS.md`](AGENTS.md#skills).

### Public variants

To publish a different version of a skill, copy its complete directory from
`loadout/skills/<name>/` to `publish/overrides/<name>/` and edit that copy. The
publisher uses the override when present; local loadout sync continues to use
`loadout/skills/`. Skills without overrides publish their usual version.

The existing workflow publishes these changes after they reach `agentic-coding`;
keep editing the source here. See
[`publish/overrides/README.md`](publish/overrides/README.md) for setup and checks.

## Permissions

All four agents' shell-command and MCP permissions are **generated** from
`loadout/permissions.toml`. Never hand-edit the live generated files under the
harness config directories — `loadout check --global` reports drift. To change
permissions, edit the source and run:

```sh
loadout sync --global
```

The `/loadout` skill is the normal interface: it edits the narrowest source
fragment and syncs. Global rules live in `loadout/permissions.toml`; a project's
own live in its `loadout/permissions.toml`, with `permissions.local.toml` for
personal rules that are never committed.

See the [Permissions section in `AGENTS.md`](AGENTS.md#permissions) for the full
model (shared vs. agent-native entries, the autonomous profile).

## Project kits

`loadout/kits/<type>.toml` selects config for a *kind* of project from shared
`instructions/`, `permissions/`, `mcp/`, and `skills/` folders under `loadout/kits/`.
These parts only reach projects that select a kit. For example, `flutter.toml` contains:

```toml
instructions = ["mobile", "flutter"]
permissions = ["mobile", "flutter"]
mcp = ["flutter"]
skills = ["flutter-upgrade"]
```

A project opts in by name:

```sh
loadout init project --harness claude
loadout kit add flutter --linked     # kits = ["flutter"]
loadout sync
```

Flutter and React Native select the same mobile parts directly:

| Kit | Shared or framework tooling |
|---|---|
| `mobile` | `agent-device` workflow, setup guidance, and shell permission; also usable alone for native apps |
| `flutter` | Shared mobile tooling, Dart and simulator MCPs, simulator tool permissions, and `/flutter-upgrade` |
| `react-base` | Shared React guidance, `/review-react` and `/review-typescript`; normally selected through `react-native` or `react-web` |
| `react-native` | Shared mobile tooling, React base, Splashdown-managed Metro ports, JS log guidance, and `/rn-upgrade` |
| `web` | Browser automation, web guidance, design, themes, and SEO skills |
| `react-web` | Everything in `web` plus React base |

For React Native use `kits = ["react-native"]`; for a React web app,
`kits = ["react-web"]`. Existing declarations such as `["mobile", "flutter"]` still
work: shared instruction parts render once. Linked kits pick up catalog changes on
the next project `loadout sync`.

For a native SwiftUI Mac app, use `loadout kit add macos --linked`; for SwiftUI apps on
other Apple platforms, use `loadout kit add swiftui --linked`. Both include `review-swift`
and `review-swiftui`, with separate language/state and presentation/interaction responsibilities.
The `swift` kit remains sufficient for non-UI Swift projects.

Use `loadout kit add <name> --vendored` to copy a manifest and its referenced parts into a
project, then `loadout kit sync <name>` to update that copy. Updates to shared parts
name every affected vendored kit and require confirmation. Projects using the old
`templates` key or folder must rename them to `kits`, including `[template.<name>]`
provenance tables to `[kit.<name>]`; see [Project Kits](docs/project-kits.md).

A kit is a source at the bottom of the precedence chain, so anything the
project declares itself outranks it. See the
[Project Kits section in `AGENTS.md`](AGENTS.md#project-kits).

## Shell config

`.airc` is sourced from `~/.zshrc` and loads every `*.zsh` under `.airc.d/`.
To extend it:

- **Aliases / functions** → add to the relevant `.airc.d/<topic>.zsh`, or create
  a new topic file.
- **CLI commands** (with flags or non-trivial logic) → add an executable script
  under `bin/`; it lands on PATH automatically.

Reload with `source ~/.airc` (idempotent — re-sourcing won't duplicate PATH
entries).

`claude`, `codex`, `pix`, and `pig` accept a tier as the first argument, followed by
normal CLI arguments: `claude low`, `codex high "Review this diff"`, or
`pix mid -p "Explain this error"`. These select a model and effort for that session:

| Tier | Claude | Codex / pix | pig |
|---|---|---|---|
| `low` | Haiku 5.5 · high | GPT-6.2 Sol · low | Gemini 3.5 Flash-Lite · low |
| `mid` | Sonnet 5.5 · high | GPT-6.2 Sol · medium | Gemini 4 Hydrogen · medium |
| `high` | Fable 5.2 · low | GPT-6.2 Sol · max | Gemini 4 Neon · medium |
| `xhigh` | Fable 5.2 · medium | GPT-6.3 Astra · high | Gemini 4 Neon · xhigh |
| `max` | Fable 5.2 · max | GPT-6.3 Astra · max | Gemini 4 Carbon · high |

The mappings live in `.airc.d/07-model-tiers.zsh`. The `agent-models` skill
refreshes the Claude and Codex / pix tiers using Artificial Analysis intelligence
versus cost per task. `pig` uses the Google AI Ultra login and defaults to
Gemini 4 Neon at medium reasoning. Use `--` before a literal prompt that is
exactly a tier name.

Use `rl resume` to pick a session, `rl resume --last` to resume the latest one,
and `rl resume --fork` to fork a session.

When Ringleader is installed, `./sync.sh` applies the settings in
`ringleader/config.json` and generates its `pix` and `pig` launchers from those
same shell defaults. Use `rl resume --to claude-raw` or `rl resume --to codex-raw`
to resume sessions outside nono through the corresponding shell wrappers. Edit
the repository config for persistent settings changes.

Run `agents` to see the default models, tier shortcuts, `/second-opinion`
models from Pratfall, configured billing routes by provider, and subscription
usage. The provider overview includes model pickers, command generators and
background consumers such as Callboard screening and hosted extraction.
Claude and Codex usage come from the latest available Ringleader snapshots.
The signed number shows how many percentage points of today's allowance remain,
with another seventh of the weekly allowance added at 5 a.m. local time.
`agents --refresh` asks Ringleader to refresh quotas using its configured
sign-ins. Google AI Ultra shows the live monthly allowance used by `pig`.
Antigravity shows the weekly Gemini quota from `agy usage --json`.
Devin shows its weekly quota in `/usage`.

## Further reading

- [`AGENTS.md`](AGENTS.md) — project instructions, policies, and detailed
  subsystem docs
- [`loadout/skills/README.md`](loadout/skills/README.md) — full skill catalog
- [`loadout/kits/`](loadout/kits/) — per-project-type config and skills
