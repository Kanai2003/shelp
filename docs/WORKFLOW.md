# How shelp Works (Live Runtime Flow)

Everything that happens from the moment you run `shelp <request>` (or press `Alt-s`) until the suggested command lands on your next prompt — and the exact file responsible for each step.

> **Interactive animated HTML diagram:** Open [`docs/workflow.html`](workflow.html) in a browser to step through both paths (`Fast Lookup Hit` and `Model Inference Miss`) with a live terminal trace and clickable nodes.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/workflow-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="../assets/workflow-light.svg">
  <img alt="shelp live runtime application workflow" src="../assets/workflow-light.svg" width="100%">
</picture>

---

## Step-by-Step Runtime Walkthrough

| Step | What happens | File(s) |
|---|---|---|
| **1. Shell Hook / `Alt-s`** | Captures `shelp <request>` (or `Alt-s` on a typed line) and invokes `command shelp --hook --shell bash\|zsh`. Leaves subcommands (`status`, `stop`, `models`, `init`) untouched. | [app/shell/shelp.bash](../app/shell/shelp.bash), [app/shell/shelp.zsh](../app/shell/shelp.zsh), [app/src/hooks.rs](../app/src/hooks.rs) |
| **2. CLI, Config & Detect** | Protects request words like `shelp stop docker` from acting as subcommands, loads `~/.config/shelp/config.toml` and env overrides (`SHELP_MODEL`, `SHELP_IDLE_TIMEOUT`), detects the system (`debian`, `arch`, `fedora`, `opensuse`, `alpine`, `linux` or `macos`) and shell (`bash` / `zsh` / `ash`), and picks the model. | [app/src/main.rs](../app/src/main.rs), [app/src/config.rs](../app/src/config.rs), [app/src/detect.rs](../app/src/detect.rs), [app/src/models.rs](../app/src/models.rs) |
| **3. Verified Lookup Table** | Normalizes the request (lowercases, stems plurals, strips filler words) and tries 4 stages: exact match (`1.0`), same content-word set (`0.97`), typed slot template (`0.95`), and strict fuzzy match (`>= 0.80` with polarity vetoes). **On a hit**, skips the daemon completely and goes straight to step 7. | [app/src/lookup.rs](../app/src/lookup.rs), [app/src/lookup_norm.rs](../app/src/lookup_norm.rs) |
| **4. Unix-Socket Client** | On a lookup miss (or `--no-lookup`), connects to `$XDG_RUNTIME_DIR/shelp/daemon.sock`. If no daemon is running, spawns `<shelp> daemon` detached (`setsid`), waits for the socket, and sends one JSON `Request::Ask` line. | [app/src/client.rs](../app/src/client.rs), [app/src/protocol.rs](../app/src/protocol.rs) |
| **5. Warm Background Daemon** | Holds an exclusive `flock` on `daemon.lock`, keeps one GGUF model hot in RAM across calls, swaps if another `--model` is requested, and unloads/exits after `300s` idle (or `shelp stop`). | [app/src/daemon.rs](../app/src/daemon.rs), [app/src/models.rs](../app/src/models.rs) |
| **6. Prompt & `llama.cpp`** | Renders the model's exact chat format (`Gemma` or `ChatMl`, with or without system prompt), runs greedy CPU decoding (`llama-cpp-2`), and parses `command` / `safety` / `explanation`. | [app/src/prompt.rs](../app/src/prompt.rs), [app/src/engine.rs](../app/src/engine.rs) |
| **7. Safety Guardrails** | Runs on **all** answers (both lookup hits and model replies). Marks empty commands `blocked`, and raises any `safe` command matching risky patterns (`sudo`, `rm`, `kill`, `DROP TABLE`, `sed -i`, force-push, etc.) to `confirm`; withholds commands that would wreck the whole system. Never lowers a label. | [app/src/guard.rs](../app/src/guard.rs) |
| **8. Syntax & `$PATH` Check** | Runs on model answers: executes `bash -n -c` / `zsh -n -c` (500 ms timeout), lexes pipelines/subshells/wrappers (`sudo`, `env`, `xargs`, ...), verifies binaries on `$PATH`, and checks known tool flags (`confidence: "low"` warning on issues). | [app/src/check.rs](../app/src/check.rs) |
| **9. Card & Next-Prompt Injection** | Prints the formatted card to `stderr` (`safe · explanation`), writes only the command to `stdout`, and the shell hook places it onto `READLINE_LINE` (via `\e[0n` in bash) or `print -z` (in zsh) — never executing anything automatically. | [app/src/main.rs](../app/src/main.rs), [app/shell/shelp.bash](../app/shell/shelp.bash), [app/shell/shelp.zsh](../app/shell/shelp.zsh) |

---

## Where to Edit Each Behavior

- **Prompt injection or `Alt-s` shortcut:** [app/shell/shelp.bash](../app/shell/shelp.bash) & [app/shell/shelp.zsh](../app/shell/shelp.zsh)
- **CLI flags, output card, `--json` / `--raw` / `--hook` modes:** [app/src/main.rs](../app/src/main.rs)
- **Lookup normalization, stop-words, slot matching, fuzzy vetoes:** [app/src/lookup_norm.rs](../app/src/lookup_norm.rs) & [app/src/lookup.rs](../app/src/lookup.rs)
- **Daemon lifecycle, idle timeout, or socket protocol:** [app/src/daemon.rs](../app/src/daemon.rs), [app/src/client.rs](../app/src/client.rs), [app/src/protocol.rs](../app/src/protocol.rs)
- **Model prompt layout or `llama.cpp` decoding:** [app/src/prompt.rs](../app/src/prompt.rs) & [app/src/engine.rs](../app/src/engine.rs)
- **Risky command regex guardrails:** [app/src/guard.rs](../app/src/guard.rs)
- **Syntax, `$PATH`, and tool-flag checks:** [app/src/check.rs](../app/src/check.rs)
