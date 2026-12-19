#!/usr/bin/env bash
# build-pkg.sh: build the macOS installer package (the main macOS install), model included.
#
# Usage:
#   packaging/macos/build-pkg.sh --binary PATH --model-dir DIR [--version 0.1.0] [--out dist]
#                                [--sign "Developer ID Installer: ..."] [--dry-run] [--stage-dir DIR]
#
#   --binary PATH     the compiled arm64 `shelp` binary (required)
#   --model-dir DIR   directory holding shelp-g270-v2.gguf, e.g. dist/models from
#                     packaging/stage-models.sh (required). If DIR/SHA256SUMS exists, the model
#                     is checked against it.
#   --version V       package version, default: version from app/Cargo.toml
#   --out DIR         output directory, default dist
#   --sign IDENTITY   pass to productbuild --sign (optional; v0.1.0 ships unsigned)
#   --dry-run         stage the payload, resources and distribution.xml only; no pkgbuild or
#                     productbuild (works on Linux). Prints the staged tree and keeps it.
#   --stage-dir DIR   stage into DIR instead of a temp dir (kept afterwards)
#
# Output: OUT/shelp-macos-arm64.pkg (release asset name). The last line of stdout is
# "<sha256>  <pkg path>". Must run on macOS (pkgbuild/productbuild) unless --dry-run.
#
# Payload (installed relative to /):
#   usr/local/bin/shelp
#   usr/local/share/shelp/models/shelp-g270-v2.gguf    (shelp finds it via <exe>/../share/shelp/models)
#   usr/local/share/shelp/uninstall.sh              (copy of packaging/macos/uninstall.sh)
#   usr/local/share/doc/shelp/{README.md, LICENSE-MIT, LICENSE-APACHE, GEMMA_NOTICE.txt, GEMMA_TERMS_OF_USE.txt,
#       GEMMA_PROHIBITED_USE_POLICY.txt, LLAMA_CPP_LICENSE.txt, THIRD_PARTY_LICENSES.md}
# Package identifier io.github.kanai2003.shelp, install location /, arm64 only, macOS 13+.
# Exit codes: 0 ok, 1 error, 2 usage.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
IDENT="io.github.kanai2003.shelp"
MIN_MACOS="13.0"
BINARY="" MODEL_DIR="" VERSION="" OUT="dist" SIGN="" DRY=0 STAGE_DIR=""

usage() { sed -n '2,31p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }
die() { echo "build-pkg: error: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --binary) BINARY="${2:?}"; shift 2 ;;
    --model-dir) MODEL_DIR="${2:?}"; shift 2 ;;
    --version) VERSION="${2:?}"; shift 2 ;;
    --out) OUT="${2:?}"; shift 2 ;;
    --sign) SIGN="${2:?}"; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    --stage-dir) STAGE_DIR="${2:?}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done
if [ -z "$BINARY" ] || [ -z "$MODEL_DIR" ]; then
  usage >&2
  exit 2
fi

# Fail early and clearly off macOS.
if [ "$DRY" = 0 ]; then
  for tool in pkgbuild productbuild; do
    command -v "$tool" >/dev/null 2>&1 || die "$tool not found: build-pkg.sh must run on macOS (Xcode command line tools). Use --dry-run to only stage the payload."
  done
fi

[ -f "$BINARY" ] || die "binary not found: $BINARY"
MODEL="$MODEL_DIR/shelp-g270-v2.gguf"
[ -f "$MODEL" ] || die "model not found: $MODEL (run packaging/stage-models.sh)"
if [ -z "$VERSION" ]; then
  VERSION="$(sed -n 's/^version *= *"\(.*\)"/\1/p' "$ROOT/app/Cargo.toml" | head -n1)"
  [ -n "$VERSION" ] || die "could not read version from app/Cargo.toml; pass --version"
fi
VERSION="${VERSION#v}"

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}'
  else shasum -a 256 "$1" | awk '{print $1}'; fi
}

