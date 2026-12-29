#!/usr/bin/env python3
"""Expand seed tasks into data/train.jsonl and data/eval.jsonl.

Usage:
    python3 build.py                 # defaults
    python3 build.py --fills 12      # more slot combinations per phrasing

Everything is deterministic: the same seeds and options give the same files.
"""

import argparse
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

# prompt_format.py (the training prompt layout, shared with the app) lives in training/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "training"))
from seeds import ALL_TASKS
from seeds.common import POOLS, SHELLS

SLOT_RE = re.compile(r"\{\{(\w+)\}\}")

# Whole tasks kept out of training. They measure whether the model can handle
# a request it never saw, using what it learned from similar tasks.
UNSEEN_TASKS = {
    "text.wc_w", "files.md5", "git.diff_staged", "text.grep_v", "processes.kill9_pid",
    "network.http_headers", "archives.zip_list", "system.utc", "dev.docker_ps_all",
    "packages.npm_dev", "files.find_old", "text.upper",
}


def slots_in(text):
    return set(SLOT_RE.findall(text))


def fill(text, values):
    return SLOT_RE.sub(lambda m: values[m.group(1)], text)


def sample_values(task, names, rng):
    values = {}
    for name in sorted(names):
        if name in values:
            continue
        pool = task.pools.get(name) or POOLS.get(name)
        if pool is None:
            raise SystemExit(f"{task.id}: no pool for slot {{{{{name}}}}}")
        choice = rng.choice(pool)
        if isinstance(choice, dict):
            values.update(choice)
        else:
            values[name] = choice
    return values


def make_rows(task, os_name, request_tpl, n_fills, rng):
    """Fill one phrasing n_fills times (once if it has no slots)."""
    command_tpl = task.commands[os_name]
    explain_tpl = task.explanations[os_name]
    req_slots = slots_in(request_tpl)
    rows, seen = [], set()
    attempts = n_fills if req_slots else 1
    for _ in range(attempts * 3):  # extra tries to get distinct fills
        if len(rows) >= attempts:
            break
        values = sample_values(task, req_slots, rng)
        missing = (slots_in(command_tpl) | slots_in(explain_tpl)) - set(values)
        if missing:
            raise SystemExit(f"{task.id}/{os_name}: '{request_tpl}' does not mention {sorted(missing)} "
                             f"but the command or explanation needs it")
        request = fill(request_tpl, values)
        if request in seen:
            continue
        seen.add(request)
        rows.append({
            "os": os_name,
            "shell": SHELLS[os_name],
            "request": request,
            "command": fill(command_tpl, values),
            "explanation": fill(explain_tpl, values),
            "safety": task.safety[os_name],
            "category": task.category,
            "task": task.id,
            "_protected": [v for k, v in values.items() if k in req_slots],
        })
    return rows


def add_noise(row, rng):
    """Return a copy of the row with a realistic typo or casing change, or None.

    Real users type fast. A small share of noisy requests teaches the model
    not to fall apart on "shwo disk space". Slot values (file names, ports)
    are never altered, because the command must still match them.
    """
    words = row["request"].split(" ")
    protected = row["_protected"]
    candidates = [i for i, w in enumerate(words)
                  if len(w) >= 5 and w.isalpha() and not any(w in p or p in w for p in protected)]
    choice = rng.random()
    if choice < 0.6 and candidates:
        i = rng.choice(candidates)
        w = words[i]
        j = rng.randrange(1, len(w) - 1)
        op = rng.choice(["swap", "drop", "double"])
        if op == "swap":
            w = w[:j] + w[j + 1] + w[j] + w[j + 2:]
        elif op == "drop":
            w = w[:j] + w[j + 1:]
        else:
            w = w[:j] + w[j] + w[j:]
        words[i] = w
        text = " ".join(words)
    elif choice < 0.85:
        text = row["request"][:1].upper() + row["request"][1:]
    else:
        text = row["request"] + "?"
    if text == row["request"]:
        return None
    return {**row, "request": text}


# Categories that hold out more than one phrasing per task, so the eval split
# has enough of them to measure. Everything else holds out exactly one.
HOLDOUT_PER_TASK = {"identity": 3}


