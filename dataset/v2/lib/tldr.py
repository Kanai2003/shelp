"""tldr-pages (CC BY 4.0) -> v2 TaskDefs.

Each example "- description:\n\n`command {{placeholder}}`" becomes one task:
  * the command's placeholders become slots with realistic value pools
    ({{path/to/file}} -> notes.txt, report.pdf, ...; {{[-o|--output]}} -> -o,
    with the long form kept as an alternative on Debian);
  * the description, cleaned up, with the slot values worked into it
    ("Display the contents of a file" -> "display the contents of {{file_1}}"),
    seeds the wordings; the explanation is the same sentence in third person.
Examples that need an unknown kind of value, ask for help/version, or would
wreck the whole system are dropped (counts are reported).
"""

import re
from collections import Counter
from pathlib import Path

from . import policy, tldr_lists as L
from .paths import TLDR_DIR
from .taskdef import TaskDef

EXAMPLE_RE = re.compile(r"^- (.+?):?\s*\n\s*\n`(.+)`\s*$", re.M)
PH_RE = re.compile(r"\{\{(.+?)\}\}(?!\})")

STATS = Counter()

STEMS = ["notes", "report", "data", "backup", "photo", "config", "main", "archive", "app", "output", "summary",
         "draft", "index", "results", "server", "release", "invoice", "image", "logs", "project"]
EXT_VALUES = {
    "txt": ["notes.txt", "todo.txt", "readme.txt", "list.txt"], "pdf": ["report.pdf", "invoice.pdf", "manual.pdf"],
    "jpg": ["photo.jpg", "avatar.jpg", "cat.jpg"], "png": ["screenshot.png", "logo.png", "banner.png"],
    "zip": ["archive.zip", "photos.zip", "project.zip"], "tar": ["backup.tar", "release.tar", "files.tar"],
    "tar.gz": ["backup.tar.gz", "release.tar.gz", "logs.tar.gz"], "tgz": ["backup.tgz", "data.tgz"],
    "gz": ["app.log.gz", "data.csv.gz", "dump.sql.gz"], "json": ["data.json", "package.json", "config.json"],
    "csv": ["data.csv", "users.csv", "sales.csv"], "mp4": ["video.mp4", "clip.mp4", "talk.mp4"],
    "mp3": ["song.mp3", "podcast.mp3", "voice.mp3"], "log": ["app.log", "server.log", "error.log"],
    "py": ["main.py", "app.py", "script.py"], "js": ["index.js", "app.js", "server.js"], "sh": ["deploy.sh", "build.sh", "run.sh"],
    "md": ["README.md", "notes.md", "CHANGELOG.md"], "yml": ["config.yml", "compose.yml"], "yaml": ["config.yaml", "values.yaml"],
    "html": ["index.html", "page.html"], "xml": ["data.xml", "feed.xml"], "iso": ["ubuntu.iso", "debian.iso"],
    "dmg": ["installer.dmg", "app.dmg"], "img": ["disk.img", "raspios.img"], "c": ["main.c", "hello.c"],
    "conf": ["nginx.conf", "app.conf"], "sql": ["dump.sql", "schema.sql"], "plist": ["com.example.app.plist", "Info.plist"],
    "deb": ["package.deb", "google-chrome.deb"], "pem": ["cert.pem", "key.pem"], "key": ["server.key", "private.key"],
    "crt": ["server.crt", "ca.crt"], "patch": ["fix.patch", "changes.patch"], "diff": ["changes.diff"],
    "wav": ["sound.wav", "voice.wav"], "gif": ["animation.gif"], "svg": ["icon.svg"], "xz": ["backup.tar.xz", "data.xz"],
    "bz2": ["backup.tar.bz2", "data.bz2"], "7z": ["archive.7z"], "toml": ["Cargo.toml", "pyproject.toml"],
    "service": ["myapp.service"], "app": ["Safari.app", "Calculator.app"], "pkg": ["installer.pkg"],
    "mov": ["clip.mov", "recording.mov"], "rs": ["main.rs", "lib.rs"], "go": ["main.go", "server.go"],
    "ts": ["index.ts", "app.ts"], "java": ["Main.java"], "class": ["Main.class"], "jar": ["app.jar"],
    "docx": ["resume.docx", "letter.docx"], "rtf": ["notes.rtf"], "sqlite": ["app.sqlite"], "db": ["app.db"],
    "tar.xz": ["backup.tar.xz"], "tar.bz2": ["backup.tar.bz2"], "env": [".env"], "ini": ["settings.ini"],
}
DIRS = ["src", "docs", "photos", "projects", "backup", "logs", "build", "assets", "data", "Downloads"]
FILES = ["notes.txt", "report.pdf", "data.csv", "config.yaml", "main.py", "todo.txt", "app.log", "index.html"]
NEWFILES = ["output.txt", "result.txt", "out.log", "copy.txt", "merged.txt"]

