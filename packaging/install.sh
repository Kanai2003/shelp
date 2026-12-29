#!/bin/sh
# shelp installer (POSIX sh).
#
#   curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh
#   curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh -s -- --with-s135 -y
#   curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh -s -- --model s135
#
# NOTE FOR CI: this file must be uploaded as a release asset named `install.sh` on every
# shelp release, so the .../releases/latest/download/install.sh URL above works.
#
# Options:
#   --version X    install release vX (default: latest; env SHELP_VERSION)
#   --model M      main model: g270-v4 (default, latest), s135 (smaller, faster), g270-v2 or g270
#                  (older; env SHELP_INSTALL_MODEL). s135 replaces g270-v4 in the packages; the older
#                  ones have no package: downloaded into $SHELP_PREFIX/share/shelp/models next to g270-v4.
#                  Any choice other than g270-v4: also set model = "M" in ~/.config/shelp/config.toml
#                  (printed at the end) or use `shelp --model M`.
#   --with-s135    also install the optional s135 model (env SHELP_WITH_S135=1)
#   -y, --yes      do not ask before running sudo / apt (needed when there is no terminal)
#   --dry-run      print what would be done; download and change nothing
#   -h, --help     this help
# Environment:
#   SHELP_BASE_URL  releases base URL (default https://github.com/Kanai2003/shelp/releases);
#                   assets are fetched from $SHELP_BASE_URL/latest/download/<name>,
#                   $SHELP_BASE_URL/download/v<version>/<name>
#   SHELP_MODELS_URL model files base URL (default https://huggingface.co/Kanai2003/shelp/resolve/main);
#                   models are fetched from $SHELP_MODELS_URL/shelp-<m>/shelp-<m>.gguf and
#                   checked against $SHELP_MODELS_URL/SHA256SUMS
#   SHELP_PREFIX    install prefix for the non-packaged installs (default ~/.local)
#   SHELP_USE_BREW=1 on macOS, install with Homebrew (`brew tap kanai2003/tap`) instead of
#                   the release tarball. Off by default: the tap is not published yet.
#   SHELP_NO_APT=1  on Linux, do not use apt (use the user-local install from the .deb files)
#   XDG_CACHE_HOME  where unfinished model downloads wait (default ~/.cache), in shelp-install/
#   NO_COLOR        any value: no colours
#
# Output: on a terminal, short steps with one progress line per download. When the output is
# not a terminal (a pipe, a log file, CI) or TERM=dumb: plain lines, no escape codes.
#
# What it does:
#   Debian/Ubuntu (apt), amd64/arm64: downloads shelp_<arch>.deb + shelp-model-g270-v4_all.deb
#     (+ shelp-model-s135_all.deb) and SHA256SUMS, checks them, runs
#     `sudo apt install ./shelp_<arch>.deb ./shelp-model-g270-v4_all.deb`.
#   Other Linux with glibc, amd64/arm64: unpacks the same .deb files into ~/.local (needs tar and xz).
#   Alpine and other musl systems: no ready-made build yet, stops and says so.
#   macOS Apple Silicon: the tarball + model from the release into ~/.local
#     (or `brew tap kanai2003/tap && brew install shelp` with SHELP_USE_BREW=1).
#   A model that is already installed and has the hash listed in SHA256SUMS is not downloaded.
#   A model download that breaks off is continued, now or by the next run.
# Exit codes: 0 ok (or command printed for you to run), 1 error / unsupported, 2 usage.

set -eu

BASE_URL="${SHELP_BASE_URL:-https://github.com/Kanai2003/shelp/releases}"
BASE_URL="${BASE_URL%/}"
VERSION="${SHELP_VERSION:-latest}"
WITH_S135="${SHELP_WITH_S135:-0}"
MODEL="${SHELP_INSTALL_MODEL:-g270-v4}"
PREFIX="${SHELP_PREFIX:-$HOME/.local}"
YES=0
DRY=0
TAP="kanai2003/tap"
TMP=""
CHILD=""

