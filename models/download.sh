#!/bin/sh
# Download the shelp model files (GGUF) from Hugging Face (https://huggingface.co/Kanai2003/shelp)
# and verify them.
#
#   models/download.sh                    # shelp-g270-v4.gguf (default model) -> ~/.local/share/shelp/models/
#   models/download.sh s135               # shelp-s135.gguf
#   models/download.sh g270-v2            # shelp-g270-v2.gguf, the default of shelp 0.2
#   models/download.sh g270               # shelp-g270.gguf (v1)
#   models/download.sh all --dest DIR     # all four, into DIR
#   models/download.sh all --for-ollama   # into models/<slug>/<slug>.gguf next to the Modelfiles,
#                                         # then: cd models/shelp-g270 && ollama create shelp:g270 -f Modelfile
#
# Options:
#   g270-v4 | g270-v2 | g270 | s135 | all   which model (default: g270-v4, the app's default)
#   --dest DIR          where to put the files (default: ~/.local/share/shelp/models,
#                       one of the folders the shelp app searches)
#   --for-ollama        put each file in this script's folder as <slug>/<slug>.gguf,
#                       the name the committed Modelfile's FROM line expects
#   --from-hf           accepted for compatibility (Hugging Face is the default source)
#   --force             download again even if a verified file is already there
#
# Every file is checked against SHA256SUMS from the same release before it is
# moved into place; a mismatch deletes the download and exits non-zero.
#
# Environment (mainly for testing and mirrors):
#   SHELP_MODELS_BASE_URL  base URL (default https://huggingface.co/Kanai2003/shelp/resolve/main):
#                          files are <base>/shelp-<key>/shelp-<key>.gguf and <base>/SHA256SUMS
#
# Needs: curl or wget, and sha256sum or shasum. POSIX sh.
set -eu

BASE_URL="${SHELP_MODELS_BASE_URL:-https://huggingface.co/Kanai2003/shelp/resolve/main}"
HERE=$(cd "$(dirname "$0")" && pwd)

WHICH=g270-v4
DEST="$HOME/.local/share/shelp/models"
FOR_OLLAMA=0

FORCE=0

die() { echo "download.sh: $*" >&2; exit 1; }
usage() { awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$0"; }

while [ $# -gt 0 ]; do
  case "$1" in
    g270-v4|g270-v2|g270|s135|all) WHICH="$1" ;;
    --dest) [ $# -ge 2 ] || die "--dest needs a folder"; DEST="$2"; shift ;;
    --dest=*) DEST="${1#--dest=}" ;;
    --for-ollama) FOR_OLLAMA=1 ;;
    --from-hf) ;;
    --force) FORCE=1 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; die "unknown argument: $1" ;;
  esac
  shift
done

if command -v curl >/dev/null 2>&1; then
  fetch() { curl -fL --retry 3 --progress-bar -o "$2" "$1"; }
  fetch_quiet() { curl -fsSL --retry 3 -o "$2" "$1"; }
elif command -v wget >/dev/null 2>&1; then
  fetch() { wget -q --show-progress -O "$2" "$1" || wget -q -O "$2" "$1"; }
  fetch_quiet() { wget -q -O "$2" "$1"; }
else
  die "needs curl or wget"
fi

if command -v sha256sum >/dev/null 2>&1; then
  sha256() { sha256sum "$1" | cut -d' ' -f1; }
elif command -v shasum >/dev/null 2>&1; then
  sha256() { shasum -a 256 "$1" | cut -d' ' -f1; }
else
  die "needs sha256sum or shasum"
fi

TMPDIR_DL=$(mktemp -d "${TMPDIR:-/tmp}/shelp-dl.XXXXXX")
part=""
trap 'rm -rf "$TMPDIR_DL"; [ -z "$part" ] || rm -f "$part"' EXIT
trap 'exit 130' INT TERM

SUMS="$TMPDIR_DL/SHA256SUMS"
echo "checksums: $BASE_URL/SHA256SUMS"
fetch_quiet "$BASE_URL/SHA256SUMS" "$SUMS" || die "could not download $BASE_URL/SHA256SUMS"

expected_sum() {  # $1 = file name; prints the hash listed in SHA256SUMS ("<hash>  <name>" or "<hash> *<name>")
  awk -v f="$1" '{ n = $2; sub(/^\*/, "", n); if (n == f) { print $1; exit } }' "$SUMS"
}

get() {  # $1 = key (g270-v4 / g270-v2 / g270 / s135)
  slug="shelp-$1"
  name="$slug.gguf"
  want=$(expected_sum "$name")
  [ -n "$want" ] || die "$name is not listed in SHA256SUMS"
  if [ "$FOR_OLLAMA" -eq 1 ]; then dir="$HERE/$slug"; else dir="$DEST"; fi
  mkdir -p "$dir"
  target="$dir/$name"
  if [ "$FORCE" -eq 0 ] && [ -f "$target" ] && [ "$(sha256 "$target")" = "$want" ]; then
    echo "$name: already there and verified ($target)"
    return 0
  fi
  url="$BASE_URL/$slug/$name"
  part="$dir/.$name.part"
  echo "$name: $url"
  fetch "$url" "$part" || die "download failed: $url"
  got=$(sha256 "$part")
  if [ "$got" != "$want" ]; then
    rm -f "$part"
    die "$name: checksum mismatch (expected $want, got $got); the download was deleted"
  fi
  mv -f "$part" "$target"
  part=""
  echo "$name: ok, sha256 verified -> $target"
}

case "$WHICH" in
  all) get g270-v4; get g270-v2; get g270; get s135 ;;
  *) get "$WHICH" ;;
esac

if [ "$FOR_OLLAMA" -eq 1 ]; then
  echo "next (per model): cd $HERE/shelp-g270 && ollama create shelp:g270 -f Modelfile"
fi