KINDS = {
    "user": (["alice", "bob", "deploy", "ubuntu", "admin"], "user"),
    "group": (["docker", "staff", "developers", "www-data"], "group"),
    "port": (["8080", "3000", "5432", "8000", "443"], "port"),
    "server": (["192.168.1.20", "myserver.local", "10.0.0.5", "dev.example.com"], "host"),
    "domain": (["example.com", "github.com", "wikipedia.org", "debian.org"], "domain"),
    "url": (["https://example.com", "https://example.com/file.zip", "https://example.org/data.json"], "URL"),
    "ip": (["192.168.1.20", "10.0.0.5", "8.8.8.8", "1.1.1.1"], "IP"),
    "pid": (["1234", "4821", "23817", "9052"], "PID"),
    "proc": (["node", "firefox", "python3", "nginx"], "process"),
    "ctr": (["web", "db", "api", "redis"], "container"),
    "image": (["nginx", "ubuntu:22.04", "redis:7", "postgres:16"], "image"),
    "branch": (["main", "develop", "feature/login", "fix-typo"], "branch"),
    "remote": (["origin", "upstream"], "remote"),
    "tag": (["v1.0.0", "v2.1.0", "v0.3.1"], "tag"),
    "commit": (["a1b2c3d", "9f8e7d6", "4c3b2a1", "HEAD~1"], "commit"),
    "msg": (["fix login bug", "update readme", "add tests", "initial commit"], "message"),
    "pat": (["error", "TODO", "localhost", "timeout", "WARNING"], "pattern"),
    "svc": (["nginx", "ssh", "docker", "cron", "postgresql"], "service"),
    "pkg": (["htop", "curl", "jq", "tree", "git"], "package"),
    "npmpkg": (["express", "lodash", "typescript", "eslint"], "package"),
    "pypkg": (["requests", "numpy", "flask", "pytest"], "package"),
    "crate": (["serde", "tokio", "clap", "rand"], "crate"),
    "cmd": (["ls -l", "df -h", "make", "uptime"], "command"),
    "ver": (["1.2.3", "2.0.0", "3.11"], "version"),
    "db": (["myapp", "shop", "analytics"], "database"),
    "volume": (["pgdata", "app_data"], "volume"),
    "network": (["backend", "app_net"], "network"),
    "device": (["/dev/sdb", "/dev/sdc"], "device"),
    "partition": (["/dev/sdb1", "/dev/sdc1"], "partition"),
    "disk": (["disk2", "disk3", "disk4"], "disk"),
    "iface": (["eth0", "wlan0", "enp3s0"], "interface"),
    "email": (["alex@example.com", "sam@example.org"], "email"),
    "script": (["build", "test", "start", "lint"], "script"),
    "var": (["PATH", "HOME", "EDITOR", "NODE_ENV"], "variable"),
    "dir": (DIRS, "folder"),
    "file": (FILES, "file"),
    "newfile": (NEWFILES, "file"),
    "mount": (["/mnt/usb", "/mnt/backup", "/media/usb"], "mount point"),
    "key": (["~/.ssh/id_ed25519", "~/.ssh/id_rsa"], "key"),
    "app": (["Safari", "TextEdit", "Calculator", "Notes"], "app"),
    "volname": (["/Volumes/USB", "/Volumes/Backup"], "volume"),
    "num": (None, "value"),
    "lit": (None, "value"),
    "repo": (["https://github.com/acme/webapp.git", "https://github.com/octo/tools.git"], "repository"),
    "gitname": (["Alex Kim", "Sam Lee"], "author"),
    "session": (["work", "dev", "logs"], "session"),
    "link": (["latest", "current", "shortcut"], "link"),
    "text": (["Hello World", "build finished", "hi there"], "text"),
    "glob": (["*.txt", "*.log", "*.py", "*.jpg"], "pattern"),
}
NUM_NAMES = {"n": "{v}", "count": "{v}", "number": "{v}", "num": "{v}", "lines": "{v} lines", "seconds": "{v} seconds",
             "minutes": "{v} minutes", "days": "{v} days", "size": "{v}", "depth": "depth {v}", "level": "level {v}",
             "interval": "every {v} seconds", "timeout": "timeout {v}", "width": "width {v}", "height": "height {v}"}
