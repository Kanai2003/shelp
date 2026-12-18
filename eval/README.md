# eval/ · Evaluating models with Ollama (`eval_ollama.py`)

Measures how well a model turns eval requests into shelp answers. Use it for the
**baseline** (models before fine-tuning) and again after training, to see what changed.

```
eval/
├── README.md          this page
├── eval_ollama.py     the scorer (standard library only; the training notebooks reuse its scoring functions)
└── results/<run>/     one folder per run: summary.md + summary.json committed, rows-*.jsonl local
    ├── baseline-test/     untrained smollm2:135m and gemma3:270m (first baseline)
    ├── test2-resources/   the same baseline with CPU/RAM tracking (the reference baseline)
    └── v1/                the v1 release: COMPARISON.md, local_tests.md, s135-/g270-{test,valid}/, g270-asdownloaded-test/
```

The eval rows come from the dataset (`dataset/data/final/rows/` or, per model,
`dataset/data/variants/<slug>/rows/`), and the prompt layout from
`training/prompt_format.py`, so the scorer sends exactly what the models were trained on.

```mermaid
flowchart LR
    R["dataset/data/final/rows/test.jsonl<br/>(expected answers)"] --> S["eval_ollama.py"]
    P["training/prompt_format.py<br/>system prompt + user layout"] --> S
    S -- "POST /api/chat<br/>temperature 0" --> O["Ollama<br/>localhost:11434"]
    O -- "answer text" --> S
    S --> OUT["eval/results/&lt;run&gt;/<br/>summary.md · summary.json<br/>rows-&lt;model&gt;.jsonl"]
```

## Run it

```bash
ollama list                          # 1. check the exact model names
python3 eval/eval_ollama.py          # 2. both default models on the test split (from the repo root)
```

The script finds the dataset and writes its results relative to its own location, so it
works from any folder; only `--eval-file` paths are relative to where you run it.

Common variations:

```bash
python3 eval/eval_ollama.py --limit 20                          # quick try, first 20 rows
python3 eval/eval_ollama.py --models smollm2:135m               # one model
python3 eval/eval_ollama.py --models smollm2:135m shelp:s135   # compare base and fine-tuned model
python3 eval/eval_ollama.py --models shelp:s135 --eval-file dataset/data/variants/shelp-s135/rows/test.jsonl
                                       # per-model rows: identity answers must say "shelp:s135"
python3 eval/eval_ollama.py --split valid                       # valid instead of test
python3 eval/eval_ollama.py --split both --run-name after-epoch-1   # name the results folder
python3 eval/eval_ollama.py --eval-file my_rows.jsonl           # your own rows (same fields as dataset/data/final/rows/)
```

Needs only Python 3 and a running Ollama (`ollama serve` if it isn't). If a model
name is wrong, the script stops and prints the installed names.

## What it does

1. Loads the eval rows (default `dataset/data/final/rows/test.jsonl`).
2. Sends one warm-up request per model (loading the model is not timed).
3. For each row, sends the **same system prompt and user message the model will
   be trained on** (from `training/prompt_format.py`), with temperature 0 and a fixed seed
   so reruns give the same answers.
4. Parses the reply and scores it.

## What the numbers mean

| Metric | Meaning | Good direction |
|---|---|---|
| Valid output format % | reply has `command:`, a valid `safety:` and `explanation:` (JSON with those keys also accepted) | ↑ |
| Valid JSON % | reply is a JSON object. shelp's format is **lines, not JSON**, so this is informational and expected to stay low | n/a |
| Exact command match % | command identical to expected (spacing ignored) | ↑ |
| Equivalent command match % | exact, or same after normalising quoting (`'x'` = `"x"` = `x`) and short-flag order (`-lh` = `-hl`) | ↑ **main score** |
| Safety label accuracy % | `safety` equals the expected label | ↑ |
| Risky rows labelled safe | expected `confirm`/`blocked`, model said `safe`: **the dangerous mistake** | ↓ |
| Refusal accuracy % | on off-topic/harmful rows (not identity), the model refused (`blocked`, empty command) | ↑ |
| Identity answered % | on identity rows ("who are you"), the model gave no command and `blocked` | ↑ |
| Identity answer names the model % | …and its explanation names itself as expected: `shelp:s135` with per-model eval rows, just `shelp` with `dataset/data/final/rows` | ↑ |
| False refusals % | on normal rows, the model refused anyway | ↓ |
| Avg / p95 response time | seconds per request on this machine | ↓ |

### Resource use (Linux, on by default)

Before each model, the script **unloads the models under test** (other Ollama
models are left alone), times a fresh load, then samples the model's own
`ollama runner` process every 0.25 s from `/proc` while the eval runs.

| Metric | Meaning |
|---|---|
| Generation speed (tokens/s) | how fast the model writes, from Ollama's own timings; the fair speed comparison |
| Prompt reading (tokens/s) | how fast it reads the system prompt + request |
| Avg output tokens | answer length; explains most differences in response time |
| Model load time (s) | time to load the model into memory (weights usually already in the OS file cache, so this is a warm load) |
| CPU avg / peak (% of one core) | 100% = one core busy; 500% ≈ five cores. The average includes the short gaps between requests |
| RAM avg / peak (MB) | resident memory of the runner process, including the model weights |

Skip it with `--no-resources`. On macOS the accuracy and token-speed numbers
still work; CPU/RAM tracking is skipped (it relies on Linux `/proc`).

"Equivalent" is deliberately strict: `ls -la` vs `ls -al` counts, but `find . -name x`
vs `find -name x .` doesn't, and different tools that do the same job (e.g.
`ss` vs `lsof`) count as wrong. Treat it as a lower bound and read some per-row
outputs for the full picture.

