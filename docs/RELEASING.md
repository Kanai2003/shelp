# Releasing shelp

For maintainers. Two parts: publish model files on Hugging Face when a model changes, and
run the Release workflow by hand for an app release.

1. **Models (once per model version).** The GGUF files live on Hugging Face,
   [huggingface.co/Kanai2003/shelp](https://huggingface.co/Kanai2003/shelp), which CI, `install.sh` and `models/download.sh`
   download from (`<repo>/resolve/main/shelp-<key>/shelp-<key>.gguf`, checked against
   `SHA256SUMS`). The model card is [models/huggingface/README.md](../models/huggingface/README.md).
   ```sh
   packaging/stage-models.sh && packaging/stage-models.sh --only g270   # -> dist/models/
   packaging/stage-hf.sh            # -> dist/hf/: card, SHA256SUMS, one folder per model + licenses
   hf auth login                    # once; paste a write token from huggingface.co/settings/tokens
   hf upload Kanai2003/shelp dist/hf . --repo-type model
   ```
   Model files never go in git.
2. **App release (started by hand).** Pushing to `main` or pushing a tag never releases:
   [CI](../.github/workflows/ci.yml) only tests. To release, bump `version` in `app/Cargo.toml`,
   run `app/scripts/third-party-licenses.sh`, add the CHANGELOG section, merge to `main`, then
   open **Actions > Release > Run workflow** (keep "Use workflow from: main") and fill in:

   | Option | What it does |
   |---|---|
   | `version` | Required, without the `v` (`0.2.0`, `0.3.0-rc.1`). Must equal `app/Cargo.toml` at `ref`. The tag is `v<version>`. |
   | `ref` | Branch, tag or commit to build (default `main`). |
   | `release_name` | Release title. Empty: `shelp <version> (preview)` for 0.x, else `shelp <version>`. |
   | `notes` | Extra text at the top of the release notes. Install steps and GitHub's change list are always added. |
   | `draft` | Save as a draft. Nobody sees it, and the tag is created, when you press **Publish** on the release page. |
   | `prerelease` | Mark as a pre-release. A pre-release is never "latest", so `install.sh` and `.../releases/latest/download/...` skip it. |
   | `make_latest` | Mark as the latest release (default on). Turn off to publish an older or side version. |
   | `linux_arm64` | `auto` (default) builds `shelp_arm64.deb` only when the repository is public (GitHub's arm64 runners are free only for public repositories); `yes` or `no` to force. |
   | `update_homebrew` | Update the Homebrew tap after publishing (off by default; see step 3). |

   Or from a terminal: `gh workflow run release.yml -f version=0.2.0 -f release_name="shelp 0.2.0 (preview)"`.

   [`release.yml`](../.github/workflows/release.yml) first checks the inputs: the version format,
   that it matches `app/Cargo.toml`, and that the tag `v<version>` does not already exist on a
   different commit (to rebuild a release, use that tag as `ref`). It then builds Linux on
   `ubuntu-22.04` runners (failing if the binary needs a glibc symbol newer than 2.35) and
   macOS arm64 on `macos-15`, runs the unit tests, builds the `.deb` files, the macOS `.pkg`
   (g270-v4 bundled, unsigned) and the tarball, installs them on clean runners and asks a real
   question. Only when all of that passes does it create the tag on the built commit and
   publish `shelp_amd64.deb`, `shelp_arm64.deb` (when built), `shelp-model-g270-v4_all.deb`,
   `shelp-model-s135_all.deb`, `shelp-macos-arm64.pkg`, `shelp-macos-arm64.tar.gz`,
   `install.sh` and `SHA256SUMS` (bare file names, plus the `.gguf` inside each model package, so
   that `install.sh` can skip a model that has not changed). Running it again for a release that
   already exists replaces its files and updates the title and options.
   After publishing, run **Actions > Other Linux** ([`other-linux.yml`](../.github/workflows/other-linux.yml)): it
   installs the release on Arch, Fedora and openSUSE and asks a question on each.
3. **Homebrew tap (not set up yet).** The `Kanai2003/homebrew-tap` repository does not exist
   yet, so leave `update_homebrew` off. Once the tap exists: with `update_homebrew` on and the
   `HOMEBREW_TAP_TOKEN` secret (a token with push access to `Kanai2003/homebrew-tap`) set, the
   release workflow updates the formula after publishing (not for drafts or pre-releases).
   Otherwise, run
   `packaging/update-formula.sh --version 0.2.0 --from-release --tap-dir ../homebrew-tap`
   and push the tap by hand.
