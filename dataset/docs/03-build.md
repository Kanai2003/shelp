# 03 · Build (`build.py`)

`build.py` turns the 611 seed tasks into `data/train.jsonl`, `data/eval.jsonl`
and `data/stats.json`.

```bash
python3 build.py                 # default: 8 fills, 15% noise
python3 build.py --fills 16      # more slot combinations per phrasing
python3 build.py --noise 0       # no typo/casing copies
python3 build.py --seed other    # different (but still repeatable) random choices
python3 build.py --out /some/dir # write elsewhere
```

## The main loop

```mermaid
flowchart TD
    START([for each task, for each OS, for each phrasing]) --> Q1{task in<br/>UNSEEN_TASKS?}
    Q1 -- yes --> EU["make 1 row<br/>→ eval, eval_type = unseen_task"]
    Q1 -- no --> Q2{is this the<br/>held-out phrasing?}
    Q2 -- yes --> EP["make 1 row<br/>→ eval, eval_type = paraphrase"]
    Q2 -- no --> TRN["make up to --fills rows<br/>→ train"]
    TRN --> N{"random &lt; --noise?<br/>(per row)"}
    N -- yes --> NZ["also add a noisy copy<br/>→ train"]
    N -- no --> NEXT([next])
    NZ --> NEXT
    EU --> NEXT
    EP --> NEXT
    NEXT --> POST["after the loop:<br/>dedupe → leak removal → conflict check → shuffle → ids → write files"]
```

The rest of this page goes through each box.

## Step 1 · Filling slots: `make_rows()`

For one phrasing on one OS:

```mermaid
flowchart LR
    A["phrasing<br/>'free up port {{port}}'"] --> B["find slots in it<br/>{port}"]
    B --> C["sample_values()<br/>pick from POOLS['port']<br/>→ 8080"]
    C --> D{"command/explanation<br/>need a slot that<br/>wasn't picked?"}
    D -- yes --> X["STOP with error:<br/>'does not mention [...]'"]
    D -- no --> E["fill() all three texts"]
    E --> F["row:<br/>request: free up port 8080<br/>command: fuser -k 8080/tcp<br/>explanation: Stops the process ... 8080."]
```

- `slots_in(text)` finds every `{{name}}` with a regular expression.
- `sample_values()` picks a value for each slot, using the task's own `pools`
  first and the shared `POOLS` second. A dict entry (linked slot) sets several
  names at once.
- `fill(text, values)` swaps each `{{name}}` for its value.
- It repeats this until it has `--fills` *different* requests (or runs out of
  tries; a phrasing with no slots gives exactly one row).

The "does not mention" check is important. It guarantees that **everything the
command needs is in the request**, so the model never learns to invent values.

## Step 2 · Choosing what goes to eval

Two kinds of eval rows test two different things:

```mermaid
flowchart TB
    subgraph P["paraphrase (331 rows)"]
      direction LR
      P1["Task seen in training,<br/>but ONE phrasing held back"] --> P2["Tests: 'same job, new wording'<br/>the realistic case"]
    end
    subgraph U["unseen_task (72 rows)"]
      direction LR
      U1["12 whole tasks never<br/>seen in training"] --> U2["Tests: can it generalise<br/>e.g. wc -w from wc -l?"]
    end
```

**Paraphrase hold-out.** `holdout_index(task_id, n)` picks one phrasing to hold
back, for tasks with 4 or more phrasings. It never picks index 0 (the canonical
phrasing), and the choice is seeded from the task id, so it's the same every
run, and the same for macOS and Debian.

Real example. The task `processes.port_kill` held back *"port {{port}} already in use"*:

```
eval:  macos   "port 3000 already in use"  → lsof -ti tcp:3000 | xargs kill
eval:  debian  "port 6379 already in use"  → fuser -k 6379/tcp
train: the other 6 phrasings × 2 OSes × up to 8 ports
```

Identity tasks hold out **3** phrasings each instead of one
(`HOLDOUT_PER_TASK = {"identity": 3}`, via `holdout_indices()`), because there
are few of them and the eval needs enough rows to score. At least 3 phrasings
always stay in training.

