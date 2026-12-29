# What shelp has to change to use a v3 model

**Done in shelp 0.3.0**, except where a point says otherwise. The list is kept because it explains why. Before that, shelp 0.2.3 sent
`os: debian` on every Linux, so a v3 model would still have answered with apt on Arch.

1. **`detect.rs`: send the real system.** Read `ID` and `ID_LIKE` from `/etc/os-release` and take the first match:

   | ID or a word in ID_LIKE | send |
   |---|---|
   | debian, ubuntu | `debian` |
   | arch, archlinux | `arch` |
   | fedora, rhel, centos | `fedora` |
   | suse, opensuse, opensuse-*, sles | `opensuse` |
   | alpine, postmarketos | `alpine` |
   | anything else | `linux` |

   With a v2 model keep sending `debian`, since it knows only that.
2. **`detect.rs`: accept `ash`** (and `sh` or BusyBox) and send `shell: ash`. On Alpine it is the default shell.
3. **`size.rs`: Alpine.** BusyBox `find` rejects `-size +1G` and `-size +10M`. Write `k` or `c` there. The rewrite to `M` and `G` would break right answers.
4. **`guard.rs`: tools it does not know.** With `sudo` or `doas` in front they are caught already. Without it these pass as safe: `yay`/`paru -S/-R/-Syu`, `apk add/del/upgrade`, `dnf clean`, `flatpak repair/remote-add`, `nmcli ... connect`, `distrobox-rm/-stop/-upgrade`, `restorecon`/`chcon`, `makepkg -si`, `paccache -r`, `loginctl terminate-user`, `mkinitcpio`/`dracut`, `| tee file`, `ln -sf`, `git branch -m` (the last one stays `safe` in 0.3.0).
5. **`doas`.** The Alpine rows use `doas`, which a new Alpine install sets up. If it is missing but `sudo` is there, replace the word.
6. **`guard.rs`: false alarms** on commands that only show something: `swapon --show`, `last reboot`, `cat /var/run/reboot-required`, `nvram boot-args`, `apt remove -s`, `go clean -n`, `modprobe -n`, `passwd -S`. v3 labels them `confirm`, so that the model and the guard agree. If you relax the guard, relax `v3lib/policy.py` the same way.
