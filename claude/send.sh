#!/bin/bash
# TouchDeck: schickt den Zustand von Claude Code an das Claude-Widget auf dem Pi.
# Claude Code ruft das Skript als Statuszeile ("status") und als Hook ("hook") auf.
# Es schickt nur Ereignis, Sitzungs-ID, Ordner, Modell, Kosten und Limits – keine Inhalte deiner Chats.
DIR="$HOME/.claude/touchdeck"
URL=""
TOKEN=""
[ -r "$DIR/config" ] && . "$DIR/config"
mode="${1:-status}"
input="$(cat)"

# Nur einzelne Felder herausnehmen – Nachrichtentexte (z. B. „prompt“) verlassen den Mac nie.
flat="$(printf '%s' "$input" | tr -d '\n')"
jstr() {   # JSON-Text eines Felds, samt Anführungszeichen
    printf '%s' "$flat" | grep -oE '"'"$1"'"[[:space:]]*:[[:space:]]*"([^"\\]|\\.)*"' | head -1 \
        | sed -E 's/^"[^"]*"[[:space:]]*:[[:space:]]*//'
}
jnum() {   # Zahl eines Felds
    printf '%s' "$flat" | grep -oE '"'"$1"'"[[:space:]]*:[[:space:]]*-?[0-9][0-9.eE+-]*' | head -1 \
        | sed -E 's/^"[^"]*"[[:space:]]*:[[:space:]]*//'
}
jobj() {   # kleines Objekt eines Felds (eine Ebene verschachtelt, nur Zahlen darin)
    printf '%s' "$flat" | grep -oE '"'"$1"'"[[:space:]]*:[[:space:]]*\{([^{}]|\{[^{}]*\})*\}' | head -1 \
        | sed -E 's/^"[^"]*"[[:space:]]*:[[:space:]]*//'
}

send() {   # $1 = Pfad auf dem Pi, $2 = Daten; läuft im Hintergrund, blockiert Claude nie
    [ -n "$URL" ] && [ -n "$TOKEN" ] || return 0
    ( printf '%s' "$2" | curl -s -m 4 -o /dev/null \
        -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
        --data-binary @- "$URL$1" ) >/dev/null 2>&1 &
}

if [ "$mode" = "hook" ]; then
    ev="$(jstr hook_event_name)"; sid="$(jstr session_id)"; cwd="$(jstr cwd)"
    send /claude/hook "{\"hook_event_name\":${ev:-null},\"session_id\":${sid:-null},\"cwd\":${cwd:-null}}"
    exit 0
fi

# Statuszeile: höchstens alle 5 Sekunden an den Pi schicken
now=$(date +%s)
last=$(cat "$DIR/.last" 2>/dev/null || echo 0)
if [ $((now - last)) -ge 5 ]; then
    echo "$now" > "$DIR/.last"
    rl="$(jobj rate_limits)"
    sid="$(jstr session_id)"; model="$(jstr display_name)"; dir="$(jstr current_dir)"; cost="$(jnum total_cost_usd)"
    [ -n "$rl" ] || rl='{}'
    send /claude/status "{\"session_id\":${sid:-null},\"model\":{\"display_name\":${model:-null}},\"workspace\":{\"current_dir\":${dir:-null}},\"cost\":{\"total_cost_usd\":${cost:-0}},\"rate_limits\":$rl}"
fi

# Im Terminal weiter die bisherige Statuszeile zeigen – oder eine kurze eigene
if [ -s "$DIR/old-statusline" ]; then
    printf '%s' "$input" | /bin/bash -c "$(cat "$DIR/old-statusline")"
else
    pct() {
        printf '%s' "$input" | tr -d '\n' | grep -o "\"$1\"[^}]*" \
            | grep -o '"used_percentage": *[0-9.]*' | head -1 | grep -o '[0-9][0-9.]*' | cut -d. -f1
    }
    five=$(pct five_hour)
    week=$(pct seven_day)
    model=$(printf '%s' "$input" | grep -o '"display_name": *"[^"]*"' | head -1 | sed 's/.*: *"\(.*\)"/\1/')
    out="${model:-Claude}"
    [ -n "$five" ] && out="$out · 5h ${five} %"
    [ -n "$week" ] && out="$out · Woche ${week} %"
    printf '%s · TouchDeck ✓\n' "$out"
fi
