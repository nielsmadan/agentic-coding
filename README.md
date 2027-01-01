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

The [docs overview](docs/overview.md) lists configuration guides and references.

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

On the Mac Studio, `studio-deploy` in `~/rc` updates the read-only checkout at
`/opt/ac`. `/opt/ac/sync.sh --profile studio` renders the operator's sessions
into their default directories. This profile runs without nono or agent-chromium.
The private fleet repository owns the fleet's profiles and renders them into
separate directories using the shared sources here.

For separate harness homes on the same Studio account, set
`AC_SYNC_STUDIO_HARNESSES=1` when calling `sync.sh` with an existing Loadout
registration. This selects Studio tool setup and skips Ringleader registration
while rendering the registered profile.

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
| `loadout/kits/` | Kit manifests (platform kits `web.toml`, `mobile.toml`, `desktop.toml`; stack kits such as `react-base.toml`, `react-native.toml`, `flutter.toml`, `swift.toml`, `swiftui.toml`, `macos.toml`) and shared catalog parts |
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

Juggler's status hooks call the shared Hooklinesinker binary. `loadout/juggler/`
supplies the Claude, Codex and Antigravity registrations for personal machines,
in `loadout/juggler/hooks/`, and `loadout/juggler-studio/` supplies them for the
Studio. The commands retain Hooklinesinker's canonical installed path so its
health checks recognize them. Juggler manages the binary and its consumer
registration. After a Hooklinesinker upgrade changes the registrations, copy the
installed ones back into `loadout/juggler/hooks/`, then run `bin/juggler-studio`,
before syncing. The Studio's `studio` profile lists `loadout/juggler-studio/`
instead, which that script generates from `loadout/juggler/` with
`/opt/bin/hooklinesinker` in place of the home path, since the agents there can
write to `~/.local/share`; the pre-commit hook and `tests/test_juggler_studio.py`
fail while it is stale.

Hooklinesinker owns its Pi extension (`hooklinesinker-pi.ts`) and OpenCode plugin
(`hooklinesinker-opencode.ts`): `hooklinesinker hooks install` writes them and
loadout leaves them alone. The first sync on a machine where loadout still owns
them deletes both files, and new Pi and OpenCode sessions report no status until
they are installed again. On a personal machine, run this right after that sync,
with the installed Hooklinesinker:

```sh
~/.local/share/hooklinesinker/bin/hooklinesinker hooks install --agent pi
~/.local/share/hooklinesinker/bin/hooklinesinker hooks install --agent opencode
```

Check each with `hooks status --agent <agent>`. If that first sync stops because
one of the two files was modified outside loadout, move each modified file to a
backup directory outside the agents' config directories, such as
`~/hooklinesinker-adapter-backup/`, sync again and then run the commands.

On the Studio, `studio-deploy hooklinesinker <version or commit>` (in `~/rc`)
installs the binary, registers Juggler's consumer and installs both adapters.
Right after that sync, run it again for the build that is already installed, as
`studio-deploy --status hooklinesinker` names it; for `main-<sha>`, pass `<sha>`.

Codex keeps mutable state in `~/.codex/config.toml`, so that file is not
symlinked. loadout writes it in place instead, owning only the keys it declares
— `mcp_servers`, `plugins`, `marketplaces` and the model defaults — and leaving
every other user and Codex-managed setting untouched.

## Skills

Skills are reusable `/<name>` workflows — code review, research, debugging,
documentation, security audits, and more. They live under `loadout/skills/`;
invoke one with `/<skill-name>` plus any arguments. loadout renders them to
Claude, Codex, OpenCode, and Pi.

The [skill catalog](loadout/skills/README.md) lists arguments and examples.
[Skills and harness integration](docs/skills-and-integration.md) covers
adding skills and how Loadout renders them.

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

The `/loadout` skill edits the relevant source fragment and syncs. See
[Permissions](docs/skills-and-integration.md#permissions) for global, project
and personal rules, tool-native entries, and the autonomous profile.

## Project kits

`loadout/kits/<type>.toml` selects config for a *kind* of project from shared
`instructions/`, `permissions/`, `mcp/`, and `skills/` folders under `loadout/kits/`.
These parts only reach projects that select a kit. For example, `flutter.toml` contains:

```toml
instructions = ["flutter"]
permissions = ["flutter"]
mcp = ["flutter"]
skills = ["flutter-upgrade"]
```

Kits stack: each lists only its own parts, and a project declares a platform kit plus the
kits for its stack:

```sh
loadout init project --harness claude
loadout kit add mobile --linked
loadout kit add flutter --linked     # kits = ["mobile", "flutter"]
```

| Kit | Tooling |
|---|---|
| `web` | Browser automation, web guidance, `design-review`, `design-workbench`, design, themes, and SEO skills |
| `mobile` | `agent-device` workflow, setup guidance and shell permission, `design-review`, `design-workbench` |
| `desktop` | `design-review` and `design-workbench` for native and web-tech desktop apps |
| `react-base` | Shared React guidance, `/review-react` and `/review-typescript` |
| `react-native` | Splashdown-managed Metro ports, JS log guidance, and `/rn-upgrade` |
| `flutter` | Dart and simulator MCPs, simulator tool permissions, and `/flutter-upgrade` |

For React Native use `kits = ["mobile", "react-base", "react-native"]`; for a React web
app, `["web", "react-base"]`. Shared instruction parts render once. Linked kits pick up
catalog changes on the next project `loadout sync`.

For a native SwiftUI Mac app, declare `["desktop", "swift", "swiftui", "macos"]`; for a
SwiftUI app on iOS, `["mobile", "swift", "swiftui"]`. `swift` brings `review-swift` and
`swiftui` brings `review-swiftui`, with separate language/state and presentation/interaction
responsibilities.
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
| `low` | Sonnet 5.6 · low | GPT-6.2 Sol · low | Gemini 3.5 Flash-Lite · low |
| `mid` | Sonnet 5.6 · medium | GPT-6.2 Sol · medium | Gemini 4 Hydrogen · medium |
| `high` | Opus 5.6 · low | GPT-6.2 Sol · max | Gemini 4 Neon · medium |
| `xhigh` | Opus 5.6 · high | GPT-6.3 Astra · high | Gemini 4 Neon · xhigh |
| `max` | Opus 5.6 · max | GPT-6.3 Astra · max | Gemini 4 Carbon · high |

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
Claude, Codex, Antigravity, OpenCode Go and Vercel Token Pass usage come from
one `rl usage limits --json` call on Ringleader, which reports every
subscription account it knows, with one row per account and window. The signed
number shows how many percentage points of today's allowance remain, with
another seventh of the weekly allowance added at 5 a.m. local time. The
Antigravity status line forwards its quota to `rl usage capture antigravity`,
which saves the figure Ringleader shows. `agents --refresh` runs
`rl usage limits --json --refresh` and displays any account refresh failures
alongside the saved figures. Google AI Ultra shows the live monthly allowance
used by `pig`.

## Further reading

- [`AGENTS.md`](AGENTS.md) — project instructions, policies, and detailed
  subsystem docs
- [`loadout/skills/README.md`](loadout/skills/README.md) — full skill catalog
- [`loadout/kits/`](loadout/kits/) — per-project-type config and skills
