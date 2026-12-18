#!/bin/sh
# uninstall.sh: remove shelp installed by shelp-macos-arm64.pkg.
#
# Usage:
#   sudo /usr/local/share/shelp/uninstall.sh [--dry-run] [-y]
#   (the .pkg installs this script there; it is also packaging/macos/uninstall.sh in the repo)
#
#   --dry-run   print what would be removed; change nothing
#   -y, --yes   do not ask for confirmation
#
# Removes /usr/local/bin/shelp, /usr/local/share/shelp (the bundled model and this script),
# /usr/local/share/doc/shelp, then runs `pkgutil --forget io.github.shelp-cli.shelp`.
# Does NOT touch Homebrew installs, ~/.config/shelp, ~/.local/share/shelp, or the
# `eval "$(shelp init zsh)"` line in your shell rc file (remove that yourself).
# Exit codes: 0 ok, 1 error, 2 usage.
set -eu

IDENT="io.github.shelp-cli.shelp"
DRY=0
YES=0
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;;
    -y|--yes) YES=1 ;;
    -h|--help) sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "uninstall.sh: unknown option: $a" >&2; exit 2 ;;
  esac
done

PATHS="/usr/local/bin/shelp /usr/local/share/shelp /usr/local/share/doc/shelp"

if [ "$DRY" = 1 ]; then
  for p in $PATHS; do echo "would remove $p"; done
  echo "would run: pkgutil --forget $IDENT"
  exit 0
fi

if [ "$(id -u)" != 0 ]; then
  echo "uninstall.sh: needs root; re-running with sudo" >&2
  exec sudo sh "$0" "$@"
fi

if [ "$YES" = 0 ] && [ -t 0 ]; then
  printf 'Remove shelp (%s)? [y/N] ' "$PATHS"
  read -r ans || ans=""
  case "$ans" in y|Y|yes|YES) ;; *) echo "aborted"; exit 1 ;; esac
fi

# Stop a running background model server for the invoking user (best effort).
if [ -x /usr/local/bin/shelp ] && [ -n "${SUDO_USER:-}" ]; then
  sudo -u "$SUDO_USER" /usr/local/bin/shelp stop >/dev/null 2>&1 || true
fi

for p in $PATHS; do
  if [ -e "$p" ] || [ -L "$p" ]; then
    rm -rf "$p"
    echo "removed $p"
  fi
done

if pkgutil --pkg-info "$IDENT" >/dev/null 2>&1; then
  pkgutil --forget "$IDENT"
else
  echo "package receipt $IDENT not found (already forgotten)"
fi
echo "shelp uninstalled. Your own files in ~/.config/shelp and ~/.local/share/shelp were kept."
