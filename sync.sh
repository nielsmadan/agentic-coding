#!/bin/bash
# Reconcile this machine's agentic-coding config with the repo.
#
# Idempotent and non-interactive: safe to re-run any time config changes
# (a new skill, permission, global fragment, or settings edit). This is the
# "run more than once" half of setup. install.sh calls it, then layers the
# one-time interactive bootstrap (MCP servers, .zshrc) on top.
#
# What it does:
#   - regenerate permission + global-instruction files straight to the paths the
#     agents read (loadout owns those; nothing is staged in this repo first)
#   - apply the remaining symlinks (skip-if-correct; back up a real file, never
#     clobber) for the files other generators still stage here
#   - relink the Codex/Pi skill subset and Pi permission policy
#
# Usage: ./sync.sh [--profile NAME | --autonomous | --normal]
#   With no flag it uses the profile recorded in loadout's machine config,
#   defaulting to "default". An explicit flag overrides AND is persisted there.

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MACHINE_CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/loadout/config.toml"

# --- Profile resolution ---
# loadout's machine config is the only store: it names this machine's source and
# profile, and `loadout sync --global` reads both. Selecting a profile is now
# entirely "write it here" — nothing downstream picks between staged files.
write_machine_config() {
  mkdir -p "$(dirname "$MACHINE_CONFIG")"
  printf 'source = "%s"\nprofile = "%s"\n' "$SCRIPT_DIR" "$1" > "$MACHINE_CONFIG"
}

EXPLICIT_PROFILE=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --autonomous) EXPLICIT_PROFILE="autonomous" ;;
    --normal)     EXPLICIT_PROFILE="default" ;;
    --profile)
      if [[ $# -lt 2 || ! "$2" =~ ^[a-zA-Z0-9_-]+$ ]]; then
        echo "--profile requires a profile name" >&2
        exit 1
      fi
      EXPLICIT_PROFILE="$2"
      if [[ "$EXPLICIT_PROFILE" != default && ! -f "$SCRIPT_DIR/$EXPLICIT_PROFILE.toml" ]]; then
        echo "Unknown profile: $EXPLICIT_PROFILE" >&2
        exit 1
      fi
      shift
      ;;
    -h|--help)
      echo "Usage: $0 [--profile NAME | --autonomous | --normal]"
      echo "  Reconciles machine config with the repo. Uses the profile in"
      echo "  $MACHINE_CONFIG when no flag is given (default: default)."
      exit 0
      ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
  shift
done

if [[ -n "$EXPLICIT_PROFILE" ]]; then
  write_machine_config "$EXPLICIT_PROFILE"
elif [[ ! -f "$MACHINE_CONFIG" ]]; then
  write_machine_config "default"
fi

PROFILE="$(sed -n 's/^profile *= *"\(.*\)"/\1/p' "$MACHINE_CONFIG" | tail -1)"
PROFILE="${PROFILE:-default}"

select_setup_profile() {
  local profile="$1"
  if [[ "${AC_SYNC_STUDIO_HARNESSES:-}" == 1 ]]; then
    printf '%s\n' studio
  elif [[ "$profile" == default || -f "$SCRIPT_DIR/$profile.toml" ]]; then
    printf '%s\n' "$profile"
  else
    printf 'Profile %s is external to this checkout. Select Studio harness setup explicitly.\n' "$profile" >&2
    return 1
  fi
}

SETUP_PROFILE="$(select_setup_profile "$PROFILE")"

# These profiles launch agents without nono. The Studio must also never
# carry agent-chromium, which is logged into the user's real accounts.
case "$SETUP_PROFILE" in
  unsandboxed|studio) USES_NONO=false ;;
  *) USES_NONO=true ;;
esac
case "$SETUP_PROFILE" in
  studio) HAS_AGENT_CHROMIUM=false ;;
  *) HAS_AGENT_CHROMIUM=true ;;
esac
case "$SETUP_PROFILE" in
  studio) LINKS_GH=true ;;
  *) LINKS_GH=false ;;
esac

