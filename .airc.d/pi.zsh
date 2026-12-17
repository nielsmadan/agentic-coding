# No -raw variant: pi is never run outside the sandbox.
pi() { AGENT_HARNESS=pi _agent_sandboxed pi-local pi "$@"; }

_pix_default_preset() { print -r -- 'gpt-6.2-sol:max'; }
_pig_default_preset() { _agent_model_tier google-ai-ultra high; }

_pi_with_model_tier() {
  local provider=$1 default_preset_command=$2 preset
  shift 2
  if preset=$(_agent_model_tier "$provider" "${1:-}"); then
    shift
  else
    preset=$("$default_preset_command") || return
  fi
  pi --provider "$provider" --model "$preset" "$@"
}

# Subscription-backed Codex model; plain `pi` keeps the Token Pass default.
# --provider stops a missing ChatGPT login from resolving the id on OpenRouter.
pix() { _pi_with_model_tier openai _pix_default_preset "$@"; }
pig() { _pi_with_model_tier google-ai-ultra _pig_default_preset "$@"; }

# The GX10's own model through the llm router; this router model never overflows to a hosted one.
pi10() { pi --provider gx10 --model qwen3.8-flash-next "$@"; }

# Claude API credits from the Max plan. The key is stored under another name so
# Claude Code never picks it up; map it only inside the sandboxed pi process.
picc() {
  AGENT_HARNESS=pi _agent_sandboxed pi-local sh -c \
    'ANTHROPIC_API_KEY=$ANTHROPIC_COUNT_TOKENS_KEY exec pi "$@"' picc \
    --model anthropic/claude-sonnet-5-5:high "$@"
}

picof() {
  local session
  session="$(command picof)" || return
  pi --fork "$session" "$@"
}
