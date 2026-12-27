#!/usr/bin/env python3
"""Stage 1: build the task catalog -> dataset/v2/catalog/{debian,macos}.jsonl

    python3 dataset/v2/build.py

Sources (in priority order when two tasks collide):
  1. curated v2 tasks   dataset/v2/curated/{files,text,system,net,dev}.py
  2. v1 seed tasks      dataset/v1/seeds/*.py (read-only), merged into 1. when the command is the same
  3. identity/refusals  dataset/v2/curated/nonshell.py (+ v1 identity)
  4. tldr-pages         dataset/v2/.cache/tldr-dl (python3 dataset/v2/fetch_tldr.py), CC BY 4.0

Then: safety via lib/policy.py, wording expansion (lib/wording.py), cross-task
wording conflicts removed, lengths checked, Docker/zsh verification results
(dataset/v2/verify/*.json, written by verify.py) applied. Debian tasks that
failed verification are dropped. Also writes data/build/candidates.jsonl (every
task before verification; verify.py reads it) and data/build/build_report.json.
"""

import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import policy, wording
from lib.paths import BUILD, CATALOG, VERIFY_DIR
from lib.taskdef import SHELLS, SLOT_RE, TaskDef, default_values, fill, slots_in
from lib.values import longest_fill, pool

MAX_REQUEST, MAX_EXPLANATION, MAX_COMMAND = 120, 140, 300
MIN_WORDINGS, MAX_WORDINGS = 10, 18
# curated macOS commands I can't vouch for without a Mac: kept, but verified "" (not "manual")
UNSURE_MAC = re.compile(r"powermetrics|sysadminctl|dseditgroup|socketfilterfw|(^|\s)wget\s|spd-say|iwgetid|"
                        r"networksetup -getairportnetwork|log show --last boot")
PRIORITY = {"curated": 0, "curated:v1": 1, "nonshell": 2, "tldr": 3}


def source_rank(t):
    if t.category != "shell":
        return PRIORITY["nonshell"]
    if t.source.startswith("tldr"):
        return PRIORITY["tldr"]
    return PRIORITY.get(t.source, 0)


def collect():
    from curated import curated_tasks, nonshell_tasks, v1_tasks
    from lib.tldr import STATS as TLDR_STATS, tldr_tasks
    cur = curated_tasks()
    v1 = v1_tasks()
    ns = nonshell_tasks()
    tl = tldr_tasks()
    stats = {"curated": len(cur), "v1": len(v1), "nonshell": len(ns), "tldr": len(tl), "tldr_stats": {k: v for k, v in TLDR_STATS.items() if not k.startswith("unknown_ph")}}
    return cur, v1, ns, tl, stats


def template_key(cmd):
    return re.sub(r"\{\{\w+\}\}", "{}", re.sub(r"\s+", " ", cmd.strip()))


def merge_duplicates(cur, v1, ns, tl, report):
    """Same OS + same command template: keep the higher-priority task, merge compatible wordings."""
    out, by_key = [], {}
    merged = Counter()
    for group, name in ((cur, "curated"), (v1, "v1"), (ns, "nonshell"), (tl, "tldr")):
        for t in group:
            if t.category != "shell":
                out.append(t)
                continue
            key = (t.os, template_key(t.command))
            if key in by_key:
                keep = by_key[key]
                # wordings can move over only if they use slots the kept task knows
                for w in t.wordings + t.extra_wordings:
                    if all(pool(s, keep.pools) for s in slots_in(w)) and keep.slots() <= slots_in(w):
                        keep.wordings.append(w)
                keep.alternatives = list(dict.fromkeys(keep.alternatives + [a for a in t.alternatives
                                                                            if slots_in(a) <= keep.slots()]))
                if t.common:
                    keep.common = True
                merged[f"{name}_into_higher"] += 1
                continue
            by_key[key] = t
            out.append(t)
    report["merged_duplicates"] = dict(merged)
    return out


def finalize_safety(t):
    vals = default_values(t)
    sample = fill(t.command, vals) if t.command else ""
    if t.category != "shell":
        return "blocked"
    if policy.block_reason(sample):
        return None
    label = policy.classify(sample, t.safety)
    # a template is labelled by its strictest fill
    for v in [vals] + [default_values_alt(t, i) for i in range(3)]:
        label = max(label, policy.classify(fill(t.command, v), t.safety), key=lambda x: ("safe", "confirm", "blocked").index(x))
    return label


