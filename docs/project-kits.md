# Project kits

`loadout/kits/<type>.toml` selects config for a *kind* of project from a shared catalog:

```text
loadout/kits/
  web.toml
  mobile.toml
  desktop.toml
  react-base.toml
  react-native.toml
  flutter.toml
  swift.toml
  swiftui.toml
  macos.toml
  instructions/<name>.md
  permissions/<name>.toml
  mcp/<name>.toml
  partials/<name>.md
  skills/<name>/SKILL.md
```

Each manifest has optional ordered `instructions`, `permissions`, `mcp`, and `skills` lists.
Entries are names without extensions, resolved within the corresponding catalog folder;
paths, symlinks, duplicate references, missing parts, and unknown categories are errors.
Edit the shared part to change its consumers; edit the manifest to change what a kit
selects. A manifest and legacy directory with the same kit name are ambiguous and refused.

Kit skills resolve Markdown includes in `loadout/kits/partials/`. Linked kits read
the catalog partials. Vendoring copies every referenced partial once, including files
shared by several selected kits. See [shared skill text](skills-and-integration.md#shared-skill-text).

Kits stack: each one lists only its own parts, and a project declares every kit it needs,
platform first. No kit repeats another kit's parts.

**Platform kits** say where the UI runs, and carry everything any UI there needs:

- `web.toml`: browser automation guidance and permissions, `design-review`,
  `design-workbench`, and the web skills (`frontend-design`, `modern-web-guidance`,
  `optimize-seo`, `theme-factory`).
- `mobile.toml`: shared `agent-device` instructions and shell permission, `design-review` and
  `design-workbench`.
- `desktop.toml`: `design-review` and `design-workbench`, for native and web-tech desktop apps
  (SwiftUI, AppKit, Tauri, Electron).

**Framework and language kits** add what is specific to their stack:

- `react-base.toml`: shared React guidance, `/review-react` and `/review-typescript`.
- `react-native.toml`: Metro and JS log guidance, and `/rn-upgrade`.
- `flutter.toml`: Flutter instructions, MCP servers and permissions, and `/flutter-upgrade`.
- `swift.toml`: `review-swift` for Swift language and ownership checks.
- `swiftui.toml`: shared SwiftUI instructions and `review-swiftui` for presentation,
  accessibility, layout, navigation, localization, and input.
- `macos.toml`: native Mac window, menu, keyboard, and document interaction guidance.

Typical declarations:

| Project | `kits` |
|---|---|
| React Native app | `["mobile", "react-base", "react-native"]` |
| Flutter app | `["mobile", "flutter"]` |
| React web app | `["web", "react-base"]` |
| Native SwiftUI Mac app | `["desktop", "swift", "swiftui", "macos"]` |
| SwiftUI app on iOS | `["mobile", "swift", "swiftui"]` |
| Tauri or Electron app | `["desktop"]` plus its language kits |

`design-workbench` provides catalog setup, design exploration, refresh, and commit-linked
history. Web frontends, including Tauri and Electron, use Storybook; React Native can use
on-device or web stories. Unsupported renderers such as SwiftUI, AppKit, and Flutter call for a
platform-specific preview approach. Adding a kit makes the workflow available; it does not
install preview tooling or onboard a catalog. `design-review` critiques screens and flows, and
`design-workbench` calls it, so both sit in the same platform kits. Projects without a UI
(backend, CLI, library-only, VM tooling) get neither. `macos-vm` remains a separate optional
machine-specific kit.

`macos-vm.toml` is for projects that test in a disposable Tart guest. Its instructions tell
agents to clone the shared `base-macos-27` image per run, respect the two-guest limit, and
delete the clone afterwards. Its `macos-vm` skill owns the VM lifecycle, guest control and the
iTerm2 helper. `references/base-image.md` records what the base contains and how it was built.

`backend.toml` is for API services with a compose-run database. It selects guidance on local
services (per-checkout ports through splashdown, teardown after integration runs), migrations
and seeds, staying off deployed environments, and keeping a committed OpenAPI spec or client
in step with its routes. Its permissions make every `railway` command ask. Pair it with a
language kit such as `typescript`.

`typescript.toml` selects `review-typescript` for type design and
`codebase-review-typescript` for whole-codebase structural evidence. The latter is discovered
by `codebase-review` after the kit is rendered into a project. It packages dependency-cruiser,
ESLint-complexity and Git-churn collection without adding dependencies to that project.
React kits keep their existing selections; add `typescript` explicitly to opt into this
structural analysis alongside a framework kit. Both linked and vendored kits carry its scripts.

`onboard.toml` is for repos you are getting to know rather than shipping in. It selects
`code-tour`, which walks through existing code, and `code-guide`, which coaches you through
writing a feature yourself in checkpointed steps. It is meant for stealth sources:
`loadout kit add onboard --stealth NAME`.

Keeping them here version-controls the config centrally without making it global: a kit
reaches only a project that asks for it by name, so a bundled skill never pollutes sessions in
unrelated projects.

A project opts in:

```
loadout init project --harness claude
loadout kit add mobile --linked
loadout kit add flutter --linked     # kits = ["mobile", "flutter"]
```

Native mobile projects can use `mobile` alone. Shared instructions concatenate once in
first-reference order.

A kit is a **source**, sitting below the project's own fragments. Later kits and
then project entries replace whole same-named skills and MCP servers. Permissions use the
existing deny-wins merge; `opencode.extra` follows last-tier precedence. Repeated permission,
skill, and MCP parts still participate at each kit's position.

Linked kits (resolved from `~/ac`) update on the next project `loadout sync`. Running
`loadout kit add <name> --vendored` instead copies the manifest and only its referenced parts
into the project's `loadout/kits/`, with one shared copy per part. Qualified names such
as `ac/flutter` place the manifest and parts under `loadout/kits/ac/`; use consistent
qualification for kits sharing parts.

`loadout kit sync <name>` previews updates and checks recorded content hashes. A changed
shared part lists every affected selected vendored kit and requires confirmation; a
local edit in any affected copy blocks the update. Run normal `loadout sync` afterwards to
regenerate project outputs.

**Migrating a vendored directory:** `kit sync` cannot convert a directory into a catalog
manifest. Back up the existing `loadout/kits/` outside that catalog, compare local
customizations with the upstream parts, and move the old selected kit directories out
of the catalog. Run `loadout kit add <name> --vendored` for every selected kit, including
`mobile` if it remains declared, then carry local customizations into the project's own
fragments and run `loadout sync`. Keep the backup until the regenerated output is verified.
Linked projects already using `kits` need only `loadout sync`.

**Migrating the template spelling:** loadout refuses the old names rather than accepting
aliases. In each consuming project's `loadout/config.toml`, rename `templates = [...]` to
`kits = [...]` and `[template.<name>]` provenance tables to `[kit.<name>]`. Rename any
vendored `loadout/templates/` folder to `loadout/kits/`, preserving its files and hashes.
Then run `loadout kit list`, `loadout sync`, and `loadout check` in that project.
Source catalogs use `kits/`; an explicit source `use` list must select `kits` as well.

Project-only skills live in `loadout/kits/skills/<name>/` and are selected by manifests,
not in `loadout/skills/`, so they are never rendered globally. Moving a skill between the two
changes where it renders, and the next `loadout sync` retires the copies it no longer renders:
it deletes each file it recorded writing (under `~/.config/loadout/written/`), then the skill
folder if that leaves it empty. A file loadout did not write keeps its folder, and outputs
written before that record existed were never tracked, so those still need deleting by hand.

Kits cover config only; machine prerequisites (e.g. `npx`, `uvx`, `dart` for the Flutter
MCP servers) must be installed separately.

**`aiconf` and `templates/deploy.py` were retired**; loadout's kit mechanism replaced them.
Projects deployed by the old system keep working — their files are plain and still read — but
are no longer managed. Migrate one by running the opt-in above, then `git rm --cached` whatever
loadout now generates (`init` gitignores those paths but does not untrack them). Delete only
`.aiconf/` entirely — both `aiconf` and `aiperm`, which wrote the rest of it, are retired.

### Considered but not bundled

- **`chrome-devtools-mcp`** (Chrome DevTools for Agents v1, May 2026) — Chrome team's MCP
  server with Lighthouse audits, performance traces, heap snapshots, network/CPU throttling,
  Chrome extension dev, WebMCP debugging. Complements the `web` kit's `agent-browser`
  (driving the page) with DevTools-grade *inspection* of the page. Not bundled by default
  because most web projects don't need it day-to-day and both speak CDP — running both
  against the same Chrome requires pointing chrome-devtools-mcp at agent-browser's instance
  via `--browser-url`, which is fiddly enough to opt into per-project. Install as a Claude
  Code plugin: `/plugin install chrome-devtools-mcp@chrome-devtools-plugins` after
  `/plugin marketplace add ChromeDevTools/chrome-devtools-mcp`.
