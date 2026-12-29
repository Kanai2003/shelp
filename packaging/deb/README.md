# Debian / Ubuntu packages

Three packages, built with plain `dpkg-deb` (no `debian/` source tree, no root):

| asset (in `dist/`, = release asset name) | package | arch | contents |
|---|---|---|---|
| `shelp_amd64.deb`, `shelp_arm64.deb` | `shelp` | amd64 / arm64 | `/usr/bin/shelp` (stripped), man page, `/usr/share/doc/shelp/{copyright, README, THIRD_PARTY_LICENSES.md.gz, changelog.Debian.gz}` |
| `shelp-model-g270-v4_all.deb` | `shelp-model-g270-v4` | all | `/usr/share/shelp/models/shelp-g270-v4.gguf` (default model, Gemma 3 270M fine-tune, ~290 MB), `/usr/share/doc/shelp-model-g270-v4/{copyright, NOTICE, README, changelog.Debian.gz}` |
| `shelp-model-s135_all.deb` | `shelp-model-s135` | all | `/usr/share/shelp/models/shelp-s135.gguf` (SmolLM2 135M fine-tune, ~145 MB), `/usr/share/doc/shelp-model-s135/{copyright, NOTICE, README, changelog.Debian.gz}` |

`shelp` has `Depends: <libc6/libgcc-s1/libstdc++6 from dpkg-shlibdeps>, shelp-model-g270-v4 | shelp-model-g270-v2 | shelp-model-g270 | shelp-model-s135`
and `Suggests: shelp-model-s135`. The model packages have `Enhances: shelp`.
There are no maintainer scripts: nothing is downloaded at install time and no
system service exists. The daemon is per user (socket in the user's runtime
dir) and exits by itself after its idle timeout, so removing the package never
has to stop anything.

Version is `<app version>-1` (upstream `--version`, Debian `--revision`). Models and the
app are a preview. `shelp-model-g270` (v1 Gemma model) can still be built with
`build-model-deb.sh --model g270`, but releases ship g270-v4 and s135.

## Install / uninstall (end users)

Supported: Ubuntu 22.04 or newer, Debian 12 or newer (amd64, arm64).

```sh
curl -LO https://github.com/Kanai2003/shelp/releases/latest/download/shelp_amd64.deb
curl -LO https://github.com/Kanai2003/shelp/releases/latest/download/shelp-model-g270-v4_all.deb
sudo apt install ./shelp_amd64.deb ./shelp-model-g270-v4_all.deb
```

Both files go in **one** `apt install` command: `shelp` depends on a model
package, and apt cannot resolve a `Depends` from a sibling `.deb` file that is
not part of the same transaction (there is no apt repository yet). Installing
`shelp_amd64.deb` alone fails with an unmet dependency. Use
`shelp-model-s135_all.deb` instead of (or in addition to) g270-v4 for the smaller
model. `packaging/install.sh` does all of this for you.

```sh
sudo apt remove shelp shelp-model-g270-v4   # add shelp-model-s135 if installed
```

## Building

```sh
# 1. models -> dist/models/{shelp-g270-v4.gguf, shelp-s135.gguf, SHA256SUMS}
packaging/stage-models.sh                # local files first, else Hugging Face
packaging/stage-models.sh --download     # CI: release assets only, verified against SHA256SUMS
packaging/stage-models.sh --from-dir DIR # DIR/shelp-g270-v4.gguf, DIR/shelp-s135.gguf

# 2. packages (for a release, build the binary with packaging/linux/build-in-docker.sh
#    -> dist/linux-<arch>/shelp, so it only needs glibc 2.34+)
packaging/deb/build-deb.sh --binary app/target/release/shelp --arch amd64     # -> dist/shelp_amd64.deb
packaging/deb/build-deb.sh --binary target/aarch64-unknown-linux-gnu/release/shelp --arch arm64
packaging/deb/build-model-deb.sh --model g270 --gguf dist/models/shelp-g270-v4.gguf
packaging/deb/build-model-deb.sh --model s135 --gguf dist/models/shelp-s135.gguf

# 3. structural checks (CI); runs lintian too if installed
packaging/deb/test-debs.sh [--dir dist] [--require shelp_amd64.deb,shelp-model-g270-v4_all.deb]

# all of the above for the host arch
packaging/build-all-linux.sh
```

Common options: `--version 0.1.0`, `--revision 1`, `--out dist`.
`build-model-deb.sh --compress xz|gzip|none` (default xz, multi-threaded:
~30 s for g270 on 12 cores, saves ~10%).

