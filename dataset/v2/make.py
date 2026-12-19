#!/usr/bin/env python3
"""Build the whole v2 dataset with one command.

    python3 dataset/v2/make.py                 # every stage below, in order
    python3 dataset/v2/make.py --no-docker     # reuse stored verification results (no Docker needed)
    python3 dataset/v2/make.py rows variants   # only some stages
    python3 dataset/v2/make.py all pack        # everything + the Kaggle zip

Stages:
  fetch     tldr-pages at the pinned commit -> .cache/tldr-dl          (fetch_tldr.py)
  build     catalog/{debian,macos}.jsonl                              (build.py)
  verify    Docker / zsh checks -> verify/*.json, catalog rewritten   (verify.py)
  split     splits.json                                               (split.py)
  rows      data/final/                                               (rows.py)
  variants  data/variants/<slug>/                                     (make_variants.py)
  validate  every check; exits non-zero on error                      (validate.py)
  pack      training/upload/shelp-data-v2.zip                         (pack.py; not in "all")
"""

import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ALL = ["fetch", "build", "verify", "split", "rows", "variants", "validate"]
SCRIPTS = {"fetch": ["fetch_tldr.py"], "build": ["build.py"], "verify": ["verify.py"], "split": ["split.py"],
           "rows": ["rows.py"], "variants": ["make_variants.py"], "validate": ["validate.py"], "pack": ["pack.py"]}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    no_docker = "--no-docker" in sys.argv
    stages = []
    for a in args or ["all"]:
        stages += ALL if a == "all" else [a]
    t_all = time.time()
    for st in stages:
        if st not in SCRIPTS:
            sys.exit(f"unknown stage {st}; choose from {', '.join(SCRIPTS)}")
        cmd = [sys.executable, str(HERE / SCRIPTS[st][0])]
        if st == "verify" and no_docker:
            cmd.append("--no-docker")
        print(f"\n=== {st}: {' '.join(Path(c).name for c in cmd[1:])}", flush=True)
        t = time.time()
        r = subprocess.run(cmd)
        if r.returncode:
            sys.exit(f"stage {st} failed (exit {r.returncode})")
        print(f"=== {st} done in {time.time() - t:.0f}s", flush=True)
    print(f"\nall stages done in {time.time() - t_all:.0f}s")


if __name__ == "__main__":
    main()
