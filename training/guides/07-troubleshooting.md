# 07 · Troubleshooting

Find the message you see (Ctrl+F), apply the fix. Most notebook errors stop with a message
that already says what to do. This page explains the rest. After a fix, **Run All** again
unless it says otherwise.

## Accounts, GPU, session

**Accelerator / Internet switch greyed out on Kaggle.**
Your phone isn't verified. Profile picture → **Settings** → **Phone verification** (guide 01 A.3).

**Cell 3: `No GPU. Kaggle: Settings > Accelerator …`**
The session has no GPU. Kaggle: right panel → **Accelerator → GPU T4 x2**. Colab:
**Runtime → Change runtime type → T4 GPU**. The session restarts; run all again.

**Cell 3: `… is too old for current PyTorch` / `no kernel image is available for execution on the device`.**
You picked **GPU P100**. Choose **GPU T4 x2**.

**Kaggle: "You have exceeded your weekly GPU quota".**
The quota (~30 h) resets weekly; Settings shows when. Use Colab meanwhile (guide 04).

**Colab: "Cannot connect to GPU backend" / no T4 available.**
The free tier ran out of GPUs. Try again later, or use Kaggle.

**The session stopped in the middle of training** (tab closed, idle, or 12-hour limit).
Checkpoints live in `/tmp` and are gone. Start over, and on Kaggle use **Save Version →
Save & Run All**, which runs in the background (guide 03 step 7). On Colab, keep the tab
open and visible.

## Installing (cell 2)

**`ImportError` / `cannot import name …` in a later cell, right after cell 2.**
Some library was already loaded in an older version before the install. Restart the kernel
(Kaggle: **Run → Restart & clear cell outputs**; Colab: **Runtime → Restart session**) and
**Run All** again. On the second run the pinned versions are already installed.

**pip prints `ERROR: pip's dependency resolver does not currently take into account …`.**
Usually harmless: Kaggle and Colab come with many preinstalled packages that pin other
versions. If cell 2 ends by printing the versions, continue.

**`Could not find a version that satisfies the requirement …` / network errors.**
Kaggle: **Internet** must be **On** (right panel). Then re-run cell 2.

## Data (cell 4)

**`shelp-data not found`.**
Kaggle: right panel → **Input → + Add Input → Your Work / Datasets → shelp-data → +**.
Colab: re-run cell 4 and choose `shelp-data.zip`, or drag it into the Files panel
(`/content`).

**`These files differ from the manifest (incomplete upload?)`.**
The upload was cut off, or the dataset mixes files from two versions. Make a fresh zip
(guide 02 A) and upload it as a **New Version** with old files removed (guide 02 C). Then
point the notebook at the new version (Input panel).

**`AssertionError` showing a manifest with the wrong name or chat format.**
You opened the g270 notebook with s135 settings, or the other way round. Re-import the
right notebook, or fix `slug`/`name`/`chat_format` in cell 1. Simplest: don't edit those.

**On the laptop, `pack_dataset.py` says `data/variants is older than data/final`.**
Run `python3 make_variants.py` in `dataset/v1/`, then pack again.

## Hugging Face access (cells 5 and 6)

**`No HF_TOKEN secret` / `Could not read the HF_TOKEN secret`.**
The secret is missing, misnamed, or not attached. Kaggle: **Add-ons → Secrets**: the label
must be exactly `HF_TOKEN`, and the **Attached** box next to it must be ticked for *this*
notebook. Colab: key icon → `HF_TOKEN` with **Notebook access** on, and click **Grant
access** if asked.

**`HF_TOKEN was rejected by Hugging Face`.**
The token was mistyped, revoked, or has extra characters. Create a new **Read** token
(guide 01 B) and replace the secret's value.

**Gemma: access / 401 / 403 / `GatedRepoError` / `Access to google/gemma-3-270m-it is not granted`.**
The account that owns the token hasn't accepted the Gemma terms. Kanai has accepted them,
so the token must come from **Kanai's** Hugging Face account. Open
https://huggingface.co/google/gemma-3-270m-it while logged in to that account. If an
"Acknowledge license" box shows, accept it (guide 01 C). Also make sure the account's email
is confirmed.

**Downloads are slow, or "unauthenticated requests" warnings (SmolLM2 without a token).**
Harmless, but attaching `HF_TOKEN` avoids rate limits.

**The base model appears under Kaggle's "Models" input.**
Not needed. Remove it from the Input panel if you added it. The notebook downloads from
Hugging Face only.

## Training (cells 9–10)

