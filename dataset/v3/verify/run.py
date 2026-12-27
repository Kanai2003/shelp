"""Run the collected commands in throw-away containers without network.

    python3 verify/run.py DIR ENV IMAGE [--jobs 4]      (DIR from collect.py; ENV gnu | alpine | fedora)
Commands labelled safe share a container per block; commands labelled confirm get a container each. Writes DIR/ENV.out.json.
"""
import argparse, json, re, subprocess, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ap = argparse.ArgumentParser(); ap.add_argument("dir"); ap.add_argument("env"); ap.add_argument("image"); ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--only"); ap.add_argument("--label")
a = ap.parse_args()
D = Path(a.dir).resolve(); HERE = Path(__file__).resolve().parent
items = json.loads((D / f"{a.env}.json").read_text())
if a.only: items = [x for x in items if re.search(a.only, x["cmd"])]
if a.label: items = [x for x in items if (x["label"] == "safe") == (a.label == "safe")]
work = D / f"{a.env}-{int(time.time())}"
fin, fout = work / "in", work / "out"
fin.mkdir(parents=True); fout.mkdir()
FILE = re.compile(r"^[\w~][\w./~ -]*\.\w{1,5}$")
for i, x in enumerate(items):
    (fin / f"{i}.sh").write_text((re.sub(r"\bdoas ", "", x["cmd"]) if a.env == "alpine" else x["cmd"]) + "\n")
    pre = []
    for s, v in x["vals"].items():
        v = v.replace("~", "$W").replace("$HOME", "$W")
        if FILE.match(v.replace("$W/", "")) and not v.startswith("/"):
            pre.append(f'[ -e "{v}" ] || {{ mkdir -p "$(dirname "{v}")"; cp notes.txt "{v}"; }}')
        elif re.search(r"dir|dest|folder", s) and not v.startswith("/"):
            pre.append(f'mkdir -p "{v}"')
    if pre: (fin / f"{i}.pre").write_text("\n".join(pre) + "\n")
sh = {"alpine": "ash", "fedora": "bash", "gnu": "bash"}[a.env]
safe = [str(i) for i, x in enumerate(items) if x["label"] == "safe"]
risky = [str(i) for i, x in enumerate(items) if x["label"] != "safe"]
jobs = [safe[k:k + 40] for k in range(0, len(safe), 40)] + [[i] for i in risky]
def go(ids):
    try:
        subprocess.run(["docker", "run", "--rm", "--network", "none", "--memory", "2g", "--pids-limit", "400", "--tmpfs", "/tmp:exec", "-v", f"{D}/fix:/fix:ro", "-v", f"{fin}:/in:ro", "-v", f"{fout}:/out", "-v", f"{HERE}/loop.sh:/loop.sh:ro",
                        a.image, "sh", "/loop.sh", sh, *ids], capture_output=True, timeout=300)
    except subprocess.TimeoutExpired:
        pass
with ThreadPoolExecutor(a.jobs) as ex:
    list(ex.map(go, jobs))
for i, x in enumerate(items):
    for k in "oer":
        p = fout / f"{i}.{k}"
        x[k] = p.read_text(errors="replace") if p.exists() else ("lost" if k == "r" else "")
    x["r"] = x["r"].strip()
(D / f"{a.env}{'.' + a.label if a.label else ''}.out.json").write_text(json.dumps(items, ensure_ascii=False, indent=0))
print(len(items), "ran;", sum(x["r"] == "0" for x in items), "exit 0,", sum(x["r"] == "137" for x in items), "still running after 6 s,", sum(x["r"] == "lost" for x in items), "lost")
