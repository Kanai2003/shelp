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
#   --model M      main model: g270-v2 (default, latest), s135 (smaller, faster) or g270 (v1)
#                  (env SHELP_INSTALL_MODEL). s135 replaces g270-v2 in the packages; g270 has no
#                  package, so it is downloaded into $SHELP_PREFIX/share/shelp/models next to g270-v2.
#                  Any choice other than g270-v2: also set model = "M" in ~/.config/shelp/config.toml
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
#   NO_COLOR        any value: no colours
#
# Output: on a terminal, short steps with one progress line per download. When the output is
# not a terminal (a pipe, a log file, CI) or TERM=dumb: plain lines, no escape codes.
#
# What it does:
#   Debian/Ubuntu (apt), amd64/arm64: downloads shelp_<arch>.deb + shelp-model-g270-v2_all.deb
#     (+ shelp-model-s135_all.deb) and SHA256SUMS, checks them, runs
#     `sudo apt install ./shelp_<arch>.deb ./shelp-model-g270-v2_all.deb`.
#   Other Linux amd64/arm64: unpacks the same .deb files with dpkg-deb into ~/.local.
#   macOS Apple Silicon: the tarball + model from the release into ~/.local
#     (or `brew tap kanai2003/tap && brew install shelp` with SHELP_USE_BREW=1).
# Exit codes: 0 ok (or command printed for you to run), 1 error / unsupported, 2 usage.

set -eu

BASE_URL="${SHELP_BASE_URL:-https://github.com/Kanai2003/shelp/releases}"
BASE_URL="${BASE_URL%/}"
VERSION="${SHELP_VERSION:-latest}"
WITH_S135="${SHELP_WITH_S135:-0}"
MODEL="${SHELP_INSTALL_MODEL:-g270-v2}"
PREFIX="${SHELP_PREFIX:-$HOME/.local}"
YES=0
DRY=0
TAP="kanai2003/tap"
TMP=""

CHILD=""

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
  exit 1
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
      say "shelp installer: sh install.sh [--version X] [--model g270-v2|s135|g270] [--with-s135] [-y] [--dry-run]"
      say "see the comment at the top of install.sh for details"
      exit 0 ;;
    *) usage_error "unknown option: $1" ;;
  esac
done
case "$WITH_S135" in 1|yes|true) WITH_S135=1 ;; *) WITH_S135=0 ;; esac
MODEL="${MODEL#shelp:}"; MODEL="${MODEL#shelp-}"
case "$MODEL" in
  g270-v2|s135|g270) ;;
  *) usage_error "unknown model: $MODEL (choose g270-v2, s135 or g270)" ;;
esac
[ "$MODEL" = s135 ] && WITH_S135=0   # s135 is already the main model

# model_debs: the model packages to install with shelp (g270 has none: it rides on g270-v2).
model_debs() {
  if [ "$MODEL" = s135 ]; then printf '%s' "shelp-model-s135_all.deb"
  else printf '%s' "shelp-model-g270-v2_all.deb"; fi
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
  if [ -n "$CHILD" ]; then
    kill "$CHILD" 2>/dev/null || true
    wait "$CHILD" 2>/dev/null || true
    CHILD=""
  fi
  line_clear
  [ -n "$TMP" ] && [ -d "$TMP" ] && rm -rf "$TMP"
  return 0
}
interrupted() {
  if [ "$UI" = 1 ]; then line_clear; printf '\n%s\n' "${IND}Cancelled." >&2; fi
  exit 1
}
trap cleanup EXIT
trap interrupted INT TERM

# ---------- helpers ----------

have() { command -v "$1" >/dev/null 2>&1; }

if have curl; then DOWNLOADER=curl
elif have wget; then DOWNLOADER=wget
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

