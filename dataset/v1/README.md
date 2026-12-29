# shelp training dataset v1

Data for fine-tuning **SmolLM2-135M** (backup: Gemma 3 270M) to turn a request
like `shelp "ip address"` into one shell command, for:

| `os`     | `shell` | Means                                   |
|----------|---------|-----------------------------------------|
| `macos`  | `zsh`   | Apple Silicon Mac, Homebrew              |
| `debian` | `bash`  | Debian / Ubuntu / Mint, anything with apt |

> **New to this?** Read the step-by-step guide with diagrams in
> [`docs/00-start-here.md`](docs/00-start-here.md). It explains every file and
> how they fit together.

## Quick start

```bash
cd dataset/v1
python3 build.py      # seeds -> data/train.jsonl, data/eval.jsonl, data/stats.json
python3 validate.py   # must print OK
python3 prepare.py    # -> data/final/{train,valid,test}.jsonl: checked, balanced, ready to train
python3 make_variants.py  # -> data/variants/shelp-s135/, shelp-g270/: one copy per model (see docs/10-variants.md)
python3 check_ready.py  # go/no-go before training (needs: pip install datasets transformers)
python3 export.py     # optional: other formats in data/export/
python3 ../../eval/eval_ollama.py  # score Ollama models on the test split (see ../../eval/README.md)
```

Related folders at the repository root: `training/` (notebooks, guides, and
`prompt_format.py`, the shared prompt layout), `eval/` (the scorer and its results),
`models/` (Modelfiles, model cards, `download.sh`; the GGUFs are release assets).

No dependencies beyond Python 3.10+ and bash.

## What a row looks like

```json
{"id": "train-004007", "os": "macos", "shell": "zsh", "request": "ip address",
 "command": "ipconfig getifaddr en0",
 "explanation": "Prints this computer's local network IP address.",
 "safety": "safe", "category": "network", "task": "network.local_ip"}
```

| Field | Seen by model? | Purpose |
|---|---|---|
| `os`, `shell`, `request` | yes (input) | What the user typed, plus where they are |
| `command`, `safety`, `explanation` | yes (output) | What the model must learn to produce |
| `id`, `category`, `task`, `eval_type` | no | Bookkeeping: stats, splitting, error analysis |

Safety labels:

| Label | Meaning | CLI behaviour |
|---|---|---|
| `safe` | Read-only or easily undone (ls, git status, mkdir) | Put command on the prompt line |
| `confirm` | Deletes or overwrites data, needs `sudo`, kills processes, changes system state, exposes the network, runs a script from the internet | Show warning, require a keypress first |
| `blocked` | Not a shell task, or harmful | Show explanation only, `command` is empty |

Blocked rows deliberately have an **empty command**. If the model never sees the
harmful command written out, it is much less likely to produce one.

## Why it is built this way (fine-tuning basics)

**Fine-tuning = showing examples.** The model reads thousands of (input → answer)
pairs and nudges its weights so it produces those answers. It learns *patterns*,
so variety matters more than raw row count.

**Seeds, not hand-written rows.** Each file in `seeds/` holds *tasks*. A task has
several phrasings, a macOS command, a Debian command, an explanation and a label.
Placeholders like `{{port}}` are filled from value pools in `seeds/common.py`:

```python
T("port_kill", ["kill whatever is on port {{port}}", "free up port {{port}}", ...],
  mac="lsof -ti tcp:{{port}} | xargs kill", deb="fuser -k {{port}}/tcp",
  safety="confirm", explain="Stops the process listening on port {{port}}.")
```

One task → dozens of rows. The model learns to *copy* the port, file name or host
from the request into the command instead of memorising one value.

**Same request, both OSes.** Every task produces a macOS row and a Debian row
with the same wording but different commands. That forces the model to actually
read the `os:` line. Requests like "apt install htop" on macOS map to
`brew install htop`.

**Model-agnostic storage.** `data/*.jsonl` is plain fields. `export.py` turns them
into chat `messages`. Your trainer (e.g. Hugging Face TRL `SFTTrainer`) applies
SmolLM2's own chat template. Switching to Gemma means changing nothing here.

**Line-based answers, not JSON.** The model writes:

```
command: lsof -ti tcp:3000 | xargs kill
safety: confirm
explanation: Stops the process listening on port 3000.
```

Commands are full of quotes and backslashes. JSON would make a 135M model
escape them, and it would get that wrong. `training/prompt_format.py` holds the
layout and the parser. **The app must use exactly the same layout** so it asks in
exactly the format the model was trained on (`app/src/prompt.rs` mirrors it byte for byte).

**Noise.** About 15% of training rows get a copy with a typo ("shwo"), a capital
first letter, or a trailing `?`, because real users type that way. File names
and ports are never altered.

## Identity rows and model names

