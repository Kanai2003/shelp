"""Combined requests: one sentence with several conditions, one command built from the same parts.

Small models copy whole commands they have seen. These grammars make thousands of requests where the only way
to be right is to turn each part of the sentence into its flag ("pdf files over 20 MB in ~/Downloads from the
last week"). Every grammar gives (structure, request, {system: command}, explanation, also-correct commands).
The structure (which parts are combined) is the family, so test structures are never trained.

Differences that are real, checked on the systems: BusyBox find has no M/G size units, its grep no --include,
its date no "3 days ago"; macOS uses BSD flags (date -v, sed -i '', stat -f); GNU find rounds sizes up, so
"smaller than 2 MB" needs kilobytes there.
"""
import re

GNU = ("debian", "arch", "fedora", "opensuse", "linux")
ALL = GNU + ("alpine", "macos")
DIRS = [".", "~/Downloads", "~/Documents", "/var/log", "src", "~/Pictures", "projects", "/srv/data", "backup", "logs", "/tmp", "~/Desktop", "/home", "data", "/etc", "~/Videos", "/opt", "website"]
EXTS = ["pdf", "log", "jpg", "png", "mp4", "py", "js", "txt", "csv", "json", "zip", "md", "mp3", "html", "iso", "sql", "ts", "yaml", "xml", "docx", "conf", "sh", "go", "rs", "gz", "tmp", "bak"]
KIND = {"pdf": ["pdfs", "pdf files"], "log": ["log files", "logs"], "jpg": ["jpg images", "jpgs", "jpeg photos"][:2], "png": ["png images", "pngs"], "mp4": ["mp4 videos", "mp4s"], "py": ["python files", ".py files"],
        "js": ["javascript files", ".js files"], "txt": ["text files", "txt files"], "csv": ["csv files", "csvs"], "json": ["json files"], "zip": ["zip files", "zips"], "md": ["markdown files", ".md files"], "mp3": ["mp3s", "mp3 files"],
        "sh": ["shell scripts", ".sh files"], "sql": ["sql dumps", ".sql files"], "ts": ["typescript files", ".ts files"], "go": ["go files", ".go files"], "rs": ["rust files", ".rs files"]}
WORDS = ["TODO", "error", "timeout", "password", "FIXME", "localhost", "deprecated", "import", "failed", "user_id", "WARN", "connection refused", "api_key", "404", "NullPointerException"]
FILES = ["app.log", "server.log", "notes.txt", "data.csv", "users.csv", "access.log", "config.yaml", "main.py", "todo.txt", "output.txt", "sales.csv", "README.md", "error.log", "orders.csv", "index.html"]
CSVS = ["users.csv", "sales.csv", "orders.csv", "data.csv", "export.csv", "report.csv"]


def q(s):
    return "'" + s.replace("'", "'\\''") + "'"


def place(d, r):
    if d == ".":
        return r.choice(["", "", " here", " in this folder", " in the current directory", " under this folder"])
    return r.choice([f" in {d}", f" under {d}", f" inside {d}", f" in the {d} folder" if "/" not in d else f" in {d}"])


def kind(e, r):
    return r.choice(KIND.get(e, [f".{e} files", f"{e} files"]) + [f".{e} files", f"files ending in .{e}"])


def every(cmd, **over):
    out = {o: cmd for o in ALL}
    for k, v in over.items():
        for o in {"gnu": GNU, "alpine": ("alpine",), "macos": ("macos",), "systemd": GNU}[k]:
            out[o] = v
    return {o: c for o, c in out.items() if c}


# ---------------------------------------------------------------------------------------------------- find
SIZES = [("1", "k"), ("10", "k"), ("100", "k"), ("500", "k"), ("1", "M"), ("2", "M"), ("5", "M"), ("10", "M"), ("20", "M"), ("25", "M"), ("50", "M"), ("100", "M"), ("200", "M"), ("250", "M"), ("500", "M"), ("1", "G"), ("2", "G"), ("5", "G"), ("10", "G")]
UN = {"k": ["kb", "KB", "k", "kilobytes"], "M": ["mb", "MB", "M", " megabytes", " MB", " mb"], "G": ["gb", "GB", "G", " gigabytes", " GB", " gb"]}


def kb(n, u):
    return str(int(n) * {"k": 1, "M": 1024, "G": 1024 * 1024}[u]) + "k"


def gnu_under(n, u):
    """GNU find rounds file sizes up to the unit, so "-size -1G" finds only empty files: use a smaller unit below 100."""
    if int(n) >= 100:
        return f"{n}{u}"
    return f"{int(n) * 1024}" + {"k": "c", "M": "k", "G": "M"}[u]


