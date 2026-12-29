# Contributing to shelp

Thanks for helping. shelp has two halves that change at different speeds:

- **the app** (`app/`, Rust): CLI, daemon, inference, shell hooks, plus `packaging/`;
- **the model pipeline** (`dataset/`, `training/`, `eval/`, `models/`, Python): the data the
  models learn from, how they are trained, and how they are scored.

Most useful contributions right now are **dataset rows** (new tasks and better phrasings):
the v1 models are weakest on tasks they have never seen.

## Repository layout

| Path | What |
|---|---|
| [`app/`](app/) | The Rust crate: CLI, daemon, inference, shell hooks ([design notes](app/DESIGN.md)) |
| [`packaging/`](packaging/) | `.deb` builders, macOS `.pkg` and tarball, Homebrew tap formula (tap not published yet), `install.sh`, license texts |
| [`dataset/`](dataset/) | Seeds and scripts that build the training data ([v1](dataset/v1/README.md), [v2](dataset/v2/README.md), [v3](dataset/v3/README.md)); the generated data is not in git |
| [`training/`](training/) | Fine-tuning notebooks and GGUF conversion scripts |
| [`eval/`](eval/) | Evaluation code and results |
| [`models/`](models/) | Modelfiles, model cards, `download.sh` (weights live on Hugging Face) |
| [`docs/`](docs/) | [Install](docs/INSTALL.md), [Usage](docs/USAGE.md), [Models](docs/MODELS.md), [Evaluation](docs/EVALUATION.md), [Releasing](docs/RELEASING.md), [data and models policy](docs/DATA_AND_MODELS.md), demo GIF and its recording script |
| [`.github/workflows/`](.github/workflows/) | CI and the release pipeline |

## App: development setup

You need:

- Rust (stable, 1.85 or newer; the crate uses edition 2024): <https://rustup.rs>
- CMake and Clang/libclang, because `llama-cpp-2` builds llama.cpp from source and generates
  bindings with bindgen:
  - Debian/Ubuntu: `sudo apt install build-essential cmake clang libclang-dev`
  - macOS: `xcode-select --install && brew install cmake`

```sh
cd app
cargo build                 # first build compiles llama.cpp: a few minutes
cargo fmt --all             # CI checks formatting
cargo clippy --all-targets  # CI reports warnings
cargo test                  # unit tests
```

The end-to-end tests that load a real model are skipped unless you point them at the GGUF
files:

```sh
packaging/stage-models.sh                       # -> dist/models/*.gguf (from Hugging Face)
SHELP_TEST_MODEL_DIR="$PWD/dist/models" cargo test --manifest-path app/Cargo.toml
```

To try your build by hand without touching an installed shelp, use a separate model dir and
socket directory:

```sh
export SHELP_MODEL_DIR="$PWD/dist/models" SHELP_RUNTIME_DIR="$(mktemp -d)"
app/target/debug/shelp what is my ip address
app/target/debug/shelp stop
```

Do not build release binaries with `-C target-cpu=native`: that makes llama.cpp use every
instruction your CPU has, and the binary then crashes on older machines.

Other checks CI runs (see [.github/workflows/ci.yml](.github/workflows/ci.yml)):

```sh
shellcheck --severity=warning $(find packaging app/scripts -name '*.sh') app/shell/shelp.bash
bash -n app/shell/shelp.bash && zsh -n app/shell/shelp.zsh
bash packaging/tests/install_sh_test.sh
app/scripts/third-party-licenses.sh --check     # re-run without --check after changing dependencies
```

If you add or update a Rust dependency, run `app/scripts/third-party-licenses.sh` and commit
the regenerated `app/THIRD_PARTY_LICENSES.md`.

The verified lookup table (`app/data/lookup.json`, compiled into the binary by `app/build.rs`)
is generated, not edited by hand: `app/scripts/build-lookup.py` builds it from catalog files
in the v2 format ([dataset/v2/CONTRACT.md](dataset/v2/CONTRACT.md)); until
`dataset/v2/catalog/` exists locally it uses the small hand-reviewed
`app/data/seed_catalog.jsonl` (`app/scripts/make-seed-catalog.py`). The entries from
`dataset/v3` are added with `app/scripts/v3-catalog.py --all` (its header has the two commands). Commit the regenerated
`lookup.json` with the change that caused it.

## Model pipeline

