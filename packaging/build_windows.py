"""TouchDeck für Windows zusammenstellen (läuft bei GitHub auf einem Windows-Rechner).

Was drin ist:
  python/   das offizielle „eingebettete“ Python von python.org – seine Programme sind von der
            Python Software Foundation signiert (wird hier geprüft, sonst Abbruch)
            + PyQt6, PyQt6-WebEngine und psutil (fertige Pakete von PyPI)
  app/      touchdeck.py und seine Dateien – lesbarer Quellcode, nichts Verschlüsseltes
  TouchDeck.cmd   Starter für den, der die ZIP-Datei von Hand entpackt

Es gibt bewusst KEIN eigenes TouchDeck-Programm (.exe): gestartet wird das signierte pythonw.exe.
Eigene, unsignierte .exe-Dateien halten Virenscanner gern fälschlich für Schadsoftware.

Ergebnis: dist/TouchDeck-windows-x64.zip
"""
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build", "TouchDeck")
DIST = os.path.join(ROOT, "dist")
APP_FILES = ["touchdeck.py", "touchdeck.png", "touchdeck.ico", "README.md"]
APP_DIRS = ["web", "walls", "icons"]


def check_signature(path):
    """Authenticode-Signatur prüfen: muss gültig sein und von der Python Software Foundation stammen."""
    script = ("$s = Get-AuthenticodeSignature -LiteralPath $env:TD_FILE; "
              "Write-Output ($s.Status.ToString() + '|' + $s.SignerCertificate.Subject)")
    env = dict(os.environ, TD_FILE=path)
    shell = shutil.which("pwsh")       # PowerShell 7 (bei GitHub vorhanden)
    if not shell:
        shell = "powershell"
        env.pop("PSModulePath", None)  # sonst lädt Windows PowerShell die Module von PowerShell 7 und scheitert
    res = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", script],
                         capture_output=True, text=True, env=env)
    if res.returncode != 0:
        sys.exit(f"✗ Signaturprüfung ging nicht ({res.returncode}): {res.stderr.strip()[-800:]}")
    out = res.stdout.strip()
    status, _, subject = out.partition("|")
    if status != "Valid" or "Python Software Foundation" not in subject:
        sys.exit(f"✗ Signatur stimmt nicht: {os.path.basename(path)}: {out}")
    print(f"✓ signiert: {os.path.basename(path)} ({subject.split(',')[0]})")


def main():
    if platform.system() != "Windows" or platform.machine().lower() not in ("amd64", "x86_64"):
        sys.exit("Nur unter Windows (x64) bauen")
    version = platform.python_version()
    tag = "".join(version.split(".")[:2])                        # z. B. 313
    shutil.rmtree(os.path.join(ROOT, "build"), ignore_errors=True)
    os.makedirs(BUILD)
    py = os.path.join(BUILD, "python")
    url = f"https://www.python.org/ftp/python/{version}/python-{version}-embed-amd64.zip"
    archive = os.path.join(ROOT, "build", "python-embed.zip")
    print("Lade", url)
    urllib.request.urlretrieve(url, archive)                     # noqa: S310 – feste https-Adresse von python.org
    with zipfile.ZipFile(archive) as z:
        z.extractall(py)
    for name in ("python.exe", "pythonw.exe", f"python{tag}.dll"):
        check_signature(os.path.join(py, name))

    site = os.path.join(py, "Lib", "site-packages")
    subprocess.run([sys.executable, "-m", "pip", "install", "--only-binary=:all:", "--no-compile",
                    "--disable-pip-version-check", "--target", site,
                    "-r", os.path.join(ROOT, "packaging", "requirements-app.txt")], check=True)
    # Suchpfad des eingebetteten Python: seine Bibliothek, die Pakete und TouchDeck – sonst nichts
    with open(os.path.join(py, f"python{tag}._pth"), "w", encoding="ascii", newline="\r\n") as f:
        f.write(f"python{tag}.zip\n.\nLib\\site-packages\n..\\app\nimport site\n")

    app = os.path.join(BUILD, "app")
    os.makedirs(app)
    for name in APP_FILES:
        src = os.path.join(ROOT, name)
        if os.path.isfile(src):
            shutil.copy2(src, app)
    for name in APP_DIRS:
        shutil.copytree(os.path.join(ROOT, name), os.path.join(app, name))
    with open(os.path.join(BUILD, "TouchDeck.cmd"), "w", encoding="ascii", newline="\r\n") as f:
        f.write('@echo off\nrem TouchDeck starten (ohne Konsolenfenster)\n'
                'start "" "%~dp0python\\pythonw.exe" "%~dp0app\\touchdeck.py" %*\n')
    with open(os.path.join(ROOT, "touchdeck.py"), encoding="utf-8") as f:
        td_version = re.search(r'__version__ = "([^"]+)"', f.read()).group(1)
    with open(os.path.join(BUILD, "VERSION.txt"), "w", encoding="utf-8") as f:
        f.write(f"TouchDeck {td_version} - Python {version}\n")

    os.makedirs(DIST, exist_ok=True)
    out = os.path.join(DIST, "TouchDeck-windows-x64.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for folder, _dirs, files in os.walk(BUILD):
            for name in files:
                full = os.path.join(folder, name)
                z.write(full, os.path.join("TouchDeck", os.path.relpath(full, BUILD)))
    print(f"✓ {out} ({os.path.getsize(out) / 1048576:.0f} MB)")


if __name__ == "__main__":
    main()