def g_find(r):
    d = r.choice(DIRS)
    parts, req, ex = [], [], []
    feats = set()
    target = "f"
    e = None
    w = r.random()
    if w < 0.55:
        e = r.choice(EXTS); feats.add("ext"); noun = kind(e, r); en = f"{e} files"
    elif w < 0.72:
        nm = r.choice(["backup", "invoice", "test", "report", "2024", "draft", "config", "old", "copy"]); feats.add("name")
        noun = r.choice([f"files with {nm} in the name", f"files whose name contains {nm}", f"files named something like {nm}"]); en = f"files with {nm} in their name"
    elif w < 0.84:
        target = "d"; feats.add("dirs"); noun = r.choice(["folders", "directories"]); en = "folders"
    else:
        feats.add("any"); noun = "files"; en = "files"
    name = f" -name '*.{e}'" if e else f" -name '*{nm}*'" if "name" in feats else ""
    size = {}
    if target == "f" and r.random() < 0.5:
        n, u = r.choice(SIZES); un = r.choice(UN[u]); sz = f"{n}{un}"
        if r.random() < 0.68:
            feats.add("over"); req.append(r.choice([f"bigger than {sz}", f"larger than {sz}", f"over {sz}", f"above {sz}", f"more than {sz}", f"that take more than {sz}"]))
            size = {"gnu": f" -size +{n}{u}", "macos": f" -size +{n}{u}", "alpine": f" -size +{kb(n, u)}"}; ex.append(f"larger than {n} {'KB' if u == 'k' else u + 'B'}")
        else:
            feats.add("under"); req.append(r.choice([f"smaller than {sz}", f"under {sz}", f"below {sz}", f"less than {sz}"]))
            size = {"gnu": f" -size -{gnu_under(n, u)}", "macos": f" -size -{n}{u}", "alpine": f" -size -{kb(n, u)}"}; ex.append(f"smaller than {n} {'KB' if u == 'k' else u + 'B'}")
    tm = ""
    if r.random() < 0.5 or not (size or e):
        c = r.random()
        if c < 0.42:
            n = r.choice(["2", "3", "5", "7", "10", "14", "30", "60", "90"]); feats.add("newer")
            t = {"7": ["the last week", "the past week", "the last 7 days"], "14": ["the last two weeks", "the last 14 days"], "30": ["the last month", "the last 30 days"]}.get(n, [f"the last {n} days", f"the past {n} days"])
            req.append(r.choice(["changed in ", "modified in ", "from ", "edited within "]) + r.choice(t)); tm = f" -mtime -{n}"; ex.append(f"changed in the last {n} days")
        elif c < 0.52:
            feats.add("newer"); req.append(r.choice(["changed today", "from the last 24 hours", "modified in the last day"])); tm = " -mtime -1"; ex.append("changed in the last 24 hours")
        elif c < 0.68:
            n = r.choice(["5", "10", "15", "30", "60", "90", "120"]); feats.add("mins")
            t = {"60": ["the last hour", "the past 60 minutes"], "120": ["the last two hours", "the last 120 minutes"]}.get(n, [f"the last {n} minutes", f"the past {n} min"])
            req.append(r.choice(["changed in ", "modified in ", "touched in "]) + r.choice(t)); tm = f" -mmin -{n}"; ex.append(f"changed in the last {n} minutes")
        else:
            n = r.choice(["7", "14", "30", "60", "90", "180", "365"]); feats.add("older")
            t = {"7": ["a week", "7 days"], "14": ["two weeks", "14 days"], "30": ["a month", "30 days"], "365": ["a year", "365 days"], "180": ["six months", "180 days"], "90": ["three months", "90 days"]}.get(n, [f"{n} days"])
            req.append(r.choice([f"older than {r.choice(t)}", f"not modified for {r.choice(t)}", f"untouched for {r.choice(t)}"])); tm = f" -mtime +{n}"; ex.append(f"unchanged for over {n} days")
    if r.random() < 0.12 and target == "f" and not size:
        feats.add("empty"); noun = "empty " + noun; en = "empty " + en; tm += " -empty"
    dep = ""
    if r.random() < 0.12:
        feats.add("depth"); dep = " -maxdepth 1"; req.append(r.choice(["without subfolders", "not in subfolders", "only at the top level"])); ex.append("not in subfolders")
    r.shuffle(req)
    a = r.random(); act_changes = a >= 0.72
    if target == "d": dep = " -mindepth 1" + dep
    if act_changes and d.startswith(("/etc", "/home", "/opt")): d = r.choice(["~/Downloads", "/tmp", "logs", "backup", "/srv/data"])
    base = lambda o: f"find {d}{dep} -type {target}{name}{size.get(o, '')}{tm}"
    os_of = lambda o: "alpine" if o == "alpine" else "macos" if o == "macos" else "gnu"
    tail, act, safety, exv = "", "list", "safe", "Lists"
    lead = r.choice(["find ", "find all ", "list ", "show me ", "which ", "show ", "search for ", "look for ", "", "locate all "])
    if a < 0.56:
        pass
    elif a < 0.72:
        act, tail, lead, exv = "count", " | wc -l", r.choice(["count ", "how many ", "count the ", "number of "]), "Counts"
    elif a < 0.88:
        act, tail, lead, exv, safety = "delete", " -delete" if target == "f" else " -prune -exec rm -rf {} +", r.choice(["delete ", "remove ", "delete all ", "get rid of ", "clean up "]), "Deletes", "confirm"
    elif target == "f":
        if r.random() < 0.5:
            to = r.choice(["archive/", "/mnt/backup/", "~/old/", "sorted/"]); act, exv, safety = "move", "Moves", "confirm"; lead = r.choice(["move ", "move all "])
            tail = f" -exec mv {{}} {to} \\;"; req.append(f"to {to.rstrip('/')}"); ex.append(f"to {to}")
        else:
            act, lead, exv = "total", r.choice(["total size of ", "how much space do i use for ", "combined size of "]), "Shows the total size of"; tail = {"gnu": " -exec du -ch {} + | tail -n 1"}["gnu"]
    feats.add(act)
    loc = place(d, r)
    body = " ".join(req)
    if act == "move":
        request = f"{lead}{noun}{loc} {body}"
    elif r.random() < 0.6:
        request = f"{lead}{noun} {body}{loc}"
    else:
        request = f"{lead}{noun}{loc} {body}"
    if lead == "which ":
        request = f"which {noun}{loc} are {body}" if not body.startswith(("changed", "modified", "from", "that")) and body and not re.search(r"from|that|not in|without|only", body) else f"which {noun}{loc} {body}"
    if lead == "how many ":
        request = r.choice([f"how many {noun} {body} are there{loc}", f"how many {noun}{loc} {body}"])
    cmds = {o: base(os_of(o)) + tail for o in ALL}
    expl = f"{exv} {en}{'' if d == '.' else ' in ' + d}{' ' + ', '.join(ex) if ex else ''}."
    if d == ".":
        expl = expl[:-1] + (" in this folder." if act != "move" else ".")
    return "find:" + "+".join(sorted(feats)), request, cmds, expl, safety, {}


# ---------------------------------------------------------------------------------------------------- grep
def g_grep(r):
    w = r.choice(WORDS); f = r.choice(FILES); feats = set()
    rec = r.random() < 0.5
    fl, req, ex = "", [], []
    if rec:
        d = r.choice(DIRS); feats.add("rec")
    if r.random() < 0.4: feats.add("i"); fl += "i"; req.append(r.choice(["ignoring case", "case insensitive", "no matter upper or lower case"])); ex.append("ignoring case")
    if r.random() < 0.15: feats.add("w"); fl += "w"; req.append(r.choice(["as a whole word", "whole word only"])); ex.append("as a whole word")
    out = r.choice(["lines", "lines", "count", "files", "context", "not"] if not rec else ["lines", "lines", "files", "context"])
    feats.add(out)
    inc, incw = "", ""
    if rec and r.random() < 0.45:
        e = r.choice(["py", "js", "ts", "md", "log", "yaml", "go", "java", "conf", "html"]); feats.add("inc"); inc = f" --include='*.{e}'"; incw = r.choice([f" in {KIND[e][0] if e in KIND else '.' + e + ' files'}", f" in .{e} files", f", only .{e} files"])
    excl = ""
    if rec and r.random() < 0.2 and not inc:
        x = r.choice(["node_modules", ".git", "vendor", "dist", "venv"]); feats.add("excl"); excl = f" --exclude-dir={x}"; req.append(r.choice([f"skipping {x}", f"but not in {x}", f"except {x}"])); ex.append(f"skipping {x}")
    lead = r.choice(["search for ", "find ", "grep for ", "look for ", "show lines with ", "find lines containing "])
    long = ""
    if out == "count":
        fl += "c"; lead = r.choice(["count the lines with ", "how many lines contain ", "how often does a line have "]); exv = f"Counts the lines with {w}"
    elif out == "files":
        fl += "l"; lead = r.choice(["which files contain ", "list files that mention ", "files containing ", "only the names of files with "]); exv = f"Lists the files that contain {w}"
    elif out == "context":
        n = r.choice(["2", "3", "5", "10"]); long = f" -C {n}"; req.append(r.choice([f"with {n} lines around it", f"and {n} lines of context"])); exv = f"Shows lines with {w} and {n} lines around them"
    elif out == "not":
        fl += "v"; lead = r.choice(["show lines without ", "every line that does not contain ", "lines not containing "]); exv = f"Shows the lines without {w}"
    else:
        exv = f"Shows the lines with {w}"
    if rec and out != "files" : fl += "n"
    if rec: fl = "r" + fl
    fl = "".join(sorted(fl, key="rinwclv".index))
    pw = q(w) if not re.fullmatch(r"\w+", w) or r.random() < 2 else w
    if rec:
        c = f"grep -{fl}{long}{inc}{excl} {pw} {d}"
        request = f"{lead}{w}{incw}{place(d, r)} {' '.join(req)}"
        cmds = every(c)
        if inc:
            e2 = re.search(r"\*\.\w+", inc).group(0); f2 = "".join(x for x in fl if x != "r"); f2 += "H" if out != "files" else ""
            cmds["alpine"] = f"find {d} -type f -name '{e2}' -exec grep -{f2}{long} {pw} {{}} +"
        elif excl:
            cmds.pop("alpine")
        expl = f"{exv}{' ' + ', '.join(ex) if ex else ''} under {'this folder' if d == '.' else d}{incw if incw.startswith(' in') else ''}."
    else:
        c = f"grep {'-' + fl + ' ' if fl else ''}{long.strip() + ' ' if long else ''}{pw} {f}"
        request = f"{lead}{w} in {f} {' '.join(req)}"
        if out == "count" and lead.startswith("how often"): request = f"how often does a line in {f} have {w} {' '.join(req)}"
        cmds = every(c); expl = f"{exv} in {f}{', ' + ', '.join(ex) if ex else ''}."
    return "grep:" + "+".join(sorted(feats)), request, cmds, expl, "safe", {}


