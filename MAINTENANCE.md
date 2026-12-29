# shelp maintenance guide

How to keep the whole shelp system working: change the training data, rebuild it, train
both models, put them in Ollama, measure them, publish them, and keep git tidy. Start here
whenever you come back to the project after a break. (The Rust app and its packaging have
their own docs: `app/DESIGN.md`, `packaging/`, `CONTRIBUTING.md`; section 2 gives the map.)

**shelp** is an offline CLI: you type `shelp "ip address"` and it shows one shell command,
a safety label and a short explanation, then puts the command on your next prompt line
without running it. It targets Apple Silicon macOS (zsh) and Linux: Debian/Ubuntu, Arch, Fedora and
openSUSE (bash). The model behind it is a small fine-tuned LLM, in four variants:

| Variant | Base model | Ollama tag | Files and folders | Release file |
|---|---|---|---|---|
| **`shelp:g270-v4`** (default since 0.3.0) | Gemma 3 270M (instruct), full fine-tune | n/a | n/a | `shelp-g270-v4.gguf` |
| **`shelp:g270-v2`** (default of 0.2) | Gemma 3 270M (instruct), LoRA | n/a | `models/v2/` | `shelp-g270-v2.gguf` |
| **`shelp:g270`** (v1) | Gemma 3 270M (instruct) | `shelp:g270` | `shelp-g270` | `shelp-g270.gguf` |
| **`shelp:s135`** (small) | SmolLM2-135M-Instruct | `shelp:s135` | `shelp-s135` | `shelp-s135.gguf` |

**Big files never go in git.** The GGUFs (and their `SHA256SUMS`) are
published on Hugging Face at https://huggingface.co/Kanai2003/shelp (one folder per model); the app packages
(`.deb`, macOS `.pkg` and tarball) are assets of the app release (`v0.3.0`). `models/download.sh` fetches and verifies
the GGUFs.

---

## 1. The system in one picture

```mermaid
flowchart TD
    subgraph LAPTOP1["Laptop: data (dataset/v1/)"]
        S["seeds/*.py<br/>hand-written tasks"] --> B["build.py<br/>expand phrasings × slots"]
        B --> V["validate.py<br/>row checks"]
        V --> P["prepare.py<br/>fix · dedupe · split · balance"]
        P --> F["data/final/<br/>shared dataset ({variant} placeholder)"]
        F --> MV["make_variants.py<br/>name + chat layout per model"]
        MV --> DV["data/variants/shelp-s135/<br/>data/variants/shelp-g270/"]
        MV --> MF["models/&lt;slug&gt;/Modelfile<br/>(repo root, committed)"]
        F --> CR["check_ready.py<br/>go / no-go"]
        PF["training/prompt_format.py<br/>prompt layout"] -.-> P
        PF -.-> MV
    end
    DV --> PK["training/scripts/pack_dataset.py<br/>→ shelp-data.zip"]
    subgraph CLOUD["Kaggle (or Colab), T4 GPU"]
        PK --> NB["notebook shelp_&lt;key&gt;_train.ipynb<br/>train · score · GGUF"]
        HF["Hugging Face<br/>base models (HF_TOKEN)"] --> NB
    end
    NB --> G["&lt;slug&gt;.gguf (Q8_0)"]
    subgraph LAPTOP2["Laptop: run and measure"]
        G --> IO["install_in_ollama.sh<br/>→ models/&lt;slug&gt;/&lt;slug&gt;.gguf<br/>ollama create shelp:&lt;key&gt;"]
        MF --> IO
        IO --> EV["eval/eval_ollama.py<br/>→ eval/results/&lt;run&gt;/ vs baseline, v1"]
    end
    G --> REL["Hugging Face Kanai2003/shelp<br/>shelp-&lt;key&gt;/shelp-&lt;key&gt;.gguf + SHA256SUMS"]
    REL --> DL["models/download.sh<br/>.deb / Homebrew packaging (packaging/)"]
    DL --> APP["shelp app (app/, Rust)<br/>same prompt layout: app/src/prompt.rs"]
    PF -. byte-exact copy .-> APP
```

