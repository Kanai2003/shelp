#!/usr/bin/env python3
"""Write app/data/seed_catalog.jsonl: a small, hand-picked catalog in the v2 catalog format
(dataset/v2/CONTRACT.md), used by build-lookup.py until dataset/v2/catalog/ exists.

The tasks come from the curated v1 seeds (dataset/v1/seeds/*.py): only the ids in KEEP below,
which were reviewed by hand for being common and correct on Debian/Ubuntu (bash) and macOS (zsh).
EXTRA adds wordings. Everything is marked common=true, verified="manual".
Build time only; standard library + the repo's dataset/v1/seeds package.

Usage: app/scripts/make-seed-catalog.py [--out app/data/seed_catalog.jsonl]
       app/scripts/make-seed-catalog.py --include-uncommon --out /tmp/all.jsonl
         (also writes every other v1 task as common=false, verified="": build-lookup.py ignores
          them for the table but uses them as negative probes in --holdout-file)
"""

import argparse
import json
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
REPO = APP.parent
sys.path[:0] = [str(REPO / "dataset" / "v1"), str(REPO / "training")]
from seeds import ALL_TASKS  # noqa: E402
from seeds.common import POOLS  # noqa: E402

KEEP = """
files.list files.list_hidden files.list_dir files.sort_size files.sort_time files.find_name files.find_ext
files.count_ext files.find_recent files.find_today files.find_old files.find_empty files.find_empty_dirs files.mkdir
files.touch files.copy files.move files.rename files.delete_file files.delete_dir files.rmdir files.size_file
files.size_dir files.size_here files.size_subdirs files.count files.pwd files.home files.cd_up files.cd_prev
files.cd_dir files.open_here files.make_exec files.sha256 files.md5 files.file_type files.stat files.symlink
files.permissions files.delete_ds_store
text.cat text.less text.head text.tail text.follow text.grep text.grep_i text.grep_r text.grep_l text.wc_l
text.wc_w text.sort text.uniq text.man text.nano text.json_pretty text.number_lines
system.os_version system.kernel system.uname system.arch system.uptime system.cpu system.cores system.ram_usage
system.df system.hostname system.whoami system.id system.date system.utc system.env system.path system.which
system.shell system.reload_rc system.history system.clear system.shutdown system.reboot system.who
system.crontab_l system.crontab_e system.top system.svc_restart system.svc_start system.svc_stop system.svc_status
processes.ps processes.pgrep processes.pkill processes.pkill9 processes.kill_pid processes.kill9_pid
processes.port_who processes.port_kill processes.listening processes.top_mem processes.top_cpu processes.jobs
processes.fg processes.ptree
network.local_ip network.public_ip network.interfaces network.ping network.internet network.dns network.trace
network.download network.http_headers network.ssh network.scp_up network.ssh_keygen network.ssh_copy_id
network.show_pubkey network.gateway network.whois network.http_server_local network.connections
packages.install packages.remove packages.update_index packages.upgrade_all packages.search
packages.list_installed packages.info packages.outdated packages.pip_install packages.pip_list packages.pip_reqs
packages.npm_add packages.npm_global packages.npm_ci
git.status git.diff git.diff_staged git.add_all git.add_file git.log git.log_graph git.branches git.current_branch
git.new_branch git.switch git.delete_branch git.pull git.fetch git.push git.push_upstream git.undo_commit
git.reset_hard git.restore_file git.unstage git.stash git.stash_pop git.stash_list git.clone git.init git.remote
git.merge git.abort_merge git.push_tags git.config_list git.blame git.show_last git.amend_add git.revert
archives.zip_dir archives.unzip archives.zip_list archives.tar_create archives.tar_extract archives.tar_list
archives.gunzip
dev.venv dev.activate dev.deactivate dev.run_py dev.pytest dev.docker_ps dev.docker_ps_all dev.docker_images
dev.docker_stop dev.docker_logs dev.docker_shell dev.docker_prune dev.compose_up dev.compose_down dev.compose_logs
dev.npm_run_dev dev.npm_test dev.npm_build dev.epoch dev.uuid dev.password
disk.list disk.mounts
""".split()

