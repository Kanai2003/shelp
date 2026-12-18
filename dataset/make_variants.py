#!/usr/bin/env python3
"""Write one training copy of the dataset per model (shelp:s135, shelp:g270).

The shared dataset (data/final/) is the same for every model, except that
identity answers say "{variant}" where the model's own name goes. This step:

  1. fills in the name: "I'm {variant}, made by Kanai" -> "I'm shelp:s135, ..."
  2. lays the messages out the way that model's chat format expects:
       chatml  (SmolLM2)  system, user, assistant turns, as in data/final
       gemma   (Gemma 3)  no system role: the system prompt goes at the top
                          of the user turn, separated by a blank line, which
                          is exactly what Gemma's own chat template does
  3. writes models/<slug>/Modelfile, so after training and GGUF conversion
     `ollama create shelp:s135 -f models/shelp-s135/Modelfile` gives the model
     its tag, its chat template and the shelp system prompt.

Output for each variant (names come from variants.py):

    data/variants/<slug>/train.jsonl valid.jsonl test.jsonl   trainer input
    data/variants/<slug>/rows/valid.jsonl test.jsonl          for eval_ollama.py --eval-file
    data/variants/<slug>/manifest.json                        names, sizes, SHA-256
    models/<slug>/Modelfile                                   for ollama create

Usage:
    python3 make_variants.py                       # every variant
    python3 make_variants.py --variant s135
    python3 make_variants.py --tokenizer           # also render with each model's tokenizer
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from prompt_format import SYSTEM_PROMPT, VARIANT, fill_variant
from variants import HERE, VARIANTS

FINAL = HERE / "data" / "final"
SPLITS = ("train", "valid", "test")
MAX_TOKENS = 512

# Ollama chat templates, copied from the official smollm2 and gemma3 models so
# the fine-tuned model sees at inference the same layout it was trained on.
OLLAMA = {
    "chatml": {
        "template": """{{- if .Messages }}
{{- if .System }}<|im_start|>system
{{ .System }}<|im_end|>
{{ end }}
{{- range $i, $_ := .Messages }}
{{- $last := eq (len (slice $.Messages $i)) 1 -}}
{{- if eq .Role "user" }}<|im_start|>user
{{ .Content }}<|im_end|>
{{ else if eq .Role "assistant" }}<|im_start|>assistant
{{ .Content }}{{ if not $last }}<|im_end|>
{{ end }}
{{- end }}
{{- if and (ne .Role "assistant") $last }}<|im_start|>assistant
{{ end }}
{{- end }}
{{- else }}
{{- if .System }}<|im_start|>system
{{ .System }}<|im_end|>
{{ end }}{{ if .Prompt }}<|im_start|>user
{{ .Prompt }}<|im_end|>
{{ end }}<|im_start|>assistant
{{ end }}{{ .Response }}{{ if .Response }}<|im_end|>{{ end }}""",
        "stops": ["<|im_start|>", "<|im_end|>"],
    },
    "gemma": {
        "template": """{{- $systemPromptAdded := false }}
{{- range $i, $_ := .Messages }}
{{- $last := eq (len (slice $.Messages $i)) 1 }}
{{- if eq .Role "user" }}<start_of_turn>user
{{- if (and (not $systemPromptAdded) $.System) }}
{{- $systemPromptAdded = true }}
{{ $.System }}
{{ end }}
{{ .Content }}<end_of_turn>
{{ if $last }}<start_of_turn>model
{{ end }}
{{- else if eq .Role "assistant" }}<start_of_turn>model
{{ .Content }}{{ if not $last }}<end_of_turn>
{{ end }}
{{- end }}
{{- end }}""",
        "stops": ["<end_of_turn>"],
    },
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f]


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def convert(example, variant):
    """One data/final example -> this variant's example."""
    system, user = example["prompt"]
    (assistant,) = example["completion"]
    assert system["role"] == "system" and user["role"] == "user" and assistant["role"] == "assistant"
    answer = {"role": "assistant", "content": fill_variant(assistant["content"], variant.name)}
    if variant.chat_format == "chatml":
        prompt = [system, user]
    elif variant.chat_format == "gemma":
        prompt = [{"role": "user", "content": f"{system['content']}\n\n{user['content']}"}]
    else:
        raise SystemExit(f"unknown chat format {variant.chat_format!r}")
    return {"prompt": prompt, "completion": [answer]}


