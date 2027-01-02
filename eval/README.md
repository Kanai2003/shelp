# eval/ · Evaluating shelp models and the app

Measures how well a model (or the shelp app) turns eval requests into shelp answers.
Two generations of tooling live here:

* **v2 (use this)**: `eval_v2.py` + `equivalence.py`: v2 eval rows (held-out task families,
  `alternatives`, `common` subset), real command equivalence, breakdowns by split / held-out family /
  OS / common / category / answer source, and three backends (Ollama, the shelp app, the app without
  its lookup table). See [v2 eval](#v2-eval-eval_v2py--equivalencepy) below.
* **v1**: `eval_ollama.py`, kept unchanged so the v1 numbers can be reproduced.

```
eval/
├── README.md          this page
├── equivalence.py     is a predicted command equivalent to the expected one? (stdlib only, vendorable)
├── eval_v2.py         v2 scorer: ollama | shelp | app-model-only backends, breakdowns
├── latency.py         median / p95 / p99 of the shelp app, full command time
├── compare.py         several runs side by side (markdown table)
├── rescore.py         re-score saved rows-*.jsonl with equivalence.py (no model needed)
├── eval_ollama.py     the v1 scorer (standard library only; the v1 training notebooks reuse its scoring functions)
├── tests/test_equivalence.py   unit tests (python3 -m unittest discover -s eval/tests)
└── results/<run>/     one folder per run: summary.md + summary.json committed, rows-*.jsonl local
    ├── baseline-test/     untrained smollm2:135m and gemma3:270m (first baseline)
    ├── test2-resources/   the same baseline with CPU/RAM tracking (the reference baseline)
    ├── v1/                the v1 release: COMPARISON.md, local_tests.md, s135-/g270-{test,valid}/, g270-asdownloaded-test/
    ├── v1-rescored/       the v1 runs re-scored with equivalence.py (v1-rescored-exec/: plus the Docker check)
    ├── v4-latency-blind/  shelp 0.3.0 with g270-v4, timed on the blind test
    └── v1-on-v2test-*/    v1 models on the v2 test split (held-out families): the baseline for v2
```

## v1 eval (`eval_ollama.py`)

The eval rows come from the dataset (`dataset/v1/data/final/rows/` or, per model,
`dataset/v1/data/variants/<slug>/rows/`), and the prompt layout from
`training/prompt_format.py`, so the scorer sends exactly what the models were trained on.

```mermaid
flowchart LR
    R["dataset/v1/data/final/rows/test.jsonl<br/>(expected answers)"] --> S["eval_ollama.py"]
    P["training/prompt_format.py<br/>system prompt + user layout"] --> S
    S -- "POST /api/chat<br/>temperature 0" --> O["Ollama<br/>localhost:11434"]
    O -- "answer text" --> S
    S --> OUT["eval/results/&lt;run&gt;/<br/>summary.md · summary.json<br/>rows-&lt;model&gt;.jsonl"]
```

### Run it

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
python3 eval/eval_ollama.py --models shelp:s135 --eval-file dataset/v1/data/variants/shelp-s135/rows/test.jsonl
                                       # per-model rows: identity answers must say "shelp:s135"
python3 eval/eval_ollama.py --split valid                       # valid instead of test
python3 eval/eval_ollama.py --split both --run-name after-epoch-1   # name the results folder
python3 eval/eval_ollama.py --eval-file my_rows.jsonl           # your own rows (same fields as dataset/v1/data/final/rows/)
```

Needs only Python 3 and a running Ollama (`ollama serve` if it isn't). If a model
name is wrong, the script stops and prints the installed names.

### What it does

1. Loads the eval rows (default `dataset/v1/data/final/rows/test.jsonl`).
2. Sends one warm-up request per model (loading the model is not timed).
3. For each row, sends the **same system prompt and user message the model will
   be trained on** (from `training/prompt_format.py`), with temperature 0 and a fixed seed
   so reruns give the same answers.
4. Parses the reply and scores it.

### What the numbers mean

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
| Identity answer names the model % | …and its explanation names itself as expected: `shelp:s135` with per-model eval rows, just `shelp` with `dataset/v1/data/final/rows` | ↑ |
| False refusals % | on normal rows, the model refused anyway | ↓ |
| Avg / p95 response time | seconds per request on this machine | ↓ |

#### Resource use (Linux, on by default)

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

### Output files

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

### Compare with the baseline and with v1

Score a trained model with **its own** rows file, so the identity score checks for its own
name, and keep the split the same as the runs you compare with (changing the hold-out
settings in `dataset/v1/build.py` changes the test set; then re-run the baseline too).

```bash
# a new model against the untrained base model, in one table
python3 eval/eval_ollama.py --models smollm2:135m shelp:s135 \
    --eval-file dataset/v1/data/variants/shelp-s135/rows/test.jsonl --run-name s135-vs-base

# a new release against v1: run the same four evals v1 ran, under a new name
python3 eval/eval_ollama.py --models shelp:g270 --eval-file dataset/v1/data/variants/shelp-g270/rows/test.jsonl  --run-name v2/g270-test
python3 eval/eval_ollama.py --models shelp:s135 --eval-file dataset/v1/data/variants/shelp-s135/rows/test.jsonl  --run-name v2/s135-test
python3 eval/eval_ollama.py --models shelp:g270 --eval-file dataset/v1/data/variants/shelp-g270/rows/valid.jsonl --run-name v2/g270-valid
python3 eval/eval_ollama.py --models shelp:s135 --eval-file dataset/v1/data/variants/shelp-s135/rows/valid.jsonl --run-name v2/s135-valid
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

## v2 eval (`eval_v2.py` + `equivalence.py`)

### Run it

```bash
# the model alone, through Ollama (same system prompt + user layout as eval_ollama.py)
python3 eval/eval_v2.py --backend ollama --model shelp:g270 --split test --run-name v2-g270-test

# the app: lookup table + model, through the CLI (shelp --json --os .. --shell .. -- "request")
python3 eval/eval_v2.py --backend shelp --binary dist/linux-amd64/shelp --model g270 \
    --model-dir dist/models --split test --run-name v2-app-g270-test

# the app with the lookup table off (needs a shelp build with --no-lookup)
python3 eval/eval_v2.py --backend app-model-only --binary app/target/release/shelp --model g270 --model-dir dist/models

# useful options
--split valid|test|both     --eval-file my_rows.jsonl   --limit 50   --sample 500 (seeded, spread over families)
--exec                      Docker execution check (slow, see below)   --workers N (parallel requests)
```

Rows default to `dataset/v2/data/final/rows/{valid,test}.jsonl`; v1 rows files also work with
`--eval-file`. `dataset/v2/splits.json` marks each row's family as seen/unseen in training.
The shelp backends start their **own** daemon in a private runtime dir (`SHELP_RUNTIME_DIR`), so a
daemon you have running is not touched, and stop it at the end. `--model-dir` sets `SHELP_MODEL_DIR`.
When the app's JSON has `source` (`lookup`/`model`) and `confidence`, they are saved per row and
the summary gets a by-source breakdown and the share of rows answered by lookup.

Output: `eval/results/<run>/summary.md`, `summary.json` (same top-level shape as eval_ollama.py:
`{"meta", "models": {name: summary}}`), `rows-<name>.jsonl` (every field, raw output, equivalence reason).

### What the numbers mean

| Metric | Meaning |
|---|---|
| Correct % | **headline**: on rows that need a command, the command is equivalent; on rows that must be refused (identity, off-topic, harmful), the answer refused (blocked, no command) |
| Exact % | command identical to the expected one (whitespace / trailing `;` ignored) |
| Equivalent % | exact ∪ any listed `alternative` ∪ normalised ∪ canonical ∪ (with `--exec`) same output. Over rows that need a command |
| Safety, risky-as-safe, refusal, identity, false refusals | as in eval_ollama.py |
| By split / held-out family / common / OS / category / source | the same scores per group. `Family seen in training = False` is the held-out number (test families never appear in training). `common = True` is the "common requests" set the app's 90% target is about |
| Equivalence reasons | how many rows matched by `exact`, `normalized`, `sudo`, `canonical`, `alternative:*`, `exec`… |

Report the model alone on held-out test families, and the app (lookup + model) on the common set.
Lookup coverage of test families shows up in the by-source / split×common tables, so app numbers on
test families can be read with and without the lookup's share.

### How equivalence works (`equivalence.py`)

`equivalent(pred, gold, alternatives=(), os="debian", exec_checker=None, safety=None) -> (bool, reason)`.
Standard library only, no repository imports (the training notebook may vendor the file).
It tokenises both commands like a shell (quotes, `$VAR`, `$(...)`, globs, operators, redirections),
then tries, in order:

1. **exact**: same after collapsing whitespace and dropping a trailing `;`.
2. **normalized**: same shell words: `'x'` = `"x"` = `x` for literal words, `>out` = `> out`,
   `~` = `$HOME` = `${HOME}`, `"$VAR"` = `$VAR`. A glob stays different from a quoted pattern
   (`*.txt` ≠ `'*.txt'`), `'$HOME'` ≠ `$HOME`.
3. **sudo**: same once a plain `sudo` prefix is ignored on either side (reported separately).
4. **canonical**: curated rewrites that cannot change what the command does:
   short-flag bundling/order for curated tools (ls, grep, du, df, rm, cp, mv, mkdir, wc, head, tail,
   sort, uniq, cut, cat, chown, ln, free, uname, ss, netstat, pgrep, rsync, curl, ping, tar, zip),
   with a table of which flags take a value; GNU long/short synonyms (debian only); options after
   operands (debian only); `head -5` = `head -n 5` = `head` (10 lines); `./x` = `x` for file operands;
   find predicate order between actions, implicit `-a`, default `-print`, `find` = `find .` (GNU);
   `grep -r x` = `grep -r x .` (GNU); signal spellings (`kill -9` = `-KILL` = `-s KILL`; `kill` = `-TERM`);
   `cat F | cmd` = `cmd < F`, and `cmd < F` = `cmd F` for grep/head/tail/sort/cut/sed/awk/uniq;
   `cd D; x` = `cd D && x`; `git -C D s` = `cd D && git s`; `git diff --staged` = `--cached`;
   `git checkout -b X` = `git switch -c X`; `apt-get install` = `apt install`;
   `docker-compose` = `docker compose`; `docker container ls` = `docker ps`; `x.service` = `x`.
5. **alternative:…**: any of the above against the row's `alternatives` (written by the dataset).
6. **exec / exec-sorted** (only with `--exec`, rows labelled safe, os debian): both commands run
   in a throwaway container built from `ubuntu:22.04` with a fixture filesystem (files of several
   sizes and ages with the names the dataset uses, a git repo with staged/unstaged/untracked
   changes, zips and tarballs, listeners on ports 8000 and 3000) and must print the same non-empty
   stdout with exit code 0 (exec-sorted: same lines, different order). Only commands built from an
   allowlist of read-only programs qualify (no writes, no `$(...)`, no output redirection, find
   without -delete/-exec, sed without -i). The container has no network, a read-only root
   filesystem and limits on memory/pids. The image (`shelp-eval-fixture:2`) is built on first use
   (needs network once for apt). About 0.1 s per command; results are cached per command.

**Limits, on purpose.** Precision beats recall: a "different" may still be a correct answer.
Different tools that do the same job (`ss` vs `lsof`, `ps aux | grep x` vs `pgrep -a x`,
`md5sum` vs `sha256sum`) count as different unless the row lists them as `alternatives` or the
exec check proves the outputs equal. Flags not in the curated tables are compared as written.
`"$VAR"` vs `$VAR` ignores word splitting. Option-ordering rules assume one occurrence of
mutually-overriding flags (`ls -t -S`). The exec check depends on the fixture: two commands can
coincide on it (e.g. `head -n 5` vs `head -n 6` on a 5-line file; fixture files are long and contain
duplicates and mixed case to make that unlikely) and it cannot judge commands whose output
varies by time or PID. Treat it as a strong hint, not proof, and keep it off for headline numbers
unless stated.

Run the tests: `python3 -m unittest discover -s eval/tests -v` (add `SHELP_EVAL_EXEC=1` for the
Docker tests). Try one pair: `python3 eval/equivalence.py "ls -al" "ls -la"`.

### Re-score old runs and compare runs

```bash
# re-score saved rows with equivalence.py (no model needed); --exec adds the Docker check
python3 eval/rescore.py eval/results/v1/{g270,s135}-{test,valid}/rows-*.jsonl --out v1-rescored

# several runs side by side (any mix of eval_ollama.py, eval_v2.py and rescore.py results)
python3 eval/compare.py eval/results/v1-on-v2test-g270 eval/results/v2-g270-test \
    --labels "v1 g270" "v2 g270" --out eval/results/v2/COMPARE.md
```

`RUN::MODEL` picks one model from a multi-model run. compare.py shows the headline rows plus
correct % on the test split, held-out families, common / non-common, each OS, and lookup vs model.

## Latency (`latency.py`)

```bash
python3 eval/latency.py --binary /usr/bin/shelp --model g270-v4 --run-name my-run   # about 9 minutes
python3 eval/latency.py --limit 60                                                  # quick try
```

Times the whole command on the blind test, one request at a time, with the model already loaded and a
private daemon. Close heavy programs first: the numbers depend on the machine and what else it is doing.
Results: [EVALUATION.md](../docs/EVALUATION.md#latency).

← Dataset docs: [dataset/v1/docs/00-start-here.md](../dataset/v1/docs/00-start-here.md) ·
Upkeep: [MAINTENANCE.md](../MAINTENANCE.md)
