#!/bin/bash
input=$(cat)
hooks_dir=$(dirname "${BASH_SOURCE[0]}")

eval "$(printf '%s' "$input" | jq -L "$hooks_dir" -r '
include "weekly-usage";
def used: if . == null or .used_percentage == null then "" else (.used_percentage | round) end;
def left: if . == null or .resets_at == null then ""
  else ((.resets_at - now) | if . < 0 then 0 else . end | floor) end;
def cache_state: if . == null then ""
  elif .caching_observed != true then "unknown"
  elif .warm != true or (.expires_at != null and .expires_at <= now) then "cold"
  else "warm" end;
# rate_limits date from the last request, and only the cache expiry tells when that was
def requested_at: .prompt_cache | {"5m": 300, "1h": 3600}[.ttl | tostring] as $ttl
  | if $ttl != null and (.expires_at | type) == "number" then [.expires_at - $ttl, now] | min | floor else null end;
def usage_snapshot:
  requested_at as $at | if $at != null and (.rate_limits.seven_day | (.used_percentage | type) == "number" and .used_percentage >= 0 and .used_percentage <= 100 and (.resets_at | type) == "number" and .resets_at > now)
  then {captured_at: $at, rate_limits} | tojson
  else "" end;
@sh "current_dir=\(.workspace.current_dir // .cwd) model_name=\(.model.display_name // "Unknown Model") ctx_pct=\(.context_window.used_percentage // 0 | floor) effort=\(.effort.level // "") fast_mode=\(if .fast_mode then "1" else "" end) seven_d=\(.rate_limits.seven_day | used) seven_today=\(.rate_limits.seven_day | today_left(now)) seven_left=\(.rate_limits.seven_day | left) cache_state=\(.prompt_cache | cache_state) cache_left=\(.prompt_cache | {resets_at: .expires_at} | left) usage_snapshot=\(usage_snapshot)"')"

if [ "${1:-}" = "--capture-usage" ] && [ -z "$ANTHROPIC_BASE_URL" ] && [ -n "$usage_snapshot" ]; then
  printf '%s\n' "$usage_snapshot" | python3 "$hooks_dir/capture-usage.py" \
    "${XDG_DATA_HOME:-$HOME/.local/share}/ringleader/claude-limits.json" 2>/dev/null
fi

E=$'\033'
sep_str="${E}[2m │ ${E}[0m"

ctx_color() {
  if [ "$1" -ge 90 ]; then printf '\033[38;5;167m'
  elif [ "$1" -ge 70 ]; then printf '\033[38;5;173m'
  elif [ "$1" -ge 45 ]; then printf '\033[38;5;179m'
  else printf '\033[38;5;108m'; fi
}

ctx_bar() {
  local pct=$1 width=10 filled empty fill pad
  filled=$((pct * width / 100))
  [ "$filled" -gt "$width" ] && filled=$width
  empty=$((width - filled))
  [ "$filled" -gt 0 ] && printf -v fill "%${filled}s"
  [ "$empty" -gt 0 ] && printf -v pad "%${empty}s"
  printf '%s%s\033[0m\033[2m%s\033[0m' "$(ctx_color "$pct")" "${fill// /▓}" "${pad// /░}"
}

fmt_left() {
  local d=$(($1 / 86400)) h=$((($1 % 86400) / 3600)) m=$((($1 % 3600) / 60))
  if [ "$d" -gt 0 ]; then printf '%dd%dh' "$d" "$h"
  elif [ "$h" -gt 0 ]; then printf '%dh%02dm' "$h" "$m"
  else printf '%dm' "$m"; fi
}