# --- Locally-developed Claude plugins: "name:built-marketplace-path" ---
# Only the marketplace registration lives here. `~/.claude/plugins/known_marketplaces.json`
# is an install registry Claude rewrites itself, so loadout cannot render it (ADR 0015).
# The enabling half is `enabledPlugins` in loadout/settings/claude.json.
LOCAL_MARKETPLACES=(
  "mouthfeel:$HOME/wrksp/oss/mouthfeel/dist/claude"
)
if [[ $USES_NONO == false ]]; then
  LOCAL_MARKETPLACES=()
fi

# --- Symlinks: "source:destination" ---
# Only files this repo still stages. Everything loadout generates is written
# straight to its destination (see the [instructions.*] and [permissions.*]
# blocks in loadout.toml), so it needs no link.
SYMLINKS=(
  # nono sandbox. Each <agent>-local profile extends its nolabs-ai pack, which
  # must be pulled first (`nono pull nolabs-ai/<agent>`) — without the pack the
  # profile is inert. agent-common carries the grants they all share.
  "$SCRIPT_DIR/nono/agent-common.json:$HOME/.config/nono/profiles/agent-common.json"
  "$SCRIPT_DIR/nono/agent-private.json:$HOME/.config/nono/profiles/agent-private.json"
  "$SCRIPT_DIR/nono/claude-local.json:$HOME/.config/nono/profiles/claude-local.json"
  "$SCRIPT_DIR/nono/codex-local.json:$HOME/.config/nono/profiles/codex-local.json"
  "$SCRIPT_DIR/nono/opencode-local.json:$HOME/.config/nono/profiles/opencode-local.json"
  "$SCRIPT_DIR/nono/pi-local.json:$HOME/.config/nono/profiles/pi-local.json"
  "$SCRIPT_DIR/nono/droid-local.json:$HOME/.config/nono/profiles/droid-local.json"
  "$SCRIPT_DIR/nono/cursor-local.json:$HOME/.config/nono/profiles/cursor-local.json"
  "$SCRIPT_DIR/nono/antigravity-local.json:$HOME/.config/nono/profiles/antigravity-local.json"
  # Shell
  "$SCRIPT_DIR/.airc:$HOME/.airc"
  # bin/ is on PATH in interactive shells via .airc.d/00-path.zsh. launchd jobs
  # source no shell config, so these are also linked into ~/.local/bin, which
  # their plists put on PATH. sops-exec is additionally what ~/rc's editor
  # wrappers call, so it must resolve without ~/.airc having been sourced.
  "$SCRIPT_DIR/bin/jina-fetch:$HOME/.local/bin/jina-fetch"
  "$SCRIPT_DIR/bin/sops-exec:$HOME/.local/bin/sops-exec"
  "$SCRIPT_DIR/bin/cf-as:$HOME/.local/bin/cf-as"
  "$SCRIPT_DIR/bin/agent-chromium:$HOME/.local/bin/agent-chromium"
  # The hooks and plugins that report the sandbox status and statusline call these from here.
  "$SCRIPT_DIR/bin/agent-sandbox-status:$HOME/.local/bin/agent-sandbox-status"
  "$SCRIPT_DIR/bin/antigravity-statusline:$HOME/.local/bin/antigravity-statusline"
  "$SCRIPT_DIR/bin/agent-device-daemon:$HOME/.local/bin/agent-device-daemon"
  # On the Studio, shells that skip ~/.airc (Codex runs a fresh login shell) would
  # otherwise find mise's gh, which ignores the per-owner tokens.
  "$SCRIPT_DIR/bin/gh:$HOME/.local/bin/gh"
  # pratfall. The advisor-* and cmdgen-* profiles back /second-opinion and the
  # llmcli.zsh command generators.
  "$SCRIPT_DIR/pratfall/config.toml:${XDG_CONFIG_HOME:-$HOME/.config}/pratfall/config.toml"
)

# Destinations loadout now writes directly, which earlier versions of this
# script symlinked back into the repo. Left in place, a link would make loadout
# write through it and recreate the staged copy.
RETIRED_LINKS=(
  "$HOME/.claude/CLAUDE.md"
  "$HOME/.claude/mcp-permissions.json"
  "$HOME/.claude/settings.json"
  "$HOME/.claude/hooks"
  "$HOME/.codex/rules"
  "$HOME/.codex/AGENTS.md"
  "$HOME/.pi/agent/AGENTS.md"
  "$HOME/.pi/agent/extensions/pi-permission-system/config.json"
  "$HOME/.pi/agent/settings.json"
  "$HOME/.config/opencode/opencode.json"
  "$HOME/.pi/agent/mcp.json"
)

