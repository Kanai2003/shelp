#!/usr/bin/env python3
"""Stage 4: catalog + splits -> training rows in dataset/v2/data/final/

    python3 dataset/v2/rows.py [--seed shelp-v2] [--target 85000]

Train rows come from train families only. Each (task, os) gets a row budget
(common tasks more, tldr tasks fewer, so big families can't dominate), spread
over its wordings with freshly sampled slot values (ports, files, days, ...),
plus ~10% noisy copies (typo / capital / "?") that never touch slot values.
The per-OS budgets are scaled so Debian and macOS end up about 50/50.

Eval rows:
  valid / test   shell tasks of valid / test families (eval_type "unseen_family"),
                 up to 2 (valid) / 3 (test) wordings per (task, os);
                 plus held-out wordings of identity/refusal tasks (eval_type "paraphrase"),
                 which are never used in training.
  common         rows/common.jsonl: 2 new wordings per common (task, os), generated
                 with other frames, in neither the catalog nor train (eval_type
                 "common_heldout"); "family_split" says whether the family was trained on.

Outputs (same chat layout as v1 data/final):
  data/final/{train,valid,test}.jsonl              {"prompt": [system, user], "completion": [assistant]}
  data/final/rows/{train,valid,test,common}.jsonl  plain fields for eval / analysis
  data/final/report.json
"""

import argparse
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import wording
from lib.paths import CATALOG, FINAL, V2
from lib.taskdef import SLOT_RE, fill

from prompt_format import SYSTEM_PROMPT, assistant_message, user_message

MAX_REQUEST = 120
NONSHELL_HOLDOUT = 4      # wordings per identity/refusal (task, os) kept out of training (2 valid + 2 test)


def load(path):
    with open(path) as f:
        return [json.loads(l) for l in f]


def to_chat(r):
    return {"prompt": [{"role": "system", "content": SYSTEM_PROMPT},
                       {"role": "user", "content": user_message(r["os"], r["shell"], r["request"])}],
            "completion": [{"role": "assistant", "content": assistant_message(r["command"], r["safety"], r["explanation"])}]}


def sample(e, rng):
    """One random value per slot of a parametrised catalog entry."""
    p = e["params"]
    vals = {}
    for slot in sorted(p["pools"]):
        if slot in vals:
            continue
        choice = rng.choice(p["pools"][slot])
        for _ in range(8):                      # two slots of the same kind get different values
            if isinstance(choice, dict) or choice not in vals.values():
                break
            choice = rng.choice(p["pools"][slot])
        if isinstance(choice, dict):
            for k, v in choice.items():
                vals.setdefault(k, v)
        else:
            vals[slot] = choice
    for k, v in p["defaults"].items():
        vals.setdefault(k, v)
    return vals


def realize(e, wtpl, vals):
    t = e["params"]["template"]
    return {"request": fill(wtpl, vals), "command": fill(t["command"], vals),
            "alternatives": [fill(a, vals) for a in t["alternatives"] if set(SLOT_RE.findall(a)) <= set(vals)],
            "explanation": fill(t["explanation"], vals), "values": [vals[s] for s in set(SLOT_RE.findall(wtpl))]}


def make_row(e, req, cmd, alts, expl, split, eval_type, values=()):
    return {"task_id": e["task_id"], "task": e["task_id"], "family": e["family"], "os": e["os"], "shell": e["shell"],
            "request": req, "command": cmd, "alternatives": alts, "safety": e["safety"], "explanation": expl,
            "category": e["category"], "common": e["common"], "source": e["source"], "split": split,
            "eval_type": eval_type, "_values": list(values)}


def rows_for(e, templates, n, rng, split, eval_type, allow_repeat=False):
    """n rows over the wording templates (round robin), each with fresh values."""
    out, seen = [], set()
    if not templates:
        return out
    tries = 0
    i = 0
    while len(out) < n and tries < n * 6:
        tries += 1
        w = templates[i % len(templates)]
        i += 1
        if "params" in e:
            vals = sample(e, rng)
            r = realize(e, w, vals)
        else:
            r = {"request": w, "command": e["command"], "alternatives": e["alternatives"],
                 "explanation": e["explanation"], "values": []}
        key = r["request"].lower()
        if (key in seen and not allow_repeat) or len(r["request"]) > MAX_REQUEST:
            continue
        seen.add(key)
        out.append(make_row(e, r["request"], r["command"], r["alternatives"], r["explanation"], split, eval_type,
                            r["values"]))
    return out


