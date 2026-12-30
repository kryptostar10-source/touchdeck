#!/bin/bash
# Baut TouchDeck als .deb für Raye Linux (auch Ubuntu 26.04 und Verwandte).
#   bash packaging/build_deb.sh [AUSGABEORDNER]
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$SRC/dist}"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/touchdeck.py")"
REV="${DEB_REVISION:-raye1}"
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
R="$W/root"; chmod 755 "$W"
install -d "$R/DEBIAN" "$R/usr/bin" "$R/usr/share/"{touchdeck,applications,doc/touchdeck,icons/hicolor/512x512/apps}
cp -r "$SRC/icons" "$SRC/walls" "$SRC/web" "$SRC/touchdeck.py" "$SRC/touchdeck.png" "$R/usr/share/touchdeck/"
cp "$SRC/touchdeck.png" "$R/usr/share/icons/hicolor/512x512/apps/touchdeck.png"
cp "$SRC/icons/LICENSE-Pictogrammers.md" "$SRC/walls/QUELLEN.md" "$R/usr/share/doc/touchdeck/"
cat > "$R/usr/bin/touchdeck" <<'S'
#!/bin/sh
exec /usr/bin/python3 /usr/share/touchdeck/touchdeck.py "$@"
S
cat > "$R/usr/share/applications/touchdeck.desktop" <<'S'
[Desktop Entry]
Type=Application
Name=TouchDeck
GenericName=Touch launcher
GenericName[de]=Touch-Starter
Comment=Touch launcher for websites, programs and commands
Comment[de]=Touch-Starter für Webseiten, Programme und Befehle
Exec=touchdeck
Icon=touchdeck
Terminal=false
Categories=Utility;
StartupWMClass=touchdeck
S
cat > "$R/DEBIAN/control" <<S
Package: touchdeck
Version: $VERSION-$REV
Architecture: all
Maintainer: kryptostar10 <kryptostar10-source@users.noreply.github.com>
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Section: utils
Priority: optional
Homepage: https://github.com/kryptostar10-source/touchdeck
Depends: python3 (>= 3.10), python3-pyqt6, python3-pyqt6.qtwebengine, python3-pyqt6.sip, qt6-svg-plugins, qt6-wayland, libxcb-cursor0, fonts-noto-color-emoji
Recommends: ffmpeg, python3-pyqt6.qtmultimedia, playerctl, qrencode, fonts-inter, wireplumber | pulseaudio-utils
Description: Touch-Starter im Stil eines Stream Decks
 Kacheln fuer Weboberflaechen, Programme und Befehle, mit Widgets,
 Spotify-Steuerung und animierten Hintergruenden.
S
find "$R" -type d -exec chmod 755 {} +; find "$R" -type f -exec chmod 644 {} +
chmod 755 "$R/usr/bin/touchdeck"
mkdir -p "$OUT"
dpkg-deb --root-owner-group -Zxz --build "$R" "$OUT/touchdeck_${VERSION}-${REV}_all.deb"
