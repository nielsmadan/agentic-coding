# On an interactive SSH login (the phone), offer the running tmux sessions.
# Esc in the picker leaves a plain shell; TMX_NO_AUTO=1 turns it off.
if [[ -o interactive && -n $SSH_CONNECTION && -z $TMUX && -z $TMX_NO_AUTO && -t 0 && -t 1 ]]; then
  tmx --auto
fi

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