# Unfinished model downloads are kept here; $KEEP is this folder or $TMP (see keep_dir).
case "${XDG_CACHE_HOME:-}" in
  /*) CACHE="$XDG_CACHE_HOME/shelp-install" ;;
  *) CACHE="$HOME/.cache/shelp-install" ;;
esac
KEEP=""

# ---------- output ----------

# UI=1: stdout and stderr are both a terminal that understands cursor movement.
UI=0
if [ -t 1 ] && [ -t 2 ]; then
  case "${TERM:-dumb}" in dumb) ;; *) UI=1 ;; esac
fi

IND="" CMD_IND="  " BOLD="" DIM="" RED="" GREEN="" YELLOW="" CYAN="" RESET=""
if [ "$UI" = 1 ]; then
  IND="  " CMD_IND="     "
  if [ -z "${NO_COLOR:-}" ]; then
    ESC=$(printf '\033')
    BOLD="${ESC}[1m" DIM="${ESC}[2m" RED="${ESC}[31m" GREEN="${ESC}[32m"
    YELLOW="${ESC}[33m" CYAN="${ESC}[36m" RESET="${ESC}[0m"
  fi
fi

# Symbols: ASCII unless the locale is UTF-8 (the Linux text console has no font for these).
OK_MARK="+" BAD_MARK="x" WARN_MARK="!" BAR_ON="#" BAR_OFF="-" SPIN="| / - \\"
case "${TERM:-}:${LC_ALL:-${LC_CTYPE:-${LANG:-}}}" in
  linux:*) ;;
  *[Uu][Tt][Ff]-8*|*[Uu][Tt][Ff]8*)
    OK_MARK="✓" BAD_MARK="✗" BAR_ON="━" BAR_OFF="─" SPIN="⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏" ;;
esac

say() { printf '%s\n' "$*"; }
# info: log lines for plain output; the terminal UI shows the same facts in its own way.
info() { [ "$UI" = 1 ] || printf 'shelp-install: %s\n' "$*" >&2; }
warn() {
  if [ "$UI" = 1 ]; then printf '%s\n' "$IND$YELLOW$WARN_MARK$RESET $*" >&2
  else printf 'shelp-install: %s\n' "$*" >&2; fi
}
die() {
  if [ "$UI" = 1 ]; then
    line_clear
    printf '\n%s\n\n' "$IND$RED$BAD_MARK Error:$RESET $*" >&2
  else
    printf 'shelp-install: error: %s\n' "$*" >&2
  fi
  kept_hint
  exit 1
}
# kept_hint: tell the user when a model download is there for the next run.
kept_hint() {
  [ "$KEEP" = "$CACHE" ] || return 0
  for _k in "$KEEP"/shelp-*; do
    [ -s "$_k" ] || continue
    warn "The model download is kept: run the same command again to continue."
    return 0
  done
}
usage_error() { warn "$*"; exit 2; }

title() { say ""; say "$IND$BOLD$*$RESET"; }
# command_line CMD: a command for the user to copy; never wrapped or shortened.
command_line() { say "$CMD_IND$CYAN$*$RESET"; }
# aside TEXT: a remark under a command.
aside() { say "$CMD_IND$DIM$*$RESET"; }

# line_clear: wipe the progress line, if there is one, and give the cursor back.
PROGRESS=0
line_clear() {
  [ "$PROGRESS" = 1 ] || return 0
  PROGRESS=0
  printf '\r\033[K\033[?25h' >&2
}
# row MARK LABEL SIZE NOTE: one finished item.
COLS=80
row() {
  line_clear
  if [ "$COLS" -lt 40 ]; then printf '%s%s %s\n' "$IND" "$1" "$2" >&2
  else printf '%s%s %-15s %8s  %s\n' "$IND" "$1" "$2" "$3" "$DIM$4$RESET" >&2; fi
}

while [ $# -gt 0 ]; do
  case "$1" in
    --version) [ $# -ge 2 ] || usage_error "--version needs a value"; VERSION="$2"; shift 2 ;;
    --version=*) VERSION="${1#--version=}"; shift ;;
    --model) [ $# -ge 2 ] || usage_error "--model needs a value"; MODEL="$2"; shift 2 ;;
    --model=*) MODEL="${1#--model=}"; shift ;;
    --with-s135) WITH_S135=1; shift ;;
    -y|--yes) YES=1; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help)
      say "shelp installer: sh install.sh [--version X] [--model g270-v4|s135|g270-v2|g270] [--with-s135] [-y] [--dry-run]"
      say "see the comment at the top of install.sh for details"
      exit 0 ;;
    *) usage_error "unknown option: $1" ;;
  esac
done
case "$WITH_S135" in 1|yes|true) WITH_S135=1 ;; *) WITH_S135=0 ;; esac
MODEL="${MODEL#shelp:}"; MODEL="${MODEL#shelp-}"
case "$MODEL" in
  g270-v4|s135|g270-v2|g270) ;;
  *) usage_error "unknown model: $MODEL (choose g270-v4, s135, g270-v2 or g270)" ;;
esac
[ "$MODEL" = s135 ] && WITH_S135=0   # s135 is already the main model

# model_debs: the model packages to install with shelp (g270-v2 and g270 have none: they ride on g270-v4).
model_debs() {
  if [ "$MODEL" = s135 ]; then printf '%s' "shelp-model-s135_all.deb"
  else printf '%s' "shelp-model-g270-v4_all.deb"; fi
  [ "$WITH_S135" = 1 ] && printf ' %s' "shelp-model-s135_all.deb"
  return 0
}

if [ "$VERSION" = "latest" ]; then
  REL_URL="$BASE_URL/latest/download"
else
  VERSION="${VERSION#v}"
  REL_URL="$BASE_URL/download/v$VERSION"
fi
MODELS_URL="${SHELP_MODELS_URL:-https://huggingface.co/Kanai2003/shelp/resolve/main}"
MODELS_URL="${MODELS_URL%/}"

cleanup() {
  set +e   # the terminal may be gone
  if [ -n "$CHILD" ]; then
    kill "$CHILD" 2>/dev/null || true
    wait "$CHILD" 2>/dev/null || true
    CHILD=""
  fi
  line_clear
  [ -n "$TMP" ] && [ -d "$TMP" ] && rm -rf "$TMP"
  if [ "$KEEP" = "$CACHE" ]; then
    rm -f "$KEEP/pid"
    rmdir "$KEEP" 2>/dev/null || true   # unless a download is kept
  fi
  return 0
}
interrupted() {
  set +e
  if [ "$UI" = 1 ]; then line_clear; printf '\n%s\n' "${IND}Cancelled." >&2; fi
  kept_hint
  exit 1
}
trap cleanup EXIT
trap interrupted HUP INT TERM

# ---------- helpers ----------

have() { command -v "$1" >/dev/null 2>&1; }

if have curl; then DOWNLOADER=curl
elif have wget; then
  DOWNLOADER=wget
  if wget --version 2>/dev/null | grep -q '^GNU Wget 1'; then DOWNLOADER=gnuwget; fi
else DOWNLOADER=""; fi

# label_of FILE: the name shown to the user, in $LABEL.
label_of() {
  LABEL="${1##*/}"
  case "$LABEL" in
    *SHA256SUMS) LABEL="Checksums" ;;
    shelp-model-*_all.deb) LABEL="${LABEL#shelp-model-}"; LABEL="Model ${LABEL%_all.deb}" ;;
    shelp-*.gguf) LABEL="${LABEL#shelp-}"; LABEL="Model ${LABEL%.gguf}" ;;
    shelp_*.deb|shelp-*.tar.gz) LABEL="shelp" ;;
  esac
}

