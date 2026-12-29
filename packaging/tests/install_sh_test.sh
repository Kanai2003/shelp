#!/usr/bin/env bash
# install_sh_test.sh: tests for packaging/install.sh (and, briefly, build-tarball.sh and
# update-formula.sh). Runs on Linux without network or root; needs python3 and curl or wget.
#
# Usage: packaging/tests/install_sh_test.sh
#   env SHELP_TEST_SH=dash   run install.sh with this shell (default: sh)
#
# What it covers:
#   - shellcheck (if installed) and `sh -n` / `dash -n`
#   - --dry-run on Linux (uname shim), nothing downloaded
#   - a local release served by `python3 -m http.server` (SHELP_BASE_URL), with fake `sudo`, `apt`
#     and `dpkg` on PATH that only log: asserts the apt command, -y, --with-s135, latest vs version
#     URLs, that a missing terminal without -y prints the command instead, and that a bad
#     checksum aborts before apt
#   - Linux without apt (SHELP_NO_APT=1): unpacks dummy .debs with dpkg-deb into a temp HOME
#   - a model that is installed and up to date is not downloaded again; a damaged one is
#   - a cut model download continues, in the same run and in the next, with curl and GNU wget; also
#     a server without Range, a damaged unfinished file and an unsafe cache folder
#   - macOS (uname shim: Darwin/arm64) without brew: tarball + model into a temp HOME;
#     with a fake brew: tarball unless SHELP_USE_BREW=1, then `brew tap kanai2003/tap` +
#     `brew install shelp`; Intel Mac refused
#   - build-tarball.sh layout, build-pkg.sh --dry-run payload/distribution.xml, uninstall.sh --dry-run,
#     update-formula.sh idempotency (on a copy of the tap)
# Exit code: 0 when every check passes, 1 otherwise.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG="$(cd "$HERE/.." && pwd)"
INSTALL="$PKG/install.sh"
SH="${SHELP_TEST_SH:-sh}"
PASS=0 FAIL=0
T="$(mktemp -d)"
SERVER_PID="" RANGE_PID=""
cleanup() { kill ${SERVER_PID:+"$SERVER_PID"} ${RANGE_PID:+"$RANGE_PID"} 2>/dev/null; rm -rf "$T"; }
trap cleanup EXIT

ok() { PASS=$((PASS + 1)); echo "ok   - $1"; }
bad() { FAIL=$((FAIL + 1)); echo "FAIL - $1"; [ -n "${2:-}" ] && sed 's/^/       | /' "$2" | head -40; }
check() { local name="$1"; shift; if "$@"; then ok "$name"; else bad "$name" "${OUTF:-}"; fi; }
has() { grep -qF -- "$2" "$1"; }
sha() { sha256sum "$1" | awk '{print $1}'; }
# No controlling terminal, so install.sh cannot prompt (like `curl | sh` in CI).
if command -v setsid >/dev/null 2>&1; then NOTTY=(setsid -w); else NOTTY=(); fi

# ---------- static checks ----------
if command -v shellcheck >/dev/null 2>&1; then
  check "shellcheck install.sh" shellcheck -s sh "$INSTALL"
  check "shellcheck other scripts" shellcheck "$PKG/update-formula.sh" "$PKG/macos/build-tarball.sh" "$PKG/macos/build-pkg.sh" "$HERE/install_sh_test.sh"
  check "shellcheck uninstall.sh" shellcheck -s sh "$PKG/macos/uninstall.sh"
else
  echo "skip - shellcheck not installed"
fi
check "sh -n install.sh" sh -n "$INSTALL"
if command -v dash >/dev/null 2>&1; then check "dash -n install.sh" dash -n "$INSTALL"; fi
for f in update-formula.sh macos/build-tarball.sh macos/build-pkg.sh; do check "bash -n $f" bash -n "$PKG/$f"; done

# system_path CMD: where the system keeps CMD, /usr/bin and /bin first.
# shellcheck disable=SC2016
system_path() { env PATH="/usr/bin:/bin:$PATH" bash -c 'type -P "$1"' _ "$1"; }

# ---------- shims ----------
# make_shims DIR OS ARCH [with_brew]: uname shim + logging fake sudo/apt/dpkg (+ brew).
make_shims() {
  local d="$1"
  mkdir -p "$d"
  cat > "$d/uname" <<EOF
#!/bin/sh
case "\$1" in -s) echo $2 ;; -m) echo $3 ;; *) exec /bin/uname "\$@" ;; esac
EOF
  cat > "$d/sudo" <<EOF
#!/bin/sh
echo "sudo \$*" >> "$d/log"
exec "\$@"
EOF
  cat > "$d/apt" <<EOF
