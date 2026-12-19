# Ubuntu 22.04 image used by dataset/v2/verify.py to check every Debian command:
# programs exist, flags parse, and read-only ("safe") commands actually run.
# Build: docker build -t shelp-v2-verify:ubuntu22.04 dataset/v2/verify
FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
 coreutils findutils grep sed gawk diffutils patch util-linux procps psmisc iproute2 iputils-ping \
 iputils-tracepath traceroute net-tools dnsutils whois netcat-openbsd curl wget ca-certificates \
 openssh-client rsync git git-lfs jq tar gzip bzip2 xz-utils zstd zip unzip p7zip-full lsof file less \
 bc tree htop ncdu tmux screen vim nano zsh python3 python3-pip python3-venv nodejs npm golang-go cargo \
 make gcc cmake sqlite3 openssl gnupg xclip xsel xdg-utils at cron sudo man-db apt-file \
 systemd dbus ufw iptables nftables kmod pciutils usbutils lshw dmidecode lm-sensors sysstat \
 strace ltrace binutils inotify-tools rfkill iw wireless-tools e2fsprogs \
 parted fdisk cryptsetup-bin pv entr fzf ripgrep fd-find bat hyperfine \
 poppler-utils qpdf aria2 telnet mtr-tiny nmap iperf3 apache2-utils lynx w3m \
 moreutils acl attr libnotify-bin \
 alsa-utils dconf-cli libglib2.0-bin docker.io docker-compose-v2 \
 gh rename bsdmainutils ncal acct lsb-release ruby perl \
 redis-tools httpie unrar-free colordiff wdiff gettext-base \
 plocate tcpdump iotop nethogs iftop \
 && rm -rf /var/lib/apt/lists/*
RUN ln -sf /usr/bin/fdfind /usr/local/bin/fd && ln -sf /usr/bin/batcat /usr/local/bin/bat
