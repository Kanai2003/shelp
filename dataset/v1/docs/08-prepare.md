# 08 · Prepare (`prepare.py`): final training files

`build.py` makes the dataset. `prepare.py` makes it **ready to train on**: it
checks every row again, fixes or drops bad ones, balances categories, splits the
held-out data, and writes the files in the chat format SmolLM2 fine-tuning reads.

```bash
python3 build.py
python3 prepare.py                                   # basic
python3 prepare.py --zsh /path/to/zsh \
                   --tokenizer HuggingFaceTB/SmolLM2-135M-Instruct   # full checks
```

- `--zsh`: syntax-check macOS rows with real zsh. Without it, zsh on PATH is
  used, or bash as a fallback (the report says which).
- `--tokenizer`: measure exact token lengths with SmolLM2's chat template.
  Needs `pip install transformers` (PyTorch not required).

## The stages

```mermaid
flowchart TD
    IN["data/train.jsonl + data/eval.jsonl<br/>(from build.py)"] --> P1["1 · parse<br/>valid JSON?"]
    P1 --> P2["2 · fields<br/>present, known values,<br/>one line, length limits"]
    P2 --> P3["3 · safety<br/>blocked ⇔ empty command<br/>risky command never 'safe'<br/>same command = same label"]
    P3 --> P4["4 · syntax<br/>macOS: zsh -n<br/>Debian: bash -n"]
    P4 --> P5["5 · duplicates<br/>exact + near-duplicates<br/>conflicting answers"]
    P5 --> P6["6 · leakage<br/>eval rows equal or<br/>near-equal to train → drop"]
    P6 --> P7["7 · split<br/>eval → valid + test"]
    P7 --> P8["8 · balance<br/>repeat small categories"]
    P8 --> OUT["data/final/<br/>train · valid · test<br/>report.json · dropped.jsonl"]
    P1 & P2 & P3 & P4 & P5 & P6 -. dropped rows + reason .-> DR["dropped.jsonl"]
```

### Fix or drop?

A row is **fixed** only when the right answer is certain; otherwise it is **dropped**
and listed in `dropped.jsonl` with the reason.

| Problem | Action |
|---------|--------|
| extra spaces, `"Safe"` instead of `"safe"`, wrong shell for the OS | fixed |
| command deletes, kills, uses sudo… but labelled `safe` | fixed: raised to `confirm` |
| same command labelled differently in two rows | fixed: strictest label everywhere |
| invalid JSON, missing field, unknown OS, too long, unfilled `{{slot}}` | dropped |
| `blocked` with a command, or a command missing on a non-blocked row | dropped |
| command fails `zsh -n` / `bash -n` | dropped |
| same request, different answers: one answer is the majority | minority dropped |
| same request, different answers, no majority | all dropped (the request is ambiguous) |
| exact duplicate, or more than two spellings of one request | extras dropped |
| eval row equal to a train request, or one or two typos away | eval row dropped (leak) |

**Letter case.** "find ERROR in app.log" and "find error in app.log" need
different commands, so a difference in case is *not* treated as a conflict.

**Near-leak threshold.** Fuzzy matching only applies to longer requests (12+
characters: 1 typo, 25+: 2 typos). In short requests a letter or two changes the
meaning: "mkdir x" vs "rmdir x", "internal ip" vs "external ip".

### Splitting: train, valid, test

```mermaid
flowchart LR
    T["train rows"] --> FT["final train.jsonl<br/>the model learns from these"]
    E["eval rows"] --> PA["paraphrase rows"]
    E --> UN["unseen_task rows"]
    PA -- "half of the tasks" --> V["valid.jsonl<br/>loss checked during training"]
    PA -- "other half" --> TE["test.jsonl<br/>final score, after training"]
    UN --> TE
```

- **valid** is watched *during* training to spot overfitting (its loss goes up
  while train loss keeps going down → stop).
- **test** is only used *after* training. Keeping it separate from valid means
  decisions made while watching valid can't sneak into the final score.
- Paraphrase rows are split **by task**, so a task's held-out wording is never
  in both.
- Categories in `SPLIT_SEPARATELY` (now `identity`) are shuffled into valid and
  test on their own. Adding them left every earlier valid/test row where it was,
  so scores stay comparable with the baseline runs.

### Balancing

Some categories are much smaller than others (dev_build: 80 rows; files: 2,707).
Small categories get their rows **repeated** up to `--floor` rows (default 400),
but at most `--max-repeat` times their size (default 3×). **Nothing is dropped**,
so the general system data stays as it is.

Repeated rows are intentional duplicates inside the final `train.jsonl`. They
work like giving those examples more weight.

## Output: `data/final/`

| File | What |
|------|------|
| `train.jsonl`, `valid.jsonl`, `test.jsonl` | **feed these to the trainer** (chat format below) |
| `rows/{train,valid,test}.jsonl` | the same rows with all fields (`task`, `category`, `eval_type`…): use for scoring and error analysis |
| `dropped.jsonl` | every dropped row with its reason |
| `report.json` | counts, fixes, balance plan, token lengths, one fully rendered example |

### The chat format

Each line is a **conversational prompt/completion** pair:

```json
{"prompt": [{"role": "system", "content": "You are shelp. ..."},
            {"role": "user", "content": "os: debian\nshell: bash\nrequest: verbose ssh to raspberrypi.local as pi"}],
 "completion": [{"role": "assistant", "content": "command: ssh -v pi@raspberrypi.local\nsafety: safe\nexplanation: Connects with debug output to see why SSH fails."}]}
```

Hugging Face TRL's `SFTTrainer` reads this directly, applies SmolLM2's chat
template, and by default **only trains on the completion** (the answer). That's
what we want: the model shouldn't spend effort learning to repeat the question.

After the template is applied, the model sees exactly:

```
<|im_start|>system
You are shelp. Turn the request into one shell command ...<|im_end|>
<|im_start|>user
os: debian
shell: bash
request: verbose ssh to raspberrypi.local as pi<|im_end|>
<|im_start|>assistant
command: ssh -v pi@raspberrypi.local
safety: safe
explanation: Connects with debug output to see why SSH fails.<|im_end|>
```

`export.py` (page [05](05-prompt-format-and-export.md)) still exists for other
formats. `prepare.py` is the one to use for training.

Next: [09 · Eval with Ollama →](09-eval.md)
