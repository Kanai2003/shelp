"""Tasks whose command depends on the system: packages, services, logs, firewall, users, boot, settings."""
from .dsl import make_X, SYSTEMS
from .pkgtable import PACKAGES, SERVICE_ROWS

X = make_X("pm")
NOPM = "shelp doesn't know this system's package manager, so use its own tool to handle {{name}}."
NOPM0 = "shelp doesn't know this system's package manager, so it can't give the right command."


def _pool(kind):
    """{"pkg": {system: [{"name": said, "pkg": package}]}}"""
    out = {o: [] for o in SYSTEMS}
    for said, cells in PACKAGES:
        for o, v in cells.items():
            if v == "-":
                continue
            k = "aur" if v.startswith("aur:") else "cask" if v.startswith("cask:") else "pkg"
            if k == kind:
                for s in said:
                    out[o].append({"name": s, "pkg": v.split(":", 1)[-1]})
    return out


def _headers(p):
    return {o: [e for e in v if "headers" not in e["name"] and "dev files" not in e["name"] and "support" not in e["name"]]
            for o, v in p.items()}


PKG = _pool("pkg")
PKG["linux"] = [{"name": e["name"], "pkg": e["pkg"]} for e in PKG["debian"] if "headers" not in e["name"] and "dev files" not in e["name"]]
APP = _headers(PKG)            # installed things you would remove, update or ask about
APP["linux"] = APP["debian"]
CASK, AUR = _pool("cask")["macos"], _pool("aur")["arch"]
P = {"pkg": PKG}
A = {"pkg": APP}
VER = {"ver": ["1.2.3", "2.0.1", "3.4", "8.5.0", "1.24.0", "15.2"]}

# ---------------------------------------------------------------------------------------------- packages
X("install", "install",
  ["install {{name}}", "get {{name}} on this machine", "i need {{name}}", "set up {{name}}", "add the {{name}} package",
   "{{name}} is not installed, install it", "put {{name}} on this computer"],
  {"debian": "sudo apt install {{pkg}}", "arch": "sudo pacman -S {{pkg}}", "fedora": "sudo dnf install {{pkg}}",
   "opensuse": "sudo zypper install {{pkg}}", "alpine": "doas apk add {{pkg}}", "macos": "brew install {{pkg}}"},
  {"debian": "Installs {{pkg}} with apt.", "arch": "Installs {{pkg}} with pacman.", "fedora": "Installs {{pkg}} with dnf.",
   "opensuse": "Installs {{pkg}} with zypper.", "alpine": "Installs {{pkg}} with apk.", "macos": "Installs {{pkg}} with Homebrew.",
   "linux": NOPM},
  ok={"debian": ["sudo apt-get install {{pkg}}", "sudo apt install -y {{pkg}}", "sudo apt update && sudo apt install {{pkg}}"],
      "arch": ["sudo pacman -S --needed {{pkg}}", "sudo pacman -Syu {{pkg}}"], "fedora": ["sudo dnf install -y {{pkg}}"],
      "opensuse": ["sudo zypper in {{pkg}}"], "alpine": ["sudo apk add {{pkg}}", "apk add {{pkg}}"]},
  pools=P, common=True, unknown=NOPM, weight=9)
X("install_yes", "install",
  ["install {{name}} without asking me", "install {{name}} and say yes to everything", "install {{name}} non-interactively",
   "install {{name}} with no prompts", "unattended install of {{name}}", "install {{name}} in a script, no questions"],
  {"debian": "sudo apt install -y {{pkg}}", "arch": "sudo pacman -S --noconfirm {{pkg}}", "fedora": "sudo dnf install -y {{pkg}}",
   "opensuse": "sudo zypper install -y {{pkg}}", "alpine": "doas apk add {{pkg}}"},
  {"gnu": "Installs {{pkg}} without asking for confirmation.", "alpine": "Installs {{pkg}}; apk doesn't ask for confirmation."},
  ok={"debian": ["sudo apt-get install -y {{pkg}}"], "opensuse": ["sudo zypper --non-interactive install {{pkg}}"], "alpine": ["apk add {{pkg}}"]},
  pools=P, weight=1.5)
X("install_two", "install",
  ["install {{pkg}} and {{pkg2}}", "install both {{pkg}} and {{pkg2}}", "get me {{pkg}} and {{pkg2}}", "i need {{pkg}} plus {{pkg2}}"],
  {"debian": "sudo apt install {{pkg}} {{pkg2}}", "arch": "sudo pacman -S {{pkg}} {{pkg2}}", "fedora": "sudo dnf install {{pkg}} {{pkg2}}",
   "opensuse": "sudo zypper install {{pkg}} {{pkg2}}", "alpine": "doas apk add {{pkg}} {{pkg2}}", "macos": "brew install {{pkg}} {{pkg2}}"},
  "Installs {{pkg}} and {{pkg2}}.",
  ok={"debian": ["sudo apt install -y {{pkg}} {{pkg2}}"], "alpine": ["apk add {{pkg}} {{pkg2}}"]},
  pools={"pkg": ["htop", "git", "curl", "jq", "tmux", "vim", "nginx", "tree", "rsync"],
         "pkg2": ["wget", "fzf", "ncdu", "zsh", "nmap", "unzip", "make", "cmake", "strace"]}, weight=2)
X("remove", "remove",
  ["uninstall {{name}}", "remove {{name}}", "delete the {{name}} package", "get rid of {{name}}", "i don't need {{name}} anymore",
   "take {{name}} off this system"],
  {"debian": "sudo apt remove {{pkg}}", "arch": "sudo pacman -Rs {{pkg}}", "fedora": "sudo dnf remove {{pkg}}",
   "opensuse": "sudo zypper remove {{pkg}}", "alpine": "doas apk del {{pkg}}", "macos": "brew uninstall {{pkg}}"},
  {"arch": "Removes {{pkg}} and the dependencies nothing else needs.", "all5": "Removes {{pkg}} from the system.", "macos": "Uninstalls {{pkg}} with Homebrew.",
   "linux": NOPM},
  ok={"debian": ["sudo apt-get remove {{pkg}}", "sudo apt purge {{pkg}}"], "arch": ["sudo pacman -R {{pkg}}", "sudo pacman -Rns {{pkg}}"],
      "opensuse": ["sudo zypper rm {{pkg}}", "sudo zypper remove --clean-deps {{pkg}}"], "alpine": ["sudo apk del {{pkg}}", "apk del {{pkg}}"],
      "macos": ["brew remove {{pkg}}"]},
  pools=A, common=True, safety="confirm", unknown=NOPM, weight=5)
X("purge", "remove",
  ["uninstall {{name}} and its config files", "completely remove {{name}} including settings", "purge {{name}}",
   "remove {{name}} with its configuration"],
  {"debian": "sudo apt purge {{pkg}}", "arch": "sudo pacman -Rns {{pkg}}", "alpine": "doas apk del --purge {{pkg}}"},
  "Removes {{pkg}} together with its system configuration files.", ok={"debian": ["sudo apt remove --purge {{pkg}}"]},
  pools=A, safety="confirm", weight=1.5)
X("remove_deps", "remove",
  ["uninstall {{name}} and the dependencies it pulled in", "remove {{name}} with its unused dependencies",
   "remove {{name}} and everything only it needed"],
  {"debian": "sudo apt autoremove {{pkg}}", "arch": "sudo pacman -Rs {{pkg}}", "fedora": "sudo dnf remove {{pkg}}",
   "opensuse": "sudo zypper remove --clean-deps {{pkg}}"},
  "Removes {{pkg}} and the dependencies nothing else needs.", ok={"debian": ["sudo apt remove --autoremove {{pkg}}"], "arch": ["sudo pacman -Rns {{pkg}}"],
  "opensuse": ["sudo zypper rm -u {{pkg}}"]}, pools=A, safety="confirm", weight=1.5)
X("upgrade_all", "update",
  ["update my system", "install all updates", "update everything", "upgrade all packages", "bring the system up to date",
   "update and upgrade", "apply software updates", "full system upgrade"],
  {"debian": "sudo apt update && sudo apt upgrade", "arch": "sudo pacman -Syu", "fedora": "sudo dnf upgrade", "opensuse": "sudo zypper dup",
   "alpine": "doas apk update && doas apk upgrade", "macos": "softwareupdate -ia"},
  {"debian": "Refreshes the package lists and upgrades every installed package.", "arch": "Refreshes the package databases and upgrades everything.",
   "fedora": "Upgrades every installed package.", "opensuse": "Upgrades the whole system to the newest state of its repositories.",
   "alpine": "Refreshes the package index and upgrades every package.", "macos": "Downloads and installs all available macOS updates.", "linux": NOPM0},
  ok={"debian": ["sudo apt update && sudo apt upgrade -y", "sudo apt update && sudo apt full-upgrade"], "arch": ["yay", "yay -Syu"],
      "fedora": ["sudo dnf upgrade --refresh", "sudo dnf update"], "opensuse": ["sudo zypper refresh && sudo zypper dup", "sudo zypper dist-upgrade", "sudo zypper update"],
      "alpine": ["doas apk upgrade -U", "doas apk -U upgrade", "apk update && apk upgrade"], "macos": ["sudo softwareupdate -ia"]},
  note={"opensuse": [("sudo zypper update", "on Leap")]}, common=True, safety="confirm", unknown=NOPM0, weight=5)
X("list_updates", "list_updates",
  ["what updates are available", "check for updates", "list pending updates", "are there any updates", "which packages can be upgraded",
   "show outdated packages"],
  {"debian": "apt list --upgradable", "arch": "checkupdates", "fedora": "dnf check-upgrade", "opensuse": "zypper list-updates",
   "alpine": "apk list --upgradable", "macos": "softwareupdate -l"},
  {"all5": "Lists installed packages that have a newer version.", "arch": "Lists packages with updates; checkupdates is in pacman-contrib.",
   "macos": "Lists macOS updates that are available.", "linux": NOPM0},
  ok={"arch": ["pacman -Qu"], "fedora": ["dnf check-update", "dnf list --upgrades"], "opensuse": ["zypper lu"], "alpine": ["apk version -l '<'", "apk list -u"]},
  common=True, unknown=NOPM0, weight=3)
X("refresh", "refresh",
  ["refresh package lists", "update the package index", "sync the package databases", "refresh the repositories", "get the latest package lists"],
  {"debian": "sudo apt update", "arch": "sudo pacman -Sy", "fedora": "sudo dnf makecache", "opensuse": "sudo zypper refresh",
   "alpine": "doas apk update", "macos": "brew update"},
  {"all": "Refreshes the lists of available packages.", "arch": "Refreshes the package databases; do a full upgrade before installing anything.", "linux": NOPM0},
  ok={"debian": ["sudo apt-get update"], "arch": ["sudo pacman -Syy"], "opensuse": ["sudo zypper ref"], "fedora": ["sudo dnf makecache --refresh"], "alpine": ["apk update"]},
  common=True, unknown=NOPM0, weight=2)
