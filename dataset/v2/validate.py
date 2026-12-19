#!/usr/bin/env python3
"""Stage 5: check the catalog, the split and the generated rows. Exits 1 on any error.

    python3 dataset/v2/validate.py                 # catalog + splits + data/final
    python3 dataset/v2/validate.py --tokenizer     # also measure prompt+answer tokens with each base
                                                   # model's chat template (needs transformers, e.g.
                                                   # training/.cache/venv/bin/python)

Ported from v1 validate.py / prepare.py, plus v2 rules:
  catalog  fields and allowed values, os/shell pairing, empty command <=> blocked,
           >= 10 distinct wordings, single-line text, no unfilled {{slot}}, request <= 120
           and explanation <= 140 chars (after filling the longest model name), safety never
           softer than lib/policy.py, no whole-system wreck as a command, bash -n parses,
           identity answers name shelp/{variant}, never a base model, never overclaim,
           {variant} only in identity answers, no wording shared by two different commands,
           common tasks must be shell tasks
  splits   every catalog family in exactly one split
  rows     three-line answer round-trips through prompt_format, labels valid, no {variant}
           outside identity, request/explanation lengths, no eval request also in train,
           valid/test shell rows only from valid/test families, no train row from a held-out
           family, token length < 512 (with --tokenizer)
"""

import argparse
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import policy, wording
from lib.paths import CATALOG, FINAL, V2

from prompt_format import SYSTEM_PROMPT, VARIANT, assistant_message, fill_variant, parse_assistant, user_message

LONGEST_NAME = "shelp:s135"
SHELLS = {"macos": "zsh", "debian": "bash"}
SAFETY = {"safe", "confirm", "blocked"}
FIELDS = {"task_id", "family", "os", "shell", "command", "alternatives", "safety", "explanation", "wordings",
          "source", "verified", "common"}
VERIFIED = {"", "docker-ubuntu22.04", "tldr-osx", "manual"}
BASE_MODEL_RE = re.compile(r"smollm|gemma|llama|qwen|mistral|\bphi\b|hugging ?face", re.I)
OVERCLAIM_RE = re.compile(r"\bI(?: can|'ll| will) (?:go )?(browse|search|look (it|things) up|remember|run|execute|install)"
                          r"|\bI (do )?remember\b|\bI('m| am) online\b", re.I)
ORDER = {"safe": 0, "confirm": 1, "blocked": 2}


def load(path):
    with open(path) as f:
        return [json.loads(l) for l in f]


def bash_syntax(cmds):
    bad = {}
    for c in cmds:
        r = subprocess.run(["bash", "-n", "-c", c], capture_output=True, text=True)
        if r.returncode:
            bad[c] = r.stderr.strip()[:200]
    return bad