# size_of FILE: its size in bytes, in $SIZE (ls, because `wc -c` reads the whole file on some systems).
size_of() {
  # shellcheck disable=SC2046
  set -- $(ls -ln "$1" 2>/dev/null)
  SIZE="${5:-0}"
}

# human BYTES: "2.8 MB" in $HUMAN (1 MB = 1000000 bytes, like apt).
human() {
  if [ "$1" -ge 100000000 ]; then HUMAN="$(($1 / 1000000)) MB"
  elif [ "$1" -ge 1000000 ]; then HUMAN="$(($1 / 1000000)).$(($1 / 100000 % 10)) MB"
  elif [ "$1" -ge 1000 ]; then HUMAN="$(($1 / 1000)) KB"
  else HUMAN="$1 B"; fi
}

# total_size HEADERS: size of the whole file, from the final (2xx) response, in $TOTAL; 0 while unknown.
# When a download continues, Content-Length is only the rest; Content-Range ends in "/<whole size>".
total_size() {
  TOTAL=$(awk '$1 ~ /^HTTP\// { code = $2; len = ""; all = "" }
    tolower($1) == "content-length:" { len = $2; gsub(/[^0-9]/, "", len) }
    tolower($1) == "content-range:" { all = $0; sub(/.*\//, "", all); gsub(/[^0-9]/, "", all) }
    END { if (code == 206) print all; else if (code ~ /^2/) print len }' "$1" 2>/dev/null) || TOTAL=""
  TOTAL="${TOTAL:-0}"
}

# columns: the window width, in $COLS.
columns() {
  # shellcheck disable=SC2046
  set -- $(stty size 2>/dev/null </dev/tty)
  COLS="${2:-80}"
  [ "$COLS" -gt 0 ] 2>/dev/null || COLS=80
}

# draw: the progress line, from $LABEL $SIZE $TOTAL $RATE $COLS. Drops details as the window narrows.
draw() {
  # shellcheck disable=SC2086
  set -- $SPIN
  shift $((TICKS % $#))
  _head=$(printf '%s%s %-15s' "$IND$CYAN" "$1$RESET" "$LABEL")
  human "$SIZE"; _have="$HUMAN"
  human "$RATE"; _speed="$HUMAN/s"
  if [ "$TOTAL" -gt 0 ]; then
    [ "$SIZE" -le "$TOTAL" ] || SIZE="$TOTAL"
    _pct=$((SIZE * 100 / TOTAL))
    human "$TOTAL"
    # "161 / 272 MB": the unit once when both have the same.
    [ "${_have#* }" != "${HUMAN#* }" ] || _have="${_have% *}"
    _tail=$(printf ' %3d%%' "$_pct")
    _len=5 _bar=0
    if [ "$COLS" -ge 50 ]; then
      _tail=$(printf '%s  %14s' "$_tail" "$_have / $HUMAN"); _len=21
    fi
    if [ "$COLS" -ge 60 ]; then
      [ "$RATE" -gt 0 ] || _speed=""
      _tail=$(printf '%s  %9s' "$_tail" "$_speed"); _len=32
    fi
    if [ "$COLS" -ge 72 ]; then
      _eta=""
      if [ "$RATE" -gt 0 ]; then
        _eta=$(((TOTAL - SIZE + RATE - 1) / RATE))
        _eta=$(printf '%d:%02d' $((_eta / 60)) $((_eta % 60)))
      fi
      _tail=$(printf '%s  %s%5s' "$_tail" "$DIM" "$_eta"); _len=39
      if [ "$COLS" -ge 88 ]; then _tail="$_tail${_eta:+ left}"; _len=44; fi
      _tail="$_tail$RESET"
    fi
    # 19: indent, spinner and label; 3: room for the ^C a terminal echoes, without wrapping.
    if [ "$COLS" -ge 34 ]; then _bar=$((COLS - 22 - _len)); fi
    [ "$_bar" -le 30 ] || _bar=30
    _on=$((SIZE * _bar / TOTAL)) _i=0 _fill="" _rest=""
    while [ "$_i" -lt "$_bar" ]; do
      if [ "$_i" -lt "$_on" ]; then _fill="$_fill$BAR_ON"; else _rest="$_rest$BAR_OFF"; fi
      _i=$((_i + 1))
    done
    if [ "$COLS" -lt 25 ]; then _head="$IND"; fi
    printf '\r%s%s%s%s\033[K' "$_head" "$GREEN$_fill$RESET" "$DIM$_rest$RESET" "$_tail" >&2
  elif [ "$SIZE" -gt 0 ] && [ "$COLS" -ge 40 ]; then
    [ "$RATE" -gt 0 ] || _speed=""
    printf '\r%s %s  %s\033[K' "$_head" "$_have" "$_speed" >&2
  elif [ "$COLS" -ge 20 ]; then
    printf '\r%s\033[K' "$_head" >&2
  fi
}

# get URL FILE [continue]: one download with curl or wget, which replaces the (sub)shell, so that
# $! is its process id. Gives up when nothing arrives for 30 seconds.
get() {
  case "$DOWNLOADER" in
    curl)
      # Without --retry when continuing: curl would drop what this try has added.
      if [ -n "${3:-}" ]; then set -- "$1" "$2" -C -; else set -- "$1" "$2" --retry 3; fi
      exec curl -fsSL "$3" "$4" --connect-timeout 30 --speed-limit 1 --speed-time 30 \
        -D "$_hdr" -o "$2" "$1" ;;
    # GNU wget prints the response headers (-S) and errors to stderr.
    gnuwget) if [ -n "${3:-}" ]; then _n=1; else _n=4; fi
      exec wget -nv -S -t "$_n" -T 30 ${3:+-c} -O "$2" "$1" ;;
    *) exec wget -q -T 30 ${3:+-c} -O "$2" "$1" ;;
  esac
}

# transfer URL FILE [continue]: run get, on a terminal in the background with a progress line.
# Sets RC (exit code), CODE (last HTTP status, if known) and WHY (the error message).
transfer() {
  _hdr="$TMP/.headers" _err="$TMP/.errors"
  [ "$DOWNLOADER" = curl ] || _hdr="$_err"
  rm -f "$_hdr" "$_err"
  RC=0
  if [ "$UI" = 1 ]; then
    get "$@" 2>"$_err" &
    CHILD=$!
    watch_child "$2"
    wait "$CHILD" || RC=$?
    CHILD=""
  else
    (get "$@") 2>"$_err" || RC=$?
  fi
  CODE=$(sed -n 's/.*HTTP\/[0-9.]* \([1-5][0-9][0-9]\).*/\1/p' "$_hdr" 2>/dev/null | tail -n 1) || CODE=""
  if [ "$DOWNLOADER" = curl ]; then WHY=$(tail -n 1 "$_err")
  else WHY=$(grep -i 'error\|failed\|unable\|cannot' "$_err" | tail -n 1) || WHY=""; fi
}

# watch_child FILE: draw the progress line until $CHILD has finished writing FILE.
watch_child() {
  PROGRESS=1
  printf '\033[?25l' >&2
  TICKS=0 SIZE=0 TOTAL=0 RATE=0 _now=0 _seen=""
  columns
  while kill -0 "$CHILD" 2>/dev/null; do
    size_of "$1"
    [ "$TOTAL" -gt 0 ] || total_size "$_hdr"
    _t=$(date +%s)
    if [ "$_now" = 0 ]; then _now="$_t"
    elif [ "$_t" -gt "$_now" ]; then
      # Smoothed speed, once a second, not counting the partial first second.
      # A retry starts the file again, so SIZE can go down.
      if [ -n "$_seen" ]; then
        _r=$(((SIZE - _seen) / (_t - _now)))
        [ "$_r" -ge 0 ] || _r=0
        if [ "$RATE" = 0 ]; then RATE="$_r"; else RATE=$(((RATE * 2 + _r) / 3)); fi
      fi
      _now="$_t" _seen="$SIZE"
      columns
    fi
    draw
    TICKS=$((TICKS + 1))
    sleep 0.1 2>/dev/null || sleep 1
  done
}

# failed URL: a download did not work; say why ($WHY) and stop.
failed() {
  if [ "$UI" = 1 ]; then
    row "$RED$BAD_MARK$RESET" "$LABEL" "" "download failed"
    die "download failed: $1${WHY:+
$IND  $WHY}"
  fi
  [ -z "$WHY" ] || say "$WHY" >&2
  die "download failed: $1"
}

# busy TEXT: replace the progress line of $LABEL by TEXT.
busy() {
  [ "$UI" = 1 ] || return 0
  PROGRESS=1
  printf '\r%s  %-15s %s\033[K' "$IND" "$LABEL" "$DIM$1$RESET" >&2
}

# download URL FILE
download() {
  if [ "$DRY" = 1 ]; then say "${IND}would download $1"; return 0; fi
  [ -n "$DOWNLOADER" ] || die "need curl or wget"
  info "downloading $1"
  label_of "$2"
  transfer "$1" "$2"
  [ "$RC" = 0 ] || failed "$1"
  case "$2" in *SHA256SUMS) line_clear ;; *) busy checking ;; esac
}

