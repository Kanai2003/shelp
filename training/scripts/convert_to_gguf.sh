#!/usr/bin/env bash
# Fallback: convert a downloaded Hugging Face model folder (or the <slug>-hf.zip
# from the notebook) to GGUF on this computer. Normally the notebook already does
# this for you (cell 15); use this only if that cell failed or you want to redo it.
#
#   training/scripts/convert_to_gguf.sh s135 ~/Downloads/shelp-s135-hf.zip
#   training/scripts/convert_to_gguf.sh g270 ~/Downloads/shelp-g270-hf/
#
# Writes models/<slug>/<slug>.gguf (Q8_0) and <slug>-f16.gguf.
# The first run sets up llama.cpp's converter in training/.cache/ (needs git,
# python3 and ~1 GB for CPU-only PyTorch). Nothing is compiled.
set -euo pipefail

KEY="${1:-}"; SRC="${2:-}"
case "$KEY" in s135|g270) ;; *) echo "usage: $0 s135|g270 <hf-folder-or-zip>" >&2; exit 2 ;; esac
[ -e "$SRC" ] || { echo "no such file or folder: $SRC" >&2; exit 2; }

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CACHE="$ROOT/training/.cache"
SLUG="shelp-$KEY"
OUT="$ROOT/models/$SLUG"
mkdir -p "$CACHE" "$OUT"

if [ -f "$SRC" ]; then              # a zip: unpack it next to the cache
  HF="$CACHE/$SLUG-hf"
  rm -rf "$HF"; mkdir -p "$HF"
  python3 -c "import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$SRC" "$HF"
else
  HF="$SRC"
fi
[ -f "$HF/config.json" ] || { echo "$HF has no config.json: not a Hugging Face model folder" >&2; exit 1; }

if [ ! -d "$CACHE/llama.cpp" ]; then
  git clone --depth 1 https://github.com/ggml-org/llama.cpp "$CACHE/llama.cpp"
fi
if [ ! -x "$CACHE/venv/bin/python" ]; then
  python3 -m venv "$CACHE/venv"
  "$CACHE/venv/bin/pip" install -q --upgrade pip
  "$CACHE/venv/bin/pip" install -q --index-url https://download.pytorch.org/whl/cpu torch
  "$CACHE/venv/bin/pip" install -q "$CACHE/llama.cpp/gguf-py" "transformers==5.27.1" sentencepiece protobuf numpy
fi

for spec in "f16:$SLUG-f16.gguf" "q8_0:$SLUG.gguf"; do
  type="${spec%%:*}"; name="${spec#*:}"
  "$CACHE/venv/bin/python" "$CACHE/llama.cpp/convert_hf_to_gguf.py" "$HF" --outtype "$type" --outfile "$OUT/$name" >/dev/null
  echo "wrote $OUT/$name ($(du -h "$OUT/$name" | cut -f1))"
done
echo "next: training/scripts/install_in_ollama.sh $KEY $OUT/$SLUG.gguf --eval"
