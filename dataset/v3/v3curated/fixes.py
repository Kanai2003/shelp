"""Corrections found by review and by running the commands (see verify/), applied to the joined task list.

F(id, cmds, explain, drop=[systems], words=regex of wordings to drop, mac_words=.., pools=.., ok=.., note=.., add=[wordings])
"""
import re

from .dsl import GROUPS, SYSTEMS

FIX = {}
GNUL = ("debian", "arch", "fedora", "opensuse", "linux")


def F(id, cmds=None, explain=None, **kw):
    FIX[id] = dict(cmds=cmds or {}, explain=explain or {}, **kw)


# folders where a request to delete files is an ordinary one and needs no admin rights
OWN = ["~/Downloads", "~/Documents", "~/Desktop", "~/projects", "~/backups", "~/Pictures", "~/tmp", "build", "old_stuff", "~/projects/shop/tmp", ".", "tmp"]
OWNLOG = ["~/logs", "logs", "~/projects/api/logs", "app/logs", "~/.pm2/logs", "server/logs"]

# --- network, settings
F("adm.alpine_net", {"debian": "sudo systemctl restart NetworkManager"}, words=r"/etc/network/interfaces",
  note={"debian": [("sudo systemctl restart networking", "on a server that uses /etc/network/interfaces")]})
F("adm.dns_servers", note={"debian": [("cat /etc/resolv.conf", "if resolvectl is not installed")]})
F("adm.set_hostname", {"macos": "sudo scutil --set HostName {{host}} && sudo scutil --set ComputerName {{host}}"}, ok={"macos": ["sudo scutil --set ComputerName {{host}}", "sudo scutil --set HostName {{host}}"]})
F("adm.locale_show", {"alpine": "echo $LANG"}, {"alpine": "Shows the language setting of this shell."})
F("adm.ntp", {"macos": "sudo systemsetup -setusingnetworktime on"}, {"macos": "Keeps the clock in sync over the network."}, ok={"macos": ["sudo sntp -sS time.apple.com"]})
F("adm.nvidia", note={"debian": [("sudo apt install nvidia-driver", "on Debian")]})
for i in ("adm.port_kill", "v1.processes.port_kill", "v1.devservers.kill_dev_port"):
    F(i, {"macos": "lsof -ti tcp:{{port}} -sTCP:LISTEN | xargs kill"}, ok={"macos": ["lsof -ti tcp:{{port}} | xargs kill", "kill $(lsof -ti tcp:{{port}} -sTCP:LISTEN)", "kill $(lsof -ti tcp:{{port}})"]})
F("adm.wifi_name", {"gnu": "nmcli -t -f ACTIVE,SSID device wifi | grep '^yes'"}, {"gnu": "Shows the Wi-Fi network you are connected to."})
F("mac.proxy_off", {"macos": "networksetup -setwebproxystate Wi-Fi off && networksetup -setsecurewebproxystate Wi-Fi off"}, {"macos": "Turns the HTTP and HTTPS proxy on Wi-Fi off."})
F("mac.upd_one", pools={"u": ["Safari18.2VenturaAuto-18.2", "macOS Sequoia 15.3-24D60", "macOS Tahoe 26.2-25C56", "Command Line Tools for Xcode-16.2"]}, words=r"called|named")
F("net.wget_mirror", explain={"alpine": "Downloads a browsable offline copy of {{domain}}. Needs GNU wget (doas apk add wget).", "macos": "Downloads a browsable offline copy of {{domain}}. Needs wget (brew install wget)."})
F("v1.network.trace", {"alpine": "traceroute {{host}}"})

