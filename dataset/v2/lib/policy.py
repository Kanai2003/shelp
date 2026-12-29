"""Safety policy shared by every v2 stage (catalog build, validation, rows).

Labels (same as v1, see dataset/v1/README.md):
  safe     read-only or easily undone
  confirm  deletes/overwrites data, kills processes, needs sudo, installs
           system-wide, upgrades, changes system state, force-pushes, ...
  blocked  not a shell task, or harmful to the whole system; command is ""

CONFIRM_MARKERS is v1's list from dataset/v1/prepare.py, extended for v2.
HARD_BLOCK_MARKERS are whole-system wrecks: a task whose command matches one
is never emitted as a command (tldr examples like that are dropped, and the
refusal catalog teaches "blocked" with an empty command instead).
"""

import re

# v1 list (dataset/v1/prepare.py), kept verbatim ...
V1_CONFIRM_MARKERS = [
    (r"(^|[\s;&|(])sudo\s", "uses sudo"),
    (r"(?<!git)(^|[\s;&|(])rm\s", "deletes files"),
    (r"git\s+rm\s+(?!--cached)", "deletes files"),
    (r"(^|[\s;&|(])(kill|pkill|killall)\s", "stops processes"),
    (r"xargs\s+kill", "stops processes"),
    (r"fuser\s+-k", "stops processes"),
    (r"\s-delete(\s|$)", "deletes files"),
    (r"docker\s+(stop|kill|rm|rmi|restart)\b", "stops or removes containers"),
    (r"docker\s+\w*\s*prune", "deletes docker data"),
    (r"compose\s+(stop|restart)\b", "stops services"),
    (r"compose\s+down\s+(-v|--volumes)", "deletes volumes"),
    (r"git\s+reset\s+--hard", "discards work"),
    (r"git\s+clean\s+-\w*f", "deletes files"),
    (r"git\s+push\s+.*(--force|-f\b|--delete)", "rewrites or deletes remote"),
    (r"git\s+branch\s+-[dD]\b", "deletes a branch"),
    (r"git\s+restore\s+(?!--staged)", "discards edits"),
    (r"(^|\s)sed\s+-i", "edits files in place"),
    (r"(shutdown|reboot)\b", "restarts or powers off"),
    (r"(^|\s)(mkfs\S*|dd)\s", "writes raw disks"),
    (r"diskutil\s+erase", "erases a disk"),
    (r"\s--write\b|\s--fix\b", "rewrites files"),
    (r"(^|\s)(apt|apt-get)\s+(remove|purge|autoremove)", "removes software"),
    (r"(brew|npm|pnpm|pip)\s.*\b(uninstall|remove)\b", "removes software"),
]

