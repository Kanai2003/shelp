#!/usr/bin/env python3
"""Write the hand-written tasks of dataset/v3 as catalog rows for build-lookup.py.

    app/scripts/v3-catalog.py /tmp/v3.jsonl --all && cp /tmp/renamed.txt app/data/
    app/scripts/build-lookup.py --catalog /tmp/v3.jsonl --keep app/data/lookup.json --out app/data/lookup.json

One row per (task, system), in the layout of dataset/v2/CONTRACT.md. Only tasks marked `common`, or with --all every
hand-written task. Beside it goes renamed.txt: names whose package or service is called something else on a system. The commands were run or checked on the systems by dataset/v3/verify, and tasks that failed there are
left out. With --tests, wordings that are in the test files of the bundle stay out, so that those files still measure
something. Build time only. Standard library only.
"""

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "dataset/v3"))
SKIP = {"pm.aur_install", "mac.img_convert"}    # "install x" is pacman; the new name of the picture is not in the request
ODD = {"show next build cache is broken"}
SHELL = {"macos": "zsh", "alpine": "ash"}


# Not in dataset/v3, where small models gave `docker stop $(docker ps -q)` for it.
EXTRA = [dict(
    id="docker.prune_containers", family="docker", source="curated:v3", common=True, safety="confirm", pools={}, words={}, ok={},
    cmds={o: "docker container prune" for o in ("debian", "arch", "fedora", "opensuse", "alpine", "linux", "macos")},
    explain={o: "Deletes every stopped container, after a question." for o in ("debian", "arch", "fedora", "opensuse", "alpine", "linux", "macos")},
    wordings=["delete all stopped containers", "remove all stopped containers", "remove stopped containers", "delete stopped docker containers",
              "clean up stopped containers", "prune containers", "docker container prune", "get rid of containers that are not running",
              "delete containers that have exited", "remove exited containers", "clear out old stopped containers", "delete the stopped containers"])]


def plain(s):
    return re.sub(r"[^\w./~@:+-]+", " ", s.lower()).strip(" .")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--tests", type=Path, help="folder of the v3 bundle, with test_*.jsonl")
    args = ap.parse_args()
    from v3lib import policy, tasks

    held = set()
    for f in sorted(args.tests.glob("test*.jsonl")) if args.tests else []:
        for line in f.open(encoding="utf-8"):
            held.add(plain(json.loads(line)["messages"][0]["content"].split("request:", 1)[-1]))
    rows, renamed = [], {}
    for t in tasks.all_tasks() + EXTRA:
        if not t["source"].startswith("curated") or not (args.all or t["common"]) or t["id"] in SKIP:
            continue
        for os_, command in t["cmds"].items():
            if not command or command == "none":
                continue
            pools = {k: v.get(os_, []) if isinstance(v, dict) else v for k, v in t["pools"].items()}
            spoken = " ".join([*t["wordings"], *(t["words"].get(os_) or [])])
            # "install {{name}}" gives "apt install {{pkg}}": the table repeats the name, and shelp asks the
            # model for the names that differ (renamed.txt).
            for real in ("pkg", "svc"):
                pairs = pools.get(real) or []
                if "{{name}}" in spoken and "{{" + real + "}}" in command and pairs and isinstance(pairs[0], dict):
                    renamed.setdefault(os_, set()).update(p["name"].lower() for p in pairs if p["name"] != p[real])
                    command = command.replace("{{" + real + "}}", "{{name}}")
                    t = {**t, "explain": {**t["explain"], os_: t["explain"][os_].replace("{{" + real + "}}", "{{name}}")}}
                    pools = {"name": [p["name"] for p in pairs if p["name"] == p[real]]}
            pools = {k: v for k, v in pools.items() if v and not isinstance(v[0], dict)}
            slots = set(re.findall(r"\{\{(\w+)\}\}", command + t["explain"][os_]))
            if not slots <= set(pools):
                continue    # the words and the command say it differently ("100 MB", 100M): for the model

            def fill(text, i):
                return re.sub(r"\{\{(\w+)\}\}", lambda m: str((pools.get(m[1]) or [m[0]])[i % len(pools.get(m[1]) or [1])]), text)

            wordings = [w for w in dict.fromkeys([*t["wordings"], *(t["words"].get(os_) or []), *(t.get("human") or [])])
                        if isinstance(w, str) and w not in ODD and set(re.findall(r"\{\{(\w+)\}\}", w)) <= set(pools) and not any(plain(fill(w, i)) in held for i in range(12))]
            label = policy.label(fill(command, 0), t["safety"])
            if label == "none" or not wordings:
                continue
            rows.append({
                "task_id": t["id"], "family": t["family"], "os": os_, "shell": SHELL.get(os_, "bash"),
                "command": command, "alternatives": [], "safety": label,
                "explanation": t["explain"][os_], "wordings": wordings,
                "params": {"defaults": {}, "pools": pools, "template": {
                    "command": command, "explanation": t["explain"][os_], "wordings": wordings}},
                "source": "curated:v3", "verified": "dataset/v3/verify", "common": True})
    args.out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    names = "".join(f"{o} {' '.join(sorted(n for n in v if ' ' not in n))}\n" for o, v in sorted(renamed.items()))
    args.out.with_name("renamed.txt").write_text(names, encoding="utf-8")
    print(f"{args.out}: {len(rows)} rows, {sum(map(len, renamed.values()))} names in renamed.txt")


if __name__ == "__main__":
    main()
