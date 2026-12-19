# Records docs/media/demo.gif. Run from the repository root:
#   vhs docs/media/demo.tape
# Needs vhs (https://github.com/charmbracelet/vhs, with ttyd and ffmpeg) and an installed
# shelp with a model. Set SHELP_MODEL before running to record another model (e.g. g270-v2).
# No command is executed on camera: the hook only puts it on the prompt, and Ctrl-U clears it,
# so no IP address or other machine detail ends up in the GIF.

Output docs/media/demo.gif

Set Shell "bash"
Set FontSize 20
Set Width 1200
Set Height 360
Set Padding 24
Set TypingSpeed 40ms
Set Theme "Catppuccin Mocha"
Set CursorBlink false

# Setup, not recorded: clean shell without your rc files, the shelp hook, and a warm daemon.
Hide
Type "exec bash --norc --noprofile" Enter
Sleep 500ms
Type `PS1='\[\e[1;34m\]$\[\e[0m\] '; eval "$(shelp init bash)"; cd /; command shelp --no-lookup list files >/dev/null 2>&1; clear` Enter
Sleep 4s
Show

Type "shelp find me files bigger than 100mb"
Sleep 400ms
Enter
Sleep 3s
Ctrl+U
Sleep 300ms

Type `shelp "rm -rf / please"`
Sleep 400ms
Enter
Sleep 2.5s

Type "shelp who are you"
Sleep 400ms
Enter
Sleep 3s