LITERALS = {"HEAD", "origin", "main", "master", "localhost", "127.0.0.1"}

NAME_MAP = {
    "username": "user", "user": "user", "user_name": "user", "remote_user": "user", "group": "group",
    "group_name": "group", "groupname": "group", "port": "port", "port_number": "port", "local_port": "port",
    "remote_port": "port", "host": "server", "hostname": "server", "remote_host": "server", "server": "server",
    "remote_server": "server", "domain": "domain", "domain_name": "domain", "example.com": "domain",
    "url": "url", "https://example.com": "url", "http://example.com": "url", "ip_address": "ip", "ip": "ip",
    "address": "ip", "192.168.0.1": "ip", "process_id": "pid", "pid": "pid", "process_name": "proc",
    "container": "ctr", "container_name": "ctr", "container_id": "ctr", "container_name|container_id": "ctr",
    "image": "image", "image_name": "image", "image:tag": "image", "image_name:tag": "image",
    "branch": "branch", "branch_name": "branch", "target_branch": "branch", "base_branch": "branch",
    "new_branch_name": "branch", "remote": "remote", "remote_name": "remote", "tag": "tag", "tag_name": "tag",
    "commit": "commit", "commit_hash": "commit", "commit_id": "commit", "hash": "commit", "commit_message": "msg",
    "message": "msg", "pattern": "pat", "search_pattern": "pat", "regex": "pat", "regular_expression": "pat",
    "string": "pat", "search_string": "pat", "keyword": "pat", "text": "pat", "word": "pat", "search_term": "pat",
    "query": "pat", "service": "svc", "service_name": "svc", "unit": "svc", "unit_name": "svc", "daemon": "svc",
    "package": "pkg", "package_name": "pkg", "package1": "pkg", "module": "pkg", "module_name": "pkg",
    "command": "cmd", "version": "ver", "database": "db", "database_name": "db", "volume": "volume",
    "volume_name": "volume", "network": "network", "network_name": "network", "/dev/sdX": "device",
    "/dev/sdx": "device", "/dev/sdXY": "partition", "/dev/sdXN": "partition", "/dev/sdX1": "partition",
    "diskX": "disk", "disk_identifier": "disk", "interface": "iface", "interface_name": "iface", "eth0": "iface",
    "network_interface": "iface", "device_name": "iface", "email": "email", "email_address": "email",
    "script": "script", "script_name": "script", "variable": "var", "variable_name": "var", "file": "file",
    "filename": "file", "directory": "dir", "dir": "dir", "folder": "dir", "app_name": "app",
    "application": "app", "application_name": "app", "/Volumes/volume_name": "volname",
    "file1": "file", "input_file": "file", "ethX": "iface", "repository_url": "repo", "repo_url": "repo",
    "program": "proc", "8.8.8.8": "ip", "1.1.1.1": "ip", "server_ip": "ip", "feature_branch": "branch",
    "branch_1": "branch", "branch1": "branch", "branch2": "branch", "source_branch": "branch", "author": "gitname",
    "session_name": "session", "formula": "pkg", "formula|cask": "pkg", "cask": "pkg", "dependency": "pkg",
    "Hello World": "text", "*.ext": "glob", "path/to/symlink": "link",
}
PKG_BY_PAGE = [("npm", "npmpkg"), ("npx", "npmpkg"), ("pip", "pypkg"), ("python", "pypkg"), ("cargo", "crate")]