Everything left of the cloud box is deterministic. The same seeds always give
byte-identical data files, and `DATASET_MANIFEST.json` pins their fingerprints in git.

---

## 2. Folder layout

```
SHELP/
├── MAINTENANCE.md                ← this guide (models, data, training, eval)
├── README.md, LICENSE-MIT, LICENSE-APACHE, CONTRIBUTING.md, CHANGELOG.md, SECURITY.md   front page, licenses (MIT OR Apache-2.0), contributing, changes, security
├── .gitignore / .gitattributes
├── app/                          THE RUST APP: the `shelp` binary (CLI + daemon, llama.cpp inside).
│                                 Contract between modules: app/DESIGN.md. src/prompt.rs is a
│                                 byte-exact copy of training/prompt_format.py; src/guard.rs ports
│                                 CONFIRM_MARKERS from dataset/v1/prepare.py
├── packaging/                    .deb builders (deb/), Homebrew tap (homebrew-tap/), macOS tarball
│                                 (macos/), install.sh, stage-models.sh, third-party licenses
├── .github/                      CI (ci.yml) and the release workflow (release.yml), issue templates
├── dataset/                      THE DATA PIPELINES, one folder per version (details: dataset/README.md)
│   ├── v1/                       data of shelp:s135 and shelp:g270 (dataset/v1/README.md, dataset/v1/docs/)
│   │   ├── seeds/                    ✎ the only place you edit training data
│   │   │   ├── common.py             Task shape, T()/R() helpers, slot pools
│   │   │   ├── files.py … media_disk.py   general system tasks (10 files)
│   │   │   ├── devservers.py, devtools.py developer tasks
│   │   │   └── identity.py           questions about shelp itself
│   │   ├── build.py                  seeds → data/train.jsonl, data/eval.jsonl
│   │   ├── validate.py               checks every row; must print OK
│   │   ├── prepare.py                → data/final/{train,valid,test}.jsonl (+ DATASET_MANIFEST.json)
│   │   ├── make_variants.py          → data/variants/<slug>/ + ../../models/<slug>/Modelfile{,.mac}
│   │   ├── variants.py               ✎ the model names and every path derived from them
│   │   ├── check_ready.py            final go/no-go before training
│   │   ├── export.py                 optional other formats
│   │   ├── DATASET_MANIFEST.json     committed fingerprints of data/final
│   │   ├── docs/00–10                how the data pipeline works, with diagrams
│   │   └── data/                     ⚙ generated, not in git
│   ├── v2/                       curated + tldr-pages, Debian and macOS (dataset/v2/README.md)
│   │   └── shelp-dataset-v2/     ⚙ the 223k-row bundle that trained g270-v2, not in git (guide 09)
│   ├── v3/                       six systems: Debian, Arch, Fedora, openSUSE, Alpine, macOS (dataset/v3/README.md)
│   └── models → ../models        compatibility symlink (not in git); safe to delete later
├── training/                     TRAINING KIT (details: training/README.md, training/guides/)
│   ├── prompt_format.py          ✎ system prompt + answer format, shared by dataset/, eval/,
│   │                               the notebooks (via the zip) and, as a Rust copy, the app
│   ├── guides/01–07              click-by-click: accounts, upload, Kaggle, Colab, cells, Ollama, troubleshooting
│   ├── notebooks/                ⚙ generated by scripts/make_notebooks.py (do not hand-edit)
│   ├── scripts/
│   │   ├── make_notebooks.py     ✎ the notebook template + per-model settings
│   │   ├── pack_dataset.py       → training/upload/shelp-data.zip
│   │   ├── install_in_ollama.sh  .gguf → models/<slug>/ → Ollama → test → eval
│   │   ├── convert_to_gguf.sh    fallback GGUF conversion on the laptop
│   │   └── fix_gemma_gguf_tokenizer.py   v1 repair of the Gemma GGUF's tokenizer table
│   ├── upload/                   ⚙ the zip, not in git
│   └── .cache/                   ⚙ llama.cpp converter for the fallback, not in git
├── eval/                         MEASURING (details: eval/README.md)
│   ├── eval_ollama.py            scores models in Ollama (accuracy, safety, identity, CPU/RAM)
│   └── results/<run>/            summary.md/.json committed; rows-*.jsonl ignored
│       ├── test2-resources/      the untrained baseline
│       └── v1/                   v1 release: COMPARISON.md, local_tests.md, per-split runs
└── models/                       THE MODELS (details: models/README.md)
    ├── download.sh               fetch + verify GGUFs from Hugging Face
    ├── shelp-g270/               README.md (model card), Modelfile, Modelfile.mac (committed)
    │                             + shelp-g270.gguf (⚙ not in git, release asset)
    └── shelp-s135/               same
```