#!/bin/sh
echo "apt \$* | cwd-files: \$(ls | tr '\n' ' ')" >> "$d/log"
EOF
  printf '#!/bin/sh\nexit 0\n' > "$d/dpkg"
  if [ "${4:-}" = with_brew ]; then
    printf '#!/bin/sh\necho "brew $*" >> "%s/log"\n' "$d" > "$d/brew"
  fi
  chmod +x "$d"/*
  : > "$d/log"
}

# ---------- fake release ----------
SRV="$T/srv"
REL="$SRV/download/v0.1.0"
MOD="$SRV/models-flat"   # model files; served in the Hugging Face layout under /hf (below)
mkdir -p "$REL" "$MOD" "$SRV/download/v0.0.9" "$SRV/latest"
ln -s ../download/v0.1.0 "$SRV/latest/download"
# Hugging Face layout: /hf/SHA256SUMS and /hf/shelp-<m>/shelp-<m>.gguf (symlinks into $MOD,
# so edits of $MOD/SHA256SUMS below are what the server returns)
mkdir -p "$SRV/hf/shelp-g270-v2" "$SRV/hf/shelp-g270-v4" "$SRV/hf/shelp-s135" "$SRV/hf/shelp-g270"
ln -s ../models-flat/SHA256SUMS "$SRV/hf/SHA256SUMS"
ln -s ../../models-flat/shelp-g270-v4.gguf "$SRV/hf/shelp-g270-v4/shelp-g270-v4.gguf"
ln -s ../../models-flat/shelp-g270-v2.gguf "$SRV/hf/shelp-g270-v2/shelp-g270-v2.gguf"
ln -s ../../models-flat/shelp-s135.gguf "$SRV/hf/shelp-s135/shelp-s135.gguf"
ln -s ../../models-flat/shelp-g270.gguf "$SRV/hf/shelp-g270/shelp-g270.gguf"

# dummy binary + debs (real .debs via dpkg-deb when available, else opaque bytes)
FAKEBIN="$T/fake-shelp"
printf '#!/bin/sh\necho "shelp 0.1.0"\n' > "$FAKEBIN"; chmod +x "$FAKEBIN"
head -c 4096 /dev/urandom > "$MOD/shelp-g270-v4.gguf"
head -c 2048 /dev/urandom > "$MOD/shelp-s135.gguf"
head -c 3072 /dev/urandom > "$MOD/shelp-g270.gguf"
head -c 3000 /dev/urandom > "$MOD/shelp-g270-v2.gguf"
build_deb() { # build_deb NAME ARCH OUTFILE FILES-SETUP-CMD
  local root="$T/debroot-$1"; mkdir -p "$root/DEBIAN"
  printf 'Package: %s\nVersion: 0.1.0\nArchitecture: %s\nMaintainer: shelp authors <noreply@example.invalid>\nDescription: test\n' "$1" "$2" > "$root/DEBIAN/control"
  eval "$4"
  if command -v dpkg-deb >/dev/null 2>&1; then dpkg-deb -Zxz -b --root-owner-group "$root" "$3" >/dev/null 2>&1 || dpkg-deb -b "$root" "$3" >/dev/null
  else head -c 1024 /dev/urandom > "$3"; fi
}
# The setup snippets are eval'ed inside build_deb, where $root is set.
# shellcheck disable=SC2016
for a in amd64 arm64; do
  build_deb shelp $a "$REL/shelp_$a.deb" 'mkdir -p "$root/usr/bin"; cp "$FAKEBIN" "$root/usr/bin/shelp"'
done
# shellcheck disable=SC2016
build_deb shelp-model-g270 all "$REL/shelp-model-g270-v4_all.deb" 'mkdir -p "$root/usr/share/shelp/models"; cp "$MOD/shelp-g270-v4.gguf" "$root/usr/share/shelp/models/"'
# shellcheck disable=SC2016
build_deb shelp-model-s135 all "$REL/shelp-model-s135_all.deb" 'mkdir -p "$root/usr/share/shelp/models"; cp "$MOD/shelp-s135.gguf" "$root/usr/share/shelp/models/"'

# mac tarball with build-tarball.sh (needs the repo README/LICENSE/licenses), else by hand
if "$PKG/macos/build-tarball.sh" --binary "$FAKEBIN" --version 0.1.0 --out "$REL" > "$T/bt.out" 2>&1; then
  OUTF="$T/bt.out"
  check "build-tarball: layout" bash -c "tar -tzf '$REL/shelp-macos-arm64.tar.gz' | grep -qx 'shelp-0.1.0-macos-arm64/bin/shelp' && tar -tzf '$REL/shelp-macos-arm64.tar.gz' | grep -qx 'shelp-0.1.0-macos-arm64/share/doc/shelp/LLAMA_CPP_LICENSE.txt' && ! tar -tzf '$REL/shelp-macos-arm64.tar.gz' | grep -q gguf"
  check "build-tarball: prints sha256" has "$T/bt.out" "$(sha "$REL/shelp-macos-arm64.tar.gz")"
else
  echo "skip - build-tarball.sh failed (repo docs missing?); building the tarball by hand"; cat "$T/bt.out"
  mkdir -p "$T/tb/shelp-0.1.0-macos-arm64/bin" "$T/tb/shelp-0.1.0-macos-arm64/share/doc/shelp"
  cp "$FAKEBIN" "$T/tb/shelp-0.1.0-macos-arm64/bin/shelp"; echo x > "$T/tb/shelp-0.1.0-macos-arm64/share/doc/shelp/README.md"
  tar -czf "$REL/shelp-macos-arm64.tar.gz" -C "$T/tb" shelp-0.1.0-macos-arm64
fi
(cd "$REL" && sha256sum ./*.deb shelp-macos-arm64.tar.gz | sed 's| \./| |' > SHA256SUMS)
(cd "$MOD" && sha256sum shelp-g270-v4.gguf shelp-g270-v2.gguf shelp-s135.gguf shelp-g270.gguf > SHA256SUMS)
# v0.0.9: same files, but SHA256SUMS lies about the binary deb
cp "$REL"/*.deb "$REL/shelp-macos-arm64.tar.gz" "$SRV/download/v0.0.9/"
sed "s/^[0-9a-f]*\(  shelp_amd64.deb\)$/$(printf '0%.0s' $(seq 64))\1/" "$REL/SHA256SUMS" > "$SRV/download/v0.0.9/SHA256SUMS"

PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')"
python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$SRV" > "$T/http.log" 2>&1 &
SERVER_PID=$!
for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/download/v0.1.0/SHA256SUMS" >/dev/null 2>&1 && break; sleep 0.1; done
BASE="http://127.0.0.1:$PORT"

# run_install NAME SHIMDIR HOME -- ARGS... : runs install.sh, output in $T/NAME.out
run_install() {
  local name="$1" shims="$2" home="$3"; shift 4
  OUTF="$T/$name.out"
  mkdir -p "$home"
  env -i PATH="$shims${ONLY_SHIMS-:/usr/bin:/bin}" HOME="$home" SHELL=/bin/bash SHELP_BASE_URL="$BASE" SHELP_MODELS_URL="$BASE/hf" \
    ${XENV:+$XENV} "${NOTTY[@]}" "$SH" "$INSTALL" "$@" > "$OUTF" 2>&1 < /dev/null
}
if [ "$(id -u)" = 0 ]; then SUDO_PFX=""; else SUDO_PFX="sudo "; fi

# ---------- Linux dry run ----------
S="$T/shim-dry"; make_shims "$S" Linux x86_64
: > "$T/http.log"
run_install dry "$S" "$T/h-dry" -- --dry-run --version 0.1.0; rc=$?
check "dry-run: exit 0" [ $rc = 0 ]
check "dry-run: versioned deb URL" has "$OUTF" "would download $BASE/download/v0.1.0/shelp_amd64.deb"
check "dry-run: apt command" has "$OUTF" "${SUDO_PFX}apt install ./shelp_amd64.deb ./shelp-model-g270-v4_all.deb"
check "dry-run: nothing run" [ ! -s "$S/log" ]
check "dry-run: no downloads" bash -c "! grep -q 'GET ' '$T/http.log'"

# ---------- Linux apt, -y ----------
S="$T/shim-apt"; make_shims "$S" Linux x86_64
run_install apt-y "$S" "$T/h-apt" -- -y --version 0.1.0; rc=$?
check "apt -y: exit 0" [ $rc = 0 ]
check "apt -y: ran apt install with both debs" has "$S/log" "apt install -y ./shelp_amd64.deb ./shelp-model-g270-v4_all.deb"
[ -n "$SUDO_PFX" ] && check "apt -y: through sudo" has "$S/log" "sudo apt install -y ./shelp_amd64.deb ./shelp-model-g270-v4_all.deb"
check "apt -y: debs present in apt's cwd" has "$S/log" "shelp-model-g270-v4_all.deb shelp_amd64.deb"
check "apt -y: hook hint for bash" has "$OUTF" "echo 'eval \"\$(shelp init bash)\"' >> ~/.bashrc"
check "apt -y: test command hint" has "$OUTF" "shelp what is my ip address"

# ---------- Linux apt, arm64, latest, --with-s135 ----------
S="$T/shim-s135"; make_shims "$S" Linux aarch64
run_install apt-s135 "$S" "$T/h-s135" -- -y --with-s135; rc=$?
check "apt s135: exit 0" [ $rc = 0 ]
check "apt s135: three debs, arm64" has "$S/log" "apt install -y ./shelp_arm64.deb ./shelp-model-g270-v4_all.deb ./shelp-model-s135_all.deb"
check "apt s135: latest URL used" grep -q "GET /latest/download/shelp_arm64.deb" "$T/http.log"

# ---------- --model: choose the main model ----------
S="$T/shim-m-s135"; make_shims "$S" Linux x86_64
run_install apt-model-s135 "$S" "$T/h-m-s135" -- -y --version 0.1.0 --model s135; rc=$?
check "--model s135: exit 0" [ $rc = 0 ]
check "--model s135: s135 deb instead of g270-v4" has "$S/log" "apt install -y ./shelp_amd64.deb ./shelp-model-s135_all.deb"
check "--model s135: g270-v4 deb not installed" bash -c "! grep -q 'shelp-model-g270-v4' '$S/log'"
check "--model s135: config hint" has "$OUTF" 'model = "s135"'
S="$T/shim-m-g270"; make_shims "$S" Linux x86_64
run_install apt-model-g270 "$S" "$T/h-m-g270" -- -y --version 0.1.0 --model=shelp:g270; rc=$?
check "--model g270: exit 0" [ $rc = 0 ]
check "--model g270: g270-v4 deb (needed by shelp)" has "$S/log" "apt install -y ./shelp_amd64.deb ./shelp-model-g270-v4_all.deb"
check "--model g270: v1 file in ~/.local" cmp -s "$MOD/shelp-g270.gguf" "$T/h-m-g270/.local/share/shelp/models/shelp-g270.gguf"
check "--model g270: config hint" has "$OUTF" 'model = "g270"'
S="$T/shim-m-v2"; make_shims "$S" Linux x86_64
run_install apt-model-v2 "$S" "$T/h-m-v2" -- -y --version 0.1.0 --model=g270-v2; rc=$?
check "--model g270-v2: exit 0" [ $rc = 0 ]
check "--model g270-v2: v2 file in ~/.local" cmp -s "$MOD/shelp-g270-v2.gguf" "$T/h-m-v2/.local/share/shelp/models/shelp-g270-v2.gguf"
check "--model g270-v2: config hint" has "$OUTF" 'model = "g270-v2"'
S="$T/shim-m-bad"; make_shims "$S" Linux x86_64
run_install apt-model-bad "$S" "$T/h-m-bad" -- -y --model gpt; rc=$?
check "--model gpt: usage error (exit 2)" [ $rc = 2 ]
check "--model gpt: message" has "$OUTF" "unknown model: gpt"
check "--model gpt: nothing run" [ ! -s "$S/log" ]
S="$T/shim-m-dflt"; make_shims "$S" Linux x86_64
run_install apt-model-default "$S" "$T/h-m-dflt" -- -y --version 0.1.0 --model g270-v4; rc=$?
check "--model g270-v4: no config hint" bash -c "! grep -q 'model = ' '$OUTF'"

# ---------- Linux apt, no tty, no -y: print the command ----------
S="$T/shim-notty"; make_shims "$S" Linux x86_64
run_install apt-notty "$S" "$T/h-notty" -- --version 0.1.0; rc=$?
check "no tty: exit 0" [ $rc = 0 ]
check "no tty: prints the apt command" has "$OUTF" "&& ${SUDO_PFX}apt install ./shelp_amd64.deb ./shelp-model-g270-v4_all.deb"
check "no tty: did not run sudo/apt" [ ! -s "$S/log" ]
DIR="$(sed -n 's/^  cd \(.*\) && .*apt install.*/\1/p' "$OUTF")"
check "no tty: downloaded files kept for the printed command" test -n "$DIR" -a -f "$DIR/shelp_amd64.deb" -a -f "$DIR/shelp-model-g270-v4_all.deb"
[ -n "$DIR" ] && rm -rf "$DIR"

