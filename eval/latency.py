#!/usr/bin/env python3
"""Time the shelp app: median, p95 and p99 of the full command, from start to printed answer.

    python3 eval/latency.py --binary /usr/bin/shelp --model g270-v4 --run-name my-run
    python3 eval/latency.py --binary app/target/release/shelp --model-dir dist/models --limit 60   # quick try
    python3 eval/latency.py --summarize eval/results/my-run      # rebuild the summary from saved rows

Passes, in order, one request at a time: model only (--no-lookup), default (lookup table, then
model), model only again. The model is loaded first and that is not timed. shelp runs in a daemon
of its own, so one you have running is not touched. Accuracy is not scored here (see eval_v2.py).

Output: eval/results/<run>/{summary.md, summary.json, rows-latency.jsonl}. Standard library only.
"""

import argparse
import json
import os
import platform
import shutil
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLIND = HERE / "blind" / "blind_test.jsonl"
PASSES = [("model-1", True), ("default", False), ("model-2", True)]
ROWS = "rows-latency.jsonl"


def percentile(values, q):
    """Linear interpolation between the two nearest values (numpy's default)."""
    values = sorted(values)
    pos = (len(values) - 1) * q
    low = int(pos)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (pos - low)


def stats(values):
    if not values:
        return None
    return {"requests": len(values), "median_ms": round(percentile(values, 0.5), 1),
            "p95_ms": round(percentile(values, 0.95), 1), "p99_ms": round(percentile(values, 0.99), 1),
            "max_ms": round(max(values), 1)}


def cpu_name():
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def measure(args):
    binary = shutil.which(args.binary) or args.binary
    if not Path(binary).exists():
        raise SystemExit(f"shelp binary not found: {args.binary}")
    requests = [json.loads(line) for line in Path(args.eval_file).read_text().splitlines() if line.strip()]
    requests = requests[: args.limit] if args.limit else requests
    runtime = tempfile.mkdtemp(prefix="shelp-latency-")
    os.chmod(runtime, 0o700)
    env = dict(os.environ, SHELP_RUNTIME_DIR=runtime)
    if args.model_dir:
        env["SHELP_MODEL_DIR"] = str(Path(args.model_dir).resolve())

    def ask(row, no_lookup):
        cmd = [binary, "--json", "--model", args.model, "--os", row["os"], "--shell", row["shell"]]
        cmd += ["--no-lookup"] if no_lookup else []
        start = time.perf_counter()
        p = subprocess.run([*cmd, "--", row["request"]], capture_output=True, text=True, env=env, timeout=120)
        ms = (time.perf_counter() - start) * 1000
        try:
            source = json.loads(p.stdout).get("source")
        except (ValueError, AttributeError):
            raise SystemExit(f"no JSON answer for {row['request']!r}: {p.stderr.strip()}")
        return {"ms": round(ms, 2), "source": source}

    rows = []
    try:
        version = subprocess.run([binary, "--version"], capture_output=True, text=True, env=env).stdout.strip()
        for row in requests[:5]:
            ask(row, True)
        for name, no_lookup in PASSES:
            rows += [{"pass": name, "id": r.get("id"), **ask(r, no_lookup)} for r in requests]
            print(f"{name}: {len(requests)} requests done", flush=True)
    finally:
        subprocess.run([binary, "stop"], capture_output=True, env=env)
        shutil.rmtree(runtime, ignore_errors=True)
    meta = {"eval": Path(args.eval_file).name, "version": version, "model": args.model, "cpu": cpu_name(),
            "threads": min(os.cpu_count() or 4, 4), "date": datetime.now().isoformat(timespec="seconds")}
    return meta, rows


def write_summary(out, meta, rows):
    default = [r for r in rows if r["pass"] == "default"]
    results = {
        "default": stats([r["ms"] for r in default]),
        "model_only": stats([r["ms"] for r in rows if r["pass"] != "default"]),
        "default_lookup_hits": stats([r["ms"] for r in default if r["source"] == "lookup"]),
        "default_model_answers": stats([r["ms"] for r in default if r["source"] == "model"]),
    }
    passes = {name: stats([r["ms"] for r in rows if r["pass"] == name]) for name, _ in PASSES}
    (out / "summary.json").write_text(json.dumps({"meta": meta, "results": results, "passes": passes}, indent=2) + "\n")
    labels = {"default": "Default: lookup table, then model", "model_only": "Model only (`--no-lookup`), both passes",
              "default_lookup_hits": "Default, answered by the lookup table",
              "default_model_answers": "Default, answered by the model"}
    table = ["| | Requests | Median | p95 | p99 | Max |", "|---|---|---|---|---|---|"]
    named = [(labels[k], v) for k, v in results.items()] + [(f"Pass `{k}`", v) for k, v in passes.items()]
    for label, s in named:
        if s:
            cells = " | ".join(f"{s[k]:,.0f} ms" for k in ("median_ms", "p95_ms", "p99_ms", "max_ms"))
            table.append(f"| {label} | {s['requests']:,} | {cells} |")
    text = [f"# Latency: {meta['version']}, {meta['model']}", "",
            f"Full command time, one request at a time, model already loaded. `{meta['eval']}`, {meta['cpu']}, "
            f"{meta['threads']} threads, {meta['date']}.", "", *table, ""]
    if meta.get("note"):
        text += [meta["note"], ""]
    (out / "summary.md").write_text("\n".join(text))
    print("\n".join(table))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--binary", default="shelp", help="shelp binary (default: the installed one)")
    ap.add_argument("--model", default="g270-v4", help="shelp model key")
    ap.add_argument("--model-dir", help="SHELP_MODEL_DIR")
    ap.add_argument("--eval-file", default=str(BLIND), help="JSON lines with os, shell and request")
    ap.add_argument("--limit", type=int, help="only the first N requests")
    ap.add_argument("--run-name", help="results folder name (default: latency-<time>)")
    ap.add_argument("--summarize", metavar="DIR", help="rebuild the summary of a saved run, without timing anything")
    args = ap.parse_args()
    if args.summarize:
        out = Path(args.summarize)
        meta = json.loads((out / "summary.json").read_text())["meta"]
        rows = [json.loads(line) for line in (out / ROWS).read_text().splitlines()]
    else:
        out = HERE / "results" / (args.run_name or datetime.now().strftime("latency-%Y%m%d-%H%M%S"))
        meta, rows = measure(args)
        out.mkdir(parents=True, exist_ok=True)
        (out / ROWS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    write_summary(out, meta, rows)


if __name__ == "__main__":
    main()
