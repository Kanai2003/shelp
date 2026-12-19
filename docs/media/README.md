# Demo media

`demo.gif` (used by the top-level README) shows the bash hook: a `safe` answer placed on the
next prompt, a refused request, and an identity question. The current GIF was cut from two
screen recordings (dead time trimmed, typing sped up, `user@host` masked in the prompt);
[`demo.tape`](demo.tape) records the same scenes with [vhs](https://github.com/charmbracelet/vhs).

Record it again, from the repository root, with shelp and a model installed:

```sh
vhs docs/media/demo.tape
```

Record with another model: `SHELP_MODEL=g270-v2 vhs docs/media/demo.tape`.

Without installing vhs, using its Docker image (Linux, shelp installed in `/usr/bin`):

```sh
docker run --rm -v "$PWD":/vhs -v /usr/bin/shelp:/usr/local/bin/shelp:ro \
  -v ~/.local/share/shelp/models:/root/.local/share/shelp/models:ro \
  -e SHELP_MODEL=g270-v2 ghcr.io/charmbracelet/vhs docs/media/demo.tape
```

Install vhs (it also needs `ttyd` and `ffmpeg`): `brew install vhs` on macOS, or on
Debian/Ubuntu `sudo apt install ffmpeg`, then `go install github.com/charmbracelet/vhs@latest`
and ttyd from <https://github.com/tsl0922/ttyd/releases>.

The tape uses a clean bash (`--norc`) with the shelp hook. It never runs a suggested command
(each one is cleared with Ctrl-U), so no IP address or other machine detail ends up in the
GIF. Check the last frames before committing anyway.
