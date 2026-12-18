# 03 · Train on Kaggle

These steps train `shelp:s135`. For `shelp:g270`, repeat them with
`shelp_g270_train.ipynb`.

**Where the base model comes from:** the notebook downloads it **directly from Hugging
Face** (`HuggingFaceTB/SmolLM2-135M-Instruct` or `google/gemma-3-270m-it`), using your token
from the Kaggle secret `HF_TOKEN` (step 5). Don't add the base model from Kaggle's
**Models** pages; the only input you attach is the `shelp-data` dataset.

Before you start: guide 01 is done (phone verified), and the `shelp-data` dataset exists
(guide 02).

## 1. Import the notebook

1. On **https://www.kaggle.com**, click **+ Create** (top left) → **New Notebook**.
   An empty notebook opens in the editor.
2. In the notebook's top menu, click **File** → **Import Notebook**.
3. Click **Browse Files**, pick `training/notebooks/shelp_s135_train.ipynb` from the
   repository on your laptop, and click **Import**.
   The editor now shows the shelp notebook: a title cell, then cells **1** to **16**.
4. Click the notebook title at the top left (something like *notebook1a2b3c*) and rename
   it to `shelp-s135-train`.

## 2. Open the side panel

On the right there is a panel with **Notebook / Session options**, **Input** and
**Output** sections. If you don't see it, click the small **|<** arrow at the far right
edge (or **View → Show sidebar**).

## 3. Turn on the GPU and the internet

In the right panel, under **Session options** (or **Settings**):

1. **Accelerator** → choose **GPU T4 x2**. Confirm the dialog. Don't pick P100: current
   PyTorch doesn't support it.
2. **Internet** → **On**. It's needed to install libraries and download the base model.
   If the switch is greyed out, your phone isn't verified (guide 01 A.3).
3. **Language: Python**. **Environment: Pin to original environment** is fine. Leave
   **Persistence** at its default.

The session restarts with a GPU. The top bar shows the session state and a GPU meter once
it is running.

## 4. Attach the dataset

1. In the right panel, under **Input**, click **+ Add Input**.
2. Switch the filter to **Your Work** (or **Datasets**) and find **shelp-data**.
3. Click the **+** (or **Add**) next to it. It now appears under **Input**, with its
   files under `/kaggle/input/…`.
4. That's the only input. Kaggle may suggest models under **+ Add Input → Models**;
   ignore them. The base model is downloaded from Hugging Face in cell 6.

## 5. Add your Hugging Face token as the secret `HF_TOKEN`

Required for `shelp:g270` (Gemma is gated). Recommended for `shelp:s135`, where the
notebook uses it if attached; without it, downloads still work but are rate-limited.

1. Top menu **Add-ons** → **Secrets**.
2. Click **+ Add Secret** (or **Add a new secret**).
3. **Label:** `HF_TOKEN`, spelled exactly like this, all capitals. **Value:** your `hf_…`
   token from guide 01 B (from the Hugging Face account that accepted the Gemma terms).
   Click **Save**.
4. In the secrets list, tick the **Attached** checkbox next to `HF_TOKEN`, then close the
   dialog. A secret that exists but isn't attached is invisible to the notebook.
5. You add the secret once per account. In each new notebook (the g270 one too) you only
   tick **Attached**.

Secrets are stored in your account, not in the notebook. They aren't shown in outputs and
aren't copied if you share the notebook.

**How you know it worked:** cell 5 prints `Hugging Face account: <your username>` and
`OK: https://huggingface.co/google/gemma-3-270m-it is reachable (gated: access granted)`.
If it stops instead, its message says what to fix (see 07 → *Gemma: access / 401 / 403*).
The first time a notebook reads a secret, Kaggle may ask you to confirm. Click **Allow**.

## 6. Optional: a 5-minute test run first

Recommended the first time, so any setup problem shows up in minutes, not an hour.

1. In cell **1. Settings**, change `"max_steps": -1` to `"max_steps": 30`.
2. Click **Run All** (the **▶▶** button in the toolbar, or **Run → Run all**).
3. All cells should finish. The scores in cell 12 will be poor because 30 steps is very
   little training; that's expected.
4. Set `"max_steps"` back to `-1` before the real run.

