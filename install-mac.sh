#!/bin/bash
# TouchDeck für den Mac installieren oder aktualisieren – ohne Warnmeldung beim Öffnen.
# Aufruf im Terminal:
#   curl -fsSL https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/install-mac.sh | bash
# Lädt die neueste fertige App aus den GitHub-Releases dieses Projekts, prüft die Prüfsumme (SHA-256)
# und legt TouchDeck in „Programme“. Braucht kein Administrator-Passwort. Stimmt die Prüfsumme nicht,
# wird nichts installiert. Die App wird bei GitHub direkt aus dem Quellcode gebaut (Herkunftsnachweis
# prüfbar mit: gh attestation verify DATEI --repo kryptostar10-source/touchdeck).
set -euo pipefail

REPO="kryptostar10-source/touchdeck"

say() { printf '\033[1;32m▸\033[0m %s\n' "$1"; }
fail() { printf '\033[1;31m✗ %s\033[0m\n' "$1" >&2; exit 1; }

[ "$(uname -s)" = "Darwin" ] || fail "Dieses Skript ist nur für macOS (Linux: install.sh, Windows: install-windows.ps1)."
[ "$(uname -m)" = "arm64" ] || fail "Die fertige App gibt es für Macs mit Apple-Chip (M1 und neuer). Für Intel-Macs: README → „Aus dem Quellcode starten“."
ASSET="TouchDeck-mac-arm64.tar.gz"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

say "Suche die neueste TouchDeck-Version …"
curl -fsSL -o "$TMP/release.json" "https://api.github.com/repos/$REPO/releases/latest" \
  || fail "GitHub ist gerade nicht erreichbar."
TAG=$(grep -o '"tag_name": *"v[0-9][0-9.]*"' "$TMP/release.json" | head -1 | sed 's/.*"\(v[0-9.]*\)"/\1/')
[ -n "$TAG" ] || fail "Keine fertige TouchDeck-Version gefunden."
BASE="https://github.com/$REPO/releases/download/$TAG"

say "Lade TouchDeck ${TAG#v} …"
curl -fL --progress-bar -o "$TMP/$ASSET" "$BASE/$ASSET" || fail "Download fehlgeschlagen."
curl -fsSL -o "$TMP/SHA256SUMS.txt" "$BASE/SHA256SUMS.txt" || fail "Prüfsummen-Datei fehlt – Abbruch."

WANT=$(awk -v f="$ASSET" '$2 == f || $2 == "*"f {print $1}' "$TMP/SHA256SUMS.txt")
HAVE=$(shasum -a 256 "$TMP/$ASSET" | awk '{print $1}')
[ -n "$WANT" ] && [ "$WANT" = "$HAVE" ] || fail "Prüfsumme stimmt nicht – die Datei wurde NICHT installiert."
say "Prüfsumme stimmt."

tar -xzf "$TMP/$ASSET" -C "$TMP"
[ -d "$TMP/TouchDeck.app" ] || fail "Im Download fehlt TouchDeck.app."
codesign --verify --deep --strict "$TMP/TouchDeck.app" 2>/dev/null || fail "Die App ist beschädigt – NICHT installiert."

DEST="/Applications"
[ -w "$DEST" ] || { DEST="$HOME/Applications"; mkdir -p "$DEST"; }

if pgrep -xq TouchDeck; then
  say "Beende laufendes TouchDeck …"
  osascript -e 'quit app "TouchDeck"' >/dev/null 2>&1 || true
  sleep 2
fi
rm -rf "$DEST/TouchDeck.app"
mv "$TMP/TouchDeck.app" "$DEST/TouchDeck.app"

say "Fertig: TouchDeck liegt in $DEST und startet jetzt."
say "Fragt der Mac, ob TouchDeck Geräte im lokalen Netzwerk finden darf: „Erlauben“."
open "$DEST/TouchDeck.app"