Notes:
- `stage-models.sh` looks in `models/v4/` (g270-v4: `shelp-g270-v4-q8_0.gguf`), `models/v2/` (g270-v2),
  `models/shelp-*/` and `dataset/models/shelp-*/`, else downloads from the
  Hugging Face (huggingface.co/Kanai2003/shelp). For g270 (v1) it only ever uses `shelp-g270-fixed.gguf`
  locally; the local `shelp-g270.gguf` has a broken tokenizer. Files are
  hard-linked when possible.
- Library dependencies come from `dpkg-shlibdeps` when the binary is native to
  the build host; for cross builds (arm64 on an amd64 host) they are derived
  with `readelf` (NEEDED entries + highest `GLIBC_x.y` symbol version).
  `SHELP_NO_SHLIBDEPS=1` forces the fallback.
- The libc6 minimum is whatever glibc the binary was linked against. Release
  binaries are built on Ubuntu 22.04 (glibc 2.35): `ubuntu-22.04` /
  `ubuntu-22.04-arm` runners in CI, `packaging/linux/build-in-docker.sh`
  locally. That gives `libc6 (>= 2.34)`, so the packages install on
  Ubuntu 22.04+ and Debian 12+. The release workflow fails if the binary
  needs a `GLIBC_` symbol newer than 2.35. A build on a newer host (e.g.
  glibc 2.39) would require Ubuntu 24.04 / Debian 13.
- Strip uses `aarch64-linux-gnu-strip` (package `binutils-aarch64-linux-gnu`)
  for arm64; without it the arm64 binary ships unstripped with a warning.
- `app/THIRD_PARTY_LICENSES.md` (Rust crate licenses) is shipped when present
  (gzipped if over 4 kB, per Debian policy); a release build must have it.

## Licenses

shelp itself is MIT OR Apache-2.0: the copyright files embed the root `LICENSE-MIT` and
reference `/usr/share/common-licenses/Apache-2.0`. Shared third-party texts live in
`packaging/licenses/` (also used by Homebrew and the macOS package):
`LLAMA_CPP_LICENSE.txt` (MIT, The ggml authors),
`GEMMA_NOTICE.txt`, `GEMMA_TERMS_OF_USE.txt`, `GEMMA_PROHIBITED_USE_POLICY.txt`,
`SMOLLM2_LICENSE.txt` (Apache-2.0 + modification notice).

The g270-v4 (and g270) package meets the Gemma Terms of Use redistribution conditions
(section 3.1): the `NOTICE` file carries the required "Gemma is provided under
and subject to the Gemma Terms of Use..." line and the modification notice;
`copyright` contains the full Gemma Terms of Use and the Prohibited Use Policy
(use restrictions). Refresh the two texts from ai.google.dev/gemma/terms and
ai.google.dev/gemma/prohibited_use_policy when Google updates them.

## Future: an apt repository

Goal: `sudo apt install shelp` with automatic updates.

- **Launchpad PPA**: not a good fit. PPAs only accept source packages built on
  Launchpad's builders (no network during build), so the Rust + vendored
  llama.cpp build needs every crate vendored, and the 145-290 MB model blobs
  would have to be uploaded as source. Impractical.
- **Recommended: a signed apt repo on GitHub Pages** (`kanai2003.github.io/apt`)
  or a hosted service (Cloudsmith, packagecloud; both have free OSS tiers and
  handle large files better than Pages, which has a 100 MB per-file limit, so
  the model .debs would have to stay on GitHub Releases or a hosted service).

Steps with reprepro:

1. Create a dedicated signing key (no personal identity):
   `gpg --quick-gen-key "shelp apt repository <Kanai2003@users.noreply.github.com>" rsa4096 sign 3y`
   and export the public key: `gpg --export KEYID > shelp-archive-keyring.gpg`.
   Keep the private key only as a CI secret.
2. `conf/distributions`:
   ```
   Codename: stable
   Suite: stable
   Components: main
   Architectures: amd64 arm64
   SignWith: KEYID
   ```
3. Per release: `reprepro -b repo includedeb stable dist/*.deb`, publish `repo/`
   (`dists/`, `pool/`) plus `shelp-archive-keyring.gpg`.
4. Users:
   ```sh
   sudo install -d -m 0755 /etc/apt/keyrings
   curl -fsSL https://kanai2003.github.io/apt/shelp-archive-keyring.gpg \
     | sudo tee /etc/apt/keyrings/shelp-archive-keyring.gpg >/dev/null
   echo "deb [signed-by=/etc/apt/keyrings/shelp-archive-keyring.gpg] https://kanai2003.github.io/apt stable main" \
     | sudo tee /etc/apt/sources.list.d/shelp.list
   sudo apt update && sudo apt install shelp     # pulls shelp-model-g270-v4 automatically
   ```

aptly works the same way (`aptly repo add`, `aptly publish`).
