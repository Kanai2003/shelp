"""Requests from wordings: frames, synonyms, short forms, system names and typing noise."""
import random
import re
from functools import lru_cache

from . import v2  # noqa: F401
from lib import wording as W
from lib.taskdef import SLOT_RE

NAMES = {"debian": ["ubuntu", "ubuntu", "debian", "linux mint", "ubuntu server", "kali"], "arch": ["arch", "arch linux", "manjaro", "endeavouros"], "fedora": ["fedora", "fedora", "fedora linux"],
         "rhel": ["rhel", "rocky linux", "almalinux", "centos stream"], "opensuse": ["opensuse", "opensuse tumbleweed", "suse"], "alpine": ["alpine", "alpine linux"], "macos": ["mac", "my mac", "macos", "my macbook"]}
FRAMES = ["how do i {x}", "how to {x}", "how can i {x}", "command to {x}", "what's the command to {x}", "i want to {x}", "i need to {x}", "{x} please", "please {x}", "can you {x}", "help me {x}", "{x} from the terminal", "quick way to {x}",
          "need to {x}", "is there a command to {x}", "how would i {x}", "i'd like to {x}", "best way to {x}", "could you {x}", "how do you {x}", "trying to {x}", "{x} in the shell", "hey, {x}", "{x} quickly", "way to {x}", "let me {x}"]
NOUN = ["{x}?", "{x} please", "hey, {x}", "{x} (terminal)", "{x} from the terminal", "ok, {x}"]
QUESTION = ["{x}", "quick question, {x}", "{x} (terminal)", "hey, {x}", "{x} from the command line", "{x} please"]
NEAR = {"a": "sq", "b": "vn", "c": "xv", "d": "sf", "e": "wr", "f": "dg", "g": "fh", "h": "gj", "i": "uo", "k": "jl", "l": "k", "m": "n", "n": "bm", "o": "ip", "p": "o", "r": "et", "s": "ad", "t": "ry", "u": "yi", "v": "cb", "w": "qe", "y": "tu"}


@lru_cache(400000)
def norm(text):
    """Two requests with the same key are the same request."""
    t = text.lower().replace("’", "'").strip()
    t = re.sub(r"[?!.\s]+$", "", t)
    return re.sub(r"\s+", " ", t)


SMALL = {"the", "a", "an", "my", "please", "how", "do", "i", "to", "can", "you", "me"}


@lru_cache(400000)
def loose(text):
    """The request without small words and punctuation."""
    return " ".join(w for w in re.sub(r"[^\w./~:@-]+", " ", text.lower()).split() if w not in SMALL)


def template_key(w):
    return norm(SLOT_RE.sub("{}", w))


TOOL = re.compile(r"^(node|git|docker|npm|pip|go|tar|cd|ssh|scp|rsync|curl|wget|make|python3?|cargo|apt|brew|chmod|chown|npx|sleep|time|base64|grep|cat|ls|history|top|date|xz|zip|gzip|unzip|echo|sudo|less|head|tail|wc|sort|du|df|ps|kill|cp|mv|rm|mkdir|yarn|pnpm|uv|poetry|flatpak|snap|limit|free|battery|disk|network|kernel)\b(?! it| the| this| my| all| every| into)", re.I)


def frame(w, rng):
    if TOOL.match(w):
        return rng.choice(["{x}", "{x} please", "{x} command", "help with {x}", "{x}"]).format(x=w.rstrip("?"))
    low = w[0].lower() + w[1:] if w[:1].isupper() and not w[:2].isupper() else w
    k = W.kind(low)
    if re.search(r"\b(i|my|me)\b.*,|, ", low) or len(low) > 70:
        return w
    if k == "imperative" and not low.startswith(("show me", "tell me", "give me", "please", "let me", "help me")):
        return rng.choice(FRAMES).format(x=low.rstrip("?"))
    if k == "question":
        return rng.choice(QUESTION).format(x=low.rstrip("?"))
    return rng.choice(NOUN).format(x=low.rstrip("?")) if len(low.split()) <= 5 else w


def shape(w, rng, plain=0.0):
    """One way to say the wording template w (slots stay)."""
    if rng.random() < plain:
        return w
    if rng.random() < 0.20:
        v = [x for x in W.synonym_variants(w, rng, limit=3) if not re.search(r"\bevery( \w+)? \w+s\b", x) and (x[:4] == w[:4] or not re.match(r"(make|run|start|stop|create|print|list)\b", w))]
        if v:
            w = rng.choice(v)
    r = rng.random()
    if r < 0.33:
        w = frame(w, rng)
    elif r < 0.42:
        w = W.terse(w) or w
    return re.sub(r"\s+", " ", w).strip()


def name_system(text, os_name, rng, cmd=""):
    pool = NAMES[os_name]
    if os_name == "fedora" and rng.random() < 0.35 and re.search(r"\bdnf (install|remove|upgrade|search|info|repolist)\b", cmd):
        pool = NAMES["rhel"]
    n = rng.choice(pool)
    t = text.rstrip("?")
    q = "?" if text.endswith("?") else ""
    if re.search(r"\b(ubuntu|debian|arch|fedora|suse|alpine|mac|macos|linux)\b", t, re.I):
        return text
    return rng.choice([f"{t} on {n}{q}", f"on {n}, {t}{q}", f"{t} on {n}{q}", f"i'm on {n}, {t}{q}" if not n.startswith("my") else f"{t} on {n}{q}"])


def noise(text, protected, rng):
    """A typing slip that never touches a file name, number or other value."""
    r = rng.random()
    if r < 0.18:
        return text[:1].upper() + text[1:]
    if r < 0.32:
        return text.rstrip("?") + "?"
    if r < 0.40 and "'" in text and not any("'" in str(p) for p in protected):
        return re.sub(r"(?<=[a-z])'(?=[a-z])", "", text)
    words = text.split(" ")
    prot = " ".join(str(p) for p in protected).lower()
    c = [i for i, w in enumerate(words) if len(w) >= 5 and w.isalpha() and w.islower() and w not in prot]
    if not c:
        return text[:1].upper() + text[1:]
    i = rng.choice(c)
    w = words[i]
    j = rng.randrange(1, len(w) - 1)
    op = rng.choice(["swap", "drop", "double", "near"])
    words[i] = {"swap": w[:j] + w[j + 1] + w[j] + w[j + 2:], "drop": w[:j] + w[j + 1:], "double": w[:j] + w[j] + w[j:], "near": w[:j] + rng.choice(NEAR.get(w[j], w[j])) + w[j + 1:]}[op]
    return " ".join(words)
