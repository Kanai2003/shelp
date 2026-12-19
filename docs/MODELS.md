# Models

shelp ships three small fine-tuned models. All are 8-bit (Q8_0) GGUF files that run on the CPU
with llama.cpp. Accuracy, test splits and training setup: [EVALUATION.md](EVALUATION.md).
Installing a specific model and choosing which one shelp uses: [INSTALL.md](INSTALL.md#install-with-a-specific-model).

| Model | Default | Base model | File size | RAM in use | License of the weights |
|---|---|---|---|---|---|
| `shelp:g270-v2` | yes (latest, v2) | [Gemma 3 270M](https://huggingface.co/google/gemma-3-270m-it) (instruct), LoRA | ~292 MB | ~600 MB | [Gemma Terms of Use](https://ai.google.dev/gemma/terms) |
| `shelp:s135` | | [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) | ~145 MB | ~320 MB | Apache-2.0 |
| `shelp:g270` (v1) | | Gemma 3 270M (instruct) | ~292 MB | ~600 MB | [Gemma Terms of Use](https://ai.google.dev/gemma/terms) |

## Which one

`g270-v2` is the latest model and the default: every install path (`.deb`, macOS `.pkg`,
`install.sh`, `models/download.sh`) gets it with no flags. `s135` is about twice as fast and half the size, a good pick for small
machines; `g270` (v1) is better on rewordings of its training tasks.
Model files are on Hugging Face: [huggingface.co/Kanai2003/shelp](https://huggingface.co/Kanai2003/shelp), one folder per model
with its license files (`shelp-g270-v2/`, `shelp-s135/`, `shelp-g270/`); the app releases package the
first two as `shelp-model-g270-v2` and `shelp-model-s135`. If no model is chosen and g270-v2 is
not installed, shelp uses whichever model is.

## About shelp:g270-v2

v1 memorised its training tasks (about 4% right on tasks it never saw). **v2** is a LoRA
fine-tune of Gemma 3 270M on [shelp-dataset-v2](../dataset/v2/README.md): many more tasks, at
least ten wordings each, and a test split made of whole task families the model never saw.
It uses a shorter prompt (no system prompt) that the app selects automatically.

It finds more unseen tasks than v1 and fixes most known v1 failures, but is weaker on
paraphrases and safety labels (the guard still raises risky `safe` answers). It was trained with
[training/notebooks/v2/shelp_g270_lora_v2.ipynb](../training/notebooks/v2/shelp_g270_lora_v2.ipynb)
(Kaggle, steps in [training/guides/09-v2-dataset-kaggle.md](../training/guides/09-v2-dataset-kaggle.md);
version runs from the command line: [08](../training/guides/08-v2-lora-version-runs.md)).
The packages install it for you; to use a GGUF you trained yourself, put it where shelp looks
for models:

```sh
mkdir -p ~/.local/share/shelp/models
cp shelp-g270-v2.gguf ~/.local/share/shelp/models/
shelp --model g270-v2 what is my ip address     # or model = "g270-v2" in the config
shelp models                                    # lists what is installed
```

## Licenses of the weights

- **`shelp:g270` and `shelp:g270-v2` model weights** are a modified derivative of Google's Gemma 3 270M, fine-tuned
  for this project. Gemma is provided under and subject to the Gemma Terms of Use found at
  ai.google.dev/gemma/terms. Use of the model must also follow the
  [Gemma Prohibited Use Policy](https://ai.google.dev/gemma/prohibited_use_policy). Copies of
  both are in [packaging/licenses/](../packaging/licenses/ and ship with the model package and
  the macOS `.pkg`. (The current revision of the Gemma Terms words the notice with the address
  gemma.ai/resources/terms; [GEMMA_NOTICE.txt](../packaging/licenses/GEMMA_NOTICE.txt carries
  both forms.)
- **`shelp:s135` model weights** are a fine-tuned derivative of
  [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) by
  Hugging Face, licensed under Apache-2.0.
