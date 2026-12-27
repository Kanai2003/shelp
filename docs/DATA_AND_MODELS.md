# Data and model files: where they live

Git holds only **code, scripts, notebooks and docs**. Generated datasets and model weights
are never committed: they are large, they can be rebuilt, and GitHub rejects files over 100 MB.

| What | Kept in git? | Where it lives | How to get it |
|---|---|---|---|
| Dataset seeds, build/validate/split scripts | yes | `dataset/v1/`, `dataset/v2/`, `dataset/v3/` | (in the repo) |
| Generated datasets (`dataset/v1/data/`, `dataset/v2/data/`, `dataset/v2/shelp-dataset-v2/`, `dataset/v3/data/`, `*.jsonl`, splits, the Kaggle zip) | **no** | your Kaggle dataset `<you>/shelp-data` | rebuild, or `fetch_from_kaggle.sh data` |
| Training notebooks and guides | yes | `training/` | (in the repo) |
| Trained models (GGUF, HF weights, LoRA) | **no** | Kaggle notebook outputs; GitHub Release assets | `fetch_from_kaggle.sh model`, or the release page |
| `.deb` / `.pkg` packages | **no** | GitHub Releases | the release page |
| Eval summaries (`summary.md`, `summary.json`) | yes (small) | `eval/results/` | (in the repo); per-row outputs stay local |

The ignore rules are in [`.gitignore`](../.gitignore) ("Generated datasets", "Model weights").

## Rebuild the dataset locally (no download needed)

v1:

```bash
cd dataset/v1 && python3 build.py && python3 prepare.py && python3 make_variants.py
python3 check_ready.py                 # verifies against dataset/v1/DATASET_MANIFEST.json
python3 ../../training/scripts/pack_dataset.py   # -> training/upload/shelp-data.zip (for Kaggle)
```

The build is deterministic: `DATASET_MANIFEST.json` (committed) pins the SHA-256 of every
output, so a rebuild either matches exactly or `check_ready.py` says what differs.

v2 and v3 have one command each: `python3 dataset/v2/make.py` ([README](../dataset/v2/README.md)) and
`python3 dataset/v3/make.py` ([README](../dataset/v3/README.md)).

## Fetch from Kaggle instead

One-time setup (Kaggle CLI in a local venv, plus a login):

```bash
python3 -m venv training/.cache/kaggle-venv
training/.cache/kaggle-venv/bin/pip install kaggle six
# Kaggle > Settings > API > "Create New Token" -> save as ~/.kaggle/kaggle.json, then:
chmod 600 ~/.kaggle/kaggle.json
```

Then:

```bash
# the packed dataset you uploaded for training (guide 02) -> dataset/v1/data/kaggle/shelp-data/
training/scripts/fetch_from_kaggle.sh data --dataset <kaggle-user>/shelp-data

# the outputs of a finished training run (GGUF, eval JSON, loss log) -> models/shelp-g270/kaggle/
training/scripts/fetch_from_kaggle.sh model g270 --kernel <kaggle-user>/<notebook-slug>
# ...and put the Q8 GGUF where the Modelfile expects it:
training/scripts/fetch_from_kaggle.sh model g270 --kernel <kaggle-user>/<notebook-slug> --for-ollama
```

`<notebook-slug>` is the last part of the notebook's Kaggle URL
(`kaggle.com/code/<kaggle-user>/<notebook-slug>`). v1 Gemma GGUFs straight from Kaggle need
the tokenizer fix first: `training/scripts/fix_gemma_gguf_tokenizer.py` (guide 06).

## Models from the GitHub Release

The released, already-fixed model files are attached to the release as `shelp-g270.gguf`
and `shelp-s135.gguf`, with `SHA256SUMS`. While the repository is private, download them
from the release page while signed in (or `gh release download v0.1.0 -p '*.gguf' -p SHA256SUMS`),
then check them with `sha256sum -c SHA256SUMS --ignore-missing`. Once the project is public,
`models/download.sh` does this without a login.