# ---------- bad checksum aborts ----------
S="$T/shim-bad"; make_shims "$S" Linux x86_64
run_install bad-sum "$S" "$T/h-bad" -- -y --version 0.0.9; rc=$?
check "bad checksum: non-zero exit" [ $rc != 0 ]
check "bad checksum: message" has "$OUTF" "checksum mismatch for shelp_amd64.deb"
check "bad checksum: apt not run" [ ! -s "$S/log" ]

# ---------- Linux without apt: dpkg-deb into ~/.local ----------
if command -v dpkg-deb >/dev/null 2>&1; then
  S="$T/shim-noapt"; make_shims "$S" Linux x86_64
  XENV="SHELP_NO_APT=1" run_install noapt "$S" "$T/h-noapt" -- --version 0.1.0; rc=$?
  check "no apt: exit 0" [ $rc = 0 ]
  check "no apt: binary installed" [ -x "$T/h-noapt/.local/bin/shelp" ]
  check "no apt: model installed" cmp -s "$MOD/shelp-g270-v4.gguf" "$T/h-noapt/.local/share/shelp/models/shelp-g270-v4.gguf"
  check "no apt: PATH warning" has "$OUTF" "is not on your PATH"
  check "no apt: PATH goes to the shell profile" has "$OUTF" "/.local/bin:\$PATH\"' >> ~/.bashrc"
  check "no apt: says that the commands are AI-made" has "$OUTF" "DISCLAIMER.md"
  check "no apt: apt not run" [ ! -s "$S/log" ]

  # Arch, Fedora, openSUSE: no dpkg-deb either, so the installer reads the .deb itself.
  S="$T/shim-nodpkg"; make_shims "$S" Linux x86_64; rm "$S/apt" "$S/dpkg"
  for c in "$SH" setsid curl wget awk sed grep tail head cat cp mv ln rm rmdir mkdir mktemp chmod ls id \
           basename sleep sha256sum tar xz gzip dd wc cut tr; do
    c="$(system_path "$c")" && ln -sf "$c" "$S/${c##*/}"
  done
  ONLY_SHIMS="" run_install nodpkg "$S" "$T/h-nodpkg" -- --version 0.1.0; rc=$?
  check "no dpkg-deb: exit 0" [ $rc = 0 ]
  check "no dpkg-deb: binary installed" cmp -s "$FAKEBIN" "$T/h-nodpkg/.local/bin/shelp"
  check "no dpkg-deb: model installed" cmp -s "$MOD/shelp-g270-v4.gguf" "$T/h-nodpkg/.local/share/shelp/models/shelp-g270-v4.gguf"
  check "no dpkg-deb: no warning" bash -c "! grep -q 'does not start here' '$OUTF'"
  rm "$S/xz"
  ONLY_SHIMS="" run_install noxz "$S" "$T/h-noxz" -- --version 0.1.0; rc=$?
  check "no xz: stops and says so" bash -c "[ $rc != 0 ] && grep -q \"'xz' is needed\" '$OUTF'"
