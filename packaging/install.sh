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

say() { printf '%s\n' "$*"; }
info() { printf 'shelp-install: %s\n' "$*" >&2; }
die() { printf 'shelp-install: error: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --version) [ $# -ge 2 ] || { info "--version needs a value"; exit 2; }; VERSION="$2"; shift 2 ;;
    --version=*) VERSION="${1#--version=}"; shift ;;
    --model) [ $# -ge 2 ] || { info "--model needs a value"; exit 2; }; MODEL="$2"; shift 2 ;;
    --model=*) MODEL="${1#--model=}"; shift ;;
    --with-s135) WITH_S135=1; shift ;;
    -y|--yes) YES=1; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help)
      say "shelp installer: sh install.sh [--version X] [--model g270-v2|s135|g270] [--with-s135] [-y] [--dry-run]"
      say "see the comment at the top of install.sh for details"
      exit 0 ;;
    *) info "unknown option: $1"; exit 2 ;;
  esac
done
case "$WITH_S135" in 1|yes|true) WITH_S135=1 ;; *) WITH_S135=0 ;; esac
MODEL="${MODEL#shelp:}"; MODEL="${MODEL#shelp-}"
case "$MODEL" in
  g270-v2|s135|g270) ;;
  *) info "unknown model: $MODEL (choose g270-v2, s135 or g270)"; exit 2 ;;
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

cleanup() { [ -n "$TMP" ] && [ -d "$TMP" ] && rm -rf "$TMP"; return 0; }
trap cleanup EXIT
trap 'exit 1' INT TERM

# ---------- helpers ----------

have() { command -v "$1" >/dev/null 2>&1; }

if have curl; then DOWNLOADER=curl
elif have wget; then DOWNLOADER=wget
else DOWNLOADER=""; fi

# download URL FILE
download() {
  if [ "$DRY" = 1 ]; then say "would download $1"; return 0; fi
  [ -n "$DOWNLOADER" ] || die "need curl or wget"
  info "downloading $1"
  if [ "$DOWNLOADER" = curl ]; then
    if [ -t 2 ]; then curl -fL --retry 3 --progress-bar -o "$2" "$1" || die "download failed: $1"
    else curl -fsSL --retry 3 -o "$2" "$1" || die "download failed: $1"; fi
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
  if [ "$DRY" = 1 ]; then say "would verify sha256 of $(basename "$1")"; return 0; fi
  _name=$(basename "$1")
  _want=$(awk -v n="$_name" '{f=$2; sub(/^\*/, "", f); if (f == n) {print $1; exit}}' "$2")
  [ -n "$_want" ] || die "$_name is not listed in SHA256SUMS; aborting"
  _got=$(sha256_of "$1")
  [ "$_got" = "$_want" ] || die "checksum mismatch for $_name (expected $_want, got $_got); aborting"
  info "sha256 ok: $_name"
}

# can_prompt: a terminal is available to ask the user (stdin may be the piped script).
can_prompt() { [ "$YES" = 0 ] && (: </dev/tty) 2>/dev/null; }

# confirm QUESTION: yes with -y; asks on /dev/tty; returns 1 if there is no terminal.
confirm() {
  [ "$YES" = 1 ] && return 0
  can_prompt || return 1
  printf '%s [y/N] ' "$1" >/dev/tty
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
  download "$REL_URL/SHA256SUMS" "$TMP/SHA256SUMS"
  for _f in $_debs; do
    download "$REL_URL/$_f" "$TMP/$_f"
    verify "$TMP/$_f" "$TMP/SHA256SUMS"
  done
  _args=""
  for _f in $_debs; do _args="$_args ./$_f"; done
  _cmd="${SUDO:+$SUDO }apt install$_args"
  if [ "$DRY" = 1 ]; then
    say "would run (in the download dir): $_cmd"
    return 0
  fi
  if [ "$YES" = 1 ]; then
    _cmd="${SUDO:+$SUDO }apt install -y$_args"
  elif ! confirm "Run '$_cmd' now?"; then
    say ""
    say "Not running apt (no terminal to ask, or you said no). To finish the install, run:"
    say "  cd $TMP && $_cmd"
    TMP=""   # keep the downloaded files for the command above
    return 0
  fi
  info "running: $_cmd"
  (cd "$TMP" && $_cmd) || die "apt install failed"
}

