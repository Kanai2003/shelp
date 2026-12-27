#!/usr/bin/env python3
"""Look every package name up in package lists. Prints names that are in no list.

    python3 dataset/v3/verify/check_packages.py DIR

DIR holds one name per line in ubuntu.txt, arch.txt, alpine-src.txt, brew.txt, brew-alias.txt and cask.txt (from each
project's public index), and a clone of github.com/ros/rosdistro for Fedora and openSUSE names. Needs PyYAML.
"""
import sys, re, yaml
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from v3curated.pkgtable import PACKAGES, COLS
REF = Path(sys.argv[1])
L = {k: set((REF / f).read_text().split()) for k, f in
     dict(debian="ubuntu.txt", arch="arch.txt", alpine="alpine-src.txt", brew="brew.txt", alias="brew-alias.txt", cask="cask.txt").items()}
ros = {"fedora": set(), "opensuse": set(), "arch": set(), "alpine": set()}
def walk(k, v):
    if isinstance(v, str): ros[k] |= set(v.split())
    elif isinstance(v, list): [walk(k, x) for x in v]
    elif isinstance(v, dict): [walk(k, x) for x in v.values()]
for f in ("base.yaml", "python.yaml"):
    for key, e in yaml.safe_load((REF / "rosdistro/rosdep" / f).read_text()).items():
        for k in ros: walk(k, e.get(k) or [])
        walk("fedora", e.get("rhel") or [])
n = {o: [0, []] for o in COLS}
for said, cells in PACKAGES:
    for o, v in cells.items():
        if v == "-": continue
        if o == "macos": ok = v[5:] in L["cask"] if v.startswith("cask:") else v in L["brew"] | L["alias"]
        elif v.startswith("aur:"): ok = None
        elif o == "debian": ok = v in L["debian"]
        elif o == "arch": ok = v in L["arch"] | ros["arch"]
        elif o == "alpine": ok = v in L["alpine"] | ros["alpine"]
        else: ok = v in ros[o]
        if ok: n[o][0] += 1
        else: n[o][1].append(v)
for o in COLS: print(f"\n{o}: found {n[o][0]}, not found {len(n[o][1])}: {' '.join(n[o][1])}")
