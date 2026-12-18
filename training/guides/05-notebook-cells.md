# 05 · The notebook, cell by cell

Both notebooks (`shelp_s135_train.ipynb`, `shelp_g270_train.ipynb`) have the same 16 cells.
Only cell 1's settings differ. Each code cell starts with a comment such as
`# 9. Training settings and trainer.` so you always know where you are.

```mermaid
flowchart LR
    S1[1 settings] --> S2[2 install] --> S3[3 GPU check] --> S4[4 find + verify data]
    S4 --> S5[5 HF token + access] --> S6[6 load base model] --> S7[7 look at data]
    S7 --> S8[8 before snapshot] --> S9[9 set up training] --> S10[10 TRAIN]
    S10 --> S11[11 loss plot] --> S12[12 test-set score] --> S13[13 try your own]
    S13 --> S14[14 save] --> S15[15 GGUF] --> S16[16 download]
```

| Cell | In plain words | Takes |
|---|---|---|
| **1. Settings** | Which model to train and how. The only cell you'd normally touch: `max_steps` (30 for a quick test, −1 for the real run). The rest is explained below. | instant |
| **2. Install** | Installs the exact library versions the notebook was tested with, and tells PyTorch to use one GPU (Kaggle offers two; one is plenty). | ~1 min |
| **3. GPU check** | Prints the GPU (`nvidia-smi`) and stops with instructions if there is none, or if it's the unsupported P100. Notes that the T4 has no bf16. | instant |
| **4. Find + verify data** | Finds the `shelp-data` files (Kaggle input, or the zip you upload on Colab). Checks every file's fingerprint against the manifest and checks that the folder belongs to this model. Then loads the two helper files that ship with the data: the prompt format and our scorer. | seconds |
| **5. HF token + access** | Reads your Hugging Face token from the secret `HF_TOKEN`, confirms Hugging Face accepts it, and confirms the token's account may download the base model (for Gemma: that the terms were accepted). Nothing big is downloaded yet, so problems show up immediately. | seconds |
| **6. Load base model** | Downloads the base model **from Hugging Face** (SmolLM2 about 270 MB, Gemma about 540 MB) and loads it in fp32 on the GPU. Prints the parameter count and the token that marks "end of answer". | ~1 min |
| **7. Look at data** | Loads train/valid/test and prints one training example exactly as the model sees it, special tokens included. Also prints how long examples are in tokens (about 120; the limit is 256, so nothing is cut). | seconds |
| **8. Before snapshot** | Defines the helper that asks the model questions (greedy, same as Ollama at temperature 0). Asks six questions, including a dangerous one and two identity ones, so you can compare later. Expect nonsense: the base model doesn't know our format. | ~30 s |
| **9. Set up training** | All training settings in one place (below). Prepares the data and prints **exactly the text the model is trained to write**: just the three answer lines plus the end-of-answer token. Also prints the number of steps. | ~30 s |
| **10. Train** | The actual fine-tune. A table updates every 20 steps (training loss) and every 100 steps (validation loss). At the end, the checkpoint with the lowest validation loss is loaded. | s135: ~15–30 min; g270: ~45–90 min |
| **11. Loss plot** | Draws training and validation loss on one chart (log scale) and saves `loss.png` and `log_history.json`. | instant |
| **12. Test-set score** | Answers all 280 test questions the model has never seen and scores them with **our scorer** (the same code as `eval/eval_ollama.py`). Prints the key numbers, repeats the six "before" questions, and shows a few misses. Saves `eval/summary.json` and `eval/rows.jsonl`. | ~1–2 min |
| **13. Try your own** | Edit the list and ask anything. Run as often as you like. | seconds |
| **14. Save** | Saves the best model in Hugging Face format to `<slug>/hf/`, with a small info file (settings, dataset commit, best loss). For Gemma, also makes sure the tokenizer file the GGUF converter needs is there. Deletes the temporary checkpoints. | ~30 s |
| **15. GGUF** | Downloads llama.cpp's converter (no compiling) and writes `<slug>.gguf` (**Q8_0**, the one for Ollama) and `<slug>-f16.gguf` (unquantized reference). | ~1–2 min |
| **16. Download** | Zips the Hugging Face folder (optional download), lists all output files with sizes, and gives download links (Kaggle) or starts downloads (Colab). | ~1 min |

## The training settings (cells 1 and 9), explained

| Setting | s135 | g270 | What it means |
|---|---|---|---|
| precision | fp16 | fp32 | **fp16** = mixed precision: master weights in fp32, heavy maths in fp16, about 2× faster on a T4. **fp32** = everything full precision. Gemma uses fp32 because its activations can overflow fp16 (the loss turns into `nan`). The T4 has **no bf16**, which is why bf16 is switched off explicitly (TRL 1.20 turns it on by default). |
| epochs | 3 | 3 | how many times the model sees every training example |
| learning_rate | 1e-4 | 5e-5 | step size. Gemma is larger and more sensitive, so it gets a smaller one |
| batch_size × grad_accum | 16 × 2 | 8 × 4 | both make an **effective batch of 32** examples per update. Gemma uses smaller pieces because fp32 and its 262k-word vocabulary need more GPU memory |
| warmup | 5% | 5% | the learning rate ramps up over the first 5% of steps, so the first updates aren't too violent |
| schedule | cosine | cosine | then the learning rate slowly decreases to zero by the end |
| weight_decay | 0.01 | 0.01 | a mild pull towards small weights; helps against memorising |
| max_length | 256 | 256 | longest example in tokens (ours are under 180) |
| eval every | 100 steps | 100 steps | how often validation loss is measured and a checkpoint saved |
| best model at end | yes | yes | after training, the checkpoint with the lowest validation loss is used, not simply the last one |
| answer-only loss | yes | yes | mistakes count only on the answer lines, not on the system prompt or the request |
| attention | sdpa | eager | the attention implementation; Gemma 3 recommends `eager` for training |

## What a "step" is

One step = one weight update from 32 examples. 16,048 training examples ÷ 32 ≈ 502 steps per
epoch × 3 epochs ≈ **1,505 steps**. The progress bar in cell 10 counts these.

## Re-running

- **Run All** again starts from scratch. Nothing is resumed, so a full re-run trains again.
- You can re-run single cells after training (e.g. 13 to try more questions, or 12 to
  rescore) as long as the session is still alive.
- If a session died mid-training, the checkpoints are gone too (they live in `/tmp`).
  Start again from the top, ideally with **Save Version** (guide 03 step 7) so it runs in
  the background.

Next: [06 · GGUF and Ollama on your laptop](06-gguf-and-ollama.md)