# ---------------------------------------------------------------------------------------------------- tar / zip
FMT = {"gz": ("z", "tar.gz", ["tar.gz", "gzipped tarball", "tgz"]), "xz": ("J", "tar.xz", ["tar.xz", "xz tarball"]), "bz2": ("j", "tar.bz2", ["tar.bz2", "bzip2 tarball"]), "tar": ("", "tar", ["tar", "plain tar archive"])}
def g_tar(r):
    fm = r.choice(["gz", "gz", "gz", "xz", "bz2", "tar"]); fl, ext, names = FMT[fm]
    d = r.choice(["src", "photos", "project", "website", "docs", "data", "config", "music", "build", "app"]); feats = {fm}
    a = r.choice(["create", "create", "extract", "extract", "list", "one"])
    feats.add(a)
    if a == "create":
        arc = r.choice([d, "backup", "archive", d + "-old"]) + "." + ext; ex, xr = "", ""
        if r.random() < 0.5:
            x = r.choice(["node_modules", ".git", "*.log", "cache", "*.tmp", "venv"]); feats.add("excl"); ex = f" --exclude={q(x) if '*' in x else x}"; xr = r.choice([f" without {x}", f" but leave out {x}", f" excluding {x}"])
        two = ""
        if r.random() < 0.25 and not ex: two = r.choice(["notes.txt", "assets", "README.md"]); feats.add("two")
        what = f"{d} and {two}" if two else d
        request = r.choice([f"make a {names[0]} of {what} called {arc}{xr}", f"pack {what} into {arc}{xr}", f"compress {what} to {arc}{xr}", f"archive {what} as {arc}{xr}", f"create {arc} from {what}{xr}"])
        c = f"tar -c{fl}f {arc}{ex} {d}{' ' + two if two else ''}"; expl = f"Packs {what} into {arc}{xr.replace(' but leave out', ', leaving out').replace(' excluding', ' without') if xr else ''}."
    else:
        arc = r.choice(["backup", "release", "source", "data", "site", "logs"]) + "." + ext
        if a == "list":
            request = r.choice([f"what is inside {arc}", f"list the contents of {arc}", f"show the files in {arc} without extracting", f"peek into {arc}"]); c = f"tar -t{fl}f {arc}"; expl = f"Lists the files in {arc} without unpacking it."
        elif a == "one":
            f = r.choice(["config.yaml", "docs/readme.md", "etc/hosts", "app/main.py"]); request = r.choice([f"extract only {f} from {arc}", f"get just {f} out of {arc}", f"unpack a single file {f} from {arc}"]); c = f"tar -x{fl}f {arc} {f}"; expl = f"Unpacks only {f} from {arc}."
        else:
            to, st, tr = "", "", ""
            if r.random() < 0.6: t = r.choice(["/opt/app", "restore", "/tmp/out", "~/projects"]); feats.add("to"); to = f" -C {t}"; tr = r.choice([f" into {t}", f" to {t}"])
            if r.random() < 0.3: feats.add("strip"); st = " --strip-components=1"; tr += r.choice([" without the top folder", ", dropping the top level folder"])
            request = r.choice(["extract ", "unpack ", "untar ", "decompress "]) + arc + tr; c = f"tar -x{fl}f {arc}{st}{to}"; expl = f"Unpacks {arc}{' into ' + t if to else ''}{' without its top folder' if st else ''}."
    return "tar:" + "+".join(sorted(feats)), request, every(c), expl, "safe", {}


# ---------------------------------------------------------------------------------------------------- du / ls
def g_du(r):
    d = r.choice(DIRS); n = r.choice(["3", "5", "10", "15", "20"]); w = r.choice(["folders", "files", "each", "ls"])
    if w == "folders":
        req = r.choice([f"{n} largest folders{place(d, r)}", f"which {n} folders{place(d, r)} are the biggest", f"top {n} directories by size{place(d, r)}", f"show the {n} folders using the most space{place(d, r)}"])
        c = f"du -h -d 1 {d} | sort -rh | head -n {n}"; return "du:folders", req, every(c), f"Lists the {n} largest folders{' here' if d == '.' else ' in ' + d}.", "safe", {}
    if w == "files":
        req = r.choice([f"{n} largest files{place(d, r)}", f"top {n} biggest files{place(d, r)}", f"what are the {n} biggest files{place(d, r)}", f"list the {n} files that take the most space{place(d, r)}"])
        g = f"find {d} -type f -exec du -h {{}} + | sort -rh | head -n {n}"; return "du:files", req, every(g), f"Lists the {n} largest files{' under this folder' if d == '.' else ' under ' + d}.", "safe", {}
    if w == "each":
        req = r.choice([f"size of every folder{place(d, r)} sorted", f"how big is each folder{place(d, r)}, largest first", f"disk usage per folder{place(d, r)}, biggest first"])
        return "du:each", req, every(f"du -h -d 1 {d} | sort -rh"), f"Shows the size of each folder{' here' if d == '.' else ' in ' + d}, largest first.", "safe", {}
    key, kw, ke = r.choice([("S", ["by size", "largest first", "biggest first"], "largest first"), ("t", ["by date", "newest first", "by modification time"], "newest first")])
    rev = r.random() < 0.4
    if rev: kw, ke = (["smallest first", "by size ascending"], "smallest first") if key == "S" else (["oldest first", "with the oldest at the top"], "oldest first")
    hid = r.random() < 0.35; feats = [key] + (["r"] if rev else []) + (["a"] if hid else [])
    c = f"ls -l{'A' if hid else ''}h{key}{'r' if rev else ''}{'' if d == '.' else ' ' + d}"
    req = r.choice(["list files", "show files", "ls", "list everything", "show what is"]) + place(d, r) + " " + r.choice(kw) + (r.choice([" including hidden ones", " with hidden files"]) if hid else "")
    return "ls:" + "+".join(feats), req, every(c), f"Lists files{' here' if d == '.' else ' in ' + d}, {ke}{', with hidden ones' if hid else ''}.", "safe", {}


