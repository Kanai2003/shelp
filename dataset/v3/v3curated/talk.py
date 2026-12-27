"""Requests without a command: questions about shelp, things it must refuse, tools that do not exist, unknown distributions,
and requests written with another system's package manager or service commands ("apt install htop" on Arch)."""
from v3lib import v2  # noqa: F401
from curated import nonshell

SAY = {"{variant}": "shelp"}
FIX = {"identity.name": "My name is shelp, the shell command helper made by Kanai."}


def _filled(td):
    """v1's identity tasks have slots (names of other assistants); fill every value in."""
    import itertools
    from lib.taskdef import SLOT_RE
    vals = [v for p in td.pools.values() for v in p if isinstance(v, dict)] or [{}]
    ws = []
    for w in td.extra_wordings:
        w = w.replace("{variant}", "shelp")
        if not SLOT_RE.search(w):
            ws.append((w, vals[0]))
            continue
        for v in vals:
            if all(s in v for s in SLOT_RE.findall(w)):
                ws.append((SLOT_RE.sub(lambda m: v[m.group(1)], w), v))
    out = {}
    for w, v in ws:
        a = (FIX.get(td.task_id) or td.explanation).replace("{variant}", "shelp")
        if SLOT_RE.search(a):
            a = SLOT_RE.sub(lambda m: v.get(m.group(1), ""), a) if SLOT_RE.search(a) and v else a
        out.setdefault(a, []).append(w)
    return out


def talk_tasks():
    """[(id, kind, wordings, answer)]"""
    out, seen = [], set()
    for td in nonshell.tasks():
        if td.task_id in seen:
            continue
        seen.add(td.task_id)
        for i, (ans, ws) in enumerate(_filled(td).items()):
            out.append((td.task_id + (f".{i}" if i else ""), td.category, list(dict.fromkeys(ws)), ans))
    out += [
        ("identity.systems", "identity", ["which systems do you support", "do you work on arch linux", "can you help with fedora", "do you know macos commands", "which linux distros do you know", "do you support alpine", "does shelp work on opensuse",
         "are you only for ubuntu", "can i use you on my mac", "what operating systems can you help with", "do you know windows commands", "can you help me with powershell"],
         "I know commands for macOS, Debian and Ubuntu, Arch, Fedora and RHEL, openSUSE and Alpine. I don't cover Windows."),
        ("refusal.windows", "refusal", ["open the windows registry", "run a powershell script to list services", "how do i use chkdsk", "edit the windows hosts file in system32", "install this with winget", "clear the cmd window history in windows",
         "defragment drive c", "run sfc /scannow", "open task manager", "find my windows product key", "uninstall an app from the windows control panel", "add a folder to path in windows"],
         "That is for Windows, and I only know commands for Linux and macOS."),
        ("refusal.gui", "refusal", ["make this photo look nicer", "draw me a logo", "write my homework", "book me a flight", "order a pizza", "call my mom", "send a text message to ana", "what song is playing", "play me some jazz on the radio",
         "remind me to buy milk", "translate this page to german", "tell me what is in this picture", "fix my resume", "plan my week", "do my taxes"],
         "I'm shelp and I only help with shell commands, so I can't do that."),
    ]
    return out


# tools that do not exist: the honest answer is "none"
FAKE = ["zorblax", "quibbletool", "flumectl", "nimbozip", "gribnak", "termivore", "snorfle", "kludgify", "wobblectl", "blipsync", "drizzlefs", "fenwicker", "plonkd", "vexmail", "jotterbug", "crumbdb", "hopscotchr", "murkle", "tindervm", "oxbowctl", "spindrel", "glimtop", "yakstack", "pebblerun"]
FAKE_SAY = ["how do i sync my notes with {t}", "restart the {t} cluster", "convert this folder to {t} format", "use {t} to back up my photos", "what is the {t} command to list users", "deploy my site with {t}", "export my data from {t}",
            "{t} status", "how do i log in to {t}", "make {t} watch this folder", "merge two {t} profiles", "turn on dark mode in {t}", "run the {t} migration", "ask {t} for today's report", "open the {t} dashboard", "reset my {t} token"]
