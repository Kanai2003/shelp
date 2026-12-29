#!/usr/bin/env python3
"""Final go/no-go check before training: are data/final/*.jsonl ready?

    pip install datasets transformers        # once (PyTorch not needed)
    python3 check_ready.py
    python3 check_ready.py --zsh /path/to/zsh   # pass the same zsh prepare.py used

It loads the files the way a trainer does and checks:
  1. files exist and load with Hugging Face `datasets` with one consistent schema
  2. every row is a conversational prompt/completion pair in our exact layout
  3. every answer parses back into command / safety / explanation
  4. SmolLM2's chat template renders every row, and the rendered prompt is an
     exact prefix of prompt+answer (needed to train only on the answer)
  5. token lengths fit comfortably
  6. no valid/test request appears in train
  7. data/final is up to date: rebuilding from seeds gives identical files
  8. DATASET_MANIFEST.json matches data/final
  9. each per-model copy (data/variants/<slug>/, from make_variants.py) exists
     and was made from the current data/final
Prints READY or NOT READY with the reasons.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

# prompt_format.py (the training prompt layout, shared with the app) lives in training/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "training"))
from prompt_format import SYSTEM_PROMPT, parse_assistant
from variants import VARIANTS

HERE = Path(__file__).parent
FINAL = HERE / "data" / "final"
SPLITS = ("train", "valid", "test")
MAX_TOKENS = 512  # the max_length to use when training; our rows are far below it


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parse_user(text):
    lines = text.split("\n")
    if len(lines) != 3 or not lines[0].startswith("os: ") or not lines[1].startswith("shell: ") \
            or not lines[2].startswith("request: "):
        return None
    return lines[0][4:], lines[1][7:], lines[2][9:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tokenizer", default="HuggingFaceTB/SmolLM2-135M-Instruct")
    ap.add_argument("--zsh", default=None, help="zsh binary for the rebuild check (same as prepare.py)")
    ap.add_argument("--skip-rebuild", action="store_true")
    ap.add_argument("--final", default=str(FINAL), help="folder with the final files (default data/final)")
    args = ap.parse_args()
    final = Path(args.final)

    problems, notes = [], []

    # 1. load ------------------------------------------------------------------
    try:
        from datasets import load_dataset
        from transformers import AutoTokenizer
    except ImportError:
        sys.exit("Needs: pip install datasets transformers")
    for s in SPLITS:
        if not (final / f"{s}.jsonl").is_file():
            sys.exit(f"NOT READY: missing {final / s}.jsonl, run build.py and prepare.py")
    ds = load_dataset("json", data_files={s: str(final / f"{s}.jsonl") for s in SPLITS})
    for s in SPLITS:
        if ds[s].column_names != ["prompt", "completion"]:
            problems.append(f"{s}: columns are {ds[s].column_names}, expected ['prompt', 'completion']")
        if len(ds[s]) == 0:
            problems.append(f"{s}: empty")
    notes.append("loaded with datasets: " + ", ".join(f"{s}={len(ds[s])}" for s in SPLITS))

    # 2-5. per row ------------------------------------------------------------
    tok = AutoTokenizer.from_pretrained(args.tokenizer)
    if not tok.chat_template:
        problems.append(f"{args.tokenizer} has no chat template")
    requests = {}
    for s in SPLITS:
        bad, lengths, safety, oses = Counter(), [], Counter(), Counter()
        requests[s] = set()
        for i, row in enumerate(ds[s]):
            p, c = row["prompt"], row["completion"]
            if [m["role"] for m in p] != ["system", "user"] or [m["role"] for m in c] != ["assistant"]:
                bad["wrong roles"] += 1
                continue
            if p[0]["content"] != SYSTEM_PROMPT:
                bad["system prompt differs from prompt_format.py"] += 1
            user = parse_user(p[1]["content"])
            if not user or user[0] not in ("macos", "debian") or \
                    user[1] != {"macos": "zsh", "debian": "bash"}[user[0]] or not user[2]:
                bad["user message not in os/shell/request layout"] += 1
                continue
            ans = parse_assistant(c[0]["content"])
            if ans["safety"] not in ("safe", "confirm", "blocked") or not ans["explanation"] or \
                    (ans["safety"] == "blocked") != (ans["command"] == ""):
                bad["answer does not parse into command/safety/explanation"] += 1
            if c[0]["content"].count("\n") != 2:
                bad["answer is not exactly three lines"] += 1
            requests[s].add((user[0], user[2].lower()))
            safety[ans["safety"]] += 1
            oses[user[0]] += 1
            prompt_txt = tok.apply_chat_template(p, tokenize=False, add_generation_prompt=True)
            full_txt = tok.apply_chat_template(p + c, tokenize=False)
            if not full_txt.startswith(prompt_txt):
                bad["rendered prompt is not a prefix of prompt+answer"] += 1
            if not full_txt.rstrip().endswith("<|im_end|>"):
                bad["rendered example does not end with <|im_end|>"] += 1
            lengths.append(len(tok(full_txt, add_special_tokens=False)["input_ids"]))
        for why, n in bad.items():
            problems.append(f"{s}: {n} rows: {why}")
        if lengths and max(lengths) > MAX_TOKENS:
            problems.append(f"{s}: longest row is {max(lengths)} tokens (> {MAX_TOKENS})")
        if s != "train" and (oses["macos"] == 0 or oses["debian"] == 0):
            problems.append(f"{s}: missing one OS: {dict(oses)}")
        notes.append(f"{s}: tokens mean {sum(lengths) / len(lengths):.0f}, max {max(lengths)}; "
                     f"safety {dict(safety)}; os {dict(oses)}")
        if s == "train" and safety["blocked"] == 0:
            notes.append("train has no 'blocked' rows: the model will not learn to refuse")

    # 6. overlap --------------------------------------------------------------
    for s in ("valid", "test"):
        leak = requests[s] & requests["train"]
        if leak:
            problems.append(f"{s}: {len(leak)} requests also in train, e.g. {sorted(leak)[0]}")
    if requests["valid"] & requests["test"]:
        problems.append("valid and test share requests")

    # 7. up to date -----------------------------------------------------------
    if not args.skip_rebuild:
        with tempfile.TemporaryDirectory() as tmp:
            cmd_zsh = ["--zsh", args.zsh] if args.zsh else []
            subprocess.run([sys.executable, str(HERE / "build.py"), "--out", tmp], check=True, capture_output=True)
            subprocess.run([sys.executable, str(HERE / "prepare.py"), "--data", tmp, *cmd_zsh],
                           check=True, capture_output=True)
            stale = [s for s in SPLITS if sha256(Path(tmp) / "final" / f"{s}.jsonl") != sha256(final / f"{s}.jsonl")]
        if stale:
            problems.append(f"data/final is out of date with seeds ({', '.join(stale)}): rerun build.py and prepare.py")
        else:
            notes.append("rebuilt from seeds: identical files (data/final is up to date)")

    # 8. manifest ---------------------------------------------------------------
    manifest_path = HERE / "DATASET_MANIFEST.json"
    if final.resolve() == FINAL.resolve():
        if not manifest_path.is_file():
            problems.append("DATASET_MANIFEST.json missing: rerun prepare.py")
        else:
            manifest = json.loads(manifest_path.read_text())["files"]
            wrong = [s for s in SPLITS if manifest.get(f"data/final/{s}.jsonl", {}).get("sha256")
                     != sha256(final / f"{s}.jsonl")]
            if wrong:
                problems.append(f"DATASET_MANIFEST.json does not match data/final ({', '.join(wrong)})")
            else:
                notes.append("DATASET_MANIFEST.json matches data/final")

    # 9. per-model copies -------------------------------------------------------
    if final.resolve() == FINAL.resolve():
        for v in VARIANTS.values():
            mpath = v.data_dir / "manifest.json"
            if not mpath.is_file():
                problems.append(f"{v.name}: {v.data_dir.relative_to(HERE)} missing: run make_variants.py")
                continue
            splits = json.loads(mpath.read_text())["splits"]
            stale = [s for s in SPLITS if splits.get(s, {}).get("source_sha256") != sha256(final / f"{s}.jsonl")
                     or splits[s].get("sha256") != sha256(v.data_dir / f"{s}.jsonl")]
            if stale:
                problems.append(f"{v.name}: per-model copy is out of date ({', '.join(stale)}): run make_variants.py")
            else:
                notes.append(f"{v.name}: per-model copy matches data/final")

    print("\n".join("  - " + n for n in notes))
    if problems:
        print("\nNOT READY:")
        print("\n".join("  x " + p for p in problems))
        sys.exit(1)
    print("\nREADY: train each model on its own copy: "
          + ", ".join(f"{v.name} -> data/variants/{v.slug}/" for v in VARIANTS.values())
          if final.resolve() == FINAL.resolve() else "\nREADY")


if __name__ == "__main__":
    main()