# total_size HEADERS: Content-Length of the final (2xx) response, in $TOTAL; 0 while unknown.
total_size() {
  TOTAL=$(awk '$1 ~ /^HTTP\// { code = $2; len = "" }
    tolower($1) == "content-length:" { len = $2; gsub(/[^0-9]/, "", len) }
    END { if (code ~ /^2/) print len }' "$1" 2>/dev/null) || TOTAL=""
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

# download_ui URL FILE: like the plain download, but in the background, with a progress line.
download_ui() {
  label_of "$2"
  _hdr="$TMP/.headers" _err="$TMP/.errors"
  rm -f "$_hdr" "$_err"
  if [ "$DOWNLOADER" = curl ]; then
    curl -fsSL --retry 3 -D "$_hdr" -o "$2" "$1" 2>"$_err" &
  elif wget --version 2>/dev/null | grep -q '^GNU Wget 1'; then
    # GNU wget prints the response headers (-S) and errors to stderr.
    _hdr="$_err"
    wget -nv -S -O "$2" "$1" 2>"$_err" &
  else
    wget -q -O "$2" "$1" 2>"$_err" &
  fi
  CHILD=$!
  PROGRESS=1
  printf '\033[?25l' >&2
  TICKS=0 SIZE=0 TOTAL=0 RATE=0 _now=0 _seen=""
  columns
  while kill -0 "$CHILD" 2>/dev/null; do
    size_of "$2"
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
  _rc=0
  wait "$CHILD" || _rc=$?
  CHILD=""
  if [ "$_rc" != 0 ]; then
    row "$RED$BAD_MARK$RESET" "$LABEL" "" "download failed"
    if [ "$DOWNLOADER" = curl ]; then _why=$(tail -n 1 "$_err")
    else _why=$(grep -i 'error\|failed\|unable\|cannot' "$_err" | tail -n 1) || _why=""; fi
    die "download failed: $1${_why:+
$IND  $_why}"
  fi
  size_of "$2"
  case "$2" in
    *SHA256SUMS) line_clear ;;
    *) printf '\r%s  %-15s %s\033[K' "$IND" "$LABEL" "${DIM}checking$RESET" >&2 ;;
  esac
}

# download URL FILE
download() {
  if [ "$DRY" = 1 ]; then say "${IND}would download $1"; return 0; fi
  [ -n "$DOWNLOADER" ] || die "need curl or wget"
  if [ "$UI" = 1 ]; then download_ui "$1" "$2"; return 0; fi
  info "downloading $1"
  if [ "$DOWNLOADER" = curl ]; then
    curl -fsSL --retry 3 -o "$2" "$1" || die "download failed: $1"
  else
    wget -q -O "$2" "$1" || die "download failed: $1"
  fi
}

sha256_of() {
  if have sha256sum; then sha256sum "$1" | awk '{print $1}'
  elif have shasum; then shasum -a 256 "$1" | awk '{print $1}'
  elif have openssl; then openssl dgst -sha256 "$1" | awk '{print $NF}'
  else die "need sha256sum, shasum or openssl to verify downloads"; fi
}

