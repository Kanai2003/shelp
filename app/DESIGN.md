# shelp app design (contract shared by all modules)

Rust only on users' machines. One binary `shelp`; it is both the CLI and the daemon.

## Modules (src/)
| file | owner | what |
|---|---|---|
| prompt.rs | done | SYSTEM_PROMPT, user_message, render(format, os, shell, request), parse_answer. Byte-exact with training/prompt_format.py. DO NOT change. |
| models.rs | done | MODELS (g270 default, s135), lookup(), search_dirs(), find(), install_hint() |
| protocol.rs | done | Request {Ask, Status, Stop} / Response, JSON lines over Unix socket at socket_path() |
| engine.rs | engine | trait Engine + llama-cpp-2 backend, load(model, path) |
| daemon.rs | engine | run(DaemonOptions): listen, lazy-load model, one model at a time (switching unloads), idle timeout -> unload + exit, Stop -> exit |
| client.rs | engine | send(req, autostart, idle_timeout): connect, autostart detached daemon if absent |
| main.rs | cli | clap CLI, prints the answer card, exit codes |
| detect.rs | cli | os: "macos", or the Linux family from `ID` / `ID_LIKE` in os-release ("debian", "arch", "fedora", "opensuse", "alpine", else "linux"); shell: "zsh", "bash" or "ash". `ModelInfo::names` maps them to debian/macos and bash/zsh for the older models |
| config.rs | cli | ~/.config/shelp/config.toml ($XDG_CONFIG_HOME): model, idle_timeout, os, shell |
| guard.rs | cli | port of the CONFIRM_MARKERS in dataset/v1/prepare.py and dataset/v2/lib/policy.py and the V3 list in dataset/v3/v3lib/policy.py, plus databases and cloud tools: raise "safe" to "confirm" when a risky pattern matches; withhold system wrecks (HARD_BLOCK_MARKERS); alert when the command deletes and the request did not ask for it |
| hooks.rs + shell/shelp.bash, shell/shelp.zsh | cli | `shelp init bash|zsh` prints the hook (include_str!) |
| lookup.rs + lookup_norm.rs | lookup | verified lookup table matched client-side BEFORE the model (no daemon, no model file needed on a hit) |
| check.rs | lookup | confidence check of model answers: program on PATH, `bash/zsh -n`, flag/subcommand allowlists |
| size.rs | cli | puts the file size named in the request into `find -size` of a model answer; warns when the request is ambiguous |

## Lookup table (v2 and v3)
- Tables in `data/lookup.json`: "debian" and "macos" (v2 catalog, first on these systems, never changed by the v3
  import), then the v3 tasks: "shared" (same on every system), "gnu" (every Linux but Alpine), and one per system for
  the rest ("debian+", "macos+", "arch", "fedora", "opensuse", "alpine", "linux"). `lookup::find` takes the best
  match, the more specific table first. `scripts/v3-catalog.py` writes the v3 tasks as a catalog, and
  `build-lookup.py --keep` adds them. `data/renamed.txt`: names whose package or service is called something else on
  a system; the model answers these.
- The v2 part: `data/lookup.json`, built by `scripts/build-lookup.py` from `dataset/v2/catalog/*.jsonl`
  (only `common=true` and non-empty `verified`; fallback `data/seed_catalog.jsonl`, made by
  `scripts/make-seed-catalog.py` from hand-picked v1 seed tasks, verified="manual"). Rebuild and commit
  `data/lookup.json` when the catalog changes.
- `build.rs` compiles it with `lookup_norm::compile` (same normaliser as runtime) into `$OUT_DIR/lookup.pre`,
  embedded with include_str!: per OS, entry and phrasing lines plus sorted `key\tvalue` index sections
  (exact, word-set, ordered-template anchors, fuzzy inverted index, df) that are binary-searched in place,
  so nothing is indexed at startup (~0.3 ms to first answer). `SHELP_LOOKUP_FILE=<lookup.json>` replaces
  the table at runtime (tests); it goes through the same compiler (slower: ~0.2 s for the full table).
- Matching (lookup.rs): normalise (lowercase, fillers like "how do I"/"please" dropped, plurals stemmed, a few
  synonyms), then exact phrase → same content words → ordered slot template → fuzzy (IDF-weighted Jaccard
  >= 0.80, margin 0.10, polarity words must agree, no unknown extra words). Negations ("don't", "without",
  "except") only take an exact match. Slots: num / arg (path, host; optional extension list, `arg:tar.gz,tgz`) /
  word (plain name) / any (word or path); values must be shell-safe, never start with `-`, never generic words;
  a template is applied only when every slot is filled. Ambiguous candidates (different commands) → model.
