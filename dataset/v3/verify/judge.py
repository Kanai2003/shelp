"""Read the results of verify/run.py and list what the system refused -> verify/failures.json

    python3 verify/judge.py DIR... [-v]
A command counts as refused when the tool itself rejects an option, a subcommand or the way it is written.
Missing sample files, no network, no display, no running service or a tool that is not installed are not refusals.
"""
import collections, json, re, sys
from pathlib import Path
DIRS = [Path(x) for x in sys.argv[1:] if x != "-v"]; HERE = Path(__file__).resolve().parent
REFUSED = re.compile(r"(unrecogni[sz]ed|invalid|unknown|illegal|bad|unexpected) (option|flag|argument|subcommand|command|operation|predicate|suffix|expression|key=value|directive)|option requires an argument|requires at (least|most)|requires exactly|"
                     r"not a git command|no such (sub)?command|syntax error|flag provided but not defined|unknown shorthand|unknown flag|flag needs an argument|invalid choice|multi-call binary|option not supported|"
                     r"invalid reference format|Invalid operation|Invalid flag|invalid mode|extra operand|missing operand|unrecognized arguments|bad usage|ambiguous option|mutually exclusive|cannot be used with|Unknown (option|command|property|verb)|"
                     r"invalid date|invalid format|too many arguments|Too many arguments|conflicting|invalid (number|argument) .* (for|to)|^usage:|\nusage:", re.I)
# newer than the image, an add-on that is part of the normal install elsewhere, or a sample file the tool cannot read
KNOWN = re.compile(r"docker buildx|cargo (fmt|clippy|info)|zip -er|pdfunite|pdftotext|wget --mirror|gh auth refresh|docker compose start --wait|git cherry -v$|docker (stop|rm|kill) \$\(docker|config-manager --set-disabled|ufw insert 1")
FINE = re.compile(r"docker: unknown command: docker buildx|docker buildx|cargo (fmt|clippy|info|add|remove)|yarn|invalid argument \"/|unknown (user|group|host)|Unknown PCM|ambiguous argument|unknown revision|Unknown host|bad (object|revision|interpreter)|invalid (reference|magic|input|metadata|upstream|user|group)|"
                  r"Invalid (data|bus|unit|cross|DNS)|exec format|unknown type name|Invalid argument$|npm (ERR|error)|Clean install|could not be found|not found in|valid executable found", re.I)
fails, seen = collections.defaultdict(set), collections.Counter()
for p in sorted(q for D in DIRS for q in D.glob("*.out.json")):
    env = p.name.split(".")[0]
    for x in json.loads(p.read_text()):
        seen[env] += 1
        if x["r"] in ("0", "137", "lost"):
            continue
        e = (x["e"].strip() or x["o"])
        if x["r"] == "127":
            seen[env + ": tool not installed there"] += 1
            continue
        m = REFUSED.search(e)
        if m and not KNOWN.search(x["tpl"]) and not FINE.search(e) and not (env != "alpine" and re.match(r"(sudo )?n?cal\b", x["tpl"])):
            fails[env].add(x["tpl"])
            if "-v" in sys.argv:
                print(env, x["used"][0][2], x["used"][0][0], "|", x["cmd"][:110], "|", e[max(0, m.start() - 50):m.end() + 40].replace("\n", " / "))
print(dict(seen), {k: len(v) for k, v in fails.items()})
(HERE / "failures.json").write_text(json.dumps({k: sorted(v) for k, v in fails.items()}, indent=0, ensure_ascii=False) + "\n")
