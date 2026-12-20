# TouchDeck

**Ein Stream-Deck-artiger Starter für den Raspberry Pi mit 7-Zoll-Touchscreen.**
Große Kacheln mit echten Logos öffnen Weboberflächen direkt in der App, starten Programme auf dem Pi oder führen Befehle aus. Eingerichtet wird alles direkt am Touchscreen.

![Startseite](docs/startseite.png)

## Funktionen

- **🌐 Webseiten in der App:** Portainer, Proxmox, Home Assistant, NAS und so weiter öffnen sich im Vollbild in TouchDeck. Oben gibt es Start, Zurück, Vor und Neu laden. Logins bleiben gespeichert, bis zu 4 Seiten bleiben im Hintergrund offen.
- **🚀 Programme:** startet Programme auf dem Pi, zum Beispiel Terminal, Dateimanager oder VLC.
- **🎵 Spotify & Musik-Leiste:** Der Spotify-Button öffnet den Spotify-Webplayer als eigenes Fenster im Chromium des Pi. Solange Musik läuft (Spotify, YouTube, VLC …), zeigt TouchDeck unten Interpret und Titel mit ⏮ ⏯ ⏭ an.
- **⚡ Befehle:** führt Befehle aus, zum Beispiel `docker restart portainer`, und zeigt das Ergebnis kurz an. Auf Wunsch kommt vorher eine Sicherheitsabfrage.
- **📋 Vorlagen:**
  - **Web-Apps:** über 30 Homelab-Dienste mit Logo und Standard-Port. Du tippst nur noch die IP-Adresse ein.
  - **Programme auf dem Pi:** alle installierten Programme mit ihrem echten Symbol.
- **🖼 Jeder Button mit Bild:** echte Logos aus der Sammlung [dashboard-icons](https://github.com/homarr-labs/dashboard-icons) mit tausenden Logos, die Symbole der installierten Programme oder über 40 eingebaute Symbole (Ein/Aus, Neustart, Play/Stop, Terminal, Ordner …). Buttons ohne Bild bekommen automatisch ein passendes. Emojis und eigene Bilder gehen auch.
- **⌨️ Bildschirmtastatur** mit deutschem Layout (QWERTZ, Umlaute, Sonderzeichen).
- **Schnell:** Der Browser-Teil wird erst nach dem Start im Hintergrund geladen, die Startseite erscheint sofort. Bilder und Programmsymbole werden zwischengespeichert.
- Funktioniert quer (800×480) und hochkant (zum Beispiel Touch Display 2), mit mehreren Seiten, wenn die Buttons nicht auf eine passen.

| Vorlagen | Logo-Suche |
|---|---|
| ![Vorlagen](docs/vorlagen.png) | ![Logo-Suche](docs/logo-suche.png) |

| Button bearbeiten | Sicherheitsabfrage |
|---|---|
| ![Editor](docs/editor.png) | ![Nachfrage](docs/nachfrage.png) |

## Installation

Voraussetzung: Raspberry Pi OS mit Desktop (Bookworm oder neuer), getestet für den Raspberry Pi 4.

```bash
git clone https://github.com/kryptostar10-source/touchdeck.git
cd touchdeck
bash install.sh
```

Danach findest du TouchDeck als normale App **im Menü unter Zubehör** und **auf dem Desktop**. Es startet als Fenster. Mit **⛶** oben rechts oder mit F11 wechselst du ins Vollbild.

Das Skript installiert PyQt mit WebEngine und die Emoji-Schrift. Es fügt deinen Benutzer zur Gruppe `docker` hinzu, damit die Docker-Buttons ohne `sudo` funktionieren.

**TouchDeck beim Hochfahren automatisch starten** (zum Beispiel für einen reinen Touch-Bildschirm):
```bash
bash install.sh --autostart
```
Ein normales `bash install.sh` schaltet den Autostart wieder aus.

**Update auf eine neue Version:**
```bash
cd touchdeck
git pull
bash install.sh
```

## Bedienung

| Aktion | So geht's |
|---|---|
| Button ausführen | antippen |
| Button bearbeiten | lange drücken (oder „✎ Bearbeiten“, dann antippen) |
| Neuer Button | „✎ Bearbeiten“ → „＋ Neu“ |
| Vorlage nutzen | im Editor „📋 Vorlagen“ |
| Logo/Bild ändern | im Editor auf das Symbol links neben dem Namen tippen |
| Reihenfolge ändern | im Editor ◀ ▶ |
| Zurück aus einer Webseite | „⌂ Start“ (Seite bleibt offen) oder „✕“ (Seite schließen) |
| Zurück aus einem Programm | das Programm schließen |
| Vollbild an/aus | „⛶“ oben rechts, F11 oder Esc |
| App beenden | Fenster schließen, oder „✎ Bearbeiten“ → „✕ Beenden“ (auch Strg+Q) |

## Einstellungen

Die Datei `~/.config/touchdeck/config.json` kannst du auch von Hand bearbeiten:

| Einstellung | Bedeutung |
|---|---|
| `start_fullscreen` | gleich im Vollbild starten (`true`/`false`) |
| `hide_cursor` | Mauszeiger im Vollbild ausblenden (`true`/`false`) |
| `web_zoom` | Zoom für Webseiten, z. B. `0.8` |
| `preload_web` | Browser-Teil im Hintergrund vorladen (`true`/`false`) |
| `media_bar` | Musik-Leiste anzeigen (`true`/`false`) |
| `columns`, `rows` | Raster festlegen, `0` = automatisch |

**Eigene Bilder:** PNG- oder SVG-Dateien nach `~/.config/touchdeck/icons/` kopieren. Sie erscheinen dann im Editor unter „🖼 Eigene Bilder“.

## Gut zu wissen

- Selbstsignierte Zertifikate (z. B. Proxmox auf Port 8006) werden **nur** für Geräte im Heimnetz und im Tailscale-Netz akzeptiert.
- Befehle laufen mit deinem Benutzer. `sudo` funktioniert nur, wenn dein Benutzer es ohne Passwort darf (beim Standardbenutzer von Raspberry Pi OS ist das so).
- Spotify braucht den Chromium-Browser von Raspberry Pi OS (ist vorinstalliert). Beim ersten Öffnen meldest du dich dort einmal bei Spotify an.
- Logos werden beim ersten Gebrauch aus dem Internet geladen und danach lokal gespeichert.
- Testen am PC: `python3 touchdeck.py --windowed`

## Danksagung

Logos: [homarr-labs/dashboard-icons](https://github.com/homarr-labs/dashboard-icons) (Apache-2.0). Die Logos und Markennamen gehören ihren jeweiligen Inhabern.
Eingebaute Symbole (Ordner `icons/`): [Material Design Icons](https://pictogrammers.com/library/mdi/) von Pictogrammers, [Pictogrammers Free License](icons/LICENSE-Pictogrammers.md).
