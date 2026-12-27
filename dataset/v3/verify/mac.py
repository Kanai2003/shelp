"""Static checks for the macOS commands (no Mac was available): zsh syntax, then every option against Apple's published man pages.

    python3 verify/mac.py DIR REF_DIR...      REF_DIR = clones of Apple's file_cmds, text_cmds, shell_cmds, adv_cmds ... and the tldr pages
Prints options that neither a man page nor a tldr page for macOS mentions. Those need a person to look at them.
"""
import collections, json, re, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from v3lib import v2
from lib.cmdparse import BUILTINS, WRAPPERS, _tokens, segments
D = Path(sys.argv[1]); refs = [Path(p) for p in sys.argv[2:]]
items = json.loads((D / "mac.json").read_text())
man, tldr = collections.defaultdict(str), collections.defaultdict(str)
for r in refs:
    for p in r.rglob("*"):
        if re.search(r"\.[18]$", p.name) and p.is_file(): man[p.name[:-2]] += p.read_text(errors="replace")
        elif p.suffix == ".md" and p.parent.name in ("osx", "common"): tldr[p.stem.split("-")[0]] += p.read_text(errors="replace"); tldr[p.stem] += p.read_text(errors="replace")
flags = {}
def known(prog):
    if prog not in flags:
        t = man.get(prog, "").replace("\\-", "-"); s = set()
        for m in re.findall(r"Fl\s+(?:Fl\s+)?([\w@%,#?.-]+)", t): s.add(m); s |= set(m)
        s |= set(re.findall(r"[\s\[(|]--?([\w-]+)", t + tldr.get(prog, ""))) ; s |= {c for m in re.findall(r"[\s\[(|]-(\w+)", t) if len(m) < 9 for c in m}
        s |= set(re.findall(r"(?:Ic|It|Cm)\s+(?:Fl\s+|-)?([\w-]+)", t))
        flags[prog] = s if t or prog in tldr else None
    return flags[prog]
def syntax_errors():
    """zsh -n on every command, inside the Linux test image."""
    d = D / f"mac-{int(time.time())}"; d.mkdir()
    for i, x in enumerate(items): (d / f"{i}.zsh").write_text(x["cmd"] + "\n")
    r = subprocess.run(["docker", "run", "--rm", "--network", "none", "-v", f"{d}:/in:ro", IMAGE, "sh", "-c", "cd /in; for f in *.zsh; do zsh -f -n $f >/dev/null 2>&1 || echo $f; done"], capture_output=True, text=True)
    return {int(f.split(".")[0]) for f in r.stdout.split()}
IMAGE = "shelp-v3:linux"
broken = syntax_errors()
bad_syntax, odd, nodoc, okd = [], [], collections.Counter(), 0
for n, x in enumerate(items):
    if n in broken: bad_syntax.append((x["used"][0], x["cmd"]))
    for seg in segments(re.sub(r"'[^']*'|\"[^\"]*\"", "Q", x["cmd"])):
        toks = _tokens(seg)
        while toks and (toks[0] in WRAPPERS or "=" in toks[0]):
            toks = toks[1:]
            while toks and toks[0].startswith("-"): toks = toks[1:]
        if not toks or toks[0] in BUILTINS: continue
        prog = toks[0].rsplit("/", 1)[-1]; k = known(prog)
        if k is None: nodoc[prog] += 1; continue
        for t in toks[1:]:
            if not re.match(r"^--?[A-Za-z]", t): continue
            w = re.split(r"[=:]", t.lstrip("-"))[0]
            if w in k or (not t.startswith("--") and all(c in k for c in re.sub(r"\d.*", "", w))): okd += 1
            else: odd.append((x["used"][0], x["cmd"], t))
print(len(items), "commands;", len(bad_syntax), "with a syntax error;", okd, "options found in the docs;", len(odd), "not found")
for b in bad_syntax: print("SYNTAX", b)
for o in odd: print("OPTION", o[0][0], o[0][2], "|", o[1][:120], "|", o[2])
print("no page for:", dict(nodoc.most_common(60)))
