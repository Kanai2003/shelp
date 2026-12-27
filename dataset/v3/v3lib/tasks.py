"""One list of tasks for every system: v2's hand-written tasks (cleaned up and carried over to the other
Linux systems), the v3 tasks, and tldr-pages examples.

A task is a dict: id, family, wordings, cmds {system: command}, explain {system: text}, ok {system: [..]},
note {system: [(cmd, when)]}, pools {slot: [..] or {system: [..]}}, common, safety, unknown, words, weight, source.
"""
import json
import re
from pathlib import Path
from collections import defaultdict

from . import v2  # noqa: F401  (puts dataset/v2 on sys.path)
from curated import curated_tasks, v1_tasks
from lib import tldr as T
from lib import tldr_lists as TL
from lib import policy as v2policy
from lib.taskdef import SLOT_RE
from lib.values import pool

LINUX = ("arch", "fedora", "opensuse", "alpine", "linux")
# only on Debian / Ubuntu (or gone everywhere): never carried over to another system
DEB_ONLY = re.compile(r"\b(apt|apt-get|apt-cache|apt-mark|apt-file|aptitude|dpkg\S*|ufw|adduser|deluser|addgroup|delgroup|snap|lsb_release|"
                      r"add-apt-repository|do-release-upgrade|update-(alternatives|grub|initramfs|rc\.d)|debconf\S*|ubuntu-\S+|service|"
                      r"gnome-screenshot|iwgetid|spd-say|iwconfig|ifconfig|route|netplan)\b|/var/log/(syslog|auth\.log)|/etc/apt|hostname -I")
SYSTEMD = re.compile(r"\b(systemctl|journalctl|loginctl|timedatectl|hostnamectl|localectl|resolvectl|systemd-\w+|busctl|networkctl|coredumpctl|udisksctl|upower|powerprofilesctl|"
                     r"gsettings|dconf|gio|notify-send|pactl|nmcli|sudo -i)\b")
# BusyBox has these names but with other options or output: carried over only where a v3 task says how
BB_DIFFERENT = re.compile(r"(^|[|;&(] ?|sudo |xargs )(ps|lsof|top|date -d|find .*-size|find .*-printf|grep .*(--include|--exclude|--line|-\w*P)|watch|less -|ss|tar .*--zstd|chsh|locate|updatedb|column|last|"
                          r"who|w|lsusb|dmesg -|passwd -|su |free -\w*[^hmgkb ]|sort -R|stat -f)\b")