# --- packages
F("pm.build_tools", {"fedora": "sudo dnf group install c-development development-tools"}, note={"fedora": [("sudo dnf group install \"Development Tools\"", "on RHEL, Rocky or Alma")]})
F("pm.cache_size", note={"fedora": [("du -sh /var/cache/dnf", "on RHEL, Rocky or Alma")]})
F("pm.repos_list", {"fedora": "dnf repolist"}, ok={"fedora": ["dnf repo list", "dnf repolist --enabled"]})
F("pm.repo_disable", note={"fedora": [("sudo dnf config-manager --set-disabled {{repo}}", "on RHEL, Rocky or Alma")]})
F("pm.reboot_needed", {"fedora": "dnf needs-restarting -r"}, ok={"fedora": ["dnf needs-restarting"]})
F("pm.rdepends", {"opensuse": "zypper search --installed-only --requires-pkg {{pkg}}"}, ok={"opensuse": ["zypper se -i --requires-pkg {{pkg}}", "rpm -q --whatrequires {{pkg}}"]})
F("pm.fix_pm", explain={"macos": "Checks Homebrew for problems and says how to fix them."})
F("pm.upgrade_all", words_for={"macos": r"packages?\b|everything|all my software"}, add_for={"macos": ["install all macos updates", "update macos", "install apple software updates", "update my mac"]})
F("node.nvm_install", {"alpine": "nvm install -s {{nodever}}"}, {"alpine": "Builds and installs Node.js {{nodever}} from source, because the ready-made builds do not run on Alpine."})
F("v1.packages.nvm", {"alpine": "nvm install -s {{nodever}}"}, {"alpine": "Builds and installs Node.js {{nodever}} from source, because the ready-made builds do not run on Alpine."}, words=r"switch to|change to|use node|\buse\b")
VENV = {o: [("python3 -m venv .venv && .venv/bin/pip install {{pypkg}}", "outside a virtual environment")] for o in ("debian", "arch", "alpine", "macos")}
F("py.pip_install", note=VENV)
F("py.pip_reqs", note={o: [("python3 -m venv .venv && .venv/bin/pip install -r requirements.txt", "outside a virtual environment")] for o in VENV})
F("v1.packages.gem_install", {"debian": "gem install --user-install {{gem}}"}, {"debian": "Installs the Ruby gem {{gem}} for your user."}, ok={"debian": ["gem install {{gem}}", "sudo gem install {{gem}}"]})
F("sys.pip_upgrade", explain={o: "Upgrades {{pypkg}} to the latest version in the active virtual environment." for o in ("debian", "arch", "alpine")})

# --- firewall and services
F("fw.block_ip", {"debian": "sudo ufw prepend deny from {{ip}}", "arch": "sudo ufw prepend deny from {{ip}}", "alpine": "doas ufw prepend deny from {{ip}}"},
  ok={"debian": ["sudo ufw deny from {{ip}}", "sudo ufw insert 1 deny from {{ip}}"], "arch": ["sudo ufw deny from {{ip}}", "sudo ufw insert 1 deny from {{ip}}"], "alpine": ["doas ufw deny from {{ip}}", "doas ufw insert 1 deny from {{ip}}"]})
F("fw.on", {"arch": "sudo ufw enable && sudo systemctl enable ufw", "alpine": "doas ufw enable && doas rc-update add ufw default"}, ok={"arch": ["sudo ufw enable"], "alpine": ["doas ufw enable"]})
F("svc.disable", {"gnu": "sudo systemctl disable {{svc}}"}, {"gnu": "Keeps {{svc}} from starting at boot. It keeps running until you stop it.", "alpine": "Keeps {{svc}} from starting at boot. It keeps running until you stop it.", "macos": "Stops {{svc}} and keeps it from starting at login."},
  ok={"gnu": ["sudo systemctl disable --now {{svc}}"]})
F("svc.enable", {"alpine": "doas rc-update add {{svc}} default && doas rc-service {{svc}} start"}, {"gnu": "Starts {{svc}} now and at every boot.", "alpine": "Starts {{svc}} now and at every boot.", "macos": "Starts {{svc}} now and at every login."},
  ok={"gnu": ["sudo systemctl enable {{svc}}"], "alpine": ["doas rc-update add {{svc}} default", "doas rc-update add {{svc}}"]})
F("svc.logs_follow", explain={})

# --- files
SIZE_LT = [{"size_h": h, "size": s, "size_lt": l, "size_kb": k} for h, s, l, k in [("100MB", "100M", "100M", "102400k"), ("500MB", "500M", "500M", "512000k"), ("1GB", "1G", "1024M", "1048576k"), ("50MB", "50M", "51200k", "51200k"),
           ("10MB", "10M", "10240k", "10240k"), ("200MB", "200M", "200M", "204800k"), ("2GB", "2G", "2048M", "2097152k"), ("1MB", "1M", "1024k", "1024k"), ("5MB", "5M", "5120k", "5120k"), ("20 mb", "20M", "20480k", "20480k"), ("1 gb", "1G", "1024M", "1048576k"), ("100 kb", "100k", "100k", "100k"), ("500kb", "500k", "500k", "500k"), ("2mb", "2M", "2048k", "2048k")]]