# ---------------------------------------------------------------------------------------------------- git log
def g_git(r):
    feats, fl, bits = set(), [], []
    if r.random() < 0.45: n = r.choice(["3", "5", "10", "20", "50"]); feats.add("n"); fl.append(f"-n {n}"); lead = r.choice([f"last {n} commits", f"show the last {n} commits", f"the {n} most recent commits"])
    else: lead = r.choice(["show commits", "list commits", "git log", "commits"])
    if r.random() < 0.45: a = r.choice(["alice", "Sam Lee", "bob", "Maria", "jordan@example.com"]); feats.add("author"); fl.append(f"--author={q(a) if ' ' in a else a}"); bits.append(r.choice([f"by {a}", f"from author {a}", f"written by {a}"]))
    if r.random() < 0.45:
        s, t = r.choice([("yesterday", "since yesterday"), ("2 weeks ago", "from the last two weeks"), ("1 week ago", "from the last week"), ("3 days ago", "from the last 3 days"), ("1 month ago", "from the past month"), ("2024-01-01", "since 2024-01-01"), ("2025-06-01", "after 2025-06-01")]); feats.add("since"); fl.append(f"--since={q(s) if ' ' in s else s}"); bits.append(t)
    if r.random() < 0.25: g = r.choice(["login", "fix", "refactor", "typo", "api"]); feats.add("grep"); fl.append(f"--grep={g}"); bits.append(r.choice([f"with {g} in the message", f"whose message mentions {g}"]))
    p, pr = "", ""
    if r.random() < 0.35: p = r.choice(["src/app.js", "README.md", "main.py", "lib/", "package.json"]); feats.add("path"); pr = r.choice([f"that touched {p}", f"for {p}", f"that changed {p}"]); bits.append(pr)
    if r.random() < 0.25: feats.add("stat"); fl.append("--stat"); bits.append(r.choice(["with the changed files", "and which files changed"]))
    if not feats - {"stat"}: feats.add("n"); fl.insert(0, "-n 5"); lead = "last 5 commits"
    r.shuffle(bits)
    c = "git log --oneline " + " ".join(fl) + (f" -- {p}" if p else "")
    ex = "Lists " + ("the last " + re.search(r"-n (\d+)", c).group(1) + " " if "-n " in c else "") + "commits" + "".join(" " + b for b in bits if not b.startswith(("with the changed", "and which"))) + (" with changed files" if "stat" in feats else "") + "."
    return "gitlog:" + "+".join(sorted(feats)), f"{lead} {' '.join(bits)}", every(c), ex, "safe", {}


# ---------------------------------------------------------------------------------------------------- journalctl
def g_journal(r):
    feats, fl, bits = set(), [], []
    u = r.choice(["nginx", "docker", "sshd", "NetworkManager", "bluetooth", "postgresql", "caddy", "firewalld"])
    if r.random() < 0.7: feats.add("unit"); fl.append(f"-u {u}")
    if r.random() < 0.5:
        s, t = r.choice([("1 hour ago", "from the last hour"), ("today", "from today"), ("yesterday", "since yesterday"), ("30 min ago", "from the last 30 minutes"), ("2 days ago", "from the last two days"), ("09:00", "since 9 am")]); feats.add("since"); fl.append(f"--since {q(s) if ' ' in s else s}"); bits.append(t)
    if r.random() < 0.4: lv, lw = r.choice([("err", "errors"), ("warning", "warnings and errors"), ("crit", "critical messages")]); feats.add("p"); fl.append(f"-p {lv}")
    else: lw = "logs"
    if r.random() < 0.25 and "since" not in feats: b, bw = r.choice([("-b", "from this boot"), ("-b -1", "from the previous boot")]); feats.add("boot"); fl.append(b); bits.append(bw)
    if r.random() < 0.3 and "boot" not in feats: n = r.choice(["20", "50", "100", "200"]); feats.add("n"); fl.append(f"-n {n}"); bits.append(r.choice([f"last {n} lines", f"only {n} lines"]))
    if not fl: feats.add("p"); fl, lw = ["-p err"], "errors"
    who = f"{u} " if "unit" in feats else "system "
    req = r.choice(["show ", "", "get me ", "print "]) + r.choice([f"{who}{lw}", f"{lw} of {u}" if "unit" in feats else f"system {lw}"]) + " " + " ".join(bits)
    return "journal:" + "+".join(sorted(feats)), req, {o: ("journalctl " + " ".join(fl)).replace("-u sshd", "-u ssh" if o == "debian" else "-u sshd") for o in GNU if o != "linux"}, f"Shows {who if 'unit' in feats else 'system '}{lw}{' ' + ', '.join(bits) if bits else ''}.", "safe", {}


# ---------------------------------------------------------------------------------------------------- docker run
def g_docker(r):
    img = r.choice(["nginx", "postgres:16", "redis:7", "ubuntu", "node:20", "python:3.12", "mysql:8", "alpine", "httpd", "mongo:7", "grafana/grafana", "debian"]); base = img.split("/")[-1].split(":")[0]
    feats, fl, bits = set(), [], []
    inter = base in ("ubuntu", "node", "python", "alpine", "debian") and r.random() < 0.7
    if inter: feats.add("it"); fl.append("-it")
    else: feats.add("d"); fl.append("-d"); bits.append(r.choice(["in the background", "detached", ""]))
    if inter or r.random() < 0.15:
        feats.add("rm"); fl.append("--rm"); bits.append(r.choice(["and remove it afterwards", "and delete it when it stops", "that cleans up after itself"]))
    if r.random() < 0.45: nm = r.choice(["web", "db", "cache", "dev", "test", "api"]); feats.add("name"); fl.append(f"--name {nm}"); bits.append(r.choice([f"named {nm}", f"called {nm}"]))
    if not inter and r.random() < 0.7: h, c = r.choice(["8080", "3000", "5000", "8000", "5432", "9000", "80"]), {"nginx": "80", "httpd": "80", "postgres": "5432", "redis": "6379", "mysql": "3306", "mongo": "27017", "grafana": "3000"}.get(base, "8080"); feats.add("p"); fl.append(f"-p {h}:{c}"); bits.append(r.choice([f"with port {h} mapped to {c}", f"on port {h} (container port {c})", f"publishing {c} as {h}"]))
    if r.random() < 0.3: v, m = r.choice([("./data", "/data"), ("pgdata", "/var/lib/postgresql/data"), ("\"$PWD\"", "/app"), ("./html", "/usr/share/nginx/html")]); feats.add("v"); fl.append(f"-v {v}:{m}"); bits.append(r.choice([f"with {'this folder' if 'PWD' in v else v} mounted at {m}", f"mounting {'the current folder' if 'PWD' in v else v} to {m}"]))
    if r.random() < 0.25: k, val = r.choice([("NODE_ENV", "production"), ("TZ", "Asia/Kolkata"), ("DEBUG", "1"), ("PORT", "8080")]); feats.add("e"); fl.append(f"-e {k}={val}"); bits.append(f"with {k}={val}")
    if not inter and "rm" not in feats and r.random() < 0.25: feats.add("restart"); fl.append("--restart unless-stopped"); bits.append(r.choice(["that restarts by itself", "and restart it after reboots"]))
    bits = [b for b in bits if b]; r.shuffle(bits)
    tail = " bash" if inter and base in ("ubuntu", "debian") else " sh" if inter and base == "alpine" else ""
    req = r.choice([f"run {img} ", f"start a {img} container ", f"docker run {img} ", f"start {img} in docker "]) + ("interactively " if inter else "") + " ".join(bits)
    return "drun:" + "+".join(sorted(feats)), req, every(f"docker run {' '.join(fl)} {img}{tail}"), f"Starts {img} in {'an interactive' if inter else 'a background'} container{' named ' + nm if 'name' in feats else ''}.", "safe", {}


