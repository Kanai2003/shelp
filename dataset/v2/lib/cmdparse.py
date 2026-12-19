"""Light shell-command parsing: programs in a pipeline, a flag signature."""

import re
import shlex

WRAPPERS = {"sudo", "nohup", "time", "xargs", "env", "nice", "command", "exec", "watch", "timeout", "caffeinate"}
SUBCOMMAND_TOOLS = {"git", "docker", "npm", "pnpm", "yarn", "apt", "apt-get", "brew", "systemctl", "pip", "pip3",
                    "cargo", "go", "kubectl", "launchctl", "diskutil", "defaults", "tmutil", "networksetup",
                    "journalctl", "ufw", "snap", "rustup", "gh", "npx", "dpkg", "ip", "hdiutil", "security",
                    "softwareupdate", "pmset", "nmcli", "timedatectl", "hostnamectl", "loginctl", "pkgutil",
                    "xcrun", "xcode-select", "openssl", "gpg", "uv", "poetry", "conda", "make", "compose",
                    "docker-compose", "service", "ssh-keygen", "tmux", "screen", "python3", "python", "node"}
BUILTINS = {"cd", "source", "export", "alias", "unalias", "history", "jobs", "fg", "bg", "set", "unset", "for",
            "while", "if", "then", "do", "done", "fi", "deactivate", "printf", "echo", "read", "type", "ulimit",
            "umask", "wait", "trap", "eval", ".", "exit", "pushd", "popd", "dirs", "hash", "true", "false",
            "test", "[", "[[", "shopt", "complete", "declare", "local", "let", "builtin", "disown", "suspend",
            "logout", "times", "caller", "getopts", "mapfile", "readarray", "kill", "command", "time", "until",
            "case", "esac", "select", "function", "return", "break", "continue", "shift", "nvm", "fc", "bind",
            "help", "enable", "compgen", "{", "}", "(", ")", "!", "elif", "else", "in", "setopt", "unsetopt",
            "autoload", "bindkey", "print", "rehash", "where", "whence", "zle", "noglob", "functions", "which"}

_SPLIT = re.compile(r"\|\||&&|[;|&]|\$\(|`|\(|\)")


def segments(cmd):
    return [s.strip() for s in _SPLIT.split(cmd) if s.strip()]


def _tokens(seg):
    try:
        return shlex.split(seg, comments=False)
    except ValueError:
        return seg.split()


def programs(cmd):
    """Programs invoked anywhere in the command (wrappers skipped, but kept too)."""
    out = []
    for seg in segments(cmd):
        toks = _tokens(seg)
        while toks:
            t = toks[0]
            if "=" in t and not t.startswith("-") and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
                toks = toks[1:]
                continue
            if t in WRAPPERS:
                out.append(t)
                toks = toks[1:]
                while toks and toks[0].startswith("-"):
                    toks = toks[1:]
                    if out[-1] in ("timeout", "watch", "nice") and toks and re.match(r"^[\d.]+[smhd]?$", toks[0]):
                        toks = toks[1:]
                if out[-1] == "timeout" and toks and re.match(r"^[\d.]+[smhd]?$", toks[0]):
                    toks = toks[1:]
                continue
            break
        if toks and re.match(r"^[A-Za-z_./~][\w.+\-/~]*$", toks[0]):
            out.append(toks[0])
    return out


def first_program(cmd):
    progs = [p for p in programs(cmd) if p not in WRAPPERS]
    return progs[0] if progs else ""


def head(cmd):
    """'git stash' / 'docker compose' / 'tar' style head of the first segment."""
    segs = segments(cmd)
    if not segs:
        return ""
    toks = _tokens(segs[0])
    while toks and (toks[0] in WRAPPERS or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[0])):
        toks = toks[1:]
        while toks and toks[0].startswith("-"):
            toks = toks[1:]
    if not toks:
        return ""
    prog = toks[0].split("/")[-1]
    if prog in SUBCOMMAND_TOOLS:
        rest = [t for t in toks[1:] if not t.startswith("-")]
        if rest and re.match(r"^[a-z][a-z0-9-]*$", rest[0]):
            if prog in ("python3", "python") and toks[1:2] == ["-m"] and len(toks) > 2:
                return f"{prog} -m {toks[2]}"
            if prog in ("python3", "python", "node", "make"):
                return prog
            return f"{prog} {rest[0]}"
    return prog


def signature(cmd):
    """(head, sorted flags) of every segment: equal signatures = near-identical commands."""
    sig = []
    for seg in segments(cmd):
        toks = _tokens(seg)
        if not toks:
            continue
        flags = sorted({t.split("=")[0] for t in toks[1:] if t.startswith("-")})
        sig.append((head(seg), tuple(flags)))
    return tuple(sig)