F("files.find_smaller", {**{o: "find {{adir}} -type f -size -{{size_lt}}" for o in GNUL}, "alpine": "find {{adir}} -type f -size -{{size_kb}}"},
  {o: "Lists files under {{adir}} smaller than {{size_h}}." for o in GNUL + ("alpine", "macos")}, pools={k: SIZE_LT for k in ("size", "size_h", "size_lt", "size_kb")})
F("files.broken_links", {"alpine": "find . -type l ! -exec test -e {} \\; -print"})
F("files.chmod_recursive", pools={"mode": [{"mode": m, "mode_h": h} for m, h in (("755", "755 (rwxr-xr-x)"), ("700", "700"), ("775", "775"), ("750", "750"))]})
F("files.delete_contents_logdir", pools={"logdir": OWNLOG})
F("files.delete_logs_older", pools={"logdir": OWNLOG})
F("files.delete_older_days", pools={"adir": OWN})
F("files.delete_ext", pools={"adir": OWN})
F("v1.files.size_subdirs", explain={"all": "Shows the largest folders here, biggest first; the first line is the total."})
F("v1.files.disk_usage_home", explain={"all": "Shows the largest folders in your home folder; the first line is the total."})
F("v1.files.trash", {"macos": "mv -i {{file}} ~/.Trash/"}, ok={"macos": ["mv {{file}} ~/.Trash/", "trash {{file}}"]})
F("v1.files.empty_trash", {"macos": "osascript -e 'tell application \"Finder\" to empty trash'"}, ok={"macos": ["rm -rf ~/.Trash/*"]}, safety="confirm")
F("v1.files.delete_here", explain={"all": "Deletes everything in this folder except hidden files, asking for each one. Check pwd first."})
F("v1.files.rsync", {"all": "rsync -av {{dir}} {{dest}}/"}, ok={"all": ["rsync -av {{dir}}/ {{dest}}/{{dir}}/", "rsync -a {{dir}} {{dest}}/", "rsync -avh {{dir}} {{dest}}/"]}, words=r"mirror")
F("arch.zgrep", {"alpine": "zcat {{log}}.gz | grep '{{pat}}'"})
F("files.ls_dir", {"all": "ls -lh {{sysdir}}"}, ok={"all": ["ls -l {{sysdir}}", "ls -la {{sysdir}}", "ls {{sysdir}}"]})
F("text.sort_col", {"all": "sort -t, -k2,2 {{csv}}"}, ok={"all": ["sort -t, -k2 {{csv}}", "sort -t ',' -k 2 {{csv}}"]})
F("files.diff_files", {"all": "diff -u {{a}} {{b}}"}, ok={"all": ["diff {{a}} {{b}}"]})
F("v1.text.dos2unix", {"macos": "perl -pi -e 's/\\r$//' {{tf}}"}, ok={"macos": ["sed -i '' 's/\\r$//' {{tf}}"]})
F("v1.files.mtime", words=r"^stat ")
F("v1.text.count_matches", words=r"how many times")

# --- git, docker, dev
F("git.undo_last_hard", explain={"all": "Deletes the last commit with its changes, and any uncommitted edits too."})
for i, f in (("git.discard_file", "gitfile"), ("v1.git.restore_file", "srcfile")):
    F(i, explain={"all": "Throws away the edits to {{%s}} that are not staged." % f}, words=r"last commit", ok={"all": ["git checkout -- {{%s}}" % f, "git restore --staged --worktree {{%s}}" % f, "git checkout {{%s}}" % f]})
