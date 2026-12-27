#!/usr/bin/env python3
"""Pack the per-model training data into one zip to upload to Kaggle or Colab.

    python3 training/scripts/pack_dataset.py
    -> training/upload/shelp-data.zip

The zip holds everything the notebooks need and nothing else:

    shelp_data_manifest.json         SHA-256 of every file + dataset git commit
    prompt_format.py                 the system prompt and answer format (training/prompt_format.py)
    eval_ollama.py                   our scorer, the notebook reuses it (eval/eval_ollama.py)
    variants/shelp-s135/  train.jsonl valid.jsonl test.jsonl rows/ manifest.json
    variants/shelp-g270/  (same)

Before packing it checks that dataset/v1/data/variants/ was made from the current
dataset/v1/data/final (otherwise you would train on stale data), and the notebooks check
every file against the manifest after upload.
"""

import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "dataset" / "v1"
OUT = ROOT / "training" / "upload" / "shelp-data.zip"
sys.path.insert(0, str(DATASET))
from variants import VARIANTS  # noqa: E402

SPLITS = ("train", "valid", "test")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def main():
    final = DATASET / "data" / "final"
    if not (final / "train.jsonl").exists():
        sys.exit("dataset/v1/data/final is missing. In dataset/v1/: python3 build.py && python3 validate.py && "
                 "python3 prepare.py && python3 make_variants.py")
    files = {"prompt_format.py": ROOT / "training" / "prompt_format.py",
             "eval_ollama.py": ROOT / "eval" / "eval_ollama.py"}
    for v in VARIANTS.values():
        vman_path = v.data_dir / "manifest.json"
        if not vman_path.exists():
            sys.exit(f"{v.data_dir} is missing: run python3 make_variants.py in dataset/v1/")
        vman = json.loads(vman_path.read_text())
        for s in SPLITS:
            info = vman["splits"][s]
            if info["source_sha256"] != sha256(final / f"{s}.jsonl") or info["sha256"] != sha256(v.data_dir / f"{s}.jsonl"):
                sys.exit(f"{v.name}: data/variants is older than data/final. Run python3 make_variants.py in dataset/v1/")
        base = f"variants/{v.slug}"
        files[f"{base}/manifest.json"] = vman_path
        for s in SPLITS:
            files[f"{base}/{s}.jsonl"] = v.data_dir / f"{s}.jsonl"
        for s in ("valid", "test"):
            files[f"{base}/rows/{s}.jsonl"] = v.data_dir / "rows" / f"{s}.jsonl"

    # everything that decides the zip's content: the data pipeline, the prompt layout, the scorer
    dirty = bool(git("status", "--porcelain", "--", "dataset/v1", "training/prompt_format.py", "eval/eval_ollama.py"))
    manifest = {
        "what": "shelp training data, one folder per model (see training/README.md)",
        "git_commit": (git("rev-parse", "--short", "HEAD") or "unknown") + ("-dirty" if dirty else ""),
        "models": {v.name: {"base_model": v.base_model, "chat_format": v.chat_format,
                            "folder": f"variants/{v.slug}"} for v in VARIANTS.values()},
        "files": {name: {"sha256": sha256(p), "bytes": p.stat().st_size} for name, p in sorted(files.items())},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("shelp_data_manifest.json", json.dumps(manifest, indent=2) + "\n")
        for name, p in sorted(files.items()):
            z.write(p, name)
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1e6:.1f} MB, {len(files) + 1} files, "
          f"dataset commit {manifest['git_commit']})")
    if dirty:
        print("note: dataset/v1/, training/prompt_format.py or eval/eval_ollama.py has uncommitted changes; "
              "the commit id above is marked -dirty")


if __name__ == "__main__":
    main()