def default_values_alt(t, i):
    from lib.taskdef import sample_values
    names = t.slots() | set().union(*[slots_in(w) for w in t.wordings + t.extra_wordings])
    return sample_values(t, names, random.Random(f"alt:{t.task_id}:{t.os}:{i}"))


def expand_wordings(t):
    if t.category != "shell":
        base = list(t.extra_wordings)
    else:
        base = wording.expand(t.wordings, t.os, f"{t.task_id}:{t.os}", target=MAX_WORDINGS, tool=t.tool,
                              force_kind="imperative" if t.source.startswith("tldr") else None)
        base += [w for w in t.extra_wordings]
    need = t.slots()
    out, seen = [], set()
    for w in base:
        w = re.sub(r"\s+", " ", w).strip()
        if not w:
            continue
        ws = slots_in(w)
        if not need <= ws:                         # the request must mention every value the answer uses
            continue
        if any(not pool(s, t.pools) for s in ws):
            continue
        longest = len(SLOT_RE.sub("", w)) + sum(longest_fill(pool(s, t.pools)) for s in SLOT_RE.findall(w))
        if longest > MAX_REQUEST:
            continue
        k = wording.normalize(w)
        if k in seen:
            continue
        seen.add(k)
        out.append(w)
    return out


def conflict_filter(tasks, report):
    """A wording (slots ignored) may map to one command only, across all tasks of an OS."""
    by_key = defaultdict(list)
    for t in tasks:
        for w in t.final_wordings:
            by_key[(t.os, re.sub(r"\{\{\w+\}\}", "{}", wording.normalize(w)))].append(t)
    removed = Counter()
    drop = defaultdict(set)
    for (os_name, k), ts in by_key.items():
        cmds = {template_key(t.command) for t in ts}
        tids = {t.task_id for t in ts}
        if len(cmds) <= 1 and len(tids) <= 1:
            continue
        best = min(source_rank(t) for t in ts)
        winners = [t for t in ts if source_rank(t) == best]
        keep_id = winners[0].task_id if len({t.task_id for t in winners}) == 1 and best < PRIORITY["tldr"] else None
        for t in ts:
            if t.task_id != keep_id:
                drop[(t.task_id, t.os)].add(k)
                removed["tldr" if source_rank(t) == 3 else "other"] += 1
    for t in tasks:
        ks = drop.get((t.task_id, t.os))
        if ks:
            t.final_wordings = [w for w in t.final_wordings
                                if re.sub(r"\{\{\w+\}\}", "{}", wording.normalize(w)) not in ks]
    report["wording_conflicts_removed"] = dict(removed)


def load_verification():
    res = {}
    for os_name in ("debian", "macos"):
        p = VERIFY_DIR / f"{os_name}.json"
        res[os_name] = json.loads(p.read_text())["results"] if p.exists() else {}
    return res


def concrete(t):
    vals = default_values(t)
    return vals, fill(t.command, vals)


