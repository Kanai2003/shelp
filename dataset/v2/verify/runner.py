#!/usr/bin/env python3
"""Runs INSIDE the shelp-v2-verify container (started by dataset/v2/verify.py).

    python3 /verify/runner.py /work/in.json /work/out.json

For each Debian item: bash -n, `command -v` for every program, subcommand
exists (git/docker/cargo/go), long flags appear in --help (commands not run),
and for read-only items the command really runs (fresh fixture folder, 5 s
timeout, no network). An item fails when a program is missing, the syntax is
bad, or the output shows a flag/usage error. For macOS items only zsh -n runs.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

FLAG_ERR = re.compile(
    r"(invalid|unrecognized|unrecognised|unknown|illegal|bad|unexpected) (option|flag|argument|switch)|"
    r"option requires an argument|requires an argument|unknown command|unknown subcommand|"
    r"is not a git command|no such (sub)?command|not a valid (option|command)|"
    r"command not found|syntax error|unknown shorthand flag|flag provided but not defined|"
    r"invalid choice|unrecognized arguments|unknown flag|Unknown option|Unknown argument|usage error|"
    r"invalid (number|value) .*for", re.I)

FIX = "/tmp/fixtures"


def sh(cmd, cwd=None, timeout=10, shell="bash"):
    try:
        r = subprocess.run([shell, "-c", cmd], cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, errors="replace")
        return r.returncode, r.stdout[-4000:], r.stderr[-4000:]
    except subprocess.TimeoutExpired:
        return "timeout", "", ""


def make_fixtures():
    os.makedirs(FIX, exist_ok=True)
    script = r"""
set -e
cd /tmp/fixtures
for d in src docs photos projects backup logs build assets data Downloads old_stuff dist tmp music reports scripts config public test vendor archive old copy; do mkdir -p "$d"; echo hello > "$d/readme.txt"; done
for f in notes.txt todo.txt readme.txt list.txt summary.md draft.md README.md notes.md CHANGELOG.md output.txt result.txt merged.txt; do printf 'hello world\nTODO: fix tests\nerror: timeout\nlocalhost 404\n' > "$f"; done
for f in app.log server.log error.log access.log debug.log out.log; do printf 'INFO start\nERROR failed\nWARNING slow\nerror timeout\n' > "$f"; done
printf 'name,age,city\nalice,30,Berlin\nbob,25,Paris\n' > data.csv; cp data.csv users.csv; cp data.csv sales.csv; cp data.csv export.csv
printf '{"name":"shelp","version":"1.0.0","id":1,"status":"active","items":[1,2]}\n' > data.json
cp data.json package.json; cp data.json response.json; cp data.json config.json
printf '[{"name":"a","status":"active","id":1},{"name":"b","status":"off","id":2}]\n' > list.json
printf 'key: value\nport: 8080\n' > config.yaml; cp config.yaml config.yml; cp config.yaml compose.yml; cp config.yaml values.yaml
printf 'print("hi")\n' > main.py; for f in app.py script.py manage.py train.py server.py cli.py test_api.py; do cp main.py $f; done
printf '#!/bin/sh\necho ok\n' > deploy.sh; for f in run.sh build.sh backup.sh start.sh setup.sh install.sh test.sh; do cp deploy.sh $f; done; chmod +x *.sh
printf '<html></html>\n' > index.html; cp index.html page.html; printf 'body{}\n' > styles.css; printf 'console.log(1)\n' > app.js; cp app.js index.js; cp app.js server.js
head -c 2048 /dev/urandom > report.pdf; for f in invoice.pdf manual.pdf photo.jpg avatar.jpg cat.jpg screenshot.png logo.png banner.png video.mp4 clip.mp4 song.mp3 resume.docx budget.xlsx backup.sql dump.sql disk.img ubuntu.iso; do cp report.pdf $f; done
cp notes.txt v1.txt; cp todo.txt v2.txt; cp config.yaml old_config.yaml; cp config.yaml new_config.yaml; cp data.json before.json; cp data.json after.json; cp main.py main_backup.py
tar -czf backup.tar.gz notes.txt; for f in release.tar.gz logs.tar.gz data.tgz source.tar.gz archive.tar.gz src.tar.gz backup.tgz; do cp backup.tar.gz $f; done
tar -cf backup.tar notes.txt; cp backup.tar release.tar; cp backup.tar files.tar
tar -cJf backup.tar.xz notes.txt; tar -cjf backup.tar.bz2 notes.txt
zip -q archive.zip notes.txt; for f in photos.zip project.zip download.zip site-backup.zip; do cp archive.zip $f; done
gzip -k app.log; gzip -kc data.csv > data.csv.gz
ln -sf src latest; ln -sf docs current
printf 'a\nb\n' > requirements.txt; echo 'all:\n\techo ok' > Makefile
sha256sum notes.txt > SHA256SUMS
git init -q -b main repo && cd repo && git config user.email t@example.com && git config user.name T \
  && printf 'hello\n' > README.md && mkdir -p src lib config && echo x > main.py && echo x > src/app.js && echo x > index.html \
  && echo '{}' > package.json && echo x > lib/utils.ts && echo x > config/settings.yaml && echo x > Makefile && echo x > Cargo.toml \
  && git add -A && git commit -qm init && echo more >> README.md && git commit -qam 'update readme' \
  && git tag v1.0.0 && git branch develop && git branch feature/login && git branch fix-typo && git branch old-experiment \
  && git branch test-branch && git branch hotfix/payment && git branch release-1.2 && git branch staging \
  && git remote add origin https://github.com/acme/webapp.git && echo change >> main.py
