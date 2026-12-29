# models/

The trained shelp models: their Ollama Modelfiles, model cards and a download script. The
model files themselves (GGUF, about 150–300 MB each) are **not in git**: they are assets of
Hugging Face, [huggingface.co/Kanai2003/shelp](https://huggingface.co/Kanai2003/shelp), one folder per model
(`shelp-g270-v4.gguf`, the default since 0.3.0, `shelp-g270-v2.gguf`, the default of 0.2, plus the v1
`shelp-g270.gguf` and `shelp-s135.gguf`), together with a `SHA256SUMS` file. The v4 and v2 models have no
Ollama Modelfile here; the app runs them directly.

| Model | Base | File (release asset) | Size | Card |
|---|---|---|---|---|
| **`shelp:g270`** (default) | Gemma 3 270M instruct | `shelp-g270.gguf` | 292 MB | [shelp-g270/README.md](shelp-g270/README.md) |
| `shelp:s135` (small, fast) | SmolLM2-135M-Instruct | `shelp-s135.gguf` | 145 MB | [shelp-s135/README.md](shelp-s135/README.md) |

v1 test-split scores: g270 45.0% exact command match, 95.0% safety labels; s135 41.6% and
94.6%. Details: `eval/results/v1/COMPARISON.md`.

## Download

```sh
models/download.sh                    # g270 -> ~/.local/share/shelp/models/ (where the shelp app looks)
models/download.sh s135               # the small model
models/download.sh all --dest DIR     # both, into DIR
models/download.sh all --for-ollama   # into models/<slug>/<slug>.gguf, next to the Modelfiles
models/download.sh g270 --from-hf     # from the Hugging Face mirror (future: huggingface.co/shelp-cli/shelp-g270)
```

POSIX `sh`, needs `curl` or `wget` and `sha256sum` or `shasum`. Every file is checked against
the release's `SHA256SUMS` before it is moved into place; a mismatch deletes the download
and exits with an error. A file that is already there and verified is not downloaded again
(`--force` to redo). `SHELP_MODELS_BASE_URL` overrides the release URL (mirrors, tests).

Users of the packaged app normally don't need this: the `.deb` model packages and Homebrew
install the GGUF for them.

## Use with Ollama

```sh
models/download.sh g270 --for-ollama
cd models/shelp-g270
ollama create shelp:g270 -f Modelfile            # answers for Debian/Ubuntu + bash
ollama create shelp:g270-mac -f Modelfile.mac    # answers for macOS + zsh
ollama run shelp:g270 "what is my ip address"
```

## Folder layout

```
models/
├── README.md                this index
├── download.sh              fetch + verify release files
├── shelp-g270/
│   ├── README.md            model card (prompt format, eval, license)
│   ├── Modelfile            ⚙ written by dataset/v1/make_variants.py (committed)
│   ├── Modelfile.mac        ⚙ same, macOS/zsh
│   └── shelp-g270.gguf      the model (not in git)
└── shelp-s135/              same layout
```

Only the READMEs, `download.sh` and the Modelfiles are tracked (see `.gitignore`); anything
else in these folders (GGUFs, the notebook's `<slug>-f16.gguf` and `<slug>-hf.zip`) stays
local.

**File name rule.** A Modelfile always says `FROM ./<slug>.gguf`, which is also the release
asset name. `make_variants.py` writes the same Modelfile on every machine, whatever else is in
the folder, so put the model there under that name: `download.sh --for-ollama`,
`training/scripts/install_in_ollama.sh` and `training/scripts/convert_to_gguf.sh` all do.

**Maintainer's laptop (v1).** The Gemma file from the v1 notebook had a broken tokenizer table
(see the g270 card). There, `shelp-g270/` holds `shelp-g270-asdownloaded.gguf` (the broken
original, sha256 `31246dc1…`, kept for the record), `shelp-g270-fixed.gguf` (the repaired
file, sha256 `a59c757b…`) and `shelp-g270.gguf`, a hard link to the fixed file. The Ollama
tags `shelp:g270` / `shelp:g270-mac` were created from the fixed file, so nothing changes for
them.

`dataset/models` is a symlink to this folder, left for old scripts and notes; it is ignored by
git and can be deleted once nothing uses the old path.

## Making a release

```sh
cd models
packaging/stage-models.sh && packaging/stage-models.sh --only g270   # -> dist/models/
packaging/stage-hf.sh                                                 # -> dist/hf/ (card, licenses, SHA256SUMS)
hf upload Kanai2003/shelp dist/hf . --repo-type model
```

The asset names must stay `shelp-g270-v4.gguf` / `shelp-g270-v2.gguf` / `shelp-g270.gguf` / `shelp-s135.gguf`: the
app, the `.deb` and Homebrew packaging and `download.sh` all use them. A retrained model
replaces its file on Hugging Face (the Hub keeps every earlier revision); give a new variant a new
key and folder (for example `shelp-g270-v5`).

v1 SHA-256:

```
a59c757baed03253872a34f4a840e381da97bd40dd941c2fd0a8dd31c97675b2  shelp-g270.gguf
5c6064e9403e569832759614e786bc60aa15f0cc7c2a24fa133fa9e86b973c4a  shelp-s135.gguf
```
