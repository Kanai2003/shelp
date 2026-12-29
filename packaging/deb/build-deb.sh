#!/usr/bin/env bash
# Build the `shelp` binary .deb (CLI + daemon, no model).
#
#   packaging/deb/build-deb.sh --binary app/target/release/shelp --arch amd64 \
#       [--version <app/Cargo.toml version>] [--revision 1] [--out dist]
#
# Output: <out>/shelp_<arch>.deb  (stable release asset name, see app/DESIGN.md)
# Needs: dpkg-deb, gzip, readelf (binutils). Uses dpkg-shlibdeps when it can
# resolve the binary's libraries (native builds); falls back to readelf otherwise.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"

BINARY=""
ARCH=""
VERSION="$(sed -n 's/^version *= *"\(.*\)"/\1/p' "$REPO/app/Cargo.toml" | head -n1)"
REVISION="1"
OUT="$REPO/dist"

die()  { echo "build-deb: error: $*" >&2; exit 1; }
warn() { echo "build-deb: warning: $*" >&2; }
usage() { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --binary)   BINARY="${2:?}"; shift 2 ;;
    --arch)     ARCH="${2:?}"; shift 2 ;;
    --version)  VERSION="${2:?}"; shift 2 ;;
    --revision) REVISION="${2:?}"; shift 2 ;;
    --out)      OUT="${2:?}"; shift 2 ;;
    -h|--help)  usage 0 ;;
    *) echo "unknown argument: $1" >&2; usage 1 ;;
  esac
done

[ -n "$BINARY" ] || die "--binary is required"
[ -f "$BINARY" ] || die "binary not found: $BINARY"
case "$ARCH" in amd64|arm64) ;; *) die "--arch must be amd64 or arm64" ;; esac
command -v dpkg-deb >/dev/null || die "dpkg-deb not found"
command -v readelf  >/dev/null || die "readelf not found (install binutils)"

# Sanity: binary architecture matches --arch.
machine="$(readelf -h "$BINARY" | awk -F: '/Machine:/{gsub(/^ +/,"",$2); print $2}')"
case "$ARCH:$machine" in
  amd64:*X86-64*|arm64:*AArch64*) ;;
  *) die "binary machine '$machine' does not match --arch $ARCH" ;;
esac

DEBVER="$VERSION${REVISION:+-$REVISION}"
umask 022
WORK="$(mktemp -d "${TMPDIR:-/tmp}/shelp-deb.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
ROOT="$WORK/root"
DOC="$ROOT/usr/share/doc/shelp"
mkdir -p "$ROOT/DEBIAN" "$ROOT/usr/bin" "$DOC"

# --- binary ----------------------------------------------------------------
install -m 0755 "$BINARY" "$ROOT/usr/bin/shelp"
STRIP=""
case "$ARCH" in
  arm64) for s in aarch64-linux-gnu-strip llvm-strip strip; do command -v "$s" >/dev/null && { STRIP="$s"; break; }; done ;;
  amd64) for s in x86_64-linux-gnu-strip strip llvm-strip; do command -v "$s" >/dev/null && { STRIP="$s"; break; }; done ;;
esac
if [ -n "$STRIP" ] && "$STRIP" --strip-unneeded --remove-section=.comment --remove-section=.note "$ROOT/usr/bin/shelp" 2>/dev/null; then
  echo "build-deb: stripped with $STRIP"
else
  # restore an unmodified copy in case a failed strip left a partial file
  install -m 0755 "$BINARY" "$ROOT/usr/bin/shelp"
  warn "could not strip the $ARCH binary (no working strip); shipping it unstripped"
fi

# --- shared library dependencies -------------------------------------------
shlibs_fallback() {
  # Map DT_NEEDED entries to Debian packages; libc6 gets a minimum version from
  # the highest GLIBC_x.y symbol version the binary references.
  local f="$1" needed glibc deps=()
  needed="$(readelf -dW "$f" | sed -n 's/.*(NEEDED).*\[\(.*\)\].*/\1/p')"
  glibc="$(readelf --dyn-syms -W "$f" | grep -o 'GLIBC_[0-9][0-9.]*' | sed 's/GLIBC_//' | sort -uV | tail -n1)"
  local seen_libc=0 lib
  for lib in $needed; do
    case "$lib" in
      libc.so.*|libm.so.*|libpthread.so.*|libdl.so.*|librt.so.*|ld-linux*.so.*)
        seen_libc=1 ;;
      libstdc++.so.*) deps+=("libstdc++6") ;;
      libgcc_s.so.*)  deps+=("libgcc-s1") ;;
      libgomp.so.*)   deps+=("libgomp1") ;;
      *) warn "no package mapping for NEEDED $lib; add it to Depends by hand" ;;
    esac
  done
  if [ "$seen_libc" = 1 ]; then
    if [ -n "$glibc" ]; then deps=("libc6 (>= $glibc)" "${deps[@]}"); else deps=("libc6" "${deps[@]}"); fi
  fi
  local IFS=,; echo "${deps[*]}" | sed 's/,/, /g'
}