- CLI: on by default; `--no-lookup` or config `lookup = false` always asks the model.
- Response fields (protocol.rs, serde defaults so old daemons parse): `source` "lookup"|"model",
  `lookup_id`, `confidence` "high"|"low", `warnings` [..]. Lookup hits are "high". Model answers are checked
  client-side (check.rs); low confidence adds a dim `⚠ low confidence: ...` line to the card (stderr in hook
  mode). Exit codes and hook behaviour unchanged.

## Model files
- GGUF names: shelp-g270-v4.gguf (default), shelp-s135.gguf, shelp-g270-v2.gguf, shelp-g270.gguf (release asset names too).
- Default: g270-v4; with no --model/SHELP_MODEL/config choice and g270-v4 missing, the first installed model in MODELS order.
- Search: $SHELP_MODEL_DIR, <exe>/../share/shelp/models, ~/.local/share/shelp/models, /usr/share/shelp/models, /usr/local/share/shelp/models, /opt/homebrew/share/shelp/models.
- .deb: /usr/bin/shelp, /usr/share/shelp/models/shelp-g270-v4.gguf (package shelp-model-g270-v4), .../shelp-s135.gguf (shelp-model-s135).
- Homebrew and macOS .pkg: bin/shelp, share/shelp/models/shelp-g270-v4.gguf.

## Inference
- Prompt = prompt::render(...). BOS added per GGUF metadata (add_bos). Special tokens parsed.
- Greedy, max 200 tokens, stop on EOG token or the format's end marker. n_ctx 512 is enough.
- Must match Ollama v1 output exactly. Reference (debian/bash): g270 "what is my ip address" -> prompt 79 tokens (Ollama counts 80: it splits "\n\n" into two tokens; training and llama.cpp use one),
  "command: hostname -I\nsafety: safe\nexplanation: Prints this computer's local network IP address.";
  g270 "kill the process on port 3000" -> 84 tokens (Ollama 85), "command: fuser -k 3000/tcp\nsafety: confirm\nexplanation: Stops the process listening on port 3000."
  s135 same requests -> 84 / 89 tokens, identical answer text.
  macos/zsh: "ipconfig getifaddr en0" and "lsof -ti tcp:3000 | xargs kill".

## CLI
- `shelp <request words...>`  answer card; `--model g270|s135`, `--os`, `--shell`, `--json`, `--raw`, `--hook`.
- precedence: flag > env (SHELP_MODEL, SHELP_IDLE_TIMEOUT) > config file > default (g270, 300 s).
- subcommands: `init <bash|zsh>`, `daemon [--idle-timeout SECS]`, `status`, `stop`, `models` (installed or not, paths). `shelp -- status` asks about "status".
- card goes to stdout normally; with `--hook` the same card (command line included) goes to stderr and ONLY the
  command (or nothing) to stdout, so the command stays readable on screen after the prompt line is cleared.
- exit: 0 command given, 2 no command (blocked / not a shell task), 1 error.
- hook: shell function `shelp` runs `command shelp --hook --shell <bash|zsh> "$@"`, then puts the command on the
  next prompt line WITHOUT running it (zsh: print -z; bash: READLINE_LINE via bind -x on the DSR reply "\e[0n"
  after printf '\e[5n', plus `history -s` fallback). Never execute the command.

## Repo layout (top level)
app/ (this crate), packaging/ (deb/, homebrew-tap/, macos/, install.sh), .github/workflows/,
dataset/, training/, eval/, models/ (Modelfiles, model cards, download.sh; *.gguf gitignored).

## GitHub
- home: https://github.com/Kanai2003/shelp (releases, issues, security reports). Homebrew tap repo
  https://github.com/Kanai2003/homebrew-tap (`brew tap kanai2003/tap && brew install shelp`); macOS package id
  `io.github.kanai2003.shelp`. The release workflow only runs in the home repository (owner guard), never on forks.
- release `v0.2.0` assets (stable names, so .../releases/latest/download/<name> works):
  shelp_amd64.deb, shelp_arm64.deb, shelp-model-g270-v4_all.deb, shelp-model-s135_all.deb,
  shelp-macos-arm64.pkg, shelp-macos-arm64.tar.gz, install.sh, SHA256SUMS.
- model files: https://huggingface.co/Kanai2003/shelp (public): shelp-<key>/shelp-<key>.gguf for g270-v4, g270-v2, g270, s135, plus SHA256SUMS and per-folder
  license files (packaging/stage-hf.sh builds the upload). CI, brew, install.sh and download.sh fetch from
  https://huggingface.co/Kanai2003/shelp/resolve/main/... (override: SHELP_MODELS_URL / SHELP_MODELS_BASE_URL).
- Linux install: `sudo apt install ./shelp_amd64.deb ./shelp-model-g270-v4_all.deb` (shelp Depends:
  shelp-model-g270-v4 | shelp-model-g270-v2 | shelp-model-g270 | shelp-model-s135;
  apt cannot resolve a Depends from a sibling file, so both files go in one command; install.sh does it for you).
- Version 0.3.0 (default model g270-v4); app and models are a preview.
