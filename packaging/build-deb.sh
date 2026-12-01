#!/usr/bin/env bash
# Builds the Debian package of VXALL from this folder's files:
#
#   packaging/build-deb.sh [FOLDER-FOR-THE-PACKAGE]     (default: the current folder)
#
# gives vxall_<version>-<revision>_all.deb (DEB_REVISION, default 1). It needs
# dpkg-deb only, no root, and builds nothing: the package holds the same
# files as the repository.
#
# What the package does once installed (sudo apt install ./vxall_….deb):
#   /usr/bin/vxall                       the command (packaging/vxall: read its head)
#   /usr/share/vxall/tree                the launcher, the launch scripts, setup/
#   /usr/share/applications, icons       the entry in the app grid
#   /etc/apparmor.d/vxall                the profile that lets WebKit make its
#                                        sandbox, loaded when the package is set up
#   Depends                              what the window needs
#   Recommends                           what setup/setup.sh asks for ("packages")
# The app's own name and pictures (launcher/brand) are for install.sh; the
# package always installs as VXALL.
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
OUT="$(cd "${1:-.}" && pwd)"
REVISION="${DEB_REVISION:-1}"
MAINTAINER="${DEB_MAINTAINER:-jaudo <9949013+jaudo@users.noreply.github.com>}"
die() { echo "build-deb: $*" >&2; exit 1; }

VERSION=$(sed -n 's/^  "version": "\(.*\)",$/\1/p' "$ROOT/launcher/ui/package.json" | head -n 1)
[ -n "$VERSION" ] || die "no version in launcher/ui/package.json"
[ -f "$ROOT/launcher/ui/dist/index.html" ] || die "no built page (cd launcher/ui && npm install && npm run build)"
command -v dpkg-deb >/dev/null || die "dpkg-deb is needed"

umask 022
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
P="$STAGE/vxall"
TREE="$P/usr/share/vxall/tree"
mkdir -p "$P/DEBIAN" "$P/usr/bin" "$TREE" "$P/usr/share/applications" \
  "$P/usr/share/icons/hicolor/scalable/apps" "$P/usr/share/doc/vxall" "$P/etc/apparmor.d"

# The tree: what a clone has, without what only the repository needs.
(cd "$ROOT" && tar -c \
    --exclude=node_modules --exclude=__pycache__ --exclude=launcher/brand \
    launcher setup coast-main.sh coast-latest.sh victory-play-coasting.sh victory-session.sh \
    coasting-build.sh victory-gui.py victory-data/toolchain/env.sh README.md) | tar -x -C "$TREE"
(cd "$TREE" && find . -type f | sed 's|^\./||' | LC_ALL=C sort) > "$P/usr/share/vxall/files"
printf '%s\n' "$VERSION-$REVISION" > "$P/usr/share/vxall/version"

install -m 755 "$ROOT/packaging/vxall" "$P/usr/bin/vxall"
install -m 644 "$ROOT/launcher/icon.svg" "$P/usr/share/icons/hicolor/scalable/apps/local.vxall.Launcher.svg"
install -m 644 "$ROOT/packaging/deb/local.vxall.Launcher.desktop" "$P/usr/share/applications/local.vxall.Launcher.desktop"
install -m 644 "$ROOT/packaging/deb/apparmor" "$P/etc/apparmor.d/vxall"
install -m 644 "$ROOT/packaging/deb/copyright" "$P/usr/share/doc/vxall/copyright"
install -m 644 "$ROOT/README.md" "$ROOT/setup/SETUP.md" "$P/usr/share/doc/vxall/"
install -m 755 "$ROOT/packaging/deb/postinst" "$ROOT/packaging/deb/postrm" "$P/DEBIAN/"
printf '/etc/apparmor.d/vxall\n' > "$P/DEBIAN/conffiles"

# Modes that do not depend on how the folder was checked out.
find "$P" -type d -exec chmod 755 {} +
find "$P" -type f ! -path "$P/DEBIAN/*" -perm /111 -exec chmod 755 {} +
find "$P" -type f ! -path "$P/DEBIAN/*" ! -perm /111 -exec chmod 644 {} +

SIZE=$(du -sk --exclude=DEBIAN "$P" | cut -f1)
sed -e "s/@VERSION@/$VERSION-$REVISION/" -e "s/@SIZE@/$SIZE/" -e "s/@MAINTAINER@/$MAINTAINER/" \
  "$ROOT/packaging/deb/control.in" > "$P/DEBIAN/control"
(cd "$P" && find usr etc -type f -exec md5sum {} + | LC_ALL=C sort -k 2) > "$P/DEBIAN/md5sums"
chmod 644 "$P/DEBIAN/control" "$P/DEBIAN/md5sums" "$P/DEBIAN/conffiles"

DEB="$OUT/vxall_${VERSION}-${REVISION}_all.deb"
SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$ROOT" log -1 --format=%ct 2>/dev/null || date +%s)}" \
  dpkg-deb --root-owner-group -Zxz --build "$P" "$DEB" >/dev/null
echo "build-deb: $DEB ($(du -h "$DEB" | cut -f1), sha256 $(sha256sum "$DEB" | cut -c1-16)…)"
