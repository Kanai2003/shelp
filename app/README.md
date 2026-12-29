# shelp (crate)

The `shelp` binary: CLI and warm inference daemon in one executable. It turns a plain-English
request into one shell command, a safety label and a short explanation, using a small
fine-tuned GGUF model run in-process with [llama.cpp](https://github.com/ggml-org/llama.cpp)
(via `llama-cpp-2`). User-facing docs are in the [repository README](../README.md); the module
contract is in [DESIGN.md](DESIGN.md).

## Build and test

Needs Rust 1.85+ (edition 2024), CMake and Clang/libclang.

```sh
cargo build --release
cargo test                                            # unit tests
SHELP_TEST_MODEL_DIR=../dist/models cargo test        # + end-to-end tests with real models
```

Get model files with `../packaging/stage-models.sh` (writes `../dist/models/`). Point a dev
build at them with `SHELP_MODEL_DIR`, and keep its daemon apart from an installed shelp with
`SHELP_RUNTIME_DIR`. The models themselves are built in `../training/`, scored in `../eval/` and
described in `../models/`; packaging is in `../packaging/`.

## Layout

| File | What |
|---|---|
| `src/main.rs` | clap CLI, answer card, exit codes |
| `src/client.rs`, `src/daemon.rs`, `src/protocol.rs` | daemon autostart, JSON lines over a Unix socket, idle unload |
| `src/engine.rs` | llama.cpp backend (greedy, 200 tokens max) |
| `src/prompt.rs` | prompt layout and answer parser; byte-identical with [`training/prompt_format.py`](../training/prompt_format.py) |
| `src/models.rs` | known models and the model search path |
| `src/guard.rs` | risky-pattern check that raises `safe` to `confirm` (port of `CONFIRM_MARKERS` in `../dataset/v1/prepare.py` and `../dataset/v2/lib/policy.py`, plus additions) |
| `src/size.rs` | takes the file size for `find -size` from the request, not from the model |
| `src/config.rs`, `src/detect.rs` | config file, OS and shell detection |
| `src/hooks.rs`, `shell/` | `shelp init bash\|zsh` hooks |
| `tests/cli.rs`, `tests/hooks_tmux.sh` | CLI integration tests, interactive hook test |
| `scripts/third-party-licenses.sh` | regenerates `THIRD_PARTY_LICENSES.md` from `Cargo.lock` (run after changing dependencies; CI runs `--check`) |

## License

MIT OR Apache-2.0, at your option (see [../LICENSE-MIT](../LICENSE-MIT) and [../LICENSE-APACHE](../LICENSE-APACHE)). Bundled third-party code: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
