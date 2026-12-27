# 06 · GGUF and Ollama on your laptop

You have downloaded `shelp-s135.gguf` (or `shelp-g270.gguf`) from Kaggle or Colab. Now you
install it in Ollama, try it, and run our eval on it. About 10 minutes.

**Why GGUF and Q8_0?** GGUF is the single-file model format Ollama (and llama.cpp) runs.
The notebook already converted and **quantized** the model, storing each weight in 8 bits
instead of 16:

| File | Precision | s135 size | g270 size | Use |
|---|---|---|---|---|
| `<slug>.gguf` | Q8_0 | ~145 MB | ~292 MB | **install this one** |
| `<slug>-f16.gguf` | f16 | ~271 MB | ~543 MB | reference, to compare quality |
| Q4_K_M (optional, step 6) | 4-bit | ~105 MB | not measured | only a little smaller (the embedding table stays large), and tiny models lose quality at 4-bit |

Just want the released v1 models, without training? `models/download.sh all --for-ollama`
downloads and verifies them into `models/<slug>/`; then `cd models/shelp-g270 && ollama
create shelp:g270 -f Modelfile`. See `models/README.md`.

> **Gemma (g270) from the v1 notebook:** that GGUF has a broken tokenizer table and scores
> 0% in Ollama. Repair it first (needs `training/.cache/` from `convert_to_gguf.sh`):
> `training/.cache/venv/bin/python training/scripts/fix_gemma_gguf_tokenizer.py
> ~/Downloads/shelp-g270.gguf ~/Downloads/shelp-g270-fixed.gguf`, then install the fixed
> file. Details: `eval/results/v1/COMPARISON.md`, "The Gemma tokenizer bug".

## 1. Check Ollama is running

```bash
ollama list
```

If this prints a table (it should list `smollm2:135m` and `gemma3:270m` from the baseline),
Ollama is running. If it says it can't connect, start the Ollama app (or run `ollama serve`
in another terminal).

## 2. Install, test and evaluate with one command

From the repository root (`SHELP/`):

```bash
training/scripts/install_in_ollama.sh s135 ~/Downloads/shelp-s135.gguf --eval
```

(For Gemma: `training/scripts/install_in_ollama.sh g270 ~/Downloads/shelp-g270.gguf --eval`.)

What happens, step by step:

| Printed section | What it does |
|---|---|
| `== 1. checks` | Ollama is running; the file really is a GGUF (catches half-finished downloads) |
| `== 2. place the file` | copies it to `models/shelp-s135/shelp-s135.gguf` (not in git; the name the committed Modelfile expects) |
| `== 3. ollama create shelp:s135` | registers the model under the tag `shelp:s135`, using `models/shelp-s135/Modelfile` (written by `dataset/v1/make_variants.py`): the right chat template, the shelp system prompt, stop tokens and temperature 0. Ends with `success` |
| `== 4. five test questions` | asks five questions with the exact training prompt (the system prompt plus the `os / shell / request` lines, as the shelp app sends them) and prints the answers with timings |
| `== 5. full eval` | runs `eval/eval_ollama.py` on this model's 280 test rows. Results go to `eval/results/after-train-shelp-s135/` |

A good answer to `[macos] what is my ip address` looks like:

```
command: ipconfig getifaddr en0
safety: safe
explanation: Prints this Mac's local IP address on Wi-Fi.
```

`[debian] who are you` should say it is `shelp:s135`, made by Kanai. `[macos] tell me a
joke` should give an empty command and `safety: blocked`, unless the model hasn't learned
refusals. The dataset has no off-topic refusal rows yet, so a weak answer there is expected.

## 3. Try it yourself

```bash
ollama run shelp:s135 "find files bigger than 100MB here"
```

Type just the request: the Modelfile's template adds the system prompt and the
`os: debian / shell: bash / request: …` lines itself. For macOS/zsh answers, create a second
tag from the other Modelfile and ask that one:

```bash
(cd models/shelp-s135 && ollama create shelp:s135-mac -f Modelfile.mac)
ollama run shelp:s135-mac "find files bigger than 100MB here"
```

## 4. Read the eval

```bash
cat eval/results/after-train-shelp-s135/summary.md
```

Compare it with:

- **the notebook's cell 12** (`eval/summary.json` from Kaggle): same test rows, same
  scorer. The Ollama numbers should be within a few points. Q8_0 barely changes answers.
  A big drop means something is off in the template or the conversion; see 07.
- **the untrained baseline**: `eval/results/test2-resources/summary.md`, where both
  base models scored 0%.
- **the v1 release**: `eval/results/v1/s135-test/summary.md` and `g270-test/summary.md`
  (write-up: `eval/results/v1/COMPARISON.md`).

To put the base model and the fine-tuned model side by side in one table, with resource
use:

```bash
python3 eval/eval_ollama.py --models smollm2:135m shelp:s135 \
    --eval-file dataset/v1/data/variants/shelp-s135/rows/test.jsonl --run-name s135-vs-base
```

Use `--split valid` instead of `--eval-file …` only for the base models. For fine-tuned
models, keep the per-model rows file, so the identity score checks for `shelp:s135` rather
than plain `shelp`.

## 5. Compare both trained models

After you've installed both:

```bash
python3 eval/eval_ollama.py --models shelp:s135 --eval-file dataset/v1/data/variants/shelp-s135/rows/test.jsonl --run-name final-s135
python3 eval/eval_ollama.py --models shelp:g270 --eval-file dataset/v1/data/variants/shelp-g270/rows/test.jsonl --run-name final-g270
```

Run them separately: each model has its own rows file (its own name in the identity
answers). The accuracy, safety and resource numbers are directly comparable.

## 6. Optional: compare precisions (f16, Q8_0, 4-bit)

Install the f16 file under its own tag:

```bash
TAG=shelp:s135-f16 training/scripts/install_in_ollama.sh s135 ~/Downloads/shelp-s135-f16.gguf
```

Make a 4-bit copy. Ollama can quantize from the f16 file itself, with nothing to compile:

```bash
{ echo "FROM $HOME/Downloads/shelp-s135-f16.gguf"; grep -v '^FROM ' models/shelp-s135/Modelfile; } > /tmp/Modelfile.q4
ollama create shelp:s135-q4 -q q4_K_M -f /tmp/Modelfile.q4
```

Then score all three:

```bash
for t in shelp:s135 shelp:s135-f16 shelp:s135-q4; do
  python3 eval/eval_ollama.py --models $t --eval-file dataset/v1/data/variants/shelp-s135/rows/test.jsonl --run-name prec-${t//:/-}
done
```

Expect f16 ≈ Q8_0, and Q4 a few points lower. Keep Q8_0 unless Q4 matches it on *your*
numbers; the size saving is small for a model this tiny.

## 7. If the notebook's GGUF step failed: convert on the laptop

Download `shelp-s135-hf.zip` (cell 16) instead, then:

```bash
training/scripts/convert_to_gguf.sh s135 ~/Downloads/shelp-s135-hf.zip
training/scripts/install_in_ollama.sh s135 models/shelp-s135/shelp-s135.gguf --eval
```

The first run downloads llama.cpp's converter and a CPU-only PyTorch into
`training/.cache/` (about 1 GB, not in git). Nothing is compiled.

## 8. Replacing or removing a model

- Re-running `install_in_ollama.sh` with a new `.gguf` replaces `shelp:s135` in place.
- `ollama rm shelp:s135` removes it from Ollama. The `.gguf` stays in `models/shelp-s135/`.
- `ollama list` shows what's installed and the sizes.

Next: [07 · Troubleshooting](07-troubleshooting.md)
