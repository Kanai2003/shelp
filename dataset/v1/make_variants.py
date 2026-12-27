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
  3. writes models/<slug>/Modelfile (debian/bash) and Modelfile.mac
     (macos/zsh) at the repository root, so after training and GGUF conversion
     `ollama create shelp:s135 -f models/shelp-s135/Modelfile` gives a model
     that answers a bare request with the exact training prompt.
     The Modelfile always says `FROM ./<slug>.gguf`: the release asset name
     (models/download.sh --for-ollama saves it there). It never depends on
     which other files happen to be in the folder, so the committed Modelfiles
     are the same on every machine.

Output for each variant (names come from variants.py):

    data/variants/<slug>/train.jsonl valid.jsonl test.jsonl   trainer input
    data/variants/<slug>/rows/valid.jsonl test.jsonl          for eval/eval_ollama.py --eval-file
    data/variants/<slug>/manifest.json                        names, sizes, SHA-256
    ../../models/<slug>/Modelfile, Modelfile.mac                 for ollama create (committed)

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

# prompt_format.py (the training prompt layout, shared with the app) lives in training/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "training"))
from prompt_format import SYSTEM_PROMPT, VARIANT, fill_variant, user_message
from variants import HERE, ROOT, VARIANTS

FINAL = HERE / "data" / "final"
SPLITS = ("train", "valid", "test")
MAX_TOKENS = 512

# Ollama chat templates. Each one renders exactly the text training used
# (see convert() below and training/prompt_format.py), so `ollama run` works with a bare
# request. Two modes in one template:
#   * no system message (`ollama run shelp:g270 "what is my ip"`): the template
#     adds SYSTEM_PROMPT and wraps the request as user_message(os, shell, request)
#     for the Modelfile's OS and shell;
#   * a system message is sent (eval/eval_ollama.py, which already sends the
#     system prompt and the full "os/shell/request" lines): passed through as-is.
CHAT_FORMATS = {
    "chatml": {
        "turn": "<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n",
        "end": "<|im_end|>",
        "stops": ["<|im_start|>", "<|im_end|>"],
    },
    "gemma": {  # no system role: system prompt on top of the user turn, blank line between
        "turn": "<start_of_turn>user\n{system}\n\n{user}<end_of_turn>\n<start_of_turn>model\n",
        "end": "<end_of_turn>",
        "stops": ["<end_of_turn>"],
    },
}

# Modelfiles written per variant: file name -> (os, shell, tag suffix).
MODELFILES = {
    "Modelfile": ("debian", "bash", ""),
    "Modelfile.mac": ("macos", "zsh", "-mac"),
}


def ollama_template(chat_format, os_name, shell):
    fmt = CHAT_FORMATS[chat_format]
    passthrough = fmt["turn"].format(system="{{ .System }}", user="{{ .Prompt }}")
    wrapped = fmt["turn"].format(system=SYSTEM_PROMPT,
                                 user=user_message(os_name, shell, "{{ .Prompt }}"))
    return ("{{- if .System }}" + passthrough + "{{ else }}" + wrapped + "{{ end }}"
            "{{ .Response }}{{ if .Response }}" + fmt["end"] + "{{ end }}")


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


def modelfile(variant, name):
    os_name, shell, suffix = MODELFILES[name]
    tag = variant.ollama_tag + suffix
    fmt = CHAT_FORMATS[variant.chat_format]
    lines = [
        f"# Ollama Modelfile for {variant.name} ({os_name}/{shell}). Written by make_variants.py; do not edit by hand.",
        "# From this folder:",
        f"#   ollama create {tag} -f {name}",
        f'#   ollama run {tag} "what is my ip address"',
        "# The template adds the training system prompt and the os/shell/request",
        "# lines itself; requests that already carry a system message pass through.",
        f"FROM ./{variant.gguf.name}",
        f'TEMPLATE """{ollama_template(variant.chat_format, os_name, shell)}"""',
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
                "gguf": str(variant.gguf.relative_to(ROOT)), "splits": {}}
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
    for name in MODELFILES:
        (variant.model_dir / name).write_text(modelfile(variant, name))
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
        print(f"{'':<12} -> dataset/v1/{v.data_dir.relative_to(HERE)}/  and  {(v.model_dir / 'Modelfile').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
