# Installing shelp

shelp v0.3.0 is a **preview**. It runs on:

- **Linux:** Ubuntu 22.04 or newer, Debian 12 or newer, and Arch, Fedora, openSUSE and others with
  glibc 2.35 or newer, amd64 or arm64.
- **macOS:** 13 or newer, Apple Silicon (arm64). Intel Macs are not supported yet.

## Quick install (recommended)

One command for every supported system:

```sh
curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh
```

The script looks at your system (`uname`) and picks the right files from the
[latest release](https://github.com/Kanai2003/shelp/releases/latest). It checks every download
against `SHA256SUMS` before installing anything.

| Your system | What the script does |
|---|---|
| **Debian / Ubuntu**, amd64 or arm64 | Downloads `shelp_<arch>.deb` and the model package, then asks before running `sudo apt install` with both (so `apt remove` uninstalls them later). |
| **Arch, Fedora, openSUSE and other Linux** with glibc 2.35 or newer, amd64 or arm64 | Unpacks the same packages into `~/.local` (no sudo). Needs `tar` and `xz`. |
| **macOS 13+ on Apple Silicon** | Installs the binary and the default model into `~/.local` (no sudo, no Gatekeeper prompt). |
| Intel Mac, Windows, Alpine (musl), 32-bit | No ready-made build yet: the script stops with a message and changes nothing. On Alpine you can [build it from source](#building-from-source). |

It needs `curl` (or `wget`) and `sha256sum` (or `shasum`), which these systems already have.
Run the same command to upgrade: a model that is already installed and up to date is not
downloaded again. If a model download breaks off, run the command again to continue it; the
unfinished file waits in `~/.cache/shelp-install` and is removed once the install succeeds.
When it installs into `~/.local`, it tells you if `~/.local/bin` is not on your `PATH`.

Options go after `sh -s --`:

```sh
curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh -s -- --model s135      # smaller, faster model
curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh -s -- --with-s135       # default model plus s135
curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh -s -- --dry-run         # show what it would do, change nothing
```

`-y` skips the question before `sudo apt install` (for scripts); `--version 0.2.0` installs a
specific release. To read the script before running it:

```sh
curl -fsSLO https://github.com/Kanai2003/shelp/releases/latest/download/install.sh
less install.sh && sh install.sh
```

Then set up the [shell hook](#shell-hook-recommended) and try `shelp what is my ip address`.

## Shell hook (recommended)

Add one line to your shell's startup file, then open a new terminal:

```sh
# ~/.bashrc
eval "$(shelp init bash)"

# ~/.zshrc
eval "$(shelp init zsh)"
```

The hook wraps `shelp` in a shell function. The answer card is still shown, command included,
and the suggested command is also **put on your next prompt line without being run**. Press Enter to run
it, edit it first, or clear the line (Ctrl-U / Ctrl-C) to drop it. Without the hook, shelp
just prints the card. With the hook, **Alt-s** turns the request you have typed on the
prompt line into a command in place.

## Manual install

If you prefer to download the packages yourself, everything is on the
[latest release](https://github.com/Kanai2003/shelp/releases/latest) page (no binaries or models
are kept in git):

| File | What it is |
|---|---|
| `shelp_amd64.deb` | shelp for Debian/Ubuntu on x86-64 |
| `shelp_arm64.deb` | shelp for Debian/Ubuntu on ARM64 |
| `shelp-model-g270-v4_all.deb` | the default model, shelp:g270-v4 (~260 MB download); needed by either `shelp_*.deb` |
| `shelp-model-s135_all.deb` | optional smaller, faster model (~145 MB) |
| `shelp-macos-arm64.pkg` | macOS installer: shelp plus the default model |
| `shelp-macos-arm64.tar.gz` | macOS binary without a model (used by `install.sh`) |
| `install.sh` | the quick-install script above |
| `SHA256SUMS` | checksums: `sha256sum -c SHA256SUMS --ignore-missing` (macOS: `shasum -a 256 -c SHA256SUMS --ignore-missing`) |

### Debian / Ubuntu (.deb)

Download `shelp_amd64.deb` (or `shelp_arm64.deb`) and `shelp-model-g270-v4_all.deb`, then install
both with one command:

```sh
sudo apt install ./shelp_amd64.deb ./shelp-model-g270-v4_all.deb
```

Both files go in the same command because `shelp` depends on a model package, and apt can only
resolve that dependency from a local file that is part of the same install.

Then try `shelp what is my ip address`. The manual is `man shelp`.

### macOS (.pkg, Apple Silicon)

Download `shelp-macos-arm64.pkg` and double-click it. The `.pkg` is **not signed or notarized**
yet (as of 0.2.0), so the first time macOS blocks it:

1. In the "could not verify" dialog, click **Done** (not "Move to Trash").
2. Open **System Settings > Privacy & Security**, scroll down to the message about
   `shelp-macos-arm64.pkg` and click **Open Anyway**, then confirm with your password.
3. Follow the installer. It puts `shelp` in `/usr/local/bin` and the default model in
   `/usr/local/share/shelp/models`.

Or install it from a terminal, which skips the Gatekeeper prompt:

```sh
sudo installer -pkg shelp-macos-arm64.pkg -target /
```

More details, including uninstalling: [packaging/macos/README.md](../packaging/macos/README.md).

### Homebrew

Not available yet: the `kanai2003/tap` tap is not published, so `brew tap kanai2003/tap`
fails. Use the quick install or the `.pkg` for now.

## Install with a specific model

Every install path gives you **`shelp:g270-v4`** (latest, default) unless you pick another
model. The choices are `g270-v4`, `s135` (about half the size, twice as fast), and the older `g270-v2` and
`g270` (v1).
Model files are on Hugging Face, [huggingface.co/Kanai2003/shelp](https://huggingface.co/Kanai2003/shelp),
one folder per model with its license files.

- **Quick install:** pass `--model` (`--with-s135` adds s135 next to the main model):
  ```sh
  curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh -s -- --model s135
  curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh -s -- --model g270
  ```
  `g270-v2` and `g270` have no package; the script puts the file in `~/.local/share/shelp/models` next to
  g270-v4.
- **Upgrading from 0.2:** the new default model is installed next to the old one. To free 290 MB:
  `sudo apt remove shelp-model-g270-v2`, or delete `~/.local/share/shelp/models/shelp-g270-v2.gguf`.
  If `model = "g270-v2"` is in your config, shelp keeps using that model until you remove the line.
- **Debian/Ubuntu packages:** install the model package you want together with shelp (any one
  of them satisfies shelp's dependency; you can add more later):
  ```sh
  sudo apt install ./shelp_amd64.deb ./shelp-model-s135_all.deb                   # s135 only
  sudo apt install ./shelp_amd64.deb ./shelp-model-g270-v4_all.deb ./shelp-model-s135_all.deb  # both
  ```
- **macOS `.pkg`:** brings g270-v4. Add another model with `models/download.sh`
  or one `curl` (below).
- **Any system, by hand:** put the file in `~/.local/share/shelp/models/` (one of the folders
  shelp searches):
  ```sh
  mkdir -p ~/.local/share/shelp/models
  curl -fL -o ~/.local/share/shelp/models/shelp-s135.gguf \
    https://huggingface.co/Kanai2003/shelp/resolve/main/shelp-s135/shelp-s135.gguf
  # or, from a checkout of this repository (checks SHA256SUMS):
  models/download.sh s135        # also: g270-v4 (default), g270-v2, g270, all
  ```

**Choosing the model shelp uses** (highest priority first): `shelp --model s135 ...` for one
request, `export SHELP_MODEL=s135`, or `model = "s135"` in `~/.config/shelp/config.toml`.
With none of these, shelp uses g270-v4, or whichever model is installed if g270-v4 is not.
`shelp models` lists what is installed.

## Uninstall

```sh
shelp stop
# Debian / Ubuntu
sudo apt remove shelp shelp-model-g270-v4 shelp-model-s135
rm -f ~/.local/share/shelp/models/shelp-*.gguf   # models you copied in by hand
# macOS, installed from the .pkg
sudo /usr/local/share/shelp/uninstall.sh
# installed into ~/.local by install.sh (macOS, or Linux without apt)
rm -rf ~/.local/bin/shelp ~/.local/share/doc/shelp* ~/.local/share/shelp
```

Then remove the `eval "$(shelp init …)"` line from your shell startup file, and optionally
`~/.config/shelp/`.

## Building from source

Needs a Rust toolchain (1.85+, edition 2024), CMake and Clang/libclang (llama.cpp is built
from source):

```sh
# Debian/Ubuntu: sudo apt install cmake clang libclang-dev
# Alpine:        doas apk add rust cargo cmake clang-dev g++ make
# macOS:         xcode-select --install && brew install cmake
cd app
cargo build --release
./target/release/shelp --version
```

Don't build with `-C target-cpu=native` if you plan to copy the binary to another machine.
A Linux binary needs the glibc it was linked against or newer, so build release binaries on
Ubuntu 22.04: the release workflow uses `ubuntu-22.04` runners, and locally
`packaging/linux/build-in-docker.sh [--arch amd64|arm64]` builds inside an Ubuntu 22.04 container
(output `dist/linux-<arch>/shelp`). Packaging: [packaging/deb/README.md](../packaging/deb/README.md),
[packaging/macos/README.md](../packaging/macos/README.md).
Get a model with `packaging/stage-models.sh` (downloads into `dist/models/`), then
`SHELP_MODEL_DIR=dist/models app/target/release/shelp what is my ip address`.
Run the tests with `cd app && cargo test`. See [CONTRIBUTING.md](../CONTRIBUTING.md) for the
full check list and the dataset/training pipeline.
