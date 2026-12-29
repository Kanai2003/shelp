#!/usr/bin/env bash
# Structural checks for the shelp .deb files (used by CI; no root needed).
#
#   packaging/deb/test-debs.sh [--dir dist] [--require shelp_amd64.deb,...] [deb...]
#
# With no deb arguments, checks every known asset present in --dir:
#   shelp_amd64.deb shelp_arm64.deb shelp-model-g270-v4_all.deb shelp-model-g270-v2_all.deb shelp-model-g270_all.deb shelp-model-s135_all.deb
# --require makes listed assets mandatory (missing = failure).
# Runs lintian too when it is installed (errors fail the test, warnings are shown).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
DIR="$REPO/dist"
REQUIRE=""
DEBS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --dir) DIR="${2:?}"; shift 2 ;;
    --require) REQUIRE="${2:?}"; shift 2 ;;
    -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) DEBS+=("$1"); shift ;;
  esac
done

FAIL=0
ok()   { echo "  ok   $*"; }
bad()  { echo "  FAIL $*"; FAIL=1; }
check() { local msg="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$msg"; else bad "$msg"; fi; }

if [ ${#DEBS[@]} -eq 0 ]; then
  for n in shelp_amd64.deb shelp_arm64.deb shelp-model-g270-v4_all.deb shelp-model-g270-v2_all.deb shelp-model-g270_all.deb shelp-model-s135_all.deb; do
    [ -f "$DIR/$n" ] && DEBS+=("$DIR/$n")
  done
fi
IFS=, read -r -a REQ <<<"$REQUIRE"
for n in "${REQ[@]}"; do
  [ -z "$n" ] || [ -f "$DIR/$n" ] || bad "required asset missing: $DIR/$n"
done
[ ${#DEBS[@]} -gt 0 ] || { echo "test-debs: no .deb files found in $DIR" >&2; exit 1; }

WORK="$(mktemp -d "${TMPDIR:-/tmp}/shelp-debtest.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

mode_is() { [ "$(stat -c %a "$1")" = "$2" ]; }
field() { dpkg-deb -f "$1" "$2"; }

# The personal names to keep out of packages are stored only as SHA-256 hashes
# of the lowercase word, so this script never spells them out. Every word in
# every text file under the given directories is hashed and compared.
NAME_HASHES=(0764c17f821f05da47aae0a83d2a978a9c7ce171f40268772d89748d705a2c23 ead5ed81c19bf247c6ed0a50a0833c312e9a92862d0dba352a646170c40549e0)
no_personal_names() {
  { grep -rIhoE '[[:alpha:]]+' "$@" || true; } | tr '[:upper:]' '[:lower:]' | sort -u |
    python3 -I -c 'import hashlib, sys
bad = set(sys.argv[1:])
hits = [w for w in sys.stdin.read().split() if hashlib.sha256(w.encode()).hexdigest() in bad]
sys.exit(1 if hits else 0)' "${NAME_HASHES[@]}"
}

for deb in "${DEBS[@]}"; do
  base="$(basename "$deb")"
  echo "== $base"
  pkg="$(field "$deb" Package)"; arch="$(field "$deb" Architecture)"
  check "dpkg-deb -I parses" dpkg-deb -I "$deb"
  check "file name matches ${pkg}_${arch}.deb" test "$base" = "${pkg}_${arch}.deb"
  for f in Package Version Architecture Maintainer Installed-Size Section Priority Homepage Description; do
    check "control has $f" test -n "$(field "$deb" "$f")"
  done
  check "maintainer is the project address" test "$(field "$deb" Maintainer)" = "shelp maintainers <Kanai2003@users.noreply.github.com>"
  check "homepage under github.com/Kanai2003" grep -q '^https://github.com/Kanai2003/' <<<"$(field "$deb" Homepage)"
  check "description says preview" grep -qi preview <<<"$(field "$deb" Description)"
  check "data owned by root:root" bash -c "! dpkg-deb -c '$deb' | awk '{print \$2}' | grep -qv '^root/root\$'"
  check "only files under /usr" bash -c "! dpkg-deb -c '$deb' | awk '{print \$6}' | grep -Ev '^\./(usr(/.*)?)?\$' | grep -q ."

  root="$WORK/$pkg-$arch"
  mkdir -p "$root"
  dpkg-deb -x "$deb" "$root"
  dpkg-deb -e "$deb" "$root/DEBIAN"
  doc="$root/usr/share/doc/$pkg"
  check "md5sums match contents" bash -c "cd '$root' && md5sum --quiet -c DEBIAN/md5sums"
  check "no maintainer scripts" bash -c "! ls '$root/DEBIAN' | grep -Eq '^(pre|post)(inst|rm)\$'"
  check "directories are 0755" bash -c "! find '$root/usr' -type d ! -perm 0755 | grep -q ."
  check "copyright present (0644)" mode_is "$doc/copyright" 644
  check "copyright is DEP-5" grep -q '^Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/' "$doc/copyright"
  check "changelog.Debian.gz valid gzip" gzip -t "$doc/changelog.Debian.gz"
  check "changelog version matches" bash -c "zcat '$doc/changelog.Debian.gz' | head -1 | grep -qF '$pkg ($(field "$deb" Version))'"
  check "README present" test -f "$doc/README"
  check "no personal names" no_personal_names "$root" "$root/DEBIAN"

  case "$pkg" in
    shelp)
      bin="$root/usr/bin/shelp"
      check "/usr/bin/shelp is 0755" mode_is "$bin" 755
      check "other usr files are 0644" bash -c "! find '$root/usr' -type f ! -path '*/usr/bin/shelp' ! -perm 0644 | grep -q ."
      want="X86-64"; [ "$arch" = arm64 ] && want="AArch64"
      check "ELF machine matches $arch" bash -c "readelf -h '$bin' | grep -q 'Machine:.*$want'"
      check "binary stripped (no .symtab)" bash -c "! readelf -S '$bin' | grep -q '\.symtab'"
      check "Depends on a model package" grep -qF 'shelp-model-g270-v4 | shelp-model-g270-v2 | shelp-model-g270 | shelp-model-s135' <<<"$(field "$deb" Depends)"
      check "Depends on libc6" grep -q 'libc6' <<<"$(field "$deb" Depends)"
      check "man page shelp.1.gz valid" gzip -t "$root/usr/share/man/man1/shelp.1.gz"
      check "copyright covers llama.cpp/ggml" grep -q 'The ggml authors' "$doc/copyright"
      check "README has bash and zsh hook lines" bash -c "grep -qF 'eval \"\$(shelp init bash)\"' '$doc/README' && grep -qF 'eval \"\$(shelp init zsh)\"' '$doc/README'"
      if ls "$doc"/THIRD_PARTY_LICENSES.md* >/dev/null 2>&1; then ok "THIRD_PARTY_LICENSES shipped"; else echo "  warn THIRD_PARTY_LICENSES.md not shipped (required for releases)"; fi
      ;;
    shelp-model-*)
      m="${pkg#shelp-model-}"
      gguf="$root/usr/share/shelp/models/shelp-$m.gguf"
      check "Architecture all" test "$arch" = all
      check "Enhances shelp" test "$(field "$deb" Enhances)" = shelp
      check "shelp-$m.gguf is 0644" mode_is "$gguf" 644
      check "gguf has GGUF magic" test "$(head -c4 "$gguf")" = GGUF
      check "all usr files 0644" bash -c "! find '$root/usr' -type f ! -perm 0644 | grep -q ."
      check "NOTICE present" test -f "$doc/NOTICE"
      if [ -f "$REPO/dist/models/SHA256SUMS" ] && grep -q "shelp-$m.gguf" "$REPO/dist/models/SHA256SUMS"; then
        check "gguf sha256 matches dist/models/SHA256SUMS" test \
          "$(sha256sum "$gguf" | cut -d' ' -f1)" = "$(awk -v n="shelp-$m.gguf" '$2==n{print $1}' "$REPO/dist/models/SHA256SUMS")"
      fi
      if [ "$m" != s135 ]; then
        check "NOTICE has exact Gemma notice" grep -qF 'Gemma is provided under and subject to the Gemma Terms of Use found at ai.google.dev/gemma/terms' "$doc/NOTICE"
        check "NOTICE has modification notice" grep -qF "shelp-$m is a fine-tuned derivative of google/gemma-3-270m-it, modified by the shelp authors" "$doc/NOTICE"
        check "NOTICE names only shelp-$m" bash -c "! grep -oE 'shelp-g270[-a-z0-9]*' '$doc/NOTICE' | grep -vqx 'shelp-$m'"
        check "copyright carries Gemma Terms of Use text" grep -q 'Section 3: DISTRIBUTION AND RESTRICTIONS' "$doc/copyright"
        check "copyright carries Prohibited Use Policy" grep -q 'You may not use nor allow others to use Gemma or Model Derivatives' "$doc/copyright"
        check "Gemma terms text is not a TODO placeholder" bash -c "! grep -q 'TODO' '$doc/copyright'"
      else
        check "copyright points to common-licenses/Apache-2.0" grep -qF '/usr/share/common-licenses/Apache-2.0' "$doc/copyright"
        check "NOTICE has modification notice" grep -qF 'shelp-s135 is a fine-tuned derivative of HuggingFaceTB/SmolLM2-135M-Instruct' "$doc/NOTICE"
      fi
      ;;
    *) bad "unknown package $pkg" ;;
  esac

  if command -v lintian >/dev/null; then
    echo "  -- lintian"
    out="$(lintian --no-tag-display-limit "$deb" 2>&1 || true)"
    [ -n "$out" ] && sed 's/^/     /' <<<"$out"
    if grep -q '^E:' <<<"$out"; then bad "lintian errors"; else ok "lintian: no errors"; fi
  fi
done

echo
if [ "$FAIL" = 0 ]; then echo "test-debs: all checks passed"; else echo "test-debs: FAILED"; fi
exit "$FAIL"
