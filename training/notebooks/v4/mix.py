# Builds the training mixes and the dev set. python mix.py D3TESTS "v3 parts,.." D2 REPO DEVWORDS OUT
import sys, json, re, random, collections, os
from score import parse, main_cmd, canon, soft, nreq, reqof
D3, T3, D2, REPO, DEV, OUT = sys.argv[1:7]
sys.path[:0] = [REPO + "/dataset/v3"]
from v3lib import policy, text
from lib.cmdparse import signature, programs
C = collections.Counter; R = random.Random("v4-mix"); os.makedirs(OUT, exist_ok=True)
load = lambda p: [json.loads(l) for l in open(p) if l.strip()]
T3 = T3.split(","); v3 = [r for p in T3 for r in load(p)]; dev = json.load(open(DEV)); drop = set(dev["drop"])
def split(r):
    u = r["messages"][0]["content"]; m = re.match(r"os: (\S+)\nshell: (\S+)\nrequest: (.*)", u, re.S)
    return m.groups() if m else ("none", "", u.split("request:", 1)[1]) if u.startswith("request:") else ("bare", "", u)
def user(o, sh, q): return q if o == "bare" else f"request: {q}" if o == "none" else f"os: {o}\nshell: {sh}\nrequest: {q}"
def key(q): return text.loose(q) or text.norm(q)
def row(o, sh, q, ans, **k): return {"messages": [{"role": "user", "content": user(o, sh, q.strip())}, {"role": "assistant", "content": ans}], "os": o, **k}
# what the tests ask, and the never-trained commands behind test.jsonl / test_tldr.jsonl
tests = {n: load(f"{D3}/{n}.jsonl") for n in ("test_regression", "test_systems", "test_paraphrase", "test", "test_tldr", "valid")}
asked = {key(split(r)[2]) for rows in tests.values() for r in rows} | {key(split(r)[2]) for r in dev["rows"]}
gold = lambda r: main_cmd(parse(r["messages"][1]["content"]))
trained = {str(signature(gold(r))) for r in v3}
new_sig = {str(signature(gold(r))) for n in ("test", "test_tldr", "valid") for r in tests[n] if gold(r) != "none"} - trained
new_cmd = {soft(gold(r)) for n in ("test", "test_tldr") for r in tests[n] if gold(r) != "none"}
# --- v3 rows
v3 = [r for i, r in enumerate(v3) if i not in drop]; R.shuffle(v3)
base = [row(*split(r), r["messages"][1]["content"], task=r["task"], src="v3") for r in v3]
cap, seen = [], C()
for r, x in zip(v3, base):
    lim = {"task": 100, "combo": 10 ** 9, "tldr": 14}.get(r["kind"], 700)
    lim = 1200 if r["task"].startswith(("pm.", "svc.")) else lim
    if seen[r["task"]] < lim: seen[r["task"]] += 1; cap.append(x)
