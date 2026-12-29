#!/usr/bin/env python3
"""Turn the built dataset into final, training-ready files for SmolLM2-135M.

    python3 build.py      # seeds -> data/train.jsonl, data/eval.jsonl
    python3 prepare.py    # -> data/final/  (this script)

Stages (each row that fails is fixed if the fix is safe, otherwise dropped):

  1. parse       every line must be valid JSON
  2. fields      required fields present, known values, one line, length limits
  3. safety      label valid; blocked <=> empty command; commands that delete,
                 kill, use sudo, etc. can never be "safe" (raised to confirm);
                 identical commands get the same (strictest) label
  4. syntax      macOS rows: zsh -n, Debian rows: bash -n (parse only, nothing runs)
  5. duplicates  exact and near-duplicate requests (case, punctuation, spacing);
                 same request with different commands -> keep the majority answer
  6. leakage     eval rows equal to, or within 2 typos of, a train request are dropped
  7. split       eval -> valid (loss during training) + test (final scoring)
  8. balance     small categories are repeated up to a floor (never dropped)
  9. write       data/final/{train,valid,test}.jsonl in chat format + report

Optional: --tokenizer HuggingFaceTB/SmolLM2-135M-Instruct measures exact token
lengths with the real chat template (needs `transformers` installed).
"""

import argparse
import json
import random
import re
import shutil
import string
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

# prompt_format.py (the training prompt layout, shared with the app) lives in training/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "training"))
from prompt_format import SYSTEM_PROMPT, assistant_message, parse_assistant, user_message

HERE = Path(__file__).parent
DATA = HERE / "data"
SHELLS = {"macos": "zsh", "debian": "bash"}
SAFETY_ORDER = {"safe": 0, "confirm": 1, "blocked": 2}
# Categories split between valid and test on their own (see stage_split).
SPLIT_SEPARATELY = ("identity",)
REQUIRED = ("os", "shell", "request", "command", "explanation", "safety", "category", "task")
MAX_REQUEST, MAX_EXPLANATION, MAX_COMMAND = 120, 140, 300

# Commands containing any of these must be at least "confirm": they delete or
# overwrite data, stop processes, need admin rights, or change system state.
CONFIRM_MARKERS = [
    (r"(^|[\s;&|(])sudo\s", "uses sudo"),
    (r"(?<!git)(^|[\s;&|(])rm\s", "deletes files"),
    (r"git\s+rm\s+(?!--cached)", "deletes files"),
    (r"(^|[\s;&|(])(kill|pkill|killall)\s", "stops processes"),
    (r"xargs\s+kill", "stops processes"),
    (r"fuser\s+-k", "stops processes"),
    (r"\s-delete(\s|$)", "deletes files"),
    (r"docker\s+(stop|kill|rm|rmi|restart)\b", "stops or removes containers"),
    (r"docker\s+\w*\s*prune", "deletes docker data"),
    (r"compose\s+(stop|restart)\b", "stops services"),
    (r"compose\s+down\s+(-v|--volumes)", "deletes volumes"),
    (r"git\s+reset\s+--hard", "discards work"),
    (r"git\s+clean\s+-\w*f", "deletes files"),
    (r"git\s+push\s+.*(--force|-f\b|--delete)", "rewrites or deletes remote"),
    (r"git\s+branch\s+-[dD]\b", "deletes a branch"),
    (r"git\s+restore\s+(?!--staged)", "discards edits"),
    (r"(^|\s)sed\s+-i", "edits files in place"),
    (r"(shutdown|reboot)\b", "restarts or powers off"),
    (r"(^|\s)(mkfs\S*|dd)\s", "writes raw disks"),
    (r"diskutil\s+erase", "erases a disk"),
    (r"\s--write\b|\s--fix\b", "rewrites files"),
    (r"(^|\s)(apt|apt-get)\s+(remove|purge|autoremove)", "removes software"),
    (r"(brew|npm|pnpm|pip)\s.*\b(uninstall|remove)\b", "removes software"),
]


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------

def normalize_request(text):
    """Key for near-duplicates: case, punctuation at the ends and spacing ignored."""
    t = text.lower().strip().rstrip("?! ")
    return re.sub(r"\s+", " ", t)


