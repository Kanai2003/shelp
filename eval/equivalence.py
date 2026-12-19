#!/usr/bin/env python3
"""Is a predicted shell command equivalent to the expected one?

    from equivalence import equivalent
    ok, reason = equivalent("ls -al", "ls -la")                 # (True, "canonical")
    ok, reason = equivalent("find . -mtime -7", "find . -mtime +7")   # (False, "different")

Standalone on purpose: Python standard library only and no imports from this
repository, so the training notebook can vendor this one file.

Layers, tried in order (first hit wins, `reason` says which one):

  exact          identical after collapsing whitespace and dropping a trailing `;`
  normalized     identical as shell words: quoting style of literal words ('x' = "x" = x),
                 spacing around operators (`>out` = `> out`), comments
  sudo           identical once a plain `sudo` prefix is ignored on either side (reported
                 separately because it is not strictly the same command)
  canonical      identical after curated, semantics-preserving rewrites (see CANONICAL RULES)
  alternative:*  any of the above against one of the row's `alternatives`
  exec / exec-sorted
                 optional (ExecChecker): both commands run in a throwaway Docker container
                 with a fixture filesystem and print the same stdout (exec-sorted: same lines
                 in a different order). Only for commands made of allowlisted read-only
                 programs, safety "safe", os "debian".

CANONICAL RULES (each one chosen because it cannot change what the command does):
  * short flags of curated tools: bundling and order (`ls -la` = `ls -al` = `ls -l -a`),
    knowing which short flags take a value (`tar -czf x.tgz` is not reordered into `-cfz`)
  * long/short synonyms per tool (`--recursive` = `-r` for grep; `--human-readable` = `-h`
    for du/df; ...). GNU long options only count on debian (BSD tools on macOS lack them)
  * option-after-operand (`ls dir -l`) only on debian, where GNU getopt permutes
  * `-n5` = `-n 5` = `--lines=5`; `head -5` = `head -n 5`; `head f` = `head -n 10 f`
  * `./x` = `x` for file operands of curated file tools (never for the program itself)
  * find: implicit vs explicit `-a`, order of side-effect-free tests between actions,
    trailing default `-print`, `find` = `find .` (GNU only); numbers keep their sign
    (`-mtime +7` != `-mtime -7`). Anything with -o / ! / ( ) is compared without reordering
  * grep -r with no path searches `.` (GNU only)
  * signals: `kill -9` = `kill -KILL` = `kill -SIGKILL` = `kill -s KILL`; `kill PID` = `kill -TERM PID`
  * `cat F | cmd` = `cmd < F` (any cmd); `cmd < F` = `cmd F` for filters whose output does
    not change when given a file name (grep without -l/-L/-H/-r, head, tail, sort, cut, sed, awk)
  * `cd D; cmd` = `cd D && cmd`; `git -C D sub` = `cd D && git sub`
  * `git diff --staged` = `--cached`; `git checkout -b X` = `git switch -c X`
  * `apt-get {install,remove,purge,update,autoremove}` = `apt ...`; `docker-compose` = `docker compose`;
    `docker container ls` = `docker ps`; `systemctl ... nginx.service` = `nginx`
  * `~` = `$HOME`, `${HOME}` = `$HOME`, and "$VAR" = $VAR (word splitting ignored)

Deliberately NOT equivalent (precision over recall): different tools doing the same job
(`ss` vs `lsof`, `ps aux | grep x` vs `pgrep x`), `> f` vs `>> f`, added flags such as
`-delete`, `-y`, `-f`, different paths/ports/names, `+N` vs `-N`, `*.txt` vs '*.txt'
(glob vs literal).
"""

from __future__ import annotations

import re
import subprocess
import time

__all__ = ["equivalent", "canonical", "normalize_ws", "ExecChecker", "exec_eligible"]

HOME = "\x01$HOME"   # canonical spelling of ~ / $HOME / ${HOME}
ACTIVE = "\x01"      # marks a character with shell meaning (expansion, glob) in a canonical word


# ---------------------------------------------------------------------------
# lexer: shell words with quote information, and operators
# ---------------------------------------------------------------------------

OPERATORS = ["&>>", "<<<", "&&", "||", ";;", "|&", ">>", "<<", "&>", ">&", "<&", ">|", "|", ";", "&", "<", ">", "(", ")"]
REDIRECTS = {">", ">>", "<", "&>", "&>>", ">&", "<&", ">|", "<<<", "<<"}


class Word:
    __slots__ = ("canon", "raw", "literal")

    def __init__(self, canon, raw, literal):
        self.canon, self.raw, self.literal = canon, raw, literal

    @property
    def value(self):
        """The word as the program sees it (only meaningful when literal)."""
        return self.canon

    def __repr__(self):
        return f"W({self.canon!r})"


class Op:
    __slots__ = ("op",)

    def __init__(self, op):
        self.op = op

    def __repr__(self):
        return f"Op({self.op})"


class LexError(ValueError):
    pass


def _read_balanced(s, i, open_c, close_c):
    """s[i] is just after the opening char. Returns index just after the matching close."""
    depth, n = 1, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "'":
            j = s.find("'", i + 1)
            if j < 0:
                raise LexError("unterminated quote")
            i = j + 1
            continue
        if c == '"':
            i = _skip_dquote(s, i + 1)
            continue
        if c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise LexError("unbalanced " + open_c)


def _skip_dquote(s, i):
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == '"':
            return i + 1
        if c == "$" and i + 1 < n and s[i + 1] == "(":
            i = _read_balanced(s, i + 2, "(", ")")
            continue
        i += 1
    raise LexError("unterminated double quote")


def _dollar(s, i):
    """s[i] == '$'. Returns (canonical text, next index)."""
    n = len(s)
    if i + 1 < n and s[i + 1] == "(":
        j = _read_balanced(s, i + 2, "(", ")")
        inner = " ".join(s[i + 2:j - 1].split())
        return ACTIVE + "$(" + inner + ")", j
    if i + 1 < n and s[i + 1] == "{":
        j = _read_balanced(s, i + 2, "{", "}")
        inner = s[i + 2:j - 1]
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", inner):
            return ACTIVE + "$" + inner + ("" if j >= n or not re.match(r"[A-Za-z0-9_]", s[j]) else "\x02"), j
        return ACTIVE + "${" + inner + "}", j
    m = re.match(r"\$([A-Za-z_][A-Za-z0-9_]*|[0-9?#@*!$-])", s[i:])
    if m:
        return ACTIVE + m.group(0), i + len(m.group(0))
    return "$", i + 1  # lone $ is literal