# --- v2 rows
DISTRO = re.compile(r"\b(apt|apt-get|apt-cache|apt-mark|apt-file|add-apt-repository|dpkg|dpkg-\w+|ufw|snap|debconf\S*|update-alternatives|update-rc\.d|do-release-upgrade|unattended-upgrade\S*|lsb_release|deb|needrestart|netplan|adduser|deluser|a2en\w+|a2dis\w+|update-grub|resolvconf|service)\b|/etc/apt|sources\.list|/var/log/(syslog|auth\.log)|\.deb\b|reboot-required")
SAYS = re.compile(r"\b(ubuntu|debian|mint|apt|deb|linux|distro)\b", re.I)
PORTABLE = set("git gh docker docker-compose kubectl helm aws gcloud az terraform npm npx yarn pnpm node cargo rustup go uv poetry pip pip3 python3 python jq yq psql redis-cli sqlite3 mysql mongosh duckdb ffmpeg ssh scp ssh-keygen curl tmux vim nvim code make fly heroku vercel railway supabase firebase doctl pulumi vault argocd flux minikube kind k9s istioctl jj openssl gpg rclone restic deno bun ruby gem bundle php composer java mvn gradle dotnet flutter dart".split())
why, v2, areas = C(), [], C()
known = {(x["os"], key(split(x)[2])): gold(x) for x in base}
raw2 = load(D2 + "/train.jsonl"); raw2v = load(D2 + "/valid.jsonl"); R.shuffle(raw2); R.shuffle(raw2v)
def clean(r, count=True):
    def no(w):
        if count: why[w] += 1
    if r["kind"] == "general": return no("general chat")
    a = parse(r["messages"][1]["content"]); cmd = a.get("command"); o, sh, q = split(r); q = q.strip()
    if not cmd: return no("two answers, one per system")
    if len(q) > 220: return no("very long request")
    k = key(q)
    if k in asked: return no("asked in a test")
    if cmd != "none":
        s = str(signature(cmd))
        if (s in new_sig and s != str(signature("ls"))) or soft(cmd) in new_cmd: return no("command kept for the never-trained test")
        if policy.P2.block_reason(cmd): return no("wrecks the system")
    if re.search(r"path/to|_or_|\b(username|remote_host|package_name|commit_hash|branch_name|repository_name|process_id|container_name|image_name)\b", cmd) and r["source"] == "tldr": return no("manual example with placeholders in it")
    if count and r["source"] == "tldr" and R.random() < 0.4: return no("thinned: manual examples of rare tools")
    if count and r["area"] in ("cloud", "paas") and r["source"] != "tldr" and R.random() < 0.35: return no("thinned: rare cloud and language tools")
    o2, sh2 = o, sh
    if o == "debian" and not DISTRO.search(cmd) and not SAYS.search(q):
        ps = set(programs(cmd)) - {"sudo", "echo", "cd", "grep", "head", "tail", "sort", "xargs", "wc", "cat"}
        pool = ["debian"] * 3 + ["arch"] * 2 + ["fedora"] * 2 + ["opensuse"] + (["alpine"] if ps and ps <= PORTABLE else [])
        if cmd == "none": pool = ["debian", "debian", "arch", "fedora", "opensuse", "alpine"]
        o2 = R.choice(pool); sh2 = "ash" if o2 == "alpine" else sh
    if o2 == "alpine" and "sudo " in cmd: o2, sh2 = o, sh
    if known.get((o2, k), cmd) != cmd: return no("v3 has another answer for the same request")
    safety = "none" if cmd == "none" else "confirm" if a.get("safety") == "confirm" or policy.reason(cmd) else "safe"
    if safety != a.get("safety"): why["(kept) label raised to confirm"] += count
    ans = f"command: {cmd}\nsafety: {safety}\nexplain: {a.get('explain', '')}" + "".join("\n" + l for l in r["messages"][1]["content"].split("\n") if l.startswith("alt: "))
    return row(o2, sh2, q, ans, task="v2." + str(r["family"]), src="v2")
used = set()
for r in raw2:
    x = clean(r)
    if not x: continue
    k = x["messages"][0]["content"].lower()
    if k in used: why["same row twice"] += 1; continue
    used.add(k); v2.append(x); areas[r["area"]] += 1
mix = cap + v2; R.shuffle(mix)
# --- dev set: held-out wordings of trained tasks, held-out tasks of v3, held-out families of v2
d3 = [dict(row(*split(r), r["messages"][1]["content"]), set="valid3") for r in tests["valid"] if r["kind"] != "tldr"]
dw = [dict(row(*split(r), r["messages"][1]["content"]), set="words") for r in dev["rows"]]
d2 = []
fam = C()
for r in raw2v:
    if fam[r["family"]] >= 2 or r["kind"] == "general" or r["area"] in ("cloud", "paas", "k8s"): continue
    kk = key(split(r)[2]); x = clean(r, False)
    if x: fam[r["family"]] += 1; d2.append(dict(x, set="valid2"))
    if len(d2) >= 300: break
devkeys = {key(split(x)[2]) for x in d2}
mix, base = ([x for x in rows if key(split(x)[2]) not in devkeys and key(split(x)[2]) not in asked] for rows in (mix, base))
def save(name, rows):
    with open(f"{OUT}/{name}.jsonl", "w") as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{name}: {len(rows)} rows | os {dict(C(r['os'] for r in rows).most_common())} | safety {dict(C(parse(r['messages'][1]['content']).get('safety') for r in rows))}")
save("mix", mix); save("v3only", base); save("dev", dw + d3 + d2)
print("v3 kept", len(cap), "of", len(base), "| v2 kept", len(v2), "of", len(raw2), "| left out / changed:", dict(why.most_common())); print("v2 areas", dict(areas.most_common()))
left = {key(split(x)[2]) for x in mix} & (asked | devkeys); print("requests shared with a test or the dev set:", len(left)); assert not left
print("never-trained test commands present in the mix:", sum(soft(gold(x)) in new_cmd for x in mix if x["src"] == "v2"))
for x in R.sample(v2, 25): print("  ", x["messages"][0]["content"].replace("\n", " | ")[:130], "=>", gold(x)[:110], "|", parse(x["messages"][1]["content"]).get("safety"))
