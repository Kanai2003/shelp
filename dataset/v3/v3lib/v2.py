"""Read-only access to the dataset/v2 modules (curated tasks, tldr converter, wording frames, policy)."""
import os, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
V2 = Path(os.environ.get("SHELP_V2", HERE.parent / "v2"))
if not (V2 / "curated").is_dir():
    sys.exit(f"dataset/v2 not found at {V2}: put this folder in dataset/v3 of the shelp repository, or set SHELP_V2")
for p in (str(V2), str(V2.parent.parent / "training")):
    if p not in sys.path:
        sys.path.append(p)