else
  echo "skip - dpkg-deb not installed (no-apt path)"
fi

# ---------- models: skip when up to date, continue when cut ----------
# A release that lists its model files, on a server with Range support. $CTL/cut: bytes to send
# before dropping the connection of a model download; $CTL/norange: ignore Range.
CTL="$T/ctl"; mkdir -p "$CTL" "$SRV/download/v0.2.0"
cp "$REL"/*.deb "$SRV/download/v0.2.0/"
cat "$REL/SHA256SUMS" "$MOD/SHA256SUMS" > "$SRV/download/v0.2.0/SHA256SUMS"
cat > "$T/range.py" <<'EOF'
import http.server, os, re, sys
srv, ctl = sys.argv[1:3]
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        data = open(srv + self.path, "rb").read()
        rng = re.match(r"bytes=(\d+)-", self.headers.get("Range") or "")
        start = int(rng[1]) if rng and not os.path.exists(ctl + "/norange") else 0
        end = len(data)
        if "model" in self.path and os.path.exists(ctl + "/cut"):
            end = start + int(open(ctl + "/cut").read())
        with open(ctl + "/log", "a") as f: print("GET", self.path, "from", start, file=f)
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(data) - start))
        if start: self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        self.end_headers()
        self.wfile.write(data[start:end])
s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
open(ctl + "/port.new", "w").write(str(s.server_port)); os.rename(ctl + "/port.new", ctl + "/port")
s.serve_forever()
EOF
python3 "$T/range.py" "$SRV" "$CTL" 2>/dev/null &
RANGE_PID=$!
for _ in $(seq 50); do [ -s "$CTL/port" ] && break; sleep 0.1; done
MDEB="shelp-model-g270-v4_all.deb"
MGET="GET /download/v0.2.0/$MDEB from"
MSUM="$(sha "$REL/$MDEB")"
# with_range NAME SHIMDIR HOME -- ARGS...: run_install against that server, with an empty log
with_range() {
  local BASE; BASE="http://127.0.0.1:$(cat "$CTL/port")"
  : > "$CTL/log"
  run_install "$@"
}
hasnt() { ! has "$@"; }

# apt: a dpkg-query that reports the model package as installed, with its file in $T/sysmodel
S="$T/shim-skip"; make_shims "$S" Linux x86_64
mkdir -p "$T/sysmodel"; cp "$MOD/shelp-g270-v4.gguf" "$T/sysmodel/"
cat > "$S/dpkg-query" <<EOF
#!/bin/sh
case "\$*" in
  "-W "*" shelp-model-g270-v4") printf 'install ok installed' ;;
  "-L shelp-model-g270-v4") echo "$T/sysmodel/shelp-g270-v4.gguf" ;;
  *) exit 1 ;;
esac
EOF
chmod +x "$S/dpkg-query"
with_range skip-apt "$S" "$T/h-skip" -- -y --version 0.2.0; rc=$?
check "apt, model up to date: exit 0" [ $rc = 0 ]
check "apt, model up to date: only shelp installed" has "$S/log" "apt install -y ./shelp_amd64.deb |"
check "apt, model up to date: not downloaded" hasnt "$CTL/log" "$MDEB"
check "apt, model up to date: says so" has "$OUTF" "shelp-g270-v4.gguf already installed and up to date"
with_range skip-s135 "$S" "$T/h-skip" -- -y --version 0.2.0 --with-s135
check "apt, --with-s135: only the missing model" has "$S/log" "apt install -y ./shelp_amd64.deb ./shelp-model-s135_all.deb |"
run_install skip-old "$S" "$T/h-skip" -- -y --version 0.1.0
check "apt, release without model hashes: downloaded" has "$S/log" "apt install -y ./shelp_amd64.deb ./$MDEB"
echo x >> "$T/sysmodel/shelp-g270-v4.gguf"
with_range skip-damaged "$S" "$T/h-skip" -- -y --version 0.2.0
check "apt, damaged model: downloaded and reinstalled" has "$S/log" "apt install -y --reinstall ./shelp_amd64.deb ./$MDEB"

# continue_tests TOOL SHIMDIR: without apt, into ~/.local
continue_tests() {
  local t="$1" S="$2" H="$T/h-cont-$1" XENV="SHELP_NO_APT=1" K
  K="$H/.cache/shelp-install"
  installed() { cmp -s "$MOD/shelp-g270-v4.gguf" "$H/.local/share/shelp/models/shelp-g270-v4.gguf" && [ ! -e "$K" ]; }
  # unfinished MODE COMMAND...: nothing installed, and an unfinished download with COMMAND's output
  unfinished() { rm -rf "$H/.local"; mkdir -p "$K"; chmod "$1" "$K"; shift; "$@" > "$K/$MDEB.$MSUM"; }

  echo 3000 > "$CTL/cut"
  with_range "cut-$t" "$S" "$H" -- --version 0.2.0
  check "$t, cut download: continued in the same run" has "$CTL/log" "$MGET 3000"
  check "$t, cut download: installed, nothing kept" installed
  rm "$CTL/cut"
  with_range "again-$t" "$S" "$H" -- --version 0.2.0
  check "$t, model up to date: not downloaded" hasnt "$CTL/log" "$MDEB"
  check "$t, model up to date: still installed" installed

  unfinished 700 head -c 1000 "$REL/$MDEB"; echo old > "$K/$MDEB.0123"
  with_range "next-$t" "$S" "$H" -- --version 0.2.0
  check "$t, next run: continued" has "$CTL/log" "$MGET 1000"
  check "$t, next run: installed, nothing kept" installed

  unfinished 700 head -c 1000 /dev/urandom
  with_range "damaged-$t" "$S" "$H" -- --version 0.2.0
  check "$t, damaged unfinished file: started over" has "$CTL/log" "$MGET 0"
  check "$t, damaged unfinished file: installed" installed

  unfinished 700 head -c 1000 "$REL/$MDEB"; touch "$CTL/norange"
  with_range "norange-$t" "$S" "$H" -- --version 0.2.0
  check "$t, server without Range: installed" installed
  rm "$CTL/norange"

  unfinished 777 head -c 1000 "$REL/$MDEB"
  with_range "unsafe-$t" "$S" "$H" -- --version 0.2.0
  check "$t, cache folder open to others: not used" has "$CTL/log" "$MGET 0"
}
if command -v dpkg-deb >/dev/null 2>&1; then
  S="$T/shim-cont"; make_shims "$S" Linux x86_64
  if command -v curl >/dev/null 2>&1; then continue_tests curl "$S"; fi
  if wget --version 2>/dev/null | grep -q '^GNU Wget 1'; then
    # a PATH without curl
    S="$T/shim-wget"; make_shims "$S" Linux x86_64
    for c in "$SH" setsid wget awk sed grep tail head cat cp mv ln rm rmdir mkdir mktemp chmod ls id \
             basename sleep sha256sum dpkg-deb tar xz; do
      ln -sf "$(system_path "$c")" "$S/${c##*/}"
    done
    ONLY_SHIMS="" continue_tests wget "$S"
  fi