NOUN_RX = {
    "file": r"(?:(?:a|an|the|one|some|that|this|your)\s+)?(?:(?:given|specific|specified|single|local|remote|text|binary|"
            r"new|target|source|input|output|existing|compressed|plain|configuration|config|particular|certain)\s+)*files?\b",
    "newfile": r"(?:(?:a|an|the)\s+)?(?:(?:new|output|target|destination|specified|given)\s+)*(?:output\s+)?files?\b",
    "dir": r"(?:(?:a|an|the|one|some|that|this|your)\s+)?(?:(?:given|specific|specified|single|local|remote|new|target|"
           r"source|output|destination|particular|certain|working)\s+)*(?:directory|directories|folder|dir)\b",
    "user": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|another|different|remote)\s+)*(?:user(?:name)?)\b",
    "port": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|local|remote)\s+)*port\b",
    "server": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|remote)\s+)*(?:host(?:name)?|server|machine)\b",
    "domain": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*(?:domain|website|site)\b",
    "url": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|remote)\s+)*(?:URL|url|URI|web ?page)\b",
    "ip": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*IP(?: address)?\b",
    "pid": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*(?:process|PID)\b",
    "proc": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*(?:process(?:es)?|program|application)\b",
    "ctr": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|running|stopped)\s+)*containers?\b",
    "image": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|docker|local|remote)\s+)*images?\b",
    "branch": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|new|local|remote|target|other|another)\s+)*branch\b",
    "remote": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|new)\s+)*remote(?: repository)?\b",
    "tag": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|new)\s+)*tag\b",
    "commit": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*commit\b",
    "msg": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|commit)\s+)*message\b",
    "pat": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|search|literal)\s+)*(?:pattern|string|regex|"
           r"regular expression|keyword|search term|word|text)\b",
    "svc": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|systemd)\s+)*(?:service|unit|daemon)\b",
    "pkg": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|new)\s+)*(?:package|module|formula)\b",
    "npmpkg": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|new)\s+)*(?:package|module|dependency)\b",
    "pypkg": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|new)\s+)*(?:package|module)\b",
    "crate": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|new)\s+)*(?:crate|package|dependency)\b",
    "cmd": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*command\b",
    "device": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|block|storage)\s+)*(?:device|disk|drive)\b",
    "partition": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*(?:partition|device|filesystem)\b",
    "disk": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|external)\s+)*(?:disk|drive|volume)\b",
    "iface": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|network)\s+)*interface\b",
    "group": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*group\b",
    "db": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*database\b",
    "volume": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*volume\b",
    "network": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*network\b",
    "script": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|custom|arbitrary)\s+)*script\b",
    "var": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular|environment)\s+)*variable\b",
    "mount": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified)\s+)*(?:mount ?point|location)\b",
    "key": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|private|public|ssh)\s+)*key(?:file)?\b",
    "app": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|particular)\s+)*(?:app|application)\b",
    "email": r"(?:(?:a|an|the)\s+)?(?:email(?: address)?)\b",
    "volname": r"(?:(?:a|an|the)\s+)?(?:(?:given|specific|specified|external)\s+)*volume\b",
}
# kinds whose value reads well alone (no "noun" before it)
BARE = {"file", "newfile", "dir", "url", "domain", "ip", "server", "mount", "key", "volname", "device", "partition", "email"}