# answered by a v3 task (system-specific), or an old task with a second answer to the same question
SUPERSEDED = set("""
sys.install_pkg sys.remove_pkg sys.update_system sys.list_updates sys.apt_update sys.apt_search sys.pkg_info sys.apt_installed sys.apt_autoremove
sys.apt_fix sys.dpkg_owner sys.add_user sys.add_to_group sys.add_me_docker sys.passwd_user sys.os_version sys.hostname sys.set_hostname sys.set_tz
sys.timezone_show sys.svc_start sys.svc_stop sys.svc_restart sys.svc_status sys.svc_enable sys.svc_list sys.svc_failed sys.journal_unit
sys.journal_follow sys.journal_since sys.journal_boot_errors sys.ufw_allow sys.ufw_deny sys.ufw_enable sys.ufw_status sys.port_who sys.port_kill
sys.listening_ports sys.reboot sys.shutdown sys.flush_dns sys.wifi_name sys.wifi_on sys.wifi_off sys.brew_update_upgrade sys.brew_upgrade
sys.brew_outdated sys.brew_list sys.brew_search sys.brew_cleanup sys.brew_doctor sys.eject net.dns_servers net.ip_local net.speed
v1.packages.brew_cask v1.packages.is_installed v1.packages.update_index v1.packages.upgrade_one v1.packages.add_ppa v1.packages.build_essential
v1.packages.cleanup v1.packages.dpkg_install v1.packages.purge v1.packages.snap_install v1.system.svc_logs v1.system.sudo_shell v1.system.sudo_group
v1.system.timezone v1.system.flush_dns v1.system.logs_errors v1.system.logs_recent v1.system.users_list v1.system.os_version v1.system.volume
v1.system.version_of v1.system.history_grep v1.system.say v1.system.df v1.system.lock_x v1.network.ufw_status v1.network.wifi_list v1.network.dns_servers
v1.network.mac_addr v1.network.dns v1.network.gateway v1.network.http_get v1.network.http_server_lan v1.network.ssh_port v1.network.speed_download
v1.processes.port_who v1.processes.kill_all_mine v1.processes.pgrep v1.processes.watch v1.processes.pkill9
v1.files.copy v1.files.copy_dir v1.files.move v1.files.rename v1.files.rename_ext v1.files.delete_ext v1.files.chown_me v1.files.tree v1.files.delete_old_logs
files.largest_n v1.disk.big_files_home files.stat_file v1.archives.tar_extract_to v1.archives.tar_xz v1.archives.gunzip
v1.git.commit v1.git.config_email v1.git.config_name v1.git.fetch v1.git.log v1.git.tag v1.git.amend_msg v1.git.rebase_main v1.git.reset_remote v1.git.push_upstream
git.log_author git.log_file git.log_grep git.log_since git.log_n git.clean_n v1.dev_ssh.ssh_key_file v1.dev.docker_stats v1.dev.password v1.dev.uuid v1.dev.venv v1.dev.days_ago
v1.dev_python.pycache_x files.delete_pycache v1.dev_docker.docker_stats v1.text.awk_col v1.text.cut_col v1.text.grep v1.text.grep_context v1.text.grep_i v1.text.grep_l v1.text.grep_r
v1.text.blank_lines v1.text.top_lines text.wc_c v1.text.json_key v1.text.json_validate v1.dev_docker.docker_run_port_x py.py_server v1.dev_node.pm_run
sys.say sys.cal_x v1.devservers.who_dev_port
""".split())
# where the v1 wording can move to the task that is kept (same slots)
MOVE = {"v1.files.copy": "files.copy_into", "v1.files.copy_dir": "files.copy_dir", "v1.files.move": "files.move_into", "v1.files.rename": "files.rename",
        "v1.files.delete_ext": None, "v1.files.tree": "files.tree", "v1.git.commit": "git.commit", "v1.git.fetch": "git.fetch", "v1.git.log": "git.log_oneline",
        "v1.git.tag": "git.tag", "v1.git.amend_msg": "git.amend_msg", "v1.dev.password": "sys.random_pw", "v1.dev.uuid": "sys.uuid", "v1.dev.venv": "py.venv_create",
        "git.clean_n": "v1.git.clean_dry", "files.stat_file": "v1.files.mtime", "v1.processes.kill_all_mine": "sys.kill_name", "v1.processes.pgrep": "sys.ps_name",
        "files.delete_pycache": "v1.dev_python.pycache", "py.py_server": "v1.network.http_server_port", "v1.processes.watch": "sys.watch_cmd", "v1.archives.gunzip": "arch.gunzip"}
# same answer, one spelling everywhere
EDIT = {
    "files.du_children": {"all": lambda c: c.replace("du -h --max-depth=1", "du -h -d 1").replace("du -h -d1", "du -h -d 1")},
    "v1.files.size_subdirs": {"all": lambda c: "du -h -d 1 . | sort -rh | head -n 20"},
    "v1.files.disk_usage_home": {"all": lambda c: "du -h -d 1 ~ | sort -rh | head -n 15"},
    "files.ls_time": {"all": lambda c: "ls -lht"}, "v1.files.latest_downloads": {"all": lambda c: "ls -lht ~/Downloads | head -n 10"},
    "v1.dev.docker_run": {"all": lambda c: "docker run -it --rm ubuntu bash"},
    "v1.git.commit_all": {"all": lambda c: "git add -A && git commit -m '{{msg}}'"},
    "v1.dev_ssh.ssh_logs_remote": {"all": lambda c: c.replace("tail -f /var/log/syslog", "journalctl -f")},
    "sys.kernel": {}, "v1.packages.pipx": {},
}
REWORD = {("sys.caffeinate", "debian"): ["keep the computer awake", "don't let this machine go to sleep", "stop the screen from turning off for now", "prevent sleep until i press ctrl-c"],
          ("sys.mdfind_name", "debian"): ["find {{file}} anywhere on this computer quickly", "where is {{file}} on this machine", "locate {{file}}", "search the whole system for {{file}}"]}


