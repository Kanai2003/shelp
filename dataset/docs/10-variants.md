# 10 · One dataset, two models: `shelp:s135` and `shelp:g270`

We may train two base models. Each fine-tuned model should know **its own
name**, and each base model expects a slightly different **chat layout**. We
still keep **one** shared dataset. A small last step makes a per-model copy.

| | `shelp:s135` | `shelp:g270` |
|---|---|---|
| Base model | SmolLM2-135M-Instruct | Gemma 3 270M (instruct) |
| Chat layout | ChatML: system, user, assistant turns | Gemma: no system role, so the system prompt goes at the top of the user turn |
| Training data | `data/variants/shelp-s135/` | `data/variants/shelp-g270/` |
| Model folder | `models/shelp-s135/` | `models/shelp-g270/` |
| GGUF file | `models/shelp-s135/shelp-s135.gguf` | `models/shelp-g270/shelp-g270.gguf` |
| Ollama tag | `shelp:s135` | `shelp:g270` |

The names are defined once, in `variants.py`. The file-system form swaps `:`
for `-`, because `:` is not allowed in Windows paths and breaks some tools
(`scp`, Docker volume flags). It is otherwise the same name.

## How the name gets in

```mermaid
flowchart LR
    S["seeds/identity.py<br/>I'm {variant}, made by Kanai…"] --> B[build.py + prepare.py]
    B --> F["data/final/<br/>shared, still says {variant}"]
    F --> M[make_variants.py]
    M --> A["data/variants/shelp-s135/<br/>I'm shelp:s135… · ChatML"]
    M --> G["data/variants/shelp-g270/<br/>I'm shelp:g270… · Gemma layout"]
    M --> MF["models/&lt;slug&gt;/Modelfile"]
```

- The placeholder is `{variant}`, defined as `VARIANT` in `prompt_format.py`.
  It is single-braced on purpose: `build.py` fills only `{{slots}}`, so it
  passes through untouched.
- Only identity answers may contain it. `validate.py` rejects it anywhere else,
  and checks answer length as if the longest model name were filled in.
- Some identity answers name the model (`who`, `name`, `creator`, `are you
  ChatGPT/Gemma`, `what model are you`). Others just say "shelp", the tool's
  name ("I'm shelp and I never run commands…").
- Answers say "built on an open model" and never name SmolLM2 or Gemma, so the
  same sentence is true for both.

## What `make_variants.py` writes

For each model:

| File | What it is |
|---|---|
| `data/variants/<slug>/{train,valid,test}.jsonl` | trainer input: conversational `prompt`/`completion`, name filled in, that model's layout |
| `data/variants/<slug>/rows/{valid,test}.jsonl` | flat rows with the name filled in, for `eval_ollama.py --eval-file` |
| `data/variants/<slug>/manifest.json` | name, tag, base model, layout, row counts, SHA-256 of each file and of the `data/final` file it came from |
| `models/<slug>/Modelfile` | for `ollama create`: points at `<slug>.gguf` and sets the chat template (copied from the official Ollama model), the shelp system prompt, stop tokens and temperature 0 |

The Gemma copy places the system prompt exactly where Gemma's own chat template
would. Checked with the Gemma 3 tokenizer, both render identically for all 280
test rows. The longest example is 169 tokens for Gemma and 177 for SmolLM2.

```bash
python3 make_variants.py                 # both models
python3 make_variants.py --variant g270  # one model
python3 make_variants.py --tokenizer     # also render with each base tokenizer
                                         # (Gemma's repo is gated: log in to Hugging Face
                                         # or the check says "skipped")
```

`check_ready.py` fails if a per-model copy is missing or was made from an
older `data/final`. Rerun `make_variants.py` after every `prepare.py`.

## After training

```bash
# train SmolLM2 on data/variants/shelp-s135/, save to models/shelp-s135/,
# convert to models/shelp-s135/shelp-s135.gguf, then:
ollama create shelp:s135 -f models/shelp-s135/Modelfile
python3 eval_ollama.py --models shelp:s135 --eval-file data/variants/shelp-s135/rows/test.jsonl
```

`models/` is in `.gitignore`: weights, GGUF files and Modelfiles are all
generated.

## Adding another model

Add a `Variant` to `VARIANTS` in `variants.py`. If its chat layout is new, add
it to `convert()` and `OLLAMA` in `make_variants.py`.

Back: [00 · Start here](00-start-here.md)
