#!/usr/bin/env bash
# Real-terminal test of the shell hooks: drives an interactive bash (and zsh, if installed)
# inside tmux with a fake `shelp` binary, and checks that the suggested command lands on
# the next prompt line and is NOT executed.
#   usage: tests/hooks_tmux.sh [path/to/real/shelp]   (default: target/debug/shelp)
set -u
here=$(cd "$(dirname "$0")/.." && pwd)
real=${1:-${CARGO_TARGET_DIR:-$here/target}/debug/shelp}
[ -x "$real" ] || { echo "build first: $real not found"; exit 1; }
command -v tmux >/dev/null || { echo "SKIP: tmux not installed"; exit 0; }

work=$(mktemp -d "${TMPDIR:-/tmp}/shelp-hooks.XXXXXX")
sock="$work/tmux.sock"
trap 'tmux -S "$sock" kill-server 2>/dev/null; rm -rf "$work"' EXIT
mkdir -p "$work/bin"
sentinel="$work/SENTINEL"
fail=0

# Fake shelp: `init` is delegated to the real binary so the real scripts are tested.
cat >"$work/bin/shelp" <<FAKE
#!/usr/bin/env bash
if [ "\${1-}" = init ]; then exec "$real" "\$@"; fi
for a in "\$@"; do
  if [ "\$a" = --hook ]; then
    echo "touch $sentinel" >&2
    echo "confirm · Creates the sentinel file. Review before running." >&2
    echo "touch $sentinel"
    exit 0
  fi
done
echo "passthrough: \$*"
FAKE
chmod +x "$work/bin/shelp"
"$real" init bash >"$work/hook.bash"
"$real" init zsh >"$work/hook.zsh"

t() { tmux -S "$sock" "$@" 2>/dev/null; }
pane() { t capture-pane -p -t test; }
wait_for() { # pattern, timeout in 0.1 s
  local i
  for ((i = 0; i < ${2:-50}; i++)); do
    pane | grep -qF -- "$1" && return 0
    sleep 0.1
  done
  return 1
}
check() { # name, condition result
  if [ "$2" = 0 ]; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi
}
last_prompt_line() { pane | grep -F 'PROMPT>' | tail -n 1; }

run_shell() { # shell name, start command
  local name=$1
  t kill-server 2>/dev/null
  rm -f "$sentinel"
  t new-session -d -s test -x 200 -y 50 "$2"
  wait_for 'PROMPT>' || { echo "FAIL $name: no prompt"; pane; fail=1; return; }

  t send-keys -t test 'shelp kill port 3000' Enter
  wait_for "PROMPT>touch $sentinel" 30
  check "$name: command placed on the next prompt line" $?
  pane | grep -qF '^[[0n'
  [ $? -ne 0 ]; check "$name: no DSR reply garbage on screen" $?
  pane | grep -qF 'confirm · Creates the sentinel file.'
  check "$name: card shown" $?
  pane | grep -qxF "touch $sentinel"
  check "$name: card shows the command above the prompt" $?
  sleep 0.3
  [ ! -e "$sentinel" ]; check "$name: command NOT executed" $?

  # clearing the prompt line drops the command, but the card still shows it
  t send-keys -t test C-u
  sleep 0.2
  [ "$(last_prompt_line)" = 'PROMPT>' ]; check "$name: Ctrl-U clears the prompt line" $?
  pane | grep -qxF "touch $sentinel"
  check "$name: command still readable after clearing the line" $?
  [ ! -e "$sentinel" ]; check "$name: clearing does not execute" $?

  # put it back (bash: history -s / zsh: print -s), then it runs only when the user presses Enter
  t send-keys -t test Up
  wait_for "PROMPT>touch $sentinel" 30
  check "$name: command is in history (Up brings it back)" $?
  t send-keys -t test Enter
  for _ in $(seq 30); do [ -e "$sentinel" ] && break; sleep 0.1; done
  [ -e "$sentinel" ]; check "$name: runs after the user presses Enter" $?
  rm -f "$sentinel"

  t send-keys -t test 'shelp models' Enter
  wait_for 'passthrough: models' 30
  check "$name: subcommands pass through" $?

  # Alt-s: the typed text becomes the command
  t send-keys -t test 'clear' Enter
  sleep 0.3
  t send-keys -t test 'make a sentinel file'
  sleep 0.2
  t send-keys -t test Escape s
  wait_for "PROMPT>touch $sentinel" 30
  check "$name: Alt-s replaces the line with the command" $?
  sleep 0.2
  [ ! -e "$sentinel" ]; check "$name: Alt-s does not execute" $?
  t send-keys -t test C-c
  if [ $fail -ne 0 ]; then echo "--- pane ($name) ---"; pane; fi
}

cat >"$work/bashrc" <<RC
PS1='PROMPT>'
PATH="$work/bin:\$PATH"
eval "\$(shelp init bash)"
RC
run_shell bash "env -i HOME=$work TERM=screen-256color PATH=$PATH bash --noprofile --rcfile $work/bashrc -i"

# bash non-interactive: just prints the command
out=$(PATH="$work/bin:$PATH" bash -c "source $work/hook.bash; shelp kill port 3000" 2>/dev/null)
[ "$out" = "touch $sentinel" ]; check "bash non-interactive: prints the command" $?
[ ! -e "$sentinel" ]; check "bash non-interactive: command NOT executed" $?

# options that print something else than a command, anywhere in the request
for sh in bash zsh; do
  command -v $sh >/dev/null || continue
  for args in 'list files --json' '--model s135 --raw list files' 'stop -h'; do
    out=$(PATH="$work/bin:$PATH" $sh -c "source $work/hook.$sh; shelp $args" 2>/dev/null)
    [ "$out" = "passthrough: $args" ]; check "$sh: shelp $args" $?
  done
  out=$(PATH="$work/bin:$PATH" $sh -c "source $work/hook.$sh; shelp -- explain --json" 2>/dev/null)
  [ "$out" = "touch $sentinel" ]; check "$sh: words after -- are the request" $?
done

if command -v zsh >/dev/null; then
  mkdir -p "$work/zdot"
  cat >"$work/zdot/.zshrc" <<RC
PS1='PROMPT>'
PATH="$work/bin:\$PATH"
eval "\$(shelp init zsh)"
RC
  run_shell zsh "env -i HOME=$work ZDOTDIR=$work/zdot TERM=screen-256color PATH=$PATH zsh -i"
else
  echo "SKIP zsh: not installed"
fi

[ $fail -eq 0 ] && echo "all hook tests passed"
exit $fail
