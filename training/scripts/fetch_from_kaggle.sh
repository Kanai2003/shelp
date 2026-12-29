#!/usr/bin/env bash
# Fetch the generated training data or a trained model from Kaggle when you need them.
# Neither is kept in git (see docs/DATA_AND_MODELS.md).
#
#   training/scripts/fetch_from_kaggle.sh data  [--dataset OWNER/SLUG]
#       Downloads the packed dataset (default $KAGGLE_USERNAME/shelp-data) and unzips it into
#       dataset/v1/data/kaggle/<slug>/ (same layout as training/upload/shelp-data.zip:
#       shelp_data_manifest.json, prompt_format.py, variants/<model>/...).
#
#   training/scripts/fetch_from_kaggle.sh model g270|s135 --kernel OWNER/KERNEL
#       Downloads the output files of a finished training notebook run (GGUF, eval JSON, logs)
#       into models/shelp-<key>/kaggle/, prints their sha256, and with --for-ollama copies the
#       Q8 GGUF to models/shelp-<key>/shelp-<key>.gguf (the name the Modelfile expects).
#
# Needs the Kaggle CLI and a Kaggle login:
#   python3 -m venv training/.cache/kaggle-venv && training/.cache/kaggle-venv/bin/pip install kaggle six
#   then ~/.kaggle/kaggle.json, KAGGLE_USERNAME + KAGGLE_KEY, KAGGLE_API_TOKEN, or `kaggle auth login`.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
die() { echo "fetch_from_kaggle: $*" >&2; exit 1; }

KAGGLE="${KAGGLE:-}"
if [ -z "$KAGGLE" ]; then
  if command -v kaggle >/dev/null 2>&1; then KAGGLE=kaggle
  elif [ -x "$REPO/training/.cache/kaggle-venv/bin/kaggle" ]; then KAGGLE="$REPO/training/.cache/kaggle-venv/bin/kaggle"
  else die "Kaggle CLI not found. Install: python3 -m venv training/.cache/kaggle-venv && training/.cache/kaggle-venv/bin/pip install kaggle six"
  fi
fi
if [ ! -f "$HOME/.kaggle/kaggle.json" ] && [ ! -f "$HOME/.kaggle/access_token" ] && [ ! -f "$HOME/.kaggle/credentials.json" ] \
   && [ -z "${KAGGLE_API_TOKEN:-}" ] && { [ -z "${KAGGLE_USERNAME:-}" ] || [ -z "${KAGGLE_KEY:-}" ]; }; then
  die "no Kaggle login. Kaggle > Settings > API > Create New Token, save it as ~/.kaggle/kaggle.json (chmod 600), or run: $KAGGLE auth login"
fi

cmd="${1:-}"; shift || true
case "$cmd" in
  data)
    DATASET="${KAGGLE_USERNAME:+$KAGGLE_USERNAME/}shelp-data"
    while [ $# -gt 0 ]; do case "$1" in --dataset) DATASET="$2"; shift 2 ;; *) die "unknown argument: $1" ;; esac; done
    case "$DATASET" in */*) ;; *) die "give --dataset OWNER/SLUG (or set KAGGLE_USERNAME)" ;; esac
    OUT="$REPO/dataset/v1/data/kaggle/${DATASET#*/}"
    mkdir -p "$OUT"
    "$KAGGLE" datasets download -d "$DATASET" -p "$OUT" --unzip
    # The dataset holds shelp-data*.zip; Kaggle may hand it back still zipped.
    for z in "$OUT"/*.zip; do [ -f "$z" ] && { unzip -oq "$z" -d "$OUT" && rm -f "$z"; }; done
    echo "data in $OUT"; ls "$OUT"
    ;;
  model)
    KEY="${1:-}"; shift || true
    case "$KEY" in g270|s135|q500) ;; *) die "model must be g270, s135 or q500" ;; esac
    KERNEL=""; FOR_OLLAMA=0
    while [ $# -gt 0 ]; do case "$1" in
      --kernel) KERNEL="$2"; shift 2 ;;
      --for-ollama) FOR_OLLAMA=1; shift ;;
      *) die "unknown argument: $1" ;; esac; done
    [ -n "$KERNEL" ] || die "give --kernel OWNER/NOTEBOOK-SLUG (the notebook that trained the model)"
    OUT="$REPO/models/shelp-$KEY/kaggle"
    mkdir -p "$OUT"
    "$KAGGLE" kernels output "$KERNEL" -p "$OUT"
    ( cd "$OUT" && ls -la && sha256sum ./*.gguf 2>/dev/null || true )
    if [ "$FOR_OLLAMA" = 1 ]; then
      Q8="$(ls "$OUT"/shelp-"$KEY"*.gguf 2>/dev/null | grep -v -- '-f16' | head -1)"
      [ -n "$Q8" ] || die "no Q8 GGUF in $OUT"
      cp "$Q8" "$REPO/models/shelp-$KEY/shelp-$KEY.gguf"
      echo "copied to models/shelp-$KEY/shelp-$KEY.gguf; next: cd models/shelp-$KEY && ollama create shelp:$KEY -f Modelfile"
      [ "$KEY" = g270 ] && echo "note: v1 Gemma GGUFs from the Kaggle run need training/scripts/fix_gemma_gguf_tokenizer.py first (see training/guides/06)."
    fi
    ;;
  *) sed -n '2,20p' "$0"; exit 1 ;;
esac