# Unpack the .deb files into $PREFIX (no root needed).
install_deb_local() {
  have dpkg-deb || die "this Linux has neither apt nor dpkg-deb; not supported by the installer yet.
  Download shelp_${ARCH}.deb and shelp-model-g270-v2_all.deb from $BASE_URL
  and unpack them by hand (bin/shelp and share/shelp/models/shelp-g270-v2.gguf)."
  _debs="shelp_${ARCH}.deb $(model_debs)"
  mktmp
  download "$REL_URL/SHA256SUMS" "$TMP/SHA256SUMS"
  for _f in $_debs; do
    download "$REL_URL/$_f" "$TMP/$_f"
    verify "$TMP/$_f" "$TMP/SHA256SUMS"
  done
  if [ "$DRY" = 1 ]; then
    say "would unpack with dpkg-deb -x into $PREFIX (bin/shelp, share/shelp/models, share/doc/shelp)"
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
    info "$1 already installed and up to date"
    return 0
  fi
  download "$_url" "$TMP/$1"
  verify "$TMP/$1" "$TMP/models-SHA256SUMS"
  mv -f "$TMP/$1" "$_dir/$1"
  info "installed $_dir/$1"
}

install_brew() {
  [ "$VERSION" = latest ] || info "note: Homebrew installs the tap's current version, not v$VERSION"
  if [ "$DRY" = 1 ]; then
    say "would run: brew tap $TAP && brew install shelp"
  else
    info "running: brew tap $TAP && brew install shelp"
    brew tap "$TAP" || die "brew tap failed"
    brew install shelp || die "brew install failed"
  fi
  if [ "$WITH_S135" = 1 ] || [ "$MODEL" != g270-v2 ]; then mktmp; fi
  [ "$MODEL" != g270-v2 ] && fetch_model "shelp-$MODEL.gguf"
  [ "$WITH_S135" = 1 ] && fetch_model shelp-s135.gguf
  return 0
}

install_macos_tarball() {
  mktmp
  download "$REL_URL/SHA256SUMS" "$TMP/SHA256SUMS"
  download "$REL_URL/shelp-macos-arm64.tar.gz" "$TMP/shelp-macos-arm64.tar.gz"
  verify "$TMP/shelp-macos-arm64.tar.gz" "$TMP/SHA256SUMS"
  if [ "$DRY" = 1 ]; then
    say "would install bin/shelp into $PREFIX/bin and docs into $PREFIX/share/doc/shelp"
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

path_warning() {
  case ":$PATH:" in
    *":$PREFIX/bin:"*) ;;
    *) say ""
       say "WARNING: $PREFIX/bin is not on your PATH. Add it, e.g.:"
       say "  echo 'export PATH=\"$PREFIX/bin:\$PATH\"' >> $RC" ;;
  esac
}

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

[ "$DRY" = 1 ] && say "dry run: nothing will be downloaded or changed"
say "shelp installer: $OS/$ARCH, release: $VERSION"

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
  fetch_model shelp-g270.gguf
fi

[ "$LOCAL_INSTALL" = 1 ] && path_warning

if [ "$MODEL" != g270-v2 ]; then
  say ""
  say "Model: $MODEL. To make it your default, add this line to ~/.config/shelp/config.toml:"
  say "  model = \"$MODEL\""
  say "(or run shelp --model $MODEL ..., or export SHELP_MODEL=$MODEL)"
fi

say ""
say "Next: enable the shell hook (puts suggested commands on your prompt line, never runs them):"
case "$SH_NAME" in
  zsh) say "  echo 'eval \"\$(shelp init zsh)\"' >> ~/.zshrc" ;;
  bash) say "  echo 'eval \"\$(shelp init bash)\"' >> ~/.bashrc" ;;
  *) say "  zsh:  echo 'eval \"\$(shelp init zsh)\"' >> ~/.zshrc"
     say "  bash: echo 'eval \"\$(shelp init bash)\"' >> ~/.bashrc" ;;
esac
say "Then open a new terminal and try:"
say "  shelp what is my ip address"
