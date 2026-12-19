#!/usr/bin/env python3
"""Stage 0: download tldr-pages (CC BY 4.0) into dataset/v2/.cache/tldr-dl/ (gitignored).

    python3 dataset/v2/fetch_tldr.py              # the pinned commit (reproducible)
    python3 dataset/v2/fetch_tldr.py --ref main   # newest pages (then update TLDR_COMMIT)

Only English pages under pages/common, pages/linux and pages/osx are used.
The archive's commit id is checked against TLDR_COMMIT, and the license file
is checked to still say CC BY 4.0.
"""

import argparse
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.paths import CACHE

TLDR_COMMIT = "05bc9770b4da88407ddec298cd313fc71c10d3c6"   # tldr-pages main on 2026-12-18
URL = "https://github.com/tldr-pages/tldr/archive/{ref}.tar.gz"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default=TLDR_COMMIT)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    dl = CACHE / "tldr-dl"
    target = dl / "tldr-main"
    stamp = dl / "COMMIT"
    if target.exists() and stamp.exists() and stamp.read_text().strip() == args.ref and not args.force:
        print(f"tldr pages already at {args.ref[:12]} in {target}")
        return
    dl.mkdir(parents=True, exist_ok=True)
    archive = dl / "tldr.tar.gz"
    subprocess.run(["curl", "-sSfL", "-o", str(archive), URL.format(ref=args.ref)], check=True)
    with tarfile.open(archive) as t:
        first = t.next()
        commit = first.pax_headers.get("comment", "") if first else ""
        top = first.name.split("/")[0]
        if args.ref == TLDR_COMMIT and commit != TLDR_COMMIT:
            sys.exit(f"archive commit {commit} != pinned {TLDR_COMMIT}")
        if target.exists():
            shutil.rmtree(target)
        members = [m for m in t.getmembers()
                   if m.name.split("/")[1:2] in (["LICENSE.md"], ["pages"]) and m.isreg() or m.isdir()]
        t.extractall(dl, members=members, filter="data")
    if top != "tldr-main":
        (dl / top).rename(target)
    lic = (target / "LICENSE.md").read_text()
    if "Creative Commons Attribution 4.0" not in lic:
        sys.exit("tldr-pages LICENSE.md no longer says CC BY 4.0: check before using the pages")
    stamp.write_text((commit or args.ref) + "\n")
    print(f"tldr pages {commit[:12] or args.ref} -> {target} (license: CC BY 4.0)")


if __name__ == "__main__":
    main()
