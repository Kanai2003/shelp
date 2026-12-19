# shelp on macOS

Apple Silicon (arm64) only, macOS 13 or newer.

| Way | What you get | Use it when |
|---|---|---|
| **`shelp-macos-arm64.pkg`** (main) | `/usr/local/bin/shelp` + the default g270-v2 model, one double-click | most people |
| Homebrew: `brew tap kanai2003/tap && brew install shelp` | `$(brew --prefix)/bin/shelp` + model | you manage tools with Homebrew |
| `curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh \| sh` | Homebrew if present, else `~/.local` (no sudo) | scripted / no admin rights |

Install only one of them. If you have both, whichever `bin` comes first on your `PATH` wins
(`which -a shelp` shows them).

## Installing the .pkg

1. Download `shelp-macos-arm64.pkg` from https://github.com/Kanai2003/shelp/releases/latest.
2. Double-click it. **v0.1.0 is not signed or notarized yet**, so macOS blocks it the first time
   ("Apple could not verify ..." / "cannot be opened"). Click **Done** (not "Move to Trash").
3. Open **System Settings > Privacy & Security**, scroll to the message about
   `shelp-macos-arm64.pkg` and click **Open Anyway**, then confirm with your password.
   (On macOS 13/14 you can instead right-click the .pkg in Finder, choose **Open**, then **Open**.)
4. Follow the installer (welcome, read me, license: MIT or Apache-2.0 for shelp, plus the Gemma notice for the model).

Command-line alternative (no Gatekeeper prompt):

```sh
sudo installer -pkg shelp-macos-arm64.pkg -target /
```

Then:

```sh
shelp what is my ip address
echo 'eval "$(shelp init zsh)"' >> ~/.zshrc    # optional hook; open a new terminal after
```

The package installs:

```
/usr/local/bin/shelp
/usr/local/share/shelp/models/shelp-g270-v2.gguf
/usr/local/share/shelp/uninstall.sh
/usr/local/share/doc/shelp/  README.md LICENSE-MIT LICENSE-APACHE GEMMA_NOTICE.txt GEMMA_TERMS_OF_USE.txt
                             GEMMA_PROHIBITED_USE_POLICY.txt LLAMA_CPP_LICENSE.txt THIRD_PARTY_LICENSES.md
```

Optional smaller model (s135):

```sh
mkdir -p ~/.local/share/shelp/models
curl -fL -o ~/.local/share/shelp/models/shelp-s135.gguf \
  https://huggingface.co/Kanai2003/shelp/resolve/main/shelp-s135/shelp-s135.gguf
shelp --model s135 what is my ip address
```

## Uninstalling the .pkg

```sh
sudo /usr/local/share/shelp/uninstall.sh
```

It removes the files above and runs `pkgutil --forget io.github.kanai2003.shelp`. Remove the
`eval "$(shelp init zsh)"` line from `~/.zshrc` yourself. (Homebrew: `brew uninstall shelp &&
brew untap kanai2003/tap`.)

## The tarball

`shelp-macos-arm64.tar.gz` (binary + docs, no model) exists for the Homebrew formula and
install.sh. If you download it with a browser, clear the quarantine flag before running it:
`xattr -d com.apple.quarantine bin/shelp`.

## Building (maintainers)

On an Apple Silicon Mac (or a `macos-14` CI runner), after `cargo build --release` in `app/`:

```sh
packaging/stage-models.sh --only g270-v2                 # -> dist/models/shelp-g270-v2.gguf
packaging/macos/build-pkg.sh --binary app/target/release/shelp --model-dir dist/models --out dist
packaging/macos/build-tarball.sh --binary app/target/release/shelp --out dist
```

Outputs `dist/shelp-macos-arm64.pkg` and `dist/shelp-macos-arm64.tar.gz`; each script's last line
is `<sha256>  <path>`. `build-pkg.sh --dry-run` stages the payload tree without `pkgbuild` (works on
Linux). After the release is published, fill in the tap formula with
`packaging/update-formula.sh --version 0.1.0 --from-release --tap-dir <homebrew-tap checkout>`.
