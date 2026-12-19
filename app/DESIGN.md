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
| detect.rs | cli | os: "macos" on macOS, "debian" on any Linux (the only two the models know); shell: "zsh" or "bash" |
| config.rs | cli | ~/.config/shelp/config.toml ($XDG_CONFIG_HOME): model, idle_timeout, os, shell |
| guard.rs | cli | port of dataset/prepare.py CONFIRM_MARKERS: raise "safe" to "confirm" when a risky pattern matches |
| hooks.rs + shell/shelp.bash, shell/shelp.zsh | cli | `shelp init bash|zsh` prints the hook (include_str!) |

## Model files
- GGUF names: shelp-g270.gguf, shelp-s135.gguf (release asset names too).
- Search: $SHELP_MODEL_DIR, <exe>/../share/shelp/models, ~/.local/share/shelp/models, /usr/share/shelp/models, /usr/local/share/shelp/models, /opt/homebrew/share/shelp/models.
- .deb: /usr/bin/shelp, /usr/share/shelp/models/shelp-g270.gguf (package shelp-model-g270), .../shelp-s135.gguf (shelp-model-s135).
- Homebrew: bin/shelp, share/shelp/models/shelp-g270.gguf.

## Inference
- Prompt = prompt::render(...). BOS added per GGUF metadata (add_bos). Special tokens parsed.
- Greedy, max 128 tokens, stop on EOG token or the format's end marker. n_ctx 512 is enough.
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

## GitHub (do not push; names only)
- org `shelp-cli` (the name `shelp` is taken on GitHub), repo https://github.com/shelp-cli/shelp, tap repo https://github.com/shelp-cli/homebrew-tap
  (`brew tap shelp-cli/tap && brew install shelp`). No personal names in user-typed commands or URLs.
- release `v0.1.0` assets (stable names, so .../releases/latest/download/<name> works):
  shelp_amd64.deb, shelp_arm64.deb, shelp-model-g270_all.deb, shelp-model-s135_all.deb,
  shelp-macos-arm64.tar.gz, SHA256SUMS.
- release `models-v1` assets: shelp-g270.gguf, shelp-s135.gguf, SHA256SUMS (uploaded once; CI + brew + download.sh fetch from here).
- Linux install: `sudo apt install ./shelp_amd64.deb ./shelp-model-g270_all.deb` (shelp Depends: shelp-model-g270;
  apt cannot resolve a Depends from a sibling file, so both files go in one command; install.sh does it for you).
- Version 0.1.0, v1 models are a preview.
