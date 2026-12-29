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
   The notebook needs `train.jsonl` in one piece, not split into parts.
2. **Input.** Attach `shelp-dataset-v3` to the notebook.
3. **Time.** One pass over 300,000 rows is about 4,700 steps at batch 64, a third more than v2. Training stops by
   itself after 8 hours; the rows are shuffled, so a shorter run still sees every system. For a quick first run set
   `TRAIN_FILE="train_small.jsonl"` in cell 1 (60,000 rows).
4. **Scores.** `eval_results.json` has every test file per system. `test_systems` shows whether the model picks the
   right package manager. v2 and v3 scores can't be compared: the test files differ.

5. **After training.** If scoring or the GGUF export fails, the run goes on and keeps the trained model. The last log line then
   says `DONE WITH PROBLEMS`, and `PROBLEMS.txt` in the output lists them. A clean run ends with `done`.
   llama.cpp is pinned to the version that the test run used (`LLAMA_CPP_COMMIT` in cell 13).

About 1.3% of the requests end in a space, a leftover of how the wordings are generated. Gemma's chat template removes it, so the notebook does
too, and it compares all of those rows with the real template before training starts.

A short test run (128 rows, no GPU) went through every step on Kaggle on December 28, 2026. The full run finished the same day: see
[EVALUATION.md](../../docs/EVALUATION.md) for its scores next to v2 and v4.
`python3 training/scripts/check_scoring_v3.py` tests the scoring and the prompts without a model.

A model trained this way needs shelp 0.3.0 or newer: 0.2.3 sent `os: debian` on every Linux. What changed in the app:
[dataset/v3/APP_CHANGES.md](../../dataset/v3/APP_CHANGES.md). The released model, g270-v4, learned from v2 and v3 together:
[notebooks/v4](../notebooks/v4/README.md).
