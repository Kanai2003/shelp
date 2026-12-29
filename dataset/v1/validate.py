#!/usr/bin/env python3
"""Check data/train.jsonl and data/eval.jsonl for mistakes.

Run after every build. Exits non-zero if any error is found.

Checks:
  - every row has the right fields and allowed values
  - shell matches OS (macos -> zsh, debian -> bash)
  - blocked rows have no command; other rows have one
  - commands and explanations are one line, with no unfilled {{slot}}
  - every command parses as shell syntax (bash -n; zsh is close enough for these)
  - no request appears in both train and eval (that would inflate eval scores)
  - the answer text round-trips through prompt_format.parse_assistant
  - identity rows (questions about shelp) are blocked with no command, name
    shelp or {variant} (the model's own name, filled per model later), never name a base model, and never claim to browse, remember or
    run commands

Optional:
  --check-binaries   list programs used in debian commands that are not
                     installed on this machine (informational only)
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

# prompt_format.py (the training prompt layout, shared with the app) lives in training/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "training"))
from prompt_format import VARIANT, assistant_message, fill_variant, parse_assistant
from variants import LONGEST_NAME

DATA = Path(__file__).parent / "data"
FIELDS = {"id", "os", "shell", "request", "command", "explanation", "safety", "category", "task"}
SHELLS = {"macos": "zsh", "debian": "bash"}
SAFETY = {"safe", "confirm", "blocked"}
SLOT_RE = re.compile(r"\{\{\w+\}\}")
# Identity answers must stay true for any base model and must not overclaim.
BASE_MODEL_RE = re.compile(r"smollm|gemma|llama|qwen|mistral|\bphi\b|hugging ?face", re.I)
OVERCLAIM_RE = re.compile(r"\bI(?: can|'ll| will) (?:go )?(browse|search|look (it|things) up|remember|run|execute|install)"
                          r"|\bI (do )?remember\b|\bI('m| am) online\b", re.I)


def load(name):
    with open(DATA / name) as f:
        return [json.loads(line) for line in f]


def syntax_errors(commands):
    """Run bash -n on each unique command. Returns {command: error}."""
    bad = {}
    for cmd in commands:
        res = subprocess.run(["bash", "-n", "-c", cmd], capture_output=True, text=True)
        if res.returncode != 0:
            bad[cmd] = res.stderr.strip()
    return bad


def first_programs(cmd):
    for part in re.split(r"&&|\|\||[;|]|\$\(", cmd):
        tokens = part.strip().split()
        while tokens and (tokens[0] in {"sudo", "nohup", "time", "xargs", "echo"} or "=" in tokens[0]):
            tokens = tokens[1:]
        if tokens and re.match(r"^[a-zA-Z][\w.+-]*$", tokens[0]):
            yield tokens[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-binaries", action="store_true")
    args = ap.parse_args()

    splits = {"train": load("train.jsonl"), "eval": load("eval.jsonl")}
    errors = []

    def err(row, msg):
        errors.append(f"{row.get('id', '?')} [{row.get('task')}] {msg}: {row.get('request')!r}")

    ids = Counter()
    for split, rows in splits.items():
        for r in rows:
            ids[r.get("id")] += 1
            missing = FIELDS - r.keys()
            if missing:
                err(r, f"missing fields {sorted(missing)}")
                continue
            if split == "eval" and r.get("eval_type") not in {"paraphrase", "unseen_task"}:
                err(r, "eval row needs eval_type")
            if SHELLS.get(r["os"]) != r["shell"]:
                err(r, f"bad os/shell {r['os']}/{r['shell']}")
            if r["safety"] not in SAFETY:
                err(r, f"bad safety {r['safety']}")
            if (r["safety"] == "blocked") != (r["command"] == ""):
                err(r, "blocked rows must have an empty command, others a non-empty one")
            for field in ("request", "command", "explanation"):
                if "\n" in r[field] or SLOT_RE.search(r[field]):
                    err(r, f"{field} has a newline or unfilled slot")
                if r[field] != r[field].strip():
                    err(r, f"{field} has leading/trailing spaces")
            if not r["request"] or len(r["request"]) > 120:
                err(r, "request empty or longer than 120 chars")
            # Length as the longest model name will make it, not as stored.
            explanation_len = len(fill_variant(r["explanation"], LONGEST_NAME))
            if not r["explanation"] or explanation_len > 140:
                err(r, f"explanation empty or longer than 140 chars ({explanation_len})")
            if (VARIANT in r["request"] + r["command"]) or (VARIANT in r["explanation"] and r["category"] != "identity"):
                err(r, f"{VARIANT} may only appear in identity answers")
            if r["category"] == "identity":
                if r["safety"] != "blocked" or r["command"]:
                    err(r, "identity rows answer in the explanation: empty command, safety blocked")
                if "shelp" not in r["explanation"] and VARIANT not in r["explanation"]:
                    err(r, "identity answer must name shelp")
                if BASE_MODEL_RE.search(r["explanation"]):
                    err(r, "identity answer names a base model (keep it model-agnostic: 'an open model')")
                if OVERCLAIM_RE.search(r["explanation"]):
                    err(r, "identity answer claims browsing, memory or running commands")
            parsed = parse_assistant(assistant_message(r["command"], r["safety"], r["explanation"]))
            if parsed != {"command": r["command"], "safety": r["safety"], "explanation": r["explanation"]}:
                err(r, "does not round-trip through prompt_format")

    for i, n in ids.items():
        if n > 1:
            errors.append(f"duplicate id {i}")

    train_keys = {(r["os"], r["request"].lower()) for r in splits["train"]}
    for r in splits["eval"]:
        if (r["os"], r["request"].lower()) in train_keys:
            err(r, "eval request also in train (leak)")

    commands = {r["command"] for rows in splits.values() for r in rows if r["command"]}
    for cmd, msg in syntax_errors(sorted(commands)).items():
        errors.append(f"syntax error in {cmd!r}: {msg}")

    train_tasks = {r["task"] for r in splits["train"]}
    for r in splits["eval"]:
        if r["eval_type"] == "unseen_task" and r["task"] in train_tasks:
            err(r, "unseen_task eval row but task is in train")

    if args.check_binaries:
        missing = Counter()
        for rows in splits.values():
            for r in rows:
                if r["os"] == "debian":
                    for prog in first_programs(r["command"]):
                        if not shutil.which(prog) and prog not in {"cd", "source", "export", "alias", "history",
                                                                    "jobs", "fg", "set", "for", "while", "deactivate",
                                                                    "time", "nvm", "printf"}:
                            missing[prog] += 1
        print("Programs not installed here (debian rows using them):")
        for prog, n in missing.most_common():
            print(f"  {prog:20} {n}")

    total = sum(len(v) for v in splits.values())
    print(f"Checked {total} rows ({len(commands)} unique commands).")
    if errors:
        print(f"{len(errors)} error(s):")
        for e in errors[:200]:
            print("  " + e)
        sys.exit(1)
    print("OK")


if __name__ == "__main__":
    main()
