# shelp shell integration for zsh. Load it from ~/.zshrc with:
#   eval "$(shelp init zsh)"
# `shelp <request>` then puts the suggested command on your next prompt line.
# It is never run for you: read it, edit it if needed, press Enter yourself.
# Alt-s (Esc s) turns the text you have typed on the prompt into a command.

function shelp {
  case "${1-}" in
    ""|init|daemon|-h|--help|-V|--version|--json|--raw)
      command shelp "$@"; return ;;
    status|stop|models)
      if [[ $# == 1 || $2 == -h ]]; then command shelp "$@"; return; fi ;;
  esac
  local out rc
  for out in "$@"; do   # these print something else than a command
    case "$out" in
      --) break ;;
      --json|--raw|--help|--version) command shelp "$@"; return ;;
    esac
  done
  out="$(command shelp --hook --shell zsh "$@")"
  rc=$?
  if [[ -n $out ]]; then
    if [[ -o interactive ]]; then
      print -s -- "$out"
      print -z -- "$out"
    else
      print -r -- "$out"
    fi
  fi
  return $rc
}

# Requests often contain ? or * ("what is my ip?"): do not glob them.
alias shelp='noglob shelp'

function __shelp_widget {
  [[ -n $BUFFER ]] || return 0
  local out
  zle -I
  out="$(command shelp --hook --shell zsh -- "$BUFFER" </dev/null)"
  if [[ -n $out ]]; then
    BUFFER=$out
    CURSOR=${#BUFFER}
  fi
  zle reset-prompt
}

if [[ -o interactive ]]; then
  zle -N __shelp_widget
  bindkey '\es' __shelp_widget
fi