def lex(s):
    """Split a command line into Word and Op tokens. Raises LexError on unbalanced quotes."""
    toks, n, i = [], len(s), 0
    buf, raw_start, literal, in_word = [], 0, True, False

    def end_word(j):
        nonlocal buf, literal, in_word
        if in_word:
            canon = "".join(buf)
            if canon == ACTIVE + "{" + ACTIVE + "}":  # find -exec ... {} : not brace expansion
                canon, lit = "{}", True
            else:
                lit = literal
            toks.append(Word(canon, s[raw_start:j], lit))
        buf, literal, in_word = [], True, False

    def start(j):
        nonlocal raw_start, in_word
        if not in_word:
            raw_start, in_word = j, True

    while i < n:
        c = s[i]
        if c in " \t\n":
            end_word(i)
            i += 1
            continue
        if c == "#" and not in_word:
            break  # comment
        if c in "|&;<>()":
            # fd number right before a redirect: 2> 2>> 2>&
            if in_word and c in "<>" and buf and all(ch.isdigit() for ch in buf) and literal:
                fd = "".join(buf)
                buf, in_word = [], False
                op = next(o for o in OPERATORS if s.startswith(o, i))
                toks.append(Op(fd + op))
                i += len(op)
                continue
            end_word(i)
            op = next(o for o in OPERATORS if s.startswith(o, i))
            toks.append(Op(op))
            i += len(op)
            continue
        start(i)
        if c == "\\":
            if i + 1 < n:
                if s[i + 1] != "\n":
                    buf.append(s[i + 1])
            i += 2
            continue
        if c == "'":
            j = s.find("'", i + 1)
            if j < 0:
                raise LexError("unterminated single quote")
            buf.append(s[i + 1:j])
            i = j + 1
            continue
        if c == '"':
            j = i + 1
            while True:
                if j >= n:
                    raise LexError("unterminated double quote")
                d = s[j]
                if d == '"':
                    j += 1
                    break
                if d == "\\" and j + 1 < n and s[j + 1] in '$`"\\\n':
                    buf.append(s[j + 1])
                    j += 2
                    continue
                if d == "$":
                    t, j = _dollar(s, j)
                    if t.startswith(ACTIVE):
                        literal = False
                    buf.append(t)
                    continue
                if d == "`":
                    k = s.find("`", j + 1)
                    if k < 0:
                        raise LexError("unterminated backtick")
                    buf.append(ACTIVE + "$(" + " ".join(s[j + 1:k].split()) + ")")
                    literal = False
                    j = k + 1
                    continue
                buf.append(d)
                j += 1
            i = j
            continue
        if c == "$":
            t, i = _dollar(s, i)
            if t.startswith(ACTIVE):
                literal = False
            buf.append(t)
            continue
        if c == "`":
            k = s.find("`", i + 1)
            if k < 0:
                raise LexError("unterminated backtick")
            buf.append(ACTIVE + "$(" + " ".join(s[i + 1:k].split()) + ")")
            literal = False
            i = k + 1
            continue
        if c == "~" and not buf and (i + 1 >= n or s[i + 1] in "/ \t;|&)"):
            buf.append(HOME)
            literal = False
            i += 1
            continue
        if c in "*?[{}":
            buf.append(ACTIVE + c)
            literal = False
            i += 1
            continue
        buf.append(c)
        i += 1
    end_word(n)
    # ${HOME}x marker cleanup: "\x02" only kept the identifier boundary, drop it
    for t in toks:
        if isinstance(t, Word) and "\x02" in t.canon:
            t.canon = t.canon.replace("\x02", "")
    return toks


# ---------------------------------------------------------------------------
# structure: list of (pipeline, connector); pipeline = list of simple commands
# ---------------------------------------------------------------------------

class Cmd:
    __slots__ = ("assigns", "argv", "redirs")

    def __init__(self):
        self.assigns, self.argv, self.redirs = [], [], []

    def key(self):
        return (tuple(self.assigns), tuple(self.argv), tuple(self.redirs))

    def copy(self):
        c = Cmd()
        c.assigns, c.argv, c.redirs = list(self.assigns), list(self.argv), list(self.redirs)
        return c


def parse(s):
    """Returns [(pipeline: [Cmd], connector: str)] or None if the line has subshells/groups
    or is malformed. Words in Cmd.argv are canonical strings; Cmd.redirs = [(op, target)]."""
    toks = lex(s)
    chain, pipeline, cmd = [], [], Cmd()
    i = 0
    while i < len(toks):
        t = toks[i]
        if isinstance(t, Op):
            op = t.op
            base = op.lstrip("0123456789")
            if base in REDIRECTS:
                if base in (">&", "<&") and i + 1 < len(toks) and isinstance(toks[i + 1], Word):
                    cmd.redirs.append((op, toks[i + 1].canon))
                    i += 2
                    continue
                if base == "<<":
                    return None  # heredocs: no structure
                if i + 1 >= len(toks) or not isinstance(toks[i + 1], Word):
                    return None
                cmd.redirs.append((op, _strip_dot_slash(toks[i + 1].canon)))
                i += 2
                continue
            if op in ("(", ")", ";;"):
                return None
            if op in ("|", "|&"):
                if not (cmd.argv or cmd.assigns):
                    return None
                pipeline.append(cmd)
                cmd = Cmd()
                i += 1
                continue
            # && || ; &
            if cmd.argv or cmd.assigns or cmd.redirs:
                pipeline.append(cmd)
            if not pipeline:
                return None
            chain.append((pipeline, op))
            pipeline, cmd = [], Cmd()
            i += 1
            continue
        if not cmd.argv and t.literal and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", t.canon, re.S):
            cmd.assigns.append(t.canon)
        elif not cmd.argv and not t.literal and re.match(r"[A-Za-z_][A-Za-z0-9_]*=", t.canon):
            cmd.assigns.append(t.canon)
        else:
            cmd.argv.append(t)
        i += 1
    if cmd.argv or cmd.assigns or cmd.redirs:
        pipeline.append(cmd)
    if pipeline:
        chain.append((pipeline, ""))
    # trailing ';' is noise
    if chain and chain[-1][1] == ";":
        chain[-1] = (chain[-1][0], "")
    for pl, _ in chain:
        for c in pl:
            c.argv = [w.canon if not isinstance(w, str) else w for w in c.argv]
    return chain


def _strip_dot_slash(w):
    if w.startswith("./") and len(w) > 2 and not w[2:].startswith(("-", "/")):
        return w[2:]
    return w


def chain_key(chain):
    return tuple((tuple(c.key() for c in pl), conn) for pl, conn in chain)


# ---------------------------------------------------------------------------
# curated option specs
# ---------------------------------------------------------------------------