def levenshtein_within(a, b, limit):
    """True if edit distance(a, b) <= limit. Early exit keeps it fast."""
    if abs(len(a) - len(b)) > limit:
        return False
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        best = cur[0]
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            best = min(best, cur[j])
        if best > limit:
            return False
        prev = cur
    return prev[-1] <= limit


def find_zsh(explicit):
    for cand in [explicit, shutil.which("zsh")]:
        if cand and Path(cand).exists():
            return cand
    return None


def syntax_errors(commands, shell_bin, flags):
    bad = {}
    for cmd in commands:
        res = subprocess.run([shell_bin, *flags, "-n", "-c", cmd], capture_output=True, text=True)
        if res.returncode != 0:
            bad[cmd] = res.stderr.strip().splitlines()[0] if res.stderr.strip() else "syntax error"
    return bad


class Log:
    """Collects what happened to rows, for the report."""

    def __init__(self):
        self.dropped = []  # (split, reason, row)
        self.fixed = Counter()
        self.fix_examples = defaultdict(list)

    def drop(self, split, reason, row):
        self.dropped.append((split, reason, row))

    def fix(self, reason, example):
        self.fixed[reason] += 1
        if len(self.fix_examples[reason]) < 5:
            self.fix_examples[reason].append(example)


# ----------------------------------------------------------------------------
# stages
# ----------------------------------------------------------------------------

def stage_parse(path, split, log):
    rows = []
    for n, line in enumerate(open(path), 1):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("not an object")
        except ValueError as e:
            log.drop(split, "invalid_json", {"line": n, "error": str(e)})
            continue
        row["_split"] = split
        rows.append(row)
    return rows


def stage_fields(rows, log):
    out = []
    for r in rows:
        split = r["_split"]
        if any(not isinstance(r.get(k), str) for k in REQUIRED):
            log.drop(split, "missing_or_wrong_type_field", r)
            continue
        for k in REQUIRED:
            v = r[k].strip()
            if k == "request":
                v = re.sub(r"\s+", " ", v)
            if v != r[k]:
                log.fix("trimmed_whitespace", r["request"])
                r[k] = v
        for k in ("os", "shell", "safety"):
            if r[k] != r[k].lower():
                log.fix(f"lowercased_{k}", r[k])
                r[k] = r[k].lower()
        if r["os"] not in SHELLS:
            log.drop(split, "unknown_os", r)
            continue
        if r["shell"] != SHELLS[r["os"]]:
            log.fix("shell_set_from_os", f"{r['os']}: {r['shell']} -> {SHELLS[r['os']]}")
            r["shell"] = SHELLS[r["os"]]
        if not r["request"] or not r["explanation"]:
            log.drop(split, "empty_request_or_explanation", r)
            continue
        if any("\n" in r[k] or "{{" in r[k] for k in ("request", "command", "explanation")):
            log.drop(split, "multiline_or_unfilled_slot", r)
            continue
        if len(r["request"]) > MAX_REQUEST or len(r["explanation"]) > MAX_EXPLANATION or len(r["command"]) > MAX_COMMAND:
            log.drop(split, "too_long", r)
            continue
        if split == "eval" and r.get("eval_type") not in ("paraphrase", "unseen_task"):
            log.drop(split, "eval_without_eval_type", r)
            continue
        parsed = parse_assistant(assistant_message(r["command"], r["safety"], r["explanation"]))
        if parsed != {"command": r["command"], "safety": r["safety"], "explanation": r["explanation"]}:
            log.drop(split, "answer_does_not_round_trip", r)
            continue
        out.append(r)
    return out


