#!/usr/bin/env python3
"""Stage 2: verify catalog commands in Docker, then rewrite the catalog.

    python3 dataset/v2/verify.py            # only commands without a stored result
    python3 dataset/v2/verify.py --all      # re-check everything
    python3 dataset/v2/verify.py --no-docker  # just re-apply stored results

Debian: in an ubuntu:22.04 image (verify/Dockerfile, built on first use) every
command gets bash -n, `command -v` for each program, a subcommand check
(git/docker/cargo/go), and either a real run (safe commands: fresh fixture
folder, 5 s timeout, --network none) or a --help check of its long flags
(confirm commands are never run; flags missing from --help are recorded as "flags_unconfirmed" but do not fail). Pass -> verified "docker-ubuntu22.04";
fail -> the task is dropped from the catalog. Commands whose only problem is a
developer tool that is not in the image (VS Code, nvm, flask, ...) stay in the
catalog with verified "".
macOS: zsh -n inside the same image (no Mac available). tldr osx/common tasks
then count as "tldr-osx", curated ones as "manual"; syntax failures are dropped.

Results are stored in dataset/v2/verify/{debian,macos}.json (committed), keyed
by the concrete command, so the catalog rebuilds without Docker.
"""

import argparse
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.cmdparse import BUILTINS, head, programs, segments, _tokens
from lib.paths import BUILD, CACHE, VERIFY_DIR

IMAGE = "shelp-v2-verify:ubuntu22.04"
NO_RUN = {"vim", "vi", "nano", "less", "more", "top", "htop", "btop", "watch", "tmux", "screen", "ssh", "sftp",
          "telnet", "ftp", "mysql", "psql", "redis-cli", "irb", "man", "gdb", "ncdu", "iotop", "iftop", "nethogs",
          "fzf", "entr", "inotifywait", "tcpdump", "sudo", "su", "passwd", "visudo", "lynx", "w3m", "mtr", "nmtui",
          "vimdiff", "emacs", "ed", "info", "pager", "most", "zenity", "xdotool", "gnome-screenshot", "systemd-inhibit",
          "nc", "netcat", "socat", "ping", "traceroute", "tracepath", "dig", "host", "nslookup", "whois", "curl", "wget",
          "aria2c", "yt-dlp", "git-lfs", "scp", "rsync", "docker", "gh", "npm", "npx", "cargo", "go", "pip", "pip3",
          "apt", "apt-get", "apt-cache", "apt-file", "snap", "flatpak", "make", "cmake", "gcc", "clang", "mvn",
          "gradle", "java", "node", "python", "python3", "ruby", "perl", "sqlite3", "ffmpeg", "magick", "convert",
          "yes", "cat", "tail", "journalctl", "dmesg", "find", "du", "locate", "updatedb", "plocate", "xclip", "xsel",
          "xdg-open", "notify-send", "spd-say", "nmap", "iperf3", "ab", "hyperfine", "shutdown", "reboot", "at",
          "crontab", "systemctl", "loginctl", "timedatectl", "hostnamectl", "udisksctl", "upower", "pandoc", "strace",
          "ltrace", "valgrind", "perf", "sleep", "nohup", "timeout", "time", "openssl", "gpg", "ssh-keygen",
          "ssh-copy-id", "ssh-add", "ssh-agent", "rustup", "rustc", "gio", "tldr", "script", "flask", "uvicorn"}
# find/du/cat/tail etc. are excluded from *running* only because they can be slow or read stdin; they still get
# bash -n, command -v and the --help flag check.
RUN_OK_DESPITE = {"find", "du", "cat", "tail", "git", "sleep", "python3", "openssl", "make", "node", "time"}
DEV_TOOLS_NOT_IN_IMAGE = {"code", "nvm", "flask", "uvicorn", "black", "pnpm", "yarn", "bun", "deno", "poetry", "uv",
                          "pipx", "pytest", "brew", "kubectl", "terraform", "helm", "aws", "gcloud", "az", "podman",
                          "conda", "rbenv", "pyenv", "sdk", "gem", "bundle", "rails", "composer", "php", "dotnet",
                          "swift", "xcrun", "open", "pbcopy", "pbpaste", "say", "caffeinate", "speedtest",
                          "docker-compose", "tsc", "eslint", "prettier", "nodemon", "vite", "jest", "rg", "tldr",
                          "smartctl", "snap", "flatpak", "nmtui", "gnome-screenshot", "iwgetid", "spd-say",
                          "powerprofilesctl", "lynx",
                          # big packages left out of the image to keep it small
                          "ffmpeg", "ffprobe", "magick", "convert", "identify", "mogrify", "pandoc", "mvn", "gradle",
                          "java", "javac", "nmcli", "zenity", "valgrind", "gdb", "exiftool", "yt-dlp", "mysql", "psql",
                          "xrandr", "xdotool", "wmctrl", "udisksctl", "upower", "pactl",
                          # systemd-sysv (reboot/shutdown) is not installed in a container
                          "reboot", "shutdown", "halt", "poweroff", "runlevel", "telinit"}