def modelfile(variant):
    fmt = OLLAMA[variant.chat_format]
    lines = [
        f"# Ollama Modelfile for {variant.name}. Written by make_variants.py; do not edit by hand.",
        f"# Create the model after training and GGUF conversion:",
        f"#   ollama create {variant.ollama_tag} -f models/{variant.slug}/Modelfile",
        f"FROM ./{variant.gguf.name}",
        f'TEMPLATE """{fmt["template"]}"""',
        f'SYSTEM """{SYSTEM_PROMPT}"""',
        *[f'PARAMETER stop "{s}"' for s in fmt["stops"]],
        "PARAMETER temperature 0",
        "PARAMETER num_predict 128",
    ]
    return "\n".join(lines) + "\n"


def tokenizer_check(variant, examples):
    """Render every example with the model's own chat template; report the
    longest one and fail if any is over MAX_TOKENS."""
    try:
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(variant.base_model)
    except Exception as e:  # gated repo, no network, transformers missing
        return f"skipped ({type(e).__name__}: {str(e).splitlines()[0][:120]})"
    longest = 0
    for ex in examples:
        text = tok.apply_chat_template(ex["prompt"] + ex["completion"], tokenize=False)
        longest = max(longest, len(tok(text, add_special_tokens=False)["input_ids"]))
    if longest > MAX_TOKENS:
        raise SystemExit(f"{variant.name}: an example is {longest} tokens (> {MAX_TOKENS})")
    return f"ok, longest example {longest} tokens"


def build(variant, check_tokens):
    out = variant.data_dir
    manifest = {"name": variant.name, "ollama_tag": variant.ollama_tag, "slug": variant.slug,
                "base_model": variant.base_model, "chat_format": variant.chat_format,
                "gguf": str(variant.gguf.relative_to(HERE)), "splits": {}}
    all_examples, identity = [], 0
    for split in SPLITS:
        src = FINAL / f"{split}.jsonl"
        examples = [convert(ex, variant) for ex in read_jsonl(src)]
        for ex in examples:
            text = json.dumps(ex)
            if VARIANT in text:
                raise SystemExit(f"{variant.name}/{split}: placeholder left after filling")
            identity += variant.name in ex["completion"][0]["content"]
        write_jsonl(out / f"{split}.jsonl", examples)
        all_examples += examples
        manifest["splits"][split] = {"rows": len(examples), "sha256": sha256(out / f"{split}.jsonl"),
                                     "source_sha256": sha256(src)}
        if split != "train":
            rows = read_jsonl(FINAL / "rows" / f"{split}.jsonl")
            write_jsonl(out / "rows" / f"{split}.jsonl",
                        [{**r, "explanation": fill_variant(r["explanation"], variant.name)} for r in rows])
    if identity == 0:
        raise SystemExit(f"{variant.name}: no answer mentions the model's name; is data/final up to date?")
    manifest["answers_with_name"] = identity
    if check_tokens:
        manifest["tokenizer_check"] = tokenizer_check(variant, all_examples)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    variant.model_dir.mkdir(parents=True, exist_ok=True)
    (variant.model_dir / "Modelfile").write_text(modelfile(variant))
    return manifest


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variant", choices=[*VARIANTS, "all"], default="all")
    ap.add_argument("--tokenizer", action="store_true",
                    help="render every example with the base model's tokenizer (needs transformers "
                         "and access to the model on Hugging Face)")
    args = ap.parse_args()
    if not (FINAL / "train.jsonl").exists():
        sys.exit("data/final/ is missing: run build.py and prepare.py first")
    chosen = VARIANTS.values() if args.variant == "all" else [VARIANTS[args.variant]]
    for v in chosen:
        m = build(v, args.tokenizer)
        sizes = ", ".join(f"{s} {m['splits'][s]['rows']}" for s in SPLITS)
        print(f"{v.name:<12} {v.chat_format:<7} {sizes}; {m['answers_with_name']} answers name the model"
              + (f"; tokenizer {m['tokenizer_check']}" if "tokenizer_check" in m else ""))
        print(f"{'':<12} -> {v.data_dir.relative_to(HERE)}/  and  {(v.model_dir / 'Modelfile').relative_to(HERE)}")


if __name__ == "__main__":
    main()
