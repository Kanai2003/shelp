#!/usr/bin/env python3
"""Checks on the finished files. Exit code 1 when a hard rule is broken.   python3 validate.py [data dir]"""
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from v3lib import policy, text
from verify.guard_parity import Guard
from v3lib.v2 import V2

D = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "data" / "shelp-dataset-v3"
files = {p.stem: [json.loads(l) for l in open(p)] for p in sorted(D.glob("*.jsonl"))}
errors, notes = Counter(), {}
bad = defaultdict(list)


def err(kind, r):
    errors[kind] += 1
    if len(bad[kind]) < 6:
        bad[kind].append(" | ".join(m["content"].replace("\n", " / ") for m in r["messages"])[:260])


# commands that do not exist (or mean something else) on a system
WRONG = {"debian": r"\b(pacman|yay|paru|dnf|yum|zypper|apk|brew|pbcopy|pbpaste|launchctl|doas|rc-service|sips|diskutil)\b|sed -i ''|(?<![\w-])date -v|stat -f '", "arch": r"\b(apt|apt-get|dpkg|dnf|yum|zypper|apk|brew|pbcopy|pbpaste|launchctl|doas|rc-service|diskutil)\b|sed -i ''|(?<![\w-])date -v",
         "fedora": r"\b(apt|apt-get|dpkg|pacman|yay|zypper|apk|ufw|brew|pbcopy|pbpaste|launchctl|doas|rc-service|diskutil)\b|sed -i ''|(?<![\w-])date -v", "opensuse": r"\b(apt|apt-get|dpkg|pacman|yay|dnf|yum|apk|ufw|brew|pbcopy|pbpaste|launchctl|doas|rc-service|diskutil)\b|sed -i ''|(?<![\w-])date -v",
         "alpine": r"\b(apt|apt-get|dpkg|pacman|yay|dnf|yum|zypper|brew|pbcopy|pbpaste|launchctl|sudo|systemctl|journalctl|timedatectl|hostnamectl|diskutil)\b|sed -i ''|(?<![\w-])date -v|--include=|date -d '[^']*(ago|yesterday)|-size [+-]?\d+[MG]",
         "macos": r"\b(apt|apt-get|dpkg|pacman|yay|dnf|yum|zypper|apk|doas|rc-service|systemctl|journalctl|timedatectl|hostnamectl|ufw|xdg-open|xclip|free|lsblk)\b|sed -i (?!'')(?!\.)|date -d|find .*-printf|--max-depth|(?<!\w)stat -c",
         "linux": r"\b(apt|apt-get|dpkg|pacman|yay|dnf|yum|zypper|apk|brew|ufw|firewall-cmd|systemctl|journalctl|pbcopy|pbpaste|launchctl|diskutil)\b|sed -i ''|(?<![\w-])date -v"}
WRONG = {k: re.compile(v) for k, v in WRONG.items()}
LINE = re.compile(r"^command: .+\nsafety: (safe|confirm|none)\nexplain: .+(\nalt: .+  # .+){0,3}$")
guard = Guard(V2.parent.parent / "app" / "src" / "guard.rs")
memo, longest = {}, 0
answers = defaultdict(set)
for n, rows in files.items():
    if n == "train_small":
        continue
    for r in rows:
        u = r["messages"][0]["content"]
        req = u.split("request: ", 1)[-1]
        if "{{" in req and "docker" not in req or re.search(r"\{\{\w+\}\}", u): err("slot left in the request", r)
        if r["os"] not in ("bare", "none") and not re.match(r"^os: %s\nshell: (bash|zsh|ash)\nrequest: .+$" % r["os"], u): err("user text has another shape", r)
        if n == "test_regression":
            continue
        a = r["messages"][1]["content"]
        if not LINE.match(a): err("answer has another shape", r); continue
        cmd, safety = a.split("\n")[0][9:], a.split("\n")[1][8:]
        if (cmd == "none") != (safety == "none"): err("none does not match", r)
        size = sum(max(1, -(-len(w) // 4)) if w.isalpha() else len(w) if w.isdigit() else 1 for w in re.findall(r"[A-Za-z]+|\d+|[^\w\s]|_", u + a)) + 12
        longest = max(longest, size)
        if size > 250: err("longer than about 250 tokens", r)
        if cmd == "none": continue
        if cmd not in memo: memo[cmd] = guard.risk(cmd)
        if safety == "safe" and memo[cmd] and not re.search(r"http\.server|known_hosts", cmd): err("safe, but the app's guard calls it risky: " + memo[cmd], r)
        if safety == "safe" and policy.label(cmd) == "confirm": err("safe, but the policy says confirm", r)
        o = r["os"]
        if o in WRONG and not re.match(r"(sudo |doas )?(brew|dnf|rpm|zypper|apt|dpkg|pacman|yay|apk|npm|pip|flatpak)\b", cmd) and WRONG[o].search(re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: m.group(0) if "ago" in m.group(0) or m.group(0) == "''" else "Q", cmd)): err(f"command from another system on {o}", r)
        answers[(o, text.norm(req))].add(cmd)
for k, v in answers.items():
    if len(v) > 1: errors["one request, two answers"] += 1; bad["one request, two answers"].append(f"{k} {sorted(v)}")
# nothing from a test in train: exact, and ignoring small words and punctuation
loose = lambda s: " ".join(w for w in re.sub(r"[^\w./~:@-]+", " ", s.lower()).split() if w not in ("the", "a", "an", "my", "please", "how", "do", "i", "to", "can", "you", "me"))
tr = {text.norm(r["messages"][0]["content"].split("request: ", 1)[-1]) for r in files["train"]}
trl = {loose(x) for x in tr}
for n, rows in files.items():
    if n.startswith(("test", "valid")):
        q = [r["messages"][0]["content"].split("request: ", 1)[-1] for r in rows]
        same = sum(text.norm(x) in tr for x in q)
        if same: errors[f"{n}: request also in train"] += same
        notes[f"{n}: same as a train request apart from small words"] = sum(loose(x) in trl for x in q)
tasks = {n: {r["task"] for r in rows} for n, rows in files.items()}
leak = [t for n in ("test", "test_tldr") if n in tasks for t in tasks[n] & tasks["train"] if not t.startswith(("pm.", "svc.", "fw.", "refusal.", "identity.", "adm.", "tldr")) or n == "test_tldr"]
leak = [t for t in leak if t not in {r["task"] for r in files.get("test", []) if r["kind"] in ("unknown_system", "unknown_tool")}]
if leak: errors["held-out task also in train"] += len(leak); bad["held-out task also in train"] = leak[:8]
cm = {n: {r["messages"][1]["content"].split("\n")[0] for r in rows if len(r["messages"]) > 1} for n, rows in files.items()}
notes["share of test commands that occur word for word in train"] = {n: round(len(cm[n] & cm["train"]) / max(1, len(cm[n])), 3) for n in cm if n.startswith("test") and cm[n]}
notes["longest row, about"] = f"{longest} tokens"
print(json.dumps(notes, indent=1))
for k, v in errors.most_common():
    print("ERROR", v, k); [print("      ", x) for x in bad[k]]
print("rules broken:", sum(errors.values()))
sys.exit(1 if errors else 0)