# owned DIR: DIR is a real folder of this user; its mode goes in $MODE.
owned() {
  # shellcheck disable=SC2046
  set -- $(ls -ldn "$1" 2>/dev/null)
  MODE="${1:-}"
  case "$MODE" in d*) [ "${3:-}" = "$(id -u)" ] ;; *) return 1 ;; esac
}

# keep_dir: choose $KEEP. $CACHE, if it is a folder that only this user can open and no other
# installer is using it; otherwise $TMP, which is private too but does not outlive this run.
keep_dir() {
  [ -z "$KEEP" ] || return 0
  KEEP="$TMP"
  owned "$HOME/." || return 0   # for example root with another user's HOME
  (umask 077; mkdir -p "$CACHE") 2>/dev/null || return 0
  owned "$CACHE" || return 0
  case "$MODE" in drwx--[-S]---*) ;; *) return 0 ;; esac
  _pid=$(cat "$CACHE/pid" 2>/dev/null) || _pid=""
  if [ -n "$_pid" ] && kill -0 "$_pid" 2>/dev/null; then return 0; fi
  (echo $$ > "$CACHE/pid") 2>/dev/null || return 0
  KEEP="$CACHE"
}

# clear_kept: nothing is left to continue after a finished install.
clear_kept() {
  [ -d "$CACHE" ] || return 0
  keep_dir
  [ "$KEEP" != "$CACHE" ] || rm -f "$KEEP"/shelp-*
}

