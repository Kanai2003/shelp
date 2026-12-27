"""Fill the slots of a task with values."""
import random
import re

from . import v2  # noqa: F401
from lib.taskdef import SLOT_RE
from lib.values import POOLS, pool as v2pool


def pool(t, slot, os_name):
    def pick(p):
        if isinstance(p, dict):
            return p.get(os_name) or p.get("debian") or next(iter(p.values()), [])
        return p or []
    if slot in t["pools"]:
        return pick(t["pools"][slot])
    for p in t["pools"].values():
        p = pick(p)
        if p and isinstance(p[0], dict) and slot in p[0]:
            return p
    return v2pool(slot) or []


def slots(*texts):
    return list(dict.fromkeys(SLOT_RE.findall(" ".join(x for x in texts if x))))


def values(t, os_name, names, rng, weights=None):
    out = {}
    for s in names:
        if s in out:
            continue
        p = pool(t, s, os_name)
        if not p:
            raise KeyError(f"{t['id']} {os_name}: no values for {s}")
        v = rng.choice(p)
        for _ in range(8):
            if isinstance(v, dict) and s in v or not isinstance(v, dict) and v not in out.values():
                break
            v = rng.choice(p)
        if isinstance(v, dict):
            for k, x in v.items():
                out.setdefault(k, x)
        else:
            out[s] = v
    return out


def fill(text, vals):
    return SLOT_RE.sub(lambda m: str(vals[m.group(1)]), text)


def samples(t, os_name, n, seed="s"):
    """n x (values, command, explanation) for one system."""
    rng = random.Random(f"{seed}:{t['id']}:{os_name}")
    cmd, ex = t["cmds"][os_name], t["explain"][os_name]
    names = slots(cmd, ex)
    out = []
    for _ in range(n if names else 1):
        v = values(t, os_name, names, rng)
        out.append((v, fill(cmd, v), fill(ex, v)))
    return out