# Retired repo symlinks that should be removed rather than materialised.
# Each entry is "old-source:destination" so only links to that exact target are removed.
REMOVED_LINKS=(
  "$SCRIPT_DIR/bin/callboard-autojoin:$HOME/.local/bin/callboard-autojoin"
)

# agent-private.json holds machine-specific grants (client names, private paths)
# and is gitignored, so a fresh clone has none. Every <agent>-local profile
# extends it, so it must exist — create an empty one rather than fail.
seed_private_profile() {
  local target="$SCRIPT_DIR/nono/agent-private.json"
  [[ -f "$target" ]] && return
  printf '%s\n' '{' '  "meta": { "name": "agent-private" },' '  "filesystem": {}' '}' > "$target"
  echo "✓  Created empty $target (gitignored; add machine-specific grants here)"
}

# nono ignores a grant whose path does not exist ("... does not exist and will be
# ignored"), so a tool that creates its state directory lazily can never create
# it: the grant is skipped for being absent, and the mkdir is then denied. Only
# an unsandboxed step can break that cycle. List directories granted in
# nono/agent-common.json that nothing else creates first.
seed_granted_state_dirs() {
  local dir
  for dir in "$HOME/.config/callboard" \
             "$HOME/.local/share/callboard" \
             "$HOME/.config/bellhop" \
             "$HOME/.local/state/bellhop" \
             "$HOME/.local/state/mouthfeel" \
             "$HOME/Library/pnpm/global" \
             "$HOME/Library/pnpm/package-manager-store" \
             "$HOME/.gradle/notifications" \
             "$HOME/.gradle/.tmp" \
             "$HOME/.gradle/android" \
             "$HOME/.tart"; do
    [[ -d "$dir" ]] && continue
    mkdir -p "$dir"
    echo "✓  Created $dir (granted in nono/agent-common.json; nono skips absent paths)"
  done
}

# The sandbox denies login.keychain-db, and that is where Xcode keeps the WWDR
# intermediates — without them an Apple Development cert cannot build a chain and
# codesign fails with errSecInternalComponent. Copy them into the granted signing
# keychain, and re-apply the partition list so securityd authorises codesign
# instead of falling through to a SecurityAgent prompt no sandbox can answer.
sync_agent_signing_keychain() {
  local kc="$HOME/Library/Keychains/agent-signing.keychain-db"
  [[ -f "$kc" ]] || return 0

  local tmp imported=0
  tmp="$(mktemp -d)"
  security find-certificate -a -c "Apple Worldwide Developer Relations" -p \
    "$HOME/Library/Keychains/login.keychain-db" 2>/dev/null \
    | awk -v d="$tmp" '/BEGIN/{n++} n{print > (d "/src" n ".pem")}'
  security find-certificate -a -c "Apple Worldwide Developer Relations" -p "$kc" 2>/dev/null \
    | awk -v d="$tmp" '/BEGIN/{n++} n{print > (d "/have" n ".pem")}'

  local have="" f fp
  for f in "$tmp"/have*.pem; do
    [[ -e "$f" ]] || continue
    have+="$(openssl x509 -in "$f" -noout -fingerprint -sha256 2>/dev/null) "
  done
  for f in "$tmp"/src*.pem; do
    [[ -e "$f" ]] || continue
    openssl x509 -in "$f" -noout -checkend 0 >/dev/null 2>&1 || continue
    fp="$(openssl x509 -in "$f" -noout -fingerprint -sha256 2>/dev/null)"
    [[ -n "$fp" && "$have" == *"$fp"* ]] && continue
    security import "$f" -k "$kc" -T /usr/bin/codesign >/dev/null 2>&1 && imported=$((imported+1))
  done
  rm -rf "$tmp"
  [[ $imported -gt 0 ]] && echo "✓  Imported $imported WWDR intermediate(s) into agent-signing.keychain-db"

  if security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "" "$kc" >/dev/null 2>&1; then
    :
  else
    echo "!  Could not set the partition list on agent-signing.keychain-db (is it password-protected?)."
    echo "   Sandboxed codesign will prompt-and-fail until you run:"
    echo "   security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k <password> \"$kc\""
  fi

  # This keychain is reachable from every sandbox, so it carries device-build
  # certificates only. A Distribution or Developer ID key here could sign software
  # that ships off this machine.
  local shippable
  shippable="$(security find-certificate -a "$kc" 2>/dev/null \
    | grep -cE '"labl".*(Apple Distribution|Developer ID)' || true)"
  if [[ "${shippable:-0}" -gt 0 ]]; then
    echo "!  $shippable Distribution/Developer ID certificate(s) in agent-signing.keychain-db."
    echo "   Sandboxed agents can sign with these. Remove unless deliberate:"
    echo "   security delete-identity -Z <sha1> \"$kc\""
  fi
}

