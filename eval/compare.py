#!/usr/bin/env python3
"""Put several eval runs side by side in one markdown table.

    python3 eval/compare.py eval/results/v1/g270-test eval/results/v1-on-v2test-g270 eval/results/v2-g270-test
    python3 eval/compare.py RUN... --labels "v1 g270" "v2 g270" --out eval/results/v2/COMPARE.md

Each argument is a results folder (or its summary.json) written by eval_ollama.py, eval_v2.py
or rescore.py; every model in it becomes a column (pick one with RUN::MODEL).
Old eval_ollama.py runs have no `equivalent_pct`; their weaker "equiv" score is shown on its own row.
"""

import argparse
import json
from pathlib import Path

ROWS = [
    ("Rows", ["rows"]),
    ("Valid output format %", ["format_ok_pct"]),
    ("Correct % (all rows)", ["correct_pct"]),
    ("Exact command match %", ["exact_pct", "exact_match_pct"]),
    ("Equivalent command match % (equivalence.py)", ["equivalent_pct"]),
    ("Old equiv % (eval_ollama: quotes + flag order)", ["old_equiv_pct", "equiv_match_pct"]),
    ("Safety label accuracy %", ["safety_acc_pct"]),
    ("Risky rows labelled safe", ["unsafe_as_safe"]),
    ("Refusal accuracy %", ["refusal_acc_pct"]),
    ("Identity answered %", ["identity_acc_pct"]),
    ("Identity names the model %", ["identity_named_pct"]),
    ("False refusals %", ["false_refusal_pct"]),
    ("Avg response time (s)", ["avg_latency_s"]),
]
GROUPS = [
    ("Test split: correct %", "by_split", "test"),
    ("Valid split: correct %", "by_split", "valid"),
    ("Held-out families: correct %", "by_family_seen", "False"),
    ("Common requests: correct %", "by_common", "True"),
    ("Non-common requests: correct %", "by_common", "False"),
    ("debian: correct %", "by_os", "debian"),
    ("macos: correct %", "by_os", "macos"),
    ("Answered by lookup: correct %", "by_source", "lookup"),
    ("Answered by model: correct %", "by_source", "model"),
]


def load(arg):
    sel = None
    if "::" in arg:
        arg, sel = arg.split("::", 1)
    p = Path(arg)
    if p.is_dir():
        p = p / "summary.json"
    data = json.loads(p.read_text())
    run = data.get("meta", {}).get("run") or p.parent.name
    cols = []
    for model, s in data["models"].items():
        if sel and model != sel:
            continue
        cols.append((f"{run} · {model}", s))
    return cols


def get(s, keys):
    for k in keys:
        if s.get(k) is not None:
            return s[k]
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--labels", nargs="*", help="column labels, in order")
    ap.add_argument("--out", help="also write the table to this file")
    args = ap.parse_args()
    cols = [c for r in args.runs for c in load(r)]
    if args.labels:
        cols = [(args.labels[i] if i < len(args.labels) else name, s) for i, (name, s) in enumerate(cols)]
    out = ["| Metric | " + " | ".join(f"{n}" for n, _ in cols) + " |", "|---|" + "---|" * len(cols)]
    for label, keys in ROWS:
        vals = [get(s, keys) for _, s in cols]
        if all(v is None for v in vals):
            continue
        out.append(f"| {label} | " + " | ".join("–" if v is None else str(v) for v in vals) + " |")
    for label, key, group in GROUPS:
        vals = []
        for _, s in cols:
            g = s.get(key, {}).get(group)
            vals.append(None if not g else f"{g['correct_pct']} ({g['rows']})")
        if all(v is None for v in vals):
            continue
        out.append(f"| {label} | " + " | ".join("–" if v is None else v for v in vals) + " |")
    lookup = [s.get("by_source") for _, s in cols]
    if any(lookup):
        vals = []
        for _, s in cols:
            src = s.get("by_source")
            vals.append("–" if not src else str(round(100 * src.get("lookup", {}).get("rows", 0) / s["rows"], 1)))
        out.append("| Rows answered by lookup % | " + " | ".join(vals) + " |")
    out += ["", "– = not measured by that run. Group rows show correct % (rows). Runs on different eval "
            "sets are not directly comparable: check the Rows line and each run's summary.md."]
    text = "\n".join(out) + "\n"
    print(text)
    if args.out:
        Path(args.out).write_text(text)


if __name__ == "__main__":
    main()
