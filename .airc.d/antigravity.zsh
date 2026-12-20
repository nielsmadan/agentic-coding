agy() {
  if [[ -n $AGENT_SANDBOX || -n $AGENT_REQUIRE_SANDBOX || -n $AGENT_FORCE_SANDBOX ]]; then
    print -u2 -r -- "agy: no nono profile; Antigravity uses its native terminal sandbox"
    return 78
  fi
  AGENT_HARNESS=antigravity AGY_CLI_DISABLE_AUTO_UPDATE=true sops-exec agy "$@"
}