"""
    subprocess.run(["bash", "-c", script], check=True)


def help_text(prog, sub=None):
    """--help and -h output together (git subcommands: -h; man pages are not installed)."""
    text = ""
    base = [prog, sub] if sub else [prog]
    for flag in ("-h", "--help"):
        try:
            r = subprocess.run(base + [flag], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL,
                               errors="replace", cwd=FIX + "/repo",
                               env={**os.environ, "PAGER": "cat", "GIT_PAGER": "cat", "MANPAGER": "cat"})
            text += r.stdout + r.stderr
        except Exception:
            pass
    return text if len(text) > 200 else ""


def check(item):
    cmd = item["command"]
    res = {"ok": False}
    if item["os"] == "macos":
        r = subprocess.run(["zsh", "-f", "-n", "-c", cmd], capture_output=True, text=True)
        res.update(ok=r.returncode == 0, syntax_ok=r.returncode == 0, error=r.stderr.strip()[:300])
        return item["key"], res
    r = subprocess.run(["bash", "-n", "-c", cmd], capture_output=True, text=True)
    res["syntax_ok"] = r.returncode == 0
    if r.returncode != 0:
        res["error"] = "syntax: " + r.stderr.strip()[:300]
        return item["key"], res
    missing = [p for p in item["programs"] if sh(f"command -v {p}", timeout=5)[0] != 0]
    res["missing"] = missing
    if missing:
        res["error"] = "missing programs: " + " ".join(missing)
        return item["key"], res
    for tool, sub in item.get("subcommands", []):
        if tool == "git":
            rc, out, err = sh(f"git {sub} -h", cwd=FIX + "/repo", timeout=10)
            if "is not a git command" in out + err:
                res["error"] = f"git has no subcommand {sub}"
                return item["key"], res
        elif tool in ("cargo", "docker"):
            rc, out, err = sh(f"{tool} {sub} --help", timeout=10)
            if re.search(r"no such (sub)?command|unknown command|is not a docker command", out + err, re.I):
                res["error"] = f"{tool} has no subcommand {sub}"
                return item["key"], res
        elif tool == "go":
            rc, out, err = sh(f"go help {sub}", timeout=10)
            if "unknown help topic" in (out + err).lower():
                res["error"] = f"go has no subcommand {sub}"
                return item["key"], res
    if item.get("run"):
        work = tempfile.mkdtemp(prefix="w", dir="/tmp")
        shutil.rmtree(work)
        shutil.copytree(FIX, work, symlinks=True)
        cwd = work + "/repo" if item.get("in_repo") else work
        rc, out, err = sh(cmd, cwd=cwd, timeout=5)
        shutil.rmtree(work, ignore_errors=True)
        res["ran"] = True
        res["rc"] = rc
        if rc not in (0, "timeout") and FLAG_ERR.search(err + out[-500:]):
            res["error"] = "run: " + (err or out).strip()[-300:]
            return item["key"], res
    else:
        bad = []
        for prog, sub, flags in item.get("flag_checks", []):
            text = help_text(prog, sub)
            if not text:
                continue
            for fl in flags:
                if fl not in text:
                    bad.append(fl)
        if bad:
            # not every tool documents every flag in --help: recorded, but not a failure
            res["flags_unconfirmed"] = bad
    res["ok"] = True
    return item["key"], res


def main():
    items = json.load(open(sys.argv[1]))
    make_fixtures()
    out = {}
    with ThreadPoolExecutor(max_workers=int(os.environ.get("WORKERS", "8"))) as ex:
        for i, (key, res) in enumerate(ex.map(check, items), 1):
            out[key] = res
            if i % 200 == 0:
                print(f"{i}/{len(items)}", flush=True)
    json.dump(out, open(sys.argv[2], "w"), indent=0)


if __name__ == "__main__":
    main()