class Spec:
    def __init__(self, args="", bools=None, longs=None, long_args=None, aliases=None,
                 permute="gnu", paths=True, pattern_first=False, gnu_longs=True, gnu_aliases=None):
        self.args = set(args)            # short options that take a value
        self.bools = None if bools is None else set(bools)  # None: any other letter is boolean
        self.longs = longs or {}         # long name -> short letter (boolean)
        self.long_args = long_args or {}  # long name -> short letter (takes value)
        self.aliases = aliases or {}     # short letter -> canonical short letter
        self.permute = permute           # "gnu": options after operands on debian; "always"; "never"
        self.paths = paths               # strip ./ from operands
        self.pattern_first = pattern_first
        self.gnu_longs = gnu_longs       # long synonyms only on debian
        self.gnu_aliases = gnu_aliases or {}  # like aliases, but only on debian (GNU coreutils)


SPECS = {
    "ls": Spec(args="ITw", longs={"all": "a", "almost-all": "A", "human-readable": "h", "recursive": "R",
                                  "reverse": "r", "directory": "d", "size": "s", "inode": "i",
                                  "classify": "F", "dereference": "L", "numeric-uid-gid": "n"},
               long_args={"ignore": "I", "tabsize": "T", "width": "w"}),
    "grep": Spec(args="efmABCdD", bools="rRnivclLwxEFGPoqsHhbzZaUIT",
                 longs={"recursive": "r", "dereference-recursive": "R", "line-number": "n", "ignore-case": "i",
                        "invert-match": "v", "count": "c", "files-with-matches": "l",
                        "files-without-match": "L", "word-regexp": "w", "line-regexp": "x",
                        "extended-regexp": "E", "fixed-strings": "F", "basic-regexp": "G", "perl-regexp": "P",
                        "only-matching": "o", "quiet": "q", "silent": "q", "no-messages": "s",
                        "with-filename": "H", "no-filename": "h", "byte-offset": "b", "text": "a"},
                 long_args={"regexp": "e", "file": "f", "max-count": "m", "after-context": "A",
                            "before-context": "B", "context": "C"}, pattern_first=True),
    "du": Spec(args="dBt", bools="hsacxkmLPHl0bD",
               longs={"human-readable": "h", "summarize": "s", "all": "a", "total": "c",
                      "one-file-system": "x", "dereference": "L"},
               long_args={"max-depth": "d", "block-size": "B", "threshold": "t"}),
    "df": Spec(args="BtxF", bools="hHailkPTm",
               longs={"human-readable": "h", "si": "H", "all": "a", "inodes": "i", "local": "l",
                      "portability": "P", "print-type": "T"},
               long_args={"block-size": "B", "type": "t", "exclude-type": "x"}),
    "rm": Spec(bools="rRfivdIP", aliases={"R": "r"},
               longs={"recursive": "r", "force": "f", "verbose": "v", "dir": "d"}),
    "cp": Spec(args="St", bools="rRfivnpaPLHlsuxT", gnu_aliases={"r": "R"},
               longs={"recursive": "R", "force": "f", "interactive": "i", "verbose": "v",
                      "no-clobber": "n", "archive": "a", "update": "u"},
               long_args={"suffix": "S", "target-directory": "t"}),
    "mv": Spec(args="St", bools="finvuT",
               longs={"force": "f", "interactive": "i", "no-clobber": "n", "verbose": "v", "update": "u"},
               long_args={"suffix": "S", "target-directory": "t"}),
    "mkdir": Spec(args="m", bools="pv", longs={"parents": "p", "verbose": "v"}, long_args={"mode": "m"}),
    "rmdir": Spec(bools="pv", longs={"parents": "p", "verbose": "v"}),
    "wc": Spec(bools="lwcmL", longs={"lines": "l", "words": "w", "bytes": "c", "chars": "m",
                                      "max-line-length": "L"}),
    "head": Spec(args="nc", bools="qvz", longs={"quiet": "q", "silent": "q", "verbose": "v"},
                 long_args={"lines": "n", "bytes": "c"}),
    "tail": Spec(args="ncsb", bools="fFqvrz", longs={"quiet": "q", "silent": "q", "verbose": "v"},
                 long_args={"lines": "n", "bytes": "c", "sleep-interval": "s"}),
    "sort": Spec(args="kotST", bools="rnhufbdgiMRVsczm",
                 longs={"reverse": "r", "numeric-sort": "n", "human-numeric-sort": "h", "unique": "u",
                        "ignore-case": "f", "ignore-leading-blanks": "b", "general-numeric-sort": "g",
                        "month-sort": "M", "version-sort": "V", "stable": "s", "random-sort": "R"},
                 long_args={"key": "k", "output": "o", "field-separator": "t", "buffer-size": "S",
                            "temporary-directory": "T"}),
    "uniq": Spec(args="fsw", bools="cdDuiz", longs={"count": "c", "repeated": "d", "unique": "u",
                                                    "ignore-case": "i"},
                 long_args={"skip-fields": "f", "skip-chars": "s", "check-chars": "w"}),
    "cut": Spec(args="dfcb", bools="sn", longs={"only-delimited": "s"},
                long_args={"delimiter": "d", "fields": "f", "characters": "c", "bytes": "b"}),
    "cat": Spec(bools="nbsAEvTeut", longs={"number": "n", "number-nonblank": "b", "squeeze-blank": "s",
                                           "show-all": "A"}),
    "chown": Spec(bools="RvfchHLP", longs={"recursive": "R", "verbose": "v"}),
    "ln": Spec(args="St", bools="sfnvirLPT", longs={"symbolic": "s", "force": "f", "verbose": "v",
                                                    "no-dereference": "n"}),
    "free": Spec(args="sc", bools="hbkmgtlwv", longs={"human": "h", "wide": "w", "total": "t"}),
    "uname": Spec(bools="asnrvmpio", longs={"all": "a", "kernel-name": "s", "nodename": "n",
                                             "kernel-release": "r", "kernel-version": "v", "machine": "m",
                                             "processor": "p", "operating-system": "o"}),
    "ss": Spec(args="fAFND", bools="hHnralmpiK46twuxSs0eOEZz", paths=False,
               longs={"listening": "l", "tcp": "t", "udp": "u", "numeric": "n", "processes": "p",
                      "all": "a", "summary": "s"}),
    "netstat": Spec(bools="tulnpaerWsiv46c", paths=False,
                    longs={"tcp": "t", "udp": "u", "listening": "l", "numeric": "n", "programs": "p",
                           "all": "a"}),
    "pgrep": Spec(args="uUgGPstFd", bools="flaxinocvwA", paths=False,
                  longs={"full": "f", "list-name": "l", "list-full": "a", "exact": "x", "ignore-case": "i",
                         "newest": "n", "oldest": "o", "count": "c", "inverse": "v"},
                  long_args={"euid": "u", "uid": "U", "parent": "P", "delimiter": "d"}),
    "rsync": Spec(args="efBTM", bools="avzhPrnlptgoDuciqHAXSWxRbLkK", paths=False, permute="always",
                  longs={"archive": "a", "verbose": "v", "compress": "z", "human-readable": "h",
                         "recursive": "r", "dry-run": "n", "update": "u", "checksum": "c"},
                  long_args={"rsh": "e"}, gnu_longs=False),
    "curl": Spec(args="AbcCdDeEFHKmoPQrtTuUwxXyYz", bools="sSLIifOkv46gGjJlnNpqRBZ0123#",
                 paths=False, permute="always", gnu_longs=False,
                 longs={"silent": "s", "show-error": "S", "location": "L", "head": "I", "include": "i",
                        "fail": "f", "remote-name": "O", "insecure": "k", "verbose": "v"},
                 long_args={"output": "o", "request": "X", "header": "H", "data": "d", "user": "u",
                            "user-agent": "A", "write-out": "w", "max-time": "m", "form": "F",
                            "upload-file": "T", "cookie": "b", "cookie-jar": "c", "referer": "e"}),
    "ping": Spec(args="ciIstwWplmSM", bools="nqvfaADOdLR46", paths=False, gnu_longs=False),
    "tar": Spec(args="fCbTXKNg", bools="cxtrudzjJvpPhkmOSWaB", paths=True,
                longs={"create": "c", "extract": "x", "get": "x", "list": "t", "append": "r", "update": "u",
                       "gzip": "z", "gunzip": "z", "bzip2": "j", "xz": "J", "verbose": "v",
                       "preserve-permissions": "p"},
                long_args={"file": "f", "directory": "C", "files-from": "T", "exclude-from": "X"}),
    "zip": Spec(args="bnxit", bools="rqvjmuTFDy0123456789", paths=True, permute="never", gnu_longs=False,
                longs={"recurse-paths": "r", "quiet": "q", "junk-paths": "j", "move": "m", "symlinks": "y"}),
    "chmod": None,  # handled in canonical(): modes like -x look like flags
}
# head/tail: -5 means -n 5
NUMERIC_N = {"head", "tail"}
# filters where `cmd < F` == `cmd F` when cmd has no operands
STDIN_FILE_OK = {"grep", "head", "tail", "sort", "cut", "sed", "awk", "uniq"}