X("upgrade_one", "upgrade_one",
  ["update only {{name}}", "upgrade {{name}}", "get the newest version of {{name}}", "update the {{name}} package"],
  {"debian": "sudo apt install --only-upgrade {{pkg}}", "arch": "sudo pacman -Syu {{pkg}}", "fedora": "sudo dnf upgrade {{pkg}}",
   "opensuse": "sudo zypper update {{pkg}}", "alpine": "doas apk upgrade {{pkg}}", "macos": "brew upgrade {{pkg}}"},
  {"all": "Upgrades {{pkg}} to the newest version.", "arch": "Upgrades {{pkg}} with the whole system, since Arch doesn't support partial upgrades."},
  ok={"alpine": ["doas apk add -u {{pkg}}", "doas apk add --upgrade {{pkg}}"], "opensuse": ["sudo zypper up {{pkg}}"], "fedora": ["sudo dnf update {{pkg}}"]},
  pools=A, common=True, safety="confirm", weight=2)
X("search", "search",
  ["search for a package named {{name}}", "is there a package for {{name}}", "look for {{name}} in the repos", "find packages matching {{name}}",
   "search the repositories for {{name}}", "can i install {{name}} from the package manager"],
  {"debian": "apt search {{name}}", "arch": "pacman -Ss {{name}}", "fedora": "dnf search {{name}}", "opensuse": "zypper search {{name}}",
   "alpine": "apk search {{name}}", "macos": "brew search {{name}}"},
  {"all": "Searches the package lists for {{name}}.", "linux": NOPM}, ok={"debian": ["apt-cache search {{name}}"], "opensuse": ["zypper se {{name}}"]},
  pools={"name": ["btop", "neovim", "ripgrep", "mariadb", "ffmpeg", "lua", "nginx", "firefox", "docker", "tmux", "postgresql", "golang", "zsh", "jq",
                  "gimp", "wireguard", "hugo", "vlc", "openvpn", "php"]}, common=True, unknown=NOPM, weight=2.5)
X("info", "info",
  ["show info about package {{name}}", "what is the {{name}} package", "details of the {{name}} package", "describe package {{name}}",
   "which version of {{name}} would i get"],
  {"debian": "apt show {{pkg}}", "arch": "pacman -Si {{pkg}}", "fedora": "dnf info {{pkg}}", "opensuse": "zypper info {{pkg}}",
   "alpine": "apk info {{pkg}}", "macos": "brew info {{pkg}}"},
  "Shows the version, size and description of {{pkg}}.", ok={"arch": ["pacman -Qi {{pkg}}"], "debian": ["apt-cache show {{pkg}}"]}, pools=A, common=True, weight=2)
X("is_installed", "is_installed",
  ["is {{name}} installed", "check if the {{name}} package is installed", "do i have {{name}} installed", "which version of the {{name}} package do i have"],
  {"debian": "dpkg -s {{pkg}}", "arch": "pacman -Q {{pkg}}", "rpm": "rpm -q {{pkg}}", "alpine": "apk list --installed {{pkg}}", "macos": "brew list --versions {{pkg}}"},
  "Shows whether {{pkg}} is installed, and its version.",
  ok={"debian": ["dpkg -l {{pkg}}", "apt list --installed {{pkg}}"], "alpine": ["apk info -e {{pkg}}", "apk list -I {{pkg}}"],
      "fedora": ["dnf list --installed {{pkg}}"], "opensuse": ["zypper search -i {{pkg}}"], "arch": ["pacman -Qi {{pkg}}"], "macos": ["brew list {{pkg}}"]},
  pools=A, common=True, weight=2)
X("list_installed", "list_installed",
  ["list installed packages", "what packages are installed", "show everything i have installed", "list all installed software"],
  {"debian": "apt list --installed", "arch": "pacman -Q", "fedora": "dnf list --installed", "opensuse": "zypper search --installed-only",
   "alpine": "apk list --installed", "macos": "brew list"},
  {"all": "Lists every installed package.", "macos": "Lists everything installed with Homebrew.", "linux": NOPM0},
  ok={"debian": ["dpkg -l", "dpkg --get-selections"], "rpm": ["rpm -qa"], "alpine": ["apk info", "apk list -I"], "opensuse": ["zypper search -i", "zypper se -i"]},
  common=True, unknown=NOPM0, weight=2)
X("list_manual", "list_manual",
  ["list packages i installed myself", "which packages did i install on purpose", "show manually installed packages", "explicitly installed packages"],
  {"debian": "apt-mark showmanual", "arch": "pacman -Qe", "fedora": "dnf repoquery --userinstalled", "opensuse": "zypper packages --userinstalled",
   "alpine": "cat /etc/apk/world", "macos": "brew leaves --installed-on-request"},
  "Lists the packages you asked for, without their dependencies.", ok={"arch": ["pacman -Qet"], "macos": ["brew leaves"]}, weight=1.5)
X("count_installed", "count_installed",
  ["how many packages are installed", "count installed packages", "number of packages on this system"],
  {"debian": "dpkg -l | grep -c '^ii'", "arch": "pacman -Q | wc -l", "rpm": "rpm -qa | wc -l", "alpine": "apk info | wc -l", "macos": "brew list | wc -l"},
  "Counts the installed packages.", weight=1)
X("files_of", "files_of",
  ["which files did {{name}} install", "list the files in the {{name}} package", "where did {{name}} put its files", "files that belong to {{name}}"],
  {"debian": "dpkg -L {{pkg}}", "arch": "pacman -Ql {{pkg}}", "rpm": "rpm -ql {{pkg}}", "alpine": "apk info -L {{pkg}}", "macos": "brew list --verbose {{pkg}}"},
  "Lists the files that {{pkg}} installed.", ok={"macos": ["brew list {{pkg}}"], "alpine": ["apk info --contents {{pkg}}"]}, pools=A, weight=1.5)
X("owner", "owner",
  ["which package owns {{path}}", "what package does {{path}} come from", "which package installed {{path}}", "who put {{path}} there"],
  {"debian": "dpkg -S {{path}}", "arch": "pacman -Qo {{path}}", "rpm": "rpm -qf {{path}}", "alpine": "apk info --who-owns {{path}}"},
  "Shows which package installed {{path}}.", ok={"alpine": ["apk info -W {{path}}"]},
  pools={"path": ["/usr/bin/curl", "/usr/bin/python3", "/etc/ssh/sshd_config", "/usr/bin/git", "/etc/nginx/nginx.conf", "/usr/bin/tar", "/usr/bin/find",
                  "/usr/bin/openssl", "/etc/profile", "/usr/bin/ssh"]}, common=True, weight=1.5)
X("provides", "provides",
  ["{{tool}}: command not found, which package has it", "which package provides the {{tool}} command", "what do i install to get {{tool}}",
   "bash: {{tool}}: command not found"],
  {"debian": "apt-file search bin/{{tool}}", "arch": "pacman -F {{tool}}", "fedora": "dnf provides '*/bin/{{tool}}'",
   "opensuse": "zypper search --provides --match-exact /usr/bin/{{tool}}", "alpine": "apk search cmd:{{tool}}"},
  {"all5": "Finds the package that contains the {{tool}} command.", "arch": "Finds the package with {{tool}}; run sudo pacman -Fy once first.",
   "debian": "Finds the package with {{tool}}; needs apt-file and sudo apt-file update once."},
  ok={"opensuse": ["cnf {{tool}}"], "arch": ["pkgfile {{tool}}"], "debian": ["command-not-found {{tool}}"], "fedora": ["dnf provides {{tool}}"]},
  pools={"tool": ["ifconfig", "dig", "netstat", "nslookup", "killall", "lsof", "make", "gcc", "convert", "pip", "xclip", "traceroute", "telnet", "nc", "7z", "wget"]},
  common=True, weight=2)
X("install_file", "install_file",
  ["install the downloaded package {{pfile}}", "install {{pfile}}", "install the local file {{pfile}}", "i downloaded {{pfile}}, install it"],
  {"debian": "sudo apt install ./{{pfile}}", "arch": "sudo pacman -U {{pfile}}", "fedora": "sudo dnf install ./{{pfile}}",
   "opensuse": "sudo zypper install ./{{pfile}}", "alpine": "doas apk add --allow-untrusted ./{{pfile}}", "macos": "sudo installer -pkg {{pfile}} -target /"},
  "Installs the package file {{pfile}}.", ok={"debian": ["sudo dpkg -i {{pfile}}"], "rpm": ["sudo rpm -i {{pfile}}"], "arch": ["sudo pacman -U ./{{pfile}}"]},
  pools={"pfile": {"debian": ["app.deb", "slack.deb", "discord.deb", "google-chrome-stable_current_amd64.deb", "code.deb", "zoom_amd64.deb"],
                   "arch": ["yay-bin.pkg.tar.zst", "app-1.0-1-x86_64.pkg.tar.zst", "neovim-0.11.pkg.tar.zst", "linux-6.12.pkg.tar.zst"],
                   "fedora": ["app.rpm", "slack.rpm", "google-chrome-stable_current_x86_64.rpm", "zoom_x86_64.rpm", "code.rpm"],
                   "opensuse": ["app.rpm", "slack.rpm", "google-chrome-stable_current_x86_64.rpm", "zoom_openSUSE_x86_64.rpm", "code.rpm"],
                   "alpine": ["app.apk", "tool-1.0-r0.apk", "myservice.apk"], "macos": ["app.pkg", "python-3.13.pkg", "zoom.pkg", "tailscale.pkg"]}},
  common=True, safety="confirm", weight=2)
X("autoremove", "autoremove",
  ["remove packages that are no longer needed", "clean up unused packages", "remove orphaned packages", "delete unused dependencies", "remove leftover dependencies"],
  {"debian": "sudo apt autoremove", "arch": "sudo pacman -Rns $(pacman -Qtdq)", "fedora": "sudo dnf autoremove", "macos": "brew autoremove"},
  "Removes packages that were installed as dependencies and are no longer needed.", ok={"debian": ["sudo apt autoremove --purge"], "arch": ["pacman -Qtdq | sudo pacman -Rns -"]},
  common=True, safety="confirm", weight=2)
X("list_orphans", "autoremove",
  ["list orphaned packages", "which packages are no longer needed", "show unused dependencies without removing them", "find packages nothing depends on"],
  {"debian": "apt autoremove --dry-run", "arch": "pacman -Qtd", "fedora": "dnf repoquery --unneeded", "opensuse": "zypper packages --unneeded", "macos": "brew autoremove --dry-run"},
  "Lists dependencies that nothing needs any more, without removing them.", ok={"arch": ["pacman -Qdt", "pacman -Qtdq"], "debian": ["apt-get autoremove --dry-run"]}, weight=1.5)
X("clean_cache", "clean_cache",
  ["clear the package cache", "delete downloaded package files", "free space used by the package manager", "clean up the package manager cache"],
  {"debian": "sudo apt clean", "arch": "sudo pacman -Sc", "fedora": "sudo dnf clean all", "opensuse": "sudo zypper clean", "alpine": "doas apk cache clean", "macos": "brew cleanup"},
  {"all": "Deletes cached package files.", "arch": "Deletes cached packages that are no longer installed.", "alpine": "Deletes old packages from the apk cache.", "macos": "Deletes old versions and cached downloads."},
  ok={"arch": ["sudo paccache -r"], "debian": ["sudo apt-get clean", "sudo apt autoclean"], "opensuse": ["sudo zypper clean --all"], "macos": ["brew cleanup -s"]},
  common=True, safety="confirm", weight=1.5)
