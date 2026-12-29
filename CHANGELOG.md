# Changelog

All notable changes to shelp are listed here. Versions follow [Semantic Versioning](https://semver.org/);
0.x releases are previews.

## [Unreleased]

## [0.3.0] - 2026-12-30 (preview)

### New: Arch, Fedora, openSUSE and Alpine
- shelp finds out which Linux you use (`ID` and `ID_LIKE` in `/etc/os-release`) and answers for it:
  `shelp install htop` gives `pacman`, `dnf`, `zypper` or `apk` where 0.2 gave `apt` on every Linux.
- `--os` and `os` in the config take `arch`, `fedora`, `opensuse`, `alpine` and `linux` too, and the names
  of many distributions (`ubuntu`, `manjaro`, `rocky`). `--shell` takes `ash`.
- The built-in table of checked commands covers all of these systems and is much larger: the hand-written
  tasks of shelp-dataset-v3, about 950 per system. Common requests get an instant answer without the model.
  Debian and macOS keep all the entries they had.
- "install docker" and other names whose package is called something else on your system go to the model,
  where the table used to repeat the name.
- On Alpine, file sizes are written the way its `find` accepts them (`-size +1048576k`).
- `doas` in an answer becomes `sudo`, or the other way round, when only one of them is installed.
- "give sam admin rights" uses the group `wheel` where the system has no `sudo` group.

### New model: shelp:g270-v4
- The new default, trained on the v2 and v3 datasets together. On 422 everyday requests that
  neither dataset has, it gives the right command 76% of the time, where g270-v2 gives it 44% of the time. On v2's
  own tests it is 37% to 24%. Wrong answers that are risky commands fell by two thirds. It still makes mistakes:
  read every command before you run it.
  See [docs/EVALUATION.md](docs/EVALUATION.md).
- `g270-v2` stays available with `--model g270-v2`. If your config says `model = "g270-v2"`, shelp keeps
  using it. An upgrade does not remove the old model file: see
  [docs/INSTALL.md](docs/INSTALL.md#install-with-a-specific-model).

### Safety
- Commands of the new systems' tools are labelled `confirm` when they change something: `yay`, `paru`,
  `dnf`, `zypper`, `apk`, `flatpak`, `rc-service`, `nmcli`, `firewall-cmd`, `restorecon`, `mkinitcpio`,
  `snapper` and more. Also `ln -sf` and `tee` over a file, and more disk and account tools on macOS.
- "bring the compose stack down but don't lose the volumes" with an answer that would delete them
  (`docker compose down -v`) now gets the CAREFUL warning. The same goes for changes and other data you ask to keep.

### Fixed
- "replace http://a.com with http://b.com in notes.txt" no longer gives a `sed` command that the slashes break.
- "run ./backup.sh" gives `./backup.sh`, not `././backup.sh`.
- After an upgrade, the background process of the older version could answer "unknown model" for up to
  five minutes. shelp now replaces it.

### Packaging
- `install.sh` works on Linux without `apt` and `dpkg-deb`, such as Arch, Fedora and openSUSE: it needs only
  `tar` and `xz`. On Alpine (musl) it says that shelp has to be built from source.

### Models and data
- shelp-dataset-v3 pipeline (`dataset/v3/`): 300,000 training rows for Debian/Ubuntu, Arch, Fedora/RHEL,
  openSUSE, Alpine and macOS, with test files per system, a Kaggle notebook (`training/notebooks/v3/`)
  and guide 10.
- `training/notebooks/v4/`: the notebook that trained g270-v4.
- `dataset/` has one folder per version: v1 moved from `dataset/` to `dataset/v1/`, and the local v2 bundle
  belongs in `dataset/v2/shelp-dataset-v2/`. Generated files need moving once: see `dataset/README.md`.

## [0.2.3] - 2026-12-24 (preview)

### Safety
- Far more commands are labelled `confirm` when the model calls them `safe`: changing or deleting
  data in a database, loading a dump into one, scripts from the internet in every form
  (`bash -c "$(curl ...)"`), `xargs rm`, emptying or editing files in place, `chmod -R`,
  `rsync --delete`, writing to `~/.ssh` or `/etc`, clearing the shell history, opening a port to
  the network, cloud, Kubernetes and Terraform changes, and other spellings of commands that were
  already on the list (`git -C dir reset --hard`, `sed -E -i`). `python3 -m http.server` without
  `--bind 127.0.0.1` is `confirm` too, because it shares the folder with the whole network.
- `cp`, `mv` and `>` are `confirm` when they can replace a file that has the same name (not with
  `-i`, `-n` or `-b`, which ask, skip or keep a copy).
- A red "CAREFUL" line when you asked to find, show, move or copy something and the command deletes.
- Commands that only print what they would do (`rsync --delete --dry-run`) stay `safe`.
- Commands that would wreck the whole system (`rm -rf /`, `rm -rf ~`, a fork bomb) are never shown.
- New [DISCLAIMER.md](DISCLAIMER.md) and [PRIVACY.md](PRIVACY.md); the installer and `--help` point to the disclaimer.

### Fixed
- Answers no longer take a minute, or fail with "Resource temporarily unavailable", while other
  programs keep the processor busy.
- File sizes come from the request, not from the model's guess: "bigger than 1gb" gives
  `find ... -size +1G`, where the model wrote `+100M`. Also for "smaller than", ranges ("between 10mb
  and 1gb"), decimals (`+1.5G`, which find rejects, becomes `+1536M`) and a size the model left out.
  Where the request can be read in more than one way, the command stays and gets a warning.
- On Linux, "smaller than 2mb" also finds files between 1 and 2 MB: find rounds sizes up, so
  `-size -2M` leaves them out and shelp now writes `-size -2048k`.
- With the shell hook, `--json`, `--raw`, `--help` and `--shell` work anywhere in the line.
- Requests that mention options work: `shelp what does ls -la do`.
- shelp starts when `XDG_RUNTIME_DIR` is empty, missing or another user's folder (WSL, `su`, `sudo -E`).
- Too long requests and answers that were cut off give a clear message. Half a command is never shown.
- The hint for a missing model names a command that works. `SHELP_IDLE_TIMEOUT=""` counts as not set.

### Packaging
- `install.sh` names the right file again in "is not on your PATH. Add it:". In 0.2.2 the
  printed command ended in `>> 0` instead of, for example, `>> ~/.zshrc`.
- The documented uninstall commands also remove the model's license files from `~/.local/share/doc`.

## [0.2.2] - 2026-12-22 (preview)

### Packaging
- `install.sh` no longer downloads a model that is already installed and up to date, so an
  upgrade is about 3 MB instead of 275 MB. The release's `SHA256SUMS` now also lists the model
  files inside the packages, which is how the installer knows. A damaged model is replaced.
- `install.sh` continues a model download that breaks off, in the same run or the next time you
  run it, instead of starting from zero. Continued files are checked like any other. A
  connection that receives nothing for 30 seconds is dropped and tried again.

## [0.2.1] - 2026-12-22 (preview)

### Packaging
- `install.sh` has a proper terminal display: one progress line per download (size, speed,
  time left), a check mark once its checksum matches, and numbered next steps. It prints plain
  lines when the output is not a terminal, and respects `NO_COLOR`.

### Docs
- README demo GIF cut from real recordings, with the model and links under the terminal;
  the bash and zsh hook commands have separate copy buttons. The README is shorter, with
  details moved to `docs/INSTALL.md`, `docs/USAGE.md`, `docs/MODELS.md` and
  `docs/RELEASING.md`. New `docs/WORKFLOW.md` and `docs/workflow.html` show how a request
  flows through shelp.

## [0.2.0] - 2026-12-19 (preview)

### App
- New default model `shelp:g270-v2` (LoRA on Gemma 3 270M, trained on shelp-dataset-v2). It
  uses the v2 prompt (no system prompt), chosen automatically. `--model g270` / `s135` still
  work. With no model chosen and g270-v2 not installed, shelp uses whichever model is.
- Built-in table of verified commands answers common requests without loading the model
  (`--no-lookup` or `lookup = false` to always ask the model).
- Model answers are checked before they are shown (program on `PATH`, shell syntax, known
  flags); doubtful answers carry a warning.
- With the shell hook, the answer card now shows the command too, and the command is still
  put on the next prompt line.
- Man page: `--no-lookup`, `g270-v2`, and the project link now points to
  https://github.com/Kanai2003/shelp.

### Models and data
- shelp-dataset-v2 pipeline (`dataset/v2/`): curated + tldr-pages tasks, 10+ wordings per
  task, family-level test split. Generated data stays out of git.
- v2 LoRA training notebooks (`training/notebooks/v2/`) and Kaggle version-run guide.
- Eval: execution-based equivalence scoring (`eval/equivalence.py`, `eval/eval_v2.py`).

### Packaging
- Release packages: `shelp-model-g270-v2_all.deb` (default; `shelp` Depends on
  `shelp-model-g270-v2 | shelp-model-g270 | shelp-model-s135`) and `shelp-model-s135_all.deb`.
  The macOS `.pkg` bundles g270-v2. Model files are published on Hugging Face
  (https://huggingface.co/Kanai2003/shelp); packaging, `install.sh` and
  `models/download.sh` download them from there.
- The Gemma notice, Terms of Use and Prohibited Use Policy ship with the g270-v2 model.
- `install.sh` on macOS installs the release tarball into `~/.local`; Homebrew is opt-in with
  `SHELP_USE_BREW=1` (the `kanai2003/tap` tap is not published yet).
- macOS builds run on `macos-15` runners.
- Releases are started by hand (Actions > Release > Run workflow) with a version, release
  name, notes, draft / pre-release / latest switches, Linux arm64 and Homebrew options. The
  workflow creates the tag itself; pushes to `main` and tag pushes no longer release.

### Project
- Dual license MIT OR Apache-2.0 everywhere (`LICENSE-MIT`, `LICENSE-APACHE`, Cargo.toml,
  `.deb` copyright, macOS tarball).
- All links, the planned Homebrew tap name (`kanai2003/tap`), the macOS package id
  (`io.github.kanai2003.shelp`) and the release workflow guard now use `Kanai2003/shelp`.
- Added CODE_OF_CONDUCT.md, a pull request template, docs/EVALUATION.md (v1 and v2 accuracy,
  training setup), a new demo GIF and a `vhs` script to record it.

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