def _getopt(prog, args, spec, os_name):
    """Parse args per spec. Returns (bools frozenset, opts tuple, operands tuple, extra) or None."""
    bools, opts, operands = set(), [], []
    permute = spec.permute == "always" or (spec.permute == "gnu" and os_name == "debian")
    longs_ok = os_name == "debian" or not spec.gnu_longs
    aliases = dict(spec.aliases, **(spec.gnu_aliases if os_name == "debian" else {}))
    i, n = 0, len(args)
    only_operands = False
    while i < n:
        a = args[i]
        literal = ACTIVE not in a
        if only_operands or not literal or a == "-" or not a.startswith("-"):
            operands.append(a)
            if not permute:
                only_operands = True
            i += 1
            continue
        if a == "--":
            only_operands = True
            i += 1
            continue
        if a.startswith("--"):
            name, eq, val = a[2:].partition("=")
            if name in spec.longs and longs_ok and not eq:
                bools.add(aliases.get(spec.longs[name], spec.longs[name]))
            elif name in spec.long_args and longs_ok:
                if not eq:
                    if i + 1 >= n:
                        return None
                    i += 1
                    val = args[i]
                opts.append((spec.long_args[name], val))
            else:
                opts.append(("--" + name, val if eq else None))
            i += 1
            continue
        if prog in NUMERIC_N and re.fullmatch(r"-\d+", a):
            opts.append(("n", a[1:]))
            i += 1
            continue
        # short bundle
        j = 1
        while j < len(a):
            ch = a[j]
            if ch in spec.args:
                val = a[j + 1:]
                if not val:
                    if i + 1 >= n:
                        return None
                    i += 1
                    val = args[i]
                opts.append((ch, val))
                break
            if spec.bools is not None and ch not in spec.bools:
                return None  # unknown letter: don't guess
            bools.add(aliases.get(ch, ch))
            j += 1
        i += 1
    if spec.paths:
        start = 0
        if spec.pattern_first and not any(o[0] in ("e", "f") for o in opts) and operands:
            start = 1
        operands = operands[:start] + [_strip_dot_slash(o) for o in operands[start:]]
    # stable sort by option name: the relative order of repeated options (sort -k, -H) is kept
    opts.sort(key=lambda o: o[0])
    return frozenset(bools), tuple(opts), tuple(operands)


SIGNALS = {"1": "HUP", "2": "INT", "3": "QUIT", "6": "ABRT", "9": "KILL", "14": "ALRM", "15": "TERM"}


def _signal(tok):
    t = tok.upper()
    if t.startswith("SIG"):
        t = t[3:]
    t = SIGNALS.get(t, t)
    return t if re.fullmatch(r"[A-Z0-9]+", t) else None


def _canon_kill(prog, args, os_name):
    sig, rest = None, list(args)
    if rest and ACTIVE not in rest[0]:
        a = rest[0]
        if prog == "kill" and a in ("-s", "-n") and len(rest) > 1:
            sig, rest = _signal(rest[1]), rest[2:]
        elif prog == "killall" and a in ("-s", "--signal") and os_name == "debian" and len(rest) > 1:
            sig, rest = _signal(rest[1]), rest[2:]
        elif prog == "pkill" and a == "--signal" and len(rest) > 1:
            sig, rest = _signal(rest[1]), rest[2:]
        elif re.fullmatch(r"-(SIG)?[A-Za-z]+[0-9]*|-\d+", a) and (
                a[1:].isdigit() or _signal(a[1:]) in set(SIGNALS.values()) | {"USR1", "USR2", "STOP", "CONT", "WINCH"}):
            sig, rest = _signal(a[1:]), rest[1:]
        if prog == "kill" and rest and rest[0] == "--":
            rest = rest[1:]
    if sig is None:
        sig = "TERM"
    if prog == "pkill":
        parsed = _getopt("pgrep", rest, SPECS["pgrep"], os_name)
        if parsed is None:
            return None
        return ("pkill", "SIG:" + sig, parsed)
    return (prog, "SIG:" + sig, tuple(rest))


# find --------------------------------------------------------------------

FIND_GLOBAL = {"-maxdepth": 1, "-mindepth": 1, "-depth": 0, "-xdev": 0, "-mount": 0, "-follow": 0,
               "-noleaf": 0, "-regextype": 1, "-ignore_readdir_race": 0}
