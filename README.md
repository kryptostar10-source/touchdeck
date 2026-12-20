# TouchDeck

**Ein Stream-Deck-artiger Starter für den Raspberry Pi mit 7-Zoll-Touchscreen.**
Große Kacheln mit echten Logos öffnen Weboberflächen direkt in der App, starten Programme auf dem Pi oder führen Befehle aus. Eingerichtet wird alles direkt am Touchscreen.

![Startseite](docs/startseite.png)

## Funktionen

- **🌐 Webseiten in der App:** Portainer, Proxmox, Home Assistant, NAS und so weiter öffnen sich im Vollbild in TouchDeck. Oben gibt es Start, Zurück, Vor und Neu laden. Logins bleiben gespeichert, bis zu 4 Seiten bleiben im Hintergrund offen.
- **🚀 Programme:** startet Programme auf dem Pi, zum Beispiel Terminal, Dateimanager oder VLC.
- **🎵 Spotify-Seite:** Albumcover, Titel, Fortschritt, ⏮ ⏯ ⏭, Zufall, Wiederholen, Lautstärke, deine Playlists mit Bildern und die Wahl des Wiedergabegeräts (z. B. Raspotify, Handy, PC). Läuft über die offizielle Spotify-Schnittstelle und braucht Premium (siehe unten).
- **🎶 Musik-Leiste:** Solange Musik läuft (Spotify, YouTube, VLC …), zeigt die Startseite unten Interpret und Titel mit ⏮ ⏯ ⏭ an.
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

![Spotify-Seite](docs/spotify.png)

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

## Spotify einrichten (einmalig, braucht Premium)

1. Am PC [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) öffnen und mit deinem Spotify-Konto anmelden.
2. **Create app** wählen. Als Name „TouchDeck“ eintragen, bei **Redirect URI** genau `http://127.0.0.1:8888/callback` eintragen und bei den APIs **Web API** ankreuzen. Dann speichern.
3. Die **Client ID** der App kopieren.
4. In TouchDeck den Spotify-Button antippen, die Client ID eintragen und auf **Verbinden** tippen. Danach bei Spotify anmelden, am besten mit E-Mail und Passwort.

TouchDeck sieht dein Spotify-Passwort nicht. Die Anmeldung läuft direkt bei Spotify (OAuth mit PKCE). Gespeichert wird nur ein Zugangsschlüssel, den nur dein Benutzer lesen kann (`~/.config/touchdeck/spotify.json`). Mit **⏏** auf der Spotify-Seite meldest du dich wieder ab.

**Tipp:** Mit [Raspotify](https://github.com/dtcooper/raspotify) wird der Pi selbst zum Spotify-Lautsprecher. Du wählst ihn dann auf der Spotify-Seite oben bei 🔊 als Gerät aus.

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

## Sicherheit

TouchDeck ist so gebaut, dass es keine Angriffsfläche ins Netz öffnet und deine Daten bei dir bleiben:

- **Kein offener Port:** TouchDeck lauscht auf keinem Netzwerk-Port. Niemand kann es von außen ansprechen.
- **PIN-Schutz:** Unter „✎ Bearbeiten“ → „🔒 PIN“ legst du eine PIN fest. Dann kann niemand ohne PIN Buttons ändern, eigene Befehle einschleusen oder die App beenden. Nach 5 falschen Versuchen ist 60 Sekunden Pause. Die PIN wird nur als sicherer Hash gespeichert (PBKDF2).
- **Einstellungen privat:** `config.json`, eigene Bilder und die Browserdaten sind nur für deinen Benutzer lesbar (Rechte 600/700).
- **Abgeschotteter Browser:** Webseiten in TouchDeck dürfen keine lokalen Dateien öffnen (`file://`) und haben keinen Zugriff auf Kamera, Mikrofon, Standort, Bildschirm oder Zwischenablage. Downloads sind gesperrt, Plugins aus. Oben siehst du 🔒 (verschlüsselt) oder 🔓 (unverschlüsselt) und die Adresse, wenn eine Seite dich woanders hinleitet.
- **Zertifikate:** Selbstsignierte Zertifikate werden **nur** im Heimnetz und im Tailscale-Netz akzeptiert, im Internet nie.
- **Logins löschen:** „✎ Bearbeiten“ → „🧹 Daten“ löscht alle gespeicherten Logins, Cookies und Seitendaten.
- **Kein root:** TouchDeck startet nicht als root, weil dann der Schutz des eingebauten Browsers abgeschaltet wäre.
- **Logos:** Es werden nur PNG-Bilder bis 3 MB mit harmlosen Dateinamen geladen.

TouchDeck schützt aber nicht den ganzen Pi. Dafür solltest du ein eigenes, starkes Passwort für deinen Benutzer setzen, das System aktuell halten (`sudo apt update && sudo apt full-upgrade`) und im Router keine Ports zum Pi freigeben. Für den Fernzugriff ist Tailscale die bessere Wahl.

## Gut zu wissen

- Selbstsignierte Zertifikate (z. B. Proxmox auf Port 8006) werden **nur** für Geräte im Heimnetz und im Tailscale-Netz akzeptiert.
- Befehle laufen mit deinem Benutzer. `sudo` funktioniert nur, wenn dein Benutzer es ohne Passwort darf (beim Standardbenutzer von Raspberry Pi OS ist das so).
- Spotify braucht den Chromium-Browser von Raspberry Pi OS (ist vorinstalliert). Beim ersten Öffnen meldest du dich dort einmal bei Spotify an.
- Logos werden beim ersten Gebrauch aus dem Internet geladen und danach lokal gespeichert.
- Testen am PC: `python3 touchdeck.py --windowed`

## Danksagung

Logos: [homarr-labs/dashboard-icons](https://github.com/homarr-labs/dashboard-icons) (Apache-2.0). Die Logos und Markennamen gehören ihren jeweiligen Inhabern.
Eingebaute Symbole (Ordner `icons/`): [Material Design Icons](https://pictogrammers.com/library/mdi/) von Pictogrammers, [Pictogrammers Free License](icons/LICENSE-Pictogrammers.md).
