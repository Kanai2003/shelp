# shelp v2 contract (shared by the v2 dataset, training, app lookup and eval work)

Goal: generalise instead of memorise. Target 90%+ on common requests (app = lookup table + model),
and a real held-out-task number for the model alone.

## Prompt format: UNCHANGED from v1
training/prompt_format.py (SYSTEM_PROMPT, user_message(os, shell, request), 3-line answer
`command: …\nsafety: safe|confirm|blocked\nexplanation: …`). os/shell pairs: debian/bash, macos/zsh.
The app (app/src/prompt.rs) is byte-identical to it. Do not change it.

## Catalog: dataset/v2/catalog/*.jsonl (written by the dataset work, read by everyone)
One line per (task, os):
{"task_id": "net.ip_local", "family": "net.ip", "os": "debian", "shell": "bash",
 "command": "hostname -I",                       # canonical answer
 "alternatives": ["ip -4 addr show", "..."],     # other commands that are ALSO correct (eval equivalence)
 "safety": "safe", "explanation": "Prints this computer's local network IP address.",
 "wordings": ["what is my ip address", "show my local ip", ... >= 10],
 "params": {...} optional, "source": "curated|tldr:<page>", "verified": "docker-ubuntu22.04|tldr-osx|manual",
 "common": true|false}                           # true = in the "common requests" set
- family = group of closely related tasks; the train/valid/test split is BY FAMILY, so test families are never seen in training.
- split file: dataset/v2/splits.json {"train": [family...], "valid": [...], "test": [...]} (~80/10/10 by family, seeded).
- Non-shell / identity / refusal tasks: command "" and safety "blocked" (identity answers keep the {variant} placeholder).

## Training rows: dataset/v2/data/ (gitignored, generated)
data/final/{train,valid,test}.jsonl in the same chat layout as v1 data/final (system,user | assistant),
data/final/rows/{valid,test}.jsonl eval rows: {task_id, family, os, shell, request, command, alternatives, safety, explanation, category, common}.
Then dataset/v1/make_variants.py-style per-model copies under data/variants/<slug>/ (same layout as v1, so the zip/notebook flow is the same).
Size target 50k-100k rows, >= 10 wordings per task per OS.

## Lookup table (app)
Built ONLY from catalog entries with common=true AND verified != "" (script in app/ or packaging/), shipped with the app.
For eval: report model-only on held-out test families, and app (lookup+model) on the common set. Lookup
coverage of test families must be reported separately so numbers aren't inflated.

## Versions
v2 models keep the names shelp:g270 / shelp:s135 (version label v2 in files: shelp-g270-v2.gguf etc. until released).
Licenses: tldr-pages content is CC BY 4.0 -> attribution in dataset/v2/ATTRIBUTION.md and in the app's THIRD_PARTY notes if lookup uses it.