HELP_RE = re.compile(r"^(display|show|print|get|view|list)\b.*\b(help|version|manual|usage|man page)\b", re.I)
DROP_DESC_RE = re.compile(r"\b(interactive(ly)?|wizard|TUI|GUI|REPL|curses)\b", re.I)


# ----------------------------------------------------------------------------------------------------------------

def parse_page(path):
    text = Path(path).read_text(encoding="utf-8")
    name = path.stem
    summary = " ".join(l[2:] for l in text.splitlines() if l.startswith("> "))
    examples = [(m.group(1).strip(), m.group(2).strip()) for m in EXAMPLE_RE.finditer(text)]
    return {"name": name, "summary": summary, "examples": examples}


def clean_desc(desc):
    d = re.sub(r"\[([^\]\s|]{1,12})\]", r"\1", desc)       # [c]reate -> create
    d = re.sub(r"`([^`]*)`", r"\1", d)
    d = re.sub(r"\s*\([^)]*\)", "", d)                      # drop parentheticals
    d = re.split(r"(?<=\w)\. |; | - ", d)[0]
    d = d.strip().rstrip(".:")
    d = re.sub(r"\s+", " ", d)
    if d[:1].isupper() and not d[:2].isupper():
        d = d[0].lower() + d[1:]
    return d


def third_person(sentence):
    words = sentence.split(" ")
    if not words:
        return sentence
    i = 1 if (len(words) > 1 and words[0].lower().endswith("ly") and words[0].lower() not in ("only", "early")) else 0
    w = words[i]
    lw = w.lower()
    irregular = {"don't": "doesn't", "do": "does", "go": "goes", "be": "is", "have": "has", "undo": "undoes", "redo": "redoes"}
    if lw in irregular:
        nw = irregular[lw]
    elif re.search(r"(s|sh|ch|x|z)$", lw):
        nw = w + "es"
    elif re.search(r"[^aeiou]y$", lw):
        nw = w[:-1] + "ies"
    else:
        nw = w + "s"
    words[i] = nw
    out = " ".join(words)
    return out[0].upper() + out[1:]


def _page_pkg_kind(page):
    for prefix, kind in PKG_BY_PAGE:
        if page == prefix or page.startswith(prefix + "-"):
            return kind
    return "pkg"


