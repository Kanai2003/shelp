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

`shelp` turns a request like `shelp what is my ip address` into a single shell command,
with a safety label and a one-line explanation. The answer comes from a tiny fine-tuned
language model (270M parameters by default) that runs locally on your CPU: no account, no API
key, nothing leaves your machine. With the shell hook installed, the command is placed on
your next prompt line for you to read, edit and run yourself. shelp never runs it.

It knows two environments: **Debian/Ubuntu with bash** and **macOS (Apple Silicon) with zsh**.

> [!WARNING]
> **v0.1.0 is a preview.** The v1 models get **45.0%** of held-out test requests exactly
> right (65.0% on the validation split; 69.7% on rewordings of tasks they were trained on, but
> only about 4% on tasks they have never seen), and label safety correctly **95.0%** of the
> time. No command the model produced that matches a known danger pattern was ever labelled
> `safe` in testing. Still: **always read the command before you press Enter.**
> Full numbers: [eval/results/v1/COMPARISON.md](eval/results/v1/COMPARISON.md).

**Get it:** download the packages from the [Releases](../../releases/latest) page of this
repository: two `.deb` files for Debian/Ubuntu (one `.pkg` for macOS from the first CI-built
release). Packages and model files are attached to GitHub Releases; they are too big for git
and are never committed. Steps are under [Quick start](#quick-start) and [Install](#install).

## Demo

![shelp turns "what is my ip address" into hostname -I, with a safety label and a one-line explanation](docs/media/demo.gif)

```console
$ shelp what is my ip address
hostname -I
safe · Prints this computer's local network IP address.

$ shelp kill the process on port 3000
fuser -k 3000/tcp
confirm · Stops the process listening on port 3000. Review before running.
```

On a Mac the same question gives `ipconfig getifaddr en0`. With the shell hook, the card is
shown without the command line, and the command appears on your prompt, ready to edit:

```console
$ shelp what is my ip address
safe · Prints this computer's local network IP address.
$ hostname -I█
```

## Quick start

Debian / Ubuntu (22.04+ / 12+), after downloading `shelp_amd64.deb` and
`shelp-model-g270_all.deb` from [Releases](../../releases/latest):

```bash
sudo apt install ./shelp_amd64.deb ./shelp-model-g270_all.deb
echo 'eval "$(shelp init bash)"' >> ~/.bashrc && source ~/.bashrc
shelp what is my ip address        # card, then `hostname -I` waits on your prompt
shelp kill the process on port 3000
```

The first request starts a small background daemon that loads the model (under a second);
later requests take about half a second. Nothing runs until you press Enter.

## Install

shelp v0.1.0 is a **preview**. It runs on:

- **Linux:** Ubuntu 22.04 or newer, Debian 12 or newer (and derivatives with glibc 2.34+),
  amd64 or arm64.
- **macOS:** 13 or newer, Apple Silicon (arm64).

### Download from Releases

Everything is on the [latest release](../../releases/latest) page (GitHub Releases of this
repository; no binaries or models are kept in git). The full set below is what the release
workflow publishes; the v0.1.0 preview release was built by hand and carries the Linux amd64
packages and both model files (`shelp-g270.gguf`, `shelp-s135.gguf`); the macOS `.pkg`, the
macOS tarball and the arm64 `.deb` arrive with the first CI-built release:

| Asset | What it is |
|---|---|
| `shelp_amd64.deb` | shelp for Debian/Ubuntu on x86-64 |
| `shelp_arm64.deb` | shelp for Debian/Ubuntu on ARM64 |
| `shelp-model-g270_all.deb` | the default model (~290 MB); needed by either `shelp_*.deb` |
| `shelp-model-s135_all.deb` | optional smaller, faster model (~145 MB) |
| `shelp-macos-arm64.pkg` | macOS installer: shelp plus the default model |
| `shelp-macos-arm64.tar.gz` | macOS binary without a model (used by Homebrew) |
| `install.sh` | optional install script (see [Other ways to install](#other-ways-to-install)) |
| `SHA256SUMS` | checksums: `sha256sum -c SHA256SUMS --ignore-missing` (macOS: `shasum -a 256 -c SHA256SUMS --ignore-missing`) |

### Debian / Ubuntu

Download `shelp_amd64.deb` (or `shelp_arm64.deb`) and `shelp-model-g270_all.deb`, then install
both with one command:

```sh
sudo apt install ./shelp_amd64.deb ./shelp-model-g270_all.deb
```

Both files go in the same command because `shelp` depends on a model package, and apt can only
resolve that dependency from a local file that is part of the same install.

Then try `shelp what is my ip address`. The manual is `man shelp`.

### macOS (Apple Silicon)

Download `shelp-macos-arm64.pkg` and double-click it. v0.1.0 is **not signed or notarized**
yet, so the first time macOS blocks it:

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
just prints the card.

### Other ways to install

- **Homebrew (macOS):**
  ```sh
  brew tap shelp-cli/tap
  brew install shelp
  ```
  Use either Homebrew or the `.pkg`, not both.
- **install.sh** (optional): downloads the right files from the latest release and installs
  them (apt on Debian/Ubuntu; Homebrew on macOS if you have it, otherwise `~/.local`):
  ```sh
  curl -fsSL https://github.com/shelp-cli/shelp/releases/latest/download/install.sh | sh
  ```
- **Smaller model (s135):** on Debian/Ubuntu, `sudo apt install ./shelp-model-s135_all.deb`
  (it can replace g270 or sit next to it). On macOS:
  ```sh
  mkdir -p ~/.local/share/shelp/models
  curl -fL -o ~/.local/share/shelp/models/shelp-s135.gguf \
    https://github.com/shelp-cli/shelp/releases/download/models-v1/shelp-s135.gguf
  ```
  Then use `shelp --model s135 ...`, or set `model = "s135"` in the config file.

## Usage

```sh
shelp <request in plain English>
shelp find files bigger than 100MB in my home folder
shelp --model s135 show disk usage           # use the smaller model for this request
shelp -- status                              # ask about the word "status", not the subcommand
```

| Option / command | What it does |
|---|---|
| `--model g270\|s135` | Model to use (default `g270`) |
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
model = "g270"        # or "s135"
idle_timeout = 300    # seconds the daemon keeps the model loaded after the last request
os = "debian"         # "debian" or "macos"; normally detected
shell = "bash"        # "bash" or "zsh"; normally detected
```

Environment variables `SHELP_MODEL` and `SHELP_IDLE_TIMEOUT` override the file; command-line
flags override both. `SHELP_MODEL_DIR` adds a directory to search for model files.

## How it works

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
  `/opt/homebrew/share/shelp/models`. Files are named `shelp-g270.gguf` and `shelp-s135.gguf`.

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
| `shelp:g270` | yes | [Gemma 3 270M](https://huggingface.co/google/gemma-3-270m-it) (instruct) | ~292 MB | ~600 MB | [Gemma Terms of Use](https://ai.google.dev/gemma/terms) |
| `shelp:s135` | | [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) | ~145 MB | ~320 MB | Apache-2.0 |

`g270` gets more commands right (53.1% vs 44.6% over all 401 held-out command rows); `s135`
is about twice as fast and half the size, and is a good pick for small machines. Both were
fine-tuned on the dataset in [dataset/](dataset/) and quantized to Q8_0. Model files are
published as assets of the [`models-v1` release](https://github.com/shelp-cli/shelp/releases/tag/models-v1)
and packaged as `shelp-model-g270` / `shelp-model-s135`. (A Hugging Face mirror may follow.)

## Uninstall

```sh
shelp stop
# Debian / Ubuntu
sudo apt remove shelp shelp-model-g270 shelp-model-s135
# macOS, installed from the .pkg
sudo /usr/local/share/shelp/uninstall.sh
# macOS, installed with Homebrew
brew uninstall shelp && brew untap shelp-cli/tap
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
See [CONTRIBUTING.md](CONTRIBUTING.md) for tests and the dataset/training pipeline.

## Repository layout

| Path | What |
|---|---|
| [`app/`](app/) | The Rust crate: CLI, daemon, inference, shell hooks ([design notes](app/DESIGN.md)) |
| [`packaging/`](packaging/) | `.deb` builders, macOS `.pkg` and tarball, Homebrew tap formula, `install.sh`, license texts |
| [`dataset/`](dataset/) | Seeds and scripts that build the training data ([README](dataset/README.md)) |
| [`training/`](training/) | Fine-tuning notebooks and GGUF conversion scripts |
| [`eval/`](eval/) | Evaluation code and results |
| [`models/`](models/) | Modelfiles, model cards, `download.sh` (weights themselves live in Releases) |
| [`.github/workflows/`](.github/workflows/) | CI and the release pipeline |

## Roadmap

- **v2 models (in progress):** a new dataset built per task with 10+ wordings each for Linux
  and macOS (tldr-pages as one source), split by task so the test set only has tasks the model
  never saw; LoRA training that keeps Gemma's general knowledge; scored with command
  equivalence (`ls -la` = `ls -al`) instead of exact text.
- **Verified lookup table in the app:** common requests (update the system, my IP address,
  kill a port...) answered instantly from a checked table before the model runs.
- **Command check:** warn when the suggested program is not installed or a flag does not parse.
- **More platforms:** CI-built macOS `.pkg` and arm64 `.deb`; Fedora/Arch and fish later.
- **Public release:** the repository moves to the `shelp-cli` GitHub organization, with an apt
  repository and the Homebrew tap (`brew tap shelp-cli/tap`).

## License

- **shelp code** (everything in this repository except the model weights): dual-licensed
  under [MIT](LICENSE-MIT) OR [Apache-2.0](LICENSE-APACHE), at your option. The binary also contains
  third-party code, listed in [app/THIRD_PARTY_LICENSES.md](app/THIRD_PARTY_LICENSES.md),
  including **llama.cpp** (MIT).
- **`shelp:g270` model weights** are a modified derivative of Google's Gemma 3 270M, fine-tuned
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

1. **Models (once per model version).** The GGUF files are uploaded to a separate, fixed
   release that CI, Homebrew and `models/download.sh` download from. Create it once:
   ```sh
   packaging/stage-models.sh            # -> dist/models/{shelp-g270.gguf,shelp-s135.gguf,SHA256SUMS}
   gh release create models-v1 dist/models/* --prerelease \
     --title "shelp models v1" --notes "GGUF model files for shelp (v1). See README for licenses."
   ```
   Upload it once and leave it a pre-release, so it never becomes the repository's "latest"
   release (`.../releases/latest/download/...`, which `install.sh` and the README links use,
   must point at the app release). Release assets live only on GitHub Releases, never in git.
2. **App release.** Bump `version` in `app/Cargo.toml`, run `app/scripts/third-party-licenses.sh`,
   merge to `main`, then:
   ```sh
   git tag v0.1.0 && git push origin v0.1.0
   ```
   [`release.yml`](.github/workflows/release.yml) builds Linux amd64/arm64 on `ubuntu-22.04`
   runners (and fails if the binary needs a glibc symbol newer than 2.35) and macOS arm64,
   runs unit tests, builds the `.deb` files, the macOS `.pkg` (g270 bundled, unsigned) and the
   tarball, installs them on clean runners and asks a real question, then publishes the release
   with `shelp_amd64.deb`, `shelp_arm64.deb`, `shelp-model-g270_all.deb`,
   `shelp-model-s135_all.deb`, `shelp-macos-arm64.pkg`, `shelp-macos-arm64.tar.gz`, `install.sh`
   and `SHA256SUMS` (bare file names). Tags with a suffix
   (`v0.2.0-rc.1`) become pre-releases; plain tags become the latest release (0.x is titled
   "preview"). You can re-run it for an existing tag from the Actions tab (workflow_dispatch).
3. **Homebrew tap.** If the repository secret `HOMEBREW_TAP_TOKEN` (a token with push access
   to `shelp-cli/homebrew-tap`) is set, the release workflow updates the formula
   automatically. Otherwise, run
   `packaging/update-formula.sh --version 0.1.0 --from-release --tap-dir ../homebrew-tap`
   and push the tap by hand.
