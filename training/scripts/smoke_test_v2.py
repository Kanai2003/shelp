#!/usr/bin/env python3
"""CPU smoke test of the v2 notebooks: every code cell, end to end, on a tiny slice.

    training/.cache/venv/bin/python training/scripts/smoke_test_v2.py [g270] [s135] [q500]

For each notebook: extracts the code cells into one script and runs it with
SHELP_SMOKE=1 (2 training steps, a handful of rows, CPU), so the real code paths run:
data check, base-model download with fallbacks, general-chat mix, LoRA training with
early stopping + probe callback, merge, original-tokenizer copy, GGUF f16 + q8_0
conversion, the CONTROL-token check, the reload sanity check, the eval JSON.

Data: training/upload/shelp-data-v2.zip if it exists, else a tiny fake zip in the
v2 layout made from the v1 data (dataset/v1/data/variants), written to the scratch folder.
Needs: training/.cache/venv with transformers/trl/datasets/accelerate/peft (pins in
make_notebooks_v2.py) and training/.cache/llama.cpp (scripts/convert_to_gguf.sh makes both).
Outputs: training/.cache/smoke-v2/<key>/ (gitignored).
"""

import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "training" / ".cache"
SMOKE = CACHE / "smoke-v2"
NB = ROOT / "training" / "notebooks" / "v2"
REAL_ZIP = ROOT / "training" / "upload" / "shelp-data-v2.zip"


def fake_zip():
    """v1 rows reshaped into the v2 layout (family, alternatives, common, ...)."""
    out = SMOKE / "fake-data" / "shelp-data-v2.zip"
    v1 = ROOT / "dataset" / "v1" / "data" / "variants"
    rnd = random.Random(0)
    files = {"prompt_format.py": (ROOT / "training" / "prompt_format.py").read_bytes()}
    for slug in ("shelp-g270", "shelp-s135"):
        src = v1 / slug
        train = (src / "train.jsonl").read_text().splitlines()
        rnd.shuffle(train)
        files[f"variants/{slug}/train.jsonl"] = ("\n".join(train[:20]) + "\n").encode()
        for split in ("valid", "test"):
            chat = (src / f"{split}.jsonl").read_text().splitlines()[:10]
            rows = [json.loads(l) for l in (src / "rows" / f"{split}.jsonl").read_text().splitlines()[:10]]
            v2rows = [{"task_id": r["task"], "family": r["task"].rsplit(".", 1)[0], "os": r["os"], "shell": r["shell"],
                       "request": r["request"], "command": r["command"], "alternatives": [],
                       "safety": r["safety"], "explanation": r["explanation"], "category": r["category"],
                       "common": i % 2 == 0} for i, r in enumerate(rows)]
            files[f"variants/{slug}/{split}.jsonl"] = ("\n".join(chat) + "\n").encode()
            files[f"variants/{slug}/rows/{split}.jsonl"] = "".join(json.dumps(r) + "\n" for r in v2rows).encode()
        man = json.loads((src / "manifest.json").read_text())
        files[f"variants/{slug}/manifest.json"] = json.dumps(
            {k: man[k] for k in ("name", "slug", "base_model", "chat_format")}).encode()
    manifest = {"what": "FAKE smoke-test data in the v2 layout (from v1 rows)", "git_commit": "smoke",
                "files": {n: {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for n, b in files.items()}}
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("shelp_data_manifest.json", json.dumps(manifest, indent=2))
        for n, b in files.items():
            z.writestr(n, b)
    return out


def main():
    keys = sys.argv[1:] or ["s135", "g270"]
    zip_path = REAL_ZIP if REAL_ZIP.exists() else fake_zip()
    print("data:", zip_path)
    results = {}
    for key in keys:
        work = SMOKE / key
        shutil.rmtree(work, ignore_errors=True)
        data = work / "data"
        data.mkdir(parents=True)
        shutil.copy(zip_path, data / "shelp-data-v2.zip")
        nb = json.loads((NB / f"shelp_{key}_v2_train.ipynb").read_text())
        script = work / "notebook.py"
        script.write_text("\n\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"))
        env = {**os.environ, "SHELP_SMOKE": "1", "SHELP_SKIP_INSTALL": "1", "SHELP_DATA": str(data),
               "SHELP_WORK": str(work / "out"), "SHELP_LLAMA_CPP": str(CACHE / "llama.cpp"),
               "CUDA_VISIBLE_DEVICES": "", "MPLBACKEND": "Agg"}
        print(f"\n===== {key}: running {script}")
        r = subprocess.run([sys.executable, str(script)], env=env, cwd=work)
        results[key] = r.returncode
        if r.returncode == 0:
            print(f"----- {key} outputs:")
            for p in sorted((work / "out").iterdir()):
                print(f"  {p.stat().st_size / 1e6:8.1f} MB  {p.name}")
    print("\nresult:", {k: "PASS" if v == 0 else f"FAIL ({v})" for k, v in results.items()})
    sys.exit(max(results.values()))


if __name__ == "__main__":
    main()