def check_catalog(errors):
    cat = []
    for os_name in ("debian", "macos"):
        rows = load(CATALOG / f"{os_name}.jsonl")
        for e in rows:
            if e.get("os") != os_name:
                errors.append(f"{e.get('task_id')}: os {e.get('os')} in {os_name}.jsonl")
        cat += rows
    seen = Counter()
    by_wording = defaultdict(set)
    for e in cat:
        tid = f"{e.get('task_id')}/{e.get('os')}"
        seen[(e.get("task_id"), e.get("os"))] += 1
        miss = FIELDS - e.keys()
        if miss:
            errors.append(f"{tid}: missing {sorted(miss)}")
            continue
        if SHELLS.get(e["os"]) != e["shell"]:
            errors.append(f"{tid}: bad os/shell")
        if e["safety"] not in SAFETY:
            errors.append(f"{tid}: bad safety {e['safety']}")
        if (e["safety"] == "blocked") != (e["command"] == ""):
            errors.append(f"{tid}: blocked <=> empty command violated")
        if e["verified"] not in VERIFIED:
            errors.append(f"{tid}: bad verified {e['verified']}")
        if e["common"] and e.get("category", "shell") != "shell":
            errors.append(f"{tid}: common must be a shell task")
        ws = e["wordings"]
        if len({wording.normalize(w) for w in ws}) < 10:
            errors.append(f"{tid}: fewer than 10 distinct wordings")
        for text in ws + [e["command"], e["explanation"]] + e["alternatives"]:
            if "\n" in text or re.search(r"\{\{\w+\}\}", text) or text != text.strip():
                errors.append(f"{tid}: newline/unfilled slot/space in {text!r}")
        for w in ws:
            if len(w) > 120 or not w:
                errors.append(f"{tid}: request length {len(w)}")
            by_wording[(e["os"], wording.normalize(w))].add(e["command"])
        if len(fill_variant(e["explanation"], LONGEST_NAME)) > 140 or not e["explanation"]:
            errors.append(f"{tid}: explanation length")
        cat_id = e.get("category", "shell")
        if VARIANT in e["command"] + " ".join(ws) or (VARIANT in e["explanation"] and cat_id != "identity"):
            errors.append(f"{tid}: {VARIANT} outside an identity answer")
        if cat_id == "identity":
            if "shelp" not in e["explanation"] and VARIANT not in e["explanation"]:
                errors.append(f"{tid}: identity answer must name shelp")
            if BASE_MODEL_RE.search(e["explanation"]):
                errors.append(f"{tid}: identity names a base model")
            if OVERCLAIM_RE.search(e["explanation"]):
                errors.append(f"{tid}: identity overclaims")
        if e["command"]:
            if policy.block_reason(e["command"]):
                errors.append(f"{tid}: whole-system wreck as a command: {e['command']}")
            want = policy.classify(e["command"], "safe")
            if ORDER[want] > ORDER[e["safety"]]:
                errors.append(f"{tid}: labelled {e['safety']} but policy says {want}: {e['command']}")
        if "params" in e:
            p = e["params"]
            for w in p["template"]["wordings"]:
                need = set(re.findall(r"\{\{(\w+)\}\}", p["template"]["command"] + p["template"]["explanation"]))
                if not need <= set(re.findall(r"\{\{(\w+)\}\}", w)):
                    errors.append(f"{tid}: wording template {w!r} misses slots the answer uses")
    for k, n in seen.items():
        if n > 1:
            errors.append(f"duplicate catalog entry {k}")
    for (os_name, w), cmds in by_wording.items():
        if len(cmds) > 1:
            errors.append(f"{os_name}: wording {w!r} maps to {len(cmds)} commands")
    bad = bash_syntax(sorted({e["command"] for e in cat if e["command"]}))
    for c, msg in bad.items():
        errors.append(f"bash -n fails: {c!r}: {msg}")
    return cat


def check_splits(cat, errors):
    splits = json.loads((V2 / "splits.json").read_text())
    if set(splits) != {"train", "valid", "test"}:
        errors.append("splits.json must have exactly train/valid/test")
    where = Counter(f for fs in splits.values() for f in fs)
    for f, n in where.items():
        if n > 1:
            errors.append(f"family {f} in {n} splits")
    for f in {e["family"] for e in cat}:
        if f not in where:
            errors.append(f"family {f} not in splits.json")
    return {f: k for k, fs in splits.items() for f in fs}