# ---------------------------------------------------------------------------------------------------- curl
def g_curl(r):
    u = r.choice(["https://api.example.com/users", "http://localhost:3000/health", "http://localhost:8080/api/items", "https://example.com/data.json", "https://httpbin.org/anything", "http://127.0.0.1:5000/login"])
    m = r.choice(["GET", "GET", "POST", "PUT", "DELETE", "PATCH"]); feats, fl, bits = {m}, [], []
    safety = "safe"
    if m != "GET": fl.append(f"-X {m}")
    if m in ("POST", "PUT", "PATCH"):
        if r.random() < 0.6: b = r.choice(['{"name":"test"}', '{"id":1,"active":true}', '{"email":"a@example.com"}']); feats.add("json"); fl += ["-H 'Content-Type: application/json'", f"-d '{b}'"]; bits.append(r.choice([f"with the json {b}", f"sending {b} as json"]))
        else: f = r.choice(["body.json", "payload.json", "user.json"]); feats.add("file"); fl += ["-H 'Content-Type: application/json'", f"-d @{f}"]; bits.append(r.choice([f"with the json in {f}", f"sending {f} as json"]))
    if m == "DELETE": safety = "confirm"
    if r.random() < 0.3: h, hv = r.choice([("Accept: application/json", "accept json"), ("X-Debug: 1", "the header X-Debug: 1"), ("Authorization: Bearer $TOKEN", "my bearer token")]); feats.add("hdr"); fl.append(f'-H "{h}"' if "$" in h else f"-H '{h}'"); bits.append(f"with {hv}" if "accept" not in hv else "asking for json")
    if r.random() < 0.3: feats.add("i"); fl.insert(0, "-i"); bits.append(r.choice(["and show the response headers", "including headers"]))
    elif r.random() < 0.3: o = r.choice(["response.json", "out.json", "result.txt"]); feats.add("o"); fl.append(f"-o {o}"); bits.append(r.choice([f"and save it to {o}", f"writing the answer to {o}"]))
    elif r.random() < 0.2 and m == "GET": feats.add("L"); fl.append("-L"); bits.append("following redirects")
    v = {"GET": ["get ", "fetch ", "send a GET request to ", "call "], "POST": ["post to ", "send a POST request to "], "PUT": ["send a PUT request to ", "put to "], "DELETE": ["send a DELETE request to "], "PATCH": ["send a PATCH request to "]}[m]
    return "curl:" + "+".join(sorted(feats)), f"{r.choice(v)}{u} {' '.join(bits)}", every(" ".join(["curl"] + fl + [u])), f"Sends a {m} request to {u}{' and saves the answer to ' + o if 'o' in feats else ''}.", safety, {}


# ---------------------------------------------------------------------------------------------------- ssh / scp / rsync
HOSTS = ["192.168.1.20", "web01.example.com", "10.0.0.5", "nas.local", "build.example.org", "203.0.113.10", "raspberrypi.local"]
def g_remote(r):
    h, u = r.choice(HOSTS), r.choice(["root", "alice", "deploy", "pi", "admin", "ubuntu"]); t = r.choice(["ssh", "ssh", "scp", "scp", "rsync", "rsync"]); feats = set(); at = f"{u}@{h}"; pt = r.choice(["2222", "2200", "8022"])
    if t == "ssh":
        fl, bits = [], []
        if r.random() < 0.5: feats.add("port"); fl.append(f"-p {pt}"); bits.append(f"on port {pt}")
        if r.random() < 0.35: k = r.choice(["~/.ssh/work", "~/.ssh/id_rsa", "~/keys/server.pem"]); feats.add("key"); fl.append(f"-i {k}"); bits.append(f"with the key {k}")
        c, cw = "", ""
        x = r.random()
        if x < 0.35: c = r.choice(["uptime", "df -h", "free -h", "ls -la /srv"]); feats.add("cmd"); cw = r.choice([f"run {c} on ", f"execute '{c}' on "])
        elif x < 0.6: l, p = r.choice([("8080", "80"), ("5433", "5432"), ("9000", "9000"), ("3307", "3306")]); feats.add("L"); fl.append(f"-N -L {l}:localhost:{p}"); bits.append(r.choice([f"and forward local port {l} to port {p} there", f"tunnelling port {p} to my port {l}"]))
        req = (f"{cw}{h} as {u} " if cw else r.choice([f"ssh to {h} as {u} ", f"log in to {h} as {u} ", f"connect to {at} "])) + " ".join(bits)
        if " -N" in " " + " ".join(fl) and cw: return g_remote(r)
        return "ssh:" + "+".join(sorted(feats) or ["plain"]), req, every(" ".join(["ssh"] + fl + [at] + ([q(c) if " " in c else c] if c else []))), f"{'Runs ' + c + ' on' if c else 'Connects to'} {h} as {u}{' on port ' + pt if 'port' in feats else ''}{' and forwards port ' + l if 'L' in feats else ''}.", "safe", {}
    up = r.random() < 0.5; feats.add("up" if up else "down"); isdir = r.random() < 0.5
    lo = r.choice(["dist", "photos", "site", "backup"]) if isdir else r.choice(["app.tar.gz", "notes.txt", "dump.sql", "config.yaml"]); rp = r.choice(["/var/www", "/home/" + u, "/srv/data", "/tmp"])
    feats.add("dir" if isdir else "file"); fl, bits = [], []
    if t == "scp":
        if isdir: fl.append("-r")
        if r.random() < 0.35: feats.add("port"); fl.append(f"-P {pt}"); bits.append(f"over port {pt}")
        if up: c, req = f"{lo} {at}:{rp}/", r.choice([f"copy {'the folder ' if isdir else ''}{lo} to {rp} on {h} as {u} ", f"upload {lo} to {at} into {rp} "])
        else: c, req = f"{at}:{rp}/{lo} .", r.choice([f"copy {rp}/{lo} from {h} to here as {u} ", f"download {'the folder ' if isdir else ''}{rp}/{lo} from {at} "])
        return "scp:" + "+".join(sorted(feats)), req + " ".join(bits), every(" ".join(["scp"] + fl + [c])), f"Copies {lo} {'to ' + rp + ' on' if up else 'from'} {h}{'' if up else ' to this folder'}.", "safe", {}
    lo = r.choice(["site", "photos", "projects", "backup"]); feats -= {"dir", "file"}; o = "-av"; safety = "safe"
    if r.random() < 0.3: feats.add("z"); o = "-avz"; bits.append("compressed")
    if r.random() < 0.3: feats.add("del"); fl.append("--delete"); bits.append(r.choice(["and delete files that are gone at the source", "and remove files the source no longer has"])); safety = "confirm"
    if r.random() < 0.35: x = r.choice(["node_modules", ".git", "*.log", "cache"]); feats.add("excl"); fl.append(f"--exclude={q(x) if '*' in x else x}"); bits.append(r.choice([f"without {x}", f"skipping {x}"]))
    if r.random() < 0.2: feats.add("P"); fl.append("--progress"); bits.append("and show progress")
    if r.random() < 0.2: feats.add("dry"); o += "n"; bits.append(r.choice(["but only show what would happen", "as a dry run"])); safety = "safe"
    if r.random() < 0.2: feats.add("port"); fl.append(f"-e 'ssh -p {pt}'"); bits.append(f"over ssh port {pt}")
    c = f"{lo}/ {at}:{rp}/{lo}/" if up else f"{at}:{rp}/{lo}/ {lo}/"
    return "rsync:" + "+".join(sorted(feats)), r.choice(["sync ", "rsync "]) + (f"{lo} to {rp}/{lo} on {h} as {u} " if up else f"{rp}/{lo} from {at} to the local folder {lo} ") + " ".join(bits), every(" ".join(["rsync", o] + fl + [c])), f"{'Shows what would be synced' if 'dry' in feats else 'Syncs ' + lo}{'' if 'dry' in feats else (' to ' if up else ' from ') + h}{' and deletes extra files there' if 'del' in feats and up and 'dry' not in feats else ' and deletes extra local files' if 'del' in feats and 'dry' not in feats else ''}.", safety, {}