X("cache_size", "clean_cache",
  ["how big is the package cache", "how much space do cached packages use", "size of the package manager's cache"],
  {"debian": "du -sh /var/cache/apt/archives", "arch": "du -sh /var/cache/pacman/pkg", "fedora": "du -sh /var/cache/libdnf5", "opensuse": "du -sh /var/cache/zypp",
   "alpine": "du -sh /var/cache/apk", "macos": "du -sh \"$(brew --cache)\""}, "Shows how much space the package cache uses.", weight=0.8)
X("hold", "hold",
  ["don't update {{name}}", "stop {{name}} from being upgraded", "hold {{name}} at its current version", "lock the {{name}} package", "pin {{name}}"],
  {"debian": "sudo apt-mark hold {{pkg}}", "fedora": "sudo dnf versionlock add {{pkg}}", "opensuse": "sudo zypper addlock {{pkg}}", "macos": "brew pin {{pkg}}"},
  "Keeps {{pkg}} at its current version during upgrades.", pools=A, safety="confirm", weight=1.2)
X("unhold", "hold",
  ["let {{name}} be updated again", "unlock the {{name}} package", "unhold {{name}}", "unpin {{name}}", "allow upgrades of {{name}} again"],
  {"debian": "sudo apt-mark unhold {{pkg}}", "fedora": "sudo dnf versionlock delete {{pkg}}", "opensuse": "sudo zypper removelock {{pkg}}", "macos": "brew unpin {{pkg}}"},
  "Lets {{pkg}} be upgraded again.", pools=A, safety="confirm", weight=1)
X("list_held", "hold",
  ["which packages are held back", "list locked packages", "show pinned packages"],
  {"debian": "apt-mark showhold", "fedora": "dnf versionlock list", "opensuse": "zypper locks", "macos": "brew list --pinned"},
  "Lists the packages that are kept from upgrading.", weight=0.8)
X("upgrade_except", "upgrade_except",
  ["update everything except {{name}}", "upgrade all packages but not {{name}}", "system update, skip {{name}}"],
  {"arch": "sudo pacman -Syu --ignore {{pkg}}", "fedora": "sudo dnf upgrade --exclude={{pkg}}"},
  "Upgrades everything except {{pkg}}.", pools=A, safety="confirm", weight=1)
X("install_version", "install_version",
  ["install version {{ver}} of {{pkg}}", "install {{pkg}} {{ver}}", "i need {{pkg}} version {{ver}}"],
  {"debian": "sudo apt install {{pkg}}={{ver}}", "fedora": "sudo dnf install {{pkg}}-{{ver}}", "opensuse": "sudo zypper install {{pkg}}={{ver}}", "alpine": "doas apk add {{pkg}}={{ver}}"},
  "Installs version {{ver}} of {{pkg}}, if a repository has it.", pools={"pkg": ["nginx", "curl", "git", "vim", "tmux", "cmake", "jq", "haproxy"], **VER}, safety="confirm", weight=1)
X("pm_history", "pm_history",
  ["show package install history", "what was installed or upgraded recently", "log of package changes", "which packages changed lately"],
  {"debian": "tail -n 50 /var/log/apt/history.log", "arch": "tail -n 50 /var/log/pacman.log", "fedora": "dnf history list", "opensuse": "tail -n 50 /var/log/zypp/history"},
  "Shows the latest package installs, upgrades and removals.", ok={"debian": ["less /var/log/apt/history.log"], "arch": ["less /var/log/pacman.log"], "fedora": ["dnf history"]}, weight=1.2)
X("dnf_undo", "pm_history",
  ["undo the last dnf transaction", "revert the last package change", "roll back what dnf just did"],
  {"fedora": "sudo dnf history undo last"}, "Reverts the last dnf transaction.", safety="confirm", weight=1)
X("repos_list", "repos",
  ["which repositories are enabled", "list package repos", "show my software sources", "where do my packages come from"],
  {"debian": "apt policy", "arch": "pacman-conf --repo-list", "fedora": "dnf repo list", "opensuse": "zypper repos", "alpine": "cat /etc/apk/repositories", "macos": "brew tap"},
  "Lists the package repositories this system uses.", ok={"fedora": ["dnf repolist"], "opensuse": ["zypper lr"], "debian": ["apt-cache policy"], "arch": ["cat /etc/pacman.conf"]}, weight=1.5)
X("depends", "depends",
  ["what does {{name}} depend on", "dependencies of {{name}}", "what else does {{name}} need", "show the packages {{name}} requires"],
  {"debian": "apt depends {{pkg}}", "arch": "pactree {{pkg}}", "fedora": "dnf repoquery --requires {{pkg}}", "opensuse": "zypper info --requires {{pkg}}",
   "alpine": "apk info -R {{pkg}}", "macos": "brew deps {{pkg}}"},
  {"all": "Lists what {{pkg}} depends on.", "arch": "Shows the dependency tree of {{pkg}}; pactree is in pacman-contrib."},
  ok={"debian": ["apt-cache depends {{pkg}}"], "arch": ["pacman -Si {{pkg}}"], "rpm": ["rpm -q --requires {{pkg}}"], "alpine": ["apk info --depends {{pkg}}"]}, pools=A, weight=1.5)
X("rdepends", "depends",
  ["what needs {{name}}", "which installed packages depend on {{name}}", "why is {{name}} installed", "reverse dependencies of {{name}}"],
  {"debian": "apt rdepends --installed {{pkg}}", "arch": "pactree -r {{pkg}}", "fedora": "dnf repoquery --installed --whatrequires {{pkg}}",
   "opensuse": "rpm -q --whatrequires {{pkg}}", "alpine": "apk info -r {{pkg}}", "macos": "brew uses --installed {{pkg}}"},
  "Lists the installed packages that need {{pkg}}.", ok={"alpine": ["apk info --rdepends {{pkg}}"], "fedora": ["rpm -q --whatrequires {{pkg}}"], "arch": ["pacman -Qi {{pkg}}"]}, pools=A, weight=1.5)
X("reinstall", "reinstall",
  ["reinstall {{name}}", "{{name}} is broken, install it again", "repair the {{name}} package"],
  {"debian": "sudo apt reinstall {{pkg}}", "arch": "sudo pacman -S {{pkg}}", "fedora": "sudo dnf reinstall {{pkg}}", "opensuse": "sudo zypper install --force {{pkg}}",
   "alpine": "doas apk fix {{pkg}}", "macos": "brew reinstall {{pkg}}"},
  "Installs {{pkg}} again over the current copy.", ok={"debian": ["sudo apt install --reinstall {{pkg}}"], "alpine": ["doas apk fix --reinstall {{pkg}}"]}, pools=A, safety="confirm", weight=1.5)
X("download_only", "download_only",
  ["download the {{name}} package without installing it", "just fetch the {{name}} package file", "download {{name}} but don't install"],
  {"debian": "apt download {{pkg}}", "arch": "sudo pacman -Sw {{pkg}}", "fedora": "dnf download {{pkg}}", "opensuse": "sudo zypper download {{pkg}}", "alpine": "apk fetch {{pkg}}", "macos": "brew fetch {{pkg}}"},
  "Downloads the {{pkg}} package without installing it.", pools=A, weight=1)
X("biggest_pkgs", "biggest_pkgs",
  ["which installed packages take the most space", "largest installed packages", "what packages are using my disk"],
  {"debian": "dpkg-query -Wf '${Installed-Size}\\t${Package}\\n' | sort -rn | head -n 20", "rpm": "rpm -qa --queryformat '%{SIZE} %{NAME}\\n' | sort -rn | head -n 20",
   "arch": "LC_ALL=C pacman -Qi | awk '/^Name/{n=$3} /^Installed Size/{print $4$5, n}' | sort -rh | head -n 20"},
  "Lists the 20 largest installed packages.", weight=1)
X("verify_pkgs", "verify_pkgs",
  ["check installed packages for changed or missing files", "verify that package files are intact", "did anything modify my installed packages"],
  {"debian": "dpkg --verify", "arch": "pacman -Qkk", "rpm": "rpm -Va", "alpine": "apk audit --system"},
  "Compares installed files with what their packages shipped.", ok={"debian": ["debsums -s"]}, weight=0.8)
X("fix_pm", "fix_pm",
  ["fix broken packages", "repair broken dependencies", "my package manager is broken, fix it"],
  {"debian": "sudo apt --fix-broken install", "fedora": "sudo dnf distro-sync", "opensuse": "sudo zypper verify", "alpine": "doas apk fix", "macos": "brew doctor"},
  {"debian": "Repairs packages with missing dependencies.", "fedora": "Brings every package back in line with the repositories.", "opensuse": "Checks dependencies and offers to repair them.",
   "alpine": "Repairs or reinstalls broken packages.", "macos": "Checks Homebrew for problems."}, ok={"debian": ["sudo apt install -f", "sudo dpkg --configure -a"]}, common=True, weight=1.2)
X("pm_locked", "fix_pm",
  ["pacman says unable to lock database", "remove the pacman lock file", "failed to init transaction, unable to lock database"],
  {"arch": "sudo rm /var/lib/pacman/db.lck"}, "Removes pacman's lock file; make sure no other pacman is running first.", safety="confirm", weight=1)
X("dpkg_locked", "fix_pm",
  ["could not get lock /var/lib/dpkg/lock", "what is holding the apt lock", "apt says another process is using it"],
  {"debian": "sudo lsof /var/lib/dpkg/lock-frontend"}, "Shows which process holds the apt lock.", ok={"debian": ["sudo fuser -v /var/lib/dpkg/lock-frontend"]}, weight=0.8)
X("dpkg_configure", "fix_pm",
  ["dpkg was interrupted", "finish configuring half installed packages", "dpkg was interrupted, you must manually run configure"],
  {"debian": "sudo dpkg --configure -a"}, "Finishes setting up packages that were interrupted.", safety="confirm", weight=0.8)
X("arch_keyring", "fix_pm",
  ["pacman signature is unknown trust", "invalid or corrupted package (pgp signature)", "update the arch keyring first"],
  {"arch": "sudo pacman -Sy archlinux-keyring && sudo pacman -Su"}, "Updates the signing keys, then upgrades the rest.", safety="confirm", weight=1)
X("build_tools", "build_tools",
  ["install build tools", "install a compiler and make", "i need gcc and make to compile things", "install development tools", "set up a c compiler"],
  {"debian": "sudo apt install build-essential", "arch": "sudo pacman -S --needed base-devel", "fedora": "sudo dnf group install development-tools",
   "opensuse": "sudo zypper install -t pattern devel_basis", "alpine": "doas apk add build-base", "macos": "xcode-select --install"},
  {"all5": "Installs a compiler, make and the other basic build tools.", "macos": "Installs Apple's command line developer tools."},
  ok={"fedora": ["sudo dnf install gcc make", "sudo dnf group install c-development"], "arch": ["sudo pacman -S base-devel"]}, common=True, weight=2.5)