shlibs_dpkg() {
  # dpkg-shlibdeps needs a debian/control in the working directory.
  [ -z "${SHELP_NO_SHLIBDEPS:-}" ] || return 1   # force the readelf fallback (testing)
  command -v dpkg-shlibdeps >/dev/null || return 1
  [ "$(dpkg --print-architecture 2>/dev/null)" = "$ARCH" ] || return 1
  local d="$WORK/shlibdeps"
  mkdir -p "$d/debian"
  printf 'Source: shelp\n\nPackage: shelp\nArchitecture: %s\n' "$ARCH" > "$d/debian/control"
  (cd "$d" && dpkg-shlibdeps -O -e"$ROOT/usr/bin/shelp" 2>"$WORK/shlibdeps.err") \
    | sed -n 's/^shlibs:Depends=//p' | grep . || { cat "$WORK/shlibdeps.err" >&2; return 1; }
}

if SHLIBS="$(shlibs_dpkg)"; then
  echo "build-deb: shlibs (dpkg-shlibdeps): $SHLIBS"
else
  SHLIBS="$(shlibs_fallback "$ROOT/usr/bin/shelp")"
  echo "build-deb: shlibs (readelf fallback): $SHLIBS"
fi
DEPENDS="${SHLIBS:+$SHLIBS, }shelp-model-g270-v4 | shelp-model-g270-v2 | shelp-model-g270 | shelp-model-s135"

# --- docs ------------------------------------------------------------------
TPL="third-party crate licenses are not included in this build"
if [ -f "$REPO/app/THIRD_PARTY_LICENSES.md" ]; then
  install -m 0644 "$REPO/app/THIRD_PARTY_LICENSES.md" "$DOC/THIRD_PARTY_LICENSES.md"
  # Debian policy 12.3: doc files over 4 kB are gzip-compressed.
  if [ "$(stat -c %s "$DOC/THIRD_PARTY_LICENSES.md")" -gt 4096 ]; then
    gzip -9n "$DOC/THIRD_PARTY_LICENSES.md"
    TPL="/usr/share/doc/shelp/THIRD_PARTY_LICENSES.md.gz"
  else
    TPL="/usr/share/doc/shelp/THIRD_PARTY_LICENSES.md"
  fi
else
  warn "app/THIRD_PARTY_LICENSES.md not found; Rust crate licenses will NOT be shipped (fine for test builds, not for a release)"
fi

indent_license() { sed -e 's/^[[:space:]]*$/./' -e 's/^/ /' "$1"; }

