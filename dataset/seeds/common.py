"""Shared building blocks for seed tasks.

A *task* is one thing a user wants to do ("show my local IP"). It holds:
  - several ways a user might phrase the request,
  - the command for each OS,
  - a one-line explanation,
  - a safety label.

Requests, commands and explanations may contain slots like {{port}}. build.py
fills them with values from POOLS (or from a task's own pools) so one task turns
into many training rows with different file names, ports, hosts, and so on.

Pool entries can be plain strings, or dicts that set several linked slots at
once, e.g. {"size_h": "100MB", "size": "100M"} so the request says "100MB"
while the command says "+100M".
"""

from dataclasses import dataclass, field

OSES = ("macos", "debian")
SHELLS = {"macos": "zsh", "debian": "bash"}
SAFETY_LEVELS = ("safe", "confirm", "blocked")


@dataclass
class Task:
    id: str
    category: str
    requests: dict  # os -> list[str]
    commands: dict  # os -> str; "" means "no command" (refusal)
    explanations: dict  # os -> str
    safety: dict  # os -> "safe" | "confirm" | "blocked"
    pools: dict = field(default_factory=dict)

    @property
    def oses(self):
        return [o for o in OSES if o in self.commands]


def _per_os(value, oses):
    """A plain value applies to every OS; a (mac, debian) tuple splits it."""
    if isinstance(value, tuple):
        return dict(zip(OSES, value))
    return {o: value for o in oses}


def _requests(value, oses):
    """A list is shared by both OSes; a dict may add OS-specific phrasings
    under "macos"/"debian" next to the shared "both" list."""
    if isinstance(value, list):
        return {o: list(value) for o in oses}
    shared = value.get("both", [])
    return {o: shared + value.get(o, []) for o in oses}


def factory(category):
    """Returns (T, R) helpers bound to a category.

    T(...) defines a normal command task.
    R(...) defines a refusal: no command, safety "blocked".
    """

    def T(id, requests, *, both=None, mac=None, deb=None, explain,
          safety="safe", pools=None):
        commands = {}
        if both is not None:
            commands = {"macos": both, "debian": both}
        if mac is not None:
            commands["macos"] = mac
        if deb is not None:
            commands["debian"] = deb
        oses = [o for o in OSES if o in commands]
        return Task(
            id=f"{category}.{id}",
            category=category,
            requests=_requests(requests, oses),
            commands=commands,
            explanations=_per_os(explain, oses),
            safety=_per_os(safety, oses),
            pools=pools or {},
        )

    def R(id, requests, *, explain, pools=None):
        oses = list(OSES)
        return Task(
            id=f"{category}.{id}",
            category=category,
            requests=_requests(requests, oses),
            commands={o: "" for o in oses},
            explanations=_per_os(explain, oses),
            safety={o: "blocked" for o in oses},
            pools=pools or {},
        )

    return T, R


# ---------------------------------------------------------------------------
# Slot value pools. Keep values realistic and free of spaces unless the
# command quotes them.
# ---------------------------------------------------------------------------

