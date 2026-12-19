"""Tiny DSL for curated v2 tasks.

T(id, family, wordings, deb=..., mac=..., both=..., explain=..., ...)
  -> list of TaskDef (one per OS that has a command)

  wordings      list of base phrasings shared by both OSes (templates with {{slot}});
                wordings_mac / wordings_deb add OS-specific ones
  explain       explanation template; explain_mac / explain_deb override per OS
  safety        "safe" | "confirm"; safety_mac / safety_deb override
  alt / alt_mac / alt_deb   other correct commands (eval equivalence)
  pools         task-specific slot pools
  common        part of the "common requests" set
  tool          tool hint used in some wordings ("with tar")
"""

from lib.taskdef import TaskDef


def make_T(area, source="curated"):
    def T(id, family, wordings, *, deb=None, mac=None, both=None, explain, explain_mac=None, explain_deb=None,
          safety="safe", safety_mac=None, safety_deb=None, alt=(), alt_mac=(), alt_deb=(), pools=None,
          common=False, tool="", wordings_mac=(), wordings_deb=(), defaults=None):
        out = []
        cmds = {}
        if both is not None:
            cmds = {"debian": both, "macos": both}
        if deb is not None:
            cmds["debian"] = deb
        if mac is not None:
            cmds["macos"] = mac
        for os_name, cmd in cmds.items():
            if not cmd:
                continue
            mac_os = os_name == "macos"
            out.append(TaskDef(
                task_id=f"{area}.{id}",
                family=f"{area}.{family}",
                os=os_name,
                command=cmd,
                explanation=(explain_mac if mac_os and explain_mac else explain_deb if not mac_os and explain_deb
                             else explain),
                wordings=list(wordings) + list(wordings_mac if mac_os else wordings_deb),
                safety=(safety_mac if mac_os and safety_mac else safety_deb if not mac_os and safety_deb else safety),
                alternatives=list(alt) + list(alt_mac if mac_os else alt_deb),
                pools=dict(pools or {}),
                source=source,
                common=common,
                verified_hint="manual" if mac_os else "",
                tool=tool,
                defaults=dict(defaults or {}),
            ))
        return out
    return T