**`Your setup doesn't support bf16/gpu`.**
Something set `bf16=True`. The T4 has no bf16; cell 9 sets `bf16=False`. Don't change it.
If you see this on a CPU-only session, the GPU isn't on (cell 3).

**`Attempting to unscale FP16 gradients`.**
The model was loaded in fp16. Mixed precision needs fp32 master weights. Cell 6 loads with
`dtype=torch.float32`; keep that.

**Loss is `nan` or `inf`.**
- Gemma: make sure cell 1 says `"precision": "fp32"`. Gemma overflows in fp16.
- SmolLM2: switch to `"precision": "fp32"` (slower, but stable), or halve the learning
  rate (`5e-5`).

**`CUDA out of memory`.**
Halve `batch_size` and double `grad_accum` in cell 1, so the effective batch stays 32
(e.g. Gemma `4 × 8`). Then restart the kernel and run all. A second notebook running at
the same time also uses GPU memory: stop it.

**Loss stays near its starting value / goes up from the start.**
The learning rate is far off, or the data is wrong. Check that cell 9 printed the answer
lines (`command: … safety: … explanation: …`) as the trained part. Undo any changes to
`learning_rate`.

**Loss drops to ~0.000 within a few steps.**
The answer is leaking into the prompt, so the model just copies. Cell 9's printout should
show *only* the answer lines. Re-import the original notebook.

**Validation loss rises after a while.**
Over-fitting, which is normal near the end. The best checkpoint is kept automatically
(`load_best_model_at_end`). Nothing to do.

**`KeyError: 'completion_mask'` (older notebook copy) / `TypeError: … unexpected keyword argument 'warmup_ratio'`.**
These come from library versions other than the pinned ones. Use the notebooks from this
repository unchanged. They handle TRL 1.20 / transformers 5.27, which are the versions
cell 2 installs.

**`Both max_new_tokens (=96) and max_length (=…) seem to have been set` (cells 8, 12).**
Harmless information from transformers; `max_new_tokens` is used.

## Evaluation (cell 12)

**`AssertionError: test files out of order`.**
`rows/test.jsonl` and `test.jsonl` come from different builds. Re-pack with
`pack_dataset.py` and upload a new dataset version.

**Scores look very low after a full run.**
Look at the "some misses" printout. Answers in the right format but with slightly different
commands are normal; the scorer only accepts equivalent commands. Answers in the wrong
format mean training didn't take: check the loss curve (`loss.png`).

## GGUF conversion (cell 15, or `convert_to_gguf.sh`)

**`Model … is not supported` / `KeyError` in `convert_hf_to_gguf.py`.**
The llama.cpp copy is older than the model architecture, or brand-new and broken. On Kaggle,
delete it and re-run cell 15 (add a cell with `!rm -rf /tmp/llama.cpp`). On the laptop,
`rm -rf training/.cache/llama.cpp`.

**Gemma: `FileNotFoundError … tokenizer.model`.**
Cell 14 copies it from the base model. Re-run cell 14 (needs the `HF_TOKEN` secret), then 15.

**Kaggle download of a big file fails or stalls.**
Use **Save Version** and download from the version's **Output** tab, which is more reliable
than the interactive file browser. Or download only `<slug>.gguf`, which is all you need.

## Ollama on the laptop (guide 06)

**`Ollama is not running`.**
Start the Ollama app, or run `ollama serve` in a separate terminal.

**`… is not a GGUF file (incomplete download?)`.**
Download it again. The file must start with the bytes `GGUF`; HTML error pages and
half-finished downloads don't.

**`Error: unsupported architecture` / `unknown model architecture: gemma3` during `ollama create`.**
Your Ollama is too old. Update it (https://ollama.com/download), then retry.

**Answers run on and on, or contain `<|im_start|>`, `<end_of_turn>` or `user:` text.**
The model is installed with the wrong template or stop tokens. Always install with
`install_in_ollama.sh`, which uses the Modelfile from `models/<slug>/`. Don't use a
plain `ollama create` with only a `FROM` line. Also check you used the s135 file with `s135`
and the g270 file with `g270`.

**Ollama scores are much lower than the notebook's cell 12.**
Same cause as above (template/stop tokens), or a different quantization. Compare with the
f16 file (guide 06 step 6). If f16 is also low, the template is wrong. If only Q8/Q4 is
low, it's the quantization.

**`eval/eval_ollama.py` says the model isn't installed.**
Run `ollama list` and use the exact name shown, e.g. `shelp:s135`.

## Still stuck?

Note the cell number and copy the **last 20 lines** of the error. The useful part is
usually at the bottom. On Kaggle, the full log of a saved version is under the version's
**Logs** tab.
