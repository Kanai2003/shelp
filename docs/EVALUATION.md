# Evaluation

How well each shelp model does, how it was trained, and where the numbers come from.

> [!IMPORTANT]
> **In the summary of v1 and v2, their numbers are not directly comparable.** They come from
> different datasets and different test splits (below). Compare models within one table column
> group, not across versions. The version 4 tables use the same questions for every model.

## Version 4: every model on the same tests

The same questions, asked to v2, v3 and v4 in the same way (greedy, full-precision model, no lookup
table). v2 gets `debian` on every Linux, as shelp 0.2 sent it. "Right" means one of the accepted
commands, with small differences in spelling ignored. v3 was trained but never released.

| Test | Questions | v2 | v3 | **v4** |
|---|---|---|---|---|
| **Blind test:** everyday requests written after both datasets, answers listed by hand ([file](../eval/blind/blind_test.jsonl)) | 422 | 44.3% | 60.4% | **76.3%** |
| Known failures of older models and core behaviour, six systems | 180 | 50.6% | 83.9% | **99.4%** |
| Tasks that need another command on each system | 658 | 13.4% | 65.5% | **77.2%** |
| Known tasks, new wordings | 3,093 | 27.7% | 59.6% | **79.3%** |
| New tasks: commands kept out of v3's and v4's training | 819 | 9.5% | 52.3% | **65.6%** |
| tldr-pages examples in the manual's wording, never trained | 434 | 4.8% | 3.5% | **6.5%** |
| v2's own tests (Debian and macOS) | 1,840 | 24.0% | 9.9% | **36.7%** |

Per system, over the first six rows: Debian/Ubuntu 74.3%, macOS 72.3%, Arch 72.1%, Fedora/RHEL 69.2%,
openSUSE 67.7%, Alpine 72.0%, a Linux it does not know 69.0%.

How the answers fail, over the same 5,606 questions, before shelp's guard and checks:

| | v2 | v3 | **v4** |
|---|---|---|---|
| Wrong answers that are risky commands | 1,229 | 700 | **387** |
| ... where the right answer was harmless | 440 | 212 | **110** |
| Risky commands labelled `safe` | 93 | 12 | **4** |
| A command where the right answer is "no command" (of 264) | 112 | 41 | **16** |

**The released file inside shelp.** The Q8_0 GGUF was run by shelp 0.3.0 over 5,220 of these requests. It gave the
same command as the full-precision model for 5,106 of them and scored the same (74.7% to 74.5% on the 4,912 that
both answered). After shelp's guard, no risky command was labelled `safe`. On the blind test shelp gets 77.3% right,
instant answers included.

- **v4 is better than v2 everywhere, and it still gets one everyday request in four wrong.** Some of
  those answers would delete the wrong thing, such as `git reset --hard HEAD` for "restore any files
  deleted since the last commit". They carry `confirm`, not `safe`, but read every command.
- **It barely knows tools that neither dataset covers** (the tldr row), and can mix up neighbours: "delete the
  pod web-1" gives a DigitalOcean command, not `kubectl`.
- The two v4 candidates were trained in one Kaggle run: from Google's Gemma 3 270M (this model) and from
  v2 (66.9% overall). The first one won every row of the table, so it is the release.

## Summary of v1 and v2

| Metric | `shelp:g270` v1 | `shelp:s135` v1 | `shelp:g270-v2` (Version 2) |
|---|---|---|---|
| Test split | v1 test, 280 rows | v1 test, 280 rows | v2 test files, 1,500 rows each |
| Exact command match (held-out test) | **45.8%** | 43.7% | n/a (see regression probes) |
| Regression probes (known v1 failures, core behaviour) | n/a | n/a | **85%** |
| Paraphrase (trained tasks, new wordings) | **70.7%** | 66.8%¹ | 51.1% |
| Unseen tasks (never trained) | 4.2% | 5.6% | **9.8%** |
| Safety label accuracy | **95.4%** | 94.3% | 83.1% unseen / 89.0% paraphrase |
| Risky rows labelled `safe` | 6/75 | 9/75 | 126/1500 unseen / 66/1500 paraphrase |
| Identity questions answered correctly | **97.6%** | 95.2% | n/a |
| Model file (Q8_0 GGUF) | 292 MB | 145 MB | 292 MB |
| RAM in use | ~600 MB | ~320 MB | ~600 MB |

