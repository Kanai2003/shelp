# shelp training

Everything needed to fully fine-tune the two shelp models on a free cloud GPU, and
then run them in Ollama on your laptop.

| Model | Base | Precision on a T4 | Notebook |
|---|---|---|---|
| **`shelp:s135`** | SmolLM2-135M-Instruct | fp16 mixed precision | `notebooks/shelp_s135_train.ipynb` |
| **`shelp:g270`** | Gemma 3 270M (instruct) | fp32 | `notebooks/shelp_g270_train.ipynb` |

**Kaggle** is the main path: free T4 GPUs, about 30 GPU hours a week, and runs that
continue after you close the browser. **Google Colab** is the alternative.

## The whole journey

```mermaid
flowchart TD
    A["Laptop: pack_dataset.py<br/>→ training/upload/shelp-data.zip"] --> B["Kaggle: upload as dataset 'shelp-data'"]
    H["Hugging Face: accept Gemma terms,<br/>make a read token"] --> C
    B --> C["Kaggle notebook (GPU T4)<br/>run all cells"]
    C --> D["train → watch loss → eval on test set"]
    D --> E["convert to GGUF + quantize (Q8_0)"]
    E --> F["download shelp-s135.gguf"]
    F --> G["Laptop: install_in_ollama.sh<br/>→ models/shelp-s135/ → ollama create shelp:s135 → test → eval/eval_ollama.py"]
```

## Follow the guides in order

| # | Guide | What you do | Time |
|---|---|---|---|
| 01 | [Accounts and GPU](guides/01-accounts-and-gpu.md) | Kaggle account + phone check, Hugging Face account, accept Gemma's terms, create a token | 15 min, once |
| 02 | [Pack and upload the data](guides/02-pack-and-upload-data.md) | build the zip on your laptop, upload it to Kaggle | 5 min |
| 03 | [Train on Kaggle](guides/03-train-on-kaggle.md) | import the notebook, GPU on, secrets, run, watch the loss, download | 30–90 min per model |
| 04 | [Train on Colab](guides/04-train-on-colab.md) | the same on Google Colab (alternative to 03) | 30–90 min per model |
| 05 | [The notebook, cell by cell](guides/05-notebook-cells.md) | what every cell does, in plain words | read |
| 06 | [GGUF and Ollama on your laptop](guides/06-gguf-and-ollama.md) | install the model in Ollama, test it, run our eval, optional 4-bit | 10 min |
| 07 | [Troubleshooting](guides/07-troubleshooting.md) | error messages and their fixes | as needed |
| 09 | [shelp-dataset-v2 on Kaggle](guides/09-v2-dataset-kaggle.md) | v2 LoRA run: upload `shelp-dataset-v2-kaggle.zip`, import `notebooks/v2/shelp_g270_lora_v2.ipynb`, HF_TOKEN secret, Save & Run All | 10 min + 4–8 h unattended |

Do `shelp:s135` first. It's faster, needs no Hugging Face token, and shows you the whole
process end to end. Then do `shelp:g270`.

## Folder map

```
training/
├── README.md                      ← you are here
├── prompt_format.py               ✎ THE prompt layout: system prompt, os/shell/request, answer lines + parser.
│                                    Used by dataset/ scripts, eval/eval_ollama.py and the notebooks (via the zip);
│                                    app/src/prompt.rs is a byte-exact Rust copy. Change both or neither.
├── guides/                        step-by-step guides 01–07, 09
├── notebooks/
│   ├── shelp_s135_train.ipynb     ready to run on Kaggle or Colab
│   ├── shelp_g270_train.ipynb
│   └── v2/shelp_g270_lora_v2.{py,ipynb}  v2 LoRA on shelp-dataset-v2 (guide 09); the .py is the source
├── scripts/
│   ├── pack_dataset.py            dataset/data/variants → upload/shelp-data.zip
│   ├── pack_v2_kaggle.py          dataset/shelp-dataset-v2/ → upload/shelp-dataset-v2-kaggle.zip (guide 09)
│   ├── py_to_ipynb.py             percent-format .py → .ipynb (notebooks/v2/shelp_g270_lora_v2)
│   ├── install_in_ollama.sh       .gguf → models/<slug>/ → ollama create → test → eval/results/
│   ├── convert_to_gguf.sh         fallback: Hugging Face folder → models/<slug>/<slug>.gguf on the laptop
│   ├── fix_gemma_gguf_tokenizer.py  v1 only: repairs the Gemma GGUF's tokenizer table (see guide 06)
│   └── make_notebooks.py          regenerates both notebooks from one template
├── upload/                        (generated) shelp-data.zip; not in git
└── .cache/                        (generated) llama.cpp converter for the fallback; not in git
```

The notebooks are generated. To change one, edit `scripts/make_notebooks.py` and run it
again, so both notebooks stay the same apart from their settings.

Related folders at the repository root: `dataset/` makes the training data, `eval/` scores
models (`eval/README.md`, v1 report in `eval/results/v1/COMPARISON.md`), and `models/`
holds the Modelfiles, model cards and `download.sh` (the GGUFs themselves are release
assets, not in git).

## Key decisions, briefly

- **Full fine-tune, not LoRA.** With 135M–270M parameters, updating every weight fits
  easily on a T4 and teaches a tiny model a new output format more reliably.
- **fp16 for SmolLM2, fp32 for Gemma.** The T4 has no bf16. SmolLM2 trains fine with
  fp16 mixed precision. Gemma's activations can overflow fp16 and turn the loss into NaN,
  so it trains in fp32 (slower, still fits).
- **Loss only on the answer.** The model learns to write the three answer lines, not to
  repeat the system prompt.
- **3 epochs, best checkpoint kept.** Validation loss is checked every 100 steps, and the
  lowest one wins, so over-training can't make the final model worse.
- **Q8_0 GGUF.** 8-bit is about half the size of f16 with practically the same answers.
  4-bit noticeably hurts models this small (guide 06 lets you compare).
- **Tested versions.** transformers 5.27.1, TRL 1.20.0, datasets 5.2.0, accelerate 1.16.0.
  The notebook pins them.
