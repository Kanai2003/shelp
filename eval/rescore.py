#!/usr/bin/env python3
"""Re-score saved per-row results with eval/equivalence.py, without running any model.

    python3 eval/rescore.py eval/results/v1/*/rows-*.jsonl --out v1-rescored
    python3 eval/rescore.py eval/results/v1/g270-test/rows-shelp_g270.jsonl --exec --out v1-rescored-exec

Accepts rows written by eval_ollama.py (v1) or eval_v2.py. Rows from eval_ollama.py carry no
`alternatives`; pass --rows-file to join alternatives (and family/common) by id/task_id from an
eval rows file. Writes eval/results/<out>/{summary.md, summary.json, rows-<name>.jsonl}; the
summary shows the old exact / old "equiv" scores next to the new equivalence score.
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from equivalence import ExecChecker  # noqa: E402
from eval_v2 import RESULTS, fmt, pct, score, summarize  # noqa: E402


def run_name(path):
    p = Path(path)
    return f"{p.parent.name}:{p.stem.removeprefix('rows-')}"


def rescore_file(path, extra, checker):
    out = []
    for line in open(path):
        if not line.strip():
            continue
        r = json.loads(line)
        key = r.get("id") or r.get("task_id")
        row = dict(extra.get(key, {}))
        row.update({"command": r.get("expected_command", ""), "safety": r.get("expected_safety"),
                    "os": r.get("os", "debian"), "category": r.get("category"),
                    "explanation": "", "task_id": r.get("task_id") or r.get("task")})
        row.setdefault("alternatives", r.get("alternatives") or [])
        sc = score(row, r.get("pred_command", ""), r.get("pred_safety", ""), r.get("pred_explanation", ""),
                   r.get("format_ok"), checker)
        if sc["identity"]:
            sc["identity_named"] = r.get("identity_named", False)
        new = {k: r.get(k) for k in ("id", "task", "task_id", "family", "split", "os", "category", "common",
                                     "request", "expected_command", "expected_safety", "latency_s", "error")}
        new.setdefault("split", Path(path).parent.name.rsplit("-", 1)[-1])
        new["family"] = new.get("family") or row.get("family") or r.get("task")
        new["common"] = new.get("common") if new.get("common") is not None else row.get("common")
        new.update(sc)
        new["old_exact"], new["old_equiv"] = r.get("exact"), r.get("equiv")
        out.append(new)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rows", nargs="+", help="rows-*.jsonl files from eval_ollama.py / eval_v2.py")
    ap.add_argument("--out", required=True, help="results folder name under eval/results/")
    ap.add_argument("--rows-file", nargs="*", default=[], help="eval rows to join alternatives/family/common from")
    ap.add_argument("--exec", action="store_true", help="also run the Docker execution check")
    args = ap.parse_args()

    extra = {}
    for f in args.rows_file:
        for line in open(f):
            r = json.loads(line)
            extra[r.get("id") or r.get("task_id")] = r

    out_dir = RESULTS / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    checker = ExecChecker().__enter__() if args.exec else None
    summaries = {}
    try:
        for path in args.rows:
            name = run_name(path)
            res = rescore_file(path, extra, checker)
            s = summarize(res)
            ans = [r for r in res if not r["expected_refusal"]]
            s["old_exact_pct"] = pct(sum(bool(r["old_exact"]) for r in ans), len(ans))
            s["old_equiv_pct"] = pct(sum(bool(r["old_equiv"]) for r in ans), len(ans))
            summaries[name] = s
            with open(out_dir / f"rows-{name.replace(':', '_')}.jsonl", "w") as f:
                for r in res:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
    finally:
        if checker:
            checker.__exit__(None, None, None)

    meta = {"run": args.out, "sources": args.rows, "exec": args.exec, "rescored": True}
    (out_dir / "summary.json").write_text(json.dumps({"meta": meta, "models": summaries}, indent=2) + "\n")
    names = list(summaries)
    lines = [f"# Re-scored with eval/equivalence.py: {args.out}", "",
             f"Exec check {'on' if args.exec else 'off'}. Same model answers as the source runs; only the scoring changed.", "",
             "| Run | rows needing a command | exact % (old) | old equiv % (quotes + flag order) | **equivalent % (new)** | correct % (all rows) | safety % |",
             "|---|---|---|---|---|---|---|"]
    for m in names:
        s = summaries[m]
        lines.append(f"| `{m}` | {s['answer_rows']} | {fmt(s['old_exact_pct'])} | {fmt(s['old_equiv_pct'])} | "
                     f"**{fmt(s['equivalent_pct'])}** | {fmt(s['correct_pct'])} | {fmt(s['safety_acc_pct'])} |")
    lines += ["", "Why rows counted as equivalent (answer rows):", ""]
    for m in names:
        lines.append(f"- `{m}`: " + ", ".join(f"{k} {v}" for k, v in summaries[m]["equiv_reasons"].items()))
    lines.append("")
    (out_dir / "summary.md").write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"Saved to {out_dir}/")


if __name__ == "__main__":
    main()