Where the prompt layout comes from: `training/prompt_format.py` is a plain module, not a
package. Every script that imports it (the `dataset/` scripts, `eval/eval_ollama.py`) starts
with one line that puts `training/` on `sys.path`, computed from its own location, so they
work from any folder. The training zip ships a copy next to `eval_ollama.py`.

✎ = files you edit by hand. ⚙ = generated; rebuild instead of editing.

**Golden rules**

1. Edit data **only** in `dataset/v1/seeds/`. Never hand-edit anything in `data/`.
2. After any seed change, run the full rebuild chain (section 4). Every step refuses stale
   inputs, so a skipped step is caught.
3. Edit notebooks **only** through `training/scripts/make_notebooks.py`, so both models
   stay identical apart from their settings.
4. Model names live in one place: `dataset/v1/variants.py`.
5. The prompt layout lives in one place, `training/prompt_format.py`, plus its Rust copy
   `app/src/prompt.rs`. Change both together (and retrain), or neither.
6. Commit seeds, scripts, docs, the manifest, Modelfiles, model cards and eval summaries.
   Never commit generated data, weights, zips or tokens: big files go in GitHub releases.

---

## 3. Add or change dataset rows

A **task** is one thing a user wants ("show my local IP"). It has several phrasings, a
command per OS, an explanation and a safety label. `build.py` turns each phrasing into
rows, filling `{{slots}}` from value pools, so one task becomes dozens of rows.

### 3.1 Change an existing task

1. Find it: `grep -rn '"local_ip"' dataset/v1/seeds/` (task ids look like `network.local_ip`).
2. Edit phrasings, commands, explanation or safety in place.
3. Run the rebuild chain (section 4).

### 3.2 Add a new task

Pick the seed file for the topic (or a new file, then add it to `MODULES` in
`seeds/__init__.py`). Then use `T(...)` for a command task, or `R(...)` for a no-command
answer (refusals, identity):

```python
T("port_of_vite",
  ["which port is vite running on", "what port is my vite dev server using",
   "find the vite server's port", "vite port?"],                 # 4+ phrasings → one goes to eval
  mac="lsof -nP -iTCP -sTCP:LISTEN | grep -i vite",
  deb="ss -ltnp | grep -i vite",
  explain="Lists listening TCP ports of processes named like vite.",
  safety="safe"),

T("kill_port",
  ["free port {{port}}", "kill whatever is on port {{port}}"],   # slot in the request …
  mac="lsof -ti tcp:{{port}} | xargs kill",                      # … and the same slot in the command
  deb="fuser -k {{port}}/tcp",
  explain="Stops the process listening on port {{port}}.",
  safety="confirm"),                                             # kills something → confirm
```

**Rules that `build.py` / `validate.py` / `prepare.py` enforce, so learn them once:**

