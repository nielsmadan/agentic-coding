# Agent CLIs run inside the nono sandbox, with sops-injected secrets.
#
# These wrappers live here rather than in ~/rc/.zshrc because they are agent
# tooling — but that means ~/rc/.zshrc must NOT also define them: it sources
# ~/.airc first and would otherwise override every one.
#
# DOCKER_HOST is explicit because ~/.docker/config.json sits in nono's permanent
# deny group, so docker cannot read its context and falls back to a socket colima
# does not create.
#
# OTHER_SWIFT_FLAGS disables swiftc's macro-plugin sandbox: Seatbelt cannot nest,
# so it fails with `sandbox_apply: Operation not permitted` inside nono. Set here
# rather than in each project so contributors are unaffected. xcodebuild also
# needs -IDEPackageSupportDisableManifestSandbox=1 and
# -IDEPackageSupportDisablePluginExecutionSandbox=1, which are NSUserDefaults and
# cannot come from the environment.
#
# SSL_CERT_FILE replaces the login keychain for TLS trust. Codex's Rust stack
# reads trust settings from ~/Library/Keychains/login.keychain-db, and granting
# that file opened the whole unlocked keychain to every agent. The PEM bundle
# carries the same public roots; a CA added only to the keychain will not be
# trusted by sandboxed agents.
#
# bin/sandbox-shims holds wrappers for tools whose inner-sandbox switch is an
# NSUserDefault rather than an env var, so argv is the only channel. Only the
# sandbox wrapper prepends it; 00-path.zsh puts bin/ alone on the interactive
# PATH, which keeps the shims off the user's own shell.
#
# DISABLE_AUTOUPDATER keeps Claude Code from nagging about an update it cannot
# install: ~/.local/share/claude and the ~/.local/bin/claude symlink are read-only
# here on purpose, since claude-raw executes whatever that symlink resolves to.
# claude-raw picks the update up instead.
#
# VHS_NO_SANDBOX makes vhs pass --no-sandbox to the Chrome it drives; without it
# recording dies at `could not open ttyd`. Chrome additionally needs the
# com.google.Chrome. mach-register rule in nono/agent-common.json — both are
# required, neither is sufficient alone.
#
# --silent covers claude, opencode, cursor, devin and antigravity only: claude and opencode draw a
# fullscreen TUI that does not reclaim the region nono's capability banner writes
# to, so the banner shows through their scroll area; cursor-agent writes an
# in-use marker into its read-only install dir on every start, so its exit
# summary would report that harmless denial each time; devin probes other tools'
# config (~/.claude.json, Zed's settings, ~/.copilot/skills) on every run, which
# would be reported the same way, as would agy's read of Antigravity's
# credential-user-scope file. It suppresses nono's own
# output wholesale, exit summary included; the child's own denial errors are
# unaffected.
#
# NONO_NO_SAVE_PROMPT turns off nono's post-exit "Review denied paths" screen,
# where every entry starts as grant and Enter confirms. Saving re-serialises the
# profile through a rename, replacing the symlink into $AC_DIR/nono with a regular
# file that edits to the repo no longer reach. Grants go into nono/*.json instead.
#
# Working in these repos means writing outside ~/wrksp (loadout sync, these
# wrappers themselves), which the sandbox exists to prevent — so claude, codex and agy
# route to their -raw variant here. AGENT_FORCE_SANDBOX=1 overrides. pi and
# opencode have no raw variant and are unaffected.
: ${AC_DIR:=${0:A:h:h}}
AGENT_RAW_DIRS=("$AC_DIR" "$HOME/rc")

_agent_unsandboxed_profile() {
  [[ -n $AGENT_FORCE_SANDBOX || -n $AGENT_REQUIRE_SANDBOX ]] && return 1
  local config="${XDG_CONFIG_HOME:-$HOME/.config}/loadout/config.toml"
  [[ -f "$config" ]] || return 1
  python3 -c 'import sys, tomllib
with open(sys.argv[1], "rb") as handle:
    config = tomllib.load(handle)
sys.exit(config.get("profile") not in ("unsandboxed", "studio", "studio-agents"))' "$config"
}

_agent_raw_dir() {
  [[ -n $AGENT_FORCE_SANDBOX || -n $AGENT_REQUIRE_SANDBOX ]] && return 1
  local dir here=${PWD:A}
  for dir in "${AGENT_RAW_DIRS[@]}"; do
    dir=${dir:A}
    [[ $here == $dir || $here == $dir/* ]] && return 0
  done
  return 1
}

_agent_sandboxed() {
  local profile=$1 cmd=$2
  local -a nono_options=()
  [[ $profile == (claude|opencode|cursor|devin|antigravity)-local ]] && nono_options+=(--silent)
  shift 2
  if _agent_unsandboxed_profile; then
    sops-exec "$cmd" "$@"
  elif command -v nono >/dev/null 2>&1 && [ -f "$HOME/.config/nono/profiles/$profile.json" ]; then
    PATH="$AC_DIR/bin/sandbox-shims:$AC_DIR/bin:$PATH" \
    AGENT_SANDBOX=1 \
    AGENT_SANDBOX_PROFILE="$profile" \
    DOCKER_HOST="unix://$HOME/.colima/default/docker.sock" \
    OTHER_SWIFT_FLAGS='$(inherited) -disable-sandbox' \
    AGENT_BROWSER_ARGS=--no-sandbox \
    VHS_NO_SANDBOX=true \
    DISABLE_AUTOUPDATER=1 \
    NONO_NO_SAVE_PROMPT=1 \
    SSL_CERT_FILE=/etc/ssl/cert.pem \
      sops-exec nono run "${nono_options[@]}" -p "$profile" -- "$cmd" "$@"
  elif [[ -n $AGENT_REQUIRE_SANDBOX ]]; then
    print -u2 -r -- "$cmd: refusing to run unsandboxed (AGENT_REQUIRE_SANDBOX is set)"
    command -v nono >/dev/null 2>&1 || print -u2 -r -- "  nono not on PATH"
    [[ -f "$HOME/.config/nono/profiles/$profile.json" ]] || print -u2 -r -- "  no profile at ~/.config/nono/profiles/$profile.json"
    return 78
  else
    sops-exec "$cmd" "$@"
  fi
}
