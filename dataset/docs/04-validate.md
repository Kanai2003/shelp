# 04 · Validate (`validate.py`)

A tiny model copies whatever you show it, **including mistakes**. One broken
command repeated across 100 rows teaches 100 times. `validate.py` is the safety net.

```bash
python3 validate.py                   # prints OK, or the errors (exit code 1)
python3 validate.py --check-binaries  # also lists programs missing on this machine
```

Run it after every `build.py`.

## What it checks

```mermaid
flowchart TD
    L["load data/train.jsonl<br/>and data/eval.jsonl"] --> R["for every row"]
    R --> C1["all fields present?"]
    R --> C2["shell matches OS?<br/>macos→zsh, debian→bash"]
    R --> C3["safety is safe/confirm/blocked?"]
    R --> C4["blocked ⇔ empty command?"]
    R --> C5["one line each, no leftover {{slot}},<br/>no stray spaces?"]
    R --> C6["request ≤ 120 chars,<br/>explanation ≤ 140 chars?"]
    R --> C7["round-trips through<br/>prompt_format?"]
    L --> G1["ids unique across both files?"]
    L --> G2["no eval request in train?<br/>(leak)"]
    L --> G3["unseen_task rows really<br/>absent from train?"]
    L --> G4["every unique command passes<br/>bash -n (syntax check)?"]
    C1 & C2 & C3 & C4 & C5 & C6 & C7 & G1 & G2 & G3 & G4 --> OUT{"any errors?"}
    OUT -- no --> OK["print OK, exit 0"]
    OUT -- yes --> BAD["print up to 200 errors, exit 1"]
```

## Each check, and why it exists

| Check | Catches | Why it matters |
|-------|---------|----------------|
| Fields present | typos in `build.py`, hand-edited files | the trainer and export would crash or train on blanks |
| OS ↔ shell | a macOS row marked bash | the model must learn the pairing, not noise |
| Safety value | `"Safe"`, `"warn"` | the CLI only understands three labels |
| blocked ⇔ empty command | a refusal that still shows a command | refusals must not teach the harmful command |
| Single line, no `{{slot}}` | a slot with no pool value, a stray newline | the answer format is one field per line |
| Length limits | rambling explanations | short output = faster and more reliable for 135M |
| Round-trip | a command containing `\nsafety:` or similar | if the CLI can't parse the answer back, the row is useless |
| Unique ids | build bug | ids are used to trace eval results back to rows |
| Leak | eval phrasing also in train | scores would look better than reality |
| Identity answers | an identity row with a command, without "shelp" or `{variant}`, naming a base model (SmolLM, Gemma, Llama…), or claiming to browse, remember or run commands | the model must name itself, stay true for every base model and never overclaim |
| `{variant}` placement | the placeholder in a request, a command, or a non-identity answer; an answer over 140 chars once the longest model name is filled in | only identity answers get the model name |
| Unseen-task check | a task id both in `UNSEEN_TASKS` and train | that eval number would be meaningless |
| `bash -n` | unbalanced quotes, `do` without `done`, bad `$(` | broken commands are the worst thing to teach |

**About `bash -n`.** It only checks that a command *parses*; it never runs it.
zsh commands are checked with bash too. For simple one-liners the two shells
agree, so this catches real mistakes, but it can't prove a macOS command
*works*. That still needs a real Mac.

## `--check-binaries`

For Debian rows, it takes the first program name of each part of the command
(after `sudo`, `nohup`, etc.) and asks whether it's installed on **this** machine.

```
Programs not installed here (debian rows using them):
  convert              19     ← ImageMagick, optional, explanation says "Needs ImageMagick"
  whois                16
  do                   16     ← false alarm: shell keyword in a for-loop
  ...
```

This is **informational**, not an error. Many tools are optional extras. It's
useful for spotting typos in program names (`grpe` would show up here). Shell
keywords like `do`/`done` appear because the detector is deliberately simple.

## Reading an error

Errors look like:

```
train-003462 [files.delete_dir] explanation empty or longer than 140 chars (151): 'wipe the old_stuff directory'
└── row id   └── task id        └── what is wrong                                 └── the request
```

The **task id** tells you which seed to fix: `files.delete_dir` is the task
`"delete_dir"` in `seeds/files.py`. Fix it there, then run `build.py` and
`validate.py` again. Never patch `data/` by hand; the next build overwrites it.

## How validate relates to build's own checks

Some mistakes are caught earlier, in `build.py`, because only the build still
knows which slot came from where:

```mermaid
flowchart LR
    subgraph B["build.py stops on"]
        B1["slot with no pool"]
        B2["command needs a value<br/>the request doesn't mention"]
        B3["same request,<br/>different commands"]
    end
    subgraph V["validate.py reports"]
        V1["format and schema"]
        V2["syntax"]
        V3["leakage"]
        V4["label consistency"]
    end
    B --> D[(data/)] --> V
```

Next: [05 · Prompt format and export →](05-prompt-format-and-export.md)
