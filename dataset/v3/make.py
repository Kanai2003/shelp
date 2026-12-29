#!/usr/bin/env python3
"""Build the v3 dataset: python3 dataset/v3/make.py [fetch rows validate pack | verify]"""
import subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
V2 = HERE.parent / "v2"
W = HERE / "verify" / "work"
STAGES = {"fetch": [[str(V2 / "fetch_tldr.py")]], "rows": [[str(HERE / "rows.py")]], "validate": [[str(HERE / "validate.py")]], "pack": [[str(HERE / "pack.py")]],
          "verify": [[str(HERE / "verify" / "collect.py"), str(W)], [str(HERE / "verify" / "run.py"), str(W), "gnu", "shelp-v3:linux"], [str(HERE / "verify" / "run.py"), str(W), "alpine", "base:alpine"],
                     [str(HERE / "verify" / "run.py"), str(W), "fedora", "base:fedora45"], [str(HERE / "verify" / "judge.py"), str(W)]]}
for s in sys.argv[1:] or ["fetch", "rows", "validate", "pack"]:
    if s not in STAGES: sys.exit(f"unknown stage {s}: {', '.join(STAGES)}")
    if s == "verify" and not (W / "fix").exists():
        W.mkdir(exist_ok=True)
        subprocess.run(["docker", "run", "--rm", "--network", "none", "-v", f"{W}:/r", "-v", f"{HERE}/verify/fixtures.sh:/f.sh:ro", "shelp-v3:linux", "bash", "/f.sh", "/r/fix"], check=True)
    for c in STAGES[s]:
        print("===", s, *[Path(x).name for x in c], flush=True)
        if subprocess.run([sys.executable, *c]).returncode: sys.exit(f"{s} failed")