FIND_TESTS = {"-name": 1, "-iname": 1, "-path": 1, "-ipath": 1, "-wholename": 1, "-iwholename": 1,
              "-regex": 1, "-iregex": 1, "-type": 1, "-xtype": 1, "-size": 1, "-mtime": 1, "-mmin": 1,
              "-atime": 1, "-amin": 1, "-ctime": 1, "-cmin": 1, "-newer": 1, "-anewer": 1, "-cnewer": 1,
              "-user": 1, "-group": 1, "-uid": 1, "-gid": 1, "-perm": 1, "-empty": 0, "-readable": 0,
              "-writable": 0, "-executable": 0, "-links": 1, "-inum": 1, "-samefile": 1, "-nouser": 0,
              "-nogroup": 0, "-true": 0, "-false": 0, "-lname": 1, "-ilname": 1, "-used": 1}
FIND_ACTIONS = {"-print": 0, "-print0": 0, "-ls": 0, "-delete": 0, "-prune": 0, "-quit": 0,
                "-printf": 1, "-fprint": 1, "-fprint0": 1, "-fls": 1, "-fprintf": 2}
FIND_EXEC = {"-exec", "-execdir", "-ok", "-okdir"}
FIND_COMPLEX = {"-o", "-or", "!", "-not", "(", ")", ",", "-daystart"}


def _canon_find(args, os_name):
    paths, i = [], 0
    while i < len(args) and not (args[i].startswith("-") or args[i] in ("!", "(")):
        paths.append(_strip_dot_slash(args[i]) if args[i] != "./" else ".")
        i += 1
    if not paths:
        if os_name != "debian":
            return None
        paths = ["."]
    paths = ["." if p == "./" else p for p in paths]
    expr = args[i:]
    # tokenize into items
    items, globals_, j = [], [], 0
    while j < len(expr):
        t = expr[j]
        if t in ("-a", "-and"):
            j += 1
            continue
        if t in FIND_GLOBAL:
            k = FIND_GLOBAL[t]
            globals_.append((t,) + tuple(expr[j + 1:j + 1 + k]))
            j += 1 + k
            continue
        if t in FIND_TESTS:
            k = FIND_TESTS[t]
            if k and j + k >= len(expr):
                return None
            items.append(("T", (t,) + tuple(expr[j + 1:j + 1 + k])))
            j += 1 + k
            continue
        if re.fullmatch(r"-newer[amcB][amcBt]", t):
            items.append(("T", (t, expr[j + 1] if j + 1 < len(expr) else "")))
            j += 2
            continue
        if t in FIND_ACTIONS:
            k = FIND_ACTIONS[t]
            items.append(("A", (t,) + tuple(expr[j + 1:j + 1 + k])))
            j += 1 + k
            continue
        if t in FIND_EXEC:
            k = j + 1
            while k < len(expr) and expr[k] not in (";", "+"):
                k += 1
            if k >= len(expr):
                return None
            items.append(("A", tuple(expr[j:k + 1])))
            j = k + 1
            continue
        if t in FIND_COMPLEX:
            items.append(("X", (t,)))
            j += 1
            continue
        return None  # unknown primary
    if any(kind == "X" for kind, _ in items):
        return ("find", tuple(paths), tuple(sorted(globals_)), tuple(items))
    actions = [it for it in items if it[0] == "A"]
    if len(actions) == 1 and actions[0][1] == ("-print",) and items[-1] == actions[0]:
        items = items[:-1]  # default action
    out, seg = [], []
    for it in items:
        if it[0] == "T":
            seg.append(it)
        else:
            out.extend(sorted(seg))
            seg = []
            out.append(it)
    out.extend(sorted(seg))
    return ("find", tuple(paths), tuple(sorted(globals_)), tuple(out))


# per-command canonical form ---------------------------------------------

def _canon_cmd(cmd, os_name):
    """Canonical, hashable form of one simple command (argv already canonical strings)."""
    argv = list(cmd.argv)
    if not argv:
        return ("", tuple(cmd.assigns), tuple(cmd.redirs))
    if argv[0] == "sudo" and len(argv) > 1 and not argv[1].startswith("-"):
        inner = cmd.copy()
        inner.argv = argv[1:]
        a, f, r = _canon_cmd(inner, os_name)
        return (a, ("sudo", f), r)
    prog = argv[0]
    args = argv[1:]
    redirs = tuple(cmd.redirs)
    form = None

    if prog == "docker-compose":
        prog, args = "docker", ["compose"] + args
    if prog == "apt-get" and args and args[0] in ("install", "remove", "purge", "update", "autoremove"):
        prog = "apt"
    if prog == "docker" and args[:2] == ["container", "ls"]:
        args = ["ps"] + args[2:]
    if prog == "systemctl":
        args = [a[:-8] if a.endswith(".service") and len(a) > 8 and ACTIVE not in a else a for a in args]

    if prog == "tar" and args and ACTIVE not in args[0] and not args[0].startswith("-") \
            and re.fullmatch(r"[A-Za-z]+", args[0]):
        # old-style bundle `tar czf out.tgz dir`: value letters take the following words in order
        letters, rest, new = args[0], args[1:], []
        for ch in letters:
            if ch in SPECS["tar"].args:
                if not rest:
                    break
                new += ["-" + ch, rest.pop(0)]
            else:
                new.append("-" + ch)
        args = new + rest
    if prog in SPECS and SPECS[prog] is not None:
        spec = SPECS[prog]
        parsed = _getopt(prog, args, spec, os_name)
        if parsed is not None:
            bools, opts, operands = parsed
            if prog in ("head", "tail") and not any(o[0] in ("n", "c") for o in opts):
                opts = tuple(sorted(opts + (("n", "10"),), key=lambda o: o[0]))
            if prog in ("ls", "du") and not operands:
                operands = (".",)
            if prog == "grep" and os_name == "debian" and (bools & {"r", "R"}) and len(operands) == (
                    0 if any(o[0] in ("e", "f") for o in opts) else 1):
                operands = operands + (".",)
            form = (prog, bools, opts, operands)
            if prog == "tar" and any(o[0] == "C" for o in opts):
                form = None  # -C is position-sensitive in tar: no reordering
    elif prog == "find":
        f = _canon_find(args, os_name)
        if f is not None:
            form = f
    elif prog in ("kill", "pkill", "killall"):
        form = _canon_kill(prog, args, os_name)
    elif prog == "git" and args:
        sub, rest = args[0], args[1:]
        if sub == "diff":
            rest = ["--cached" if a == "--staged" else a for a in rest]
        if sub == "checkout" and len(rest) >= 2 and rest[0] == "-b":
            sub, rest = "switch", ["-c"] + rest[1:]
        if sub == "switch" and rest[:1] == ["--create"]:
            rest = ["-c"] + rest[1:]
        form = ("git", sub, tuple(rest))
    elif prog == "docker" and args[:1] == ["ps"]:
        sp = Spec(args="fn", bools="aqsl", longs={"all": "a", "quiet": "q", "size": "s", "latest": "l"},
                  long_args={"filter": "f", "last": "n"}, permute="always", paths=False, gnu_longs=False)
        parsed = _getopt("docker-ps", args[1:], sp, os_name)
        if parsed is not None:
            form = ("docker", "ps") + parsed
    elif prog == "docker" and args[:1] == ["logs"]:
        sp = Spec(args="n", bools="ft", longs={"follow": "f", "timestamps": "t"}, long_args={"tail": "n"},
                  permute="always", paths=False, gnu_longs=False)
        parsed = _getopt("docker-logs", args[1:], sp, os_name)
        if parsed is not None:
            form = ("docker", "logs") + parsed
    elif prog == "chmod":
        rest, flags = list(args), set()
        while rest and rest[0] in ("-R", "--recursive", "-v", "--verbose"):
            flags.add({"--recursive": "-R", "--verbose": "-v"}.get(rest[0], rest[0]))
            rest.pop(0)
        form = ("chmod", frozenset(flags), tuple(rest[:1]) + tuple(_strip_dot_slash(r) for r in rest[1:]))
    if form is None:
        form = (prog,) + tuple(args)
    return (tuple(cmd.assigns), form, redirs)


