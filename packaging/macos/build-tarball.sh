#!/usr/bin/env bash
# build-tarball.sh: package a built shelp binary as the macOS release tarball.
#
# Usage:
#   packaging/macos/build-tarball.sh --binary PATH [--version 0.1.0] [--arch arm64] [--out dist]
#
#   --binary PATH   the compiled `shelp` binary (required; any binary works for testing on Linux)
#   --version V     version string, default: version from app/Cargo.toml (0.1.0)
#   --arch A        arch label in the file name, default arm64
#   --out DIR       output directory, default dist (relative to the current directory)
#
# Output: DIR/shelp-macos-<arch>.tar.gz (stable release asset name), containing
#   shelp-<version>-macos-<arch>/bin/shelp
#   shelp-<version>-macos-<arch>/share/doc/shelp/README.md, LICENSE-MIT, LICENSE-APACHE,
#       THIRD_PARTY_LICENSES.md (if app/THIRD_PARTY_LICENSES.md exists), LLAMA_CPP_LICENSE.txt,
#       GEMMA_NOTICE.txt (if present; the formula/installer add the Gemma model next to it)
# No model is inside: Homebrew fetches shelp-g270.gguf as a resource, install.sh downloads it.
# The last line of stdout is "<sha256>  <tarball path>". Exit codes: 0 ok, 1 error, 2 usage.
# Runs on macOS (bsdtar) and Linux (GNU tar).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BINARY="" VERSION="" ARCH="arm64" OUT="dist"

usage() { sed -n '2,21p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }
die() { echo "build-tarball: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --binary) BINARY="${2:?}"; shift 2 ;;
    --version) VERSION="${2:?}"; shift 2 ;;
    --arch) ARCH="${2:?}"; shift 2 ;;
    --out) OUT="${2:?}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done

[ -n "$BINARY" ] || { usage >&2; exit 2; }
[ -f "$BINARY" ] || die "binary not found: $BINARY"
if [ -z "$VERSION" ]; then
  VERSION="$(sed -n 's/^version *= *"\(.*\)"/\1/p' "$ROOT/app/Cargo.toml" | head -n1)"
  [ -n "$VERSION" ] || die "could not read version from app/Cargo.toml; pass --version"
fi
VERSION="${VERSION#v}"

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}'
  else shasum -a 256 "$1" | awk '{print $1}'; fi
}

first_existing() { for f in "$@"; do [ -f "$f" ] && { echo "$f"; return 0; }; done; return 1; }

README="$(first_existing "$ROOT/README.md" "$ROOT/app/README.md")" || die "README.md not found (repo root or app/)"
LICENSE="$(first_existing "$ROOT/LICENSE-MIT" "$ROOT/packaging/licenses/SHELP_LICENSE.txt")" || die "LICENSE not found"
LLAMA="$ROOT/packaging/licenses/LLAMA_CPP_LICENSE.txt"
[ -f "$LLAMA" ] || die "missing $LLAMA"

NAME="shelp-${VERSION}-macos-${ARCH}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
TARBALL="$OUT/shelp-macos-${ARCH}.tar.gz"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

D="$STAGE/$NAME"
mkdir -p "$D/bin" "$D/share/doc/shelp"
cp "$BINARY" "$D/bin/shelp"
chmod 0755 "$D/bin/shelp"
cp "$README" "$D/share/doc/shelp/README.md"
cp "$LICENSE" "$D/share/doc/shelp/LICENSE-MIT"
[ -f "$ROOT/LICENSE-APACHE" ] && cp "$ROOT/LICENSE-APACHE" "$D/share/doc/shelp/LICENSE-APACHE"
cp "$LLAMA" "$D/share/doc/shelp/LLAMA_CPP_LICENSE.txt"
[ -f "$ROOT/app/THIRD_PARTY_LICENSES.md" ] && cp "$ROOT/app/THIRD_PARTY_LICENSES.md" "$D/share/doc/shelp/"
[ -f "$ROOT/packaging/licenses/GEMMA_NOTICE.txt" ] && cp "$ROOT/packaging/licenses/GEMMA_NOTICE.txt" "$D/share/doc/shelp/"
chmod 0644 "$D"/share/doc/shelp/*

# Normalised owner/group; GNU tar and bsdtar spell it differently.
TAR_OPTS=()
TAR_VERSION="$(tar --version 2>/dev/null || true)"
case "$TAR_VERSION" in
  *"GNU tar"*) TAR_OPTS=(--owner=0 --group=0 --numeric-owner --sort=name) ;;
  *bsdtar*) TAR_OPTS=(--uid 0 --gid 0 --uname root --gname wheel) ;;
esac
# COPYFILE_DISABLE stops macOS tar from adding ._ AppleDouble files.
rm -f "$TARBALL"
COPYFILE_DISABLE=1 tar ${TAR_OPTS[@]+"${TAR_OPTS[@]}"} -czf "$TARBALL" -C "$STAGE" "$NAME"

echo "built $TARBALL"
tar -tzf "$TARBALL" | sed 's/^/  /'
echo "$(sha256 "$TARBALL")  $TARBALL"
