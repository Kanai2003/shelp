# 01 · The pipeline

How the files work together, in the order they run.

## Big picture

```mermaid
flowchart LR
    subgraph EDIT["You edit"]
        S["seeds/*.py<br/>611 tasks"]
        C["seeds/common.py<br/>slot pools + helpers"]
    end

    subgraph RUN["You run"]
        B["build.py"]
        V["validate.py"]
        E["export.py"]
    end

    subgraph OUT["Generated in data/"]
        TR["train.jsonl<br/>14,047 rows"]
        EV["eval.jsonl<br/>403 rows"]
        ST["stats.json"]
        EX["export/train.jsonl<br/>export/eval.jsonl"]
    end

    PF["training/prompt_format.py<br/>model text layout"]
    T["Trainer<br/>e.g. HF TRL"]
    CLI["shelp app<br/>app/src/prompt.rs"]

    S --> B
    C --> B
    B --> TR
    B --> EV
    B --> ST
    TR --> V
    EV --> V
    PF --> V
    TR --> E
    EV --> E
    PF --> E
    E --> EX
    EX --> T
    PF -. same layout .-> CLI
```

Read it left to right:

1. **You write tasks** in `seeds/`. That is the only hand-made data.
2. **`build.py`** expands each task into many concrete rows, splits them into
   train and eval, and writes `data/`.
3. **`validate.py`** reads `data/` and checks every row. If it prints anything
   other than `OK`, fix the seeds and rebuild.
4. **`export.py`** wraps each row in the exact prompt layout from
   `prompt_format.py` and writes `data/export/`, which a trainer can load.
5. **`prompt_format.py`** (in `training/` at the repository root; every script
   here adds that folder to its import path) is used twice: once when making
   training data, and by the shelp app (`app/src/prompt.rs`, a byte-exact copy)
   when it asks the model a question. Both must agree, character for character.

## The same thing as a sequence

```mermaid
sequenceDiagram
    actor You
    participant Seeds as seeds/*.py
    participant Build as build.py
    participant Data as data/
    participant Val as validate.py
    participant Exp as export.py

    You->>Seeds: add or edit tasks
    You->>Build: python3 build.py
    Build->>Seeds: import ALL_TASKS
    Build->>Build: fill slots, split, add noise, dedupe
    alt two tasks give the same request different commands
        Build-->>You: "Conflicting requests" and stop
    else all good
        Build->>Data: train.jsonl, eval.jsonl, stats.json
        Build-->>You: print stats
    end
    You->>Val: python3 validate.py
    Val->>Data: read both files
    Val-->>You: OK, or a list of errors
    You->>Exp: python3 export.py
    Exp->>Data: read train/eval
    Exp->>Data: write export/train.jsonl, export/eval.jsonl
```

## What each step reads and writes

| Step | Reads | Writes | Fails when |
|------|-------|--------|-----------|
| `build.py` | `seeds/` | `data/train.jsonl`, `data/eval.jsonl`, `data/stats.json` | a slot has no pool; a command needs a value the request never mentions; two tasks give one request different commands |
| `validate.py` | `data/*.jsonl`, `prompt_format.py` | nothing (prints a report) | any row breaks a rule (see [04](04-validate.md)) |
| `export.py` | `data/*.jsonl`, `prompt_format.py` | `data/export/*.jsonl` | never in normal use |
| `prepare.py` | `data/*.jsonl`, `prompt_format.py` | `data/final/` train/valid/test + report | never: bad rows are fixed or dropped and listed (see [08](08-prepare.md)) |

## Why three separate scripts?

Each one does one job, so when something goes wrong you know where to look:

- Wrong command or wording? It's in **seeds**.
- Wrong number of rows, odd split, leakage? Look at **build**.
- Something slipped through? Add a rule to **validate**.
- The trainer rejects the file, or you switch models? Change **export**.

Splitting also keeps `data/train.jsonl` **model-agnostic**. It holds plain fields,
not SmolLM2-specific text. Moving to Gemma 3 later means re-running `export.py`
(or nothing at all), not rebuilding the dataset.

## What comes after this folder

This is where the files go next (training is in `training/`, scoring in `eval/`, the
finished models in `models/`; see `MAINTENANCE.md` at the repository root):

```mermaid
flowchart LR
    EX["data/export/train.jsonl"] --> FT["Fine-tune SmolLM2-135M<br/>(TRL SFTTrainer or similar)"]
    FT --> M["fine-tuned model weights"]
    EV2["data/export/eval.jsonl"] --> SC["Score: run model on eval rows,<br/>compare to expected answers"]
    M --> SC
    M --> CLI["shelp app<br/>same layout as prompt_format.py"]
```

Next: [02 · Seeds →](02-seeds.md)
