# shelp g270-v4: the training run

`shelp_g270_train_v4.ipynb` is the notebook that ran on Kaggle (GPU T4 x2, private). It mixes
shelp-dataset-v2 (many kinds of task, Debian and macOS) with shelp-dataset-v3 (six systems),
tries six ways to train on short runs, gives the best two a full run each and scores them next
to v2 and v3 with the same tests.

| File | What it is |
|---|---|
| `shelp_g270_train_v4.ipynb` | the notebook, ready to import |
| `make_notebook.py` | builds it from the files below: `python3 make_notebook.py full shelp_g270_train_v4.ipynb` |
| `mix.py` | builds the training mix and the dev set; keeps every test request out of the training rows |
| `train.py` | one training run (full or LoRA), keeps the best step on the dev set |
| `gen.py`, `score.py`, `report4.py` | answers, scoring and the report |
| `dev_words.json` | new wordings used for the dev set |

Attach four inputs: the v2 and v3 datasets (guides [09](../../guides/09-v2-dataset-kaggle.md) and
[10](../../guides/10-v3-dataset-kaggle.md)) and the outputs of the v2 and v3 training notebooks.
It needs the `HF_TOKEN` secret, for an account that has accepted the Gemma terms. The blind test,
422 everyday requests written after both datasets, is in
[eval/blind/blind_test.jsonl](../../../eval/blind/blind_test.jsonl).

**For the next run:** the check during training (`answers` in `train.py`) asks the model with PyTorch's `sdpa`
attention. On a T4 with left padding that spoils the first word of about 15% of the answers (192 of 1,284 for
one model, 0 with `eager`), so the scores printed during training are too low and jump about. The tests at the
end use `eager`. Set `attn_implementation="eager"` for the check too before you compare steps by it.