Start with [dataset/v1/README.md](dataset/v1/README.md) (v1: quick start, what a row looks like,
safety labels), [dataset/v2/README.md](dataset/v2/README.md) (v2: one command builds the
task-held-out dataset), [dataset/v3/README.md](dataset/v3/README.md) (v3: six systems) and [MAINTENANCE.md](MAINTENANCE.md) (the whole loop: change data, rebuild, train,
convert to GGUF, evaluate). The pipeline needs only Python 3.10+ and bash for the data steps.
Where things live:

| Path | What |
|---|---|
| [dataset/](dataset/) | seeds and the scripts that build, validate and export the training data |
| [training/](training/) | fine-tuning notebooks, `prompt_format.py`, GGUF conversion scripts (`training/scripts/`) |
| [eval/](eval/) | evaluation (`eval/eval_ollama.py`, [eval/README.md](eval/README.md)) and committed summaries in `eval/results/` |
| [models/](models/) | Modelfiles, model cards and `models/download.sh`; the `*.gguf` files are not in git |

### Adding dataset rows (v1)

1. Edit or add a task in `dataset/v1/seeds/` (see `dataset/v1/docs/02-seeds.md` and
   `dataset/v1/docs/07-how-to.md`). Give both `macos`/`zsh` and `debian`/`bash` commands when the
   task exists on both.
2. Rebuild and check:
   ```sh
   cd dataset/v1
   python3 build.py && python3 validate.py    # validate.py must print OK
   python3 prepare.py
   ```
3. Commit the seed change and the updated `DATASET_MANIFEST.json`. Generated files in
   `dataset/v1/data/` are not committed; they rebuild byte-for-byte from the seeds.

Label rules: anything that deletes or overwrites data, uses `sudo`, kills processes, changes
system state, exposes the network or runs a script from the internet is `confirm`. When in
doubt, use `confirm`.

### The prompt format is a contract

The exact text the model sees is defined twice and the two copies **must stay
byte-identical**: [training/prompt_format.py](training/prompt_format.py) (Python, used to build
training data and to evaluate) and
[app/src/prompt.rs](app/src/prompt.rs) (Rust, used at inference time). A single changed space
or newline silently makes the shipped models worse. If you change one, change the other in the
same pull request, re-run the Rust prompt tests, and expect to retrain the models.

The same goes for the guard patterns: `app/src/guard.rs` ports `CONFIRM_MARKERS` from
`dataset/v1/prepare.py` and `dataset/v2/lib/policy.py`, and adds more of its own. A pattern added to one
of those Python files must be added to the guard too.

## Large files never go in git

Model weights (`*.gguf`, `*.safetensors`, checkpoints, zipped Hugging Face exports), generated
datasets and per-row eval outputs are ignored by `.gitignore` and must not be committed. Model
files are published on Hugging Face (https://huggingface.co/Kanai2003/shelp); `models/download.sh`
and `packaging/stage-models.sh` fetch them. Eval runs commit only their `summary.md` /
`summary.json` under `eval/results/`. Release packages (`.deb`, `.pkg`, tarball) are built by
the Release workflow, which a maintainer starts by hand from the Actions tab (see
[docs/RELEASING.md](docs/RELEASING.md)), and published on GitHub Releases; `dist/` is never committed. CI on
pushes and pull requests only tests.

## Packaging

Linux packages: [packaging/deb/README.md](packaging/deb/README.md). macOS `.pkg` and tarball:
[packaging/macos/README.md](packaging/macos/README.md). Build Linux release binaries in an
Ubuntu 22.04 container with `packaging/linux/build-in-docker.sh` (glibc 2.35, so the `.deb`
works on Ubuntu 22.04+ and Debian 12+), then `packaging/deb/build-deb.sh` and
`packaging/deb/test-debs.sh`.

## Pull requests

- Keep each PR to one topic. Describe what changed and how you tested it.
- CI must pass: formatting, unit tests, shell checks, Python compile check.
- App changes: add or update unit tests. Never add code that runs the suggested command;
  shelp only ever prints it or puts it on the prompt line.
- Dataset changes: include `validate.py` output, and the before/after eval numbers if you
  retrained.
- Model or license changes need a maintainer's review of the license files in
  `packaging/licenses/`.
- By contributing you agree that your contribution is dual-licensed under MIT OR Apache-2.0, like the rest of this
  repository (model weights keep their own terms, see [docs/MODELS.md](docs/MODELS.md)).

## Code of conduct

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Security

Please report security problems privately, as described in [SECURITY.md](SECURITY.md), not in
a public issue.