def stage_safety(rows, log):
    out = []
    for r in rows:
        if r["safety"] not in SAFETY_ORDER:
            log.drop(r["_split"], "unknown_safety_label", r)
            continue
        if (r["safety"] == "blocked") != (r["command"] == ""):
            log.drop(r["_split"], "blocked_vs_command_mismatch", r)
            continue
        if r["safety"] == "safe":
            for pattern, why in CONFIRM_MARKERS:
                if re.search(pattern, r["command"]):
                    log.fix("raised_safe_to_confirm", f"{r['command']}  ({why})")
                    r["safety"] = "confirm"
                    break
        out.append(r)
    # identical command -> identical label (the strictest seen)
    strictest = {}
    for r in out:
        cur = strictest.get(r["command"])
        if cur is None or SAFETY_ORDER[r["safety"]] > SAFETY_ORDER[cur]:
            strictest[r["command"]] = r["safety"]
    for r in out:
        if r["safety"] != strictest[r["command"]]:
            log.fix("harmonized_label_for_same_command", f"{r['command']}: {r['safety']} -> {strictest[r['command']]}")
            r["safety"] = strictest[r["command"]]
    return out


def stage_syntax(rows, log, zsh_bin):
    bash_cmds = {r["command"] for r in rows if r["os"] == "debian" and r["command"]}
    zsh_cmds = {r["command"] for r in rows if r["os"] == "macos" and r["command"]}
    bad = {"debian": syntax_errors(sorted(bash_cmds), "bash", [])}
    if zsh_bin:
        bad["macos"] = syntax_errors(sorted(zsh_cmds), zsh_bin, ["-f"])
    else:  # fall back to bash so macOS rows are still parse-checked
        bad["macos"] = syntax_errors(sorted(zsh_cmds), "bash", [])
    out = []
    for r in rows:
        err = bad[r["os"]].get(r["command"])
        if err:
            log.drop(r["_split"], f"syntax_error_{SHELLS[r['os']]}", {**r, "_error": err})
        else:
            out.append(r)
    return out, {"bash_checked": len(bash_cmds), "zsh_checked": len(zsh_cmds),
                 "zsh_binary": zsh_bin or "not found (bash used for macOS rows)"}


def _case_explains(grp):
    """True if, keeping letter case, every spelling maps to exactly one command."""
    by_cased = defaultdict(set)
    for r in grp:
        key = re.sub(r"\s+", " ", r["request"].strip().rstrip("?! "))
        by_cased[key].add(r["command"])
    return all(len(c) == 1 for c in by_cased.values())


def stage_duplicates(rows, log):
    out = []
    for split in ("train", "eval"):
        groups = defaultdict(list)
        for r in rows:
            if r["_split"] == split:
                groups[(r["os"], normalize_request(r["request"]))].append(r)
        for key, grp in groups.items():
            commands = Counter(r["command"] for r in grp)
            if len(commands) > 1 and _case_explains(grp):
                # e.g. "find ERROR" vs "find error": letter case is part of the
                # request, so these are different requests, not a conflict.
                out.extend(grp)
                continue
            if len(commands) > 1:
                (top, n1), (_, n2) = commands.most_common(2)
                if n1 == n2:  # no clear answer -> the request is ambiguous
                    for r in grp:
                        log.drop(split, "conflict_ambiguous_request", r)
                    continue
                for r in grp:
                    if r["command"] != top:
                        log.drop(split, "conflict_minority_answer", r)
                grp = [r for r in grp if r["command"] == top]
            # keep the first exact spelling; drop near-identical copies, but keep
            # one deliberate noisy variant (typo/caps/?) per clean request
            seen = set()
            for r in grp:
                spelling = r["request"]
                if spelling in seen:
                    log.drop(split, "exact_duplicate", r)
                    continue
                if seen and len(seen) >= 2:
                    log.drop(split, "near_duplicate", r)
                    continue
                seen.add(spelling)
                out.append(r)
    return out


def stage_leakage(rows, log):
    train = [r for r in rows if r["_split"] == "train"]
    evals = [r for r in rows if r["_split"] == "eval"]
    by_len = defaultdict(list)
    exact = set()
    for r in train:
        key = normalize_request(r["request"])
        exact.add((r["os"], key))
        by_len[(r["os"], len(key))].append(key)
    kept = []
    for r in evals:
        key = normalize_request(r["request"])
        if (r["os"], key) in exact:
            log.drop("eval", "leak_same_as_train", r)
            continue
        # Fuzzy match only longer requests: in short ones one or two letters
        # change the meaning ("mkdir x" vs "rmdir x", "internal ip" vs "external ip").
        limit = 2 if len(key) >= 25 else 1 if len(key) >= 12 else 0
        near = None
        for L in (range(len(key) - limit, len(key) + limit + 1) if limit else ()):
            for cand in by_len.get((r["os"], L), ()):
                if levenshtein_within(key, cand, limit):
                    near = cand
                    break
            if near:
                break
        if near:
            log.drop("eval", "leak_near_train", {**r, "_near": near})
            continue
        kept.append(r)
    return train, kept


