# Under nono, --no-server keeps agy from attaching to a shared server started
# outside the sandbox, and its terminal sandbox is a nested Seatbelt profile.
_AGY_SANDBOXED_FLAGS=(--no-server --settings '{"enableTerminalSandbox":false}')

_agy_raw_launch() { AGENT_HARNESS=antigravity AGY_CLI_DISABLE_AUTO_UPDATE=true sops-exec agy "$@"; }

agy() {
  if [[ -n $AGENT_SANDBOX ]]; then
    AGENT_HARNESS=antigravity AGY_CLI_DISABLE_AUTO_UPDATE=true command agy "${_AGY_SANDBOXED_FLAGS[@]}" "$@"
    return
  fi
  if _agent_unsandboxed_profile; then
    _agy_raw_launch "$@"
    return
  fi
  if _agent_raw_dir; then
    print -u2 -r -- "agy: unsandboxed (${PWD:A})"
    _agy_raw_launch "$@"
    return
  fi
  local -a flags=()
  command -v nono >/dev/null 2>&1 && [[ -f "$HOME/.config/nono/profiles/antigravity-local.json" ]] && flags=("${_AGY_SANDBOXED_FLAGS[@]}")
  AGENT_HARNESS=antigravity AGY_CLI_DISABLE_AUTO_UPDATE=true _agent_sandboxed antigravity-local agy "${flags[@]}" "$@"
}

agy-raw() { _agy_raw_launch "$@"; }
