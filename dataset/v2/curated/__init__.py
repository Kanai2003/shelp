"""All curated v2 tasks (hand-written here + v1 seeds + non-shell)."""

from . import dev, files, net, nonshell, system, text, v1_seeds


def curated_tasks():
    out = []
    for mod in (files, text, system, net, dev):
        for group in mod.TASKS:
            out.extend(group)
    return out


def v1_tasks():
    return v1_seeds.tasks()


def nonshell_tasks():
    return nonshell.tasks()