X("kernel_headers", "kernel_headers",
  ["install kernel headers", "install headers for the running kernel", "i need linux headers to build a module"],
  {"debian": "sudo apt install linux-headers-$(uname -r)", "arch": "sudo pacman -S linux-headers", "fedora": "sudo dnf install kernel-devel-$(uname -r)", "opensuse": "sudo zypper install kernel-default-devel"},
  "Installs the headers needed to build kernel modules.", ok={"fedora": ["sudo dnf install kernel-devel kernel-headers", "sudo dnf install kernel-devel"]}, weight=1.2)
X("installed_kernels", "installed_kernels",
  ["which kernels are installed", "list installed kernels", "show all kernel versions on this system"],
  {"debian": "dpkg -l 'linux-image*' | grep '^ii'", "arch": "pacman -Q | grep '^linux'", "fedora": "rpm -q kernel-core", "opensuse": "rpm -q kernel-default", "alpine": "apk info | grep '^linux-'"},
  "Lists the installed kernel packages.", ok={"fedora": ["rpm -q kernel", "dnf list --installed kernel-core"], "gnu": ["ls /boot"]}, weight=1.2)
X("old_kernels", "installed_kernels",
  ["remove old kernels", "delete old kernel versions", "clean up /boot, too many kernels"],
  {"debian": "sudo apt autoremove --purge", "fedora": "sudo dnf remove --oldinstallonly", "opensuse": "sudo zypper purge-kernels"},
  "Removes old kernels that are no longer needed.", ok={"debian": ["sudo apt autoremove"]}, safety="confirm", weight=1.2)
X("release_upgrade", "release_upgrade",
  ["upgrade to the next release of the distro", "upgrade ubuntu to a new version", "move to the next ubuntu release"],
  {"debian": "sudo do-release-upgrade"}, "Upgrades Ubuntu to the next release.", safety="confirm", weight=1)
X("release_upgrade_f", "release_upgrade",
  ["upgrade fedora to version {{rel}}", "upgrade to fedora {{rel}}", "download the fedora {{rel}} upgrade"],
  {"fedora": "sudo dnf system-upgrade download --releasever={{rel}}"}, "Downloads the upgrade to Fedora {{rel}}; then run sudo dnf system-upgrade reboot.",
  pools={"rel": ["42", "43", "44", "45", "46"]}, safety="confirm", weight=1)
X("release_upgrade_go", "release_upgrade",
  ["start the downloaded fedora upgrade", "reboot into the fedora upgrade", "finish the fedora release upgrade"],
  {"fedora": "sudo dnf system-upgrade reboot"}, "Restarts and installs the downloaded Fedora upgrade.", ok={"fedora": ["sudo dnf offline reboot"]}, safety="confirm", weight=0.8)
X("security_updates", "security_updates",
  ["install only security updates", "apply security patches only", "just the security fixes please"],
  {"fedora": "sudo dnf upgrade --security", "opensuse": "sudo zypper patch --category security", "debian": "sudo unattended-upgrade"},
  "Installs only updates that fix security problems.", ok={"debian": ["sudo unattended-upgrades"], "opensuse": ["sudo zypper patch -g security"]}, safety="confirm", weight=1.2)
X("reboot_needed", "reboot_needed",
  ["do i need to reboot after updates", "is a restart required", "check if a reboot is needed"],
  {"debian": "cat /var/run/reboot-required", "fedora": "dnf needs-restarting", "opensuse": "zypper needs-rebooting"},
  {"debian": "Prints a message if a restart is needed; no such file means no restart.", "fedora": "Says whether updates need a restart.", "opensuse": "Says whether a restart is needed."},
  ok={"fedora": ["dnf needs-restarting -r"], "debian": ["ls /var/run/reboot-required"]}, weight=1)
X("changelog", "changelog",
  ["what changed in the latest {{name}} package", "show the changelog of {{name}}", "package changelog for {{name}}"],
  {"debian": "apt changelog {{pkg}}", "rpm": "rpm -q --changelog {{pkg}} | head -n 40", "arch": "pacman -Qc {{pkg}}"}, "Shows the package changes of {{pkg}}.", pools=A, weight=0.7)

# Arch: AUR
X("aur_install", "aur", ["install {{name}}", "install {{name}} from the aur", "get {{name}}", "i want {{name}}", "set up {{name}}", "install {{pkg}} with yay"],
  {"arch": "yay -S {{pkg}}"}, "Installs {{pkg}} from the AUR with yay.", ok={"arch": ["paru -S {{pkg}}"]}, pools={"pkg": {"arch": AUR}}, safety="confirm", common=True, weight=2)
X("aur_search", "aur", ["search the aur for {{q}}", "is {{q}} in the aur", "find {{q}} in the aur"],
  {"arch": "yay -Ss {{q}}"}, "Searches the repositories and the AUR for {{q}}.", ok={"arch": ["paru -Ss {{q}}"]}, pools={"q": ["spotify", "teams", "postman", "figma", "cursor", "notion", "webstorm"]}, weight=1)
X("aur_update", "aur", ["update aur packages too", "update everything including the aur", "upgrade my aur packages"],
  {"arch": "yay -Syu"}, "Upgrades the repository packages and the AUR packages.", ok={"arch": ["yay", "paru", "paru -Syu"]}, safety="confirm", weight=1.2)
X("aur_list", "aur", ["list packages installed from the aur", "which aur packages do i have", "show foreign packages"],
  {"arch": "pacman -Qm"}, "Lists installed packages that are not in the repositories, such as AUR ones.", weight=1)
X("aur_helper", "aur", ["install yay", "how do i get an aur helper", "set up yay on arch"],
  {"arch": "git clone https://aur.archlinux.org/yay.git && cd yay && makepkg -si"}, "Downloads yay, builds it and installs it.", safety="confirm", weight=1)
X("makepkg", "aur", ["build and install the PKGBUILD in this folder", "build this aur package", "install from this PKGBUILD"],
  {"arch": "makepkg -si"}, "Builds the package in this folder and installs it with its dependencies.", safety="confirm", weight=1)
X("mirrors", "mirrors", ["pick the fastest pacman mirrors", "update the mirrorlist", "pacman downloads are slow, get better mirrors"],
  {"arch": "sudo reflector --latest 20 --sort rate --save /etc/pacman.d/mirrorlist"}, "Writes the 20 most recent mirrors, fastest first, to the mirrorlist.", safety="confirm", weight=1)
X("mirrors_country", "mirrors", ["use pacman mirrors in {{country}}", "set the arch mirrors to {{country}}"],
  {"arch": "sudo reflector --country {{country}} --sort rate --save /etc/pacman.d/mirrorlist"}, "Writes the mirrors in {{country}}, fastest first, to the mirrorlist.",
  pools={"country": ["India", "Germany", "France", "Japan", "Brazil", "Canada", "Poland"]}, safety="confirm", weight=0.8)
X("edit_pacman", "mirrors", ["edit the pacman config", "enable multilib", "open pacman.conf"], {"arch": "sudo nano /etc/pacman.conf"}, "Opens pacman's settings, where repositories such as multilib are switched on.", weight=0.8)
# Fedora
X("copr", "repos_add", ["enable the copr repo {{copr}}", "add copr {{copr}}"], {"fedora": "sudo dnf copr enable {{copr}}"}, "Adds the COPR repository {{copr}}.",
  pools={"copr": ["atim/starship", "varlad/zellij", "pennbauman/ports", "atim/lazygit", "solopasha/hyprland"]}, safety="confirm", weight=0.8)
X("rpmfusion", "repos_add", ["enable rpm fusion", "add the rpmfusion repos", "i need rpmfusion for codecs"],
  {"fedora": "sudo dnf install https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-$(rpm -E %fedora).noarch.rpm https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-$(rpm -E %fedora).noarch.rpm"},
  "Adds the free and nonfree RPM Fusion repositories.", safety="confirm", weight=0.8)
X("repo_disable", "repos_add", ["disable the {{repo}} repo", "turn off the repository {{repo}}"],
  {"fedora": "sudo dnf config-manager setopt {{repo}}.enabled=0", "opensuse": "sudo zypper modifyrepo --disable {{repo}}"}, "Turns the {{repo}} repository off.",
  pools={"repo": ["updates-testing", "packman", "rpmfusion-free", "google-chrome", "repo-debug"]}, safety="confirm", weight=0.8)
X("repo_add_url", "repos_add", ["add the repo {{url}} as {{rname}}", "add repository {{url}} named {{rname}}"],
  {"opensuse": "sudo zypper addrepo {{url}} {{rname}}"}, "Adds the repository {{url}} under the name {{rname}}.",
  pools={"url": ["https://download.opensuse.org/repositories/games/openSUSE_Tumbleweed/", "https://example.com/repo/", "https://download.opensuse.org/repositories/shells/openSUSE_Tumbleweed/"], "rname": ["games", "shells", "myrepo", "extra"]}, safety="confirm", weight=0.8)
X("repo_remove", "repos_add", ["remove the repo {{rname}}", "delete the {{rname}} repository"], {"opensuse": "sudo zypper removerepo {{rname}}", "macos": "brew untap {{tap}}"},
  {"opensuse": "Removes the {{rname}} repository.", "macos": "Removes the {{tap}} tap."}, words={"macos": ["remove the brew tap {{tap}}", "untap {{tap}}"]},
  pools={"rname": ["games", "shells", "myrepo", "packman"], "tap": ["mongodb/brew", "hashicorp/tap", "heroku/brew"]}, safety="confirm", weight=0.8)
X("ppa", "repos_add", ["add the ppa {{ppa}}", "add {{ppa}} to my sources", "enable {{ppa}}"], {"debian": "sudo add-apt-repository {{ppa}}"}, "Adds the {{ppa}} package source.",
  pools={"ppa": ["ppa:deadsnakes/ppa", "ppa:graphics-drivers/ppa", "ppa:git-core/ppa", "ppa:neovim-ppa/unstable", "ppa:obsproject/obs-studio"]}, safety="confirm", weight=1)
X("tap", "repos_add", ["add the brew tap {{tap}}", "tap {{tap}}"], {"macos": "brew tap {{tap}}"}, "Adds the {{tap}} Homebrew repository.", pools={"tap": ["mongodb/brew", "hashicorp/tap", "heroku/brew"]}, weight=0.7)
X("alpine_community", "repos_add", ["enable the community repository", "apk can't find a package from community", "turn on the community repo"],
  {"alpine": "doas setup-apkrepos -c"}, "Turns on Alpine's community repository.", safety="confirm", weight=1)
X("alpine_repos_edit", "repos_add", ["edit the apk repositories", "open the apk repositories file"], {"alpine": "doas vi /etc/apk/repositories"}, "Opens the list of apk repositories.", weight=0.6)
X("patterns", "patterns", ["list package patterns", "which patterns can i install", "show software patterns"], {"opensuse": "zypper patterns", "fedora": "dnf group list"},
  "Lists groups of packages that can be installed together.", words={"fedora": ["list package groups", "which package groups can i install", "show dnf groups"]}, weight=1)
