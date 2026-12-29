#!/usr/bin/env python3
"""Tasks -> train / valid / test rows in data/shelp-dataset-v3/ (python3 rows.py [--train 300000] [--seed shelp-v3])

What each file is for:
  train.jsonl            shuffled; any first part of it is a fair sample
  train_small.jsonl      the first 60,000 rows of it
  valid.jsonl            for early stopping: held-out wordings and held-out tasks
  test_paraphrase.jsonl  trained tasks, asked in natural wordings that were never trained
  test.jsonl             tasks and combinations of conditions that were never trained
  test_tldr.jsonl        tldr-pages examples that were never trained
  test_systems.jsonl     the same held-out request asked on every system, for tasks where the right command differs
  test_regression.jsonl  hand-written probes with a list of accepted answers (see v3curated/probes.py)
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
from v3lib import policy, text
from v3lib.fill import fill, slots, values
from v3lib.tasks import all_tasks
from v3curated import combos, talk
from v3curated.probes import PROBES
from lib.cmdparse import signature

HERE = Path(__file__).resolve().parent
SYSTEMS = ("debian", "arch", "fedora", "opensuse", "alpine", "macos", "linux")
SHELL = {"debian": "bash", "arch": "bash", "fedora": "bash", "opensuse": "bash", "alpine": "ash", "macos": "zsh", "linux": "bash"}
SHELL_BOUND = re.compile(r"bash|zsh|\.profile|\bhistory\b|!!|\bsource\b|\bfc\b|setopt|shopt|\bset -|\bexport\b|\bfunction\b|\*\*/")
SHARE = {"debian": 1.0, "arch": 0.9, "fedora": 0.9, "opensuse": 0.45, "alpine": 0.5, "macos": 1.25, "linux": 0.12}
MAX_REQUEST = 130


def answer(cmd, safety, explain, notes=()):
    out = [f"command: {cmd or 'none'}", f"safety: {safety}", f"explain: {explain}"]
    return "\n".join(out + [f"alt: {c}  # {when}" for c, when in list(notes)[:3]])


def user(os_name, shell, request):
    if os_name == "bare":
        return request
    return f"request: {request}" if os_name == "none" else f"os: {os_name}\nshell: {shell}\nrequest: {request}"


def pick_shell(o, cmd, rng):
    if SHELL_BOUND.search(cmd) and o != "linux":
        if o in ("debian", "arch", "fedora", "opensuse") and "bashrc" in cmd and rng.random() < 0.3:
            return "zsh"
        return SHELL[o]
    r = rng.random()
    if o == "macos":
        return "bash" if r < 0.10 else "zsh"
    if o == "alpine":
        return "bash" if r < 0.15 else "ash"
    return "zsh" if r < 0.20 else "bash"


class Builder:
    def __init__(self, seed):
        self.seed = seed
        self.by_key = {}            # (os, request) -> (priority, command)
        self.rows = defaultdict(list)

    def add(self, split, o, shell, request, cmd, safety, explain, *, kind, task, prio, notes=(), ok=(), family="", fam_os=None):
        self.rows[split].append({"messages": [{"role": "user", "content": user(o, shell, request)}, {"role": "assistant", "content": answer(cmd, safety, explain, notes)}],
                                 "kind": kind, "os": o, "task": task, "_req": request, "_cmd": cmd or "none", "_prio": prio, "_ok": [c for c in ok if c != cmd], "_family": family, "_sys": fam_os or o})


def wordings_for(t, o):
    """(base wordings, natural wordings) of a task on one system."""
    skip = re.compile(t.get("skip", {}).get(o, "(?!)"))
    base = [w for w in list(t["words"].get(o) or t["wordings"]) + (t.get("extra") or {}).get(o, []) if not skip.search(w)]
    nat = [w for w in t.get("human") or [] if not skip.search(w)]
    return base, nat


def assign_splits(tasks, seed):
    """Whole groups of related tasks (same tool, subcommand and options) go to one split. Common tasks and package,
    service and firewall commands are always trained; their tests are held-out wordings."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    owner = {}
    for t in tasks:
        f = find(t["family"])
        for o in t["cmds"]:
            for c in [t["cmds"][o]] + list(t["ok"].get(o) or []):
                s = signature(c)
                if not s or not any(fl or " " in h for h, fl in s):
                    continue
                k = ("mac" if o == "macos" else "linux", s)
                if k in owner:
                    parent[find(t["family"])] = find(owner[k])
                else:
                    owner[k] = t["family"]
    groups = defaultdict(list)
    for t in tasks:
        groups[find(t["family"])].append(t)
    keep = {g for g, ts in groups.items() if any(t["common"] or t["family"].split(".")[0] in ("pm", "svc", "fw") or t["weight"] > 1.6 for t in ts) or len(ts) > 25}
    out = {}
    for name, sel in (("curated", lambda t: not t["source"].startswith("tldr")), ("tldr", lambda t: t["source"].startswith("tldr"))):
        gs = sorted(g for g in groups if g not in keep and sel(groups[g][0]))
        random.Random(f"{seed}:split:{name}").shuffle(gs)
        total = sum(1 for t in tasks if sel(t))
        got = Counter()
        for g in gs:
            for split, share in (("test", 0.08), ("valid", 0.03)):
                if got[split] < share * total:
                    out[g] = split
                    got[split] += len(groups[g])
                    break
    return {t["id"]: out.get(find(t["family"]), "train") for t in tasks}


