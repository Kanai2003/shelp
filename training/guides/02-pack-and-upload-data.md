# 02 · Pack and upload the data

The notebook needs the per-model training files from `dataset/v1/data/variants/`. You pack
them into one small zip (about 1.5 MB) and upload it to Kaggle once. You only upload it
again when the dataset changes.

## A. On your laptop: make the zip

In a terminal, from the repository root (`SHELP/`):

```bash
cd dataset/v1
python3 build.py && python3 validate.py && python3 prepare.py && python3 make_variants.py
cd ..
python3 training/scripts/pack_dataset.py
```

- The first line rebuilds the data from the seeds and makes the per-model copies. If you
  haven't changed any seeds you can skip it: `pack_dataset.py` refuses to pack stale
  data and tells you what to run.
- Output: `wrote training/upload/shelp-data.zip (1.5 MB, 15 files, dataset commit b2d5dad)`.
  The commit id is stored inside the zip, so every trained model can be traced back to
  the exact data it learned from (the notebook copies it into
  `hf/shelp_training_info.json`).

### What's inside the zip, and what each part is for

```
shelp-data.zip
├── shelp_data_manifest.json        fingerprints (SHA-256) of every file + dataset commit
├── prompt_format.py                the system prompt and the request/answer layout (from training/)
├── eval_ollama.py                  our scorer (from eval/)
└── variants/
    ├── shelp-s135/                 everything for the SmolLM2 model
    │   ├── manifest.json           which model this folder is for, row counts, hashes
    │   ├── train.jsonl             16,048 training examples   (chat format)
    │   ├── valid.jsonl                205 validation examples (chat format)
    │   ├── test.jsonl                 280 test examples       (chat format)
    │   └── rows/
    │       ├── valid.jsonl            205 validation rows     (plain fields)
    │       └── test.jsonl             280 test rows           (plain fields)
    └── shelp-g270/                 the same, for the Gemma model
        └── … same files …
```

**The top-level files**

| File | What it is | Used by the notebook? |
|---|---|---|
| `shelp_data_manifest.json` | a list of every other file with its SHA-256 fingerprint, plus the git commit of the dataset it was packed from | **yes**, cell 4: it finds the data by looking for this file, then re-computes every fingerprint. A half-finished upload or a mix of old and new files stops the notebook right there |
| `prompt_format.py` | `training/prompt_format.py`: the shared system prompt and the `os / shell / request` layout. The shelp app uses the same layout (`app/src/prompt.rs`), so training and real use match exactly | **yes**: cells 8, 12 and 13 build their questions with it |
| `eval_ollama.py` | the scorer, `eval/eval_ollama.py` (command match, safety, refusals, identity) | **yes**, cell 12: only its scoring functions. The Ollama part isn't used on Kaggle, so scores in the notebook and on your laptop are computed the same way |

**One folder per model: `variants/shelp-s135/` and `variants/shelp-g270/`**

Both folders hold the same examples. They differ in two ways:

1. **The model's name** is filled into the identity answers: "I'm **shelp:s135**…" in one,
   "I'm **shelp:g270**…" in the other.
2. **The chat layout.** SmolLM2 gets a separate system message. Gemma has no system role,
   so the system prompt sits at the top of the user message, the way Gemma's own template
   expects.

Each notebook reads **only its own folder**: the s135 notebook never opens `shelp-g270/`,
and the other way round. Both are in one zip so you upload once.

| File in the folder | What it is | Used by the notebook? |
|---|---|---|
| `manifest.json` | model name, base model, chat layout, row counts, fingerprints | **yes**, cell 4: checks that the folder really belongs to the model the notebook is training |
| `train.jsonl` | the examples the model learns from | **yes**: cells 7, 9 and 10 (training) |
| `valid.jsonl` | examples held back to measure *Validation Loss* during training and to pick the best checkpoint | **yes**: cells 9 and 10 |
| `test.jsonl` | the final exam, never seen in training, in chat format | **lightly**, cell 12: it's loaded with the others, and its order is cross-checked against `rows/test.jsonl` so answers can't be matched to the wrong expected row |
| `rows/test.jsonl` | the same 280 test examples as plain fields (see below) | **yes**, cell 12: this is what the model's answers are scored against |
| `rows/valid.jsonl` | the 205 validation examples as plain fields | **no**: packed so you can score the valid split too (in cell 12, change both `"test"`s, `rows/test.jsonl` and `ds["test"]`, to `valid`), and to keep the folder identical to `dataset/v1/data/variants/` on your laptop |

**Why the `rows/` folder exists (two shapes of the same examples)**

`train/valid/test.jsonl` are in **chat format**, the shape the trainer needs. Each line is
a conversation, and the expected answer is one block of text (shortened example):

```json
{"prompt": [{"role": "system", "content": "You are shelp. …"},
            {"role": "user", "content": "os: macos\nshell: zsh\nrequest: show my ip"}],
 "completion": [{"role": "assistant",
                 "content": "command: ipconfig getifaddr en0\nsafety: safe\nexplanation: …"}]}
```

`rows/*.jsonl` hold **the same examples as separate fields**, the shape the scorer needs (same example):

```json
{"id": "eval-000123", "os": "macos", "shell": "zsh", "request": "show my ip",
 "command": "ipconfig getifaddr en0", "safety": "safe", "explanation": "…",
 "category": "network", "task": "network.local_ip", "eval_type": "paraphrase"}
```

To grade an answer, the scorer must compare the **command** on its own (with
quoting-insensitive matching), the **safety label** on its own, know whether the row is an
**identity** question (`category`), and report by **OS** and **eval type**. Those facts are
buried inside the chat text, or not in it at all, so the rows files carry them separately.
There are no `rows/train.jsonl`: training never needs the plain fields.

The `rows/` files in `shelp-s135/` and `shelp-g270/` are identical except for the model's
name in the identity explanations. That's what lets the identity score check that each
model names *itself*.

**In one sentence:** the trainer reads `train.jsonl` + `valid.jsonl`, the scorer reads
`rows/test.jsonl`, and the two manifests plus the two helper files make sure everything is
complete, matches, and is graded the same way as on your laptop.

## B. On Kaggle: create the dataset `shelp-data`

1. On **https://www.kaggle.com**, click **+ Create** (top left) → **New Dataset**. You can
   also go to **Datasets** in the left menu → **+ New Dataset**.
2. Drag **`training/upload/shelp-data.zip`** into the upload area, or click
   **Browse Files** and pick it.
3. **Dataset title:** `shelp-data`. Check that the URL ending also says `shelp-data`.
4. Leave visibility **Private**.
5. Click **Create**. Kaggle unpacks the zip; wait until processing finishes (a minute or
   so). The dataset page then shows the files, including the `variants` folder.

That's it. Both notebooks use this one dataset.

## C. Updating the data later

After changing seeds and running the commands in A again:

1. Open your **shelp-data** dataset page on Kaggle.
2. Click **New Version** (top right; sometimes under the **⋮** menu).
3. Remove the old files if offered, then upload the new `shelp-data.zip`.
4. Add a version note (for example, the dataset commit id) → **Create**.
5. In your notebook, the input panel shows when a newer dataset version exists. Click it
   (or remove and re-add the input) to switch to the new version.

The notebook's step 4 verifies every file. If it complains about a mismatch, the upload
is incomplete or mixes old and new files. Upload a fresh version.

## Colab instead?

Skip B. You upload `shelp-data.zip` directly in the notebook (guide 04, step 5).

Next: [03 · Train on Kaggle](03-train-on-kaggle.md) (or [04 · Colab](04-train-on-colab.md))
