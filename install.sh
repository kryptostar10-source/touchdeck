#!/bin/bash
# TouchDeck installieren (Raspberry Pi OS mit Desktop, Bookworm oder neuer)
#   bash install.sh             → als App im Menü und auf dem Desktop
#   bash install.sh --autostart → zusätzlich beim Hochfahren automatisch starten
set -e

APP_DIR="$(cd "$(dirname "$0")" && pwd)"   # die App läuft direkt aus diesem Ordner

echo "==> Pakete installieren …"
sudo apt update
sudo apt install -y playerctl || true   # Musik-Leiste (Spotify & Co.)
if apt-cache show python3-pyqt6.qtwebengine >/dev/null 2>&1; then
    sudo apt install -y python3-pyqt6 python3-pyqt6.qtwebengine fonts-noto-color-emoji
    sudo apt install -y qt6-svg-plugins || true            # für SVG-Symbole, optional
    sudo apt install -y libxcb-cursor0 qt6-wayland || true  # Anzeige unter X11/Wayland
else
    sudo apt install -y python3-pyqt5 python3-pyqt5.qtwebengine fonts-noto-color-emoji
    sudo apt install -y libqt5svg5 qtwayland5 || true
fi

chmod +x "$APP_DIR/touchdeck.py"

DESKTOP="[Desktop Entry]
Type=Application
Name=TouchDeck
Comment=Touch-Starter für Webseiten, Programme und Befehle
Exec=/usr/bin/python3 $APP_DIR/touchdeck.py
Icon=$APP_DIR/touchdeck.png
Terminal=false
Categories=Utility;
StartupWMClass=touchdeck"

echo "==> Menüeintrag anlegen (Menü → Zubehör → TouchDeck) …"
mkdir -p "$HOME/.local/share/applications"
echo "$DESKTOP" > "$HOME/.local/share/applications/touchdeck.desktop"

echo "==> Verknüpfung auf dem Desktop anlegen …"
DESK_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$DESK_DIR" ]; then
    echo "$DESKTOP" > "$DESK_DIR/touchdeck.desktop"
    chmod +x "$DESK_DIR/touchdeck.desktop"
    gio set "$DESK_DIR/touchdeck.desktop" metadata::trusted true 2>/dev/null || true
fi

if [ "$1" = "--autostart" ]; then
    echo "==> Autostart einschalten …"
    mkdir -p "$HOME/.config/autostart"
    echo "$DESKTOP" > "$HOME/.config/autostart/touchdeck.desktop"
else
    rm -f "$HOME/.config/autostart/touchdeck.desktop"   # alten Autostart entfernen
fi

# Damit die Docker-Buttons ohne sudo funktionieren
if command -v docker >/dev/null 2>&1 && ! id -nG "$USER" | grep -qw docker; then
    echo "==> Benutzer $USER zur Gruppe docker hinzufügen (wirkt nach dem nächsten Neustart) …"
    sudo usermod -aG docker "$USER"
fi

echo
echo "Fertig! TouchDeck findest du im Menü unter Zubehör und auf dem Desktop."
echo "Direkt starten: python3 $APP_DIR/touchdeck.py"