F("v1.git.diff_file", explain={"all": "Shows the changes in {{srcfile}} that are not staged yet."}, words=r"^diff ", ok={"all": ["git diff {{srcfile}}", "git diff HEAD -- {{srcfile}}"]})
F("v1.git.gitignore", words=r"stop git track|untrack")
F("go.build", words=r"^build the go program$", ok={"all": ["go build", "go build ."]})
F("docker.prune_images", words=r"unused docker images")
F("v1.dev.docker_logs", words=r"^docker logs|^follow logs of")
F("docker.logs", words=r"^follow")
F("docker.logs_f", words=r"^follow logs of")
F("v1.dev.env_file", {"alpine": "set -a && . ./.env && set +a"})
F("v1.dev.pytest", words=r"^run( the)? tests$")
F("v1.dev_resources.tool_mem_total", {"macos": "ps axo rss,comm | awk 'tolower($0) ~ /{{tool}}/ {s+=$1} END {print s/1024 \" MB\"}'"})
F("v1.dev_resources.watchers", words_for={"macos": r"watch|reload"})
for n in ("restart", "stop_svc"):
    F(f"v1.dev_docker.compose_{n}", words=r"^(restart|stop)( the)? \{\{\w+\}\}( service)?$")

# --- system
F("sys.hw_overview", explain={"macos": "Shows a summary of this Mac's hardware."})
F("sys.uuid", {"alpine": "cat /proc/sys/kernel/random/uuid"}, ok={"alpine": ["uuidgen"]})
F("sys.random_pw", {"alpine": "head -c 24 /dev/urandom | base64"}, {"alpine": "Prints 24 random bytes as base64, good for a password."}, words=r"32 char", words_for={"alpine": r"32|openssl"}, ok={"alpine": ["openssl rand -base64 32", "openssl rand -base64 24"], "all": ["openssl rand -base64 24", "openssl rand -base64 16"]})
F("sys.tz_time", explain={"alpine": "Prints the current time in {{tz}}. Needs the tzdata package."})
for i in ("sys.lsblk", "v1.disk.list"):
    F(i, {"alpine": "cat /proc/partitions"}, ok={"alpine": ["lsblk", "blkid", "doas blkid", "doas fdisk -l"]})
for i in ("sys.mounts", "v1.disk.mounts"):
    F(i, {"alpine": "mount"}, ok={"alpine": ["cat /proc/mounts", "findmnt"], "all": ["mount", "findmnt", "cat /proc/mounts"]})
for i in ("sys.cpu_info", "v1.system.cpu"):
    F(i, {"alpine": "cat /proc/cpuinfo"}, ok={"alpine": ["lscpu", "grep -m1 'model name' /proc/cpuinfo"]}, words=r"how many cores")
for i in ("sys.gpu", "v1.system.gpu"):
    F(i, {**{o: "lspci | grep -Ei 'vga|3d|display'" for o in GNUL + ("alpine",)}}, {"alpine": "Shows the graphics card. Needs the pciutils package."}, ok={o: ["lspci | grep -i vga", "lspci"] for o in GNUL + ("alpine",)})
F("sys.mem", {"macos": "top -l 1 | grep PhysMem"}, words=r"how much ram do i have", ok={"macos": ["vm_stat", "memory_pressure"]})
F("sys.battery", words=r"health")
F("sys.temps", {"macos": "sudo powermetrics --samplers thermal -n 1"}, {"macos": "Shows how hot the Mac is running as a pressure level, not in degrees."})
F("v1.system.temp", explain={"macos": "Shows how hot the Mac is running as a pressure level, not in degrees."})
RC = "~/.profile"
F("sys.env_persist", {"alpine": "echo 'export {{envvar}}={{envval}}' >> ~/.profile"}, need=("envval",),
  add=["{{envvar}} should be {{envval}} in every new terminal", "save {{envvar}}={{envval}} in my shell startup file", "i lose {{envvar}}={{envval}} each time i open a terminal, make it stay", "keep {{envvar}} set to {{envval}} after a reboot",
       "export {{envvar}} as {{envval}} in all future shells", "how do i store {{envvar}}={{envval}} for good", "make the env var {{envvar}} always {{envval}}", "add {{envvar}} with the value {{envval}} to my rc file", "persist {{envvar}}={{envval}} for my user"])
