#!/usr/bin/env python3
"""Stage 6: one training copy per model -> dataset/v2/data/variants/<slug>/

    python3 dataset/v2/make_variants.py [--variant s135|g270|all]

Exactly like v1's dataset/v1/make_variants.py (same conversion code path):
  * {variant} in identity answers -> the model's name (shelp:s135 / shelp:g270)
  * chatml (SmolLM2): system, user, assistant turns as in data/final
    gemma (Gemma 3): no system role, the system prompt sits on top of the user
    turn followed by a blank line
Model names, base models and chat formats come from v1's dataset/v1/variants.py.
Unlike v1 it does NOT write models/<slug>/Modelfile (those are unchanged by v2).

Output per variant:
    train.jsonl valid.jsonl test.jsonl          trainer input (chat format)
    rows/valid.jsonl rows/test.jsonl            plain fields for the scorer
    rows/common.jsonl                           held-out wordings of common tasks (v2 extra)
    manifest.json                               names, sizes, SHA-256 (+ "dataset_version": "v2")
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.paths import DATA, FINAL, ROOT, v1_imports

from prompt_format import VARIANT, fill_variant

with v1_imports():
    from variants import VARIANTS

SPLITS = ("train", "valid", "test")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path):
    with open(path) as f:
        return [json.loads(l) for l in f]


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def convert(example, variant):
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


def data_dir(variant):
    return DATA / "variants" / variant.slug


def build(variant):
    out = data_dir(variant)
    manifest = {"name": variant.name, "ollama_tag": variant.ollama_tag, "slug": variant.slug,
                "base_model": variant.base_model, "chat_format": variant.chat_format,
                "gguf": f"models/{variant.slug}/{variant.slug}-v2.gguf", "dataset_version": "v2", "splits": {}}
    named = 0
    for split in SPLITS:
        src = FINAL / f"{split}.jsonl"
        examples = [convert(ex, variant) for ex in read_jsonl(src)]
        for ex in examples:
            if VARIANT in json.dumps(ex):
                raise SystemExit(f"{variant.name}/{split}: placeholder left after filling")
            named += variant.name in ex["completion"][0]["content"]
        write_jsonl(out / f"{split}.jsonl", examples)
        manifest["splits"][split] = {"rows": len(examples), "sha256": sha256(out / f"{split}.jsonl"),
                                     "source_sha256": sha256(src)}
    for name in ("valid", "test", "common"):
        rows = read_jsonl(FINAL / "rows" / f"{name}.jsonl")
        write_jsonl(out / "rows" / f"{name}.jsonl",
                    [{**r, "explanation": fill_variant(r["explanation"], variant.name)} for r in rows])
        manifest.setdefault("rows", {})[name] = {"rows": len(rows), "sha256": sha256(out / "rows" / f"{name}.jsonl")}
    if named == 0:
        raise SystemExit(f"{variant.name}: no answer names the model")
    manifest["answers_with_name"] = named
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=[*VARIANTS, "all"], default="all")
    args = ap.parse_args()
    if not (FINAL / "train.jsonl").exists():
        sys.exit("dataset/v2/data/final is missing: run python3 dataset/v2/make.py first")
    for v in (VARIANTS.values() if args.variant == "all" else [VARIANTS[args.variant]]):
        m = build(v)
        sizes = ", ".join(f"{s} {m['splits'][s]['rows']}" for s in SPLITS)
        print(f"{v.name:<12} {v.chat_format:<7} {sizes}; {m['answers_with_name']} answers name the model "
              f"-> {data_dir(v).relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