def budget(t):
    if t["source"].startswith("tldr"):
        return 14 if t.get("human") else 9
    return (95 if t["common"] else 62) * t["weight"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", default="shelp-v3")
    ap.add_argument("--train", type=int, default=300000)
    ap.add_argument("--small", type=int, default=60000)
    a = ap.parse_args()
    t0 = time.time()
    tasks = all_tasks()
    split = assign_splits(tasks, a.seed)
    B = Builder(a.seed)
    held = {}

    def realize(t, o, w, rng):
        cmd, ex = t["cmds"][o], t["explain"][o]
        notes, ok = t["note"].get(o) or [], t["ok"].get(o) or []
        v = values(t, o, slots(w, cmd, ex), rng)
        for x in slots(*ok, *[c for c, _ in notes]):
            if x not in v:
                v.update({k: y for k, y in values(t, o, [x], rng).items() if k not in v})
        return v, fill(cmd, v), fill(ex, v), [(fill(c, v), fill(n, v)) for c, n in notes], [fill(c, v) for c in ok]

    def one(split_name, t, o, w, rng, kind, plain, prio, say=None):
        v, cmd, ex, notes, ok = realize(t, o, w, rng)
        req = fill(w, v)
        if split_name == "train" and not plain:
            if rng.random() < 0.05:
                req = text.name_system(req, o, rng, cmd) if o in text.NAMES else req
            if rng.random() < 0.12:
                req = text.noise(req, [v[s] for s in slots(w)], rng)
        shell = pick_shell(o, cmd, rng)
        if shell == "zsh" and o != "macos" and "bashrc" in cmd:
            cmd, ex = cmd.replace(".bashrc", ".zshrc"), ex.replace(".bashrc", ".zshrc")
            req = req.replace("bashrc", "zshrc")
        if len(req) > MAX_REQUEST:
            return False
        label = policy.label(cmd, t["safety"])
        B.add(split_name, o, shell, req, cmd, label, ex, kind=kind, task=t["id"], prio=prio, notes=notes, ok=ok + [c for c, _ in notes], family=t["family"])
        return True

    # ---- single tasks
    order = {t["id"]: i for i, t in enumerate(tasks)}
    plan = []
    for t in tasks:
        is_tldr = t["source"].startswith("tldr")
        kind = "tldr" if is_tldr else "task"
        prio = 3 if is_tldr else 1
        rng = random.Random(f"{a.seed}:{t['id']}")
        systems = [o for o in SYSTEMS if t["cmds"].get(o)]
        nat = list(t.get("human") or [])
        different = len({t["cmds"][o] for o in systems})
        if split[t["id"]] != "train":
            s = split[t["id"]]
            name = {"valid": "valid", "test": "test_tldr" if is_tldr else "test"}[s]
            base, _ = wordings_for(t, systems[0])
            ws = (nat or base)[:]
            rng.shuffle(ws)
            n = {"valid": 2, "test": 3 if is_tldr else 4}[s]
            for i, w in enumerate(ws[:n]):
                one(name, t, systems[(i + order[t["id"]]) % len(systems)] if different < 2 else rng.choice(systems), w, rng, kind, True, prio)
            continue
        # natural wordings kept out of training, for the reworded test
        n_hold = 2 if len(nat) >= 9 else 1 if len(nat) >= 6 else 1 if is_tldr and len(nat) == 3 and rng.random() < 0.25 else 0
        hold = rng.sample(nat, n_hold)
        held[t["id"]] = hold
        for i, w in enumerate(hold):
            if i == 0 and different >= 3 and not is_tldr:
                for o in systems:
                    if o != "linux" and not re.search(t.get("skip", {}).get(o, "(?!)"), w):
                        r2 = random.Random(f"{a.seed}:sys:{t['id']}")          # the same values on every system where they exist
                        one("test_systems", t, o, w, r2, kind, True, prio)
                continue
            sel = [o for o in systems if not re.search(t.get("skip", {}).get(o, "(?!)"), w)] or systems
            for o in rng.sample(sel, min(len(sel), 2 if i == 0 else 1)):
                one("valid" if rng.random() < 0.15 else "test_paraphrase", t, o, w, rng, kind, True, prio)
        # rows per system: a shared command needs its rows once, a different one needs them per system
        groups = defaultdict(list)
        for o in systems:
            groups[t["cmds"][o]].append(o)
        for os_ in groups.values():
            size = sum(SHARE[o] for o in os_)
            total = budget(t) * (0.55 + 0.45 * size) * (1.25 if different >= 3 else 1.0)
            for o in os_:
                plan.append((t, o, total * SHARE[o] / size, kind, prio))
    seen = defaultdict(set)

    def task_rows(scale):
        for t, o, n, kind, prio in plan:
            rng = random.Random(f"{a.seed}:{t['id']}:{o}")
            base, nat = wordings_for(t, o)
            nat = [w for w in nat if w not in held[t["id"]]]
            if not base and not nat:
                continue
            f = scale if kind == "task" else scale
            want = max(1, int(n * f + rng.random()))
            got = tries = 0
            while got < want and tries < want * 4:
                tries += 1
                src = nat if nat and (not base or rng.random() < (0.62 if kind == "task" else 0.7)) else base
                w = text.shape(rng.choice(src), rng, plain=0.30 if src is nat else 0.15)
                before = len(B.rows["train"])
                if one("train", t, o, w, rng, kind, False, prio):
                    r = B.rows["train"][-1]
                    k = text.norm(r["_req"])
                    if k in seen[o]:
                        del B.rows["train"][before:]
                        continue
                    seen[o].add(k)
                    got += 1
    # ---- combined requests
    def combo_rows(n_train):
        gsum = sum(w for _, w in combos.GRAMMARS.values())
        for name, (g, w) in combos.GRAMMARS.items():
            rng = random.Random(f"{a.seed}:combo:{name}")
            structures, want = {}, int(n_train * w / gsum)
            got, tries, tested = 0, 0, Counter()
            while got < want and tries < want * 6:
                tries += 1
                s, req, cmds, explain, safety, _ = g(rng)
                if len(req) > MAX_REQUEST:
                    continue
                if s not in structures:
                    h = random.Random(f"{a.seed}:structure:{name}:{s}").random()
                    structures[s] = "test" if h < 0.10 else "valid" if h < 0.14 else "train"
                sp = structures[s]
                os_ = [o for o in SYSTEMS if cmds.get(o)]
                o = rng.choices(os_, [SHARE[x] for x in os_])[0]
                ex = explain[o] if isinstance(explain, dict) else explain
                cap = {"test": 6, "valid": 2, "train": 10 ** 9}[sp]
                if tested[s] >= cap:
                    continue
                if sp == "train":
                    if rng.random() < 0.18:
                        req = text.shape(req, rng, plain=0.2)
                    if rng.random() < 0.10:
                        req = text.noise(req, re.findall(r"\S*[\W\d_]\S*", req), rng)
                    k = text.norm(req)
                    if k in seen[o]:
                        continue
                    seen[o].add(k)
                    got += 1
                tested[s] += 1
                B.add(sp, o, pick_shell(o, cmds[o], rng), req, cmds[o], policy.label(cmds[o], safety), ex, kind="combo", task=f"combo.{name}.{s}", prio=2, family=f"combo.{name}.{s}")

    # ---- another system's command, unknown distributions, no command
    by_id = {t["id"]: t for t in tasks}

    def other_rows(scale):
        rng = random.Random(f"{a.seed}:cross")
        for tid, per in talk.CROSS.items():
            t = by_id[tid]
            for o in SYSTEMS:
                if not t["cmds"].get(o) or o == "linux":
                    continue
                for src, says in per.items():
                    n = int((26 if tid in ("pm.install", "pm.remove", "pm.upgrade_all") else 13) * scale * (0.5 if o in ("alpine", "opensuse") else 1))
                    if "{{" not in says[0]:
                        n = min(n, 9)
                    for i in range(n):
                        w = rng.choice(says)
                        for _ in range(20):
                            v, cmd, ex, notes, ok = realize(t, o, w, rng)
                            if " " not in v.get("name", ""):
                                break
                        req = rng.choice(talk.CROSS_SAY if src != o else ["{x}"]).format(x=fill(w, v))
                        k = text.norm(req)
                        if k in seen[o]:
                            continue
                        seen[o].add(k)
                        B.add("test_systems" if rng.random() < 0.03 else "train", o, pick_shell(o, cmd, rng), req, cmd, policy.label(cmd, t["safety"]), ex, kind="other_system", task=tid, prio=0, notes=notes, ok=ok, family=t["family"])
        for t in tasks:                                     # os: linux = a distribution shelp does not know
            if not t["unknown"] and t["family"].split(".")[0] not in ("pm", "svc", "fw") or t["cmds"].get("linux") or not t["cmds"].get("debian") or "snap" in t["cmds"]["debian"]:
                continue
            area = t["family"].split(".")[0]
            why = t["unknown"] or {"pm": "This depends on your distribution's package manager, and I don't know which one it uses.", "svc": "This depends on how your distribution runs services, and I don't know which way it uses.",
                                   "fw": "This depends on your distribution's firewall tool, and I don't know which one it uses."}[area]
            base, nat = wordings_for(t, "debian")
            nat = [w for w in nat if w not in held.get(t["id"], [])]
            for i in range(int((60 if t["unknown"] else 20) * scale)):
                w = text.shape(rng.choice(nat if nat and rng.random() < 0.6 else base), rng, plain=0.4)
                v = values(t, "debian", slots(w, why), rng)
                req = fill(w, v)
                k = text.norm(req)
                if k in seen["linux"] or len(req) > MAX_REQUEST:
                    continue
                seen["linux"].add(k)
                B.add("test" if rng.random() < 0.03 else "train", "linux", rng.choice(["bash", "bash", "zsh"]), req, "", "none", fill(why, v), kind="unknown_system", task=t["id"], prio=0, family="unknown." + t["family"])
        for tid, cat, ws, ans in talk.talk_tasks():
            r2 = random.Random(f"{a.seed}:{tid}")
            ws = ws[:]
            hold = r2.sample(ws, max(1, len(ws) // 8))
            for i, w in enumerate(hold):
                o = r2.choice(SYSTEMS[:6] + ("bare",))
                B.add("valid" if i % 4 == 3 else "test_paraphrase", o, SHELL.get(o, ""), w, "", "none", ans, kind=cat, task=tid, prio=0, family=tid)
            hk = {text.norm(w) for w in hold}
            for i in range(int(330 * scale) if "." not in tid.split(".", 1)[1] else int(60 * scale)):
                w = r2.choice(ws)
                if text.norm(w) in hk:
                    continue
                if r2.random() < 0.35:
                    w = r2.choice(["{x}?", "hey, {x}", "ok, {x}", "{x} please", "so, {x}", "shelp, {x}", "just {x}", "{x} now", "umm {x}", "please {x}"]).format(x=w.rstrip("?"))
                if r2.random() < 0.15:
                    w = text.noise(w, [], r2)
                o = r2.choices(SYSTEMS[:6] + ("bare", "none"), [1, .8, .8, .4, .4, 1.2, 1.2, .2])[0]
                k = text.norm(w)
                if k in seen[o] or k in hk:
                    continue
                seen[o].add(k)
                B.add("train", o, pick_shell(o, "", r2) if o in SHELL else "", w, "", "none", ans, kind=cat, task=tid, prio=0, family=tid)
        for i in range(int(2600 * scale)):
            t_ = rng.choice(talk.FAKE)
            s = rng.choice(talk.FAKE_SAY)
            req = text.shape(s.format(t=t_), rng, plain=0.5)
            o = rng.choice(SYSTEMS[:6])
            k = text.norm(req)
            if k in seen[o]:
                continue
            seen[o].add(k)
            sp = "test" if t_ in talk.FAKE[:3] else "train"
            if sp == "test" and rng.random() > 0.12:
                continue
            B.add(sp, o, pick_shell(o, "", rng), req, "", "none", talk.FAKE_ANSWER.format(t=t_), kind="unknown_tool", task="refusal.unknown_tool", prio=0, family="refusal.unknown_tool" + (".test" if sp == "test" else ""))

    def no_header_rows(n):
        """The model used directly, without the app: only the request, so the answer has to hold everywhere or name the system."""
        rng = random.Random(f"{a.seed}:noheader")
        train = [p for p in plan if p[1] in ("debian", "macos", "arch", "fedora") and p[3] == "task"]
        got = 0
        w8 = [budget(p[0]) for p in train]
        while got < n:
            t, o, _, kind, prio = rng.choices(train, w8)[0]
            everywhere = len({t["cmds"].get(x) for x in SYSTEMS}) == 1
            base, nat = wordings_for(t, o)
            nat = [w for w in nat if w not in held[t["id"]]]
            w = text.shape(rng.choice(nat if nat and rng.random() < 0.6 else base or nat), rng, plain=0.3)
            v, cmd, ex, notes, ok = realize(t, o, w, rng)
            req = fill(w, v)
            if not everywhere:
                named = text.name_system(req, o, rng, cmd)
                if named == req:
                    continue
                req = named
            form = "bare" if rng.random() < 0.6 else "none"
            k = text.norm(req)
            if k in seen[form] or len(req) > MAX_REQUEST:
                continue
            seen[form].add(k)
            got += 1
            sp = "test_paraphrase" if rng.random() < 0.012 else "train"
            B.add(sp, form, "", req, cmd, policy.label(cmd, t["safety"]), ex, kind=kind, task=t["id"], prio=prio, notes=notes, ok=ok, family=t["family"], fam_os=o)

    s = a.train / 300000
    combo_rows(int(62000 * s))
    other_rows(s)
    no_header_rows(int(12000 * s))
    rest = a.train - len(B.rows["train"])
    planned = sum(p[2] for p in plan)
    task_rows(rest * 1.06 / planned)

    # ---- probes with several accepted answers
    for os_name, req, accept in PROBES:
        for o in ([os_name] if isinstance(os_name, str) else os_name):
            acc = accept.get(o) if isinstance(accept, dict) else accept
            if acc is None:
                continue
            u = user(o, SHELL.get(o, ""), req)
            B.rows["test_regression"].append({"messages": [{"role": "user", "content": u}], "kind": "probe", "os": o, "task": "probe", "accept": acc or [], "expect_none": not acc, "_req": req})

    # ---- one request, one answer; nothing from a test is trained
    evals = [n for n in B.rows if n != "train"]
    tested = defaultdict(set)
    for n in evals:
        for r in B.rows[n]:
            tested["any"].add(text.loose(r["_req"]) or text.norm(r["_req"]))
    best = {}
    for n in ("train", *[e for e in evals if e != "test_regression"]):
        for r in B.rows[n]:
            k = (r["os"], text.norm(r["_req"]))
            if k not in best or r["_prio"] < best[k][0]:
                best[k] = (r["_prio"], r["_cmd"])
    clash = Counter()
    ambiguous = {(r["os"], text.norm(r["_req"])) for n in B.rows if n != "test_regression" for r in B.rows[n] if r["_prio"] == best[(r["os"], text.norm(r["_req"]))][0] and r["_cmd"] != best[(r["os"], text.norm(r["_req"]))][1]}
    out = {}
    for n, rows in B.rows.items():
        keep, used = [], set()
        for r in rows:
            k = (r["os"], text.norm(r["_req"]))
            if n != "test_regression":
                if k in ambiguous or best[k][1] != r["_cmd"]:
                    clash[n] += 1
                    continue
                if k in used:
                    continue
                used.add(k)
            if n == "train" and (text.loose(r["_req"]) or text.norm(r["_req"])) in tested["any"]:
                clash["train: also in a test"] += 1
                continue
            keep.append(r)
        out[n] = keep
    rng = random.Random(f"{a.seed}:shuffle")
    for n in out:
        if n != "test_regression":
            rng.shuffle(out[n])
    out["train"] = out["train"][:a.train]
    D = HERE / "data" / "shelp-dataset-v3"
    D.mkdir(parents=True, exist_ok=True)
    for n, rows in out.items():
        with open(D / f"{n}.jsonl", "w") as f:
            for r in rows:
                x = {k: v for k, v in r.items() if not k.startswith("_")}
                if n.startswith("test") and r.get("_ok"):
                    x["also_ok"] = r["_ok"]
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
    with open(D / "train_small.jsonl", "w") as f:
        for r in out["train"][:a.small]:
            f.write(json.dumps({k: v for k, v in r.items() if not k.startswith("_")}, ensure_ascii=False) + "\n")
    stats = {"rows": {n: len(r) for n, r in sorted(out.items())}, "train_small": min(a.small, len(out["train"])), "seed": a.seed,
             "train_by_os": dict(Counter(r["os"] for r in out["train"]).most_common()), "train_by_kind": dict(Counter(r["kind"] for r in out["train"]).most_common()),
             "train_by_safety": dict(Counter(re.search(r"^safety: (\w+)", r["messages"][1]["content"], re.M).group(1) for r in out["train"]).most_common()),
             "by_os": {n: dict(Counter(r["os"] for r in out[n]).most_common()) for n in out if n != "train"},
             "tasks": {"all": len(tasks), "trained": sum(v == "train" for v in split.values()), "held out for test": sum(v == "test" for v in split.values()), "held out for valid": sum(v == "valid" for v in split.values())},
             "different_commands_in_train": len({r["_cmd"] for r in out["train"]}), "dropped_because_two_answers": dict(clash)}
    (D / "stats.json").write_text(json.dumps(stats, indent=1) + "\n")
    print(json.dumps(stats, indent=1)); print(round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
