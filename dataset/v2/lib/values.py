"""Slot value pools for v2.

Starts from v1's pools (dataset/v1/seeds/common.py, imported read-only) and adds
more variety. Pool entries are strings, or dicts that set several linked slots
at once (e.g. {"days_h": "a week", "days": "7"}).
"""

import copy

from .paths import v1_imports

with v1_imports():
    from seeds.common import POOLS as V1_POOLS

POOLS = copy.deepcopy(V1_POOLS)

_EXTRA = {
    "file": ["notes.txt", "report.pdf", "data.csv", "photo.jpg", "config.yaml", "main.py", "invoice.pdf",
             "todo.txt", "video.mp4", "resume.docx", "budget.xlsx", "slides.key", "draft.md", "server.log",
             "backup.sql", "index.html", "styles.css", "app.js", "notes.md", "results.json"],
    "dir": ["src", "Downloads", "projects", "logs", "build", "photos", "docs", "backup", "old_stuff", "assets",
            "dist", "tmp", "music", "reports", "data", "scripts", "config", "public", "test", "vendor"],
    "ext": ["py", "js", "txt", "log", "md", "json", "jpg", "csv", "pdf", "png", "ts", "go", "rs", "sh", "yaml",
            "html", "css", "mp4", "zip", "tmp"],
    "days": ["1", "2", "3", "5", "7", "10", "14", "30", "60", "90", "180", "365"],
    "mins": ["5", "10", "15", "30", "60", "120"],
    "n": ["3", "5", "10", "15", "20", "25", "50", "100"],
    "lines": ["5", "10", "20", "30", "50", "100", "200"],
    "port": ["3000", "8080", "5432", "8000", "5173", "9000", "4000", "6379", "8888", "3306", "5000", "4200",
             "8081", "27017", "9200", "1883", "8443", "3001"],
    "pkg": ["htop", "wget", "jq", "tree", "ripgrep", "ffmpeg", "tmux", "neovim", "nmap", "imagemagick", "btop",
            "unzip", "curl", "git", "fzf", "bat", "httpie", "ncdu", "sqlite3", "redis"],
    "proc": ["node", "python3", "java", "ruby", "postgres", "firefox", "code", "chrome", "slack", "nginx",
             "redis-server", "spotify", "zoom", "docker"],
    "user": ["alice", "bob", "deploy", "ubuntu", "admin", "pi", "carol", "dev", "git", "maria"],
    "server": ["192.168.1.20", "myserver.local", "10.0.0.5", "dev.example.com", "raspberrypi.local",
               "203.0.113.10", "build.example.org", "nas.local", "staging.example.com"],
    "branch": ["main", "develop", "feature/login", "fix-typo", "release-1.2", "hotfix/payment", "feature/search",
               "bugfix/header", "staging", "experiment"],
    "pat": ["TODO", "error", "ERROR", "localhost", "FIXME", "timeout", "warning", "import", "404", "deprecated",
            "password", "failed", "api_key", "WARN", "Exception", "user_id"],
    "svc": ["nginx", "mysql", "ssh", "docker", "postgresql", "redis", "apache2", "cron", "cups", "bluetooth"],
    "ctr": ["web", "db", "api", "redis", "worker", "app", "nginx", "postgres", "cache", "frontend"],
    "image": ["nginx", "postgres:16", "redis:7", "ubuntu:22.04", "node:20", "python:3.12", "alpine",
              "mysql:8", "busybox", "httpd"],
    "py": ["main.py", "app.py", "script.py", "manage.py", "train.py", "server.py", "cli.py", "test_api.py"],
}
for k, v in _EXTRA.items():
    merged = list(dict.fromkeys(list(POOLS.get(k, [])) + v)) if k in POOLS and isinstance(POOLS[k][0], str) else v
    POOLS[k] = merged