{
cat <<EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: shelp
Upstream-Contact: https://github.com/Kanai2003/shelp/issues
Source: https://github.com/Kanai2003/shelp
Comment: The shelp binary statically links llama.cpp/ggml (vendored by the
 llama-cpp-sys-2 crate) and a number of Rust crates. The licenses of all
 Rust crates compiled into the binary are listed in
 $TPL
 (generated from Cargo.lock at release time).
 .
 The language model is not part of this package; see the copyright file of
 shelp-model-g270-v4, shelp-model-g270-v2, shelp-model-g270 or
 shelp-model-s135.

Files: *
Copyright: 2026 The shelp authors
License: MIT or Apache-2.0

Files: llama.cpp/* ggml/*
Copyright: 2023-2026 The ggml authors
License: MIT
Comment: llama.cpp and ggml, https://github.com/ggml-org/llama.cpp, compiled
 into /usr/bin/shelp.

License: MIT
EOF
indent_license "$REPO/LICENSE-MIT" | sed '1,4d'
echo
cat <<'APACHE'
License: Apache-2.0
 Licensed under the Apache License, Version 2.0 (the "License");
 you may not use this file except in compliance with the License.
 You may obtain a copy of the License at
 .
     http://www.apache.org/licenses/LICENSE-2.0
 .
 Unless required by applicable law or agreed to in writing, software
 distributed under the License is distributed on an "AS IS" BASIS,
 WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 See the License for the specific language governing permissions and
 limitations under the License.
 .
 On Debian systems, the complete text of the Apache License, Version 2.0
 can be found in "/usr/share/common-licenses/Apache-2.0".
APACHE
} > "$DOC/copyright"
chmod 0644 "$DOC/copyright"

cat > "$DOC/README" <<'EOF'
shelp - plain-English to shell command helper (preview)
=======================================================

shelp turns a plain-English request into a single shell command using a
tiny fine-tuned model that runs locally. It NEVER runs commands itself: it
prints a suggestion with a safety rating and a one-line explanation.

Usage
  shelp what is my ip address
  shelp kill the process on port 3000
  shelp --model s135 list files larger than 100 MB
  shelp models          # which models are installed, and where
  shelp status          # is the background daemon running?
  shelp stop            # stop the daemon now

Shell hook (puts the suggested command on your next prompt line, unexecuted,
so you can review/edit it and press Enter yourself):
  bash: add to ~/.bashrc   eval "$(shelp init bash)"
  zsh:  add to ~/.zshrc    eval "$(shelp init zsh)"

Models
  The default model lives in the shelp-model-g270-v4 package
  (/usr/share/shelp/models/shelp-g270-v4.gguf); the smaller alternative is
  shelp-model-s135. Choose with --model, $SHELP_MODEL, or "model = ..." in
  ~/.config/shelp/config.toml. Without a choice, shelp uses g270-v4, or
  whichever model is installed.

Daemon
  The first request starts a per-user background daemon that keeps the model
  in memory; it exits by itself after an idle timeout (300 s by default,
  --idle-timeout / $SHELP_IDLE_TIMEOUT). Nothing runs system-wide, so
  removing the package does not need to stop anything; a still-running daemon
  simply exits when idle (or run `shelp stop` before uninstalling).

Project: https://github.com/Kanai2003/shelp
EOF
chmod 0644 "$DOC/README"

# Man page
mkdir -p "$ROOT/usr/share/man/man1"
gzip -9n -c "$HERE/shelp.1" > "$ROOT/usr/share/man/man1/shelp.1.gz"
chmod 0644 "$ROOT/usr/share/man/man1/shelp.1.gz"

# Lintian overrides: this package is distributed outside the Debian archive
# (GitHub releases / own apt repo), so there is no ITP bug to close.
mkdir -p "$ROOT/usr/share/lintian/overrides"
printf '%s: initial-upload-closes-no-bugs\n' "shelp" > "$ROOT/usr/share/lintian/overrides/shelp"
chmod 0644 "$ROOT/usr/share/lintian/overrides/shelp"

DATE="$(date -R -u -d "@${SOURCE_DATE_EPOCH:-$(date +%s)}")"
cat > "$WORK/changelog" <<EOF
shelp ($DEBVER) unstable; urgency=medium

  * Release $VERSION (preview): CLI + warm per-user daemon, llama.cpp backend,
    bash/zsh hooks. Models ship separately (shelp-model-g270-v4, shelp-model-s135).

 -- shelp maintainers <Kanai2003@users.noreply.github.com>  $DATE
EOF
gzip -9n -c "$WORK/changelog" > "$DOC/changelog.Debian.gz"
chmod 0644 "$DOC/changelog.Debian.gz"

# --- control ---------------------------------------------------------------
SIZE="$(du -k -s --apparent-size "$ROOT" --exclude=DEBIAN | cut -f1)"
cat > "$ROOT/DEBIAN/control" <<EOF
Package: shelp
Version: $DEBVER
Architecture: $ARCH
Maintainer: shelp maintainers <Kanai2003@users.noreply.github.com>
Installed-Size: $SIZE
Depends: $DEPENDS
Suggests: shelp-model-s135
Section: utils
Priority: optional
Homepage: https://github.com/Kanai2003/shelp
Description: plain-English to shell command helper (preview)
 shelp turns a plain-English request such as "kill the process on port 3000"
 into a single shell command, using a tiny fine-tuned language model that
 runs locally through llama.cpp. No network access is needed.
 .
 shelp never runs commands itself. It prints the suggestion with a safety
 rating and a short explanation; the optional bash/zsh hook places the
 command on your next prompt line so you can review, edit and run it yourself.
 .
 This is a preview release. It needs a model package: shelp-model-g270-v4
 (default), shelp-model-g270 or shelp-model-s135.
EOF
(cd "$ROOT" && find usr -type f -print0 | sort -z | xargs -0 md5sum) > "$ROOT/DEBIAN/md5sums"
chmod 0644 "$ROOT/DEBIAN/control" "$ROOT/DEBIAN/md5sums"
find "$ROOT" -type d -exec chmod 0755 {} +

mkdir -p "$OUT"
DEB="$OUT/shelp_${ARCH}.deb"
dpkg-deb --build --root-owner-group -Zxz "$ROOT" "$DEB" >/dev/null
echo "build-deb: wrote $DEB ($(du -h "$DEB" | cut -f1)), Version $DEBVER"
echo "build-deb: Depends: $DEPENDS"