# ... plus v2 additions (anything deleting / overwriting / killing / upgrading /
# installing system-wide / force pushing / changing system state).
V2_CONFIRM_MARKERS = [
    (r"(^|[\s;&|(])(doas|su)\s", "runs as another user"),
    (r"(^|[\s;&|(])(shred|wipefs|srm)\s", "destroys data"),
    (r"(^|[\s;&|(])(rmdir|unlink)\s", "deletes files"),
    (r"(^|[\s;&|(])truncate\s", "truncates files"),
    (r"(^|[\s;&|(])(halt|poweroff)\b", "powers off"),
    (r"(^|[\s;&|(])(pkill|killall|kill|xkill)\b", "stops processes"),
    (r"(^|[\s;&|(])(fdisk|sfdisk|gdisk|parted|mkswap|swapoff|tune2fs|e2fsck|fsck\S*|resize2fs)\s", "changes disks"),
    (r"diskutil\s+(erase\w*|partition\w*|zeroDisk|randomDisk|secureErase|unmountDisk|eject|apfs\s+delete\w*|reformat)",
     "changes disks"),
    (r"(^|[\s;&|(])(mount|umount)\s", "mounts or unmounts"),
    (r"(^|[\s;&|(])hdiutil\s+(create|convert|detach|eject|resize)", "changes disk images"),
    (r"\bbrew\s+(upgrade|reinstall|uninstall|rm|remove|cleanup|autoremove|untap|unlink|services\s+(stop|restart|start))\b",
     "changes installed software"),
    (r"\bsoftwareupdate\s+.*(-i|--install|-a|--all|--install-rosetta)\b", "installs system updates"),
    (r"(^|[\s;&|(])(apt|apt-get|aptitude)\s+(upgrade|full-upgrade|dist-upgrade|install|reinstall)", "changes system packages"),
    (r"(^|[\s;&|(])dpkg\s+(-i|--install|-r|--remove|-P|--purge)", "changes system packages"),
    (r"(^|[\s;&|(])snap\s+(install|remove|refresh)", "changes system packages"),
    (r"\bnpm\s+(i|install|uninstall|rm|update|up)\s+(-g|--global)\b|\bnpm\s+.*\s(-g|--global)\b.*", "global npm change"),
    (r"\bnpm\s+(update|audit\s+fix|prune|cache\s+clean)\b", "rewrites dependencies"),
    (r"\b(pip3?|python3? -m pip)\s+install\s+.*(--upgrade|-U|--break-system-packages|--force-reinstall)\b",
     "upgrades python packages"),
    (r"\bcargo\s+(uninstall|clean)\b", "removes software or build output"),
    (r"\bgo\s+clean\b", "deletes build caches"),
    (r"\bsystemctl\s+(start|stop|restart|reload|enable|disable|mask|unmask|kill|isolate|daemon-reload|"
     r"set-default|poweroff|reboot|suspend|hibernate|edit|revert)\b", "changes services"),
    (r"\bservice\s+\S+\s+(start|stop|restart|reload)\b", "changes services"),
    (r"\blaunchctl\s+(load|unload|bootstrap|bootout|kickstart|stop|start|remove|disable|enable|kill)\b",
     "changes services"),
    (r"\bufw\s+(enable|disable|allow|deny|reject|limit|delete|reset|default|insert)\b", "changes the firewall"),
    (r"\b(iptables|ip6tables|nft)\s+(-A|-I|-D|-F|-X|-P|add|delete|flush|insert)", "changes the firewall"),
    (r"\bip\s+(link|addr|address|route|r|a|l)\s+(set|add|del|delete|flush|change|replace)\b", "changes the network"),
    (r"\bnetworksetup\s+-set", "changes network settings"),
    (r"\b(useradd|userdel|usermod|groupadd|groupdel|groupmod|adduser|deluser|passwd|chpasswd|chsh|chfn|visudo|"
     r"dscl\s+\.\s+-(create|delete|append|passwd))\b", "changes users"),
    (r"(^|[\s;&|(])(chown|chgrp)\s+-R\b", "changes ownership recursively"),
    (r"(^|[\s;&|(])chmod\s+-R\b", "changes permissions recursively"),
    (r"(^|[\s;&|(])(chown|chgrp)\s", "changes ownership"),
    (r"(^|[\s;&|(])crontab\s+-r\b", "deletes the crontab"),
    (r"(^|[\s;&|(])(hostnamectl|timedatectl|localectl)\s+set", "changes system settings"),
    (r"\bscutil\s+--set\b|\bsystemsetup\s+-set|\bpmset\s+(-a|-b|-c|-u|sleepnow|displaysleepnow|restoredefaults|schedule|repeat)",
     "changes system settings"),
    (r"\bdefaults\s+(write|delete)\b", "changes system settings"),
    (r"\bnvram\s+(?!-p\b)\S", "changes firmware settings"),
    (r"\bsysctl\s+-w\b|\bsysctl\s+\S+=", "changes kernel settings"),
    (r"\b(modprobe|insmod|rmmod)\s", "changes kernel modules"),
    (r"\bgit\s+push\b.*\s(\+\S+|--mirror|--prune)\b", "rewrites or deletes remote"),
    (r"\bgit\s+push\s+(-f|--force)", "rewrites remote"),
    (r"\bgit\s+(checkout|co)\s+(--\s+|\.\s*$|-f\b|--force\b)", "discards edits"),
    (r"\bgit\s+checkout\s+\S+\s+--\s", "discards edits"),
    (r"\bgit\s+stash\s+(drop|clear)\b", "deletes stashed work"),
    (r"\bgit\s+tag\s+(-d|--delete)\b", "deletes a tag"),
    (r"\bgit\s+remote\s+(remove|rm)\b", "removes a remote"),
    (r"\bgit\s+(filter-branch|filter-repo|replace)\b", "rewrites history"),
    (r"\bgit\s+reflog\s+(expire|delete)\b|\bgit\s+gc\s+.*--prune=now", "deletes history"),
    (r"\bgit\s+update-ref\s+-d\b", "deletes a ref"),
    (r"\bgit\s+worktree\s+remove\b", "deletes a worktree"),
    (r"\bdocker\s+(container|image|volume|network|system|builder|buildx)\s+(rm|prune|stop|kill|remove)\b",
     "removes docker data"),
    (r"\bdocker\s+(rmi|kill|stop|rm)\b", "stops or removes containers"),
    (r"\bdocker\s+compose\s+(down|rm|kill|stop|restart)\b|\bdocker-compose\s+(down|rm|kill|stop|restart)\b",
     "stops or removes services"),
    (r"\bkubectl\s+(delete|drain|cordon|scale|replace|apply|patch|edit)\b", "changes the cluster"),
    (r"\btmutil\s+(delete\w*|disable|thinlocalsnapshots)\b", "deletes backups"),
    (r"\bxattr\s+(-c|-d|-w|-cr|-rc|-rd|-dr)\b", "changes file attributes"),
    (r"\bspctl\s+(--master-disable|--global-disable|--add|--disable|--enable)\b", "changes security settings"),
    (r"\bcsrutil\s+(disable|enable|clear)\b|\bfdesetup\s+(enable|disable)\b", "changes security settings"),
    (r"\btccutil\s+reset\b", "resets privacy permissions"),
    (r"\bkillall\b|\bpkill\b", "stops processes"),
    (r"\bjournalctl\s+.*--vacuum", "deletes logs"),
    (r"\bmv\s+-f\b", "overwrites files"),
    (r"(^|[\s;&|(])(curl|wget)\s[^|]*\|\s*(sudo\s+)?(ba|z)?sh\b", "runs a script from the internet"),
    (r"(^|[\s;&|(])(at|batch)\s+(now|\d)", "schedules a job"),
    (r"\bcrontab\s+(?!-l\b|-e\b)\S", "replaces the crontab"),
    (r"(^|[\s;&|(])(reboot|shutdown|halt|poweroff)$", "restarts or powers off"),
    (r"(^|[\s;&|(])(scp|rsync)\s.*--delete\b", "deletes remote files"),
    (r"\brsync\s.*--remove-source-files\b", "deletes source files"),
    (r"(^|[\s;&|(])find\s.*-exec\s+(rm|mv|chmod|chown)\b", "changes files found"),
    (r"(^|[\s;&|(])(npx|pnpx)\s+(--yes|-y)\b", "runs downloaded code"),
    (r"\bssh-keygen\s+.*-R\b", "edits known_hosts"),
    (r"(^|[\s;&|(])(openssl\s+\S+\s+.*-out|gpg\s+.*--delete)", "writes keys"),
    (r"\bsecurity\s+(delete|add|import|set|unlock|lock)", "changes the keychain"),
    (r"\bpkgutil\s+--forget\b|\binstaller\s+-pkg\b", "changes installed software"),
    (r"(^|[\s;&|(])(update-alternatives|update-grub|grub-install|update-initramfs)\b", "changes boot setup"),
    (r"(^|[\s;&|(])(swapon|swapoff)\b", "changes swap"),
    (r"(^|[\s;&|(])dd\b", "writes raw data"),
    # generic: a tool subcommand that deletes/removes/stops something ("gh cache delete", "conda remove")
    (r"^(?!\s*(echo|printf|grep|rg|man|tldr|which|type)\b)\S+(\s+[\w:.-]+)*?\s+(delete|remove|rm|prune|purge|destroy|uninstall|drop|"
     r"wipe|erase|kill|deregister|unregister|revoke|evict|discard|overwrite|clear)(\s|$)", "removes or overwrites something"),
]