def _rewrite_chain(chain, os_name, strip_sudo):
    """Structural rewrites on the whole chain. Returns a new chain (list of (pipeline, conn))."""
    new = []
    for pl, conn in chain:
        pl = [c.copy() for c in pl]
        if strip_sudo:
            for c in pl:
                if c.argv and c.argv[0] == "sudo" and len(c.argv) > 1 and not c.argv[1].startswith("-"):
                    c.argv = c.argv[1:]
        # cat F | X  ->  X < F
        if len(pl) >= 2 and pl[0].argv[:1] == ["cat"] and len(pl[0].argv) == 2 \
                and not pl[0].argv[1].startswith("-") and ACTIVE not in pl[0].argv[1] \
                and not pl[0].redirs and not pl[0].assigns and not any(r[0] == "<" for r in pl[1].redirs):
            nxt = pl[1]
            nxt.redirs = [("<", _strip_dot_slash(pl[0].argv[1]))] + nxt.redirs
            pl = pl[1:]
        # X < F  ->  X F  for filters
        for c in pl:
            ins = [r for r in c.redirs if r[0] == "<"]
            if len(ins) == 1 and c.argv and c.argv[0] in STDIN_FILE_OK and ACTIVE not in ins[0][1]:
                if _stdin_to_operand_ok(c, os_name):
                    c.redirs = [r for r in c.redirs if r[0] != "<"]
                    c.argv = c.argv + [ins[0][1]]
        new.append((pl, conn))
    # git -C D sub ... (whole line) -> cd D && git sub ...
    if len(new) == 1 and len(new[0][0]) == 1:
        c = new[0][0][0]
        if c.argv[:2] == ["git", "-C"] and len(c.argv) >= 4:
            cd = Cmd()
            cd.argv = ["cd", c.argv[2]]
            g = c.copy()
            g.argv = ["git"] + c.argv[3:]
            new = [([cd], "&&"), ([g], new[0][1])]
    # cd D ; X  ->  cd D && X
    out = []
    for pl, conn in new:
        if conn == ";" and len(pl) == 1 and pl[0].argv[:1] == ["cd"]:
            conn = "&&"
        out.append((pl, conn))
    return out


def _stdin_to_operand_ok(c, os_name):
    prog, args = c.argv[0], c.argv[1:]
    if prog in ("sed", "awk"):
        if prog == "sed" and any(a.startswith("-i") or a.startswith("--in-place") for a in args):
            return False
        # exactly one script operand, no -f / -e juggling
        ops = [a for a in args if not a.startswith("-")]
        flags = [a for a in args if a.startswith("-")]
        if prog == "awk" and any(f.startswith("-v") or f.startswith("-F") for f in flags):
            # -F x / -v a=b take a value: keep it simple, only attached forms
            if any(f in ("-F", "-v", "-f") for f in flags):
                return False
        if prog == "sed" and any(f in ("-e", "-f") for f in flags):
            return False
        return len(ops) == 1
    spec = SPECS.get(prog)
    parsed = _getopt(prog, args, spec, os_name) if spec else None
    if parsed is None:
        return False
    bools, opts, operands = parsed
    if prog == "grep":
        if bools & {"l", "L", "H", "r", "R"}:
            return False
        need = 0 if any(o[0] in ("e", "f") for o in opts) else 1
        return len(operands) == need
    if prog == "tail" and bools & {"f", "F"}:
        return False
    return len(operands) == 0


def canonical(cmd, os_name="debian", strip_sudo=False):
    """Hashable canonical form of a command line, or None if it can't be parsed."""
    try:
        chain = parse(cmd)
    except LexError:
        return None
    if chain is None:
        return None
    chain = _rewrite_chain(chain, os_name, strip_sudo)
    return tuple((tuple(_canon_cmd(c, os_name) for c in pl), conn) for pl, conn in chain)


def _token_form(cmd):
    """Words and operators only (quoting/spacing normalised, no tool knowledge)."""
    try:
        chain = parse(cmd)
        if chain is None:
            return tuple((type(t).__name__, getattr(t, "canon", getattr(t, "op", None))) for t in lex(cmd))
    except LexError:
        return None
    return chain_key(chain)


def _sudo_only(cmd):
    try:
        chain = parse(cmd)
    except LexError:
        return None
    if chain is None:
        return None
    for pl, _ in chain:
        for c in pl:
            if c.argv and c.argv[0] == "sudo" and len(c.argv) > 1 and not c.argv[1].startswith("-"):
                c.argv = c.argv[1:]
    return chain_key(chain)


def normalize_ws(cmd):
    """Whitespace collapsed, surrounding backticks and one trailing ';' removed."""
    s = " ".join((cmd or "").strip().strip("`").split())
    while s.endswith(";") and not s.endswith("\\;") and not s.endswith(";;"):
        s = s[:-1].rstrip()
    return s


def equivalent(pred, gold, alternatives=(), os="debian", exec_checker=None, safety=None):
    """(is_equivalent, reason). reason is one of exact, normalized, sudo, canonical,
    canonical+sudo, exec, exec-sorted (prefixed 'alternative:' when an alternative matched),
    or, when not equivalent: empty, different."""
    os_name = os
    p = normalize_ws(pred)
    if not p:
        return False, "empty"
    golds = [normalize_ws(gold)] + [normalize_ws(a) for a in (alternatives or ()) if a and a.strip()]
    golds = [g for g in golds if g]
    if not golds:
        return False, "different"

    def tag(i, r):
        return r if i == 0 else "alternative:" + r if r != "exact" else "alternative"

    for i, g in enumerate(golds):
        if p == g:
            return True, tag(i, "exact")
    pt = _token_form(p)
    for i, g in enumerate(golds):
        if pt is not None and pt == _token_form(g):
            return True, tag(i, "normalized")
    ps = _sudo_only(p)
    for i, g in enumerate(golds):
        if ps is not None and ps == _sudo_only(g):
            return True, tag(i, "sudo")
    pc = canonical(p, os_name)
    for i, g in enumerate(golds):
        if pc is not None and pc == canonical(g, os_name):
            return True, tag(i, "canonical")
    pcs = canonical(p, os_name, strip_sudo=True)
    for i, g in enumerate(golds):
        if pcs is not None and pcs == canonical(g, os_name, strip_sudo=True):
            return True, tag(i, "canonical+sudo")
    if exec_checker is not None and os_name == "debian" and safety in (None, "safe"):
        for i, g in enumerate(golds):
            ok, why = exec_checker.check(p, g)
            if ok:
                return True, tag(i, why)
    return False, "different"


