#!/bin/bash
# TouchDeck: Kacheln auf dem Pi starten Kurzbefehle auf dem Mac (wie Tasten eines Stream Deck).
#
#   bash install-shortcuts.sh pi@raspberrypi
#   oder:  curl -fsSL https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/mac/install-shortcuts.sh | bash -s -- pi@raspberrypi
#
# Was passiert:
#   1. Auf dem Pi wird ein eigener SSH-Schlüssel für TouchDeck angelegt (bzw. gelesen).
#   2. Der Schlüssel kommt in ~/.ssh/authorized_keys des Macs – aber mit festem Befehl:
#      er darf nur ~/.touchdeck/shortcut.sh ausführen (Kurzbefehle auflisten/starten), sonst nichts.
#   3. Der Pi bekommt die Adresse des Macs und probiert die Verbindung aus.
# Voraussetzung: Systemeinstellungen → Allgemein → Teilen → „Entfernte Anmeldung“ ist an.
set -euo pipefail
RAW="https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/mac"
PI="${1:-}"
if [ -z "$PI" ]; then
    read -rp "Pi-Zugang für SSH (z. B. pi@raspberrypi): " PI </dev/tty
fi

if ! nc -z -G 2 127.0.0.1 22 >/dev/null 2>&1; then
    echo "✗ „Entfernte Anmeldung“ ist auf diesem Mac aus."
    echo "  Systemeinstellungen → Allgemein → Teilen → Entfernte Anmeldung einschalten"
    echo "  (Zugriff erlauben für: nur dich), dann dieses Skript nochmal starten."
    exit 1
fi

echo "==> Hilfsskript nach ~/.touchdeck/shortcut.sh"
mkdir -p "$HOME/.touchdeck"
chmod 700 "$HOME/.touchdeck"
SELF="${BASH_SOURCE[0]:-}"
if [ -n "$SELF" ] && [ -f "$(dirname "$SELF")/shortcut.sh" ]; then
    cp "$(dirname "$SELF")/shortcut.sh" "$HOME/.touchdeck/shortcut.sh"
else
    curl -fsSL "$RAW/shortcut.sh" -o "$HOME/.touchdeck/shortcut.sh"
fi
chmod 700 "$HOME/.touchdeck/shortcut.sh"

echo "==> Schlüssel vom Pi holen (SSH zu $PI)"
PUB=$(ssh "$PI" 'k="$HOME/.ssh/touchdeck_mac"; umask 077; mkdir -p "$HOME/.ssh";
  [ -f "$k" ] || ssh-keygen -q -t ed25519 -N "" -C "touchdeck@$(hostname)" -f "$k"; cat "$k.pub"')
case "$PUB" in
    ssh-ed25519\ *) ;;
    *) echo "✗ Kein gültiger Schlüssel vom Pi bekommen"; exit 1 ;;
esac

echo "==> Schlüssel mit festem Befehl in ~/.ssh/authorized_keys eintragen"
mkdir -p "$HOME/.ssh"
chmod 700 "$HOME/.ssh"
AK="$HOME/.ssh/authorized_keys"
touch "$AK"
chmod 600 "$AK"
KEYPART=$(echo "$PUB" | awk '{print $2}')
grep -vF "$KEYPART" "$AK" > "$AK.tmp" || true
echo "command=\"$HOME/.touchdeck/shortcut.sh\",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty,no-user-rc $PUB" >> "$AK.tmp"
mv "$AK.tmp" "$AK"
chmod 600 "$AK"

HOST="$(scutil --get LocalHostName 2>/dev/null || hostname -s).local"
ALT=""
for TS in /Applications/Tailscale.app/Contents/MacOS/Tailscale "$(command -v tailscale || true)"; do
    if [ -n "$TS" ] && [ -x "$TS" ]; then
        ALT=$("$TS" ip -4 2>/dev/null | head -1 || true)
        [ -n "$ALT" ] && break
    fi
done
[ -z "$ALT" ] && ALT=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)

echo "==> Adresse des Macs auf dem Pi speichern ($USER@$HOST${ALT:+, sonst $ALT})"
ssh "$PI" "umask 077; mkdir -p \"\$HOME/.config/touchdeck\"; printf '{\"user\": \"%s\", \"host\": \"%s\", \"alt\": \"%s\"}\n' '$USER' '$HOST' '$ALT' > \"\$HOME/.config/touchdeck/mac.json\""

echo "==> Verbindung vom Pi zum Mac testen"
if OUT=$(ssh "$PI" "ssh -i \"\$HOME/.ssh/touchdeck_mac\" -o BatchMode=yes -o ConnectTimeout=6 -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new $USER@$HOST list 2>&1 || ssh -i \"\$HOME/.ssh/touchdeck_mac\" -o BatchMode=yes -o ConnectTimeout=6 -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new $USER@${ALT:-$HOST} list 2>&1"); then
    COUNT=$(printf '%s\n' "$OUT" | grep -c . || true)
    echo "   ✓ Der Pi erreicht den Mac – $COUNT Kurzbefehle gefunden."
else
    echo "   ✗ Der Pi erreicht den Mac nicht:"
    printf '%s\n' "$OUT" | tail -3 | sed 's/^/     /'
fi
echo
echo "Fertig. In TouchDeck: ✎ Bearbeiten → ＋ Neu → 📋 Vorlagen → 🍎 Mac → Kurzbefehl antippen."
echo "Rückgängig: die Zeile mit „touchdeck“ aus ~/.ssh/authorized_keys löschen und ~/.touchdeck entfernen."