def holdout_index(task_id, n):
    """Pick one phrasing (never the first, canonical one) for the eval split."""
    return 1 + random.Random(f"holdout:{task_id}").randrange(n - 1)


def holdout_indices(task, n):
    """Phrasings of `task` that go to eval. Tasks with fewer than 4 phrasings
    hold out none; otherwise holdout_index() plus, for HOLDOUT_PER_TASK
    categories, extra picks while at least 3 phrasings stay in train."""
    if n < 4:
        return set()
    picks = {holdout_index(task.id, n)}
    want = min(HOLDOUT_PER_TASK.get(task.category, 1), n - 3)
    rng = random.Random(f"holdout-extra:{task.id}")
    while len(picks) < want:
        picks.add(1 + rng.randrange(n - 1))
    return picks


def build(fills, noise_rate, seed):
    train, evals = [], []
    for task in ALL_TASKS:
        for os_name in task.oses:
            requests = task.requests[os_name]
            hold = holdout_indices(task, len(requests))
            for idx, req in enumerate(requests):
                rng = random.Random(f"{seed}:{task.id}:{os_name}:{req}")
                if task.id in UNSEEN_TASKS:
                    for r in make_rows(task, os_name, req, 1, rng):
                        evals.append({**r, "eval_type": "unseen_task"})
                elif idx in hold:
                    for r in make_rows(task, os_name, req, 1, rng):
                        evals.append({**r, "eval_type": "paraphrase"})
                else:
                    rows = make_rows(task, os_name, req, fills, rng)
                    train.extend(rows)
                    for r in rows:
                        if rng.random() < noise_rate:
                            noisy = add_noise(r, rng)
                            if noisy:
                                train.append(noisy)

    # Drop exact duplicates (same OS + request) inside each split.
    conflicts = []

    def dedupe(rows):
        out, seen = [], {}
        for r in rows:
            key = (r["os"], r["request"])
            if key not in seen:
                seen[key] = r
                out.append(r)
            elif seen[key]["command"] != r["command"]:
                conflicts.append(f"{key}: {seen[key]['task']} -> {seen[key]['command']!r} vs "
                                 f"{r['task']} -> {r['command']!r}")
        return out

    train, evals = dedupe(train), dedupe(evals)
    # An eval request must never also appear in training.
    train_by_key = {(r["os"], r["request"].lower()): r for r in train}
    kept = []
    for r in evals:
        # Case-insensitive here: "Find x" in train would leak "find x" in eval.
        if (r["os"], r["request"].lower()) not in train_by_key:
            kept.append(r)
    evals = kept
    if conflicts:
        # Same words, different answer: the model cannot learn both. Fix the seeds.
        raise SystemExit("Conflicting requests:\n  " + "\n  ".join(conflicts))

    random.Random(seed).shuffle(train)
    for split, rows in (("train", train), ("eval", evals)):
        for i, r in enumerate(rows):
            r.pop("_protected", None)
            r["id"] = f"{split}-{i:06d}"
    return train, evals


FIELD_ORDER = ["id", "os", "shell", "request", "command", "explanation", "safety", "category", "task", "eval_type"]


def write_jsonl(path, rows):
    with open(path, "w") as f:
        for r in rows:
            ordered = {k: r[k] for k in FIELD_ORDER if k in r}
            f.write(json.dumps(ordered, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fills", type=int, default=8, help="slot fills per phrasing (default 8)")
    ap.add_argument("--noise", type=float, default=0.15, help="share of train rows that get a noisy copy")
    ap.add_argument("--seed", default="shelp-v1")
    ap.add_argument("--out", default=str(Path(__file__).parent / "data"))
    args = ap.parse_args()

    train, evals = build(args.fills, args.noise, args.seed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl(out / "train.jsonl", train)
    write_jsonl(out / "eval.jsonl", evals)

    stats = {
        "tasks": len(ALL_TASKS),
        "train_rows": len(train),
        "eval_rows": len(evals),
        "train_by_os": Counter(r["os"] for r in train),
        "train_by_safety": Counter(r["safety"] for r in train),
        "train_by_category": Counter(r["category"] for r in train),
        "eval_by_type": Counter(r["eval_type"] for r in evals),
        "eval_by_safety": Counter(r["safety"] for r in evals),
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
