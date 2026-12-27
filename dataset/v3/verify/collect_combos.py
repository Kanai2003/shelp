"""One example of every kind of combined request, for verify/run.py: python3 verify/collect_combos.py OUT_DIR"""
import json, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from v3lib import policy
from v3curated.combos import GRAMMARS
out = Path(sys.argv[1]); out.mkdir(exist_ok=True)
env = {"gnu": {}, "alpine": {}, "mac": {}}
for name, (g, _) in GRAMMARS.items():
    rng, seen = random.Random(f"v:{name}"), {}
    for _ in range(9000):
        s, req, cmds, ex, safety, _x = g(rng)
        for o, c in cmds.items():
            e = {"macos": "mac", "alpine": "alpine"}.get(o, "gnu")
            if c and (s, e) not in seen:
                seen[(s, e)] = 1
                env[e][c] = {"tpl": c, "cmd": c, "vals": {}, "req": req, "label": policy.label(c, safety), "used": [[f"combo.{name}.{s}", o, "cmd"]]}
for e, d in env.items():
    (out / f"{e}.json").write_text(json.dumps(list(d.values()), ensure_ascii=False, indent=0)); print(e, len(d))