def _pools(td):
    out = {}
    names = set(SLOT_RE.findall(" ".join([td.command, td.explanation] + td.wordings + td.alternatives)))
    for n in names:
        p = pool(n, td.pools)
        if p:
            out[n] = p
    return out


def carry_over(cmd, os_name):
    """Can a Debian command go to os_name unchanged?"""
    if DEB_ONLY.search(cmd):
        return False
    if os_name == "alpine":
        return not (SYSTEMD.search(cmd) or BB_DIFFERENT.search(cmd))
    if os_name == "linux":
        return not SYSTEMD.search(cmd)
    return True


def from_v2():
    by_id = defaultdict(dict)
    order = []
    for td in curated_tasks() + v1_tasks():
        if td.task_id not in by_id:
            order.append(td.task_id)
        by_id[td.task_id][td.os] = td
    tasks, moved = {}, defaultdict(list)
    for tid in order:
        tds = by_id[tid]
        any_td = next(iter(tds.values()))
        if tid in SUPERSEDED:
            if MOVE.get(tid):
                moved[MOVE[tid]].append(any_td)
            continue
        t = {"id": tid, "family": any_td.family, "cmds": {}, "explain": {}, "ok": {}, "note": {}, "pools": {}, "words": {}, "common": any_td.common,
             "safety": any_td.safety, "unknown": None, "weight": 1.0, "source": "curated:v2"}
        ed = EDIT.get(tid, {}).get("all")
        ws = {}
        for o, td in tds.items():
            cmd = ed(td.command) if ed else td.command
            if o == "debian" and "--max-depth=" in cmd:
                cmd = re.sub(r"--max-depth=(\d)", r"-d \1", cmd)
            targets = [o] if o == "macos" else ["debian"] + [x for x in LINUX if carry_over(td.command, x)]
            words = REWORD.get((tid, o), list(td.wordings))
            for x in targets:
                if o == "debian" and x == "debian" and re.search(r"gnome-screenshot|iwgetid", cmd):
                    continue
                t["cmds"][x] = cmd.replace("sudo ", "doas ") if x == "alpine" else cmd
                t["explain"][x] = td.explanation.replace("sudo", "doas") if x == "alpine" else td.explanation
                t["ok"][x] = [a for a in td.alternatives + ([td.command] if ed else []) if a != cmd]
                ws[x] = words
            for s, v in _pools(td).items():
                t["pools"].setdefault(s, {})
                for x in targets:
                    t["pools"][s][x] = v
        base = ws.get("debian") or ws.get("macos")
        if not base:
            continue
        t["wordings"] = base
        t["words"] = {x: w for x, w in ws.items() if w != base}
        tasks[tid] = t
    for tid, tds in moved.items():
        t = tasks[tid]
        need = set(SLOT_RE.findall(" ".join(t["cmds"].values())))
        for td in tds:
            for w in td.wordings:
                if set(SLOT_RE.findall(w)) == need and w not in t["wordings"]:
                    t["wordings"].append(w)
    return list(tasks.values())


# ---------------------------------------------------------------------------------------------- tldr-pages
PAGES = {
    "arch": "pacman pacman-database pacman-deptest pacman-files pacman-key pacman-query pacman-remove pacman-sync pacman-upgrade paccache pactree yay paru makepkg pkgfile reflector archlinux-java mkinitcpio",
    "fedora": "dnf dnf5 dnf-install dnf-group dnf5-group dnf5-copr dnf-builddep dnf-versionlock dnf-repoquery dnf-download dnf-changelog dnf-clean rpm rpm2cpio firewall-cmd semanage-boolean semanage-fcontext semanage-port semanage-permissive restorecon sestatus setsebool chcon audit2why audit2allow ausearch rpm-ostree grubby toolbox-create toolbox-enter toolbox-list toolbox-rm toolbox-run dracut",
    "opensuse": "zypper rpm rpm2cpio snapper firewall-cmd restorecon sestatus setsebool ausearch dracut",
    "alpine": "apk rc-service rc-status rc-update",
}
SHARED_NEW = "flatpak flatpak-info flatpak-install flatpak-list flatpak-mask flatpak-override flatpak-ps flatpak-remote-add flatpak-remote-ls flatpak-remotes flatpak-repair flatpak-search flatpak-uninstall flatpak-update " \
             "distrobox-create distrobox-enter distrobox-list distrobox-rm distrobox-stop distrobox-upgrade distrobox-export nmcli-connection nmcli-device nmcli-radio nmcli-networking podman podman-ps podman-run podman-images podman-build podman-rm podman-rmi podman-compose"