# ---------------------------------------------------------------------------
# optional execution check (Docker)
# ---------------------------------------------------------------------------

READ_ONLY = {
    "ls", "cat", "head", "tail", "wc", "grep", "egrep", "fgrep", "find", "du", "sort", "uniq", "cut", "tr",
    "nl", "file", "tree", "stat", "basename", "dirname", "realpath", "readlink", "pwd", "echo", "printf",
    "whoami", "id", "uname", "hostname", "printenv", "which", "md5sum", "sha1sum", "sha256sum", "cmp",
    "diff", "column", "awk", "sed", "pgrep", "ss", "netstat", "lsof", "git", "tar", "unzip", "zipinfo",
    "rev", "tac", "fold", "paste", "comm", "join", "expand", "seq", "true", "test", "[", "xxd", "od",
    "base64", "jq", "less", "more", "type", "command", "nproc", "arch", "free", "df", "env",
}
GIT_READ = {"status", "log", "diff", "show", "branch", "remote", "rev-parse", "ls-files", "blame",
            "shortlog", "tag", "describe", "config", "stash"}
FIND_WRITE = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}


def exec_eligible(cmd):
    """True if every program in the line is an allowlisted read-only tool, used read-only.
    (The container is the real sandbox: no network, read-only root filesystem.)"""
    try:
        chain = parse(cmd)
    except LexError:
        return False
    if not chain:
        return False
    for pl, conn in chain:
        if conn == "&":
            return False
        for c in pl:
            if c.assigns or not c.argv:
                return False
            prog, args = c.argv[0], c.argv[1:]
            if prog not in READ_ONLY or any(ACTIVE + "$(" in a for a in c.argv):
                return False
            for op, target in c.redirs:
                base = op.lstrip("0123456789")
                if base == "<" or (base == ">&" and target in ("1", "2")):
                    continue
                if target != "/dev/null":
                    return False
            if prog == "find" and any(a in FIND_WRITE for a in args):
                return False
            if prog == "sed" and any(a.startswith("-i") or a.startswith("--in-place") for a in args):
                return False
            if prog == "sort" and any(a.startswith("-o") or a.startswith("--output") for a in args):
                return False
            if prog == "git" and next((a for a in args if not a.startswith("-")), "") not in GIT_READ:
                return False
            if prog == "tar":
                form = _canon_cmd(c, "debian")[1]
                if len(form) != 4 or "t" not in form[1] or form[1] & {"c", "x", "r", "u"}:
                    return False
            if prog == "unzip" and "-l" not in args and "-Z" not in args:
                return False
            if prog in ("env", "command") and args:
                return False
    return True


