#!/usr/bin/env python3
"""data/shelp-dataset-v3/ + the docs -> data/shelp-dataset-v3.zip, ready for a Kaggle dataset upload"""
import json, re, shutil, sys, zipfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
D = HERE / "data" / "shelp-dataset-v3"
sys.path.insert(0, str(HERE))
from v3lib.tasks import all_tasks
stats = json.loads((D / "stats.json").read_text())
SYS = ("debian", "arch", "fedora", "opensuse", "alpine", "macos", "linux")
T = all_tasks()
by = {"train": stats["train_by_os"], **stats["by_os"]}
cols = SYS + ("no os line",)
lines = ["| File | Rows | " + " | ".join(cols) + " |", "|---" * (len(cols) + 2) + "|"]
for n in ("train", "valid", "test_paraphrase", "test_systems", "test", "test_tldr", "test_regression"):
    b = by[n]
    lines.append(f"| `{n}` | {stats['rows'][n]:,} | " + " | ".join(f"{b.get(o, 0):,}" for o in SYS) + f" | {b.get('bare', 0) + b.get('none', 0):,} |")
tasks = "Commands per system (one per task): " + ", ".join(f"{o} {sum(1 for t in T if t['cmds'].get(o)):,}" for o in SYS) + "."
readme = (HERE / "README.md").read_text()
for name, text in (("table", "\n".join(lines)), ("tasks", tasks)):   # keep the numbers in README.md true
    readme = re.sub(rf"(<!-- {name} -->\n).*?(<!-- /{name} -->)", lambda m: m.group(1) + text + "\n" + m.group(2), readme, flags=re.S)
(HERE / "README.md").write_text(readme)
for f in ("README.md", "CONTRACT.md", "APP_CHANGES.md", "ATTRIBUTION.md"):
    shutil.copy(HERE / f, D / f)
z = HERE / "data" / "shelp-dataset-v3.zip"
with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as f:
    for p in sorted(D.iterdir()):
        f.write(p, f"shelp-dataset-v3/{p.name}")
print(z, f"{z.stat().st_size / 1e6:.1f} MB", len(list(D.iterdir())), "files")