fi
kill "$RANGE_PID"; RANGE_PID=""

# ---------- macOS arm64 without brew ----------
{
  S="$T/shim-mac"; make_shims "$S" Darwin arm64
  run_install mac "$S" "$T/h-mac" -- --with-s135; rc=$?
  check "mac: exit 0" [ $rc = 0 ]
  check "mac: binary installed and runs" bash -c "[ \"\$('$T/h-mac/.local/bin/shelp' --version)\" = 'shelp 0.1.0' ]"
  check "mac: g270 model installed" cmp -s "$MOD/shelp-g270-v4.gguf" "$T/h-mac/.local/share/shelp/models/shelp-g270-v4.gguf"
  check "mac: s135 model installed" cmp -s "$MOD/shelp-s135.gguf" "$T/h-mac/.local/share/shelp/models/shelp-s135.gguf"
  check "mac: docs installed" [ -f "$T/h-mac/.local/share/doc/shelp/README.md" ]
  check "mac: PATH warning" has "$OUTF" "is not on your PATH"
  # second run: model already current, not downloaded again
  : > "$T/http.log"
  run_install mac2 "$S" "$T/h-mac" --; rc=$?
  check "mac rerun: exit 0" [ $rc = 0 ]
  check "mac rerun: model not re-downloaded" bash -c "! grep -q 'GET /hf/shelp-g270-v4/shelp-g270-v4.gguf' '$T/http.log'"
  # corrupted model on the server side of the check: bad SHA256SUMS for models aborts
  cp "$MOD/SHA256SUMS" "$T/msums.bak"; sed -i "s/^[0-9a-f]*\(  shelp-g270-v4.gguf\)$/$(printf 'f%.0s' $(seq 64))\1/" "$MOD/SHA256SUMS"
  rm -f "$T/h-mac/.local/share/shelp/models/shelp-g270-v4.gguf"
  run_install mac-bad "$S" "$T/h-mac" --; rc=$?
  check "mac bad model sum: non-zero exit" [ $rc != 0 ]
  check "mac bad model sum: model not installed" [ ! -e "$T/h-mac/.local/share/shelp/models/shelp-g270-v4.gguf" ]
  cp "$T/msums.bak" "$MOD/SHA256SUMS"
}

