#!/usr/bin/env bash
# Stage the Hugging Face model repository (https://huggingface.co/Kanai2003/shelp):
#
#   packaging/stage-hf.sh [--models DIR] [--out dist/hf]
#
# DIR (default dist/models, as written by packaging/stage-models.sh) must hold
# shelp-g270-v4.gguf, shelp-g270-v2.gguf, shelp-s135.gguf and shelp-g270.gguf. Output layout:
#
#   README.md                 model card (models/huggingface/README.md)
#   SHA256SUMS                every .gguf, bare file names
#   ATTRIBUTION.md            tldr-pages (CC BY 4.0) notice for the v2 and v3 training data
#   shelp-g270-v4/            shelp-g270-v4.gguf NOTICE GEMMA_TERMS_OF_USE.txt GEMMA_PROHIBITED_USE_POLICY.txt
#   shelp-g270-v2/            shelp-g270-v2.gguf NOTICE GEMMA_TERMS_OF_USE.txt GEMMA_PROHIBITED_USE_POLICY.txt
#   shelp-g270/               shelp-g270.gguf    NOTICE GEMMA_TERMS_OF_USE.txt GEMMA_PROHIBITED_USE_POLICY.txt
#   shelp-s135/               shelp-s135.gguf    LICENSE
#
# Upload (after `hf auth login`):  hf upload Kanai2003/shelp dist/hf . --repo-type model
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
LIC="$REPO/packaging/licenses"
MODELS="$REPO/dist/models"
OUT="$REPO/dist/hf"

die() { echo "stage-hf: error: $*" >&2; exit 1; }
while [ $# -gt 0 ]; do
  case "$1" in
    --models) MODELS="${2:?}"; shift 2 ;;
    --out)    OUT="${2:?}"; shift 2 ;;
    -h|--help) sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

place() { rm -f "$2"; ln "$1" "$2" 2>/dev/null || cp "$1" "$2"; }

rm -rf "$OUT"
mkdir -p "$OUT"
for m in g270-v4 g270-v2 g270 s135; do
  src="$MODELS/shelp-$m.gguf"
  [ -f "$src" ] || die "missing $src (run packaging/stage-models.sh; add --only g270-v2 and --only g270 for the older models)"
  [ "$(head -c4 "$src")" = "GGUF" ] || die "$src is not a GGUF file"
  d="$OUT/shelp-$m"
  mkdir -p "$d"
  place "$src" "$d/shelp-$m.gguf"
  case "$m" in
    g270-v4) cp "$LIC/GEMMA_NOTICE.txt" "$d/NOTICE" ;;
    g270-v2)
      # GEMMA_NOTICE.txt is written for g270-v4; adapt it for the older models.
      sed -e 's/shelp-g270-v4/shelp-g270-v2/g' \
          -e 's|(full fine-tune on shelp-dataset-v2 and shelp-dataset-v3, converted to GGUF Q8_0)|(LoRA fine-tune on shelp-dataset-v2, merged into the weights, converted to GGUF Q8_0)|' \
          "$LIC/GEMMA_NOTICE.txt" > "$d/NOTICE"
      grep -q 'LoRA fine-tune' "$d/NOTICE" || die "could not adapt the Gemma NOTICE for g270-v2" ;;
    g270)
      sed -e 's/shelp-g270-v4/shelp-g270/g' \
          -e 's|(full fine-tune on shelp-dataset-v2 and shelp-dataset-v3, converted to GGUF Q8_0)|(full fine-tune on the shelp shell-command dataset, converted to GGUF Q8_0)|' \
          "$LIC/GEMMA_NOTICE.txt" > "$d/NOTICE"
      grep -q 'shell-command dataset' "$d/NOTICE" || die "could not adapt the Gemma NOTICE for g270" ;;
  esac
  case "$m" in
    g270*) cp "$LIC/GEMMA_TERMS_OF_USE.txt" "$LIC/GEMMA_PROHIBITED_USE_POLICY.txt" "$d/" ;;
    s135)  cp "$LIC/SMOLLM2_LICENSE.txt" "$d/LICENSE" ;;
  esac
done
cp "$REPO/models/huggingface/README.md" "$OUT/README.md"
cat "$REPO/dataset/v2/ATTRIBUTION.md" <(echo) "$REPO/dataset/v3/ATTRIBUTION.md" > "$OUT/ATTRIBUTION.md"
( cd "$OUT" && sha256sum shelp-*/shelp-*.gguf | sed 's|  .*/|  |' > SHA256SUMS )

echo "stage-hf: $OUT"
( cd "$OUT" && find . -type f | sort )
cat "$OUT/SHA256SUMS"
echo "upload: hf upload Kanai2003/shelp $OUT . --repo-type model"
