# Changelog

All notable changes to shelp are listed here. Versions follow [Semantic Versioning](https://semver.org/);
0.x releases are previews.

## [Unreleased]

- v2 work in progress: task-held-out dataset, LoRA training, equivalence-based eval,
  verified lookup table and command check in the app.

## [0.1.0] - 2026-12-18 (preview)

First release.

### App
- `shelp <request>`: one shell command with a safety label (`safe` / `confirm` / `blocked`) and a
  one-line explanation. It never runs the command.
- Warm daemon over a per-user Unix socket. It loads the model on the first request and exits
  after 300 s idle (`idle_timeout` in `~/.config/shelp/config.toml`, `SHELP_IDLE_TIMEOUT`).
- Models: `shelp:g270` (default, Gemma 3 270M fine-tune) and `shelp:s135` (SmolLM2-135M
  fine-tune). Choose with `--model s135`, `SHELP_MODEL` or `model = "s135"` in the config.
- OS and shell detection (Debian/Ubuntu + bash, macOS + zsh), with the exact training prompt.
- Shell hooks: `eval "$(shelp init bash)"` / `eval "$(shelp init zsh)"` put the command on your
  next prompt line, not executed. Alt-s turns the typed line into a command.
- Guardrails: risky patterns (sudo, rm, kill, force push, `sed -i`, ...) are never labelled `safe`.
- `shelp status`, `shelp stop`, `shelp models`, `--json`, `--raw`, man page.

### Packaging
- `.deb` packages built against glibc 2.34 (Ubuntu 22.04+, Debian 12+): `shelp`,
  `shelp-model-g270`, optional `shelp-model-s135`.
- macOS `.pkg`, Homebrew tap and `install.sh` scripts, released by the CI workflow.

### Models and data
- v1 models: 45.0% exact match on the held-out test split (g270), 95.0% safety-label accuracy,
  no dangerous command labelled `safe`. See `eval/results/v1/COMPARISON.md`.
- Dataset pipeline (`dataset/`), Kaggle/Colab training notebooks (`training/`), Ollama eval (`eval/`).
- Fixed in the released g270 GGUF: Gemma's chat-marker tokens are typed as control tokens
  (the as-trained conversion marked them as normal text).

### License
- Code: MIT OR Apache-2.0. Model weights keep their own terms: Gemma Terms of Use for
  `shelp:g270`, Apache-2.0 for `shelp:s135`.
