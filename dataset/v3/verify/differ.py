"""The same combined request on GNU and on BusyBox, on the same files: different commands must print the same thing.

    python3 verify/differ.py WORK_DIR      (needs the two test images)
"""
import json, random, re, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from v3curated.combos import GRAMMARS
D = Path(sys.argv[1]).resolve() / f"differ-{int(time.time())}"; (D / "in").mkdir(parents=True); (D / "gnu").mkdir(); (D / "alpine").mkdir()
rng = random.Random("differ")
names = [f"{b}.{e}" for b in ("report", "backup_old", "draft", "test_data", "notes", "IMG_1", "main", "invoice-2024", "final", "app") for e in ("pdf", "log", "jpg", "py", "txt", "csv", "json", "zip", "md", "sh", "mp4", "sql", "gz")]
mk = ["set -e", "mkdir -p /w/home; cd /w/home"]
dirs = [".", "src", "projects", "logs", "backup", "data", "website", "Downloads", "Documents", "Pictures", "Desktop", "Videos", "node_modules", "src/vendor"]
body = "hello world\\nTODO: fix\\nERROR timeout\\nerror: failed\\nlocalhost import\\napi_key=1\\nWARN deprecated\\n\\nuser_id 404\\nfoo color dev\\n"
for d in dirs:
    mk.append(f"mkdir -p {d}")
    for f in rng.sample(names, 26):
        kb = rng.choice([0, 1, 3, 9, 11, 60, 99, 101, 499, 501, 1023, 1025, 2047, 2049])
        age = rng.choice([2, 20, 50, 200, 1300, 1500, 4000, 9000, 12000, 30000, 50000, 90000, 140000, 600000])
        mk.append(f"printf '{body}' > {d}/{f}; [ {kb} = 0 ] || head -c {kb * 1024} /dev/zero >> {d}/{f}; touch -d @$(( NOW - {age} * 60 )) {d}/{f}")
csv = "name,age,city,score,status\\n" + "\\n".join(f"{n},{a},{c},{s},{t}" for n, a, c, s, t in [("alice", 30, "Berlin", 71, "active"), ("bob", 25, "Paris", 12, "off"), ("carol", 41, "Berlin", 99, "active"), ("dave", 25, "Rome", 55, "admin"), ("erin", 60, "Oslo", 7, "off")]) + "\\n"
for f in ("users", "sales", "orders", "data", "export", "report"): mk.append(f"printf '{csv}' > {f}.csv")
for f in ("app.log", "server.log", "notes.txt", "access.log", "config.yaml", "main.py", "todo.txt", "output.txt", "README.md", "error.log", "index.html"): mk.append(f"for i in 1 2 3; do printf '{body}'; done > {f}; echo \"line $i\" >> {f}")
(D / "in" / "mk.sh").write_text(f"NOW={int(time.time())}\n" + "\n".join(mk) + "\n")
items = []
for g in ("find", "grep", "du", "cols", "lines", "date", "sed"):
    r = random.Random(f"differ:{g}"); fn = GRAMMARS[g][0]; n = 0
    while n < 80:
        s, req, c, ex, safety, _ = fn(r)
        a, b = c.get("debian"), c.get("alpine")
        if not a or not b or re.search(r"/var|/srv|/etc|/opt|/tmp|/home|-exec ls|sort -R|shuf|\bdu\b.*-exec|%s|\+%H|date$|tail .*-[fF]", a + b): continue
        items.append({"req": req, "gnu": a, "alpine": b}); n += 1
for i, x in enumerate(items):
    for e in ("gnu", "alpine"): (D / "in" / f"{e}.{i}.sh").write_text(x[e] + "\n")
for e, img, sh in (("gnu", "shelp-v3:linux", "bash"), ("alpine", "base:alpine", "ash")):
    # read-only commands share one folder; a command that edits or deletes gets hard links to it, so nothing is copied
    p = ("sh /in/mk.sh && cd /w && i=0; while [ -f /in/ENV.$i.sh ]; do f=/in/ENV.$i.sh; W=/w/home; if grep -qE 'sed -i|-delete|>|-exec (mv|cp|rm|chmod|gzip)|xargs|tar ' $f; then W=/w/run$i; cp -al /w/home $W; fi; cd $W; "
         "HOME=$W timeout 10 SH $f > /out/$i 2>&1; if grep -qE 'sed -i|-delete' $f; then find . -type f | sort >> /out/$i; md5sum ./*.csv ./*.log ./*.txt ./*.yaml ./*.md >> /out/$i 2>/dev/null; fi; i=$((i+1)); done").replace("ENV", e).replace("SH ", sh + " ")
    subprocess.run(["docker", "run", "-d", "--rm", "--network", "none", "--name", f"differ-{e}-{D.name[-6:]}", "-v", f"{D}/in:/in:ro", "-v", f"{D}/{e}:/out", img, "sh", "-c", p], check=True, capture_output=True)
while subprocess.run(["docker", "ps", "-q", "--filter", f"name={D.name[-6:]}"], capture_output=True, text=True).stdout.strip(): time.sleep(2)
same = empty = 0; diff = []
for i, x in enumerate(items):
    o = [(D / e / str(i)).read_text(errors="replace") if (D / e / str(i)).exists() else "LOST" for e in ("gnu", "alpine")]
    key = [sorted(l.strip().replace("\t", " ") for l in re.sub(r"/w/(run\d+|home)", "~", y).splitlines()) for y in o]
    if key[0] == key[1]: same += 1; empty += not key[0]
    else: diff.append((x, o))
print(len(items), "requests;", same, "give the same result (", empty, "of them empty );", len(diff), "differ")
for x, o in diff[:40]: print("*", x["req"], "\n   gnu:", x["gnu"], "\n   bb :", x["alpine"], "\n     ", repr(o[0][:110]), "\n     ", repr(o[1][:110]))