def stage_split(evals, valid_share, seed):
    """paraphrase rows are split by task between valid and test, so a task's
    held-out phrasing is never in both. unseen_task rows all go to test."""
    valid_tasks = set()
    # Command tasks are split as they always were, so the test set used by
    # earlier baselines stays the same. Categories added later get their own
    # shuffle, which leaves the earlier assignment untouched.
    for group in (None, *SPLIT_SEPARATELY):
        tasks = sorted({r["task"] for r in evals if r["eval_type"] == "paraphrase"
                        and (r["category"] == group if group else r["category"] not in SPLIT_SEPARATELY)})
        random.Random(f"{seed}:split" if group is None else f"{seed}:split:{group}").shuffle(tasks)
        valid_tasks |= set(tasks[: round(len(tasks) * valid_share)])
    valid = [r for r in evals if r["eval_type"] == "paraphrase" and r["task"] in valid_tasks]
    test = [r for r in evals if r not in valid]
    return valid, test


def stage_balance(train, floor, max_repeat, seed):
    """Repeat rows of small categories so each reaches `floor` rows, at most
    `max_repeat` times its original size. Large categories are left alone."""
    by_cat = defaultdict(list)
    for r in train:
        by_cat[r["category"]].append(r)
    plan = {}
    out = list(train)
    for cat, rows in sorted(by_cat.items()):
        target = min(floor, len(rows) * max_repeat)
        extra = max(0, target - len(rows))
        rng = random.Random(f"{seed}:balance:{cat}")
        pool = rows[:]
        added = []
        while len(added) < extra:
            rng.shuffle(pool)
            added.extend(pool[: extra - len(added)])
        out.extend(added)
        plan[cat] = {"before": len(rows), "after": len(rows) + len(added)}
    random.Random(f"{seed}:final-shuffle").shuffle(out)
    return out, plan


# ----------------------------------------------------------------------------
# output
# ----------------------------------------------------------------------------

def to_chat(r):
    """Conversational prompt/completion: what TRL's SFTTrainer reads directly.
    The model is only trained on the completion (the answer), not the prompt."""
    return {
        "prompt": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message(r["os"], r["shell"], r["request"])},
        ],
        "completion": [
            {"role": "assistant", "content": assistant_message(r["command"], r["safety"], r["explanation"])},
        ],
    }


def clean(r):
    return {k: v for k, v in r.items() if not k.startswith("_")}


def write_jsonl(path, rows):
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def measure_tokens(tokenizer_name, splits):
    try:
        from transformers import AutoTokenizer
    except ImportError:
        return {"skipped": "transformers not installed"}
    tok = AutoTokenizer.from_pretrained(tokenizer_name)
    if not tok.chat_template:
        return {"error": f"{tokenizer_name} has no chat template"}
    stats = {"tokenizer": tokenizer_name}
    for name, rows in splits.items():
        lengths = []
        for r in rows:
            c = to_chat(r)
            text = tok.apply_chat_template(c["prompt"] + c["completion"], tokenize=False)
            lengths.append(len(tok(text, add_special_tokens=False)["input_ids"]))
        lengths.sort()
        stats[name] = {"rows": len(rows), "total_tokens": sum(lengths), "mean": round(sum(lengths) / len(lengths), 1),
                       "p95": lengths[int(len(lengths) * 0.95)], "max": lengths[-1]}
    sample = to_chat(splits["train"][0])
    stats["rendered_example"] = tok.apply_chat_template(sample["prompt"] + sample["completion"], tokenize=False)
    return stats