EXTRA = {
    "network.local_ip": ["what is my ip address", "show my local ip", "what's my local ip address",
                         "find my ip address", "get my ip", "show my ip"],
    "network.public_ip": ["what is my public ip address", "show my public ip", "what is my external ip address"],
    "processes.port_kill": ["kill the process on port {{port}}", "kill the process using port {{port}}",
                            "stop whatever is running on port {{port}}", "free port {{port}}",
                            "kill the app on port {{port}}", "terminate the process on port {{port}}"],
    "processes.port_who": ["what is running on port {{port}}", "which process is using port {{port}}",
                           "who is listening on port {{port}}", "what process is on port {{port}}"],
    "files.list": ["show files", "list the files", "list files in this directory", "show me the files"],
    "files.list_hidden": ["list hidden files", "show all files including hidden"],
    "files.find_old": ["show files older than {{days}} days", "list files older than {{days}} days",
                       "find files older than {{days}} days"],
    "files.find_recent": ["show files newer than {{days}} days", "list files modified in the last {{days}} days",
                          "find files changed in the last {{days}} days"],
    "files.pwd": ["where am i", "what folder am i in", "show the current directory", "print working directory"],
    "files.size_here": ["how big is this folder", "size of the current folder"],
    "files.count": ["how many files are in this folder", "count files in this folder"],
    "system.df": ["how much disk space do i have", "show disk space", "check free disk space", "disk usage"],
    "system.ram_usage": ["how much memory is used", "show memory usage", "check ram usage", "how much ram is free"],
    "system.os_version": ["what os am i running", "which os version is this", "show os version"],
    "system.uptime": ["how long has the computer been on", "show uptime"],
    "system.cores": ["how many cpu cores do i have", "number of cpu cores"],
    "system.hostname": ["what is my hostname", "show the computer name"],
    "system.whoami": ["what user am i", "which user am i logged in as", "show my username"],
    "processes.ps": ["list running processes", "show all processes", "show running processes"],
    "processes.listening": ["show open ports", "list listening ports"],
    "processes.top_mem": ["what is using the most memory", "top processes by memory"],
    "processes.top_cpu": ["what is using the most cpu", "top processes by cpu"],
    "packages.install": ["install the package {{pkg}}"],
    "packages.update_index": ["update package list", "refresh package lists"],
    "packages.upgrade_all": ["upgrade all packages", "update all my packages", "update everything installed"],
    "git.status": ["show git status", "what changed in git", "git status"],
    "git.log": ["show git log", "show recent commits", "show commit history"],
    "git.branches": ["list git branches", "show all branches"],
    "git.current_branch": ["what branch am i on", "show the current git branch"],
    "git.undo_commit": ["undo the last commit", "undo last commit but keep changes"],
    "git.stash": ["stash my changes"],
    "git.pull": ["pull the latest changes"],
    "dev.docker_ps": ["list running containers", "show running docker containers"],
    "dev.docker_ps_all": ["list all containers", "show all docker containers"],
    "dev.docker_images": ["list docker images"],
    "dev.venv": ["create a python virtual environment", "make a venv"],
}

SLOT = re.compile(r"\{\{(\w+)\}\}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=APP / "data/seed_catalog.jsonl")
    ap.add_argument("--include-uncommon", action="store_true")
    args = ap.parse_args()
    by_id = {t.id: t for t in ALL_TASKS}
    missing = [k for k in KEEP if k not in by_id]
    if missing:
        sys.exit(f"unknown task ids: {missing}")
    rows, dropped = [], []
    ids = list(KEEP)
    if args.include_uncommon:
        ids += [t.id for t in ALL_TASKS if t.id not in set(KEEP)]
    for tid in ids:
        t = by_id[tid]
        keep = tid in KEEP
        for os_ in ("debian", "macos"):
            cmd = t.commands.get(os_)
            if not cmd and keep:
                continue
            if os_ not in t.requests:
                continue
            words = list(dict.fromkeys(t.requests[os_] + EXTRA.get(tid, [])))
            names = set(SLOT.findall(cmd + " " + " ".join(words)))
            params, bad = {}, False
            for n in sorted(names):
                pool = t.pools.get(n, POOLS.get(n))
                if (not pool or any(not isinstance(v, str) for v in pool)) and keep:
                    bad = True  # linked/derived slots (size_h -> size, ...) are not supported
                    break
                if pool and all(isinstance(v, str) for v in pool):
                    params[n] = pool[:4]
            if bad:
                dropped.append(f"{tid}/{os_}")
                continue
            rows.append({"task_id": tid, "family": tid.rsplit(".", 1)[0], "os": os_,
                         "shell": "bash" if os_ == "debian" else "zsh", "command": cmd, "alternatives": [],
                         "safety": t.safety[os_], "explanation": t.explanations[os_], "wordings": words,
                         **({"params": params} if params else {}), "source": "curated:v1-seeds",
                         "verified": "manual" if keep else "", "common": keep})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{args.out}: {len(rows)} entries ({len(KEEP)} tasks); dropped {dropped}", file=sys.stderr)


if __name__ == "__main__":
    main()
