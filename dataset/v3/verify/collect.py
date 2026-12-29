"""Pick the commands to run for real: one filled example per different command, for each test environment.

    python3 verify/collect.py OUT_DIR
Environments: gnu (Ubuntu image with pacman, zypper and dnf tools), alpine, fedora. macOS commands go to mac.json (static checks only).
"""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from v3lib import policy
from v3lib.fill import samples
from v3lib.tasks import all_tasks

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
env = {"gnu": {}, "alpine": {}, "fedora": {}, "mac": {}}
for t in all_tasks():
    for o, tpl in t["cmds"].items():
        e = "mac" if o == "macos" else o if o == "alpine" else "fedora" if o == "fedora" and re.search(r"\b(dnf|rpm)\b", tpl) else "gnu"
        extra = [("cmd", tpl)] + [("note", c) for c, _ in t["note"].get(o) or []] + [("ok", c) for c in t["ok"].get(o) or []]
        for kind, c in extra:
            if c in env[e]:
                env[e][c]["used"].append([t["id"], o, kind]); continue
            tt = {**t, "cmds": {o: c}}
            v, cmd, _ = samples(tt, o, 1, "verify")[0]
            env[e][c] = {"tpl": c, "cmd": cmd, "vals": v, "label": policy.label(cmd, t["safety"]), "shell": {"alpine": "ash", "macos": "zsh"}.get(o, "bash"), "used": [[t["id"], o, kind]]}
for e, d in env.items():
    (out / f"{e}.json").write_text(json.dumps(list(d.values()), ensure_ascii=False, indent=0))
    print(e, len(d), "confirm", sum(x["label"] == "confirm" for x in d.values()))
