"""Wording expansion: a few base phrasings -> >= 10 varied requests, no LLM.

Base phrasings are templates that may contain {{slot}}. Expansion:
  1. classify each base: imperative (starts with a verb), question, or noun phrase
  2. wrap imperatives in frames ("how do i X", "command to X", "X please", ...)
     and noun phrases in noun frames ("X?", "command for X", ...)
  3. controlled synonym swaps outside slots ("show" -> "display", "folder" ->
     "directory", ...)
  4. terse forms (articles dropped), optional OS mention ("on my mac" only
     for macOS, "on ubuntu" only for Debian), a sparse typo variant
Everything is seeded by task id, so the output is reproducible.
"""

import random
import re

from .taskdef import SLOT_RE

VERBS = set("""
show list find delete remove create make copy move rename kill stop start restart check print display count search
compress extract unzip zip untar download upload install uninstall update upgrade open change set get add run convert
sort compare edit replace view watch monitor mount unmount clone commit push pull fetch merge rebase switch checkout
undo discard stash tag connect ping test generate enable disable block allow schedule lock sync back restore clear empty
free measure calculate resize record take flush reset tail follow read write append join split encrypt decrypt hash
verify go navigate export import build compile format lint serve launch prevent keep turn mute hide unhide eject scan
trace resolve look determine output query send post apply revert squash prune inspect attach exec publish login log
reboot shutdown see tell give save unpack pack archive mirror transfer forward expose rotate trim strip number
recursively list lowercase uppercase capitalize dedupe deduplicate filter grep tar chmod chown symlink link unlink
cd ssh scp rsync curl wget docker git npm pip brew apt cargo go python node sleep wait time repeat retry load unload
store copy paste duplicate create initialize init bump release deploy rollback upgrade downgrade pin unpin preview
play pause beep say speak announce shorten expand decode encode base64 escape unescape quote set unset source activate
deactivate rerun purge wipe erase shred zero benchmark profile debug trace probe query lookup locate identify detect
cancel abort terminate quit close suspend resume hibernate wake dim brighten raise lower increase decrease limit cap
grant revoke deny permit configure reconfigure register unregister mark unmark rebuild reinstall refresh reload
summarize describe explain report extract fix repair recover clean tidy organize group ungroup merge diff patch
exclude include ignore skip specify use print obtain retrieve fetch convert transform translate render reduce
optimize sign authenticate authorize assign attach detach bind unbind tune adjust align append prepend insert
delete calculate compute evaluate execute invoke override replace reverse rewrite save select subscribe toggle
update upload validate wrap unwrap list pull pipe redirect preserve keep perform pack unpack mark populate
""".split())

QUESTION_START = ("how ", "what", "which", "where", "why", "is ", "are ", "am ", "can ", "could ", "do ", "does ",
                  "should ", "will ", "who ", "whats", "what's", "when ", "did ", "has ", "have ")

IMPERATIVE_FRAMES = [
    "{x}", "how do i {x}", "how to {x}", "how can i {x}", "command to {x}", "what's the command to {x}",
    "i want to {x}", "i need to {x}", "{x} please", "please {x}", "can you {x}", "help me {x}",
    "{x} from the terminal", "shell command to {x}", "quick way to {x}", "terminal command to {x}",
    "trying to {x}", "need to {x}", "what command will {x}", "is there a command to {x}", "{x} pls",
    "how would i {x}", "i'd like to {x}", "best way to {x}", "{x} in the shell", "way to {x}",
    "could you {x}", "gimme the command to {x}", "how do you {x}", "{x} for me",
]
# frames that need a bit of context to stay grammatical: only used for some tasks
OS_FRAMES = {
    "macos": ["{x} on my mac", "how do i {x} on macos", "{x} on mac", "how to {x} in the mac terminal"],
    "debian": ["{x} on ubuntu", "how do i {x} on linux", "{x} on debian", "how to {x} in the linux terminal"],
}
NOUN_FRAMES = [
    "{x}", "{x}?", "{x} please", "command for {x}", "shell command for {x}", "{x} command",
    "show {x}", "{x} in the terminal", "how to get {x}", "terminal: {x}", "check {x}", "need {x}",
]
NOUN_OS_FRAMES = {"macos": ["{x} on mac", "{x} macos"], "debian": ["{x} on linux", "{x} ubuntu"]}
QUESTION_FRAMES = ["{x}", "{x}?", "quick question, {x}", "{x} (terminal)", "hey, {x}", "{x} from the command line"]

SYNONYMS = [
    ("show", ["display", "print", "list"]),
    ("display", ["show", "print"]),
    ("print", ["show", "output"]),
    ("list", ["show", "print"]),
    ("delete", ["remove", "erase"]),
    ("remove", ["delete", "get rid of"]),
    ("folder", ["directory", "dir"]),
    ("directory", ["folder", "dir"]),
    ("create", ["make", "set up"]),
    ("make", ["create"]),
    ("find", ["locate", "search for"]),
    ("search for", ["look for", "find"]),
    ("check", ["verify", "see"]),
    ("stop", ["kill", "end"]),
    ("start", ["launch", "run"]),
    ("copy", ["duplicate"]),
    ("download", ["fetch", "grab"]),
    ("change", ["modify", "switch"]),
    ("big", ["large", "huge"]),
    ("large", ["big", "huge"]),
    ("this folder", ["the current folder", "here", "the current directory"]),
    ("view", ["see", "look at", "show"]),
    ("count", ["tally", "get the number of"]),
    ("modified", ["changed", "edited"]),
    ("older than", ["more than", "last modified over"]),
    ("contents", ["content"]),
    ("running", ["active"]),
    ("computer", ["machine", "system"]),
    ("all", ["every"]),
    ("extract", ["unpack"]),
    ("compress", ["pack"]),
    ("run", ["execute"]),
    ("execute", ["run"]),
]
_SYN_RE = [(re.compile(rf"\b{re.escape(a)}\b"), b) for a, b in SYNONYMS]

