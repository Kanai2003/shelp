#!/usr/bin/env python3
"""Pack only what the v2 LoRA notebook needs into a Kaggle dataset zip.

    python3 training/scripts/pack_v2_kaggle.py
    # reads  dataset/v2/shelp-dataset-v2/   (the unzipped shelp-dataset-v2 bundle, git-ignored)
    # writes training/upload/shelp-dataset-v2-kaggle.zip   (git-ignored)

Notebook: training/notebooks/v2/shelp_g270_lora_v2.ipynb. Row counts are checked against stats.json
before packing, and the notebook checks them again on Kaggle.
"""
import hashlib
import json
import pathlib
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dataset" / "v2" / "shelp-dataset-v2"
OUT = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "training" / "upload" / "shelp-dataset-v2-kaggle.zip"
FILES = ["train.jsonl", "train_small.jsonl", "valid.jsonl", "test.jsonl", "test_paraphrase.jsonl",
         "test_tldr.jsonl", "test_regression.jsonl", "stats.json"]


def main():
    missing = [f for f in FILES if not (SRC / f).is_file()]
    if missing:
        sys.exit(f"missing in {SRC}: {missing}")
    stats = json.loads((SRC / "stats.json").read_text())
    want = {**{f"{k}.jsonl": v for k, v in stats["rows"].items()}, "train_small.jsonl": stats["train_small"]}
    for name, n in want.items():
        got = sum(1 for _ in open(SRC / name, "rb"))
        if got != n:
            sys.exit(f"{name}: {got} rows, stats.json says {n}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in FILES:
            info = zipfile.ZipInfo(f"shelp-dataset-v2/{f}", date_time=(2026, 12, 18, 0, 0, 0))
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, (SRC / f).read_bytes())
    digest = hashlib.sha256(OUT.read_bytes()).hexdigest()
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB, sha256 {digest[:16]}...)")
    for f in FILES:
        print(f"  {f:24} {want.get(f, '')}")


if __name__ == "__main__":
    main()
