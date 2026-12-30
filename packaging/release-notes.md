**TouchDeck als App für Mac und Windows** – dazu läuft TouchDeck weiter auf dem Raspberry Pi und auf anderen Linux-Systemen.

### Installieren (empfohlen, ohne Warnmeldung)

- **Mac** (Apple-Chip) – im Programm *Terminal*:
  `curl -fsSL https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/install-mac.sh | bash`
- **Windows 10/11** (64 Bit) – in *PowerShell*:
  `irm https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/install-windows.ps1 | iex`
- **Raye Linux** und Ubuntu 26.04 – `touchdeck_…_all.deb` unten laden und doppelklicken, oder im Terminal im
  Download-Ordner: `sudo apt install ./touchdeck_*_all.deb`. Aktualisieren: die neue Datei genauso installieren.
- **Andere Linux-Systeme und Raspberry Pi** – im Terminal:
  `curl -fsSL https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/install.sh | bash`

Die Befehle laden die Dateien unten, prüfen die Prüfsumme (`SHA256SUMS.txt`) und installieren nur für deinen Benutzer.
Stimmt die Prüfsumme nicht, wird nichts installiert. Derselbe Befehl aktualisiert später auf die neueste Version.

### Sicherheit

- Gebaut wird **bei GitHub direkt aus diesem Quellcode** – nachprüfbar mit
  `gh attestation verify DATEI --repo kryptostar10-source/touchdeck`.
- **Windows:** kein eigenes Programm (.exe). Gestartet wird das von der *Python Software Foundation* signierte
  `pythonw.exe` mit dem lesbaren `touchdeck.py`.
- Vor dem Veröffentlichen startet GitHub jede App einmal zur Probe (Selbsttest auf Windows, Mac und Linux).

Lieber von Hand laden? `TouchDeck-mac-arm64.zip` bzw. `TouchDeck-windows-x64.zip` entpacken. Weil TouchDeck kein
kostenpflichtiges Zertifikat von Apple/Microsoft hat, warnt das System dann beim ersten Öffnen einmal
(Mac: *Systemeinstellungen → Datenschutz & Sicherheit → Dennoch öffnen*; Windows: `TouchDeck.cmd` starten → *Trotzdem ausführen*).
