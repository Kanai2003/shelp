#!/usr/bin/env python3
"""Pack the v2 per-model data into one zip for Kaggle / Colab.

    python3 dataset/v2/pack.py
    -> training/upload/shelp-data-v2.zip

Same internal layout as v1's training/scripts/pack_dataset.py (so the v1
notebook flow works unchanged; it finds the data by shelp_data_manifest.json):

    shelp_data_manifest.json      SHA-256 of every file, git commit, "dataset_version": "v2"
    prompt_format.py              training/prompt_format.py (unchanged from v1)
    eval_ollama.py                eval/eval_ollama.py
    variants/shelp-s135/  train.jsonl valid.jsonl test.jsonl rows/{valid,test,common}.jsonl manifest.json
    variants/shelp-g270/  (same)
    catalog/{debian,macos}.jsonl  the task catalog (v2 extra, for eval equivalence/alternatives)
    splits.json                   family split (v2 extra)
    ATTRIBUTION.md                tldr-pages CC BY 4.0 notice (v2 extra)

Refuses to pack if data/variants is older than data/final.
"""

import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.paths import CATALOG, DATA, FINAL, ROOT, UPLOAD_ZIP, V2, v1_imports

with v1_imports():
    from variants import VARIANTS

SPLITS = ("train", "valid", "test")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def main():
    files = {"prompt_format.py": ROOT / "training" / "prompt_format.py",
             "eval_ollama.py": ROOT / "eval" / "eval_ollama.py",
             "catalog/debian.jsonl": CATALOG / "debian.jsonl", "catalog/macos.jsonl": CATALOG / "macos.jsonl",
             "splits.json": V2 / "splits.json", "ATTRIBUTION.md": V2 / "ATTRIBUTION.md"}
    for v in VARIANTS.values():
        d = DATA / "variants" / v.slug
        if not (d / "manifest.json").exists():
            sys.exit(f"{d} is missing: run python3 dataset/v2/make_variants.py")
        vman = json.loads((d / "manifest.json").read_text())
        for s in SPLITS:
            info = vman["splits"][s]
            if info["source_sha256"] != sha256(FINAL / f"{s}.jsonl") or info["sha256"] != sha256(d / f"{s}.jsonl"):
                sys.exit(f"{v.name}: data/variants is older than data/final. Run python3 dataset/v2/make_variants.py")
        base = f"variants/{v.slug}"
        files[f"{base}/manifest.json"] = d / "manifest.json"
        for s in SPLITS:
            files[f"{base}/{s}.jsonl"] = d / f"{s}.jsonl"
        for s in ("valid", "test", "common"):
            files[f"{base}/rows/{s}.jsonl"] = d / "rows" / f"{s}.jsonl"
    dirty = bool(git("status", "--porcelain", "--", "dataset/v2", "training/prompt_format.py", "eval/eval_ollama.py"))
    manifest = {
        "what": "shelp training data v2, one folder per model (see dataset/v2/README.md)",
        "dataset_version": "v2",
        "git_commit": (git("rev-parse", "--short", "HEAD") or "unknown") + ("-dirty" if dirty else ""),
        "models": {v.name: {"base_model": v.base_model, "chat_format": v.chat_format, "folder": f"variants/{v.slug}"}
                   for v in VARIANTS.values()},
        "files": {name: {"sha256": sha256(p), "bytes": p.stat().st_size} for name, p in sorted(files.items())},
    }
    UPLOAD_ZIP.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(UPLOAD_ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("shelp_data_manifest.json", json.dumps(manifest, indent=2) + "\n")
        for name, p in sorted(files.items()):
            z.write(p, name)
    print(f"wrote {UPLOAD_ZIP.relative_to(ROOT)} ({UPLOAD_ZIP.stat().st_size / 1e6:.1f} MB, {len(files) + 1} files, "
          f"commit {manifest['git_commit']})")


if __name__ == "__main__":
    main()
