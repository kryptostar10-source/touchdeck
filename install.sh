#!/bin/bash
# TouchDeck installieren (Raspberry Pi OS mit Desktop, Bookworm oder neuer)
#   bash install.sh             → als App im Menü und auf dem Desktop
#   bash install.sh --autostart → zusätzlich beim Hochfahren automatisch starten
#   bash install.sh --tailscale → zusätzlich Tailscale installieren (Fernzugriff)
#   bash install.sh --fan       → Lüftersteuerung als Dienst (läuft auch ohne TouchDeck)
#   bash install.sh --appletv   → pyatv für die Apple-TV-Fernbedienung
#   (mehrere zusammen geht auch: bash install.sh --autostart --tailscale --fan)
set -e

AUTOSTART=0
TAILSCALE=0
FAN=0
APPLETV=0
for arg in "$@"; do
    case "$arg" in
        --autostart) AUTOSTART=1 ;;
        --tailscale) TAILSCALE=1 ;;
        --fan) FAN=1 ;;
        --appletv) APPLETV=1 ;;
        *) echo "Unbekannte Option: $arg (möglich: --autostart, --tailscale, --fan, --appletv)"; exit 1 ;;
    esac
done

APP_DIR="$(cd "$(dirname "$0")" && pwd)"   # die App läuft direkt aus diesem Ordner

echo "==> Pakete installieren …"
sudo apt update
sudo apt install -y playerctl || true   # Musik-Leiste (Spotify & Co.)
sudo apt install -y qrencode || true    # QR-Code für die Tailscale-Anmeldung
sudo apt install -y fonts-inter || true  # moderne Schrift „Inter“ für das Aussehen ab Version 6
if apt-cache show python3-pyqt6.qtwebengine >/dev/null 2>&1; then
    sudo apt install -y python3-pyqt6 python3-pyqt6.qtwebengine fonts-noto-color-emoji
    sudo apt install -y qt6-svg-plugins || true            # für SVG-Symbole, optional
    sudo apt install -y libxcb-cursor0 qt6-wayland || true  # Anzeige unter X11/Wayland
else
    sudo apt install -y python3-pyqt5 python3-pyqt5.qtwebengine fonts-noto-color-emoji
    sudo apt install -y libqt5svg5 qtwayland5 || true
fi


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

if [ "$AUTOSTART" = 1 ]; then
    echo "==> Autostart einschalten …"
    mkdir -p "$HOME/.config/autostart"
    echo "$DESKTOP" > "$HOME/.config/autostart/touchdeck.desktop"
else
    rm -f "$HOME/.config/autostart/touchdeck.desktop"   # alten Autostart entfernen
fi

# Tailscale: auf Wunsch installieren (offizielles Skript von tailscale.com)
if [ "$TAILSCALE" = 1 ] && ! command -v tailscale >/dev/null 2>&1; then
    echo "==> Tailscale installieren …"
    curl -fsSL https://tailscale.com/install.sh | sh
    command -v tailscale >/dev/null 2>&1 || echo "    Tailscale konnte nicht installiert werden (Internet?)."
fi
# Damit TouchDeck Tailscale verbinden, trennen und den Exit-Node wählen darf (ohne sudo)
if command -v tailscale >/dev/null 2>&1; then
    echo "==> TouchDeck darf Tailscale steuern (Benutzer $USER als Operator) …"
    sudo tailscale set --operator="$USER" || \
        echo "    Ging gerade nicht – später im Terminal: sudo tailscale set --operator=$USER"
fi

# Damit die Docker-Buttons ohne sudo funktionieren
if command -v docker >/dev/null 2>&1 && ! id -nG "$USER" | grep -qw docker; then
    echo "==> Benutzer $USER zur Gruppe docker hinzufügen (wirkt nach dem nächsten Neustart) …"
    sudo usermod -aG docker "$USER"
fi

# Ruhemodus: TouchDeck darf die Hintergrundbeleuchtung des Displays schalten (ohne sudo)
echo "==> Ruhemodus: Bildschirm-Beleuchtung für die Gruppe video freigeben …"
RULE=/etc/udev/rules.d/90-touchdeck-backlight.rules
echo 'SUBSYSTEM=="backlight", RUN+="/bin/sh -c '"'"'chgrp video /sys%p/brightness /sys%p/bl_power; chmod g+w /sys%p/brightness /sys%p/bl_power'"'"'"' \
    | sudo tee "$RULE" >/dev/null && sudo udevadm control --reload && \
    sudo udevadm trigger --subsystem-match=backlight || echo "    Ging gerade nicht – der Ruhemodus macht den Bildschirm dann nur schwarz."
if ! id -nG "$USER" | grep -qw video; then
    sudo usermod -aG video "$USER"
fi
sudo apt install -y wlopm >/dev/null 2>&1 || true   # Bildschirm aus bei HDMI-Displays unter Wayland

# Lüfter: als eigener Dienst, damit er auch geregelt wird, wenn TouchDeck nicht läuft
if [ "$FAN" = 1 ]; then
    echo "==> Lüftersteuerung als Dienst einrichten (GPIO, Einstellungen in TouchDeck) …"
    if getent group gpio >/dev/null && ! id -nG "$USER" | grep -qw gpio; then
        sudo usermod -aG gpio "$USER" || true
    fi
    mkdir -p "$HOME/.config/systemd/user"
    cat > "$HOME/.config/systemd/user/touchdeck-fan.service" <<UNIT
[Unit]
Description=TouchDeck Lüftersteuerung

[Service]
ExecStart=/usr/bin/python3 $APP_DIR/touchdeck.py --fan
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
UNIT
    sudo loginctl enable-linger "$USER" || true          # läuft auch ohne Anmeldung
    systemctl --user daemon-reload && systemctl --user enable --now touchdeck-fan.service && \
        echo "    ✓ Lüfter-Dienst läuft (Status: systemctl --user status touchdeck-fan)" || \
        echo "    Ging gerade nicht – nach dem Neustart: systemctl --user enable --now touchdeck-fan"
fi

# Apple TV: pyatv (atvremote) in einer eigenen Umgebung über pipx
if [ "$APPLETV" = 1 ]; then
    echo "==> pyatv für die Apple-TV-Fernbedienung installieren …"
    sudo apt install -y pipx && pipx install pyatv && \
        echo "    ✓ pyatv installiert – in TouchDeck auf der Fernbedienung „Koppeln“ tippen" || \
        echo "    pyatv ließ sich nicht installieren (Internet?)"
fi

echo
echo "Fertig! TouchDeck findest du im Menü unter Zubehör und auf dem Desktop."
echo "Direkt starten: python3 $APP_DIR/touchdeck.py"
if command -v tailscale >/dev/null 2>&1 && ! tailscale status >/dev/null 2>&1; then
    echo "Tailscale anmelden: in TouchDeck auf die Tailscale-Kachel tippen → „Anmelden“ → QR-Code mit dem Handy scannen."
fi
