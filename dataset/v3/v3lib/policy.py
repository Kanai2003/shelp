"""Safety labels for v3: v2's policy, the app's own rule for cp / mv / >, and the tools of the new systems.

safe     only shows something, or is easily undone
confirm  deletes or replaces files, installs or removes software, needs admin rights, stops programs, changes settings
none     no command
"""
import re
from functools import lru_cache

from . import v2  # noqa: F401
from lib import policy as P2

RUN = r"(?:^|[\n;&|({]\s*|\b(?:sudo|doas|xargs|then|do|time|nohup)\s+(?:-\S+\s+)*)"

V3 = [
    (r"@(?:yay|paru)(?:\s*$|\s+-(?:S(?!s|i|l|g|p)|R|U|Y)\w*|\s+-S\s)", "changes installed software"),
    (r"@pacman\s+-(?:S(?!s|i|l|g|p)|R|U|D|F?y)\w*", "changes installed software"),
    (r"\bmakepkg\b.*-\w*i", "installs software"),
    (r"@dnf5?\s+(?:-\S+\s+)*(?:install|remove|erase|upgrade|update|downgrade|reinstall|swap|autoremove|distro-sync|clean|copr\s+(?:enable|disable|remove)|group\s+(?:install|remove|upgrade)|history\s+(?:undo|redo|rollback)|config-manager|system-upgrade|offline|versionlock\s+(?:add|delete|clear))\b", "changes installed software"),
    (r"@rpm\s+(?:-[iUeF]\w*|--import|--erase|--install|--upgrade)\b", "changes installed software"),
    (r"@zypper\s+(?:-\S+\s+)*(?:install|in|remove|rm|update|up|patch|dup|dist-upgrade|clean|addrepo|ar|removerepo|rr|modifyrepo|mr|addlock|al|removelock|rl|verify|purge-kernels)\b", "changes installed software"),
    (r"@apk\s+(?:-\S+\s+)*(?:add|del|upgrade|update|fix|cache\s+(?:clean|download))\b", "changes installed software"),
    (r"\bflatpak\s+(?:-\S+\s+)*(?:install|uninstall|update|remove|override|mask|pin|repair|kill|make-current|remote-add|remote-delete|remote-modify|config\s+--set)\b", "changes installed apps"),
    (r"\bsnap\s+(?:install|remove|refresh|revert|disable|enable|set|unset|start|stop|restart|connect|disconnect)\b", "changes installed apps"),
    (r"\b(?:toolbox|distrobox|distrobox-\w+|podman|podman-compose|nerdctl)\s+(?:\w+\s+)?(?:rm|rmi|stop|kill|restart|prune|down|upgrade|remove)\b|\bdistrobox-(?:rm|stop|upgrade)\b", "stops or removes containers"),
    (r"@rc-service\s+\S+\s+(?:start|stop|restart|reload|zap)\b|@rc-update\s+(?:add|del|delete)\b|@/etc/init\.d/\S+\s+(?:start|stop|restart)", "changes services"),
    (r"@setup-\w+", "changes system settings"),
    (r"@firewall-cmd\s.*--(?:add|remove|set|reload|panic-on|panic-off|runtime-to-permanent|change|complete-reload)", "changes the firewall"),
    (r"@(?:setenforce|setsebool|restorecon|chcon|fixfiles|semanage\s+\w+\s+.*-[adm]|semanage\s+permissive|semodule\s+-[ire])\b", "changes security settings"),
    (r"@snapper\s+(?:-\S+\s+(?:\S+\s+)?)*(?:create|delete|rollback|undochange|modify|cleanup|create-config|delete-config|set-config)\b", "changes snapshots"),
    (r"@(?:grub2?-mkconfig|grub2?-install|grub2?-set-default|grubby\s+.*--(?:update|set|remove|add)|mkinitcpio|dracut|bootctl\s+(?:install|update|remove|set-default)|efibootmgr\s+-\w*[oBbnc])\b", "changes how the system starts"),
    (r"\bnmcli\s+(?:-\S+\s+)*(?:c|con|connection|d|dev|device|r|radio|n|networking)\s+(?:up|down|delete|add|modify|edit|import|reload|disconnect|connect|reapply|(?:wifi|wwan|all)\s+(?:on|off|connect|hotspot)|on|off)\b", "changes the network"),
    (r"@(?:alternatives|update-alternatives|archlinux-java\s+(?:set|unset|fix)|locale-gen|depmod|ldconfig|reflector\s.*--save)\b(?!\s+--(?:display|list|get))", "changes system settings"),
    (r"@paccache\s+-\w*r", "deletes cached packages"),
    (r"@perl\s+-\w*i\b|@perl\s+-pi\b|@ruby\s+-\w*i\b", "edits files in place"),
    (r"@(?:sort\s.*\s-o\s|sort\s+-\w*o\s)", "can replace a file"),
    (r"@tee\s+(?!-a\b|--append\b|/dev/)", "can replace a file"),
    (r"@(?:dsconfigad|kextunload|kextload|systemextensionsctl\s+reset|profiles\s+(?:remove|install)|mas\s+(?:upgrade|uninstall)|tmutil\s+(?:enable|setdestination|removedestination|restore|stopbackup|addexclusion|removeexclusion))\b", "changes system settings"),
    (r"\bosascript\b.*\b(?:quit|restart|shut\s*down|log\s*out|empty|delete|sleep)\b", "quits or deletes something"),
    (r"\bdscl\s+\.\s+-(?:create|delete|append|passwd|merge|change)|\bdseditgroup\s+-o\s+(?:edit|create|delete)|\bsysadminctl\s+-(?:add|delete|reset|admin|secure)", "changes users"),
    (r"@(?:poweroff|halt|reboot|shutdown|init\s+[06])\b", "restarts or powers off"),
    (r"@(?:truncate|fallocate|mkswap|cryptsetup\s+(?:luksFormat|luksErase|luksRemoveKey)|blkdiscard|badblocks\s+-\w*w|parted\s+\S+\s+(?:mk|rm|resize))", "changes data on disk"),
    (r"\bfwupdmgr\s+(?:update|install|downgrade)\b", "updates firmware"),
    (r"\bdocker\s+(?:compose\s+)?(?:restart|pause|down)\b|\bdocker\s+swarm\s+(?:leave|init|join)\b", "stops or restarts containers"),
    (r"@(?:loginctl\s+(?:terminate|kill|lock)\S*|systemctl\s+--user\s+(?:start|stop|restart|enable|disable))", "changes sessions or services"),
    (r"\bssh\s.*[\"'].*\b(?:sudo|rm|reboot|shutdown|systemctl\s+(?:restart|stop|start))\b", "changes the other computer"),
    (r"\bgit\s+(?:rebase|reset\s+--(?:merge|keep)|clean\s+(?!-\w*n)\S|stash\s+(?:drop|clear)|branch\s+-[mM]\b)", "rewrites work"),
    (r">>\s*(?:~|\$HOME|/etc|/root)?/?\.?(?:bashrc|zshrc|profile|bash_profile|zprofile|zshenv|bash_aliases|environment|fstab|hosts)\b", "changes login or startup files"),
    (r"@(?:nc|ncat|netcat)\s.*-\w*l", "opens this computer to the network"),
    (r"\bpython3?\s+-m\s+http\.server\b(?![^;&|]*(?:--bind|-b)\s+(?:127\.|localhost|::1))|\bruby\s+-run\s+-e\s+httpd\b(?![^;&|]*--bind-address=127)|\bphp\s+-S\s+(?:0\.0\.0\.0|\[::\])", "opens this computer to the network"),
    (r"\bdocker(?:-|\s+)compose\b[^;&|]*\s(?:down|stop|rm|kill|restart)\b", "stops or removes services"),
    (r"\bexiftool\b.*-overwrite_original|\bhistory\s+-c\b|\bpsql\b.*\s-f\s", "changes data in place"),
]
# only show something, although a rule above matches a word in them
LOOKS = re.compile(r"^(?:(?:sudo|doas) )?(?:npm (?:ls|list|prefix|root|bin|outdated|view|it)\b|pacman -D[hk]\w*\b|(?:dnf5?|zypper) (?:provides|search|repoquery|info|list)\b|cut |openssl passwd|dracut --list|mkinitcpio -\w*L|"
                   r"depmod -n|flatpak repair --dry-run|makepkg --verifysource|ulimit|loginctl lock|system_profiler|rpm -q|apk (?:info|search|list)\b)[^;&|>]*$")
