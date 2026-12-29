#!/usr/bin/env bash
# Stage the released model files for packaging:
#   dist/models/shelp-g270-v4.gguf (default), dist/models/shelp-s135.gguf, dist/models/SHA256SUMS
#
#   packaging/stage-models.sh [--from-dir DIR] [--out dist/models] [--only g270-v4|s135|g270-v2|g270] [--download]
#
# Source for each model, first match wins:
#   1. --from-dir DIR            DIR/shelp-<m>.gguf (release asset names)
#   2. local repo build          models/v4/shelp-g270-v4-q8_0.gguf (v2: models/v2/), models/shelp-<m>/...
#                                g270: ONLY shelp-g270-fixed.gguf (the local shelp-g270.gguf
#                                has a broken tokenizer and is never used); s135: shelp-s135.gguf
#   3. Hugging Face              https://huggingface.co/Kanai2003/shelp (public)
#                                <base>/shelp-<m>/shelp-<m>.gguf, verified against <base>/SHA256SUMS
#                                (base: $SHELP_MODELS_URL, default .../resolve/main)
# --download skips step 2 (CI-style: published files only). The repository also carries the older
# shelp-g270-v2.gguf and shelp-g270.gguf; they are not packaged by default (stage them with --only).
# Files are hard-linked when on the same filesystem, else copied.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MODELS_URL="${SHELP_MODELS_URL:-https://huggingface.co/Kanai2003/shelp/resolve/main}"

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

MODELS=(g270-v4 s135)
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
      g270-v[24]) [ -f "$base/${m#g270-}/shelp-$m-q8_0.gguf" ] && { echo "$base/${m#g270-}/shelp-$m-q8_0.gguf"; return; } ;;
      g270) [ -f "$base/shelp-g270/shelp-g270-fixed.gguf" ] && { echo "$base/shelp-g270/shelp-g270-fixed.gguf"; return; } ;;
      s135) [ -f "$base/shelp-s135/shelp-s135.gguf" ] && { echo "$base/shelp-s135/shelp-s135.gguf"; return; } ;;
    esac
  done
  return 1
}

asset_url() { # shelp-<m>.gguf lives in the folder shelp-<m>/; SHA256SUMS at the top
  case "$1" in
    *.gguf) echo "$MODELS_URL/${1%.gguf}/$1" ;;
    *)      echo "$MODELS_URL/$1" ;;
  esac
}
fetch() { curl -fsSL --retry 3 -o "$2" "$(asset_url "$1")"; } # fetch ASSET DEST

REMOTE_SUMS=""
remote_sums() {
  if [ -z "$REMOTE_SUMS" ]; then
    REMOTE_SUMS="$OUT/.release-SHA256SUMS"
    fetch SHA256SUMS "$REMOTE_SUMS" \
      || die "cannot download $(asset_url SHA256SUMS)"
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
    [ -n "$want" ] || die "$name not listed in $(asset_url SHA256SUMS)"
    echo "stage-models: downloading $(asset_url "$name")"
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