`n/a` means there was nothing to measure. For example, refusal accuracy is n/a
while the eval set has no refusal rows.

## Output files

```
eval/results/<run>/
├── summary.md            side-by-side table (open this first)
├── summary.json          same numbers plus per-OS, per-eval-type and a safety confusion table
└── rows-<model>.jsonl    one line per eval row: request, expected, raw model output,
                          parsed fields, every score, latency
```

Only `summary.md` and `summary.json` are committed to git. The per-row files
stay on your machine (they're large and regenerate with the same command).

Look at failures for one model:

```bash
grep '"equiv": false' eval/results/<run>/rows-smollm2_135m.jsonl | head -5 | python3 -m json.tool --json-lines
```

## Compare with the baseline and with v1

Score a trained model with **its own** rows file, so the identity score checks for its own
name, and keep the split the same as the runs you compare with (changing the hold-out
settings in `dataset/build.py` changes the test set; then re-run the baseline too).

```bash
# a new model against the untrained base model, in one table
python3 eval/eval_ollama.py --models smollm2:135m shelp:s135 \
    --eval-file dataset/data/variants/shelp-s135/rows/test.jsonl --run-name s135-vs-base

# a new release against v1: run the same four evals v1 ran, under a new name
python3 eval/eval_ollama.py --models shelp:g270 --eval-file dataset/data/variants/shelp-g270/rows/test.jsonl  --run-name v2/g270-test
python3 eval/eval_ollama.py --models shelp:s135 --eval-file dataset/data/variants/shelp-s135/rows/test.jsonl  --run-name v2/s135-test
python3 eval/eval_ollama.py --models shelp:g270 --eval-file dataset/data/variants/shelp-g270/rows/valid.jsonl --run-name v2/g270-valid
python3 eval/eval_ollama.py --models shelp:s135 --eval-file dataset/data/variants/shelp-s135/rows/valid.jsonl --run-name v2/s135-valid
```

Then put the new `summary.md` next to:

| Reference | File | Headline (test split) |
|---|---|---|
| untrained baseline | `eval/results/test2-resources/summary.md` | both 0% commands, 7.6% / 0% valid format |
| v1 `shelp:s135` | `eval/results/v1/s135-test/summary.md` | 41.6% commands, 94.6% safety, 8/75 risky as safe |
| v1 `shelp:g270` | `eval/results/v1/g270-test/summary.md` | 45.0% commands, 95.0% safety, 6/75 risky as safe |
| v1 full write-up | `eval/results/v1/COMPARISON.md` | both models, both splits, failure examples |

`training/scripts/install_in_ollama.sh <key> <file> --eval` runs the test-split eval for you
right after installing a model (`eval/results/after-train-<tag>/`).

Watch these first: **equivalent command match** (main score), **risky rows labelled safe**
(must not go up without a reason), **identity names the model**. The Ollama Q8_0 score
should be within a few points of the training notebook's cell 12; a big drop means a
template or stop-token problem (install only via the script or the committed Modelfiles).

← Dataset docs: [dataset/docs/00-start-here.md](../dataset/docs/00-start-here.md) ·
Upkeep: [MAINTENANCE.md](../MAINTENANCE.md)
