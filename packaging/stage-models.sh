#!/usr/bin/env bash
# Stage the v1 model files for packaging:
#   dist/models/shelp-g270.gguf, dist/models/shelp-s135.gguf, dist/models/SHA256SUMS
#
#   packaging/stage-models.sh [--from-dir DIR] [--out dist/models] [--only g270|s135] [--download]
#
# Source for each model, first match wins:
#   1. --from-dir DIR            DIR/shelp-<m>.gguf (release asset names)
#   2. local repo build          models/shelp-<m>/... or dataset/models/shelp-<m>/...
#                                g270: ONLY shelp-g270-fixed.gguf (the local shelp-g270.gguf
#                                has a broken tokenizer and is never used); s135: shelp-s135.gguf
#   3. GitHub release models-v1  https://github.com/shelp-cli/shelp/releases/download/models-v1/
#                                verified against that release's SHA256SUMS
# --download skips step 2 (CI-style: release assets only).
# Files are hard-linked when on the same filesystem, else copied.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
RELEASE_URL="${SHELP_MODELS_URL:-https://github.com/shelp-cli/shelp/releases/download/models-v1}"

FROM_DIR=""
OUT="$REPO/dist/models"
ONLY=""
LOCAL=1

die() { echo "stage-models: error: $*" >&2; exit 1; }
while [ $# -gt 0 ]; do
  case "$1" in
    --from-dir) FROM_DIR="${2:?}"; shift 2 ;;
    --out)      OUT="${2:?}"; shift 2 ;;
    --only)     ONLY="${2:?}"; shift 2 ;;
    --download) LOCAL=0; shift ;;
    -h|--help)  sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

MODELS=(g270 s135)
[ -n "$ONLY" ] && MODELS=("$ONLY")
mkdir -p "$OUT"

place() { # place SRC DEST: hard link if possible, else copy
  rm -f "$2"
  ln "$1" "$2" 2>/dev/null || cp "$1" "$2"
}

local_candidate() {
  local m="$1" base
  for base in "$REPO/models" "$REPO/dataset/models"; do
    case "$m" in
      g270) [ -f "$base/shelp-g270/shelp-g270-fixed.gguf" ] && { echo "$base/shelp-g270/shelp-g270-fixed.gguf"; return; } ;;
      s135) [ -f "$base/shelp-s135/shelp-s135.gguf" ] && { echo "$base/shelp-s135/shelp-s135.gguf"; return; } ;;
    esac
  done
  return 1
}

REMOTE_SUMS=""
remote_sums() {
  if [ -z "$REMOTE_SUMS" ]; then
    REMOTE_SUMS="$OUT/.release-SHA256SUMS"
    curl -fsSL --retry 3 -o "$REMOTE_SUMS" "$RELEASE_URL/SHA256SUMS" \
      || die "cannot download $RELEASE_URL/SHA256SUMS"
  fi
  echo "$REMOTE_SUMS"
}

for m in "${MODELS[@]}"; do
  name="shelp-$m.gguf"
  dest="$OUT/$name"
  src=""
  if [ -n "$FROM_DIR" ] && [ -f "$FROM_DIR/$name" ]; then
    src="$FROM_DIR/$name"
  elif [ "$LOCAL" = 1 ] && src="$(local_candidate "$m")"; then
    :
  else
    src=""
  fi

  if [ -n "$src" ]; then
    place "$src" "$dest"
    echo "stage-models: $name <- $src"
  else
    sums="$(remote_sums)"
    want="$(awk -v n="$name" '$2==n || $2=="*"n {print $1}' "$sums")"
    [ -n "$want" ] || die "$name not listed in release SHA256SUMS"
    echo "stage-models: downloading $RELEASE_URL/$name"
    curl -fL --retry 3 -o "$dest.part" "$RELEASE_URL/$name" || die "download failed: $name"
    got="$(sha256sum "$dest.part" | cut -d' ' -f1)"
    [ "$got" = "$want" ] || { rm -f "$dest.part"; die "$name sha256 mismatch: got $got, want $want"; }
    mv "$dest.part" "$dest"
  fi
  [ "$(head -c4 "$dest")" = "GGUF" ] || die "$dest is not a GGUF file"
done
rm -f "$OUT/.release-SHA256SUMS"

( cd "$OUT" && sha256sum shelp-*.gguf > SHA256SUMS )
echo "stage-models: $OUT/SHA256SUMS"
cat "$OUT/SHA256SUMS"
