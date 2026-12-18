# 04 · Train on Google Colab (alternative)

Same notebooks, same results. Differences from Kaggle:

- no phone check;
- you upload the data zip in the notebook itself;
- the free tier stops when the tab is closed or idle for a while (about 90 minutes), and
  a GPU isn't always available.

Keep the browser tab open while training.

These steps train `shelp:s135`. For `shelp:g270`, repeat them with
`shelp_g270_train.ipynb`; step 4 (the token) is required for Gemma.

## 1. Open the notebook

1. Go to **https://colab.research.google.com** and sign in with your Google account.
2. In the welcome dialog, choose **Upload** (or close it and use **File → Upload notebook**).
3. Pick `training/notebooks/shelp_s135_train.ipynb` from the repository on your laptop.
   It opens in a new tab.

## 2. Turn on the GPU

1. **Runtime → Change runtime type**.
2. **Hardware accelerator: T4 GPU**. Click **Save**.
3. Click **Connect** (top right). When the RAM/Disk meter appears, you're connected to a
   machine with a T4.

If Colab says no GPU is available, try again later or use Kaggle. The free tier has
limited GPUs.

## 3. Optional: save the notebook to your Drive

**File → Save a copy in Drive**. Your edits (for example to cell 1) then survive closing
the tab. The training outputs still live on the temporary machine; see step 8.

## 4. Add your Hugging Face token as `HF_TOKEN` (Gemma: required, SmolLM2: recommended)

As on Kaggle, the base model is downloaded straight from Hugging Face with this token.

1. Click the **key icon** (🔑 **Secrets**) in the left sidebar.
2. **+ Add new secret**. **Name:** `HF_TOKEN`. **Value:** your `hf_…` token (guide 01 B).
3. Switch **Notebook access** on for this secret.

The first time the notebook reads it, Colab may ask *"Grant access to HF_TOKEN?"*. Click
**Grant access**.

## 5. Get the data in

Choose one:

- **Easiest:** just run the notebook (step 6). When cell **4** runs, a **Choose Files**
  button appears under it. Click it and pick `training/upload/shelp-data.zip` (made in
  guide 02 A). The cell unpacks and verifies it.
- **Before running:** click the **folder icon** (📁 **Files**) in the left sidebar and drag
  `shelp-data.zip` into `/content`. Cell 4 finds it there.

Uploaded files vanish when the runtime is recycled, so you upload again in a new session.

## 6. Run

- Quick test first (recommended): in cell **1**, set `"max_steps": 30`, then
  **Runtime → Run all** (Ctrl+F9 / ⌘F9). Everything should finish in a few minutes.
  Set it back to `-1`.
- Real run: **Runtime → Run all**. If Colab warns that the notebook wasn't authored by
  Google, click **Run anyway**.

## 7. Watch the loss

Exactly as on Kaggle: see guide 03 → **8. Watching the loss** and **9. Read the results**.
Keep the tab open and visible now and then. Colab may show an *"Are you still there?"*
check that you need to click.

## 8. Download

Cell **16** starts browser downloads of `shelp-s135.gguf`, `loss.png` and
`summary.json`. If your browser asks to allow multiple downloads from this site, allow
it. To get any other file, open the **📁 Files** panel → `/content/shelp-s135/` → hover
the file → **⋮** → **Download**.

Download before you close the tab. Everything on the Colab machine is deleted when the
runtime ends.

## 9. Disconnect

**Runtime → Disconnect and delete runtime**, so you don't use up your GPU allowance.

Next: [06 · GGUF and Ollama on your laptop](06-gguf-and-ollama.md)