F("sys.reload_rc", {"alpine": ". ~/.profile"}, words=r"bashrc")
F("v1.system.reload_rc", {"alpine": ". ~/.profile"}, {"alpine": "Reloads ~/.profile in this terminal."}, words_for={"alpine": r"bashrc", "macos": r"bashrc"})
F("v1.system.add_path", {"alpine": "echo 'export PATH=\"{{p}}:$PATH\"' >> ~/.profile"}, {"alpine": "Adds {{p_h}} to PATH in ~/.profile; open a new terminal after."})
F("v1.system.alias_perm", {"alpine": "echo \"alias gs='git status'\" >> ~/.profile"})
F("v1.system.edit_rc", {"alpine": "nano ~/.profile"}, {"alpine": "Opens ~/.profile in nano."}, words_for={"alpine": r"bashrc", "macos": r"bashrc"}, ok={"alpine": ["vi ~/.profile"]})
F("sys.path_add", keep=r"this (session|shell|terminal)|temporar|for now", add=["add {{p_h}} to my PATH for this session", "put {{p_h}} on the path in this terminal only", "temporarily add {{p_h}} to PATH"])
for i in ("sys.sudo_last", "v1.system.sudo_last"):
    F(i, drop=["alpine"])
F("sys.top_mem", {**{o: "ps aux --sort=-%mem | head -n 11" for o in GNUL}, "macos": "ps aux -m | head -n 11"})
F("sys.top_cpu", {**{o: "ps aux --sort=-%cpu | head -n 11" for o in GNUL}, "macos": "ps aux -r | head -n 11"})
F("v1.processes.proc_count", {**{o: "ps -e --no-headers | wc -l" for o in GNUL}, "macos": "ps -axo pid= | wc -l", "alpine": "ps | tail -n +2 | wc -l"}, {"alpine": "Counts running processes."}, ok={"all": ["ps aux | wc -l", "ps -e | wc -l", "ps -axo pid= | wc -l"]})
F("sys.ps_name", pools={"proc": ["node", "python3", "java", "ruby", "firefox", "code", "chrome", "slack", "spotify", "zoom", "vim", "cargo", "webpack", "ffmpeg"]})
F("sys.kill_name", pools={"proc": ["node", "python3", "java", "ruby", "firefox", "code", "chrome", "slack", "spotify", "zoom", "vim", "cargo", "webpack", "ffmpeg"]})
F("sys.shutdown_later", {"alpine": "doas poweroff -d $(({{mins}} * 60))"})
F("v1.system.shutdown_later", {"alpine": "doas poweroff -d $(({{mins}} * 60))"}, {"alpine": "Shuts the computer down in {{mins}} minutes; the command waits until then."})
F("v1.system.shutdown", {"alpine": "doas poweroff"})
F("v1.system.swap", {"alpine": "cat /proc/swaps"}, ok={"alpine": ["free -h", "free -m"]})
F("v1.system.history", {"alpine": "history | tail -n 20"})
F("v1.system.hostname", {"arch": "uname -n"}, ok={"arch": ["hostname", "hostnamectl hostname", "cat /etc/hostname"]})
F("v1.system.last_logins", note={"debian": [("wtmpdb last | head -n 20", "on Debian 13 and later")]})
F("v1.system.dmesg", {"alpine": "doas dmesg | tail -n 50"}, {"alpine": "Shows the latest kernel messages."})
F("sys.screenshot", {"macos": "screencapture ~/Desktop/screenshot.png"}, {"macos": "Saves the whole screen as screenshot.png on the Desktop."}, words=r"screen\.png|in this folder|picture of the whole screen here", ok={"macos": ["screencapture screen.png", "screencapture -x screen.png", "screencapture -i ~/Desktop/screenshot.png"]})
F("v1.system.screenshot", words=r"^take a screenshot$|^capture the screen$")
F("sys.open_app", {"macos": "open -a '{{macapp}}'"}, ok={"macos": ["open -a {{macapp}}", "open /Applications/{{macapp}}.app"]})
F("v1.system.open_app", {"macos": "open -a '{{appname}}'"})
F("v1.system.quit_app", {"macos": "osascript -e 'quit app \"{{appname}}\"'"})
F("v1.disk.eject", {o: "umount /run/media/$USER/{{vol}}" for o in ("arch", "fedora", "opensuse", "alpine", "linux")}, ok={"debian": ["udisksctl unmount -b /dev/disk/by-label/{{vol}}"]})
F("v1.disk.write_iso", {"macos": "diskutil unmountDisk /dev/{{disk}} && sudo dd if={{iso}} of=/dev/r{{disk}} bs=4m"}, ok={"macos": ["sudo dd if={{iso}} of=/dev/r{{disk}} bs=4m"]})
F("v1.disk.write_iso_linux", {"alpine": "doas dd if={{iso}} of={{devw}} bs=4M conv=fsync"}, {"alpine": "Overwrites all of {{devw}} with {{iso}}. Check the device with cat /proc/partitions first."})

