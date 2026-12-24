# Privacy

shelp works on your computer. It has no account, no analytics and no telemetry, and the program
itself makes no network connections.

**What you ask stays on your computer.** Your request goes from the `shelp` command to a small
background process of your own user, through a private local socket. Neither one sends it anywhere,
and shelp keeps no history of requests or answers.

**What is on your disk:**

- your shell's own history has the `shelp ...` lines you type, like any other command. With the
  shell hook, it also gets each suggested command, so that you can press Up to bring it back;
- `shelp/` in `$XDG_RUNTIME_DIR`, or `shelp-<your user id>/` in your temporary folder: the socket,
  a process id and a log that only you can read. The log holds errors, not requests. If you set
  `SHELP_DEBUG` yourself, it also holds the model's answers;
- `~/.config/shelp/config.toml`, if you create it.

**What the installer downloads.** `install.sh` gets shelp, the model and the checksums from GitHub.
On a Mac, and for the `g270` model, the model comes from Hugging Face. As with any download, those
sites see your IP address and handle it under their own privacy policies
([GitHub](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement),
[Hugging Face](https://huggingface.co/privacy)). They also count downloads, and the project can see
those totals. The installer sends nothing else, and shelp doesn't check for updates.

**What a suggested command does is up to that command.** Some use the internet once you run them,
for example to look up your public IP address.

**Issues on GitHub are public.** Before you report a wrong answer, take out names, passwords and
anything else you don't want others to see.