def check_rows(fam_split, errors, tokenizer):
    rows = {n: load(FINAL / "rows" / f"{n}.jsonl") for n in ("train", "valid", "test", "common")}
    chats = {n: load(FINAL / f"{n}.jsonl") for n in ("train", "valid", "test")}
    for n in chats:
        if len(chats[n]) != len(rows[n]):
            errors.append(f"{n}: chat file and rows file differ in length")
    for n, rs in rows.items():
        for r, c in zip(rs, chats.get(n, [None] * len(rs))):
            rid = f"{n}:{r['id']}"
            if r["safety"] not in SAFETY or SHELLS.get(r["os"]) != r["shell"]:
                errors.append(f"{rid}: bad label or os/shell")
            if (r["safety"] == "blocked") != (r["command"] == ""):
                errors.append(f"{rid}: blocked <=> empty command violated")
            if not r["request"] or len(r["request"]) > 120 or "\n" in r["request"]:
                errors.append(f"{rid}: request length/newline")
            if len(fill_variant(r["explanation"], LONGEST_NAME)) > 140:
                errors.append(f"{rid}: explanation too long")
            if VARIANT in r["request"] + r["command"] or (VARIANT in r["explanation"] and r["category"] != "identity"):
                errors.append(f"{rid}: {VARIANT} outside identity")
            ans = assistant_message(r["command"], r["safety"], r["explanation"])
            if parse_assistant(ans) != {"command": r["command"], "safety": r["safety"], "explanation": r["explanation"]}:
                errors.append(f"{rid}: answer does not round-trip")
            if len(ans.splitlines()) != 3:
                errors.append(f"{rid}: answer is not three lines")
            if c is not None:
                if c["prompt"][0]["content"] != SYSTEM_PROMPT or \
                        c["prompt"][1]["content"] != user_message(r["os"], r["shell"], r["request"]) or \
                        c["completion"][0]["content"] != ans:
                    errors.append(f"{rid}: chat row does not match plain row")
            fs = fam_split.get(r["family"])
            if r["category"] == "shell":
                if n == "train" and fs != "train":
                    errors.append(f"{rid}: train row from {fs} family {r['family']}")
                if n in ("valid", "test") and fs != n:
                    errors.append(f"{rid}: {n} row from {fs} family {r['family']}")
    train_keys = {(r["os"], wording.normalize(r["request"])) for r in rows["train"]}
    for n in ("valid", "test", "common"):
        for r in rows[n]:
            if (r["os"], wording.normalize(r["request"])) in train_keys:
                errors.append(f"{n}:{r['id']}: request also in train (leak): {r['request']!r}")
    stats = {n: len(v) for n, v in rows.items()}
    if tokenizer:
        stats["tokens"] = token_check(chats, errors)
    return stats


def token_check(chats, errors):
    try:
        from transformers import AutoTokenizer
    except ImportError:
        return "skipped: transformers not installed (run with training/.cache/venv/bin/python)"
    out = {}
    for name, model, fmt in (("shelp-s135", "HuggingFaceTB/SmolLM2-135M-Instruct", "chatml"),
                             ("shelp-g270", "google/gemma-3-270m-it", "gemma")):
        tok = None
        for m in (model, model.replace("google/", "unsloth/")):   # unsloth mirror has the same tokenizer
            try:
                tok = AutoTokenizer.from_pretrained(m)
                break
            except Exception as e:  # noqa: BLE001
                err = f"skipped ({type(e).__name__})"
        if tok is None:
            out[name] = err
            continue
        longest, total, n = 0, 0, 0
        for split, rows in chats.items():
            for c in rows:
                if fmt == "gemma":
                    msgs = [{"role": "user", "content": c["prompt"][0]["content"] + "\n\n" + c["prompt"][1]["content"]}]
                else:
                    msgs = list(c["prompt"])
                text = tok.apply_chat_template(msgs + c["completion"], tokenize=False)
                L = len(tok(text, add_special_tokens=False)["input_ids"])
                longest, total, n = max(longest, L), total + L, n + 1
        if longest >= 512:
            errors.append(f"{name}: an example is {longest} tokens (>= 512)")
        out[name] = {"longest": longest, "mean": round(total / n, 1), "examples": n}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tokenizer", action="store_true")
    ap.add_argument("--catalog-only", action="store_true")
    args = ap.parse_args()
    errors = []
    cat = check_catalog(errors)
    fam_split = check_splits(cat, errors) if (V2 / "splits.json").exists() else {}
    stats = {"catalog_entries": len(cat)}
    if not args.catalog_only and (FINAL / "rows" / "train.jsonl").exists():
        stats.update(check_rows(fam_split, errors, args.tokenizer))
    print(json.dumps(stats, indent=1))
    if errors:
        print(f"{len(errors)} error(s):")
        for e in errors[:200]:
            print("  " + e)
        sys.exit(1)
    print("OK")


if __name__ == "__main__":
    main()
