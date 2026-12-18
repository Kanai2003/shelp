#!/usr/bin/env bash
# Build the shelp Linux binary inside Ubuntu 22.04 (glibc 2.35), so the .deb
# installs on Ubuntu 22.04+ and Debian 12+ instead of only on the build host's
# newer glibc. Same base as the release CI (ubuntu-22.04 runner).
#
#   packaging/linux/build-in-docker.sh [--arch amd64|arm64]
#   -> dist/linux-<arch>/shelp
#
# arm64 needs docker with binfmt/qemu (docker run --privileged --rm tonistiigi/binfmt --install arm64);
# it is slow under emulation, CI uses a native arm64 runner instead.
set -euo pipefail
ARCH=amd64
while [ $# -gt 0 ]; do
  case "$1" in
    --arch) ARCH="$2"; shift 2 ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 1 ;;
  esac
done
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
IMAGE="shelp-build:ubuntu22.04-$ARCH"
OUT="$REPO/dist/linux-$ARCH"
mkdir -p "$OUT"

docker build --platform "linux/$ARCH" -t "$IMAGE" - <<'DOCKERFILE'
FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential cmake clang libclang-dev curl ca-certificates git pkg-config \
 && rm -rf /var/lib/apt/lists/*
ENV RUSTUP_HOME=/usr/local/rustup CARGO_HOME=/usr/local/cargo PATH=/usr/local/cargo/bin:$PATH
RUN curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain stable
DOCKERFILE

# Cargo registry and target dir are cached in named volumes between runs.
docker run --rm --platform "linux/$ARCH" \
  -u "$(id -u):$(id -g)" -e HOME=/tmp/home \
  -e CARGO_HOME=/cache/cargo -e CARGO_TARGET_DIR=/cache/target \
  -v shelp-cargo-cache:/cache/cargo -v "shelp-target-$ARCH:/cache/target" \
  -v "$REPO/app:/src:ro" -v "$OUT:/out" -w /src "$IMAGE" \
  bash -c 'mkdir -p /tmp/home && cargo build --release --locked && cp /cache/target/release/shelp /out/shelp'

echo "built $OUT/shelp"
echo "highest glibc symbol: $(objdump -T "$OUT/shelp" | grep -o 'GLIBC_[0-9.]*' | sort -Vu | tail -1)"