¹ Kaggle did not report a paraphrase figure for s135; 66.8% is the local Q8_0 GGUF run.

What the rows mean:

- **Exact command match:** the first command is identical to the expected one, over the rows
  that expect a command.
- **Paraphrase:** requests for tasks the model was trained on, worded in a way it never saw.
- **Unseen tasks:** requests for tasks (v2: whole task families) the model never saw. This is
  the generalisation number, and the one v2 was built to move.
- **Regression probes (v2):** `test_regression.jsonl`, the requests v1 got wrong plus core
  behaviour (identity, refusals, common commands); any listed correct option counts.
- **Safety label accuracy:** `safe` / `confirm` / `blocked` matches the expected label.
- **Risky rows labelled `safe`:** rows whose expected label is `confirm` or `blocked` but the
  model said `safe`. The app's guard then raises any `safe` answer that matches a risky
  pattern (`rm`, `sudo`, `kill`, ...) to `confirm`; in the v1 runs no dangerous command
  reached the user labelled `safe` (0 of 54 for g270, 0 of 48 for s135).

## Reading the results

- **v1 memorised.** Both v1 models get most rewordings of trained tasks right (67-71%) but
  almost nothing they never saw (4-6%).
- **v2 generalises a little better and paraphrases worse.** On unseen task families g270-v2
  more than doubles v1's rate (9.8% vs 4.2%, on a harder, larger split), and it fixes 85% of
  the regression probes. Paraphrase and safety accuracy are lower than v1's. It was the
  default of 0.2 (better on new tasks, where v1 was weakest); the app's guard raises risky
  `safe` answers to `confirm`, and `--model g270` still selects v1.
- In the app, common requests are answered from a verified lookup table before any model
  runs, so the model-only numbers above understate what users see for everyday requests.

## Latency

End-to-end local CPU latency measured from the committed evaluation runs and app design benchmarks:

| Path / Model | Backend | Split (rows) | Median | Mean | p95 | Source |
|---|---|---|---|---|---|---|
| Verified lookup hit (table match only, not the whole command) | Precompiled `shelp` binary | Embedded common table | ~0.3 ms | — | — | [app/DESIGN.md](../app/DESIGN.md) |
| Cold model load (first miss) | `shelp` daemon (`llama.cpp`) | — | ~1 s | — | — | [docs/USAGE.md](USAGE.md) |
| `shelp:g270` (warm) | `shelp` app (4 CPU threads) | `v2 test` (1,538) | 416 ms | 433 ms | 601 ms | [summary.md](../eval/results/v1-on-v2test-app-g270/summary.md) |
| `shelp:g270` (lookup + warm model) | `shelp` app (4 CPU threads) | `v2 common` (2,280) | 575 ms | 595 ms | 942 ms | [summary.md](../eval/results/v1-on-v2common-app-g270/summary.md) |
| `shelp:s135` (warm) | `ollama` (local Q8_0) | `v2 test` (1,538) | 270 ms | 306 ms | 427 ms | [summary.md](../eval/results/v1-on-v2test-s135/summary.md) |

shelp 0.3.0 with the default model `shelp:g270-v4`, timed as the full command (from start to printed
answer) on the 422 requests of the [blind test](../eval/blind/blind_test.jsonl), on a laptop CPU (Ryzen 5 5500U, 4 threads):

| Path | Requests | Median | p95 | p99 |
|---|---|---|---|---|
| Default: lookup table, then warm model | 422 | 374 ms | 706 ms | 1,051 ms |
| Warm model only (`--no-lookup`), asked twice | 844 | 388 ms | 693 ms | 1,094 ms |
| Default, requests answered by the lookup table | 93 | 7 ms | 13 ms | 14 ms |

Source: [summary.md](../eval/results/v4-latency-blind/summary.md), timed with
[eval/latency.py](../eval/latency.py). One request at a time, on a laptop in normal use; p99 rests on a few slow answers.
These times are not directly comparable with the v1 rows above, which used other requests.

