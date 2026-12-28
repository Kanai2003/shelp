# Row format

One JSON object per line. Same chat layout as the v2 bundle, no system prompt.

```
user:       os: arch
            shell: bash
            request: install htop
assistant:  command: sudo pacman -S htop
            safety: confirm
            explain: Installs htop with pacman.
```

- `os`: `debian` (Debian, Ubuntu, Mint, Pop, Kali), `arch` (Manjaro, EndeavourOS, CachyOS), `fedora` (RHEL, Rocky, Alma, CentOS), `opensuse` (Tumbleweed, Leap, SLES), `alpine`, `macos`, `linux` (any other distribution).
- `shell`: `bash`, `zsh`, or `ash` (Alpine's default).
- `safety`: `safe`, `confirm`, or `none` together with `command: none`.
- Up to 3 `alt: <command>  # <when>` lines, only where another command is right in a situation the text names.
- About 4% of the rows have no `os:` line: `request: ...` alone, or the bare request (someone using the model without the app). Those requests name the system, or the answer is the same everywhere.

About 1.3% of the requests end in a space, a leftover of how the wordings are generated. Chat templates such as Gemma's trim
it, so trim the request before you build a prompt. The app does that already.

Extra keys: `kind` (task, combo, tldr, other_system, unknown_system, unknown_tool, identity, refusal), `os`, `task`.
Only in test files: `also_ok` (other correct commands; count them as right, but not as the exact answer). `test_regression.jsonl` has `accept` and `expect_none` in place of an answer.

| File | Use |
|---|---|
| `train.jsonl` | shuffled, so any first part is a fair sample |
| `train_small.jsonl` | its first 60,000 rows |
| `valid.jsonl` | early stopping |
| `test_paraphrase.jsonl` | trained tasks in natural wordings that were never trained |
| `test_systems.jsonl` | the same request on every system where the command differs: shows apt on Arch and the like |
| `test.jsonl` | tasks and combinations that were never trained |
| `test_tldr.jsonl` | tldr examples that were never trained |
| `test_regression.jsonl` | hand-written probes: earlier shelp mistakes and the basics of each system |

Every line has `os`, so any score can be split per system. The notebook prints them that way.
