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

`shelp` turns a request like `shelp what is my ip address` into one shell command, with a
safety label and a short explanation. It runs a tiny language model **locally on your CPU**: no
account, no API key, nothing leaves your machine. shelp never runs the command; it puts it on
your prompt for you to read, edit and run.

![shelp turns "undo the last commit but keep the changes" into git reset --soft HEAD~1 and puts it on the next prompt, turns the misspelled "find me files biger than 100mb" into find . -type f -size +100M, and refuses "rm -rf / please". The user name in the prompt is blurred. Under the terminal: shelp:g270-v2, a LoRA fine-tune of Gemma 3 270M, 8-bit GGUF, about 292 MB, runs offline on the CPU; github.com/Kanai2003/shelp and huggingface.co/Kanai2003/shelp](docs/media/shelp-demo.gif)

> [!WARNING]
> **v0.3.0 is a preview.** The models are small and make mistakes, especially on tasks they
> have never seen. **Always read the command before you press Enter.**
> [How accurate is it?](docs/EVALUATION.md)
>
> You decide what runs, at your own risk: see the [disclaimer](DISCLAIMER.md). Your requests stay
> on your computer: see [privacy](PRIVACY.md).

## Quick start

```sh
curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh
```

Works on **Debian/Ubuntu**, **Arch**, **Fedora**, **openSUSE** and other Linux with glibc 2.35 or
newer (amd64, arm64), and **Apple Silicon Macs** (macOS 13+). Alpine has to be built from source;
Intel Macs and Windows are not supported yet.

Then turn on the shell hook, so suggested commands land on your prompt line, and open a new
terminal:

<table>
<tr><td>

**bash** (default on Linux)

```sh
echo 'eval "$(shelp init bash)"' >> ~/.bashrc
```

</td></tr>
<tr><td>

**zsh** (default on macOS)

```sh
echo 'eval "$(shelp init zsh)"' >> ~/.zshrc
```

</td></tr>
</table>

```console
$ shelp what is my ip address
hostname -I
safe · Prints this computer's local network IP address.
$ hostname -I█
```

`.deb` and macOS `.pkg` downloads, installer options, choosing a model and uninstalling:
**[docs/INSTALL.md](docs/INSTALL.md)**.

## Usage

```sh
shelp find files bigger than 100MB          # ask in plain English
shelp --model s135 show disk usage          # use another model for one request
shelp status                                # is the background model loaded?
shelp stop                                  # unload it now
```

Every answer is labelled `safe`, `confirm` (read carefully: deletes, `sudo`, kills processes,
...) or `blocked` (shelp won't suggest it). Commands that match a known risky pattern are never
labelled `safe`, whatever the model says, but no list catches everything. Common requests are answered instantly from a built-in table of verified
commands; the rest go to the model, which a small background process keeps loaded for 5
minutes after your last request.

All options, the config file and how it works: **[docs/USAGE.md](docs/USAGE.md)**.

## Architecture & Workflow

How `shelp` processes a request from your terminal prompt to the next prompt line (and the exact file for each stage):

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/workflow-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/workflow-light.svg">
  <img alt="shelp live runtime application workflow" src="assets/workflow-light.svg" width="760">
</picture>

Interactive animated HTML version: **[docs/workflow.html](docs/workflow.html)** · Step-by-step file guide: **[docs/WORKFLOW.md](docs/WORKFLOW.md)**.

## Models

| Model | Size | Notes |
|---|---|---|
| `shelp:g270-v4` | 292 MB | **Default.** Gemma 3 270M, full fine-tune. Knows Debian/Ubuntu, Arch, Fedora, openSUSE, Alpine and macOS. |
| `shelp:s135` | 145 MB | SmolLM2-135M, v1. About twice as fast; good for small machines. Debian/Ubuntu and macOS only. |
| `shelp:g270-v2` | 292 MB | The default of 0.2. Debian/Ubuntu and macOS only. |
| `shelp:g270` | 292 MB | v1. Better on rewordings of tasks it was trained on. |

The same questions, asked to both models without the built-in table of common commands:

| | `g270-v2` | **`g270-v4`** |
|---|---|---|
| Everyday requests neither model has seen (422) | 44% | **76%** |
| Known tasks in new wordings, all systems (3,093) | 28% | **79%** |
| v2's own tests (1,840) | 24% | **37%** |
| Wrong answers that are risky commands, over 5,606 test questions | 22% | **7%** |

More: [docs/MODELS.md](docs/MODELS.md) and [docs/EVALUATION.md](docs/EVALUATION.md). Model
files: [huggingface.co/Kanai2003/shelp](https://huggingface.co/Kanai2003/shelp).

## Documentation

| | |
|---|---|
| [Install](docs/INSTALL.md) | quick install, `.deb` / `.pkg`, choosing a model, uninstall, building from source |
| [Usage](docs/USAGE.md) | options, configuration, how it works, safety labels |
| [Workflow & Architecture](docs/WORKFLOW.md) | animated end-to-end pipeline and file-by-file map |
| [Models](docs/MODELS.md) and [Evaluation](docs/EVALUATION.md) | the four models, accuracy, training setup |
| [Contributing](CONTRIBUTING.md) | development setup, checks, dataset and training pipeline, repository layout |
| [Releasing](docs/RELEASING.md) | for maintainers: model upload and the Release workflow |
| [Disclaimer](DISCLAIMER.md) · [Privacy](PRIVACY.md) | what to know before you run a suggested command, and what stays on your computer |
| [Changelog](CHANGELOG.md) · [Security](SECURITY.md) · [Code of Conduct](CODE_OF_CONDUCT.md) | |

Bug reports, wrong-command reports and pull requests are welcome.

## License

shelp's code is licensed under either of [Apache-2.0](LICENSE-APACHE) or [MIT](LICENSE-MIT), at
your option. Unless you explicitly state otherwise, any contribution you intentionally submit
for inclusion in shelp, as defined in the Apache-2.0 license, is dual licensed as above,
without any additional terms or conditions. The binary includes third-party code such as
llama.cpp (MIT); see [app/THIRD_PARTY_LICENSES.md](app/THIRD_PARTY_LICENSES.md).

The model weights have their own terms:

- **`shelp:g270-v4`, `shelp:g270-v2` and `shelp:g270`** are modified derivatives of Google's Gemma 3 270M. Gemma
  is provided under and subject to the Gemma Terms of Use found at ai.google.dev/gemma/terms.
  Use must also follow the [Gemma Prohibited Use Policy](https://ai.google.dev/gemma/prohibited_use_policy).
  Copies are in [packaging/licenses/](packaging/licenses/) and ship with the model packages.
- **`shelp:s135`** is a fine-tuned derivative of
  [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) by
  Hugging Face, licensed under Apache-2.0.