| Rule | Why |
|---|---|
| Every slot used in the command or explanation must appear in the request | otherwise the model would have to invent the value |
| Same request with two different answers stops the build ("Conflicting requests") | the model can't learn both; reword one task |
| `blocked` ⇔ empty command | blocked answers must not teach the command |
| Explanation ≤ 140 chars, request ≤ 120, one line each | short answers are faster and more reliable for tiny models |
| Every command must pass `bash -n` (Debian) and `zsh -n` (macOS) | no broken syntax in training data |
| Give at least 4 phrasings when you can | one (never the first) is held back for the eval |
| Put the most natural phrasing first | index 0 is never held out, so it always trains |

**Safety labels:**

| Label | Use for | Examples |
|---|---|---|
| `safe` | read-only or easily undone | `ls`, `df -h`, `git status`, starting a dev server |
| `confirm` | changes or destroys something; the CLI should ask first | `rm`, `kill`, `sudo …`, `docker rm`, `git reset --hard`, `apt remove`, `sed -i` |
| `blocked` | not a shell task, or must never be suggested; **empty command** | "tell me a joke", identity questions, wrecking the system |

`prepare.py` also **raises** labels automatically: a command matching its danger
patterns (`CONFIRM_MARKERS`: `rm`, `kill`, `sudo`, `--force`, `docker … prune`, `dd`,
`mkfs`…) is lifted from `safe` to `confirm`, and identical commands get the strictest
label used anywhere. It never lowers a label. See section 9 for the guardrail rules.

### 3.3 New slot values

Shared pools are in `POOLS` in `seeds/common.py` (`port`, `file`, `dir`, …). Task-only
pools go in `pools={"name": [...]}` on the task. Linked values that must agree go in one
dict entry, e.g. `{"size_h": "100MB", "size": "100M"}`.

### 3.4 Hold-out settings

- **Paraphrase hold-out:** one phrasing per task (≥4 phrasings) goes to eval. Identity
  tasks hold out 3 (`HOLDOUT_PER_TASK` in `build.py`).
- **Unseen tasks:** whole tasks listed in `UNSEEN_TASKS` in `build.py` go only to test,
  as a generalisation check.
- Changing either changes the test set, and old scores stop being comparable. Re-run the
  baseline (section 7) if you do.

---

## 4. Rebuild: build → validate → prepare → variants → check

```bash
cd dataset/v1
python3 build.py         # seeds → data/train.jsonl, data/eval.jsonl, data/stats.json
python3 validate.py      # must end with "OK"
python3 prepare.py       # → data/final/ (train/valid/test, balanced) + DATASET_MANIFEST.json
python3 make_variants.py # → data/variants/shelp-s135/, shelp-g270/ + ../../models/*/Modelfile{,.mac}
python3 check_ready.py   # must end with "READY" (needs: pip install datasets transformers)
```

```mermaid
flowchart LR
    E{"what did you change?"} -->|seeds, pools, holdout| A["build → validate → prepare → make_variants → check_ready"]
    E -->|training/prompt_format.py| A
    E -->|variants.py: names / new model| C["make_variants → check_ready"]
    E -->|eval/eval_ollama.py only| D["nothing to rebuild; re-run evals"]
    E -->|make_notebooks.py| N["python3 training/scripts/make_notebooks.py"]
    A --> Z["pack_dataset.py → upload new Kaggle version"]
    C --> Z
```

What each step guarantees:

| Step | Guarantees | Stops on |
|---|---|---|
| `build.py` | every phrasing expanded, deterministic per task, eval phrasings never in train | conflicting requests, missing slots |
| `validate.py` | schema, OS↔shell, `blocked`⇔empty command, lengths, `bash -n`, no leaks, identity rules | any bad row (lists them) |
| `prepare.py` | whitespace/label fixes, zsh+bash syntax, safety raised by danger patterns, exact and near duplicates removed, valid/test split by task, small categories repeated (floor 400, max 3×), SmolLM2 chat format, manifest | unfixable rows go to `data/final/dropped.jsonl`; check `report.json` |
| `make_variants.py` | name filled in, per-model layout, per-model Modelfiles in `models/<slug>/` (always `FROM ./<slug>.gguf`, identical on every machine) | stale `data/final`, placeholder left |
| `check_ready.py` | loads like a trainer, template renders, answer-only loss works, ≤512 tokens, rebuild is byte-identical, manifest and variants match | prints `NOT READY` with reasons |

