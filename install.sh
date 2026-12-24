#!/bin/bash
# TouchDeck installieren – Raspberry Pi OS, Debian/Ubuntu/Mint, Arch/CachyOS/Manjaro/EndeavourOS,
# Fedora und openSUSE. (Mac: install-mac.sh, Windows: install-windows.ps1)
#
#   bash install.sh             → als App im Menü und auf dem Desktop
#   bash install.sh --autostart → zusätzlich beim Anmelden automatisch starten
#   bash install.sh --tailscale → zusätzlich Tailscale installieren (Fernzugriff)
#   bash install.sh --fan       → Lüftersteuerung als Dienst (nur Raspberry Pi)
#   bash install.sh --appletv   → pyatv für die Apple-TV-Fernbedienung
#   (mehrere zusammen geht auch: bash install.sh --autostart --tailscale --fan)
#
# Ohne vorher etwas herunterzuladen:
#   curl -fsSL https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/install.sh | bash
#   (holt TouchDeck nach ~/touchdeck und installiert es von dort; später aktualisieren mit
#    cd ~/touchdeck && git pull && bash install.sh)
set -e

REPO_URL="https://github.com/kryptostar10-source/touchdeck"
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

if [ "$(uname -s)" = "Darwin" ]; then
    echo "Auf dem Mac bitte so installieren:"
    echo "  curl -fsSL https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/install-mac.sh | bash"
    exit 1
fi
if [ "$(id -u)" = "0" ]; then
    echo "Bitte als normaler Benutzer starten (ohne sudo) – nach dem Passwort fragt das Skript selbst."
    exit 1
fi

# Paketverwaltung erkennen
if command -v apt-get >/dev/null 2>&1; then PM=apt
elif command -v pacman >/dev/null 2>&1; then PM=pacman
elif command -v dnf >/dev/null 2>&1; then PM=dnf
elif command -v zypper >/dev/null 2>&1; then PM=zypper
else PM=none
fi
pkg() {                                   # Pakete installieren (Fehler = Abbruch)
    case "$PM" in
        apt) sudo apt-get install -y "$@" ;;
        pacman) sudo pacman -S --needed --noconfirm "$@" ;;
        dnf) sudo dnf install -y "$@" ;;
        zypper) sudo zypper --non-interactive install "$@" ;;
        *) return 1 ;;
    esac
}
try_pkg() { pkg "$@" >/dev/null 2>&1 || true; }   # schön, aber nicht nötig

# Ohne TouchDeck-Ordner gestartet (per curl)? Dann erst holen und von dort weitermachen.
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ -z "$SELF_DIR" ] || [ ! -f "$SELF_DIR/touchdeck.py" ]; then
    DEST="$HOME/touchdeck"
    if ! command -v git >/dev/null 2>&1; then
        echo "==> git installieren …"
        [ "$PM" = apt ] && sudo apt-get update
        pkg git
    fi
    if [ -d "$DEST/.git" ]; then
        echo "==> TouchDeck in $DEST aktualisieren …"
        git -C "$DEST" pull --ff-only
    else
        echo "==> TouchDeck nach $DEST holen …"
        git clone --depth 1 "$REPO_URL" "$DEST"
    fi
    exec bash "$DEST/install.sh" "$@"
fi

APP_DIR="$SELF_DIR"                 # die App läuft direkt aus diesem Ordner
IS_PI=0
grep -qi "raspberry pi" /proc/device-tree/model 2>/dev/null && IS_PI=1
PYTHON=/usr/bin/python3
[ -x "$PYTHON" ] || PYTHON="$(command -v python3 || echo python3)"

