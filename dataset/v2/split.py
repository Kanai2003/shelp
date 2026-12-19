#!/usr/bin/env python3
"""Stage 3: split families into train / valid / test -> dataset/v2/splits.json

    python3 dataset/v2/split.py [--seed shelp-v2]

* The unit is the family, so a test family is never seen in training.
* Families whose tasks share a near-identical command (same program,
  subcommand and flag set, see lib/cmdparse.signature) are grouped and always
  land in the same split, so a curated task and a tldr example for the same
  command can't leak across splits.
* Stratified: groups that contain a "common" task are shuffled and split on
  their own, so the common set is represented in valid and test too.
* Identity / refusal families always go to train (there are few of them and the
  model must learn them); their eval rows are held-out wordings instead
  (see rows.py).
* Very large groups (> --max-group tasks) stay in train so one tool can't make
  up a big part of the test set.

splits.json holds exactly {"train": [...], "valid": [...], "test": [...]};
the numbers go to data/build/split_report.json and are printed.
"""

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.cmdparse import signature
from lib.paths import BUILD, CATALOG, V2


def load_catalog():
    out = []
    for os_name in ("debian", "macos"):
        with open(CATALOG / f"{os_name}.jsonl") as f:
            out += [json.loads(l) for l in f]
    return out


class UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", default="shelp-v2")
    ap.add_argument("--valid", type=float, default=0.10)
    ap.add_argument("--test", type=float, default=0.10)
    ap.add_argument("--max-group", type=int, default=60, help="groups with more task-os entries stay in train")
    args = ap.parse_args()

    cat = load_catalog()
    uf = UF()
    sig_owner = {}
    for e in cat:
        uf.find(e["family"])
        if e["category"] != "shell":
            continue
        for cmd in [e["command"]] + e.get("alternatives", []):
            sig = signature(cmd)
            # only specific signatures link families: some flag or a subcommand ("cat x" alone links nothing)
            if not sig or not any(flags or " " in h for h, flags in sig):
                continue
            s = (e["os"], sig)
            if s in sig_owner:
                uf.union(e["family"], sig_owner[s])
            else:
                sig_owner[s] = e["family"]
    groups = defaultdict(set)
    for e in cat:
        groups[uf.find(e["family"])].add(e["family"])
    gsize = Counter()
    gcommon = defaultdict(bool)
    gnonshell = defaultdict(bool)
    for e in cat:
        g = uf.find(e["family"])
        gsize[g] += 1
        gcommon[g] |= e["common"]
        gnonshell[g] |= e["category"] != "shell"

    assign = {}
    rng = random.Random(f"{args.seed}:split")
    for stratum in ("common", "other"):
        gs = sorted(g for g in groups if not gnonshell[g] and gcommon[g] == (stratum == "common")
                    and gsize[g] <= args.max_group)
        rng.shuffle(gs)
        n_fam = sum(len(groups[g]) for g in gs)
        got = {"test": 0, "valid": 0}
        for g in gs:
            for split, share in (("test", args.test), ("valid", args.valid)):
                if got[split] < share * n_fam * (1 + 0.0):
                    assign[g] = split
                    got[split] += len(groups[g])
                    break
            else:
                assign[g] = "train"
    for g in groups:
        assign.setdefault(g, "train")

    splits = {"train": [], "valid": [], "test": []}
    for g, fams in groups.items():
        splits[assign[g]].extend(fams)
    for k in splits:
        splits[k] = sorted(splits[k])
    (V2 / "splits.json").write_text(json.dumps(splits, indent=1) + "\n")

    fam_split = {f: k for k, fs in splits.items() for f in fs}
    rep = {"seed": args.seed, "groups": len(groups), "largest_groups": [(sorted(groups[g])[:6], gsize[g])
                                                                        for g, _ in gsize.most_common(8)],
           "families": {k: len(v) for k, v in splits.items()}}
    by = defaultdict(Counter)
    for e in cat:
        s = fam_split[e["family"]]
        by[f"{e['os']}"][s] += 1
        if e["common"]:
            by[f"{e['os']}_common"][s] += 1
    rep["tasks"] = {k: dict(v) for k, v in by.items()}
    BUILD.mkdir(parents=True, exist_ok=True)
    (BUILD / "split_report.json").write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