window() {
  local pct=$1 today=$2 left=$3 l
  window_out="${pct}%"
  window_w=$((${#pct} + 1))
  # what is left of today's share of the weekly window
  local alw=$((100 / 7)) c
  if [ -n "$today" ]; then
    if [ "$today" -ge 0 ]; then c=32
    elif [ "$today" -ge $((-alw)) ]; then c=33
    else c=31; fi
    if [ "$today" -gt 0 ]; then window_out+=" ${E}[${c}m+${today}${E}[0m"; window_w=$((window_w + 2 + ${#today}))
    elif [ "$today" -eq 0 ]; then window_out+=" ${E}[36m0${E}[0m"; window_w=$((window_w + 2))
    else window_out+=" ${E}[${c}m${today}${E}[0m"; window_w=$((window_w + 1 + ${#today})); fi
  fi
  if [ -n "$left" ]; then
    l=$(fmt_left "$left")
    window_out+=" ${E}[37m${l}${E}[0m"
    window_w=$((window_w + 1 + ${#l}))
  fi
}

# prio 100 is pinned; lower values are dropped first when two lines will not fit
segs=(); widths=(); prios=()
add_seg() { prios+=("$1"); widths+=("$2"); segs+=("$3"); }

label_prefix=${STATUSLINE_LABEL:+$STATUSLINE_LABEL }
if [ -n "$AGENT_SANDBOX" ]; then
  sandbox_icon="${E}[32m🔒${E}[0m"
else
  sandbox_icon="${E}[31m🥩${E}[0m"
fi
add_seg 100 "$((${#label_prefix} + 2))" "$label_prefix$sandbox_icon"

if [ -f "$current_dir/pubspec.yaml" ]; then
  if grep -q "flutter:" "$current_dir/pubspec.yaml" 2>/dev/null; then
    add_seg 30 10 "${E}[35m📱 Flutter${E}[0m"
  else
    add_seg 30 10 "${E}[35m🎯 Flutter${E}[0m"
  fi
fi

model_name=$(printf '%s' "$model_name" | sed -E 's/ *\(.*\)$//; s/^Claude //' | tr '[:upper:]' '[:lower:]' | tr -d ' ')
model_seg="${E}[33m🤖 ${model_name}${E}[0m"
model_w=$((3 + ${#model_name}))
if [ -n "$fast_mode" ]; then
  model_seg+=" ${E}[33m⚡${E}[0m"
  model_w=$((model_w + 3))
fi
if [ -n "$effort" ]; then
  model_seg+=" ${E}[35m${effort}${E}[0m"
  model_w=$((model_w + 1 + ${#effort}))
fi
add_seg 60 "$model_w" "$model_seg"

add_seg 80 $((3 + 10 + 1 + ${#ctx_pct} + 1)) \
  "🧠 $(ctx_bar "$ctx_pct")$(ctx_color "$ctx_pct") ${ctx_pct}%${E}[0m"

if [ -n "$cache_state" ]; then
  cache_icon="❔"
  cache_color="${E}[2m"
  cache_text=""
  if [ "$cache_state" = "warm" ]; then
    cache_icon="🔥"
    cache_color="${E}[32m"
    if [ -n "$cache_left" ]; then
      if [ "$cache_left" -lt 60 ]; then cache_text=" <1m"
      else cache_text=" ~$(fmt_left "$cache_left")"; fi
      [ "$cache_left" -le 300 ] && cache_color="${E}[33m"
    fi
  elif [ "$cache_state" = "cold" ]; then
    if [ "$ctx_pct" -ge 50 ]; then cache_icon="🥶"; else cache_icon="🧊"; fi
    cache_color="${E}[33m"
  fi
  add_seg 75 $((2 + ${#cache_text})) "${cache_color}${cache_icon}${cache_text}${E}[0m"
fi

if [ -n "$seven_d" ]; then
  window "$seven_d" "$seven_today" "$seven_left"
  add_seg 70 $((3 + window_w)) "⏳ ${window_out}"
fi

# greedy left-to-right pack into at most $max_lines rows; sets line_of[] and lines_used
max_lines=${STATUSLINE_MAX_LINES:-2}
pack() {
  local avail=$1 i w cur=0 line=0
  lines_used=1
  for i in "${!segs[@]}"; do
    [ -z "${segs[$i]}" ] && continue
    w=${widths[$i]}
    if [ "$cur" -eq 0 ]; then cur=$w
    elif [ $((cur + 3 + w)) -le "$avail" ]; then cur=$((cur + 3 + w))
    else line=$((line + 1)); lines_used=$((lines_used + 1)); cur=$w; fi
    line_of[$i]=$line
  done
}

line_of=()
if [ -n "$COLUMNS" ]; then
  while :; do
    pack $((COLUMNS - 2))
    [ "$lines_used" -le "$max_lines" ] && break
    victim=-1 low=100
    for i in "${!segs[@]}"; do
      [ -z "${segs[$i]}" ] && continue
      if [ "${prios[$i]}" -lt "$low" ]; then low=${prios[$i]} victim=$i; fi
    done
    [ "$victim" -lt 0 ] && break
    segs[$victim]=""
  done
else
  for i in "${!segs[@]}"; do line_of[$i]=0; done
fi

first=1 prev_line=-1
for i in "${!segs[@]}"; do
  [ -z "${segs[$i]}" ] && continue
  if [ "${line_of[$i]}" -ne "$prev_line" ]; then
    [ "$first" -eq 0 ] && printf '\n'
    prev_line=${line_of[$i]}
  else
    printf '%s' "$sep_str"
  fi
  printf '%s' "${segs[$i]}"
  first=0
done
printf '%s' "${E}[0m"