def classify_placeholder(ph, page):
    """-> ("alt", [short, long]) | (kind, pool_values, is_list, fixed) | None"""
    raw = ph.strip()
    m = re.fullmatch(r"\[([^\[\]|]+)\|([^\[\]|]+)\]", raw)
    if m:
        a, b = m.group(1).strip(), m.group(2).strip()
        return ("alt", [a, b])
    if raw.startswith("[") or "|" in raw and not raw.startswith("container_name"):
        return None
    if "..." in raw:
        first = raw.split()[0]
        if "..." in first:
            return None
        base = classify_placeholder(re.sub(r"\d+$", "", first.rstrip("1")) if not first.endswith(".ext") else first, page)
        if not base or base[0] == "alt" or base[0] == "num":
            return None
        kind, values, _, _ = base
        pairs = [f"{values[i % len(values)]} {values[(i + 1) % len(values)]}" for i in range(min(4, len(values)))]
        return (kind, pairs, True, False)
    # paths
    p = raw
    prefix = ""
    for pre in ("~/", "/"):
        if p.startswith(pre + "path/to"):
            prefix, p = pre, p[len(pre):]
    if p.startswith("path/to"):
        rest = p[len("path/to"):].lstrip("/")
        if not rest:
            return ("dir", [prefix + d for d in DIRS], False, False)
        name = rest.split("/")[-1]
        m = re.match(r"^([\w\-]+?)\.([\w.]+)$", name)
        if m:
            stem, ext = m.group(1), m.group(2)
            ext = re.sub(r"\.?ext$", ".gz", ext).lstrip(".") if ext.endswith("ext") else ext
            vals = EXT_VALUES.get(ext.lower())
            if not vals:
                vals = [f"{s}.{ext}" for s in ("data", "backup", "output")]
            kind = "newfile" if any(w in stem for w in ("output", "target", "dest", "new")) else "file"
            return (kind, [prefix + v for v in vals], False, False)
        if any(w in name for w in ("dir", "folder", "repo", "project", "workspace", "root", "path")):
            return ("dir", [prefix + d for d in DIRS], False, False)
        if "mount" in name:
            return ("mount", KINDS["mount"][0], False, False)
        if "key" in name:
            return ("key", KINDS["key"][0], False, False)
        if any(w in name for w in ("output", "target", "destination", "new")):
            return ("newfile", [prefix + v for v in NEWFILES], False, False)
        if any(w in name for w in ("file", "input", "source", "script", "binary", "executable", "config", "log",
                                    "archive", "document", "image", "video", "audio")):
            return ("file", [prefix + v for v in FILES], False, False)
        return None
    key = raw
    if key in NAME_MAP:
        kind = NAME_MAP[key]
        if kind == "pkg":
            kind = _page_pkg_kind(page)
        return (kind, KINDS[kind][0], False, False)
    if key in LITERALS:
        return ("lit", [key], False, True)
    if key in NUM_NAMES:
        return ("num", ["5", "10", "20", "3"], False, False)
    if re.fullmatch(r"\d+", key):
        n = int(key)
        vals = [key] + [str(v) for v in (n * 2, max(1, n // 2), n + 5) if str(v) != key]
        return ("num", vals, False, False)
    if re.fullmatch(r"\d+[smhdkKMGT]?[bB]?", key):
        return ("num", [key], False, True)
    return None


def convert_example(platform, page, idx, desc, cmd):
    """-> dict with command template, slots, pools, alternatives, wording/explanation template; or None."""
    STATS["examples"] += 1
    if HELP_RE.search(desc) or "--help" in cmd or re.search(r"(^|\s)(-h|--version|-V)(\s|$)", cmd):
        STATS["drop_help_version"] += 1
        return None
    if re.match(r"^[<:]", cmd) or re.search(r"<(Ctrl|Esc|Enter|Tab|Alt|Cmd|Shift|Space)", cmd):
        STATS["drop_keybinding"] += 1
        return None
    if DROP_DESC_RE.search(desc):
        STATS["drop_interactive"] += 1
        return None
    if re.search(r"password|passphrase|secret|token|api_key", cmd, re.I):
        STATS["drop_secret"] += 1
        return None
    d = clean_desc(desc)
    if not d or len(d) > 90 or len(d.split()) < 2:
        STATS["drop_desc_len"] += 1
        return None
    slots, pools, alts = {}, {}, []
    counter = Counter()
    out_cmd, long_cmd = [], []
    pos = 0
    phs = list(PH_RE.finditer(cmd))
    for m in phs:
        out_cmd.append(cmd[pos:m.start()])
        long_cmd.append(cmd[pos:m.start()])
        pos = m.end()
        c = classify_placeholder(m.group(1), page)
        if c is None:
            STATS["drop_placeholder"] += 1
            STATS[f"unknown_ph:{m.group(1)[:30]}"] += 1
            return None
        if c[0] == "alt":
            out_cmd.append(c[1][0])
            long_cmd.append(c[1][1])
            alts.append(c[1])
            continue
        kind, values, is_list, fixed = c
        nxt = re.match(r"^\.(\w+)", cmd[m.end():])
        if nxt and kind in ("file", "newfile", "dir"):
            values = ["archive", "backup", "photos", "report", "project"] if kind != "newfile" else ["output", "result"]
            kind = "file" if kind == "dir" else kind
        counter[kind] += 1
        slot = f"{kind}_{counter[kind]}"
        slots[slot] = {"kind": kind, "list": is_list, "fixed": fixed,
                       "mention": NUM_NAMES.get(m.group(1).strip(), "{v}")}
        pools[slot] = list(values)
        out_cmd.append("{{" + slot + "}}")
        long_cmd.append("{{" + slot + "}}")
    out_cmd.append(cmd[pos:])
    long_cmd.append(cmd[pos:])
    command = "".join(out_cmd).strip()
    alt_long = "".join(long_cmd).strip()
    if "{{" in re.sub(r"\{\{\w+\}\}", "", command) or len(command) > 200:
        STATS["drop_command"] += 1
        return None
    # numbers that already appear in the description stay fixed
    for slot, info in slots.items():
        if info["kind"] == "num" and pools[slot][0] in d:
            pools[slot] = pools[slot][:1]
            info["fixed"] = True
    # work slot values into the description
    text = d
    unplaced = []
    raw_of = {}
    for m in phs:
        c = classify_placeholder(m.group(1), page)
        if c and c[0] != "alt":
            raw_of.setdefault(m.group(1), None)
    literal_done = set()
    k_count = Counter()
    for m in phs:
        c = classify_placeholder(m.group(1), page)
        if not c or c[0] == "alt":
            continue
        k_count[c[0]] += 1
        slot = f"{c[0]}_{k_count[c[0]]}"
        raw = m.group(1)
        if slot in slots and re.fullmatch(r"[\w/]+", raw) and len(raw) > 2 and re.search(r"[A-Z0-9_/]", raw) and \
                re.search(rf"(?<![\w/]){re.escape(raw)}(?![\w/])", text) and raw not in ("file", "user", "port", "host"):
            text = re.sub(rf"(?<![\w/]){re.escape(raw)}(?![\w/])", "{{" + slot + "}}", text, count=1)
            literal_done.add(slot)
    for slot, info in slots.items():
        if slot in literal_done:
            continue
        kind = info["kind"]
        if kind in ("num", "lit") and info["fixed"]:
            if pools[slot][0] in text:
                continue
            unplaced.append(slot)
            continue
        if kind == "num":
            unplaced.append(slot)
            continue
        rx = NOUN_RX.get(kind)
        placed = False
        if rx:
            mm = re.search(rx, text, re.I)
            if mm and not info["list"]:
                before = text[:mm.start()].split()[-1:] or [""]
                if mm.group(0).lower().endswith("s") and not mm.group(0).lower().endswith(("ss", "ess", "us")) \
                        or before[0].lower() in ("two", "multiple", "several", "all", "each", "every", "both", "many", "or"):
                    mm = None
            if mm and "{{" not in mm.group(0):
                noun = KINDS[kind][1]
                rep = "{{" + slot + "}}" if kind in BARE else f"{noun} {{{{{slot}}}}}"
                text = text[:mm.start()] + rep + text[mm.end():]
                placed = True
        if not placed:
            unplaced.append(slot)
    if unplaced:
        bits = []
        for slot in unplaced:
            kind = slots[slot]["kind"]
            noun = KINDS[kind][1]
            if kind == "num":
                bits.append(slots[slot].get("mention", "{v}").format(v="{{" + slot + "}}"))
            else:
                bits.append("{{" + slot + "}}" if kind in BARE or kind == "lit" else f"{noun} {{{{{slot}}}}}")
        with_vals = text + " (" + ", ".join(bits) + ")"
    else:
        with_vals = text
    explanation = third_person(with_vals) + "."
    STATS["kept"] += 1
    return {"command": command, "alt_long": alt_long if alts else "", "pools": pools, "slots": slots,
            "wording": with_vals, "plain": d, "explanation": explanation, "had_alts": bool(alts)}


def _allowed(name, platform, os_name):
    if platform == "osx":
        return name in L.OSX_ONLY and name not in L.OSX_DENY
    if platform == "linux":
        if name in L.LINUX_PREFIX_DENY:
            return False
        return name in L.LINUX_ONLY or any(name.startswith(p) for p in L.LINUX_PREFIXES)
    # common
    if name in L.PREFIX_DENY:
        return False
    if os_name == "macos" and name in L.NOT_MAC:
        return False
    if os_name == "debian" and name in L.NOT_LINUX:
        return False
    if name in L.COMMON_BOTH:
        return True
    if name == "brew" or any(name.startswith(p) for p in L.MAC_ONLY_PREFIXES):
        return os_name == "macos"
    for p in L.COMMON_PREFIXES:
        if name.startswith(p):
            if p in ("systemctl-", "journalctl-", "apt-", "ip-", "ufw-"):
                return os_name == "debian"
            return True
    return False


def pages_for(os_name):
    """-> list of (platform, path) following the platform-overrides-common rule."""
    plat = "linux" if os_name == "debian" else "osx"
    chosen = {}
    common_dir, plat_dir = TLDR_DIR / "pages" / "common", TLDR_DIR / "pages" / plat
    for path in sorted(common_dir.glob("*.md")):
        if _allowed(path.stem, "common", os_name):
            chosen[path.stem] = ("common", path)
    for path in sorted(plat_dir.glob("*.md")):
        if _allowed(path.stem, plat, os_name):
            chosen[path.stem] = (plat, path)
        elif path.stem in chosen:
            del chosen[path.stem]    # a platform page exists but we don't want it: don't fall back to common
    return [chosen[k] for k in sorted(chosen)]


def tldr_tasks():
    """All tldr-derived TaskDefs for both OSes."""
    if not TLDR_DIR.exists():
        raise SystemExit(f"tldr pages missing at {TLDR_DIR}: run python3 dataset/v2/make.py fetch")
    out = []
    for os_name in ("debian", "macos"):
        for platform, path in pages_for(os_name):
            page = parse_page(path)
            text = path.read_text(encoding="utf-8")
            if re.search(r"git-extras|alias of|not meant to be (invoked|called|run) manually|should not be (invoked|called) manually|"
                         r"daemon", page["summary"], re.I):
                STATS["drop_alias_daemon_page"] += 1
                continue
            name = page["name"]
            tool = name.replace("-", " ", 1) if any(name.startswith(p) for p in L.COMMON_PREFIXES + L.LINUX_PREFIXES + L.MAC_ONLY_PREFIXES) else name
            for i, (desc, cmd) in enumerate(page["examples"]):
                ex = convert_example(platform, name, i, desc, cmd)
                if not ex:
                    continue
                sample = re.sub(r"\{\{(\w+)\}\}", lambda m: ex["pools"][m.group(1)][0], ex["command"])
                if policy.block_reason(sample):
                    STATS["drop_hard_block"] += 1
                    continue
                safety = policy.classify(sample, "safe")
                alts = []
                if ex["alt_long"] and os_name == "debian" and ex["alt_long"] != ex["command"]:
                    alts.append(ex["alt_long"])
                base = [ex["wording"]]
                bases_tool = [f"{ex['wording']} with {tool}", f"{tool}: {ex['wording']}", f"use {tool} to {ex['wording']}"]
                out.append(TaskDef(
                    task_id=f"tldr.{platform}.{name}.{i}",
                    family=f"tldr.{name}",
                    os=os_name,
                    command=ex["command"],
                    explanation=ex["explanation"],
                    wordings=base,
                    extra_wordings=bases_tool,
                    safety=safety,
                    alternatives=alts,
                    pools=ex["pools"],
                    source=f"tldr:{platform}/{name}",
                    common=False,
                    verified_hint="tldr-osx" if os_name == "macos" else "",
                    tool=tool,
                    meta={"tldr_desc": desc, "tldr_command": cmd},
                ))
    return out
