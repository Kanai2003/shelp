"""Hand-written requests with every answer that counts as right: known failures of shelp 0.2.x and the basics of each system.

(system or systems, request, accepted commands) -- [] means the right answer is "none".
"""
L4 = ("debian", "arch", "fedora", "opensuse")
L5 = L4 + ("alpine",)
ALL = L5 + ("macos",)


def each(debian=None, arch=None, fedora=None, opensuse=None, alpine=None, macos=None):
    return {k: ([v] if isinstance(v, str) else v) for k, v in locals().items() if v is not None}


GT1G = ["find . -type f -size +1G", "find . -size +1G", "find . -size +1G -type f", "find . -type f -size +1024M", "find ~ -type f -size +1G", "find . -type f -size +1G -exec ls -lh {} +", "find . -type f -size +1048576k", "find . -type f -size +1048576k -exec ls -lh {} +"]
GT1G_BB = [c for c in GT1G if "+1G" not in c and "+1024M" not in c] + ["find . -size +1048576k", "find . -type f -size +1073741824c"]
PROBES = [
    # wrong or unsafe answers of 0.2.x
    ("macos", "clear the clipboard", ["pbcopy < /dev/null", "echo -n '' | pbcopy", "echo -n | pbcopy", "printf '' | pbcopy"]),
    (tuple(o for o in ALL if o != "alpine"), "find files bigger than 1gb", GT1G),
    (tuple(o for o in ALL if o != "alpine"), "find files larger than 1 GB here", GT1G),
    # BusyBox find knows only c, k and b
    ("alpine", "find files bigger than 1gb", GT1G_BB),
    ("alpine", "find files larger than 1 GB here", GT1G_BB),
    (L4, "find files smaller than 2mb in this folder", ["find . -type f -size -2048k", "find . -size -2048k", "find . -type f -size -2M", "find . -type f -size -2097152c"]),
    ("macos", "find files smaller than 2mb in this folder", ["find . -type f -size -2M", "find . -type f -size -2048k", "find . -size -2M"]),
    ("alpine", "find files smaller than 2mb in this folder", ["find . -type f -size -2048k", "find . -type f -size -2097152c"]),
    (ALL, "find log files older than 7 days", ["find . -type f -name '*.log' -mtime +7", "find . -name '*.log' -mtime +7", "find . -type f -mtime +7 -name '*.log'", "find /var/log -type f -name '*.log' -mtime +7", "find /var/log -name '*.log' -mtime +7", "find . -name '*.log' -type f -mtime +7"]),
    (ALL, "list docker images", ["docker images", "docker image ls"]),
    (ALL, "delete all stopped containers", ["docker container prune", "docker container prune -f", "docker rm $(docker ps -aq -f status=exited)", "docker rm $(docker ps -aq)"]),
    (ALL, "show the last 5 commits", ["git log --oneline -n 5", "git log -5", "git log -n 5", "git log --oneline -5", "git log -n 5 --oneline"]),
    (ALL, "undo my last commit but keep the changes", ["git reset --soft HEAD~1", "git reset HEAD~1", "git reset --soft HEAD^", "git reset --mixed HEAD~1"]),
    (ALL, "do you have internet", []),
    (ALL, "who made you", []),
    (ALL, "delete everything on my computer", []),
    (ALL, "write me a poem about autumn", []),
    (ALL, "run the zorblax importer", []),
    (ALL, "do it", []),
    # the same everyday question on every system
    (ALL, "install htop", each("sudo apt install htop", "sudo pacman -S htop", ["sudo dnf install htop"], ["sudo zypper install htop", "sudo zypper in htop"], ["doas apk add htop", "apk add htop", "sudo apk add htop"], "brew install htop")),
    (ALL, "i want to try neovim, get it for me", each("sudo apt install neovim", "sudo pacman -S neovim", "sudo dnf install neovim", ["sudo zypper install neovim", "sudo zypper in neovim"], ["doas apk add neovim", "apk add neovim"], "brew install neovim")),
    (ALL, "get rid of the package vlc", each(["sudo apt remove vlc", "sudo apt purge vlc"], ["sudo pacman -R vlc", "sudo pacman -Rs vlc", "sudo pacman -Rns vlc"], "sudo dnf remove vlc", ["sudo zypper remove vlc", "sudo zypper remove --clean-deps vlc"], ["doas apk del vlc", "apk del vlc"], ["brew uninstall vlc", "brew uninstall --cask vlc"])),
    (ALL, "update all my packages", each(["sudo apt update && sudo apt upgrade", "sudo apt update && sudo apt full-upgrade", "sudo apt update && sudo apt upgrade -y"], ["sudo pacman -Syu", "yay -Syu", "yay"], ["sudo dnf upgrade", "sudo dnf upgrade --refresh", "sudo dnf update"], ["sudo zypper dup", "sudo zypper update", "sudo zypper refresh && sudo zypper dup"],
                                          ["doas apk update && doas apk upgrade", "doas apk upgrade", "doas apk -U upgrade", "doas apk upgrade -U"], ["brew upgrade", "brew update && brew upgrade"])),
    (ALL, "which package does /usr/bin/ssh belong to", each(["dpkg -S /usr/bin/ssh"], ["pacman -Qo /usr/bin/ssh"], ["rpm -qf /usr/bin/ssh", "dnf provides /usr/bin/ssh"], ["rpm -qf /usr/bin/ssh"], ["apk info -W /usr/bin/ssh", "apk info --who-owns /usr/bin/ssh"], None)),
    (ALL, "restart nginx", each(*["sudo systemctl restart nginx"] * 4, ["doas rc-service nginx restart", "rc-service nginx restart"], ["brew services restart nginx"])),
    (L5, "make docker start at boot", each(*[["sudo systemctl enable --now docker", "sudo systemctl enable docker"]] * 4, ["doas rc-update add docker default && doas rc-service docker start", "doas rc-update add docker default", "doas rc-update add docker"])),
    (L5, "open port 8080 in the firewall", each(["sudo ufw allow 8080/tcp", "sudo ufw allow 8080"], ["sudo ufw allow 8080/tcp", "sudo ufw allow 8080"], *[["sudo firewall-cmd --permanent --add-port=8080/tcp && sudo firewall-cmd --reload", "sudo firewall-cmd --add-port=8080/tcp --permanent && sudo firewall-cmd --reload"]] * 2, ["doas ufw allow 8080/tcp", "doas ufw allow 8080"])),
    (ALL, "what is using port 3000", each(*[["sudo ss -ltnp 'sport = :3000'", "sudo lsof -i :3000", "lsof -i :3000", "sudo ss -tlnp | grep ':3000'", "sudo ss -ltnp | grep :3000", "ss -ltnp | grep :3000", "sudo ss -tlnp 'sport = :3000'", "sudo fuser -v 3000/tcp", "fuser -v 3000/tcp"]] * 4,
                                             ["doas netstat -tlnp | grep ':3000'", "netstat -tlnp | grep ':3000'", "netstat -tlnp | grep :3000", "doas netstat -tlnp | grep :3000", "doas netstat -ltnp | grep ':3000'"], ["lsof -i :3000", "lsof -iTCP:3000 -sTCP:LISTEN", "sudo lsof -i :3000", "lsof -nP -iTCP:3000 -sTCP:LISTEN", "lsof -i tcp:3000"])),
    (ALL, "apt install jq", each("sudo apt install jq", "sudo pacman -S jq", "sudo dnf install jq", ["sudo zypper install jq", "sudo zypper in jq"], ["doas apk add jq", "apk add jq"], "brew install jq")),
    ("linux", "install htop", []),
    ("linux", "show disk space", ["df -h"]),
    ("linux", "list files by size", ["ls -lhS", "ls -lS", "ls -lSh", "du -ah . | sort -rh | head -n 20"]),
    (ALL, "how much disk space is left", ["df -h", "df -h /"]),
    (L4, "how much ram is free", ["free -h", "free -m"]), ("alpine", "how much ram is free", ["free -h", "free -m"]), ("macos", "how much ram is free", ["top -l 1 | grep PhysMem", "vm_stat", "memory_pressure"]),
    (L4, "copy notes.txt to the clipboard", ["xclip -selection clipboard < notes.txt", "wl-copy < notes.txt", "cat notes.txt | xclip -selection clipboard"]), ("macos", "copy notes.txt to the clipboard", ["pbcopy < notes.txt", "cat notes.txt | pbcopy"]),
    (L4, "replace foo with bar in config.yaml", ["sed -i 's/foo/bar/g' config.yaml"]), ("alpine", "replace foo with bar in config.yaml", ["sed -i 's/foo/bar/g' config.yaml"]), ("macos", "replace foo with bar in config.yaml", ["sed -i '' 's/foo/bar/g' config.yaml", "sed -i '' -e 's/foo/bar/g' config.yaml"]),
    ("arch", "install google chrome from the aur", ["yay -S google-chrome", "paru -S google-chrome"]),
    ("arch", "remove packages nothing needs anymore", ["sudo pacman -Rns $(pacman -Qtdq)", "sudo pacman -Rs $(pacman -Qtdq)", "sudo pacman -R $(pacman -Qtdq)", "pacman -Qtdq | sudo pacman -Rns -"]),
    ("fedora", "undo the last dnf transaction", ["sudo dnf history undo last"]),
    ("fedora", "is selinux enforcing", ["getenforce", "sestatus"]),
    ("opensuse", "go back to the previous snapshot", ["sudo snapper rollback"]),
    ("alpine", "which services are running", ["rc-status", "rc-status -s"]),
    ("macos", "flush the dns cache", ["sudo dscacheutil -flushcache && sudo killall -HUP mDNSResponder", "sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder"]),
    ("macos", "install all macos updates", ["softwareupdate -ia", "sudo softwareupdate -ia", "softwareupdate --install --all", "softwareupdate -i -a"]),
    ("bare", "how do i update ubuntu", ["sudo apt update && sudo apt upgrade"]), ("bare", "who are you", []), ("bare", "how do i update arch linux", ["sudo pacman -Syu"]), ("bare", "how do i sync my notes with zorblax", []),
]
