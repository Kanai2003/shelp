# shelp training

Everything needed to fine-tune the shelp models on a free cloud GPU, and then run them in
Ollama on your laptop.

> **v4 (current, app 0.3.0):** one full fine-tune on the v2 and v3 datasets together. Read
> **[notebooks/v4](notebooks/v4/README.md)**. v2 was a LoRA run with early stopping on held-out
> task families, started as Kaggle *version runs*: **[guide 08](guides/08-v2-lora-version-runs.md)**.
> Guides 01–07 below describe the v1 click-through flow (still valid for accounts, Ollama
> and troubleshooting).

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
| 08 | [v2: LoRA as Kaggle version runs](guides/08-v2-lora-version-runs.md) | v2 hyperparameters and why, CLI-only training, what to check, comparing with v1 | 5 min + 2–4 h unattended |
| 09 | [shelp-dataset-v2 on Kaggle](guides/09-v2-dataset-kaggle.md) | upload `shelp-dataset-v2-kaggle.zip`, import `shelp_g270_lora_v2.ipynb`, HF_TOKEN secret, Save & Run All | 10 min + 4–8 h unattended |
| 10 | [shelp-dataset-v3 on Kaggle](guides/10-v3-dataset-kaggle.md) | the same with six systems: `shelp-dataset-v3.zip`, `shelp_g270_lora_v3.ipynb` | 10 min + up to 8 h unattended |

Do `shelp:s135` first. It's faster, needs no Hugging Face token, and shows you the whole
process end to end. Then do `shelp:g270`.

## Folder map

```
training/
├── README.md                      ← you are here
├── prompt_format.py               ✎ THE prompt layout: system prompt, os/shell/request, answer lines + parser.
│                                    Used by dataset/ scripts, eval/eval_ollama.py and the notebooks (via the zip);
│                                    app/src/prompt.rs is a byte-exact Rust copy. Change both or neither.
├── guides/                        step-by-step guides 01–10
├── notebooks/
│   ├── shelp_s135_train.ipynb     v1, ready to run on Kaggle or Colab
│   ├── shelp_g270_train.ipynb
│   ├── v2/                        v2 LoRA notebooks: shelp_{g270,s135,q500}_v2_train.ipynb (guide 08),
│                                    shelp_g270_lora_v2.{py,ipynb} for shelp-dataset-v2 (guide 09)
│   ├── v3/                        shelp_g270_lora_v3.{py,ipynb} for shelp-dataset-v3, scores per system (guide 10)
│   └── v4/                        shelp_g270_train_v4.ipynb and its sources: v2 and v3 data together, the default model since 0.3.0
├── kaggle/                        v2 CLI flow
│   ├── run_v2.sh                  dataset create/version → kernels push → poll → kernels output
│   ├── dataset-metadata.json      template for <user>/shelp-data-v2 (private)
│   └── g270/ s135/ q500/          kernel-metadata.json templates (<KAGGLE_USERNAME> filled in by run_v2.sh)
├── scripts/
│   ├── make_notebooks_v2.py       regenerates the v2 notebooks AND the kernel-metadata templates
│   ├── smoke_test_v2.py           runs every v2 notebook cell on a laptop CPU (2 steps, tiny slice)
│   ├── pack_dataset.py            dataset/v1/data/variants → upload/shelp-data.zip
│   ├── pack_v2_kaggle.py          dataset/v2/shelp-dataset-v2/ → upload/shelp-dataset-v2-kaggle.zip (guide 09)
│   ├── check_scoring_v3.py        tests the v3 notebook's scoring and prompts without a model
│   ├── py_to_ipynb.py             percent-format .py → .ipynb (shelp_g270_lora_v2, shelp_g270_lora_v3)
│   ├── install_in_ollama.sh       .gguf → models/<slug>/ → ollama create → test → eval/results/
│   ├── convert_to_gguf.sh         fallback: Hugging Face folder → models/<slug>/<slug>.gguf on the laptop
│   ├── fix_gemma_gguf_tokenizer.py  v1 only: repairs the Gemma GGUF's tokenizer table (see guide 06)
│   └── make_notebooks.py          regenerates both notebooks from one template
├── upload/                        (generated) shelp-data.zip, shelp-data-v2.zip, shelp-dataset-v2-kaggle.zip; not in git
└── .cache/                        (generated) llama.cpp converter for the fallback; not in git
```

The notebooks are generated. To change one, edit `scripts/make_notebooks.py` (v1) or
`scripts/make_notebooks_v2.py` (v2) and run it again, so the notebooks stay the same apart
from their settings.

Related folders at the repository root: `dataset/` makes the training data, `eval/` scores
models (`eval/README.md`, v1 report in `eval/results/v1/COMPARISON.md`), and `models/`
holds the Modelfiles, model cards and `download.sh` (the GGUFs themselves are release
assets, not in git).

## Key decisions, briefly (v2)

- **LoRA, not a full fine-tune.** v1's full fine-tune memorised (4% on unseen tasks). v2 trains
  rank-32 (q500: 16) adapters on the attention + MLP projections, LR 2e-4 (q500 1e-4), at most
  2 epochs, early stopping on the valid split's held-out task families, then merges the
  adapter into the base in fp32 for a normal GGUF.
- **Same precision rules.** fp32 + eager attention for Gemma, fp16 mixed precision for
  SmolLM2/Qwen (base and adapter weights in fp32). The T4 has no bf16.
- **General chat mix (~7%).** Rows from `HuggingFaceTB/everyday-conversations-llama3.1-2k`
  (Apache-2.0 per its dataset card) and the `smol-magpie-ultra` subset of
  `HuggingFaceTB/smoltalk` (Apache 2.0 per the card's License section; the card has no
  license metadata field), in the model's own chat template without the shelp system prompt.
  The notebook re-checks the license at run time and records sources in `-run-info.json`.
  Training-only: never used for validation or the eval.
- **The tokenizer is copied, never re-saved**, and the GGUF's chat markers are asserted to be
  CONTROL tokens (the v1 Gemma bug).
- **Tested versions (v2).** transformers 5.27.1, TRL 1.20.0, datasets 5.2.0, accelerate 1.16.0,
  peft 0.22.0; llama.cpp commit 752103e; kaggle CLI 2.2.5.

## Key decisions, briefly (v1)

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
