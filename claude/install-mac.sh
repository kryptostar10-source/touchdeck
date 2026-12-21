#!/bin/bash
# TouchDeck: Claude Code auf dem Mac mit dem Claude-Widget auf dem Pi verbinden.
#
#   bash install-mac.sh pi@raspberrypi
#   oder:  curl -fsSL https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/claude/install-mac.sh | bash -s -- pi@raspberrypi
#
# Was passiert:
#   1. Per SSH wird auf dem Pi ein geheimer Schlüssel angelegt (bzw. gelesen) und die Tailscale-Adresse geholt.
#   2. ~/.claude/touchdeck/ bekommt send.sh und die Verbindungsdaten (nur für dich lesbar).
#   3. In ~/.claude/settings.json werden Statuszeile und Hooks eingetragen.
#      Vorher wird eine Sicherung angelegt: ~/.claude/settings.json.vor-touchdeck
#      Eine vorhandene Statuszeile bleibt im Terminal sichtbar.
set -euo pipefail
RAW="https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/claude"
PORT=8791
PI="${1:-}"
if [ -z "$PI" ]; then
    read -rp "Pi-Zugang für SSH (z. B. pi@raspberrypi): " PI </dev/tty
fi
DIR="$HOME/.claude/touchdeck"
mkdir -p "$DIR"
chmod 700 "$DIR"

echo "==> Schlüssel und Adresse vom Pi holen (SSH zu $PI)"
TOKEN=$(ssh "$PI" 'f="$HOME/.config/touchdeck/claude.token"; umask 077; mkdir -p "$HOME/.config/touchdeck";
  if [ ! -s "$f" ]; then head -c 30 /dev/urandom | base64 | tr "+/" "-_" | tr -d "=\n" > "$f"; fi; head -1 "$f"')
ADDR=$(ssh "$PI" 'tailscale ip -4 2>/dev/null | head -1' 2>/dev/null || true)
if [ -z "$ADDR" ]; then
    ADDR=$(ssh "$PI" 'hostname -I | cut -d" " -f1')
    echo "   (kein Tailscale auf dem Pi gefunden – nehme die Heimnetz-Adresse $ADDR)"
fi
URL="http://$ADDR:$PORT"
printf 'URL=%q\nTOKEN=%q\n' "$URL" "$TOKEN" > "$DIR/config"
chmod 600 "$DIR/config"

echo "==> send.sh nach $DIR"
SELF="${BASH_SOURCE[0]:-}"
if [ -n "$SELF" ] && [ -f "$(dirname "$SELF")/send.sh" ]; then
    cp "$(dirname "$SELF")/send.sh" "$DIR/send.sh"
else
    curl -fsSL "$RAW/send.sh" -o "$DIR/send.sh"
fi
chmod 700 "$DIR/send.sh"

echo "==> Statuszeile und Hooks in ~/.claude/settings.json eintragen"
/usr/bin/osascript -l JavaScript - "$HOME/.claude/settings.json" "$DIR" <<'JXA'
ObjC.import('Foundation');
function readText(path) {
  if (!$.NSFileManager.defaultManager.fileExistsAtPath(path)) return null;
  var s = $.NSString.stringWithContentsOfFileEncodingError(path, $.NSUTF8StringEncoding, null);
  return s.isNil() ? null : s.js;
}
function writeText(path, text) {
  $(text).writeToFileAtomicallyEncodingError(path, true, $.NSUTF8StringEncoding, null);
}
function run(argv) {
  var path = argv[0], dir = argv[1];
  var txt = readText(path), cfg = {};
  if (txt !== null) {
    cfg = txt.trim() ? JSON.parse(txt) : {};
    if (readText(path + '.vor-touchdeck') === null) writeText(path + '.vor-touchdeck', txt);  // nur beim ersten Mal
  }
  var cmd = '"' + dir + '/send.sh"';
  var sl = cfg.statusLine;
  if (sl && sl.command && sl.command.indexOf('touchdeck/send.sh') < 0) {
    writeText(dir + '/old-statusline', sl.command);   // alte Statuszeile weiter anzeigen
  }
  cfg.statusLine = {type: 'command', command: cmd + ' status', padding: 0};
  cfg.hooks = cfg.hooks || {};
  ['UserPromptSubmit', 'Notification', 'Stop', 'SessionEnd'].forEach(function (ev) {
    var list = cfg.hooks[ev] = cfg.hooks[ev] || [];
    var has = list.some(function (g) {
      return (g.hooks || []).some(function (h) { return (h.command || '').indexOf('touchdeck/send.sh') >= 0; });
    });
    if (!has) list.push({hooks: [{type: 'command', command: cmd + ' hook', async: true, timeout: 10}]});
  });
  writeText(path, JSON.stringify(cfg, null, 2) + '\n');
  return 'eingetragen';
}
JXA

echo "==> Verbindung testen"
code=$(printf '{"hook_event_name":"Stop","session_id":"installtest","cwd":"%s"}' "$HOME" | curl -s -m 5 -o /dev/null \
    -w '%{http_code}' -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
    --data-binary @- "$URL/claude/hook" || true)
if [ "$code" = "204" ]; then
    echo "   ✓ TouchDeck hat geantwortet."
else
    echo "   ✗ Keine Antwort von TouchDeck ($URL, Code ${code:-–})."
    echo "     Läuft TouchDeck 3.8 auf dem Pi, und gibt es dort ein Claude-Widget? (✎ → ＋ → Vorlagen → Widgets → Claude)"
fi
echo
echo "Fertig. Starte Claude Code neu – ab der ersten Antwort zeigt das Widget deinen Verbrauch."
echo "Rückgängig: ~/.claude/settings.json.vor-touchdeck zurückkopieren und ~/.claude/touchdeck löschen."
