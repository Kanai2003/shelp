"""Package names per system: the name people say -> the package that has it.

Columns: said | debian | arch | fedora | opensuse | alpine | macos
  =          same as the first column
  -          not in the system's own repositories (no install row is made)
  aur:x      Arch User Repository (installed with yay)
  cask:x     Homebrew cask
A first column like "a / b" gives several spoken names for one row.
Checked by check_packages.py against the package lists we could reach (see README, "What was checked").
"""

TABLE = """
htop | = | = | = | = | = | =
btop | = | = | = | = | = | =
wget | = | = | = | = | = | =
curl | = | = | = | = | = | =
git | = | = | = | = | = | =
git-lfs | = | = | = | = | = | =
jq | = | = | = | = | = | =
yq | = | go-yq | = | = | yq-go | =
tree | = | = | = | = | = | =
ripgrep | = | = | = | = | = | =
fzf | = | = | = | = | = | =
bat | = | = | = | = | = | =
fd | fd-find | = | fd-find | = | = | =
eza | = | = | - | = | = | =
zoxide | = | = | = | = | = | =
tmux | = | = | = | = | = | =
screen | = | = | = | = | = | =
vim | = | = | vim-enhanced | = | = | =
neovim | = | = | = | = | = | =
emacs | = | = | = | = | = | =
nano | = | = | = | = | = | =
micro | = | = | = | micro-editor | = | =
zsh | = | = | = | = | = | =
fish | = | = | = | = | = | =
bash-completion | = | = | = | = | = | =
starship | - | = | - | = | = | =
ncdu | = | = | = | = | = | =
nmap | = | = | = | = | = | =
netcat | netcat-openbsd | openbsd-netcat | nmap-ncat | netcat-openbsd | netcat-openbsd | =
traceroute | = | = | = | = | - | -
dig | bind9-dnsutils | bind | bind-utils | bind-utils | bind-tools | bind
whois | = | = | = | = | = | =
tcpdump | = | = | = | = | = | =
wireshark | = | wireshark-qt | = | = | = | cask:wireshark-app
iperf3 | = | = | = | iperf | = | =
mtr | = | = | = | = | = | =
iftop | = | = | = | = | = | =
nethogs | = | = | = | = | = | =
iotop | = | = | = | = | = | -
lsof | = | = | = | = | = | =
strace | = | = | = | = | = | -
gdb | = | = | = | = | = | =
valgrind | = | = | = | = | = | -
rsync | = | = | = | = | = | =
rclone | = | = | = | = | = | =
unzip | = | = | = | = | = | =
zip | = | = | = | = | = | =
7zip / 7z | p7zip-full | 7zip | 7zip | 7zip | 7zip | sevenzip
unrar | = | = | - | = | - | -
zstd | = | = | = | = | = | =
ffmpeg | = | = | ffmpeg-free | = | = | =
imagemagick | = | = | ImageMagick | ImageMagick | = | =
exiftool | libimage-exiftool-perl | perl-image-exiftool | perl-Image-ExifTool | exiftool | = | =
graphviz | = | = | = | = | = | =
pandoc | = | pandoc-cli | = | = | pandoc-cli | =
poppler tools / pdftotext | poppler-utils | poppler | poppler-utils | poppler-tools | poppler-utils | poppler
ghostscript | = | = | = | = | = | =
tesseract / tesseract ocr | tesseract-ocr | tesseract | tesseract | tesseract-ocr | tesseract-ocr | tesseract
yt-dlp | = | = | = | = | = | =
aria2 | = | = | = | = | = | =
mpv | = | = | = | = | = | =
sox | = | = | = | = | = | =
python / python3 | python3 | python | python3 | python3 | python3 | python
pip | python3-pip | python-pip | python3-pip | python3-pip | py3-pip | -
pipx | = | python-pipx | = | python3-pipx | = | =
uv | - | = | = | = | = | =
poetry | python3-poetry | python-poetry | = | python3-poetry | = | =
node / nodejs | nodejs | nodejs | nodejs | nodejs-default | nodejs | node
npm | = | = | - | npm-default | = | -
yarn | yarnpkg | = | yarnpkg | = | = | =
pnpm | - | = | pnpm | - | = | =
go / golang | golang-go | go | golang | go | go | go
rust | rustc | = | = | = | = | =
cargo | = | rust | = | = | = | rust
rustup | = | = | = | = | = | =
ruby | = | = | = | = | = | =
php | = | = | = | php8 | php84 | =
composer | = | = | = | php-composer2 | = | =
perl | = | = | = | = | = | =
lua | lua5.4 | = | = | lua54 | lua5.4 | =
java / a jdk | default-jdk | jdk-openjdk | java-latest-openjdk-devel | java-21-openjdk-devel | openjdk21 | openjdk
maven | = | = | = | = | = | =
gradle | = | = | - | = | = | =
gcc | = | = | = | = | = | =
g++ | = | gcc | gcc-c++ | gcc-c++ | = | gcc
clang | = | = | = | = | = | llvm
cmake | = | = | = | = | = | =
make | = | = | = | = | = | =
meson | = | = | = | = | = | =
ninja | ninja-build | = | ninja-build | = | = | =
autoconf | = | = | = | = | = | =
pkg-config | = | pkgconf | pkgconf-pkg-config | = | pkgconf | pkgconf
shellcheck | = | = | ShellCheck | ShellCheck | = | =
shfmt | = | = | = | = | = | =
docker | docker.io | docker | moby-engine | docker | docker | cask:docker-desktop
docker compose | docker-compose-v2 | docker-compose | docker-compose | docker-compose | docker-cli-compose | docker-compose
podman | = | = | = | = | = | =
buildah | = | = | = | = | = | -
distrobox | = | = | = | = | = | -
kubectl | - | = | - | - | = | kubernetes-cli
helm | - | = | = | = | = | =
k9s | - | = | - | = | = | =
ansible | = | = | = | = | = | =
github cli / gh | gh | github-cli | gh | gh | github-cli | gh
lazygit | - | = | - | = | = | =
nginx | = | = | = | = | = | =
apache | apache2 | apache | httpd | apache2 | apache2 | httpd
caddy | = | = | = | = | = | =
haproxy | = | = | = | = | = | =
postgresql / postgres | postgresql | postgresql | postgresql-server | postgresql-server | postgresql17 | postgresql@17
mariadb | mariadb-server | mariadb | mariadb-server | mariadb | mariadb | mariadb
redis | redis-server | valkey | valkey | redis | redis | redis
sqlite | sqlite3 | sqlite | sqlite | sqlite3 | sqlite | sqlite
memcached | = | = | = | = | = | =
rabbitmq | rabbitmq-server | rabbitmq | rabbitmq-server | rabbitmq-server | rabbitmq-server | rabbitmq
ssh server / openssh server | openssh-server | openssh | openssh-server | openssh-server | openssh-server | -
fail2ban | = | = | = | = | = | =
ufw | = | = | = | - | = | -
certbot | = | = | = | - | = | =
wireguard | wireguard-tools | wireguard-tools | wireguard-tools | wireguard-tools | wireguard-tools | wireguard-tools
openvpn | = | = | = | = | = | =
tailscale | - | = | = | = | = | =
samba | = | = | = | = | = | =
nfs client | nfs-common | nfs-utils | nfs-utils | nfs-client | nfs-utils | -
sshfs | = | = | fuse-sshfs | = | = | -
syncthing | = | = | = | = | = | =
borg / borgbackup | borgbackup | borg | borgbackup | borgbackup | borgbackup | borgbackup
restic | = | = | = | = | = | =
gparted | = | = | = | = | = | -
smartctl / smartmontools | smartmontools | smartmontools | smartmontools | smartmontools | smartmontools | smartmontools
lm-sensors / sensors | lm-sensors | lm_sensors | lm_sensors | sensors | lm-sensors | -
ntfs support | ntfs-3g | ntfs-3g | ntfs-3g | ntfs-3g | ntfs-3g | -
exfat support | exfatprogs | exfatprogs | exfatprogs | exfatprogs | exfatprogs | -
btrfs tools | btrfs-progs | btrfs-progs | btrfs-progs | btrfsprogs | btrfs-progs | -
flatpak | = | = | = | = | = | -
xclip | = | = | = | = | = | =
wl-clipboard | = | = | = | = | = | -
stow | = | = | = | = | = | =
direnv | = | = | = | = | = | =
watchman | = | aur:watchman-bin | - | - | - | =
entr | = | = | = | = | = | =
hyperfine | = | = | = | = | = | =
tldr | tldr-py | tldr | tldr | - | - | tlrc
man pages | manpages | man-pages | man-pages | man-pages | man-pages | -
fastfetch | - | = | = | = | = | =
cowsay | = | = | = | = | = | =
cmatrix | = | = | = | = | = | =
sl | = | = | = | = | = | =
firefox | = | = | = | MozillaFirefox | = | cask:firefox
chromium | - | = | = | = | = | cask:chromium
google chrome / chrome | - | aur:google-chrome | - | - | - | cask:google-chrome
brave / brave browser | - | aur:brave-bin | - | - | - | cask:brave-browser
thunderbird | = | = | = | MozillaThunderbird | = | cask:thunderbird
libreoffice | = | libreoffice-fresh | = | = | = | cask:libreoffice
vlc | = | = | = | = | = | cask:vlc
gimp | = | = | = | = | = | cask:gimp
inkscape | = | = | = | = | = | cask:inkscape
blender | = | = | = | = | = | cask:blender
audacity | = | = | = | = | = | cask:audacity
obs / obs studio | obs-studio | obs-studio | obs-studio | obs-studio | obs-studio | cask:obs
krita | = | = | = | = | = | cask:krita
keepassxc | = | = | = | = | = | cask:keepassxc
qbittorrent | = | = | = | = | = | cask:qbittorrent
transmission | = | transmission-cli | = | = | transmission-cli | cask:transmission
virtualbox | = | = | - | = | - | cask:virtualbox
qemu | qemu-system | qemu-full | qemu-kvm | = | qemu-system-x86_64 | =
virt-manager | = | = | = | = | = | -
vs code / visual studio code | - | aur:visual-studio-code-bin | - | - | - | cask:visual-studio-code
slack | - | aur:slack-desktop | - | - | - | cask:slack
spotify | - | aur:spotify | - | - | - | cask:spotify
zoom | - | aur:zoom | - | - | - | cask:zoom
discord | - | = | - | - | - | cask:discord
telegram | - | telegram-desktop | telegram-desktop | telegram-desktop | telegram-desktop | cask:telegram
kitty | = | = | = | = | = | cask:kitty
alacritty | = | = | = | = | = | cask:alacritty
iterm / iterm2 | - | - | - | - | - | cask:iterm2
rectangle | - | - | - | - | - | cask:rectangle
gnome tweaks | gnome-tweaks | gnome-tweaks | gnome-tweaks | gnome-tweaks | gnome-tweaks | -
plocate | = | = | = | = | = | -
cronie / cron | cron | cronie | cronie | cron | cronie | -
network manager | network-manager | networkmanager | NetworkManager | NetworkManager | networkmanager | -
bluez / bluetooth support | bluez | bluez | bluez | bluez | bluez | -
cups / printer support | cups | cups | cups | cups | cups | -
figlet | = | = | = | = | = | =
hugo | = | = | = | = | = | =
the noto fonts / noto fonts | fonts-noto | noto-fonts | google-noto-sans-fonts | google-noto-sans-fonts | font-noto | cask:font-noto-sans
emoji fonts | fonts-noto-color-emoji | noto-fonts-emoji | google-noto-color-emoji-fonts | google-noto-coloremoji-fonts | font-noto-emoji | -
the openssl headers / openssl dev files | libssl-dev | openssl | openssl-devel | libopenssl-devel | openssl-dev | openssl@3
the zlib headers / zlib dev files | zlib1g-dev | zlib | zlib-devel | zlib-devel | zlib-dev | zlib
the sqlite headers / sqlite dev files | libsqlite3-dev | sqlite | sqlite-devel | sqlite3-devel | sqlite-dev | sqlite
the libffi headers / libffi dev files | libffi-dev | libffi | libffi-devel | libffi-devel | libffi-dev | libffi
the readline headers / readline dev files | libreadline-dev | readline | readline-devel | readline-devel | readline-dev | readline
the ncurses headers / ncurses dev files | libncurses-dev | ncurses | ncurses-devel | ncurses-devel | ncurses-dev | ncurses
the curl headers / libcurl dev files | libcurl4-openssl-dev | curl | libcurl-devel | libcurl-devel | curl-dev | curl
the postgres headers / libpq dev files | libpq-dev | postgresql-libs | libpq-devel | postgresql-devel | libpq-dev | libpq
the python headers / python dev files | python3-dev | python | python3-devel | python3-devel | python3-dev | python
the libxml2 headers / libxml2 dev files | libxml2-dev | libxml2 | libxml2-devel | libxml2-devel | libxml2-dev | libxml2
the libjpeg headers / jpeg dev files | libjpeg-dev | libjpeg-turbo | libjpeg-turbo-devel | libjpeg8-devel | libjpeg-turbo-dev | jpeg-turbo
the libpng headers / png dev files | libpng-dev | libpng | libpng-devel | libpng16-devel | libpng-dev | libpng
"""