# download_rest URL FILE: download FILE, continuing what is there, also after a lost connection.
# Returns 1 after four tries in a row that got no further.
download_rest() {
  _tries=0 _best=0
  while :; do
    size_of "$2"; _had="$SIZE"
    transfer "$1" "$2" continue
    if [ "$RC" = 0 ]; then
      [ "$CODE" != 200 ] || FROM=0   # wget started over by itself
      return 0
    fi
    # The server cannot continue files (curl's code 33) or has no such part of this one: start over.
    if [ "$_had" -gt 0 ] && { [ "$RC" = 33 ] || [ "$CODE" = 416 ]; }; then
      info "cannot continue; starting over"
      rm -f "$2"; FROM=0
      continue
    fi
    size_of "$2"
    case "$CODE" in 408|429) ;; 4*) return 1 ;; esac
    if [ "$_had" -gt 0 ]; then _floor="$_had"; else _floor="$_best"; fi
    if [ "$SIZE" -gt "$_floor" ]; then _tries=0; else _tries=$((_tries + 1)); fi
    [ "$SIZE" -le "$_best" ] || _best="$SIZE"
    [ "$_tries" -lt 4 ] || return 1
    human "$SIZE"
    info "download interrupted${WHY:+ ($WHY)}; trying again from $HUMAN"
    busy "connection lost, trying again"
    sleep $((_tries + 1))
  done
}

# download_model URL FILE SUMSFILE: like download and verify, but continues an unfinished download.
# The unfinished file is named after the hash it must get, so a new model never continues an old one.
download_model() {
  if [ "$DRY" = 1 ]; then download "$1" "$2"; verify "$2" "$3"; return 0; fi
  [ -n "$DOWNLOADER" ] || die "need curl or wget"
  listed "$2" "$3"
  keep_dir
  _part="$KEEP/$_name.$_want"
  for _old in "$KEEP/$_name".*; do [ "$_old" = "$_part" ] || rm -f "$_old"; done
  label_of "$2"
  size_of "$_part"; FROM="$SIZE"
  if [ "$FROM" -gt 0 ]; then busy checking; fi
  if [ "$FROM" -gt 0 ] && [ "$(sha256_of "$_part")" = "$_want" ]; then
    NOTE="verified, downloaded earlier"
    info "using $_name from an earlier run"
  else
    human "$FROM"
    if [ "$FROM" = 0 ]; then info "downloading $1"; else info "continuing $1 from $HUMAN"; fi
    download_rest "$1" "$_part" || failed "$1"
    busy checking
    if [ "$FROM" -gt 0 ] && [ "$(sha256_of "$_part")" != "$_want" ]; then
      info "the continued file is damaged; starting over"
      rm -f "$_part"; FROM=0
      download_rest "$1" "$_part" || failed "$1"
      busy checking
    fi
    human "$FROM"
    [ "$FROM" = 0 ] || NOTE="verified, continued from $HUMAN"
  fi
  # $2 is what gets installed, so that is the copy to verify.
  ln "$_part" "$2" 2>/dev/null || cp "$_part" "$2" || die "cannot write $2"
  verify "$2" "$3"
  NOTE="" _part=""
}

sha256_of() {
  if have sha256sum; then sha256sum "$1" | awk '{print $1}'
  elif have shasum; then shasum -a 256 "$1" | awk '{print $1}'
  elif have openssl; then openssl dgst -sha256 "$1" | awk '{print $NF}'
  else die "need sha256sum, shasum or openssl to verify downloads"; fi
}

# listed FILE SUMSFILE: the hash that SUMSFILE has for FILE's basename ($_name), in $_want.
listed() {
  _name="${1##*/}"
  _want=$(awk -v n="$_name" '{f=$2; sub(/^\*/, "", f); if (f == n) {print $1; exit}}' "$2")
  [ -n "$_want" ] || [ -n "${3:-}" ] || die "$_name is not listed in SHA256SUMS; aborting"
}

# verify FILE SUMSFILE: FILE's basename must be listed in SUMSFILE with a matching hash.
NOTE="" _part=""
verify() {
  if [ "$DRY" = 1 ]; then say "${IND}would verify sha256 of $(basename "$1")"; return 0; fi
  listed "$1" "$2"
  _got=$(sha256_of "$1")
  if [ "$_got" != "$_want" ] && [ "$UI" = 1 ]; then
    label_of "$1"; row "$RED$BAD_MARK$RESET" "$LABEL" "" "checksum mismatch"
  fi
  [ "$_got" = "$_want" ] || [ -z "$_part" ] || rm -f "$_part"   # never continue a bad file
  [ "$_got" = "$_want" ] || die "checksum mismatch for $_name (expected $_want, got $_got); aborting"
  if [ "$UI" = 1 ]; then
    label_of "$1"; size_of "$1"; human "$SIZE"
    [ "$COLS" -ge 64 ] || NOTE=""
    row "$GREEN$OK_MARK$RESET" "$LABEL" "$HUMAN" "${NOTE:-verified}"
  fi
  info "sha256 ok: $_name"
}

# up_to_date FILE SUMSFILE: FILE is there and has the hash SUMSFILE lists for it ($_want).
up_to_date() {
  listed "$1" "$2" optional
  [ -n "$_want" ] && [ -f "$1" ] || return 1
  label_of "$1"
  busy checking
  if [ "$(sha256_of "$1")" != "$_want" ]; then line_clear; return 1; fi
  if [ "$UI" = 1 ]; then row "$GREEN$OK_MARK$RESET" "$LABEL" "" "already up to date"; fi
  info "$_name already installed and up to date"
}

