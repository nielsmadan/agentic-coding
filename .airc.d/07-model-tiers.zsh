_agent_model_tier() {
  local provider=$1 tier=$2
  local -A presets
  case $provider in
    anthropic)
      presets=(
        low claude-haiku-5-5:high
        mid claude-sonnet-5-5:high
        high claude-fable-5-2:low
        xhigh claude-fable-5-2:medium
        max claude-fable-5-2:max
      )
      ;;
    openai)
      presets=(
        low gpt-6.2-sol:low
        mid gpt-6.2-sol:medium
        high gpt-6.2-sol:max
        xhigh gpt-6.3-astra:high
        max gpt-6.3-astra:max
      )
      ;;
    google-ai-ultra)
      presets=(
        low gemini-3.5-flash-lite:low
        mid gemini-4-hydrogen:medium
        high gemini-4-neon:medium
        xhigh gemini-4-neon:xhigh
        max gemini-4-carbon:high
      )
      ;;
    *) return 1 ;;
  esac
  [[ -n $tier && -n ${presets[$tier]} ]] || return 1
  print -r -- "${presets[$tier]}"
}