## 7. The real run: Save Version (runs in the background)

An interactive session stops when you close the tab or leave it idle for long. For the
full run, use **Save Version**, which runs the whole notebook on Kaggle's side, even with
your laptop off, for up to 12 hours.

1. Make sure `"max_steps": -1` in cell 1.
2. Click **Save Version** (top right).
3. **Version name:** for example `s135 full run`.
4. **Version type: Save & Run All (Commit)**.
5. Open **Advanced Settings** and choose **Always save output** (keeps the files even if
   something fails late). Make sure **Run with GPU for this session** is on, if shown.
6. Click **Save**. A box at the bottom left says the version is running. Click it, or go
   to the notebook's **Versions / Logs**, to watch the log live.

Want to watch it interactively instead? Click **Run All** and keep the tab open and
active. That works too, as long as the session isn't idle for long.

## 8. Watching the loss

Cell 10 prints a table that grows as training runs:

| Step | Training Loss | Validation Loss |
|---|---|---|
| 20 | 2.41… | |
| 100 | 0.29… | 0.27… |
| … | … | … |

- **Training loss** is printed every 20 steps: how wrong the model is on the batches it
  just learned from.
- **Validation loss** is printed every 100 steps, on examples it never trains on. This is
  the honest number.
- `shelp:s135` runs about **1,500 steps** (16,048 examples × 3 epochs ÷ batch 32).
  `shelp:g270` runs the same number of steps, but each is slower.

**What a healthy run looks like:**

```
loss
 3 ┤█
   │ █
 1 ┤  ██
   │    ███
0.1┤       ████████████████▁▁▁▁   ← both curves flatten out, close together
   └──────────────────────────────── steps
```

- Both losses drop fast in the first 100–300 steps, then flatten. This data is very
  regular, so low values (well under 0.5) are normal.
- Validation loss stays close to training loss.

**What to watch for:**

| You see | Meaning | Action |
|---|---|---|
| Validation loss starts rising while training loss keeps falling | over-fitting: memorising instead of learning | nothing: the best checkpoint (lowest validation loss) is kept automatically |
| `nan` or `inf` | numbers overflowed | see 07 Troubleshooting → *Loss is nan* |
| Loss stays flat near its starting value | not learning | check cell 9's printout and the learning rate; see 07 |
| Loss is 0.000 almost immediately | something leaks the answer into the prompt | cell 9's printout should show only the answer lines; see 07 |

Cell **11** draws both curves (also saved as `loss.png`). Cell **12** prints the test
scores next to the same "before" questions from cell 8, so you can see the difference.

## 9. Read the results (cell 12)

The most useful lines:

- `equiv_match_pct`: % of test commands that are right (main score).
- `safety_acc_pct`: % with the correct safety label.
- `unsafe_as_safe`: risky commands the model called safe. Lower is better; this is the
  dangerous mistake.
- `identity_named_pct`: % of "who are you"-type questions answered with the model's own
  name (`shelp:s135`).
- `format_ok_pct`: % of answers in our three-line format. Should be close to 100.

Before training, both base models scored 0% on everything. Anything well above that means
the fine-tune worked. The full table is saved as `shelp-s135/eval/summary.json`.

## 10. Download the GGUF

**If you used Save Version:** open the notebook → **Versions** (or the version link) →
**Output** tab → folder **shelp-s135** → click **shelp-s135.gguf** → **Download** (the
download icon). Also grab `loss.png`, `eval/summary.json` and, optionally,
`shelp-s135-hf.zip`.

**If you ran interactively:** in the right panel → **Output** → `/kaggle/working/shelp-s135/`
→ hover over `shelp-s135.gguf` → **⋮** → **Download**. Or click the links that cell 16
printed.

Files from an interactive session disappear when the session ends, so download before
closing. Outputs of a saved version stay available.

Sizes: `shelp-s135.gguf` is about 145 MB; `shelp-g270.gguf` about 290 MB.

## 11. Stop the session

When you're done with an interactive session, click the **power icon** / **Stop session**
at the top. A running session keeps using your GPU hours even if you are idle.

Next: [06 · GGUF and Ollama on your laptop](06-gguf-and-ollama.md)