# ---------- macOS arm64 without brew, --model s135 ----------
S="$T/shim-mac-s135"; make_shims "$S" Darwin arm64
run_install mac-s135 "$S" "$T/h-mac-s135" -- --model s135; rc=$?
check "mac --model s135: exit 0" [ $rc = 0 ]
check "mac --model s135: s135 installed" cmp -s "$MOD/shelp-s135.gguf" "$T/h-mac-s135/.local/share/shelp/models/shelp-s135.gguf"
check "mac --model s135: g270-v4 not downloaded" [ ! -e "$T/h-mac-s135/.local/share/shelp/models/shelp-g270-v4.gguf" ]

# ---------- macOS arm64 with brew, --model g270 ----------
S="$T/shim-brew-g270"; make_shims "$S" Darwin arm64 with_brew
XENV="SHELP_USE_BREW=1" run_install brew-g270 "$S" "$T/h-brew-g270" -- --model g270; rc=$?
check "brew --model g270: exit 0" [ $rc = 0 ]
check "brew --model g270: brew install" has "$S/log" "brew install shelp"
check "brew --model g270: v1 file added" cmp -s "$MOD/shelp-g270.gguf" "$T/h-brew-g270/.local/share/shelp/models/shelp-g270.gguf"

# ---------- macOS arm64 with brew ----------
S="$T/shim-brew"; make_shims "$S" Darwin arm64 with_brew
XENV="SHELP_USE_BREW=1" run_install brew "$S" "$T/h-brew" --; rc=$?
check "brew: exit 0" [ $rc = 0 ]
check "brew: tap" has "$S/log" "brew tap kanai2003/tap"
check "brew: install" has "$S/log" "brew install shelp"

