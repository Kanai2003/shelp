# shelp dataset v2

v1 memorised (45% exact on held-out rows, 4% on unseen tasks; "older than" became
`-mtime -N`, "do you have internet" became `ping`). v2 is built to **generalise**: many
more tasks (curated + tldr-pages), at least 10 varied wordings per task and OS,
parameters that change from row to row, and a **family-level split** so the test set
measures tasks the model never saw. Shared contract: [CONTRACT.md](CONTRACT.md).
The prompt format is unchanged from v1 (`training/prompt_format.py`).

## One command

```bash
python3 dataset/v2/make.py              # fetch, build, verify, split, rows, variants, validate
python3 dataset/v2/make.py --no-docker  # same, reusing local verification results in verify/
python3 dataset/v2/pack.py              # -> training/upload/shelp-data-v2.zip (Kaggle / Colab)
```

Stages (each is also a script you can run alone, from any directory):

| Stage | Script | Output |
|---|---|---|
| fetch | `fetch_tldr.py` | tldr-pages at a pinned commit in `.cache/tldr-dl/` (gitignored) |
| build | `build.py` | `catalog/debian.jsonl`, `catalog/macos.jsonl` (gitignored) |
| verify | `verify.py` | `verify/debian.json`, `verify/macos.json`, `verify/summary.json` (gitignored); catalog rewritten |
| split | `split.py` | `splits.json` (gitignored) |
| rows | `rows.py` | `data/final/` (gitignored) |
| variants | `make_variants.py` | `data/variants/shelp-s135/`, `data/variants/shelp-g270/` |
| validate | `validate.py` | exit 1 on any error (`--tokenizer` adds token counts, run it with `training/.cache/venv/bin/python`) |
| pack | `pack.py` | `training/upload/shelp-data-v2.zip` |

Everything is seeded and deterministic. Needs Python 3.10+, bash, curl; Docker only for
`verify` (skip with `--no-docker` once a full run has stored results, keyed by command). Generated data stays out of git; the scripts rebuild it.

## Where the tasks come from

| Source | Files | Notes |
|---|---|---|
| curated v2 | `curated/files.py text.py system.py net.py dev.py` | age (`+N` = older than, `-N` = within), size, names, perms, links, du/df, copy/move, grep/sed/awk/sort/uniq/wc/head/tail/cut/jq, processes & ports, system info, updates, packages, services (systemctl vs brew services/launchctl), journal/log, ufw, disks, cron, env vars, checksums, dates, clipboard (pbcopy vs xclip), open vs xdg-open, macOS (defaults, mdfind, caffeinate, diskutil, pmset), Linux (journalctl, ufw, lsblk), networking, archives, git (wide), docker/compose, node, python, rust, go, make |
| v1 seeds | `dataset/v1/seeds/*.py` (read-only, via `curated/v1_seeds.py`) | merged into the curated task when the command is the same |
| identity / refusals | `curated/nonshell.py` (+ v1 `seeds/identity.py`) | command `""`, safety `blocked`; adds "internet / offline / version" identity questions and refusal families (off-topic chat, vague, whole-system wrecks, malicious) |
| tldr-pages | `lib/tldr.py`, `lib/tldr_lists.py` | CC BY 4.0, see [ATTRIBUTION.md](ATTRIBUTION.md). Debian = linux page else common page; macOS = osx page else common page; only allow-listed tools |

Wordings: `lib/wording.py` turns a few base phrasings into up to 18 per task (frames such
as "how do i …", "command to …", "… please", noun and question frames, OS mentions
"on my mac" / "on ubuntu" only for that OS, synonym swaps outside slot values, terse
forms, a sparse typo). A wording that two tasks with different commands share is removed
(curated wins over tldr). Safety: `lib/policy.py` = v1's `CONFIRM_MARKERS` + v2 rules
(delete / overwrite / kill / upgrade / system-wide install / force push / service or
firewall changes = confirm; whole-system wrecks are never a command, only refusals).

## Catalog line (`catalog/<os>.jsonl`)

```json
{"task_id": "files.find_older_days", "family": "files.find_age", "os": "debian", "shell": "bash",
 "command": "find logs -type f -mtime +7", "alternatives": [], "safety": "safe",
 "explanation": "Lists files under logs last modified more than 7 days ago.",
 "wordings": ["find files older than 7 days in logs", "..."],
 "category": "shell", "source": "curated", "verified": "docker-ubuntu22.04", "common": true,
 "params": {"defaults": {"adir": "logs", "days": "7"},
            "template": {"command": "find {{adir}} -type f -mtime +{{days}}", "alternatives": [],
                         "explanation": "...{{adir}}...{{days}}...", "wordings": ["find files older than {{days}} days in {{adir}}", "..."]},
            "pools": {"adir": [".", "/var/log", "~/Downloads", "..."], "days": ["1", "2", "..."]}}}
```

- Top-level fields are concrete (the template filled with `params.defaults`), so the
  catalog can be used without knowing about templates. `params` is present when the task
  has slots; `params.template` + `params.pools` let a consumer (e.g. the app lookup)
  match "kill port 8080" and fill the command.
- `category`: `shell` | `identity` | `refusal` (non-shell lines: `command ""`, `blocked`,
  identity answers keep `{variant}`).
- `source`: `curated`, `curated:v1`, or `tldr:<common|linux|osx>/<page>` (those lines
  also carry `"tldr": {"description", "command"}`, the original example).
