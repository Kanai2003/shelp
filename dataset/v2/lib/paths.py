"""Paths used by the v2 pipeline, and access to v1 / training modules."""

import contextlib
import sys
from pathlib import Path

V2 = Path(__file__).resolve().parent.parent          # dataset/v2
DATASET = V2.parent                                  # dataset/
V1 = DATASET / "v1"                                  # dataset/v1
ROOT = DATASET.parent                                # repository root
TRAINING = ROOT / "training"
CACHE = V2 / ".cache"                                # downloads, docker results (gitignored)
TLDR_DIR = CACHE / "tldr-dl" / "tldr-main"
CATALOG = V2 / "catalog"
VERIFY_DIR = V2 / "verify"                           # committed verification results
DATA = V2 / "data"                                   # generated rows (gitignored)
BUILD = DATA / "build"                               # intermediate task templates
FINAL = DATA / "final"
UPLOAD_ZIP = ROOT / "training" / "upload" / "shelp-data-v2.zip"

for p in (str(TRAINING),):
    if p not in sys.path:
        sys.path.insert(0, p)


@contextlib.contextmanager
def v1_imports():
    """Temporarily put dataset/v1/ on sys.path to import v1 modules read-only."""
    added = str(V1) not in sys.path
    if added:
        sys.path.insert(0, str(V1))
    try:
        yield
    finally:
        if added:
            sys.path.remove(str(V1))
