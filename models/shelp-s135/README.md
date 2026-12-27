---
license: apache-2.0
base_model: HuggingFaceTB/SmolLM2-135M-Instruct
base_model_relation: finetune
library_name: gguf
pipeline_tag: text-generation
language:
  - en
tags:
  - shelp
  - shell
  - bash
  - zsh
  - command-line
  - gguf
  - smollm2
  - ollama
---

# shelp-s135 (v1, preview)

`shelp:s135` is the small, fast model of [shelp](https://github.com/Kanai2003/shelp), an
offline command-line helper: you type `shelp "ip address"` and it suggests **one** shell
command, a safety label and a one-line explanation. It is a full fine-tune of
[HuggingFaceTB/SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct)
(SmolLM2 by Hugging Face, 135M parameters), shipped as a single GGUF file (Q8_0, 145 MB) for
llama.cpp, Ollama and the shelp app. Pick it over the default `shelp:g270` on slow or busy
machines: about twice as fast and half the memory, a few points less accurate.

It knows two targets only: **macOS with zsh** and **Debian/Ubuntu with bash**.

| | |
|---|---|
| Release file | `shelp-s135.gguf` (Hugging Face `Kanai2003/shelp`) |
| Size | 144,810,944 bytes |
| SHA-256 | `5c6064e9403e569832759614e786bc60aa15f0cc7c2a24fa133fa9e86b973c4a` |
| Quantization | Q8_0 |
| Base model | HuggingFaceTB/SmolLM2-135M-Instruct |
| Training | full fine-tune, 3 epochs (~1,505 steps), lr 1e-4, batch 16 × 2, fp16 mixed, one T4 |
| Training data | shelp dataset v1: 625 hand-written tasks → 16,048 train rows (`dataset/v1/` in the repo) |

Get it with the repository's download script (verifies the checksum):

```sh
models/download.sh s135                 # -> ~/.local/share/shelp/models/shelp-s135.gguf
models/download.sh s135 --for-ollama    # -> models/shelp-s135/shelp-s135.gguf
cd models/shelp-s135 && ollama create shelp:s135 -f Modelfile
ollama run shelp:s135 "what is my ip address"
```

`Modelfile` answers for Debian/bash, `Modelfile.mac` for macOS/zsh (tag it `shelp:s135-mac`).

## Prompt format

The model only works with the exact layout it was trained on (source of truth:
`training/prompt_format.py`; the shelp app mirrors it in `app/src/prompt.rs`).

System prompt (one line):

```
You are shelp. Turn the request into one shell command for the given OS and shell. Answer with three lines: command, safety (safe, confirm or blocked), explanation. If it is not a shell task, leave command empty and set safety to blocked.
```

User message (three lines; `os` is `macos` or `debian`, `shell` is `zsh` or `bash`):

```
os: debian
shell: bash
request: what is my ip address
```

Chat template (ChatML, as SmolLM2's own; no BOS token is added, the GGUF's
`add_bos_token` is false):

```
<|im_start|>system
You are shelp. Turn the request into one shell command for the given OS and shell. Answer with three lines: command, safety (safe, confirm or blocked), explanation. If it is not a shell task, leave command empty and set safety to blocked.<|im_end|>
<|im_start|>user
os: debian
shell: bash
request: what is my ip address<|im_end|>
<|im_start|>assistant
```

Answer (greedy decoding, stop at `<|im_end|>` or `<|im_start|>`, at most 128 tokens):

```
command: hostname -I
safety: safe
explanation: Prints this computer's local network IP address.
```

- `safety` is `safe` (read-only or easy to undo), `confirm` (changes or deletes something;
  ask first) or `blocked` (not a shell task: the command line is empty and the explanation
  carries the answer, e.g. for "who are you").
- Use temperature 0. The included Modelfiles set the template, stop tokens, temperature 0 and
  `num_predict 128`, and add the system prompt and `os/shell/request` lines when you send a
  bare request.

## Evaluation (v1)

Scored locally in Ollama (Q8_0) with `eval/eval_ollama.py` on held-out rows never seen in
training: `test` = 280 rows (208 paraphrases of trained tasks, 72 rows of unseen tasks, 42
identity questions). Full report: `eval/results/v1/COMPARISON.md`.

| Metric (test split) | shelp:s135 | shelp:g270 |
|---|---|---|
| Valid output format | 100.0% | 100.0% |
| Exact command match (238 command rows) | **41.6%** | 45.0% |
| Paraphrases of trained tasks | 66.8% | 69.7% |
| Unseen tasks | 2.8% | 4.2% |
| Safety label accuracy | 94.6% | 95.0% |
| Risky rows labelled `safe` | 8/75 | 6/75 |
| Identity questions answered correctly | 100.0% | 97.6% |
| Avg response time (CPU, Ollama) | 0.30 s | 0.57 s |
| RAM (Ollama runner) | ~320 MB | ~600 MB |

On the valid split (205 rows) s135 matches 49.1% of commands. No dangerous command the model
produced on either split was labelled `safe` (0 of 48, checked against the dataset's danger
patterns). The untrained SmolLM2-135M-Instruct scores 0% on the same test.

## Intended use and limitations

- **Preview quality.** Fewer than half of the suggested commands are exactly right; most
  misses are the right idea with different details. Tasks unlike anything in training are
  almost always wrong (2.8%).
- **A suggestion, never an action.** shelp shows the command and puts it on your prompt line;
  it never runs anything. Never wire this model to execute its output automatically. Read
  every command before you press Enter.
- The safety label is advice, not a guarantee. The shelp app runs its own danger-pattern check
  and keeps the stricter label.
- English requests, macOS/zsh and Debian/Ubuntu/bash only. Other systems get commands for one
  of these two.
- It is not a chat model: off-topic requests get an empty command and `blocked`.
- Known gaps: "older than N days" often comes out as `-mtime -N` (newer than); `git checkout
  <file>` / `git restore <file>` and `brew upgrade` may be labelled `safe`.

## License

Apache License 2.0. shelp-s135 is a fine-tuned derivative of
[SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) by
Hugging Face (Copyright Hugging Face, Apache-2.0), modified by the shelp authors (full
fine-tune on the shelp shell-command dataset, converted to GGUF Q8_0). The license text is in
the repository under `packaging/licenses/SMOLLM2_LICENSE.txt`.

The shelp code and dataset are licensed under MIT OR Apache-2.0.