def long_words(short, long):
    """tldr pages offer "[b|build]", "[-r|--recursive]": keep short options, but write subcommands out."""
    a, b = short.split(" "), (long or "").split(" ")
    if len(a) != len(b):
        return short
    return " ".join(y if x != y and not x.startswith("-") and not y.startswith("-") and y.startswith(x[:1]) and re.fullmatch(r"[a-z-]+", y) else x for x, y in zip(a, b))


# file names that fit what a tool works on (the generic pool would give "aplay report.pdf")
FILES_FOR = {
    "aplay paplay": ["song.wav", "alarm.wav", "recording.wav"], "arecord": ["memo.wav", "recording.wav", "sound.wav"],
    "source": ["~/.bashrc", "env.sh", "setup.sh", "aliases.sh"], "bash sh zsh dash ksh fish shellcheck shfmt": ["deploy.sh", "setup.sh", "build.sh", "backup.sh"],
    "gcc clang g++ cc": ["main.c", "hello.c", "server.c"], "git-apply git-am patch": ["fix.patch", "changes.patch", "feature.diff"],
    "convert magick identify mogrify composite import display feh": ["photo.jpg", "logo.png", "banner.png"], "exiftool": ["photo.jpg", "holiday.jpg", "IMG_2041.jpg"],
    "ffmpeg ffprobe ffplay mpv vlc mediainfo": ["video.mp4", "clip.mp4", "talk.mp4"], "sips": ["photo.jpg", "logo.png", "scan.png"], "afplay": ["song.mp3", "alert.aiff"], "afinfo": ["song.mp3", "memo.m4a"],
    "jq": ["data.json", "package.json", "config.json"], "yq": ["config.yaml", "values.yaml"], "sqlite3": ["app.db", "data.sqlite3"], "psql mysql": ["dump.sql", "schema.sql"],
    "python python3": ["main.py", "script.py"], "node": ["app.js", "server.js"], "ruby": ["script.rb"], "perl": ["script.pl"], "php": ["index.php"], "ldd readelf objdump nm strip otool": ["/usr/bin/ls", "./server", "./app"],
    "docker-compose docker-compose-up docker-compose-down docker-compose-stop docker-compose-build docker-compose-config": ["compose.dev.yaml", "docker-compose.prod.yml"], "ansible-playbook": ["site.yml", "deploy.yml"],
    "md5sum sha256sum sha1sum sha512sum b2sum shasum cksum": ["ubuntu.iso", "backup.tar.gz", "release.zip"], "zgrep zcat zless xzgrep bzgrep": ["app.log", "error.log"], "rpm rpm2cpio dpkg dpkg-deb": ["app.rpm"],
    "mkvmerge": ["movie.mkv"], "pdftotext pdftoppm pdfunite pdfseparate qpdf pdfinfo": ["report.pdf", "manual.pdf"], "textutil": ["letter.docx", "notes.rtf"], "nc ncat": ["backup.tar.gz", "photo.jpg"], "crontab": ["mycron.txt"],
}
FILES_FOR = {n: v for k, v in FILES_FOR.items() for n in k.split()}
FILES_FOR.update({"dpkg": ["app.deb", "package.deb"], "dpkg-deb": ["app.deb", "package.deb"]})
# manual pages leave sudo out here, but an ordinary user needs it
NEED_ROOT = re.compile(r"^(systemctl (?!.*--user)(start|stop|restart|reload|enable|disable|mask|unmask|daemon-reload|edit|set-default|isolate|kill|revert|poweroff|reboot)\b|apk (add|del|fix|update|upgrade|cache)\b|(u?mount|modprobe|swapon|swapoff|resize2fs|tune2fs|mkswap|"
                       r"dracut|mkinitcpio|shutdown|adduser|deluser|useradd|userdel|usermod|groupadd|systemsetup -set|scutil --set|spctl --master|semanage|setsebool|setenforce)\b(?! *$| .*(-n|-l|--list|--show)\b)|"
                       r"dnf5? (clean|install|remove|upgrade|copr|group (install|remove)|mark|swap|config-manager)\b|firewall-cmd --(runtime-to-permanent|panic)|restorecon\b|chcon\b|snapper (create|delete|rollback|undochange|modify)|setup-alpine|paccache -r|grubby --(update|set|remove))")