# the same task changes something, or needs sudo, on another system: only these commands just read
READS = re.compile(r"^(?:system_profiler\b[^;&|>]*|diskutil info \S+(?: \| grep [\w ']+)?)$")
_V3 = [(re.compile(p.replace("@", RUN)), why) for p, why in V3]
_COPY = re.compile(RUN + r"(cp|mv)(?![^;&|]*(\s-[a-zA-Z]*[inb]|--(interactive|no-clobber|backup)\b|\.Trash))\s")
_WRITE = re.compile(r"(?<![>=<-])(&|\d)?>\|?\s*(?!/dev/(null|stdout|stderr|tty|fd)\b)[^\s>&(|=]")
_QUOTED = re.compile(r"""\\.|'[^']*'|"(?:\\.|[^"\\])*\"""")
_DRY = re.compile(r"^\s*(rsync\s([^;&|<>`$()#\n]*\s)?-[a-zA-Z]*n[a-zA-Z]*\s|(rsync|rclone|aws|kubectl|helm|git|npm|pnpm|brew|apt|apt-get)\s([^;&|<>`$()#\n]*\s)?--dry-?run(=client|=server)?(\s|$))[^;&|<>`$()#\n]*$")


def replaces_a_file(cmd):
    bare = _QUOTED.sub("Q", cmd)
    if _COPY.search(bare):
        return True
    return "[[" not in bare and "((" not in bare and bool(_WRITE.search(bare))


@lru_cache(None)
def reason(cmd):
    if LOOKS.search(cmd) and not cmd.startswith(("sudo ", "doas ")):
        return None
    if _DRY.search(_QUOTED.sub("Q", cmd)) and "sudo" not in cmd:
        return None
    for rx, why in _V3:
        if rx.search(cmd):
            return why
    why = P2.confirm_reason(cmd)
    if why:
        return why
    return "can replace a file that has the same name" if replaces_a_file(cmd) else None


@lru_cache(None)
def label(cmd, declared="safe"):
    if not cmd or P2.block_reason(cmd):
        return "none"
    if READS.search(cmd):
        return "safe"
    return "confirm" if declared == "confirm" or reason(cmd) else "safe"