if [ -f "$MODEL_DIR/SHA256SUMS" ]; then
  want="$(awk '{f=$2; sub(/^\*/, "", f); if (f == "shelp-g270-v2.gguf") {print $1; exit}}' "$MODEL_DIR/SHA256SUMS")"
  if [ -n "$want" ]; then
    [ "$(sha256 "$MODEL")" = "$want" ] || die "shelp-g270-v2.gguf does not match $MODEL_DIR/SHA256SUMS"
    echo "model sha256 ok ($want)"
  fi
fi

need() { [ -f "$1" ] || die "missing $1"; echo "$1"; }
README="$(need "$ROOT/README.md")"
LICENSE="$(need "$ROOT/LICENSE-MIT")"
LICENSE_APACHE="$(need "$ROOT/LICENSE-APACHE")"
LIC="$ROOT/packaging/licenses"
GEMMA_NOTICE="$(need "$LIC/GEMMA_NOTICE.txt")"
GEMMA_TERMS="$(need "$LIC/GEMMA_TERMS_OF_USE.txt")"
GEMMA_PUP="$(need "$LIC/GEMMA_PROHIBITED_USE_POLICY.txt")"
LLAMA="$(need "$LIC/LLAMA_CPP_LICENSE.txt")"
UNINSTALL="$(need "$HERE/uninstall.sh")"

if [ -n "$STAGE_DIR" ]; then
  rm -rf "$STAGE_DIR"; mkdir -p "$STAGE_DIR"; W="$(cd "$STAGE_DIR" && pwd)"
else
  W="$(mktemp -d)"
  [ "$DRY" = 1 ] || trap 'rm -rf "$W"' EXIT
fi

# ---------- payload ----------
P="$W/payload"
mkdir -p "$P/usr/local/bin" "$P/usr/local/share/shelp/models" "$P/usr/local/share/doc/shelp"
install -m 0755 "$BINARY" "$P/usr/local/bin/shelp"
install -m 0644 "$MODEL" "$P/usr/local/share/shelp/models/shelp-g270-v2.gguf"
install -m 0755 "$UNINSTALL" "$P/usr/local/share/shelp/uninstall.sh"
D="$P/usr/local/share/doc/shelp"
install -m 0644 "$README" "$D/README.md"
install -m 0644 "$LICENSE" "$D/LICENSE-MIT"
install -m 0644 "$LICENSE_APACHE" "$D/LICENSE-APACHE"
for f in "$GEMMA_NOTICE" "$GEMMA_TERMS" "$GEMMA_PUP" "$LLAMA"; do install -m 0644 "$f" "$D/"; done
for f in "$ROOT/app/THIRD_PARTY_LICENSES.md" "$LIC/THIRD_PARTY_LICENSES.md"; do
  [ -f "$f" ] && { install -m 0644 "$f" "$D/THIRD_PARTY_LICENSES.md"; break; }
done

# ---------- installer resources ----------
R="$W/resources"
mkdir -p "$R"
cat > "$R/welcome.html" <<EOF
<!DOCTYPE html>
<html><head><meta charset="utf-8"></head>
<body style="font-family: -apple-system, Helvetica, sans-serif; font-size: 13px;">
<h2>shelp $VERSION</h2>
<p>shelp turns plain-English requests into shell commands, with a safety label and a short
explanation. A small fine-tuned model runs entirely on this Mac; nothing is sent anywhere.</p>
<p>This installs:</p>
<ul>
<li><code>/usr/local/bin/shelp</code></li>
<li>the default model <code>/usr/local/share/shelp/models/shelp-g270-v2.gguf</code> (about 280 MB)</li>
<li>documentation and licenses in <code>/usr/local/share/doc/shelp</code></li>
</ul>
<p>shelp $VERSION and its v1 models are a <b>preview</b>: always read a command before you run it.
shelp never runs a command for you.</p>
</body></html>
EOF
cat > "$R/readme.html" <<'EOF'
<!DOCTYPE html>
<html><head><meta charset="utf-8"></head>
<body style="font-family: -apple-system, Helvetica, sans-serif; font-size: 13px;">
<h3>After installing</h3>
<p>Open Terminal and try:</p>
<pre>shelp what is my ip address</pre>
<p>Recommended: enable the shell hook, which puts the suggested command on your next prompt line
(you still press Enter yourself):</p>
<pre>echo 'eval "$(shelp init zsh)"' &gt;&gt; ~/.zshrc</pre>
<p>Then open a new Terminal window.</p>
<h3>Optional smaller model (s135)</h3>
<pre>mkdir -p ~/.local/share/shelp/models
curl -fL -o ~/.local/share/shelp/models/shelp-s135.gguf \
  https://huggingface.co/Kanai2003/shelp/resolve/main/shelp-s135/shelp-s135.gguf
