# 02 · Seeds (`seeds/`)

The seeds are the **only hand-written data**. Everything else is generated from them.

## Why seeds instead of writing rows directly?

Writing 11,000 rows by hand is slow, and it's easy to make the macOS and Linux
versions drift apart. Instead you write a **task** once and the build multiplies it:

```mermaid
flowchart LR
    T["1 task<br/>processes.port_kill"] --> P["7 phrasings<br/>'free up port {{port}}'<br/>'kill port {{port}}' ..."]
    P --> O["× 2 OSes<br/>macOS + Debian"]
    O --> F["× up to 8 port values<br/>3000, 8080, 5432 ..."]
    F --> R["≈ 107 train rows<br/>+ 2 eval rows"]
```

That one task (in `seeds/processes.py`) really does become 107 training rows and
2 eval rows.

## Anatomy of a task

Here is that task, with every part labelled:

```python
T("port_kill",                                          # ① short id → full id "processes.port_kill"
  ["kill whatever is on port {{port}}",                 # ② phrasings: ways a user might ask
   "free up port {{port}}",                             #    {{port}} is a slot
   "kill process using port {{port}}",
   "port {{port}} already in use",
   "stop the server on port {{port}}",
   "address already in use {{port}}",
   "kill port {{port}}"],
  mac="lsof -ti tcp:{{port}} | xargs kill",             # ③ macOS (zsh) command
  deb="fuser -k {{port}}/tcp",                          # ④ Debian/Ubuntu (bash) command
  safety="confirm",                                     # ⑤ safe | confirm | blocked
  explain="Stops the process listening on port {{port}}.")  # ⑥ one-line explanation
```

```mermaid
flowchart TD
    TASK["Task processes.port_kill"]
    TASK --> REQ["requests<br/>macos: [7 phrasings]<br/>debian: [7 phrasings]"]
    TASK --> CMD["commands<br/>macos: lsof -ti ...<br/>debian: fuser -k ..."]
    TASK --> EXP["explanations<br/>macos: Stops the process ...<br/>debian: Stops the process ..."]
    TASK --> SAF["safety<br/>macos: confirm<br/>debian: confirm"]
    TASK --> POOL["pools (optional)<br/>task-specific slot values"]
```

Internally every field is stored **per OS** (a dict with `macos` and `debian` keys).
The `T()` helper fills those dicts for you, so seed files stay short.

## `seeds/common.py`: the toolbox

This file defines four things.

### 1. `Task`: the shape of a task

A small dataclass with `id`, `category`, `requests`, `commands`, `explanations`,
`safety`, `pools`. Its `oses` property lists the OSes that have a command, so a
macOS-only task produces no Debian rows.

### 2. `factory(category)` → `T` and `R`

Every seed file starts with:

```python
from .common import factory
T, R = factory("network")
```

This gives two helpers already tagged with the category:

| Helper | Use for | Command | Safety |
|--------|---------|---------|--------|
| `T(...)` | normal tasks | from `both=` / `mac=` / `deb=` | whatever you pass (default `safe`) |
| `R(...)` | refusals | always empty `""` | always `blocked` |

### 3. Shortcuts `T()` understands

| You write | Meaning |
|-----------|---------|
| `both="ls -lh"` | Same command on both OSes |
| `mac="sw_vers", deb="cat /etc/os-release"` | Different command per OS |
| only `mac=...` | macOS-only task (no Debian rows) |
| only `deb=...` | Debian-only task (no macOS rows) |
| `explain="text"` | Same explanation for both |
| `explain=("mac text", "debian text")` | Tuple = (macOS, Debian) |
| `safety=("safe", "confirm")` | Tuple again, e.g. `brew install` is safe but `sudo apt install` needs confirm |
| `requests=[...]` | Same phrasings for both OSes |
| `requests={"both": [...], "macos": [...], "debian": [...]}` | Shared phrasings plus OS-specific ones, e.g. "reload zshrc" only for macOS |
| `pools={"mins": ["10", "30"]}` | Slot values used only by this task |

### 4. `POOLS`: slot values

A big dict from slot name to values:

```python
"port": ["3000", "8080", "5432", "8000", "5173", "9000", "4000", "6379", "8888"],
"pkg":  ["htop", "wget", "jq", "tree", "ripgrep", ...],
```

**Linked slots.** Some pool entries are dicts that set *several* slots at once,
so the request and the command stay consistent:

