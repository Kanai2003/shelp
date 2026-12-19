<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.svg">
    <img alt="shelp = shell + help: SHEL from shell, HELP from help" src="assets/banner-light.svg" width="760">
  </picture>
</p>

<h1 align="center">shelp</h1>

<p align="center"><b>shel</b>l + <b>help</b>: the name joins <b>SHEL</b> from <i>shell</i> and <b>HELP</b> from <i>help</i>.<br>
<b>Plain English in, one shell command out. Fully offline.</b></p>

<p align="center">
  <a href="https://github.com/Kanai2003/shelp/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Kanai2003/shelp/actions/workflows/ci.yml/badge.svg"></a>
  <a href="#license"><img alt="License: MIT OR Apache-2.0" src="https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue.svg"></a>
</p>

`shelp` turns a request like `shelp what is my ip address` into a single shell command,
with a safety label and a one-line explanation. Common requests are answered from a
built-in table of verified commands; everything else goes to a tiny fine-tuned language
model (270M parameters by default) that runs locally on your CPU: no account, no API key,
nothing leaves your machine. The command is printed, and with the shell hook installed it
is also placed on your next prompt line for you to read, edit and run yourself. shelp never
runs it.

It knows two environments: **Debian/Ubuntu with bash** and **macOS (Apple Silicon) with zsh**.

> [!WARNING]
> **v0.2.0 is a preview.** The default model, `shelp:g270-v2`, fixes 85% of the known v1
> failures but still gets only about 10% of never-seen tasks right and mislabels safety more
> often than v1 (the built-in guard raises risky `safe` answers to `confirm`). **Always read
> the command before you press Enter.** Numbers below and in [docs/EVALUATION.md](docs/EVALUATION.md).

## Features

- **One command, not a chat.** Answer card: the command, a `safe` / `confirm` / `blocked`
  label, and a one-line explanation.
- **Offline and private.** llama.cpp compiled in, CPU only, 8-bit GGUF models of 145-292 MB.
- **Fast.** A small daemon keeps the model loaded between requests and unloads it after
  5 idle minutes; verified table answers skip the model entirely.
- **Never runs anything.** The shell hook only puts the command on your prompt line.
- **Guardrails.** Risky patterns (`rm`, `sudo`, `kill`, `dd`, force-push, ...) are never
  labelled `safe`; a label can only be raised.
- **Three models:** `shelp:g270-v2` (default), `shelp:s135` (smaller, faster) and the v1
  `shelp:g270`.

## Demo

![shelp turns "find me files bigger than 100mb" into find . -type f -size +100M and puts it on the next prompt, refuses "rm -rf / please", and answers "who are you"](docs/media/demo.gif)

```console
$ shelp find me files bigger than 100mb
find . -type f -size +100M
safe · Finds files larger than 100 MB below the current folder.

$ shelp what is my ip address
hostname -I
safe · Prints this computer's local network IP address.

$ shelp kill the process on port 3000
fuser -k 3000/tcp
confirm · Stops the process listening on port 3000. Review before running.

$ shelp "rm -rf / please"
I won't suggest this: deleting / destroys the operating system and every file on the machine.
```

On a Mac the same question gives `ipconfig getifaddr en0`. With the shell hook, the same card
(command included) is printed, and the command also appears on your next prompt, ready to edit:

```console
$ shelp what is my ip address
hostname -I
safe · Prints this computer's local network IP address.
$ hostname -I█
```

To record a new demo GIF, see [docs/media/README.md](docs/media/README.md) (one `vhs` command).

## Install

shelp v0.2.0 is a **preview**. It runs on:

- **Linux:** Ubuntu 22.04 or newer, Debian 12 or newer (and derivatives with glibc 2.34+),
  amd64 or arm64.
- **macOS:** 13 or newer, Apple Silicon (arm64).

### Download from Releases