echo "==> Pakete installieren ($PM) …"
case "$PM" in
    apt)
        sudo apt-get update
        try_pkg playerctl          # Musik-Leiste (Spotify & Co.)
        try_pkg qrencode           # QR-Code für die Tailscale-Anmeldung
        try_pkg fonts-inter        # moderne Schrift „Inter“
        if apt-cache show python3-pyqt6.qtwebengine >/dev/null 2>&1; then
            sudo apt-get install -y python3-pyqt6 python3-pyqt6.qtwebengine fonts-noto-color-emoji
            try_pkg qt6-svg-plugins                    # SVG-Symbole
            try_pkg libxcb-cursor0
            try_pkg qt6-wayland                        # Anzeige unter Wayland
        else
            sudo apt-get install -y python3-pyqt5 python3-pyqt5.qtwebengine fonts-noto-color-emoji
            try_pkg libqt5svg5
            try_pkg qtwayland5
        fi
        ;;
    pacman)
        sudo pacman -S --needed --noconfirm python-pyqt6 python-pyqt6-webengine qt6-wayland qt6-svg noto-fonts-emoji
        try_pkg playerctl
        try_pkg qrencode
        try_pkg inter-font
        ;;
    dnf)
        try_pkg python3-pyqt6
        try_pkg python3-pyqt6-webengine
        try_pkg qt6-qtwayland
        try_pkg qt6-qtsvg
        try_pkg google-noto-color-emoji-fonts
        try_pkg playerctl
        try_pkg qrencode
        try_pkg rsms-inter-fonts
        ;;
    zypper)
        try_pkg python3-PyQt6
        try_pkg python3-PyQt6-WebEngine
        try_pkg qt6-wayland
        try_pkg google-noto-coloremoji-fonts
        try_pkg playerctl
        try_pkg qrencode
        ;;
    *)
        echo "    Keine bekannte Paketverwaltung – versuche es gleich mit einer eigenen Python-Umgebung."
        ;;
esac

# Animierte Hintergründe (Videos aus EarnWatch): am sparsamsten mit ffmpeg (eigener Prozess mit niedriger
# Priorität), sonst über Qt Multimedia. Nicht am Pi – dort zeigen sie ihr Standbild.
if [ "$IS_PI" = 0 ]; then
    echo "==> ffmpeg und Qt Multimedia für die animierten Hintergründe …"
    case "$PM" in
        apt)
            for p in ffmpeg python3-pyqt6.qtmultimedia qt6-ffmpeg-multimedia-plugin \
                     qt6-gstreamer-multimedia-plugin gstreamer1.0-plugins-good gstreamer1.0-libav; do
                try_pkg "$p"
            done
            ;;
        pacman) try_pkg ffmpeg; try_pkg qt6-multimedia-ffmpeg ;;
        dnf) try_pkg ffmpeg-free; try_pkg qt6-qtmultimedia ;;
        zypper) try_pkg ffmpeg; try_pkg qt6-multimedia ;;
    esac
fi

# Eigene Python-Umgebung (.venv) mit aktuellem Qt von PyPI
make_venv() {
    if [ "$PM" = apt ]; then
        try_pkg python3-venv
        try_pkg libxcb-cursor0         # braucht das Qt von PyPI unter X11
        try_pkg libxkbcommon-x11-0
    fi
    "$PYTHON" -m venv "$APP_DIR/.venv" && \
        "$APP_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -q -r "$APP_DIR/packaging/requirements-app.txt"
}
video_ok() {                           # spielt dieses Python/Qt die Videos ab? (ohne Bildschirm geprüft)
    QT_QPA_PLATFORM=offscreen timeout 40 "$1" "$APP_DIR/touchdeck.py" --probe-video >/dev/null 2>&1
}

# Hat das System PyQt mit Browser-Teil? Sonst eine eigene Umgebung mit den Paketen von PyPI.
if ! "$PYTHON" -c "import PyQt6.QtWebEngineWidgets" >/dev/null 2>&1 && \
   ! "$PYTHON" -c "import PyQt5.QtWebEngineWidgets" >/dev/null 2>&1; then
    echo "==> PyQt fehlt im System – richte eine eigene Python-Umgebung ein ($APP_DIR/.venv) …"
    make_venv
    PYTHON="$APP_DIR/.venv/bin/python"
elif [ "$IS_PI" = 0 ] && ! video_ok "$PYTHON"; then
    # z. B. Ubuntu 24.04: Qt des Systems zu alt oder ohne Video – das Qt von PyPI bringt alles mit
    if [ -x "$APP_DIR/.venv/bin/python" ] && video_ok "$APP_DIR/.venv/bin/python"; then
        PYTHON="$APP_DIR/.venv/bin/python"
    else
        echo "==> Das Qt des Systems spielt die animierten Hintergründe nicht ab – richte eine eigene"
        echo "    Python-Umgebung mit aktuellem Qt ein ($APP_DIR/.venv, einmalig etwa 300 MB) …"
        if make_venv; then
            PYTHON="$APP_DIR/.venv/bin/python"
        else
            echo "    Ging gerade nicht (Internet?) – TouchDeck läuft mit dem Qt des Systems, animierte"
            echo "    Hintergründe dann als Standbild. Später einfach install.sh noch einmal starten."
        fi
    fi