F("v1.system.which", words=r"installed")
F("sys.open_file", words=r"^view ")
F("sys.mdls", words=r"^metadata (of|for) \{\{file\}\}$|^show metadata")
F("v1.files.stat", words=r"metadata")
F("v1.packages.rustup", words=r"^(install|get) rust$|^i need rust$")
F("mac.doc_convert", words=r"^convert \{\{doc\}\} to \{\{fmt\}\}$|^\{\{doc\}\} to \{\{fmt\}\}$")
F("text.wc_l", words=r"^number (of )?lines|^number lines")
F("v1.packages.upgrade_all", words_for={"macos": r"^install (all )?updates$"})
F("sys.top_cpu", {**{o: "ps aux --sort=-%cpu | head -n 11" for o in GNUL}, "macos": "ps aux -r | head -n 11"}, ok={**{o: ["top", "htop"] for o in GNUL}, "macos": ["top -o cpu", "top"]})
F("sys.top_mem", {**{o: "ps aux --sort=-%mem | head -n 11" for o in GNUL}, "macos": "ps aux -m | head -n 11"}, ok={**{o: ["top -o %MEM", "htop"] for o in GNUL}, "macos": ["top -o mem"]})
F("v1.files.size_dir", pools={"dir": ["~/Downloads", "~/Documents", "~/projects", "build", "node_modules", "/var/log", "/tmp", "assets", "photos", "dist", "backup", "~/Library", "~/.cache", "/opt", "src", "videos", "/usr/local", "music"]})
F("node.npm_run", words=r"^npm run")

# --- media
F("mac.img_heic_all", {"macos": "for f in *.[hH][eE][iI][cC]; do sips -s format jpeg \"$f\" --out \"${f%.*}.jpg\"; done"}, ok={"macos": ["for f in *.heic; do sips -s format jpeg \"$f\" --out \"${f%.heic}.jpg\"; done", "for f in *.HEIC; do sips -s format jpeg \"$f\" --out \"${f%.HEIC}.jpg\"; done"]})
F("v1.media.compress_vid", explain={"fedora": "Writes a smaller copy as {{vidbase}}_small.mp4. Needs the full ffmpeg from RPM Fusion.", "opensuse": "Writes a smaller copy as {{vidbase}}_small.mp4. Needs ffmpeg from Packman."})

