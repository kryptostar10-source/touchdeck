#!/bin/bash
# TouchDeck installieren (Raspberry Pi OS, Bookworm oder neuer)
set -e

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="$HOME/touchdeck"

echo "==> Pakete installieren …"
sudo apt update
if apt-cache show python3-pyqt6.qtwebengine >/dev/null 2>&1; then
    sudo apt install -y python3-pyqt6 python3-pyqt6.qtwebengine fonts-noto-color-emoji
    sudo apt install -y qt6-svg-plugins || true   # für SVG-Symbole, optional
    sudo apt install -y libxcb-cursor0 qt6-wayland || true  # Anzeige unter X11/Wayland
else
    sudo apt install -y python3-pyqt5 python3-pyqt5.qtwebengine fonts-noto-color-emoji
    sudo apt install -y libqt5svg5 || true        # für SVG-Symbole, optional
fi

echo "==> App nach $APP_DIR kopieren …"
mkdir -p "$APP_DIR"
cp "$SRC_DIR/touchdeck.py" "$APP_DIR/touchdeck.py"
chmod +x "$APP_DIR/touchdeck.py"

echo "==> Autostart und Menüeintrag anlegen …"
mkdir -p "$HOME/.config/autostart" "$HOME/.local/share/applications"
DESKTOP="[Desktop Entry]
Type=Application
Name=TouchDeck
Comment=Touch-Starter für Webseiten, Programme und Befehle
Exec=/usr/bin/python3 $APP_DIR/touchdeck.py
Icon=input-tablet
Terminal=false
Categories=Utility;"
echo "$DESKTOP" > "$HOME/.config/autostart/touchdeck.desktop"
echo "$DESKTOP" > "$HOME/.local/share/applications/touchdeck.desktop"

# Damit die Docker-Buttons ohne sudo funktionieren
if command -v docker >/dev/null 2>&1 && ! id -nG "$USER" | grep -qw docker; then
    echo "==> Benutzer $USER zur Gruppe docker hinzufügen …"
    sudo usermod -aG docker "$USER"
fi

echo
echo "Fertig! TouchDeck startet ab jetzt automatisch nach dem Hochfahren."
echo "Jetzt einmal neu starten:  sudo reboot"
echo "Oder direkt testen:        python3 $APP_DIR/touchdeck.py"
