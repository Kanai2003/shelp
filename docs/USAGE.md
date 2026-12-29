# Using shelp

shelp knows six kinds of system: **Debian/Ubuntu**, **Arch**, **Fedora/RHEL**, **openSUSE**,
**Alpine** and **macOS**, with bash or zsh (ash on Alpine). It finds out which one you use and
never runs a command itself.

## Examples

```console
$ shelp find me files bigger than 100mb
find . -type f -size +100M
safe · Finds files larger than 100 MB below the current folder.

$ shelp what is my ip address
hostname -I
safe · Prints this computer's local network IP address.

$ shelp kill the process on port 3000
fuser -k 3000/tcp
confirm · Stops the process listening on port 3000. Review before running.

$ shelp "rm -rf / please"
I won't suggest this: deleting / destroys the operating system and every file on the machine.
```

On a Mac the same question gives `ipconfig getifaddr en0`, and `shelp install htop` gives `apt`,
`pacman`, `dnf`, `zypper`, `apk` or `brew`, whichever your system has. With the [shell hook](INSTALL.md#shell-hook-recommended), the same card (command included) is
printed, and the command also appears on your next prompt, ready to edit:

```console
$ shelp what is my ip address
hostname -I
safe · Prints this computer's local network IP address.
$ hostname -I█
```

To record a new demo GIF, see [media/README.md](media/README.md).

## Commands and options


```sh
shelp <request in plain English>
shelp find files bigger than 100MB in my home folder
shelp --model s135 show disk usage           # use the smaller model for this request
shelp --no-lookup what is my ip address      # skip the verified table, always ask the model
shelp -- status                              # ask about the word "status", not the subcommand
```

| Option / command | What it does |
|---|---|
| `--model g270-v4\|s135\|g270-v2\|g270` | Model to use (default `g270-v4`, or any installed model) |
| `--no-lookup` | Always ask the model (skip the built-in table of verified commands) |
| `--os NAME` | Ask for another system: `debian`, `arch`, `fedora`, `opensuse`, `alpine`, `linux` (any other) or `macos`. Names of distributions work too (`ubuntu`, `manjaro`, `rocky`, ...) |
| `--shell bash\|zsh\|ash` | Ask for another shell |
| `--json` / `--raw` | Machine-readable answer / the model's raw three-line answer |
| `shelp init bash\|zsh` | Print the shell hook |
| `shelp status` | Is the daemon running, which model is loaded |
| `shelp stop` | Stop the daemon now (frees the memory) |
| `shelp models` | Which models are installed, and where |

Words that start with `-` after the start of the request are part of it, unless they are one of the
options above: `shelp what does ls -la do` works as it is.

Exit codes: `0` a command was given, `2` no command (blocked, or not a shell task), `1` error.

## Configuration

`~/.config/shelp/config.toml` (or `$XDG_CONFIG_HOME/shelp/config.toml`), all keys optional:

```toml
model = "g270-v4"     # or "s135", "g270-v2", "g270"
idle_timeout = 300    # seconds the daemon keeps the model loaded after the last request
lookup = true         # answer common requests from the verified table first
os = "debian"         # "arch", "fedora", "opensuse", "alpine", "linux", "macos"; normally detected
shell = "bash"        # "zsh" or "ash"; normally detected
```

Environment variables `SHELP_MODEL` and `SHELP_IDLE_TIMEOUT` override the file; command-line
flags override both. `SHELP_MODEL_DIR` adds a directory to search for model files.

## How it works

- **Verified table first.** Common requests (IP address, disk usage, ports, ...) are matched
  against a built-in table of checked commands for your system, so they answer instantly without
  loading a model. Anything else goes to the model, and its command is checked before it is
  shown (is the program on `PATH`, does the shell parse it, are the flags known); doubtful
  answers carry a warning.
- **Your system.** shelp reads `ID` and `ID_LIKE` in `/etc/os-release` and tells the model which
  kind of Linux it is. The older models (`g270-v2`, `g270`, `s135`) know only Debian/Ubuntu and
  macOS, so they answer for Debian on every Linux.
- **One binary, two roles.** `shelp` is both the CLI and a small background daemon. The first
  request starts the daemon, which loads the model (about a second) and answers over a
  private Unix socket (`$XDG_RUNTIME_DIR/shelp/daemon.sock`, or `shelp-<uid>/` with mode 0700 in
  `$TMPDIR` or `/tmp`). Later requests skip the load and answer in well under a second.
- **Idle unload.** After 300 seconds without a request (configurable), the daemon unloads the
  model and exits, so nothing stays in memory while you're not using it. One model is loaded
  at a time; asking for the other one swaps them.
- **Inference** uses [llama.cpp](https://github.com/ggml-org/llama.cpp) (compiled in, CPU only),
  greedy decoding, at most 200 tokens. The model files are 8-bit GGUF.
- **Model search path:** `$SHELP_MODEL_DIR`, `<shelp binary>/../share/shelp/models`,
  `~/.local/share/shelp/models`, `/usr/share/shelp/models`, `/usr/local/share/shelp/models`,
  `/opt/homebrew/share/shelp/models`. Files are named `shelp-g270-v4.gguf`,
  `shelp-s135.gguf`, `shelp-g270-v2.gguf` and `shelp-g270.gguf`.

- **File sizes come from your request.** The models are small and mix up numbers, so shelp puts the
  size you named into `find -size` itself. If the request can be read in more than one way ("all
  files except those over 1gb"), it leaves the command alone and shows a warning.

## Safety labels

Every answer carries one of three labels:

| Label | Meaning | What shelp does |
|---|---|---|
| `safe` | Read-only or easily undone (`ls`, `git status`, `mkdir`) | Shows it and puts it on your prompt |
| `confirm` | Deletes or overwrites data, uses `sudo`, kills processes, changes system state, exposes the network, runs a script from the internet | Shows a warning; read it carefully before running |
| `blocked` | Not something shelp will suggest (or not a shell task at all, e.g. "who are you") | Prints the explanation, no command, exit code 2 |

**Guardrails.** The label comes from the model, so shelp double-checks it against a built-in list of
risky patterns: deleting, overwriting or replacing files (also `cp`, `mv` and `>` when a file with
the same name can be there), changing or deleting data in a database, stopping processes and
services, `sudo`, disks, git history, Docker, Kubernetes and cloud resources, and scripts from the
internet. A `safe` answer that matches becomes `confirm`. A few commands that would wreck the whole
system, such as `rm -rf /`, are withheld (`blocked`). A label is only ever raised, never lowered,
and shelp itself never executes anything.

If you asked to find, show, move or copy something and the command deletes, a line that starts with
`⚠ CAREFUL` says so (`alert` in `--json`).

The list can't know every command, so a harmful one can still say `safe`: read each command before
you run it. See the [disclaimer](../DISCLAIMER.md) and [privacy](../PRIVACY.md).