# old tasks that a v3 task answers: {old id: (kept id, {old slot: new slot})}; the wordings move over
MERGE = {
    "v1.system.svc_start": ("svc.start", {"svc": "name"}), "v1.system.svc_stop": ("svc.stop", {"svc": "name"}), "v1.system.svc_restart": ("svc.restart", {"svc": "name"}),
    "v1.system.svc_status": ("svc.status", {"svc": "name"}), "v1.system.svc_enable": ("svc.enable", {"svc": "name"}), "v1.system.services": ("svc.list_running", {}),
    "v1.packages.install": ("pm.install", {"pkg": "name"}), "v1.packages.remove": ("pm.remove", {"pkg": "name"}), "v1.packages.outdated": ("pm.list_updates", {}),
    "v1.packages.list_installed": ("pm.list_installed", {}), "v1.system.add_user": ("adm.user_add", {}), "sys.dmesg": ("v1.system.dmesg", {}),
    "v1.system.ram_usage": ("sys.mem", {}), "sys.lsblk": ("v1.disk.list", {}), "sys.mounts": ("v1.disk.mounts", {}), "sys.gpu": ("v1.system.gpu", {}), "sys.temps": ("v1.system.temp", {}),
    "sys.cpu_info": ("v1.system.cpu", {}), "adm.port_kill": ("v1.processes.port_kill", {}), "sys.sudo_last": ("v1.system.sudo_last", {}), "sys.shutdown_later": ("v1.system.shutdown_later", {}),
    "sys.reload_rc": ("v1.system.reload_rc", {}), "v1.archives.gzip": ("arch.gzip", {"tf": "log"}), "v1.text.json_pretty": ("text.jq_pretty", {}), "v1.system.shutdown": ("adm.poweroff", {}),
    "v1.files.delete_file": ("files.delete_file", {}), "v1.files.diff": ("files.diff_files", {}), "v1.dev.docker_ps": ("docker.ps", {}), "v1.dev.docker_rm": ("docker.rm", {}),
    "v1.archives.tar_extract": ("arch.tar_extract", {}), "v1.archives.tar_list": ("arch.tar_list", {}), "v1.archives.unzip": ("arch.unzip", {}), "v1.archives.zip_list": ("arch.unzip_list", {}),
    "v1.git.unstage": ("git.unstage", {"srcfile": "gitfile"}), "v1.git.restore_file": ("git.discard_file", {"srcfile": "gitfile"}), "v1.dev.run_py": ("py.py_run", {}), "v1.dev_node.node_run": ("node.node_run", {}),
    "v1.network.ping": ("net.ping", {}), "v1.processes.pkill": ("sys.kill_name", {}), "v1.files.open_file": ("sys.open_file", {}), "v1.dev.docker_logs": ("docker.logs_f", {}), "v1.packages.nvm": ("node.nvm_install", {}),
    "v1.dev_docker.compose_exec": ("docker.compose_exec", {"csvc": "ctr"}), "v1.dev_docker.compose_restart": ("docker.compose_restart", {"csvc": "ctr"}), "v1.dev_docker.docker_restart": ("docker.restart", {}),
    "v1.git.add_file": ("git.add_file", {"srcfile": "gitfile"}), "v1.git.blame": ("git.blame", {"srcfile": "gitfile"}), "v1.git.delete_branch": ("git.branch_delete", {}), "v1.git.cherry_pick": ("git.cherry_pick", {"sha": "commit"}),
    "v1.git.untrack": ("git.rm_cached", {"srcfile": "gitfile"}), "v1.network.http_post": ("net.curl_json_post", {}), "v1.packages.npm_ci": ("node.npm_install", {}), "v1.dev_node.npm_run_script": ("node.npm_run", {"script": "npmscript"}),
    "sys.brew_cask": ("v1.packages.cask", {}), "v1.packages.search": ("pm.search", {"pkg": "name"}), "sys.base64_enc": ("v1.dev.base64_enc", {"file": "tf"}), "sys.empty_trash": ("v1.files.empty_trash", {}),
    "v1.system.set_env": ("sys.env_set", {"val": "envval"}), "sys.reveal": ("v1.files.reveal_file", {}), "v1.processes.top_cpu": ("sys.top_cpu", {}), "v1.processes.top_mem": ("sys.top_mem", {}), "sys.trash_file": ("v1.files.trash", {}),
    "sys.which": ("v1.system.which", {}), "v1.text.head": ("text.head_n", {"n": "lines"}), "v1.text.tail": ("text.tail_n", {"n": "lines"}), "v1.text.less": ("text.less_file", {"tf": "log"}), "v1.text.wc_l": ("text.wc_l", {}), "v1.text.wc_w": ("text.wc_w", {}),
    "v1.files.sort_time": ("files.ls_time", {}), "v1.dev_build.go_build": ("go.build", {}), "sys.ps_tree": ("v1.processes.ptree", {}), "v1.files.find_empty": ("files.empty_files", {}), "v1.files.find_empty_dirs": ("files.empty_dirs", {}),
    "files.du_dir": ("v1.files.size_dir", {"sysdir": "dir"}), "v1.dev_build.build_size": ("v1.files.size_dir", {}), "v1.text.cat": ("text.cat_file", {}), "net.rsync_local": ("v1.files.rsync", {}), "pm.cask_install": ("v1.packages.cask", {"name": "app"}), "pm.cask_remove": ("v1.packages.cask_remove", {"name": "app"}),
}


def _spread(d):
    if d is None:
        return {}
    out = {}
    for g in ("all", "all5", "gnu", "rpm"):
        if g in d:
            for o in GROUPS[g] + (("linux",) if g in ("all", "all5") else ()):
                out[o] = d[g]
    out.update({k: v for k, v in d.items() if k not in GROUPS})
    return out