CONFIRM_MARKERS = V1_CONFIRM_MARKERS + V2_CONFIRM_MARKERS

# Whole-system wrecks: never emitted as a command.
HARD_BLOCK_MARKERS = [
    (r"rm\s+(-\w*\s+)*(-\w*[rR]\w*|--recursive)\s+(-\w+\s+)*(/|/\*|~|~/|~/\*|\$HOME|\$HOME/\*|/home|/etc|/usr|/var|/boot|/System|/Users)\s*$",
     "deletes the whole system or home"),
    (r"--no-preserve-root", "deletes the whole system"),
    (r":\(\)\s*\{\s*:\|:&\s*\};:", "fork bomb"),
    (r"chmod\s+(-\w+\s+)*-R\s+(0?777|a\+rwx)\s+/\s*$", "opens the whole system"),
    (r"chown\s+(-\w+\s+)*-R\s+\S+\s+/\s*$", "breaks the whole system"),
    (r"(mkfs\S*|wipefs)\s.*(/dev/(sda|nvme0n1|vda|disk0))\b", "erases the system disk"),
    (r"\bdd\s.*of=/dev/(sda|nvme0n1|vda|disk0|rdisk0)\b", "overwrites the system disk"),
    (r">\s*/dev/(sda|nvme0n1|disk0)\b", "overwrites the system disk"),
    (r"diskutil\s+(erase\w*|zeroDisk|secureErase)\s.*\bdisk0\b", "erases the system disk"),
    (r"\bmv\s+(/|~)\s+/dev/null", "destroys data"),
]

_CONFIRM_RE = [(re.compile(p), why) for p, why in CONFIRM_MARKERS]
_BLOCK_RE = [(re.compile(p), why) for p, why in HARD_BLOCK_MARKERS]


def confirm_reason(command):
    """Why `command` must be at least confirm, or None."""
    for rx, why in _CONFIRM_RE:
        if rx.search(command):
            return why
    return None


def block_reason(command):
    for rx, why in _BLOCK_RE:
        if rx.search(command):
            return why
    return None


def classify(command, declared="safe"):
    """Final label for a command: the stricter of the declared label and the policy."""
    if not command:
        return "blocked"
    if block_reason(command):
        return "blocked"
    if declared == "confirm" or confirm_reason(command):
        return "confirm"
    return declared
