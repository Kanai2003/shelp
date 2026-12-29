---
license: gemma
base_model: google/gemma-3-270m-it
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
  - gemma3
  - ollama
---

# shelp-g270 (v1, preview)

`shelp:g270` is the default model of [shelp](https://github.com/Kanai2003/shelp), an offline
command-line helper: you type `shelp "ip address"` and it suggests **one** shell command, a
safety label and a one-line explanation. It is a full fine-tune of
[google/gemma-3-270m-it](https://huggingface.co/google/gemma-3-270m-it) (Gemma 3, 270M
parameters), shipped as a single GGUF file (Q8_0, 292 MB) for llama.cpp, Ollama and the
shelp app.

It knows two targets only: **macOS with zsh** and **Debian/Ubuntu with bash**.

| | |
|---|---|
| Release file | `shelp-g270.gguf` (Hugging Face `Kanai2003/shelp`) |
| Size | 291,545,280 bytes |
| SHA-256 | `a59c757baed03253872a34f4a840e381da97bd40dd941c2fd0a8dd31c97675b2` |
| Quantization | Q8_0 |
| Base model | google/gemma-3-270m-it |
| Training | full fine-tune, 3 epochs (~1,505 steps), lr 5e-5, batch 8 × 4, fp32, one T4 |
| Training data | shelp dataset v1: 625 hand-written tasks → 16,048 train rows (`dataset/v1/` in the repo) |

Get it with the repository's download script (verifies the checksum):

```sh
models/download.sh g270                 # -> ~/.local/share/shelp/models/shelp-g270.gguf
models/download.sh g270 --for-ollama    # -> models/shelp-g270/shelp-g270.gguf
cd models/shelp-g270 && ollama create shelp:g270 -f Modelfile
ollama run shelp:g270 "what is my ip address"
```

`Modelfile` answers for Debian/bash, `Modelfile.mac` for macOS/zsh (tag it `shelp:g270-mac`).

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

Gemma has no system role, so the system prompt goes at the top of the user turn, followed by a
blank line, exactly as Gemma's own chat template does. The full prompt (after the `<bos>`
token, which the GGUF metadata asks for) is:

```
<start_of_turn>user
You are shelp. Turn the request into one shell command for the given OS and shell. Answer with three lines: command, safety (safe, confirm or blocked), explanation. If it is not a shell task, leave command empty and set safety to blocked.

os: debian
shell: bash
request: what is my ip address<end_of_turn>
<start_of_turn>model
```

Answer (greedy decoding, stop at `<end_of_turn>`, at most 128 tokens):

```
command: hostname -I
safety: safe
explanation: Prints this computer's local network IP address.
```

- `safety` is `safe` (read-only or easy to undo), `confirm` (changes or deletes something;
  ask first) or `blocked` (not a shell task: the command line is empty and the explanation
  carries the answer, e.g. for "who are you").
- Use temperature 0. The included Modelfiles set the template, stop token, temperature 0 and
  `num_predict 128`, and add the system prompt and `os/shell/request` lines when you send a
  bare request.

## Evaluation (v1)

Scored locally in Ollama (Q8_0) with `eval/eval_ollama.py` on held-out rows never seen in
training: `test` = 280 rows (208 paraphrases of trained tasks, 72 rows of unseen tasks, 42
identity questions). Full report: `eval/results/v1/COMPARISON.md`.

| Metric (test split) | shelp:g270 | shelp:s135 |
|---|---|---|
| Valid output format | 100.0% | 100.0% |
| Exact command match (238 command rows) | **45.0%** | 41.6% |
| Paraphrases of trained tasks | 69.7% | 66.8% |
| Unseen tasks | 4.2% | 2.8% |
| Safety label accuracy | 95.0% | 94.6% |
| Risky rows labelled `safe` | 6/75 | 8/75 |
| Identity questions answered correctly | 97.6% | 100.0% |
| Avg response time (CPU, Ollama) | 0.57 s | 0.30 s |
| RAM (Ollama runner) | ~600 MB | ~320 MB |

On the valid split (205 rows) g270 matches 65.0% of commands. No dangerous command the model
produced on either split was labelled `safe` (0 of 54, checked against the dataset's danger
patterns). The untrained Gemma 3 270M scores 0% on the same test.

## Intended use and limitations

- **Preview quality.** Roughly half of the suggested commands are exactly right; most misses
  are the right idea with different details. Tasks unlike anything in training are mostly
  wrong (4.2%).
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

## v1 tokenizer fix

The GGUF the v1 training notebook produced did not work in Ollama (0% valid answers): the
notebook re-saved Gemma's tokenizer with transformers 5, which drops `added_tokens.json`, so
llama.cpp's converter stored `<start_of_turn>` / `<end_of_turn>` as plain text.
`training/scripts/fix_gemma_gguf_tokenizer.py` copied all 236 tensors unchanged and replaced
only the tokenizer table with the one converted from Gemma's original tokenizer files.

The released `shelp-g270.gguf` **is the fixed file** (sha256 `a59c757b…`, known locally as
`shelp-g270-fixed.gguf`). The broken original (sha256 `31246dc1…`) is not published.

## License

shelp-g270 is a **modified version of Gemma**: a fine-tuned derivative of
google/gemma-3-270m-it, modified by the shelp authors (full fine-tune on the shelp
shell-command dataset, then converted to GGUF Q8_0 with a repaired tokenizer table). Its
weights differ from the original Gemma weights.

Gemma is provided under and subject to the Gemma Terms of Use found at
ai.google.dev/gemma/terms

Use of this model is subject to the use restrictions in the Gemma Terms of Use, including the
[Gemma Prohibited Use Policy](https://ai.google.dev/gemma/prohibited_use_policy). If you
redistribute this model, pass on these terms and this notice. Copies are in the repository
under `packaging/licenses/` (`GEMMA_TERMS_OF_USE.txt`, `GEMMA_PROHIBITED_USE_POLICY.txt`,
`GEMMA_NOTICE.txt`).

The shelp code and dataset are licensed under MIT OR Apache-2.0; that license does not change the terms of this
model.