# ---------- macOS arm64 with brew installed, no opt-in: tarball, brew untouched ----------
S="$T/shim-brew-default"; make_shims "$S" Darwin arm64 with_brew
run_install brew-default "$S" "$T/h-brew-default" --; rc=$?
check "brew present, default: exit 0" [ $rc = 0 ]
check "brew present, default: brew not used" bash -c "! grep -q '^brew' '$S/log'"
check "brew present, default: binary from tarball" [ -x "$T/h-brew-default/.local/bin/shelp" ]

# ---------- SHELP_USE_BREW=1 without brew ----------
S="$T/shim-nobrew-optin"; make_shims "$S" Darwin arm64
XENV="SHELP_USE_BREW=1" run_install nobrew-optin "$S" "$T/h-nobrew-optin" --; rc=$?
check "SHELP_USE_BREW=1 without brew: non-zero exit" [ $rc != 0 ]

# ---------- unsupported ----------
S="$T/shim-intel"; make_shims "$S" Darwin x86_64
run_install intel "$S" "$T/h-intel" --; rc=$?
check "intel mac: refused" [ $rc != 0 ]
check "intel mac: message" has "$OUTF" "Intel Macs are not supported"
S="$T/shim-bsd"; make_shims "$S" FreeBSD amd64
run_install bsd "$S" "$T/h-bsd" --; rc=$?
check "freebsd: refused" [ $rc != 0 ]