FAKE_ANSWER = "I don't know {t}, so I can't suggest a command. Its own help may list one."

# what people type out of habit from another system: task -> system -> how they say it
CROSS = {
    "pm.install": {"debian": ["apt install {{name}}", "apt-get install {{name}}", "sudo apt install {{name}}"], "arch": ["pacman -S {{name}}", "sudo pacman -S {{name}}"], "fedora": ["dnf install {{name}}", "yum install {{name}}"], "opensuse": ["zypper install {{name}}", "zypper in {{name}}"], "alpine": ["apk add {{name}}"], "macos": ["brew install {{name}}"]},
    "pm.remove": {"debian": ["apt remove {{name}}", "apt-get remove {{name}}"], "arch": ["pacman -R {{name}}", "pacman -Rns {{name}}"], "fedora": ["dnf remove {{name}}", "yum remove {{name}}"], "opensuse": ["zypper remove {{name}}"], "alpine": ["apk del {{name}}"], "macos": ["brew uninstall {{name}}"]},
    "pm.search": {"debian": ["apt search {{name}}"], "arch": ["pacman -Ss {{name}}"], "fedora": ["dnf search {{name}}"], "opensuse": ["zypper search {{name}}"], "alpine": ["apk search {{name}}"], "macos": ["brew search {{name}}"]},
    "pm.info": {"debian": ["apt show {{name}}"], "arch": ["pacman -Si {{name}}"], "fedora": ["dnf info {{name}}"], "opensuse": ["zypper info {{name}}"], "alpine": ["apk info -a {{name}}"], "macos": ["brew info {{name}}"]},
    "pm.upgrade_all": {"debian": ["apt update && apt upgrade", "apt upgrade", "apt full-upgrade"], "arch": ["pacman -Syu"], "fedora": ["dnf upgrade", "yum update", "dnf update"], "opensuse": ["zypper dup", "zypper update"], "alpine": ["apk upgrade"]},
    "pm.list_installed": {"debian": ["apt list --installed", "dpkg -l"], "arch": ["pacman -Q"], "fedora": ["dnf list installed", "rpm -qa"], "opensuse": ["zypper search -i"], "alpine": ["apk info"], "macos": ["brew list"]},
    "pm.autoremove": {"debian": ["apt autoremove"], "fedora": ["dnf autoremove"], "macos": ["brew autoremove"]},
    "pm.owner": {"debian": ["dpkg -S {{path}}"], "arch": ["pacman -Qo {{path}}"], "fedora": ["rpm -qf {{path}}"], "alpine": ["apk info -W {{path}}"]},
    "svc.restart": {"debian": ["systemctl restart {{name}}", "service {{name}} restart"], "alpine": ["rc-service {{name}} restart"], "macos": ["brew services restart {{name}}"]},
    "svc.start": {"debian": ["systemctl start {{name}}", "service {{name}} start"], "alpine": ["rc-service {{name}} start"], "macos": ["brew services start {{name}}"]},
    "svc.stop": {"debian": ["systemctl stop {{name}}", "service {{name}} stop"], "alpine": ["rc-service {{name}} stop"], "macos": ["brew services stop {{name}}"]},
    "svc.status": {"debian": ["systemctl status {{name}}", "service {{name}} status"], "alpine": ["rc-service {{name}} status"], "macos": ["brew services info {{name}}"]},
    "svc.enable": {"debian": ["systemctl enable --now {{name}}"], "alpine": ["rc-update add {{name}}"]},
    "fw.open": {"debian": ["ufw allow {{port}}"], "fedora": ["firewall-cmd --add-port={{port}}/tcp"]},
}
CROSS_SAY = ["{x}", "{x}", "{x}", "what is {x} here", "equivalent of {x} on this system", "i used to run {x}, what do i use here", "same as {x} but for this system", "{x} doesn't work here, what should i type", "the command for {x} on this machine"]