X("pattern_install", "patterns", ["install the {{pat}} pattern", "add the pattern {{pat}}"], {"opensuse": "sudo zypper install -t pattern {{pat}}"}, "Installs the {{pat}} group of packages.",
  pools={"pat": ["kde", "gnome", "xfce", "lamp_server", "kvm_server", "devel_C_C++", "multimedia"]}, safety="confirm", weight=0.8)
X("group_install", "patterns", ["install the {{grp}} group", "add the {{grp}} package group"], {"fedora": "sudo dnf group install {{grp}}"}, "Installs the {{grp}} group of packages.",
  pools={"grp": ["kde-desktop", "virtualization", "multimedia", "c-development", "container-management", "python-science"]}, safety="confirm", weight=0.8)
X("zypper_ps", "zypper_ps", ["which programs still use old files after an update", "what needs restarting after zypper up"], {"opensuse": "sudo zypper ps -s"}, "Lists running programs that still use files an update replaced.", weight=0.7)
# macOS casks and brew
X("cask_install", "cask", ["install {{name}}", "install the {{name}} app", "get {{name}} on my mac", "install {{name}} with brew", "i want {{name}}"], {"macos": "brew install --cask {{pkg}}"},
  "Installs the {{pkg}} app with Homebrew.", ok={"macos": ["brew install {{pkg}}"]}, pools={"pkg": {"macos": CASK}}, common=True, weight=3)
X("cask_remove", "cask", ["uninstall the {{name}} app", "remove {{name}}", "delete {{name}} from my mac"], {"macos": "brew uninstall --cask {{pkg}}"},
  "Removes the {{pkg}} app that Homebrew installed.", ok={"macos": ["brew uninstall {{pkg}}"]}, pools={"pkg": {"macos": CASK}}, safety="confirm", weight=1.5)
X("cask_list", "cask", ["list apps installed with brew", "which casks do i have"], {"macos": "brew list --cask"}, "Lists the apps installed with Homebrew.", weight=0.8)
X("brew_upgrade_all", "brew", ["upgrade everything from homebrew", "update all brew packages", "update brew and upgrade all packages"], {"macos": "brew update && brew upgrade"},
  "Updates Homebrew and upgrades everything it installed.", ok={"macos": ["brew upgrade"]}, safety="confirm", common=True, weight=1.2)
X("brew_outdated", "brew", ["which brew packages are outdated", "what can brew upgrade"], {"macos": "brew outdated"}, "Lists Homebrew packages with a newer version.", common=True, weight=1)

# Flatpak and snap: same tool on every Linux
F = {"app": [{"name": n, "app": i} for n, i in [("spotify", "com.spotify.Client"), ("discord", "com.discordapp.Discord"), ("slack", "com.slack.Slack"), ("vs code", "com.visualstudio.code"),
     ("obs", "com.obsproject.Studio"), ("gimp", "org.gimp.GIMP"), ("vlc", "org.videolan.VLC"), ("steam", "com.valvesoftware.Steam"), ("telegram", "org.telegram.desktop"), ("bottles", "com.usebottles.bottles"),
     ("flatseal", "com.github.tchx84.Flatseal"), ("zoom", "us.zoom.Zoom"), ("signal", "org.signal.Signal"), ("bitwarden", "com.bitwarden.desktop"), ("chrome", "com.google.Chrome")]]}
X("flatpak_install", "flatpak", ["install {{name}} with flatpak", "install the {{name}} flatpak", "get {{name}} from flathub"], {"gnu": "flatpak install flathub {{app}}"}, "Installs {{name}} from Flathub.", pools=F, safety="confirm", common=True, weight=2)
X("flatpak_remove", "flatpak", ["uninstall the {{name}} flatpak", "remove {{name}} from flatpak"], {"gnu": "flatpak uninstall {{app}}"}, "Removes the {{name}} Flatpak app.", ok={"gnu": ["flatpak remove {{app}}"]}, pools=F, safety="confirm", weight=1)
X("flatpak_run", "flatpak", ["run the {{name}} flatpak", "start {{name}} installed from flathub"], {"gnu": "flatpak run {{app}}"}, "Starts the {{name}} Flatpak app.", pools=F, weight=1)
X("flatpak_update", "flatpak", ["update my flatpaks", "upgrade all flatpak apps"], {"gnu": "flatpak update"}, "Updates all Flatpak apps.", safety="confirm", weight=1.2)
X("flatpak_list", "flatpak", ["list installed flatpaks", "which flatpak apps do i have"], {"gnu": "flatpak list --app"}, "Lists the installed Flatpak apps.", ok={"gnu": ["flatpak list"]}, weight=1)
X("flatpak_unused", "flatpak", ["remove unused flatpak runtimes", "clean up flatpak", "free space used by flatpak"], {"gnu": "flatpak uninstall --unused"}, "Removes runtimes that no app uses any more.", safety="confirm", weight=1)
X("flathub", "flatpak", ["add flathub", "enable flathub"], {"gnu": "flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo"}, "Adds Flathub as a source of Flatpak apps.", weight=0.8)
S = {"snap": ["code", "spotify", "slack", "discord", "node", "go", "helm", "kubectl"]}
X("snap_install", "snap", ["install the {{snap}} snap", "snap install {{snap}}", "install {{snap}} with snap"], {"debian": "sudo snap install {{snap}}"}, "Installs the {{snap}} snap.", ok={"debian": ["sudo snap install {{snap}} --classic"]}, pools=S, weight=1)
X("snap_remove", "snap", ["remove the {{snap}} snap", "uninstall {{snap}} from snap"], {"debian": "sudo snap remove {{snap}}"}, "Removes the {{snap}} snap.", pools=S, safety="confirm", weight=0.8)
X("snap_list", "snap", ["list installed snaps", "which snaps do i have"], {"debian": "snap list"}, "Lists the installed snaps.", weight=0.8)
X("snap_refresh", "snap", ["update all snaps", "refresh my snaps"], {"debian": "sudo snap refresh"}, "Updates every installed snap.", safety="confirm", weight=0.8)
PM = X.tasks

# ---------------------------------------------------------------------------------------------- services
X = make_X("svc")
SV = {o: [] for o in SYSTEMS}
for said, cells in SERVICE_ROWS:
    for o, v in cells.items():
        if v != "-":
            SV[o] += [{"name": s, "svc": v} for s in said]
SV["linux"] = [e for e in SV["arch"] if e["svc"] == e["name"].lower()]
V = {"svc": SV}
NOSV = "shelp doesn't know which service manager this system uses, so it can't give the right command for {{name}}."
NOSV0 = "shelp doesn't know which service manager this system uses, so it can't give the right command."
def verb(id, ws, sysd, rc, brew, ex, safety="confirm", ok=None, common=True, weight=2.5, fam=None):
    X(id, fam or id, ws, {"gnu": sysd, "alpine": rc, "macos": brew}, {"all": ex, "linux": NOSV}, ok=ok, pools=V, safety=safety, common=common, unknown=NOSV, weight=weight)
verb("start", ["start {{name}}", "start the {{name}} service", "bring up {{name}}", "launch the {{name}} daemon", "{{name}} is not running, start it"],
     "sudo systemctl start {{svc}}", "doas rc-service {{svc}} start", "brew services start {{svc}}", "Starts the {{svc}} service.")
verb("stop", ["stop {{name}}", "stop the {{name}} service", "shut {{name}} down", "turn off {{name}}"],
     "sudo systemctl stop {{svc}}", "doas rc-service {{svc}} stop", "brew services stop {{svc}}", "Stops the {{svc}} service.")
verb("restart", ["restart {{name}}", "restart the {{name}} service", "bounce {{name}}", "{{name}} is stuck, restart it"],
     "sudo systemctl restart {{svc}}", "doas rc-service {{svc}} restart", "brew services restart {{svc}}", "Restarts the {{svc}} service.")
verb("status", ["status of {{name}}", "is {{name}} running", "is the {{name}} service up", "check on the {{name}} service", "did {{name}} start correctly"],
     "systemctl status {{svc}}", "rc-service {{svc}} status", "brew services info {{svc}}", "Shows whether {{svc}} is running.", safety="safe",
     ok={"gnu": ["systemctl is-active {{svc}}", "sudo systemctl status {{svc}}"], "alpine": ["doas rc-service {{svc}} status"], "macos": ["brew services list"]})
verb("enable", ["start {{name}} at boot", "enable {{name}} on startup", "make {{name}} start automatically", "enable and start {{name}}", "i want {{name}} to come up after a reboot"],
     "sudo systemctl enable --now {{svc}}", "doas rc-update add {{svc}} default", "brew services start {{svc}}", "Makes {{svc}} start at boot.",
     ok={"gnu": ["sudo systemctl enable {{svc}}"], "alpine": ["doas rc-update add {{svc}}"]})
verb("disable", ["don't start {{name}} at boot", "disable {{name}} on startup", "stop {{name}} from starting automatically", "disable the {{name}} service"],
     "sudo systemctl disable --now {{svc}}", "doas rc-update del {{svc}} default", "brew services stop {{svc}}", "Keeps {{svc}} from starting at boot.",
     ok={"gnu": ["sudo systemctl disable {{svc}}"], "alpine": ["doas rc-update del {{svc}}"]})
X("reload", "reload", ["reload the config of {{name}}", "reload {{name}} without restarting it", "make {{name}} re-read its settings"],
  {"gnu": "sudo systemctl reload {{svc}}", "alpine": "doas rc-service {{svc}} reload"}, "Makes {{svc}} read its settings again without stopping.",
  pools={"svc": {o: [e for e in SV[o] if e["name"] in ("nginx", "apache", "haproxy", "postgresql", "ssh")] for o in SV if o != "macos"}}, safety="confirm", weight=1.2)
X("is_enabled", "enable", ["does {{name}} start at boot", "is {{name}} enabled"], {"gnu": "systemctl is-enabled {{svc}}", "alpine": "rc-update show default | grep {{svc}}"},
  "Shows whether {{svc}} starts at boot.", pools={"svc": {k: v for k, v in SV.items() if k not in ("macos", "linux")}}, weight=1.2)
X("list_running", "svc_list", ["list running services", "which services are running", "show active services"],
  {"gnu": "systemctl list-units --type=service --state=running", "alpine": "rc-status", "macos": "brew services list"}, {"all": "Lists the running services.", "alpine": "Lists the services of this runlevel and their state.", "macos": "Lists Homebrew services and their state.", "linux": NOSV0},
  ok={"alpine": ["rc-status --all"], "macos": ["launchctl list"]}, common=True, unknown=NOSV0, weight=2)