def item_for(c):
    cmd = c["command"]
    progs = []
    for p in programs(cmd):
        if p in BUILTINS or p.startswith((".", "/", "~", "$")) or "{" in p:
            continue
        progs.append(p)
    progs = list(dict.fromkeys(progs))
    subs = []
    for seg in segments(cmd):
        h = head(seg)
        parts = h.split()
        if len(parts) == 2 and parts[0] in ("git", "docker", "cargo", "go"):
            subs.append(parts)
    first_progs = [p for p in progs if p not in ("sudo", "env", "nohup", "time", "xargs", "nice", "timeout", "watch")]
    run = (c["safety"] == "safe" and c["category"] == "shell"
           and not any(p in NO_RUN and p not in RUN_OK_DESPITE for p in progs)
           and not any(tok in cmd for tok in (" -f ", "--follow", " -i ", "--interactive", " -p", "--watch", " -F")))
    flag_checks = []
    segs = segments(cmd)
    if segs and first_progs:
        toks = _tokens(segs[0])
        while toks and toks[0] in ("sudo", "env", "nohup", "time", "nice"):
            toks = toks[1:]
        if toks:
            prog = toks[0]
            sub = None
            h = head(segs[0]).split()
            if len(h) == 2 and h[0] == prog:
                sub = h[1]
            longs = sorted({t.split("=")[0] for t in toks[1:] if t.startswith("--") and len(t) > 3})
            if longs and prog in progs:
                flag_checks.append([prog, sub, longs])
    return {"key": cmd, "os": "debian", "command": cmd, "programs": progs, "subcommands": subs, "run": run,
            "in_repo": cmd.startswith("git ") or " git " in cmd, "flag_checks": flag_checks}


def ensure_image():
    r = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True)
    if r.returncode != 0:
        print(f"building {IMAGE} (first run, takes a while) ...", flush=True)
        subprocess.run(["docker", "build", "-t", IMAGE, str(VERIFY_DIR)], check=True)


def run_container(items, tag):
    work = CACHE / "verify-work"
    work.mkdir(parents=True, exist_ok=True)
    (work / f"in-{tag}.json").write_text(json.dumps(items))
    cmd = ["docker", "run", "--rm", "--network", "none", "-e", "WORKERS=8",
           "-v", f"{VERIFY_DIR}:/verify:ro", "-v", f"{work}:/work", IMAGE,
           "python3", "/verify/runner.py", f"/work/in-{tag}.json", f"/work/out-{tag}.json"]
    subprocess.run(cmd, check=True)
    return json.loads((work / f"out-{tag}.json").read_text())


def load(os_name):
    p = VERIFY_DIR / f"{os_name}.json"
    return json.loads(p.read_text()) if p.exists() else {"image": IMAGE, "results": {}}


def save(os_name, data):
    data["results"] = dict(sorted(data["results"].items()))
    (VERIFY_DIR / f"{os_name}.json").write_text(json.dumps(data, indent=0, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--no-docker", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    import build as build_mod
    if not (BUILD / "candidates.jsonl").exists():
        build_mod.build(quiet=True)
    cands = [json.loads(l) for l in open(BUILD / "candidates.jsonl")]
    deb, mac = load("debian"), load("macos")
    if not args.no_docker:
        todo_deb = {}
        for c in cands:
            if c["os"] == "debian" and c["command"] and (args.all or c["command"] not in deb["results"]):
                todo_deb[c["command"]] = item_for(c)
        todo_mac = {c["command"]: {"key": c["command"], "os": "macos", "command": c["command"]}
                    for c in cands if c["os"] == "macos" and c["command"]
                    and (args.all or c["command"] not in mac["results"])}
        if todo_deb or todo_mac:
            ensure_image()
        if todo_deb:
            print(f"debian: checking {len(todo_deb)} commands in Docker ...", flush=True)
            out = run_container(list(todo_deb.values()), "debian")
            for k, r in out.items():
                miss = set(r.get("missing", []))
                if miss and miss <= DEV_TOOLS_NOT_IN_IMAGE:
                    r["unverifiable"] = True
                r["ran"] = r.get("ran", False)
                deb["results"][k] = r
            save("debian", deb)
        if todo_mac:
            print(f"macos: zsh -n on {len(todo_mac)} commands ...", flush=True)
            out = run_container(list(todo_mac.values()), "macos")
            mac["results"].update(out)
            save("macos", mac)
    # summary over current candidates
    st = Counter()
    fails = Counter()
    for c in cands:
        if not c["command"]:
            continue
        if c["os"] == "debian":
            r = deb["results"].get(c["command"])
            if r is None:
                st["debian_missing_result"] += 1
            elif r["ok"]:
                st["debian_pass"] += 1
                st["debian_pass_ran"] += bool(r.get("ran"))
            elif r.get("unverifiable"):
                st["debian_unverifiable_dev_tool"] += 1
            else:
                st["debian_fail"] += 1
                fails[(r.get("error") or "?").split(":")[0]] += 1
        else:
            r = mac["results"].get(c["command"])
            st["macos_syntax_ok" if r and r.get("syntax_ok") else "macos_syntax_fail" if r else "macos_missing_result"] += 1
    summary = {"counts": dict(st), "debian_fail_reasons": dict(fails), "seconds": round(time.time() - t0, 1)}
    (VERIFY_DIR / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    build_mod.build(quiet=True)
    print("catalog rewritten with verification results")


if __name__ == "__main__":
    main()