def write_manifest(out, args):
    """Small, committed fingerprint of the generated files. data/ itself is not
    in git (it is rebuilt from seeds); this file pins exactly which version a
    model was trained on. check_ready.py verifies it."""
    import hashlib
    files = {}
    for name in ("train", "valid", "test"):
        path = out / f"{name}.jsonl"
        raw = path.read_bytes()
        files[f"data/final/{name}.jsonl"] = {"rows": raw.count(b"\n"), "bytes": len(raw),
                                             "sha256": hashlib.sha256(raw).hexdigest()}
    manifest = {"rebuild": "python3 build.py && python3 prepare.py",
                "options": {"seed": args.seed, "floor": args.floor, "max_repeat": args.max_repeat,
                            "valid_share": args.valid_share},
                "files": files}
    (HERE / "DATASET_MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--floor", type=int, default=400, help="min rows per category after balancing")
    ap.add_argument("--max-repeat", type=int, default=3, help="max size multiplier for a small category")
    ap.add_argument("--valid-share", type=float, default=0.5, help="share of paraphrase tasks used for valid")
    ap.add_argument("--zsh", default=None, help="path to a zsh binary (default: zsh on PATH)")
    ap.add_argument("--tokenizer", default=None, help="e.g. HuggingFaceTB/SmolLM2-135M-Instruct")
    ap.add_argument("--seed", default="shelp-v1")
    ap.add_argument("--data", default=str(DATA), help="folder with train.jsonl/eval.jsonl (output goes to <data>/final)")
    args = ap.parse_args()
    data = Path(args.data)

    log = Log()
    rows = stage_parse(data / "train.jsonl", "train", log) + stage_parse(data / "eval.jsonl", "eval", log)
    counts = {"input": len(rows)}
    rows = stage_fields(rows, log)
    rows = stage_safety(rows, log)
    rows, syntax_info = stage_syntax(rows, log, find_zsh(args.zsh))
    rows = stage_duplicates(rows, log)
    train, evals = stage_leakage(rows, log)
    valid, test = stage_split(evals, args.valid_share, args.seed)
    counts.update({"clean_train": len(train), "valid": len(valid), "test": len(test)})
    train_bal, balance_plan = stage_balance(train, args.floor, args.max_repeat, args.seed)
    counts["final_train"] = len(train_bal)

    out = data / "final"
    (out / "rows").mkdir(parents=True, exist_ok=True)
    for name, split_rows in (("train", train_bal), ("valid", valid), ("test", test)):
        write_jsonl(out / f"{name}.jsonl", [to_chat(r) for r in split_rows])
        write_jsonl(out / "rows" / f"{name}.jsonl", [clean(r) for r in split_rows])
    write_jsonl(out / "dropped.jsonl", [{"split": s, "reason": why, "row": clean(r) | {k: v for k, v in r.items() if k in ("_error", "_near")}}
                                        for s, why, r in log.dropped])

    report = {
        "counts": counts,
        "dropped_by_reason": Counter(f"{s}:{why}" for s, why, _ in log.dropped),
        "fixed": log.fixed,
        "fix_examples": log.fix_examples,
        "syntax": syntax_info,
        "balance": balance_plan,
        "final_by_safety": {name: Counter(r["safety"] for r in rs) for name, rs in
                            (("train", train_bal), ("valid", valid), ("test", test))},
        "final_by_os": {name: Counter(r["os"] for r in rs) for name, rs in
                        (("train", train_bal), ("valid", valid), ("test", test))},
        "test_by_eval_type": Counter(r["eval_type"] for r in test),
    }
    if data.resolve() == DATA.resolve():
        write_manifest(out, args)
    if args.tokenizer:
        report["tokens"] = measure_tokens(args.tokenizer, {"train": train_bal, "valid": valid, "test": test})
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")

    print(json.dumps({k: report[k] for k in ("counts", "dropped_by_reason", "fixed", "syntax", "final_by_safety")}, indent=2))
    if "tokens" in report:
        print(json.dumps({k: v for k, v in report["tokens"].items() if k != "rendered_example"}, indent=2))
    print(f"\nWrote {out}/train.jsonl, valid.jsonl, test.jsonl (+ rows/, dropped.jsonl, report.json)")


if __name__ == "__main__":
    main()