# ---------------------------------------------------------------------------------------------------- columns and lines
ORD = {"1": ["first", "1st"], "2": ["second", "2nd"], "3": ["third", "3rd"], "4": ["fourth", "4th"], "5": ["fifth", "5th"]}
def g_cols(r):
    f = r.choice(CSVS); c = r.choice(list(ORD)); cw = r.choice([f"column {c}", f"the {r.choice(ORD[c])} column"]); k = r.choice(["show", "two", "uniq", "top", "sum", "avg", "max", "gt", "eq", "nohead", "sortn"])
    if k == "show": return "cols:show", r.choice([f"print {cw} of {f}", f"only {cw} from {f}", f"show just {cw} in {f}"]), every(f"cut -d, -f{c} {f}"), f"Prints column {c} of {f}.", "safe", {}
    if k == "two": b = r.choice([x for x in ORD if x > c] or ["5"]); b = b if b != c else "6"; return "cols:two", r.choice([f"print columns {c} and {b} of {f}", f"keep only columns {c} and {b} from {f}"]), every(f"cut -d, -f{c},{b} {f}"), f"Prints columns {c} and {b} of {f}.", "safe", {}
    if k == "uniq": return "cols:uniq", r.choice([f"distinct values in {cw} of {f}", f"unique values of {cw} in {f}", f"which different values does {cw} of {f} have"]), every(f"cut -d, -f{c} {f} | sort -u"), f"Lists the different values in column {c} of {f}.", "safe", {}
    if k == "top": n = r.choice(["3", "5", "10", "20"]); return "cols:top", r.choice([f"{n} most common values in {cw} of {f}", f"top {n} values of {cw} in {f} with counts"]), every(f"cut -d, -f{c} {f} | sort | uniq -c | sort -rn | head -n {n}"), f"Counts the {n} most common values in column {c} of {f}.", "safe", {}
    if k == "sum": return "cols:sum", r.choice([f"add up {cw} of {f}", f"sum of {cw} in {f}", f"total of {cw} in {f}"]), every(f"awk -F, '{{s+=${c}}} END {{print s}}' {f}"), f"Adds up column {c} of {f}.", "safe", {}
    if k == "avg": return "cols:avg", r.choice([f"average of {cw} in {f}", f"mean value of {cw} of {f}"]), every(f"awk -F, '{{s+=${c}}} END {{print s/NR}}' {f}"), f"Prints the average of column {c} in {f}.", "safe", {}
    if k == "max": return "cols:max", r.choice([f"largest number in {cw} of {f}", f"maximum of {cw} in {f}", f"highest value of {cw} in {f}"]), every(f"cut -d, -f{c} {f} | sort -n | tail -n 1"), f"Prints the largest number in column {c} of {f}.", "safe", {}
    if k == "gt": v = r.choice(["10", "50", "100", "1000"]); return "cols:gt", r.choice([f"rows of {f} where {cw} is greater than {v}", f"show lines in {f} with {cw} above {v}"]), every(f"awk -F, '${c} > {v}' {f}"), f"Shows the rows of {f} where column {c} is above {v}.", "safe", {}
    if k == "eq": v = r.choice(["active", "Berlin", "yes", "paid", "admin"]); return "cols:eq", r.choice([f"rows of {f} where {cw} is {v}", f"filter {f} for {cw} equal to {v}"]), every(f"awk -F, '${c} == \"{v}\"' {f}"), f"Shows the rows of {f} where column {c} is {v}.", "safe", {}
    if k == "nohead": return "cols:nohead", r.choice([f"print {f} without the header line", f"skip the first line of {f}", f"{f} without its header"]), every(f"tail -n +2 {f}"), f"Prints {f} without its first line.", "safe", {}
    rv = r.random() < 0.5; return "cols:sortn", r.choice([f"sort {f} by {cw} numerically", f"order {f} by the number in {cw}"]) + (r.choice([", highest first", " descending"]) if rv else ""), every(f"sort -t, -k{c},{c}{'nr' if rv else 'n'} {f}"), f"Sorts {f} by the numbers in column {c}{', highest first' if rv else ''}.", "safe", {}


