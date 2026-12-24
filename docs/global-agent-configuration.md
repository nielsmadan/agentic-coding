# Global agent configuration

Each agent's **global** (machine-wide) natural-language guidance — browser automation, secrets handling, git policy, etc. — is generated from a single source of truth: the fragments in **`loadout/instructions/`**. `loadout` assembles them into each agent's global instruction file, the same generate-and-check pattern used for permissions.

**Never hand-edit these generated files** — `loadout check --global` reports any drift:
- `~/.claude/CLAUDE.md` (Claude; the autonomous profile writes the same path)
- `~/.codex/AGENTS.md`, `~/.pi/agent/AGENTS.md`, `~/.config/opencode/AGENTS.md`, `~/.factory/AGENTS.md` — the shared document every non-Claude agent gets

All five are written directly to those paths; none is staged here or symlinked.

**Only Claude gets its own file.** It needs the `CLAUDE.md` filename, the Jina Web Fetching section, and the autonomous git-policy variant. Every other agent shares one composed document — the content is identical, so there's no reason to branch per-agent until one actually needs something different. (Codex reads global instructions from `~/.codex/AGENTS.md` and Pi from `~/.pi/agent/AGENTS.md`; the destinations differ but point at the same source.)

To change global guidance: edit a fragment in `loadout/instructions/`, then run `loadout sync` (also run automatically by `./sync.sh` and `install.sh`). Each target names its fragments explicitly in its `instructions` list in `loadout.toml`, so the differences that exist are visible in one place — e.g. `web-fetching` (the Jina MCP) is Claude-only because only Claude has that MCP configured; the autonomous profile swaps in the `git-policy.autonomous` fragment. The fleet's unattended fragments are in `loadout/studio-agents/instructions/`; its `secrets.studio-agents` stays in `loadout/instructions/`, since rules on credentials are the operator's to change. Adding a fragment file does nothing until a target lists it by name; `loadout explain <fragment>` reports which targets use one.

**Why a generator, not native `@imports`:** only Claude Code expands in-file `@path` imports; Codex, OpenCode and Pi have none. A generator is the only DRY approach that works uniformly across every agent.

**OpenCode** gets no file of its own: it reads `~/.claude/CLAUDE.md` as a global-rules fallback. Per OpenCode's docs it treats that file as plain rules and does not expand `@imports` — moot here, since the generated file is already fully expanded. Disable via `OPENCODE_DISABLE_CLAUDE_CODE_PROMPT=1` if ever unwanted.

## Pi

Pi (`@earendil-works/pi-coding-agent`, installed via mise) is wired up like the other non-Claude
harnesses, but through Pi's own mechanisms rather than the generated permission/global pipelines:

- **Global instructions** — Pi loads `~/.pi/agent/AGENTS.md`, symlinked to the shared
  the same composed document Codex gets.
- **Skills** — Pi auto-discovers `~/.agents/skills/` (and `~/.pi/agent/skills/`) by default. That
  first directory is already populated by `install_codex_skills`, so Pi gets the same curated skill
  subset as Codex with no pi-specific config. Skills surface as `/skill:<name>` and via
  progressive disclosure in the system prompt.
- **Permissions** — Pi has none, deliberately. Its core ships no approval layer at all: `--tools`
  scopes which tools exist and `--approve` trusts project-local files, but neither gates an
  individual call. Nothing here supplies one either, so every tool call runs unprompted. That is
  safe only because Pi is sandbox-only — the `pi` wrapper has no `-raw` variant, so nono is always
  the boundary and an approval prompt would add friction without adding containment. **A `pi-raw`
  variant would need this revisited.**
- **MCP servers** — `~/.pi/agent/mcp.json` holds real `mcpServers` definitions, rendered
  directly from `loadout/mcp.toml` for Pi's native MCP support. HTTP auth uses an Authorization
  header containing `Bearer ${VAR}`, so no token is written. The `pi-native-mcp` target in
  `loadout.toml` selects the compatible standard renderer. Run `pi mcp list` to check connections
  and `/reload` after changing the configuration in an existing session.
- **Codemode** — `loadout/settings/pi.json` adds `+codemode` to `defaultTools`, keeping regular
  tools available alongside JavaScript tool orchestration. Native MCP tools use codemode exposure
  by default; `pi-mcp-adapter` is not loaded.
- **Code intelligence** — `@mrclrchtr/supi-code-intelligence` provides definitions, references,
  hover, symbols, diagnostics, and preview/apply semantic refactors through `code_*` tools. It
  also bundles AST inspection. The package is pinned to 12.0.0 in `loadout/plugins/pi.json`;
  test later versions before changing the pin. Language-server binaries must be installed on
  PATH separately. `loadout/module-config/pi/supi/config.json` disables the automatic repository
  overview. Project-specific server overrides belong in `.pi/supi/config.json` in trusted projects.
- **Planning** — use `/skill:chipshot` for our plan/approval/implementation workflow. The plan-mode
  extension is not loaded, so planning relies on the skill's instructions rather than tool restrictions.
- **Model picker** — `loadout/settings/pi.json` sets `enabledModels`, a glob allowlist
  (`provider/id`, minimatch, same format as Pi's `--models` flag) that scopes the `/model` default
  view and Ctrl+P cycling. It does **not** delete models from the "show all" tab. To change which
  models are offered, edit that array; read it there rather than trusting a list quoted here, since
  the `agent-models` skill rewrites it. **Do not** edit `~/.pi/agent/models-store.json` — that is a
  fetched catalog cache Pi overwrites on `pi update`.

- **workbench** — the `workbench` mod's pi extension (`mods/workbench/pi/`, loaded through the
  `extensions` key in `loadout/settings/pi.json`; see the Mods paragraph in
  [skills-and-integration.md](skills-and-integration.md)) draws the `cr` / `fm` / `qa` / `qt`
  checklist and the session's callboard handle and channel above the editor, pins the latest user
  prompt's first line in fullscreen, and names the session after the feature unless you named it. It runs in the terminal UI only, so subagents
  and `-p` runs neither draw nor classify. Classification
  sends a digest of the last 40 transcript rows, with secrets in shell commands masked, edited
  file paths shortened to `~` and `!!` commands left out, to the OpenRouter models
  `bin/extraction.py` pins. Without OpenRouter credentials, skills still tick their checks but
  nothing names the session or unsets a check. `PI_WORKBENCH_DEBUG=1` logs failures to
  `workbench.log` in the agent dir.

**`~/.pi/agent/settings.json` is generated, not symlinked** — that changed when pi settings moved
into loadout. Pi still writes `lastChangelogVersion` and any `/settings` / `/model` change back into
it at runtime, but those writes now land in a generated file and the next `loadout sync` discards
configuration changes. A `/model` change you want to keep belongs in `loadout/settings/pi.json`.
Loadout preserves Pi's `lastChangelogVersion`, `extensionChangelogVersions`, and `deviceId` runtime
metadata across syncs.
