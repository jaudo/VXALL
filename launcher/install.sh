#!/usr/bin/env bash
# Puts the launcher window in the app grid. Everything it writes goes under
# your home, without sudo (one step with sudo is yours to run: see below).
#
#   install.sh            install (or install again after moving the folder)
#   install.sh --remove   take it all out again
#   install.sh --profile  print the AppArmor profile (see below)
#
# The app is installed as "VXALL", command "vxall". A folder "brand" beside
# this file (brand.json, icon.png) gives it another name and icon: see
# bridge.py. With <id> the app's id (local.vxall.Launcher) it writes:
#   ~/.local/bin/<command>                            starts app.py
#   ~/.local/share/applications/<id>.desktop          the entry in the app grid
#   ~/.local/share/icons/hicolor/scalable/apps/<id>.svg       the drawn icon, or
#   ~/.local/share/icons/hicolor/{512x512,256x256}/apps/<id>.png   the brand's
#
# The app runs from this folder: it starts only while this drive is mounted.
#
# The one step that does need sudo, on Ubuntu 24.04 and later: the page is drawn
# by WebKit, which keeps it in a sandbox, and AppArmor lets only programs with
# a profile make one. The profile does for this app what Ubuntu's own
# /etc/apparmor.d/epiphany does for its browser: a name, and "userns".
#   add:   install.sh --profile | sudo tee /etc/apparmor.d/<command>-launcher >/dev/null
#          sudo apparmor_parser -r /etc/apparmor.d/<command>-launcher
#   undo:  sudo apparmor_parser -R /etc/apparmor.d/<command>-launcher
#          sudo rm /etc/apparmor.d/<command>-launcher
set -euo pipefail

HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
# The app's names (bridge.brand(): the published ones, or the brand folder's).
mapfile -t NAMES < <(/usr/bin/python3 -I -c '
import sys
sys.path.insert(0, sys.argv[1])
import bridge
names = bridge.brand()
print(names["name"], names["id"], names["command"], names["profile"], sep="\n")' "$HERE")
[ "${#NAMES[@]}" = 4 ] || { echo "could not read the app's names (python3 $HERE/bridge.py)" >&2; exit 1; }
NAME="${NAMES[0]}"
ID="${NAMES[1]}"
COMMAND="${NAMES[2]}"
PROFILE="${NAMES[3]}"
BRAND="${LAUNCHER_BRAND:-$HERE/brand}"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN="$HOME/.local/bin/$COMMAND"
ENTRY="$DATA/applications/$ID.desktop"
ICONS="$DATA/icons/hicolor"
BIG="$ICONS/512x512/apps/$ID.png"
PNG="$ICONS/256x256/apps/$ID.png"
SVG="$ICONS/scalable/apps/$ID.svg"

profile() {
  printf '%s\n' \
    "# Lets the $NAME launcher window (WebKit) make its sandbox. It allows everything," \
    "# as \"unconfined\" does, and user namespaces besides. From $HERE/install.sh." \
    "" \
    "abi <abi/4.0>," \
    "include <tunables/global>" \
    "" \
    "profile $PROFILE /{${BIN#/},${HERE#/}/app.py} flags=(unconfined) {" \
    "  userns," \
    "" \
    "  include if exists <local/$PROFILE>" \
    "}"
}

if [ "${1:-}" = "--profile" ]; then
  profile
  exit 0
fi

refresh() {
  update-desktop-database "$DATA/applications" 2>/dev/null || true
  gtk-update-icon-cache -q -t -f "$ICONS" 2>/dev/null || true
}

if [ "${1:-}" = "--remove" ]; then
  # Only the wrapper this script wrote, not another program of the same name.
  if [ -e "$BIN" ] && ! /usr/bin/grep -q -F 'install.sh)' "$BIN"; then
    echo "left alone: $BIN is not this app's wrapper" >&2
  else
    rm -f "$BIN"
  fi
  rm -f "$ENTRY" "$BIG" "$PNG" "$SVG"
  refresh
  echo "removed: $NAME is out of the app grid (the launcher folder is untouched)"
  if [ -e "/etc/apparmor.d/$PROFILE" ]; then
    echo "the AppArmor profile is still there; to take it out:"
    echo "  sudo apparmor_parser -R /etc/apparmor.d/$PROFILE && sudo rm /etc/apparmor.d/$PROFILE"
  fi
  exit 0
fi
if [ $# -gt 0 ]; then
  echo "usage: $0 [--remove | --profile]" >&2
  exit 2
fi

[ -f "$HERE/ui/dist/index.html" ] || {
  echo "no built page: (cd $HERE/ui && npm install && npm run build)" >&2
  exit 1
}
/usr/bin/python3 -c '
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1"); gi.require_version("WebKit", "6.0")
' 2>/dev/null || {
  echo "missing GTK 4 / libadwaita / WebKitGTK 6.0 for Python:" >&2
  echo "  sudo apt install gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-webkit-6.0 python3-gi" >&2
  exit 1
}
if [ -e "$BIN" ] && ! /usr/bin/grep -q -F 'install.sh)' "$BIN"; then
  echo "$BIN exists and is another program: not overwritten" >&2
  exit 1
fi

mkdir -p "$(dirname "$BIN")" "$(dirname "$ENTRY")" "$(dirname "$BIG")" "$(dirname "$PNG")" "$(dirname "$SVG")"

cat > "$BIN" <<EOF
#!/bin/sh
# The $NAME launcher window (written by $HERE/install.sh).
APP="$HERE/app.py"
if [ ! -f "\$APP" ]; then
  notify-send -i $ID "$NAME" "The drive with the game is not mounted (\$APP)." 2>/dev/null
  echo "$COMMAND: \$APP not found (is the drive mounted?)" >&2
  exit 1
fi
exec /usr/bin/python3 "\$APP" "\$@"
EOF
chmod +x "$BIN"

# One icon: the brand's picture, or the one drawn for this app (the other is
# taken out, or it could be picked first).
if [ -f "$BRAND/icon.png" ]; then
  rm -f "$SVG"
  cp "$BRAND/icon.png" "$BIG"
  /usr/bin/python3 - "$BRAND/icon.png" "$PNG" <<'PY'
import sys
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
GdkPixbuf.Pixbuf.new_from_file_at_size(sys.argv[1], 256, 256).savev(sys.argv[2], "png", [], [])
PY
  SHOWN="$BIG"$'\n'"  $PNG"
else
  rm -f "$BIG" "$PNG"
  cp "$HERE/icon.svg" "$SVG"
  SHOWN="$SVG"
fi

cat > "$ENTRY" <<EOF
[Desktop Entry]
Type=Application
Name=$NAME
Comment=Start the game with the chosen build and settings
Exec=$BIN
Icon=$ID
Terminal=false
Categories=Game;
StartupNotify=true
StartupWMClass=$ID
EOF
desktop-file-validate "$ENTRY"
refresh

echo "installed: $NAME is in the app grid (also: $COMMAND in a terminal)"
echo "  $BIN"
echo "  $ENTRY"
echo "  $SHOWN"
echo "remove with: $HERE/install.sh --remove"

restricted="$(cat /proc/sys/kernel/apparmor_restrict_unprivileged_userns 2>/dev/null || echo 0)"
step="$HERE/install.sh --profile | sudo tee /etc/apparmor.d/$PROFILE >/dev/null && sudo apparmor_parser -r /etc/apparmor.d/$PROFILE"
if [ "$restricted" != 1 ] || profile | cmp -s - "/etc/apparmor.d/$PROFILE" 2>/dev/null; then
  :
elif /usr/bin/grep -q -F "${BIN#/}" "/etc/apparmor.d/$PROFILE" 2>/dev/null; then
  # The profile there names the wrapper, which is how the app grid starts it.
  echo
  echo "the AppArmor profile names another folder for app.py: $NAME from the app grid and \"$COMMAND\" work as they are;"
  echo "only to start $HERE/app.py itself, load it again:"
  echo "  $step"
else
  echo
  echo "one step left, with your password (AppArmor: lets this app make the sandbox its page runs in):"
  echo "  $step"
  echo "until then the app opens on a window that says the same."
fi