ARTICLES_RE = re.compile(r"\b(the|a|an|my|all the|of the)\s+", re.I)


def _split_slots(text):
    """Return list of (is_slot, chunk)."""
    out, pos = [], 0
    for m in SLOT_RE.finditer(text):
        if m.start() > pos:
            out.append((False, text[pos:m.start()]))
        out.append((True, m.group(0)))
        pos = m.end()
    if pos < len(text):
        out.append((False, text[pos:]))
    return out


def _sub_outside_slots(text, fn):
    return "".join(chunk if is_slot else fn(chunk) for is_slot, chunk in _split_slots(text))


def kind(text):
    t = text.lower().strip()
    if t.endswith("?") or t.startswith(QUESTION_START):
        return "question"
    first = re.split(r"[\s,]", t, maxsplit=1)[0]
    if first in VERBS:
        return "imperative"
    return "noun"


def synonym_variants(text, rng, limit=3):
    out = []
    for rx, repl in _SYN_RE:
        if len(out) >= limit:
            break
        plain = "".join(c for s, c in _split_slots(text) if not s)
        if rx.search(plain):
            r = rng.choice(repl)
            new = _sub_outside_slots(text, lambda chunk, rx=rx, r=r: rx.sub(r, chunk, count=1))
            if new != text:
                out.append(new)
    return out


def terse(text):
    new = _sub_outside_slots(text, lambda c: ARTICLES_RE.sub("", c))
    new = re.sub(r"\s+", " ", new).strip()
    return new if new and new != text else None


def typo(text, rng):
    """One adjacent swap in a word of 5+ letters outside slots, or None."""
    parts = _split_slots(text)
    cands = []
    for i, (is_slot, chunk) in enumerate(parts):
        if is_slot:
            continue
        for m in re.finditer(r"[a-z]{5,}", chunk):
            cands.append((i, m.start(), m.end()))
    if not cands:
        return None
    i, s, e = rng.choice(cands)
    word = parts[i][1][s:e]
    j = rng.randrange(1, len(word) - 2)
    w2 = word[:j] + word[j + 1] + word[j] + word[j + 2:]
    chunk = parts[i][1][:s] + w2 + parts[i][1][e:]
    parts[i] = (False, chunk)
    return "".join(c for _, c in parts)


def normalize(text):
    """Key used for duplicate/conflict detection between wordings."""
    t = text.lower().strip().rstrip("?!. ")
    t = re.sub(r"\s+", " ", t)
    return t


def expand(base, os_name, seed, target=14, tool="", force_kind=None):
    """base: list of template phrasings -> list of >= target distinct templates (when possible)."""
    rng = random.Random(f"wording:{seed}")
    seen, out = set(), []

    def add(t):
        t = re.sub(r"\s+", " ", t).strip()
        if not t:
            return
        k = normalize(t)
        if k in seen:
            return
        seen.add(k)
        out.append(t)

    base = [b.strip() for b in base if b.strip()]
    for b in base:
        add(b)
    # candidate pool, grouped so we can round-robin over strategies
    groups = []
    for b in base:
        k = force_kind or kind(b)
        lb = b[0].lower() + b[1:] if b[:1].isupper() and not b[:2].isupper() else b
        if k == "imperative":
            frames = IMPERATIVE_FRAMES[1:] + OS_FRAMES[os_name]
        elif k == "noun":
            frames = NOUN_FRAMES[1:] + NOUN_OS_FRAMES[os_name]
        else:
            frames = QUESTION_FRAMES[1:]
        fr = frames[:]
        rng.shuffle(fr)
        groups.append([f.format(x=lb.rstrip("?") if k != "question" else lb.rstrip("?")) for f in fr])
        syn = synonym_variants(lb, rng)
        if syn:
            groups.append(syn)
            if k == "imperative":
                fr2 = IMPERATIVE_FRAMES[1:]
                groups.append([rng.choice(fr2).format(x=s) for s in syn])
        t = terse(lb)
        if t:
            groups.append([t])
        if tool and k == "imperative" and tool.split()[0] not in lb:
            groups.append([f"{lb} with {tool}", f"{lb} using {tool}", f"use {tool} to {lb}"])
    idx = 0
    while len(out) < target and any(groups):
        g = groups[idx % len(groups)]
        if g:
            add(g.pop(0))
        idx += 1
        if idx > 5000:
            break
    # a sparse typo variant (about 1 task in 4)
    if rng.random() < 0.25 and out:
        t = typo(rng.choice(out), rng)
        if t:
            add(t)
    return out