def add_noise(row, rng):
    words = row["request"].split(" ")
    protected = row["_values"]
    cands = [i for i, w in enumerate(words) if len(w) >= 5 and w.isalpha()
             and not any(w in p or p in w for p in protected)]
    c = rng.random()
    if c < 0.55 and cands:
        i = rng.choice(cands)
        w = words[i]
        j = rng.randrange(1, len(w) - 1)
        op = rng.choice(["swap", "drop", "double"])
        w = (w[:j] + w[j + 1] + w[j] + w[j + 2:]) if op == "swap" else (w[:j] + w[j + 1:]) if op == "drop" else (w[:j] + w[j] + w[j:])
        words[i] = w
        text = " ".join(words)
    elif c < 0.8:
        text = row["request"][:1].upper() + row["request"][1:]
    else:
        text = row["request"].rstrip("?") + "?"
    if text == row["request"]:
        return None
    return {**row, "request": text, "noise": True}


def budget(e):
    if e["category"] != "shell":
        return 60
    if e["common"]:
        return 30
    if e["source"].startswith("tldr"):
        return 12
    return 22


def common_heldout(e, catalog_keys, rng):
    """2 wordings for a common task that are in neither the catalog nor training."""
    t = e.get("params", {}).get("template")
    base = t["wordings"][:4] if t else e["wordings"][:4]
    cands = wording.expand(base, e["os"], f"heldout:{e['task_id']}:{e['os']}", target=40)
    out = []
    for w in cands[len(base):]:
        k = re.sub(r"\{\{\w+\}\}", "{}", wording.normalize(w))
        if k in catalog_keys:
            continue
        out.append(w)
    rng.shuffle(out)
    return out[:2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", default="shelp-v2")
    ap.add_argument("--target", type=int, default=90000, help="approximate number of train rows")
    ap.add_argument("--noise", type=float, default=0.10)
    args = ap.parse_args()
    t0 = time.time()

    cat = load(CATALOG / "debian.jsonl") + load(CATALOG / "macos.jsonl")
    splits = json.loads((V2 / "splits.json").read_text())
    fam_split = {f: k for k, fs in splits.items() for f in fs}

    # nonshell held-out wordings
    held = {}
    for e in cat:
        if e["category"] != "shell":
            ws = (e.get("params", {}).get("template", {}) or {}).get("wordings") or e["wordings"]
            idx = list(range(1, len(ws)))
            random.Random(f"{args.seed}:hold:{e['task_id']}:{e['os']}").shuffle(idx)
            held[(e["task_id"], e["os"])] = sorted(idx[:NONSHELL_HOLDOUT])

    def templates(e):
        return e["params"]["template"]["wordings"] if "params" in e else e["wordings"]

    # per-OS scaling so train rows are ~50/50 and near the target. A task without
    # slots can give at most one row per wording, so solve for the scale.
    def capacity(e):
        if "params" not in e:
            return len(templates(e))
        pools = e["params"]["pools"]
        cap = 0
        for w in templates(e):
            n = 1
            for s in set(SLOT_RE.findall(w)):
                n *= len(pools.get(s) or [1])
            cap += min(n, 50)
        return int(cap * 0.8)

    def total(os_name, sc):
        return sum(min(capacity(e), max(min(len(templates(e)), 10), round(budget(e) * sc)))
                   for e in cat if e["os"] == os_name and e["category"] == "shell" and fam_split[e["family"]] == "train")
    scale = {}
    want = args.target / 2 / (1 + args.noise) * 0.965     # ~3.5% of rows are identity/refusal
    want = min(want, total("debian", 20.0), total("macos", 20.0))   # keep the OSes balanced
    for o in ("debian", "macos"):
        lo, hi = 0.05, 20.0
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if total(o, mid) < want else (lo, mid)
        scale[o] = hi

    train, valid, test = [], [], []
    for e in sorted(cat, key=lambda e: (e["os"], e["task_id"])):
        rng = random.Random(f"{args.seed}:{e['task_id']}:{e['os']}")
        split = fam_split[e["family"]]
        ws = templates(e)
        if e["category"] != "shell":
            h = held[(e["task_id"], e["os"])]
            train_ws = [w for i, w in enumerate(ws) if i not in h]
            n = len(train_ws) * 4
            train += rows_for(e, train_ws, n, rng, "train", "train", allow_repeat=True)
            hw = [ws[i] for i in h]
            valid += rows_for(e, hw[: len(hw) // 2], len(hw) // 2, rng, "valid", "paraphrase")
            test += rows_for(e, hw[len(hw) // 2:], len(hw) - len(hw) // 2, rng, "test", "paraphrase")
            continue
        if split == "train":
            n = min(capacity(e), max(min(len(ws), 10), round(budget(e) * scale[e["os"]])))
            train += rows_for(e, ws, n, rng, "train", "train")
        else:
            k = 2 if split == "valid" else 3
            order = ws[:]
            rng.shuffle(order)
            rows = rows_for(e, order[:k], k, rng, split, "unseen_family")
            (valid if split == "valid" else test).extend(rows)

    # noise copies (train only)
    nrng = random.Random(f"{args.seed}:noise")
    noisy = []
    for r in train:
        if nrng.random() < args.noise:
            n = add_noise(r, nrng)
            if n:
                noisy.append(n)
    train += noisy

    # dedupe train by (os, request); conflicting answers -> drop both
    seen = {}
    conflicts = set()
    for r in train:
        k = (r["os"], wording.normalize(r["request"]))
        if k in seen and seen[k]["command"] != r["command"]:
            conflicts.add(k)
        seen.setdefault(k, r)
    train_d, used = [], set()
    for r in train:
        k = (r["os"], wording.normalize(r["request"]))
        if k in conflicts or (k in used and r["category"] == "shell"):
            continue
        used.add(k)
        train_d.append(r)
    train = train_d

    # leakage: eval requests never in train
    def leak_free(rows):
        out = []
        for r in rows:
            if (r["os"], wording.normalize(r["request"])) not in used:
                out.append(r)
        return out
    valid, test = leak_free(valid), leak_free(test)

    # common held-out set
    catalog_keys = set()
    for e in cat:
        for w in templates(e):
            catalog_keys.add(re.sub(r"\{\{\w+\}\}", "{}", wording.normalize(w)))
        for w in e["wordings"]:
            catalog_keys.add(wording.normalize(w))
    common = []
    for e in sorted(cat, key=lambda e: (e["os"], e["task_id"])):
        if not e["common"]:
            continue
        rng = random.Random(f"{args.seed}:common:{e['task_id']}:{e['os']}")
        hw = common_heldout(e, catalog_keys, rng)
        rows = rows_for(e, hw, len(hw), rng, "common", "common_heldout")
        for r in rows:
            r["family_split"] = fam_split[e["family"]]
        common += leak_free(rows)

    random.Random(f"{args.seed}:shuffle").shuffle(train)
    FINAL.mkdir(parents=True, exist_ok=True)
    (FINAL / "rows").mkdir(exist_ok=True)
    for name, rows in (("train", train), ("valid", valid), ("test", test), ("common", common)):
        for i, r in enumerate(rows):
            r["id"] = f"{name}-{i:06d}"
        clean = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
        with open(FINAL / "rows" / f"{name}.jsonl", "w") as f:
            for r in clean:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        if name != "common":
            with open(FINAL / f"{name}.jsonl", "w") as f:
                for r in rows:
                    f.write(json.dumps(to_chat(r), ensure_ascii=False) + "\n")

    def summ(rows):
        return {"rows": len(rows), "by_os": dict(Counter(r["os"] for r in rows)),
                "by_category": dict(Counter(r["category"] for r in rows)),
                "by_safety": dict(Counter(r["safety"] for r in rows)),
                "by_eval_type": dict(Counter(r["eval_type"] for r in rows)),
                "common_rows": sum(r["common"] for r in rows),
                "tasks": len({(r["task_id"], r["os"]) for r in rows}),
                "families": len({r["family"] for r in rows})}
    report = {"seed": args.seed, "target": args.target, "train": summ(train), "valid": summ(valid), "test": summ(test),
              "common": {**summ(common), "by_family_split": dict(Counter(r["family_split"] for r in common))},
              "train_noise_rows": sum(1 for r in train if r.get("noise")),
              "train_conflicts_dropped": len(conflicts),
              "max_rows_per_task": max(Counter((r["task_id"], r["os"]) for r in train).values()),
              "seconds": round(time.time() - t0, 1)}
    (FINAL / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
