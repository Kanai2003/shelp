# shelp shell integration for bash. Load it from ~/.bashrc with:
#   eval "$(shelp init bash)"
# `shelp <request>` then puts the suggested command on your next prompt line.
# It is never run for you: read it, edit it if needed, press Enter yourself.
# Alt-s (Esc s) turns the text you have typed on the prompt into a command.

__shelp_cmd=

# Bound to the terminal's reply to a status request (ESC [ 0 n): fills the line.
__shelp_insert() {
  if [ -n "$__shelp_cmd" ]; then
    READLINE_LINE=$__shelp_cmd
    READLINE_POINT=${#READLINE_LINE}
  fi
  __shelp_cmd=
}

# Alt-s: replace the current line (the request) with the command.
__shelp_line() {
  [ -n "$READLINE_LINE" ] || return 0
  local out
  out=$(command shelp --hook --shell bash -- "$READLINE_LINE")
  if [ -n "$out" ]; then
    READLINE_LINE=$out
    READLINE_POINT=${#READLINE_LINE}
  fi
}

# Ask the terminal for a status report; its answer arrives as input, after this
# function returns, and readline runs __shelp_insert. Echo is off while we wait for
# the answer so it does not show up as "^[[0n".
__shelp_queue() {
  __shelp_cmd=$1
  local saved
  saved=$(stty -g 2>/dev/null) || saved=
  [ -n "$saved" ] && stty -echo -icanon 2>/dev/null
  printf '\033[5n' >/dev/tty
  if [ -n "$saved" ]; then
    local _
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
      read -t 0 && break
      sleep 0.01
    done
    stty "$saved" 2>/dev/null
  fi
}

shelp() {
  case "${1-}" in
    ""|init|daemon|-h|--help|-V|--version|--json|--raw)
      command shelp "$@"; return ;;
    status|stop|models)
      if [ $# -eq 1 ] || [ "$2" = -h ]; then command shelp "$@"; return; fi ;;
  esac
  local out rc
  for out in "$@"; do   # these print something else than a command
    case "$out" in
      --) break ;;
      --json|--raw|--help|--version) command shelp "$@"; return ;;
    esac
  done
  out=$(command shelp --hook --shell bash "$@")
  rc=$?
  [ -n "$out" ] || return $rc
  if [[ $- == *i* ]] && [ "${BASH_VERSINFO[0]:-0}" -ge 4 ] && [ -t 0 ] && [ -t 1 ]; then
    history -s -- "$out"
    __shelp_queue "$out"
  else
    printf '%s\n' "$out"
  fi
  return $rc
}

if [[ $- == *i* ]] && [ "${BASH_VERSINFO[0]:-0}" -ge 4 ]; then
  bind -x '"\e[0n": __shelp_insert'
  bind -x '"\es": __shelp_line'
fi
