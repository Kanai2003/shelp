# 09 · shelp-dataset-v2: first LoRA run on Kaggle (click-through)

Trains `shelp:g270` v2 (LoRA on Gemma 3 270M) on the **shelp-dataset-v2** bundle
(223k training rows, family-held-out valid/test splits, options, edge cases).
Notebook: [`notebooks/v2/shelp_g270_lora_v2.ipynb`](../notebooks/v2/shelp_g270_lora_v2.ipynb)
(source of truth: the `.py` next to it; rebuild the `.ipynb` with
`python3 training/scripts/py_to_ipynb.py training/notebooks/v2/shelp_g270_lora_v2.py`).

This is separate from the `dataset/v2/` pipeline and its `shelp-data-v2.zip`.

## How the notebook gets Gemma (same as v1)

Exactly as `notebooks/shelp_g270_train.ipynb`, which trained `shelp:g270` v1:

- the token comes from the Kaggle secret **`HF_TOKEN`** via `kaggle_secrets.UserSecretsClient`;
- `whoami` + `auth_check` on `google/gemma-3-270m-it` before anything large is downloaded;
- `AutoTokenizer.from_pretrained("google/gemma-3-270m-it", token=HF_TOKEN)` and
  `AutoModelForCausalLM.from_pretrained(..., token=HF_TOKEN, dtype=float32, attn_implementation="eager")`,
  straight from huggingface.co. **No Kaggle model input is needed**;
- same library pins as v1 (`transformers==5.27.1`, `accelerate==1.16.0`) plus `peft==0.22.0`;
- one GPU (`CUDA_VISIBLE_DEVICES=0`), as v1.

The old notebook's `401` came from its silent fallback: when the secret was not readable it went on
with no token, so the first download (the tokenizer) was anonymous and Gemma's gate answered 401.
The new notebook stops right away with a clear message instead.

It also fixes the v1 GGUF tokenizer bug inside the notebook: Gemma's original tokenizer files go
into the merged model before conversion, and the run fails if `<start_of_turn>` / `<end_of_turn>`
aren't control tokens in the GGUF. You don't need `fix_gemma_gguf_tokenizer.py` for v2.

## Files

| Where | What | In git |
|---|---|---|
| `dataset/v2/shelp-dataset-v2/` | the unzipped bundle (209 MB): data, `families.jsonl`, `lookup.jsonl`, `source/`, docs | no |
| `training/upload/shelp-dataset-v2-kaggle.zip` | upload zip (32 MB): `train`, `train_small`, `valid`, `test`, `test_paraphrase`, `test_tldr`, `test_regression`, `stats.json` | no |
| `training/scripts/pack_v2_kaggle.py` | rebuilds that zip, checks row counts against `stats.json` | yes |
| `training/notebooks/v2/shelp_g270_lora_v2.{py,ipynb}` | the notebook | yes |

The full `shelp-dataset-v2.zip` (33 MB) works as the Kaggle dataset too: the notebook searches
`/kaggle/input` for the folder that has `train.jsonl`, `valid.jsonl`, `test.jsonl` and
`test_regression.jsonl`, and checks every row count against `stats.json`.

## Steps

1. **Dataset** (skip if `shelp-dataset-v2` is already on Kaggle). kaggle.com > *Create* >
   *New Dataset* > drop `training/upload/shelp-dataset-v2-kaggle.zip` > title `shelp-dataset-v2` >
   keep it **Private** > *Create*. Wait until it shows the files.
2. **Notebook**. kaggle.com > *Create* > *New Notebook* > *File* > *Import Notebook* >
   `training/notebooks/v2/shelp_g270_lora_v2.ipynb`.
3. **Input**. Right panel > *Input* > *+ Add Input* > *Your Work* > *Datasets* > `shelp-dataset-v2` > *Add*.
   No model input.
4. **Settings** (right panel > *Session options*): *Accelerator* **GPU T4 x2**; *Internet* **On**
   (needs a phone-verified account); *Persistence* doesn't matter.
5. **Secret**. *Add-ons* > *Secrets*: switch **`HF_TOKEN`** on for *this* notebook. Secrets are
   attached per notebook: having it in your account isn't enough.
6. **Optional 2-minute check**: run cells 1 to 6 interactively. Cell 5 should print
   `Hugging Face account: ...` and `OK: https://huggingface.co/google/gemma-3-270m-it is reachable (gated: access granted)`,
   cell 6 `chat template ok`. Then stop the session (the power icon) so it doesn't use GPU hours.
7. **Run**. *Save Version* (top right) > *Save & Run All (Commit)* > *Save*. You can close the
   browser. The run trains on all 223k rows (1 epoch, about 3,500 steps at batch 64), stops early
   when the held-out valid loss stops improving, or after 8 hours, whichever is first; then merges,
   evaluates, converts to GGUF. Expect roughly 4–8 hours on one T4.
   For a faster first pass, set `TRAIN_FILE="train_small.jsonl"` in cell 1 before saving (40k rows, about 1–1.5 h).
8. **Results**. Your notebook > *Versions* > the run > *Output*: download
   `shelp-g270-v2-q8_0.gguf`, `Modelfile`, `eval_results.json`, `failures.csv`, `train_log.json`.
   On the laptop: put the GGUF and Modelfile in one folder (e.g. `models/shelp-g270/v2/`), then
   `ollama create shelp:g270-v2 -f Modelfile` and `ollama run shelp:g270-v2 "kill whatever is running on port 3000"`.

If the run stops in cell 5, the log says why: secret not switched on, token rejected, or Gemma's
terms not accepted for that Hugging Face account.

## Local smoke test (CPU, optional)

Runs every cell in ~5 minutes with a cached copy of the base model (no token needed):

```bash
SNAP=$(echo ~/.cache/huggingface/hub/models--unsloth--gemma-3-270m-it/snapshots/*)
mkdir -p /tmp/shelp-smoke && cd /tmp/shelp-smoke
SHELP_SKIP_INSTALL=1 SHELP_ALLOW_CPU=1 SHELP_MODEL=$SNAP HF_HUB_OFFLINE=1 \
SHELP_DATA=~/Dev/projects/SHELP/dataset/v2/shelp-dataset-v2 SHELP_TRAIN_LIMIT=200 SHELP_MAX_STEPS=2 \
SHELP_EVAL_ROWS=4 SHELP_LLAMA_CPP=~/Dev/projects/SHELP/training/.cache/llama.cpp \
~/Dev/projects/SHELP/training/.cache/venv/bin/python ~/Dev/projects/SHELP/training/notebooks/v2/shelp_g270_lora_v2.py
```

None of the `SHELP_*` variables are set on Kaggle.
