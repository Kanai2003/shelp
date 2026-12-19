"""Which tldr pages v2 uses.

Rule (same as tldr clients): for Debian use pages/linux/<name>.md if it exists,
else pages/common/<name>.md; for macOS use pages/osx/<name>.md, else common.
Only pages listed here are used: tools that ship with Ubuntu / macOS or are
everyday developer tools. Debian pages must also pass the Docker check.
"""

# cross-platform pages used for both OSes (osx/linux variants win when present)
COMMON_BOTH = """
ls cat cp mv rm mkdir rmdir touch ln chmod chown chgrp find grep egrep fgrep sed awk sort uniq wc head tail cut tr
paste join comm diff cmp patch tee xargs du df ps kill killall pkill pgrep top lsof ping traceroute curl wget ssh scp
sftp rsync tar gzip gunzip zcat zgrep zip unzip bzip2 bunzip2 xz unxz zstd less more file stat date cal uptime who
whoami w id groups hostname uname env printenv which whereis man echo printf basename dirname realpath readlink
shasum base64 openssl dig host nslookup ifconfig sleep time watch tree jq git make python python3 pip pip3 node npm
npx vim nano tmux screen crontab nohup mktemp split fold fmt nl od hexdump xxd strings iconv column rev seq yes bc
expr test true false cksum tput stty logger renice nice ssh-keygen ssh-copy-id ssh-add ssh-agent gpg htop ncdu
docker docker-compose cargo rustc rustup go gcc clang cmake sqlite3 ffmpeg nc netstat traceroute history alias
export cd pwd pushd popd type source mkfifo truncate tac shuf nproc timeout factor numfmt pv entr fzf rg fd bat
ack gh sha256sum sha1sum md5sum sha512sum b2sum csplit expand unexpand tsort look units bzcat bzgrep xzcat xzgrep
7z 7za unrar ditto say open pbcopy pbpaste gem bundle ruby perl java javac mvn gradle psql mysql redis-cli
http https lynx w3m telnet whois mtr nmap iperf3 ab hyperfine tldr exiftool magick convert identify mogrify
pandoc pdftotext qpdf yt-dlp youtube-dl aria2c gzexe rename xdg-open sudo su chsh passwd last lastlog uptime
envsubst diff3 sdiff vimdiff colordiff wdiff tput clear reset script ulimit umask chattr lsattr getfacl setfacl
""".split()

# subcommand page prefixes from common/ ("git-stash", "docker-compose", "npm-install", ...)
COMMON_PREFIXES = ["git-", "docker-", "npm-", "cargo-", "go-", "pip-", "rustup-", "gh-", "openssl-",
                   "ssh-", "gpg-", "python-", "tmux-", "systemctl-", "journalctl-", "apt-", "ip-", "ufw-"]
PREFIX_DENY = {"docker-machine", "docker-swarm", "docker-service", "docker-secret", "docker-node", "docker-stack",
               "docker-slim", "docker-scout", "git-annex", "git-svn", "git-p4", "git-cvsimport", "git-cvsexportcommit",
               "git-cvsserver", "git-quiltimport", "git-send-email", "git-imap-send", "git-request-pull",
               "git-instaweb", "git-daemon", "git-http-backend", "git-shell", "git-upload-pack", "git-receive-pack",
               "git-fast-import", "git-fast-export", "git-credential-cache", "git-credential-store", "gh-codespace",
               "gh-gpg-key", "gh-attestation", "gh-copilot", "openssl-ts", "gpg-zip", "gpg-card", "npm-fund",
               "npm-hook", "npm-team", "npm-org", "npm-access", "npm-owner", "npm-profile", "npm-token",
               "npm-star", "npm-stars", "npm-unstar", "npm-adduser", "npm-login", "npm-logout", "npm-whoami",
               "npm-publish", "npm-unpublish", "npm-deprecate", "npm-dist-tag", "cargo-login", "cargo-logout",
               "cargo-owner", "cargo-publish", "cargo-yank", "rustup-self"}
MAC_ONLY_PREFIXES = ["brew-"]
NOT_MAC = {"tac", "shuf", "nproc", "timeout", "factor", "numfmt", "xdg-open", "sha256sum", "sha1sum", "md5sum",
           "sha512sum", "b2sum", "lastlog", "chattr", "lsattr", "getfacl", "setfacl", "rename", "ditto"}
NOT_LINUX = {"say", "open", "pbcopy", "pbpaste", "ditto"}

