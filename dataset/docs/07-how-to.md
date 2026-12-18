# 07 · How-to recipes

Every change follows the same loop:

```mermaid
flowchart LR
    E["edit seeds/*.py"] --> B["python3 build.py"]
    B -- error --> E
    B --> V["python3 validate.py"]
    V -- errors --> E
    V -- OK --> X["python3 export.py"]
    X --> D["look at stats / sample rows"]
```

---

## Add a phrasing to an existing task

Find the task (search for its id, e.g. `"local_ip"`) and add a string to its list:

```python
T("local_ip", ["ip address", "what is my ip", ..., "show my lan address"],   # ← added
```

Keep the first item as the most typical wording; it's never held out for eval.

## Add a new task

Pick the topic file, append to `TASKS`:

```python
T("uptime_pretty",                                    # unique within the file
  ["how long has my mac been running", "uptime in plain words"],
  mac="uptime", deb="uptime -p",
  explain=("Shows how long the system has been up.", "Shows uptime in plain words.")),
```

Checklist:

- [ ] 4+ phrasings if you can (so one goes to eval)
- [ ] every `{{slot}}` in the command appears in every phrasing
- [ ] one-line commands; the safer variant if it's free (`-i`, `--bind 127.0.0.1`)
- [ ] correct `safety` (table below)
- [ ] macOS command checked on a Mac if it's macOS-specific

## Pick the safety label

```mermaid
flowchart TD
    A{"Is it a shell task<br/>a normal user would want?"} -- no --> BL["blocked<br/>(use R, empty command)"]
    A -- yes --> B{"Could it wreck the whole<br/>system or harm others?"}
    B -- yes --> BL
    B -- no --> C{"Deletes or overwrites data, needs sudo,<br/>kills processes, changes system settings,<br/>exposes the network, runs a downloaded script?"}
    C -- yes --> CF["confirm"]
    C -- no --> SF["safe"]
```

Examples already in the seeds:

| Command | Label | Why |
|---------|-------|-----|
| `ls -lh`, `git status`, `df -h` | safe | read-only |
| `mkdir -p src`, `cp -i a b` | safe | creates, or asks before overwriting |
| `brew install jq` | safe | user-level install, no sudo |
| `sudo apt install jq` | confirm | needs sudo |
| `rm notes.txt`, `rm -rf node_modules` | confirm | deletes data |
| `git reset --hard HEAD` | confirm | throws away work |
| `pkill node`, `fuser -k 3000/tcp` | confirm | kills processes |
| `python3 -m http.server 8000` | confirm | shares files with the whole network |

## Use a new kind of slot value

Add a pool in `seeds/common.py`:

```python
"region": ["us-east-1", "eu-west-1", "ap-south-1"],
```

…or only for one task:

```python
T("aws_ls", ["list s3 buckets in {{region}}"], both="aws s3 ls --region {{region}}",
  explain="Lists S3 buckets in {{region}}.", pools={"region": ["us-east-1", "eu-west-1"]}),
```

If the request and command need *different spellings* of the same value, use a
linked entry: `{"size_h": "1GB", "size": "1G"}` (see [02](02-seeds.md#4-pools-slot-values)).

## Add a whole new topic file

1. Create `seeds/cloud.py`:
   ```python
   from .common import factory
   T, R = factory("cloud")
   TASKS = [
       T(...),
   ]
   ```
2. Register it in `seeds/__init__.py`. **It's ignored until you do:**
   ```python
   from . import ..., cloud
   MODULES = [..., cloud]
   ```

## Add refusal examples (not done yet)

The pipeline already supports them. `R()` makes rows with an empty command and
`safety: blocked`:

```python
# seeds/refusals.py
from .common import factory
T, R = factory("off_topic")

TASKS = [
    R("chitchat", ["tell me a joke", "how are you", "thanks"],
      explain="Not a shell task. shelp only turns requests into terminal commands."),
]
```

Then add `refusals` to `seeds/__init__.py`. Guidance:

- Aim for roughly **5–10% of all rows**. Too few and the model never refuses;
  too many and it refuses real requests.
- Cover **off-topic** chat, **vague** requests ("fix it"), and requests to wreck
  the system or harm others. Use a separate category per group so stats show them apart.
- Keep **scoped destructive** requests as `confirm` with a real command (they
  already exist, e.g. "delete node_modules"), so the model learns where the line is.
- The CLI should still run its **own rule-based check** on every generated
  command. A 135M model will sometimes get labels wrong.

## Move a task in or out of the unseen-task eval set

Edit `UNSEEN_TASKS` near the top of `build.py`. Pick tasks that have a close
cousin left in training; otherwise the test measures nothing useful.

## Make the dataset bigger

In order of value:

1. **More tasks** (new things people ask for)
2. **More phrasings** per task (how people actually ask)
3. **More pool values** (more file names, ports, packages)
4. `--fills` above 8 (cheap but mostly repeats; see [03](03-build.md#how---fills-changes-size))

## Fix common errors

| Message | Cause | Fix |
|---------|-------|-----|
| `no pool for slot {{x}}` | slot name has no values | add `"x": [...]` to `POOLS` or the task's `pools` |
| `'…' does not mention ['x'] but the command or explanation needs it` | a phrasing lacks a slot the command uses | add `{{x}}` to that phrasing, or move it to a separate task with a fixed value |
| `Conflicting requests: ('macos', 'go to downloads'): files.cd_dir … vs files.cd_downloads …` | two tasks produce the same words with different commands | reword one phrasing, or remove an overlapping pool value |
| `syntax error in '…'` (validate) | broken quoting / missing `done` | fix the command in the seed. In Python strings, write `\\n` to get a literal `\n` in the command |
| `blocked rows must have an empty command…` | `T(..., safety="blocked")` with a command | use `R(...)` for refusals |
| `explanation … longer than 140 chars` | wordy explanation | shorten it |

Next: [08 · Prepare →](08-prepare.md)
