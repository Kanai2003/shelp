#!/usr/bin/env bash
# Stage the released model files for packaging:
#   dist/models/shelp-g270-v2.gguf (default), dist/models/shelp-s135.gguf, dist/models/SHA256SUMS
#
#   packaging/stage-models.sh [--from-dir DIR] [--out dist/models] [--only g270-v2|s135|g270] [--download]
#
# Source for each model, first match wins:
#   1. --from-dir DIR            DIR/shelp-<m>.gguf (release asset names)
#   2. local repo build          models/v2/shelp-g270-v2-q8_0.gguf, models/shelp-<m>/...
#                                g270: ONLY shelp-g270-fixed.gguf (the local shelp-g270.gguf
#                                has a broken tokenizer and is never used); s135: shelp-s135.gguf
#   3. GitHub release models-v2  https://github.com/Kanai2003/shelp/releases/download/models-v2/
#                                verified against that release's SHA256SUMS. With GH_TOKEN set
#                                and `gh` installed (CI), downloads go through `gh release
#                                download`, which also works while the repository is private.
# --download skips step 2 (CI-style: release assets only). The release also carries the v1
# shelp-g270.gguf; it is not packaged by default (stage it with --only g270).
# Files are hard-linked when on the same filesystem, else copied.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MODELS_TAG="${SHELP_MODELS_TAG:-models-v2}"
MODELS_REPO="${SHELP_MODELS_REPO:-Kanai2003/shelp}"
RELEASE_URL="${SHELP_MODELS_URL:-https://github.com/$MODELS_REPO/releases/download/$MODELS_TAG}"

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
    -h|--help)  sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

MODELS=(g270-v2 s135)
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
      g270-v2) [ -f "$base/v2/shelp-g270-v2-q8_0.gguf" ] && { echo "$base/v2/shelp-g270-v2-q8_0.gguf"; return; } ;;
      g270) [ -f "$base/shelp-g270/shelp-g270-fixed.gguf" ] && { echo "$base/shelp-g270/shelp-g270-fixed.gguf"; return; } ;;
      s135) [ -f "$base/shelp-s135/shelp-s135.gguf" ] && { echo "$base/shelp-s135/shelp-s135.gguf"; return; } ;;
    esac
  done
  return 1
}

fetch() { # fetch ASSET DEST: one release asset
  if [ -n "${GH_TOKEN:-}" ] && command -v gh >/dev/null 2>&1; then
    local tmp
    tmp="$(mktemp -d "$OUT/.dl.XXXXXX")"
    gh release download "$MODELS_TAG" --repo "$MODELS_REPO" --pattern "$1" --dir "$tmp" \
      && mv "$tmp/$1" "$2"
    local rc=$?
    rm -rf "$tmp"
    return $rc
  fi
  curl -fsSL --retry 3 -o "$2" "$RELEASE_URL/$1"
}

REMOTE_SUMS=""
remote_sums() {
  if [ -z "$REMOTE_SUMS" ]; then
    REMOTE_SUMS="$OUT/.release-SHA256SUMS"
    fetch SHA256SUMS "$REMOTE_SUMS" \
      || die "cannot download SHA256SUMS of release $MODELS_TAG ($RELEASE_URL)"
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
    echo "stage-models: downloading $name from release $MODELS_TAG"
    fetch "$name" "$dest.part" || die "download failed: $name"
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