# pages about add-ons few people have, or that the installed versions do not know
DROP_PAGES = re.compile(r"^(gh-(stack|skyline|screensaver|agent-task|preview|accessibility)|cargo-(binstall|deb|msrv|\+toolchain)|git-(lfs-transfer|sizer|quick-stats|extras|cola|fame|secret|imerge)|npm-(home|name|check|run-all|why)|youtube-dl|apt-why|apt-why-not|tldr\S*|mvn|gradle)$")


def tidy_tldr(t, page):
    """Subcommands written out, file names and images that fit the tool."""
    for o, c in t["cmds"].items():
        long = next((x for x in t["ok"].get(o) or [] if len(x.split()) == len(c.split())), None)
        new = long_words(c, long)
        if new != c:
            t["ok"][o] = [x for x in list(t["ok"][o]) + [c] if x != new]
            t["cmds"][o] = new
        plain = lambda x: x.replace("\\{\\{", "{{").replace("\\}\\}", "}}")       # tldr escapes docker's {{.Name}}
        t["cmds"][o] = plain(t["cmds"][o])
        t["ok"][o] = [plain(x) for x in t["ok"].get(o) or []]
        t["cmds"][o] = re.sub(r"^git restore -S ", "git restore --staged ", t["cmds"][o])
        if NEED_ROOT.match(t["cmds"][o]):
            t["ok"][o] = list(t["ok"][o]) + [t["cmds"][o]]
            t["cmds"][o] = ("doas " if o == "alpine" else "sudo ") + t["cmds"][o]
    for s in t["pools"]:
        for o, p in t["pools"][s].items():
            if re.match(r"file_\d", s) and page in FILES_FOR and p and isinstance(p[0], str) and len(p) > 3:
                t["pools"][s][o] = FILES_FOR[page]
            if re.match(r"group_\d", s) and page.startswith("dnf"):
                t["pools"][s][o] = ["development-tools", "c-development", "virtualization", "multimedia"]
            if re.match(r"image_\d", s) and re.search(r"\{\{%s\}\}:\{\{" % s, t["cmds"].get(o, "")):
                t["pools"][s][o] = ["nginx", "myapp", "acme/web", "postgres", "redis"]
    return t


def _convert(platform, name, plat_dir, systems):
    path = plat_dir / f"{name}.md"
    if not path.exists():
        return []
    page = T.parse_page(path)
    if re.search(r"alias of|not meant to be (invoked|called|run)", page["summary"], re.I):
        return []
    out = []
    tool = name.replace("-", " ", 1) if re.match(r"(dnf5?|flatpak|distrobox|toolbox|podman|nmcli)-", name) else name.split("-")[0] if name.startswith("pacman-") else name
    for i, (desc, cmd) in enumerate(page["examples"]):
        ex = T.convert_example(platform, name, i, desc, cmd)
        if not ex:
            continue
        sample = SLOT_RE.sub(lambda m: ex["pools"][m.group(1)][0], ex["command"])
        if v2policy.block_reason(sample):
            continue
        out.append({"id": f"tldr.{platform}.{name}.{i}", "family": f"tldr.{name}", "wordings": [ex["wording"]], "tool": tool,
                    "cmds": {o: (re.sub(r"^sudo ", "doas ", ex["command"]) if o == "alpine" else ex["command"]) for o in systems},
                    "explain": {o: ex["explanation"] for o in systems}, "ok": {o: [ex["alt_long"]] if ex["alt_long"] and ex["alt_long"] != ex["command"] else [] for o in systems},
                    "note": {}, "pools": {k: {o: v for o in systems} for k, v in ex["pools"].items()}, "words": {}, "common": False,
                    "safety": "safe", "unknown": None, "weight": 1.0, "source": f"tldr:{platform}/{name}", "tldr": {"description": desc, "command": cmd}})
    return out