# ---------- macOS .pkg: build-pkg.sh --dry-run stages the payload (no pkgbuild on Linux) ----------
OUTF="$T/pkg.out"
mkdir -p "$T/pkgmodels"; cp "$MOD/shelp-g270-v4.gguf" "$T/pkgmodels/"
(cd "$T/pkgmodels" && sha256sum shelp-g270-v4.gguf > SHA256SUMS)
if "$PKG/macos/build-pkg.sh" --binary "$FAKEBIN" --model-dir "$T/pkgmodels" --version 0.1.0 \
     --dry-run --stage-dir "$T/pkgstage" > "$OUTF" 2>&1; then
  ok "build-pkg --dry-run: exit 0"
  for f in usr/local/bin/shelp usr/local/share/shelp/models/shelp-g270-v4.gguf usr/local/share/shelp/uninstall.sh \
           usr/local/share/doc/shelp/LICENSE-MIT usr/local/share/doc/shelp/LICENSE-APACHE usr/local/share/doc/shelp/GEMMA_NOTICE.txt \
           usr/local/share/doc/shelp/GEMMA_TERMS_OF_USE.txt usr/local/share/doc/shelp/GEMMA_PROHIBITED_USE_POLICY.txt; do
    check "build-pkg payload: $f" [ -f "$T/pkgstage/payload/$f" ]
  done
  check "build-pkg: binary executable" [ -x "$T/pkgstage/payload/usr/local/bin/shelp" ]
  check "build-pkg: distribution.xml is XML, arm64, macOS 13" bash -c "python3 -c 'import sys,xml.dom.minidom as m; m.parse(sys.argv[1])' '$T/pkgstage/distribution.xml' && grep -q 'hostArchitectures=\"arm64\"' '$T/pkgstage/distribution.xml' && grep -q 'os-version min=\"13.0\"' '$T/pkgstage/distribution.xml'"
  check "build-pkg: license page has MIT + Gemma notice" bash -c "grep -q 'MIT License' '$T/pkgstage/resources/license.txt' && grep -q 'Gemma Terms of Use' '$T/pkgstage/resources/license.txt'"
else
  bad "build-pkg --dry-run: exit 0 (repo docs/licenses missing?)" "$OUTF"
fi
head -c 10 /dev/urandom >> "$T/pkgmodels/shelp-g270-v4.gguf"
"$PKG/macos/build-pkg.sh" --binary "$FAKEBIN" --model-dir "$T/pkgmodels" --dry-run --stage-dir "$T/pkgstage2" > "$OUTF" 2>&1
check "build-pkg: model not matching SHA256SUMS is refused" [ $? != 0 ]
if ! command -v pkgbuild >/dev/null 2>&1; then
  "$PKG/macos/build-pkg.sh" --binary "$FAKEBIN" --model-dir "$T/pkgmodels" > "$OUTF" 2>&1
  check "build-pkg without pkgbuild: fails clearly" has "$OUTF" "must run on macOS"
fi
OUTF="$T/uninst.out"
sh "$PKG/macos/uninstall.sh" --dry-run > "$OUTF" 2>&1
check "uninstall.sh --dry-run" has "$OUTF" "would run: pkgutil --forget io.github.kanai2003.shelp"
check "sh -n uninstall.sh" sh -n "$PKG/macos/uninstall.sh"

# ---------- update-formula.sh on a copy of the tap ----------
cp -R "$PKG/homebrew-tap" "$T/tap"
OUTF="$T/uf.out"
"$PKG/update-formula.sh" --version 0.2.0 --tarball "$REL/shelp-macos-arm64.tar.gz" \
  --model-sha256 "$(sha "$MOD/shelp-g270-v4.gguf")" --tap-dir "$T/tap" > "$OUTF" 2>&1
check "update-formula: tarball sha" has "$T/tap/Formula/shelp.rb" "sha256 \"$(sha "$REL/shelp-macos-arm64.tar.gz")\""
check "update-formula: model sha" has "$T/tap/Formula/shelp.rb" "    sha256 \"$(sha "$MOD/shelp-g270-v4.gguf")\""
check "update-formula: version + url" bash -c "grep -q 'version \"0.2.0\"' '$T/tap/Formula/shelp.rb' && grep -q 'download/v0.2.0/shelp-macos-arm64.tar.gz' '$T/tap/Formula/shelp.rb'"
check "update-formula: model url untouched" has "$T/tap/Formula/shelp.rb" "huggingface.co/Kanai2003/shelp/resolve/main/shelp-g270-v4/shelp-g270-v4.gguf"
cp "$T/tap/Formula/shelp.rb" "$T/once.rb"
"$PKG/update-formula.sh" --version 0.2.0 --tarball "$REL/shelp-macos-arm64.tar.gz" \
  --model-sha256 "$(sha "$MOD/shelp-g270-v4.gguf")" --tap-dir "$T/tap" > "$OUTF" 2>&1
check "update-formula: idempotent" cmp -s "$T/once.rb" "$T/tap/Formula/shelp.rb"
MODEL_SHA_REPO="$(sed -n '/resource "model-g270-v4"/,/end/s/.*sha256 "\(.*\)"/\1/p' "$PKG/homebrew-tap/Formula/shelp.rb")"
"$PKG/update-formula.sh" --version 0.1.0 --placeholder --model-sha256 "$MODEL_SHA_REPO" --tap-dir "$T/tap" > "$OUTF" 2>&1
check "update-formula: back to the repo formula" cmp -s "$PKG/homebrew-tap/Formula/shelp.rb" "$T/tap/Formula/shelp.rb"

echo
echo "$PASS passed, $FAIL failed"
[ "$FAIL" = 0 ]
