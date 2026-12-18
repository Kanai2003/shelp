# 05 · Prompt format and export

Two small files decide **exactly what text the model reads and writes**:

- `prompt_format.py`: the layout itself (plus a parser). It lives in `training/` at the
  repository root (`training/prompt_format.py`), because training, the dataset scripts and
  the eval all share it. Each script that needs it adds `training/` to `sys.path`
  (one line next to its imports), so `from prompt_format import ...` works from anywhere.
- `export.py`: applies that layout to every row and writes trainer-ready files

## From a row to what the model sees

```mermaid
flowchart TD
    ROW["data/train.jsonl row<br/>os, shell, request,<br/>command, safety, explanation, ..."]
    ROW --> UM["user_message()<br/>os: macos<br/>shell: zsh<br/>request: ip address"]
    ROW --> AM["assistant_message()<br/>command: ipconfig getifaddr en0<br/>safety: safe<br/>explanation: Prints this ..."]
    SP["SYSTEM_PROMPT<br/>fixed instruction text"]
    SP --> MSG["messages = [system, user, assistant]"]
    UM --> MSG
    AM --> MSG
    MSG --> FILE["data/export/train.jsonl"]
    FILE --> TRN["trainer applies SmolLM2<br/>chat template"]
    TRN --> TXT["final text the model trains on"]
```

The bookkeeping fields (`id`, `category`, `task`, `eval_type`) are dropped here.
The model never sees them.

## What one training example finally looks like

After the trainer applies SmolLM2's chat template, one example becomes this text:

```
<|im_start|>system
You are shelp. Turn the request into one shell command for the given OS and shell. Answer with three lines: command, safety (safe, confirm or blocked), explanation. If it is not a shell task, leave command empty and set safety to blocked.<|im_end|>
<|im_start|>user
os: macos
shell: zsh
request: ip address<|im_end|>
<|im_start|>assistant
command: ipconfig getifaddr en0
safety: safe
explanation: Prints this computer's local network IP address.<|im_end|>
```

The model learns: *after text shaped like the system and user parts, produce text
shaped like the assistant part.* Trainers can be set to score only the
assistant part ("completion-only" or "assistant-only" loss), so the model isn't
graded on repeating the question. Turn that on when you train.

## `prompt_format.py`, piece by piece

| Name | What it is |
|------|-----------|
| `SYSTEM_PROMPT` | Fixed instruction text sent with every example. Kept short: it costs tokens on every row. We pass our own because SmolLM2's template otherwise inserts a generic default one. |
| `user_message(os, shell, request)` | Builds the three-line input. |
| `assistant_message(command, safety, explanation)` | Builds the three-line answer. |
| `parse_assistant(text)` | Reads model output back into `{"command", "safety", "explanation"}`. Missing lines become `""`. Extra lines are ignored. |

### Why `key: value` lines instead of JSON?

Compare what the model would have to write for a command with quotes:

```
JSON:   {"command": "grep -rn 'TODO' . | sed \"s/x/y/\"", ...}     ← must escape " and \
Lines:  command: grep -rn 'TODO' . | sed "s/x/y/"                    ← copy the command as is
```

A 135M model makes escaping mistakes often, and one wrong backslash breaks the
whole JSON. With lines, the command is written exactly as you'd type it, and
`parse_assistant` just splits on the first `:` of each line.

### Why order: command, safety, explanation?

The model writes left to right. Writing the **command first** lets the safety
label depend on the command it just wrote (`rm …` → `confirm`). The explanation
comes last because it's the least critical. If generation is cut short, we still
have the command and label.

## The same file is used twice

This is the most important idea on this page:

```mermaid
sequenceDiagram
    participant PF as prompt_format.py
    participant EX as export.py (now)
    participant CLI as shelp app (app/src/prompt.rs)
    participant M as model

    Note over EX,PF: Training time
    EX->>PF: user_message(...) + assistant_message(...)
    PF-->>EX: exact text
    EX->>EX: write data/export/*.jsonl

    Note over CLI,M: Every time you run shelp "..."
    CLI->>CLI: user_message(os, shell, request)<br/>(Rust copy of the same layout)
    CLI->>M: system + user, apply same chat template
    M-->>CLI: "command: ...\nsafety: ...\nexplanation: ..."
    CLI->>CLI: parse_answer(output)
```

If the app built its prompt even slightly differently (say `OS:` instead of
`os:`, or a different system prompt), the model would see something it was never
trained on, and a tiny model gets noticeably worse. The Python side imports one
shared file; the Rust app (`app/src/prompt.rs`) is a byte-exact copy with its own
tests. **If you change `training/prompt_format.py`, change `prompt.rs` too** and retrain.

`validate.py` also uses `parse_assistant` to prove every training answer can be
parsed back exactly (the "round-trip" check).

## `export.py`

```bash
python3 export.py                      # messages format (default)
python3 export.py --format completion  # prompt / completion pairs
```

Reads `data/train.jsonl` and `data/eval.jsonl` and writes `data/export/train.jsonl`
and `data/export/eval.jsonl`.

| Format | Line looks like | Use with |
|--------|-----------------|----------|
| `messages` | `{"messages": [{"role":"system",...},{"role":"user",...},{"role":"assistant",...}]}` | Hugging Face TRL `SFTTrainer`, most chat fine-tuning tools. They apply the model's chat template. |
| `completion` | `{"prompt": "<system>\n\n<user>\n", "completion": "<answer>"}` | Tools that want raw prompt/answer text with no chat template |

### Why export is a separate step

```mermaid
flowchart LR
    D["data/train.jsonl<br/>plain fields<br/>(model-agnostic)"] --> E1["export.py --format messages"] --> S["SmolLM2 via TRL<br/>template: im_start/im_end"]
    D --> E2["export.py --format messages"] --> G["Gemma 3 via TRL<br/>template: start_of_turn"]
    D --> E3["export.py --format completion"] --> O["other tools"]
```

The dataset stays the same; only the wrapping changes. Switching from SmolLM2 to
Gemma 3 needs no rebuild, because the trainer picks up each model's own template.

## Size, in tokens

Each example is about **400 characters ≈ 115 tokens**, and the longest is about
545 characters. SmolLM2-135M handles 8,192 tokens, so length is never a problem.
The full train set is about **1.6 million tokens per epoch** (one pass over all
rows). That's small enough that an epoch takes minutes on a single GPU or an
Apple Silicon Mac.

Next: [06 · Data files →](06-data-files.md)