def from_tldr():
    tasks = {}
    for td in T.tldr_tasks():                       # v2's selection for Debian and macOS
        key = td.task_id
        t = tasks.setdefault(key, {"id": key, "family": td.family, "wordings": list(td.wordings), "tool": td.tool, "cmds": {}, "explain": {}, "ok": {}, "note": {}, "pools": {}, "words": {},
                                   "common": False, "safety": "safe", "unknown": None, "weight": 1.0, "source": td.source, "tldr": {"description": td.meta["tldr_desc"], "command": td.meta["tldr_command"]}})
        targets = [td.os] if td.os == "macos" else ["debian"] + [x for x in LINUX if carry_over(td.command, x)]
        if td.os == "macos" and re.search(r"\b(apt|apt-get|dnf|yum|pacman|zypper|systemctl|journalctl)\b", td.command):
            continue
        for x in targets:
            t["cmds"][x] = re.sub(r"^sudo ", "doas ", td.command) if x == "alpine" else td.command
            t["explain"][x] = td.explanation
            t["ok"][x] = list(td.alternatives)
            for s, v in td.pools.items():
                t["pools"].setdefault(s, {})[x] = v
    lin, com = T.TLDR_DIR / "pages" / "linux", T.TLDR_DIR / "pages" / "common"
    where = defaultdict(list)
    for o, names in PAGES.items():
        for n in names.split():
            where[n].append(o)
    for n in SHARED_NEW.split():
        where[n] = ["debian", "arch", "fedora", "opensuse"]
    for n, systems in where.items():
        plat, d = ("linux", lin) if (lin / f"{n}.md").exists() else ("common", com)
        for t in _convert(plat, n, d, systems):
            tasks.setdefault(t["id"], t)
    keep = []
    for t in tasks.values():
        page = t["id"].split(".")[2]
        if not DROP_PAGES.match(page) and "{end" not in str(t["cmds"]) and not re.match(r"display help|show help", t["wordings"][0]):
            keep.append(tidy_tldr(t, page))
    return keep


def human_phrasings():
    """Requests written one by one (not from frames), per task: phrasings/human.jsonl."""
    out = {}
    for name in ("human", "tldr"):
        with open(Path(__file__).resolve().parent.parent / "phrasings" / f"{name}.jsonl") as f:
            out.update({d["id"]: d.get("w") for d in map(json.loads, f)})       # None: judged not worth asking
    return out


def drop_failed(tasks):
    """Leave out what the systems themselves refused (verify/failures.json, written by verify/judge.py)."""
    path = Path(__file__).resolve().parent.parent / "verify" / "failures.json"
    bad = json.loads(path.read_text()) if path.exists() else {}
    bad = {k: set(v) for k, v in bad.items()}
    out = []
    for t in tasks:
        for o in list(t["cmds"]):
            b = bad.get("macos" if o == "macos" else "alpine" if o == "alpine" else "gnu", set()) | bad.get(o, set())
            if t["ok"].get(o):
                t["ok"][o] = [c for c in t["ok"][o] if c not in b]
            if t["cmds"][o] in b:
                assert t["source"].startswith("tldr"), (t["id"], o, t["cmds"][o])
                del t["cmds"][o]
        if t["cmds"]:
            out.append(t)
    return out


def all_tasks(raw=False):
    from v3curated import fixes, macos, native
    out = from_v2() + native.TASKS + macos.TASKS + from_tldr()
    if not raw:
        human = human_phrasings()
        out = [t for t in out if human.get(t["id"], []) is not None]
        for t in out:
            need = set(SLOT_RE.findall(" ".join(t["wordings"][:1])))
            t["human"] = [w for w in human.get(t["id"], []) if t["source"] == "curated:v2" or t["source"] == "curated:v3" or set(SLOT_RE.findall(w)) == need or not t["wordings"]]
            if t["source"].startswith("tldr"):
                t["wordings"] = [w for w in t["wordings"] if not re.search(r"[A-Za-z]\{\{", w)]
        out = [t for t in out if t["wordings"] or t["human"]]
        out = drop_failed(fixes.apply(out))
    seen = set()
    for t in out:
        assert t["id"] not in seen, t["id"]
        seen.add(t["id"])
    return out
