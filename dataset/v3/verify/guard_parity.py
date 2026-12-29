"""Compare the v3 labels with the app's guard (app/src/guard.rs), by running the guard's own patterns.

    python3 verify/guard_parity.py [path to guard.rs]

Prints commands the guard calls risky and v3 calls safe (must be none), and the risky v3 commands the app's guard does not know.
"""
import re, sys, json
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from v3lib import policy
from v3lib.v2 import V2

RAW = r'r"((?:[^"])*)"|r#"(.*?)"#|"((?:[^"\\]|\\.)*)"'


class Guard:
    def __init__(self, path):
        src = Path(path).read_text().split("#[cfg(test)]")[0]
        self.runs = next(a or b for a, b in re.findall(r'const RUNS: &str\s*=\s*(?:r"([^"]*)"|r#"(.*?)"#)', src, re.S))
        self.rules = []
        for name in ("MARKERS", "MORE"):
            body = re.search(rf"const {name}: &\[.*?\] = &\[(.*?)\n\];", src, re.S).group(1)
            body = re.sub(r"^\s*//.*$", "", body, flags=re.M)
            # every tuple starts with its pattern; the reason is the last string
            depth, start, instr = 0, None, None
            i = 0
            while i < len(body):
                m = re.compile(r'r#"(.*?)"#|r"([^"]*)"|"((?:[^"\\]|\\.)*)"', re.S).match(body, i)
                if m:
                    if depth and start is None:
                        start = m.group(1) or m.group(2) or m.group(3)
                    last = m.group(0).strip('r#"')
                    i = m.end(); continue
                c = body[i]
                if c in "([":
                    depth += 1
                    if depth == 1: start = None
                elif c in ")]":
                    depth -= 1
                    if depth == 0 and start: self.rules.append((re.compile(start.replace("@", self.runs)), last))
                i += 1

    def risk(self, cmd):
        forms = [cmd]
        if "git -" in cmd:
            forms.append(re.sub(r"\bgit(\s+(-[Cc]\s+\S+|--(git-dir|work-tree)[= ]\S+|--no-pager))+", "git", cmd))
        if re.search(r"\b((ba|z|da)?sh|su)\s(.*\s)?-\w*c\b|\b(ssh|eval|exec|parallel|watch|xargs)\s", cmd):
            forms.append(re.sub(r"['\"]", ";", cmd))
        if policy._DRY.search(policy._QUOTED.sub("Q", cmd)):
            return None
        for f in forms:
            for rx, why in self.rules:
                if rx.search(f):
                    return why
            if policy.replaces_a_file(f):
                return "can replace a file"
        return None


if __name__ == "__main__":
    from v3lib.tasks import all_tasks
    from v3lib.fill import samples
    g = Guard(sys.argv[1] if len(sys.argv) > 1 else V2.parent.parent / "app" / "src" / "guard.rs")
    print(len(g.rules), "guard patterns")
    low, unknown = defaultdict(set), defaultdict(set)
    for t in all_tasks():
        for o in t["cmds"]:
            for _, c, _ in samples(t, o, 2):
                a, b = policy.label(c, t["safety"]), g.risk(c)
                if a == "safe" and b: low[b].add((t["id"], c))
                if a == "confirm" and not b: unknown[re.sub(r"\s.*", "", re.sub(r"^(sudo|doas) ", "", c))].add((t["id"], c))
    print("guard says risky, v3 says safe:", sum(map(len, low.values())))
    for w, cs in low.items():
        print("  ", w); [print("      ", *x) for x in sorted(cs)[:12]]
    print("v3 says confirm, the guard does not know:", sum(map(len, unknown.values())))
    for w, cs in sorted(unknown.items(), key=lambda x: -len(x[1])):
        print("  ", w, len(cs), "|", " ; ".join(c for _, c in sorted(cs)[:3])[:200])
