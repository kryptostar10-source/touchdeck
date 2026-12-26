# TouchDeck

**Ein Stream-Deck-artiger Starter für den Raspberry Pi mit 7-Zoll-Touchscreen.**
Die Startseite zeigt wie [PhoneBox](https://github.com/ersinkoc/phonebox) Uhr, Wetter, Musik und die Werte des Pi. Mit einem Wisch geht es zu deinen Apps: große Kacheln mit echten Logos öffnen Weboberflächen direkt in der App, starten Programme auf dem Pi oder führen Befehle aus. Eingerichtet wird alles direkt am Touchscreen – oder bequem im Browser von Handy und Mac, in einer Ansicht, die genauso aussieht wie das Gerät.

Ab Version 6 liegt hinter allem ein **Hintergrundbild** (oder eine bewegte **Aurora**), Kacheln und Karten sind aus **Glas**. Die Bilder unten zeigen noch das Aussehen von Version 5.

![Startseite](docs/startseite.png)

| Wischen … | … zu deinen Apps |
|---|---|
| ![Wischen](docs/wischen.png) | ![App-Seite](docs/dashboard.png) |

## Funktionen

### Neu in Version 7

- Läuft auch auf anderen Linux-Systemen (Ubuntu, CachyOS/Arch, Fedora) und als **App auf dem Mac und unter Windows** (Installation siehe unten).
- **Passt sich dem Bildschirm an:** mehr Kacheln auf großen Bildschirmen, Schrift und Kacheln wachsen automatisch mit; steckst du einen größeren Bildschirm an, zieht TouchDeck dorthin um. Einstellbar unter **⚙ → 🖥 Bildschirm**.
- **Schutz gegen Schadsoftware:** Im Browser geänderte Befehle laufen erst nach Bestätigung am Gerät; Befehle, die etwas aus dem Internet laden und gleich ausführen, werden erkannt.
- **Animierte Hintergründe (7.1):** die 10 animierten Hintergründe aus EarnWatch (Polarlicht, Qualle, Neon …). Sie laufen auch beim Wischen weiter, TouchDeck selbst hat dabei immer Vorrang. Am Raspberry Pi als Standbild.
- **Weniger CPU (7.1.2):** Animierte Hintergründe und Aurora brauchen deutlich weniger Rechenzeit. TouchDeck bereitet einen animierten Hintergrund unter Linux beim ersten Mal kurz vor, rechnet unter Windows und Mac jedes Videobild in einem Schritt um und zeichnet überall nur noch die Stellen neu, die man sieht. Noch sparsamer: Bewegung auf **Sanft** (12 statt 24 Bilder pro Sekunde), das Wischen bleibt gleich flüssig.

### Neu in Version 6

- **Hintergrund und Glas:** 14 Hintergrundbilder (6 eigene 3D-Bilder, 8 freie Fotos), eigene Bilder vom Handy hochladen, eine bewegte **Aurora** und Effekte (❄ Schnee, ✨ Sterne, 🟡 Glühwürmchen). Kacheln wahlweise aus **Glas**, **farbig** oder **dunkel**. Details unten unter „Hintergrund, Glas und Bewegung“.
- **Neue Einrichtung im Browser:** sieht aus wie das TouchDeck. Kacheln mit der Maus ziehen (am Handy kurz halten und ziehen), auch auf andere Seiten; antippen, um Name, Ziel, Logo, Farbe und Größe zu ändern. Dazu Hintergrund, Startseite, Helligkeit und Nachtmodus. Nach „Speichern“ übernimmt das Gerät alles sofort.
- **Behoben:** Lief Musik, wurde das Raster eine Reihe kleiner und Kacheln rutschten auf andere Seiten. Jetzt bleiben die Reihen gleich, die Kacheln werden nur etwas flacher. Eine Web-Kachel ohne Adresse ließ sich im Browser als „http://“ speichern – das wird jetzt abgefangen.
- **Sicherer:** Schutz gegen DNS-Rebinding, Einrichtung auf Wunsch **nur über Tailscale**, Schlüssel nur noch ans eigene Tailnet (siehe „Sicherheit“).
- Moderne Schrift **Inter** (installiert `install.sh` mit).

### Startseite im PhoneBox-Stil

- **Uhr** mit Sekunden, Datum und Name des Pi. Der Punkt vor dem Namen zeigt Tailscale (grün = verbunden), Antippen öffnet die Tailscale-Seite.
- **Wetter** für deinen Ort mit Höchst- und Tiefstwert (Open-Meteo, ohne Anmeldung). Antippen zeigt Wind und Details, **lange drücken ändert den Ort**.
- **CPU, GPU, RAM und Netzwerk** als Karten mit Verlaufskurve, dazu CPU-Temperatur, Grafiktakt und Ping.
- **Medien-Karte** mit Albumcover, Titel, Fortschritt, ⏮ ⏯ ⏭ und Lautstärke. Die Farbe der Seite passt sich dem Cover an. Sie zeigt, was in Spotify läuft (auf jedem Gerät, wenn du Spotify in TouchDeck verbunden hast, siehe unten) oder was auf dem Pi spielt (z. B. YouTube in Chromium oder VLC). Mit **♫ Playlists** oben rechts klappst du direkt auf der Startseite deine Spotify-Playlists auf – antippen öffnet die Songliste zum Aussuchen, **▾ Zuklappen** schließt die Ablage wieder.
- **Arbeitsspeicher-Karte** mit RAM, Swap, Speicherplatz und Laufzeit.
- **Wischen:** nach links oder rechts zu den App-Seiten, im Kreis in beide Richtungen. Die Punkte unten zeigen, wo du bist, und lassen sich auch antippen.

### Widgets für die App-Seiten

| Widget | Zeigt | Antippen |
|---|---|---|
| 🕒 **Uhr** | Uhrzeit und Datum | Datum mit Kalenderwoche |
| 📊 **Pi-Status** | Temperatur, CPU, RAM, Speicher – wird rot ab 75 °C | alle Werte inkl. Laufzeit |
| 🌤 **Wetter** | Temperatur und Wetterlage für deinen Ort (Open-Meteo, ohne Anmeldung) | gefühlte Temperatur und Wind |
| 🟢 **Erreichbar?** | ob ein Dienst antwortet (Webadresse oder IP:Port) – wird rot bei Ausfall | öffnet die Seite |
| 🐳 **Docker** | laufende Container (dieser Pi oder per `ssh://` ein anderer Server) | Docker-Seite: Container starten, stoppen, neu starten |
| ⏱ **Timer** | Countdown, z. B. Pomodoro 25 min | starten / stoppen |
| 🖨️ **Bambu-Drucker** | Status-Display mit großem Fortschrittsring: Prozent, Restzeit, Fertig-Uhrzeit, Schicht, Düse und Bett, AMS-Farben (aktive Spule umrandet). Quadratisch (2×2) rund wie ein Status-Puck, breit (2×1) mit Infos neben dem Ring | Druckerseite mit Pause, Abbrechen, Licht |
| 🔗 **Tailscale** | wie viele deiner Geräte online sind und die Tailscale-IP des Pi – rot, wenn getrennt | Tailscale-Seite (siehe unten) |
| 📈 **EarnWatch** | EarnWatch im Kleinformat: Guthaben gesamt, Einnahmen heute, Geräte online und die Tagessäulen der letzten Wochen – Hinweis bei Fehlern | öffnet EarnWatch in TouchDeck (siehe unten) |
| ✳️ **Claude** | dein Claude-Verbrauch: 5-Stunden- und Wochenlimit als Balken (grün/gelb/rot, 🔥 bei zu schnellem Verbrauch), wann es zurückgesetzt wird, und ob Claude Code gerade arbeitet, auf dich wartet oder fertig ist | alle Werte |
| ⚡ **Strom & Gewinn** | Leistung gerade (Watt), Verbrauch und Kosten heute – mit EarnWatch-Widget auch Einnahmen und **Gewinn heute** | Strom-Seite mit den letzten 14 Tagen: Kosten gegen Einnahmen |
| ⛏️ **Mining** | wie viele Miner laufen (Duino-Coin, DigiByte-Pool, unMineable), Hashrate je Plattform – rot, wenn einer ausfällt | Mining-Seite: jeder Miner mit Hashrate, Miner-Container starten/stoppen |
| 🌀 **Lüfter** | CPU-Temperatur, ob der Lüfter läuft, Schaltschwellen | Lüfter-Seite: Automatik / immer an / aus, Schwellen per Regler |
| 🖥️ **Proxmox** | CPU, RAM, wie viele VMs und Container laufen, vollster Speicher | Proxmox-Seite: VMs und Container starten, herunterfahren, neu starten; alle Speicher (auch NAS) |
| 💾 **Speicher** | Füllstand eines Proxmox-Speichers (z. B. das NAS) oder eines Ordners auf dem Pi | belegt / frei |

Dazu gibt es drei neue Arten von Knöpfen: **🍎 Mac-Kurzbefehl** (startet einen Kurzbefehl auf dem Mac), **📺 Fernbedienung** (Samsung-TV und Apple TV) und **⏰ Aufwecken** (Wake-on-LAN für PC oder Server). Alles dazu weiter unten.

![Neue Widgets](docs/widgets5.png)

Kacheln gibt es in vier Größen: **1×1, 2×1, 1×2, 2×2**. Neue Widgets findest du im Editor unter „📋 Vorlagen“ → „🧩 Widgets“.

**Kacheln verschieben:** Oben auf **✎ Bearbeiten** tippen, dann eine Kachel **kurz halten** – sie hebt sich an – und an die neue Stelle **ziehen**. Das blaue Feld zeigt, wo sie landet. Zum Umblättern die Kachel kurz an den linken oder rechten Rand halten. Auf einer freien Fläche losgelassen, kommt sie ans Ende dieser Seite. Im Bearbeiten-Modus gibt es hinten immer eine **leere Seite** – zieh eine Kachel dorthin, und es entsteht eine neue Seite, die auch bleibt. Kurz antippen öffnet wie bisher den Editor.

- **🌐 Webseiten in der App:** Portainer, Proxmox, Home Assistant, NAS und so weiter öffnen sich im Vollbild in TouchDeck. Oben gibt es Start, Zurück, Vor und Neu laden. Logins bleiben gespeichert, bis zu 4 Seiten bleiben im Hintergrund offen.
- **🚀 Programme:** startet Programme auf dem Pi, zum Beispiel Terminal, Dateimanager oder VLC.
- **🎵 Spotify-Seite:** großes Albumcover, Hintergrund in der Farbe des Covers, Titel, Fortschritt, ⏮ ⏯ ⏭, Zufall, Wiederholen (grün, wenn an), Lautstärke und die Wahl des Wiedergabegeräts (z. B. Raspotify, Handy, PC). Unten klappt **„Meine Playlists“** deine **Lieblingssongs** und alle Playlists mit Cover auf (bis zu 200, die laufende ist grün markiert). Eine Playlist antippen **öffnet ihre Songliste**: Song antippen spielt die Playlist ab genau diesem Song, **▶ Alle** von vorn, **🔀** zufällig. Läuft über die offizielle Spotify-Schnittstelle und braucht Premium (siehe unten).
- **🎶 Musik-Leiste:** Solange Musik läuft (Spotify, YouTube, VLC …), zeigen die App-Seiten unten Interpret und Titel mit ⏮ ⏯ ⏭ an.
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

| Spotify-Seite | Playlists aufgeklappt |
|---|---|
| ![Spotify-Seite](docs/spotify.png) | ![Playlists](docs/spotify-playlists.png) |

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
Abschalten geht in TouchDeck unter **⚙ → 🖥 Bildschirm → Beim Anmelden starten**.

**Update auf eine neue Version:**
```bash
cd touchdeck
git pull
bash install.sh
```
**Mac** (Apple-Chip, im Terminal) und **Windows** (in PowerShell) – lädt die fertige App, prüft die Prüfsumme und installiert ohne Warnmeldung:
```bash
curl -fsSL https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/install-mac.sh | bash
```
```powershell
irm https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/install-windows.ps1 | iex
```
**Ubuntu und andere Linux-PCs** (im Terminal, ohne `sudo` davor – nach dem Passwort fragt das Skript selbst). Ubuntu bringt `curl` nicht mit, deshalb hier mit `wget`:
```bash
wget -qO- https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/install.sh | bash
```

Mit `--tailscale` (siehe unten) wird zusätzlich Tailscale eingerichtet, mit `--autostart` startet TouchDeck beim Hochfahren, `--fan` richtet die Lüftersteuerung als Dienst ein und `--appletv` installiert pyatv für die Apple-TV-Fernbedienung. Alles lässt sich kombinieren, z. B. `bash install.sh --autostart --fan`.

## PhoneBox (das Original) in TouchDeck

[PhoneBox](https://github.com/ersinkoc/phonebox) von Ersin Koç (MIT-Lizenz) läuft als App in TouchDeck: der lila Button **PhoneBox** öffnet das Original-Panel im Vollbild, mit allen Widgets, Vorlagen und dem Editor von PhoneBox. Unten links bringt **⌂** dich zurück zu TouchDeck, **⌨** blendet eine Bildschirmtastatur ein.

**Einmal einrichten (auf dem Pi):**

1. PhoneBox-Agent installieren (offizielles Skript von PhoneBox, ohne Handy-App):
   ```bash
   curl -fsSL https://raw.githubusercontent.com/ersinkoc/phonebox/main/setup.sh | bash -s -- --no-phone
   ```
   Die Frage nach `adb` kannst du mit Nein beantworten, die nach dem Start beim Anmelden mit Ja.
2. Am Pi im Browser `http://127.0.0.1:8765` öffnen (PhoneBox-Einstellungen).
3. Oben ins Suchfeld (**Filter settings** / **Einstellungen filtern**) `Browser` tippen. Es erscheint die Karte **WLAN & Tailscale** (englisch: *Wi-Fi & Tailscale*, links in der Gruppe **System**). Dort den Schalter **Verbindung ohne USB-Kabel erlauben** und weiter unten **Browser-Panel** einschalten, **Speichern** klicken und oben **Neustart zum Anwenden**.
4. In derselben Karte **Browser hinzufügen** klicken. Es erscheint ein Code wie `ABCD-EFGH`.
5. In TouchDeck den **PhoneBox**-Button antippen, mit **⌨** die Tastatur öffnen, Code und Gerätename eintippen, **Pair**.

Danach zeigt der Button immer direkt dein PhoneBox. Das Layout, die Widgets und die Seiten stellst du in den PhoneBox-Einstellungen (Schritt 2) ein. Das geht auch bequem vom PC aus, z. B. über Tailscale.

**Einen anderen Rechner zeigen** (z. B. deinen Windows-PC): PhoneBox dort installieren, Browser panel einschalten, in TouchDeck einen neuen Button mit der Adresse `https://<PC-Adresse>:8766/panel/` und Haken bei **Vollbild** anlegen, dann wie oben koppeln.

**Sicherheit:** Das Browser-Panel nutzt den Port 8766 im Heimnetz. Nur Geräte, die du mit einem Code gekoppelt hast, kommen an die Daten. Unter **Revoke** in den PhoneBox-Einstellungen entfernst du ein Gerät wieder.

## EarnWatch

Das Widget sieht aus wie die hellgrüne Guthaben-Karte aus [EarnWatch](https://github.com/kryptostar10-source/earnwatch): Guthaben gesamt in groß, daneben die Einnahmen von heute und darunter die Tagessäulen (heute ganz rechts). Es liest nur, über die Widget-Schnittstelle von EarnWatch (dieselbe wie fürs iPhone-Widget). TouchDeck bekommt dabei nur zusammengefasste Zahlen, keine Zugangsdaten.

1. In EarnWatch: **Einstellungen → iPhone-Widget → Widget einrichten** und den Schlüssel (`ew_…`) kopieren.
   ⚠️ EarnWatch kennt **einen** Widget-Schlüssel. Hast du das iPhone-Widget schon, nimm dessen Schlüssel – ein neuer Schlüssel schaltet den alten ab.
2. In TouchDeck: **✏️ → ＋ → 📋 Vorlagen → 🧩 Widgets → EarnWatch**.
3. Als Ziel `Adresse Schlüssel` eintragen, am besten mit der **Tailscale-Adresse** von EarnWatch, zum Beispiel `https://earnwatch.tail1234.ts.net ew_…` (die zeigt das EarnWatch-Installationsskript am Ende an). Die Adresse im Heimnetz geht auch, z. B. `https://192.168.2.147 ew_…`.

Für die Tagessäulen braucht EarnWatch den Stand vom 21.12.2026 oder neuer (`sudo bash /opt/earnwatch/update.sh`). Ältere Versionen zeigen die Zahlen ohne Säulen.

Das neue Widget landet als 2×1-Kachel **oben auf der ersten App-Seite** (ein Wisch von der Startseite). Es fragt jede Minute neu ab, solange TouchDeck zu sehen ist. **Antippen öffnet EarnWatch selbst** im Vollbild in TouchDeck (nur die Adresse, ohne Schlüssel). Beim ersten Mal meldest du dich mit Benutzer, Passwort und 2FA-Code an – die Anmeldung bleibt gespeichert. Lange drücken bearbeitet das Widget.

**Sicherheit:** Der Schlüssel geht nur an Adressen im Heimnetz oder im Tailscale-Netz, nie ins Internet. Das eigene Zertifikat von EarnWatch wird nur dort akzeptiert.

## Claude (Claude Code auf dem Mac)

Das Claude-Widget zeigt, wie viel von deinem Claude-Limit verbraucht ist und was Claude Code gerade macht. Die Werte kommen offiziell aus der [Statuszeile von Claude Code](https://code.claude.com/docs/en/statusline) und aus [Hooks](https://code.claude.com/docs/en/hooks) – kein Passwort, kein Browser-Cookie. Der Verbrauch kommt mit einem claude.ai-Abo (Pro, Max oder Ultra) und erst nach der ersten Antwort in einer Sitzung.

1. In TouchDeck: **✎ → ＋ → 📋 Vorlagen → 🧩 Widgets → Claude**.
2. Auf dem **Mac** im Terminal (Pi-Benutzer und -Name anpassen):
   ```bash
   curl -fsSL https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/claude/install-mac.sh | bash -s -- pi@raspberrypi
   ```
   Das Skript holt per SSH einen geheimen Schlüssel vom Pi, trägt Statuszeile und Hooks in `~/.claude/settings.json` ein (Sicherung: `settings.json.vor-touchdeck`) und testet die Verbindung. Eine eigene Statuszeile bleibt im Terminal sichtbar.
3. Claude Code neu starten.

**Sicherheit:** TouchDeck nimmt die Werte auf Port 8791 nur aus dem Heimnetz und über Tailscale an und nur mit dem Schlüssel aus `~/.config/touchdeck/claude.token`. Das Mac-Skript nimmt aus den Daten von Claude Code nur Ereignis, Sitzungs-ID, Ordner, Modell, Kosten und Limits heraus – deine Nachrichten an Claude und seine Antworten verlassen den Mac nie. „Wie lange noch“ kann Claude Code nicht schätzen; das Widget zeigt, wie lange Claude schon arbeitet und wann es fertig wurde.

## Startanimation

Beim Öffnen springen die vier Kacheln des App-Bilds herein, auf der grünen gibt es einen Fingertipp, dann erscheint der Schriftzug – nach knapp 2 Sekunden blendet alles zur Startseite aus. Ein Tipp überspringt sie. Abschalten: in `~/.config/touchdeck/config.json` `"splash": false` eintragen oder TouchDeck mit `--no-splash` starten.

Damit sie auch auf dem Pi ruckelfrei läuft (seit 4.2): Solange TouchDeck noch aufbaut (Kacheln, Wetter, Musik), steht ein ruhiges Bild. Die Animation startet erst, wenn alles fertig ist, und zeichnet nur vorbereitete Bilder. Der Browser-Teil wird erst geladen, wenn die Startseite steht und du gerade nichts antippst.

Das App-Bild (`touchdeck.png`) wird mit `docs/app-bild.py` gezeichnet.

## Ruhemodus

Tipp oben auf **🌙** (oder leg dir über **📋 Vorlagen → 🧩 Widgets → Ruhemodus** eine eigene Kachel hin): Der Bildschirm wird schwarz, die Beleuchtung geht aus und TouchDeck hält alle Abfragen an (Widgets, Spotify, Musik, Tailscale). **Einmal auf den Bildschirm tippen** weckt alles wieder auf – dieser erste Tipp löst nichts aus.

Der Pi selbst läuft weiter (Docker, Miner, Raspotify …) – ein Raspberry Pi 4 hat keinen Standby, aus dem ihn ein Tipp wecken könnte. Die Beleuchtung schaltet TouchDeck beim offiziellen Display über `/sys/class/backlight` (dafür richtet `install.sh` eine udev-Regel ein), bei HDMI-Displays unter Wayland mit `wlopm`. Geht beides nicht, wird der Bildschirm nur schwarz.

## Wenn etwas hakt

Unerwartete Fehler beenden TouchDeck nicht mehr, sondern landen in `~/.cache/touchdeck/fehler.log`. Stürzt TouchDeck trotzdem einmal ganz ab, steht der Grund in `~/.cache/touchdeck/absturz.log`. Beide Dateien helfen bei der Fehlersuche.

## Tailscale

![Tailscale-Seite](docs/tailscale.png)

Die Tailscale-Seite zeigt alle Geräte in deinem Tailnet mit Online-Status, System und IP-Adresse. Dazu kommen:

- **Ping:** misst die Zeit zum Gerät und zeigt, ob die Verbindung direkt oder über ein Tailscale-Relay läuft.
- **Verbinden / Trennen:** schaltet Tailscale auf dem Pi an und aus.
- **Exit-Node:** leitet das Internet des Pi über ein anderes Gerät, zum Beispiel deinen Server. Dein Heimnetz bleibt dabei erreichbar. **Exit-Node aus** schaltet es wieder ab.
- **Anmelden:** Ist der Pi noch nicht angemeldet, zeigt TouchDeck einen QR-Code. Den scannst du mit dem Handy und meldest dich dort an.

**Einrichten (einmalig):**
```bash
cd touchdeck
bash install.sh --tailscale
```
Das installiert Tailscale (offizielles Skript von tailscale.com), falls es noch fehlt. Außerdem erlaubt es deinem Benutzer, Tailscale ohne `sudo` zu steuern (`tailscale set --operator=$USER`), und installiert `qrencode` für den QR-Code. Danach in TouchDeck die Tailscale-Kachel antippen und auf **Anmelden** tippen. Ist Tailscale schon installiert und angemeldet, reicht ein normales `bash install.sh`.

**Sicherheit:** TouchDeck öffnet dafür keinen Port, es fragt nur den `tailscale`-Befehl auf dem Pi. Trennen und Exit-Node fragen vorher nach, mit PIN auch nach der PIN.

## Bambu-Lab-Drucker einrichten

Als Ziel trägst du drei Dinge mit Leerzeichen getrennt ein: **IP-Adresse, Seriennummer, Zugangscode**, zum Beispiel `192.168.2.60 03919C123456789 12345678`.

- IP-Adresse und Zugangscode (Access Code) stehen am Drucker-Display in den Netzwerk-/LAN-Einstellungen.
- Die Seriennummer findest du in Bambu Studio oder Bambu Handy bei den Geräteinformationen.

**Anzeigen** (Fortschritt, Temperaturen) klappt immer. **Steuern** (Pause, Abbrechen, Licht) erlaubt Bambu Lab nur, wenn am Drucker **LAN-only-Modus** und **Entwicklermodus** eingeschaltet sind. TouchDeck verbindet sich nur mit Druckern im Heimnetz, der Zugangscode geht nie ins Internet.

## Spotify einrichten (einmalig, braucht Premium)

1. Am PC [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) öffnen und mit deinem Spotify-Konto anmelden.
2. **Create app** wählen. Als Name „TouchDeck“ eintragen, bei **Redirect URI** genau `http://127.0.0.1:8888/callback` eintragen und bei den APIs **Web API** ankreuzen. Dann speichern.
3. Die **Client ID** der App kopieren.
4. In TouchDeck den Spotify-Button antippen, die Client ID eintragen und auf **Verbinden** tippen. Danach bei Spotify anmelden, am besten mit E-Mail und Passwort.

Hast du Spotify schon für PhoneBox eingerichtet, kannst du dieselbe App nehmen: Trag bei ihr unter **Edit** zusätzlich die Redirect URI `http://127.0.0.1:8888/callback` ein und nutze ihre Client ID.

Danach zeigt auch die Startseite, was gerade in Spotify läuft, egal ob auf dem Handy, dem PC oder dem Pi.

TouchDeck sieht dein Spotify-Passwort nicht. Die Anmeldung läuft direkt bei Spotify (OAuth mit PKCE). Gespeichert wird nur ein Zugangsschlüssel, den nur dein Benutzer lesen kann (`~/.config/touchdeck/spotify.json`). Mit **⏏** auf der Spotify-Seite meldest du dich wieder ab.

**Tipp:** Mit [Raspotify](https://github.com/dtcooper/raspotify) wird der Pi selbst zum Spotify-Lautsprecher. Du wählst ihn dann auf der Spotify-Seite oben bei 🔊 als Gerät aus.

## Strom & Gewinn

Du brauchst eine WLAN-Steckdose mit Strommessung, zum Beispiel einen **Shelly Plug** (alle Generationen) oder eine Steckdose mit **Tasmota**. Steck das Rack (Pi, Server, Miner) dort ein, gib der Steckdose im Router eine feste IP und trag sie im Widget ein: **IP-Adresse und Strompreis pro kWh**, z. B. `192.168.2.70 0,35`. Ohne Preis rechnet TouchDeck mit 0,35 €. Welche Steckdose es ist, erkennt TouchDeck selbst; sie muss im Heimnetz sein, ein Konto ist nicht nötig.

![Strom-Seite](docs/strom.png)

Das Widget zeigt die Leistung gerade, den Verbrauch heute und was das kostet. Gibt es auf TouchDeck auch ein **EarnWatch-Widget**, kommen die Einnahmen von heute dazu und daraus der **Gewinn heute** (grün = Plus, rot = Minus). Die Strom-Seite zeigt die letzten 14 Tage als Säulen (Strom orange, Einnahmen grün) und die Rechnung für 7 Tage. Den Verbrauch je Tag merkt sich TouchDeck selbst; am ersten Tag zählt er ab dem Einrichten.

## Mining-Übersicht

Ins Ziel kommt, was du nutzt – nicht genutzte Teile einfach weglassen:

```
duco:BENUTZERNAME dgb:DIGIBYTE-ADRESSE unm:DOGE:WALLET-ADRESSE
```

- **Duino-Coin** (`duco:`) – dein Benutzername, die Werte kommen von server.duinocoin.com. Duino-Coin meldet nur laufende Miner. Damit ein ausgefallener ESP32 nicht einfach verschwindet, merkt sich TouchDeck alle Miner der letzten 7 Tage und zeigt fehlende rot an.
- **DigiByte** (`dgb:`) – deine Adresse beim Pool digi.hmpool.io.
- **unMineable** (`unm:COIN:ADRESSE`) – Coin und Wallet-Adresse wie im Miner. unMineable wird nur alle 5 Minuten abgefragt (dort gibt es eine Abfrage-Grenze).

Fällt ein Miner aus, der vorher lief, kommt nach zwei Abfragen hintereinander eine **Meldung**. Unten auf der Mining-Seite stehen die **Miner-Container** dieses Pi (z. B. `crypto-miner`) mit Start/Stopp. Container auf einem anderen Server kommen mit dazu, wenn du `docker:ssh://root@192.168.2.10` ins Ziel schreibst (wie beim Docker-Widget).

## Lüfter

Für einen Lüfter, der über einen Transistor an **GPIO 14 (Pin 8)** hängt. Im Widget-Ziel steht die GPIO-Nummer (leer = 14). Auf der Lüfter-Seite wählst du **Automatik**, **Immer an** oder **Aus** und stellst mit zwei Reglern ein, ab welcher Temperatur der Lüfter anläuft und unter welcher er wieder ausgeht. Der Abstand dazwischen verhindert ständiges An und Aus.

Solange TouchDeck läuft, regelt TouchDeck selbst. Damit der Lüfter auch ohne TouchDeck geregelt wird (zum Beispiel nach einem Absturz), richte ihn einmal als Dienst ein: `bash install.sh --fan`. Der Dienst übernimmt dann die Einstellungen aus TouchDeck. Wird er beendet, schaltet er den Lüfter vorsichtshalber an. Steht in `/boot/firmware/config.txt` schon eine Lüfter-Zeile (`dtoverlay=gpio-fan`, z. B. über raspi-config), regelt der Kernel – dann zeigt TouchDeck das nur an. Geschaltet wird mit `pinctrl` (gehört zu Raspberry Pi OS Bookworm).

## Proxmox-Widget und Speicher (NAS)

TouchDeck fragt Proxmox über die offizielle Schnittstelle mit einem eigenen **API-Token** ab – kein Passwort:

1. Proxmox-Oberfläche → **Rechenzentrum → Berechtigungen → Benutzer → Hinzufügen**: Benutzer `touchdeck`, Realm „Proxmox VE authentication server“.
2. **Berechtigungen → API-Token → Hinzufügen**: Benutzer `touchdeck@pve`, Token-ID `td`. Das angezeigte Geheimnis kopieren (es erscheint nur einmal).
3. **Berechtigungen → Hinzufügen → Benutzer-Berechtigung** (für Benutzer **und** Token): Pfad `/`, Rolle **PVEAuditor** (nur lesen). Wer VMs und Container von TouchDeck aus starten und herunterfahren will, gibt zusätzlich auf Pfad `/vms` die Rolle **PVEVMUser**.
4. Im Widget eintragen: `https://192.168.2.10:8006 touchdeck@pve!td=GEHEIMNIS`

Das Zertifikat von Proxmox ist selbstsigniert – TouchDeck akzeptiert es nur im Heimnetz und über Tailscale. Die Proxmox-Seite zeigt CPU und RAM des Servers, alle VMs und Container (▶ Start, ⏻ Herunterfahren, ↻ Neustart – mit Nachfrage) und **alle Speicher mit Füllstand**. Sobald das NAS in Proxmox als Speicher eingebunden ist (Rechenzentrum → Storage → SMB/CIFS oder NFS), taucht es dort auf. Fährt eine VM unerwartet herunter, kommt eine Meldung.

Das **Speicher-Widget** zeigt einen einzelnen Speicher groß: `proxmox:NAS` (Name wie in Proxmox, braucht ein Proxmox-Widget) oder einen Ordner auf dem Pi, z. B. `/mnt/nas`. Ab 90 % wird es rot.

## Mac-Kurzbefehle

Kacheln auf dem Pi starten **Kurzbefehle** auf dem Mac – wie die Tasten eines Stream Deck. Alles, was die App „Kurzbefehle“ kann (Mikro stumm, Fokus an, Apps öffnen, Licht schalten …), wird so zu einer Kachel.

Einmal einrichten:

1. Auf dem Mac: **Systemeinstellungen → Allgemein → Teilen → Entfernte Anmeldung** einschalten (Zugriff nur für dich).
2. Im Terminal des Macs (die Pi-Adresse anpassen):
   ```bash
   curl -fsSL https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/mac/install-shortcuts.sh | bash -s -- pi@raspberrypi
   ```
3. In TouchDeck: **✎ Bearbeiten → ＋ Neu → 📋 Vorlagen → 🍎 Mac** – dort stehen alle Kurzbefehle des Macs. Antippen, speichern, fertig.

**Sicherheit:** Der Pi bekommt einen eigenen Schlüssel, der auf dem Mac **nur** ein kleines Skript ausführen darf: Kurzbefehle auflisten und Kurzbefehle mit genau diesem Namen starten. Ein Terminal, Dateizugriff oder Weiterleitungen sind mit diesem Schlüssel nicht möglich. Rückgängig: die Zeile mit „touchdeck“ aus `~/.ssh/authorized_keys` löschen.

## Fernbedienung (Samsung-TV und Apple TV)

Der Knopf öffnet eine Fernbedienung mit Steuerkreuz, OK, Zurück, Home, Lautstärke, Stumm, Play/Pause und Ein/Aus.

![Fernbedienung](docs/fernbedienung.png)

- **Samsung-TV** (Tizen, ab 2016): Ziel `samsung 192.168.2.50`. Beim ersten Tastendruck fragt der Fernseher, ob TouchDeck darf – mit der TV-Fernbedienung „Zulassen“ wählen. Danach merkt sich TouchDeck den Schlüssel. Damit der Fernseher auch **eingeschaltet** werden kann, die MAC-Adresse dazuschreiben (`samsung 192.168.2.50 AA:BB:CC:DD:EE:FF`) und am TV „Über das Netzwerk einschalten“ aktivieren.
- **Apple TV**: Ziel `appletv 192.168.2.51`. Einmal auf dem Pi `bash install.sh --appletv` (installiert pyatv), dann auf der Fernbedienung **🔗 Koppeln** tippen und die beiden PINs eingeben, die nacheinander am Fernseher erscheinen.

## Aufwecken (Wake-on-LAN)

Schaltet einen PC oder Server übers Netzwerk ein. Ziel: die MAC-Adresse, z. B. `AA:BB:CC:DD:EE:FF` (steht in den Netzwerk-Einstellungen des Geräts). Am Gerät muss Wake-on-LAN im BIOS bzw. in der Netzwerkkarte eingeschaltet sein.

## Meldungen

Oben erscheint ein Hinweis mit kurzem Ton, wenn
- der **Bambu-Druck fertig** ist oder abgebrochen wurde,
- ein **Docker-Container ausfällt** oder „unhealthy“ meldet,
- ein **Miner offline** geht,
- ein Gerät mit **Erreichbar?**-Widget nicht mehr antwortet,
- eine **Proxmox-VM** unerwartet aus ist.

Antippen schließt den Hinweis. Was du selbst stoppst, meldet TouchDeck nicht. Ist der Bildschirm aus, wartet die Meldung, bis du ihn antippst. Einstellen unter **✎ Bearbeiten → ⚙ → Meldungen** (jede Art einzeln, Ton, nachts ohne Ton).

## Nachtmodus und Helligkeit

Unter **✎ Bearbeiten → ⚙** stellst du die **Helligkeit** ein (beim offiziellen Raspberry-Pi-Display) und den **Nachtmodus**: von wann bis wann, und ob der Bildschirm dann ganz ausgeht oder nur dunkler wird. Tippst du nachts auf den Bildschirm, geht er nach 2 Minuten ohne Berührung wieder aus. Morgens ist er von selbst wieder an.

## Hintergrund, Glas und Bewegung

Unter **✎ Bearbeiten → ⚙ → 🖼 Hintergrund und Kacheln** schaltest du am Gerät durch Hintergrund, Bewegung, Effekt und Kachel-Stil. Mehr Auswahl, Vorschaubilder und eigene Bilder gibt es beim Einrichten im Browser (Reiter **🖼 Hintergrund**).

- **Bilder:** Band, Neon, Welle, Abendberge, Tropfen, Ringe (eigene 3D-Bilder), Dünen, Steg, Sternspuren, Bergsee, Canyon, Singapur, Neonbrücke, Dolomiten (freie Fotos, Quellen in [walls/QUELLEN.md](walls/QUELLEN.md)). Bis zu 4 eigene Bilder lädst du im Browser hoch; TouchDeck verkleinert sie und speichert sie neu als JPEG.
- **Bewegung:** „Aurora“ ist ein bewegter Farbverlauf, dazu kommen auf Wunsch Schnee, Sterne oder Glühwürmchen über jedem Bild. **Sanft** rechnet 6 Bilder pro Sekunde, **Flüssig** 12, **Aus** gar keine.
- **Kacheln:** **Glas** (unscharfer Hintergrund in der Farbe der Kachel), **Farbig** (kräftige Farbe wie früher, mit Verlauf) oder **Dunkel** (dunkles Glas mit farbigem Schimmer). **Abdunkeln** macht das Bild dunkler, damit die Schrift gut lesbar bleibt.
- **Ohne Bild** sieht TouchDeck aus wie bis Version 5.

**Damit es auf dem Pi flüssig bleibt:** Die Unschärfe hinter dem Glas wird nur einmal pro Bild berechnet, nicht ständig. Jede Kachel merkt sich ihr fertiges Glas – Live-Werte malen nur noch den Text neu. Die Aurora rechnet in winziger Auflösung und wird dann hochskaliert; Schnee, Sterne und Glühwürmchen zeichnen nur die Stellen neu, an denen sich etwas bewegt. Die Bewegung pausiert, solange du den Bildschirm berührst (und 2 Sekunden danach), beim Wischen, im Bearbeiten-Modus, nachts und wenn eine andere Seite offen ist.

## Einrichten vom Handy oder Mac

Die Einrichtung im Browser sieht aus wie das TouchDeck: dein Hintergrund, deine Kacheln, deine Seiten. **Kacheln verschieben** mit der Maus – am Handy die Kachel **kurz halten** und ziehen. Auf eines der kleinen Seitenbilder unten gezogen, landet sie auf dieser Seite, auf „＋ Neue Seite“ beginnt sie eine eigene. **Antippen** öffnet rechts (am Handy darunter) alles zur Kachel: Name, Typ, Ziel, Bild (Logo-Suche, eingebaute Symbole, eigene Bilder oder Emoji), Farbe, Größe. Daneben die Reiter **🖼 Hintergrund**, **🏠 Startseite** (an/aus, Wetter-Ort) und **⚙ Gerät** (Helligkeit, Nachtmodus, Sicherheit). Mit **↶ Rückgängig** nimmst du Schritte zurück, **✓ Speichern** (oder Strg/⌘+S) schickt alles ans Gerät – es übernimmt die Änderungen sofort.

![Einrichten im Browser](docs/web-editor.jpg)

| Hintergrund im Browser | Am Handy |
|---|---|
| ![Hintergrund](docs/web-hintergrund.jpg) | ![Einrichten vom Handy](docs/handy.jpg) |

Einschalten unter **✎ Bearbeiten → ⚙ → Vom Handy oder Mac einrichten**. Dort stehen die Adresse (z. B. `http://100.x.y.z:8792`) und ein QR-Code zum Scannen. Angemeldet wird mit derselben PIN wie am Gerät – **ohne PIN geht es nicht**.

**Sicherheit:** Die Seite ist nur aus dem Heimnetz und über Tailscale erreichbar – mit dem Schalter **„Nur über Tailscale“** (am Gerät unter ⚙ oder im Browser unter ⚙ Gerät) nur noch über Tailscale. Das ist sicherer: Im WLAN geht die PIN sonst unverschlüsselt durch die Luft, über Tailscale ist die Verbindung verschlüsselt. Nach 5 falschen PINs ist 60 Sekunden Pause, nach 15 schaltet sich die Einrichtung im Browser ganz ab (am Gerät wieder einschalten). Kacheln mit **Befehlen und Programmen** lassen sich im Browser nur verschieben, umbenennen und umgestalten, nicht anlegen oder ändern – außer du erlaubst es ausdrücklich in den Einstellungen. Schlüssel (EarnWatch, Proxmox, Drucker) zeigt der Browser nur verdeckt an.

## Flüssige Übergänge

Wischen zwischen den Seiten, Seiten öffnen und schließen, die Playlist-Ablage und der Wechsel zu den Songs einer Playlist laufen seit Version 4.2 wie auf dem Handy: Während der Bewegung werden nur fertige Bilder der Seiten verschoben, die echten Seiten erscheinen erst am Ende wieder. Das schont den Pi und ruckelt nicht. Die Nachbarseiten werden im Leerlauf schon vorbereitet. Ein Tipp während einer Animation bringt sie sofort ans Ziel. Bei Webseiten wird der Browser-Inhalt nur beim Verlassen abfotografiert; beim Öffnen zeigt die Animation das zuletzt gesehene Bild der Seite (bei einer neu geöffneten eine leere Fläche, bis sie geladen ist).

Abschalten (dann wie früher): `"smooth_transitions": false` in `~/.config/touchdeck/config.json`.

## Bedienung

| Aktion | So geht's |
|---|---|
| Zwischen Startseite und Apps wechseln | nach links oder rechts wischen, die Punkte unten antippen oder ← → auf der Tastatur |
| Wetter-Ort ändern | auf der Startseite lange aufs Wetter drücken |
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
| `preload_web` | Browser-Teil im Hintergrund vorladen, sobald nichts zu tun ist (`true`/`false`) |
| `smooth_transitions` | flüssige Übergänge mit Bildern (`true`/`false`, Standard `true`) |
| `splash` | Startanimation zeigen (`true`/`false`) |
| `media_bar` | Musik-Leiste anzeigen (`true`/`false`) |
| `dashboard` | Startseite: `{"enabled": true, "city": "Rostock"}` – mit `false` gibt es nur die App-Seiten |
| `columns`, `rows` | Raster festlegen, `0` = automatisch |
| `brightness` | Helligkeit in Prozent (offizielles Display) |
| `night` | Nachtmodus: `{"enabled": true, "start": "23:00", "end": "07:00", "mode": "off"}` (`"dim"` = nur dunkler, Stärke in `"dim"`) |
| `notify` | Meldungen: `{"enabled": true, "sound": true, "quiet_night": true, "printer": true, …}` |
| `web_setup` | Einrichten im Browser: `{"enabled": false, "commands": false, "tailscale_only": false}` |
| `theme` | Aussehen: `{"wall": "band", "motion": "soft", "effect": "none", "dim": 25, "tiles": "glass", "home_wall": true, "font": true}` – `wall`: Name eines Bildes, `"aurora"` oder `"none"` (ohne Bild); `motion`: `off`/`soft`/`smooth`; `effect`: `none`/`snow`/`stars`/`fireflies`; `tiles`: `glass`/`color`/`dark` |

**Eigene Bilder:** PNG- oder SVG-Dateien nach `~/.config/touchdeck/icons/` kopieren. Sie erscheinen dann im Editor unter „🖼 Eigene Bilder“.

## Sicherheit

TouchDeck ist so gebaut, dass es kaum Angriffsfläche ins Netz öffnet und deine Daten bei dir bleiben:

- **Nur geöffnete Ports, die du einschaltest:** Ohne Claude-Widget und ohne Einrichtung im Browser lauscht TouchDeck auf keinem Netzwerk-Port. Mit Claude-Widget nimmt es auf Port 8791 Meldungen an – nur aus dem Heimnetz und dem Tailscale-Netz, nur mit dem geheimen Schlüssel, höchstens 8 Verbindungen gleichzeitig und höchstens 64 KB pro Meldung. Die Einrichtung im Browser (Port 8792) ist aus, bis du sie einschaltest, und braucht dann die PIN (siehe „Einrichten vom Handy oder Mac“); auf Wunsch nimmt sie nur Verbindungen über Tailscale an. Unsinnige Werte werden verworfen.
- **Schutz gegen fremde Webseiten:** Die Einrichtung im Browser antwortet nur, wenn sie über eine IP-Adresse oder einen eigenen Namen des Pi aufgerufen wird (Schutz gegen DNS-Rebinding). Jede Änderung braucht einen eigenen Kopf, den fremde Seiten nicht mitschicken können, und das Sitzungs-Cookie ist `HttpOnly` und `SameSite=Strict`. Die Seite lädt keine fremden Skripte (Content-Security-Policy), Texte kommen nur als Text in die Seite.
- **Bilder aus dem Browser:** Hochgeladene Hintergrundbilder werden geprüft (nur JPEG/PNG, mindestens 320 × 200, höchstens 6 MB), verkleinert und neu gespeichert. Kachelbilder lassen sich nur aus den eingebauten Symbolen, geladenen Logos und deinen eigenen Bildern wählen – nie über einen Pfad auf dem Pi.
- **Schlüssel bleiben im Heimnetz:** Die Zugangsdaten für EarnWatch, Proxmox, Steckdose und Fernseher gehen nur an Adressen im Heimnetz oder in deinem eigenen Tailnet – Adressen auf `*.ts.net` aus fremden Tailnets (z. B. öffentliche Tailscale-Funnel-Seiten) zählen nicht dazu. Der Proxmox-Token kann nur lesen und VMs ein- und ausschalten, wenn du ihm nicht mehr Rechte gibst.
- **PIN-Schutz:** Unter „✎ Bearbeiten“ → „🔒 PIN“ legst du eine PIN fest. Dann kann niemand ohne PIN Buttons ändern, eigene Befehle einschleusen oder die App beenden. Nach 5 falschen Versuchen ist 60 Sekunden Pause. Die PIN wird nur als sicherer Hash gespeichert (PBKDF2).
- **Einstellungen privat:** `config.json`, eigene Bilder und die Browserdaten sind nur für deinen Benutzer lesbar (Rechte 600/700).
- **Abgeschotteter Browser:** Webseiten in TouchDeck dürfen keine lokalen Dateien öffnen (`file://`) und haben keinen Zugriff auf Kamera, Mikrofon, Standort, Bildschirm oder Zwischenablage. Downloads sind gesperrt, Plugins aus. Oben siehst du 🔒 (verschlüsselt) oder 🔓 (unverschlüsselt) und die Adresse, wenn eine Seite dich woanders hinleitet.
- **Zertifikate:** Selbstsignierte Zertifikate werden **nur** im Heimnetz und im Tailscale-Netz akzeptiert, im Internet nie.
- **Logins löschen:** „✎ Bearbeiten“ → „🧹 Daten“ löscht alle gespeicherten Logins, Cookies und Seitendaten.
- **Kein root:** TouchDeck startet nicht als root, weil dann der Schutz des eingebauten Browsers abgeschaltet wäre.
- **Logos:** Es werden nur PNG-Bilder bis 3 MB mit harmlosen Dateinamen geladen.
- **Fremde Texte nur als Text:** Songtitel, Playlist-Namen, Gerätenamen aus dem Tailnet oder Container-Namen zeigt TouchDeck nur als reinen Text an – eingeschmuggeltes HTML wird nicht ausgeführt.
- **Robust gegen Unsinn:** Daten von außen (Drucker, EarnWatch, Spotify, Claude) werden geprüft; unerwartete Werte führen nicht zum Absturz. Unerwartete Fehler landen in `~/.cache/touchdeck/fehler.log`, statt die App zu beenden.
- **Claude-Widget ohne Chat-Inhalte:** Das Mac-Skript schickt nur Ereignis, Sitzungs-ID, Ordner, Modell, Kosten und Limits – deine Nachrichten an Claude und seine Antworten verlassen den Mac nicht.

TouchDeck schützt aber nicht den ganzen Pi. Dafür solltest du ein eigenes, starkes Passwort für deinen Benutzer setzen, das System aktuell halten (`sudo apt update && sudo apt full-upgrade`) und im Router keine Ports zum Pi freigeben. Für den Fernzugriff ist Tailscale die bessere Wahl.

## Gut zu wissen

- Selbstsignierte Zertifikate (z. B. Proxmox auf Port 8006) werden **nur** für Geräte im Heimnetz und im Tailscale-Netz akzeptiert.
- Befehle laufen mit deinem Benutzer. `sudo` funktioniert nur, wenn dein Benutzer es ohne Passwort darf (beim Standardbenutzer von Raspberry Pi OS ist das so).
- Die Vorlage „Spotify Webplayer“ braucht den Chromium-Browser von Raspberry Pi OS (ist vorinstalliert). Beim ersten Öffnen meldest du dich dort einmal bei Spotify an.
- Den Grafiktakt liest TouchDeck mit `vcgencmd` (gehört zu Raspberry Pi OS). Die Lautstärke regelt es über PipeWire (`wpctl`) oder PulseAudio (`pactl`).
- Logos werden beim ersten Gebrauch aus dem Internet geladen und danach lokal gespeichert.
- Testen am PC: `python3 touchdeck.py --windowed`

## Danksagung

PhoneBox: [ersinkoc/phonebox](https://github.com/ersinkoc/phonebox) (MIT, © 2026 Ersin Koç). TouchDeck enthält keinen PhoneBox-Code, es öffnet das Original-Panel, das der PhoneBox-Agent bereitstellt.
Logos: [homarr-labs/dashboard-icons](https://github.com/homarr-labs/dashboard-icons) (Apache-2.0). Die Logos und Markennamen gehören ihren jeweiligen Inhabern.
Hintergrundbilder (Ordner `walls/`): eigene 3D-Bilder, freie Fotos und animierte Hintergründe aus [EarnWatch](https://github.com/kryptostar10-source/earnwatch), Urheber und Lizenzen in [walls/QUELLEN.md](walls/QUELLEN.md).
Eingebaute Symbole (Ordner `icons/`): [Material Design Icons](https://pictogrammers.com/library/mdi/) von Pictogrammers, [Pictogrammers Free License](icons/LICENSE-Pictogrammers.md).
