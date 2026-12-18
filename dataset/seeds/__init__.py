"""Collects every seed task. Add a new module here to include it in the build."""

from . import archives, dev, devservers, devtools, files, git, media_disk, network, packages, processes, system, text

MODULES = [files, text, system, processes, network, packages, git, archives, dev, media_disk,
           devservers, devtools]  # developer-focused, added on top

ALL_TASKS = [task for module in MODULES for task in module.TASKS]
