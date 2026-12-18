# 06 · Data files (`data/`)

Everything in `data/` is **generated**. Delete it any time and run
`python3 build.py && python3 export.py` to get it back, identical.

```
data/
├── train.jsonl          14,047 rows   the model learns from these
├── eval.jsonl              403 rows   kept away from the model, used for scoring
├── stats.json                         counts, for a quick sanity look
└── export/
    ├── train.jsonl                    same rows wrapped for the trainer (see 05)
    └── eval.jsonl
```

## `train.jsonl`: one row per line

```json
{"id": "train-000117", "os": "macos", "shell": "zsh",
 "request": "kill whatever is on port 8000",
 "command": "lsof -ti tcp:8000 | xargs kill",
 "explanation": "Stops the process listening on port 8000.",
 "safety": "confirm", "category": "processes", "task": "processes.port_kill"}
```

(Shown on several lines here; in the file it's one line.)

```mermaid
flowchart LR
    subgraph IN["model input"]
        os
        shell
        request
    end
    subgraph OUT["model output"]
        command
        safety
        explanation
    end
    subgraph META["bookkeeping only"]
        id
        category
        task
        eval_type["eval_type (eval only)"]
    end
```

| Field | Values | Meaning |
|-------|--------|---------|
| `id` | `train-000000`… | row number after shuffling; stable for a given build |
| `os` | `macos`, `debian` | `debian` = any apt-based distro (Debian, Ubuntu, Mint) |
| `shell` | `zsh`, `bash` | always `zsh` for macOS, `bash` for Debian |
| `request` | text | what the user typed after `shelp` |
| `command` | text, one line | the answer; empty only for `blocked` |
| `explanation` | text, ≤ 140 chars | one plain sentence shown under the command |
| `safety` | `safe`, `confirm`, `blocked` | how the CLI should treat the command |
| `category` | `files`, `git`, … | topic, for stats and error analysis |
| `task` | `processes.port_kill`, … | which seed task produced the row; search for it to fix a row |

## `eval.jsonl`

Same fields, plus `eval_type`:

| `eval_type` | Rows | Tests |
|-------------|------|-------|
| `paraphrase` | 331 | a known task with a wording never seen in training. **The main score.** |
| `unseen_task` | 72 | a task never seen at all. A generalisation gauge; expect low scores. |

Eval rows never have typo noise and never repeat a training request.

## `stats.json`

A quick summary, printed by `build.py` too:

```json
{
  "tasks": 611,
  "train_rows": 14047,
  "eval_rows": 403,
  "train_by_os":       {"macos": 7013, "debian": 7034},
  "train_by_safety":   {"safe": 11827, "confirm": 2220},
  "train_by_category": {"files": ..., "text": ..., ...},
  "eval_by_type":      {"paraphrase": 331, "unseen_task": 72},
  "eval_by_safety":    {...}
}
```

What to look for:

- **OS balance** near 50/50. A big skew teaches the model to prefer one OS.
- **Safety mix.** `blocked` is currently **0**: refusal seeds are not written
  yet (see [07](07-how-to.md)). Until they exist the model can't learn to refuse.
- **Category sizes.** Very small categories (`disk`) get learned less well.
  Add phrasings or tasks there if it matters.

## Handy commands for poking at the data

```bash
wc -l data/*.jsonl                                   # row counts
grep '"task": "network.local_ip"' data/train.jsonl   # all rows of one task
grep '"safety": "confirm"' data/train.jsonl | head   # sample confirm rows
shuf -n 5 data/train.jsonl                           # random sample (Linux; macOS: brew install coreutils → gshuf)
python3 -m json.tool data/stats.json                 # pretty stats
```

Next: [07 · How-to recipes →](07-how-to.md)