POOLS.update({
    "file2": ["todo.txt", "summary.md", "output.csv", "notes_old.txt", "list.txt", "changes.diff"],
    "remote": ["origin", "upstream"],
    "tag": ["v1.0.0", "v2.1.0", "v0.3.1", "v1.4.2", "release-2024", "v3.0.0-rc1"],
    "commit": ["a1b2c3d", "9f8e7d6", "4c3b2a1", "e5f6a7b", "1234abc"],
    "group": ["docker", "sudo", "staff", "developers", "www-data", "audio"],
    "num": ["2", "3", "4", "5", "8", "10", "12", "20", "25", "100"],
    "envvar": ["NODE_ENV", "DATABASE_URL", "API_KEY", "PORT", "DEBUG", "EDITOR", "JAVA_HOME", "GOPATH"],
    "envval": ["production", "development", "8080", "true", "vim", "1"],
    "db": ["myapp", "shop", "analytics", "users_db", "blog"],
    "volume": ["pgdata", "app_data", "redis_data", "uploads"],
    "network": ["backend", "app_net", "frontend_net"],
    "ip": ["192.168.1.20", "10.0.0.5", "192.168.0.1", "172.16.0.10", "8.8.8.8", "1.1.1.1"],
    "hostname": ["devbox", "workstation", "web01", "pi-server", "macbook-pro"],
    "cmd": ["ls -l", "df -h", "uptime", "date", "free -h", "make", "npm test", "ps aux"],
    "word": ["git", "docker", "ssh", "npm", "python", "kubectl", "tar", "curl"],
    "size": [{"size_h": "100MB", "size": "100M"}, {"size_h": "500MB", "size": "500M"},
             {"size_h": "1GB", "size": "1G"}, {"size_h": "50MB", "size": "50M"},
             {"size_h": "10MB", "size": "10M"}, {"size_h": "200MB", "size": "200M"},
             {"size_h": "2GB", "size": "2G"}, {"size_h": "1MB", "size": "1M"}, {"size_h": "5GB", "size": "5G"}],
    "sysdir": ["/var/log", "/etc", "/tmp", "/opt", "/var/www", "/usr/local", "/srv", "/var/lib/docker",
               "/home", "~/Downloads", "~/Documents", "~/Desktop", "~/projects", "~/.config"],
    "logdir": ["/var/log", "/var/log/nginx", "~/logs", "/opt/app/logs", "/tmp", "logs"],
    "mode": [{"mode": "755", "mode_h": "755 (rwxr-xr-x)"}, {"mode": "644", "mode_h": "644 (rw-r--r--)"},
             {"mode": "600", "mode_h": "600 (owner read/write only)"}, {"mode": "700", "mode_h": "700"},
             {"mode": "775", "mode_h": "775"}, {"mode": "640", "mode_h": "640"}],
    "url": ["https://example.com/file.zip", "https://example.com/data.json", "https://example.org/report.pdf",
            "https://example.com/images/logo.png", "https://example.net/dataset.tar.gz",
            "https://downloads.example.com/installer.sh", "https://example.com/archive/v2.tar.gz",
            "https://cdn.example.org/fonts.zip"],
    "domain": ["google.com", "github.com", "example.com", "wikipedia.org", "apple.com", "cloudflare.com",
               "debian.org", "mozilla.org", "ubuntu.com"],
    "tz": ["Europe/Berlin", "America/New_York", "Asia/Tokyo", "Asia/Kolkata", "Europe/London", "Australia/Sydney"],
    "repo": ["https://github.com/acme/webapp.git", "git@github.com:acme/api.git",
             "https://gitlab.com/team/tools.git", "https://github.com/octo/dotfiles.git",
             "git@github.com:example/shop.git"],
    "gitfile": ["main.py", "src/app.js", "index.html", "README.md", "package.json", "lib/utils.ts",
                "config/settings.yaml", "Makefile", "src/server.go", "Cargo.toml"],
    "pypkg": ["requests", "numpy", "pandas", "flask", "pytest", "django", "fastapi", "black", "httpx", "rich"],
    "npmpkg": ["typescript", "nodemon", "prettier", "eslint", "express", "react", "lodash", "axios", "vite",
               "jest"],
    "crate": ["serde", "tokio", "clap", "anyhow", "rand", "reqwest"],
    "gomod": ["github.com/gin-gonic/gin", "github.com/spf13/cobra", "golang.org/x/sync",
              "github.com/stretchr/testify"],
    "script": ["deploy.sh", "run.sh", "build.sh", "backup.sh", "start.sh", "setup.sh", "install.sh", "test.sh"],
    "volname": ["USB", "BACKUP", "SANDISK", "KINGSTON", "Untitled", "Photos"],
    "cron": [{"cron_h": "every day at 2am", "cron": "0 2 * * *"},
             {"cron_h": "every hour", "cron": "0 * * * *"},
             {"cron_h": "every 5 minutes", "cron": "*/5 * * * *"},
             {"cron_h": "every monday at 9am", "cron": "0 9 * * 1"},
             {"cron_h": "at midnight every day", "cron": "0 0 * * *"}],
    "secs": ["5", "10", "30", "60", "300", "3600"],
    "hours": ["1", "2", "3", "8"],
    "wifi": ["HomeWiFi", "Office-5G", "CoffeeShop", "MyNetwork"],
    "app": [{"app": "VS Code", "cask": "visual-studio-code", "appname": "Visual Studio Code"},
            {"app": "Firefox", "cask": "firefox", "appname": "Firefox"},
            {"app": "iTerm2", "cask": "iterm2", "appname": "iTerm"},
            {"app": "VLC", "cask": "vlc", "appname": "VLC"},
            {"app": "Slack", "cask": "slack", "appname": "Slack"},
            {"app": "Google Chrome", "cask": "google-chrome", "appname": "Google Chrome"},
            {"app": "Spotify", "cask": "spotify", "appname": "Spotify"}],
    "macapp": ["Safari", "Finder", "Terminal", "Notes", "Calendar", "Mail", "Music", "Preview", "Xcode",
               "Slack", "Firefox", "Spotify"],
    "dev": ["/dev/sdb1", "/dev/sdc1", "/dev/sdb2", "/dev/sdd1"],
    "disk": ["disk2", "disk3", "disk4", "disk5", "disk6"],
    "iface": ["eth0", "wlan0", "enp3s0", "wlp2s0", "ens33"],
    "maciface": ["en0", "en1"],
})


def pool(name, task_pools=None):
    if task_pools and name in task_pools:
        return task_pools[name]
    if name in POOLS:
        return POOLS[name]
    # linked slot, e.g. "mode_h" lives in the dict entries of pool "mode"
    for source in (task_pools or {}, POOLS):
        for values in source.values():
            if values and isinstance(values[0], dict) and name in values[0]:
                return values
    return None


def longest_fill(values):
    """The longest string a pool can put into a text (for length checks)."""
    out = 0
    for v in values:
        if isinstance(v, dict):
            out = max(out, max(len(x) for x in v.values()))
        else:
            out = max(out, len(v))
    return out
