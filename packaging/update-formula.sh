#!/usr/bin/env bash
# update-formula.sh: write version, tarball sha256 and model sha256 into the Homebrew formula.
#
# Usage:
#   packaging/update-formula.sh --version 0.1.0 [TARBALL SOURCE] [MODEL SOURCE] [--tap-dir DIR]
#
# Tarball source (pick one; default --from-release):
#   --tarball PATH          sha256 of a local shelp-macos-arm64.tar.gz
#   --tarball-sha256 HEX    use this hash as is
#   --from-release          SHA256SUMS of release v<version> (downloads the tarball if it is not listed)
#   --placeholder           write the placeholder REPLACE_WITH_TARBALL_SHA256 (repo copy of the formula)
# Model source (default: dist/models/shelp-g270-v2.gguf if it exists, else Hugging Face):
#   --model PATH            sha256 of a local shelp-g270-v2.gguf
#   --model-sha256 HEX      use this hash as is
#   --model-from-release    SHA256SUMS of https://huggingface.co/Kanai2003/shelp ($SHELP_MODELS_URL)
# Other:
#   --tap-dir DIR           tap checkout holding Formula/shelp.rb (default: packaging/homebrew-tap)
#   --repo OWNER/NAME       GitHub repo for release URLs (default: Kanai2003/shelp)
#
# Rewrites in Formula/shelp.rb: the stable url (v<version>), `version`, the stable sha256 and the
# sha256 inside `resource "model-g270-v2"`. Idempotent: running it twice gives the same file.
# Prints the resulting values. Exit codes: 0 ok, 1 error, 2 usage.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="" TAP_DIR="$ROOT/packaging/homebrew-tap" REPO="Kanai2003/shelp"
TAR_MODE="release" TAR_ARG="" MODEL_MODE="auto" MODEL_ARG=""
PLACEHOLDER="REPLACE_WITH_TARBALL_SHA256"
TARBALL_NAME="shelp-macos-arm64.tar.gz" MODEL_NAME="shelp-g270-v2.gguf"

usage() { sed -n '2,25p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }
die() { echo "update-formula: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --version) VERSION="${2:?}"; shift 2 ;;
    --tarball) TAR_MODE="file"; TAR_ARG="${2:?}"; shift 2 ;;
    --tarball-sha256) TAR_MODE="hash"; TAR_ARG="${2:?}"; shift 2 ;;
    --from-release) TAR_MODE="release"; shift ;;
    --placeholder) TAR_MODE="placeholder"; shift ;;
    --model) MODEL_MODE="file"; MODEL_ARG="${2:?}"; shift 2 ;;
    --model-sha256) MODEL_MODE="hash"; MODEL_ARG="${2:?}"; shift 2 ;;
    --model-from-release) MODEL_MODE="release"; shift ;;
    --tap-dir) TAP_DIR="${2:?}"; shift 2 ;;
    --repo) REPO="${2:?}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done
[ -n "$VERSION" ] || { usage >&2; exit 2; }
VERSION="${VERSION#v}"
FORMULA="$TAP_DIR/Formula/shelp.rb"
[ -f "$FORMULA" ] || die "formula not found: $FORMULA"
DL="https://github.com/$REPO/releases/download"

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}'
  else shasum -a 256 "$1" | awk '{print $1}'; fi
}
fetch() { curl -fsSL --retry 3 -o "$2" "$1"; }
is_hex64() { [[ "$1" =~ ^[0-9a-f]{64}$ ]]; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# hash_from_release TAG NAME: look NAME up in TAG's SHA256SUMS, else download NAME and hash it.
hash_from_release() {
  local tag="$1" name="$2" h=""
  if fetch "$DL/$tag/SHA256SUMS" "$TMP/sums-$tag" 2>/dev/null; then
    h="$(awk -v n="$name" '{f=$2; sub(/^\*/, "", f); if (f == n) {print $1; exit}}' "$TMP/sums-$tag")"
  fi
  if [ -z "$h" ]; then
    echo "update-formula: $name not in $tag/SHA256SUMS; downloading it" >&2
    fetch "$DL/$tag/$name" "$TMP/$name" || die "download failed: $DL/$tag/$name"
    h="$(sha256 "$TMP/$name")"
  fi
  echo "$h"
}

case "$TAR_MODE" in
  file) [ -f "$TAR_ARG" ] || die "no such tarball: $TAR_ARG"; TAR_SHA="$(sha256 "$TAR_ARG")" ;;
  hash) TAR_SHA="$TAR_ARG" ;;
  release) TAR_SHA="$(hash_from_release "v$VERSION" "$TARBALL_NAME")" ;;
  placeholder) TAR_SHA="$PLACEHOLDER" ;;
esac
[ "$TAR_SHA" = "$PLACEHOLDER" ] || is_hex64 "$TAR_SHA" || die "bad tarball sha256: $TAR_SHA"

if [ "$MODEL_MODE" = "auto" ]; then
  if [ -f "$ROOT/dist/models/$MODEL_NAME" ]; then MODEL_MODE="file"; MODEL_ARG="$ROOT/dist/models/$MODEL_NAME"
  else MODEL_MODE="release"; fi
fi
case "$MODEL_MODE" in
  file) [ -f "$MODEL_ARG" ] || die "no such model: $MODEL_ARG"; MODEL_SHA="$(sha256 "$MODEL_ARG")" ;;
  hash) MODEL_SHA="$MODEL_ARG" ;;
  release)
    MODELS_URL="${SHELP_MODELS_URL:-https://huggingface.co/Kanai2003/shelp/resolve/main}"
    fetch "$MODELS_URL/SHA256SUMS" "$TMP/model-sums" || die "cannot download $MODELS_URL/SHA256SUMS"
    MODEL_SHA="$(awk -v n="$MODEL_NAME" '{f=$2; sub(/^\*/, "", f); if (f == n) {print $1; exit}}' "$TMP/model-sums")"
    [ -n "$MODEL_SHA" ] || die "$MODEL_NAME not in $MODELS_URL/SHA256SUMS" ;;
esac
is_hex64 "$MODEL_SHA" || die "bad model sha256: $MODEL_SHA"

# Rewrite: top-level url/version/sha256 (2-space indent) and the sha256 inside the model resource.
awk -v ver="$VERSION" -v tsha="$TAR_SHA" -v msha="$MODEL_SHA" -v dl="$DL" -v tname="$TARBALL_NAME" '
  /^  resource "model-g270-v2" do/ { inres = 1 }
  inres && /^  end/ { inres = 0 }
  /^  url "/ && !inres     { print "  url \"" dl "/v" ver "/" tname "\""; next }
  /^  version "/           { print "  version \"" ver "\""; next }
  /^  sha256 "/ && !inres  { print "  sha256 \"" tsha "\""; next }
  inres && /^    sha256 "/ { print "    sha256 \"" msha "\""; next }
  { print }
' "$FORMULA" > "$TMP/shelp.rb"

grep -q "sha256 \"$TAR_SHA\"" "$TMP/shelp.rb" || die "tarball sha256 line not found in $FORMULA"
grep -q "sha256 \"$MODEL_SHA\"" "$TMP/shelp.rb" || die "model sha256 line not found in $FORMULA"
if cmp -s "$TMP/shelp.rb" "$FORMULA"; then
  echo "unchanged: $FORMULA"
else
  cat "$TMP/shelp.rb" > "$FORMULA"
  echo "updated: $FORMULA"
fi
echo "version        $VERSION"
echo "tarball sha256 $TAR_SHA"
echo "model sha256   $MODEL_SHA"
