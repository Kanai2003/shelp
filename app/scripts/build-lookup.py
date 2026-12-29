#!/usr/bin/env python3
"""Build app/data/lookup.json, the verified lookup table shelp matches before the model runs.

Build time only (never on users' machines). Standard library only.

Input: catalog JSONL files (dataset/v2/CONTRACT.md), one line per (task, os):
  {"task_id", "family", "os", "shell", "command", "alternatives", "safety", "explanation",
   "wordings": [...], "params": {...}?, "source", "verified", "common"}
Only entries with common=true, a non-empty `verified`, a non-empty command and safety
safe|confirm go into the table (CONTRACT: "Built ONLY from catalog entries with common=true
AND verified != ''").

Slots. Two catalog styles are understood:
  A. placeholders in the wordings, command and explanation: "kill the process on port {port}"
     (or v1-style "{{port}}"); `params` may give example values per slot:
     {"port": ["3000", "8080"]} or {"port": {"kind": "num", "values": [...]}}.
  B. concrete wordings with `params` naming the values used: {"port": "3000"} and
     "kill the process on port 3000" / "fuser -k 3000/tcp" -> templated by value.
Slot kinds (for the Rust matcher): num (digits), arg (has . / ~ @ :, e.g. files, hosts, urls;
"arg:py" / "arg:tar.gz,tgz" when every example is a file of one or two types), word (a single
plain word, e.g. a package), any (plain word or path, e.g. a folder). Slots whose values contain spaces are unsupported: wordings
using them are dropped. A wording is kept only if it uses every slot the command needs.

Output (compact JSON, embedded into the binary with include_str!):
  {"version": 1, "source": "...", "os": {"debian": [{"id", "command", "safety", "explanation",
   "slots": {"port": "num"}?, "phrasings": [...]}], "macos": [...]}}

Holdout (for measuring coverage / false matches, see lookup.rs `lookup_holdout`):
  --holdout K          keep K wordings per entry (entries with >= K+3 wordings) out of the table
  --holdout-file PATH  write JSONL rows {kind, os, request, task_id, command}:
                       kind "holdout" = held-out wordings of table entries (slots filled),
                       kind "table"   = wordings that are in the table (slots filled),
                       kind "other"   = wordings of catalog entries NOT in the table (non-common or
                                        unverified); a lookup hit is only right if its command is
                                        the entry's command or one of its alternatives.

Usage:
  app/scripts/build-lookup.py                       # dataset/v2/catalog, else app/data/seed_catalog.jsonl
  app/scripts/build-lookup.py --catalog DIR_OR_FILE --out app/data/lookup.json
  app/scripts/build-lookup.py --holdout 2 --holdout-file app/data/lookup_holdout.jsonl --out /tmp/l.json
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
REPO = APP.parent
DEFAULT_CATALOG = REPO / "dataset/v2/catalog"
DEFAULT_SEED = APP / "data/seed_catalog.jsonl"
DEFAULT_OUT = APP / "data/lookup.json"

OSES = ("debian", "macos", "arch", "fedora", "opensuse", "alpine", "linux")
PLACEHOLDER = re.compile(r"\{\{?([A-Za-z_][A-Za-z0-9_]*)\}?\}")
SAFE_VALUE = re.compile(r"^[A-Za-z0-9._/~+@:,=%-]+$")
ARGISH = re.compile(r"[./~@:]")

# Fallback kinds by slot name when no example values are given.
NAME_KINDS = {
    **{k: "num" for k in "port days n pid ts mins minutes hours seconds count lines num number".split()},
    **{k: "arg" for k in "file tf newfile log csv json zip tgz txz gz py img script srcfile url api domain host "
                         "server repo email path deb".split()},
    **{k: None for k in "msg gitname line expr cmdw app pair".split()},
}


DOUBLE_EXTS = ("tar.gz", "tar.xz", "tar.bz2", "tar.zst")
TLDS = {"com", "org", "net", "io", "dev", "local", "edu", "gov", "co", "uk", "de", "app", "ai", "me", "info"}


def file_ext(v):
    """Same rule as file_ext() in src/lookup.rs."""
    base = v.rsplit("/", 1)[-1].lower()
    for d in DOUBLE_EXTS:
        if len(base) > len(d) + 1 and base.endswith("." + d):
            return d
    stem, dot, ext = base.rpartition(".")
    if dot and stem and ext and ext.isalnum():
        return ext
    return None


def with_exts(kind, values):
    """Arg slots whose examples are all files of one or two types only accept those types:
    "arg:py", "arg:tar.gz,tgz" (so `run deploy.sh` does not reach `python3 {py}` and
    `extract x.zip` / `extract x.tar.gz` reach different commands). Host names and urls are left open."""
    if kind != "arg" or not values or any("://" in v or "@" in v for v in values):
        return kind
    exts = [file_ext(v) for v in values]
    if not all(exts) or any(e in TLDS or e.isdigit() for e in exts):
        return kind
    found = set(exts)
    for a, b in (("tar.gz", "tgz"), ("tar.xz", "txz"), ("tar.bz2", "tbz2"), ("jpg", "jpeg"), ("yaml", "yml")):
        if a in found or b in found:
            found |= {a, b}
    if len(set(exts)) > 2:
        return kind
    return "arg:" + ",".join(sorted(found))


def infer_kind(name, values):
    vals = [str(v) for v in values if v is not None and str(v) != ""]
    if vals:
        if any(" " in v for v in vals):
            return None
        if all(v.isdigit() for v in vals):
            return "num"
        if all(ARGISH.search(v) for v in vals):
            return "arg"
        if any(ARGISH.search(v) for v in vals):
            return "any"  # folder names: plain words or paths
        return "word"
    return NAME_KINDS.get(name, "word")


def param_values(spec):
    """(kind or None, [example values]) from one params value."""
    if isinstance(spec, dict):
        vals = spec.get("values") or spec.get("examples") or ([spec["value"]] if "value" in spec else [])
        return spec.get("kind"), [str(v) for v in vals]
    if isinstance(spec, list):
        return None, [str(v) for v in spec if isinstance(v, (str, int, float))]
    if isinstance(spec, (str, int, float)) and not isinstance(spec, bool):
        return None, [str(spec)]
    return None, []


def light_key(s):
    return " ".join(re.sub(r"[^\w{}./~@:+-]+", " ", s.lower()).split())


AFFIX = r"[A-Za-z0-9._/~:@+=-]*"


def slot_is_whole_token(wording, name):
    """The slot is one token, optionally with a literal prefix/suffix (`{log}.gz`, `v{ver}`)."""
    return re.search(r"(?:^|\s)[\"'(]?" + AFFIX + r"\{" + re.escape(name) + r"\}" + AFFIX + r"[\"')?!,]*(?:\s|$)",
                     wording) is not None and not re.search(r"\}[^\s{]*\{", wording)


def value_re(v):
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(v) + r"(?![A-Za-z0-9])")


def load_rows(path):
    files = sorted(path.glob("*.jsonl")) if path.is_dir() else [path]
    rows = []
    for f in files:
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                sys.exit(f"{f}:{n}: {e}")
    return rows, files


def templatize(row):
    """-> (command, explanation, {slot: kind}, [wordings], {slot: [examples]}) with {name} placeholders,
    or None if the entry cannot be used."""
    command = row.get("command", "")
    explanation = row.get("explanation", "")
    wordings = [w.strip() for w in row.get("wordings", []) if isinstance(w, str) and w.strip()]
    params = row.get("params") or {}
    if not isinstance(params, dict):
        params = {}
    tpl = params.get("template")
    if isinstance(tpl, dict) and tpl.get("command") and tpl.get("wordings"):
        # dataset/v2 style: {"defaults": {slot: value}, "pools": {slot: [values]},
        #                    "template": {"command", "explanation", "wordings", "alternatives"}}
        command = tpl["command"]
        explanation = tpl.get("explanation", explanation)
        wordings = [w.strip() for w in tpl["wordings"] if isinstance(w, str) and w.strip()]
        defaults, pools = params.get("defaults") or {}, params.get("pools") or {}
        params = {}
        for name in set(defaults) | set(pools):
            d = defaults.get(name)
            vals = ([str(d)] if d is not None else []) + [str(v) for v in pools.get(name, []) if isinstance(v, (str, int))]
            if d is not None and " " in str(d):
                params[name] = {"kind": "unsupported", "values": vals}
            else:
                params[name] = [v for v in dict.fromkeys(vals) if " " not in v]

    names = set()
    for w in wordings:
        names.update(PLACEHOLDER.findall(w))
    examples, kinds = {}, {}
    if names:  # style A
        norm = lambda s: PLACEHOLDER.sub(lambda m: "{" + m.group(1) + "}" if m.group(1) in names else m.group(0), s)
        command, explanation = norm(command), norm(explanation)
        wordings = [norm(w) for w in wordings]
        for name in names:
            kind, vals = param_values(params.get(name))
            kinds[name] = with_exts(kind or infer_kind(name, vals), vals)
            examples[name] = [v for v in vals if SAFE_VALUE.match(v)]
    else:  # style B: concrete values named in params
        for name, spec in params.items():
            kind, vals = param_values(spec)
            if len(vals) != 1 or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                continue
            v = vals[0]
            if not SAFE_VALUE.match(v) or len(v) < 2 and not v.isdigit():
                continue
            rx = value_re(v)
            if not rx.search(command) or command.count(v) != len(rx.findall(command)):
                continue
            if not any(rx.search(w) for w in wordings):
                continue
            ph = "{" + name + "}"
            command = rx.sub(ph, command)
            explanation = rx.sub(ph, explanation)
            wordings = [rx.sub(ph, w) for w in wordings]
            kinds[name] = with_exts(kind or infer_kind(name, [v]), [v])
            examples[name] = [v]
            names.add(name)

    unsupported = {n for n, k in kinds.items() if k is None or k.split(":")[0] not in ("num", "arg", "word", "any")}
    # a slot used inside a token (`{log}.gz`) takes the value without the affix: infer its kind from the value
    for n in names - unsupported:
        if any(re.search(r"\S\{" + n + r"\}|\{" + n + r"\}[^\s\"')?!,]", w) for w in wordings):
            if kinds[n] == "word" and examples.get(n) and all(ARGISH.search(v) for v in examples[n]):
                kinds[n] = "arg"
    needed = {n for n in names if "{" + n + "}" in command}
    kept = []
    for w in wordings:
        used = set(PLACEHOLDER.findall(w)) & names
        if used & unsupported:
            continue
        if not needed <= used:
            continue  # the command needs a value this wording does not give
        if any(not slot_is_whole_token(w, n) for n in used):
            continue
        kept.append(w)
    if needed & unsupported:
        return None
    kinds = {n: k for n, k in kinds.items() if n not in unsupported and any("{" + n + "}" in w for w in kept)}
    return command, explanation, kinds, kept, examples


def fill(text, examples, i):
    def sub(m):
        vals = examples.get(m.group(1))
        return vals[i % len(vals)] if vals else m.group(0)
    return PLACEHOLDER.sub(sub, text)


def concrete(wording, command, examples, i):
    w, c = fill(wording, examples, i), fill(command, examples, i)
    if PLACEHOLDER.search(w):
        return None
    return w, c


def rank(task, os_, w):
    return hashlib.sha1(f"{task}|{os_}|{w}".encode()).hexdigest()


GNU = ("debian", "arch", "fedora", "opensuse", "linux")


def layers(new, old):
    """The catalog in tables that share what is the same: "shared" (every system), "gnu" (every Linux but Alpine), and
    one per system for the rest ("debian+" and "macos+" beside the old ones). lookup.rs `find` knows the order."""
    def same(e):
        return json.dumps([e["id"], e["command"], e["safety"], e["explanation"], e.get("slots")], ensure_ascii=False)

    out = {"debian": old["debian"], "macos": old["macos"], "shared": [], "gnu": []}
    left = {o: {same(e): e for e in new[o]} for o in OSES}
    for name, group in (("shared", OSES), ("gnu", GNU)):
        for k in [k for k in left[group[0]] if all(k in left[o] for o in group)]:
            parts = [left[o].pop(k) for o in group]
            out[name].append({**parts[0], "phrasings": list(dict.fromkeys(w for e in parts for w in e["phrasings"]))})
    out.update({o + "+" if o in ("debian", "macos") else o: list(left[o].values()) for o in OSES})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--catalog", type=Path, help=f"catalog dir or .jsonl (default {DEFAULT_CATALOG}, else the seed)")
    ap.add_argument("--seed", type=Path, default=DEFAULT_SEED, help="fallback catalog when --catalog is absent/empty")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--holdout", type=int, default=0, metavar="K")
    ap.add_argument("--holdout-file", type=Path)
    ap.add_argument("--max-other", type=int, default=3, help="wordings per non-table entry in the holdout file")
    ap.add_argument("--allow-unverified", action="store_true",
                    help="EXPERIMENTS ONLY: also take common entries with an empty `verified` (CONTRACT forbids shipping that)")
    ap.add_argument("--keep", type=Path, metavar="LOOKUP", help="keep the debian and macos entries of this table as they are, and put the catalog in tables of their own (layers)")
    ap.add_argument("--allow-empty", action="store_true", help="write the table even if no entry qualifies")
    args = ap.parse_args()

    src = args.catalog or DEFAULT_CATALOG
    rows, files = load_rows(src) if src.exists() else ([], [])
    if rows and not args.catalog and not args.allow_unverified and not any(
            r.get("common") and str(r.get("verified", "")).strip() for r in rows):
        print(f"note: {src} has no common+verified entries yet; using the seed {args.seed}", file=sys.stderr)
        rows = []
    if not rows:
        if args.catalog:
            sys.exit(f"no catalog rows in {args.catalog}")
        print(f"note: {DEFAULT_CATALOG} not found or empty; using the seed {args.seed}", file=sys.stderr)
        rows, files = load_rows(args.seed)
        src = args.seed

    table = {o: {} for o in OSES}
    tldr = set()
    holdout_rows, skipped = [], {"not common/verified": 0, "no command/blocked": 0, "unusable slots": 0, "no wordings": 0}
    for row in rows:
        os_ = row.get("os")
        if os_ not in OSES:
            continue
        task = row.get("task_id", "")
        in_table = bool(row.get("common")) and (args.allow_unverified or bool(str(row.get("verified", "")).strip()))
        ok_cmd = bool(row.get("command", "").strip()) and row.get("safety") in ("safe", "confirm")
        t = templatize(row) if ok_cmd else None
        if not in_table or t is None or not t[3]:
            if not in_table:
                skipped["not common/verified"] += 1
            elif not ok_cmd:
                skipped["no command/blocked"] += 1
            elif t is None:
                skipped["unusable slots"] += 1
            else:
                skipped["no wordings"] += 1
            if args.holdout_file and ok_cmd:
                # Negative probes: wordings of tasks the table does not cover.
                cmd, _, _, ws, ex = t if t else (row["command"], "", {}, row.get("wordings", []), {})
                alts = [row["command"]] + list(row.get("alternatives") or [])
                for i, w in enumerate(sorted(ws, key=lambda w: rank(task, os_, w))[: args.max_other]):
                    cw = concrete(w, cmd, ex, i)
                    if cw:
                        holdout_rows.append({"kind": "other", "os": os_, "request": cw[0], "task_id": task,
                                             "command": cw[1], "alternatives": [fill(a, ex, i) for a in alts]})
            continue
        command, explanation, kinds, wordings, examples = t
        # dedupe by light normalisation, keep first spelling
        seen, uniq = set(), []
        for w in wordings:
            k = light_key(w)
            if k not in seen:
                seen.add(k)
                uniq.append(w)
        held = []
        if args.holdout and len(uniq) >= args.holdout + 3:
            order = sorted(uniq, key=lambda w: rank(task, os_, w))
            held = order[: args.holdout]
            uniq = [w for w in uniq if w not in held]
        if str(row.get("source", "")).startswith("tldr"):
            tldr.add(task)
        e = table[os_].setdefault(task, {"id": task, "command": command, "safety": row["safety"],
                                         "explanation": explanation, "slots": {}, "phrasings": []})
        if e["command"] != command:
            print(f"warning: {task}/{os_} appears twice with different commands; keeping the first", file=sys.stderr)
            continue
        e["slots"].update(kinds)
        e["phrasings"].extend(w for w in uniq if w not in e["phrasings"])
        if args.holdout_file:
            for i, w in enumerate(held):
                cw = concrete(w, command, examples, i)
                if cw:
                    holdout_rows.append({"kind": "holdout", "os": os_, "request": cw[0], "task_id": task, "command": cw[1]})
            for i, w in enumerate(uniq):
                cw = concrete(w, command, examples, i + 1)
                if cw:
                    holdout_rows.append({"kind": "table", "os": os_, "request": cw[0], "task_id": task, "command": cw[1]})

    if not any(table[o] for o in OSES) and not args.allow_empty:
        sys.exit(f"no catalog entry qualifies for the table (common=true and verified set); {args.out} left unchanged")
    if args.allow_unverified:
        print("WARNING: --allow-unverified: this table includes unverified entries; do not ship it", file=sys.stderr)
    out = {"version": 1, "source": ",".join(str(f.relative_to(REPO)) if f.is_relative_to(REPO) else str(f) for f in files),
           "os": {}}
    for os_ in OSES:
        entries = []
        for task in sorted(table[os_]):
            e = table[os_][task]
            if not e["slots"]:
                del e["slots"]
            entries.append(e)
        out["os"][os_] = entries
    if args.keep:
        old = json.loads(args.keep.read_text(encoding="utf-8"))
        out["source"] = f"{old['source']},{','.join(f.name for f in files)}"
        out["os"] = layers(out["os"], old["os"])
    out["os"] = {o: v for o, v in out["os"].items() if v}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    args.out.write_text(text + "\n", encoding="utf-8")

    n_ph = sum(len(e["phrasings"]) for v in out["os"].values() for e in v)
    n_tpl = sum(1 for v in out["os"].values() for e in v if e.get("slots"))
    print(f"{args.out}: {len(text)} bytes; " + ", ".join(f"{o} {len(v)} entries" for o, v in out["os"].items())
          + f"; {n_ph} phrasings; {n_tpl} entries with slots; from {src}", file=sys.stderr)
    print("skipped catalog lines: " + ", ".join(f"{k} {v}" for k, v in skipped.items()), file=sys.stderr)
    if tldr:
        print(f"NOTE: {len(tldr)} table tasks come from tldr-pages (CC BY 4.0): the app's THIRD_PARTY notes "
              "must attribute tldr-pages (see dataset/v2/ATTRIBUTION.md)", file=sys.stderr)
    if args.holdout_file:
        args.holdout_file.parent.mkdir(parents=True, exist_ok=True)
        with args.holdout_file.open("w", encoding="utf-8") as f:
            for r in holdout_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        kinds = {}
        for r in holdout_rows:
            kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
        print(f"{args.holdout_file}: {len(holdout_rows)} rows {kinds}", file=sys.stderr)


if __name__ == "__main__":
    main()