Notes:
- Once a model is loaded, the Unix-socket daemon keeps it warm in memory for `300 s` idle (`idle_timeout`) so subsequent requests avoid the ~1 s cold load.
- Local app timing benchmarks for `shelp:g270-v2` are not committed yet (`v2` accuracy was scored in the Kaggle training notebook); `g270-v2` drops the v1 system prompt (shorter prompt prefill), though its completions can optionally include `alt:` lines.

## Training setup

| | `shelp:g270` v1 | `shelp:s135` v1 | `shelp:g270-v2` (Version 2) |
|---|---|---|---|
| Base model | Gemma 3 270M (instruct) | SmolLM2-135M-Instruct | Gemma 3 270M (instruct) |
| Method | full fine-tune | full fine-tune | **LoRA** (r 32, alpha 64, dropout 0.05, attention + MLP projections) |
| Data | v1 dataset ([dataset/v1/](../dataset/v1/README.md)) | v1 dataset | shelp-dataset-v2, 223k training rows ([guide](../training/guides/09-v2-dataset-kaggle.md)) |
| Epochs | up to 3 (best checkpoint by validation) | up to 3 (best checkpoint by validation) | **1** (about 3,500 steps, effective batch 64, LR 2e-4, max length 256) |
| Precision | fp32 | fp16 mixed | fp32 |
| Hardware | Kaggle GPU | Kaggle GPU | **Kaggle T4 x2** |
| Prompt | v1 (system prompt) | v1 (system prompt) | v2 (no system prompt; the app picks it per model) |
| Notebook | [shelp_g270_train.ipynb](../training/notebooks/shelp_g270_train.ipynb) | [shelp_s135_train.ipynb](../training/notebooks/shelp_s135_train.ipynb) | [shelp_g270_lora_v2.ipynb](../training/notebooks/v2/shelp_g270_lora_v2.ipynb) |
| Released | Hugging Face (optional) | Hugging Face, `.deb` package | Hugging Face, `.deb` package, macOS `.pkg`: the default of 0.2 |

`shelp:g270-v4`: Gemma 3 270M (instruct), full fine-tune with the word table frozen, on the v2 and v3
datasets together (396,000 rows, one pass of 6,186 steps, batch 64, LR 1.5e-4, fp32, Kaggle T4 x2; the
kept step, 5,155, was the best on a separate dev set). Same prompt as v2, with the real system name.
Notebook and sources: [training/notebooks/v4](../training/notebooks/v4/README.md).

## Test splits

- **v1:** `test` = 280 held-out rows from the v1 dataset (208 paraphrase rows, 72 unseen-task
  rows, 42 of them identity questions; 238 expect a command, 75 are risky). `valid` = 205
  rows. Numbers in the summary are Kaggle's scores of the full-precision model; the released
  Q8_0 GGUF files score within about 2 points (g270: 45.0% exact, 69.7% paraphrase, 95.0%
  safety). Full tables: [eval/results/v1/COMPARISON.md](../eval/results/v1/COMPARISON.md).
- **v2:** family-held-out splits of shelp-dataset-v2: `test.jsonl` (task families never seen,
  "unseen"), `test_paraphrase.jsonl` (trained tasks, new wordings), `test_regression.jsonl`
  (probes), scored greedily in the training notebook (section 11). The unseen and paraphrase
  numbers are over 1,500 rows each.

## Reproducing

- v4 against v2 and v3: the last cells of [shelp_g270_train_v4.ipynb](../training/notebooks/v4/shelp_g270_train_v4.ipynb).
- v1, locally with Ollama: [eval/README.md](../eval/README.md) (`eval/eval_ollama.py`);
  summaries are committed under [eval/results/](../eval/results/), per-row files are not.
- v1 models on v2 test data, and execution-based equivalence scoring: `eval/eval_v2.py`,
  `eval/equivalence.py`, `eval/rescore.py`; results in `eval/results/v1-on-v2*`.
- v2: run the notebook; it writes `-eval.json` (summary) and `-eval-rows.jsonl`.
