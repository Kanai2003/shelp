# shelp training data

One folder per version. Each builds with Python only and gives the same bytes every time.
Git holds the hand-written tasks and the scripts; generated rows stay out of it
([docs/DATA_AND_MODELS.md](../docs/DATA_AND_MODELS.md)).

| Folder | Systems | Training rows | Used by | Build |
|---|---|---|---|---|
| [v1/](v1/README.md) | Debian/Ubuntu, macOS | 16,048 | `shelp:s135`, `shelp:g270` | `cd dataset/v1 && python3 build.py && python3 validate.py && python3 prepare.py && python3 make_variants.py` |
| [v2/](v2/README.md) | Debian/Ubuntu, macOS | 223,193 in the `shelp-dataset-v2` bundle | `shelp:g270-v2` (the default model) | `python3 dataset/v2/make.py`; for the bundle see below |
| [v3/](v3/README.md) | Debian/Ubuntu, Arch, Fedora/RHEL, openSUSE, Alpine, macOS | 300,000 | no model yet | `python3 dataset/v3/make.py` |

Later versions reuse earlier ones: v2 imports the v1 tasks (`v1/seeds/`) and v3 imports the v2 tasks, so keep all three folders.

## What is generated, and where

| Path | What |
|---|---|
| `v1/data/` | v1 rows and one copy per model; `v1/DATASET_MANIFEST.json` (in git) pins the hashes |
| `v2/data/`, `v2/catalog/`, `v2/splits.json` | output of the v2 pipeline |
| `v2/shelp-dataset-v2/` | the unzipped bundle that trained `shelp:g270-v2`. The scripts here do **not** rebuild it: keep a copy, or fetch it from your Kaggle dataset ([guide 09](../training/guides/09-v2-dataset-kaggle.md)) |
| `v3/data/` | v3 rows and the zip for Kaggle ([guide 10](../training/guides/10-v3-dataset-kaggle.md)) |

## Coming from an older checkout

v1 used to lie directly in `dataset/`, and the v2 bundle in `dataset/shelp-dataset-v2/`. Git moves its own files.
Move the generated ones yourself, once, from the repository root:

```bash
mv dataset/data dataset/v1/data
mv dataset/shelp-dataset-v2 dataset/v2/shelp-dataset-v2
```