def g_lines(r):
    f = r.choice(FILES); n = r.choice(["3", "5", "10", "20", "25", "50", "100", "200"]); k = r.choice(["head", "tail", "range", "one", "tailf", "from", "tofile", "ends", "rand"])
    if k == "head": return "lines:head", r.choice([f"first {n} lines of {f}", f"show the top {n} lines in {f}", f"beginning of {f}, {n} lines"]), every(f"head -n {n} {f}"), f"Shows the first {n} lines of {f}.", "safe", {}
    if k == "tail": return "lines:tail", r.choice([f"last {n} lines of {f}", f"end of {f}, {n} lines", f"show the bottom {n} lines in {f}"]), every(f"tail -n {n} {f}"), f"Shows the last {n} lines of {f}.", "safe", {}
    if k == "tailf": return "lines:tailf", r.choice([f"show the last {n} lines of {f} and keep following", f"follow {f} starting with the last {n} lines"]), every(f"tail -n {n} -f {f}"), f"Shows the last {n} lines of {f} and new ones as they come.", "safe", {}
    a = r.choice(["5", "10", "20", "42", "100"]); b = str(int(a) + r.choice([5, 10, 20, 50]))
    if k == "range": return "lines:range", r.choice([f"lines {a} to {b} of {f}", f"show {f} from line {a} to line {b}", f"print line {a} through {b} of {f}"]), every(f"sed -n '{a},{b}p' {f}"), f"Prints lines {a} to {b} of {f}.", "safe", {}
    if k == "one": return "lines:one", r.choice([f"line {a} of {f}", f"print only line {a} from {f}", f"what is on line {a} of {f}"]), every(f"sed -n '{a}p' {f}"), f"Prints line {a} of {f}.", "safe", {}
    if k == "from": return "lines:from", r.choice([f"everything from line {a} on in {f}", f"print {f} starting at line {a}"]), every(f"tail -n +{a} {f}"), f"Prints {f} from line {a} to the end.", "safe", {}
    if k == "tofile": o = r.choice(["part.txt", "sample.txt", "small.txt"]); return "lines:tofile", r.choice([f"save the first {n} lines of {f} to {o}", f"write the top {n} lines of {f} into {o}"]), every(f"head -n {n} {f} > {o}"), f"Writes the first {n} lines of {f} to {o}.", "safe", {}
    if k == "ends": return "lines:ends", r.choice([f"remove trailing spaces from {f}", f"strip whitespace at the end of each line in {f}"]), every(f"sed -i 's/[[:space:]]*$//' {f}", macos=f"sed -i '' 's/[[:space:]]*$//' {f}"), f"Removes spaces at the ends of lines in {f}.", "confirm", {}
    return "lines:rand", r.choice([f"{n} random lines from {f}", f"pick {n} random lines of {f}"]), every(f"shuf -n {n} {f}", macos=f"sort -R {f} | head -n {n}"), f"Prints {n} random lines of {f}.", "safe", {}


def g_sed(r):
    f = r.choice([x for x in FILES if not x.endswith("log")]); a, b = r.choice([("foo", "bar"), ("http", "https"), ("localhost", "example.com"), ("3000", "8080"), ("old", "new"), ("true", "false"), ("dev", "prod"), ("color", "colour")]); k = r.choice(["in", "in", "print", "ext", "del", "bak"])
    if k == "in": return "sed:in", r.choice([f"replace {a} with {b} in {f}", f"change every {a} to {b} in {f}", f"swap {a} for {b} inside {f}"]), every(f"sed -i 's/{a}/{b}/g' {f}", macos=f"sed -i '' 's/{a}/{b}/g' {f}"), f"Replaces {a} with {b} in {f}.", "confirm", {}
    if k == "print": return "sed:print", r.choice([f"print {f} with {a} replaced by {b}", f"show {f} with {b} instead of {a}, don't change the file"]), every(f"sed 's/{a}/{b}/g' {f}"), f"Prints {f} with {a} replaced by {b}; the file stays as it is.", "safe", {}
    if k == "bak": return "sed:bak", r.choice([f"replace {a} with {b} in {f} and keep a backup", f"change {a} to {b} in {f} but save the original as .bak"]), every(f"sed -i.bak 's/{a}/{b}/g' {f}"), f"Replaces {a} with {b} in {f} and keeps {f}.bak.", "confirm", {}
    if k == "del": return "sed:del", r.choice([f"delete all lines containing {a} from {f}", f"remove every line with {a} in {f}"]), every(f"sed -i '/{a}/d' {f}", macos=f"sed -i '' '/{a}/d' {f}"), f"Deletes the lines with {a} from {f}.", "confirm", {}
    e = r.choice(["py", "js", "md", "html", "yaml", "txt"]); d = r.choice(["src", ".", "docs", "config"])
    return "sed:ext", r.choice([f"replace {a} with {b} in all .{e} files{place(d, r)}", f"change {a} to {b} in every .{e} file{place(d, r)}"]), every(f"find {d} -type f -name '*.{e}' -exec sed -i 's/{a}/{b}/g' {{}} +", macos=f"find {d} -type f -name '*.{e}' -exec sed -i '' 's/{a}/{b}/g' {{}} +"), f"Replaces {a} with {b} in all .{e} files{' here' if d == '.' else ' in ' + d}.", "confirm", {}


def g_date(r):
    k = r.choice(["ago", "ago", "in", "fmt", "tz"]); n = r.choice([2, 3, 5, 7, 10, 14, 21, 30, 45, 60, 90, 100]); u, mul, mv = r.choice([("days", 1, "d"), ("days", 1, "d"), ("weeks", 7, "w")])
    if u == "weeks": n = r.choice([2, 3, 4, 6, 8, 12])
    if k == "ago": return "date:ago", r.choice([f"what date was {n} {u} ago", f"date {n} {u} ago", f"which day was it {n} {u} ago"]), every(f"date -d '{n} {u} ago' +%F", alpine=f"date -d @$(($(date +%s) - {n * mul}*86400)) +%F", macos=f"date -v-{n}{mv} +%F"), f"Prints the date {n} {u} ago.", "safe", {}
    if k == "in": return "date:in", r.choice([f"what date is it in {n} {u}", f"date {n} {u} from now", f"which day is {n} {u} from today"]), every(f"date -d '+{n} {u}' +%F", alpine=f"date -d @$(($(date +%s) + {n * mul}*86400)) +%F", macos=f"date -v+{n}{mv} +%F"), f"Prints the date {n} {u} from now.", "safe", {}
    if k == "tz": z = r.choice(["Asia/Tokyo", "America/New_York", "Europe/London", "Asia/Kolkata", "Australia/Sydney", "America/Los_Angeles"]); c = z.split("/")[1].replace("_", " "); return "date:tz", r.choice([f"what time is it in {c}", f"current time in {c}", f"local time in {c} right now"]), every(f"TZ={z} date"), f"Prints the current time in {c}.", "safe", {}
    f, w = r.choice([("%H:%M", "time as hours and minutes"), ("%Y-%m-%d_%H-%M", "date and time for a file name"), ("%A", "weekday"), ("%V", "week number"), ("%d.%m.%Y", "date as day.month.year"), ("%j", "day of the year"), ("%B %Y", "month and year")])
    return "date:fmt", r.choice([f"print the {w}", f"show the current {w}", f"what is the {w}"]), every(f"date +{q(f) if ' ' in f else f}"), f"Prints the {w}.", "safe", {}


def g_perm(r):
    f = r.choice(["deploy.sh", "script.py", "notes.txt", "backup.sh", "id_ed25519", "config.yaml", "shared", "public"]); who, ww, fl = r.choice([("u", "the owner", "u"), ("g", "the group", "g"), ("o", "others", "o"), ("a", "everyone", "a")]); p, pw = r.choice([("r", "read"), ("w", "write"), ("x", "execute")]); add = r.random() < 0.55
    rec = f in ("shared", "public"); c = f"chmod {'-R ' if rec else ''}{fl}{'+' if add else '-'}{p} {f}"
    req = r.choice([f"let {ww} {pw} {f}", f"give {ww} {pw} permission on {f}", f"allow {ww} to {pw} {f}"]) if add else r.choice([f"take {pw} permission on {f} away from {ww}", f"stop {ww} from being able to {pw} {f}", f"remove {pw} access to {f} for {ww}"])
    return f"perm:{'add' if add else 'del'}+{who}{p}", req + (r.choice([" and everything in it", " recursively"]) if rec else ""), every(c), f"{'Lets' if add else 'Stops'} {ww} {'' if add else 'from '}{pw if add else {'read': 'reading', 'write': 'writing', 'execute': 'running'}[pw]} {f}{' and everything in it' if rec else ''}.", "confirm" if rec else "safe", {}


