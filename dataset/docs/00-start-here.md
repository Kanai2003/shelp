# Start here

This folder explains how the shelp training dataset is made, one file at a time.
Read the pages in order. Each one builds on the one before.

| # | Page | Answers |
|---|------|---------|
| 00 | **Start here** (this page) | What is this for? What words do I need to know? |
| 01 | [The pipeline](01-pipeline.md) | Which file runs when, and what does each one produce? |
| 02 | [Seeds](02-seeds.md) | Where does the data come from? (`seeds/`) |
| 03 | [Build](03-build.md) | How do seeds become thousands of rows? (`build.py`) |
| 04 | [Validate](04-validate.md) | How do we catch mistakes? (`validate.py`) |
| 05 | [Prompt format and export](05-prompt-format-and-export.md) | What exactly does the model see? (`training/prompt_format.py`, `export.py`) |
| 06 | [Data files](06-data-files.md) | What is inside `data/`? |
| 07 | [How-to recipes](07-how-to.md) | How do I add tasks, fix errors, add refusals? |
| 08 | [Prepare](08-prepare.md) | How are the final training files made? (`prepare.py`) |
| 09 | [Eval with Ollama](09-eval.md) | How do I score a model on the eval set? (moved to `eval/`: [eval/README.md](../../eval/README.md)) |
| 10 | [Model variants](10-variants.md) | How does each model learn its own name (`shelp:s135`, `shelp:g270`) and get its chat layout? (`make_variants.py`) |

> **Viewing the diagrams.** Most diagrams are written in *Mermaid*, a text
> format that turns into a picture. GitHub shows them automatically. In VS Code,
> install the "Markdown Preview Mermaid Support" extension, then open the
> preview (Ctrl+Shift+V / Cmd+Shift+V). Elsewhere you will see the diagram's
> source text, which is still readable.

---

## The goal in one picture

```
   you type                     tiny model                      shelp shows
 ┌──────────────┐          ┌──────────────────┐          ┌──────────────────────────────┐
 │ shelp        │          │  SmolLM2-135M    │          │ command: ipconfig getifaddr  │
 │ "ip address" │ ───────► │  (fine-tuned on  │ ───────► │          en0                 │
 │ on macOS/zsh │          │   THIS dataset)  │          │ safety:  safe                │
 └──────────────┘          └──────────────────┘          │ explanation: Prints this ... │
                                                         └──────────────────────────────┘
```

A base SmolLM2-135M model knows a little about shell commands, but not reliably,
and not in our answer format. **Fine-tuning** means showing it thousands of
correct examples so it learns to answer the way we want. This folder makes
those examples.

## The whole process in one picture

```
 seeds/*.py ──► build.py ──► data/train.jsonl ──► validate.py ──► export.py ──► data/export/*.jsonl ──► trainer
 (written by    (expands      data/eval.jsonl     (checks for     (wraps rows     (chat format)            (not in this
  a human)       and splits)  data/stats.json      mistakes)       in the model's                            folder yet)
                                                                   prompt layout)
```

Page [01](01-pipeline.md) walks through this step by step.

## Words you will see

| Word | Meaning here |
|------|-------------|
| **Fine-tuning** | Continuing a model's training on your own examples so it gets good at one job. |
| **Example / row** | One (question → answer) pair. One line in a `.jsonl` file. |
| **JSONL** | "JSON Lines": a text file where every line is one JSON object. Easy to stream, append and count (`wc -l`). |
| **Task** | One thing a user wants to do, e.g. "kill the process on a port". Written once in `seeds/`, turned into many rows. |
| **Phrasing / request** | One way a user might ask for a task: "free up port 3000", "port 3000 already in use"… |
| **Slot** | A placeholder like `{{port}}` in a phrasing or command, filled with a real value at build time. |
| **Pool** | The list of values a slot can take, e.g. ports `3000, 8080, 5432…`. |
| **Train split** | Rows the model learns from. |
| **Eval split** | Rows kept *away* from the model, used afterwards to measure how well it learned. |
| **Leak** | When an eval row (or a near-copy) is also in training. Makes scores look better than they are. |
| **Overfitting** | The model memorises training rows instead of learning the pattern. It then does badly on new wording. |
| **Prompt** | The exact text given to the model. Must be laid out identically in training and in real use. |
| **Chat template** | Model-specific wrapping around messages (SmolLM2 uses `<\|im_start\|>…<\|im_end\|>`). The trainer adds it; we don't. |
| **Token** | The unit a model reads, about 3–4 characters of English. Our examples are about 115 tokens each. |
| **Safety label** | `safe`, `confirm` or `blocked`. Tells the CLI whether to warn before putting the command on your prompt line. |

## The files at a glance

```
dataset/
├── README.md            short summary + quick start
├── docs/                ← you are here
├── seeds/               INPUT: hand-written tasks (the only place you edit data)
│   ├── __init__.py      collects every task into one list
│   ├── common.py        the Task shape, the T()/R() helpers, the slot pools
│   ├── files.py         ┐
│   ├── text.py          │
│   ├── system.py        │
│   ├── processes.py     │ one file per topic, each defines TASKS = [...]
│   ├── network.py       │
│   ├── packages.py      │
│   ├── git.py           │
│   ├── archives.py      │
│   ├── dev.py           │
│   ├── media_disk.py    ┘
│   ├── devservers.py    ┐ developer-focused, added on top:
│   ├── devtools.py      ┘ dev servers/ports, npm/pnpm/yarn, pip/uv, docker, ssh, tests…
│   └── identity.py      questions about shelp itself (name, creator, what it does)
├── build.py             seeds  →  data/train.jsonl, data/eval.jsonl, data/stats.json
├── validate.py          checks data/*.jsonl, prints OK or a list of errors
├── prepare.py           data/*.jsonl  →  data/final/ (checked, balanced, train/valid/test, SmolLM2 chat format)
├── make_variants.py     data/final/  →  data/variants/<model>/ (model name filled in, per-model chat layout)
├── variants.py          model names shelp:s135, shelp:g270 and the paths derived from them
├── export.py            data/*.jsonl  →  data/export/*.jsonl (other formats, optional)
└── data/                OUTPUT: generated, never edit by hand, rebuild any time

Next to dataset/ (repository root):
training/prompt_format.py   the exact text layout the model reads and writes (shared with the app)
eval/eval_ollama.py         scores models in Ollama; results in eval/results/
models/<slug>/              Modelfiles + model card; the GGUF itself is a release asset
```

**Rule of thumb:** you only ever edit files in `seeds/`. Everything in `data/` is
regenerated by running three commands:

```bash
python3 build.py && python3 validate.py && python3 prepare.py && python3 make_variants.py
```

Next: [01 · The pipeline →](01-pipeline.md)
