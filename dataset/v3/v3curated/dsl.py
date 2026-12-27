"""DSL for v3 tasks: one task, one command per system.

X(id, family, wordings, {system: command}, explain, ...)
  systems   debian arch fedora opensuse alpine macos linux; groups: gnu = debian arch fedora opensuse,
            rpm = fedora opensuse, all5 = gnu + alpine, all = all5 + macos. A single system beats a group.
  explain   one template, or {system/group: template}
  ok        {system/group: [commands]} also correct (used for scoring only, never trained)
  note      {system/group: [(command, "when to use it")]} trained as an "alt:" line
  pools     {slot: [values]} or {slot: {system: [values]}}; a dict value sets linked slots at once
  unknown   text for the "linux" fallback system when the answer depends on the package manager etc.
"""
GROUPS = {"gnu": ("debian", "arch", "fedora", "opensuse"), "rpm": ("fedora", "opensuse"),
          "all5": ("debian", "arch", "fedora", "opensuse", "alpine"),
          "all": ("debian", "arch", "fedora", "opensuse", "alpine", "macos")}
SYSTEMS = ("debian", "arch", "fedora", "opensuse", "alpine", "macos")


def spread(d):
    """{"gnu": a, "arch": b} -> per system, the most specific key wins."""
    if not isinstance(d, dict):
        return {o: d for o in SYSTEMS + ("linux",)}
    out = {}
    for g in ("all", "all5", "gnu", "rpm"):
        if g in d:
            for o in GROUPS[g]:
                out[o] = d[g]
    out.update({k: v for k, v in d.items() if k not in GROUPS})
    return out


def make_X(area):
    tasks = []

    def X(id, family, wordings, cmds, explain, *, ok=None, note=None, pools=None, common=False, safety="safe",
          unknown=None, words=None, weight=1.0):
        cmds = {o: c for o, c in spread(cmds).items() if c}
        tasks.append({"id": f"{area}.{id}", "family": f"{area}.{family}", "wordings": list(wordings), "cmds": cmds,
                      "explain": spread(explain), "ok": spread(ok or {}), "note": spread(note or {}),
                      "pools": pools or {}, "common": common, "safety": safety, "unknown": unknown,
                      "words": spread(words or {}), "weight": weight, "source": "curated:v3"})
    X.tasks = tasks
    return X