**Unseen tasks.** The set `UNSEEN_TASKS` at the top of `build.py` lists 12 task
ids, chosen because a *similar* task stays in training (`files.md5` ↔
`files.sha256`, `text.upper` ↔ `text.lower`, `git.diff_staged` ↔ `git.diff`).

Eval rows use **one fill** per phrasing. More would just repeat the same test
with a different file name.

## Step 3 · Noise copies: `add_noise()`

For about 15% of training rows (`--noise 0.15`) a second, slightly messy copy is
added. Real users type fast; this teaches the model not to break on small mistakes.

| Kind | Chance | Example |
|------|--------|---------|
| Typo in one word (swap, drop or double a letter) | 60% | `wipe the old_stuff diretory` |
| Capital first letter | 25% | `Show hidden files` |
| Trailing question mark | 15% | `disk space?` |

Typos only touch words of 5+ letters that are **not slot values**. File names,
ports and hosts are never altered, because the command must still match them exactly.
Noise is never added to eval rows.

## Step 4 · Cleanup after the loop

```mermaid
flowchart LR
    A["raw train + eval"] --> B["dedupe<br/>same OS + same request<br/>→ keep first"]
    B --> C{"duplicate had a<br/>different command?"}
    C -- yes --> CF["record conflict"]
    C -- no --> D
    CF --> D["leak removal<br/>drop eval rows whose request<br/>is in train (ignoring case)"]
    D --> E{"any conflicts?"}
    E -- yes --> STOP["STOP: 'Conflicting requests'<br/>fix the seeds"]
    E -- no --> F["shuffle train<br/>(seeded)"]
    F --> G["assign ids<br/>train-000000 ...<br/>eval-000000 ..."]
    G --> H["write train.jsonl,<br/>eval.jsonl, stats.json"]
```

- **Dedupe** is case-sensitive: "grep ERROR" and "grep error" are genuinely
  different requests with different commands, so both are kept.
- **Conflicts** are the dangerous case: identical words, different answers. The
  model can't learn both, so the build refuses to continue until you fix the
  seed wording. This caught about 20 real issues during development.
- **Leak removal** is case-*in*sensitive, because a noisy "Find x" in training
  makes "find x" in eval too easy.
- **Shuffling** matters because rows were produced task by task; training on
  them in that order would show the model 100 port-kill rows in a row.

## Step 5 · Writing files

`write_jsonl()` writes one JSON object per line, fields in a fixed order (`FIELD_ORDER`)
so the files diff nicely. The internal helper field `_protected` (slot values, used
by the noise step) is removed first. `stats.json` gets counts per OS, safety
label, category and eval type.

## Determinism: same input, same output

Every random choice uses a `random.Random` seeded with a string such as
`"shelp-v1:processes.port_kill:macos:free up port {{port}}"`. So:

- running `build.py` twice gives **byte-identical files**;
- adding a new task does **not** reshuffle the values chosen for existing tasks.

This makes changes reviewable: a diff of `data/` shows only what you changed.

## How `--fills` changes size

| `--fills` | train rows |
|-----------|-----------|
| 4 | 9,389 |
| 8 (default) | 14,047 |
| 16 | 17,748 |
| 32 | 21,114 |

Growth slows down because many phrasings have small pools, or no slots at all.
Past about 8 you mostly add the same sentence with a different file name. That
adds weight to that phrasing without teaching anything new. **More tasks and
phrasings in `seeds/` is the better way to grow.**

## Function map

| Function | Job |
|----------|-----|
| `slots_in(text)` | set of `{{slot}}` names in a string |
| `fill(text, values)` | replace slots with values |
| `sample_values(task, names, rng)` | pick values for slots (task pools first, then `POOLS`) |
| `make_rows(task, os, phrasing, n, rng)` | up to `n` distinct filled rows for one phrasing |
| `add_noise(row, rng)` | messy copy of a row, or `None` |
| `holdout_index(task_id, n)` | which phrasing (1..n-1) goes to eval |
| `build(fills, noise, seed)` | the main loop + cleanup, returns `(train, eval)` |
| `write_jsonl(path, rows)` | write rows with fixed field order |
| `main()` | read options, call `build`, write files, print stats |

Next: [04 · Validate →](04-validate.md)
