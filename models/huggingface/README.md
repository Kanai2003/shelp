---
license: gemma
license_link: https://ai.google.dev/gemma/terms
base_model: google/gemma-3-270m-it
base_model_relation: finetune
library_name: gguf
pipeline_tag: text-generation
language:
  - en
tags:
  - gguf
  - llama.cpp
  - shell
  - bash
  - zsh
  - cli
---

# shelp models

GGUF models for [shelp](https://github.com/Kanai2003/shelp): plain English in, one shell
command out, fully offline. shelp runs these files locally with llama.cpp; you normally get
them through the shelp packages (`.deb`, macOS `.pkg`, `install.sh`), which download them from
here.

**Latest model: `shelp-g270-v4`** (v4). It is the default in every shelp install (`.deb`, macOS
`.pkg`, `install.sh`) since 0.3.0 and the only one here that knows Arch, Fedora, openSUSE and Alpine.
v3 was a training experiment and wasn't released.

| Folder | Model | Base | License of the weights | Size | shelp |
|---|---|---|---|---|---|
| [`shelp-g270-v4/`](https://huggingface.co/Kanai2003/shelp/tree/main/shelp-g270-v4) | `shelp:g270-v4` | google/gemma-3-270m-it (full fine-tune, v2 and v3 data) | [Gemma Terms of Use](https://ai.google.dev/gemma/terms) | 292 MB | **latest and default** since shelp 0.3.0 |
| [`shelp-g270-v2/`](https://huggingface.co/Kanai2003/shelp/tree/main/shelp-g270-v2) | `shelp:g270-v2` | google/gemma-3-270m-it (LoRA fine-tune, v2) | [Gemma Terms of Use](https://ai.google.dev/gemma/terms) | 292 MB | the default of shelp 0.2 |
| [`shelp-s135/`](https://huggingface.co/Kanai2003/shelp/tree/main/shelp-s135) | `shelp:s135` | HuggingFaceTB/SmolLM2-135M-Instruct (full fine-tune, v1) | Apache-2.0 | 145 MB | smaller, faster option |
| [`shelp-g270/`](https://huggingface.co/Kanai2003/shelp/tree/main/shelp-g270) | `shelp:g270` | google/gemma-3-270m-it (full fine-tune, v1) | [Gemma Terms of Use](https://ai.google.dev/gemma/terms) | 292 MB | v1, `--model g270` |

All files are Q8_0. `SHA256SUMS` lists every `.gguf` (bare file names).

The Hub's model tree lists Gemma 3 270M, the base of the default model. `shelp-s135` is
built on [HuggingFaceTB/SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct).

## Licenses

This repository holds models under two licenses; each folder carries its own terms.

- **`shelp-g270-v4`, `shelp-g270-v2` and `shelp-g270`** are modified derivatives of Google's Gemma 3 270M.
  Gemma is provided under and subject to the Gemma Terms of Use found at
  ai.google.dev/gemma/terms. Use is subject to the
  [Gemma Prohibited Use Policy](https://ai.google.dev/gemma/prohibited_use_policy). Each of
  these folders contains `NOTICE` (with the modification notice), `GEMMA_TERMS_OF_USE.txt` and
  `GEMMA_PROHIBITED_USE_POLICY.txt`; pass them on to anyone you redistribute the model to.
- **`shelp-s135`** is a fine-tuned derivative of SmolLM2-135M-Instruct by Hugging Face,
  licensed under Apache-2.0 (`shelp-s135/LICENSE`).
- **Training data:** the v2 and v3 datasets include content derived from
  [tldr-pages](https://github.com/tldr-pages/tldr) (CC BY 4.0); see `ATTRIBUTION.md`.
- The shelp app itself is MIT OR Apache-2.0 (in the GitHub repository).

## Use

With shelp installed, nothing to do: every install path (`.deb`, macOS `.pkg`,
`install.sh`) brings the latest model, `shelp-g270-v4`, as the default.

**Install with a specific model.** Pick the model package on Debian/Ubuntu
(`sudo apt install ./shelp_amd64.deb ./shelp-model-s135_all.deb`), pass `--model` to the
installer (`curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh -s -- --model s135`,
choices `g270-v4`, `s135`, `g270-v2`, `g270`), or download a file from here into
`~/.local/share/shelp/models/`. Then select it with `shelp --model s135 ...`,
`export SHELP_MODEL=s135`, or `model = "s135"` in `~/.config/shelp/config.toml`.

To add a model by hand:

```sh
mkdir -p ~/.local/share/shelp/models
curl -fL -o ~/.local/share/shelp/models/shelp-s135.gguf \
  https://huggingface.co/Kanai2003/shelp/resolve/main/shelp-s135/shelp-s135.gguf
shelp --model s135 what is my ip address
```

The models expect shelp's exact prompt format (v1 models: a system prompt; g270-v2 and g270-v4: no
system prompt); the app builds it. Each answer is three lines: `command:`, `safety:`
(`safe` / `confirm` / `blocked`) and `explanation:`. shelp never runs the command.

## Evaluation

The same questions, asked to both models (greedy, full-precision, before shelp's own guard and checks):

| | `g270-v2` | **`g270-v4`** |
|---|---|---|
| Everyday requests neither model has seen (422) | 44.3% | **76.3%** |
| Tasks that need another command on each system (658) | 13.4% | **77.2%** |
| Known tasks, new wordings (3,093) | 27.7% | **79.3%** |
| New tasks, never trained (819) | 9.5% | **65.6%** |
| v2's own tests (1,840) | 24.0% | **36.7%** |
| Wrong answers that are risky commands (5,606 questions) | 1,229 | **387** |
| Risky commands labelled `safe` (5,606 questions) | 93 | **4** |

Older numbers, on each model's own test files:

| Metric | `g270` v1 | `s135` v1 | `g270-v2` |
|---|---|---|---|
| Exact command match, held-out test | 45.8% | 43.7% | n/a |
| Regression probes (known v1 failures) | n/a | n/a | 85% |
| Paraphrase (trained task, new wording) | 70.7% | 66.8% | 51.1% |
| Unseen tasks | 4.2% | 5.6% | 9.8% |
| Safety label accuracy | 95.4% | 94.3% | 83.1% unseen / 89.0% paraphrase |
| Risky rows labelled `safe` (before shelp's guard) | 6/75 | 9/75 | 126/1500 unseen / 66/1500 paraphrase |
| Identity questions | 97.6% | 95.2% | n/a |
| Training | full fine-tune | full fine-tune | LoRA (r 32, alpha 64), 1 epoch, Kaggle T4 x2 |

v1 and v2 use different test splits (v1: 280 rows; v2: family-held-out files of 1,500 rows),
so compare within a column. Details:
[EVALUATION.md on GitHub](https://github.com/Kanai2003/shelp/blob/main/docs/EVALUATION.md).

## Limitations

Small models make mistakes, especially on tasks they never saw, and can mislabel a risky
command as `safe` (shelp's built-in guard raises known risky patterns to `confirm`). Always
read a command before you run it. Targets: Debian/Ubuntu, Arch, Fedora, openSUSE (bash), Alpine (ash)
and macOS (zsh); the older models know only Debian/Ubuntu and macOS.