X("list_all", "svc_list", ["list all installed services", "show every service, also the stopped ones"], {"gnu": "systemctl list-unit-files --type=service", "alpine": "rc-service --list"}, "Lists every service that is installed.", weight=1)
X("list_boot", "svc_list", ["which services start at boot", "list enabled services", "what starts automatically"], {"gnu": "systemctl list-unit-files --type=service --state=enabled", "alpine": "rc-update show"}, "Lists the services that start at boot.", weight=1.5)
X("failed", "svc_failed", ["which services failed", "show failed services", "did any service crash"], {"gnu": "systemctl --failed", "alpine": "rc-status --crashed"}, "Lists services that failed.", common=True, weight=1.5)
X("timers", "timers", ["list scheduled timers", "show systemd timers", "when do the timers run next"], {"gnu": "systemctl list-timers"}, "Lists systemd timers and when they run next.", weight=1)
X("cat_unit", "unit_files", ["show the service file of {{name}}", "what does the {{name}} unit file look like"], {"gnu": "systemctl cat {{svc}}", "alpine": "cat /etc/init.d/{{svc}}"}, "Prints the service definition of {{svc}}.", pools={"svc": {k: v for k, v in SV.items() if k not in ("macos", "linux")}}, weight=1)
X("edit_unit", "unit_files", ["override settings of the {{name}} service", "edit the {{name}} unit"], {"gnu": "sudo systemctl edit {{svc}}"}, "Opens an override file for {{svc}}.", pools={"svc": {o: SV[o] for o in ("debian", "arch", "fedora", "opensuse")}}, safety="confirm", weight=0.8)
X("daemon_reload", "unit_files", ["i changed a unit file, reload systemd", "reload systemd units"], {"gnu": "sudo systemctl daemon-reload"}, "Makes systemd read changed unit files.", safety="confirm", weight=1)
X("boot_time", "boot_time", ["how long did boot take", "what slows down my boot", "which services make startup slow"], {"gnu": "systemd-analyze blame"}, "Lists services by how long they took to start.", ok={"gnu": ["systemd-analyze"]}, weight=1)
X("runlevel_boot_text", "boot_target", ["boot to the console instead of the desktop", "disable the graphical login at boot"], {"gnu": "sudo systemctl set-default multi-user.target"}, "Boots to a text login from now on.", safety="confirm", weight=0.8)
X("runlevel_boot_gui", "boot_target", ["boot into the desktop again", "enable the graphical login at boot"], {"gnu": "sudo systemctl set-default graphical.target"}, "Boots to the graphical login from now on.", safety="confirm", weight=0.8)
# logs
X("logs", "svc_logs", ["show logs of {{name}}", "why did {{name}} fail", "last log lines of the {{name}} service", "what does {{name}} say in the logs"],
  {"gnu": "journalctl -u {{svc}} -n 50", "alpine": "grep {{svc}} /var/log/messages | tail -n 50"}, "Shows the latest log lines of {{svc}}.", ok={"gnu": ["journalctl -u {{svc}}", "journalctl -u {{svc}} -e", "journalctl -xeu {{svc}}"]},
  pools={"svc": {k: v for k, v in SV.items() if k not in ("macos", "linux")}}, common=True, weight=2)
X("logs_follow", "svc_logs", ["follow the logs of {{name}}", "watch the {{name}} log live", "tail the {{name}} service logs"],
  {"gnu": "journalctl -u {{svc}} -f", "alpine": "tail -f /var/log/messages | grep {{svc}}"}, "Follows the log of {{svc}} live.", ok={"gnu": ["journalctl -fu {{svc}}"]},
  pools={"svc": {k: v for k, v in SV.items() if k not in ("macos", "linux")}}, common=True, weight=1.5)
X("syslog_follow", "syslog", ["follow the system log", "watch system logs live", "tail the syslog"], {"gnu": "journalctl -f", "alpine": "tail -f /var/log/messages", "macos": "log stream"}, "Shows new system log lines as they arrive.", ok={"debian": ["tail -f /var/log/syslog"]}, common=True, weight=2)
X("syslog_errors", "syslog", ["show system errors since boot", "any errors in the system log", "errors from this boot"], {"gnu": "journalctl -b -p err", "alpine": "grep -i error /var/log/messages", "macos": "log show --last boot --predicate 'messageType == error'"}, "Shows errors from the system log.", ok={"gnu": ["journalctl -p err -b", "journalctl -p 3 -b"]}, common=True, weight=2)
X("syslog_recent", "syslog", ["show the last {{n}} lines of the system log", "last {{n}} system log entries"], {"gnu": "journalctl -n {{n}}", "alpine": "tail -n {{n}} /var/log/messages"}, "Shows the last {{n}} lines of the system log.", pools={"n": ["20", "50", "100", "200", "500"]}, weight=1.2)
X("ssh_fails", "ssh_fails", ["show failed ssh logins", "who tried to log in over ssh and failed", "failed password attempts"],
  {"debian": "journalctl -u ssh | grep 'Failed password'", "arch": "journalctl -u sshd | grep 'Failed password'", "rpm": "journalctl -u sshd | grep 'Failed password'", "alpine": "grep 'Failed password' /var/log/messages"},
  "Lists failed SSH logins from the log.", ok={"debian": ["sudo grep 'Failed password' /var/log/auth.log"], "fedora": ["sudo grep 'Failed password' /var/log/secure"], "gnu": ["sudo lastb"]}, weight=1.5)
SVC = X.tasks

# ---------------------------------------------------------------------------------------------- firewall
X = make_X("fw")
PORT = {"port": ["80", "443", "8080", "3000", "5432", "22", "8443", "25565", "51820", "9000", "5000", "8000", "3306", "6379"]}
RELOAD = " && sudo firewall-cmd --reload"
X("open", "ports", ["open port {{port}} in the firewall", "allow incoming connections on port {{port}}", "let port {{port}} through the firewall", "unblock port {{port}}", "allow port {{port}}"],
  {"debian": "sudo ufw allow {{port}}/tcp", "arch": "sudo ufw allow {{port}}/tcp", "rpm": "sudo firewall-cmd --permanent --add-port={{port}}/tcp" + RELOAD, "alpine": "doas ufw allow {{port}}/tcp"},
  {"all5": "Lets incoming TCP connections on port {{port}} through the firewall.", "linux": "shelp doesn't know which firewall this system uses, so it can't open port {{port}} for you."}, ok={"all5": ["sudo ufw allow {{port}}"]}, pools=PORT, common=True, safety="confirm",
  unknown="shelp doesn't know which firewall this system uses, so it can't open port {{port}} for you.", weight=3)
X("close", "ports", ["close port {{port}} in the firewall", "stop allowing port {{port}}", "remove the firewall rule for port {{port}}"],
  {"debian": "sudo ufw delete allow {{port}}/tcp", "arch": "sudo ufw delete allow {{port}}/tcp", "rpm": "sudo firewall-cmd --permanent --remove-port={{port}}/tcp" + RELOAD, "alpine": "doas ufw delete allow {{port}}/tcp"},
  "Removes the rule that let port {{port}} through.", pools=PORT, safety="confirm", weight=2)
X("open_udp", "ports", ["open udp port {{port}} in the firewall", "allow udp {{port}}"],
  {"debian": "sudo ufw allow {{port}}/udp", "arch": "sudo ufw allow {{port}}/udp", "rpm": "sudo firewall-cmd --permanent --add-port={{port}}/udp" + RELOAD, "alpine": "doas ufw allow {{port}}/udp"},
  "Lets incoming UDP traffic on port {{port}} through the firewall.", pools={"port": ["51820", "53", "1194", "5353", "27015", "3478"]}, safety="confirm", weight=1.2)
X("allow_svc", "services", ["allow {{s}} through the firewall", "let {{s}} traffic in"],
  {"debian": "sudo ufw allow {{s}}", "arch": "sudo ufw allow {{s}}", "rpm": "sudo firewall-cmd --permanent --add-service={{s}}" + RELOAD, "alpine": "doas ufw allow {{s}}"},
  "Lets {{s}} connections through the firewall.", pools={"s": ["ssh", "http", "https"]}, safety="confirm", weight=1.5)
X("block_ip", "block_ip", ["block the ip {{ip}}", "ban {{ip}} in the firewall", "drop all traffic from {{ip}}"],
  {"debian": "sudo ufw deny from {{ip}}", "arch": "sudo ufw deny from {{ip}}", "rpm": "sudo firewall-cmd --permanent --add-rich-rule='rule family=\"ipv4\" source address=\"{{ip}}\" drop'" + RELOAD, "alpine": "doas ufw deny from {{ip}}"},
  "Blocks all traffic from {{ip}}.", pools={"ip": ["203.0.113.7", "198.51.100.23", "192.0.2.44", "45.83.12.9", "10.0.0.66"]}, safety="confirm", weight=1.2)
X("status", "status", ["is the firewall on", "firewall status", "show firewall rules", "which ports does the firewall allow", "what is allowed through my firewall"],
  {"debian": "sudo ufw status verbose", "arch": "sudo ufw status verbose", "rpm": "sudo firewall-cmd --list-all", "alpine": "doas ufw status verbose", "macos": "/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate"},
  "Shows the firewall state and its rules.", ok={"all5": ["sudo ufw status"], "rpm": ["sudo firewall-cmd --state"]}, common=True, weight=2)
X("on", "switch", ["turn on the firewall", "enable the firewall", "switch my firewall on"],
  {"debian": "sudo ufw enable", "arch": "sudo ufw enable", "rpm": "sudo systemctl enable --now firewalld", "alpine": "doas ufw enable", "macos": "sudo /usr/libexec/ApplicationFirewall/socketfilterfw --setglobalstate on"},
  "Turns the firewall on, also after a restart.", safety="confirm", weight=1.5)
X("off", "switch", ["turn off the firewall", "disable the firewall", "switch my firewall off"],
  {"debian": "sudo ufw disable", "arch": "sudo ufw disable", "rpm": "sudo systemctl disable --now firewalld", "alpine": "doas ufw disable", "macos": "sudo /usr/libexec/ApplicationFirewall/socketfilterfw --setglobalstate off"},
  "Turns the firewall off, also after a restart.", safety="confirm", weight=1.5)
X("zones", "zones", ["which firewall zone is active", "show active firewalld zones"], {"rpm": "sudo firewall-cmd --get-active-zones"}, "Shows the active firewall zones and their network interfaces.", weight=0.8)
X("reset", "switch", ["reset the firewall rules", "remove all my ufw rules"], {"debian": "sudo ufw reset", "arch": "sudo ufw reset", "alpine": "doas ufw reset"}, "Removes every rule and turns the firewall off.", safety="confirm", weight=0.8)
FW = X.tasks

# ---------------------------------------------------------------------------------------------- users, boot, system settings
X = make_X("adm")
U = {"user": ["alice", "bob", "deploy", "carol", "dev", "maria", "backup", "jonas"]}
X("user_add", "user_add", ["create a new user {{user}}", "add a user account called {{user}}", "make an account for {{user}}"],
  {"debian": "sudo adduser {{user}}", "arch": "sudo useradd -m {{user}}", "rpm": "sudo useradd -m {{user}}", "alpine": "doas adduser {{user}}", "macos": "sudo sysadminctl -addUser {{user}}"},
  "Creates the user account {{user}} with a home folder.", ok={"debian": ["sudo useradd -m {{user}}"], "rpm": ["sudo useradd {{user}}"]}, pools=U, common=True, safety="confirm", weight=2)
X("user_del", "user_del", ["delete the user {{user}} and their home folder", "remove user {{user}} completely", "delete {{user}}'s account and files"],
  {"debian": "sudo deluser --remove-home {{user}}", "arch": "sudo userdel -r {{user}}", "rpm": "sudo userdel -r {{user}}", "alpine": "doas deluser --remove-home {{user}}", "macos": "sudo sysadminctl -deleteUser {{user}}"},
  "Deletes the user {{user}} and their home folder.", ok={"debian": ["sudo userdel -r {{user}}"]}, pools=U, safety="confirm", weight=1.5)
