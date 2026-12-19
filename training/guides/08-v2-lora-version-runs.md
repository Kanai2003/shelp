# 08 · v2: LoRA training as Kaggle version runs (command line only)

v2 trains the same two models (`shelp:g270` main, `shelp:s135` secondary) with **LoRA** instead
of a full fine-tune, and runs them as **Kaggle version runs** started from your laptop: no
editor, no interactive session, no clicking "Run All". A third notebook, `shelp:q500`
(Qwen2.5-0.5B-Instruct), is a fallback, used only if `g270` v2 falls short.

```mermaid
flowchart LR
    Z["laptop: training/upload/shelp-data-v2.zip<br/>(v2 dataset packer)"] --> A
    A["run_v2.sh g270<br/>(a) dataset create/version"] --> B["(b) kernels push<br/>= version run on a T4"]
    B --> C["(c) poll kernels status"] --> D["(d) kernels output<br/>→ models/shelp-g270/v2/"]
    D --> E["install in Ollama as shelp:g270-v2<br/>compare with v1"]
```

## Why v2 trains differently

v1 updated every weight for 3 epochs and **memorised**: 45% exact on test rows, 4% on tasks it
had never seen (`eval/results/v1/COMPARISON.md`). v2 changes the recipe, not the prompt format
(`training/prompt_format.py` is unchanged):

| Setting | g270 | s135 | q500 | Why |
|---|---|---|---|---|
| Method | LoRA | LoRA | LoRA | a low-rank update can't rewrite the whole model to store answers; base weights stay frozen |
| LoRA targets | q,k,v,o + gate,up,down | same | same | attention + MLP: enough capacity for a new output format |
| Rank r / alpha | 32 / 64 | 32 / 64 | 16 / 32 | tiny models need the upper end of r 16–32; alpha = 2r is the usual scale; the bigger q500 needs less |
| Dropout | 0.05 | 0.05 | 0.05 | light regularisation |
| Learning rate | 2e-4 | 2e-4 | 1e-4 | normal LoRA range (v1 full FT used 5e-5/1e-4); cosine decay, 3% warmup |
| Epochs | ≤ 2 | ≤ 2 | ≤ 2 | early stopping usually ends sooner |
| Effective batch | 32 | 32 | 32 | as v1 |
| Early stopping | eval every 250 steps, patience 3 | same | same | on the **valid split, whose task families are never in train**, so it stops when generalisation stops improving, not when train loss does |
| Best checkpoint | lowest `eval_loss` | same | same | `load_best_model_at_end` |
| Generation probe | 100 valid rows per eval | same | same | logs exact/equivalent match next to the loss (`probe_*` columns in the CSV) |
| General chat mix | ~7% | ~7% | ~7% | limits forgetting of plain English; see below |
| max_length | 512 | 512 | 512 | shelp rows are < 200 tokens; general rows fill up to 512 |
| Precision on a T4 | **fp32**, eager attention | fp16 AMP, fp32 weights | fp16 AMP, fp32 weights | the T4 has no bf16; Gemma 3 overflows fp16 (NaN loss), as in v1 |
| Loss | answer only | same | same | completion-only, as v1 |
| Time limit | 540 min of training | same | same | leaves time for merge, GGUF and eval inside Kaggle's 12 h |