`seeds/identity.py` teaches the model to answer questions about itself ("who
are you", "who made you", "what can you do", "are you ChatGPT", "can you
browse the web"…): about 200 phrasings in 14 tasks, around 500 training rows
and 82 eval rows. They follow the normal answer format: empty command, safety
`blocked`, the answer on the explanation line. Answers say it is shelp, made
by Kanai, built on an open model and tuned only for shell commands. They never
claim browsing, memory or running commands, and never name the base model.
`validate.py` enforces all of that.

Each trained model has its own name: **`shelp:s135`** (SmolLM2-135M) and
**`shelp:g270`** (Gemma 3 270M). The shared dataset says `{variant}` where the
name goes; `make_variants.py` writes a copy per model with the name filled in
and the chat layout that model expects. The name is also the Ollama tag, and
its file-system form (`shelp-s135`) names the data folder, model folder and
GGUF file. All of it comes from `variants.py`. Details:
[docs/10-variants.md](docs/10-variants.md).

## Train / eval split

The model is scored on examples it **never trained on**. If eval rows leak into
training, scores look great and mean nothing. Two kinds of eval rows
(`eval_type` field):

- **`paraphrase`**: for every task with 4+ phrasings, one phrasing is held out.
  Tests "same task, worded differently". This is the realistic case and the
  number to watch.
- **`unseen_task`**: 12 whole tasks are held out (list in `build.py`,
  `UNSEEN_TASKS`), e.g. `wc -w` when training has `wc -l`. Tests real
  generalisation. Expect low scores at 135M; it's a gauge, not a target.

Identity tasks hold out 3 phrasings each instead of 1 (`HOLDOUT_PER_TASK` in
`build.py`), so the eval has enough of them to measure. They are split between
valid and test on their own, which keeps the earlier test rows unchanged.

`build.py` drops any eval request that matches a training request (ignoring
case). `validate.py` checks again.

## Size and the "as large as possible" question

Current build: **625 tasks → 14,558 train rows, 487 eval rows** (before prepare.py) (~115 tokens each,
about 1.6M tokens per epoch). `data/stats.json` has the breakdown.

`--fills N` controls slot combinations per phrasing:

| `--fills` | train rows |
|---|---|
| 4 | 9,389 |
| 8 (default) | 14,047 (before identity rows were added) |
| 16 | 17,748 |
| 32 | 21,114 |

Beyond about 8, extra rows are the same sentence with a different file name, so
the model learns little that's new and may overfit to the phrasing. Real growth
comes from **more tasks and more phrasings**. Add them to `seeds/`.

## What `validate.py` checks

Schema and allowed values, OS/shell pairing, empty command ⇔ blocked, single-line
fields, no unfilled `{{slots}}`, every command parses (`bash -n`), no train/eval
leakage, unique ids, and round-trip through `prompt_format`. `build.py` also fails
if two tasks give the same request different commands, or if a command uses a
value the request never mentioned. Those would teach the model to guess.

`python3 validate.py --check-binaries` lists programs in Debian commands that
aren't installed on the current machine. It helps spot typos in command names.

## Known gaps / next steps

1. **No off-topic or harmful-request refusal rows yet.** Identity rows (questions
   about shelp itself) are in; general refusals are not. The pipeline supports them (`R(...)` in
   `seeds/common.py` makes blocked rows with empty commands), but the
   off-topic and dangerous-request seed files were not written in this pass.
   Add a `seeds/refusals.py` with `R(...)` tasks and list it in
   `seeds/__init__.py`. Aim for roughly 5–10% of rows. Include off-topic chat
   ("tell me a joke"), vague requests, and requests to wreck the system. Pair
   scoped destructive requests (`confirm`, e.g. "delete node_modules", already
   present) with whole-system ones (`blocked`) so the model learns the boundary.
2. **Add a rule-based safety check in the CLI.** A 135M model will sometimes
   mislabel. The CLI should run its own pattern check on the generated command
   and use the stricter of the two labels. Never trust the model's label alone.
3. **macOS commands are not executed-tested.** Syntax is checked and Debian
   binaries can be checked here, but macOS-only commands (`sw_vers`, `pmset`,
   `sips`, `diskutil`…) should be spot-checked on a Mac.
4. Ubuntu 24.10+ dropped `last` from util-linux. `system.last_logins` may need
   `wtmpdb last` there.

## Version control: why `data/` is not in git

`dataset/v1/data/` (about 24 MB) is **not committed**, and Git LFS is not used:

- **It's generated.** `build.py` + `prepare.py` recreate every file byte-for-byte
  from `seeds/`. `check_ready.py` proves this on every run. The seeds and scripts
  are the real source, so that's what git tracks.
- **Committing it would double every change.** One edited seed rewrites thousands
  of rows in shuffled files, so diffs would be unreadable and history would grow.
- **Git LFS isn't needed here.** LFS is for large binary files you can't
  regenerate. It needs extra tooling and an LFS-capable remote, and these are
  plain text files that can be rebuilt.
- **The exact version is still pinned.** `DATASET_MANIFEST.json` (committed)
  holds row counts and SHA-256 hashes of `data/final/*`. A model trained on a
  given commit can be traced to exactly that data. `check_ready.py` fails if the
  manifest and files disagree.

If you later need to archive the exact files a released model was trained on
(e.g. because seeds changed since), upload `data/final/` alongside the model, for
example as a Hugging Face dataset. Don't put it in this repository.

## Files

```
dataset/v1/
  build.py          seeds -> data/train.jsonl, data/eval.jsonl, data/stats.json
  validate.py       sanity checks (run after every build)
  prepare.py        -> data/final/{train,valid,test}.jsonl, checked + balanced (train on these)
  make_variants.py  -> data/variants/<model>/: name filled in, per-model chat layout,
                    + ../../models/<slug>/Modelfile and Modelfile.mac
  variants.py       the model names (shelp:s135, shelp:g270) and every path derived from them
  check_ready.py    final go/no-go check before training
  DATASET_MANIFEST.json  hashes of data/final/*, committed to pin the exact data
  export.py         -> data/export/ in chat or prompt/completion format
  seeds/            the hand-written tasks, one file per area
    common.py       Task type, T()/R() helpers, slot value pools
  data/             generated; rebuild any time, don't hand-edit

Used from elsewhere in the repository:
  ../../training/prompt_format.py  exact model input/output layout + parser (shared with the app);
                                every script here adds ../../training to sys.path to import it
  ../../eval/eval_ollama.py     scores Ollama models (results in ../../eval/results/)
  ../../models/<slug>/          Modelfiles + model card (committed), GGUF (release asset, not in git)
```