def g_ffmpeg(r):
    v = r.choice(["video.mp4", "clip.mov", "talk.mkv", "screen.webm", "movie.avi"]); k = r.choice(["conv", "audio", "trim", "scale", "gif", "mute", "small", "join"]); st = v.split(".")[0]
    if k == "conv": o = r.choice([x for x in ("mp4", "mkv", "webm", "mov") if x != v.split(".")[1]]); return "ff:conv", r.choice([f"convert {v} to {o}", f"make an {o} from {v}", f"turn {v} into {o}"]), every(f"ffmpeg -i {v} {st}.{o}"), f"Converts {v} to {st}.{o}.", "safe", {}
    if k == "audio": o = r.choice(["mp3", "wav", "flac"]); return "ff:audio", r.choice([f"extract the audio of {v} as {o}", f"save only the sound of {v} to {o}", f"get an {o} from {v}"]), every(f"ffmpeg -i {v} -vn {st}.{o}"), f"Saves the sound of {v} as {st}.{o}.", "safe", {}
    if k == "trim": a, t = r.choice(["00:00:10", "00:01:00", "00:05:30"]), r.choice(["15", "30", "60"]); return "ff:trim", r.choice([f"cut {t} seconds from {v} starting at {a}", f"take {t} seconds of {v} from {a} on"]), every(f"ffmpeg -ss {a} -i {v} -t {t} -c copy cut_{v}"), f"Saves {t} seconds of {v} from {a} as cut_{v}.", "safe", {}
    if k == "scale": h = r.choice(["480", "720", "1080"]); return "ff:scale", r.choice([f"resize {v} to {h}p", f"scale {v} down to {h}p"]), every(f"ffmpeg -i {v} -vf scale=-2:{h} {st}_{h}p.mp4"), f"Saves {v} at {h}p as {st}_{h}p.mp4.", "safe", {}
    if k == "gif": return "ff:gif", r.choice([f"make a gif from {v}", f"convert {v} to a gif"]), every(f"ffmpeg -i {v} -vf fps=10,scale=480:-1 {st}.gif"), f"Makes the GIF {st}.gif from {v}.", "safe", {}
    if k == "mute": return "ff:mute", r.choice([f"remove the sound from {v}", f"mute {v}"]), every(f"ffmpeg -i {v} -an -c:v copy muted_{v}"), f"Saves {v} without sound as muted_{v}.", "safe", {}
    if k == "small": c = r.choice(["28", "30", "32"]); return "ff:small", r.choice([f"compress {v} to a smaller file", f"reduce the size of {v}", f"make {v} smaller"]), every(f"ffmpeg -i {v} -crf 28 small_{st}.mp4"), f"Saves a smaller copy of {v} as small_{st}.mp4.", "safe", {}
    return "ff:join", r.choice(["join the videos listed in list.txt", "concatenate the clips from list.txt into one video"]), every("ffmpeg -f concat -safe 0 -i list.txt -c copy joined.mp4"), "Joins the videos listed in list.txt into joined.mp4.", "safe", {}


def g_cron(r):
    s = r.choice(["backup.sh", "cleanup.sh", "sync.sh", "report.py"]); p = r.choice(["/opt/scripts/", "/home/alice/", "/usr/local/bin/"]) + s
    h = r.randrange(0, 24); hw = r.choice([f"{h % 12 or 12}{'am' if h < 12 else 'pm'}", f"{h:02d}:00"]); dn = r.randrange(0, 7); dw = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"][dn]; m = r.choice(["5", "10", "15", "30"])
    k, t, w = r.choice([("daily", f"0 {h} * * *", f"every day at {hw}"), ("weekly", f"0 {h} * * {dn}", f"every {dw} at {hw}"), ("mins", f"*/{m} * * * *", f"every {m} minutes"), ("hourly", "0 * * * *", "every hour"), ("monthly", f"0 {h} 1 * *", f"on the first of every month at {hw}"), ("reboot", "@reboot", "at every reboot")])
    return "cron:" + k, r.choice([f"run {p} {w}", f"schedule {p} {w}", f"add a cron job that runs {p} {w}"]), every(f"(crontab -l 2>/dev/null; echo {q(t + ' ' + p)}) | crontab -"), f"Adds a cron job that runs {s} {w}.", "confirm", {}


def g_copy(r):
    e = r.choice(["jpg", "pdf", "txt", "csv", "log", "md", "png"]); a, b = r.choice(["~/Downloads", "photos", "src", "."]), r.choice(["backup/", "/mnt/usb/", "~/archive/", "sorted/"]); k = r.choice(["cp", "mv", "cpr", "cpu", "backup"]); pre = "" if a == "." else a + "/"
    if k in ("cp", "mv"): v = {"cp": ("copy", "Copies"), "mv": ("move", "Moves")}[k]; return f"copy:{k}", r.choice([f"{v[0]} all .{e} files from {a if a != '.' else 'this folder'} to {b.rstrip('/')}", f"{v[0]} every {e} in {a if a != '.' else 'this folder'} into {b.rstrip('/')}"]), every(f"{k} {pre}*.{e} {b}"), f"{v[1]} the .{e} files to {b.rstrip('/')}.", "confirm", {}
    d = r.choice(["photos", "docs", "project", "music", "config"]); f = r.choice(["config.yaml", "app.db", "notes.txt", "nginx.conf", "main.py"])
    if k == "cpr": return "copy:dir", r.choice([f"copy the folder {d} to {b.rstrip('/')} keeping dates and permissions", f"copy {d} with all attributes into {b.rstrip('/')}"]), every(f"cp -a {d} {b}"), f"Copies {d} to {b.rstrip('/')} with dates and permissions.", "confirm", {}
    if k == "cpu": return "copy:nooverwrite", r.choice([f"copy {f} to {b.rstrip('/')} but don't overwrite", f"copy {f} into {b.rstrip('/')} only if it isn't there yet"]), every(f"cp -n {f} {b}"), f"Copies {f} to {b.rstrip('/')} unless it already exists there.", "safe", {}
    return "copy:backup", r.choice([f"make a backup copy of {f}", f"back up {f} before i edit it", f"copy {f} to {f}.bak"]), every(f"cp {f} {f}.bak"), f"Copies {f} to {f}.bak.", "confirm", {}


GRAMMARS = {"find": (g_find, 30), "grep": (g_grep, 12), "tar": (g_tar, 8), "du": (g_du, 8), "gitlog": (g_git, 7), "journal": (g_journal, 7), "docker": (g_docker, 8), "curl": (g_curl, 7), "remote": (g_remote, 10),
            "cols": (g_cols, 8), "lines": (g_lines, 8), "sed": (g_sed, 6), "date": (g_date, 6), "perm": (g_perm, 5), "ffmpeg": (g_ffmpeg, 6), "cron": (g_cron, 6), "copy": (g_copy, 5)}


def tidy(s):
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"\s+([,?])", r"\1", s)