shelp --model s135 what is my ip address</pre>
<h3>Uninstall</h3>
<pre>sudo /usr/local/share/shelp/uninstall.sh</pre>
<p>More: https://github.com/Kanai2003/shelp</p>
</body></html>
EOF
{
  printf 'shelp is dual-licensed under the MIT License or the Apache License 2.0, at your option.\n\n'
  cat "$LICENSE"
  printf '\n\n'
  cat "$LICENSE_APACHE"
  printf '\n\n====================================================================\n'
  printf 'The bundled model shelp-g270-v2.gguf\n'
  printf '====================================================================\n\n'
  cat "$GEMMA_NOTICE"
  printf '\nThe full Gemma Terms of Use and Gemma Prohibited Use Policy are installed in\n'
  printf '/usr/local/share/doc/shelp/ (GEMMA_TERMS_OF_USE.txt, GEMMA_PROHIBITED_USE_POLICY.txt).\n'
  printf '\n====================================================================\n'
  printf 'llama.cpp (linked into the shelp binary)\n'
  printf '====================================================================\n\n'
  cat "$LLAMA"
} > "$R/license.txt"

cat > "$W/distribution.xml" <<EOF
<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
    <title>shelp $VERSION</title>
    <welcome file="welcome.html" mime-type="text/html"/>
    <readme file="readme.html" mime-type="text/html"/>
    <license file="license.txt" mime-type="text/plain"/>
    <options customize="never" require-scripts="false" hostArchitectures="arm64"/>
    <domains enable_anywhere="false" enable_currentUserHome="false" enable_localSystem="true"/>
    <volume-check>
        <allowed-os-versions>
            <os-version min="$MIN_MACOS"/>
        </allowed-os-versions>
    </volume-check>
    <choices-outline>
        <line choice="default">
            <line choice="$IDENT"/>
        </line>
    </choices-outline>
    <choice id="default"/>
    <choice id="$IDENT" visible="false">
        <pkg-ref id="$IDENT"/>
    </choice>
    <pkg-ref id="$IDENT" version="$VERSION" onConclusion="none">shelp-component.pkg</pkg-ref>
</installer-gui-script>
EOF

if [ "$DRY" = 1 ]; then
  echo "dry run: staged in $W (not removed); would run:"
  echo "  pkgbuild --root $P --identifier $IDENT --version $VERSION --install-location / $W/pkgs/shelp-component.pkg"
  echo "  productbuild --distribution $W/distribution.xml --resources $R --package-path $W/pkgs${SIGN:+ --sign \"$SIGN\"} $OUT/shelp-macos-arm64.pkg"
  (cd "$W" && find . -type f | LC_ALL=C sort | sed 's/^\.\//  /')
  exit 0
fi

# ---------- build ----------
if command -v xattr >/dev/null 2>&1; then
  xattr -cr "$P" || true
fi
mkdir -p "$W/pkgs" "$OUT"
OUT="$(cd "$OUT" && pwd)"
PKG="$OUT/shelp-macos-arm64.pkg"
rm -f "$PKG"
COPYFILE_DISABLE=1 pkgbuild --root "$P" --identifier "$IDENT" --version "$VERSION" \
  --install-location / --ownership recommended "$W/pkgs/shelp-component.pkg"
productbuild --distribution "$W/distribution.xml" --resources "$R" --package-path "$W/pkgs" \
  ${SIGN:+--sign "$SIGN"} "$PKG"

echo "built $PKG"
pkgutil --payload-files "$PKG" 2>/dev/null | sed 's/^/  /' || true
echo "$(sha256 "$PKG")  $PKG"
