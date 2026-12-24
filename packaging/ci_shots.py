"""Bildschirmfotos des Selbsttests verkleinert als Text ins Build-Protokoll schreiben.
So lassen sie sich auch ansehen, wenn man die Artefakte nicht herunterladen kann.
Aufruf: python ci_shots.py ORDNER"""
import base64
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, Qt  # noqa: E402
from PyQt6.QtGui import QGuiApplication, QImage  # noqa: E402


def main(folder):
    app = QGuiApplication(sys.argv[:1])  # noqa: F841 – Qt braucht sie für Bilder
    if not os.path.isdir(folder):
        print("keine Bilder in", folder)
        return
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".png"):
            continue
        img = QImage(os.path.join(folder, name))
        if img.isNull():
            continue
        out = [(name, img)]
        if img.width() > 960:
            # Ausschnitt in voller Auflösung (um die Schärfe zu prüfen) und das Ganze verkleinert
            out = [(name.replace(".png", "-ausschnitt.png"), img.copy(0, 0, 960, min(600, img.height()))),
                   (name, img.scaledToWidth(960, Qt.TransformationMode.SmoothTransformation))]
        for label, pic in out:
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            pic.save(buf, "JPG", 78)
            buf.close()
            data = base64.b64encode(bytes(ba)).decode()
            tag = os.path.basename(os.path.normpath(folder)) + "/" + label
            print(f"TDBILD-START {tag} {len(data)}")
            for i in range(0, len(data), 4000):
                print("TDBILD " + data[i:i + 4000])
            print(f"TDBILD-ENDE {tag}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "selbsttest")
