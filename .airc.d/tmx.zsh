# stewards picks a running steward's tmux session to attach to; Esc leaves a plain shell.
alias stewards='tmx stewards'

# ta NAME attaches to that tmux session; plain ta opens the tmx picker.
ta() {
  if (( $# )); then
    tmux attach-session -t "=$1"
  else
    tmx
  fi
}
_ta() { compadd -- ${(f)"$(tmux list-sessions -F '#S' 2>/dev/null)"}; }
(( $+functions[compdef] )) && compdef _ta ta
