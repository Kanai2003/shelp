# 10 · shelp-dataset-v3: LoRA run on Kaggle

Trains Gemma 3 270M (LoRA) on **shelp-dataset-v3**: 300,000 rows for Debian/Ubuntu, Arch, Fedora/RHEL,
openSUSE, Alpine and macOS ([dataset/v3/README.md](../../dataset/v3/README.md)).
Notebook: [`notebooks/v3/shelp_g270_lora_v3.ipynb`](../notebooks/v3/shelp_g270_lora_v3.ipynb)
(source of truth: the `.py` next to it; rebuild the `.ipynb` with
`python3 training/scripts/py_to_ipynb.py training/notebooks/v3/shelp_g270_lora_v3.py`).

It is the v2 notebook with the v3 data and scores per system. The token, the settings and the output files work
as in [guide 09](09-v2-dataset-kaggle.md), with these differences:

1. **Data.** Build the zip with `python3 dataset/v3/make.py`. It lands in
   `dataset/v3/data/shelp-dataset-v3.zip` (21 MB). Upload it as a **private** Kaggle dataset named `shelp-dataset-v3`.
2. **Input.** Attach `shelp-dataset-v3` to the notebook.
3. **Time.** One pass over 300,000 rows is about 4,700 steps at batch 64, a third more than v2. Training stops by
   itself after 8 hours; the rows are shuffled, so a shorter run still sees every system. For a quick first run set
   `TRAIN_FILE="train_small.jsonl"` in cell 1 (60,000 rows).
4. **Scores.** `eval_results.json` has every test file per system. `test_systems` shows whether the model picks the
   right package manager. v2 and v3 scores can't be compared: the test files differ.

This notebook has not been run on Kaggle yet. Its scoring is tested without a model by
`python3 training/scripts/check_scoring_v3.py`.

A v3 model also needs a change in the app, because shelp 0.2.3 sends `os: debian` on every Linux:
[dataset/v3/APP_CHANGES.md](../../dataset/v3/APP_CHANGES.md).