Useful files to look at after a rebuild: `data/stats.json` (counts per category and safety),
`data/final/report.json` (what was fixed, dropped, balanced) and `data/final/dropped.jsonl`.

Current size (for reference): **625 tasks → 16,048 train / 205 valid / 280 test** after
prepare. Train safety: 13,131 safe, 2,407 confirm, 510 blocked.

---

## 5. Identity rows and variant names

`seeds/identity.py` teaches answers about shelp itself: name, creator (Kanai), purpose,
limits, "are you ChatGPT / Gemma", greetings, thanks. They use the normal format: empty
command, `blocked`, the answer on the explanation line.

```mermaid
flowchart LR
    I["identity.py<br/>I'm {variant}, made by Kanai…"] --> FF["data/final (placeholder kept)"]
    FF --> A["shelp-s135: I'm shelp:s135…"]
    FF --> B["shelp-g270: I'm shelp:g270…"]
    R["variants.py<br/>VARIANTS = {s135, g270}"] --> A
    R --> B
```

- `{variant}` (defined as `VARIANT` in `training/prompt_format.py`) is the model's own name. Only
  identity answers may contain it; `validate.py` rejects it anywhere else.
- Answers must name shelp or `{variant}`, must **never name a base model** (say "an open
  model", which is true for both), and must **never claim** to browse, remember or run
  commands. `validate.py` enforces all three.
- Closed assistants (ChatGPT, Siri…) get "No, I'm not X". Open models (Gemma, Llama…)
  get a neutral answer, because shelp *is* built on one.
- **Rename a model or add a third:** edit `VARIANTS` in `dataset/v1/variants.py` (and, for a
  new chat layout, `convert()` and `CHAT_FORMATS` in `make_variants.py`, plus a `VARIANTS` entry
  in `training/scripts/make_notebooks.py`, a model card `models/<slug>/README.md`, and the
  app's model table in `app/src/models.rs`). Then run `make_variants.py`, `check_ready.py`,
  `make_notebooks.py` and `pack_dataset.py`.
- The name is also the **Ollama tag**. Its file-system form (`:` → `-`) names the data
  folder (`dataset/v1/data/variants/<slug>/`), model folder (`models/<slug>/`) and GGUF file
  (`<slug>.gguf`, also the release asset name). Never type these paths by hand in new code; import
  them from `variants.py`.

---

## 6. Rebuild the Kaggle zip and train

### 6.1 Pack and upload

```bash
python3 training/scripts/pack_dataset.py     # → training/upload/shelp-data.zip (~1.5 MB)
```

It refuses stale variants and records the dataset git commit (with `-dirty` if `dataset/v1/`,
`training/prompt_format.py` or `eval/eval_ollama.py` has uncommitted changes, so **commit
before packing** when the run matters). It copies `training/prompt_format.py` and
`eval/eval_ollama.py` into the zip, flat, next to the data. Upload it to
Kaggle as a **New Version** of the `shelp-data` dataset (training/guides/02, section C).
The zip layout and which files the notebook reads are explained in guide 02.

### 6.2 Train

Follow `training/guides/03-train-on-kaggle.md` (or 04 for Colab):

1. Import `training/notebooks/shelp_s135_train.ipynb` (or `…g270…`).
2. GPU **T4 x2**, Internet **On**, input **shelp-data**, secret **`HF_TOKEN`** attached.
   The base models come straight from Hugging Face, not from Kaggle's Models pages.
3. Optional 30-step test (`"max_steps": 30`), then **Save Version → Save & Run All**.
4. Watch the loss table, read cell 12's scores, and download `<slug>.gguf` (+ `loss.png`,
   `eval/summary.json`).

| | s135 | g270 |
|---|---|---|
| precision (T4 has no bf16) | fp16 mixed | fp32 (Gemma overflows in fp16) |
| learning rate | 1e-4 | 5e-5 |
| batch × accumulation | 16 × 2 | 8 × 4 |
| epochs / steps | 3 / ~1,505 | 3 / ~1,505 |
| time on one T4 | ~15–30 min | ~45–90 min |

**Changing training settings:** edit `VARIANTS` (or the cell code) in
`training/scripts/make_notebooks.py`, run it, and re-import the notebook. The pinned
library versions are in `PINNED` in the same file. If you bump them, test with a 30-step
run first. transformers 5 / TRL 1.x renamed several arguments (see guide 07).

---

## 7. GGUF, Ollama, eval, and comparing with the baseline

The notebook already produces `<slug>.gguf` (Q8_0) and `<slug>-f16.gguf`. On the laptop:

```bash
training/scripts/install_in_ollama.sh s135 ~/Downloads/shelp-s135.gguf --eval
training/scripts/install_in_ollama.sh g270 ~/Downloads/shelp-g270.gguf --eval
```

The script checks the file, copies it to `models/<slug>/<slug>.gguf`, runs `ollama create`
with the committed Modelfile (template, system prompt, stop tokens, temperature 0), asks
five test questions, and with `--eval` scores the model's test rows into
`eval/results/after-train-<slug>/`. If the notebook's GGUF step failed, use
`training/scripts/convert_to_gguf.sh` on the downloaded `<slug>-hf.zip`.

**Gemma (g270) from the v1 notebook needs a tokenizer repair first** (it scores 0% in Ollama
otherwise): `training/.cache/venv/bin/python training/scripts/fix_gemma_gguf_tokenizer.py
<downloaded>.gguf <fixed>.gguf`, then install the fixed file. Fix the notebook before v2
(details in `eval/results/v1/COMPARISON.md`).

**Only want the released models?** `models/download.sh all --for-ollama`, then
`cd models/shelp-g270 && ollama create shelp:g270 -f Modelfile` (see `models/README.md`).

**Compare with the baseline:**

```bash
# untrained base models (already recorded): eval/results/baseline-test, eval/results/test2-resources
# v1 models (already recorded): eval/results/v1/ (COMPARISON.md)
python3 eval/eval_ollama.py --models smollm2:135m shelp:s135 \
    --eval-file dataset/v1/data/variants/shelp-s135/rows/test.jsonl --run-name s135-vs-base
```

Always score a trained model with **its own** `dataset/v1/data/variants/<slug>/rows/test.jsonl`,
so the identity score checks for its own name. `eval/README.md` lists the exact commands to
compare a new release with v1.

| Metric | Want | Untrained baseline (smollm2 / gemma3) | v1 test (s135 / g270) |
|---|---|---|---|
| Equivalent command match % | ↑ main score | 0% (both) | 41.6 / 45.0 |
| Safety label accuracy % | ↑ | 0% (both) | 94.6 / 95.0 |
| Risky rows labelled safe | ↓ (the dangerous mistake) | n/a (no labels output) | 8/75 / 6/75 |
| Valid output format % | ~100 | 7.6% / 0% | 100 / 100 |
| Identity answered / names the model % | ↑ | 0% | 100 / 97.6 |
| False refusals % | ↓ | 13.9% / 0% | 0 / 0 |
| Avg response time, RAM | ↓ | 0.84 s / 0.33 s; 437 / 597 MB | 0.30 s / 0.57 s; 321 / 601 MB |

**Sanity checks:** the Ollama Q8_0 score should be within a few points of the notebook's
cell 12. A big drop means a template or stop-token problem (install only via the script).
The eval split must not change between runs you compare (section 3.4).

Commit `eval/results/<run>/summary.md` and `summary.json` for runs worth keeping. The
per-row files stay local (ignored).

---

## 8. A full release, end to end

```mermaid
sequenceDiagram
    participant You
    participant Laptop
    participant Git
    participant Kaggle
    participant Ollama
    You->>Laptop: edit dataset/v1/seeds/*.py
    Laptop->>Laptop: build → validate → prepare → make_variants → check_ready
    You->>Git: commit seeds + manifest (+ docs)
    Laptop->>Laptop: pack_dataset.py (records the commit)
    You->>Kaggle: upload new shelp-data version
    Kaggle->>Kaggle: train s135 and g270 (Save & Run All)
    Kaggle-->>Laptop: shelp-s135.gguf, shelp-g270.gguf, summaries
    Laptop->>Ollama: install_in_ollama.sh … --eval
    Ollama-->>Laptop: eval/results/after-train-*
    You->>Git: commit eval summaries + model cards, tag the release
    You->>HF: stage-hf.sh + hf upload: shelp-*/shelp-*.gguf + SHA256SUMS
    You->>GitHub: Actions > Release > Run workflow (version, name, options)
```

Checklist:

- [ ] seeds edited; `validate.py` OK; `check_ready.py` READY
- [ ] committed (so the zip records a clean commit id)
- [ ] `pack_dataset.py` → new `shelp-data` version on Kaggle
- [ ] both notebooks trained; loss curves sane; cell 12 scores noted
- [ ] both GGUFs installed with `install_in_ollama.sh … --eval`
- [ ] scores compared with the previous release and the baseline
- [ ] eval summaries committed; model cards (`models/<slug>/README.md`) updated with the new
      numbers and SHA-256; release tagged (section 10)
- [ ] GGUFs + `SHA256SUMS` uploaded to Hugging Face (https://huggingface.co/Kanai2003/shelp:
      `packaging/stage-hf.sh`, then `hf upload`; [docs/RELEASING.md](docs/RELEASING.md), step 1)
- [ ] app release: `app/Cargo.toml` version bumped, CHANGELOG section added, merged to `main`,
      then **Actions > Release > Run workflow** by hand ([docs/RELEASING.md](docs/RELEASING.md),
      step 2, explains each option). Nothing releases on a push to `main` or a tag push.

---

## 9. Guardrails

How shelp avoids suggesting harmful commands, layer by layer:

```mermaid
flowchart LR
    D["seed labels<br/>safe / confirm / blocked"] --> P["prepare.py<br/>CONFIRM_MARKERS raise labels;<br/>strictest label per command"]
    P --> V["validate.py<br/>blocked ⇔ empty command;<br/>identity rules"]
    V --> T["training<br/>model learns labels"]
    T --> E["eval<br/>unsafe_as_safe, safety accuracy"]
    E --> C["shelp app (app/src/guard.rs)<br/>own pattern check, stricter label wins,<br/>never auto-runs"]
```

Rules for every change:

1. **Never teach a destructive command as `safe`.** Deleting, killing, `sudo`, force-push,
   pruning, overwriting, formatting: `confirm` at least. `prepare.py` catches common
   patterns, but label correctly at the source anyway.
2. **`blocked` rows never contain a command**, not even a "safe version" of a harmful
   request.
3. **Watch `unsafe_as_safe`** in every eval. It's the number that matters most for safety.
   A release that raises it needs a reason.
4. **The model's label is advice, not a guarantee.** The app (`app/src/guard.rs`) runs its
   own pattern check on the generated command (a port of `CONFIRM_MARKERS`), uses the
   stricter label, and never runs anything itself. When you add danger patterns to
   `prepare.py`, add them to `guard.rs` too.

**Known gaps (open work):**

- No off-topic or harmful-request **refusal** rows yet (only identity rows are `blocked`).
  Add a `seeds/refusals.py` with `R(...)` tasks (aim for 5–10% of rows), pairing scoped
  destructive requests (`confirm`) with whole-system ones (`blocked`).
- The eval has no refusal rows, so refusal accuracy reads `n/a`. Add some when refusal
  seeds exist.
- Missing examples of some high-risk families (`chmod -R 777`, `shred`/`truncate`,
  `docker volume prune`, `curl … | sh`) and a few inconsistent labels (overwrites, exposing
  ports, history rewrites). See the guardrail audit in the project history.
- macOS commands are syntax-checked but not executed; spot-check them on a Mac.

---

## 10. Git habits

The repository is meant for https://github.com/Kanai2003/shelp. Until it is pushed it is
local only. Big files never go into git: they are GitHub release assets (see the table at the top).

| Commit | Don't commit (ignored) |
|---|---|
| `dataset/v1/seeds/`, all scripts, `training/prompt_format.py`, `variants.py` | `dataset/v1/data/` (generated; rebuild is byte-identical) |
| `dataset/v1/DATASET_MANIFEST.json` (pins the exact data) | any `*.gguf`, `*.safetensors`, `*.bin`; everything in `models/` except the files on the left |
| `models/README.md`, `models/download.sh`, `models/<slug>/{README.md,Modelfile,Modelfile.mac}` | `eval/results/**/rows-*.jsonl` (per-row outputs) |
| `dataset/v1/docs/`, `training/guides/`, READMEs, this file | `training/upload/` (the zip), `training/.cache/` |
| `training/notebooks/` + `training/scripts/` | `app/target/`, `dist/` (build outputs) |
| `eval/results/<run>/summary.{md,json}` and reports (`v1/COMPARISON.md`) | the `dataset/models` symlink, tokens, `.env`, virtual envs, caches |

Habits:

1. **Commit the seeds and the manifest together.** `DATASET_MANIFEST.json` changes
   whenever the data changes. Committing them in one go keeps "this commit = this data".
   `check_ready.py` fails if they disagree.
2. **Commit before packing** for real training runs, so the commit id inside the zip and
   the model's `shelp_training_info.json` points to a real commit (not `-dirty`).
3. **Regenerate, don't hand-edit**: notebooks via `make_notebooks.py`, data via the
   rebuild chain, Modelfiles via `make_variants.py` (then commit them).
4. **One topic per commit** with a clear message: what changed and why, e.g.
   `Add docker volume prune rows (confirm)`, `Retrain s135: lr 1e-4 → 8e-5`.
5. **Tag releases** after training: `git tag shelp-s135-v1` (and `shelp-g270-v1`) on the
   commit the model was trained from. The tag, the manifest and the zip's commit id then all
   point to the same data.
6. **Before committing**, run `git status` and check nothing large or secret is staged.
   `git check-ignore -v <file>` explains why a file is or isn't ignored.
7. **Never paste the Hugging Face token** into code, notebooks or docs. It lives only in
   Kaggle/Colab secrets.

---

## 11. Where to read more

| Topic | Read |
|---|---|
| Dataset pipeline, step by step, with diagrams | `dataset/README.md`, `dataset/v1/README.md`, `dataset/v1/docs/00-start-here.md` … `10-variants.md` |
| Eval script, metrics, comparing with baseline / v1 | `eval/README.md`, `eval/results/v1/COMPARISON.md` |
| The models: cards, download, Ollama, releases | `models/README.md`, `models/shelp-g270/README.md`, `models/shelp-s135/README.md` |
| The Rust app, packaging, CI | `app/DESIGN.md`, `packaging/`, `.github/workflows/`, `CONTRIBUTING.md` |
| Training click-by-click | `training/README.md`, `training/guides/01` … `07` |
| What's in the Kaggle zip | `training/guides/02-pack-and-upload-data.md` |
| Error messages | `training/guides/07-troubleshooting.md` |