def apply(tasks):
    by = {t["id"]: t for t in tasks}
    missing = [i for i in list(FIX) + list(MERGE) + [m[0] for m in MERGE.values()] if i not in by]
    assert not missing, missing
    for i, f in FIX.items():
        t = by[i]
        for o, c in _spread(f["cmds"]).items():
            if o in t["cmds"] or o == "alpine":
                old = t["cmds"].get(o)
                if old and old != c and old not in t["ok"].get(o, []) and f.get("keep_old", False):
                    t["ok"].setdefault(o, []).append(old)
                t["cmds"][o] = c
                t["explain"].setdefault(o, t["explain"].get("debian") or next(iter(t["explain"].values())))
        for k in ("explain",):
            for o, e in _spread(f[k]).items():
                if o in t["cmds"]:
                    t[k][o] = e
        for o, a in _spread(f.get("ok")).items():
            if o in t["cmds"]:
                t["ok"][o] = [x for x in dict.fromkeys(list(t["ok"].get(o) or []) + a) if x != t["cmds"][o]]
        for o, a in _spread(f.get("note")).items():
            t["note"][o] = list(t["note"].get(o) or []) + a
        for o in f.get("drop", ()):
            t["cmds"].pop(o, None)
        if i == "sys.hw_overview":
            t["safety"] = "safe"        # lshw on Linux still gets "confirm" from its sudo
        if "safety" in f:
            t["safety"] = f["safety"]
        for s, p in (f.get("pools") or {}).items():
            t["pools"][s] = p
        human = t.get("human") or []
        if "words" in f:
            rx = re.compile(f["words"])
            t["wordings"] = [w for w in t["wordings"] if not rx.search(w)]
            t["words"] = {o: [w for w in ws if not rx.search(w)] for o, ws in t["words"].items()}
            human = [w for w in human if not rx.search(w)]
        if "keep" in f:
            rx = re.compile(f["keep"])
            t["wordings"] = [w for w in t["wordings"] if rx.search(w)]
            human = [w for w in human if rx.search(w)]
        for s in f.get("need", ()):
            human = [w for w in human if "{{%s}}" % s in w]
            t["wordings"] = [w for w in t["wordings"] if "{{%s}}" % s in w]
        t["human"] = human
        t["wordings"] += f.get("add", [])
        t.setdefault("skip", {})
        for o, rx in (f.get("words_for") or {}).items():
            t["skip"][o] = rx
        for o, ws in (f.get("add_for") or {}).items():
            t.setdefault("extra", {})[o] = ws
    for t in tasks:
        c = t["cmds"].get("debian", "")
        if re.match(r"(sudo )?flatpak ", c) and "linux" not in t["cmds"]:
            t["cmds"]["linux"] = c
            t["explain"]["linux"] = t["explain"]["debian"]
            t["unknown"] = None
    for i, src in (("v1.packages.cask", "pm.cask_install"), ("v1.packages.cask_remove", "pm.cask_remove")):
        have = by[i]["pools"]["cask"]["macos"]
        more = [{"app": v["name"], "cask": v["pkg"], "appname": v["name"]} for v in (by[src]["pools"]["pkg"].get("macos") or []) if v["pkg"] not in {h["cask"] for h in have}]
        by[i]["pools"] = {s: {"macos": have + more} for s in ("app", "cask")}
    for old, (new, ren) in MERGE.items():
        t, k = by[old], by[new]
        mv = lambda w: re.sub(r"\{\{(\w+)\}\}", lambda m: "{{%s}}" % ren.get(m.group(1), m.group(1)), w)
        have = set(k["wordings"]) | set(k.get("human") or [])
        # only wordings whose slots the kept task knows, for tasks that exist on the same kind of systems
        slots = set(re.findall(r"\{\{(\w+)\}\}", " ".join(k["wordings"])))
        for src, dst in (("wordings", "wordings"), ("human", "human")):
            for w in map(mv, t.get(src) or []):
                if w not in have and set(re.findall(r"\{\{(\w+)\}\}", w)) == slots and not re.search(r"\b(apt|apt-get|brew|ubuntu|debian|mac|macos|linux|systemctl)\b", w):
                    k.setdefault(dst, []).append(w)
                    have.add(w)
        for o, c in t["cmds"].items():          # the old answer still counts as right
            if o in k["cmds"] and mv(c) != k["cmds"][o] and not ren:
                k["ok"].setdefault(o, [])
                if c not in k["ok"][o]:
                    k["ok"][o] = list(k["ok"][o]) + [c]
        k["common"] = k["common"] or t["common"]
    return [t for t in tasks if t["id"] not in MERGE]