```python
"size_h": [{"size_h": "100MB", "size": "100M"}, ...]
```

```mermaid
flowchart LR
    PICK["pick entry<br/>{size_h: 100MB, size: 100M}"] --> RQ["request:<br/>'files larger than 100MB'"]
    PICK --> CM["command:<br/>find . -type f -size +100M"]
```

The user writes "100MB" but `find` wants `+100M`. A linked entry keeps both in
step. The same trick pairs a video file with its base name (`clip.mov` → `clip.mp4`),
and an app's display name with its Homebrew name (`VS Code` → `visual-studio-code`).

## The topic files

Each file defines a list called `TASKS`. Nothing else is needed.

| File | Category | Examples of tasks |
|------|----------|-------------------|
| `files.py` | files | list, find, copy, move, delete, sizes, permissions, checksums |
| `text.py` | text | cat/head/tail, grep, sed replace, sort/uniq, csv/json, clipboard, `man` |
| `system.py` | system | OS version, CPU/RAM/disk, battery, env vars, shell config, services, shutdown |
| `processes.py` | processes | ps, kill, ports, background jobs, top CPU/memory users |
| `network.py` | network | IPs, ping, DNS, curl, ssh/scp, keys, web server, Wi-Fi, firewall |
| `packages.py` | packages | brew/apt install/remove/upgrade, pip, npm, cargo, Xcode tools |
| `git.py` | git | status, diff, commit, branches, push/pull, reset, stash, tags |
| `archives.py` | archives | zip/unzip, tar.gz, gzip, 7z |
| `dev.py` | dev | venv, docker, compose, timestamps, uuid, passwords, databases, tmux |
| `media_disk.py` | media, disk | ffmpeg, image resize/convert, PDFs, disks, USB, Time Machine |
| `devservers.py` | devservers | **developer:** which port a Next.js/Vite/Node/Django/Flask/FastAPI… server uses, kill it, start it, open localhost |
| `identity.py` | identity | questions about shelp itself: name, creator, purpose, limits, "are you ChatGPT/Gemma". No command, `blocked`; answers use the `{variant}` placeholder for the model's own name ([10](10-variants.md)) |
| `devtools.py` | dev_node, dev_python, dev_docker, dev_build, dev_logs_env, dev_ssh, dev_git, dev_resources | **developer:** npm/pnpm/yarn/bun, pip/venv/uv/poetry, docker compose, tests and builds, logs, env vars, SSH, git extras, memory/CPU/disk used by dev tools |

## `seeds/__init__.py`: the collector

```python
from . import archives, dev, devservers, devtools, files, git, identity, media_disk, network, packages, processes, system, text
MODULES = [files, text, system, processes, network, packages, git, archives, dev, media_disk,
           devservers, devtools,
           identity]
ALL_TASKS = [task for module in MODULES for task in module.TASKS]
```

`build.py` only imports `ALL_TASKS`. **A new seed file is ignored until you add it here.**

```mermaid
flowchart LR
    F1[files.py] --> I["__init__.py<br/>ALL_TASKS"]
    F2[text.py] --> I
    F3[system.py] --> I
    F4["... other topic files"] --> I
    I --> B[build.py]
    C[common.py] -. T, R, POOLS .-> F1
    C -. T, R, POOLS .-> F2
    C -. T, R, POOLS .-> F3
    C -. POOLS .-> B
```

## Rules for writing good seeds

1. **First phrasing = the most typical one.** The build never holds it out for eval.
2. **Write 4+ phrasings** when you can. One of them is held out for eval (see [03](03-build.md)).
   Mix short ("disk space"), question ("how much free space") and casual ("is my disk full").
3. **Every slot the command uses must appear in every phrasing** (or be linked
   to one that does). Otherwise the model must guess a value it was never told.
   `build.py` stops with an error if you break this.
4. **One-line commands only.** Use `&&` or `;` to chain.
5. **Explanations short and plain**, at most 140 characters. Mention caveats
   ("Needs jq installed", "Check the disk number first").
6. **Same words, same answer.** If two tasks could both claim a phrasing, the
   build stops with "Conflicting requests". Make the wording more specific.
7. **Prefer the safer variant** when it costs nothing: `cp -i` (asks before
   overwriting), `--bind 127.0.0.1`, `--force-with-lease`.

Next: [03 · Build →](03-build.md)
