# -*- mode: python -*-
# Bauplan für die Mac-App (PyInstaller). Gebaut wird bei GitHub, siehe .github/workflows/app.yml:
#   pyinstaller --noconfirm --clean packaging/touchdeck-mac.spec
# Kein UPX, keine Verschlüsselung – die App enthält touchdeck.py, Python und Qt, sonst nichts.
import os
import re

ROOT = os.path.dirname(SPECPATH)  # noqa: F821 (kommt von PyInstaller)
with open(os.path.join(ROOT, "touchdeck.py"), encoding="utf-8") as f:
    VERSION = re.search(r'__version__ = "([^"]+)"', f.read()).group(1)

a = Analysis(  # noqa: F821
    [os.path.join(ROOT, "touchdeck.py")],
    datas=[(os.path.join(ROOT, d), d) for d in ("web", "walls", "icons")]
    + [(os.path.join(ROOT, "touchdeck.png"), ".")],
    hiddenimports=["PyQt6.QtWebEngineWidgets", "PyQt6.QtWebEngineCore", "psutil"],
    excludes=["PyQt5", "PySide2", "PySide6", "tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz, a.scripts, [], exclude_binaries=True, name="TouchDeck", console=False, upx=False,
    codesign_identity=None, entitlements_file=None,
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="TouchDeck")  # noqa: F821
app = BUNDLE(  # noqa: F821
    coll,
    name="TouchDeck.app",
    icon=os.path.join(ROOT, "touchdeck.png"),
    bundle_identifier="io.github.kryptostar10.touchdeck",
    version=VERSION,
    info_plist={
        "CFBundleName": "TouchDeck",
        "CFBundleDisplayName": "TouchDeck",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "LSApplicationCategoryType": "public.app-category.utilities",
        "NSAppleEventsUsageDescription": "TouchDeck zeigt in der Musik-Leiste, was Spotify oder Apple Music "
                                         "spielt, und steuert die Wiedergabe.",
        "NSLocalNetworkUsageDescription": "TouchDeck verbindet sich mit Geräten in deinem Heimnetz "
                                          "(Proxmox, Drucker, Fernseher, Raspberry Pi).",
    },
)
