# 09 · Evaluating models with Ollama

The scorer and its results moved out of `dataset/` into their own folder at the repository
root:

- the script: `eval/eval_ollama.py` (run from the repo root: `python3 eval/eval_ollama.py`)
- the results: `eval/results/<run>/` (baselines, and the v1 report in `eval/results/v1/COMPARISON.md`)
- how to run it, what every metric means and how to compare with the baseline and v1:
  **[eval/README.md](../../eval/README.md)**

It reads the eval rows this pipeline writes: `data/final/rows/{valid,test}.jsonl`, and per
model `data/variants/<slug>/rows/{valid,test}.jsonl` (see [10](10-variants.md)).

← Back to [00 · Start here](00-start-here.md)