POOLS = {
    "file": ["notes.txt", "report.pdf", "data.csv", "photo.jpg", "config.yaml",
             "main.py", "invoice.pdf", "todo.txt", "video.mp4", "resume.docx"],
    "tf": ["notes.txt", "app.log", "data.csv", "config.yaml", "main.py",
           "README.md", "todo.txt", "server.log", "index.html",
           "requirements.txt"],
    "newfile": ["notes_old.txt", "final.txt", "draft.md", "backup.csv",
                "report_v2.pdf"],
    "dir": ["src", "Downloads", "projects", "logs", "build", "photos", "docs",
            "backup", "old_stuff", "assets"],
    "dest": ["backup", "archive", "/tmp", "old", "~/Desktop"],
    "ext": ["py", "js", "txt", "log", "md", "json", "jpg", "csv", "pdf", "png"],
    "size_h": [{"size_h": "100MB", "size": "100M"},
               {"size_h": "500MB", "size": "500M"},
               {"size_h": "1GB", "size": "1G"},
               {"size_h": "50MB", "size": "50M"},
               {"size_h": "10MB", "size": "10M"}],
    "days": ["2", "3", "7", "14", "30"],
    "n": ["5", "10", "20", "50", "100"],
    "port": ["3000", "8080", "5432", "8000", "5173", "9000", "4000", "6379",
             "8888"],
    "pkg": ["htop", "wget", "jq", "tree", "ripgrep", "ffmpeg", "tmux",
            "neovim", "nmap", "imagemagick", "btop", "unzip"],
    "pat": ["TODO", "error", "ERROR", "localhost", "FIXME", "timeout",
            "warning", "import", "404", "deprecated"],
    "old": ["foo", "localhost", "http:", "v1", "dev", "colour"],
    "new": ["bar", "127.0.0.1", "https:", "v2", "prod", "color"],
    "host": ["google.com", "github.com", "8.8.8.8", "1.1.1.1", "example.com",
             "192.168.1.1"],
    "domain": ["google.com", "github.com", "example.com", "wikipedia.org",
               "apple.com"],
    "url": ["https://example.com/file.zip", "https://example.com/data.json",
            "https://example.org/report.pdf",
            "https://example.com/images/logo.png",
            "https://example.net/dataset.tar.gz"],
    "api": ["https://api.example.com/users", "http://localhost:3000/health",
            "https://httpbin.org/get", "http://localhost:8080/api/items"],
    "proc": ["node", "python3", "java", "ruby", "postgres",
             "firefox", "code"],
    "pid": ["1234", "4821", "23817", "9052", "31337"],
    "script": ["deploy.sh", "run.sh", "build.sh", "backup.sh", "start.sh"],
    "bin": ["python3", "node", "git", "docker", "java", "npm", "code", "go"],
    "manbin": ["tar", "grep", "find", "rsync", "ssh", "awk", "chmod", "curl",
               "sed"],
    "word": ["git", "docker", "ssh", "npm", "python", "kubectl"],
    "user": ["alice", "bob", "deploy", "ubuntu", "admin", "pi"],
    "server": ["192.168.1.20", "myserver.local", "10.0.0.5",
               "dev.example.com", "raspberrypi.local"],
    "branch": ["main", "develop", "feature/login", "fix-typo", "release-1.2",
               "hotfix/payment"],
    "oldbranch": ["feature/login", "fix-typo", "old-experiment",
                  "hotfix/payment", "test-branch"],
    "msg": ["fix login bug", "update readme", "add unit tests",
            "initial commit", "refactor api client", "bump version"],
    "srcfile": ["main.py", "src/app.js", "index.html", "README.md",
                "package.json", "lib/utils.ts"],
    "repo": ["https://github.com/acme/webapp.git",
             "git@github.com:acme/api.git",
             "https://gitlab.com/team/tools.git"],
    "ver": ["1.0.0", "2.1.0", "0.3.1", "1.4.2"],
    "gitname": ["Alex Kim", "Sam Lee", "Jordan Diaz", "Priya Shah"],
    "email": ["alex@example.com", "sam@example.com", "dev@example.org"],
    "zip": ["archive.zip", "photos.zip", "project.zip", "download.zip",
            "site-backup.zip"],
    "tgz": ["backup.tar.gz", "release.tar.gz", "data.tgz", "logs.tar.gz",
            "source.tar.gz"],
    "log": ["app.log", "server.log", "error.log", "access.log", "debug.log"],
    "csv": ["data.csv", "users.csv", "sales.csv", "export.csv"],
    "json": ["data.json", "package.json", "response.json", "config.json"],
    "key": ["name", "version", "id", "status"],
    "svc": ["nginx", "mysql"],
    "ctr": ["web", "db", "api", "redis", "worker"],
    "py": ["main.py", "app.py", "script.py", "manage.py", "train.py"],
    "pypkg": ["requests", "numpy", "pandas", "flask", "pytest"],
    "npmpkg": ["typescript", "pnpm", "nodemon", "prettier", "eslint"],
    "ts": ["1700000000", "1735689600", "1600000000", "1672531200"],
    "expr": ["1234 * 5678", "2^10", "(17 + 25) / 3", "3.5 * 12", "100 / 7"],
    "vid": [{"vid": "clip.mov", "vidbase": "clip"},
            {"vid": "recording.mov", "vidbase": "recording"},
            {"vid": "video.mkv", "vidbase": "video"},
            {"vid": "talk.webm", "vidbase": "talk"}],
    "img": ["photo.jpg", "screenshot.png", "banner.png", "avatar.jpg"],
    "vol": ["USB", "BACKUP", "SANDISK", "KINGSTON"],
    "line": ["buy milk", "TODO: fix tests", "hello world", "call the bank"],
    "link": ["latest", "current", "shortcut"],
    "p_h": [{"p_h": "~/bin", "p": "$HOME/bin"},
            {"p_h": "~/.local/bin", "p": "$HOME/.local/bin"},
            {"p_h": "/opt/tools/bin", "p": "/opt/tools/bin"}],
    "cmdw": ["df -h", "date", "ls -l", "uptime"],
    "pair": [{"pair": "v1.txt and v2.txt", "a": "v1.txt", "b": "v2.txt"},
             {"pair": "old_config.yaml and new_config.yaml",
              "a": "old_config.yaml", "b": "new_config.yaml"},
             {"pair": "before.json and after.json", "a": "before.json",
              "b": "after.json"},
             {"pair": "main.py and main_backup.py", "a": "main.py",
              "b": "main_backup.py"}],
    "app": [{"app": "VS Code", "cask": "visual-studio-code"},
            {"app": "Firefox", "cask": "firefox"},
            {"app": "iTerm2", "cask": "iterm2"},
            {"app": "VLC", "cask": "vlc"},
            {"app": "Rectangle", "cask": "rectangle"}],
    "disk": ["disk4", "disk5", "disk6"],
    "dev": ["/dev/sdb1", "/dev/sdc1"],
}