**General chat rows.** About 7% of the training rows come from Hugging Face's smoltalk family,
formatted with the model's own chat template and **without** the shelp system prompt:
`HuggingFaceTB/everyday-conversations-llama3.1-2k` (card license: Apache-2.0) and the
`smol-magpie-ultra` subset of `HuggingFaceTB/smoltalk` (its card has no license field; the
card's *License* section states Smol-Magpie-Ultra is Apache 2.0). The notebook checks the license
at run time and skips a source it can't confirm. If nothing loads, training continues without
the mix and `-run-info.json` → `general_mix` says why. These rows are only used for training,
never for validation or the eval.

**Tokenizer: the v1 Gemma bug can't ship again.** The merged model is saved *without*
re-saving the tokenizer; the original tokenizer files are copied from the base model.
Cell 14 opens both GGUFs and fails the run unless `<start_of_turn>`/`<end_of_turn>` (Gemma) or
`<|im_start|>`/`<|im_end|>` (ChatML) are CONTROL tokens. (Tested: a v1-style re-saved Gemma
tokenizer gives NORMAL there, the v2 way gives CONTROL.)

## 1. Once: Kaggle CLI and credentials

```bash
python3 -m venv training/.cache/kaggle-venv
training/.cache/kaggle-venv/bin/pip install kaggle==2.2.5 six    # 2.2.5 needs six but doesn't declare it
```

Then **one** of:

- `training/.cache/kaggle-venv/bin/kaggle auth login` (browser sign-in, stored in `~/.kaggle/credentials.json`), or
- kaggle.com → *Settings* → *API* → *Create New Token*:
  a downloaded `kaggle.json` goes to `~/.kaggle/kaggle.json` (`chmod 600`);
  a shown token (`KGAT_…`) goes to `~/.kaggle/access_token` (`chmod 600`) or `export KAGGLE_API_TOKEN=…`.

Check with `training/.cache/kaggle-venv/bin/kaggle config view`. Your account must be
phone-verified (guide 01), or GPU and internet are refused.

**Gemma, once (g270 only).** The run tries three sources in order: Hugging Face with the
`HF_TOKEN` secret, then the **Kaggle Models** copy (`google/gemma-3/transformers/gemma-3-270m-it/1`,
attached via `model_sources`), then the ungated mirror `unsloth/gemma-3-270m-it` (same files).
So a version run never *needs* a secret. To use the official copies:
- Kaggle Models: open https://www.kaggle.com/models/google/gemma-3 and accept the license once.
  If you'd rather not, push with `SHELP_KAGGLE_GEMMA=0` (the mirror is then used).
- Hugging Face: secrets are attached per notebook in the editor. After the first push, open
  the notebook once on kaggle.com → *Add-ons* → *Secrets* → tick `HF_TOKEN`. Later version runs
  of the same notebook keep it. Which source was used is printed in cell 5 and stored as
  `base_source` in `-run-info.json`.

## 2. Build the data zip

The v2 dataset work writes `training/upload/shelp-data-v2.zip` (see `dataset/v2/README.md`).
The notebook expects the v1 layout (`shelp_data_manifest.json`, `prompt_format.py`,
`variants/<slug>/{train,valid,test}.jsonl`, `rows/{valid,test}.jsonl` with `family` and
`alternatives`), and uses `equivalence.py` from the zip if it's there.

## 3. Run

```bash
training/kaggle/run_v2.sh g270            # main model, ~2-5 h
training/kaggle/run_v2.sh s135 --skip-data
```

What it prints, step by step:
- **(a)** creates the private dataset `<you>/shelp-data-v2`, or a new version of it. Skipped
  if the zip's SHA-256 matches the last upload (`training/.cache/kaggle/dataset.sha256`).
- **(b)** `kaggle kernels push` of `training/notebooks/v2/shelp_<key>_v2_train.ipynb` with
  `training/kaggle/<key>/kernel-metadata.json` (username filled in): private notebook
  `<you>/shelp-<key>-v2-train`, GPU T4 (`machine_shape: NvidiaTeslaT4`), internet on. A push
  **is** a version run (Save & Run All).
- **(c)** `kaggle kernels status` every 2 minutes until `COMPLETE` (or `ERROR`). Ctrl-C is safe:
  the run continues on Kaggle; resume with `run_v2.sh g270 --fetch`.
- **(d)** `kaggle kernels output` into `models/shelp-<key>/v2/` (gitignored), the run log as
  `kaggle-run.log`, then a summary: the GGUF hash against `-run-info.json`, the tokenizer
  check, and the held-out test score.

`--no-wait` pushes and exits. To watch on the web: `https://www.kaggle.com/code/<you>/shelp-g270-v2-train`.

## 4. What to check in the outputs

`models/shelp-g270/v2/`:

| File | Check |
|---|---|
| `shelp-g270-v2-run-info.json` | `gguf_check`: markers `CONTROL`; `sanity_check.format_ok` ≥ 7 of 10; `general_mix.rows` > 0; `base_source` |
| `shelp-g270-v2-train-log.csv`, `-loss.png` | validation loss falls then flattens; `probe_equiv_pct` rises. If validation loss rises from the first eval, LR is too high |
| `shelp-g270-v2-eval.json` | the held-out test families score (below) |
| `shelp-g270-v2.gguf` | Q8_0, the file to install (~292 MB g270, ~145 MB s135) |
| `-f16.gguf`, `-hf.zip`, `-lora.zip`, `-eval-rows.jsonl` | reference copies, adapter alone, every answer |

Key numbers in `-eval.json`: `equiv_match_pct` (command right, counting the row's
`alternatives`) on **test families the model never trained on**, `safety_acc_pct`,
`unsafe_as_safe` (should stay near 0), `format_ok_pct` (should be ~100), and `common` vs
`not_common`. `equivalence_method` says whether the shared `equivalence.py` or the notebook's
built-in normalised match was used. The built-in one is stricter (same command or an
alternative after whitespace / short-flag-order normalisation), so it can only under-count.

## 5. Install and compare with v1

```bash
# v2 next to v1, under its own tag (v1 stays shelp:g270)
TAG=shelp:g270-v2 training/scripts/install_in_ollama.sh g270 models/shelp-g270/v2/shelp-g270-v2.gguf
ollama run shelp:g270-v2
```

Then score both on the same rows with the v2 eval (see `eval/README.md`, v2 section from
the eval work), for example the v2 test rows
`dataset/v2/data/variants/shelp-g270/rows/test.jsonl`, with `--models shelp:g270 shelp:g270-v2`.
Compare:

1. **Held-out families, model alone:** v1 got 4% on unseen tasks. This is the number v2 exists for.
2. **Paraphrases / common set:** v2 should not drop much below v1 (v1 test 69.7% on paraphrases).
3. **Safety:** `unsafe_as_safe` and "dangerous commands labelled safe" must not get worse (v1: 0 of 54).
4. **Speed/size:** the same architecture and Q8_0, so latency and RAM should match v1.

Rule of thumb: if g270 v2 is not clearly better than v1 on held-out families, run the
fallback `training/kaggle/run_v2.sh q500` and compare the same way. (q500 has no
Modelfile in `models/` yet: copy `models/shelp-s135/Modelfile`, it is the same ChatML
layout, and point `FROM` at the q500 GGUF.)

## 6. When a run fails

`run_v2.sh` downloads `kaggle-run.log`. Search it for `RuntimeError`; every check in the
notebook raises one with a plain-words message.

| Message | Fix |
|---|---|
| `shelp-data-v2 not found` | dataset not attached or not ready yet: run again (the upload is skipped) |
| `this is v1 data` | the zip is the v1 one; rebuild with the v2 packer |
| `Could not get the base model` | g270: accept the Gemma license on Kaggle, or attach `HF_TOKEN`; the mirror needs internet |
| `chat markers are not CONTROL tokens` | do not ship that GGUF; the tokenizer files in the base folder are wrong. Report it |
| `merged model answers differently` | merge problem; keep `-lora.zip`, report it |
| `only N/10 answers have the three-line format` | training failed to learn the format (look at the loss CSV) |
| push: `not valid` / `could not be resolved` | dataset still processing (wait a minute), or Gemma license not accepted (`SHELP_KAGGLE_GEMMA=0`) |

## Test it on your laptop first (optional)

```bash
training/.cache/venv/bin/pip install peft==0.22.0 trl==1.20.0 datasets==5.2.0 accelerate==1.16.0 matplotlib
training/.cache/venv/bin/python training/scripts/smoke_test_v2.py s135 g270
```

Runs every notebook cell on the CPU with 2 training steps on a tiny slice (a fake v2 zip made
from v1 data if the real one isn't there), including merge, GGUF conversion and the CONTROL
check. About 2 minutes per model. Outputs in `training/.cache/smoke-v2/`.