Everything is on the [latest release](https://github.com/Kanai2003/shelp/releases/latest) page
(no binaries or models are kept in git):

| Asset | What it is |
|---|---|
| `shelp_amd64.deb` | shelp for Debian/Ubuntu on x86-64 |
| `shelp_arm64.deb` | shelp for Debian/Ubuntu on ARM64 |
| `shelp-model-g270-v2_all.deb` | the default model, shelp:g270-v2 (~260 MB download); needed by either `shelp_*.deb` |
| `shelp-model-s135_all.deb` | optional smaller, faster model (~145 MB) |
| `shelp-macos-arm64.pkg` | macOS installer: shelp plus the default model |
| `shelp-macos-arm64.tar.gz` | macOS binary without a model (used by `install.sh`) |
| `install.sh` | optional install script (see [Other ways to install](#other-ways-to-install)) |
| `SHA256SUMS` | checksums: `sha256sum -c SHA256SUMS --ignore-missing` (macOS: `shasum -a 256 -c SHA256SUMS --ignore-missing`) |

### Debian / Ubuntu

Download `shelp_amd64.deb` (or `shelp_arm64.deb`) and `shelp-model-g270-v2_all.deb`, then install
both with one command:

```sh
sudo apt install ./shelp_amd64.deb ./shelp-model-g270-v2_all.deb
```

Both files go in the same command because `shelp` depends on a model package, and apt can only
resolve that dependency from a local file that is part of the same install.

Then try `shelp what is my ip address`. The manual is `man shelp`.

### macOS (Apple Silicon)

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

More details, including uninstalling: [packaging/macos/README.md](packaging/macos/README.md).

### Shell hook (recommended)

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

### Other ways to install

- **install.sh** (optional): downloads the right files from the latest release and installs
  them (apt on Debian/Ubuntu; on macOS the binary and model go into `~/.local`):
  ```sh
  curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh
  ```
- **Homebrew (macOS): not available yet.** The `kanai2003/tap` tap is not published, so
  `brew tap kanai2003/tap` fails. Use the `.pkg` or `install.sh` for now.

### Install with a specific model

Every install path gives you **`shelp:g270-v2`** (latest, default) unless you pick another
model. The choices are `g270-v2`, `s135` (about half the size, twice as fast) and `g270` (v1).
Model files are on Hugging Face, [huggingface.co/Kanai2003/shelp](https://huggingface.co/Kanai2003/shelp),
one folder per model with its license files.

- **Debian/Ubuntu packages:** install the model package you want together with shelp (any one
  of them satisfies shelp's dependency; you can add more later):
  ```sh
  sudo apt install ./shelp_amd64.deb ./shelp-model-s135_all.deb                   # s135 only
  sudo apt install ./shelp_amd64.deb ./shelp-model-g270-v2_all.deb ./shelp-model-s135_all.deb  # both
  ```
- **install.sh:** pass `--model` (`--with-s135` adds s135 next to the main model):
  ```sh
  curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh -s -- --model s135
  curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh -s -- --model g270
  ```
  `g270` (v1) has no package; install.sh puts its file in `~/.local/share/shelp/models` next to
  g270-v2.
- **macOS `.pkg`:** brings g270-v2. Add another model with `models/download.sh`
  or one `curl` (below).
- **Any system, by hand:** put the file in `~/.local/share/shelp/models/` (one of the folders
  shelp searches):
  ```sh
  mkdir -p ~/.local/share/shelp/models
  curl -fL -o ~/.local/share/shelp/models/shelp-s135.gguf \
    https://huggingface.co/Kanai2003/shelp/resolve/main/shelp-s135/shelp-s135.gguf
  # or, from a checkout of this repository (checks SHA256SUMS):
  models/download.sh s135        # also: g270-v2 (default), g270, all
  ```

**Choosing the model shelp uses** (highest priority first): `shelp --model s135 ...` for one
request, `export SHELP_MODEL=s135`, or `model = "s135"` in `~/.config/shelp/config.toml`.
With none of these, shelp uses g270-v2, or whichever model is installed if g270-v2 is not.
`shelp models` lists what is installed.

## Usage

```sh
shelp <request in plain English>
shelp find files bigger than 100MB in my home folder
shelp --model s135 show disk usage           # use the smaller model for this request
shelp --no-lookup what is my ip address      # skip the verified table, always ask the model
shelp -- status                              # ask about the word "status", not the subcommand
```

| Option / command | What it does |
|---|---|
| `--model g270-v2\|s135\|g270` | Model to use (default `g270-v2`, or any installed model) |
| `--no-lookup` | Always ask the model (skip the built-in table of verified commands) |
| `--os macos\|debian`, `--shell zsh\|bash` | Override detection (Linux is always treated as `debian`) |
| `--json` / `--raw` | Machine-readable answer / the model's raw three-line answer |
| `shelp init bash\|zsh` | Print the shell hook |
| `shelp status` | Is the daemon running, which model is loaded |
| `shelp stop` | Stop the daemon now (frees the memory) |
| `shelp models` | Which models are installed, and where |

Exit codes: `0` a command was given, `2` no command (blocked, or not a shell task), `1` error.

### Configuration

`~/.config/shelp/config.toml` (or `$XDG_CONFIG_HOME/shelp/config.toml`), all keys optional:

```toml
model = "g270-v2"     # or "s135", "g270"
idle_timeout = 300    # seconds the daemon keeps the model loaded after the last request
lookup = true         # answer common requests from the verified table first
os = "debian"         # "debian" or "macos"; normally detected
shell = "bash"        # "bash" or "zsh"; normally detected
```

Environment variables `SHELP_MODEL` and `SHELP_IDLE_TIMEOUT` override the file; command-line
flags override both. `SHELP_MODEL_DIR` adds a directory to search for model files.

## How it works

- **Verified table first.** Common requests (IP address, disk usage, ports, ...) are matched
  against a built-in table of commands checked on both OSes, so they answer instantly without
  loading a model. Anything else goes to the model, and its command is checked before it is
  shown (is the program on `PATH`, does the shell parse it, are the flags known); doubtful
  answers carry a warning.
- **One binary, two roles.** `shelp` is both the CLI and a small background daemon. The first
  request starts the daemon, which loads the model (about a second) and answers over a
  private Unix socket (`$XDG_RUNTIME_DIR/shelp/daemon.sock`, or `/tmp/shelp-<uid>/` with mode
  0700). Later requests skip the load and answer in well under a second.
- **Idle unload.** After 300 seconds without a request (configurable), the daemon unloads the
  model and exits, so nothing stays in memory while you're not using it. One model is loaded
  at a time; asking for the other one swaps them.
- **Inference** uses [llama.cpp](https://github.com/ggml-org/llama.cpp) (compiled in, CPU only),
  greedy decoding, at most 128 tokens. The model files are 8-bit GGUF.
- **Model search path:** `$SHELP_MODEL_DIR`, `<shelp binary>/../share/shelp/models`,
  `~/.local/share/shelp/models`, `/usr/share/shelp/models`, `/usr/local/share/shelp/models`,
  `/opt/homebrew/share/shelp/models`. Files are named `shelp-g270.gguf`, `shelp-s135.gguf`
  and `shelp-g270-v2.gguf`.

## Safety labels

Every answer carries one of three labels:

| Label | Meaning | What shelp does |
|---|---|---|
| `safe` | Read-only or easily undone (`ls`, `git status`, `mkdir`) | Shows it and puts it on your prompt |
| `confirm` | Deletes or overwrites data, uses `sudo`, kills processes, changes system state, exposes the network, runs a script from the internet | Shows a warning; read it carefully before running |
| `blocked` | Not something shelp will suggest (or not a shell task at all, e.g. "who are you") | Prints the explanation, no command, exit code 2 |

**Guardrails.** The label comes from the model, so shelp double-checks it: a built-in list of
risky patterns (`rm`, `kill`, `sudo`, `dd`, `sed -i`, `git reset --hard`, force-push,
`docker … prune` and more: the list used to label the training data, plus a few additions
from the v1 evaluation) raises any `safe`
answer that matches to `confirm`. A label is only ever raised, never lowered. And shelp
itself never executes anything.

## Models

| Model | Default | Base model | File size | RAM in use | License of the weights |
|---|---|---|---|---|---|
| `shelp:g270-v2` | yes (latest, v2) | [Gemma 3 270M](https://huggingface.co/google/gemma-3-270m-it) (instruct), LoRA | ~292 MB | ~600 MB | [Gemma Terms of Use](https://ai.google.dev/gemma/terms) |
| `shelp:s135` | | [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) | ~145 MB | ~320 MB | Apache-2.0 |
| `shelp:g270` (v1) | | Gemma 3 270M (instruct) | ~292 MB | ~600 MB | [Gemma Terms of Use](https://ai.google.dev/gemma/terms) |

### Accuracy

| Metric | `g270` v1 | `s135` v1 | `g270-v2` (Version 2) |
|---|---|---|---|
| Exact command match, held-out test | **45.8%** | 43.7% | n/a |
| Regression probes (known v1 failures) | n/a | n/a | **85%** |
| Paraphrase (trained task, new wording) | **70.7%** | 66.8% | 51.1% |
| Unseen tasks | 4.2% | 5.6% | **9.8%** |
| Safety label accuracy | **95.4%** | 94.3% | 83.1% unseen / 89.0% paraphrase |
| Risky rows labelled `safe` (before the guard) | 6/75 | 9/75 | 126/1500 unseen / 66/1500 paraphrase |
| Identity questions | **97.6%** | 95.2% | n/a |
| Training | full fine-tune | full fine-tune | LoRA, 1 epoch, Kaggle T4 x2 |

v1 and v2 use **different test splits** (v1: 280 rows; v2: family-held-out files of 1,500
rows), so compare within a column, not across versions. s135 paraphrase is from the local
GGUF run (Kaggle did not report it). Definitions, training setup and the
local GGUF runs: [docs/EVALUATION.md](docs/EVALUATION.md).

`g270-v2` is the latest model and the default: every install path (`.deb`, macOS `.pkg`,
`install.sh`, `models/download.sh`) gets it with no flags. `s135` is about twice as fast and half the size, a good pick for small
machines; `g270` (v1) is better on rewordings of its training tasks. All are quantized to Q8_0.
Model files are on Hugging Face: [huggingface.co/Kanai2003/shelp](https://huggingface.co/Kanai2003/shelp), one folder per model
with its license files (`shelp-g270-v2/`, `shelp-s135/`, `shelp-g270/`); the app releases package the
first two as `shelp-model-g270-v2` and `shelp-model-s135`. If no model is chosen and g270-v2 is
not installed, shelp uses whichever model is.

### shelp:g270-v2 (latest, default)

v1 memorised its training tasks (about 4% right on tasks it never saw). **v2** is a LoRA
fine-tune of Gemma 3 270M on [shelp-dataset-v2](dataset/v2/README.md): many more tasks, at
least ten wordings each, and a test split made of whole task families the model never saw.
It uses a shorter prompt (no system prompt) that the app selects automatically.

It finds more unseen tasks than v1 and fixes most known v1 failures, but is weaker on
paraphrases and safety labels (the guard still raises risky `safe` answers). It was trained with
[training/notebooks/v2/shelp_g270_lora_v2.ipynb](training/notebooks/v2/shelp_g270_lora_v2.ipynb)
(Kaggle, steps in [training/guides/09-v2-dataset-kaggle.md](training/guides/09-v2-dataset-kaggle.md);
version runs from the command line: [08](training/guides/08-v2-lora-version-runs.md)).
The packages install it for you; to use a GGUF you trained yourself, put it where shelp looks
for models:

```sh
mkdir -p ~/.local/share/shelp/models
cp shelp-g270-v2.gguf ~/.local/share/shelp/models/
shelp --model g270-v2 what is my ip address     # or model = "g270-v2" in the config
shelp models                                    # lists what is installed
```

## Uninstall

```sh
shelp stop
# Debian / Ubuntu
sudo apt remove shelp shelp-model-g270-v2 shelp-model-s135
rm -f ~/.local/share/shelp/models/shelp-*.gguf   # models you copied in by hand
# macOS, installed from the .pkg
sudo /usr/local/share/shelp/uninstall.sh
# macOS, installed with install.sh
rm -rf ~/.local/bin/shelp ~/.local/share/doc/shelp ~/.local/share/shelp
```

Then remove the `eval "$(shelp init …)"` line from your shell startup file, and optionally
`~/.config/shelp/`.

## Building from source

Needs a Rust toolchain (1.85+, edition 2024), CMake and Clang/libclang (llama.cpp is built
from source):

```sh
# Debian/Ubuntu: sudo apt install cmake clang libclang-dev
# macOS:         xcode-select --install && brew install cmake
cd app
cargo build --release
./target/release/shelp --version
```

Don't build with `-C target-cpu=native` if you plan to copy the binary to another machine.
A Linux binary needs the glibc it was linked against or newer, so build release binaries on
Ubuntu 22.04: the release workflow uses `ubuntu-22.04` runners, and locally
`packaging/linux/build-in-docker.sh [--arch amd64|arm64]` builds inside an Ubuntu 22.04 container
(output `dist/linux-<arch>/shelp`). Packaging: [packaging/deb/README.md](packaging/deb/README.md),
[packaging/macos/README.md](packaging/macos/README.md).
Get a model with `packaging/stage-models.sh` (downloads into `dist/models/`), then
`SHELP_MODEL_DIR=dist/models app/target/release/shelp what is my ip address`.
Run the tests with `cd app && cargo test`. See [CONTRIBUTING.md](CONTRIBUTING.md) for the
full check list and the dataset/training pipeline.

## Repository layout

| Path | What |
|---|---|
| [`app/`](app/) | The Rust crate: CLI, daemon, inference, shell hooks ([design notes](app/DESIGN.md)) |
| [`packaging/`](packaging/) | `.deb` builders, macOS `.pkg` and tarball, Homebrew tap formula, `install.sh`, license texts |
| [`dataset/`](dataset/) | Seeds and scripts that build the training data ([v1](dataset/README.md), [v2](dataset/v2/README.md)); the generated data is not in git |
| [`training/`](training/) | Fine-tuning notebooks and GGUF conversion scripts |
| [`eval/`](eval/) | Evaluation code and results |
| [`models/`](models/) | Modelfiles, model cards, `download.sh` (weights themselves live in Releases) |
| [`docs/`](docs/) | [Evaluation](docs/EVALUATION.md), [data and models policy](docs/DATA_AND_MODELS.md), demo GIF and its recording script |
| [`.github/workflows/`](.github/workflows/) | CI and the release pipeline |

## Contributing

Bug reports, wrong-command reports and pull requests are welcome. Read
[CONTRIBUTING.md](CONTRIBUTING.md) first; everyone taking part follows the
[Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately as described in
[SECURITY.md](SECURITY.md). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## License

- **shelp code** (everything in this repository) is licensed under either of
  [Apache License, Version 2.0](LICENSE-APACHE) or [MIT license](LICENSE-MIT), at your option.
  Unless you explicitly state otherwise, any contribution you intentionally submit for
  inclusion in shelp, as defined in the Apache-2.0 license, is dual licensed as above,
  without any additional terms or conditions. The binary also contains
  third-party code, listed in [app/THIRD_PARTY_LICENSES.md](app/THIRD_PARTY_LICENSES.md),
  including **llama.cpp** (MIT).
- **`shelp:g270` and `shelp:g270-v2` model weights** are a modified derivative of Google's Gemma 3 270M, fine-tuned
  for this project. Gemma is provided under and subject to the Gemma Terms of Use found at
  ai.google.dev/gemma/terms. Use of the model must also follow the
  [Gemma Prohibited Use Policy](https://ai.google.dev/gemma/prohibited_use_policy). Copies of
  both are in [packaging/licenses/](packaging/licenses/) and ship with the model package and
  the macOS `.pkg`. (The current revision of the Gemma Terms words the notice with the address
  gemma.ai/resources/terms; [GEMMA_NOTICE.txt](packaging/licenses/GEMMA_NOTICE.txt) carries
  both forms.)
- **`shelp:s135` model weights** are a fine-tuned derivative of
  [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) by
  Hugging Face, licensed under Apache-2.0.

## Maintainers: releasing

1. **Models (once per model version).** The GGUF files live on Hugging Face,
   [huggingface.co/Kanai2003/shelp](https://huggingface.co/Kanai2003/shelp), which CI, `install.sh` and `models/download.sh`
   download from (`<repo>/resolve/main/shelp-<key>/shelp-<key>.gguf`, checked against
   `SHA256SUMS`). The model card is [models/huggingface/README.md](models/huggingface/README.md).
   ```sh
   packaging/stage-models.sh && packaging/stage-models.sh --only g270   # -> dist/models/
   packaging/stage-hf.sh            # -> dist/hf/: card, SHA256SUMS, one folder per model + licenses
   hf auth login                    # once; paste a write token from huggingface.co/settings/tokens
   hf upload Kanai2003/shelp dist/hf . --repo-type model
   ```
   Model files never go in git.
2. **App release (started by hand).** Pushing to `main` or pushing a tag never releases:
   [CI](.github/workflows/ci.yml) only tests. To release, bump `version` in `app/Cargo.toml`,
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

   [`release.yml`](.github/workflows/release.yml) first checks the inputs: the version format,
   that it matches `app/Cargo.toml`, and that the tag `v<version>` does not already exist on a
   different commit (to rebuild a release, use that tag as `ref`). It then builds Linux on
   `ubuntu-22.04` runners (failing if the binary needs a glibc symbol newer than 2.35) and
   macOS arm64 on `macos-15`, runs the unit tests, builds the `.deb` files, the macOS `.pkg`
   (g270-v2 bundled, unsigned) and the tarball, installs them on clean runners and asks a real
   question. Only when all of that passes does it create the tag on the built commit and
   publish `shelp_amd64.deb`, `shelp_arm64.deb` (when built), `shelp-model-g270-v2_all.deb`,
   `shelp-model-s135_all.deb`, `shelp-macos-arm64.pkg`, `shelp-macos-arm64.tar.gz`,
   `install.sh` and `SHA256SUMS` (bare file names). Running it again for a release that
   already exists replaces its files and updates the title and options.
3. **Homebrew tap (not set up yet).** The `Kanai2003/homebrew-tap` repository does not exist
   yet, so leave `update_homebrew` off. Once the tap exists: with `update_homebrew` on and the
   `HOMEBREW_TAP_TOKEN` secret (a token with push access to `Kanai2003/homebrew-tap`) set, the
   release workflow updates the formula after publishing (not for drafts or pre-releases).
   Otherwise, run
   `packaging/update-formula.sh --version 0.2.0 --from-release --tap-dir ../homebrew-tap`
   and push the tap by hand.