# can_prompt: a terminal is available to ask the user (stdin may be the piped script).
can_prompt() { [ "$YES" = 0 ] && (: </dev/tty) 2>/dev/null; }

# confirm QUESTION: yes with -y; asks on /dev/tty; returns 1 if there is no terminal.
confirm() {
  [ "$YES" = 1 ] && return 0
  can_prompt || return 1
  printf '%s [y/N] ' "$IND$BOLD$1$RESET" >/dev/tty
  read -r _ans </dev/tty || _ans=""
  case "$_ans" in y|Y|yes|YES|Yes) return 0 ;; *) return 1 ;; esac
}

mktmp() {
  [ -z "$TMP" ] || return 0
  if [ "$DRY" = 1 ]; then TMP="<tmpdir>"; return 0; fi
  TMP=$(mktemp -d 2>/dev/null || mktemp -d -t shelp-install) || die "cannot create a temp dir"
}

# ---------- platform ----------

OS=$(uname -s)
ARCH=$(uname -m)
case "$ARCH" in
  x86_64|amd64) ARCH=amd64 ;;
  aarch64|arm64) ARCH=arm64 ;;
esac
# An arm64 Mac running this shell under Rosetta reports x86_64.
if [ "$OS" = Darwin ] && [ "$ARCH" = amd64 ] && \
   [ "$(sysctl -n sysctl.proc_translated 2>/dev/null || echo 0)" = 1 ]; then
  ARCH=arm64
fi

SUDO=""
if [ "$(id -u)" != 0 ]; then SUDO="sudo"; fi

# ---------- installers ----------

# package_file PACKAGE NAME: path of the file NAME that the installed PACKAGE put on this system.
package_file() {
  # shellcheck disable=SC2016
  case "$(dpkg-query -W -f='${Status}' "$1" 2>/dev/null)" in
    *" ok installed") dpkg-query -L "$1" | grep "/$2\$" | head -n 1 ;;
  esac
}

# get_debs apt|local: download the packages to install into $TMP and list them in $DEBS.
# Leaves out a model that is already installed (by its package, or in $PREFIX) and up to date.
get_debs() {
  DEBS="" REINSTALL=""
  mktmp
  title "Download"
  download "$REL_URL/SHA256SUMS" "$TMP/SHA256SUMS"
  for _f in "shelp_${ARCH}.deb" $(model_debs); do
    case "$_f" in
      shelp-model-*)
        _pkg="${_f%_all.deb}"
        _gguf="shelp-${_pkg#shelp-model-}.gguf"
        if [ "$1" = apt ]; then _have=$(package_file "$_pkg" "$_gguf") || _have=""
        else _have="$PREFIX/share/shelp/models/$_gguf"; fi
        if [ "$DRY" = 1 ]; then
          if [ -f "$_have" ]; then say "${IND}would skip the next file if $_have is up to date"; fi
        elif [ -n "$_have" ]; then
          if up_to_date "$_have" "$TMP/SHA256SUMS"; then continue; fi
          # apt does not repair a damaged file of a package that has the same version.
          [ -z "$_want" ] || REINSTALL=" --reinstall"
        fi
        download_model "$REL_URL/$_f" "$TMP/$_f" "$TMP/SHA256SUMS" ;;
      *)
        download "$REL_URL/$_f" "$TMP/$_f"
        verify "$TMP/$_f" "$TMP/SHA256SUMS" ;;
    esac
    DEBS="$DEBS $_f"
  done
}

install_apt() {
  get_debs apt
  _args="$REINSTALL"
  for _f in $DEBS; do _args="$_args ./$_f"; done
  _cmd="${SUDO:+$SUDO }apt install$_args"
  if [ "$DRY" = 1 ]; then
    say "${IND}would run (in the download dir): $_cmd"
    return 0
  fi
  title "Install"
  if [ "$YES" = 1 ]; then _cmd="${SUDO:+$SUDO }apt install -y$_args"; fi
  _question="Run '$_cmd' now?"
  if [ "$UI" = 1 ]; then
    say "${IND}This installs the packages with apt${SUDO:+ (sudo may ask for your password)}:"
    command_line "$_cmd"
    _question="Run it now?"
  fi
  if ! confirm "$_question"; then
    can_prompt || NOT_ASKED=" (no terminal to ask on)"
    FINISH="cd $TMP && $_cmd"
    TMP=""   # keep the downloaded files for the command above
    return 0
  fi
  info "running: $_cmd"
  [ "$UI" = 0 ] || say ""
  (cd "$TMP" && $_cmd) || die "apt install failed"
}

# unpack_deb FILE DIR: `dpkg-deb -x` for systems without it (Arch, Fedora, openSUSE). A .deb is an
# `ar` archive: 8 bytes, then for each member a 60 byte header (name 16, dates and modes 32, size
# 10, end 2) and its data, padded to an even length. data.tar.* is the member with the files.
unpack_deb() {
  mkdir -p "$2"
  if have dpkg-deb; then dpkg-deb -x "$1" "$2"; return; fi
  _at=8
  _end=$(($(wc -c < "$1")))
  while [ "$_at" -lt "$_end" ]; do
    _head=$(dd if="$1" bs=1 skip="$_at" count=60 2>/dev/null)
    _name=$(printf '%s' "$_head" | cut -c1-16 | tr -d ' /')
    _size=$(printf '%s' "$_head" | cut -c49-58 | tr -d ' ')
    case "$_size" in ''|*[!0-9]*) return 1 ;; esac
    _at=$((_at + 60))
    case "$_name" in
      data.tar.xz)
        tail -c "+$((_at + 1))" "$1" | head -c "$_size" | xz -dc | tar -xf - -C "$2"
        return ;;
      data.tar.gz)
        tail -c "+$((_at + 1))" "$1" | head -c "$_size" | gzip -dc | tar -xf - -C "$2"
        return ;;
      data.tar)
        tail -c "+$((_at + 1))" "$1" | head -c "$_size" | tar -xf - -C "$2"
        return ;;
    esac
    _at=$((_at + _size + _size % 2))
  done
  return 1
}