# Linux-only pages (pages/linux)
LINUX_ONLY = """
apt apt-get apt-cache apt-file apt-mark aptitude dpkg dpkg-query dpkg-reconfigure systemctl journalctl loginctl
timedatectl hostnamectl localectl systemd-analyze systemd-run ip ss ufw lsblk blkid findmnt mount umount free vmstat
iostat mpstat sar lscpu lsusb lspci lshw dmidecode sensors dmesg xclip xsel xdg-open xdg-mime update-alternatives
useradd usermod userdel groupadd groupdel adduser deluser gpasswd chpasswd passwd sudo visudo lsof fuser
pidof pstree killall pkill pgrep ps top htop iotop nethogs iftop tcpdump traceroute tracepath mtr arp route
iptables nft resolvectl nslookup dig host whois hostname uname uptime last lastlog w who users id groups
ionice nice renice taskset chrt nohup at atq atrm batch crontab watch timeout flock setsid
cp mv rm ls stat df du tar zip unzip gzip sed awk grep find xargs sort uniq wc head tail cut tr tee readlink
realpath mktemp install shred wipefs mkfs mkswap swapon swapoff fdisk parted e2fsck fsck tune2fs resize2fs
losetup cryptsetup chattr lsattr getfacl setfacl lsmod modprobe modinfo depmod sysctl ulimit strace ltrace ldd
nm objdump readelf gdb valgrind perf locate updatedb mlocate plocate inotifywait zramctl rfkill iwconfig iw
gnome-screenshot notify-send zenity xrandr xdotool wmctrl pactl amixer aplay arecord gsettings dconf gio
udisksctl upower powerprofilesctl journalctl coredumpctl busctl networkctl hwclock date cal ncal rename
sha256sum sha1sum md5sum b2sum base32 base64 cksum numfmt nproc shuf tac factor timeout ac apropos whatis man
""".split()
LINUX_PREFIXES = ["apt-", "systemctl-", "ip-", "ufw-", "dpkg-"]
LINUX_PREFIX_DENY = {"apt-moo", "apt-clone", "apt-showsrc", "apt-source", "apt-key", "apt-changelog", "dpkg-buildpackage",
                     "dpkg-deb", "ip-maddress", "ip-netconf", "ip-tuntap", "ip-stats", "ip-monitor", "ip-rule",
                     "systemctl-kexec", "systemctl-switch-root", "systemctl-soft-reboot", "systemctl-mount-image",
                     "systemctl-bind", "systemctl-freeze", "systemctl-thaw", "systemctl-exit", "systemctl-emergency",
                     "systemctl-rescue", "systemctl-isolate", "systemctl-halt", "systemctl-hybrid-sleep",
                     "systemctl-suspend-then-hibernate", "systemctl-hibernate", "systemctl-list-machines",
                     "systemctl-log-level", "systemctl-log-target", "systemctl-service-log-level",
                     "systemctl-service-log-target", "systemctl-service-watchdogs", "systemctl-import-environment",
                     "systemctl-set-property", "systemctl-preset-all", "systemctl-preset", "systemctl-link",
                     "systemctl-add-requires", "systemctl-add-wants", "systemctl-daemon-reexec", "systemctl-help",
                     "systemctl-condreload", "systemctl-condrestart", "systemctl-condstop", "systemctl-default",
                     "systemctl-list-automounts", "systemctl-list-paths", "systemctl-list-sockets",
                     "systemctl-list-jobs", "systemctl-cancel", "systemctl-whoami", "systemctl-unset-environment",
                     "systemctl-set-environment", "systemctl-show-environment", "systemctl-reenable",
                     "systemctl-reload-or-try-restart", "systemctl-try-reload-or-restart", "systemctl-force-reload",
                     "ufw-route", "ufw-prepend", "ufw-insert", "ufw-app"}

# macOS-only pages (pages/osx) that ship with macOS (or Xcode command line tools / Homebrew)
OSX_ONLY = """
afinfo afplay arch base64 bc caffeinate cal cat chflags codesign cut date dd defaults df diskutil
diskutil-partitiondisk ditto dmesg dot_clean drutil du fdesetup fuser head hdiutil iostat ipconfig installer
launchctl locate log look lpstat md5 mdfind mdls mdutil mktemp netstat nettop networkquality networksetup nvram
open osascript pbcopy pbpaste ping pkgutil plutil pmset ps qlmanage reboot rev route say screencapture scutil
security sed shutdown sips softwareupdate spctl split stat sw_vers sync sysctl system_profiler systemsetup tail
textutil tmutil top uname uptime uuidgen vm_stat w wc whatis xattr xcode-select xcodebuild xcrun sntp lipo
shortcuts powermetrics tccutil leaks kmutil csrutil
""".split()
OSX_DENY = {"csrutil", "kmutil", "fdesetup", "nvram"}
