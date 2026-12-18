#!/usr/bin/env bash
# Convenience: stage models and build + test every Linux .deb into dist/.
#
#   packaging/build-all-linux.sh [--binary app/target/release/shelp] [--arch amd64]
#                                [--version 0.1.0] [--skip-models]
#
# Extra arguments for stage-models.sh can be passed via STAGE_ARGS, e.g.
#   STAGE_ARGS="--download" packaging/build-all-linux.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
BINARY="$REPO/app/target/release/shelp"
ARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"
VERSION="0.1.0"
MODELS=1
while [ $# -gt 0 ]; do
  case "$1" in
    --binary) BINARY="${2:?}"; shift 2 ;;
    --arch) ARCH="${2:?}"; shift 2 ;;
    --version) VERSION="${2:?}"; shift 2 ;;
    --skip-models) MODELS=0; shift ;;
    -h|--help) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 1 ;;
  esac
done
OUT="$REPO/dist"
"$HERE/deb/build-deb.sh" --binary "$BINARY" --arch "$ARCH" --version "$VERSION" --out "$OUT"
if [ "$MODELS" = 1 ]; then
  # shellcheck disable=SC2086
  "$HERE/stage-models.sh" --out "$OUT/models" ${STAGE_ARGS:-}
  for m in g270 s135; do
    "$HERE/deb/build-model-deb.sh" --model "$m" --gguf "$OUT/models/shelp-$m.gguf" --version "$VERSION" --out "$OUT"
  done
fi
"$HERE/deb/test-debs.sh" --dir "$OUT"
( cd "$OUT" && sha256sum ./*.deb | sed 's# \./# #' )