# Only login.keychain-db is unlocked at login, so after every reboot the signing
# keychain is locked and the first sandboxed codesign raises an unlock dialog no
# sandbox can answer — surfacing as an unrelated-looking CodeSign failure. A
# RunAtLoad agent unlocks it (empty password) at each login.
sync_agent_signing_unlock() {
  [[ -f "$HOME/Library/Keychains/agent-signing.keychain-db" ]] || return 0
  local label="com.nielsmadan.unlock-agent-signing-keychain"
  local dest="$HOME/Library/LaunchAgents/$label.plist"
  create_symlink "$SCRIPT_DIR/launchd/$label.plist" "$dest"
  if ! launchctl print "gui/$(id -u)/$label" >/dev/null 2>&1; then
    launchctl bootstrap "gui/$(id -u)" "$dest" && echo "✓  Loaded $label"
  fi
}

sync_agent_chromium_autostart() {
  local label="com.nielsmadan.agent-chromium"
  local dest="$HOME/Library/LaunchAgents/$label.plist"
  create_symlink "$SCRIPT_DIR/launchd/$label.plist" "$dest"
  if ! launchctl print "gui/$(id -u)/$label" >/dev/null 2>&1; then
    if launchctl bootstrap "gui/$(id -u)" "$dest"; then
      echo "✓  Loaded $label"
    else
      echo "!  Could not load $label. It will start at the next login." >&2
    fi
  fi
}

# agent-device's daemon is shared by every agent and runs with the permissions of
# whoever started it: unsandboxed, it lets a sandboxed client write anywhere through
# it. Left to the agents it also exits after five idle minutes, so each reboot or
# quiet spell hands the next start to whichever session comes first. This agent
# starts it under nono with idle shutdown off at login and restarts it if it dies.
sync_agent_device_daemon() {
  [[ -x "$HOME/.local/share/mise/shims/agent-device" ]] || command -v agent-device >/dev/null || return 0
  local label="com.nielsmadan.agent-device-daemon"
  local dest="$HOME/Library/LaunchAgents/$label.plist"
  create_symlink "$SCRIPT_DIR/launchd/$label.plist" "$dest"
  if ! launchctl print "gui/$(id -u)/$label" >/dev/null 2>&1; then
    launchctl bootstrap "gui/$(id -u)" "$dest" && echo "✓  Loaded $label"
  fi
}

# ~/.npmrc is NOT granted, and must not exist: it sits in nono's deny_credentials
# group, and yarn 1 opens it on every invocation, resolving the path through
# os.homedir() so no env var redirects it. Absent, the open returns ENOENT and yarn
# proceeds; present — even empty — it returns EPERM and every commit in a repo whose
# pre-commit hook runs yarn fails. `npm login` without --userconfig recreates it.
warn_if_npmrc_exists() {
  local rc="$HOME/.npmrc"
  [[ -e "$rc" ]] || return 0
  echo "!  $rc exists. It is denied to every sandboxed agent, so yarn fails with"
  echo "   EPERM and commits break in repos whose pre-commit hook runs yarn."
  if grep -qiE "_authToken|_password|_auth[[:space:]]*=" "$rc" 2>/dev/null; then
    echo "   It holds a credential — keep it out of the sandbox's reach:"
    echo "     npm login --userconfig \"$HOME/.npmrc-publish\"   # publish with the same flag"
    echo "   then remove $rc"
  else
    echo "   It holds no credential; an empty file still trips the deny. Remove it:"
    echo "     rm \"$rc\""
  fi
}