FIXTURE_DOCKERFILE = r"""
FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive TZ=UTC
RUN apt-get update && apt-get install -y --no-install-recommends \
      git procps iproute2 python3 zip unzip file tree lsof psmisc bsdextrautils net-tools jq xxd \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
RUN set -e; \
  for i in $(seq 1 60); do echo "line $i: some text"; done > notes.txt; echo 'café ☕ naïve' >> notes.txt; echo 'line 7: some text' >> notes.txt; \
  printf 'Error: disk full\nerror: timeout\nWARNING low memory\nGET /index.html 200\nGET /missing 404\nGET /api 500\nerror: timeout\nINFO started on localhost:8000\n' > app.log; \
  for i in $(seq 1 40); do cat app.log; done > server.log; for i in $(seq 1 15); do echo "INFO request id $i from Zoë"; done >> server.log; \
  cp app.log error.log; cp app.log access.log; cp app.log debug.log; cp app.log output.log; cp app.log dev.log; \
  printf 'import os\nimport sys\nimport json\n\n# TODO: clean up\nPORT = 8000\nHOST = "localhost"\n\n\ndef load(path):\n    with open(path) as f:\n        return json.load(f)\n\n\ndef main():\n    print("hello from localhost")\n    # FIXME handle errors\n    print("café")\n    return 0\n\n\nif __name__ == "__main__":\n    main()\n' > main.py; \
  cp main.py app.py; cp main.py script.py; cp main.py train.py; cp main.py manage.py; \
  printf 'console.log("hi");\n// TODO\nconst port = 3000;\n' > server.js; cp server.js app.js; cp server.js index.js; \
  { printf '# Project\n\nSome words here.\nimport this\nAnother Line\nanother line\nTODO: write docs\nRésumé of the café project.\n\n## Install\n\n'; for i in $(seq 1 12); do echo "Step $i: run the thing number $i"; done; printf 'another line\n'; } > README.md; \
  printf 'buy milk\nbuy eggs\nbuy milk\ncall Bob\nFIXME taxes\nbuy eggs\nwalk dog\nBuy Bread\npay rent\nbook dentist\ncall Bob\nwater plants\nfix bike\nreply to Zoë\n' > todo.txt; \
  cp todo.txt draft.md; cp todo.txt final.txt; cp todo.txt notes_old.txt; cp todo.txt v1.txt; echo extra >> v1.txt; cp todo.txt v2.txt; \
  printf 'flask==2.0\nrequests>=2.28\nnumpy\nFIXME pin\nrequests>=2.28\npandas\nscipy\nrich\nclick\npytest\nblack\nnumpy\n' > requirements.txt; \
  { printf 'server:\n  host: localhost\n  port: 8080\ndebug: true\nname: Zoë\nfeatures:\n'; for i in $(seq 1 14); do echo "  - feature_$i"; done; printf 'debug: true\nlog: info\n'; } > config.yaml; \
  printf '{"name": "demo", "version": "1.0.0", "port": 8080, "debug": true}\n' > config.json; cp config.json data.json; \
  printf '{"name": "demo", "version": "1.0.0", "scripts": {"start": "node index.js"}}\n' > package.json; \
  { echo 'id,name,amount'; for i in 3 1 2 1 5 4 9 7 8 6 12 11 10 2; do echo "$i,user$i,$((i*10))"; done; } > data.csv; cp data.csv sales.csv; cp data.csv users.csv; cp data.csv export.csv; cp data.csv backup.csv; \
  { printf '<html>\n<head>\n<title>Demo café</title>\n</head>\n<body>\n<h1>Hello</h1>\n'; for i in $(seq 1 14); do echo "<p>item $i</p>"; echo '<br>'; done; printf '<a href="/x">x</a>\n</body>\n</html>\n'; } > index.html; \
  head -c 200000 /dev/urandom > photo.jpg; head -c 50000 /dev/urandom > avatar.jpg; head -c 80000 /dev/urandom > screenshot.png; head -c 30000 /dev/urandom > banner.png; \
  head -c 120000 /dev/urandom > invoice.pdf; head -c 300000 /dev/urandom > report.pdf; cp report.pdf report_v2.pdf; head -c 40000 /dev/urandom > resume.docx; \
  head -c 5000000 /dev/urandom > video.mp4; head -c 2000000 /dev/urandom > clip.mov; head -c 1500000 /dev/urandom > recording.mov; head -c 3000000 /dev/urandom > video.mkv; head -c 900000 /dev/urandom > talk.webm; \
  head -c 20000000 /dev/urandom > debian.iso; \
  for s in build deploy start run backup; do printf '#!/bin/sh\necho %s\n' $s > $s.sh; done; chmod +x build.sh deploy.sh start.sh; \
  mkdir -p assets/img backup build/out old_stuff archive photos docs logs src lib node_modules/left-pad Downloads; \
  cp photo.jpg photos/a.jpg; cp avatar.jpg photos/b.jpg; cp banner.png assets/img/; echo 'body{}' > assets/site.css; \
  cp app.log logs/; cp server.log logs/; printf 'export const x = 1;\n' > lib/utils.ts; cp server.js src/app.js; cp main.py src/utils.py; \
  echo old > old_stuff/old.txt; echo b > build/out/app.bin; echo d > docs/guide.md; echo m > node_modules/left-pad/index.js; \
  zip -qr project.zip src lib; zip -qr photos.zip photos; cp photos.zip download.zip; zip -qr archive.zip docs; zip -qr assets.zip assets; \
  tar czf backup.tar.gz docs; tar czf logs.tar.gz logs; tar czf release.tar.gz build; cp release.tar.gz data.tgz; \
  echo 'SECRET=1' > .env; echo hidden > .hidden; \
  touch -d '400 days ago' old_stuff/old.txt notes_old.txt archive.zip debian.iso; \
  touch -d '40 days ago' backup.tar.gz video.mkv report.pdf docs/guide.md; \
  touch -d '10 days ago' photo.jpg invoice.pdf todo.txt data.csv; \
  touch -d '3 days ago' README.md config.yaml requirements.txt; \
  touch -d '20 hours ago' main.py app.log; \
  git config --global user.email t@example.com; git config --global user.name tester; git config --global init.defaultBranch main; \
  git config --global --add safe.directory '*'; \
  git init -q .; printf 'node_modules/\n*.iso\n' > .gitignore; git add -A; git commit -qm 'initial commit'; \
  echo '# more' >> README.md; git commit -qam 'update readme'; git branch feature-login; git branch fix-typo; git tag v1.0; \
  echo 'print("changed")' >> main.py; echo 'staged: true' >> config.yaml; git add config.yaml; echo new > untracked.txt; \
  mkdir -p /root/Downloads /root/Documents /root/.ssh; cp invoice.pdf /root/Downloads/; cp todo.txt /root/Documents/; \
  printf 'export PATH=$PATH:/opt/bin\nalias ll="ls -l"\n' > /root/.bashrc; cp /root/.bashrc /root/.zshrc; printf 'Host demo\n  HostName 10.0.0.5\n' > /root/.ssh/config
CMD ["sh", "-c", "python3 -m http.server 8000 >/dev/null 2>&1 & python3 -m http.server 3000 >/dev/null 2>&1 & exec sleep infinity"]
"""
FIXTURE_IMAGE = "shelp-eval-fixture:2"


class ExecChecker:
    """Runs read-only commands in a throwaway Docker container and compares stdout.

    Use as a context manager. The image is built once (needs network for apt the first
    time); the container runs with no network, a read-only root filesystem and a tmpfs /tmp.
    """

    def __init__(self, image=FIXTURE_IMAGE, timeout=10, docker="docker"):
        self.image, self.timeout, self.docker = image, timeout, docker
        self.container = None
        self.cache = {}
        self.runs = 0

    def build(self):
        have = subprocess.run([self.docker, "image", "inspect", self.image], capture_output=True)
        if have.returncode != 0:
            subprocess.run([self.docker, "build", "-t", self.image, "-"], input=FIXTURE_DOCKERFILE.encode(),
                           check=True)

    def __enter__(self):
        self.build()
        name = f"shelp-eval-fx-{int(time.time() * 1000) % 10**9}"
        subprocess.run([self.docker, "run", "-d", "--rm", "--name", name, "--network", "none", "--read-only",
                        "--tmpfs", "/tmp", "--memory", "512m", "--pids-limit", "256", self.image],
                       check=True, capture_output=True)
        self.container = name
        time.sleep(1.0)  # let the listeners start
        return self

    def __exit__(self, *exc):
        if self.container:
            subprocess.run([self.docker, "rm", "-f", self.container], capture_output=True)
            self.container = None
        return False

    def run(self, cmd):
        if cmd in self.cache:
            return self.cache[cmd]
        self.runs += 1
        try:
            p = subprocess.run([self.docker, "exec", "-w", "/work", "-e", "HOME=/root", "-e", "LC_ALL=C.UTF-8", self.container,
                                "timeout", str(self.timeout), "bash", "-c", cmd],
                               capture_output=True, timeout=self.timeout + 10)
            out = (p.returncode, p.stdout.decode(errors="replace"))
        except subprocess.TimeoutExpired:
            out = (124, "")
        self.cache[cmd] = out
        return out

    def check(self, pred, gold):
        """(True, 'exec'|'exec-sorted') or (False, why)."""
        if self.container is None:
            raise RuntimeError("use ExecChecker as a context manager")
        if not (exec_eligible(pred) and exec_eligible(gold)):
            return False, "exec-ineligible"
        rp, op = self.run(pred)
        rg, og = self.run(gold)
        if rp != 0 or rg != 0 or not og.strip():
            return False, "exec-failed"
        if op == og:
            return True, "exec"
        if sorted(op.splitlines()) == sorted(og.splitlines()):
            return True, "exec-sorted"
        return False, "exec-different"


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("usage: equivalence.py PRED GOLD [ALT...]", file=sys.stderr)
        sys.exit(2)
    print(equivalent(sys.argv[1], sys.argv[2], sys.argv[3:]))
