# shelp Homebrew tap

Homebrew formula for [shelp](https://github.com/Kanai2003/shelp): type what you want in plain
English, get one shell command back, with a safety label and a short explanation. A tiny
fine-tuned model runs locally; nothing leaves your machine.

**Apple Silicon (arm64) macOS only for now.** Homebrew is one option; the main macOS download is
the installer package `shelp-macos-arm64.pkg` on the
[release page](https://github.com/Kanai2003/shelp/releases). On Debian/Ubuntu use the `.deb`
packages from the same page or the install script below. Install shelp one way only.

## Install

```sh
brew tap kanai2003/tap
brew install shelp
```

This installs the `shelp` binary and the default model `shelp-g270-v2.gguf`
(into `$(brew --prefix)/share/shelp/models`).

Or, with the universal install script (uses Homebrew when it is there):

```sh
curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh
```

## Use

```sh
shelp what is my ip address
shelp kill the process on port 3000
shelp models          # which models are installed, and where
shelp status          # is the background model server running
shelp stop            # stop it now (it also stops by itself when idle)
```

shelp prints the command, a safety label (`safe` / `confirm`) and an explanation. It never runs
the command for you.

### Shell hook (recommended)

With the hook, the suggested command is put on your next prompt line, so you can read it, edit
it, and press Enter yourself:

```sh
echo 'eval "$(shelp init zsh)"' >> ~/.zshrc     # zsh (macOS default)
echo 'eval "$(shelp init bash)"' >> ~/.bashrc   # bash
```

Open a new terminal afterwards.

### Optional smaller model (s135)

```sh
mkdir -p ~/.local/share/shelp/models
curl -fL -o ~/.local/share/shelp/models/shelp-s135.gguf \
  https://github.com/Kanai2003/shelp/releases/download/models-v2/shelp-s135.gguf
shelp --model s135 what is my ip address
```

## Upgrade / uninstall

```sh
brew update && brew upgrade shelp
brew uninstall shelp && brew untap kanai2003/tap
```

Files you added yourself (`~/.local/share/shelp`, `~/.config/shelp`) are not removed by Homebrew;
delete them by hand if you want, and remove the `eval "$(shelp init ...)"` line from your shell rc.

## Downloading the tarball by hand

The release tarball `shelp-macos-arm64.tar.gz` holds an unsigned binary. Homebrew installs it
without trouble, but if you download it with a web browser, macOS quarantines it and Gatekeeper
refuses to start it. Clear the flag after extracting:

```sh
xattr -d com.apple.quarantine bin/shelp
```

(`curl` downloads, such as the install script's, are not quarantined.)

## Status

shelp 0.1.0 and its v1 models are a preview. Always read a command before you run it.

## Licenses

- shelp: MIT OR Apache-2.0, at your option. This tap: MIT (see [LICENSE](LICENSE)).
- shelp links [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT); its license ships in
  `$(brew --prefix)/share/doc/shelp/`.
- The default model `shelp-g270-v2` is a fine-tune of Gemma 3 270M. Gemma is provided under and
  subject to the Gemma Terms of Use found at
  [ai.google.dev/gemma/terms](https://ai.google.dev/gemma/terms); use must also follow the
  [Gemma Prohibited Use Policy](https://ai.google.dev/gemma/prohibited_use_policy).
- The optional model `shelp-s135` is a fine-tune of SmolLM2-135M-Instruct (Apache-2.0).
