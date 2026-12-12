# Screening refuses every send without OPENROUTER_API_KEY, which only agent launches inject.
callboard() {
  if [[ -n ${OPENROUTER_API_KEY-} ]]; then
    command callboard "$@"
  else
    sops-exec callboard "$@"
  fi
}