- `verified`: `docker-ubuntu22.04` (Debian, passed the Docker check), `tldr-osx`
  (macOS from tldr osx/common pages, zsh -n ok), `manual` (curated macOS I'm confident
  about, zsh -n ok; also identity/refusal lines), `""` (not verified: Debian commands
  that need a dev tool not in the image, a few macOS commands I can't vouch for).
  Debian commands that failed verification are not in the catalog.
- `common`: the everyday "common requests" set (only shell lines).

## Rows (`data/final/`, chat layout identical to v1)

```
data/final/train.jsonl valid.jsonl test.jsonl   {"prompt": [system, user], "completion": [assistant]}
data/final/rows/{train,valid,test,common}.jsonl {id, task_id, task, family, os, shell, request, command,
                                                 alternatives, safety, explanation, category, common,
                                                 source, split, eval_type}
data/final/report.json
```

- **train**: only train families; per (task, os) budget (common 30, curated 22, tldr 12,
  scaled to the target and capped by how many distinct requests a task can produce);
  slot values re-sampled per row; ~10% noisy copies (typo / capital / "?", never inside
  a value); identity + refusal ≈ 3–4% of rows; Debian/macOS ≈ 50/50.
- **valid / test**: shell rows only from valid / test families (`eval_type`
  `unseen_family`, 2 / 3 wordings per task and OS) + held-out wordings of identity and
  refusal tasks (`eval_type` `paraphrase`, never in train). No eval request equals a
  train request (checked).
- **common** (`rows/common.jsonl`, v2 extra): 2 new wordings per common (task, os), in
  neither the catalog nor train (`eval_type` `common_heldout`, field `family_split`
  says whether the task's family was trained on). Use it for the app (lookup + model)
  number; since the lookup table is built from catalog wordings, these rows test its
  fuzzy matching instead of exact hits.

`category` is `shell` / `identity` / `refusal`, so `eval/eval_ollama.py` scores identity
(`category == "identity"`) and refusals (blocked, not identity) as before.

## Split (`splits.json`)

`{"train": [families], "valid": [...], "test": [...]}`, ~80/10/10 by family, seed
`shelp-v2`. Families whose commands share an exact signature (program + subcommand +
flag set) are grouped so near-identical commands never straddle splits; groups with a
common task are split separately (so common tasks appear in valid/test); identity and
refusal families and very large groups (> 60 task-OS lines) stay in train.

## Per-model copies and the Kaggle zip

`make_variants.py` = v1's conversion: `{variant}` → `shelp:s135` / `shelp:g270`; ChatML
keeps the system turn, Gemma gets the system prompt on top of the user turn plus a blank
line. It does not touch `models/*/Modelfile`.

`training/upload/shelp-data-v2.zip` has the v1 layout, so the v1 notebooks work as is
(they look for `shelp_data_manifest.json` and glob `shelp-data*.zip`):

```
shelp_data_manifest.json        SHA-256 of every file, git commit, "dataset_version": "v2"
prompt_format.py                training/prompt_format.py
eval_ollama.py                  eval/eval_ollama.py
variants/shelp-s135/            manifest.json train.jsonl valid.jsonl test.jsonl rows/{valid,test,common}.jsonl
variants/shelp-g270/            (same)
catalog/debian.jsonl macos.jsonl   (extra: alternatives for equivalence scoring)
splits.json  ATTRIBUTION.md        (extra)
```

`variants/<slug>/manifest.json` has the v1 keys (`name`, `chat_format`, `splits.<s>.rows`, …)
plus `dataset_version` and `rows.{valid,test,common}`.

## Numbers

Full detail after a build: `data/build/build_report.json`, `data/build/split_report.json`,
`verify/summary.json`, `data/final/report.json`. The current build:

| | Debian | macOS |
|---|---|---|
| tasks (catalog lines) | 2,813 | 2,547 |
| families | 998 | 945 |
| common tasks | 567 | 573 |
| identity / refusal tasks | 16 / 4 | 16 / 4 |
| source: curated / curated:v1 / tldr | 497 / 308 / 2,008 | 512 / 319 / 1,716 |
| verified | docker-ubuntu22.04 2,667, manual 20, none 126 | tldr-osx 1,716, manual 824, none 7 |
| tasks train / valid / test | 2,311 / 253 / 249 | 2,061 / 249 / 237 |
| families train / valid / test | 809 / 92 / 97 | 753 / 96 / 96 |
| common tasks train / valid / test | 473 / 46 / 48 | 477 / 48 / 48 |

Families overall: 921 train / 110 valid / 110 test.

Docker check (`shelp-v2-verify:ubuntu22.04`, `--network none`, about 2 minutes): 2,667 Debian
commands pass (1,173 of them actually run on fixtures), 149 fail and are dropped
(82 missing programs, 15 run errors, 52 git/cargo subcommands such as `cargo clippy`,
`git filter-repo`), 126 dev-tool commands (docker, npm, cargo, ...) can't run in the image and are
kept with `verified: ""`. All 2,527 macOS shell commands pass `zsh -n`.

Rows: train 87,496 (Debian 43,461 / macOS 44,035; identity+refusal 4.0%; 4,521 noise
copies; at most 95 rows per task), valid 1,084, test 1,538, common 2,280 (1,140 common
tasks x 2 held-out wordings; family split 1,900 train / 188 valid / 192 test). Longest example
220 tokens (SmolLM2) / 211 (Gemma 3). `make.py --no-docker` takes about 70 s.