# Pratfall profiles are consumed by /second-opinion and llmcli.zsh. A config
# error there surfaces as an opaque per-invocation failure much later, so
# validate it here rather than at first use. prat itself is optional: the public
# variant of /second-opinion calls the agent CLIs directly.
validate_pratfall_config() {
  if ! command -v prat >/dev/null 2>&1; then
    echo "!  prat not on PATH. /second-opinion and ccli/cxcli/occli need it:"
    echo "     https://github.com/nielsmadan/pratfall"
    return 0
  fi
  prat --config "${XDG_CONFIG_HOME:-$HOME/.config}/pratfall/config.toml" config validate
}

# Autonomous profiles get a copy without command_prefix instead of the link.
# Dispatcher jobs run prat with an env they restricted on purpose, and a
# sops-exec prefix would re-inject the whole store over it.
render_autonomous_pratfall_config() {
  local source="$SCRIPT_DIR/pratfall/config.toml"
  local dest="${XDG_CONFIG_HOME:-$HOME/.config}/pratfall/config.toml"
  local body
  body="$(grep -v '^[[:space:]]*command_prefix[[:space:]]*=' "$source")"
  if [[ $USES_NONO == false ]]; then
    if ! body="$(codex_advisor_read_only <<<"$body")"; then
      echo "✗  a Codex advisor in $source no longer has the danger-full-access line sync.sh replaces" >&2
      return 1
    fi
  fi
  mkdir -p "$(dirname "$dest")"
  # Writing through the old link would overwrite the repo source.
  [[ -L "$dest" ]] && rm "$dest"
  {
    echo "# Generated by $SCRIPT_DIR/sync.sh ($PROFILE profile) from $source; edit that file and re-sync."
    printf '%s\n' "$body"
  } > "$dest"
  if [[ $USES_NONO == false ]]; then
    echo "✓  Rendered without command_prefix, Codex advisors read-only: $dest"
  else
    echo "✓  Rendered without command_prefix: $dest"
  fi
}