def build(write=True, quiet=False):
    t0 = time.time()
    report = {}
    cur, v1, ns, tl, stats = collect()
    report["collected"] = stats
    tasks = merge_duplicates(cur, v1, ns, tl, report)

    kept, dropped = [], Counter()
    for t in tasks:
        s = finalize_safety(t)
        if s is None:
            dropped["hard_block"] += 1
            continue
        t.safety = s
        t.final_wordings = expand_wordings(t)
        kept.append(t)
    conflict_filter(kept, report)

    final = []
    for t in kept:
        vals, cmd = concrete(t)
        expl_long = len(SLOT_RE.sub("", t.explanation)) + sum(longest_fill(pool(s, t.pools)) for s in SLOT_RE.findall(t.explanation))
        from lib.taskdef import VARIANT_LEN
        if expl_long + (VARIANT_LEN if "{variant}" in t.explanation else 0) > MAX_EXPLANATION:
            dropped["explanation_too_long"] += 1
            continue
        if len(cmd) > MAX_COMMAND:
            dropped["command_too_long"] += 1
            continue
        if len(t.final_wordings) < MIN_WORDINGS:
            dropped[f"under_{MIN_WORDINGS}_wordings:{'tldr' if source_rank(t) == 3 else 'curated'}"] += 1
            continue
        t.final_wordings = t.final_wordings[:MAX_WORDINGS if t.category == "shell" else 24]
        final.append(t)

    # candidates for verification (before applying results)
    BUILD.mkdir(parents=True, exist_ok=True)
    with open(BUILD / "candidates.jsonl", "w") as f:
        for t in final:
            vals, cmd = concrete(t)
            f.write(json.dumps({"task_id": t.task_id, "os": t.os, "command": cmd, "safety": t.safety,
                                "category": t.category, "source": t.source}, ensure_ascii=False) + "\n")

    ver = load_verification()
    lines = defaultdict(list)
    vstats = Counter()
    for t in sorted(final, key=lambda t: (t.os, t.task_id)):
        vals, cmd = concrete(t)
        verified = ""
        if t.category != "shell":
            verified = "manual"
        elif t.os == "debian":
            r = ver["debian"].get(cmd)
            if r is None:
                vstats["debian_unverified"] += 1
            elif r["ok"]:
                verified = "docker-ubuntu22.04"
                vstats["debian_pass"] += 1
            elif r.get("unverifiable"):
                vstats["debian_kept_unverified_dev_tool"] += 1
            else:
                vstats["debian_fail_dropped"] += 1
                continue
        else:
            r = ver["macos"].get(cmd)
            syntax_ok = r is None or r.get("syntax_ok", True)
            if not syntax_ok:
                vstats["macos_syntax_fail_dropped"] += 1
                continue
            verified = t.verified_hint if r is not None else ""
            if verified == "manual" and UNSURE_MAC.search(cmd):
                verified = ""
            vstats[f"macos_{verified or 'unverified'}"] += 1
        concrete_wordings = [fill(w, vals) for w in t.final_wordings]
        entry = {
            "task_id": t.task_id, "family": t.family, "os": t.os, "shell": SHELLS[t.os],
            "command": cmd,
            "alternatives": [fill(a, vals) for a in t.alternatives if slots_in(a) <= set(vals)],
            "safety": t.safety,
            "explanation": fill(t.explanation, vals),
            "wordings": concrete_wordings,
            "category": t.category,
            "source": t.source, "verified": verified, "common": bool(t.common and t.category == "shell"),
        }
        if slots_in(t.command) or slots_in(t.explanation) or any(slots_in(w) for w in t.final_wordings):
            used = set().union(*[slots_in(w) for w in t.final_wordings]) | t.slots()
            entry["params"] = {
                "defaults": {k: v for k, v in vals.items() if k in used},
                "template": {"command": t.command, "alternatives": t.alternatives, "explanation": t.explanation,
                             "wordings": t.final_wordings},
                "pools": {s: pool(s, t.pools) for s in sorted(used) if pool(s, t.pools)},
            }
        if t.meta.get("tldr_desc"):
            entry["tldr"] = {"description": t.meta["tldr_desc"], "command": t.meta["tldr_command"]}
        lines[t.os].append(entry)

    report["dropped"] = dict(dropped)
    report["verification"] = dict(vstats)
    report["catalog"] = {os_name: {"tasks": len(v), "families": len({e["family"] for e in v}),
                                   "common": sum(e["common"] for e in v),
                                   "by_category": dict(Counter(e["category"] for e in v)),
                                   "by_source": dict(Counter(e["source"].split(":")[0] + (":v1" if e["source"] == "curated:v1" else "")
                                                             for e in v)),
                                   "by_safety": dict(Counter(e["safety"] for e in v)),
                                   "by_verified": dict(Counter(e["verified"] or "none" for e in v)),
                                   "wordings_min": min(len(e["wordings"]) for e in v),
                                   "wordings_mean": round(sum(len(e["wordings"]) for e in v) / len(v), 1)}
                         for os_name, v in lines.items()}
    report["seconds"] = round(time.time() - t0, 1)
    if write:
        CATALOG.mkdir(parents=True, exist_ok=True)
        for os_name, entries in lines.items():
            with open(CATALOG / f"{os_name}.jsonl", "w") as f:
                for e in entries:
                    f.write(json.dumps(e, ensure_ascii=False) + "\n")
        (BUILD / "build_report.json").write_text(json.dumps(report, indent=2) + "\n")
    if not quiet:
        print(json.dumps({k: report[k] for k in ("collected", "merged_duplicates", "wording_conflicts_removed",
                                                  "dropped", "verification", "catalog", "seconds")
                          if k in report}, indent=1, default=str))
    return report


if __name__ == "__main__":
    build()