X("user_sudo", "user_sudo", ["give {{user}} sudo rights", "make {{user}} an administrator", "let {{user}} use sudo", "add {{user}} to the admins"],
  {"debian": "sudo usermod -aG sudo {{user}}", "arch": "sudo usermod -aG wheel {{user}}", "rpm": "sudo usermod -aG wheel {{user}}", "alpine": "doas addgroup {{user}} wheel", "macos": "sudo dseditgroup -o edit -a {{user}} -t user admin"},
  {"debian": "Adds {{user}} to the sudo group.", "arch": "Adds {{user}} to the wheel group, which sudoers has to allow.", "rpm": "Adds {{user}} to the wheel group.", "alpine": "Adds {{user}} to the wheel group.", "macos": "Adds {{user}} to the admin group."},
  pools=U, common=True, safety="confirm", weight=2)
X("group_add_user", "user_sudo", ["add {{user}} to the {{group}} group", "put user {{user}} in group {{group}}"],
  {"gnu": "sudo usermod -aG {{group}} {{user}}", "alpine": "doas addgroup {{user}} {{group}}", "macos": "sudo dseditgroup -o edit -a {{user}} -t user {{group}}"}, "Adds {{user}} to the {{group}} group.",
  ok={"gnu": ["sudo gpasswd -a {{user}} {{group}}"], "debian": ["sudo adduser {{user}} {{group}}"]}, pools={**U, "group": ["docker", "video", "audio", "developers", "www-data", "libvirt"]}, common=True, safety="confirm", weight=2)
X("group_new", "group_new", ["create a group called {{group}}", "add a new group {{group}}"], {"gnu": "sudo groupadd {{group}}", "alpine": "doas addgroup {{group}}", "macos": "sudo dseditgroup -o create {{group}}"}, "Creates the group {{group}}.", pools={"group": ["developers", "media", "backup", "webteam"]}, safety="confirm", weight=1)
X("docker_me", "docker_me", ["let me run docker without sudo", "add myself to the docker group", "docker permission denied on socket"], {"gnu": "sudo usermod -aG docker $USER", "alpine": "doas addgroup $USER docker"},
  "Adds you to the docker group; log out and in again afterwards.", common=True, safety="confirm", weight=1.5)
X("user_passwd", "user_passwd", ["reset the password of {{user}}", "set a new password for {{user}}", "change {{user}}'s password"], {"gnu": "sudo passwd {{user}}", "alpine": "doas passwd {{user}}", "macos": "sudo dscl . -passwd /Users/{{user}}"}, "Asks for a new password for {{user}}.", pools=U, safety="confirm", weight=1.2)
X("user_lock", "user_passwd", ["lock the account {{user}}", "stop {{user}} from logging in with a password"], {"gnu": "sudo passwd -l {{user}}", "alpine": "doas passwd -l {{user}}"}, "Locks the password of {{user}}.", ok={"gnu": ["sudo usermod -L {{user}}"]}, pools=U, safety="confirm", weight=1)
X("users_list", "users_list", ["list all users", "which user accounts exist", "show the users on this system"], {"all5": "cut -d: -f1 /etc/passwd", "macos": "dscl . list /Users | grep -v '^_'"}, "Lists the user accounts on this system.", ok={"all5": ["getent passwd", "cat /etc/passwd"]}, common=True, weight=1.5)
X("os_version", "os_version", ["what os version am i running", "which version of the os is this", "show os version", "which distro is this", "what release is this", "what linux am i on"],
  {"all5": "cat /etc/os-release", "macos": "sw_vers", "linux": "cat /etc/os-release"}, "Shows the name and version of the operating system.", ok={"gnu": ["lsb_release -a", "hostnamectl"], "alpine": ["cat /etc/alpine-release"]}, common=True, weight=2)
X("set_hostname", "hostname", ["change the hostname to {{host}}", "rename this computer to {{host}}", "set the machine name to {{host}}"], {"gnu": "sudo hostnamectl set-hostname {{host}}", "alpine": "doas setup-hostname {{host}}", "macos": "sudo scutil --set ComputerName {{host}}"},
  "Changes this computer's name to {{host}}.", ok={"gnu": ["sudo hostnamectl hostname {{host}}"], "macos": ["sudo scutil --set HostName {{host}}"]}, pools={"host": ["devbox", "homeserver", "nas", "workstation", "web01", "thinkpad"]}, safety="confirm", weight=1.5)
X("hostname", "hostname", ["what is my hostname", "show the machine name", "what is this computer called"], {"debian": "hostname", "rpm": "hostname", "alpine": "hostname", "macos": "hostname", "arch": "uname -n", "linux": "uname -n"},
  "Prints this computer's host name.", ok={"all": ["uname -n", "hostname", "hostnamectl"]}, common=True, weight=1)
X("set_tz", "timezone", ["set timezone to {{tz}}", "change the time zone to {{tz}}", "i moved, use {{tz}} time"], {"gnu": "sudo timedatectl set-timezone {{tz}}", "alpine": "doas setup-timezone {{tz}}", "macos": "sudo systemsetup -settimezone {{tz}}"},
  "Sets the system time zone to {{tz}}.", pools={"tz": ["Asia/Kolkata", "Europe/Berlin", "America/New_York", "UTC", "Asia/Tokyo", "Europe/London", "America/Sao_Paulo"]}, safety="confirm", weight=1.5)
X("show_tz", "timezone", ["what timezone am i in", "show the current time zone"], {"gnu": "timedatectl", "alpine": "date +%Z", "macos": "readlink /etc/localtime"}, "Shows the current time zone.", ok={"all": ["date +%Z"], "macos": ["sudo systemsetup -gettimezone"]}, common=True, weight=1)
X("ntp", "ntp", ["sync the clock automatically", "turn on network time", "my clock is wrong, sync it"], {"gnu": "sudo timedatectl set-ntp true", "alpine": "doas setup-ntp chrony", "macos": "sudo sntp -sS time.apple.com"},
  {"gnu": "Keeps the clock in sync over the network.", "alpine": "Sets up a time service that keeps the clock in sync.", "macos": "Sets the clock from Apple's time server."}, safety="confirm", weight=1)
X("locale_show", "locale", ["show my locale", "which language is the system set to"], {"gnu": "localectl status", "alpine": "locale", "macos": "locale"}, "Shows the language and region settings.", ok={"gnu": ["locale"]}, weight=0.8)
X("locale_set", "locale", ["set the system language to {{loc}}", "change the locale to {{loc}}"], {"gnu": "sudo localectl set-locale LANG={{loc}}"}, "Sets the system language to {{loc}}.", pools={"loc": ["en_US.UTF-8", "de_DE.UTF-8", "fr_FR.UTF-8", "en_GB.UTF-8", "es_ES.UTF-8"]}, safety="confirm", weight=0.8)
X("locale_gen", "locale", ["generate the locales", "locale is not available, generate it", "i edited locale.gen, apply it"], {"debian": "sudo locale-gen", "arch": "sudo locale-gen"}, "Generates the locales listed in /etc/locale.gen.", safety="confirm", weight=0.8)
X("keymap", "keymap", ["set the keyboard layout to {{kb}}", "switch the console keyboard to {{kb}}"], {"gnu": "sudo localectl set-keymap {{kb}}", "alpine": "doas setup-keymap {{kb}} {{kb}}"}, "Sets the console keyboard layout to {{kb}}.", pools={"kb": ["de", "us", "fr", "es", "it", "pl"]}, safety="confirm", weight=1)
X("initramfs", "initramfs", ["rebuild the initramfs", "regenerate the initial ramdisk", "update initramfs"], {"debian": "sudo update-initramfs -u", "arch": "sudo mkinitcpio -P", "rpm": "sudo dracut --force", "alpine": "doas mkinitfs"}, "Rebuilds the initial ramdisk used at boot.", ok={"rpm": ["sudo dracut -f"], "debian": ["sudo update-initramfs -u -k all"]}, safety="confirm", weight=1.5)
X("grub", "grub", ["update grub", "regenerate the grub config", "i changed /etc/default/grub, apply it", "rebuild the boot menu"],
  {"debian": "sudo update-grub", "arch": "sudo grub-mkconfig -o /boot/grub/grub.cfg", "rpm": "sudo grub2-mkconfig -o /boot/grub2/grub.cfg", "alpine": "doas grub-mkconfig -o /boot/grub/grub.cfg"}, "Writes a new GRUB boot menu from the current settings.", safety="confirm", weight=2)
X("grub_edit", "grub", ["edit the grub settings", "change the boot timeout"], {"gnu": "sudo nano /etc/default/grub"}, "Opens the GRUB settings; regenerate the GRUB config afterwards.", weight=0.8)
X("kernel_params", "kernel_params", ["show the kernel boot parameters", "which options did the kernel boot with"], {"all5": "cat /proc/cmdline", "linux": "cat /proc/cmdline", "macos": "nvram boot-args"}, "Shows the options the kernel was started with.", weight=0.8)
X("alternatives_java", "alternatives", ["switch the default java version", "choose which java to use"], {"debian": "sudo update-alternatives --config java", "fedora": "sudo alternatives --config java", "opensuse": "sudo update-alternatives --config java", "arch": "archlinux-java status", "macos": "/usr/libexec/java_home -V"},
  {"debian": "Lets you pick the default Java version.", "rpm": "Lets you pick the default Java version.", "arch": "Lists Java versions; set one with sudo archlinux-java set NAME.", "macos": "Lists the installed Java versions."}, weight=1)
X("alternatives_editor", "alternatives", ["change the default editor", "make vim the default editor"], {"debian": "sudo update-alternatives --config editor"}, "Lets you pick the default text editor.", weight=0.8)
X("firmware", "firmware", ["update my firmware", "update the bios from linux", "install firmware updates"], {"gnu": "sudo fwupdmgr update"}, "Installs firmware updates for this computer's hardware.", safety="confirm", weight=1)
X("firmware_list", "firmware", ["are there firmware updates", "check for bios updates"], {"gnu": "fwupdmgr get-updates"}, "Lists firmware updates for this computer.", weight=0.8)
X("nvidia", "nvidia", ["install the nvidia driver", "install graphics drivers for my nvidia card"], {"debian": "sudo ubuntu-drivers install", "arch": "sudo pacman -S nvidia-open", "fedora": "sudo dnf install akmod-nvidia"},
  {"debian": "Installs the recommended NVIDIA driver (Ubuntu).", "arch": "Installs the NVIDIA driver.", "fedora": "Installs the NVIDIA driver; needs the RPM Fusion nonfree repository."}, safety="confirm", weight=1)