# verify FILE SUMSFILE: FILE's basename must be listed in SUMSFILE with a matching hash.
verify() {
  if [ "$DRY" = 1 ]; then say "${IND}would verify sha256 of $(basename "$1")"; return 0; fi
  _name=$(basename "$1")
  _want=$(awk -v n="$_name" '{f=$2; sub(/^\*/, "", f); if (f == n) {print $1; exit}}' "$2")
  [ -n "$_want" ] || die "$_name is not listed in SHA256SUMS; aborting"
  _got=$(sha256_of "$1")
  if [ "$_got" != "$_want" ] && [ "$UI" = 1 ]; then
    label_of "$1"; row "$RED$BAD_MARK$RESET" "$LABEL" "" "checksum mismatch"
  fi
  [ "$_got" = "$_want" ] || die "checksum mismatch for $_name (expected $_want, got $_got); aborting"
  if [ "$UI" = 1 ]; then
    label_of "$1"; size_of "$1"; human "$SIZE"
    row "$GREEN$OK_MARK$RESET" "$LABEL" "$HUMAN" "verified"
  fi
  info "sha256 ok: $_name"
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

install_apt() {
  _debs="shelp_${ARCH}.deb $(model_debs)"
  mktmp
  title "Download"
  download "$REL_URL/SHA256SUMS" "$TMP/SHA256SUMS"
  for _f in $_debs; do
    download "$REL_URL/$_f" "$TMP/$_f"
    verify "$TMP/$_f" "$TMP/SHA256SUMS"
  done
  _args=""
  for _f in $_debs; do _args="$_args ./$_f"; done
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

# Unpack the .deb files into $PREFIX (no root needed).
install_deb_local() {
  have dpkg-deb || die "this Linux has neither apt nor dpkg-deb; not supported by the installer yet.
  Download shelp_${ARCH}.deb and shelp-model-g270-v2_all.deb from $BASE_URL
  and unpack them by hand (bin/shelp and share/shelp/models/shelp-g270-v2.gguf)."
  _debs="shelp_${ARCH}.deb $(model_debs)"
  mktmp
  title "Download"
  download "$REL_URL/SHA256SUMS" "$TMP/SHA256SUMS"
  for _f in $_debs; do
    download "$REL_URL/$_f" "$TMP/$_f"
    verify "$TMP/$_f" "$TMP/SHA256SUMS"
  done
  if [ "$DRY" = 1 ]; then
    say "${IND}would unpack with dpkg-deb -x into $PREFIX (bin/shelp, share/shelp/models, share/doc/shelp)"
    return 0
  fi
  for _f in $_debs; do dpkg-deb -x "$TMP/$_f" "$TMP/root" || die "dpkg-deb -x failed for $_f"; done
  [ -f "$TMP/root/usr/bin/shelp" ] || die "usr/bin/shelp not found in shelp_${ARCH}.deb"
  mkdir -p "$PREFIX/bin" "$PREFIX/share/shelp/models"
  cp "$TMP/root/usr/bin/shelp" "$PREFIX/bin/shelp.new" && chmod 0755 "$PREFIX/bin/shelp.new"
  mv -f "$PREFIX/bin/shelp.new" "$PREFIX/bin/shelp"
  cp "$TMP"/root/usr/share/shelp/models/*.gguf "$PREFIX/share/shelp/models/"
  if [ -d "$TMP/root/usr/share/doc" ]; then
    mkdir -p "$PREFIX/share/doc"
    cp -R "$TMP"/root/usr/share/doc/* "$PREFIX/share/doc/" 2>/dev/null || true
  fi
  info "installed $PREFIX/bin/shelp"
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
  if [ -f "$_dir/$1" ] && (verify "$_dir/$1" "$TMP/models-SHA256SUMS") >/dev/null 2>&1; then
    if [ "$UI" = 1 ]; then label_of "$1"; row "$GREEN$OK_MARK$RESET" "$LABEL" "" "already up to date"; fi
    info "$1 already installed and up to date"
    return 0
  fi
  download "$_url" "$TMP/$1"
  verify "$TMP/$1" "$TMP/models-SHA256SUMS"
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
  if [ "$WITH_S135" = 1 ] || [ "$MODEL" != g270-v2 ]; then mktmp; title "Download"; fi
  [ "$MODEL" != g270-v2 ] && fetch_model "shelp-$MODEL.gguf"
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

# RC is only printed for the user, so the tilde stays literal.
# shellcheck disable=SC2088
case "$(basename "${SHELL:-sh}")" in
  zsh) SH_NAME=zsh; RC="~/.zshrc" ;;
  bash) SH_NAME=bash; RC="~/.bashrc" ;;
  *) SH_NAME=""; RC="~/.profile" ;;
esac
# shellcheck disable=SC2088
if [ -z "$SH_NAME" ]; then if [ "$OS" = Darwin ]; then RC="~/.zshrc"; else RC="~/.bashrc"; fi; fi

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
  *) die "unsupported system: $OS $(uname -m). shelp supports Debian/Ubuntu Linux (amd64, arm64) and Apple Silicon macOS." ;;
esac

# g270 (v1) has no package: add its file next to the packaged g270-v2.
if [ "$OS" = Linux ] && [ "$MODEL" = g270 ]; then
  mktmp
  title "Download"
  fetch_model shelp-g270.gguf
fi

[ "$DRY" = 1 ] || say ""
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
       command_line "echo 'export PATH=\"$PREFIX/bin:\$PATH\"' >> $RC" ;;
  esac
fi
if [ "$MODEL" != g270-v2 ]; then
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
[ "$UI" = 0 ] || say ""