fi
if [ "$IS_PI" = 0 ]; then
    if video_ok "$PYTHON"; then
        echo "    Animierte Hintergründe: bereit"
    else
        echo "    Animierte Hintergründe: nur als Standbild (Video ließ sich nicht abspielen)"
    fi
fi

DESKTOP="[Desktop Entry]
Type=Application
Name=TouchDeck
Comment=Touch-Starter für Webseiten, Programme und Befehle
Exec=$PYTHON $APP_DIR/touchdeck.py
Icon=$APP_DIR/touchdeck.png
Terminal=false
Categories=Utility;
StartupWMClass=touchdeck"

echo "==> Menüeintrag anlegen …"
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

# Damit die Docker-Kacheln ohne sudo funktionieren
if command -v docker >/dev/null 2>&1 && ! id -nG "$USER" | grep -qw docker; then
    echo "==> Benutzer $USER zur Gruppe docker hinzufügen (wirkt nach dem nächsten Neustart) …"
    sudo usermod -aG docker "$USER"
fi

if [ "$IS_PI" = 1 ]; then
    # Ruhemodus: TouchDeck darf die Hintergrundbeleuchtung des Displays schalten (ohne sudo)
    echo "==> Ruhemodus: Bildschirm-Beleuchtung für die Gruppe video freigeben …"
    RULE=/etc/udev/rules.d/90-touchdeck-backlight.rules
    echo 'SUBSYSTEM=="backlight", RUN+="/bin/sh -c '"'"'chgrp video /sys%p/brightness /sys%p/bl_power; chmod g+w /sys%p/brightness /sys%p/bl_power'"'"'"' \
        | sudo tee "$RULE" >/dev/null && sudo udevadm control --reload && \
        sudo udevadm trigger --subsystem-match=backlight || echo "    Ging gerade nicht – der Ruhemodus macht den Bildschirm dann nur schwarz."
    if ! id -nG "$USER" | grep -qw video; then
        sudo usermod -aG video "$USER"
    fi
    try_pkg wlopm                      # Bildschirm aus bei HDMI-Displays unter Wayland
fi

# Lüfter: als eigener Dienst, damit er auch geregelt wird, wenn TouchDeck nicht läuft (nur Pi)
if [ "$FAN" = 1 ] && [ "$IS_PI" != 1 ]; then
    echo "    --fan geht nur auf dem Raspberry Pi – übersprungen."
elif [ "$FAN" = 1 ]; then
    echo "==> Lüftersteuerung als Dienst einrichten (GPIO, Einstellungen in TouchDeck) …"
    if getent group gpio >/dev/null && ! id -nG "$USER" | grep -qw gpio; then
        sudo usermod -aG gpio "$USER" || true
    fi
    mkdir -p "$HOME/.config/systemd/user"
    cat > "$HOME/.config/systemd/user/touchdeck-fan.service" <<UNIT
[Unit]
Description=TouchDeck Lüftersteuerung

[Service]
ExecStart=$PYTHON $APP_DIR/touchdeck.py --fan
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
    try_pkg pipx
    try_pkg python-pipx
    pipx install pyatv && \
        echo "    ✓ pyatv installiert – in TouchDeck auf der Fernbedienung „Koppeln“ tippen" || \
        echo "    pyatv ließ sich nicht installieren (Internet?)"
fi

echo
echo "Fertig! TouchDeck findest du im Menü (Zubehör bzw. Dienstprogramme) und auf dem Desktop."
echo "Direkt starten: $PYTHON $APP_DIR/touchdeck.py"
if command -v tailscale >/dev/null 2>&1 && ! tailscale status >/dev/null 2>&1; then
    echo "Tailscale anmelden: in TouchDeck auf die Tailscale-Kachel tippen → „Anmelden“ → QR-Code mit dem Handy scannen."
fi
