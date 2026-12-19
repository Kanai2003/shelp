"""The v2 task template: one (task, os) with slots, before wordings are expanded."""

import random
import re
from dataclasses import dataclass, field

from .values import pool

SLOT_RE = re.compile(r"\{\{(\w+)\}\}")
SHELLS = {"debian": "bash", "macos": "zsh"}
OSES = ("debian", "macos")


@dataclass
class TaskDef:
    task_id: str
    family: str
    os: str
    command: str                 # template, may hold {{slot}}
    explanation: str             # template
    wordings: list               # base phrasings (templates); expanded later
    safety: str = "safe"
    alternatives: list = field(default_factory=list)
    pools: dict = field(default_factory=dict)   # slot -> list of values (overrides values.POOLS)
    source: str = "curated"
    common: bool = False
    verified_hint: str = ""      # "tldr-osx" / "manual" / "" ; debian is set by docker verification
    category: str = "shell"      # shell | identity | refusal
    expand: bool = True          # apply wording frames
    tool: str = ""               # tool name hint ("tar", "git stash") used in wordings
    extra_wordings: list = field(default_factory=list)  # already-final phrasings (no frames)
    defaults: dict = field(default_factory=dict)        # canonical slot values for the catalog line
    meta: dict = field(default_factory=dict)

    @property
    def shell(self):
        return SHELLS[self.os]

    def slots(self):
        names = set(SLOT_RE.findall(self.command)) | set(SLOT_RE.findall(self.explanation))
        for a in self.alternatives:
            names |= set(SLOT_RE.findall(a))
        return names


def slots_in(text):
    return set(SLOT_RE.findall(text))


def fill(text, values):
    return SLOT_RE.sub(lambda m: values[m.group(1)], text)


def sample_values(task, names, rng):
    """Pick a value for every slot in `names` (linked dict values set several)."""
    values = {}
    for name in sorted(names):
        if name in values:
            continue
        p = pool(name, task.pools)
        if not p:
            raise KeyError(f"{task.task_id}: no pool for slot {{{{{name}}}}}")
        choice = rng.choice(p)
        taken = set(values.values())
        for _ in range(8):                      # two slots of the same kind get different values
            if isinstance(choice, dict) or choice not in taken:
                break
            choice = rng.choice(p)
        if isinstance(choice, dict):
            for k, v in choice.items():
                values.setdefault(k, v)
        else:
            values[name] = choice
    return values


def default_values(task):
    """Deterministic canonical values for the catalog line."""
    names = task.slots()
    for w in task.wordings + task.extra_wordings:
        names |= slots_in(w)
    rng = random.Random(f"default:{task.task_id}")
    vals = sample_values(task, names - set(task.defaults), rng)
    vals.update(task.defaults)
    return vals

# "{variant}" -> "shelp:s135": identity explanations grow by this many characters
VARIANT_LEN = len("shelp:s135") - len("{variant}")