X("reboot", "power", ["restart the computer", "reboot now", "reboot this machine"], {"gnu": "sudo reboot", "alpine": "doas reboot", "macos": "sudo shutdown -r now"}, "Restarts the computer right away.", ok={"gnu": ["reboot", "systemctl reboot", "sudo shutdown -r now"], "macos": ["sudo reboot"]}, common=True, safety="confirm", weight=1.2)
X("poweroff", "power", ["shut down the computer", "power off now", "turn this machine off"], {"gnu": "sudo shutdown -h now", "alpine": "doas poweroff", "macos": "sudo shutdown -h now"}, "Shuts the computer down right away.", ok={"gnu": ["sudo poweroff", "poweroff", "systemctl poweroff", "sudo shutdown now"]}, common=True, safety="confirm", weight=1.2)
# SELinux, AppArmor
X("selinux_state", "selinux", ["is selinux on", "selinux status", "is selinux enforcing"], {"rpm": "getenforce"}, "Prints Enforcing, Permissive or Disabled.", ok={"rpm": ["sestatus"]}, weight=1.2)
X("selinux_permissive", "selinux", ["turn selinux off until the next reboot", "set selinux to permissive"], {"rpm": "sudo setenforce 0"}, "Makes SELinux only log problems until the next restart.", safety="confirm", weight=1.2)
X("selinux_enforce", "selinux", ["turn selinux back on", "set selinux to enforcing"], {"rpm": "sudo setenforce 1"}, "Makes SELinux enforce its rules again.", safety="confirm", weight=1)
X("selinux_denials", "selinux", ["what is selinux blocking", "show recent selinux denials"], {"rpm": "sudo ausearch -m avc -ts recent"}, "Lists what SELinux blocked in the last 10 minutes.", weight=1)
X("selinux_restore", "selinux", ["fix the selinux labels of {{d}}", "restore selinux contexts in {{d}}"], {"rpm": "sudo restorecon -Rv {{d}}"}, "Resets the SELinux labels under {{d}}.", pools={"d": ["/var/www", "/srv/data", "/home", "/var/www/html"]}, safety="confirm", weight=1)
X("selinux_context", "selinux", ["show the selinux context of files here", "selinux labels of the files in this folder"], {"rpm": "ls -Z"}, "Lists files with their SELinux labels.", weight=0.8)
X("selinux_port", "selinux", ["let the web server use port {{port}} under selinux", "allow port {{port}} for httpd in selinux"], {"rpm": "sudo semanage port -a -t http_port_t -p tcp {{port}}"}, "Lets the web server listen on port {{port}} under SELinux.", pools={"port": ["8081", "8888", "9443", "3000"]}, safety="confirm", weight=0.8)
X("selinux_net", "selinux", ["let nginx connect to a backend under selinux", "selinux blocks my reverse proxy", "allow httpd network connections in selinux"], {"rpm": "sudo setsebool -P httpd_can_network_connect on"}, "Lets web servers open network connections, permanently.", safety="confirm", weight=0.8)
X("apparmor", "apparmor", ["apparmor status", "which apparmor profiles are loaded"], {"debian": "sudo aa-status"}, "Shows the loaded AppArmor profiles.", weight=0.8)
# snapper (openSUSE's default), dnf-free
X("snap_list", "snapper", ["list system snapshots", "show btrfs snapshots"], {"opensuse": "sudo snapper list"}, "Lists the system snapshots.", weight=1)
X("snap_create", "snapper", ["take a system snapshot called {{t}}", "create a snapshot named {{t}}"], {"opensuse": "sudo snapper create --description '{{t}}'"}, "Creates a system snapshot described as {{t}}.", pools={"t": ["before upgrade", "clean state", "before nvidia", "working setup"]}, safety="confirm", weight=1)
X("snap_rollback", "snapper", ["roll back to the booted snapshot", "undo the last upgrade with a snapshot"], {"opensuse": "sudo snapper rollback"}, "Makes the snapshot you booted the new system; restart afterwards.", safety="confirm", weight=1)
X("snap_delete", "snapper", ["delete snapshot {{num}}", "remove system snapshot number {{num}}"], {"opensuse": "sudo snapper delete {{num}}"}, "Deletes system snapshot {{num}}.", pools={"num": ["12", "34", "57", "101"]}, safety="confirm", weight=0.8)
X("snap_diff", "snapper", ["what changed between snapshots {{a}} and {{b}}", "compare snapshot {{a}} with {{b}}"], {"opensuse": "sudo snapper status {{a}}..{{b}}"}, "Lists files that changed between snapshots {{a}} and {{b}}.", pools={"a": ["1", "10", "22"], "b": ["2", "11", "30"]}, weight=0.8)
# Alpine setup
X("alpine_setup", "alpine_setup", ["run the alpine installer", "install alpine to disk"], {"alpine": "setup-alpine"}, "Starts the Alpine setup questions.", safety="confirm", weight=0.6)
X("alpine_net", "alpine_setup", ["restart networking", "apply /etc/network/interfaces"], {"alpine": "doas rc-service networking restart", "debian": "sudo systemctl restart networking", "arch": "sudo systemctl restart NetworkManager", "rpm": "sudo systemctl restart NetworkManager"},
  "Restarts the network configuration.", ok={"debian": ["sudo systemctl restart NetworkManager", "sudo netplan apply"], "arch": ["sudo systemctl restart systemd-networkd"]}, safety="confirm", weight=1.2)
X("become_root", "become_root", ["become root", "open a root shell"], {"gnu": "sudo -i", "alpine": "doas -s", "macos": "sudo -i"}, "Opens a shell as root.", ok={"gnu": ["sudo su", "sudo -s", "su -"], "alpine": ["su -"]}, safety="confirm", weight=1)
# network bits that differ
X("ip_local", "ip_local", ["what is my ip address", "show my local ip", "what's my lan address", "ip address of this computer"], {"debian": "hostname -I", "rpm": "hostname -I", "arch": "ip -4 addr show", "alpine": "ip -4 addr show", "linux": "ip -4 addr show", "macos": "ipconfig getifaddr en0"},
  "Shows this computer's local network IP address.", ok={"all5": ["ip addr", "ip a", "ip -4 addr show", "ip -brief address", "ip addr show"], "macos": ["ifconfig | grep 'inet '"]}, common=True, weight=2)
X("dns_servers", "dns", ["which dns servers am i using", "show my dns settings"], {"debian": "resolvectl status", "fedora": "resolvectl status", "arch": "cat /etc/resolv.conf", "opensuse": "cat /etc/resolv.conf", "alpine": "cat /etc/resolv.conf", "linux": "cat /etc/resolv.conf", "macos": "scutil --dns | grep nameserver"},
  "Shows the DNS servers in use.", ok={"gnu": ["cat /etc/resolv.conf", "resolvectl status", "nmcli dev show | grep DNS"]}, common=True, weight=1.5)
X("dns_flush", "dns", ["flush dns cache", "clear the dns cache"], {"debian": "resolvectl flush-caches", "fedora": "resolvectl flush-caches", "macos": "sudo dscacheutil -flushcache && sudo killall -HUP mDNSResponder"}, "Clears the cached DNS answers.", ok={"gnu": ["sudo resolvectl flush-caches"]}, common=True, safety="confirm", weight=1.5)
X("port_who", "port_who", ["what is running on port {{port}}", "which process is using port {{port}}", "who is listening on port {{port}}", "find the process on port {{port}}", "check if port {{port}} is in use"],
  {"gnu": "sudo ss -ltnp 'sport = :{{port}}'", "alpine": "doas netstat -ltnp | grep :{{port}}", "linux": "sudo ss -ltnp 'sport = :{{port}}'", "macos": "lsof -i :{{port}}"}, "Shows the process that listens on port {{port}}.",
  ok={"gnu": ["sudo lsof -i :{{port}}", "lsof -i :{{port}}", "ss -ltnp 'sport = :{{port}}'", "sudo ss -tlnp | grep :{{port}}"], "linux": ["sudo lsof -i :{{port}}"], "macos": ["lsof -nP -iTCP:{{port}} -sTCP:LISTEN", "sudo lsof -i :{{port}}"]},
  pools={"port": ["3000", "8080", "5432", "8000", "5173", "9000", "4000", "6379", "8888", "3306", "5000", "4200", "443", "80"]}, common=True, weight=2.5)
X("port_kill", "port_kill", ["kill the process on port {{port}}", "free up port {{port}}", "port {{port}} is already in use, kill it", "stop whatever is listening on port {{port}}", "address already in use :{{port}}"],
  {"all5": "fuser -k {{port}}/tcp", "linux": "fuser -k {{port}}/tcp", "macos": "lsof -ti tcp:{{port}} | xargs kill"}, "Stops the process listening on port {{port}}.",
  ok={"gnu": ["kill $(lsof -t -i:{{port}})", "lsof -ti tcp:{{port}} | xargs kill", "sudo fuser -k {{port}}/tcp"], "macos": ["kill $(lsof -ti tcp:{{port}})", "kill $(lsof -t -i:{{port}})"]},
  pools={"port": ["3000", "8080", "5432", "8000", "5173", "9000", "4000", "6379", "8888", "3306", "5000", "4200"]}, common=True, safety="confirm", weight=2.5)
X("ports_open", "port_who", ["show listening ports", "which ports are open", "list open ports on this machine", "what ports are in use"], {"gnu": "ss -tulpn", "linux": "ss -tulpn", "alpine": "netstat -tulpn", "macos": "lsof -iTCP -sTCP:LISTEN -n -P"},
  "Lists the ports programs are listening on.", ok={"gnu": ["sudo ss -tulpn", "netstat -tulpn", "ss -tuln"]}, common=True, weight=2)
X("wifi_name", "wifi", ["which wifi am i connected to", "name of the current wifi network"], {"gnu": "nmcli -t -f NAME connection show --active", "macos": "ipconfig getsummary en0 | awk -F ' SSID : ' '/ SSID : / {print $2}'"}, "Shows the network you are connected to.", ok={"gnu": ["iwgetid -r", "nmcli dev wifi"], "macos": ["networksetup -getairportnetwork en0"]}, common=True, weight=1.2)
X("wifi_list", "wifi", ["list wifi networks nearby", "scan for wifi", "which wifi networks are available"], {"gnu": "nmcli device wifi list", "macos": "system_profiler SPAirPortDataType"}, "Lists the Wi-Fi networks in range.", ok={"gnu": ["nmcli dev wifi list", "nmcli dev wifi"]}, weight=1.2)
X("wifi_connect", "wifi", ["connect to the wifi {{ssid}}", "join the wireless network {{ssid}}"], {"gnu": "nmcli --ask device wifi connect {{ssid}}", "macos": "networksetup -setairportnetwork en0 {{ssid}}"}, "Joins the Wi-Fi network {{ssid}}.", pools={"ssid": ["HomeNet", "office-5g", "CafeGuest", "eduroam"]}, weight=1.2)
X("wifi_off", "wifi_switch", ["turn wifi off", "disable wifi"], {"gnu": "nmcli radio wifi off", "macos": "networksetup -setairportpower en0 off"}, "Turns Wi-Fi off.", common=True, safety="confirm", weight=1.2)
X("wifi_on", "wifi_switch", ["turn wifi on", "enable wifi"], {"gnu": "nmcli radio wifi on", "macos": "networksetup -setairportpower en0 on"}, "Turns Wi-Fi on.", common=True, weight=1.2)
ADM = X.tasks

TASKS = PM + SVC + FW + ADM