# Unpack the .deb files into $PREFIX (no root needed).
install_deb_local() {
  for _f in /lib/ld-musl-*; do
    if [ -e "$_f" ] && [ ! -e /lib64/ld-linux-x86-64.so.2 ] && [ ! -e /lib/ld-linux-aarch64.so.1 ]; then
      die "this Linux uses musl (Alpine does), and there is no ready-made shelp for it yet.
  Build it from source: https://github.com/Kanai2003/shelp/blob/main/docs/INSTALL.md"
    fi
  done
  if ! have dpkg-deb; then
    for _f in tar xz; do have "$_f" || die "'$_f' is needed to unpack shelp. Install it and run this again."; done
  fi
  get_debs local
  if [ "$DRY" = 1 ]; then
    say "${IND}would unpack the .deb files into $PREFIX (bin/shelp, share/shelp/models, share/doc/shelp)"
    return 0
  fi
  for _f in $DEBS; do unpack_deb "$TMP/$_f" "$TMP/root" || die "cannot unpack $_f"; done
  [ -f "$TMP/root/usr/bin/shelp" ] || die "usr/bin/shelp not found in shelp_${ARCH}.deb"
  mkdir -p "$PREFIX/bin" "$PREFIX/share/shelp/models"
  cp "$TMP/root/usr/bin/shelp" "$PREFIX/bin/shelp.new" && chmod 0755 "$PREFIX/bin/shelp.new"
  mv -f "$PREFIX/bin/shelp.new" "$PREFIX/bin/shelp"
  for _f in "$TMP"/root/usr/share/shelp/models/*.gguf; do
    [ ! -f "$_f" ] || cp "$_f" "$PREFIX/share/shelp/models/"   # none when the model is up to date
  done
  if [ -d "$TMP/root/usr/share/doc" ]; then
    mkdir -p "$PREFIX/share/doc"
    cp -R "$TMP"/root/usr/share/doc/* "$PREFIX/share/doc/" 2>/dev/null || true
  fi
  info "installed $PREFIX/bin/shelp"
  "$PREFIX/bin/shelp" --version >/dev/null 2>&1 || \
    warn "shelp does not start here. It needs glibc 2.35 or newer; run $PREFIX/bin/shelp to see the message."
}

# fetch_model NAME: download NAME (Hugging Face: $MODELS_URL/<name without .gguf>/NAME) into
# $PREFIX/share/shelp/models (skip if current).
fetch_model() {
  _dir="$PREFIX/share/shelp/models"
  _url="$MODELS_URL/${1%.gguf}/$1"
  if [ "$DRY" = 1 ]; then
    download "$_url" "$_dir/$1"
    verify "$_dir/$1" "$TMP/models-SHA256SUMS"
    return 0
  fi
  [ -f "$TMP/models-SHA256SUMS" ] || download "$MODELS_URL/SHA256SUMS" "$TMP/models-SHA256SUMS"
  mkdir -p "$_dir"
  if up_to_date "$_dir/$1" "$TMP/models-SHA256SUMS"; then return 0; fi
  download_model "$_url" "$TMP/$1" "$TMP/models-SHA256SUMS"
  mv -f "$TMP/$1" "$_dir/$1"
  info "installed $_dir/$1"
}

install_brew() {
  [ "$VERSION" = latest ] || warn "note: Homebrew installs the tap's current version, not v$VERSION"
  if [ "$DRY" = 1 ]; then
    say "${IND}would run: brew tap $TAP && brew install shelp"
  else
    title "Install"
    if [ "$UI" = 1 ]; then command_line "brew tap $TAP && brew install shelp"; say ""; fi
    info "running: brew tap $TAP && brew install shelp"
    brew tap "$TAP" || die "brew tap failed"
    brew install shelp || die "brew install failed"
  fi
  if [ "$WITH_S135" = 1 ] || [ "$MODEL" != g270-v4 ]; then mktmp; title "Download"; fi
  [ "$MODEL" != g270-v4 ] && fetch_model "shelp-$MODEL.gguf"
  [ "$WITH_S135" = 1 ] && fetch_model shelp-s135.gguf
  return 0
}

install_macos_tarball() {
  mktmp
  title "Download"
  download "$REL_URL/SHA256SUMS" "$TMP/SHA256SUMS"
  download "$REL_URL/shelp-macos-arm64.tar.gz" "$TMP/shelp-macos-arm64.tar.gz"
  verify "$TMP/shelp-macos-arm64.tar.gz" "$TMP/SHA256SUMS"
  if [ "$DRY" = 1 ]; then
    say "${IND}would install bin/shelp into $PREFIX/bin and docs into $PREFIX/share/doc/shelp"
  else
    mkdir -p "$TMP/x" "$PREFIX/bin" "$PREFIX/share/doc/shelp"
    tar -xzf "$TMP/shelp-macos-arm64.tar.gz" -C "$TMP/x" || die "cannot extract the tarball"
    _top=$(find "$TMP/x" -mindepth 1 -maxdepth 1 -type d | head -n 1)
    if [ -z "$_top" ] || [ ! -f "$_top/bin/shelp" ]; then
      die "bin/shelp not found in the tarball"
    fi
    cp "$_top/bin/shelp" "$PREFIX/bin/shelp.new" && chmod 0755 "$PREFIX/bin/shelp.new"
    mv -f "$PREFIX/bin/shelp.new" "$PREFIX/bin/shelp"
    cp -R "$_top"/share/doc/shelp/. "$PREFIX/share/doc/shelp/" 2>/dev/null || true
    if have xattr; then xattr -d com.apple.quarantine "$PREFIX/bin/shelp" 2>/dev/null || true; fi
    info "installed $PREFIX/bin/shelp"
  fi
  fetch_model "shelp-$MODEL.gguf"
  [ "$WITH_S135" = 1 ] && fetch_model shelp-s135.gguf
  return 0
}

# step TEXT: a numbered next step.
STEP=0
step() { STEP=$((STEP + 1)); say "$IND$STEP. $*"; }

# ---------- main ----------

# PROFILE is only printed for the user, so the tilde stays literal.
# shellcheck disable=SC2088
case "$(basename "${SHELL:-sh}")" in
  zsh) SH_NAME=zsh; PROFILE="~/.zshrc" ;;
  bash) SH_NAME=bash; PROFILE="~/.bashrc" ;;
  *) SH_NAME=""; PROFILE="~/.profile" ;;
esac
# shellcheck disable=SC2088
if [ -z "$SH_NAME" ]; then if [ "$OS" = Darwin ]; then PROFILE="~/.zshrc"; else PROFILE="~/.bashrc"; fi; fi

FINISH=""      # set when the user still has to run the apt command
NOT_ASKED=""   # why, when it was not the user's choice
if [ "$UI" = 1 ]; then
  title "shelp installer"
  _what="version $VERSION"; [ "$VERSION" = latest ] && _what="latest release"
  _os="$OS"; [ "$OS" = Darwin ] && _os=macOS
  _with=""; [ "$WITH_S135" = 1 ] && _with=" and s135"
  say "$IND$DIM$_os $ARCH, $_what, model $MODEL$_with$RESET"
else
  say "shelp installer: $OS/$ARCH, release: $VERSION"
fi
[ "$DRY" = 1 ] && say "${IND}dry run: nothing will be downloaded or changed"

LOCAL_INSTALL=0
case "$OS" in
  Linux)
    case "$ARCH" in amd64|arm64) ;; *) die "unsupported Linux architecture: $(uname -m) (amd64 and arm64 only)" ;; esac
    if [ "${SHELP_NO_APT:-0}" != 1 ] && have apt && have dpkg; then
      install_apt
    else
      install_deb_local
      LOCAL_INSTALL=1
    fi ;;
  Darwin)
    [ "$ARCH" = arm64 ] || die "Intel Macs are not supported yet (Apple Silicon only)."
    if [ "${SHELP_USE_BREW:-0}" = 1 ]; then
      have brew || die "SHELP_USE_BREW=1 but brew is not installed"
      install_brew
    else
      install_macos_tarball
      LOCAL_INSTALL=1
    fi ;;
  *) die "unsupported system: $OS $(uname -m). shelp supports Linux (amd64, arm64) and Apple Silicon macOS." ;;
esac

# The older models have no package: add the file next to the packaged g270-v4.
if [ "$OS" = Linux ]; then
  case "$MODEL" in
    g270-v2|g270)
      mktmp
      title "Download"
      fetch_model "shelp-$MODEL.gguf" ;;
  esac
fi

[ "$DRY" = 1 ] || { clear_kept; say ""; }
if [ -n "$FINISH" ]; then
  say "$IND$YELLOW$WARN_MARK$RESET shelp is not installed yet$NOT_ASKED."
elif [ "$DRY" = 0 ]; then
  _where=""; [ "$LOCAL_INSTALL" = 1 ] && _where=" in $PREFIX/bin"
  say "$IND$GREEN$OK_MARK$RESET ${BOLD}shelp is installed$_where$RESET"
fi

title "Next steps"
if [ -n "$FINISH" ]; then
  step "Finish the install:"
  command_line "$FINISH"
fi
if [ "$LOCAL_INSTALL" = 1 ]; then
  case ":$PATH:" in
    *":$PREFIX/bin:"*) ;;
    *) step "$PREFIX/bin is not on your PATH. Add it:"
       command_line "echo 'export PATH=\"$PREFIX/bin:\$PATH\"' >> $PROFILE" ;;
  esac
fi
if [ "$MODEL" != g270-v4 ]; then
  step "Make $MODEL the default: add this line to ~/.config/shelp/config.toml"
  command_line "model = \"$MODEL\""
  aside "(or run shelp --model $MODEL ..., or export SHELP_MODEL=$MODEL)"
fi
step "Turn on the shell hook:"
case "$SH_NAME" in
  zsh) command_line "echo 'eval \"\$(shelp init zsh)\"' >> ~/.zshrc" ;;
  bash) command_line "echo 'eval \"\$(shelp init bash)\"' >> ~/.bashrc" ;;
  *) command_line "echo 'eval \"\$(shelp init zsh)\"' >> ~/.zshrc    # zsh"
     command_line "echo 'eval \"\$(shelp init bash)\"' >> ~/.bashrc  # bash" ;;
esac
aside "(puts suggested commands on your prompt line, never runs them)"
step "Open a new terminal and try it:"
command_line "shelp what is my ip address"
say ""
say "${IND}shelp's commands are written by AI and can be wrong: read each one before you run it."
say "$IND${DIM}https://github.com/Kanai2003/shelp/blob/main/DISCLAIMER.md$RESET"
[ "$UI" = 0 ] || say ""