COLS = ("debian", "arch", "fedora", "opensuse", "alpine", "macos")

# service unit (or OpenRC / brew service) names: the name people say -> per system; "-" = no such service there
SERVICES = """
nginx | nginx | nginx | nginx | nginx | nginx | nginx
apache / the web server apache | apache2 | httpd | httpd | apache2 | apache2 | httpd
ssh / the ssh server / sshd | ssh | sshd | sshd | sshd | sshd | -
docker | docker | docker | docker | docker | docker | -
postgresql / postgres | postgresql | postgresql | postgresql | postgresql | postgresql | postgresql@17
mariadb | mariadb | mariadb | mariadb | mariadb | mariadb | mariadb
redis | redis-server | valkey | valkey | - | redis | redis
cron / the cron service | cron | cronie | crond | cron | crond | -
cups / printing / the print service | cups | cups | cups | cups | cupsd | -
bluetooth | bluetooth | bluetooth | bluetooth | bluetooth | bluetooth | -
network manager | NetworkManager | NetworkManager | NetworkManager | NetworkManager | networkmanager | -
fail2ban | fail2ban | fail2ban | fail2ban | fail2ban | fail2ban | -
haproxy | haproxy | haproxy | haproxy | haproxy | haproxy | haproxy
caddy | caddy | caddy | caddy | caddy | caddy | caddy
grafana | grafana-server | grafana | grafana-server | grafana-server | grafana | grafana
prometheus | prometheus | prometheus | prometheus | prometheus | prometheus | prometheus
memcached | memcached | memcached | memcached | memcached | memcached | memcached
mosquitto | mosquitto | mosquitto | mosquitto | mosquitto | mosquitto | mosquitto
rabbitmq | rabbitmq-server | rabbitmq | rabbitmq-server | rabbitmq-server | rabbitmq-server | rabbitmq
tailscale | tailscaled | tailscaled | tailscaled | tailscaled | tailscale | tailscale
syncthing | - | - | - | - | syncthing | syncthing
libvirt | libvirtd | libvirtd | libvirtd | libvirtd | libvirtd | -
samba | smbd | smb | smb | smb | samba | samba
"""


def _parse(text):
    rows = []
    for line in text.strip().splitlines():
        cells = [c.strip() for c in line.split("|")]
        assert len(cells) == 7, line
        said = [s.strip() for s in cells[0].split(" / ")]
        rows.append((said, {o: (said[0] if v == "=" else v) for o, v in zip(COLS, cells[1:])}))
    return rows


PACKAGES = _parse(TABLE)
SERVICE_ROWS = _parse(SERVICES)
