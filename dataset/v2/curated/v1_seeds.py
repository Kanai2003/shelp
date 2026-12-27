"""v1's hand-written command tasks (dataset/v1/seeds/*.py, read-only) as v2 TaskDefs.

Family = "<v1 category>.<command head>" (e.g. network.curl, git.git_stash), so the
v1 tasks that use the same tool and subcommand stay together in the split.
Most v1 tasks are everyday requests, so they are marked common, except a few
niche categories.
"""

import re

from lib.cmdparse import head
from lib.paths import v1_imports
from lib.taskdef import TaskDef

with v1_imports():
    from seeds import ALL_TASKS

NOT_COMMON = {"media", "dev_resources", "dev_logs_env", "dev_build", "devservers", "dev_ssh"}


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "misc"


def tasks():
    out = []
    for t in ALL_TASKS:
        if t.category == "identity":
            continue
        ref_cmd = t.commands.get("debian") or t.commands.get("macos") or ""
        stem = _slug(head(re.sub(r'{{(\\w+)}}', r'\1', ref_cmd)))  # same literals as before
        family = f"v1{t.category}.{stem}"
        for os_name in ("debian", "macos"):
            cmd = t.commands.get(os_name)
            if not cmd:
                continue
            out.append(TaskDef(
                task_id=f"v1.{t.id}",
                family=family,
                os=os_name,
                command=cmd,
                explanation=t.explanations[os_name],
                wordings=list(t.requests[os_name]),
                safety=t.safety[os_name],
                pools=dict(t.pools),
                source="curated:v1",
                common=t.category not in NOT_COMMON,
                verified_hint="manual" if os_name == "macos" else "",
            ))
    return out