# Without nono, Codex's own Seatbelt sandbox starts, so the Codex advisors can be
# read-only. approval_policy never stops the base config's auto-reviewer from
# approving an escalation out of it.
codex_advisor_read_only() {
  awk '
    /^\[/ {
      if (codex && !swapped) missed = 1
      codex = ($0 ~ /^\[profiles\.advisor-codex/)
      swapped = 0
      advisors += codex
    }
    /^[[:space:]]*"--sandbox", "danger-full-access",[[:space:]]*$/ {
      print "  \"--sandbox\", \"read-only\","
      print "  \"-c\", \"approval_policy=\\\"never\\\"\","
      swapped = 1
      next
    }
    /^[^#]*danger-full-access/ { missed = 1 }
    { print }
    END { exit missed || !advisors || (codex && !swapped) }
  '
}

# Non-interactive symlink: correct link → skip; wrong link → silently relink
# (a symlink holds no data); a real file/dir where a link belongs → back it up
# (never rm -rf unattended), then link.
create_symlink() {
  local source="$1"
  local dest="$2"

  if [[ ! -e "$source" ]]; then
    echo "⚠️  Source does not exist: $source (skipping)"
    return
  fi

  if [[ -L "$dest" ]]; then
    if [[ "$(readlink "$dest")" == "$source" ]]; then
      echo "✓  Already linked: $dest"
      return
    fi
    rm -f "$dest"                              # wrong symlink — no data to lose
  elif [[ -e "$dest" ]]; then
    local bak="$dest.bak.$(date +%Y%m%d%H%M%S)"
    mv "$dest" "$bak"                          # real file/dir — preserve it
    echo "↩  Backed up existing $dest -> $bak"
  fi

  mkdir -p "$(dirname "$dest")"
  ln -s "$source" "$dest"
  echo "✓  Linked: $dest -> $source"
}

# Replace a repo-pointing symlink with a real file holding the same content, so
# the destination is never empty for even an instant and a machine without
# loadout keeps the config it already had. loadout overwrites it next.
materialise_link() {
  local dest="$1"

  if [[ ! -L "$dest" ]]; then
    return
  fi
  if [[ "$(readlink "$dest")" != "$SCRIPT_DIR/"* ]]; then
    return    # someone else's link — not ours to break
  fi
  if [[ ! -e "$dest" ]]; then
    rm -f "$dest"                              # dangling; nothing to preserve
    echo "✓  Removed dangling link: $dest"
    return
  fi

  cp -RL "$dest" "$dest.materialising"
  rm -f "$dest"
  mv "$dest.materialising" "$dest"
  echo "✓  Unlinked from repo, now written directly: $dest"
}

materialise_nono_skill_link() {
  local dest="$HOME/.config/opencode/skills/nono-sandbox"

  # `return 0`, not a bare `return`: a bare one inherits the failed test's status,
  # and under `set -e` that aborts the whole sync. This function converts the link
  # into a real directory, so from its second run onwards the first test is false —
  # which silently killed every sync after the first successful materialisation.
  [[ -L "$dest" ]] || return 0
  [[ "$(readlink "$dest")" == "$HOME/.config/nono/packages/"* ]] || return 0

  if [[ -e "$dest" ]]; then
    cp -RL "$dest" "$dest.materialising"
    rm -f "$dest"
    mv "$dest.materialising" "$dest"
  else
    rm -f "$dest"
    mkdir -p "$dest"
  fi
  echo "✓  Detached generated OpenCode skill from nono's signed package store"
}

remove_retired_link() {
  local source="$1"
  local dest="$2"

  [[ -L "$dest" ]] || return 0
  [[ "$(readlink "$dest")" == "$source" ]] || return 0
  rm -f "$dest"
  echo "✓  Removed retired link: $dest"
}

retire_links() {
  for dest in "${RETIRED_LINKS[@]}"; do
    materialise_link "$dest"
  done
  local entry source dest
  for entry in "${REMOVED_LINKS[@]}"; do
    source="${entry%%:*}"
    dest="${entry##*:}"
    remove_retired_link "$source" "$dest"
  done
}

generate_loadout() {
  if ! command -v loadout &>/dev/null; then
    echo "⚠️  loadout not found on PATH — instructions and permission config NOT regenerated"
    echo "    (this repo no longer stages copies of them, so whatever is already on"
    echo "     this machine stays as-is; install loadout from its repo with 'just install')"
    return
  fi

  echo "Generating global instructions and agent permission config with loadout..."
  if loadout sync --global; then
    echo "✓  Instructions and permission config up to date"
  else
    echo "⚠️  loadout sync failed — reconciliation stopped" >&2
    return 1
  fi
}

sync_claude_plugins() {
  [[ ${#LOCAL_MARKETPLACES[@]} -gt 0 ]] || return 0
  echo ""
  echo "Registering local Claude plugin marketplaces..."

  if ! command -v claude &>/dev/null; then
    echo "⚠️  Claude CLI not found — skipping marketplace registration"
    return
  fi
  if ! command -v python3 &>/dev/null; then
    echo "⚠️  python3 not found — skipping marketplace registration"
    return
  fi

  local entry name path
  for entry in "${LOCAL_MARKETPLACES[@]}"; do
    name="${entry%%:*}"
    path="${entry#*:}"

    if [[ ! -d "$path" ]]; then
      echo "⚠️  $name not built yet: $path (skipping)"
      continue
    fi
    if python3 -c 'import json, os, sys
registry = os.path.expanduser("~/.claude/plugins/known_marketplaces.json")
known = json.load(open(registry)) if os.path.exists(registry) else {}
sys.exit(0 if sys.argv[1] in known else 1)' "$name"; then
      echo "✓  $name marketplace already configured"
      continue
    fi
    if claude plugin marketplace add "$path"; then
      echo "✓  Added $name marketplace"
    else
      echo "⚠️  Failed to add $name marketplace"
    fi
  done
}

# install_copy <source/> <dest> <path kept from the old dest, or ""> <path to drop>...
install_copy() {
  local source="$1" dest="${2:?}" keep="$3" kept="" excluded
  shift 3
  if [[ -n "$keep" && -d "$dest/$keep" ]]; then
    kept="$(mktemp -d)"
    mv "$dest/$keep" "$kept/keep"
  fi
  rm -rf "${dest:?}"
  cp -a "$source" "$dest"
  for excluded in "$@"; do rm -rf "${dest:?}"/$excluded; done
  if [[ -n "$kept" ]]; then
    rm -rf "${dest:?}/$keep"
    mkdir -p "$(dirname "$dest/$keep")"
    mv "$kept/keep" "$dest/$keep"
    rmdir "$kept"
  fi
}

# Each mods/<name> loads from a copy: ~/.claude/mods (CLAUDE_CODE_PLUGIN_DIRS in the claude
# settings) and, with a pi/ folder, the pi agent dir's mods/ (`extensions` in
# loadout/settings/pi.json), so a half-saved edit never reloads in the sessions watching it. The
# type declarations Claude Code writes into its copy come back for `tsc -p mods/<name>`.
sync_mods() {
  [[ -d "$SCRIPT_DIR/mods" ]] || return 0
  echo ""
  echo "Installing mods..."
  local pi_dir="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}" source name dest
  for source in "$SCRIPT_DIR"/mods/*/; do
    name="$(basename "$source")"
    dest="$HOME/.claude/mods/$name"
    mkdir -p "$(dirname "$dest")"
    install_copy "$source" "$dest" .claude-plugin/types .claude-plugin/types pi 'tests/pi-*'
    # A read-only checkout (/opt/ac on the Studio) keeps the types it shipped with.
    if [[ -d "$dest/.claude-plugin/types" && -w "$source" ]]; then
      rm -rf "${source:?}.claude-plugin/types"
      cp -a "$dest/.claude-plugin/types" "${source}.claude-plugin/types"
    fi
    if [[ ! -f "${source}pi/index.ts" ]]; then
      echo "✓  $name (Claude Code)"
      continue
    fi
    dest="$pi_dir/mods/$name"
    mkdir -p "$(dirname "$dest")"
    install_copy "$source" "$dest" "" .claude-plugin hooks tests tsconfig.json
    echo "✓  $name (Claude Code, pi)"
  done
}

# `nono update` appends the codex pack's developer_instructions block at the end of
# ~/.codex/config.toml, where it lands inside the last table and Codex refuses the
# whole file. On its next update nono also deletes everything between its markers,
# including settings Codex wrote there. Remove the markers and that one key.
strip_nono_codex_block() {
  command -v python3 &>/dev/null || return 0
  python3 "$SCRIPT_DIR/codex/strip_nono_block.py"
}

# --- Reconcile ---
echo "Syncing agentic coding config... (${PROFILE} profile)"
echo ""

retire_links
materialise_nono_skill_link
echo ""
generate_loadout
echo ""

strip_nono_codex_block
echo ""
if [[ $USES_NONO == true ]]; then
  seed_private_profile
  seed_granted_state_dirs
  sync_agent_signing_keychain
  sync_agent_signing_unlock
  warn_if_npmrc_exists
fi

for entry in "${SYMLINKS[@]}"; do
  source="${entry%%:*}"
  dest="${entry##*:}"
  if [[ $USES_NONO == false && "$source" == "$SCRIPT_DIR/nono/"* ]]; then
    continue
  fi
  if [[ $HAS_AGENT_CHROMIUM == false && "$source" == "$SCRIPT_DIR/bin/agent-chromium" ]]; then
    continue
  fi
  if [[ $LINKS_GH == false && "$source" == "$SCRIPT_DIR/bin/gh" ]]; then
    continue
  fi
  if [[ "$SETUP_PROFILE" != default && "$source" == "$SCRIPT_DIR/pratfall/config.toml" ]]; then
    render_autonomous_pratfall_config
    continue
  fi
  create_symlink "$source" "$dest"
done
echo ""
if [[ $HAS_AGENT_CHROMIUM == true ]]; then
  sync_agent_chromium_autostart
fi
if [[ $USES_NONO == true ]]; then
  sync_agent_device_daemon
fi

validate_pratfall_config
echo ""

sync_claude_plugins
sync_mods
if command -v codex &>/dev/null && command -v python3 &>/dev/null; then
  "$SCRIPT_DIR/bin/codex-statusline" --install
fi
if [[ "$SETUP_PROFILE" != studio ]] && command -v agy &>/dev/null; then
  "$SCRIPT_DIR/bin/sync-antigravity-policy"
fi
if [[ "${AC_SYNC_STUDIO_HARNESSES:-}" != 1 ]] && command -v rl &>/dev/null; then
  "$SCRIPT_DIR/bin/sync-ringleader-config"
fi

echo ""
echo "✓  Sync complete (${PROFILE} profile)."
